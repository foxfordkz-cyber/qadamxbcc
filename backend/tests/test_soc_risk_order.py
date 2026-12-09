"""The SOC queue can be ranked by the model's probability instead of recency."""

import uuid

from app.models import Transaction
from tests.test_api import API, DAY, World
from tests.test_api import world as world


async def set_probability(world: World, transaction_id: str, value: float | None) -> None:
    async with world.sessions() as session:
        tx = await session.get(Transaction, uuid.UUID(transaction_id))
        assert tx is not None
        snapshot = {k: v for k, v in (tx.evaluation_snapshot or {}).items() if k != "ml_score"}
        if value is not None:
            snapshot["ml_score"] = value
        tx.evaluation_snapshot = snapshot
        await session.commit()


async def test_risk_order_puts_the_most_probable_scam_first(world: World) -> None:
    ids = [
        (await world.evaluate("alice", "bob", amount, occurred_at=DAY.isoformat()))[
            "transaction_id"
        ]
        for amount in (1_000, 2_000, 3_000, 4_000)
    ]
    low, high, unknown, middle = ids
    await set_probability(world, low, 12.5)
    await set_probability(world, high, 91.0)
    await set_probability(world, unknown, None)
    await set_probability(world, middle, 47.0)

    risk = (await world.client.get(f"{API}/soc/feed", params={"order": "risk"})).json()
    assert [row["transaction_id"] for row in risk["items"]] == [high, middle, low, unknown]

    recent = (await world.client.get(f"{API}/soc/feed")).json()
    assert recent["items"][0]["transaction_id"] == middle  # updated last
    paged = (
        await world.client.get(f"{API}/soc/feed", params={"order": "risk", "limit": 1, "offset": 1})
    ).json()
    assert [row["transaction_id"] for row in paged["items"]] == [middle]


async def test_unknown_order_is_rejected(world: World) -> None:
    response = await world.client.get(f"{API}/soc/feed", params={"order": "score"})
    assert response.status_code == 422
