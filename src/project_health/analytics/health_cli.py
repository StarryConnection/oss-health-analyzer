"""Command-line entry point for local health scoring."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .health import HealthError, calculate_health


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Calculate a baseline health score from monthly activity metrics."
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        type=Path,
        help="curated metrics run directory",
    )
    parser.add_argument(
        "--output-file",
        type=Path,
        help="output JSON path (default: <input-dir>/health.json)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        output_file = calculate_health(args.input_dir, args.output_file)
    except (HealthError, OSError, ValueError) as exc:
        print(f"Health scoring failed: {exc}", file=sys.stderr)
        return 1

    print(f"Health scoring completed: {output_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
