"""Command-line entry point for local data normalization."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .normalizer import ProcessingError, process_run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Normalize one successful GitHub collection run into processed JSONL files."
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        type=Path,
        help="successful raw collection run directory",
    )
    parser.add_argument(
        "--output-dir",
        default=Path("data/processed"),
        type=Path,
        help="root directory for processed runs (default: data/processed)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        output_dir = process_run(args.input_dir, args.output_dir)
    except (ProcessingError, OSError, ValueError) as exc:
        print(f"Processing failed: {exc}", file=sys.stderr)
        return 1

    print(f"Processing completed: {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
