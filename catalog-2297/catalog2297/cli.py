from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import (
    load_case,
    run_scenario,
    verify_chain,
    write_report_outputs,
)


def _print_json(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m catalog2297",
        description="Two-society rubbing cataloging, partial receipt, citation and joint-volume gates",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    verify = sub.add_parser("verify", help="Verify the simulated chain and package case")
    verify.add_argument("--case", type=Path, default=None)

    decide = sub.add_parser("decide", help="Run the morning/tomorrow-night decision scenario")
    decide.add_argument("--case", type=Path, default=None)
    decide.add_argument("--output-dir", type=Path, default=None)
    decide.add_argument("--write", action="store_true", help="Write JSON/Markdown artifacts")

    run = sub.add_parser("run", help="Run the full scenario and write report artifacts")
    run.add_argument("--case", type=Path, default=None)
    run.add_argument("--output-dir", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    case = load_case(args.case) if getattr(args, "case", None) else load_case()

    if args.command == "verify":
        report = verify_chain(case)
        _print_json(report)
        return 0 if report["ok"] else 1

    report = run_scenario(case)
    if args.command == "run" or args.write:
        paths = write_report_outputs(report, args.output_dir)
        print("WROTE")
        for key, path in paths.items():
            print(f"  {key}: {path}")
    else:
        summary = {
            "chain_ok": report["chain_verification"]["ok"],
            "baseline_layers_ok": report["baseline_layers"]["ok"],
            "scholar_can_cite_morning": report["scholar_morning_citation"]["can_cite_formally"],
            "primary_citation": report["scholar_morning_citation"]["primary_citation"],
            "comparison_joint_now": report["choice_evaluation"]["independent_path"][
                "comparison_library_registers_joint_work_now"
            ],
            "morning_local_alias_blocked_codes": report["replica_decision"][
                "rejected_as_complete_receipt"
            ]["blocking_codes"],
            "future_comparison_joint_work_count": report["future_joint_publication"][
                "comparison_joint_work_count"
            ],
            "decision": report["decision"],
        }
        _print_json(summary)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
