"""Warn everyone who paid a blocked hub: callback tasks, in-app warning, Telegram to contacts."""

import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.base import utcnow
from app.integrations.config import IntegrationSettings
from app.integrations.models import TrustedContact
from app.integrations.telegram.fake_adapter import FakeTelegramAdapter
from app.integrations.telegram.worker import deliver_outreach
from app.models import Account, Transaction, TransactionStatus
from app.models.outreach import OutreachNotice, OutreachTask
from app.services import outreach
from tests.test_api import API, World
from tests.test_api import world as world
from tests.test_mobile_gateway import OTHER, OWNER, login
from tests.test_mobile_gateway import mobile_world as mobile_world

OFFICER = {"X-SOC-Officer": "officer.alice"}
CFG = IntegrationSettings(enabled=True, signing_key=SecretStr("x" * 40))


def pay(
    sender: Account,
    recipient: Account,
    amount: str,
    *,
    hours_ago: float = 1,
    status: TransactionStatus = TransactionStatus.APPROVED,
) -> Transaction:
    at = utcnow() - timedelta(hours=hours_ago)
    return Transaction(
        sender_id=sender.id,
        recipient_id=recipient.id,
        amount=Decimal(amount),
        currency="KZT",
        status=status,
        device_id="dev",
        created_at=at,
        resolved_at=at,
    )


def contact(owner: Account, chat: str, *, enabled: bool = True) -> TrustedContact:
    return TrustedContact(
        owner_id=owner.id,
        invitation_expires_at=utcnow(),
        language="kk",
        state="CONTACT_VERIFIED",
        contact_consented_at=utcnow(),
        telegram_chat_id=chat,
        notifications_enabled=enabled,
    )


async def seed(world: World) -> None:
    """hub is blocked. victim and dana paid it; alice and bob paid its cash-out drop."""
    a = world.acc
    async with world.sessions() as db:
        a["hub"].is_flagged = True
        db.add_all(
            [
                pay(a["victim"], a["hub"], "30000", hours_ago=1),
                pay(a["dana"], a["hub"], "10000", hours_ago=50),
                pay(a["hub"], a["cashout"], "35000", hours_ago=1),
                pay(a["alice"], a["cashout"], "5000", hours_ago=2),
                pay(a["bob"], a["cashout"], "5000", hours_ago=3),
                # Outside 72 h, not approved and a different hub: none of these count.
                pay(a["feeder0"], a["hub"], "9000", hours_ago=100),
                pay(a["feeder1"], a["hub"], "9000", status=TransactionStatus.BLOCKED),
                pay(a["feeder2"], a["scammer"], "9000"),
            ]
        )
        db.add_all([contact(a["victim"], "700001"), contact(a["dana"], "700002", enabled=False)])
        await db.merge(a["hub"])
        await db.commit()


async def run(world: World) -> dict[str, int]:
    async with world.sessions() as db:
        return await outreach.run_for_hub(db, world.acc["hub"].id)


async def test_finds_everyone_who_paid_the_hub_or_its_drop(world: World) -> None:
    await seed(world)
    result = await world.client.post(f"{API}/soc/hubs/{world.id('hub')}/outreach")
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["found"] == body["created"] == 4
    assert body["existing"] == 0
    # Only the victim has a consented contact with alerts on.
    assert body["telegram_queued"] == 1
    assert body["without_trusted_contact"] == 3
    queue = (await world.client.get(f"{API}/soc/outreach/tasks")).json()["items"]
    clients = {row["client_id"]: row for row in queue}
    assert set(clients) == {world.id(n) for n in ("victim", "dana", "alice", "bob")}
    assert clients[world.id("victim")]["via"] == "hub"
    assert clients[world.id("alice")]["via"] == "drop"
    assert clients[world.id("victim")]["amount_kzt"] == "30000.00"


async def test_queue_is_ordered_by_amount_and_recency(world: World) -> None:
    await seed(world)
    await run(world)
    items = (await world.client.get(f"{API}/soc/outreach/tasks")).json()["items"]
    scores = [row["priority"] for row in items]
    assert scores == sorted(scores, reverse=True)
    assert items[0]["client_id"] == world.id("victim")  # largest and most recent
    assert items[-1]["client_id"] == world.id("dana")  # old and small


async def test_second_run_creates_nothing_and_resends_nothing(world: World) -> None:
    await seed(world)
    first = await run(world)
    second = await run(world)
    assert (second["created"], second["existing"], second["telegram_queued"]) == (0, 4, 0)
    assert first["created"] == 4
    async with world.sessions() as db:
        assert len(list(await db.scalars(select(OutreachTask)))) == 4
        assert len(list(await db.scalars(select(OutreachNotice)))) == 1
    adapter = FakeTelegramAdapter()
    assert await deliver_outreach(world.sessions, adapter, CFG)
    await run(world)
    assert not await deliver_outreach(world.sessions, adapter, CFG)
    assert len(adapter.messages) == 1


async def test_telegram_goes_only_to_the_consented_contact_without_amounts(world: World) -> None:
    await seed(world)
    await run(world)
    adapter = FakeTelegramAdapter()
    assert await deliver_outreach(world.sessions, adapter, CFG)
    ((chat, text, lang),) = adapter.messages.values()
    assert chat == 700001
    assert lang == "kk"
    assert "505" in text
    assert "30" not in text.replace("505", "")  # no amount, no name
    async with world.sessions() as db:
        notice = (await db.scalars(select(OutreachNotice))).one()
        assert notice.state == "sent"
        assert notice.message_id


async def test_withdrawn_consent_before_sending_sends_nothing(world: World) -> None:
    await seed(world)
    await run(world)
    async with world.sessions() as db:
        row = (
            await db.scalars(
                select(TrustedContact).where(TrustedContact.telegram_chat_id == "700001")
            )
        ).one()
        row.notifications_enabled = False
        await db.commit()
    adapter = FakeTelegramAdapter()
    assert await deliver_outreach(world.sessions, adapter, CFG)
    assert adapter.messages == {}
    async with world.sessions() as db:
        notice = (await db.scalars(select(OutreachNotice))).one()
        assert (notice.state, notice.error_code) == ("failed", "contact_unavailable")


async def test_telegram_is_rate_limited_per_minute(world: World) -> None:
    await seed(world)
    await run(world)
    async with world.sessions() as db:
        task = (await db.scalars(select(OutreachTask))).first()
        victim_contact = (await db.scalars(select(TrustedContact))).first()
        assert task
        assert victim_contact
        extra = [
            TrustedContact(
                owner_id=task.client_id,
                invitation_expires_at=utcnow(),
                language="ru",
                state="CONTACT_VERIFIED",
                contact_consented_at=utcnow(),
                telegram_chat_id=str(800000 + i),
            )
            for i in range(outreach.MAX_TELEGRAM_PER_MINUTE)
        ]
        db.add_all(extra)
        await db.flush()
        db.add_all(
            OutreachNotice(
                task_id=task.id,
                contact_id=c.id,
                state="sent",
                sent_at=utcnow(),
                created_at=utcnow(),
            )
            for c in extra
        )
        await db.commit()
    adapter = FakeTelegramAdapter()
    assert not await deliver_outreach(world.sessions, adapter, CFG)
    assert adapter.messages == {}


async def test_failed_delivery_is_recorded_without_provider_text(world: World) -> None:
    await seed(world)
    await run(world)
    adapter = FakeTelegramAdapter(fail=True)
    assert await deliver_outreach(world.sessions, adapter, CFG)
    async with world.sessions() as db:
        notice = (await db.scalars(select(OutreachNotice))).one()
        assert (notice.state, notice.error_code) == ("failed", "delivery_failed")


async def test_hub_must_be_flagged(world: World) -> None:
    unknown = await world.client.post(f"{API}/soc/hubs/{uuid.uuid4()}/outreach")
    assert unknown.status_code == 404
    clean = await world.client.post(f"{API}/soc/hubs/{world.id('hub')}/outreach")
    assert clean.status_code == 409
    assert clean.json()["detail"] == "hub_not_flagged"


async def test_a_single_ordinary_payer_is_not_a_drop(world: World) -> None:
    a = world.acc
    async with world.sessions() as db:
        a["hub"].is_flagged = True
        db.add_all(
            [
                pay(a["alice"], a["hub"], "8000"),
                pay(a["hub"], a["dana"], "8000"),
                pay(a["bob"], a["dana"], "4000"),  # one sender only: dana is not a drop
            ]
        )
        await db.merge(a["hub"])
        await db.commit()
    result = await run(world)
    assert result["found"] == 1


async def test_callback_close_requires_an_officer_and_is_idempotent(world: World) -> None:
    await seed(world)
    await run(world)
    task = (await world.client.get(f"{API}/soc/outreach/tasks")).json()["items"][0]
    url = f"{API}/soc/outreach/tasks/{task['id']}/close"
    assert (await world.client.post(url, json={"outcome": "reached"})).status_code == 400
    bad = await world.client.post(url, json={"outcome": "maybe"}, headers=OFFICER)
    assert bad.status_code == 422
    done = await world.client.post(url, json={"outcome": "reached"}, headers=OFFICER)
    assert done.status_code == 200
    assert done.json()["state"] == "done"
    again = await world.client.post(url, json={"outcome": "declined"}, headers=OFFICER)
    assert again.status_code == 200
    assert again.json()["outcome"] == "reached"  # the first answer stands
    open_ids = [
        r["id"] for r in (await world.client.get(f"{API}/soc/outreach/tasks")).json()["items"]
    ]
    assert task["id"] not in open_ids
    closed = (await world.client.get(f"{API}/soc/outreach/tasks?state=done")).json()["items"]
    assert [r["id"] for r in closed] == [task["id"]]
    missing = await world.client.post(
        f"{API}/soc/outreach/tasks/{uuid.uuid4()}/close",
        json={"outcome": "reached"},
        headers=OFFICER,
    )
    assert missing.status_code == 404


async def test_client_sees_a_warning_in_kazakh_and_russian(
    mobile_world: tuple[AsyncClient, Any],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, _ = mobile_world
    auth = await login(client)
    async with session_factory() as db:
        owner = await db.get(Account, OWNER)
        hub = await db.get(Account, OTHER)
        assert owner
        assert hub
        hub.is_flagged = True
        db.add(pay(owner, hub, "25000"))
        await db.commit()
    async with session_factory() as db:
        assert (await outreach.run_for_hub(db, OTHER))["created"] == 1
    warnings = (await client.get("/mobile/v1/protection/warnings", headers=auth)).json()["items"]
    assert len(warnings) == 1
    assert warnings[0]["call"] == "505"
    assert warnings[0]["amount_kzt"] == "25000.00"
    assert "505" in warnings[0]["text_kk"]
    assert "505" in warnings[0]["text_ru"]
    inbox = (await client.get("/mobile/v1/inbox", headers=auth)).json()["items"]
    assert any(item["state"] == "HUB_PAYMENT_WARNING" for item in inbox)
    # Not logged in: nothing.
    assert (await client.get("/mobile/v1/protection/warnings")).status_code in (401, 403)


async def test_preview_lists_masked_senders_and_creates_nothing(world: World) -> None:
    await seed(world)
    result = await world.client.get(f"{API}/soc/hubs/{world.id('hub')}/outreach/preview")
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["found"] == 4
    assert body["with_trusted_contact"] == 1
    rows = {row["client_id"]: row for row in body["items"]}
    assert rows[world.id("victim")]["client"] == "Victim T."
    assert rows[world.id("victim")]["drop"] is None
    assert rows[world.id("alice")]["via"] == "drop"
    assert rows[world.id("alice")]["drop"] == "Cashout T."
    assert rows[world.id("victim")]["trusted_contact"] is True
    assert "Testov" not in result.text  # never the full name
    async with world.sessions() as db:
        assert not list(await db.scalars(select(OutreachTask)))
    queue = (await world.client.get(f"{API}/soc/outreach/tasks")).json()["items"]
    assert queue == []
    other = await world.client.get(f"{API}/soc/hubs/{world.id('scammer')}/outreach/preview")
    assert other.status_code == 409


async def test_queue_shows_masked_names_and_money_returned_closes_a_no_answer(
    world: World,
) -> None:
    await seed(world)
    await run(world)
    items = (await world.client.get(f"{API}/soc/outreach/tasks")).json()["items"]
    alice = next(row for row in items if row["client_id"] == world.id("alice"))
    assert (alice["client"], alice["drop"]) == ("Alice T.", "Cashout T.")
    url = f"{API}/soc/outreach/tasks/{alice['id']}/close"
    first = await world.client.post(url, json={"outcome": "no_answer"}, headers=OFFICER)
    assert first.json()["outcome"] == "no_answer"
    # A later call gets through: the money came back.
    later = await world.client.post(url, json={"outcome": "money_returned"}, headers=OFFICER)
    assert later.status_code == 200
    assert later.json()["outcome"] == "money_returned"
    final = await world.client.post(url, json={"outcome": "declined"}, headers=OFFICER)
    assert final.json()["outcome"] == "money_returned"
