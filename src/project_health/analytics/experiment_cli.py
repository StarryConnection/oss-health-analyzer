"""Command-line entry point for the real-sample experiment evaluator."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .experiment import ExperimentError, evaluate_experiment


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audit and compare health models for one fixed local experiment."
    )
    parser.add_argument(
        "--pipeline-report",
        required=True,
        type=Path,
        help="batch pipeline report JSON path",
    )
    parser.add_argument(
        "--experiment-id",
        default="health-v1-2025",
        help="safe experiment identifier (default: health-v1-2025)",
    )
    parser.add_argument(
        "--experiment-config",
        default=None,
        type=Path,
        help="validated batch configuration for the experiment (default: 2025 configuration)",
    )
    parser.add_argument(
        "--raw-root",
        default=Path("data/raw"),
        type=Path,
        help="root of raw batch and collection runs (default: data/raw)",
    )
    parser.add_argument(
        "--processed-root",
        default=Path("data/processed"),
        type=Path,
        help="root of normalized runs (default: data/processed)",
    )
    parser.add_argument(
        "--curated-root",
        default=Path("data/curated"),
        type=Path,
        help="root of curated runs (default: data/curated)",
    )
    parser.add_argument(
        "--output-file",
        required=True,
        type=Path,
        help="experiment report JSON output path",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report_file = evaluate_experiment(
            args.pipeline_report,
            args.output_file,
            args.raw_root,
            args.processed_root,
            args.curated_root,
            args.experiment_id,
            args.experiment_config,
        )
        report = json.loads(report_file.read_text(encoding="utf-8"))
    except (ExperimentError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Experiment evaluation failed: {exc}", file=sys.stderr)
        return 1

    if report.get("status") != "success":
        print("Experiment evaluation completed with exclusions.", file=sys.stderr)
        return 1
    print(f"Experiment evaluation completed: {report_file.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
