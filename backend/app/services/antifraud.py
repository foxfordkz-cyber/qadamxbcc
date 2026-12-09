"""Saq Bol real-time antifraud & drop-network engine.

Hybrid pipeline evaluated on every transfer (warmed scorer p95 target < 15 ms):

* **Layer 1 — Behavioral & context guard** (pure CPU): active phone call, deposit
  withdrawal, new recipient, amount deviation from the sender's average, new device,
  night hours (Asia/Almaty), and composite social-engineering / takeover patterns.
* **Layer 2 — Velocity & graph engine**: Redis sliding windows (10m/30m/1h/24h, one
  pipeline round trip) and in-memory NetworkX metrics (distinct senders, transit
  ratio, shared device clusters, SOC flags).
* **Layer 3 — Machine learning**: locally trained random forest, including browser
  biometrics, with signed local tree-path explanations (inference target < 2 ms).
* **Layer 4 — Adaptive decision**: score 0–100 → ``approved`` (<40),
  ``cooling_off`` (40–74) or ``blocked`` (>=75), with bilingual kk/ru reasons.

Adaptive principle: customer-side behavioral signals alone never hard-block a
transfer — they are capped at the top of the cooling-off band so a real customer
gets a 15-minute pause and an anti-scam check instead of a rejection. A hard block
requires network evidence (velocity or graph) that the money is heading into, or
coming out of, a mule structure. ML may introduce a block only with corroborated
recipient-side mule evidence. Synthetic-model scores require real-data validation
before production use; they are not calibrated estimates of banking fraud rates.
"""

import logging
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from math import fsum
from typing import Any, Final
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from redis.asyncio import Redis

from app.ml.familiar import FamiliarModel, eligible, load_expert
from app.ml.features import ExplanationMethod, Features
from app.ml.model import Contributor, Prediction, RiskScorer, get_model
from app.models import TransactionStatus
from app.services import explain
from app.services.graph import (
    SHARED_DEVICE_MIN,
    TRANSIT_MIN_SENDERS,
    TRANSIT_RATIO,
    GraphMetrics,
    GraphStore,
)
from app.services.velocity import (
    SettledPayee,
    SettledPayment,
    VelocityCounters,
    VelocitySnapshot,
)

LAYER_BEHAVIORAL: Final = "behavioral"
LAYER_VELOCITY: Final = "velocity"
LAYER_GRAPH: Final = "graph"
LAYER_ML: Final = "ml"

COOLING_OFF_THRESHOLD: Final = 40
BLOCK_THRESHOLD: Final = 75
BEHAVIORAL_ONLY_CAP: Final = BLOCK_THRESHOLD - 1

# Behavioral weights
W_ACTIVE_CALL: Final = 25
W_DEPOSIT: Final = 15
W_NEW_RECIPIENT: Final = 10
AMOUNT_SPIKE_RATIO: Final = 3
W_AMOUNT_3X: Final = 10
W_AMOUNT_10X: Final = 20
W_NEW_DEVICE: Final = 15
W_NIGHT: Final = 10
W_SE_PATTERN: Final = 10
W_ATO_PATTERN: Final = 10
# The client asked «is the bank calling me?» and the bank's own log said no.
W_BANK_CALL_DENIED: Final = 20
# Silent alarm from the client («тихий код»): the client's own word outranks every model.
W_DURESS: Final = 100
# Credit taken in the last 24 h followed by a large P2P transfer is the classic
# "take a loan, send it to the caller" script.
W_LOAN_LAST_24H: Final = 25
LOAN_LARGE_TRANSFER_KZT: Final = 100_000
# A remote-control app on the phone is how a caller operates the banking app. A live
# screen share is stronger evidence than an installed app, so it weighs more.
W_REMOTE_APP: Final = 30
W_SCREEN_SHARE: Final = 40
# The client's own rule outranks any model: breaking it alone is enough for a hold.
W_CLIENT_RULE_BREACH: Final = 40
NIGHT_HOURS: Final = range(0, 6)

# Velocity weights / thresholds
W_SENDER_BURST: Final = 15
SENDER_BURST_10M: Final = 5
W_HUB_FAN_IN: Final = 35
HUB_FAN_IN_30M: Final = 12
W_FAN_IN: Final = 20
FAN_IN_1H: Final = 6
W_INSTANT_CASHOUT: Final = 20
W_PASS_THROUGH: Final = 35
PASS_THROUGH_MIN_IN: Final = 3
CASHOUT_RATIO: Final = 0.7

# Graph weights / thresholds
W_MANY_SENDERS_HIGH: Final = 20
W_MANY_SENDERS: Final = 10
MANY_SENDERS_HIGH: Final = 10
MANY_SENDERS: Final = 5
W_TRANSIT: Final = 15
W_RECIPIENT_SHARED_DEVICE: Final = 15
W_SENDER_DEVICE_SHARED: Final = 15
W_FLAGGED: Final = 40
# An approved stop-list entry holds a transfer for review; it never blocks on its own.
W_STOPLIST: Final = 25

# Fan-in alone describes a *collection* (birthday, rent split, small business), not a mule.
# Collection signals keep full weight only when something says the money is leaving the
# recipient or the recipient sits in a mule structure; otherwise they are downgraded.
COLLECTION_WEIGHTS: Final[dict[str, int]] = {
    "DROP_HUB_FAN_IN": 10,
    "FAN_IN_VELOCITY": 5,
    "RECIPIENT_MANY_SENDERS": 5,
}
MULE_CORROBORATION: Final = frozenset(
    {
        "RECIPIENT_INSTANT_CASHOUT",
        "RECIPIENT_TRANSIT_RATIO",
        "RECIPIENT_FLAGGED",
    }
)
# Attempts and shared family devices can justify a pause, never a hard block.
# Sender pass-through is grounded in settled incoming money; ML still requires
# recipient-side movement or a reviewed flag before lifting a score into BLOCKED.
HARD_BLOCK_EVIDENCE: Final = MULE_CORROBORATION | {"SENDER_PASS_THROUGH"}
ACTIVE_HOLD_RULE: Final = "ACTIVE_HOLD_RETRY"
POST_CALL_PAYMENT_RULE: Final = "POST_CALL_PAYMENT_REQUEST"
NEW_PAYEE_NIGHT_RULE: Final = "NEW_PAYEE_NIGHT_SPIKE"
SPLIT_RULE: Final = "SPLIT_TRANSFERS_24H"
SPLIT_MIN_TOTAL_KZT: Final = 150_000
SPLIT_AVERAGE_MULTIPLE: Final = 3
# Money sent within 24 hours to payees first paid within those 24 hours. Crossing the
# limit asks the questionnaire; it never blocks a payment by itself.
NEW_PAYEE_LIMIT_RULE: Final = "NEW_PAYEE_DAILY_LIMIT"
NEW_PAYEE_DAILY_LIMIT_KZT: Final = 300_000
# One sum split within an hour across new payees that use one device.
SPLIT_PATTERN_RULE: Final = "SPLIT_PATTERN"
SPLIT_PATTERN_WINDOW_S: Final = 3600
SPLIT_PATTERN_MIN_PAYMENTS: Final = 3
# A tiny "does the card work" payment does not make a stranger a known payee.
PROBE_RULE: Final = "TEST_TRANSFER"
PROBE_MAX_KZT: Final = 1_000
PROBE_WINDOW_S: Final = 1800
PROBE_FOLLOWUP_MIN_KZT: Final = 20_000
# Careful clients test a new payee too, so the probe adds weight only under call pressure.
W_PROBE_UNDER_PRESSURE: Final = 10
# Investment and "relative" schemes start with a modest payment and then ask for much
# more within days (AUSTRAC 2026 investment-scam indicators: "start small, grow with
# trust"). A payee first paid between ESCALATION_MIN_AGE_S and ESTABLISHED_PAIR_MIN_AGE_S
# ago whose next payment is at least AMOUNT_SPIKE_RATIO times the largest earlier one,
# and at least ESCALATION_MIN_KZT, gets the questionnaire. It never blocks by itself.
# Within the first day a deposit and then the full price is an ordinary purchase; that
# day already has the new-payee limit and the post-call follow-up rule.
ESCALATION_RULE: Final = "YOUNG_PAYEE_ESCALATION"
ESCALATION_MIN_KZT: Final = 100_000
ESCALATION_MIN_AGE_S: Final = 86_400

# A first payment to a new payee whose model probability reaches the model's step-up
# threshold gets the questionnaire. Floor at the pause threshold, never a block.
ML_STEP_UP_RULE: Final = "ML_STEP_UP"

# Established recipients and recurring patterns (payroll, repeated collections to one
# shared account, a payee with a history of settled transfers). Without any call,
# remote-access, pressure or complaint signal, the signals such a relationship explains
# no longer pause the payment. Every other weight and every floor rule still applies.
ESTABLISHED_RULE: Final = "ESTABLISHED_RECIPIENT"
ESTABLISHED_PAIR_MIN_SETTLED: Final = 2
# The relationship must predate any single scam session: investment and "relative"
# schemes build their own short history within days.
ESTABLISHED_PAIR_MIN_AGE_S: Final = 7 * 86_400
# A collection account is an established client account: settled transfers with at
# least three different people that began a month or more ago. A freshly opened or
# never-used drop has no such history.
COLLECTION_ACCOUNT_MIN_AGE_S: Final = 30 * 86_400
COLLECTION_MIN_AGED_COUNTERPARTIES: Final = 3
# A share of a collection is an everyday amount, never a spike.
COLLECTION_SHARE_MAX_KZT: Final = 50_000
# What popularity of the recipient, payroll bursts and ML on those features describe.
_RECIPIENT_POPULARITY: Final = frozenset(
    {"DROP_HUB_FAN_IN", "FAN_IN_VELOCITY", "RECIPIENT_MANY_SENDERS", "RECIPIENT_TRANSIT_RATIO"}
)
ESTABLISHED_EXPLAINS: Final[dict[str, frozenset[str]]] = {
    "payee": _RECIPIENT_POPULARITY | {"SENDER_BURST", "ML_RISK_UPLIFT", ML_STEP_UP_RULE},
    "collection": _RECIPIENT_POPULARITY | {"ML_RISK_UPLIFT", ML_STEP_UP_RULE},
}
# Live money movement out of a mule, device farms and complaints are never explained away.
ESTABLISHED_BLOCKERS: Final = frozenset(
    {
        "RECIPIENT_INSTANT_CASHOUT",
        "SENDER_PASS_THROUGH",
        "RECIPIENT_SHARED_DEVICE",
        "SENDER_DEVICE_SHARED",
        "SHARED_IP_CLUSTER",
        "RECIPIENT_FLAGGED",
        "RECIPIENT_STOPLISTED",
    }
)


def split_total_threshold(sender_avg_amount: float) -> float:
    return max(SPLIT_MIN_TOTAL_KZT, SPLIT_AVERAGE_MULTIPLE * sender_avg_amount)


@dataclass(frozen=True, slots=True)
class ProbePayment:
    amount: float
    minutes_ago: int


def find_probe(pair: Sequence[SettledPayment], amount: float, now: float) -> ProbePayment | None:
    """A larger payment shortly after only tiny settled payments to a payee new today."""
    if not pair or amount < PROBE_FOLLOWUP_MIN_KZT:
        return None
    largest = max(p.amount for p in pair)
    last = max(p.at for p in pair)
    if largest > PROBE_MAX_KZT:
        return None
    if not now - PROBE_WINDOW_S <= last <= now:
        return None
    return ProbePayment(largest, max(1, round((now - last) / 60)))


@dataclass(frozen=True, slots=True)
class PayeeHistory:
    """Settled transfers from the sender to this payee: count, earliest settlement and
    the largest settled amount (0 when unknown)."""

    count: int
    first_at: float
    largest: float = 0.0


@dataclass(frozen=True, slots=True)
class Escalation:
    previous: float
    days: int


def find_escalation(history: PayeeHistory | None, amount: float, now: float) -> Escalation | None:
    """A much larger payment to a payee first paid only days ago, after a real payment."""
    if history is None or history.count < 1 or amount < ESCALATION_MIN_KZT:
        return None
    if not ESCALATION_MIN_AGE_S <= now - history.first_at < ESTABLISHED_PAIR_MIN_AGE_S:
        return None
    # Tiny "does the card work" payments are the probe rule's case.
    if history.largest <= PROBE_MAX_KZT or amount < AMOUNT_SPIKE_RATIO * history.largest:
        return None
    return Escalation(history.largest, int((now - history.first_at) // 86_400))


@dataclass(frozen=True, slots=True)
class RecipientHistory:
    """Recipient's settled activity: counterparties older than a month, earliest time."""

    aged_counterparties: int
    first_at: float | None


@dataclass(frozen=True, slots=True)
class Established:
    kind: str  # "payee" or "collection"
    evidence: dict[str, Any]


def is_large_first_day_followup(
    pair: SettledPayee | None, amount: float, sender_avg_amount: float
) -> bool:
    return (
        pair is not None
        and pair.count == 1
        and 0 < pair.total < sender_avg_amount
        and amount >= AMOUNT_SPIKE_RATIO * sender_avg_amount
    )


@dataclass(frozen=True, slots=True)
class TransferContext:
    tx_id: str
    sender_id: str
    recipient_id: str
    amount: float
    device_id: str
    occurred_at: datetime
    sender_avg_amount: float = 0.0
    active_call: bool = False
    from_deposit: bool = False
    is_new_device: bool = False
    is_new_recipient: bool | None = None  # None → derived from the transfer graph
    # Internal locked SQL snapshot. Never accepted through TransferContextIn.
    recipient_flagged: bool | None = None
    # Reporters behind an approved, unexpired stop-list entry; 0 when not stop-listed.
    stoplist_clients: int = 0
    # Server SQL evidence only: a still-unresolved, original sender hold.
    active_hold_id: str | None = None
    active_hold_until: datetime | None = None
    active_hold_recipient_changed: bool = False
    pasted_recipient: bool = False
    typing_duration_ms: int | None = None
    hesitation_count: int = 0
    recipient_input_length: int | None = None
    hesitation_ms: int | None = None
    bank_call_denied: bool = False
    duress: bool = False
    # Complete first-day settled history, read under the sender lock by the API.
    # Direct engine callers use the settled Redis projection and lifetime graph count.
    first_day_payee: SettledPayee | None = None
    payment_requested_after_call: bool = False
    settled_payee_is_new: bool | None = None  # SQL pair history held under the sender lock
    # Credit taken by the sender in the 24 h before the transfer (server SQL evidence).
    recent_loan_kzt: float = 0.0
    # Reported by the app; the server cannot see other apps on the device.
    remote_access_apps: tuple[str, ...] = ()
    screen_share_active: bool = False
    # The client's own rules, read under the sender lock. None / False = no rule.
    rule_max_new_recipient_kzt: float | None = None
    rule_night_off: bool = False
    shared_network_size: int = 0
    new_region: str | None = None
    # Settled payments of the last 24h to payees first paid within those 24h, read under
    # the sender lock by the API. None: the settled Redis projection and the graph.
    new_payee_payments: tuple[SettledPayment, ...] | None = None
    # Client reports about the recipient in the stop-list window, approved or not.
    # They never add weight here; any report rules out the established-recipient relief.
    recipient_reports: int = 0
    # Settled sender → recipient history from the ledger. None: the settled graph.
    payee_history: PayeeHistory | None = None
    # Recipient's own settled history from the ledger. None: the settled graph.
    recipient_history: RecipientHistory | None = None


def pressure_signals(ctx: TransferContext) -> list[str]:
    """Call, remote access, pressure and complaint signals that rule out the relief."""
    found = {
        "active_call": ctx.active_call,
        "payment_requested_after_call": ctx.payment_requested_after_call,
        "bank_call_denied": ctx.bank_call_denied,
        "remote_access": bool(ctx.remote_access_apps) or ctx.screen_share_active,
        "duress": ctx.duress,
        "recent_loan": ctx.recent_loan_kzt > 0,
        "new_device": ctx.is_new_device,
        "active_hold": ctx.active_hold_id is not None,
        "recipient_complaint": bool(ctx.recipient_flagged)
        or ctx.stoplist_clients > 0
        or ctx.recipient_reports > 0,
    }
    return [name for name, present in found.items() if present]


@dataclass(frozen=True, slots=True)
class RiskReason:
    code: str
    layer: str
    score_delta: int
    reason_kk: str
    reason_ru: str
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Evaluation:
    tx_id: str
    score: int
    decision: TransactionStatus
    reasons: list[RiskReason]
    is_new_recipient: bool
    latency_ms: float
    layer_latency_ms: dict[str, float]
    velocity: VelocitySnapshot
    recipient_graph: GraphMetrics
    headline_kk: str
    headline_ru: str
    cooling_off_minutes: int
    ml_score: float
    ml_base_score: float
    ml_contributors: tuple[Contributor, ...]
    ml_model_version: str
    ml_explanation_method: ExplanationMethod
    shadow_prediction: Prediction | None = None

    @property
    def reasons_kk(self) -> list[str]:
        return [r.reason_kk for r in self.reasons]

    @property
    def reasons_ru(self) -> list[str]:
        return [r.reason_ru for r in self.reasons]


def decide(score: int) -> TransactionStatus:
    if score >= BLOCK_THRESHOLD:
        return TransactionStatus.BLOCKED
    if score >= COOLING_OFF_THRESHOLD:
        return TransactionStatus.COOLING_OFF
    return TransactionStatus.APPROVED


def _reason(code: str, layer: str, delta: int, **evidence: Any) -> RiskReason:
    kk, ru = explain.render(code, **evidence)
    return RiskReason(code, layer, delta, kk, ru, evidence)


def _corroborate(network: list[RiskReason]) -> list[RiskReason]:
    codes = {r.code for r in network}
    if codes & MULE_CORROBORATION or not codes & COLLECTION_WEIGHTS.keys():
        return network
    adjusted = [
        replace(
            r,
            score_delta=min(r.score_delta, COLLECTION_WEIGHTS[r.code]),
            evidence={**r.evidence, "corroborated": False},
        )
        if r.code in COLLECTION_WEIGHTS
        else r
        for r in network
    ]
    adjusted.append(_reason("FAN_IN_UNCORROBORATED", LAYER_GRAPH, 0))
    return adjusted


class AntifraudEngine:
    def __init__(
        self,
        redis: Redis,
        graph: GraphStore,
        *,
        timezone: str = "Asia/Almaty",
        cooling_off_minutes: int = 15,
        allow_demo_overrides: bool = True,
        allow_model_training: bool = True,
        use_virtual_wallet: bool = True,
        observe_familiar_calls: bool = False,
        shared_graph_reads: bool = False,
    ) -> None:
        self.graph = graph
        self.shared_graph_reads = shared_graph_reads
        self.redis = redis
        self.velocity = VelocityCounters(redis)
        self._tz = ZoneInfo(timezone)
        self.cooling_off_minutes = cooling_off_minutes
        self.allow_demo_overrides = allow_demo_overrides
        self.use_virtual_wallet = use_virtual_wallet
        self._pending_settlements: dict[str, TransferContext] = {}
        self.synchronizer: Callable[[], Awaitable[None]] | None = None
        # Pilot startup validates the prebuilt artifact; it never silently trains
        # a replacement model. Demo mode retains deterministic auto-training.
        self.model: RiskScorer = (
            get_model() if allow_model_training else get_model(allow_training=False)
        )
        self.call_observer: FamiliarModel | None = None
        if observe_familiar_calls:
            try:
                self.call_observer = load_expert()
            except (OSError, ValidationError):
                logging.getLogger(__name__).warning("Familiar-call observation unavailable")

    # ------------------------------------------------------------------ public
    async def ensure_consistent(self) -> None:
        """Drain the durable projection queue before serving a new transfer operation."""
        if self.synchronizer is not None:
            await self.synchronizer()
        else:
            await self.flush_settlements()

    def trusted_context(self, ctx: TransferContext, *, known_device_id: str) -> TransferContext:
        """Derive authoritative time/relationship flags outside the demo environment.

        Device identifiers still require a trusted upstream banking session in a real
        deployment. A service API key does not authenticate the customer or their device.
        Browser biometrics remain advisory inputs, never identity evidence.
        """
        if self.allow_demo_overrides:
            return ctx
        return replace(
            ctx,
            occurred_at=datetime.now(UTC),
            is_new_recipient=not self.graph.has_transfer(ctx.sender_id, ctx.recipient_id),
            is_new_device=not known_device_id or ctx.device_id != known_device_id,
        )

    async def record_settled(self, ctx: TransferContext) -> None:
        """Persist committed movement; keep failed writes for fail-closed recovery.

        The database is authoritative. Startup replays recent approved transactions,
        and an in-process failed Redis write is retried before any further scoring.
        """
        self._pending_settlements.setdefault(ctx.tx_id, ctx)
        await self.flush_settlements()

    async def flush_settlements(self) -> None:
        for tx_id, ctx in tuple(self._pending_settlements.items()):
            await self.velocity.record_settled(
                tx_id=ctx.tx_id,
                sender_id=ctx.sender_id,
                recipient_id=ctx.recipient_id,
                amount=ctx.amount,
                ts=ctx.occurred_at.timestamp(),
            )
            self._pending_settlements.pop(tx_id, None)

    async def evaluate(self, ctx: TransferContext, *, record_attempt: bool = True) -> Evaluation:
        t0 = time.perf_counter()
        await self.flush_settlements()

        local = ctx.occurred_at.astimezone(self._tz)
        is_night = local.hour in NIGHT_HOURS
        ratio = ctx.amount / ctx.sender_avg_amount if ctx.sender_avg_amount > 0 else 1.0
        night_spike = is_night and ratio >= AMOUNT_SPIKE_RATIO
        post_call_request = ctx.payment_requested_after_call and not ctx.active_call
        # New-payee review uses the settled relationship, including in demo mode.
        # Direct scorers without the locked SQL observation use the settled graph.
        new_payee = (
            ctx.settled_payee_is_new if post_call_request or night_spike else ctx.is_new_recipient
        )
        is_new_recipient = (
            new_payee
            if new_payee is not None
            else not self.graph.has_transfer(ctx.sender_id, ctx.recipient_id)
        )
        behavioral = self._behavioral(ctx, is_new_recipient, ratio, local, is_night)
        t1 = time.perf_counter()

        snapshot = (
            await self.velocity.record_and_snapshot(
                tx_id=ctx.tx_id,
                sender_id=ctx.sender_id,
                recipient_id=ctx.recipient_id,
                amount=ctx.amount,
                ts=ctx.occurred_at.timestamp(),
            )
            if record_attempt
            else await self.velocity.snapshot(
                sender_id=ctx.sender_id,
                recipient_id=ctx.recipient_id,
                ts=ctx.occurred_at.timestamp(),
            )
        )
        velocity = self._velocity(ctx, snapshot)
        now_ts = ctx.occurred_at.timestamp()
        new_payments = self._new_payee_payments(ctx, snapshot)
        pair_today = [p for p in new_payments if p.recipient_id == ctx.recipient_id]
        probe = find_probe(pair_today, ctx.amount, now_ts)
        if probe is not None:
            if not is_new_recipient:
                is_new_recipient = True
                behavioral = self._behavioral(ctx, True, ratio, local, is_night)
            pressure = ctx.active_call or ctx.payment_requested_after_call
            behavioral.append(
                _reason(
                    PROBE_RULE,
                    LAYER_BEHAVIORAL,
                    W_PROBE_UNDER_PRESSURE if pressure else 0,
                    probe_kzt=probe.amount,
                    minutes=probe.minutes_ago,
                    window_minutes=PROBE_WINDOW_S // 60,
                    test=explain.fmt_tenge(probe.amount, with_tiyn=True),
                    amount=explain.fmt_tenge(ctx.amount, with_tiyn=True),
                )
            )
        t2 = time.perf_counter()

        recipient_metrics = self.graph.metrics(ctx.recipient_id)
        if ctx.recipient_flagged is not None:
            # A projection rebuild may swap the resident graph while Redis is
            # awaited. The locked SQL recipient remains authoritative for flags.
            recipient_metrics = replace(recipient_metrics, flagged=ctx.recipient_flagged)
        graph = self._graph(ctx, recipient_metrics, is_new_recipient)
        if record_attempt and self.allow_demo_overrides:
            self.graph.link_device(ctx.sender_id, ctx.device_id)
        t3 = time.perf_counter()

        network = _corroborate([*velocity, *graph])
        features = Features(
            amount_ratio=ratio,
            night_hour=is_night,
            new_recipient=is_new_recipient,
            active_call=ctx.active_call,
            deposit_withdrawal=ctx.from_deposit,
            fan_in_velocity=snapshot.recipient_in.distinct("30m"),
            transit_ratio=recipient_metrics.transit_ratio,
            paste_detected=ctx.pasted_recipient,
            typing_speed_cps=(
                ctx.recipient_input_length * 1000 / ctx.typing_duration_ms
                if ctx.recipient_input_length is not None and ctx.typing_duration_ms
                else -1.0
            ),
            hesitation_ms=ctx.hesitation_ms if ctx.hesitation_ms is not None else -1,
            hesitation_count=ctx.hesitation_count,
            new_device=ctx.is_new_device,
            independent_warning=any(r.score_delta > 0 for r in network)
            or any(r.code not in {"ACTIVE_CALL", "AMOUNT_SPIKE"} for r in behavioral),
        )
        prediction = self.model.score(features)
        shadow = self._observe_call(features) if record_attempt else None
        t_ml = time.perf_counter()
        reasons = sorted([*behavioral, *network], key=lambda r: (-r.score_delta, r.code))
        raw = sum(r.score_delta for r in reasons)
        # Bounded residual blend: preserve rule floors; weak synthetic probabilities
        # add no friction. ML can add at most 15 points and cannot itself justify a block.
        uplift_basis = (
            prediction.uplift_score if prediction.uplift_score is not None else prediction.score
        )
        ml_delta = round(0.25 * max(0.0, uplift_basis - 40.0))
        block_evidence = ctx.duress or any(r.code in HARD_BLOCK_EVIDENCE for r in network)
        rule_score = max(0, min(100 if block_evidence else BEHAVIORAL_ONLY_CAP, raw))
        if prediction.review_threshold is not None:
            ml_delta = (
                min(15, max(0, COOLING_OFF_THRESHOLD - rule_score))
                if prediction.score >= prediction.review_threshold
                else 0
            )
        # Preserve all rule floors, but ML may cross into BLOCKED only with
        # corroborated recipient-side mule evidence. A sender pass-through signal
        # by itself still gets the existing questionnaire, not an ML-only block.
        corroborated = any(r.code in MULE_CORROBORATION for r in network)
        cap = 100 if corroborated else max(rule_score, BEHAVIORAL_ONLY_CAP)
        score = min(cap, rule_score + ml_delta)
        if score > rule_score:
            reasons.append(
                _reason(
                    "ML_RISK_UPLIFT",
                    LAYER_ML,
                    score - rule_score,
                    ml_score=round(uplift_basis, 2),
                )
            )
            reasons.sort(key=lambda r: (-r.score_delta, r.code))
        step_up = prediction.step_up_threshold
        specialist = prediction.step_up_score
        if (
            step_up is not None
            and specialist is not None
            and is_new_recipient
            and specialist >= step_up
            and score < COOLING_OFF_THRESHOLD
        ):
            # A confident model on a first payment to a new payee asks the questionnaire.
            # It is a floor at the pause threshold: it never blocks and never adds to a
            # score that rules already put at or above the pause.
            reasons.append(
                _reason(
                    ML_STEP_UP_RULE,
                    LAYER_ML,
                    COOLING_OFF_THRESHOLD - score,
                    ml_score=round(specialist, 2),
                    threshold=step_up,
                )
            )
            reasons.sort(key=lambda r: (-r.score_delta, r.code))
            score = COOLING_OFF_THRESHOLD
        if recipient_metrics.flagged and score < BLOCK_THRESHOLD:
            # An explicitly reviewed SOC flag is a hard guard, independent of
            # synthetic ML confidence. Attribute its floor to that graph reason.
            deficit = BLOCK_THRESHOLD - score
            reasons = [
                replace(
                    r,
                    score_delta=r.score_delta + deficit,
                    evidence={**r.evidence, "confirmed_flag_minimum": BLOCK_THRESHOLD},
                )
                if r.code == "RECIPIENT_FLAGGED"
                else r
                for r in reasons
            ]
            reasons.sort(key=lambda r: (-r.score_delta, r.code))
            score = BLOCK_THRESHOLD
        if ctx.stoplist_clients > 0:
            ceiling = max(score, BLOCK_THRESHOLD - 1)
            lifted = min(max(score + W_STOPLIST, COOLING_OFF_THRESHOLD), ceiling)
            reasons.append(
                _reason(
                    "RECIPIENT_STOPLISTED",
                    LAYER_GRAPH,
                    lifted - score,
                    n=ctx.stoplist_clients,
                    window_hours=72,
                )
            )
            reasons.sort(key=lambda r: (-r.score_delta, r.code))
            score = lifted
        established = (
            self._established(ctx, is_new_recipient, ratio, now_ts)
            if score >= COOLING_OFF_THRESHOLD
            else None
        )
        if established is not None and not any(r.code in ESTABLISHED_BLOCKERS for r in reasons):
            explains = ESTABLISHED_EXPLAINS[established.kind]
            remaining = min(
                score, sum(max(0, r.score_delta) for r in reasons if r.code not in explains)
            )
            if remaining < score:
                neutralised = sorted({r.code for r in reasons if r.code in explains})
                reasons.append(
                    _reason(
                        ESTABLISHED_RULE,
                        LAYER_GRAPH,
                        remaining - score,
                        kind=established.kind,
                        neutralised=neutralised,
                        **established.evidence,
                    )
                )
                reasons.sort(key=lambda r: (-r.score_delta, r.code))
                score = remaining
        pair = ctx.first_day_payee
        if pair is None:
            recent = snapshot.settled_payee
            if recent.count == self.graph.transfer_count(ctx.sender_id, ctx.recipient_id):
                pair = recent
        if pair is not None and pair.count >= 2:
            total = round(pair.total + ctx.amount, 2)
            threshold = split_total_threshold(ctx.sender_avg_amount)
            # A single large purchase and token follow-ups are not a split.
            if total >= threshold and max(pair.largest, ctx.amount) * 5 <= total * 4:
                deficit = max(0, COOLING_OFF_THRESHOLD - score)
                reasons.append(
                    _reason(
                        SPLIT_RULE,
                        LAYER_VELOCITY,
                        deficit,
                        settled_count=pair.count,
                        n=pair.count + 1,
                        settled_amount_kzt=round(pair.total, 2),
                        total_kzt=total,
                        threshold_kzt=threshold,
                        window_hours=24,
                        amount=explain.fmt_tenge(total, with_tiyn=True),
                    )
                )
                score += deficit
                reasons.sort(key=lambda r: (-r.score_delta, r.code))
        if is_new_recipient or pair_today:
            limits = self._new_payee_limits(ctx, new_payments, now_ts, score, reasons)
            for reason in limits:
                reasons.append(reason)
                score += reason.score_delta
            if limits:
                reasons.sort(key=lambda r: (-r.score_delta, r.code))
        history = ctx.payee_history
        if history is None and not is_new_recipient:
            known = self.graph.pair_history(ctx.sender_id, ctx.recipient_id)
            history = PayeeHistory(*known) if known is not None else None
        # A pair known from an aggregate predates the ledger: its age and amounts are unknown.
        aggregate = self.graph.pair_has_aggregate_history(ctx.sender_id, ctx.recipient_id)
        escalation = None if aggregate else find_escalation(history, ctx.amount, now_ts)
        if escalation is not None:
            deficit = max(0, COOLING_OFF_THRESHOLD - score)
            reasons.append(
                _reason(
                    ESCALATION_RULE,
                    LAYER_VELOCITY,
                    deficit,
                    previous_kzt=escalation.previous,
                    days=escalation.days,
                    window_days=ESTABLISHED_PAIR_MIN_AGE_S // 86_400,
                    previous=explain.fmt_tenge(escalation.previous, with_tiyn=True),
                    amount=explain.fmt_tenge(ctx.amount, with_tiyn=True),
                )
            )
            score += deficit
            reasons.sort(key=lambda r: (-r.score_delta, r.code))
        if is_new_recipient and night_spike:
            deficit = max(0, COOLING_OFF_THRESHOLD - score)
            reasons.append(
                _reason(
                    NEW_PAYEE_NIGHT_RULE,
                    LAYER_BEHAVIORAL,
                    deficit,
                    ratio=explain.fmt_ratio(ratio),
                    time=local.strftime("%H:%M"),
                )
            )
            score += deficit
        reported_request = post_call_request and (
            is_new_recipient or is_large_first_day_followup(pair, ctx.amount, ctx.sender_avg_amount)
        )
        if reported_request:
            # A customer report can require verification. It must not increase an
            # independently justified hold/block or push ML over the block threshold.
            deficit = max(0, COOLING_OFF_THRESHOLD - score)
            evidence: dict[str, Any] = {"source": "customer_report"}
            if not is_new_recipient and pair is not None:
                evidence.update(
                    settled_count=pair.count,
                    previous_amount_kzt=pair.total,
                    window_hours=24,
                )
            reasons.append(_reason(POST_CALL_PAYMENT_RULE, LAYER_BEHAVIORAL, deficit, **evidence))
            score += deficit
        if (is_new_recipient and night_spike) or reported_request:
            reasons.sort(key=lambda r: (-r.score_delta, r.code))
        if (
            score < COOLING_OFF_THRESHOLD
            and ctx.active_hold_id is not None
            and ctx.active_hold_until is not None
        ):
            # This is a bounded review requirement, not another arbitrary risk
            # weight. It can only raise the decision to the existing hold floor;
            # independently justified holds retain their own full review window.
            deficit = max(0, COOLING_OFF_THRESHOLD - score)
            reasons.append(
                _reason(
                    ACTIVE_HOLD_RULE,
                    LAYER_BEHAVIORAL,
                    deficit,
                    source="server",
                    original_transaction_id=ctx.active_hold_id,
                    cooling_off_until=ctx.active_hold_until.isoformat(),
                    recipient_changed=ctx.active_hold_recipient_changed,
                    minimum_score=COOLING_OFF_THRESHOLD,
                )
            )
            score += deficit
            reasons.sort(key=lambda r: (-r.score_delta, r.code))
        decision = decide(score)
        head_kk, head_ru = explain.headline(
            decision,
            minutes=self.cooling_off_minutes,
            continuing_hold=any(r.code == ACTIVE_HOLD_RULE for r in reasons),
            post_call_request=reported_request,
            night_spike=is_new_recipient and night_spike,
        )
        t4 = time.perf_counter()

        return Evaluation(
            tx_id=ctx.tx_id,
            score=score,
            decision=decision,
            reasons=reasons,
            is_new_recipient=is_new_recipient,
            latency_ms=round((t4 - t0) * 1000, 3),
            layer_latency_ms={
                LAYER_BEHAVIORAL: round((t1 - t0) * 1000, 3),
                LAYER_VELOCITY: round((t2 - t1) * 1000, 3),
                LAYER_GRAPH: round((t3 - t2) * 1000, 3),
                LAYER_ML: round((t_ml - t3) * 1000, 3),
                "decision": round((t4 - t_ml) * 1000, 3),
            },
            velocity=snapshot,
            recipient_graph=recipient_metrics,
            headline_kk=head_kk,
            headline_ru=head_ru,
            cooling_off_minutes=self.cooling_off_minutes,
            ml_score=round(prediction.score, 4),
            ml_base_score=round(prediction.base_score, 4),
            ml_contributors=prediction.contributors[:5],
            ml_model_version=prediction.model_version,
            ml_explanation_method=prediction.explanation_method,
            shadow_prediction=shadow,
        )

    def _established(
        self, ctx: TransferContext, is_new_recipient: bool, ratio: float, now: float
    ) -> Established | None:
        """An established payee or a recurring collection account, with no pressure."""
        if pressure_signals(ctx):
            return None
        history = ctx.payee_history
        if history is None and not is_new_recipient:
            known = self.graph.pair_history(ctx.sender_id, ctx.recipient_id)
            history = PayeeHistory(*known) if known is not None else None
        if (
            not is_new_recipient
            and history is not None
            and history.count >= ESTABLISHED_PAIR_MIN_SETTLED
            and now - history.first_at >= ESTABLISHED_PAIR_MIN_AGE_S
        ):
            return Established(
                "payee",
                {
                    "settled_count": history.count,
                    "days": int((now - history.first_at) // 86_400),
                },
            )
        if ctx.amount > COLLECTION_SHARE_MAX_KZT or ratio > 1:
            return None
        account = ctx.recipient_history
        if account is None:
            account = RecipientHistory(
                *self.graph.aged_counterparties(
                    ctx.recipient_id, now - COLLECTION_ACCOUNT_MIN_AGE_S
                )
            )
        if account.first_at is None or account.aged_counterparties < (
            COLLECTION_MIN_AGED_COUNTERPARTIES
        ):
            return None
        return Established(
            "collection",
            {
                "counterparties": account.aged_counterparties,
                "account_days": int((now - account.first_at) // 86_400),
                "amount": explain.fmt_tenge(ctx.amount),
            },
        )

    def _observe_call(self, features: Features) -> Prediction | None:
        if self.call_observer is None or not eligible(features):
            return None
        try:
            return self.call_observer.score(features)
        except (ArithmeticError, ValueError):
            # An invalid optional artifact must not interrupt the payment path.
            self.call_observer = None
            logging.getLogger(__name__).warning("Disabled invalid familiar-call observer")
            return None

    def apply_transfer(self, ctx: TransferContext) -> None:
        """Commit a released (approved) transfer into the money-flow graph."""
        self.graph.add_transfer(
            ctx.sender_id,
            ctx.recipient_id,
            ctx.amount,
            ts=ctx.occurred_at.timestamp(),
            transaction_id=ctx.tx_id,
        )

    def _new_payee_payments(
        self, ctx: TransferContext, snap: VelocitySnapshot
    ) -> tuple[SettledPayment, ...]:
        if ctx.new_payee_payments is not None:
            return ctx.new_payee_payments
        # A payee is new today when its whole settled history fits in the 24h window.
        counts = Counter(p.recipient_id for p in snap.settled_sender_payments)
        fresh = {
            payee
            for payee, n in counts.items()
            if n == self.graph.transfer_count(ctx.sender_id, payee)
        }
        return tuple(p for p in snap.settled_sender_payments if p.recipient_id in fresh)

    def _new_payee_limits(
        self,
        ctx: TransferContext,
        payments: tuple[SettledPayment, ...],
        now: float,
        score: int,
        reasons: list[RiskReason],
    ) -> list[RiskReason]:
        """Both rules raise the decision to the questionnaire at most; neither blocks."""
        out: list[RiskReason] = []
        total = round(fsum(p.amount for p in payments) + ctx.amount, 2)
        if total >= NEW_PAYEE_DAILY_LIMIT_KZT:
            deficit = max(0, COOLING_OFF_THRESHOLD - score)
            score += deficit
            out.append(
                _reason(
                    NEW_PAYEE_LIMIT_RULE,
                    LAYER_VELOCITY,
                    deficit,
                    n=len(payments) + 1,
                    payees=len({p.recipient_id for p in payments} | {ctx.recipient_id}),
                    total_kzt=total,
                    limit_kzt=NEW_PAYEE_DAILY_LIMIT_KZT,
                    window_hours=24,
                    amount=explain.fmt_tenge(total, with_tiyn=True),
                    limit=explain.fmt_tenge(NEW_PAYEE_DAILY_LIMIT_KZT),
                )
            )
        if any(r.code == SPLIT_RULE for r in reasons):
            return out  # Repeated payments to one payee already have their own rule.
        recent = [p for p in payments if now - SPLIT_PATTERN_WINDOW_S < p.at <= now]
        if len(recent) + 1 < SPLIT_PATTERN_MIN_PAYMENTS:
            return out
        group = {ctx.recipient_id} | self.graph.device_peers(ctx.recipient_id)
        linked = [p for p in recent if p.recipient_id in group]
        payees = {p.recipient_id for p in linked} | {ctx.recipient_id}
        split_total = round(fsum(p.amount for p in linked) + ctx.amount, 2)
        largest = max([ctx.amount, *(p.amount for p in linked)])
        threshold = split_total_threshold(ctx.sender_avg_amount)
        if (
            len(linked) + 1 >= SPLIT_PATTERN_MIN_PAYMENTS
            and len(payees) >= 2
            and split_total >= threshold
            and largest * 5 <= split_total * 4
        ):
            out.append(
                _reason(
                    SPLIT_PATTERN_RULE,
                    LAYER_VELOCITY,
                    max(0, COOLING_OFF_THRESHOLD - score),
                    n=len(linked) + 1,
                    payees=len(payees),
                    total_kzt=split_total,
                    threshold_kzt=threshold,
                    window_minutes=SPLIT_PATTERN_WINDOW_S // 60,
                    amount=explain.fmt_tenge(split_total, with_tiyn=True),
                )
            )
        return out

    # --------------------------------------------------------------- layer 1
    def _behavioral(
        self,
        ctx: TransferContext,
        is_new_recipient: bool,
        ratio: float,
        local: datetime,
        is_night: bool,
    ) -> list[RiskReason]:
        out: list[RiskReason] = []
        if ctx.new_region and (ctx.is_new_device or (ctx.active_call and is_new_recipient)):
            if ctx.new_region == "country":
                out.append(_reason("NEW_SESSION_COUNTRY", LAYER_BEHAVIORAL, 8))
            elif ctx.new_region == "city":
                out.append(_reason("NEW_SESSION_CITY", LAYER_BEHAVIORAL, 5))
        if ctx.duress:
            out.append(_reason("DURESS_SIGNAL", LAYER_BEHAVIORAL, W_DURESS))
        if ctx.active_call:
            out.append(_reason("ACTIVE_CALL", LAYER_BEHAVIORAL, W_ACTIVE_CALL))
        if ctx.active_call and ctx.pasted_recipient:
            out.append(_reason("PASTED_DURING_CALL", LAYER_BEHAVIORAL, 15))
        if ctx.active_call and ctx.bank_call_denied:
            out.append(_reason("BANK_CALL_DENIED", LAYER_BEHAVIORAL, W_BANK_CALL_DENIED))
        if ctx.from_deposit:
            out.append(_reason("DEPOSIT_WITHDRAWAL", LAYER_BEHAVIORAL, W_DEPOSIT))
        if is_new_recipient:
            out.append(_reason("NEW_RECIPIENT", LAYER_BEHAVIORAL, W_NEW_RECIPIENT))
        if ratio >= AMOUNT_SPIKE_RATIO:
            out.append(
                _reason(
                    "AMOUNT_SPIKE",
                    LAYER_BEHAVIORAL,
                    W_AMOUNT_10X if ratio >= 10 else W_AMOUNT_3X,
                    ratio=explain.fmt_ratio(ratio),
                    amount=explain.fmt_tenge(ctx.amount),
                    avg=explain.fmt_tenge(ctx.sender_avg_amount),
                )
            )
        if ctx.is_new_device:
            out.append(_reason("NEW_DEVICE", LAYER_BEHAVIORAL, W_NEW_DEVICE))
        if is_night:
            out.append(
                _reason("NIGHT_HOURS", LAYER_BEHAVIORAL, W_NIGHT, time=local.strftime("%H:%M"))
            )
        if ctx.active_call and (ctx.from_deposit or is_new_recipient):
            out.append(_reason("SOCIAL_ENGINEERING_PATTERN", LAYER_BEHAVIORAL, W_SE_PATTERN))
        if ctx.is_new_device and is_night:
            out.append(_reason("ACCOUNT_TAKEOVER_PATTERN", LAYER_BEHAVIORAL, W_ATO_PATTERN))
        if ctx.recent_loan_kzt > 0 and ctx.amount >= LOAN_LARGE_TRANSFER_KZT:
            out.append(
                _reason(
                    "LOAN_LAST_24H",
                    LAYER_BEHAVIORAL,
                    W_LOAN_LAST_24H,
                    loan=explain.fmt_tenge(ctx.recent_loan_kzt),
                    amount=explain.fmt_tenge(ctx.amount),
                )
            )
        if ctx.screen_share_active or ctx.remote_access_apps:
            out.append(
                _reason(
                    "REMOTE_ACCESS_APP",
                    LAYER_BEHAVIORAL,
                    W_SCREEN_SHARE if ctx.screen_share_active else W_REMOTE_APP,
                    apps=", ".join(ctx.remote_access_apps) or "screen_share",
                    screen_share=ctx.screen_share_active,
                )
            )
        breach = self._rule_breach(ctx, is_new_recipient, is_night)
        if breach:
            out.append(
                _reason(
                    "CLIENT_RULE_BREACH",
                    LAYER_BEHAVIORAL,
                    W_CLIENT_RULE_BREACH,
                    rules=",".join(breach),
                    limit=explain.fmt_tenge(ctx.rule_max_new_recipient_kzt or 0),
                    amount=explain.fmt_tenge(ctx.amount),
                )
            )
        return out

    @staticmethod
    def _rule_breach(ctx: TransferContext, is_new_recipient: bool, is_night: bool) -> list[str]:
        broken: list[str] = []
        limit = ctx.rule_max_new_recipient_kzt
        if limit is not None and is_new_recipient and ctx.amount > limit:
            broken.append("max_new_recipient")
        if ctx.rule_night_off and is_night:
            broken.append("night_off")
        return broken

    # --------------------------------------------------------------- layer 2a
    def _velocity(self, ctx: TransferContext, snap: VelocitySnapshot) -> list[RiskReason]:
        out: list[RiskReason] = []
        burst = snap.sender_out.count("10m")
        if burst >= SENDER_BURST_10M:
            out.append(_reason("SENDER_BURST", LAYER_VELOCITY, W_SENDER_BURST, n=burst))

        # Fan-in counts DISTINCT senders: one customer repeatedly paying a known
        # recipient is not a drop hub.
        fan_in_30m = snap.recipient_in.distinct("30m")
        fan_in_1h = snap.recipient_in.distinct("1h")
        if fan_in_30m >= HUB_FAN_IN_30M:
            out.append(_reason("DROP_HUB_FAN_IN", LAYER_VELOCITY, W_HUB_FAN_IN, n=fan_in_30m))
        elif fan_in_1h >= FAN_IN_1H:
            out.append(_reason("FAN_IN_VELOCITY", LAYER_VELOCITY, W_FAN_IN, n=fan_in_1h))

        r_in = snap.settled_recipient_in.volume("1h")
        r_out = snap.settled_recipient_out.volume("1h")
        if snap.settled_recipient_in.distinct("1h") >= PASS_THROUGH_MIN_IN and r_in > 0:
            ratio = r_out / r_in
            if ratio >= CASHOUT_RATIO:
                out.append(
                    _reason(
                        "RECIPIENT_INSTANT_CASHOUT",
                        LAYER_VELOCITY,
                        W_INSTANT_CASHOUT,
                        pct=min(100, round(ratio * 100)),
                    )
                )

        s_in_n = snap.settled_sender_in.distinct("1h")
        s_in = snap.settled_sender_in.volume("1h")
        if s_in_n >= PASS_THROUGH_MIN_IN and s_in > 0:
            # Hypothetical cash-out includes this attempt, never other uncommitted attempts.
            ratio = (snap.settled_sender_out.volume("1h") + ctx.amount) / s_in
            if ratio >= CASHOUT_RATIO:
                out.append(
                    _reason(
                        "SENDER_PASS_THROUGH",
                        LAYER_VELOCITY,
                        W_PASS_THROUGH,
                        n=s_in_n,
                        pct=min(100, round(ratio * 100)),
                    )
                )
        return out

    # --------------------------------------------------------------- layer 2b
    def _graph(
        self, ctx: TransferContext, rm: GraphMetrics, is_new_recipient: bool
    ) -> list[RiskReason]:
        out: list[RiskReason] = []
        senders = rm.in_degree + (1 if is_new_recipient else 0)
        if senders >= MANY_SENDERS_HIGH:
            out.append(
                _reason("RECIPIENT_MANY_SENDERS", LAYER_GRAPH, W_MANY_SENDERS_HIGH, n=senders)
            )
        elif senders >= MANY_SENDERS:
            out.append(_reason("RECIPIENT_MANY_SENDERS", LAYER_GRAPH, W_MANY_SENDERS, n=senders))

        if rm.in_degree >= TRANSIT_MIN_SENDERS and rm.transit_ratio >= TRANSIT_RATIO:
            out.append(
                _reason(
                    "RECIPIENT_TRANSIT_RATIO",
                    LAYER_GRAPH,
                    W_TRANSIT,
                    ratio=f"{rm.transit_ratio:.2f}".replace(".", ","),
                )
            )
        if (
            ctx.shared_network_size >= 2
            and is_new_recipient
            and (ctx.active_call or ctx.is_new_device)
        ):
            out.append(_reason("SHARED_IP_CLUSTER", LAYER_GRAPH, 4))
        if rm.shared_device_accounts >= SHARED_DEVICE_MIN:
            out.append(
                _reason(
                    "RECIPIENT_SHARED_DEVICE",
                    LAYER_GRAPH,
                    W_RECIPIENT_SHARED_DEVICE,
                    n=rm.shared_device_accounts,
                )
            )
        others_on_device = self.graph.accounts_on_device(ctx.device_id) - {ctx.sender_id}
        if len(others_on_device) >= SHARED_DEVICE_MIN:
            out.append(
                _reason(
                    "SENDER_DEVICE_SHARED",
                    LAYER_GRAPH,
                    W_SENDER_DEVICE_SHARED,
                    n=len(others_on_device),
                )
            )
        if rm.flagged:
            out.append(_reason("RECIPIENT_FLAGGED", LAYER_GRAPH, W_FLAGGED))
        return out
