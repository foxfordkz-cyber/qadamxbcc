"""Established recipients and recurring patterns: no needless pause, no pass for pressure.

Payroll to people paid for months, small shares to a long-active account collecting
money, and payees with a settled history stop pausing on recipient popularity alone.
A call, remote access, any other pressure signal or a complaint about the recipient
keeps the ordinary scoring, so those payments still pause.
"""

import uuid
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import fakeredis
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.kz import make_kz_iban
from app.models import Account, Transaction, TransactionStatus
from app.services import stoplist
from app.services.antifraud import (
    COLLECTION_SHARE_MAX_KZT,
    COOLING_OFF_THRESHOLD,
    ESTABLISHED_RULE,
    AntifraudEngine,
    Evaluation,
    PayeeHistory,
    TransferContext,
    pressure_signals,
)
from app.services.graph import GraphStore
from app.services.transfers import TransferService

DAY = datetime(2026, 11, 13, 9, 0, tzinfo=UTC)  # 14:00 Asia/Almaty
OLD = (DAY - timedelta(days=60)).timestamp()


@pytest.fixture
async def engine() -> AsyncIterator[AntifraudEngine]:
    redis = fakeredis.FakeAsyncRedis()
    yield AntifraudEngine(redis, GraphStore())
    await redis.aclose()


def ctx(
    sender: str, recipient: str, amount: float, *, avg: float, at: datetime = DAY, **kw: Any
) -> TransferContext:
    base = TransferContext(
        tx_id=str(uuid.uuid4()),
        sender_id=sender,
        recipient_id=recipient,
        amount=amount,
        device_id=f"dev-{sender}",
        occurred_at=at,
        sender_avg_amount=avg,
    )
    return replace(base, **kw)


async def settle(engine: AntifraudEngine, c: TransferContext) -> Evaluation:
    result = await engine.evaluate(c)
    assert result.decision is TransactionStatus.APPROVED, result.reasons_ru
    await engine.record_settled(c)
    engine.apply_transfer(c)
    return result


def codes(e: Evaluation) -> set[str]:
    return {r.code for r in e.reasons}


async def popular(engine: AntifraudEngine, recipient: str) -> None:
    """Six people pay the recipient within the hour; it also spends more than it gets."""
    for i in range(6):
        engine.graph.link_device(f"payer{i}", f"dev-payer{i}")
        at = DAY - timedelta(minutes=30 - 4 * i)
        await settle(engine, ctx(f"payer{i}", recipient, 5_000, avg=25_000, at=at))
    engine.graph.add_transfer(recipient, "landlord", 400_000, tx_count=3, ts=OLD)


async def payroll(engine: AntifraudEngine, *, first_paid: float = OLD) -> TransferContext:
    engine.graph.add_transfer("employer", "worker", 300_000, tx_count=2, ts=first_paid)
    await popular(engine, "worker")
    return ctx("employer", "worker", 150_000, avg=300_000)


async def test_payroll_to_an_established_worker_is_not_paused(engine: AntifraudEngine) -> None:
    result = await engine.evaluate(await payroll(engine))

    assert result.decision is TransactionStatus.APPROVED
    relief = next(r for r in result.reasons if r.code == ESTABLISHED_RULE)
    assert relief.score_delta < 0
    assert result.score - relief.score_delta >= COOLING_OFF_THRESHOLD, "paused without the rule"
    assert relief.evidence["kind"] == "payee"
    assert relief.evidence["settled_count"] == 2
    assert {"FAN_IN_VELOCITY", "RECIPIENT_TRANSIT_RATIO"} <= set(relief.evidence["neutralised"])
    assert "2 раз" in relief.reason_ru
    assert "60 дн." in relief.reason_ru
    assert "2 рет" in relief.reason_kk
    assert "60 күн" in relief.reason_kk
    assert "звонит" in relief.reason_ru
    assert "қоңырау" in relief.reason_kk


async def test_call_to_an_established_recipient_still_pauses(engine: AntifraudEngine) -> None:
    result = await engine.evaluate(replace(await payroll(engine), active_call=True))

    assert result.decision is not TransactionStatus.APPROVED
    assert result.score >= COOLING_OFF_THRESHOLD
    assert ESTABLISHED_RULE not in codes(result)
    assert "ACTIVE_CALL" in codes(result)


@pytest.mark.parametrize(
    ("signal", "change"),
    [
        ("payment_requested_after_call", {"payment_requested_after_call": True}),
        ("remote_access", {"remote_access_apps": ("AnyDesk",)}),
        ("remote_access", {"screen_share_active": True}),
        ("bank_call_denied", {"bank_call_denied": True}),
        ("recent_loan", {"recent_loan_kzt": 500_000.0}),
        ("new_device", {"is_new_device": True}),
        ("recipient_complaint", {"recipient_reports": 1}),
        ("recipient_complaint", {"stoplist_clients": 2}),
    ],
)
async def test_pressure_or_complaint_keeps_the_pause(
    engine: AntifraudEngine, signal: str, change: dict[str, Any]
) -> None:
    payment = replace(await payroll(engine), **change)

    assert signal in pressure_signals(payment)
    result = await engine.evaluate(payment)
    assert result.score >= COOLING_OFF_THRESHOLD
    assert ESTABLISHED_RULE not in codes(result)


async def test_history_built_inside_one_scheme_is_not_established(
    engine: AntifraudEngine,
) -> None:
    """Investment schemes pay a "broker" several times within days."""
    young = (DAY - timedelta(days=3)).timestamp()
    result = await engine.evaluate(await payroll(engine, first_paid=young))

    assert result.decision is TransactionStatus.COOLING_OFF
    assert ESTABLISHED_RULE not in codes(result)


async def test_ledger_history_overrides_the_graph(engine: AntifraudEngine) -> None:
    payment = await payroll(engine)
    one = PayeeHistory(1, OLD)
    result = await engine.evaluate(replace(payment, payee_history=one))
    assert result.decision is TransactionStatus.COOLING_OFF, "one settled payment is not enough"
    two = PayeeHistory(2, OLD)
    assert (await engine.evaluate(replace(payment, payee_history=two))).score < 40


async def test_live_cash_out_is_never_explained_away(engine: AntifraudEngine) -> None:
    payment = await payroll(engine)
    # The worker forwards what came in within the hour: live mule movement.
    out = ctx("worker", "cash-point", 30_000, avg=25_000, at=DAY - timedelta(minutes=2))
    await engine.record_settled(out)
    engine.apply_transfer(out)

    result = await engine.evaluate(payment)
    assert "RECIPIENT_INSTANT_CASHOUT" in codes(result)
    assert result.score >= COOLING_OFF_THRESHOLD
    assert ESTABLISHED_RULE not in codes(result)


async def organiser(engine: AntifraudEngine, name: str = "organiser") -> None:
    for k in range(3):
        engine.graph.add_transfer(name, f"{name}-friend{k}", 75_000, tx_count=3, ts=OLD)
    await popular(engine, name)


async def test_share_to_a_long_active_collecting_account_is_not_paused(
    engine: AntifraudEngine,
) -> None:
    await organiser(engine)
    share = ctx("guest", "organiser", 5_000, avg=25_000)

    result = await engine.evaluate(share)

    assert result.decision is TransactionStatus.APPROVED
    relief = next(r for r in result.reasons if r.code == ESTABLISHED_RULE)
    assert relief.evidence["kind"] == "collection"
    assert result.score - relief.score_delta >= COOLING_OFF_THRESHOLD
    assert "общий сбор" in relief.reason_ru
    assert "5\u00a0000 ₸" in relief.reason_ru
    assert "ортақ жинау" in relief.reason_kk
    assert "60 күн" in relief.reason_kk
    assert "NEW_RECIPIENT" in codes(result), "the new payee stays visible"

    on_call = await engine.evaluate(replace(share, active_call=True))
    assert on_call.score >= COOLING_OFF_THRESHOLD
    assert ESTABLISHED_RULE not in codes(on_call)


async def test_collection_relief_needs_a_small_share_and_an_aged_account(
    engine: AntifraudEngine,
) -> None:
    await organiser(engine)
    large = ctx("guest", "organiser", COLLECTION_SHARE_MAX_KZT + 1_000, avg=200_000)
    above_usual = ctx("guest", "organiser", 30_000, avg=25_000)
    for payment in (large, above_usual):
        result = await engine.evaluate(payment)
        assert result.score >= COOLING_OFF_THRESHOLD
        assert ESTABLISHED_RULE not in codes(result)

    # The same popularity on an account with no month-old history: a fresh drop.
    await popular(engine, "fresh-drop")
    result = await engine.evaluate(ctx("guest", "fresh-drop", 5_000, avg=25_000))
    assert result.score >= COOLING_OFF_THRESHOLD
    assert ESTABLISHED_RULE not in codes(result)


async def test_quiet_payments_are_unchanged(engine: AntifraudEngine) -> None:
    """The rule only ever lowers a score that would pause; it never adds a reason."""
    engine.graph.add_transfer("alice", "bob", 30_000, tx_count=5, ts=OLD)
    result = await engine.evaluate(ctx("alice", "bob", 20_000, avg=25_000))
    assert result.score == 0
    assert ESTABLISHED_RULE not in codes(result)


async def test_api_reads_ledger_history_and_any_report(
    session_factory: async_sessionmaker[AsyncSession], engine: AntifraudEngine
) -> None:
    now = datetime.now(UTC)
    async with session_factory() as session:
        people = {
            name: Account(
                iin=f"8001013{n:05d}",
                iban=make_kz_iban(f"{n + 500:013d}"),
                phone=f"+7702{n:07d}",
                full_name=name,
                device_id=f"dev-{name}",
                avg_tx_amount=Decimal("40000"),
            )
            for n, name in enumerate(["employer", "worker", "a", "b", "c", "fresh"], start=1)
        }
        session.add_all(people.values())
        await session.flush()

        def paid(sender: str, recipient: str, days: int) -> Transaction:
            return Transaction(
                sender_id=people[sender].id,
                recipient_id=people[recipient].id,
                amount=Decimal("1000"),
                device_id="d",
                status=TransactionStatus.APPROVED,
                risk_score=0,
                created_at=now - timedelta(days=days),
            )

        session.add_all(
            [
                paid("employer", "worker", 40),
                paid("employer", "worker", 10),
                paid("worker", "a", 45),
                paid("b", "worker", 35),
                paid("worker", "c", 2),
            ]
        )
        await session.commit()

        service = TransferService(session, engine)
        evidence = await service._relationship_evidence(
            people["employer"].id, people["worker"].id, now
        )
        assert evidence["recipient_reports"] == 0
        assert evidence["payee_history"].count == 2
        assert round((now.timestamp() - evidence["payee_history"].first_at) / 86_400) == 40
        history = evidence["recipient_history"]
        assert history.aged_counterparties == 3, "employer, a, b are month-old peers"
        assert round((now.timestamp() - history.first_at) / 86_400) == 45

        fresh = await service._relationship_evidence(people["employer"].id, people["fresh"].id, now)
        assert fresh["payee_history"] is None
        assert fresh["recipient_history"] is None

        await stoplist.signal(session, people["worker"].id, "victim_complaint", "client:one")
        await session.commit()
        reported = await service._relationship_evidence(
            people["employer"].id, people["worker"].id, now
        )
        assert reported["recipient_reports"] == 1
