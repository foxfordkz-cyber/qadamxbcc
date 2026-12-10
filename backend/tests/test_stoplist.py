"""Shared stop-list: sources, second-officer approval, expiry and scoring effect."""

import uuid
from datetime import timedelta
from typing import Any, cast

from fastapi import FastAPI
from sqlalchemy import select, update

from app.core.config import Settings
from app.db.base import utcnow
from app.integrations.guardian_reports import ReportRequest, create_report
from app.models.governance import AuditChain, StoplistEntry, StoplistReport
from app.services import stoplist
from tests.test_api import API, DAY, World
from tests.test_api import world as world
from tests.test_recipient_flags import command, flag_path

ALICE = {"X-SOC-Officer": "officer.alice"}
BOB = {"X-SOC-Officer": "officer.bob"}
SOC = f"{API}/soc/stoplist"


def enable(world: World) -> None:
    app = cast(FastAPI, cast(Any, world.client._transport).app)
    cast(Settings, app.state.settings).four_eyes_enabled = True


async def feed(world: World, recipient: str, source: str, who: str) -> Any:
    async with world.sessions() as session:
        proposal = await stoplist.feed(session, world.acc[recipient].id, source, who)
        await session.commit()
        return proposal.id if proposal else None


async def approve(world: World, proposal: Any, headers: dict[str, str] = BOB) -> Any:
    return await world.client.post(
        f"{API}/soc/approvals/{proposal}/approve", json={}, headers=headers
    )


async def send(world: World, sender: str = "alice") -> Any:
    return await world.evaluate(sender, "dana", 1000, occurred_at=DAY.isoformat())


async def listed(world: World, state: str = "active") -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], (await world.client.get(f"{SOC}?state={state}")).json())


async def test_one_unverified_report_never_blocks_or_proposes(world: World) -> None:
    enable(world)
    assert (await send(world))["status"] == "approved"
    assert await feed(world, "dana", "victim_complaint", "client:one") is None
    assert await feed(world, "dana", "victim_complaint", "client:one") is None
    assert await feed(world, "dana", "guardian_scam", "client:one") is None, (
        "same client, one voice"
    )
    assert (await world.client.get(f"{API}/soc/approvals")).json() == []
    assert await listed(world) == []
    assert (await send(world))["status"] == "approved"


async def test_two_clients_open_a_proposal_that_only_a_second_officer_activates(
    world: World,
) -> None:
    enable(world)
    await feed(world, "dana", "victim_complaint", "client:one")
    proposal = await feed(world, "dana", "guardian_scam", "client:two")
    assert proposal is not None
    pending = (await world.client.get(f"{API}/soc/approvals")).json()
    assert pending[0]["kind"] == "stoplist_add"
    assert pending[0]["proposed_by"] == "system:stoplist"
    assert (await send(world))["status"] == "approved", "a proposal protects nobody yet"
    assert (await approve(world, proposal, {})).status_code == 400
    done = await approve(world, proposal)
    assert done.status_code == 200, done.text
    held = await send(world)
    assert held["status"] == "cooling_off"
    reason = next(r for r in held["reasons"] if r["code"] == "RECIPIENT_STOPLISTED")
    assert "2" in reason["reason_ru"]
    assert "72" in reason["reason_ru"]
    assert "2" in reason["reason_kk"]
    entries = await listed(world)
    assert entries[0]["reporters"] == 2
    assert entries[0]["state"] == "active"
    assert 71 * 3600 < entries[0]["expires_in_seconds"] <= 72 * 3600
    assert (await world.client.get(f"{API}/audit/verify")).json()["ok"] is True


async def test_verified_sources_open_a_proposal_alone(world: World) -> None:
    enable(world)
    hit = await world.client.post(
        f"{SOC}/registry",
        json={"recipient_id": world.id("dana"), "registry_ref": "lookalike:kaspi-pay.example"},
        headers=ALICE,
    )
    assert hit.status_code == 202
    assert hit.json()["proposal_id"]
    assert (
        await world.client.post(
            f"{SOC}/registry",
            json={"recipient_id": world.id("dana"), "registry_ref": "x"},
            headers=ALICE,
        )
    ).status_code == 422
    assert (
        await world.client.post(
            f"{SOC}/registry", json={"recipient_id": world.id("dana"), "registry_ref": "abc"}
        )
    ).status_code == 400
    flagged = await world.client.post(flag_path(world, "hub"), json=command(True, 0))
    assert flagged.status_code == 200
    kinds = (await world.client.get(f"{API}/soc/approvals")).json()
    assert {row["subject_id"] for row in kinds} == {world.id("dana"), world.id("hub")}


async def test_manual_proposal_obeys_self_approval_refusal(world: World) -> None:
    enable(world)
    body = {"recipient_id": world.id("dana"), "note": "Seen in two incident packets"}
    assert (await world.client.post(f"{SOC}/propose", json=body)).status_code == 400
    proposed = await world.client.post(f"{SOC}/propose", json=body, headers=ALICE)
    assert proposed.status_code == 202
    assert (await approve(world, proposed.json()["id"], ALICE)).status_code == 403
    assert await listed(world) == []
    assert (await approve(world, proposed.json()["id"])).status_code == 200
    assert (await world.client.post(f"{SOC}/propose", json=body, headers=ALICE)).json()[
        "detail"
    ] == "stoplist_entry_active"


async def test_soc_screen_reads_masked_proposals_and_entries(world: World) -> None:
    enable(world)
    body = {"recipient_id": world.id("dana"), "note": "Seen in two incident packets"}
    proposed = (await world.client.post(f"{SOC}/propose", json=body, headers=ALICE)).json()
    pending = (await world.client.get(f"{SOC}/proposals")).json()
    assert [row["id"] for row in pending] == [proposed["id"]]
    row = pending[0]
    assert row["proposed_by"] == "officer:officer.alice"
    assert row["sources"] == ["soc_officer"]
    assert row["reporters"] == 1
    assert row["note"] == "Seen in two incident packets"
    mask = row["recipient"]
    assert "••••" in mask["iban_masked"]
    assert "•••" in mask["phone_masked"]
    assert world.acc["dana"].phone not in str(row)
    assert world.acc["dana"].iban not in str(row)
    assert (await approve(world, proposed["id"])).status_code == 200
    assert (await world.client.get(f"{SOC}/proposals")).json() == []
    [entry] = await listed(world)
    assert entry["sources"] == ["soc_officer"]
    assert entry["recipient"] == mask


async def test_victim_complaints_feed_the_stoplist(world: World) -> None:
    enable(world)
    for sender in ("alice", "bob"):
        sent = await world.evaluate(sender, "dana", 1000, occurred_at=DAY.isoformat())
        async with world.sessions() as session:
            await create_report(
                session,
                world.acc[sender].id,
                ReportRequest(
                    category="other",
                    description="Recipient asked me to pay for a fake purchase",
                    transaction_id=uuid.UUID(sent["transaction_id"]),
                    confirmed_demo_submission=True,
                ),
                uuid.uuid4(),
            )
    pending = (await world.client.get(f"{API}/soc/approvals")).json()
    assert [row["subject_id"] for row in pending] == [world.id("dana")]
    assert pending[0]["payload"]["clients"] == 2
    async with world.sessions() as session:
        stored = list(await session.scalars(select(StoplistReport)))
    assert {r.source for r in stored} == {"victim_complaint"}
    assert all(len(r.reporter_key) == 32 for r in stored), "reporters are stored only as hashes"


async def test_reports_expire_after_72_hours(world: World) -> None:
    enable(world)
    await feed(world, "dana", "victim_complaint", "client:old")
    async with world.sessions() as session:
        await session.execute(
            update(StoplistReport).values(created_at=utcnow() - timedelta(hours=73))
        )
        await session.commit()
    assert await feed(world, "dana", "victim_complaint", "client:new") is None


async def test_entry_expires_renews_and_can_be_removed(world: World) -> None:
    enable(world)
    proposal = await feed(world, "dana", "soc_officer", "officer:alice")
    await approve(world, proposal)
    assert (await send(world))["status"] == "cooling_off"
    renewed = await world.client.post(f"{SOC}/{world.id('dana')}/renew", headers=ALICE)
    assert renewed.status_code == 200
    assert renewed.json()["renewals"] == 1
    assert (await world.client.post(f"{SOC}/{world.id('dana')}/renew")).status_code == 400
    async with world.sessions() as session:
        await session.execute(
            update(StoplistEntry).values(expires_at=utcnow() - timedelta(seconds=1))
        )
        await session.commit()
    assert (await send(world, "bob"))["status"] == "approved", "an expired entry protects nobody"
    assert await listed(world) == []
    assert [e["state"] for e in await listed(world, "expired")] == ["expired"]
    gone = await world.client.post(f"{SOC}/{world.id('dana')}/renew", headers=ALICE)
    assert gone.status_code == 409
    again = await feed(world, "dana", "soc_officer", "officer:bob")
    await approve(world, again, ALICE)
    assert (await send(world, "victim"))["status"] == "cooling_off"
    removed = await world.client.post(
        f"{SOC}/{world.id('dana')}/remove", json={"note": "False alarm"}, headers=BOB
    )
    assert removed.json()["state"] == "removed"
    assert (await send(world, "scammer"))["status"] == "approved"
    async with world.sessions() as session:
        events = [
            r.record["data"].get("event")
            for r in await session.scalars(select(AuditChain).order_by(AuditChain.seq))
            if r.record["source"] == "stoplist"
        ]
    for expected in ("ENTRY_ACTIVATED", "ENTRY_RENEWED", "ENTRY_EXPIRED", "ENTRY_REMOVED"):
        assert expected in events
    assert (await world.client.get(f"{API}/audit/verify")).json()["ok"] is True


async def test_stoplist_alone_holds_but_never_blocks(world: World) -> None:
    enable(world)
    await approve(world, await feed(world, "dana", "soc_officer", "officer:alice"))
    big = await world.evaluate("alice", "dana", 20_000, occurred_at=DAY.isoformat())
    assert big["status"] == "cooling_off"
    assert big["risk_score"] < 75
