"""Loan, remote-access and own-rule signals; 24 h relax delay; credit lock."""

import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.base import utcnow
from app.models import Account
from app.models.client_rules import SyntheticLoan
from app.services import client_rules
from tests.test_mobile_gateway import ADMIN_CODE, OTHER, OWNER, login
from tests.test_mobile_gateway import mobile_world as mobile_world

API = "/mobile/v1/api/transfers"
RULES = "/mobile/v1/protection/rules"
LOCK = "/mobile/v1/protection/credit-lock"
LOANS = "/mobile/v1/credit/loans"
NOON = "2026-12-01T07:00:00Z"  # 12:00 in Astana
NIGHT = "2026-12-01T21:00:00Z"  # 02:00 in Astana


@pytest.fixture
async def client_auth(
    mobile_world: tuple[AsyncClient, Any],
    session_factory: async_sessionmaker[AsyncSession],
) -> tuple[AsyncClient, dict[str, str]]:
    client, _ = mobile_world
    async with session_factory() as db:
        owner = await db.get(Account, OWNER)
        assert owner
        owner.avg_tx_amount = Decimal("200000")  # a 150 000 transfer is not an amount spike
        await db.commit()
    return client, await login(client)


async def evaluate(
    client: AsyncClient,
    auth: dict[str, str],
    amount: str = "150000",
    *,
    new_recipient: bool = False,
    at: str = NOON,
    **context: Any,
) -> dict[str, Any]:
    response = await client.post(
        API + "/evaluate",
        headers=auth,
        json={
            "request_id": str(uuid.uuid4()),
            "recipient_id": str(OTHER),
            "amount": amount,
            "occurred_at": at,
            "context": {"is_new_recipient": new_recipient, **context},
        },
    )
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()
    return data


def delta(tx: dict[str, Any], code: str) -> int | None:
    found = [r["score_delta"] for r in tx["reasons"] if r["code"] == code]
    return found[0] if found else None


async def loan(client: AsyncClient, auth: dict[str, str], amount: str = "500000") -> Any:
    return await client.post(
        LOANS, headers=auth, json={"kind": "consumer_loan", "amount_kzt": amount}
    )


# ------------------------------------------------------------------ LOAN_LAST_24H
async def test_loan_in_last_24h_before_large_transfer(
    client_auth: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, auth = client_auth
    assert delta(await evaluate(client, auth), "LOAN_LAST_24H") is None
    assert (await loan(client, auth)).status_code == 201
    tx = await evaluate(client, auth)
    assert delta(tx, "LOAN_LAST_24H") == 25
    reason = next(r for r in tx["reasons"] if r["code"] == "LOAN_LAST_24H")
    assert "500\u00a0000" in reason["reason_ru"]
    assert "500\u00a0000" in reason["reason_kk"]
    # A small transfer is not the "take a loan and send it" script.
    assert delta(await evaluate(client, auth, "50000"), "LOAN_LAST_24H") is None


async def test_old_loan_does_not_count(
    client_auth: tuple[AsyncClient, dict[str, str]],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, auth = client_auth
    async with session_factory() as db:
        db.add(
            SyntheticLoan(
                owner_id=OWNER,
                kind="consumer_loan",
                amount_kzt=Decimal("500000"),
                created_at=utcnow() - timedelta(hours=25),
            )
        )
        await db.commit()
    assert delta(await evaluate(client, auth), "LOAN_LAST_24H") is None


# ------------------------------------------------------------------ REMOTE_ACCESS_APP
async def test_remote_access_app_and_screen_share(
    client_auth: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, auth = client_auth
    assert delta(await evaluate(client, auth), "REMOTE_ACCESS_APP") is None
    installed = await evaluate(client, auth, remote_access_apps=["anydesk", "rustdesk"])
    assert delta(installed, "REMOTE_ACCESS_APP") == 30
    # 30 alone is below the hold line (40); other rules may add to it.
    assert installed["risk_score"] >= 30
    shared = await evaluate(client, auth, screen_share_active=True)
    assert delta(shared, "REMOTE_ACCESS_APP") == 40
    assert shared["status"] == "cooling_off"
    reason = next(r for r in shared["reasons"] if r["code"] == "REMOTE_ACCESS_APP")
    assert reason["reason_kk"]
    assert reason["reason_ru"]


async def test_unknown_remote_app_name_is_refused(
    client_auth: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, auth = client_auth
    response = await client.post(
        API + "/evaluate",
        headers=auth,
        json={
            "recipient_id": str(OTHER),
            "amount": "1000",
            "context": {"remote_access_apps": ["notepad"]},
        },
    )
    assert response.status_code == 422


# ------------------------------------------------------------------ CLIENT_RULE_BREACH
async def test_rule_max_amount_to_new_recipient(
    client_auth: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, auth = client_auth
    assert (
        await client.post(RULES, headers=auth, json={"max_new_recipient_kzt": "50000"})
    ).status_code == 200
    breach = await evaluate(client, auth, new_recipient=True)
    assert delta(breach, "CLIENT_RULE_BREACH") == 40
    assert breach["status"] == "cooling_off"
    # The rule is about new recipients and about the amount.
    assert delta(await evaluate(client, auth, new_recipient=False), "CLIENT_RULE_BREACH") is None
    assert (
        delta(await evaluate(client, auth, "40000", new_recipient=True), "CLIENT_RULE_BREACH")
        is None
    )


async def test_rule_night_transfers_off(
    client_auth: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, auth = client_auth
    assert delta(await evaluate(client, auth, at=NIGHT), "CLIENT_RULE_BREACH") is None
    assert (
        await client.post(RULES, headers=auth, json={"night_transfers_off": True})
    ).status_code == 200
    night = await evaluate(client, auth, at=NIGHT)
    assert delta(night, "CLIENT_RULE_BREACH") == 40
    assert night["status"] == "cooling_off"
    assert delta(await evaluate(client, auth, at=NOON), "CLIENT_RULE_BREACH") is None


# ------------------------------------------------------------------ 24 h relax delay
async def test_tightening_is_instant_and_relaxing_waits_24h(
    client_auth: tuple[AsyncClient, dict[str, str]],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, auth = client_auth
    first = (
        await client.post(
            RULES,
            headers=auth,
            json={"max_new_recipient_kzt": "50000", "night_transfers_off": True},
        )
    ).json()
    assert first["max_new_recipient_kzt"] == "50000.00"
    assert first["night_transfers_off"] is True
    assert first["pending"] == []
    # Tighter: immediate.
    tighter = (
        await client.post(RULES, headers=auth, json={"max_new_recipient_kzt": "20000"})
    ).json()
    assert tighter["max_new_recipient_kzt"] == "20000.00"
    # Looser limit, and night transfers back on: accepted, not in force.
    relaxed = (
        await client.post(
            RULES,
            headers=auth,
            json={"max_new_recipient_kzt": "900000", "night_transfers_off": False},
        )
    ).json()
    assert relaxed["max_new_recipient_kzt"] == "20000.00"
    assert relaxed["night_transfers_off"] is True
    assert {p["field"] for p in relaxed["pending"]} == {
        "max_new_recipient_kzt",
        "night_transfers_off",
    }
    # Removing the limit is a relaxation too.
    removed = (await client.post(RULES, headers=auth, json={"max_new_recipient_kzt": None})).json()
    assert removed["max_new_recipient_kzt"] == "20000.00"
    # The old rule keeps scoring until the delay is over.
    assert delta(await evaluate(client, auth, at=NIGHT), "CLIENT_RULE_BREACH") == 40
    async with session_factory() as db:
        before = await client_rules.current(db, OWNER, utcnow() + timedelta(hours=23))
        after = await client_rules.current(db, OWNER, utcnow() + timedelta(hours=25))
    assert before.max_new_recipient_kzt == Decimal("20000")
    assert before.night_transfers_off
    assert after.max_new_recipient_kzt is None
    assert after.night_transfers_off is False
    assert after.pending == {}


async def test_tightening_cancels_a_pending_relaxation(
    client_auth: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, auth = client_auth
    await client.post(RULES, headers=auth, json={"max_new_recipient_kzt": "50000"})
    pending = (
        await client.post(RULES, headers=auth, json={"max_new_recipient_kzt": "900000"})
    ).json()
    assert [p["field"] for p in pending["pending"]] == ["max_new_recipient_kzt"]
    cancelled = (
        await client.post(RULES, headers=auth, json={"max_new_recipient_kzt": "30000"})
    ).json()
    assert cancelled["pending"] == []
    assert cancelled["max_new_recipient_kzt"] == "30000.00"


async def test_rules_need_a_client_and_a_change(
    client_auth: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, auth = client_auth
    admin = await login(client, ADMIN_CODE)
    assert (await client.get(RULES, headers=admin)).status_code == 403
    assert (await client.post(RULES, headers=auth, json={})).status_code == 422
    assert (
        await client.post(RULES, headers=auth, json={"night_transfers_off": None})
    ).status_code == 422
    assert (
        await client.post(RULES, headers=auth, json={"max_new_recipient_kzt": "-5"})
    ).status_code == 422
    assert (await client.post(RULES, headers=auth, json={"surprise": 1})).status_code == 422
    assert (await client.get(RULES, headers=auth)).json()["max_new_recipient_kzt"] is None


# ------------------------------------------------------------------ credit lock
async def test_credit_lock_refuses_loans_and_unlocks_after_24h(
    client_auth: tuple[AsyncClient, dict[str, str]],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    client, auth = client_auth
    assert (await client.get(LOCK, headers=auth)).json() == {"enabled": False, "disable_at": None}
    assert (await client.post(LOCK, headers=auth, json={"action": "enable"})).json()[
        "enabled"
    ] is True
    refused = await loan(client, auth)
    assert refused.status_code == 409
    assert refused.json()["detail"] == "credit_locked"
    # Asking to turn it off starts the clock; the lock still holds.
    off = (await client.post(LOCK, headers=auth, json={"action": "disable"})).json()
    assert off["enabled"] is True
    assert off["disable_at"] is not None
    assert (await loan(client, auth)).status_code == 409
    async with session_factory() as db:
        assert (await client_rules.current(db, OWNER, utcnow() + timedelta(hours=23))).credit_lock
        later = utcnow() + timedelta(hours=25)
        assert not (await client_rules.current(db, OWNER, later)).credit_lock
        opened = await client_rules.open_loan(
            db, OWNER, kind="consumer_loan", amount_kzt=Decimal("1000"), now=later
        )
        assert opened.amount_kzt == Decimal("1000")
        await db.rollback()
    # Switching it back on cancels the pending turn-off.
    again = (await client.post(LOCK, headers=auth, json={"action": "enable"})).json()
    assert again == {"enabled": True, "disable_at": None}
    assert (await loan(client, auth)).status_code == 409
    assert (await client.get(LOANS, headers=auth)).json()["loans"] == []


async def test_loan_list_is_synthetic_and_validated(
    client_auth: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, auth = client_auth
    created = (await loan(client, auth, "250000.50")).json()
    assert created["synthetic"] is True
    assert created["kind"] == "consumer_loan"
    listing = (await client.get(LOANS, headers=auth)).json()
    assert [row["id"] for row in listing["loans"]] == [created["id"]]
    assert listing["credit_lock"]["enabled"] is False
    for body in [
        {"kind": "mortgage", "amount_kzt": "1000"},
        {"kind": "consumer_loan", "amount_kzt": "0"},
        {"kind": "consumer_loan", "amount_kzt": "1000.123"},
        {"kind": "consumer_loan"},
    ]:
        assert (await client.post(LOANS, headers=auth, json=body)).status_code == 422


async def test_remote_access_reason_reaches_the_soc_officer(
    client_auth: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, auth = client_auth
    tx = await evaluate(client, auth, remote_access_apps=["rustdesk"], screen_share_active=True)
    officer = await login(client, ADMIN_CODE)
    feed = await client.get("/mobile/v1/api/soc/feed", headers=officer)
    assert feed.status_code == 200, feed.text
    item = next(i for i in feed.json()["items"] if i["transaction_id"] == tx["transaction_id"])
    reasons = {r["code"]: r for r in item["reasons"]}
    assert "REMOTE_ACCESS_APP" in reasons
    assert "rustdesk" in reasons["REMOTE_ACCESS_APP"]["reason_ru"]
