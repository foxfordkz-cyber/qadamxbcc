"""Officer view of silent duress holds on the core API."""

from typing import Any

from app.services import duress_pin
from tests.test_api import API, World
from tests.test_api import world as world

OFFICER = {"X-SOC-Officer": "officer.alice"}


async def test_officer_lists_and_returns_a_duress_hold(world: World) -> None:
    sender = world.acc["alice"] if "alice" in world.acc else next(iter(world.acc.values()))
    recipient = next(a for a in world.acc.values() if a.id != sender.id)
    async with world.sessions() as db:
        await duress_pin.set_pins(db, sender.id, pin="4821", duress_pin="1357")
        await db.commit()
    response = await world.client.post(
        f"{API}/transfers/evaluate",
        json={
            "sender_id": str(sender.id),
            "recipient_id": str(recipient.id),
            "amount": "12000",
            "pin": "1357",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"
    tx_id = response.json()["transaction_id"]
    listing: dict[str, Any] = (await world.client.get(f"{API}/soc/duress")).json()
    assert [row["transaction_id"] for row in listing["items"]] == [tx_id]
    assert listing["items"][0]["priority"] == "urgent"
    anonymous = await world.client.post(f"{API}/soc/duress/{tx_id}/return")
    assert anonymous.status_code == 400
    done = await world.client.post(f"{API}/soc/duress/{tx_id}/return", headers=OFFICER)
    assert done.status_code == 200
    assert (await world.client.get(f"{API}/soc/duress")).json()["items"] == []
    again = await world.client.post(f"{API}/soc/duress/{tx_id}/return", headers=OFFICER)
    assert again.status_code == 404
    shown = (await world.client.get(f"{API}/transfers/{tx_id}")).json()
    assert shown["status"] == "cancelled"
