"""Pilot kit: score a bank's labelled transfer history in shadow mode, inside its perimeter.

    uv run python -m scripts.pilot_replay --input transfers.csv --out pilot-out
    uv run python -m scripts.pilot_replay --example example.csv   # input format demo

Writes report.md (kk/ru summary), report.json (all metrics) and decisions.csv (one
decision per transfer_id). Input columns and their meaning: docs/PILOT_KIT.md.
Nothing leaves the machine; no network access is used.
"""

import argparse
import asyncio
import csv
import json
import sys
from datetime import timedelta
from pathlib import Path

from app.services.pilot_replay import (
    PilotInputError,
    decisions_rows,
    read_csv,
    render_markdown,
    replay,
    report,
)

EXAMPLE_COLUMNS = (
    "transfer_id",
    "occurred_at",
    "sender_ref",
    "recipient_ref",
    "amount_kzt",
    "device_ref",
    "active_call",
    "from_deposit",
    "pasted_recipient",
    "label",
    "case_id",
    "scheme",
)


def write_example(path: Path, *, seed: int, clients: int, ordinary: int, cases: int) -> int:
    """Export a small synthetic bank in the kit's input format (with known labels)."""
    from scripts.benchmark_final import Stream

    stream = Stream(seed, clients, ordinary, cases)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(EXAMPLE_COLUMNS)
        for e in stream.events:
            writer.writerow(
                (
                    f"t{e.seq}",
                    (e.at + timedelta(0)).isoformat(),
                    e.sender,
                    e.recipient,
                    f"{e.amount:.2f}",
                    e.device,
                    str(e.active_call).lower(),
                    str(e.from_deposit).lower(),
                    str(e.pasted).lower(),
                    "fraud" if e.case is not None else "legit",
                    e.case or "",
                    e.kind if e.case is not None else "",
                )
            )
    return len(stream.events)


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--input", type=Path, help="CSV of transfers (see docs/PILOT_KIT.md)")
    parser.add_argument("--out", type=Path, default=Path("pilot-out"))
    parser.add_argument("--warmup-days", type=int, default=7)
    parser.add_argument(
        "--pause-budget",
        type=float,
        default=0.03,
        help="largest acceptable share of honest transfers paused when choosing the threshold",
    )
    parser.add_argument("--calibration-share", type=float, default=0.5)
    parser.add_argument("--timezone", default="Asia/Almaty", help="for timestamps without offset")
    parser.add_argument(
        "--unlabelled",
        choices=("legit", "unknown"),
        default="legit",
        help="how to treat rows with an empty label (banks usually label only confirmed fraud)",
    )
    parser.add_argument("--example", type=Path, help="write a synthetic example input and exit")
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    if args.example is not None:
        count = write_example(args.example, seed=args.seed, clients=300, ordinary=6000, cases=6)
        print(f"wrote {count} transfers to {args.example}")
        return
    if args.input is None:
        parser.error("--input is required (or --example to see the format)")
    if not 0 < args.calibration_share < 1 or not 0 < args.pause_budget < 1:
        parser.error("--calibration-share and --pause-budget must be between 0 and 1")
    try:
        transfers = read_csv(str(args.input), timezone=args.timezone, unlabelled=args.unlabelled)
        scored, meta = asyncio.run(replay(transfers, warmup_days=args.warmup_days))
        result = report(
            scored,
            meta,
            pause_budget=args.pause_budget,
            calibration_share=args.calibration_share,
        )
    except PilotInputError as exc:
        print("Input refused, nothing was scored:", file=sys.stderr)
        for problem in exc.problems:
            print(f"  - {problem}", file=sys.stderr)
        raise SystemExit(2) from exc
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "report.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (args.out / "report.md").write_text(render_markdown(result), encoding="utf-8")
    rows = decisions_rows(scored)
    with (args.out / "decisions.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    prod = result["production_thresholds"]["pause_or_block"]
    print(
        json.dumps(
            {
                "scored": result["volume"]["scored_transfers"],
                "fraud_money_stopped": prod["fraud_money_stopped"],
                "honest_extra_pause_rate": prod["honest_extra_pause_rate"],
                "chosen_pause_threshold": result["threshold_selection"]["chosen_pause_threshold"],
                "out": str(args.out),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
