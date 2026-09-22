"""Command-line entry point for thesis package auditing."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .thesis_audit import ThesisAuditError, audit_thesis_package


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audit a generated cross-year thesis material package."
    )
    parser.add_argument(
        "--package-dir",
        required=True,
        type=Path,
        help="directory created by longitudinal_export_cli",
    )
    parser.add_argument(
        "--output-file",
        required=True,
        type=Path,
        help="new JSON file for the audit result",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        output = audit_thesis_package(args.package_dir, args.output_file)
    except (ThesisAuditError, OSError, ValueError) as exc:
        print(f"Thesis package audit failed: {exc}", file=sys.stderr)
        return 1

    import json

    payload = json.loads(output.read_text(encoding="utf-8"))
    print(
        "Thesis package audit: "
        f"{payload.get('status', 'failed')} "
        f"({payload.get('summary', {}).get('failed_count', 0)} failed checks)"
    )
    return 0 if payload.get("status") == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
