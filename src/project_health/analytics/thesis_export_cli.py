"""CLI for exporting reproducible thesis experiment materials."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .thesis_export import ThesisExportError, export_thesis_package


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export privacy-safe, reproducible thesis experiment materials."
    )
    parser.add_argument(
        "--experiment-report",
        required=True,
        type=Path,
        help="successful Plan 9 experiment report JSON path",
    )
    parser.add_argument(
        "--annotation-report",
        required=True,
        type=Path,
        help="successful Plan 10 annotation evaluation report JSON path",
    )
    parser.add_argument(
        "--curated-root",
        default=Path("data/curated"),
        type=Path,
        help="root of curated monthly results (default: data/curated)",
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="new thesis material package directory",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = export_thesis_package(
            args.experiment_report,
            args.annotation_report,
            args.output_dir,
            args.curated_root,
        )
    except (ThesisExportError, OSError, ValueError) as exc:
        print(f"Thesis material export failed: {exc}", file=sys.stderr)
        return 1

    print(f"Thesis material package exported: {result.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
