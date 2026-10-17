"""Evaluate health model candidates with deterministic local scenarios."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .health import (
    HealthError,
    HealthModelConfig,
    _build_result,
    _component_scores,
    _format_timestamp,
    _level,
    _read_input,
    _rounded,
    _trend,
    _weighted_score,
    _write_json_atomic,
    load_model_config,
)


MODEL_NAMES = ("baseline-v1", "calibrated-v1")
METHOD_NAME = "scenario_constraints_and_sensitivity"


def evaluate_models(
    input_dir: Path,
    output_file: Path,
    config_file: Path | None = None,
) -> Path:
    """Compare the two local models and atomically write an evaluation report."""

    target = Path(output_file)
    if target.exists():
        raise HealthError(f"output file already exists: {target}")

    source_dir = Path(input_dir)
    summary, rows = _read_input(source_dir)
    configs = {
        name: load_model_config(name, config_file)
        for name in MODEL_NAMES
    }
    results = {
        name: _build_result(summary, rows, config)
        for name, config in configs.items()
    }
    scenario_checks = _scenario_checks(configs)
    sensitivity = _sensitivity_results(configs)
    report = {
        "schema_version": 1,
        "repo": summary["repo"],
        "source_run_id": summary["source_run_id"],
        "generated_at": _format_timestamp(datetime.now(timezone.utc)),
        "method": METHOD_NAME,
        "provisional": True,
        "checks_passed": (
            all(item["passed"] for item in scenario_checks)
            and all(item["passed"] for item in sensitivity)
        ),
        "models": [
            _model_summary(results[name], configs[name])
            for name in MODEL_NAMES
        ],
        "comparison": _compare_results(results),
        "scenario_checks": scenario_checks,
        "sensitivity": sensitivity,
    }
    _write_json_atomic(target, report)
    return target


def evaluate_candidate_model(
    input_dir: Path,
    output_file: Path,
    config_file: Path | None = None,
) -> Path:
    """Describe an explicit frozen run; never infer accuracy or modify inputs."""
    from fractions import Fraction
    import hashlib
    import json
    from project_health.application.curated_import import (
        _parse_object, _read_source_file, _validate_health_document,
    )

    source_dir = Path(input_dir).resolve()
    target = Path(output_file).resolve()
    if target.exists():
        raise HealthError(f"output file already exists: {target}")
    if target.is_relative_to(source_dir):
        raise HealthError("candidate evaluation output must be outside the input run")
    for name in ("summary.json", "metrics.jsonl"):
        _read_source_file(source_dir / name)
    summary, rows = _read_input(source_dir)
    config = load_model_config("candidate-v1", config_file)
    candidate = _build_result(summary, rows, config)
    historical = []
    for name, filename in (("baseline-v1", "health.json"),
                           ("calibrated-v1", "health-calibrated.json")):
        path = source_dir / filename
        if not path.exists():
            continue
        payload, _ = _read_source_file(path)
        document = _parse_object(payload, filename)
        _validate_health_document(document, summary, rows, name)
        historical.append({
            "name": name,
            "configuration_source": "embedded",
            "overall_score": document["overall_score"],
            "periods": [{"period": p["period"], "score": p["score"]}
                        for p in document["periods"]],
        })
    anchors = {**dict(config.activity_caps),
               "active_contributor_count": config.active_contributor_cap}
    count_diagnostics = {}
    for field, anchor in anchors.items():
        values = [row[field] for row in rows if row.get(field) is not None]
        count_diagnostics[field] = {
            "observed_count": len(values),
            "null_count": len(rows) - len(values),
            "old_saturation_count": sum(value >= anchor for value in values),
            "old_distinct_scores": len({min(value, anchor) / anchor for value in values}),
            "candidate_distinct_input_scores": len({round(100 * float(Fraction(3 * value, anchor + 3 * value)), 2)
                                                     for value in values}),
        }
    sensitivity = []
    for multiplier in (Fraction(4, 5), Fraction(1), Fraction(6, 5)):
        # Frozen candidate-v1 does not accept retuned anchors. Diagnose the
        # curve in isolation instead of manufacturing valid candidate results.
        observed = {}
        for field, anchor in anchors.items():
            values = [row[field] for row in rows if row.get(field) is not None]
            scores = [100 * float(Fraction(3 * value) / (anchor * multiplier + 3 * value))
                      for value in values]
            observed[field] = round(sum(scores) / len(scores), 2) if scores else None
        sensitivity.append({"anchor_multiplier": float(multiplier),
                            "purpose": "descriptive_sensitivity_only_not_parameter_selection",
                            "observed_input_score_means": observed,
                            "overall_score": None,
                            "reason": "hypothetical_curve_not_a_supported_persisted_model"})
    frozen = config.as_output()
    signature = hashlib.sha256(json.dumps(frozen, sort_keys=True, ensure_ascii=False,
                                         separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    report = {
        "schema_version": 2,
        "kind": "candidate-health-descriptive-evaluation",
        "repo": summary["repo"], "source_run_id": summary["source_run_id"],
        "generated_at": _format_timestamp(datetime.now(timezone.utc)),
        "method": "frozen_candidate_behavior_and_observed_count_diagnostics",
        "provisional": True,
        "status": "draft" if candidate["scored_period_count"] else "insufficient",
        "decision": "not_assessed", "calibration_status": "unvalidated",
        "parameter_signature": signature, "model": frozen,
        "period_count": len(rows),
        "scored_period_count": candidate["scored_period_count"],
        "count_diagnostics": count_diagnostics,
        "historical_models": historical,
        "candidate_periods": candidate["periods"],
        "sensitivity": sensitivity,
        "accuracy": None, "macro_f1": None, "confidence_interval": None,
        "reference_status": "unavailable_no_independent_reference",
        "limitations": [
            "Small explicitly selected frozen samples are descriptive, not an accuracy validation set.",
            "No independent human references were read or manufactured.",
            "Count diagnostics on unknown-source inputs do not establish scoring eligibility.",
            "Sensitivity variants are not fitted parameters or persisted model results.",
        ],
    }
    _write_json_atomic(target, report)
    return target


def _model_summary(
    result: Mapping[str, Any],
    config: HealthModelConfig,
) -> dict[str, Any]:
    return {
        "name": config.name,
        "overall_score": result["overall_score"],
        "overall_level": result["overall_level"],
        "period_count": result["period_count"],
        "scored_period_count": result["scored_period_count"],
        "periods": [
            {
                "period": period["period"],
                "score": period["score"],
                "score_change": period["score_change"],
                "level": period["level"],
            }
            for period in result["periods"]
        ],
    }


def _compare_results(results: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    baseline = results["baseline-v1"]
    calibrated = results["calibrated-v1"]
    baseline_periods = baseline["periods"]
    calibrated_periods = calibrated["periods"]
    if len(baseline_periods) != len(calibrated_periods):
        raise HealthError("model results have different period counts")

    period_comparison = []
    for baseline_period, calibrated_period in zip(
        baseline_periods,
        calibrated_periods,
    ):
        if baseline_period["period"] != calibrated_period["period"]:
            raise HealthError("model results have different periods")
        period_comparison.append(
            {
                "period": baseline_period["period"],
                "baseline_score": baseline_period["score"],
                "calibrated_score": calibrated_period["score"],
                "score_delta": _difference(
                    calibrated_period["score"],
                    baseline_period["score"],
                ),
                "baseline_score_change": baseline_period["score_change"],
                "calibrated_score_change": calibrated_period["score_change"],
            }
        )
    return {
        "overall_score_delta": _difference(
            calibrated["overall_score"],
            baseline["overall_score"],
        ),
        "overall_level_changed": (
            calibrated["overall_level"] != baseline["overall_level"]
        ),
        "periods": period_comparison,
    }


def _scenario_checks(
    configs: Mapping[str, HealthModelConfig],
) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    for model_name in MODEL_NAMES:
        config = configs[model_name]
        checks.extend(
            [
                _comparison_check(
                    model_name,
                    config,
                    "activity_increase_non_decreasing",
                    _scenario_row(commit_count=1),
                    _scenario_row(commit_count=10),
                ),
                _comparison_check(
                    model_name,
                    config,
                    "contributors_increase_non_decreasing",
                    _scenario_row(active_contributor_count=1),
                    _scenario_row(active_contributor_count=5),
                ),
                _comparison_check(
                    model_name,
                    config,
                    "merge_rate_increase_non_decreasing",
                    _scenario_row(pr_merge_rate=0.2),
                    _scenario_row(pr_merge_rate=1.0),
                ),
                _comparison_check(
                    model_name,
                    config,
                    "issue_response_improves",
                    _scenario_row(
                        issue_closed_median_days=25.0,
                        pr_merged_median_days=None,
                        pr_merged_duration_sample_count=0,
                    ),
                    _scenario_row(
                        issue_closed_median_days=1.0,
                        pr_merged_median_days=None,
                        pr_merged_duration_sample_count=0,
                    ),
                ),
                _comparison_check(
                    model_name,
                    config,
                    "pull_request_response_improves",
                    _scenario_row(
                        issue_closed_median_days=None,
                        issue_closed_duration_sample_count=0,
                        pr_merged_median_days=25.0,
                    ),
                    _scenario_row(
                        issue_closed_median_days=None,
                        issue_closed_duration_sample_count=0,
                        pr_merged_median_days=1.0,
                    ),
                ),
                _missing_response_check(model_name, config),
                _score_range_check(model_name, config),
                _level_boundary_check(model_name, config),
                _trend_threshold_check(model_name, config),
            ]
        )
    return checks


def _comparison_check(
    model_name: str,
    config: HealthModelConfig,
    name: str,
    lower_row: Mapping[str, Any],
    higher_row: Mapping[str, Any],
) -> dict[str, Any]:
    lower = _score_scenario(lower_row, config)
    higher = _score_scenario(higher_row, config)
    lower_score = lower["score"]
    higher_score = higher["score"]
    passed = (
        lower_score is not None
        and higher_score is not None
        and higher_score >= lower_score
    )
    return {
        "model": model_name,
        "name": name,
        "lower_score": lower_score,
        "higher_score": higher_score,
        "score_delta": _difference(higher_score, lower_score),
        "passed": passed,
    }


def _missing_response_check(
    model_name: str,
    config: HealthModelConfig,
) -> dict[str, Any]:
    scored = _score_scenario(
        _scenario_row(
            issue_closed_median_days=None,
            issue_closed_duration_sample_count=0,
            pr_merged_median_days=None,
            pr_merged_duration_sample_count=0,
        ),
        config,
    )
    passed = scored["components"]["responsiveness"] is None and (
        scored["score"] is not None and scored["score"] > 0
    )
    return {
        "model": model_name,
        "name": "missing_responsiveness_is_not_zero",
        "score": scored["score"],
        "responsiveness": scored["components"]["responsiveness"],
        "passed": passed,
    }


def _score_range_check(
    model_name: str,
    config: HealthModelConfig,
) -> dict[str, Any]:
    scores = [
        _score_scenario(row, config)["score"]
        for row in _scenario_rows()
    ]
    passed = all(
        score is not None and 0 <= score <= 100
        for score in scores
    )
    return {
        "model": model_name,
        "name": "scores_stay_in_range",
        "scores": scores,
        "passed": passed,
    }


def _level_boundary_check(
    model_name: str,
    config: HealthModelConfig,
) -> dict[str, Any]:
    cases = [
        ("healthy", config.level_thresholds["healthy"], "healthy"),
        ("stable", config.level_thresholds["stable"], "stable"),
        ("warning", config.level_thresholds["warning"], "warning"),
        ("risk", config.level_thresholds["warning"] - 0.01, "risk"),
    ]
    results = [
        {
            "case": name,
            "score": score,
            "expected": expected,
            "actual": _level(score, config),
        }
        for name, score, expected in cases
    ]
    return {
        "model": model_name,
        "name": "level_boundaries_match_config",
        "cases": results,
        "passed": all(item["actual"] == item["expected"] for item in results),
    }


def _trend_threshold_check(
    model_name: str,
    config: HealthModelConfig,
) -> dict[str, Any]:
    cases = [
        ("up", config.trend_threshold, "up"),
        ("down", -config.trend_threshold, "down"),
        ("stable", config.trend_threshold / 2, "stable"),
    ]
    results = [
        {
            "case": name,
            "change": change,
            "expected": expected,
            "actual": _trend(change, config),
        }
        for name, change, expected in cases
    ]
    return {
        "model": model_name,
        "name": "trend_threshold_matches_config",
        "cases": results,
        "passed": all(item["actual"] == item["expected"] for item in results),
    }


def _sensitivity_results(
    configs: Mapping[str, HealthModelConfig],
) -> list[dict[str, Any]]:
    factors = (
        ("commit_count", "activity", 1, 10, "up"),
        ("active_contributor_count", "collaboration", 1, 5, "up"),
        ("pr_merge_rate", "collaboration", 0.2, 1.0, "up"),
        ("issue_closed_median_days", "responsiveness", 25.0, 1.0, "up"),
        ("pr_merged_median_days", "responsiveness", 25.0, 1.0, "up"),
    )
    results: list[dict[str, Any]] = []
    for model_name in MODEL_NAMES:
        config = configs[model_name]
        for field_name, component, low_value, high_value, expected_direction in factors:
            lower_row = _scenario_row(**{field_name: low_value})
            higher_row = _scenario_row(**{field_name: high_value})
            lower = _score_scenario(lower_row, config)
            higher = _score_scenario(higher_row, config)
            delta = _difference(higher["score"], lower["score"])
            results.append(
                {
                    "model": model_name,
                    "factor": field_name,
                    "component": component,
                    "low_value": low_value,
                    "high_value": high_value,
                    "low_score": lower["score"],
                    "high_score": higher["score"],
                    "score_delta": delta,
                    "expected_direction": expected_direction,
                    "passed": delta is not None and delta > 0,
                }
            )
    return results


def _score_scenario(
    row: Mapping[str, Any],
    config: HealthModelConfig,
) -> dict[str, Any]:
    components = _component_scores(row, config)
    return {
        "components": components,
        "score": _weighted_score(components, config),
    }


def _scenario_rows() -> tuple[dict[str, Any], ...]:
    return (
        _scenario_row(),
        _scenario_row(commit_count=10, active_contributor_count=5),
        _scenario_row(pr_merge_rate=1.0),
        _scenario_row(issue_closed_median_days=1.0),
        _scenario_row(pr_merged_median_days=1.0),
        _scenario_row(
            issue_closed_median_days=None,
            issue_closed_duration_sample_count=0,
            pr_merged_median_days=None,
            pr_merged_duration_sample_count=0,
        ),
    )


def _scenario_row(**overrides: Any) -> dict[str, Any]:
    row = {
        "schema_version": 1,
        "repo": "scenario/project",
        "source_run_id": "scenario-run",
        "period": "2026-01",
        "period_start": "2026-01-01T00:00:00Z",
        "period_end": "2026-02-01T00:00:00Z",
        "commit_count": 1,
        "issue_opened_count": 1,
        "issue_closed_count": 1,
        "pr_opened_count": 1,
        "pr_closed_count": 1,
        "pr_merged_count": 1,
        "pr_merge_rate": 0.2,
        "active_contributor_count": 1,
        "release_count": 0,
        "issue_closed_duration_sample_count": 1,
        "issue_closed_median_days": 25.0,
        "pr_merged_duration_sample_count": 1,
        "pr_merged_median_days": 25.0,
    }
    row.update(overrides)
    return row


def _difference(current: Any, previous: Any) -> float | None:
    if current is None or previous is None:
        return None
    return _rounded(float(current) - float(previous))
