"""Command-line entry point for thesis table and SVG generation."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .thesis_artifacts import ThesisArtifactsError, export_thesis_artifacts


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate thesis tables and SVG figures from a thesis package."
    )
    parser.add_argument("--package-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        output = export_thesis_artifacts(args.package_dir, args.output_dir)
    except (ThesisArtifactsError, OSError, ValueError) as exc:
        print(f"Thesis artifact generation failed: {exc}", file=sys.stderr)
        return 1
    print(f"Thesis artifacts exported: {output.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
