"""«Отложить на час»: the server moves the re-check; the button never releases money."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select

from app.integrations.cases.hold_case import case_key
from app.integrations.models import GuardianReport, IntegrationAudit
from app.mobile_gateway.hold_review import recheck_postponed
from app.models import Transaction, TransactionStatus
from tests import test_api
from tests.test_api import API, World

world = test_api.world

CLEAN = {
    "caller_claims_bank_or_police": False,
    "asked_to_move_to_safe_account": False,
    "asked_to_keep_secret_or_install_app": False,
    "initiated_by_customer": True,
    "knows_recipient_personally": True,
}


async def held(world: World) -> str:
    data = await world.evaluate("alice", "dana", 250_000, context={"active_call": True})
    assert data["status"] == "cooling_off", data
    return str(data["transaction_id"])


async def postpone(world: World, key: str) -> Any:
    return await world.client.post(f"{API}/transfers/{key}/postpone")


async def resolve(world: World, key: str) -> Any:
    return await world.client.post(
        f"{API}/transfers/{key}/resolve-cooling", json={"answers": CLEAN}
    )


async def report(world: World, key: str) -> GuardianReport | None:
    async with world.sessions() as session:
        return await session.get(GuardianReport, case_key(uuid.UUID(key)))


async def status(world: World, key: str) -> TransactionStatus:
    async with world.sessions() as session:
        tx = await session.get(Transaction, uuid.UUID(key))
        assert tx is not None
        return tx.status


async def test_postpone_moves_the_deadline_and_cannot_release(world: World) -> None:
    key = await held(world)
    reply = await postpone(world, key)
    assert reply.status_code == 200, reply.text
    until = datetime.fromisoformat(reply.json()["cooling_off_until"])
    assert timedelta(minutes=59) < until - datetime.now(UTC) <= timedelta(minutes=60)
    early = await resolve(world, key)
    assert early.status_code == 200
    assert early.json()["status"] == "cooling_off"
    assert await report(world, key) is None


async def test_repeated_postpone_changes_nothing(world: World) -> None:
    key = await held(world)
    first = (await postpone(world, key)).json()
    second = (await postpone(world, key)).json()
    assert second["cooling_off_until"] == first["cooling_off_until"]
    async with world.sessions() as session:
        audits = await session.scalar(
            select(func.count())
            .select_from(IntegrationAudit)
            .where(IntegrationAudit.event == "TRANSFER_POSTPONED")
        )
    assert audits == 1
    verdict = (await world.client.get(f"{API}/audit/verify")).json()
    assert verdict["ok"] is True, verdict


async def test_still_risky_after_the_hour_goes_to_soc(world: World) -> None:
    key = await held(world)
    await postpone(world, key)
    await world.expire_hold(key)
    refused = await resolve(world, key)
    assert refused.status_code == 409
    assert "soc_review_required" in refused.text
    assert await status(world, key) is TransactionStatus.COOLING_OFF
    case = await report(world, key)
    assert case
    assert case.description
    assert "Клиент отложил до " in case.description
    assert (await resolve(world, key)).status_code == 409


async def test_calm_after_the_hour_waits_for_the_client(world: World) -> None:
    key = await held(world)
    await postpone(world, key)
    # The call has ended and nothing else is risky when the hour is over.
    async with world.sessions() as session:
        tx = await session.get(Transaction, uuid.UUID(key))
        assert tx is not None
        tx.active_call = False
        tx.context_snapshot = {**(tx.context_snapshot or {}), "active_call": False}
        tx.amount = tx.amount / 10
        await session.commit()
    await world.expire_hold(key)
    assert await status(world, key) is TransactionStatus.COOLING_OFF
    released = await resolve(world, key)
    assert released.status_code == 200, released.text
    assert released.json()["status"] == "approved"
    assert await report(world, key) is None


async def test_only_a_held_transfer_can_be_postponed(world: World) -> None:
    clean = await world.evaluate("alice", "bob", 5_000)
    assert (await postpone(world, str(clean["transaction_id"]))).status_code == 409
    assert (await postpone(world, str(uuid.uuid4()))).status_code == 404


async def test_the_monitor_escalates_without_the_client(world: World) -> None:
    key = await held(world)
    await postpone(world, key)
    await world.expire_hold(key)
    engine = world.client._transport.app.state.resources.engine  # type: ignore[attr-defined]
    await recheck_postponed(world.sessions, engine)
    await recheck_postponed(world.sessions, engine)
    case = await report(world, key)
    assert case
    assert case.description
    assert "Клиент отложил до " in case.description
    assert await status(world, key) is TransactionStatus.COOLING_OFF
