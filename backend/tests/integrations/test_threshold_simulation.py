import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import update

from app.db.base import utcnow
from app.integrations.cases.models import CaseEvent
from app.integrations.cases.threshold_simulation import (
    Observation,
    simulate,
    simulate_thresholds,
)
from app.integrations.guardian_reports import ReportRequest, create_report
from app.models import Transaction
from tests.integrations.conftest import IntegrationWorld
from tests.integrations.test_guardian_cases import CASES, act

ROWS = [
    Observation(score=20, fraud=False, amount_kzt=Decimal("1000.00")),
    Observation(score=37, fraud=True, amount_kzt=Decimal("250000.00")),
    Observation(score=45, fraud=False, amount_kzt=Decimal("5000.00")),
    Observation(score=60, fraud=True, amount_kzt=Decimal("400000.00")),
    Observation(score=80, fraud=True, amount_kzt=None),
    Observation(score=90, fraud=False, amount_kzt=Decimal("7000.00")),
]


def test_current_policy_bands() -> None:
    out = simulate(ROWS, 40, 75, span_days=2)
    assert (out.approved, out.held, out.blocked) == (2, 2, 2)
    assert (out.fraud_stopped, out.fraud_missed) == (2, 1)
    assert out.fraud_stopped_kzt == Decimal("400000.00")
    assert out.fraud_missed_kzt == Decimal("250000.00")
    assert out.honest_paused == 2
    assert out.honest_paused_per_1000 == round(2000 / 3, 1)
    assert out.soc_cases_per_day == 2.0


def test_lower_hold_threshold_trades_honest_pauses_for_stopped_fraud() -> None:
    out = simulate(ROWS, 30, 75, span_days=2)
    assert out.fraud_missed == 0
    assert out.fraud_stopped_kzt == Decimal("650000.00")
    assert out.honest_paused == 2
    assert out.soc_cases_per_day == 2.5
    strict = simulate(ROWS, 95, 95, span_days=2)
    assert (strict.approved, strict.held, strict.blocked) == (6, 0, 0)
    assert strict.fraud_missed == 3
    assert strict.honest_paused == 0
    assert strict.honest_paused_per_1000 == 0


def test_replay_is_deterministic_and_handles_empty_sample() -> None:
    assert simulate(ROWS, 55, 70, 3) == simulate(list(ROWS), 55, 70, 3)
    empty = simulate([], 40, 75, 7)
    assert empty.honest_paused_per_1000 is None
    assert empty.soc_cases_per_day is None


async def test_replay_reads_frozen_scores_and_closed_case_labels(iw: IntegrationWorld) -> None:
    now = utcnow() - timedelta(days=200)
    scores = {37: Decimal("120000.00"), 50: Decimal("3000.00"), 80: Decimal("90000.00")}
    ids: dict[int, uuid.UUID] = {}
    for i, (score, amount) in enumerate(scores.items()):
        payment = await iw.transfer(cooling=False)
        ids[score] = uuid.UUID(str(payment["transaction_id"]))
        async with iw.factory() as session:
            txn = await session.get(Transaction, ids[score])
            assert txn is not None
            txn.evaluation_snapshot = {**txn.evaluation_snapshot, "risk_score": score}
            txn.amount = amount
            txn.created_at = now - timedelta(hours=i + 1)
            await session.commit()
    for score, reason in ((37, "confirmed_fraud"), (50, "legitimate_transfer")):
        async with iw.factory() as session:
            report = await create_report(
                session,
                iw.owner.id,
                ReportRequest(
                    category="impersonation",
                    description=f"Synthetic caller demanded transfer number {score}.",
                    transaction_id=ids[score],
                    confirmed_demo_submission=True,
                ),
                uuid.uuid4(),
            )
        response = await iw.client.post(
            CASES,
            headers={**iw.auth("soc"), "Idempotency-Key": str(uuid.uuid4())},
            json={"report_id": str(report.id)},
        )
        assert response.status_code == 201, response.text
        case = response.json()
        await act(iw, case, action="transition", state="CLOSED", reason=reason)
        async with iw.factory() as session:
            # Replay "as of" a past instant: the closing event must precede it.
            await session.execute(
                update(CaseEvent)
                .where(CaseEvent.case_id == uuid.UUID(case["id"]))
                .values(created_at=now - timedelta(minutes=1))
            )
            await session.commit()
    async with iw.factory() as session:
        result = await simulate_thresholds(
            session, now, start=now - timedelta(days=7), days=7, hold=35, block=75
        )
    assert (result.sampled, result.evaluated, result.fraud_confirmed, result.honest) == (3, 3, 1, 2)
    assert result.span_days == 7
    current, proposed = result.current, result.proposed
    assert (current.hold_threshold, current.block_threshold) == (40, 75)
    assert current.fraud_missed == 1
    assert current.fraud_missed_kzt == Decimal("120000.00")
    assert current.fraud_stopped_kzt == 0
    assert current.honest_paused == 2
    assert current.honest_paused_per_1000 == 1000
    assert current.soc_cases_per_day == round(2 / 7, 1)
    assert proposed.fraud_missed == 0
    assert proposed.fraud_stopped_kzt == Decimal("120000.00")
    assert (proposed.approved, proposed.held, proposed.blocked) == (0, 2, 1)
    async with iw.factory() as session:
        truncated = await simulate_thresholds(
            session, now, start=now - timedelta(days=7), days=7, hold=40, block=75, limit=2
        )
    assert truncated.sampled == 2
    assert truncated.span_days == 1
