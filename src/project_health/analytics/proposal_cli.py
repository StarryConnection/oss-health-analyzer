"""Score an explicit local, single-period five-dimension proposal batch.

This independent entry point consumes user-supplied observations and frozen
historical inputs; it does not collect or load real project runs automatically.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .proposal_ahp import DIMENSIONS
from .proposal_health import score_dimensions, score_normalized_batches
from .proposal_normalization import MAX_DIMENSION_METRICS, _values, normalize_batch, policy_metadata


def evaluate_batch(data: Mapping[str, Any], *, legacy_imputation: bool = False) -> dict[str, Any]:
    """Evaluate an explicit batch without guessing metrics or imputation policy."""
    required = {"batch_id", "period", "allow_imputed", "dimensions"}
    if not isinstance(data, Mapping) or set(data) != required:
        raise ValueError("batch must contain batch_id, period, allow_imputed and dimensions")
    dimensions = data["dimensions"]
    if not isinstance(dimensions, Mapping) or set(dimensions) != set(DIMENSIONS):
        raise ValueError("exactly the five proposal dimensions are required")
    if not isinstance(data["allow_imputed"], bool):
        raise ValueError("allow_imputed must be specified as a boolean")
    if any(isinstance(spec, Mapping) and "metrics" in spec for spec in dimensions.values()):
        return _evaluate_multimetric(data, legacy_imputation=legacy_imputation)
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
            historical_baseline_id=spec.get("historical_baseline_id"), legacy_imputation=legacy_imputation,
        )
    result = score_normalized_batches(batches, allow_imputed=data["allow_imputed"])
    result.update(policy_metadata(legacy_imputation))
    result["model"] = "proposal-standalone-v1"
    result["limitations"] = [
        "Inputs, metric choices and historical baseline are caller supplied and not independently verified.",
        "Imputed values participate in batch IQR calculations and may affect other projects.",
        "This is an exploratory result; model accuracy has not been established.",
    ]
    return result


def _evaluate_multimetric(data: Mapping[str, Any], *, legacy_imputation: bool) -> dict[str, Any]:
    """Normalize each submetric separately, then average without dropping any."""
    batches = {}
    projects = None
    for name in DIMENSIONS:
        spec = data["dimensions"][name]
        multi = isinstance(spec, Mapping) and set(spec) == {"metrics"}
        items = spec["metrics"] if multi else [spec]
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_DIMENSION_METRICS:
            raise ValueError(f"invalid dimension input: {name}")
        entries = []
        seen = set()
        for item in items:
            required = {"observations", "count_metric", "reverse"}
            optional = {"historical_values", "historical_baseline_id"}
            if multi:
                required |= {"metric", "unit"}
            if not isinstance(item, Mapping) or not required.issubset(item) or set(item) - required - optional:
                raise ValueError(f"invalid dimension input: {name}")
            if ("historical_values" in item) != ("historical_baseline_id" in item):
                raise ValueError("historical values and ID must be supplied together")
            if "historical_values" in item:
                history = _values(item["historical_values"], "historical_values")
                baseline = item["historical_baseline_id"]
                if len(history) < 2 or not isinstance(baseline, str) or not baseline.strip():
                    raise ValueError("invalid historical baseline")
            if multi:
                metric = item["metric"]
                if not isinstance(metric, str) or not metric or metric in seen or not isinstance(item["unit"], str) or not item["unit"]:
                    raise ValueError("invalid or duplicate metric")
                seen.add(metric)
            batch = normalize_batch(item["observations"], count_metric=item["count_metric"], reverse=item["reverse"],
                                    period=data["period"], batch_id=data["batch_id"],
                                    historical_values=item.get("historical_values"),
                                    historical_baseline_id=item.get("historical_baseline_id"),
                                    legacy_imputation=legacy_imputation)
            batch_projects = set(batch["observations"])
            if projects is None:
                projects = batch_projects
            elif projects != batch_projects:
                raise ValueError("all metric batches must contain the same projects")
            entries.append((item, batch))
        batches[name] = (multi, entries)
    metadata, results, affected = {}, {}, []
    for name, (multi, entries) in batches.items():
        params = [{k: v for k, v in batch.items() if k != "observations"} for _, batch in entries]
        if multi:
            metadata[name] = {"metrics": [dict(param, metric=item["metric"], unit=item["unit"]) for (item, _), param in zip(entries, params)]}
        else:
            metadata[name] = params[0]
        if any(batch["imputed_projects"] for _, batch in entries):
            affected.append(name)
    for project in sorted(projects):
        normalized = {}
        for name, (multi, entries) in batches.items():
            observations = [batch["observations"][project] for _, batch in entries]
            if not multi:
                normalized[name] = observations[0]
                continue
            qualities = [item["quality"] for item in observations]
            # Missing takes precedence when both missing and negative inputs occur;
            # each original quality is retained in metrics.
            quality = "missing_filled_zero" if "missing_filled_zero" in qualities else ("negative_filled_zero" if "negative_filled_zero" in qualities else "observed")
            scores = [item["score"] for item in observations]
            normalized[name] = {"score": None if any(score is None for score in scores) else math.fsum(scores) / len(scores),
                                "quality": quality, "unavailable_reason": "unavailable_metrics" if any(score is None for score in scores) else None}
        result = score_dimensions(normalized, allow_imputed=data["allow_imputed"])
        for name, (multi, entries) in batches.items():
            if multi:
                result["dimensions"][name]["metrics"] = [
                    {"metric": item["metric"], "unit": item["unit"], "reverse": item["reverse"], "normalization": batch["observations"][project]}
                    for item, batch in entries]
            else:
                result["dimensions"][name]["normalization"] = entries[0][1]["observations"][project]
        results[project] = result
    return {**policy_metadata(legacy_imputation),
            "batch_id": data["batch_id"], "period": data["period"], "batch_parameters": metadata,
            "projects": results, "batch_imputed_dimensions": affected, "model": "proposal-multimetric-v1",
            "limitations": ["Inputs, metric choices and historical baseline are caller supplied and not independently verified.",
                            "Imputed values participate in batch IQR calculations and may affect other projects.",
                            "This is an exploratory result; model accuracy has not been established.",
                            "Dimension quality prioritizes missing over negative; individual metric qualities are retained."]}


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
