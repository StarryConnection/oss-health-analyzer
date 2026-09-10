"""Command-line entry point for the local batch analysis pipeline."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .pipeline import PipelineError, run_batch_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Process one batch manifest into local metrics, health scores, and a report."
    )
    parser.add_argument(
        "--input-manifest",
        required=True,
        type=Path,
        help="Plan 7 batch manifest JSON path",
    )
    parser.add_argument(
        "--raw-root",
        default=Path("data/raw"),
        type=Path,
        help="root of raw collection runs (default: data/raw)",
    )
    parser.add_argument(
        "--processed-root",
        default=Path("data/processed"),
        type=Path,
        help="root for normalized runs (default: data/processed)",
    )
    parser.add_argument(
        "--curated-root",
        default=Path("data/curated"),
        type=Path,
        help="root for monthly metrics and health outputs (default: data/curated)",
    )
    parser.add_argument(
        "--report-file",
        type=Path,
        help="optional JSON report path",
    )
    parser.add_argument(
        "--model-config",
        type=Path,
        help="optional health model configuration JSON path",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report_file = run_batch_pipeline(
            args.input_manifest,
            args.raw_root,
            args.processed_root,
            args.curated_root,
            args.report_file,
            args.model_config,
        )
    except (PipelineError, OSError, ValueError) as exc:
        print(f"Batch pipeline failed: {exc}", file=sys.stderr)
        return 1

    import json

    report = json.loads(report_file.read_text(encoding="utf-8"))
    if report["status"] != "success":
        print("Batch pipeline completed with failures.", file=sys.stderr)
        return 1

    print(f"Batch pipeline completed: {report_file.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
