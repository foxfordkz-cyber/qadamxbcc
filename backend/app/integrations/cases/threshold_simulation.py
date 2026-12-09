"""Read-only "what if we change the thresholds" replay for SOC analytics.

Every sampled transfer keeps its frozen initial risk score; only the cut-offs move.
The replay is deterministic: same rows + same thresholds -> same numbers.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.cases.policy_review import closed_case_labels
from app.models import Transaction
from app.services.antifraud import BLOCK_THRESHOLD, COOLING_OFF_THRESHOLD

DEFAULT_SAMPLE = 500
MAX_SAMPLE = 2000
ZERO = Decimal("0.00")


@dataclass(frozen=True)
class Observation:
    score: int
    fraud: bool
    amount_kzt: Decimal | None


class ThresholdOutcome(BaseModel):
    hold_threshold: int
    block_threshold: int
    approved: int = 0
    held: int = 0
    blocked: int = 0
    fraud_stopped: int = 0
    fraud_stopped_kzt: Decimal = ZERO
    fraud_missed: int = 0
    fraud_missed_kzt: Decimal = ZERO
    honest_paused: int = 0
    honest_paused_per_1000: float | None = None
    soc_cases_per_day: float | None = None


class ThresholdSimulation(BaseModel):
    days: int
    sample_limit: int
    sampled: int = 0
    evaluated: int = 0
    fraud_confirmed: int = 0
    honest: int = 0
    first_sample_at: datetime | None = None
    last_sample_at: datetime | None = None
    span_days: float = 1.0
    current: ThresholdOutcome
    proposed: ThresholdOutcome


def simulate(
    observations: list[Observation], hold: int, block: int, span_days: float
) -> ThresholdOutcome:
    """Apply ``approve < hold <= pause < block <= block`` to frozen scores."""
    out = ThresholdOutcome(hold_threshold=hold, block_threshold=block)
    honest = 0
    for row in observations:
        if row.score >= block:
            out.blocked += 1
        elif row.score >= hold:
            out.held += 1
        else:
            out.approved += 1
        intervened = row.score >= min(hold, block)
        if row.fraud:
            if intervened:
                out.fraud_stopped += 1
                out.fraud_stopped_kzt += row.amount_kzt or ZERO
            else:
                out.fraud_missed += 1
                out.fraud_missed_kzt += row.amount_kzt or ZERO
        else:
            honest += 1
            out.honest_paused += int(intervened)
    if honest:
        out.honest_paused_per_1000 = round(1000 * out.honest_paused / honest, 1)
    if observations:
        # Every pause or block opens one SOC review in the demo workflow.
        out.soc_cases_per_day = round((out.held + out.blocked) / span_days, 1)
    return out


async def simulate_thresholds(
    session: AsyncSession,
    now: datetime,
    *,
    start: datetime,
    days: int,
    hold: int,
    block: int,
    limit: int = DEFAULT_SAMPLE,
) -> ThresholdSimulation:
    sample = (
        await session.execute(
            select(
                Transaction.id,
                Transaction.created_at,
                Transaction.amount,
                Transaction.currency,
                Transaction.evaluation_snapshot["risk_score"].label("score"),
            )
            .where(Transaction.created_at <= now, Transaction.created_at >= start)
            .order_by(Transaction.created_at.desc(), Transaction.id.desc())
            .limit(limit)
        )
    ).all()
    labels = await closed_case_labels(session, [row.id for row in sample], now)
    observations: list[Observation] = []
    for tx_id, _, amount, currency, score in sample:
        if type(score) is not int or not 0 <= score <= 100:
            continue
        outcomes: set[str] = labels.get(tx_id, set())
        observations.append(
            Observation(
                score=score,
                # Ambiguous labels (several closed cases disagreeing) are not counted as fraud.
                fraud=outcomes == {"confirmed_fraud"},
                amount_kzt=amount if currency == "KZT" else None,
            )
        )
    first = sample[-1].created_at if sample else None
    last = sample[0].created_at if sample else None
    # A full window covers ``days``; a truncated sample covers only its own time span.
    span = float(days)
    if len(sample) >= limit and first is not None and last is not None:
        span = max(1.0, (last - first) / timedelta(days=1))
    fraud = sum(row.fraud for row in observations)
    return ThresholdSimulation(
        days=days,
        sample_limit=limit,
        sampled=len(sample),
        evaluated=len(observations),
        fraud_confirmed=fraud,
        honest=len(observations) - fraud,
        first_sample_at=first,
        last_sample_at=last,
        span_days=round(span, 2),
        current=simulate(observations, COOLING_OFF_THRESHOLD, BLOCK_THRESHOLD, span),
        proposed=simulate(observations, hold, block, span),
    )
