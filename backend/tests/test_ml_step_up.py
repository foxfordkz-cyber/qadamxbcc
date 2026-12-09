"""The v4 model and its step-up pause: a floor at the pause threshold, never a block."""

import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime

import fakeredis
import numpy as np
import pytest

from app.ml.features import FEATURE_NAMES, Features
from app.ml.model import (
    MODEL_VERSION,
    V3_MODEL_VERSION,
    Prediction,
    get_model,
    model_from_artifact,
)
from app.ml.training import (
    FINAL_BANK_MANIFEST,
    FINAL_BANK_ROWS,
    ML_STEP_UP_THRESHOLD,
    final_bank_rows,
    rows_digest,
    train,
    train_v3,
)
from app.services import explain
from app.services.antifraud import (
    BLOCK_THRESHOLD,
    COOLING_OFF_THRESHOLD,
    ML_STEP_UP_RULE,
    AntifraudEngine,
    TransferContext,
)
from app.services.graph import GraphStore

CTX = TransferContext(
    tx_id="step-up",
    sender_id="s",
    recipient_id="seller",
    device_id="d",
    amount=45_000,
    occurred_at=datetime(2026, 11, 13, 9, tzinfo=UTC),
    sender_avg_amount=40_000,
    is_new_recipient=True,
    is_new_device=False,
)


def fixed(
    specialist: float | None, threshold: float | None = ML_STEP_UP_THRESHOLD, routine: float = 10
) -> Callable[[Features], Prediction]:
    """A v4 answer: routine forest ``routine``, new-payee forest ``specialist``."""
    shown = max(routine, specialist or 0.0)
    return lambda _features: Prediction(
        shown,
        0,
        (),
        step_up_threshold=threshold,
        uplift_score=routine,
        step_up_score=specialist,
    )


@pytest.mark.parametrize(
    ("probability", "new_payee", "threshold", "expected"),
    [
        (ML_STEP_UP_THRESHOLD, True, ML_STEP_UP_THRESHOLD, COOLING_OFF_THRESHOLD),
        (ML_STEP_UP_THRESHOLD - 0.1, True, ML_STEP_UP_THRESHOLD, None),
        (99.0, False, ML_STEP_UP_THRESHOLD, None),
        (99.0, True, None, None),
        (None, True, ML_STEP_UP_THRESHOLD, None),  # no new-payee forest answered: a call
    ],
)
async def test_step_up_pauses_only_a_confident_first_payment_to_a_new_payee(
    monkeypatch: pytest.MonkeyPatch,
    probability: float | None,
    new_payee: bool,
    threshold: float | None,
    expected: int | None,
) -> None:
    redis = fakeredis.FakeAsyncRedis()
    graph = GraphStore()
    if not new_payee:
        graph.add_transfer("s", "seller", 40_000)
    try:
        engine = AntifraudEngine(redis, graph)
        monkeypatch.setattr(engine.model, "score", fixed(probability, threshold))
        result = await engine.evaluate(CTX if new_payee else replace(CTX, is_new_recipient=False))
        codes = [r.code for r in result.reasons]
        if expected is None:
            assert ML_STEP_UP_RULE not in codes
            assert result.score < COOLING_OFF_THRESHOLD
        else:
            assert result.score == expected
            assert result.decision.value == "cooling_off"
            step = next(r for r in result.reasons if r.code == ML_STEP_UP_RULE)
            assert step.evidence["threshold"] == threshold
            assert step.reason_kk
            assert step.reason_ru
            assert step.reason_kk != step.reason_ru
    finally:
        await redis.aclose()


async def test_step_up_never_adds_to_a_pause_or_reaches_a_block(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redis = fakeredis.FakeAsyncRedis()
    try:
        engine = AntifraudEngine(redis, GraphStore())
        monkeypatch.setattr(engine.model, "score", fixed(100.0, routine=100.0))
        ctx = replace(
            CTX, amount=1_000_000, sender_avg_amount=1000, from_deposit=True, pasted_recipient=True
        )
        result = await engine.evaluate(ctx)
        assert ML_STEP_UP_RULE not in [r.code for r in result.reasons]
        assert result.score < BLOCK_THRESHOLD
    finally:
        await redis.aclose()


async def test_uplift_follows_the_routine_forest_not_the_shown_score(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redis = fakeredis.FakeAsyncRedis()
    try:
        engine = AntifraudEngine(redis, GraphStore())
        # The new-payee forest is confident but below the step-up: no uplift from it.
        monkeypatch.setattr(engine.model, "score", fixed(49.0, threshold=50.0, routine=10.0))
        quiet = await engine.evaluate(CTX)
        monkeypatch.setattr(engine.model, "score", fixed(None, routine=10.0))
        v3_only = await engine.evaluate(CTX)
        assert quiet.score == v3_only.score
        assert "ML_RISK_UPLIFT" not in [r.code for r in quiet.reasons]
        assert quiet.ml_score == 49.0  # the SOC queue still sees the higher opinion
    finally:
        await redis.aclose()


def test_shipped_model_is_v3_plus_a_new_payee_forest() -> None:
    v4, v3 = train(), train_v3()
    assert v4["model_version"] == MODEL_VERSION
    assert v3["model_version"] == V3_MODEL_VERSION
    assert v4["step_up_threshold"] == ML_STEP_UP_THRESHOLD
    x = np.random.default_rng(5).random((64, len(FEATURE_NAMES)), dtype=np.float32)
    for forest in ("call_estimator", "estimator"):
        np.testing.assert_array_equal(v4[forest].predict_proba(x), v3[forest].predict_proba(x))
    assert "new_payee_estimator" in v4
    assert "new_payee_estimator" not in v3
    model = get_model(allow_training=False)
    prediction = model.score(Features(new_recipient=True))
    assert prediction.model_version == MODEL_VERSION
    # Known payees and calls keep v3's scores exactly.
    previous = model_from_artifact(v3)
    for features in (Features(amount_ratio=12), Features(active_call=True, amount_ratio=4)):
        assert model.score(features).score == previous.score(features).score
    assert prediction.step_up_threshold == ML_STEP_UP_THRESHOLD


def test_training_rows_match_their_manifest_and_hold_no_test_days() -> None:
    manifest = json.loads(FINAL_BANK_MANIFEST.read_text(encoding="utf-8"))
    x, y = final_bank_rows()
    assert rows_digest(x, y.astype(np.int8)) == manifest["sha256"]
    assert manifest["train_days"] == 30
    assert manifest["rows"] == len(y)
    assert manifest["stream_sha256"].startswith("c1df7e4c")
    assert FINAL_BANK_ROWS.stat().st_size < 200_000


def test_step_up_reason_is_bilingual() -> None:
    kk, ru = explain.REASONS[ML_STEP_UP_RULE]
    assert "{ml_score}" in kk
    assert "{ml_score}" in ru
