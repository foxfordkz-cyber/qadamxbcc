"""Final benchmark: six fraud schemes in 45 days of ordinary payments.

From backend/ run:
    uv run python -m scripts.benchmark_final [--out PATH]

A fixed seed generates one synthetic bank. The SHA-256 of every transfer and its label
is taken before any scoring. Each variant replays the whole stream through the real
engine (behavioral, velocity, graph and ML layers on fakeredis) in time order:

* rules only (the ML layer returns no uplift);
* rules + the shipped model (v4: v3's call forest, a no-call forest that also learned
  days 1-30 of this stream, and the step-up pause), the same without the step-up,
  and the previous release v3;
* rules + a model trained on days 1-30 of this stream only (time split);
* leave-one-scheme-out: the same, with one scheme removed from training;
* rules only without the new-payee rules (daily limit, split, test transfer);
* rules only and rules + the shipped model without the established-recipient rule.

Metrics use days 31-45 only. Production thresholds decide what settles: a paused
honest payment is released after the questionnaire; a paused fraud payment stops the
scheme. Rates at a fixed false-pause level re-threshold the recorded scores.
"""

import argparse
import asyncio
import hashlib
import json
import random
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import numpy as np
from fakeredis import FakeAsyncRedis
from numpy.typing import NDArray
from sklearn.ensemble import RandomForestClassifier

from app.ml.features import FEATURE_NAMES, Features
from app.ml.model import (
    CallAwareFraudModel,
    FraudModel,
    Prediction,
    RiskScorer,
    get_model,
    model_from_artifact,
)
from app.ml.training import FINAL_BANK_MANIFEST, FINAL_BANK_ROWS, rows_digest, train_v3
from app.models import TransactionStatus
from app.services import antifraud
from app.services.antifraud import AntifraudEngine, TransferContext
from app.services.graph import GraphStore

SEED = 2026
START = datetime(2026, 9, 30, 18, 0, tzinfo=UTC)  # 00:00 Asia/Almaty, 1 October
DAYS, TRAIN_DAYS = 45, 30
CLIENTS = 3000
ORDINARY = 50_000
CASES_PER_SCHEME = 120
EMPLOYERS, STAFF = 30, 25
PAYDAYS = (9, 24, 39)
AVERAGES = (15_000, 25_000, 40_000, 60_000, 100_000)
EVERYDAY = (0.1, 0.25, 0.5, 0.8, 1.0, 1.3, 1.8, 2.5)
FALSE_PAUSE_TARGETS = (0.002, 0.005, 0.01)
SCHEMES = (
    "safe_account_call",
    "fake_relative",
    "investment",
    "marketplace_prepayment",
    "counter_loan",
    "mule_forwarding",
)
HONEST = (
    ("p2p_known_payee", 46),
    ("shop_new_payee", 18),
    ("p2p_new_friend", 8),
    ("family_during_call", 5),
    ("rent_known_landlord", 4),
    ("night_known_payee", 3),
    ("several_shops_in_an_hour", 2.5),
    ("bill_split_organizer", 2),
    ("new_phone_known_payee", 1.5),
    ("honest_test_then_pay", 1.5),
    ("large_new_purchase", 1.5),
)
DEFAULT_OUT = Path(__file__).resolve().parents[2] / "docs" / "evidence" / "final-benchmark.json"


@dataclass(frozen=True, slots=True)
class Client:
    id: str
    avg: int
    device: str
    payees: tuple[str, ...]


@dataclass(slots=True)
class Event:
    at: datetime
    seq: int
    sender: str
    avg: int
    device: str
    recipient: str
    amount: float
    kind: str  # honest kind or fraud scheme
    case: str | None = None
    active_call: bool = False
    from_deposit: bool = False
    pasted: bool = False
    new_device: bool = False
    scored: bool = True  # False: money arriving from another bank, settled unscored

    @property
    def day(self) -> int:
        return (self.at - START) // timedelta(days=1)


class Stream:
    """One deterministic synthetic bank. Randomness builds data, never scores it."""

    def __init__(self, seed: int, clients: int, ordinary: int, cases: int) -> None:
        self.rng = random.Random(seed)
        self.seq = 0
        self.events: list[Event] = []
        self.shared_devices: list[tuple[str, str]] = []
        self.payrolls: list[tuple[str, str]] = []
        self.clients = [self._client(i) for i in range(clients)]
        self._salaries(min(EMPLOYERS, max(1, clients // 100)))
        self._honest(ordinary)
        for n in range(cases):
            for scheme in SCHEMES:
                getattr(self, "_" + scheme)(f"{scheme}-{n}")
        self.events.sort(key=lambda e: (e.at, e.seq))

    def _client(self, i: int) -> Client:
        payees = tuple(f"k{i}-{j}" for j in range(self.rng.randint(3, 6)))
        return Client(f"c{i}", self.rng.choice(AVERAGES), f"phone-c{i}", payees)

    def _at(
        self, day: int | None = None, *, night: bool = False, evening: bool = False
    ) -> datetime:
        d = self.rng.randrange(DAYS) if day is None else day
        if night:
            hour = self.rng.uniform(0.5, 5.5)
        elif evening:
            hour = self.rng.uniform(18, 23.5)
        else:
            hour = self.rng.uniform(8, 23.5)
        return START + timedelta(days=d, hours=hour)

    def _add(
        self, c: Client, at: datetime, recipient: str, amount: float, kind: str, **kw: Any
    ) -> None:
        self.seq += 1
        device = kw.pop("device", c.device)
        self.events.append(
            Event(at, self.seq, c.id, c.avg, device, recipient, float(amount), kind, **kw)
        )

    def _amount(self, c: Client, factors: tuple[float, ...] = EVERYDAY) -> float:
        return float(max(100, round(c.avg * self.rng.choice(factors), -2)))

    # ------------------------------------------------------------------ honest
    def _salaries(self, employers: int) -> None:
        for e in range(employers):
            boss = Client(f"employer{e}", 300_000, f"office-{e}", ())
            staff = self.rng.sample(self.clients, min(STAFF, len(self.clients)))
            for day in PAYDAYS:
                at = START + timedelta(days=day, hours=10)
                for k, worker in enumerate(staff):
                    self._add(
                        boss, at + timedelta(seconds=20 * k), worker.id, worker.avg * 6, "salary"
                    )
                    self.payrolls.append((boss.id, worker.id))

    def _honest(self, count: int) -> None:
        names, weights = zip(*HONEST, strict=True)
        made = 0
        while made < count:
            kind = self.rng.choices(names, weights)[0]
            c = self.rng.choice(self.clients)
            known = self.rng.choice(c.payees)
            if kind == "p2p_known_payee":
                self._add(c, self._at(), known, self._amount(c), kind)
            elif kind == "shop_new_payee":
                self._add(c, self._at(), f"shop{self.seq}", self._amount(c, EVERYDAY[:5]), kind)
            elif kind == "p2p_new_friend":
                self._add(c, self._at(), f"friend{self.seq}", self._amount(c, EVERYDAY[:6]), kind)
            elif kind == "family_during_call":
                self._add(c, self._at(), known, self._amount(c), kind, active_call=True)
            elif kind == "rent_known_landlord":
                self._add(c, self._at(), c.payees[0], c.avg * 3.0, kind)
            elif kind == "night_known_payee":
                self._add(c, self._at(night=True), known, self._amount(c, EVERYDAY[:4]), kind)
            elif kind == "new_phone_known_payee":
                self._add(
                    c,
                    self._at(),
                    known,
                    self._amount(c),
                    kind,
                    new_device=True,
                    device=f"new-phone-{c.id}-{self.seq}",
                )
            elif kind == "large_new_purchase":
                self._add(c, self._at(), f"seller{self.seq}", self._amount(c, (3, 5, 8, 12)), kind)
            elif kind == "honest_test_then_pay":
                at, payee = self._at(), f"landlord{self.seq}"
                self._add(c, at, payee, self.rng.choice((1, 10, 100)), kind)
                self._add(
                    c,
                    at + timedelta(minutes=self.rng.uniform(2, 10)),
                    payee,
                    self._amount(c, (1, 1.5, 2, 3)),
                    kind,
                )
                made += 1
            elif kind == "several_shops_in_an_hour":
                at = self._at()
                for k in range(self.rng.randint(3, 4)):
                    self._add(
                        c,
                        at + timedelta(minutes=12 * k),
                        f"vendor{self.seq}",
                        self._amount(c, (0.5, 0.8, 1)),
                        kind,
                    )
                    made += 1
                made -= 1
            else:  # friends pay one organizer, who pays the restaurant
                at, share = self._at(evening=True), 5_000.0
                friends = self.rng.sample(self.clients, self.rng.randint(6, 10))
                for k, friend in enumerate(friends):
                    if friend is not c:
                        self._add(friend, at + timedelta(minutes=2 * k), c.id, share, kind)
                        made += 1
                self._add(
                    c,
                    at + timedelta(minutes=30),
                    f"restaurant{self.seq}",
                    share * (len(friends) + 1),
                    kind,
                )
            made += 1

    # ------------------------------------------------------------------- fraud
    def _victim(self) -> Client:
        return self.rng.choice(self.clients)

    def _safe_account_call(self, case: str) -> None:
        v, at = self._victim(), self._at()
        amount = self._amount(v, (3, 5, 8, 15))
        deposit, pasted = self.rng.random() < 0.6, self.rng.random() < 0.5
        for attempt in range(self.rng.choice((1, 1, 2))):
            self._add(
                v,
                at + timedelta(minutes=4 * attempt),
                f"safe-{case}",
                amount,
                "safe_account_call",
                case=case,
                active_call=True,
                from_deposit=deposit,
                pasted=pasted,
            )

    def _fake_relative(self, case: str) -> None:
        v, at = self._victim(), self._at(evening=True)
        drop = f"relative-{case}"
        if self.rng.random() < 0.25:  # the mule herder checks the card first
            self._add(v, at, drop, self.rng.choice((1, 10, 100)), "fake_relative", case=case)
            at += timedelta(minutes=self.rng.uniform(2, 12))
        self._add(
            v,
            at,
            drop,
            self._amount(v, (0.8, 1.5, 2.5, 4)),
            "fake_relative",
            case=case,
            active_call=self.rng.random() < 0.3,
            pasted=self.rng.random() < 0.7,
        )

    def _investment(self, case: str) -> None:
        v, at = self._victim(), self._at(min(self.rng.randrange(DAYS), DAYS - 6))
        broker = f"broker-{case}"
        self._add(v, at, broker, self.rng.choice((20_000, 30_000, 50_000)), "investment", case=case)
        for _ in range(self.rng.randint(1, 3)):
            at += timedelta(days=self.rng.uniform(0.2, 2))
            self._add(
                v,
                at,
                broker,
                self.rng.choice((150_000, 250_000, 400_000, 800_000)),
                "investment",
                case=case,
            )

    def _marketplace_prepayment(self, case: str) -> None:
        v = self._victim()
        self._add(
            v,
            self._at(),
            f"seller-{case}",
            self.rng.choice((20_000, 45_000, 90_000, 150_000, 250_000)),
            "marketplace_prepayment",
            case=case,
            pasted=self.rng.random() < 0.5,
        )

    def _counter_loan(self, case: str) -> None:
        v, at = self._victim(), self._at()
        drops = [f"loan-{case}-{i}" for i in range(self.rng.randint(2, 3))]
        for drop in drops:
            self.shared_devices.append((drop, f"phone-{case}"))
        total = self._amount(v, (5, 10, 20))
        parts = self.rng.randint(2, 4)
        for k in range(parts):
            self._add(
                v,
                at + timedelta(minutes=self.rng.uniform(6, 14) * k),
                drops[k % len(drops)],
                round(total / parts, -2),
                "counter_loan",
                case=case,
                active_call=True,
            )

    def _mule_forwarding(self, case: str) -> None:
        mule, at = self._victim(), self._at()
        received = 0.0
        for k in range(self.rng.randint(8, 14)):
            amount = float(self.rng.choice((30_000, 50_000, 80_000)))
            received += amount
            source = Client(f"outside-{case}-{k}", 50_000, f"outside-{case}-{k}", ())
            self._add(
                source,
                at + timedelta(minutes=3 * k),
                mule.id,
                amount,
                "mule_incoming",
                scored=False,
            )
        share = self.rng.uniform(0.7, 0.95) * received
        parts = self.rng.randint(1, 3)
        for k in range(parts):
            self._add(
                mule,
                at + timedelta(minutes=45 + 5 * k),
                f"cash-{case}-{k}",
                round(share / parts, -2),
                "mule_forwarding",
                case=case,
            )

    def digest(self) -> str:
        """SHA-256 of every transfer with its label, taken before any scoring."""
        h = hashlib.sha256()
        for e in self.events:
            row = {**asdict(e), "at": e.at.isoformat()}
            h.update(json.dumps(row, sort_keys=True).encode() + b"\n")
        return h.hexdigest()


# -------------------------------------------------------------------- models
class NoUplift:
    """Rules only: the ML layer always predicts zero, so it never adds points."""

    def score(self, features: Features) -> Prediction:
        return Prediction(score=0.0, base_score=0.0, contributors=())


@dataclass(slots=True)
class Recorder:
    inner: RiskScorer
    last: Features | None = None

    def score(self, features: Features) -> Prediction:
        self.last = features
        return self.inner.score(features)


@dataclass(slots=True)
class WithoutPaste:
    """Scores as if no transfer had pasted details: checks the model does not rest on one flag."""

    inner: RiskScorer

    def score(self, features: Features) -> Prediction:
        return self.inner.score(replace(features, paste_detected=False))


@dataclass(slots=True)
class WithoutStepUp:
    """The shipped model with its step-up pause switched off: the ablation of that rule."""

    inner: RiskScorer

    def score(self, features: Features) -> Prediction:
        return replace(self.inner.score(features), step_up_threshold=None)


PASTE = FEATURE_NAMES.index("paste_detected")


def train(rows: list[tuple[tuple[float, ...], int]]) -> CallAwareFraudModel:
    """Two forests like production: one for payments during a call, one for the rest."""
    x = np.asarray([r for r, _ in rows], dtype=np.float32)
    y = np.asarray([label for _, label in rows], dtype=np.int64)
    call = x[:, FEATURE_NAMES.index("active_call")].astype(bool)

    def forest(
        mask: NDArray[np.bool_], trees: int, depth: int, leaf: int
    ) -> RandomForestClassifier:
        return RandomForestClassifier(
            n_estimators=trees,
            max_depth=depth,
            min_samples_leaf=leaf,
            max_features=0.8,
            class_weight="balanced",
            random_state=SEED,
            n_jobs=1,
        ).fit(x[mask], y[mask])

    return CallAwareFraudModel(forest(~call, 24, 8, 12), forest(call, 32, 9, 10))


# ----------------------------------------------------------------- replay
@dataclass(slots=True)
class Replay:
    scores: list[tuple[Event, int]] = field(default_factory=list)
    features: list[tuple[Event, tuple[float, ...]]] = field(default_factory=list)
    ml: dict[int, float] = field(default_factory=dict)  # model probability by transfer


async def replay(stream: Stream, model: RiskScorer, *, until_day: int | None = None) -> Replay:
    """Score the stream in time order; ``until_day`` stops before that day."""
    redis = FakeAsyncRedis()
    graph = GraphStore()
    old = (START - timedelta(days=60)).timestamp()
    for c in stream.clients:
        graph.link_device(c.id, c.device)
        for payee in c.payees:
            graph.add_transfer(c.id, payee, c.avg * 3.0, tx_count=3, ts=old)
    for account, device in stream.shared_devices:
        graph.link_device(account, device)
    for employer, worker in set(stream.payrolls):  # paid every month before
        graph.add_transfer(employer, worker, 1.0, tx_count=2, ts=old)
    engine = AntifraudEngine(redis, graph)
    recorder = Recorder(model)
    engine.model = recorder
    out = Replay()
    stopped: set[str] = set()
    try:
        for e in stream.events:
            if until_day is not None and e.day >= until_day:
                break
            ctx = TransferContext(
                tx_id=f"t{e.seq}",
                sender_id=e.sender,
                recipient_id=e.recipient,
                amount=e.amount,
                device_id=e.device,
                occurred_at=e.at,
                sender_avg_amount=float(e.avg),
                active_call=e.active_call,
                from_deposit=e.from_deposit,
                is_new_device=e.new_device,
                pasted_recipient=e.pasted,
            )
            if not e.scored:
                await engine.record_settled(ctx)
                engine.apply_transfer(ctx)
                continue
            if e.case is not None and e.case in stopped:
                continue  # The warned victim stopped the scheme.
            result = await engine.evaluate(ctx)
            out.scores.append((e, result.score))
            out.ml[e.seq] = result.ml_score
            if recorder.last is not None:
                out.features.append((e, recorder.last.vector()))
            settles = result.decision is TransactionStatus.APPROVED or (
                e.case is None and result.decision is TransactionStatus.COOLING_OFF
            )
            if settles:
                await engine.record_settled(ctx)
                engine.apply_transfer(ctx)
            elif e.case is not None:
                stopped.add(e.case)
    finally:
        await redis.aclose()
    return out


# ---------------------------------------------------------------- metrics
def measure(stream: Stream, run: Replay) -> dict[str, Any]:
    test = TRAIN_DAYS
    planned: dict[str, list[Event]] = defaultdict(list)
    for e in stream.events:
        if e.case is not None and e.scored and e.day >= test:
            planned[e.case].append(e)
    scheme = {case: rows[0].kind for case, rows in planned.items()}
    honest = [(e, s) for e, s in run.scores if e.case is None and e.day >= test]
    scored: dict[str, dict[int, int]] = defaultdict(dict)
    for e, s in run.scores:
        if e.case in planned:
            scored[e.case][e.seq] = s
    test_rows = [(e, s) for e, s in run.scores if e.day >= test]

    def at(threshold: int) -> Callable[[int, int], bool]:
        return lambda _seq, s: s >= threshold

    def caught(hit: Callable[[int, int], bool]) -> dict[str, Any]:
        """``hit`` decides from (transfer seq, decision score) whether a transfer is flagged."""
        money: defaultdict[str, float] = defaultdict(float)
        stopped_money: defaultdict[str, float] = defaultdict(float)
        transfers = Counter[str]()
        stopped_transfers = Counter[str]()
        cases = Counter[str]()
        hits = Counter[str]()
        for case, rows in planned.items():
            k = scheme[case]
            cases[k] += 1
            first = next(
                (
                    i
                    for i, e in enumerate(rows)
                    if e.seq in scored[case] and hit(e.seq, scored[case][e.seq])
                ),
                None,
            )
            hits[k] += first is not None
            for i, e in enumerate(rows):
                money[k] += e.amount
                transfers[k] += 1
                if first is not None and i >= first:
                    stopped_money[k] += e.amount
                    stopped_transfers[k] += 1
        return {
            "fraud_money_stopped": round(sum(stopped_money.values()) / sum(money.values()), 4),
            "fraud_transfers_stopped": round(
                sum(stopped_transfers.values()) / sum(transfers.values()), 4
            ),
            "case_recall_by_scheme": {k: round(hits[k] / cases[k], 4) for k in sorted(cases)},
            "money_stopped_by_scheme": {
                k: round(stopped_money[k] / money[k], 4) for k in sorted(money)
            },
            "soc_cases_per_day": round(sum(hit(e.seq, s) for e, s in test_rows) / (DAYS - test), 1),
        }

    def false_pause(threshold: int) -> float:
        return sum(s >= threshold for _, s in honest) / len(honest)

    def above(cut: float) -> Callable[[int, int], bool]:
        return lambda seq, _s: run.ml[seq] > cut

    def ml_cut(rows: list[float], target: float) -> float:
        """The lowest cut with at most ``target`` of ``rows`` strictly above it."""
        ordered = sorted(rows, reverse=True)
        return ordered[min(int(target * len(ordered)), len(ordered) - 1)]

    by_kind: dict[str, list[int]] = defaultdict(list)
    for e, s in honest:
        by_kind[e.kind].append(s)
    pause = antifraud.COOLING_OFF_THRESHOLD
    # Absolute honest pauses; a collection is split into the shares and the payout.
    pauses_by_kind = Counter(
        e.kind + ("_payout" if e.recipient.startswith("restaurant") else "")
        for e, s in honest
        if s >= pause
    )
    fixed = []
    for target in FALSE_PAUSE_TARGETS:
        t = next(t for t in range(0, 102) if false_pause(t) <= target)
        fixed.append(
            {
                "target_false_pause": target,
                "score_threshold": t,
                "false_pause_rate": round(false_pause(t), 5),
                **caught(at(t)),
            }
        )
    # An alert queue ranked by the model's probability instead of the capped decision
    # score. "oracle" picks the cut on the test days' honest transfers, like the table
    # above; "calibrated" fixes it on days 1-30 and reports what it gives on days 31-45.
    ranked = []
    if any(run.ml.values()):
        test_honest = [run.ml[e.seq] for e, _ in honest]
        train_honest = [run.ml[e.seq] for e, s in run.scores if e.case is None and e.day < test]
        for target in FALSE_PAUSE_TARGETS:
            for how, cut in (
                ("oracle", ml_cut(test_honest, target)),
                ("calibrated_on_days_1_30", ml_cut(train_honest, target)),
            ):
                ranked.append(
                    {
                        "target_false_pause": target,
                        "cut": how,
                        "ml_cut": round(cut, 4),
                        "false_pause_rate": round(
                            sum(m > cut for m in test_honest) / len(test_honest), 5
                        ),
                        **caught(above(cut)),
                    }
                )
    return {
        "production": {
            "pause_threshold": pause,
            "false_pause_rate": round(false_pause(pause), 5),
            "false_block_rate": round(false_pause(antifraud.BLOCK_THRESHOLD), 5),
            "honest_pauses": sum(pauses_by_kind.values()),
            "honest_pauses_by_kind": dict(sorted(pauses_by_kind.items())),
            **caught(at(pause)),
            "honest_pause_rate_by_kind": {
                k: round(sum(s >= pause for s in v) / len(v), 4) for k, v in sorted(by_kind.items())
            },
        },
        "fixed_false_pause": fixed,
        "ml_ranked_queue": ranked,
    }


def disable_new_payee_rules() -> dict[str, Any]:
    saved = {
        name: getattr(antifraud, name)
        for name in (
            "NEW_PAYEE_DAILY_LIMIT_KZT",
            "SPLIT_PATTERN_MIN_PAYMENTS",
            "PROBE_MAX_KZT",
            "ESCALATION_MIN_KZT",
        )
    }
    off = {
        "NEW_PAYEE_DAILY_LIMIT_KZT": 10**12,
        "SPLIT_PATTERN_MIN_PAYMENTS": 10**9,
        "PROBE_MAX_KZT": -1,
        "ESCALATION_MIN_KZT": 10**12,
    }
    for name, value in off.items():
        setattr(antifraud, name, value)
    return saved


def disable_established_rule() -> dict[str, Any]:
    """The "before" engine: no payee is ever established, no share is ever small."""
    saved = {
        name: getattr(antifraud, name)
        for name in ("ESTABLISHED_PAIR_MIN_SETTLED", "COLLECTION_SHARE_MAX_KZT")
    }
    antifraud.ESTABLISHED_PAIR_MIN_SETTLED = 10**12  # type: ignore[misc]
    antifraud.COLLECTION_SHARE_MAX_KZT = -1  # type: ignore[misc]
    return saved


def restore(saved: dict[str, Any]) -> None:
    for name, value in saved.items():
        setattr(antifraud, name, value)


def training_rows(
    run: Replay, *, without: str | None = None, paste: bool = True
) -> list[tuple[tuple[float, ...], int]]:
    return [
        (
            vector if paste else tuple(0.0 if i == PASTE else x for i, x in enumerate(vector)),
            int(e.case is not None),
        )
        for e, vector in run.features
        if e.day < TRAIN_DAYS and not (without and e.kind == without)
    ]


def rows_array(
    rows: list[tuple[tuple[float, ...], int]],
) -> tuple[NDArray[np.float32], NDArray[np.int8]]:
    x = np.asarray([r for r, _ in rows], dtype=np.float32).reshape(-1, len(FEATURE_NAMES))
    return x, np.asarray([label for _, label in rows], dtype=np.int8)


async def export_training_rows(seed: int = SEED) -> dict[str, Any]:
    """Write days 1-30 as the rules-only engine saw them: the v4 no-call training rows."""
    stream = Stream(seed, CLIENTS, ORDINARY, CASES_PER_SCHEME)
    digest = stream.digest()
    # The engine constructor loads the shipped model, which is trained from these rows.
    with patch.object(antifraud, "get_model", lambda **_: NoUplift()):
        rules = await replay(stream, NoUplift(), until_day=TRAIN_DAYS)
    x, y = rows_array(training_rows(rules))
    np.savez_compressed(FINAL_BANK_ROWS, x=x, y=y)
    manifest = {
        "generated_by": "backend/scripts/benchmark_final.py --export-training-rows",
        "data": "synthetic; days 1-30 of the final benchmark bank, rules-only replay",
        "seed": seed,
        "stream_sha256": digest,
        "train_days": TRAIN_DAYS,
        "rows": len(y),
        "fraud_rows": int(y.sum()),
        "feature_names": list(FEATURE_NAMES),
        "sha256": rows_digest(x, y),
    }
    FINAL_BANK_MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


async def run(
    seed: int = SEED,
    clients: int = CLIENTS,
    ordinary: int = ORDINARY,
    cases: int = CASES_PER_SCHEME,
    *,
    loso: bool = True,
) -> dict[str, Any]:
    stream = Stream(seed, clients, ordinary, cases)
    digest = stream.digest()  # Frozen before any variant is scored.
    rules = await replay(stream, NoUplift())
    variants: dict[str, Any] = {"rules_only": measure(stream, rules)}
    shipped_model = get_model(allow_training=False)
    shipped = await replay(stream, shipped_model)
    variants["rules_plus_shipped_model"] = measure(stream, shipped)
    variants["rules_plus_shipped_model_without_step_up"] = measure(
        stream, await replay(stream, WithoutStepUp(shipped_model))
    )
    previous: FraudModel = model_from_artifact(train_v3())
    variants["rules_plus_v3"] = measure(stream, await replay(stream, previous))
    trained = await replay(stream, train(training_rows(rules)))
    variants["rules_plus_time_split_model"] = measure(stream, trained)
    no_paste = WithoutPaste(train(training_rows(rules, paste=False)))
    variants["rules_plus_time_split_model_without_paste"] = measure(
        stream, await replay(stream, no_paste)
    )
    held_out: dict[str, Any] = {}
    if loso:
        for name in SCHEMES:
            model = train(training_rows(rules, without=name))
            result = measure(stream, await replay(stream, model))
            production = result["production"]
            held_out[name] = {
                "case_recall_at_pause": production["case_recall_by_scheme"].get(name),
                "money_stopped_at_pause": production["money_stopped_by_scheme"].get(name),
            }
    saved = disable_new_payee_rules()
    try:
        variants["rules_only_without_new_payee_rules"] = measure(
            stream, await replay(stream, NoUplift())
        )
    finally:
        restore(saved)
    saved = disable_established_rule()
    try:
        variants["rules_only_without_established_rule"] = measure(
            stream, await replay(stream, NoUplift())
        )
        variants["rules_plus_shipped_model_without_established_rule"] = measure(
            stream, await replay(stream, shipped_model)
        )
    finally:
        restore(saved)
    test_events = [e for e in stream.events if e.scored and e.day >= TRAIN_DAYS]
    manifest = json.loads(FINAL_BANK_MANIFEST.read_text(encoding="utf-8"))
    return {
        "generated_by": "backend/scripts/benchmark_final.py",
        "data": "synthetic; one deterministic bank, no real customer data",
        "seed": seed,
        "stream_sha256": digest,
        "days": DAYS,
        "train_days": TRAIN_DAYS,
        "clients": clients,
        "transfers": sum(e.scored for e in stream.events),
        "test_transfers": len(test_events),
        "test_honest_transfers": sum(e.case is None for e in test_events),
        "test_fraud_cases": dict(
            sorted(
                Counter(
                    kind for _, kind in {(e.case, e.kind) for e in test_events if e.case}
                ).items()
            )
        ),
        "features_used": list(FEATURE_NAMES),
        "features_excluded": ["age", "gender", "home city", "nationality", "income"],
        "shipped_model": {
            "version": shipped_model.version,
            "step_up_threshold": shipped_model.step_up_threshold,
            "trained_on": "v2 routine rows + days 1-30 of this stream (no-call forest); "
            "v3 call forest unchanged. Days 31-45 never used for training or thresholds.",
            # True when this run's days 1-30 are exactly the rows the shipped model learned.
            "training_rows_match_this_stream": rows_digest(*rows_array(training_rows(rules)))
            == manifest["sha256"],
        },
        "variants": variants,
        "leave_one_scheme_out": held_out,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--clients", type=int, default=CLIENTS)
    parser.add_argument("--ordinary", type=int, default=ORDINARY)
    parser.add_argument("--cases", type=int, default=CASES_PER_SCHEME)
    parser.add_argument("--no-loso", action="store_true")
    parser.add_argument(
        "--export-training-rows",
        action="store_true",
        help="write days 1-30 rows for the shipped model (app/ml/final_bank_days_1_30.*)",
    )
    args = parser.parse_args()
    if args.export_training_rows:
        print(json.dumps(asyncio.run(export_training_rows(args.seed)), indent=2))
        return
    report = asyncio.run(
        run(args.seed, args.clients, args.ordinary, args.cases, loso=not args.no_loso)
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name, variant in report["variants"].items():
        print(name, json.dumps(variant["fixed_false_pause"][1], ensure_ascii=False))


if __name__ == "__main__":
    main()
