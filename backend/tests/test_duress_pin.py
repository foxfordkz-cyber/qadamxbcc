"""Duress PIN: identical client view, silent hold, SOC incident, quiet alert, auto-return."""

import hmac
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.base import utcnow
from app.integrations.cases.models import FraudCase
from app.integrations.cases.schemas import CaseOut
from app.integrations.config import IntegrationSettings
from app.integrations.models import ContactNotification, IntegrationAudit
from app.integrations.telegram.fake_adapter import FakeTelegramAdapter
from app.integrations.telegram.worker import deliver_one
from app.models import Account, Transaction, TransactionStatus
from app.models.duress import DuressPin
from app.services import duress, duress_pin
from app.services.demo_funds import posted_balance
from tests.test_mobile_gateway import ADMIN_CODE, OTHER, OWNER, login
from tests.test_mobile_gateway import mobile_world as mobile_world
from tests.test_second_confirmation import contact

API = "/mobile/v1/api/transfers"
PIN = "/mobile/v1/protection/pin"
NORMAL, DURESS = "4821", "1357"
VOLATILE = {"transaction_id", "created_at", "updated_at", "latency_ms", "server_time"}


@pytest.fixture
async def duress_world(
    mobile_world: tuple[AsyncClient, Any],
    session_factory: async_sessionmaker[AsyncSession],
) -> tuple[AsyncClient, dict[str, str]]:
    client, _ = mobile_world
    async with session_factory() as db:
        owner = await db.get(Account, OWNER)
        assert owner
        owner.avg_tx_amount = Decimal("200000")
        db.add(contact(OWNER, "510001"))
        await db.commit()
    auth = await login(client)
    done = await client.put(PIN, headers=auth, json={"pin": NORMAL, "duress_pin": DURESS})
    assert done.status_code == 200, done.text
    return client, auth


async def pay(
    client: AsyncClient, auth: dict[str, str], pin: str | None, amount: str = "10000"
) -> Any:
    body: dict[str, Any] = {
        "request_id": str(uuid.uuid4()),
        "recipient_id": str(OTHER),
        "amount": amount,
        "occurred_at": "2026-12-01T07:00:00Z",
        "context": {"is_new_recipient": False},
    }
    if pin is not None:
        body["pin"] = pin
    return await client.post(API + "/evaluate", headers=auth, json=body)


def shape(value: Any) -> Any:
    """Keys and JSON types only, so two responses can be compared without their values."""
    if isinstance(value, dict):
        return {k: shape(v) for k, v in value.items() if k not in VOLATILE}
    if isinstance(value, list):
        return sorted({repr(shape(v)) for v in value})
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int | float):
        return "number"
    return type(value).__name__ if value is not None else "null"


async def tx_row(factory: async_sessionmaker[AsyncSession], tx_id: str) -> Transaction:
    async with factory() as db:
        row = await db.get(Transaction, uuid.UUID(tx_id))
        assert row
        return row


# ------------------------------------------------------------------ PIN handling
async def test_pin_setup_and_confirmation_rules(
    duress_world: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, auth = duress_world
    assert (await client.get(PIN, headers=auth)).json() == {"configured": True}
    same = await client.put(PIN, headers=auth, json={"pin": NORMAL, "duress_pin": NORMAL})
    assert same.status_code == 422
    for bad in ("12", "abcd", "123456789"):
        assert (
            await client.put(PIN, headers=auth, json={"pin": bad, "duress_pin": DURESS})
        ).status_code == 422
    admin = await login(client, ADMIN_CODE)
    assert (await client.get(PIN, headers=admin)).status_code == 403
    missing = await pay(client, auth, None)
    assert missing.status_code == 422
    # The gateway reports core errors by status only: 422 = PIN needed, 403 = wrong, 429 = locked.
    wrong = await pay(client, auth, "0000")
    assert wrong.status_code == 403
    assert (await pay(client, auth, NORMAL)).status_code == 200


async def test_wrong_pins_lock_but_the_duress_pin_never_counts_as_a_failure(
    duress_world: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, auth = duress_world
    for _ in range(duress_pin.LOCK_AFTER - 1):
        assert (await pay(client, auth, "0000")).status_code == 403
    assert (await pay(client, auth, DURESS)).status_code == 200  # resets the counter
    for _ in range(duress_pin.LOCK_AFTER):
        assert (await pay(client, auth, "0000")).status_code == 403
    locked = await pay(client, auth, NORMAL)
    assert locked.status_code == 429


async def test_pin_is_never_stored_or_echoed(
    duress_world: tuple[AsyncClient, dict[str, str]],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, auth = duress_world
    response = await pay(client, auth, DURESS)
    assert DURESS not in response.text
    bad = await client.post(
        API + "/evaluate",
        headers=auth,
        json={"recipient_id": str(OTHER), "amount": "1000", "pin": "99"},
    )
    assert bad.status_code == 422
    assert "99" not in bad.text.replace("422", "")
    async with session_factory() as db:
        row = await db.get(DuressPin, OWNER)
        assert row
        assert NORMAL not in (row.normal_hash, row.duress_hash)
        assert row.normal_hash != row.duress_hash
        dump = str(
            (await db.get(Transaction, uuid.UUID(response.json()["transaction_id"]))).__dict__
        )
        assert DURESS not in dump


# ------------------------------------------------------------------ identical client view
async def test_duress_response_matches_a_normal_success(
    duress_world: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, auth = duress_world
    normal = (await pay(client, auth, NORMAL)).json()
    silent = (await pay(client, auth, DURESS)).json()
    assert normal["status"] == silent["status"] == "approved"
    assert shape(normal) == shape(silent)
    for key in (
        "headline_kk",
        "headline_ru",
        "reasons",
        "reasons_kk",
        "reasons_ru",
        "cooling_off_until",
        "context",
        "recipient",
        "amount",
        "is_new_recipient",
        "is_new_device",
    ):
        assert normal[key] == silent[key], key
    assert silent["context"]["duress"] is False
    assert "DURESS" not in str(silent)
    # Later reads and the retry replay show the same thing.
    again = (await client.get(f"{API}/{silent['transaction_id']}", headers=auth)).json()
    assert again["status"] == "approved"
    assert again["reasons"] == []
    assert "DURESS" not in str(again)
    first = await client.post(
        API + "/evaluate",
        headers=auth,
        json={
            "request_id": (rid := str(uuid.uuid4())),
            "recipient_id": str(OTHER),
            "amount": "10000",
            "pin": DURESS,
            "context": {"is_new_recipient": False},
        },
    )
    replay = await client.post(
        API + "/evaluate",
        headers=auth,
        json={
            "request_id": rid,
            "recipient_id": str(OTHER),
            "amount": "10000",
            "pin": DURESS,
            "context": {"is_new_recipient": False},
        },
    )
    assert replay.status_code == 200
    assert replay.json()["transaction_id"] == first.json()["transaction_id"]
    assert replay.json()["status"] == "approved"


async def test_client_cannot_release_or_probe_the_hold(
    duress_world: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, auth = duress_world
    normal = (await pay(client, auth, NORMAL)).json()["transaction_id"]
    silent = (await pay(client, auth, DURESS)).json()["transaction_id"]
    questionnaire = {
        "answers": {
            "call": False,
            "unknown_instructions": False,
            "urgent": False,
            "secret": False,
            "own_choice": True,
        }
    }
    for path in ("/resolve-cooling", "/cancel"):
        body = questionnaire if path == "/resolve-cooling" else {}
        a = await client.post(f"{API}/{normal}{path}", headers=auth, json=body)
        b = await client.post(f"{API}/{silent}{path}", headers=auth, json=body)
        assert (a.status_code, a.json().get("detail")) == (b.status_code, b.json().get("detail"))


# ------------------------------------------------------------------ the silent hold
async def test_money_is_held_not_paid_but_the_wallet_looks_normal(
    duress_world: tuple[AsyncClient, dict[str, str]],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, auth = duress_world
    async with session_factory() as db:
        before_sender = await posted_balance(db, OWNER)
        before_recipient = await posted_balance(db, OTHER)
    silent = (await pay(client, auth, DURESS, "25000")).json()
    async with session_factory() as db:
        assert await posted_balance(db, OWNER) == before_sender - Decimal("25000")
        assert await posted_balance(db, OTHER) == before_recipient  # nothing arrived
    row = await tx_row(session_factory, silent["transaction_id"])
    assert row.status is TransactionStatus.BLOCKED
    assert row.duress_state == "held"
    assert row.duress_return_at is not None
    assert timedelta(minutes=59) < row.duress_return_at - row.created_at <= timedelta(minutes=60)
    listing = (await client.get("/mobile/v1/wallet/operations", headers=auth)).json()["items"]
    mine = next(i for i in listing if i["transaction_id"] == silent["transaction_id"])
    assert mine["status"] == "approved"
    assert mine["direction"] == "outgoing"
    # The recipient sees nothing.
    async with session_factory() as db:
        assert await posted_balance(db, OTHER) == before_recipient


# ------------------------------------------------------------------ SOC incident and audit
async def test_soc_incident_is_urgent_and_hidden_from_the_client(
    duress_world: tuple[AsyncClient, dict[str, str]],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, auth = duress_world
    silent = (await pay(client, auth, DURESS)).json()
    tid = uuid.UUID(silent["transaction_id"])
    async with session_factory() as db:
        case = await db.get(FraudCase, uuid.uuid5(tid, "saqbol:hold-review"))
        assert case is not None
        assert case.category == "duress"
        out = CaseOut.model_validate(case)
        assert out.priority == "urgent"
        events = set(
            await db.scalars(
                select(IntegrationAudit.event).where(IntegrationAudit.owner_id == OWNER)
            )
        )
        assert "DURESS_INCIDENT_OPENED" in events
        assert "DURESS_ALERT_QUEUED" in events
    state = (await client.get(f"/mobile/v1/protection/{tid}/check", headers=auth)).json()
    assert state["review_report_id"] is None
    assert "duress" not in str(state).lower()


async def test_quiet_alert_goes_to_the_consented_contact_only(
    duress_world: tuple[AsyncClient, dict[str, str]],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, auth = duress_world
    silent = (await pay(client, auth, DURESS)).json()
    async with session_factory() as db:
        notices = list(await db.scalars(select(ContactNotification)))
    assert len(notices) == 1
    assert str(notices[0].transaction_id) == silent["transaction_id"]
    adapter = FakeTelegramAdapter()
    cfg = IntegrationSettings(enabled=True, signing_key=SecretStr("x" * 40))
    assert await deliver_one(session_factory, adapter, cfg)
    ((chat, text, _),) = adapter.messages.values()
    assert chat == 510001
    assert "Тихая тревога" in text
    # Quiet: no amount, no recipient, no PIN.
    assert "10 000" not in text
    assert DURESS not in text
    # A normal payment sends no such alert.
    await pay(client, auth, NORMAL)
    async with session_factory() as db:
        assert len(list(await db.scalars(select(ContactNotification)))) == 1


async def test_no_alert_without_a_consented_contact(
    mobile_world: tuple[AsyncClient, Any],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, _ = mobile_world
    auth = await login(client)
    await client.put(PIN, headers=auth, json={"pin": NORMAL, "duress_pin": DURESS})
    silent = (await pay(client, auth, DURESS)).json()
    async with session_factory() as db:
        assert list(await db.scalars(select(ContactNotification))) == []
        assert await db.get(
            FraudCase, uuid.uuid5(uuid.UUID(silent["transaction_id"]), "saqbol:hold-review")
        )


# ------------------------------------------------------------------ automatic return
async def test_money_returns_after_sixty_minutes(
    duress_world: tuple[AsyncClient, dict[str, str]],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, auth = duress_world
    async with session_factory() as db:
        start = await posted_balance(db, OWNER)
    silent = (await pay(client, auth, DURESS, "40000")).json()
    tid = silent["transaction_id"]
    # Not yet due: the monitor leaves it alone.
    assert await duress.return_due(session_factory) == 0
    async with session_factory() as db:
        assert await posted_balance(db, OWNER) == start - Decimal("40000")
    async with session_factory() as db:
        row = await db.get(Transaction, uuid.UUID(tid))
        assert row
        row.duress_return_at = utcnow() - timedelta(seconds=1)
        await db.commit()
    assert await duress.return_due(session_factory) == 1
    assert await duress.return_due(session_factory) == 0  # idempotent
    row = await tx_row(session_factory, tid)
    assert row.status is TransactionStatus.CANCELLED
    assert row.duress_state == "returned"
    async with session_factory() as db:
        assert await posted_balance(db, OWNER) == start
        events = set(
            await db.scalars(
                select(IntegrationAudit.event).where(IntegrationAudit.owner_id == OWNER)
            )
        )
        assert "DURESS_AUTO_RETURNED" in events
    after = (await client.get(f"{API}/{tid}", headers=auth)).json()
    assert after["status"] == "cancelled"
    assert "DURESS" not in str(after)


async def test_officer_can_return_the_money_early(
    duress_world: tuple[AsyncClient, dict[str, str]],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, auth = duress_world
    tid = (await pay(client, auth, DURESS)).json()["transaction_id"]
    async with session_factory() as db:
        assert await duress.return_now(db, uuid.UUID(tid), event="DURESS_OFFICER_RETURNED")
    async with session_factory() as db:
        assert not await duress.return_now(db, uuid.UUID(tid), event="DURESS_OFFICER_RETURNED")
    row = await tx_row(session_factory, tid)
    assert row.duress_state == "returned"
    assert row.status is TransactionStatus.CANCELLED


# ------------------------------------------------------------------ constant-time check
@pytest.mark.parametrize("typed", [NORMAL, DURESS, "0000"])
async def test_both_hashes_are_always_compared(
    duress_world: tuple[AsyncClient, dict[str, str]],
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
    typed: str,
) -> None:
    calls: list[int] = []
    real = hmac.compare_digest

    def counting(a: Any, b: Any) -> bool:
        calls.append(1)
        return bool(real(a, b))

    monkeypatch.setattr(hmac, "compare_digest", counting)
    async with session_factory() as db:
        try:
            await duress_pin.verify(db, OWNER, typed)
        except duress_pin.PinInvalidError:
            assert typed == "0000"
    assert len(calls) == 2  # normal and duress are both compared, whichever was typed


async def test_im_safe_appears_only_after_the_normal_pin_and_reaches_soc(
    duress_world: tuple[AsyncClient, dict[str, str]],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, auth = duress_world
    held = (await pay(client, auth, DURESS)).json()
    tid = held["transaction_id"]
    unlock = PIN + "/unlock"
    # Wrong PIN: refused like a transfer.
    assert (await client.post(unlock, headers=auth, json={"pin": "0000"})).status_code == 403
    under_pressure = (await client.post(unlock, headers=auth, json={"pin": DURESS})).json()
    normal = (await client.post(unlock, headers=auth, json={"pin": NORMAL})).json()
    # Same shape; only the normal PIN lists what may be marked safe.
    assert shape(under_pressure) == shape({**normal, "safe_check": []})
    assert under_pressure == {"unlocked": True, "safe_check": []}
    assert normal["safe_check"] == [tid]
    # A duress PIN on "I'm safe" answers the same and does not mark anything.
    pressured = await client.post(
        PIN.replace("/pin", "/safe"), headers=auth, json={"pin": DURESS, "transaction_id": tid}
    )
    assert pressured.json() == {"received": True}
    soc = await client.get("/mobile/v1/api/soc/duress", headers=await login(client, ADMIN_CODE))
    if soc.status_code == 200:
        assert [i["client_safe_at"] for i in soc.json()["items"]] == [None]
    safe = await client.post(
        PIN.replace("/pin", "/safe"), headers=auth, json={"pin": NORMAL, "transaction_id": tid}
    )
    assert safe.json() == {"received": True}
    again = (await client.post(unlock, headers=auth, json={"pin": NORMAL})).json()
    assert again["safe_check"] == []
    async with session_factory() as db:
        events = list(
            await db.scalars(
                select(IntegrationAudit.event).where(
                    IntegrationAudit.resource_id == uuid.UUID(tid),
                    IntegrationAudit.event.in_(("DURESS_CLIENT_SAFE", "DURESS_PIN_AGAIN")),
                )
            )
        )
        assert sorted(events) == ["DURESS_CLIENT_SAFE", "DURESS_PIN_AGAIN", "DURESS_PIN_AGAIN"]
        row = await db.get(Transaction, uuid.UUID(tid))
        assert row
        assert row.duress_state == "held"
