"""Pilot kit: replay a bank's own labelled transfer history through the real engine.

A bank runs this inside its perimeter before any integration. Transfers are scored in
time order by the same AntifraudEngine as the API, but nothing is held: every transfer
is applied as it really happened (shadow mode), so the state never depends on Saq Bol's
decisions and threshold what-ifs over the recorded scores are exact.

Input is pseudonymous: the kit refuses columns that look like personal identifiers, and
its outputs carry only the bank's own transfer IDs.
"""

from __future__ import annotations

import csv
import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Final, Literal
from zoneinfo import ZoneInfo

from app.ml.features import Features
from app.ml.model import Prediction, RiskScorer
from app.models.entities import TransactionStatus
from app.services.antifraud import (
    BLOCK_THRESHOLD,
    COOLING_OFF_THRESHOLD,
    ML_STEP_UP_RULE,
    AntifraudEngine,
    TransferContext,
)
from app.services.graph import GraphCapacityError, GraphStore
from app.services.velocity import VelocityCapacityError

Label = Literal["fraud", "legit", "unknown"]

REQUIRED: Final = ("transfer_id", "occurred_at", "sender_ref", "recipient_ref", "amount_kzt")
BOOL_SIGNALS: Final = (
    "active_call",
    "from_deposit",
    "pasted_recipient",
    "new_device",
    "screen_share",
    "payment_requested_after_call",
)
INT_SIGNALS: Final = ("typing_duration_ms", "hesitation_count")
OPTIONAL: Final = (
    "device_ref",
    "sender_avg_amount_kzt",
    "label",
    "case_id",
    "scheme",
    *BOOL_SIGNALS,
    *INT_SIGNALS,
)
# Raw identifiers never enter the kit. Hash them into *_ref columns first.
FORBIDDEN: Final = frozenset(
    {
        "iin",
        "bin",
        "phone",
        "phone_number",
        "name",
        "full_name",
        "first_name",
        "last_name",
        "iban",
        "card",
        "card_number",
        "pan",
        "email",
        "address",
        "passport",
    }
)
TRUE: Final = frozenset({"1", "true", "yes", "y", "да", "иә"})
FALSE: Final = frozenset({"0", "false", "no", "n", "нет", "жоқ"})
FRAUD: Final = frozenset({"fraud", "1", "мошенничество", "алаяқтық"})
LEGIT: Final = frozenset({"legit", "0", "honest", "честный", "адал"})
MAX_ERRORS: Final = 20
# Score thresholds the curve sweeps; the production pause is 40 and the block is 75.
SWEEP: Final = tuple(range(30, 96, 5))
STEP_UP_CANDIDATES: Final = (50.0, 55.0, 60.0, 65.0, 70.0, 75.0, 80.0, 85.0, 90.0, 95.0)
AMOUNT_BUCKETS: Final = ((50_000.0, "< 50 000 ₸"), (300_000.0, "50 000–300 000 ₸"))


class PilotInputError(ValueError):
    """The input cannot be scored as given; nothing was replayed."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


@dataclass(frozen=True, slots=True)
class BankTransfer:
    transfer_id: str
    occurred_at: datetime
    sender_ref: str
    recipient_ref: str
    amount: float
    label: Label
    case_id: str
    scheme: str | None = None
    device_ref: str | None = None
    sender_avg_amount: float | None = None
    signals: dict[str, bool | int | None] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Scored:
    transfer: BankTransfer
    score: int | None  # None: the engine refused (capacity), no decision
    decision: str
    reasons: tuple[str, ...]
    ml_score: float | None
    step_up_score: float | None
    step_up_delta: int
    is_new_recipient: bool | None
    latency_ms: float | None

    @property
    def paused_by_step_up_only(self) -> bool:
        return self.score is not None and self.score - self.step_up_delta < COOLING_OFF_THRESHOLD


class _Recording:
    """Wrap the engine's model to keep the v4 new-payee probability per transfer."""

    def __init__(self, inner: RiskScorer) -> None:
        self.inner = inner
        self.last: Prediction | None = None

    def score(self, features: Features) -> Prediction:
        self.last = self.inner.score(features)
        return self.last


# ---------------------------------------------------------------- parsing
def _bool(raw: str, column: str, row: int, problems: list[str]) -> bool | None:
    value = raw.strip().lower()
    if not value:
        return None
    if value in TRUE:
        return True
    if value in FALSE:
        return False
    problems.append(f"row {row}: {column} must be true/false, got {raw!r}")
    return None


def _int(raw: str, column: str, row: int, problems: list[str]) -> int | None:
    value = raw.strip()
    if not value:
        return None
    try:
        parsed = int(value)
    except ValueError:
        problems.append(f"row {row}: {column} must be an integer, got {raw!r}")
        return None
    if parsed < 0:
        problems.append(f"row {row}: {column} must not be negative")
        return None
    return parsed


def _label(raw: str, unlabelled: Label, row: int, problems: list[str]) -> Label:
    value = raw.strip().lower()
    if not value:
        return unlabelled
    if value in FRAUD:
        return "fraud"
    if value in LEGIT:
        return "legit"
    if value == "unknown":
        return "unknown"
    problems.append(f"row {row}: label must be fraud/legit/unknown, got {raw!r}")
    return "unknown"


def parse_rows(
    rows: Iterable[dict[str, str]],
    columns: Sequence[str],
    *,
    timezone: str = "Asia/Almaty",
    unlabelled: Label = "legit",
) -> list[BankTransfer]:
    """Validate the whole file first; any problem refuses the replay (fail closed)."""
    names = [c.strip().lower() for c in columns]
    problems: list[str] = []
    pii = sorted(set(names) & FORBIDDEN)
    if pii:
        problems.append(
            "personal identifier columns are not accepted: "
            + ", ".join(pii)
            + ". Replace them with pseudonymous *_ref values"
        )
    missing = [c for c in REQUIRED if c not in names]
    if missing:
        problems.append("missing required columns: " + ", ".join(missing))
    if problems:
        raise PilotInputError(problems)
    tz = ZoneInfo(timezone)
    seen: set[str] = set()
    out: list[BankTransfer] = []
    for index, raw_row in enumerate(rows, start=2):  # row 1 is the header
        row = {k.strip().lower(): (v or "") for k, v in raw_row.items() if k is not None}
        before = len(problems)
        tid = row["transfer_id"].strip()
        sender = row["sender_ref"].strip()
        recipient = row["recipient_ref"].strip()
        if not tid or not sender or not recipient:
            problems.append(f"row {index}: transfer_id, sender_ref and recipient_ref are required")
        if tid in seen:
            problems.append(f"row {index}: duplicate transfer_id {tid!r}")
        seen.add(tid)
        if sender and sender == recipient:
            problems.append(f"row {index}: sender_ref equals recipient_ref")
        try:
            at = datetime.fromisoformat(row["occurred_at"].strip())
            at = at.replace(tzinfo=tz) if at.tzinfo is None else at
        except ValueError:
            problems.append(f"row {index}: occurred_at must be ISO 8601")
            at = datetime.now(UTC)
        try:
            amount = float(row["amount_kzt"].strip().replace(" ", "").replace(",", "."))
        except ValueError:
            amount = math.nan
        if not math.isfinite(amount) or amount <= 0:
            problems.append(f"row {index}: amount_kzt must be a positive number")
        avg_raw = row.get("sender_avg_amount_kzt", "").strip()
        avg: float | None = None
        if avg_raw:
            try:
                avg = float(avg_raw.replace(" ", "").replace(",", "."))
            except ValueError:
                problems.append(f"row {index}: sender_avg_amount_kzt must be a number")
        signals: dict[str, bool | int | None] = {}
        for column in BOOL_SIGNALS:
            if column in names:
                signals[column] = _bool(row.get(column, ""), column, index, problems)
        for column in INT_SIGNALS:
            if column in names:
                signals[column] = _int(row.get(column, ""), column, index, problems)
        label = _label(row.get("label", ""), unlabelled, index, problems)
        if len(problems) > before:
            if len(problems) >= MAX_ERRORS:
                break
            continue
        out.append(
            BankTransfer(
                transfer_id=tid,
                occurred_at=at.astimezone(UTC),
                sender_ref=sender,
                recipient_ref=recipient,
                amount=amount,
                label=label,
                case_id=row.get("case_id", "").strip() or tid,
                scheme=row.get("scheme", "").strip() or None,
                device_ref=row.get("device_ref", "").strip() or None,
                sender_avg_amount=avg,
                signals=signals,
            )
        )
    if problems:
        raise PilotInputError(problems[:MAX_ERRORS])
    if not out:
        raise PilotInputError(["the file has no transfers"])
    return out


def read_csv(
    path: str, *, timezone: str = "Asia/Almaty", unlabelled: Label = "legit"
) -> list[BankTransfer]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        return parse_rows(reader, reader.fieldnames or [], timezone=timezone, unlabelled=unlabelled)


# ---------------------------------------------------------------- replay
async def replay(
    transfers: Sequence[BankTransfer],
    *,
    warmup_days: int = 7,
    redis: Any = None,
) -> tuple[list[Scored], dict[str, Any]]:
    """Score every transfer after the warm-up; every transfer is applied as it happened."""
    if redis is None:
        try:
            from fakeredis import FakeAsyncRedis
        except ModuleNotFoundError as exc:  # pragma: no cover - depends on the image
            raise RuntimeError(
                "The pilot kit keeps state in memory and needs fakeredis: "
                "uv sync --group mobile-ephemeral (or the dev group)"
            ) from exc
        redis = FakeAsyncRedis()
    ordered = sorted(transfers, key=lambda t: (t.occurred_at, t.transfer_id))
    start = ordered[0].occurred_at
    scoring_from = start + timedelta(days=warmup_days)
    engine = AntifraudEngine(redis, GraphStore())
    recorder = _Recording(engine.model)
    engine.model = recorder
    totals: dict[str, float] = defaultdict(float)
    counts: Counter[str] = Counter()
    last_device: dict[str, str] = {}
    out: list[Scored] = []
    try:
        for t in ordered:
            avg = t.sender_avg_amount
            if avg is None:
                avg = totals[t.sender_ref] / counts[t.sender_ref] if counts[t.sender_ref] else 0.0
            new_device = t.signals.get("new_device")
            if new_device is None and t.device_ref is not None:
                known = last_device.get(t.sender_ref)
                new_device = known is not None and known != t.device_ref
            ctx = TransferContext(
                tx_id=t.transfer_id,
                sender_id=t.sender_ref,
                recipient_id=t.recipient_ref,
                amount=t.amount,
                device_id=t.device_ref or "",
                occurred_at=t.occurred_at,
                sender_avg_amount=avg,
                active_call=bool(t.signals.get("active_call")),
                from_deposit=bool(t.signals.get("from_deposit")),
                is_new_device=bool(new_device),
                pasted_recipient=bool(t.signals.get("pasted_recipient")),
                screen_share_active=bool(t.signals.get("screen_share")),
                payment_requested_after_call=bool(t.signals.get("payment_requested_after_call")),
                typing_duration_ms=_opt_int(t.signals.get("typing_duration_ms")),
                hesitation_count=_opt_int(t.signals.get("hesitation_count")) or 0,
            )
            if t.occurred_at >= scoring_from:
                recorder.last = None
                try:
                    result = await engine.evaluate(ctx)
                except (GraphCapacityError, VelocityCapacityError):
                    out.append(Scored(t, None, "no_decision", (), None, None, 0, None, None))
                else:
                    step = next((r for r in result.reasons if r.code == ML_STEP_UP_RULE), None)
                    prediction = recorder.last
                    out.append(
                        Scored(
                            transfer=t,
                            score=result.score,
                            decision=result.decision.value,
                            reasons=tuple(r.code for r in result.reasons),
                            ml_score=round(result.ml_score, 2),
                            step_up_score=None if prediction is None else prediction.step_up_score,
                            step_up_delta=step.score_delta if step is not None else 0,
                            is_new_recipient=result.is_new_recipient,
                            latency_ms=result.latency_ms,
                        )
                    )
            # Shadow: the bank executed the transfer, whatever Saq Bol would have said.
            await engine.record_settled(ctx)
            engine.apply_transfer(ctx)
            if t.device_ref is not None:
                if t.sender_ref not in last_device:
                    engine.graph.link_device(t.sender_ref, t.device_ref)
                last_device[t.sender_ref] = t.device_ref
            totals[t.sender_ref] += t.amount
            counts[t.sender_ref] += 1
    finally:
        await redis.aclose()
    meta = {
        "first_transfer": start.isoformat(),
        "last_transfer": ordered[-1].occurred_at.isoformat(),
        "scoring_from": scoring_from.isoformat(),
        "warmup_days": warmup_days,
        "model_version": getattr(recorder.inner, "version", None),
    }
    return out, meta


def _opt_int(value: bool | int | None) -> int | None:
    return None if value is None or isinstance(value, bool) else value


# ---------------------------------------------------------------- metrics
Flag = Any  # Callable[[Scored], bool]


def _paused(threshold: int) -> Flag:
    return lambda s: s.score is not None and s.score >= threshold


def _quality(rows: Sequence[Scored], flag: Flag, days: float, senders: int) -> dict[str, Any]:
    """Money from a case's first flagged transfer onward counts as stopped."""
    honest = [s for s in rows if s.transfer.label == "legit" and s.score is not None]
    cases: dict[str, list[Scored]] = defaultdict(list)
    for s in rows:
        if s.transfer.label == "fraud":
            cases[s.transfer.case_id].append(s)
    money = stopped = 0.0
    found = 0
    by_scheme: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for case_rows in cases.values():
        first = next((i for i, s in enumerate(case_rows) if flag(s)), None)
        scheme = case_rows[0].transfer.scheme or "—"
        by_scheme[scheme][1] += 1
        if first is not None:
            found += 1
            by_scheme[scheme][0] += 1
        for i, s in enumerate(case_rows):
            money += s.transfer.amount
            if first is not None and i >= first:
                stopped += s.transfer.amount
    flagged = sum(flag(s) for s in rows)
    return {
        "fraud_money_stopped": _ratio(stopped, money),
        "fraud_cases_found": _ratio(found, len(cases)),
        "honest_extra_pause_rate": _ratio(sum(flag(s) for s in honest), len(honest)),
        "flagged_per_day": round(flagged / days, 1) if days else None,
        "flagged_per_day_per_1000_senders": round(flagged / days / senders * 1000, 2)
        if days and senders
        else None,
        "cases_found_by_scheme": {
            k: {"found": v[0], "cases": v[1]} for k, v in sorted(by_scheme.items())
        },
    }


def _ratio(part: float, whole: float) -> float | None:
    return round(part / whole, 4) if whole else None


def _segments(rows: Sequence[Scored]) -> dict[str, list[Scored]]:
    seg: dict[str, list[Scored]] = defaultdict(list)
    for s in rows:
        t = s.transfer
        seg["recipient: new" if s.is_new_recipient else "recipient: known"].append(s)
        call = t.signals.get("active_call")
        if call is not None:
            seg["call: yes" if call else "call: no"].append(s)
        label = next((name for cap, name in AMOUNT_BUCKETS if t.amount < cap), "> 300 000 ₸")
        seg["amount: " + label].append(s)
    return dict(sorted(seg.items()))


def _psi(reference: Sequence[float], current: Sequence[float], bins: int = 10) -> float | None:
    """Population stability index over reference deciles; > 0.25 is a material shift."""
    if len(reference) < bins * 5 or len(current) < bins * 5:
        return None
    ordered = sorted(reference)
    edges = sorted({ordered[int(len(ordered) * q / bins)] for q in range(1, bins)})

    def shares(values: Sequence[float]) -> list[float]:
        counts = [0] * (len(edges) + 1)
        for v in values:
            counts[sum(v >= e for e in edges)] += 1
        return [max(c / len(values), 1e-4) for c in counts]

    ref, cur = shares(reference), shares(current)
    return round(sum((c - r) * math.log(c / r) for r, c in zip(ref, cur, strict=True)), 4)


def report(
    scored: Sequence[Scored],
    meta: dict[str, Any],
    *,
    pause_budget: float = 0.03,
    calibration_share: float = 0.5,
) -> dict[str, Any]:
    """Everything a bank's fraud and risk teams need to decide on a pause-only pilot."""
    if not scored:
        raise PilotInputError(["no transfers after the warm-up period; lower --warmup-days"])
    first = min(s.transfer.occurred_at for s in scored)
    last = max(s.transfer.occurred_at for s in scored)
    days = max((last - first).total_seconds() / 86_400, 1.0)
    senders = len({s.transfer.sender_ref for s in scored})
    decided = [s for s in scored if s.score is not None]
    split_at = first + (last - first) * calibration_share
    calib = [s for s in scored if s.transfer.occurred_at < split_at]
    check = [s for s in scored if s.transfer.occurred_at >= split_at]
    calib_days = max((split_at - first).total_seconds() / 86_400, 1.0)
    check_days = max((last - split_at).total_seconds() / 86_400, 1.0)

    # Lowest pause threshold whose honest pause rate in the calibration half fits the budget.
    chosen = None
    for threshold in SWEEP:
        q = _quality(calib, _paused(threshold), calib_days, senders)
        rate = q["honest_extra_pause_rate"]
        if rate is not None and rate <= pause_budget:
            chosen = threshold
            break

    def without_step_up(cut: float) -> Flag:
        def flag(s: Scored) -> bool:
            if s.score is None or s.score < COOLING_OFF_THRESHOLD:
                return False
            if s.step_up_delta and s.paused_by_step_up_only:
                return s.step_up_score is not None and s.step_up_score >= cut
            return True

        return flag

    step_up = [
        {
            "threshold": cut,
            **{
                k: v
                for k, v in _quality(calib, without_step_up(cut), calib_days, senders).items()
                if k in {"fraud_money_stopped", "honest_extra_pause_rate", "fraud_cases_found"}
            },
        }
        for cut in (*STEP_UP_CANDIDATES, math.inf)
    ]
    latencies = sorted(s.latency_ms for s in decided if s.latency_ms is not None)
    honest_pauses = Counter(
        code
        for s in decided
        if s.transfer.label == "legit" and (s.score or 0) >= COOLING_OFF_THRESHOLD
        for code in s.reasons
    )
    fraud_hits = Counter(
        code
        for s in decided
        if s.transfer.label == "fraud" and (s.score or 0) >= COOLING_OFF_THRESHOLD
        for code in s.reasons
    )
    coverage = {
        column: _ratio(sum(s.transfer.signals.get(column) is not None for s in scored), len(scored))
        or 0.0
        for column in (*BOOL_SIGNALS, *INT_SIGNALS)
    }
    coverage["device_ref"] = (
        _ratio(sum(s.transfer.device_ref is not None for s in scored), len(scored)) or 0.0
    )
    labels = Counter(s.transfer.label for s in scored)
    return {
        "kit": "saq-bol-pilot-replay/1",
        **meta,
        "volume": {
            "scored_transfers": len(scored),
            "days": round(days, 1),
            "senders": senders,
            "labels": dict(sorted(labels.items())),
            "fraud_cases": len({s.transfer.case_id for s in scored if s.transfer.label == "fraud"}),
            "no_decision_rate": _ratio(len(scored) - len(decided), len(scored)),
        },
        "production_thresholds": {
            "pause": COOLING_OFF_THRESHOLD,
            "block": BLOCK_THRESHOLD,
            "pause_or_block": _quality(scored, _paused(COOLING_OFF_THRESHOLD), days, senders),
            "block_only": _quality(scored, _paused(BLOCK_THRESHOLD), days, senders),
            "honest_block_rate": _quality(scored, _paused(BLOCK_THRESHOLD), days, senders)[
                "honest_extra_pause_rate"
            ],
        },
        "by_segment": {
            name: {
                "transfers": len(rows),
                **{
                    k: v
                    for k, v in _quality(
                        rows, _paused(COOLING_OFF_THRESHOLD), days, senders
                    ).items()
                    if k != "cases_found_by_scheme"
                },
            }
            for name, rows in _segments(scored).items()
        },
        "threshold_curve": [
            {
                "pause_threshold": t,
                **{
                    k: v
                    for k, v in _quality(scored, _paused(t), days, senders).items()
                    if k != "cases_found_by_scheme"
                },
            }
            for t in SWEEP
        ],
        "threshold_selection": {
            "method": "lowest pause threshold within the honest pause budget on the "
            "calibration period, then measured once on the later period",
            "pause_budget": pause_budget,
            "calibration_until": split_at.isoformat(),
            "chosen_pause_threshold": chosen,
            "calibration": _quality(calib, _paused(chosen), calib_days, senders)
            if chosen is not None
            else None,
            "check": _quality(check, _paused(chosen), check_days, senders)
            if chosen is not None
            else None,
        },
        "ml_step_up": {
            "note": "Calibration period only. A higher threshold removes pauses that only "
            "ML_STEP_UP caused; 'inf' switches the rule off. Lowering below the shipped "
            "threshold needs a re-run.",
            "candidates": [
                {**row, "threshold": "inf" if row["threshold"] == math.inf else row["threshold"]}
                for row in step_up
            ],
        },
        "drift": {
            "note": "Population stability index, later period against the calibration "
            "period. Above 0.25: re-check thresholds before trusting the numbers.",
            "ml_score_psi": _psi(
                [s.ml_score for s in calib if s.ml_score is not None],
                [s.ml_score for s in check if s.ml_score is not None],
            ),
            "amount_psi": _psi(
                [s.transfer.amount for s in calib], [s.transfer.amount for s in check]
            ),
        },
        "signal_coverage": coverage,
        "reasons_behind_honest_pauses": dict(honest_pauses.most_common(10)),
        "reasons_behind_caught_fraud": dict(fraud_hits.most_common(10)),
        "engine_latency_ms": {
            "p50": _pct(latencies, 0.50),
            "p95": _pct(latencies, 0.95),
            "p99": _pct(latencies, 0.99),
        }
        if latencies
        else None,
    }


def _pct(values: Sequence[float], q: float) -> float:
    if len(values) == 1:
        return round(values[0], 2)
    return round(statistics.quantiles(values, n=100, method="inclusive")[round(q * 100) - 1], 2)


def decisions_rows(scored: Sequence[Scored]) -> list[dict[str, str]]:
    """One row per scored transfer, keyed only by the bank's own transfer ID."""
    return [
        {
            "transfer_id": s.transfer.transfer_id,
            "score": "" if s.score is None else str(s.score),
            "decision": s.decision,
            "would_pause": str(s.score is not None and s.score >= COOLING_OFF_THRESHOLD).lower(),
            "would_block": str(s.score is not None and s.score >= BLOCK_THRESHOLD).lower(),
            "reasons": " ".join(s.reasons),
            "ml_score": "" if s.ml_score is None else f"{s.ml_score:.2f}",
            "label": s.transfer.label,
        }
        for s in scored
    ]


def _pc(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.2f} %".replace(".", ",")


def render_markdown(r: dict[str, Any]) -> str:
    """Short bilingual summary for the bank's fraud, risk and compliance teams."""
    v = r["volume"]
    prod = r["production_thresholds"]["pause_or_block"]
    sel = r["threshold_selection"]
    lat = r["engine_latency_ms"] or {}
    lines = [
        "# Saq Bol: банк тарихындағы көлеңкелі сынақ / Теневой прогон на истории банка",
        "",
        f"Модель: `{r.get('model_version')}`. Период: {r['scoring_from'][:10]} — "
        f"{r['last_transfer'][:10]}, прогрев {r['warmup_days']} дн. "
        f"Переводов оценено: {v['scored_transfers']}, отправителей: {v['senders']}, "
        f"мошеннических сценариев: {v['fraud_cases']}. Метки: "
        + ", ".join(f"{k} {n}" for k, n in v["labels"].items())
        + f". Без решения (предел ёмкости): {_pc(v['no_decision_rate'])}.",
        "",
        "**ҚАЗ.** Әр аударым нақты қозғалтқыштан уақыт ретімен өтті, бірақ ешқайсысы "
        "тоқтатылмады: бұл — көлеңкелі режим. Төмендегі сандар тек осы банктің "
        "белгіленген деректеріне қатысты.",
        "",
        "**РУС.** Каждый перевод прошёл через настоящий движок в порядке времени, "
        "но ни один не был задержан: это теневой режим. Цифры ниже относятся только к "
        "размеченным данным этого банка и к тем сигналам, которые в них есть.",
        "",
        "## Производственные пороги (пауза от 40, блокировка от 75)",
        "",
        "| Метрика | Значение |",
        "|---|---|",
        f"| Остановлено бы денег мошенников | {_pc(prod['fraud_money_stopped'])} |",
        f"| Найдено мошеннических сценариев | {_pc(prod['fraud_cases_found'])} |",
        f"| Лишняя пауза у честных переводов | {_pc(prod['honest_extra_pause_rate'])} |",
        f"| Лишняя блокировка у честных | {_pc(r['production_thresholds']['honest_block_rate'])} |",
        f"| Отмечено в день / на 1 000 отправителей | {prod['flagged_per_day']} / "
        f"{prod['flagged_per_day_per_1000_senders']} |",
        "",
        "## Выбор порога на данных банка",
        "",
        f"Бюджет лишних пауз {_pc(sel['pause_budget'])}. Порог выбран на периоде до "
        f"{sel['calibration_until'][:10]} и один раз проверен на следующем периоде.",
        "",
    ]
    if sel["chosen_pause_threshold"] is None:
        lines.append("Ни один порог не уложился в бюджет на периоде калибровки.")
    else:
        cal, chk = sel["calibration"], sel["check"]
        lines += [
            f"Порог паузы: **{sel['chosen_pause_threshold']}**.",
            "",
            "| Период | Денег остановлено | Лишние паузы |",
            "|---|---|---|",
            f"| Калибровка | {_pc(cal['fraud_money_stopped'])} | "
            f"{_pc(cal['honest_extra_pause_rate'])} |",
            f"| Проверка | {_pc(chk['fraud_money_stopped'])} | "
            f"{_pc(chk['honest_extra_pause_rate'])} |",
        ]
    lines += [
        "",
        "## По сегментам (порог 40)",
        "",
        "| Сегмент | Переводов | Денег остановлено | Лишние паузы |",
        "|---|---|---|---|",
    ]
    for name, seg in r["by_segment"].items():
        lines.append(
            f"| {name} | {seg['transfers']} | {_pc(seg['fraud_money_stopped'])} | "
            f"{_pc(seg['honest_extra_pause_rate'])} |"
        )
    missing = [k for k, cov in r["signal_coverage"].items() if cov < 0.5]
    drift = r["drift"]
    lines += [
        "",
        "## Сигналы, дрейф, задержка",
        "",
        "Сигналов нет или меньше чем в половине строк: "
        + (", ".join(f"`{k}`" for k in missing) if missing else "все есть")
        + ". Правила, которые от них зависят, на этих данных не срабатывают, поэтому "
        "цифры занижены относительно работы в приложении.",
        "",
        f"PSI вероятности модели: {drift['ml_score_psi']}, суммы: {drift['amount_psi']} "
        "(выше 0,25 — заметный сдвиг, пороги перепроверить).",
        "",
        f"Задержка ядра на этой машине: p50 {lat.get('p50')} мс, p95 {lat.get('p95')} мс, "
        f"p99 {lat.get('p99')} мс.",
        "",
        "Причины лишних пауз: "
        + (", ".join(f"`{k}` {n}" for k, n in r["reasons_behind_honest_pauses"].items()) or "—")
        + ".",
        "",
        "Все детали — в `report.json`, решение по каждому переводу — в `decisions.csv`.",
        "",
    ]
    return "\n".join(lines)


__all__ = [
    "BankTransfer",
    "PilotInputError",
    "Scored",
    "TransactionStatus",
    "decisions_rows",
    "parse_rows",
    "read_csv",
    "render_markdown",
    "replay",
    "report",
]
