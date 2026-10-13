"""Command-line entry point for local activity metric calculation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .contributor_extensions import build_contributor_extensions
from .metrics import MetricsError, _write_json_atomic, calculate_metrics

CONTRIBUTOR_STRUCTURE_FILE = "contributor-structure.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Calculate monthly activity metrics from normalized JSONL files."
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        type=Path,
        help="successful processed run directory",
    )
    parser.add_argument(
        "--output-dir",
        default=Path("data/curated"),
        type=Path,
        help="root directory for metric results (default: data/curated)",
    )
    parser.add_argument(
        "--contributor-structure",
        action="store_true",
        help=(
            "also write the optional contributor-structure.json extension for "
            "this run; results without it stay valid"
        ),
    )
    return parser


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            text = line.strip()
            if not text:
                continue
            value = json.loads(text)
            if not isinstance(value, dict):
                raise ValueError(f"{path.name} line {line_number} is not an object")
            records.append(value)
    return records


def calculate_contributor_structure(input_dir: Path, curated_dir: Path) -> Path:
    """Write the optional contributor structure extension for one curated run.

    The extension is additive: it never rewrites summary.json, metrics.jsonl or
    any health document, and a run without it stays fully valid.
    """

    source_dir = Path(input_dir)
    run_dir = Path(curated_dir)
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    metric_rows = _read_jsonl(run_dir / "metrics.jsonl")
    commits = _read_jsonl(source_dir / "commits.jsonl")
    extension = build_contributor_extensions(summary, metric_rows, commits)
    target = run_dir / CONTRIBUTOR_STRUCTURE_FILE
    if target.exists():
        raise MetricsError(f"output file already exists: {target}")
    _write_json_atomic(target, extension)
    return target


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        output_dir = calculate_metrics(args.input_dir, args.output_dir)
    except (MetricsError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Metrics failed: {exc}", file=sys.stderr)
        return 1

    if args.contributor_structure:
        try:
            calculate_contributor_structure(args.input_dir, output_dir)
        except (MetricsError, OSError, ValueError, json.JSONDecodeError) as exc:
            print(
                f"Contributor structure failed: {exc} "
                f"(metrics were already written to {output_dir})",
                file=sys.stderr,
            )
            return 1

    print(f"Metrics completed: {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
