from app.ml.features import FEATURE_NAMES
from app.services import antifraud
from scripts.benchmark_final import Stream, run

TOGGLED = (
    "NEW_PAYEE_DAILY_LIMIT_KZT",
    "SPLIT_PATTERN_MIN_PAYMENTS",
    "PROBE_MAX_KZT",
    "ESCALATION_MIN_KZT",
    "ESTABLISHED_PAIR_MIN_SETTLED",
    "COLLECTION_SHARE_MAX_KZT",
)
PROTECTED = {"age", "gender", "home city", "nationality", "income"}


async def test_a_small_benchmark_is_reproducible_and_leaves_the_rules_on() -> None:
    before = {name: getattr(antifraud, name) for name in TOGGLED}
    report = await run(7, 100, 800, 2, loso=False)

    assert {name: getattr(antifraud, name) for name in TOGGLED} == before
    assert report["stream_sha256"] == Stream(7, 100, 800, 2).digest()
    assert report["stream_sha256"] != Stream(8, 100, 800, 2).digest()
    assert report["features_used"] == list(FEATURE_NAMES)
    assert set(report["features_excluded"]) == PROTECTED
    assert not PROTECTED & {name.replace("_", " ") for name in FEATURE_NAMES}
    assert set(report["variants"]) == {
        "rules_only",
        "rules_plus_shipped_model",
        "rules_plus_shipped_model_without_step_up",
        "rules_plus_v3",
        "rules_plus_time_split_model",
        "rules_plus_time_split_model_without_paste",
        "rules_only_without_new_payee_rules",
        "rules_only_without_established_rule",
        "rules_plus_shipped_model_without_established_rule",
    }
    for variant in report["variants"].values():
        production = variant["production"]
        assert production["pause_threshold"] == antifraud.COOLING_OFF_THRESHOLD
        assert 0 <= production["false_block_rate"] <= production["false_pause_rate"] <= 1
        assert 0 <= production["fraud_money_stopped"] <= 1
        assert production["honest_pauses"] == sum(production["honest_pauses_by_kind"].values())
        for fixed in variant["fixed_false_pause"]:
            assert fixed["false_pause_rate"] <= fixed["target_false_pause"]
        for point in variant["ml_ranked_queue"]:
            assert 0 <= point["fraud_money_stopped"] <= 1
            if point["cut"] == "oracle":
                assert point["false_pause_rate"] <= point["target_false_pause"]
    # Rules alone have no model probability to rank by.
    assert report["variants"]["rules_only"]["ml_ranked_queue"] == []
    assert len(report["variants"]["rules_plus_time_split_model"]["ml_ranked_queue"]) == 6
    assert report["test_honest_transfers"] < report["test_transfers"] < report["transfers"]
    # A small bank is not the stream the shipped model learned from.
    assert report["shipped_model"]["training_rows_match_this_stream"] is False
    assert report["shipped_model"]["step_up_threshold"] is not None
