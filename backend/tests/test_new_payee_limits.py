"""Daily limit to new payees, split payments and tiny "test" payments.

Each rule is shown against the honest case it must leave alone.
"""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import fakeredis
import pytest

from app.models import TransactionStatus
from app.services.antifraud import (
    COOLING_OFF_THRESHOLD,
    NEW_PAYEE_DAILY_LIMIT_KZT,
    AntifraudEngine,
    Evaluation,
    TransferContext,
    find_probe,
)
from app.services.graph import GraphStore
from app.services.velocity import SettledPayment

DAY = datetime(2026, 11, 13, 9, 0, tzinfo=UTC)  # 14:00 Asia/Almaty


@pytest.fixture
async def engine() -> AsyncIterator[AntifraudEngine]:
    redis = fakeredis.FakeAsyncRedis()
    yield AntifraudEngine(redis, GraphStore())
    await redis.aclose()


def ctx(
    recipient: str,
    amount: float,
    *,
    at: datetime = DAY,
    avg: float = 100_000,
    active_call: bool = False,
) -> TransferContext:
    return TransferContext(
        tx_id=str(uuid.uuid4()),
        sender_id="client",
        recipient_id=recipient,
        amount=amount,
        device_id="dev-client",
        occurred_at=at,
        sender_avg_amount=avg,
        active_call=active_call,
    )


async def settle(engine: AntifraudEngine, c: TransferContext) -> None:
    await engine.record_settled(c)
    engine.apply_transfer(c)


async def run(engine: AntifraudEngine, c: TransferContext) -> Evaluation:
    result = await engine.evaluate(c)
    if result.decision is TransactionStatus.APPROVED:
        await settle(engine, c)
    return result


def reason(result: Evaluation, code: str) -> dict[str, object] | None:
    found = next((r for r in result.reasons if r.code == code), None)
    return None if found is None else {"delta": found.score_delta, **found.evidence}


# ------------------------------------------------------------------ daily limit


async def test_new_payees_share_one_daily_limit(engine: AntifraudEngine) -> None:
    hours = (6, 3, 0)
    results = [
        await run(engine, ctx(f"new-{n}", 120_000, at=DAY - timedelta(hours=h)))
        for n, h in enumerate(hours)
    ]

    assert [r.decision for r in results] == [
        TransactionStatus.APPROVED,
        TransactionStatus.APPROVED,
        TransactionStatus.COOLING_OFF,
    ]
    limit = reason(results[-1], "NEW_PAYEE_DAILY_LIMIT")
    assert limit is not None
    assert limit["total_kzt"] == 360_000
    assert limit["payees"] == 3
    assert limit["limit_kzt"] == NEW_PAYEE_DAILY_LIMIT_KZT
    assert results[-1].score == COOLING_OFF_THRESHOLD
    texts = next(r for r in results[-1].reasons if r.code == "NEW_PAYEE_DAILY_LIMIT")
    assert "360 000 ₸" in texts.reason_kk
    assert "300 000 ₸" in texts.reason_ru


async def test_one_large_first_payment_asks_questions_but_never_blocks(
    engine: AntifraudEngine,
) -> None:
    result = await run(engine, ctx("car-seller", 2_500_000, avg=100_000))

    assert result.decision is TransactionStatus.COOLING_OFF
    assert reason(result, "NEW_PAYEE_DAILY_LIMIT") is not None


async def test_known_payees_and_yesterdays_new_payees_do_not_use_the_limit(
    engine: AntifraudEngine,
) -> None:
    # Rent to a landlord paid since last month is not a new payee.
    await settle(engine, ctx("landlord", 280_000, at=DAY - timedelta(days=30)))
    rent = await run(engine, ctx("landlord", 280_000, at=DAY - timedelta(hours=2)))
    # A payee first paid 25 hours ago is no longer new today.
    await settle(engine, ctx("plumber", 150_000, at=DAY - timedelta(hours=25)))
    plumber = await run(engine, ctx("plumber", 150_000, at=DAY - timedelta(hours=1)))
    shop = await run(engine, ctx("furniture-shop", 140_000))

    for result in (rent, plumber, shop):
        assert result.decision is TransactionStatus.APPROVED
        assert reason(result, "NEW_PAYEE_DAILY_LIMIT") is None


# ---------------------------------------------------------------- split pattern


async def test_split_across_payees_on_one_device_pauses_the_third_part(
    engine: AntifraudEngine,
) -> None:
    for drop in ("drop-a", "drop-b", "drop-c"):
        engine.graph.link_device(drop, "drop-phone")
    parts = [
        await run(engine, ctx(drop, 60_000, avg=25_000, at=DAY - timedelta(minutes=m)))
        for drop, m in (("drop-a", 40), ("drop-b", 20), ("drop-c", 0))
    ]

    assert parts[-1].decision is TransactionStatus.COOLING_OFF
    split = reason(parts[-1], "SPLIT_PATTERN")
    assert split is not None
    assert (split["n"], split["payees"], split["total_kzt"]) == (3, 3, 180_000)
    assert reason(parts[-1], "NEW_PAYEE_DAILY_LIMIT") is None


@pytest.mark.parametrize(
    ("linked", "minutes", "amounts"),
    [
        # Three unrelated sellers at a market within an hour.
        (False, (40, 20, 0), (60_000, 60_000, 60_000)),
        # Linked payees, but over an afternoon.
        (True, (180, 90, 0), (60_000, 60_000, 60_000)),
        # Linked payees, but one dominant purchase and small extras.
        (True, (40, 20, 0), (5_000, 5_000, 200_000)),
    ],
)
async def test_honest_series_of_new_payees_is_not_a_split(
    engine: AntifraudEngine,
    linked: bool,
    minutes: tuple[int, int, int],
    amounts: tuple[int, int, int],
) -> None:
    payees = ("seller-a", "seller-b", "seller-c")
    if linked:
        for payee in payees:
            engine.graph.link_device(payee, "shared-phone")
    results = [
        await run(engine, ctx(p, amount, avg=60_000, at=DAY - timedelta(minutes=m)))
        for p, amount, m in zip(payees, amounts, minutes, strict=True)
    ]

    assert all(reason(r, "SPLIT_PATTERN") is None for r in results)


# ---------------------------------------------------------------- test transfer


async def test_test_payment_during_a_call_does_not_make_the_payee_known(
    engine: AntifraudEngine,
) -> None:
    # The probe goes out before the bank sees the call, then the real sum follows.
    await run(engine, ctx("stranger", 100, at=DAY - timedelta(minutes=10)))
    result = await run(engine, ctx("stranger", 150_000, avg=25_000, active_call=True))

    assert result.decision is TransactionStatus.COOLING_OFF
    assert result.is_new_recipient is True
    probe = reason(result, "TEST_TRANSFER")
    assert probe == {
        "delta": 10,
        "probe_kzt": 100,
        "minutes": 10,
        "window_minutes": 30,
        "test": "100",
        "amount": "150 000",
    }
    assert {"NEW_RECIPIENT", "SOCIAL_ENGINEERING_PATTERN"} <= {r.code for r in result.reasons}


async def test_a_careful_client_who_tests_a_new_payee_is_not_paused(
    engine: AntifraudEngine,
) -> None:
    await run(engine, ctx("new-landlord", 10, at=DAY - timedelta(minutes=5)))
    result = await run(engine, ctx("new-landlord", 150_000, avg=60_000))

    assert result.decision is TransactionStatus.APPROVED
    assert reason(result, "TEST_TRANSFER") == {
        "delta": 0,
        "probe_kzt": 10,
        "minutes": 5,
        "window_minutes": 30,
        "test": "10",
        "amount": "150 000",
    }


def test_probe_needs_tiny_recent_payments_and_a_much_larger_follow_up() -> None:
    now = DAY.timestamp()

    def paid(amount: float, minutes: int) -> SettledPayment:
        return SettledPayment("p", amount, now - minutes * 60)

    assert find_probe([paid(1, 5)], 150_000, now) is not None
    assert find_probe([paid(1, 5), paid(500, 2)], 150_000, now) is not None
    assert find_probe([], 150_000, now) is None
    assert find_probe([paid(1, 31)], 150_000, now) is None
    assert find_probe([paid(1_500, 5)], 150_000, now) is None
    assert find_probe([paid(1, 5)], 19_999, now) is None
