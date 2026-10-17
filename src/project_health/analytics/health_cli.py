"""Command-line entry point for local health scoring."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .health import DEFAULT_MODEL_NAME, HealthError, calculate_health


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Calculate a configured health score from monthly activity metrics."
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        type=Path,
        help="curated metrics run directory",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL_NAME,
        help=(
            "health model name (default: baseline-v1; calibrated-v1 writes "
            "health-calibrated.json; candidate-v1 writes health-candidate-v1.json. "
            "Candidate input evidence may yield null scores; no platform calibration is implied.)"
        ),
    )
    parser.add_argument(
        "--model-config",
        type=Path,
        help="optional health model configuration JSON path",
    )
    parser.add_argument(
        "--output-file",
        type=Path,
        help="output JSON path (default depends on --model)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        output_file = calculate_health(
            args.input_dir,
            args.output_file,
            args.model,
            args.model_config,
        )
    except (HealthError, OSError, ValueError) as exc:
        print(f"Health scoring failed: {exc}", file=sys.stderr)
        return 1

    print(f"Health scoring completed: {output_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
