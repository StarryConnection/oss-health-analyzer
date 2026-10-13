"""Command line entry point for strict, offline platform validation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

from project_health.analytics.platform_validation import (
    PlatformValidationError,
    evaluate_platform_validation,
    write_platform_validation_report,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m project_health.analytics.platform_validation_cli",
        description=(
            "Validate a frozen local study manifest against selected curated runs "
            "and an optional strict reference bundle. This command never collects data."
        ),
    )
    parser.add_argument("--study-manifest", required=True, type=Path)
    parser.add_argument("--curated-root", required=True, type=Path)
    parser.add_argument("--references", type=Path)
    parser.add_argument("--output-file", required=True, type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    try:
        report = evaluate_platform_validation(
            arguments.study_manifest,
            arguments.curated_root,
            arguments.references,
        )
        write_platform_validation_report(report, arguments.output_file)
    except PlatformValidationError as exc:
        print(f"platform validation failed: {exc.code}", file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError):
        print("platform validation failed: input_or_output_error", file=sys.stderr)
        return 2
    except Exception:
        print("platform validation failed: internal_error", file=sys.stderr)
        return 2

    print(
        json.dumps(
            {
                "report_written": True,
                "status": report["status"],
                "decision": report["decision"],
                "calibration_status": report["calibration_status"],
            },
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["build_parser", "main"]
