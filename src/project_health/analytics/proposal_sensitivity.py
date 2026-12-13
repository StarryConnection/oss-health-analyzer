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
from .proposal_normalization import IMPUTATION_POLICY, iqr_fences, normalize_observation, reference_bounds


def analyze_batch(batch: Mapping[str, Any]) -> dict[str, Any]:
    """Compare twelve weights over precisely the same eligible projects."""
    if not isinstance(batch, Mapping) or batch.get("model") not in ("proposal-standalone-v1", "proposal-multimetric-v1"):
        raise ValueError("expected a proposal evaluation batch")
    legacy_imputation = "imputation_policy" not in batch
    if not legacy_imputation and batch["imputation_policy"] != IMPUTATION_POLICY:
        raise ValueError("unknown imputation policy")
    multi_model = batch["model"] == "proposal-multimetric-v1"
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
    if not isinstance(projects, Mapping) or not projects or any(not isinstance(k, str) or not k for k in projects):
        raise ValueError("invalid project mapping")
    policies = {record.get("allow_imputed") for record in projects.values()
                if isinstance(record, Mapping) and isinstance(record.get("allow_imputed"), bool)}
    if len(policies) != 1:
        raise ValueError("batch imputation policies differ")
    metric_params = {}
    for name in DIMENSIONS:
        item = parameters[name]
        multi = multi_model and isinstance(item, Mapping) and set(item) == {"metrics"}
        entries = item["metrics"] if multi else [item]
        if not isinstance(entries, list) or not 1 <= len(entries) <= 13:
            raise ValueError("invalid dimension batch metadata")
        seen = set()
        for metadata in entries:
            if not isinstance(metadata, Mapping) or metadata.get("batch_id") != batch_id or metadata.get("period") != period:
                raise ValueError("dimension batch identity mismatch")
            if not isinstance(metadata.get("reverse"), bool):
                raise ValueError("invalid metric direction")
            if multi:
                metric, unit = metadata.get("metric"), metadata.get("unit")
                if not isinstance(metric, str) or not metric or metric in seen or not isinstance(unit, str) or not unit:
                    raise ValueError("invalid metric identity")
                seen.add(metric)
            declared = metadata.get("imputed_projects")
            if (not isinstance(declared, list) or any(not isinstance(x, str) for x in declared)
                    or len(declared) != len(set(declared)) or not set(declared) <= set(projects)):
                raise ValueError("invalid imputation metadata")
        metric_params[name] = (multi, entries)
        selections = batch.get("metric_selections")
        if selections is not None:
            if not isinstance(selections, Mapping) or set(selections) != set(DIMENSIONS):
                raise ValueError("invalid metric selections")
            selected = selections[name]
            if multi:
                expected = {"metrics": [{"metric": entry["metric"], "unit": entry["unit"],
                                         "reverse": entry["reverse"]} for entry in entries]}
                if selected != expected:
                    raise ValueError("metric selections mismatch")
            elif (not isinstance(selected, Mapping) or set(selected) != {"metric", "unit", "reverse"}
                  or not isinstance(selected["metric"], str) or not isinstance(selected["unit"], str)
                  or selected["reverse"] is not entries[0].get("reverse")):
                raise ValueError("metric selections mismatch")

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
        qualities, values, metric_summary = {}, {}, {}
        for name in DIMENSIONS:
            dimension = dimensions[name]
            multi, entries = metric_params[name]
            if multi:
                items = dimension.get("metrics")
                if not isinstance(items, list) or len(items) != len(entries):
                    raise ValueError("invalid metric observations")
            else:
                items = [{"normalization": dimension.get("normalization")}]
            observations = []
            for metadata, item in zip(entries, items):
                if not isinstance(item, Mapping):
                    raise ValueError("invalid metric observations")
                if multi and (set(item) != {"metric", "unit", "reverse", "normalization"}
                              or item["metric"] != metadata["metric"] or item["unit"] != metadata["unit"]
                              or item["reverse"] is not metadata.get("reverse")):
                    raise ValueError("metric identity mismatch")
                normalization, reference = item.get("normalization"), metadata.get("reference")
                if not isinstance(normalization, Mapping) or not isinstance(reference, Mapping):
                    raise ValueError("invalid normalization metadata")
                try:
                    recalculated = normalize_observation(
                        normalization["original"], iqr_lower=metadata["iqr_lower"],
                        iqr_upper=metadata["iqr_upper"], reference_min=reference["minimum"],
                        reference_max=reference["maximum"], count_metric=metadata["count_metric"],
                        reverse=metadata["reverse"], legacy_imputation=legacy_imputation,
                    )
                except (KeyError, ValueError, TypeError, OverflowError) as exc:
                    raise ValueError("invalid normalization metadata") from exc
                if (dict(normalization) != recalculated or any(isinstance(normalization.get(key), bool)
                        for key in ("original", "filled", "clipped", "transformed", "score"))):
                    raise ValueError("normalization does not match batch parameters")
                if (project in metadata["imputed_projects"]) != (normalization["quality"] != "observed"):
                    raise ValueError("invalid imputation metadata")
                observations.append(normalization)
            qualities_list = [item["quality"] for item in observations]
            quality = ("missing_filled_zero" if "missing_filled_zero" in qualities_list else
                       "negative_filled_zero" if "negative_filled_zero" in qualities_list else "observed")
            scores = [item["score"] for item in observations]
            value = None if any(score is None for score in scores) else math.fsum(scores) / len(scores)
            reason = ("unavailable_metrics" if multi else observations[0]["unavailable_reason"]) if value is None else None
            if (isinstance(dimension.get("score"), bool) or dimension.get("quality") != quality or dimension.get("score") != value
                    or dimension.get("unavailable_reason") != reason or dimension.get("weight") != weights[name]):
                raise ValueError("inconsistent proposal evaluation")
            qualities[name], values[name] = quality, value
            if multi_model:
                metric_summary[name] = [{"metric": item.get("metric"), "unit": item.get("unit"),
                                         "reverse": metadata["reverse"], "original": observation["original"],
                                         "quality": observation["quality"], "score": observation["score"],
                                         "unavailable_reason": observation["unavailable_reason"]}
                                        for item, metadata, observation in zip(items, entries, observations)]
        original = score_dimensions({name: {"score": values[name], "quality": qualities[name],
                                             "unavailable_reason": dimensions[name].get("unavailable_reason")}
                                     for name in DIMENSIONS}, allow_imputed=record["allow_imputed"])
        actual_score, expected_score = record.get("score"), original["score"]
        score_matches = (actual_score is None if expected_score is None else
                         isinstance(actual_score, (int, float)) and not isinstance(actual_score, bool)
                         and math.isfinite(actual_score)
                         and math.isclose(expected_score, actual_score, rel_tol=1e-12, abs_tol=1e-10))
        if not score_matches or any(record.get(field) != original[field] for field in
                                    ("level", "imputed_dimensions", "unavailable_dimensions", "unavailable_reason")):
            raise ValueError("inconsistent proposal evaluation")
        valid = expected_score is not None
        details[project] = {"status": "scored" if valid else "unknown", "dimension_quality": qualities,
                            "imputed_dimensions": [name for name in DIMENSIONS if qualities[name] in ("missing_filled_zero", "negative_filled_zero")],
                            "scenarios": {}}
        if multi_model:
            details[project]["metric_inputs"] = metric_summary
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
        multi, entries = metric_params[name]
        for index, metadata in enumerate(entries):
            normalizations = [(projects[project]["dimensions"][name]["metrics"][index]["normalization"] if multi
                               else projects[project]["dimensions"][name]["normalization"]) for project in projects]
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

    affected = [name for name in DIMENSIONS if any(entry["imputed_projects"] for entry in metric_params[name][1])]
    if batch.get("batch_imputed_dimensions") != affected:
        raise ValueError("invalid batch imputation metadata")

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
