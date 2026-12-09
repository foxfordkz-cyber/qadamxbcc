"""Remote-control decoy: the watcher sees a receipt, the money stays, SOC gets the case."""

import uuid
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.integrations.cases.hold_case import case_key
from app.integrations.cases.models import FraudCase
from app.models import Transaction, TransactionStatus
from app.models.governance import SocApproval, StoplistReport
from app.services import remote_decoy, stoplist
from tests.test_api import API, World
from tests.test_api import world as world
from tests.test_mobile_gateway import OTHER, OWNER, login
from tests.test_mobile_gateway import mobile_world as mobile_world

LIVE = {"remote_access_apps": ["rustdesk"], "screen_share_active": True}
OFFICER = {"X-SOC-Officer": "officer.alice"}


async def test_live_session_to_a_new_payee_shows_success_but_moves_nothing(
    world: World,
) -> None:
    data = await world.evaluate("alice", "scammer", 150_000, context=LIVE)
    assert data["status"] == "approved"
    assert data["reasons"] == []
    assert data["risk_score"] == 0
    tx_id = uuid.UUID(data["transaction_id"])
    async with world.sessions() as db:
        tx = await db.get(Transaction, tx_id)
        assert tx is not None
        assert tx.status is TransactionStatus.BLOCKED
        assert tx.duress_state == remote_decoy.STATE
        assert await db.get(FraudCase, case_key(tx_id)) is not None
        report = await db.scalar(
            select(StoplistReport).where(StoplistReport.recipient_id == world.acc["scammer"].id)
        )
        assert report is not None
        assert report.source == remote_decoy.SOURCE
        proposal = await db.scalar(
            select(SocApproval).where(
                SocApproval.kind == stoplist.KIND,
                SocApproval.subject_id == world.acc["scammer"].id,
            )
        )
        assert proposal is not None
        assert proposal.state == "pending_approval"
    # A re-read during the session still shows the ordinary success.
    shown = (await world.client.get(f"{API}/transfers/{tx_id}")).json()
    assert shown["status"] == "approved"
    # SOC sees the proposed stop-list entry and the case.
    approvals = (await world.client.get(f"{API}/soc/approvals", headers=OFFICER)).json()
    assert any(
        a["kind"] == stoplist.KIND and a["subject_id"] == world.id("scammer") for a in approvals
    )


async def test_known_payee_or_no_live_session_is_not_a_decoy(world: World) -> None:
    installed_only = await world.evaluate(
        "alice", "dana", 5_000, context={"remote_access_apps": ["anydesk"]}
    )
    async with world.sessions() as db:
        tx = await db.get(Transaction, uuid.UUID(installed_only["transaction_id"]))
        assert tx is not None
        assert tx.duress_state is None
    await world.evaluate("alice", "bob", 5_000)
    known = await world.evaluate("alice", "bob", 5_000, context=LIVE)
    async with world.sessions() as db:
        tx = await db.get(Transaction, uuid.UUID(known["transaction_id"]))
        assert tx is not None
        assert tx.duress_state is None


async def test_reveal_is_once_and_then_the_truth_is_shown(world: World) -> None:
    data = await world.evaluate("alice", "scammer", 90_000, context=LIVE)
    tx_id = uuid.UUID(data["transaction_id"])
    async with world.sessions() as db:
        rows = await remote_decoy.reveal(db, world.acc["alice"].id)
        assert [r.id for r in rows] == [tx_id]
        assert await remote_decoy.reveal(db, world.acc["alice"].id) == []
    shown = (await world.client.get(f"{API}/transfers/{tx_id}")).json()
    assert shown["status"] == "blocked"
    assert "REMOTE_CONTROL_DECOY" in {r["code"] for r in shown["reasons"]}


async def test_mobile_receipt_balance_unchanged_and_calm_explanation(
    mobile_world: tuple[AsyncClient, Any],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, _ = mobile_world
    headers = await login(client)
    balance = (await client.get("/mobile/v1/account", headers=headers)).json()["balance"]
    nothing = await client.post("/mobile/v1/protection/remote-session/ended", headers=headers)
    assert nothing.json() == {"revealed": [], "message_kk": None, "message_ru": None}
    body: dict[str, Any] = {
        "request_id": str(uuid.uuid4()),
        "recipient_id": str(OTHER),
        "amount": "120000",
        "context": LIVE,
    }
    sent = await client.post("/mobile/v1/api/transfers/evaluate", headers=headers, json=body)
    assert sent.status_code == 200, sent.text
    assert sent.json()["status"] == "approved"
    tx_id = sent.json()["transaction_id"]
    assert (await client.get("/mobile/v1/account", headers=headers)).json()["balance"] == balance
    ledger = (await client.get("/mobile/v1/wallet/operations", headers=headers)).json()["items"]
    assert [(r["transaction_id"], r["status"]) for r in ledger] == [(tx_id, "approved")]
    ended = await client.post("/mobile/v1/protection/remote-session/ended", headers=headers)
    out = ended.json()
    assert [r["transaction_id"] for r in out["revealed"]] == [tx_id]
    assert out["revealed"][0]["amount"] == "120000.00"
    assert "Деньги с вашего счёта не ушли" in out["message_ru"]
    assert "ақша шыққан жоқ" in out["message_kk"]
    assert (await client.get("/mobile/v1/account", headers=headers)).json()["balance"] == balance
    async with session_factory() as db:
        tx = await db.get(Transaction, uuid.UUID(tx_id))
        assert tx is not None
        assert tx.sender_id == OWNER
        assert tx.status is TransactionStatus.BLOCKED
        assert tx.duress_state == remote_decoy.REVEALED


async def test_watcher_sees_no_case_on_the_client_screen(
    mobile_world: tuple[AsyncClient, Any],
) -> None:
    client, _ = mobile_world
    headers = await login(client)
    body: dict[str, Any] = {
        "request_id": str(uuid.uuid4()),
        "recipient_id": str(OTHER),
        "amount": "80000",
        "context": LIVE,
    }
    tx_id = (
        await client.post("/mobile/v1/api/transfers/evaluate", headers=headers, json=body)
    ).json()["transaction_id"]
    packet = (await client.get(f"/mobile/v1/protection/{tx_id}/packet", headers=headers)).json()
    assert "report_created" not in str(packet)
    reports = await client.get("/mobile/v1/api/integrations/guardian/reports", headers=headers)
    assert reports.status_code == 200, reports.text
    assert reports.json() == []
    await client.post("/mobile/v1/protection/remote-session/ended", headers=headers)
    reports = await client.get("/mobile/v1/api/integrations/guardian/reports", headers=headers)
    assert len(reports.json()) == 1
