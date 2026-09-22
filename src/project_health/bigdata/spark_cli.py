"""Command-line entry point for the optional PySpark parity check."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .spark_parity import SparkParityError, run_spark_parity


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compare a PySpark monthly aggregation with Python metrics."
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        help="local processed run directory or an hdfs:// input URI",
    )
    parser.add_argument(
        "--expected-metrics",
        required=True,
        type=Path,
        help="local curated metrics.jsonl used as the comparison contract",
    )
    parser.add_argument(
        "--output-file",
        required=True,
        type=Path,
        help="new local JSON parity report",
    )
    parser.add_argument(
        "--master",
        default="local[*]",
        help="Spark master, default: local[*]",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        output = run_spark_parity(
            input_uri=args.input_dir,
            expected_metrics=args.expected_metrics,
            output_file=args.output_file,
            master=args.master,
        )
    except (SparkParityError, OSError, ValueError) as exc:
        print(f"Spark parity failed: {exc}", file=sys.stderr)
        return 1

    import json

    payload = json.loads(output.read_text(encoding="utf-8"))
    print(
        "Spark parity: "
        f"{payload.get('status', 'failed')} "
        f"({payload.get('mismatch_count', 0)} mismatched periods)"
    )
    return 0 if payload.get("status") == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
