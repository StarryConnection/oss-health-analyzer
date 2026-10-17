"""Command-line entry point for local health model evaluation."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .calibration import evaluate_candidate_model, evaluate_models
from .health import HealthError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compare local health models with deterministic checks."
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        type=Path,
        help="curated metrics run directory",
    )
    parser.add_argument(
        "--output-file",
        required=True,
        type=Path,
        help="evaluation report JSON path",
    )
    parser.add_argument(
        "--model-config",
        type=Path,
        help="optional health model configuration JSON path",
    )
    parser.add_argument(
        "--candidate",
        action="store_true",
        help="write a versioned candidate-v1 descriptive report, not an accuracy/calibration verdict",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        evaluator = evaluate_candidate_model if args.candidate else evaluate_models
        output_file = evaluator(
            args.input_dir,
            args.output_file,
            args.model_config,
        )
    except (HealthError, OSError, ValueError) as exc:
        print(f"Health model evaluation failed: {exc}", file=sys.stderr)
        return 1

    print(f"Health model evaluation completed: {output_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
