"""Command-line entry point for the manual annotation workflow."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .annotations import (
    AnnotationError,
    evaluate_annotations,
    prepare_annotation_template,
)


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

    evaluate = subparsers.add_parser(
        "evaluate",
        help="compare health models with completed annotation consensus",
    )
    evaluate.add_argument(
        "--experiment-report",
        required=True,
        type=Path,
        help="successful Plan 9 experiment report JSON path",
    )
    evaluate.add_argument(
        "--annotations",
        required=True,
        type=Path,
        help="completed annotation CSV path",
    )
    evaluate.add_argument(
        "--curated-root",
        default=Path("data/curated"),
        type=Path,
        help="root of curated health results (default: data/curated)",
    )
    evaluate.add_argument(
        "--output-file",
        required=True,
        type=Path,
        help="annotation evaluation report JSON output path",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "prepare":
            output_file = prepare_annotation_template(
                args.experiment_report,
                args.output_file,
            )
            message = "Annotation template completed"
        else:
            output_file = evaluate_annotations(
                args.experiment_report,
                args.annotations,
                args.output_file,
                args.curated_root,
            )
            message = "Annotation evaluation completed"
    except (AnnotationError, OSError, ValueError) as exc:
        print(f"Annotation workflow failed: {exc}", file=sys.stderr)
        return 1

    print(f"{message}: {output_file.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
