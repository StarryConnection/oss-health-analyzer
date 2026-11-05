"""Score an explicit local, single-period five-dimension proposal batch.

This independent entry point consumes user-supplied observations and frozen
historical inputs; it does not collect or load real project runs automatically.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .proposal_ahp import DIMENSIONS
from .proposal_health import score_normalized_batches
from .proposal_normalization import normalize_batch


def evaluate_batch(data: Mapping[str, Any]) -> dict[str, Any]:
    """Evaluate an explicit batch without guessing metrics or imputation policy."""
    required = {"batch_id", "period", "allow_imputed", "dimensions"}
    if not isinstance(data, Mapping) or set(data) != required:
        raise ValueError("batch must contain batch_id, period, allow_imputed and dimensions")
    dimensions = data["dimensions"]
    if not isinstance(dimensions, Mapping) or set(dimensions) != set(DIMENSIONS):
        raise ValueError("exactly the five proposal dimensions are required")
    if not isinstance(data["allow_imputed"], bool):
        raise ValueError("allow_imputed must be specified as a boolean")
    batches = {}
    for name in DIMENSIONS:
        spec = dimensions[name]
        required_fields = {"observations", "count_metric", "reverse"}
        optional_fields = {"historical_values", "historical_baseline_id"}
        if (not isinstance(spec, Mapping) or not required_fields.issubset(spec)
                or set(spec) - required_fields - optional_fields):
            raise ValueError(f"invalid dimension input: {name}")
        batches[name] = normalize_batch(
            spec["observations"], count_metric=spec["count_metric"], reverse=spec["reverse"],
            period=data["period"], batch_id=data["batch_id"],
            historical_values=spec.get("historical_values"),
            historical_baseline_id=spec.get("historical_baseline_id"),
        )
    result = score_normalized_batches(batches, allow_imputed=data["allow_imputed"])
    result["model"] = "proposal-standalone-v1"
    result["limitations"] = [
        "Inputs, metric choices and historical baseline are caller supplied and not independently verified.",
        "Imputed values participate in batch IQR calculations and may affect other projects.",
        "This is an exploratory result; model accuracy has not been established.",
    ]
    return result


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score explicit proposal batches without modifying source data.")
    parser.add_argument("--input-file", type=Path, required=True, help="UTF-8 JSON batch file; result is written to stdout")
    args = parser.parse_args(argv)
    try:
        with args.input_file.open("rb") as handle:
            raw = handle.read(8 * 1024 * 1024 + 1)
        if len(raw) > 8 * 1024 * 1024:
            raise ValueError("batch file exceeds 8 MiB")
        payload = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_object)
        result = evaluate_batch(payload)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    except (OSError, UnicodeError, ValueError, TypeError, OverflowError, RecursionError) as exc:
        print(f"Proposal scoring failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
