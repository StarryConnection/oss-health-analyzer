"""Command-line entry point for local activity metric calculation."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .metrics import MetricsError, calculate_metrics


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Calculate monthly activity metrics from normalized JSONL files."
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        type=Path,
        help="successful processed run directory",
    )
    parser.add_argument(
        "--output-dir",
        default=Path("data/curated"),
        type=Path,
        help="root directory for metric results (default: data/curated)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        output_dir = calculate_metrics(args.input_dir, args.output_dir)
    except (MetricsError, OSError, ValueError) as exc:
        print(f"Metrics failed: {exc}", file=sys.stderr)
        return 1

    print(f"Metrics completed: {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
