# Hybrid scoring model

The backend combines behavioral rules, Redis velocity, the transaction graph and
local scikit-learn random forests. Version `bcc-synthetic-rf-v4` keeps both forests
of `bcc-synthetic-rf-v3` unchanged and adds a third one for a single segment: a first
payment to a new payee without a phone call.

- During a phone call: 32 trees, maximum depth 9, fitted on 18,000 synthetic transfers
  including dictated payments, legitimate phone assistance, large payments and missing
  browser observations.
- Other payments: the original 24-tree forest reproduced from the v2 generator and its
  12,000 training rows. It alone drives the capped uplift below, as in v3.
- New payee, no call (v4): 24 trees, depth 8, fitted on v2 routine rows of that segment
  and days 1-30 of the final benchmark bank (`final_bank_days_1_30.npz`, checked against
  its manifest hash before training; days 31-45 are never used). It is a second opinion:
  at a probability of 50 or more it asks the questionnaire (`ML_STEP_UP`, a floor at the
  pause threshold, never a block), and `ml_score` shown to SOC and used for the
  `order=risk` queue is the higher of the two forests. The threshold was chosen on
  out-of-fold probabilities for days 1-30 (`scripts/select_ml_step_up.py`).

The combined release is evaluated on 6,000 new synthetic draws with a separate
seed. A second, independently implemented challenge measures full-engine decisions
and the resulting friction for legitimate callers. Both datasets use invented
accounts and scenario labels. The paired results include the missed payments and
false holds. [Evaluation evidence](../../../docs/MODEL_EVALUATION.md)

From `backend/`:

```sh
uv run python -m scripts.train_fraud_model
uv run python -m scripts.select_ml_step_up      # threshold evidence, days 1-30 only
uv run python -m scripts.benchmark_final --export-training-rows   # rebuild the rows file
uv run python -m scripts.benchmark_antifraud
uv run python -m scripts.benchmark_antifraud --redis-url redis://localhost:6379/0
uv run python -m scripts.evaluate_fraud_model --output ../.local-checks/model-evaluation.json
```

Docker trains `app/ml/fraud_model.joblib` at build time. Local/demo engine construction
trains it if absent and caches it per process before accepting requests. Artifacts are
written atomically; local/demo mode regenerates changed feature/model/sklearn versions.
Pilot startup requires an existing compatible artifact and never retrains a replacement.
The generated binary is ignored by Git. Only load artifacts generated locally
from trusted source; joblib uses pickle. Corrupt artifacts fail startup rather
than silently serving a different scoring policy.
Finite values, valid classes/probabilities, feature counts and bounded acyclic tree
topology are validated before serving. The readiness probe also checks finite scores
and contributor values.

The serving representation copies fitted tree arrays once. Each request follows
the trees and averages their leaf probabilities, matching sklearn `predict_proba`
(including float32 input conversion). This avoids per-request worker scheduling
and yields local feature contributions in the same traversal. Tests compare the
scorer against sklearn on independent samples and check contribution additivity.

The residual blend is:

```text
uplift = round(0.25 * max(0, ml_score - 40))   # at most 15 points
final = min(policy_cap, original_rule_score + uplift)
```

Existing rule decisions are floors. Behavioral-only evidence remains capped at
74. ML cannot newly block a transfer without recipient mule corroboration
(cash-out, transit, or a SOC flag). Shared devices alone never corroborate a mule.
A collection or sender pass-through signal alone cannot justify an ML-induced block. An applied uplift
adds the bilingual `ML_RISK_UPLIFT` reason, persisted in the existing risk events.

`POST /api/v1/transfers/evaluate` accepts these additional context fields:

```json
{
  "pasted_recipient": true,
  "typing_duration_ms": 12000,
  "hesitation_count": 3,
  "recipient_input_length": 12,
  "hesitation_ms": 8000
}
```

All fields are optional. The first three default to false, null, and zero.
Character count and pause duration also default to null. Typing speed is measured
characters / seconds; it is unknown when length or positive duration is absent.
The duration of pauses is never inferred from their count. Missing measurements
are encoded as -1, distinct from a measured zero. Numeric inputs are bounded and
reject negatives/fractions. Browser context is untrusted supplemental evidence;
omitting it never removes server-side graph or velocity checks. Pasting during
an active call adds the explicit `PASTED_DURING_CALL` reason in kk and ru.

Responses retain existing fields and add `ml_score` (probability × 100),
`ml_base_score`, `ml_model_version`, `ml_explanation_method`, and `ml_contributors`.
The method is `tree_path_probability`, **not SHAP**. Each contributor contains
the feature, observed value, signed probability-point contribution, and kk/ru
labels. Positive contributions increase model risk; negative ones decrease it.
Only the top five by absolute magnitude are returned, so these five alone need
not sum to the prediction. Internally, all contributions plus the forest's mean
root probability sum to its output. Base scores and contributions refer to the
forest selected for this transfer. Contributions precede blending/policy caps.

Latency tests cover warm inference with explanation generation (<2 ms p95) and
the complete scoring engine with Redis/graph work (<15 ms p95), excluding HTTP,
SQL persistence, startup/training, and network deployment overhead. The default
benchmark uses fakeredis and reports that fact; `--redis-url` uses a real server
with unique test account keys that expire normally. Neither benchmark is a
production-load guarantee.
