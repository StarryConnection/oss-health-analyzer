"""Command-line entry point for optional Spark metrics materialization."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .spark_parity import SparkParityError, materialize_spark_metrics


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Materialize Spark monthly metrics after matching a Python curated run."
        )
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        help="local processed run directory or an hdfs:// input URI",
    )
    parser.add_argument(
        "--reference-run",
        required=True,
        type=Path,
        help="existing Python curated run directory used as the parity reference",
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="new Spark curated run directory; existing directories are never replaced",
    )
    parser.add_argument(
        "--master",
        default="local[*]",
        help="Spark master, default: local[*]",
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
        output = materialize_spark_metrics(
            input_uri=args.input_dir,
            reference_run=args.reference_run,
            output_dir=args.output_dir,
            master=args.master,
            model_config=args.model_config,
        )
    except (SparkParityError, OSError, ValueError) as exc:
        print(f"Spark metrics materialization failed: {exc}", file=sys.stderr)
        return 1

    print(f"Spark metrics materialized: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
