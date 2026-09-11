"""Command-line entry point for the manual annotation workflow."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .annotations import AnnotationError, prepare_annotation_template


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Prepare and evaluate offline health annotations."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    prepare = subparsers.add_parser(
        "prepare",
        help="generate an empty repository-month annotation CSV",
    )
    prepare.add_argument(
        "--experiment-report",
        required=True,
        type=Path,
        help="successful Plan 9 experiment report JSON path",
    )
    prepare.add_argument(
        "--output-file",
        required=True,
        type=Path,
        help="annotation CSV output path",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        output_file = prepare_annotation_template(
            args.experiment_report,
            args.output_file,
        )
    except (AnnotationError, OSError, ValueError) as exc:
        print(f"Annotation workflow failed: {exc}", file=sys.stderr)
        return 1

    print(f"Annotation template completed: {output_file.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
