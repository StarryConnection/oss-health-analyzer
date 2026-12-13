"""Score explicitly selected, validated local curated runs without writing them."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .proposal_cli import _unique_object, evaluate_batch
from .proposal_curated import build_proposal_batch


def evaluate_curated_config(data: Mapping[str, Any], *, legacy_imputation: bool = False) -> dict[str, Any]:
    """Bridge explicit curated runs to the standalone proposal scorer."""
    required = {"batch_id", "period", "allow_imputed", "dimensions", "runs"}
    if not isinstance(data, Mapping) or set(data) != required:
        raise ValueError("config must specify batch_id, period, allow_imputed, dimensions and runs")
    paths = data["runs"]
    if not isinstance(paths, Mapping) or not paths:
        raise ValueError("runs must be a nonempty project-to-path mapping")
    runs = {}
    for project, path in paths.items():
        if not isinstance(project, str) or not project.strip() or not isinstance(path, str):
            raise ValueError("each run requires a project ID and an absolute path")
        location = Path(path)
        if not location.is_absolute():
            raise ValueError("each run requires a project ID and an absolute path")
        runs[project] = location
    bridge = build_proposal_batch(
        runs, period=data["period"], batch_id=data["batch_id"],
        dimensions=data["dimensions"], allow_imputed=data["allow_imputed"],
    )
    result = evaluate_batch(bridge["batch"], legacy_imputation=legacy_imputation)
    result["sources"] = bridge["sources"]
    result["metric_selections"] = bridge["metric_selections"]
    result["limitations"].extend(bridge["limitations"])
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score explicitly selected local curated runs; output JSON to stdout.")
    parser.add_argument("--config", type=Path, required=True, help="UTF-8 JSON with absolute run paths and explicit policy")
    args = parser.parse_args(argv)
    try:
        with args.config.open("rb") as handle:
            raw = handle.read(8 * 1024 * 1024 + 1)
        if len(raw) > 8 * 1024 * 1024:
            raise ValueError("config file exceeds 8 MiB")
        payload = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_object)
        result = evaluate_curated_config(payload)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    except OSError:
        print("Proposal curated scoring failed: config or source is unavailable", file=sys.stderr)
        return 1
    except (UnicodeError, ValueError, TypeError, OverflowError, RecursionError) as exc:
        print(f"Proposal curated scoring failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
