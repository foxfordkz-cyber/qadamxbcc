"""Escalating payments to a payee first paid only days ago (investment-scam shape).

Each case is shown against the honest pattern it must leave alone.
"""

import uuid
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import fakeredis
import pytest

from app.models import TransactionStatus
from app.services import explain
from app.services.antifraud import (
    BLOCK_THRESHOLD,
    COOLING_OFF_THRESHOLD,
    ESCALATION_RULE,
    AntifraudEngine,
    Evaluation,
    PayeeHistory,
    TransferContext,
    find_escalation,
)
from app.services.graph import GraphStore

DAY = datetime(2026, 11, 13, 9, 0, tzinfo=UTC)  # 14:00 Asia/Almaty
NOW = DAY.timestamp()


@pytest.fixture
async def engine() -> AsyncIterator[AntifraudEngine]:
    redis = fakeredis.FakeAsyncRedis()
    yield AntifraudEngine(redis, GraphStore())
    await redis.aclose()


def ctx(recipient: str, amount: float, *, at: datetime = DAY) -> TransferContext:
    return TransferContext(
        tx_id=str(uuid.uuid4()),
        sender_id="client",
        recipient_id=recipient,
        amount=amount,
        device_id="dev-client",
        occurred_at=at,
        sender_avg_amount=60_000,
    )


async def settle(engine: AntifraudEngine, c: TransferContext) -> None:
    await engine.record_settled(c)
    engine.apply_transfer(c)


def escalation(result: Evaluation) -> dict[str, object] | None:
    found = next((r for r in result.reasons if r.code == ESCALATION_RULE), None)
    return None if found is None else {"delta": found.score_delta, **found.evidence}


async def test_broker_asks_for_much_more_two_days_later(engine: AntifraudEngine) -> None:
    await settle(engine, ctx("broker", 30_000, at=DAY - timedelta(days=2)))
    result = await engine.evaluate(ctx("broker", 250_000))

    assert result.decision is TransactionStatus.COOLING_OFF
    assert result.score == COOLING_OFF_THRESHOLD  # a floor: questions, never a block
    found = escalation(result)
    assert found is not None
    assert found["previous_kzt"] == 30_000
    assert found["days"] == 2
    assert found["window_days"] == 7
    text = next(r for r in result.reasons if r.code == ESCALATION_RULE)
    assert "250" in text.reason_ru
    assert "30" in text.reason_ru
    assert "250" in text.reason_kk
    assert "30" in text.reason_kk


async def test_old_payee_and_steady_amounts_are_left_alone(engine: AntifraudEngine) -> None:
    # A landlord paid every month: the pair is older than a week.
    await settle(engine, ctx("landlord", 30_000, at=DAY - timedelta(days=31)))
    assert escalation(await engine.evaluate(ctx("landlord", 120_000))) is None
    # A new tutor paid the same fee twice in a week.
    await settle(engine, ctx("tutor", 40_000, at=DAY - timedelta(days=3)))
    assert escalation(await engine.evaluate(ctx("tutor", 40_000))) is None


async def test_deposit_then_full_price_on_the_same_day_is_a_purchase(
    engine: AntifraudEngine,
) -> None:
    await settle(engine, ctx("furniture-shop", 20_000, at=DAY - timedelta(hours=6)))
    assert escalation(await engine.evaluate(ctx("furniture-shop", 180_000))) is None


async def test_card_check_then_payment_is_the_probe_rules_case(engine: AntifraudEngine) -> None:
    await settle(engine, ctx("landlord-new", 100, at=DAY - timedelta(days=1)))
    assert escalation(await engine.evaluate(ctx("landlord-new", 150_000))) is None


async def test_payee_known_only_as_an_aggregate_has_unknown_age(engine: AntifraudEngine) -> None:
    # Hydrated from graph_edges: the start of the relationship is unknown.
    engine.graph.add_transfer("client", "old-friend", 30_000, tx_count=2, ts=NOW - 3 * 86_400)
    await settle(engine, ctx("old-friend", 10_000, at=DAY - timedelta(days=1)))
    assert escalation(await engine.evaluate(ctx("old-friend", 200_000))) is None


async def test_escalation_does_not_raise_an_existing_hold_or_block(
    engine: AntifraudEngine,
) -> None:
    await settle(engine, ctx("broker", 50_000, at=DAY - timedelta(days=1)))
    pressured = replace(ctx("broker", 800_000), active_call=True, from_deposit=True)
    result = await engine.evaluate(pressured)
    found = escalation(result)
    assert found is not None
    assert found["delta"] == 0
    assert result.score < BLOCK_THRESHOLD


def test_escalation_thresholds() -> None:
    young = PayeeHistory(1, NOW - 86_400, 40_000)
    assert find_escalation(young, 120_000, NOW) is not None
    assert find_escalation(young, 119_999, NOW) is None  # under 3x the largest payment
    assert find_escalation(PayeeHistory(1, NOW - 86_400, 20_000), 99_999, NOW) is None
    assert find_escalation(PayeeHistory(1, NOW - 7 * 86_400, 40_000), 500_000, NOW) is None
    assert find_escalation(PayeeHistory(1, NOW - 86_399, 40_000), 500_000, NOW) is None
    assert find_escalation(PayeeHistory(1, NOW - 86_400, 1_000), 500_000, NOW) is None
    assert find_escalation(PayeeHistory(1, NOW - 86_400), 500_000, NOW) is None  # unknown
    assert find_escalation(None, 500_000, NOW) is None


def test_reason_text_is_bilingual() -> None:
    kk, ru = explain.REASONS[ESCALATION_RULE]
    assert "₸" in kk
    assert "₸" in ru
