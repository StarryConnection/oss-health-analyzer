"""CLI for exporting cross-year thesis experiment materials."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .longitudinal_export import (
    LongitudinalExportError,
    export_longitudinal_thesis_package,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export privacy-safe, reproducible cross-year thesis materials."
    )
    parser.add_argument(
        "--longitudinal-report",
        required=True,
        type=Path,
        help="successful 2024/2025 longitudinal comparison report JSON path",
    )
    parser.add_argument(
        "--annual-reports",
        required=True,
        nargs=2,
        type=Path,
        metavar=("REPORT_2024", "REPORT_2025"),
        help="successful annual experiment report paths for 2024 and 2025",
    )
    parser.add_argument(
        "--annotation-report",
        required=True,
        type=Path,
        help="successful 2025 annotation evaluation report JSON path",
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
        help="new cross-year thesis material package directory",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = export_longitudinal_thesis_package(
            args.longitudinal_report,
            list(args.annual_reports),
            args.annotation_report,
            args.output_dir,
            args.curated_root,
        )
    except (LongitudinalExportError, OSError, ValueError) as exc:
        print(f"Longitudinal thesis export failed: {exc}", file=sys.stderr)
        return 1

    print(f"Longitudinal thesis material package exported: {result.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
