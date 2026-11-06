"""Sensitivity of one explicit proposal_cli evaluation; no data collection."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .proposal_ahp import DIMENSIONS, evaluate_proposal_matrix
from .proposal_cli import _unique_object
from .proposal_health import classify_score, score_dimensions
from .proposal_normalization import iqr_fences, normalize_observation, reference_bounds


def analyze_batch(batch: Mapping[str, Any]) -> dict[str, Any]:
    """Compare twelve weights over precisely the same eligible projects."""
    if not isinstance(batch, Mapping) or batch.get("model") != "proposal-standalone-v1":
        raise ValueError("expected a proposal-standalone-v1 batch")
    try:
        canonical = json.dumps(batch, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise ValueError("invalid batch serialization") from exc
    batch_id, period = batch.get("batch_id"), batch.get("period")
    if (not isinstance(batch_id, str) or not batch_id.strip() or not isinstance(period, str)
            or not re.fullmatch(r"(?!0000)[0-9]{4}-(0[1-9]|1[0-2])", period)):
        raise ValueError("invalid batch identity")
    parameters, projects = batch.get("batch_parameters"), batch.get("projects")
    if not isinstance(parameters, Mapping) or set(parameters) != set(DIMENSIONS):
        raise ValueError("invalid dimension batch metadata")
    for name in DIMENSIONS:
        item = parameters[name]
        if not isinstance(item, Mapping) or item.get("batch_id") != batch_id or item.get("period") != period:
            raise ValueError("dimension batch identity mismatch")
    if not isinstance(projects, Mapping) or not projects or any(not isinstance(k, str) or not k for k in projects):
        raise ValueError("invalid project mapping")
    policies = {record.get("allow_imputed") for record in projects.values()
                if isinstance(record, Mapping) and isinstance(record.get("allow_imputed"), bool)}
    if len(policies) != 1:
        raise ValueError("batch imputation policies differ")
    for name in DIMENSIONS:
        declared = parameters[name].get("imputed_projects")
        if (not isinstance(declared, list) or any(not isinstance(x, str) for x in declared)
                or len(declared) != len(set(declared)) or not set(declared) <= set(projects)):
            raise ValueError("invalid imputation metadata")

    weights = evaluate_proposal_matrix()["computed_weights"]
    scenarios = {"ahp": dict(weights), "equal": {name: 0.2 for name in DIMENSIONS}}
    for name in DIMENSIONS:
        for suffix, delta in (("minus", -0.05), ("plus", 0.05)):
            adjusted = weights[name] + delta
            if not 0 <= adjusted <= 1:
                raise ValueError("weight perturbation outside valid range")
            scenarios[f"{name}_{suffix}"] = {
                other: adjusted if other == name else weights[other] * (1 - adjusted) / (1 - weights[name])
                for other in DIMENSIONS
            }

    details = {}
    for project, record in projects.items():
        if not isinstance(record, Mapping) or not isinstance(record.get("allow_imputed"), bool):
            raise ValueError("invalid project result")
        dimensions = record.get("dimensions")
        if not isinstance(dimensions, Mapping) or set(dimensions) != set(DIMENSIONS):
            raise ValueError("invalid project dimensions")
        if any(not isinstance(dimensions[name], Mapping) for name in DIMENSIONS):
            raise ValueError("invalid project dimension")
        qualities = {name: dimensions[name].get("quality") if isinstance(dimensions[name], Mapping) else None for name in DIMENSIONS}
        qualities = {name: value if value in ("observed", "missing_filled_zero", "negative_filled_zero") else None
                     for name, value in qualities.items()}
        values = {name: dimensions[name].get("score") if isinstance(dimensions[name], Mapping) else None for name in DIMENSIONS}
        original = score_dimensions({name: {"score": values[name], "quality": qualities[name],
                                             "unavailable_reason": dimensions[name].get("unavailable_reason")}
                                     for name in DIMENSIONS}, allow_imputed=record["allow_imputed"])
        actual_score = record.get("score")
        expected_score = original["score"]
        if expected_score is None:
            score_matches = actual_score is None
        else:
            score_matches = (isinstance(actual_score, (int, float)) and not isinstance(actual_score, bool)
                             and math.isfinite(actual_score)
                             and math.isclose(expected_score, actual_score, rel_tol=1e-12, abs_tol=1e-10))
        consistent = score_matches and all(record.get(field) == original[field] for field in
                                           ("level", "imputed_dimensions", "unavailable_dimensions", "unavailable_reason"))
        consistent = consistent and all(
            (project in parameters[name]["imputed_projects"]) == (qualities[name] != "observed")
            and isinstance(dimensions[name].get("normalization"), Mapping)
            and dimensions[name]["normalization"].get("quality") == qualities[name]
            and dimensions[name]["normalization"].get("score") == values[name]
            and dimensions[name].get("weight") == weights[name]
            and dimensions[name]["normalization"].get("unavailable_reason") == dimensions[name].get("unavailable_reason")
            for name in DIMENSIONS
        )
        for name in DIMENSIONS:
            metadata = parameters[name]
            normalization = dimensions[name].get("normalization")
            reference = metadata.get("reference")
            if not isinstance(normalization, Mapping) or not isinstance(reference, Mapping):
                raise ValueError("invalid normalization metadata")
            try:
                recalculated = normalize_observation(
                    normalization["original"], iqr_lower=metadata["iqr_lower"],
                    iqr_upper=metadata["iqr_upper"], reference_min=reference["minimum"],
                    reference_max=reference["maximum"], count_metric=metadata["count_metric"],
                    reverse=metadata["reverse"],
                )
            except (KeyError, ValueError, TypeError, OverflowError) as exc:
                raise ValueError("invalid normalization metadata") from exc
            if dict(normalization) != recalculated:
                raise ValueError("normalization does not match batch parameters")
        if not consistent:
            raise ValueError("inconsistent proposal evaluation")
        valid = expected_score is not None
        details[project] = {"status": "scored" if valid else "unknown", "dimension_quality": qualities,
                            "imputed_dimensions": [name for name in DIMENSIONS if qualities[name] in ("missing_filled_zero", "negative_filled_zero")],
                            "scenarios": {}}
        if valid:
            for scenario, scenario_weights in scenarios.items():
                score = min(100.0, max(0.0, math.fsum(values[name] * scenario_weights[name] for name in DIMENSIONS)))
                level = classify_score(score)
                details[project]["scenarios"][scenario] = {"score": score, "level": level}
        else:
            details[project]["scenarios"] = {name: {"score": None, "level": None} for name in scenarios}

    # Check the recorded batch boundaries against all supplied observations.
    # Historical reference samples are not embedded in the scoring output,
    # so their percentile values and provenance cannot be independently rebuilt.
    for name in DIMENSIONS:
        metadata = parameters[name]
        normalizations = [projects[project]["dimensions"][name]["normalization"] for project in projects]
        lower, upper = iqr_fences([item["filled"] for item in normalizations])
        if (metadata["iqr_lower"], metadata["iqr_upper"]) != (lower, upper):
            raise ValueError("IQR boundaries do not match the batch")
        reference = metadata["reference"]
        if len(projects) >= 5:
            if reference != reference_bounds([item["transformed"] for item in normalizations]):
                raise ValueError("reference boundaries do not match the batch")
        elif (reference.get("source") != "historical"
              or not isinstance(reference.get("baseline_id"), str) or not reference["baseline_id"].strip()
              or type(reference.get("sample_count")) is not int or reference["sample_count"] < 2
              or not isinstance(reference.get("sample_sha256"), str)
              or not re.fullmatch(r"[0-9a-f]{64}", reference["sample_sha256"])):
            raise ValueError("invalid historical baseline metadata")

    for scenario in scenarios:
        ordered = sorted((entry["scenarios"][scenario]["score"] for entry in details.values()
                          if entry["status"] == "scored"), reverse=True)
        ranks = {}
        for index, value in enumerate(ordered, 1):
            ranks.setdefault(value, index)
        for entry in details.values():
            item = entry["scenarios"][scenario]
            item["rank"] = ranks[item["score"]] if item["score"] is not None else None
    for entry in details.values():
        baseline = entry["scenarios"]["ahp"]
        for item in entry["scenarios"].values():
            item["score_change"] = item["score"] - baseline["score"] if item["score"] is not None else None
            item["rank_change"] = item["rank"] - baseline["rank"] if item["rank"] is not None else None
            item["level_changed"] = item["level"] != baseline["level"] if item["level"] is not None else None
    return {"model": "proposal-weight-sensitivity-v1", "batch_id": batch_id, "period": period,
            "input_sha256": hashlib.sha256(canonical).hexdigest(),
            "allow_imputed": next(iter(policies)),
            "scenario_weights": scenarios, "projects": details,
            "ranking": "descending unrounded scores; exact ties share competition rank (1, 1, 3); unknown excluded",
            "limitations": ["Only these twelve weight choices and this supplied batch are compared.",
                            "Metric selection, missing-value policy and research validity are not established.",
                            "Historical reference samples are not embedded and their bounds cannot be independently verified here.",
                            "Imputed values may affect batch normalization of other projects."]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare weights on a single proposal evaluation JSON.")
    parser.add_argument("--input-file", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        with args.input_file.open("rb") as handle:
            raw = handle.read(8 * 1024 * 1024 + 1)
        if len(raw) > 8 * 1024 * 1024:
            raise ValueError("input too large")
        batch = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_object,
                           parse_constant=lambda value: (_ for _ in ()).throw(ValueError("invalid JSON number")))
        result = analyze_batch(batch)
        print(json.dumps(result, ensure_ascii=True, allow_nan=False, indent=2))
    except (OSError, UnicodeError, ValueError, TypeError, OverflowError, RecursionError):
        print("Sensitivity analysis failed: invalid or unreadable input.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
