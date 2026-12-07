"""Verifiable client receipts for paused, cancelled, blocked and released transfers."""

import re
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.types import ASGIApp

from app.db.base import utcnow
from app.mobile_gateway.jury_rooms import ROOM_COOKIE, create_jury_app
from app.models import Transaction
from app.models.governance import AuditChain, TransferReceipt
from app.services import audit_chain
from app.services.transfer_receipts import PublicCheck, Statement, verify_signature
from tests.test_mobile_gateway import ADMIN_CODE, OTHER, login
from tests.test_mobile_gateway import mobile_world as mobile_world

API = "/mobile/v1/api/transfers"
CLEAN = {
    "caller_claims_bank_or_police": False,
    "asked_to_move_to_safe_account": False,
    "asked_to_keep_secret_or_install_app": False,
    "initiated_by_customer": True,
    "knows_recipient_personally": True,
}
PUBLIC_FIELDS = {"status", "decision", "outcome", "date", "amount_band", "record"}
World = tuple[AsyncClient, Any]


async def held(client: AsyncClient, auth: dict[str, str]) -> dict[str, Any]:
    response = await client.post(
        f"{API}/evaluate",
        headers=auth,
        json={
            "request_id": str(uuid.uuid4()),
            "recipient_id": str(OTHER),
            "amount": "900000",
            "context": {"active_call": True, "from_deposit": True, "is_new_recipient": True},
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "cooling_off"
    return dict(response.json())


async def receipt(client: AsyncClient, auth: dict[str, str], txid: str) -> dict[str, Any]:
    response = await client.get(f"/mobile/v1/wallet/transfers/{txid}/receipt", headers=auth)
    assert response.status_code == 200, response.text
    body = dict(response.json())
    assert verify_signature(
        body["public_key"], Statement.model_validate(body["receipt"]), body["signature"]
    )
    return body


def token(body: dict[str, Any]) -> str:
    match = re.fullmatch(r"/r/([A-Za-z0-9_-]{22}\.[0-9a-f]{12})", body["check_path"])
    assert match, body["check_path"]
    return match[1]


async def public(client: AsyncClient, value: str) -> dict[str, Any]:
    response = await client.get(f"/mobile/v1/receipts/{value}")
    assert response.status_code == 200, response.text
    return dict(response.json())


async def test_held_then_cancelled_receipt_is_signed_chained_and_checked_publicly(
    mobile_world: World, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    client, _ = mobile_world
    auth = await login(client)
    tx = await held(client, auth)
    txid = tx["transaction_id"]

    first = await receipt(client, auth, txid)
    statement = first["receipt"]
    assert statement["operation"] == txid
    assert (statement["decision"], statement["outcome"], statement["actor"]) == (
        "hold",
        "held",
        "bank",
    )
    assert statement["amount"] == "900000.00"
    assert statement["resolution_code"] is None
    assert {r["code"] for r in first["reasons"]} == {r["code"] for r in tx["reasons"]}
    assert all(r["reason_kk"] and r["reason_ru"] for r in first["reasons"])
    # Recipient exactly as the transfer detail shows it; never in the signed statement.
    assert first["recipient"] == {
        "display_name": tx["recipient"]["display_name"],
        "iban_masked": tx["recipient"]["iban_masked"],
    }
    assert "Synthetic" not in str(statement)
    assert first["record_short"] == statement["record"][:12].upper()
    held_token = token(first)
    # Reading again reuses the stored signature.
    assert (await receipt(client, auth, txid))["signature"] == first["signature"]

    check = await public(client, held_token)
    assert check == {
        "status": "genuine",
        "decision": "hold",
        "outcome": "held",
        "date": check["date"],
        "amount_band": "200k_1m",
        "record": first["record_short"],
    }
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", check["date"])

    cancelled = await client.post(f"{API}/{txid}/cancel", headers=auth, json={})
    assert cancelled.json()["status"] == "cancelled"
    final = await receipt(client, auth, txid)
    statement = final["receipt"]
    assert (statement["outcome"], statement["actor"], statement["resolution_code"]) == (
        "cancelled",
        "client",
        "CUSTOMER_CANCELLED",
    )
    assert final["resolution"]["code"] == "CUSTOMER_CANCELLED"
    assert final["resolution"]["reason_ru"] == "Клиент отменил перевод. Средства не отправлены."
    assert final["record_short"] != first["record_short"]
    assert token(final).split(".")[0] == held_token.split(".")[0]

    # The earlier (held) receipt still checks out and reports how the pause ended.
    for value in (held_token, token(final)):
        answer = await public(client, value)
        assert set(answer) == PUBLIC_FIELDS
        assert (answer["status"], answer["outcome"]) == ("genuine", "cancelled")
        assert answer["record"] == final["record_short"]
        text = str(answer)
        for private in (txid, "900000", "Synthetic", tx["recipient"]["iban_masked"]):
            assert private not in text

    for lang, heading in (("ru", "Квитанция подлинная"), ("kk", "Түбіртек түпнұсқа")):
        page = await client.get(f"/r/{held_token}?lang={lang}")
        assert page.status_code == 200
        assert heading in page.text
        assert f'lang="{lang}"' in page.text
        assert "ҚАЗ" in page.text
        assert "РУС" in page.text
        assert "script" not in page.text
        assert "default-src 'none'" in page.headers["content-security-policy"]
        for private in (txid, "900 000", "900000", "Synthetic"):
            assert private not in page.text

    async with session_factory() as session:
        assert (await audit_chain.verify(session)).ok
        rows = list(await session.scalars(select(AuditChain).order_by(AuditChain.seq)))
        mine = [r.record for r in rows if r.record["ref_id"] == txid]
        assert [r["source"] for r in mine] == ["transfer_decision", "transfer_resolution"]
        for record in mine:
            assert set(record["data"]) <= {
                "receipt",
                "decision",
                "amount",
                "currency",
                "decided_at",
                "reasons",
                "outcome",
                "actor",
                "code",
                "resolved_at",
            }


async def test_released_after_pause_names_the_client_as_the_actor(
    mobile_world: World, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    client, _ = mobile_world
    auth = await login(client)
    tx = await held(client, auth)
    txid = tx["transaction_id"]
    async with session_factory() as session:
        await session.execute(
            update(Transaction)
            .where(Transaction.id == uuid.UUID(txid))
            .values(cooling_until=utcnow() - timedelta(seconds=1))
        )
        await session.commit()
    released = await client.post(
        f"{API}/{txid}/resolve-cooling", headers=auth, json={"answers": CLEAN}
    )
    assert released.status_code == 200, released.text
    assert released.json()["status"] == "approved"
    body = await receipt(client, auth, txid)
    statement = body["receipt"]
    assert (statement["decision"], statement["outcome"], statement["actor"]) == (
        "hold",
        "released",
        "client",
    )
    assert statement["resolution_code"] == "QUESTIONNAIRE_PASSED"
    assert statement["resolved_at"]
    check = await public(client, token(body))
    assert (check["status"], check["decision"], check["outcome"]) == ("genuine", "hold", "released")


async def test_any_changed_field_or_record_fails_verification(
    mobile_world: World, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    client, _ = mobile_world
    auth = await login(client)
    tx = await held(client, auth)
    body = await receipt(client, auth, tx["transaction_id"])
    original = Statement.model_validate(body["receipt"])
    changes: dict[str, Any] = {
        "amount": "90000.00",
        "decision": "block",
        "outcome": "released",
        "actor": "officer",
        "reasons": [],
        "decided_at": "2026-01-01T00:00:00+00:00",
        "record": "0" * 64,
        "code": "A" * 22,
        "operation": uuid.uuid4(),
        "resolution_code": "QUESTIONNAIRE_PASSED",
    }
    for field, value in changes.items():
        forged = original.model_copy(update={field: value})
        assert not verify_signature(body["public_key"], forged, body["signature"]), field
    assert not verify_signature(body["public_key"], original, "00" * 64)

    value = token(body)
    code, short = value.split(".")
    assert (await public(client, f"{code}.{'0' * 12}"))["status"] == "altered"
    assert (await public(client, f"{'B' * 22}.{short}"))["status"] == "not_found"
    assert (await public(client, "not-a-receipt"))["status"] == "not_found"

    async with session_factory() as session:
        row = await session.scalar(select(TransferReceipt).where(TransferReceipt.code == code))
        assert row
        chained = await session.scalar(
            select(AuditChain).where(AuditChain.hash == row.decision_hash)
        )
        assert chained
        intact_record, seq = dict(chained.record), chained.seq
        edited = {**intact_record, "data": {**intact_record["data"], "amount": "9000.00"}}
        await session.execute(update(AuditChain).where(AuditChain.seq == seq).values(record=edited))
        await session.commit()
    assert set(await public(client, value)) == PUBLIC_FIELDS
    assert (await public(client, value)) == {
        "status": "altered",
        "decision": None,
        "outcome": None,
        "date": None,
        "amount_band": None,
        "record": None,
    }
    tampered = await client.get(
        f"/mobile/v1/wallet/transfers/{tx['transaction_id']}/receipt", headers=auth
    )
    assert tampered.status_code == 409
    page = await client.get(f"/r/{value}?lang=ru")
    assert "Квитанция не подтверждена" in page.text
    assert 'href="tel:505"' in page.text

    async with session_factory() as session:
        await session.execute(
            update(AuditChain).where(AuditChain.seq == seq).values(record=intact_record)
        )
        await session.execute(
            update(TransferReceipt).where(TransferReceipt.code == code).values(signature="11" * 64)
        )
        await session.commit()
    assert (await public(client, value))["status"] == "altered"
    async with session_factory() as session:
        await session.execute(
            update(TransferReceipt)
            .where(TransferReceipt.code == code)
            .values(signature=body["signature"])
        )
        await session.commit()
    assert (await public(client, value))["status"] == "genuine"


async def test_only_the_paying_client_reads_a_receipt(
    mobile_world: World, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    client, _ = mobile_world
    auth = await login(client)
    tx = await held(client, auth)
    path = f"/mobile/v1/wallet/transfers/{tx['transaction_id']}/receipt"
    assert (await client.get(path)).status_code == 401
    assert (await client.get(path, headers=await login(client, ADMIN_CODE))).status_code == 403
    missing = f"/mobile/v1/wallet/transfers/{uuid.uuid4()}/receipt"
    assert (await client.get(missing, headers=auth)).status_code == 404
    async with session_factory() as session:
        # The same decision, now owned by another client.
        await session.execute(
            update(Transaction)
            .where(Transaction.id == uuid.UUID(tx["transaction_id"]))
            .values(sender_id=OTHER)
        )
        await session.commit()
    foreign = await client.get(path, headers=auth)
    assert foreign.status_code == 404
    assert tx["transaction_id"] not in foreign.text


async def test_duress_and_unpaused_transfers_have_no_receipt(
    mobile_world: World, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    client, _ = mobile_world
    auth = await login(client)
    small = await client.post(
        f"{API}/evaluate",
        headers=auth,
        json={"request_id": str(uuid.uuid4()), "recipient_id": str(OTHER), "amount": "500"},
    )
    assert small.json()["status"] == "approved"
    ordinary = f"/mobile/v1/wallet/transfers/{small.json()['transaction_id']}/receipt"
    assert (await client.get(ordinary, headers=auth)).status_code == 404
    tx = await held(client, auth)
    async with session_factory() as session:
        # A silent duress hold must read as an ordinary payment.
        await session.execute(
            update(Transaction)
            .where(Transaction.id == uuid.UUID(tx["transaction_id"]))
            .values(duress_state="held")
        )
        await session.commit()
    path = f"/mobile/v1/wallet/transfers/{tx['transaction_id']}/receipt"
    assert (await client.get(path, headers=auth)).status_code == 404


async def test_public_check_is_rate_limited_per_address(mobile_world: World) -> None:
    client, _ = mobile_world
    for _ in range(30):
        assert (await client.get("/mobile/v1/receipts/unknown")).status_code == 200
    limited = await client.get("/mobile/v1/receipts/unknown")
    assert limited.status_code == 429
    assert limited.headers["Retry-After"] == "60"
    page = await client.get("/r/unknown?lang=kk")
    assert page.status_code == 429
    assert "Тексеру тым жиі" in page.text


async def test_jury_router_finds_the_room_without_a_cookie_and_keeps_rooms_idle() -> None:
    answers = {2: PublicCheck(status="genuine", decision="hold", outcome="held")}

    @asynccontextmanager
    async def factory(slot: int) -> AsyncIterator[ASGIApp]:
        wallet = FastAPI()

        async def check(value: str) -> PublicCheck:
            return answers.get(slot, PublicCheck(status="not_found"))

        wallet.state.check_receipt = check
        yield wallet

    app = create_jury_app(factory)
    transport = ASGITransport(app=app)
    origin = {"Origin": "https://jury.test"}
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="https://jury.test") as first,
        AsyncClient(transport=transport, base_url="https://jury.test") as second,
        AsyncClient(transport=transport, base_url="https://jury.test") as phone,
    ):
        for browser in (first, second):
            assert (await browser.post("/jury/start", headers=origin)).status_code == 303
            assert browser.cookies.get(ROOM_COOKIE)
        page = await phone.get("/r/anything?lang=ru")
        assert page.status_code == 200
        assert "Квитанция подлинная" in page.text
        assert (await phone.get("/mobile/v1/receipts/anything")).json()["status"] == "genuine"
        answers.clear()
        assert (await phone.get("/mobile/v1/receipts/anything")).json() == {
            "status": "not_found",
            "decision": None,
            "outcome": None,
            "date": None,
            "amount_band": None,
            "record": None,
        }
        for _ in range(27):
            await phone.get("/mobile/v1/receipts/anything")
        assert (await phone.get("/mobile/v1/receipts/anything")).status_code == 429


async def test_chain_prefix_check_stops_at_the_requested_record(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        for n in range(3):
            await audit_chain.append(session, "test", None, {"n": n})
        await session.commit()
        rows = list(await session.scalars(select(AuditChain).order_by(AuditChain.seq)))
        assert await audit_chain.intact_through(session, rows[1].seq)
        await session.execute(
            update(AuditChain).where(AuditChain.seq == rows[2].seq).values(record={"n": 9})
        )
        await session.commit()
        assert await audit_chain.intact_through(session, rows[1].seq)
        assert not await audit_chain.intact_through(session, rows[2].seq)
        assert not await audit_chain.intact_through(session, rows[2].seq + 1)
