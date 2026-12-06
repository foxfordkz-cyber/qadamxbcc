"""Second-officer approval and the tamper-evident audit chain."""

import asyncio
import uuid
from decimal import Decimal
from typing import Any, cast

import pytest
from fastapi import FastAPI
from sqlalchemy import func, select, update

from app.api.v1 import returns
from app.core.config import Settings
from app.models import RecipientFlagAudit
from app.models.governance import AuditChain
from app.services.four_eyes import Policy
from tests.test_api import API, DAY, World
from tests.test_api import world as world
from tests.test_recipient_flags import command, flag_path

ALICE = {"X-SOC-Officer": "officer.alice"}
BOB = {"X-SOC-Officer": "officer.bob"}


def settings_of(world: World) -> Settings:
    app = cast(FastAPI, cast(Any, world.client._transport).app)
    return cast(Settings, app.state.settings)


async def flagged_world(world: World) -> str:
    settings_of(world).four_eyes_enabled = True
    applied = await world.client.post(flag_path(world), json=command(True, 0))
    assert applied.status_code == 200
    return flag_path(world)


async def state(world: World) -> dict[str, Any]:
    return cast(dict[str, Any], (await world.client.get(flag_path(world))).json())


async def test_lift_needs_a_named_officer_and_stays_pending(world: World) -> None:
    path = await flagged_world(world)
    anonymous = await world.client.post(path, json=command(False, 1))
    assert anonymous.status_code == 400
    assert anonymous.json()["detail"] == "officer_identity_required"
    bad = await world.client.post(path, json=command(False, 1), headers={"X-SOC-Officer": "a b"})
    assert bad.status_code == 400
    proposed = await world.client.post(path, json=command(False, 1), headers=ALICE)
    assert proposed.status_code == 202
    body = proposed.json()
    assert body["state"] == "pending_approval"
    assert body["proposed_by"] == "officer:officer.alice"
    assert (await state(world))["flagged"] is True, "a proposal never lifts the restriction"
    again = await world.client.post(path, json=command(False, 1), headers=BOB)
    assert again.json()["id"] == body["id"], "one open proposal per recipient"
    pending = (await world.client.get(f"{API}/soc/approvals")).json()
    assert [row["id"] for row in pending if row["kind"] == "lift_flag"] == [body["id"]]


async def test_self_approval_is_refused_and_second_officer_applies(world: World) -> None:
    path = await flagged_world(world)
    body = (await world.client.post(path, json=command(False, 1), headers=ALICE)).json()
    url = f"{API}/soc/approvals/{body['id']}/approve"
    own = await world.client.post(url, json={}, headers=ALICE)
    assert own.status_code == 403
    assert own.json()["detail"] == "self_approval_refused"
    assert (await world.client.post(url, json={})).status_code == 400
    assert (await state(world))["flagged"] is True
    done = await world.client.post(url, json={"note": "checked"}, headers=BOB)
    assert done.status_code == 200, done.text
    assert done.json()["state"] == "approved"
    assert done.json()["decided_by"] == "officer:officer.bob"
    assert (await state(world))["flagged"] is False
    assert (await world.client.post(url, json={}, headers=BOB)).status_code == 409
    verdict = (await world.client.get(f"{API}/audit/verify")).json()
    assert verdict["ok"] is True
    assert verdict["checked"] >= 4  # flag, proposal, approval, unflag


async def test_rejection_keeps_the_flag_and_allows_a_new_proposal(world: World) -> None:
    path = await flagged_world(world)
    first = (await world.client.post(path, json=command(False, 1), headers=ALICE)).json()
    rejected = await world.client.post(
        f"{API}/soc/approvals/{first['id']}/reject", json={"note": "not yet"}, headers=BOB
    )
    assert rejected.json()["state"] == "rejected"
    assert (await state(world))["flagged"] is True
    assert (
        await world.client.post(f"{API}/soc/approvals/{first['id']}/approve", json={}, headers=BOB)
    ).status_code == 409
    second = await world.client.post(path, json=command(False, 1), headers=ALICE)
    assert second.status_code == 202
    assert second.json()["id"] != first["id"]


async def test_concurrent_approvals_apply_exactly_once(world: World) -> None:
    path = await flagged_world(world)
    body = (await world.client.post(path, json=command(False, 1), headers=ALICE)).json()
    url = f"{API}/soc/approvals/{body['id']}/approve"
    results = await asyncio.gather(
        *(
            world.client.post(url, json={}, headers={"X-SOC-Officer": f"officer.rev{n}"})
            for n in range(4)
        )
    )
    assert sorted(r.status_code for r in results) == [200, 409, 409, 409]
    async with world.sessions() as session:
        lifts = await session.scalar(
            select(func.count())
            .select_from(RecipientFlagAudit)
            .where(RecipientFlagAudit.flagged.is_(False))
        )
    assert lifts == 1
    assert (await world.client.get(f"{API}/audit/verify")).json()["ok"] is True


async def test_stale_proposal_cannot_overwrite_a_newer_flag_revision(world: World) -> None:
    path = await flagged_world(world)
    body = (await world.client.post(path, json=command(False, 1), headers=ALICE)).json()
    async with world.sessions() as session:
        from app.models import Account

        await session.execute(
            update(Account).where(Account.is_flagged.is_(True)).values(flag_version=7)
        )
        await session.commit()
    stale = await world.client.post(
        f"{API}/soc/approvals/{body['id']}/approve", json={}, headers=BOB
    )
    assert stale.status_code == 409
    assert stale.json()["detail"] == "flag_version_conflict"
    still = (await world.client.get(f"{API}/soc/approvals/{body['id']}")).json()
    assert still["state"] == "pending_approval"


def test_threshold_is_strict_and_configurable() -> None:
    policy = Policy(True, Decimal("500000"))
    assert not policy.return_needs_second(Decimal("500000"))
    assert policy.return_needs_second(Decimal("500000.01"))
    assert not Policy(False, Decimal("0")).return_needs_second(Decimal(10**9))
    assert (
        Settings(database_url="sqlite+aiosqlite:///:memory:").return_four_eyes_threshold_kzt
        == 500000
    )


async def reported(world: World, monkeypatch: pytest.MonkeyPatch, amount: int) -> str:
    monkeypatch.setattr(returns, "DEMO_OWNER", uuid.UUID(world.id("alice")))
    result = await world.evaluate("bob", "alice", amount, occurred_at=DAY.isoformat())
    assert result["status"] == "approved"
    identity = str(result["transaction_id"])
    report = {"action": "report_redirect", "confirmed": True}
    assert (await world.client.post(f"{API}/returns/{identity}", json=report)).status_code == 200
    return identity


async def test_large_return_clearance_needs_a_second_officer(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_of(world)
    settings.four_eyes_enabled = True
    settings.return_four_eyes_threshold_kzt = Decimal("10000")
    identity = await reported(world, monkeypatch, 18_500)
    review = f"{API}/soc/returns/{identity}/review"
    clear = {"stage": "reported", "decision": "clear", "confirmed": True}
    assert (await world.client.post(review, json=clear)).status_code == 400
    proposed = await world.client.post(review, json=clear, headers=ALICE)
    assert proposed.status_code == 202
    approval = proposed.json()["pending_approval_id"]
    assert proposed.json()["review_state"] == "reported", "nothing is released by a proposal"
    url = f"{API}/soc/approvals/{approval}/approve"
    assert (await world.client.post(url, json={}, headers=ALICE)).status_code == 403
    assert (await world.client.get(f"{API}/returns/{identity}")).json()[
        "review_state"
    ] == "reported"
    done = await world.client.post(url, json={}, headers=BOB)
    assert done.status_code == 200, done.text
    assert (await world.client.get(f"{API}/returns/{identity}")).json()["review_state"] == "cleared"
    assert (await world.client.post(url, json={}, headers=BOB)).status_code == 409


async def test_small_return_and_uphold_need_no_second_officer(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_of(world)
    settings.four_eyes_enabled = True
    settings.return_four_eyes_threshold_kzt = Decimal("20000")
    identity = await reported(world, monkeypatch, 18_500)
    review = f"{API}/soc/returns/{identity}/review"
    clear = {"stage": "reported", "decision": "clear", "confirmed": True}
    assert (await world.client.post(review, json=clear)).json()["review_state"] == "cleared"


async def test_uphold_stays_a_single_officer_decision(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_of(world)
    settings.four_eyes_enabled = True
    settings.return_four_eyes_threshold_kzt = Decimal("1000")
    identity = await reported(world, monkeypatch, 18_500)
    uphold = {"stage": "reported", "decision": "uphold", "confirmed": True}
    result = await world.client.post(f"{API}/soc/returns/{identity}/review", json=uphold)
    assert result.status_code == 200
    assert result.json()["review_state"] == "upheld"


async def test_chain_detects_an_edited_row_and_a_deleted_tail(world: World) -> None:
    path = await flagged_world(world)
    body = (await world.client.post(path, json=command(False, 1), headers=ALICE)).json()
    await world.client.post(f"{API}/soc/approvals/{body['id']}/approve", json={}, headers=BOB)
    verdict = (await world.client.get(f"{API}/audit/verify")).json()
    assert verdict["ok"] is True
    assert verdict["first_broken_id"] is None
    async with world.sessions() as session:
        rows = list(await session.scalars(select(AuditChain).order_by(AuditChain.seq)))
        assert [r.prev_hash for r in rows[1:]] == [r.hash for r in rows[:-1]]
        target = rows[1]
        original = dict(target.record)
        edited = {**original, "data": {**original["data"], "actor": "officer:mallory"}}
        await session.execute(
            update(AuditChain).where(AuditChain.seq == target.seq).values(record=edited)
        )
        await session.commit()
    broken = (await world.client.get(f"{API}/audit/verify")).json()
    assert broken == {"ok": False, "checked": 1, "first_broken_id": target.seq}
    async with world.sessions() as session:
        await session.execute(
            update(AuditChain).where(AuditChain.seq == target.seq).values(record=original)
        )
        await session.commit()
    assert (await world.client.get(f"{API}/audit/verify")).json()["ok"] is True
    async with world.sessions() as session:
        last = max(r.seq for r in rows)
        await session.execute(AuditChain.__table__.delete().where(AuditChain.seq == last))
        await session.commit()
    tail = (await world.client.get(f"{API}/audit/verify")).json()
    assert tail["ok"] is False
    assert tail["first_broken_id"] == last
