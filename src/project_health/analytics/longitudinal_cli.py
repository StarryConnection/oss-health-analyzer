"""Command-line entry point for annual experiment comparison."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .longitudinal import LongitudinalError, compare_experiments


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compare the 2024 and 2025 local health experiments."
    )
    parser.add_argument(
        "--reports",
        required=True,
        nargs=2,
        type=Path,
        metavar=("REPORT_2024", "REPORT_2025"),
        help="two successful annual experiment report JSON files",
    )
    parser.add_argument(
        "--output-file",
        required=True,
        type=Path,
        help="longitudinal comparison report JSON output path",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        output = compare_experiments(args.reports, args.output_file)
    except (LongitudinalError, OSError, ValueError):
        print("Longitudinal comparison failed.", file=sys.stderr)
        return 1
    print(f"Longitudinal comparison completed: {output.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
