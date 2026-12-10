import csv
from pathlib import Path

import pytest

from app.services.antifraud import COOLING_OFF_THRESHOLD
from app.services.pilot_replay import (
    PilotInputError,
    decisions_rows,
    parse_rows,
    read_csv,
    render_markdown,
    replay,
    report,
)
from scripts.pilot_replay import write_example

HEADER = ["transfer_id", "occurred_at", "sender_ref", "recipient_ref", "amount_kzt"]


def _row(**values: str) -> dict[str, str]:
    base = {
        "transfer_id": "t1",
        "occurred_at": "2026-10-01T10:00:00+05:00",
        "sender_ref": "s1",
        "recipient_ref": "r1",
        "amount_kzt": "1000",
    }
    return base | values


def test_personal_identifier_columns_are_refused_before_reading_rows() -> None:
    with pytest.raises(PilotInputError) as exc:
        parse_rows([_row()], [*HEADER, "iin", "Phone"])
    assert "iin" in str(exc.value)
    assert "phone" in str(exc.value)


def test_bad_rows_refuse_the_whole_file() -> None:
    rows = [
        _row(),
        _row(transfer_id="t1"),  # duplicate
        _row(transfer_id="t3", amount_kzt="-5"),
        _row(transfer_id="t4", active_call="maybe"),
        _row(transfer_id="t5", occurred_at="yesterday"),
    ]
    with pytest.raises(PilotInputError) as exc:
        parse_rows(rows, [*HEADER, "active_call"])
    text = " ".join(exc.value.problems)
    assert "duplicate" in text
    assert "amount_kzt" in text
    assert "active_call" in text
    assert "ISO 8601" in text
    with pytest.raises(PilotInputError, match="missing required columns"):
        parse_rows([], HEADER[:-1])


def test_labels_signals_and_naive_times_are_parsed() -> None:
    rows = [
        _row(occurred_at="2026-10-01 10:00", label="", active_call="да"),
        _row(transfer_id="t2", label="FRAUD", case_id="c1", active_call=""),
    ]
    first, second = parse_rows(rows, [*HEADER, "label", "case_id", "active_call"])
    assert first.label == "legit"  # banks usually label only confirmed fraud
    assert first.signals["active_call"] is True
    assert first.occurred_at.utcoffset() is not None
    assert first.occurred_at.hour == 5  # 10:00 Asia/Almaty
    assert second.label == "fraud"
    assert second.case_id == "c1"
    assert second.signals["active_call"] is None
    unknown = parse_rows([_row()], HEADER, unlabelled="unknown")
    assert unknown[0].label == "unknown"


@pytest.fixture(scope="module")
def example(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("kit") / "example.csv"
    assert write_example(path, seed=7, clients=100, ordinary=800, cases=2) > 800
    return path


async def test_shadow_replay_reports_on_labelled_history(example: Path) -> None:
    transfers = read_csv(str(example))
    scored, meta = await replay(transfers, warmup_days=7)
    again, _ = await replay(transfers, warmup_days=7)
    assert [s.score for s in scored] == [s.score for s in again]  # deterministic

    r = report(scored, meta, pause_budget=0.05)
    assert r["volume"]["no_decision_rate"] == 0
    assert r["volume"]["fraud_cases"] == 12  # 2 cases x 6 schemes
    prod = r["production_thresholds"]
    assert prod["pause"] == COOLING_OFF_THRESHOLD
    pause = prod["pause_or_block"]
    assert 0 < pause["fraud_money_stopped"] <= 1
    assert 0 <= prod["honest_block_rate"] <= pause["honest_extra_pause_rate"] < 1
    rates = [row["honest_extra_pause_rate"] for row in r["threshold_curve"]]
    assert rates == sorted(rates, reverse=True)  # a higher threshold never adds pauses
    selection = r["threshold_selection"]
    if selection["chosen_pause_threshold"] is not None:
        assert selection["calibration"]["honest_extra_pause_rate"] <= 0.05
        assert selection["check"] is not None
    step = r["ml_step_up"]["candidates"]
    assert step[-1]["threshold"] == "inf"
    assert step[-1]["honest_extra_pause_rate"] <= step[0]["honest_extra_pause_rate"]
    assert r["engine_latency_ms"]["p99"] >= r["engine_latency_ms"]["p50"] > 0
    assert set(r["signal_coverage"]) >= {"active_call", "pasted_recipient", "device_ref"}

    markdown = render_markdown(r)
    assert "Теневой прогон" in markdown
    assert "көлеңкелі" in markdown


async def test_decisions_carry_only_the_banks_transfer_ids(example: Path) -> None:
    transfers = read_csv(str(example))
    scored, _ = await replay(transfers, warmup_days=7)
    rows = decisions_rows(scored)
    assert len(rows) == len(scored)
    refs = {t.sender_ref for t in transfers} | {t.recipient_ref for t in transfers}
    assert not refs & {value for row in rows for value in row.values()}
    assert {row["decision"] for row in rows} <= {"approved", "cooling_off", "blocked"}
    with example.open(encoding="utf-8") as handle:
        assert len(list(csv.DictReader(handle))) == len(transfers)
