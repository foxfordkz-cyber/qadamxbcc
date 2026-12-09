"""Choose the model step-up threshold on days 1-30 only.

From backend/ run:
    uv run python -m scripts.select_ml_step_up [--out PATH]

Days 1-30 of the final benchmark bank are split into three ten-day blocks. For each
block the shipped v4 recipe (v3 forests, plus a new-payee forest for payments without a
call on v2 routine rows and the other two blocks) is trained and scores the held-out
block, so every transfer gets a probability from a model that never saw it. For each
candidate threshold the script counts honest pauses: the rules-only score plus the
capped ML uplift (v3's routine forest, unchanged) reaches 40, or the payee is new and
the new-payee forest's probability reaches the threshold. The budget is the same
count with the step-up off: the step-up may add no honest pause. (This count leaves out
the established-payee rule's removal of uplift, so it is a little above the engine's
own rules + v3 rate, which is reported for reference.) The lowest threshold within
budget is shipped. Days 31-45 are never replayed.
"""

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import numpy as np

from app.ml.features import FEATURE_NAMES
from app.ml.model import CallAwareFraudModel, model_from_artifact
from app.ml.training import (
    FINAL_BANK_MANIFEST,
    ML_STEP_UP_THRESHOLD,
    new_payee_estimator,
    new_payee_rows,
    routine_new_payee_rows,
    rows_digest,
    train_v3,
)
from app.services import antifraud
from scripts import benchmark_final as bf
from scripts.evaluate_fraud_model import serving_features

NEW = FEATURE_NAMES.index("new_recipient")
BLOCKS = ((0, 10), (10, 20), (20, 30))
CANDIDATES = (*(50 + 2.5 * k for k in range(20)),)
DEFAULT_OUT = (
    Path(__file__).resolve().parents[2] / "docs" / "evidence" / "ml-step-up-selection.json"
)


def uplift(probability: float) -> int:
    """The engine's capped residual: round(0.25 * (p - 40)), at most 15 points."""
    return min(15, round(0.25 * max(0.0, probability - 40.0)))


async def select() -> dict[str, Any]:
    stream = bf.Stream(bf.SEED, bf.CLIENTS, bf.ORDINARY, bf.CASES_PER_SCHEME)
    v3_artifact = train_v3()
    v3 = model_from_artifact(v3_artifact)
    with patch.object(antifraud, "get_model", lambda **_: v3):
        rules = await bf.replay(stream, bf.NoUplift(), until_day=bf.TRAIN_DAYS)
        previous = await bf.replay(stream, v3, until_day=bf.TRAIN_DAYS)
    manifest = json.loads(FINAL_BANK_MANIFEST.read_text(encoding="utf-8"))
    if rows_digest(*bf.rows_array(bf.training_rows(rules))) != manifest["sha256"]:
        raise ValueError("Days 1-30 differ from the rows the shipped model learns")
    honest_v3 = [s for e, s in previous.scores if e.case is None]
    engine_v3 = sum(s >= antifraud.COOLING_OFF_THRESHOLD for s in honest_v3) / len(honest_v3)

    routine_x, routine_y = routine_new_payee_rows()
    rows = rules.features
    probability: dict[int, float] = {}  # new-payee forest, where it answers
    routine: dict[int, float] = {}  # what drives the capped uplift, as in v3
    for lo, hi in BLOCKS:
        fit = [(v, int(e.case is not None)) for e, v in rows if not lo <= e.day < hi]
        x, y = bf.rows_array(fit)
        bank_x, bank_y = new_payee_rows(x, y.astype(np.int64))
        model = CallAwareFraudModel(
            v3_artifact["estimator"],
            v3_artifact["call_estimator"],
            new_payee_estimator=new_payee_estimator(
                np.vstack((routine_x, bank_x)), np.concatenate((routine_y, bank_y))
            ),
        )
        for e, v in rows:
            if lo <= e.day < hi:
                prediction = model.score(serving_features(v))
                routine[e.seq] = (
                    prediction.score if prediction.uplift_score is None else prediction.uplift_score
                )
                if prediction.step_up_score is not None:
                    probability[e.seq] = prediction.step_up_score
    score = {e.seq: s for e, s in rules.scores}
    new = {e.seq: bool(v[NEW]) for e, v in rows}
    honest = [e for e, _ in rows if e.case is None]
    cases: dict[str, list[bf.Event]] = {}
    for e in stream.events:
        if e.case is not None and e.scored and e.day < bf.TRAIN_DAYS:
            cases.setdefault(e.case, []).append(e)

    def paused(seq: int, threshold: float) -> bool:
        return score[seq] + uplift(routine[seq]) >= antifraud.COOLING_OFF_THRESHOLD or (
            new[seq] and probability.get(seq, 0.0) >= threshold
        )

    budget = sum(paused(e.seq, 101.0) for e in honest) / len(honest)
    points = []
    for threshold in (*CANDIDATES, None):
        cut = 101.0 if threshold is None else threshold
        money = stopped = 0.0
        found: dict[str, list[bool]] = {}
        for events in cases.values():
            first = next(
                (i for i, e in enumerate(events) if e.seq in routine and paused(e.seq, cut)),
                None,
            )
            found.setdefault(events[0].kind, []).append(first is not None)
            for i, e in enumerate(events):
                money += e.amount
                stopped += e.amount if first is not None and i >= first else 0.0
        rate = sum(paused(e.seq, cut) for e in honest) / len(honest)
        points.append(
            {
                "threshold": threshold,
                "honest_pause_rate": round(rate, 5),
                "within_budget": rate <= budget,
                "fraud_money_stopped": round(stopped / money, 4),
                "case_recall_by_scheme": {
                    k: round(sum(v) / len(v), 4) for k, v in sorted(found.items())
                },
            }
        )
    chosen = next((p["threshold"] for p in points if p["within_budget"]), None)
    return {
        "generated_by": "backend/scripts/select_ml_step_up.py",
        "data": "synthetic; days 1-30 of the final benchmark bank only",
        "stream_sha256": stream.digest(),
        "training_rows_sha256": manifest["sha256"],
        "method": "out-of-fold probabilities, three ten-day blocks; v3 forests fixed",
        "budget_honest_pause_rate_without_step_up": round(budget, 5),
        "engine_honest_pause_rate_rules_plus_v3_days_1_30": round(engine_v3, 5),
        "chosen_threshold": chosen,
        "shipped_threshold": ML_STEP_UP_THRESHOLD,
        "points": points,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    report = asyncio.run(select())
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "points"}, indent=2))


if __name__ == "__main__":
    main()
