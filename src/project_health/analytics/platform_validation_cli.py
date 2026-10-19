"""Command line entry point for strict, offline platform validation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

from project_health.analytics.model_quality import (
    MODEL_QUALITY_PROTOCOL_VERSION,
    create_development_freeze_receipt,
    evaluate_model_quality,
)
from project_health.analytics.platform_validation import (
    PlatformValidationError,
    evaluate_study,
    write_platform_validation_report,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m project_health.analytics.platform_validation_cli",
        description=(
            "Offline dispatch for platform-validation-v1 (report v2) and model-quality-v1 "
            "(research report v3). Reads only selected curated runs and declared references; "
            "never collects data."
        ),
    )
    parser.add_argument("--study-manifest", required=True, type=Path)
    parser.add_argument("--curated-root", required=True, type=Path)
    parser.add_argument("--references", type=Path)
    parser.add_argument(
        "--development-freeze",
        type=Path,
        help="required for model-quality-v1 validation; pass the create-only development receipt",
    )
    parser.add_argument("--study-design", type=Path,
                        help="M1 design-freeze.json when its SHA is declared in the new study")
    parser.add_argument("--output-file", required=True, type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    try:
        report = evaluate_study(
            arguments.study_manifest,
            arguments.curated_root,
            arguments.references,
            model_quality_handler=evaluate_model_quality,
            development_freeze=arguments.development_freeze,
            output_file=arguments.output_file,
            study_design=arguments.study_design,
        )
        write_platform_validation_report(report, arguments.output_file)
        development_freeze_created = None
        if (
            report.get("protocol_version") == MODEL_QUALITY_PROTOCOL_VERSION
            and report.get("phase") == "development"
            and report.get("development_selection") is not None
        ):
            development_freeze_created = str(
                create_development_freeze_receipt(
                    arguments.study_manifest,
                    arguments.output_file,
                    study_design=arguments.study_design,
                )
            )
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
                **(
                    {
                        "phase": report["phase"],
                        "reveal_consumed": report["reveal_consumed"],
                        "development_freeze_created": development_freeze_created is not None,
                        "development_freeze_path": development_freeze_created,
                    }
                    if report.get("protocol_version") == MODEL_QUALITY_PROTOCOL_VERSION
                    else {}
                ),
            },
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["build_parser", "main"]
