"""Read one validated curated run on a caller-declared frozen trend basis."""
from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .proposal_ahp import DIMENSIONS
from .proposal_curated import COMMIT_METRICS, _METRICS, _metric_value, _commit_time_basis
from .commit_activity import COMMIT_ACTIVITY_METRICS, commit_activity_source, validate_commit_activity
from .issue_maintenance import ISSUE_MAINTENANCE_METRICS, issue_maintenance_source, validate_issue_maintenance
from .release_timing import RELEASE_TIMING_METRICS, validate_release_timing
from .coverage import build_coverage
from project_health.application.curated_import import _read_source_file, _validate_metrics_run
from project_health.ingestion.platform_collector import _ReuseSourceChanged, _safe_existing_path
from .proposal_fixed_trend import _month, evaluate_fixed_trend
from .proposal_cli import _unique_object


def evaluate_curated_trend(run: Path, data: Mapping[str, Any]) -> dict[str, Any]:
    required = {"start_period", "end_period", "baseline_id", "baseline_end", "baseline_source",
                "dimensions", "allow_imputed", "stable_threshold", "fast_decline_threshold"}
    if not isinstance(data, Mapping) or set(data) != required or not isinstance(run, Path):
        raise ValueError("invalid curated trend input")
    start, end = _month(data["start_period"]), _month(data["end_period"])
    if start > end or end - start >= 24 or _month(data["baseline_end"]) >= start:
        raise ValueError("invalid trend period or baseline")
    dimensions = data["dimensions"]
    if not isinstance(dimensions, Mapping) or set(dimensions) != set(DIMENSIONS):
        raise ValueError("invalid dimensions")
    fixed, selections = {}, {}
    for name in DIMENSIONS:
        items = dimensions[name]
        required_metric = {"metric", "reverse", "iqr_lower", "iqr_upper", "reference_min", "reference_max"}
        if not isinstance(items, list) or not 1 <= len(items) <= len(_METRICS):
            raise ValueError("invalid metric selection")
        fixed[name], choices, seen = [], [], set()
        for item in items:
            if not isinstance(item, Mapping) or set(item) != required_metric:
                raise ValueError("invalid metric selection")
            metric = item["metric"]
            if not isinstance(metric, str) or metric not in _METRICS or metric in seen or not isinstance(item["reverse"], bool):
                raise ValueError("invalid metric selection")
            seen.add(metric)
            fixed[name].append({**item, "count_metric": _METRICS[metric] == "count"})
            choices.append({"metric": metric, "reverse": item["reverse"]})
        selections[name] = {"metrics": choices}
    directory = _safe_existing_path(run, directory=True)
    summary_bytes, summary_fingerprint = _read_source_file(directory / "summary.json")
    metrics_bytes, metrics_fingerprint = _read_source_file(directory / "metrics.jsonl")
    summary, rows = _validate_metrics_run(summary_bytes, metrics_bytes, expected_repo=None,
                                          expected_run_id=directory.name,
                                          expected_repository_dir=directory.parent.name)
    chosen_metrics = {item["metric"] for items in fixed.values() for item in items}
    uses_days = "active_development_days" in chosen_metrics
    uses_release_timing = bool(chosen_metrics & RELEASE_TIMING_METRICS)
    uses_issue_maintenance = bool(chosen_metrics & ISSUE_MAINTENANCE_METRICS)
    uses_commit_activity = bool(chosen_metrics & COMMIT_ACTIVITY_METRICS)
    release_timing = validate_release_timing(summary, rows) if uses_release_timing else None
    issue_maintenance = validate_issue_maintenance(summary, rows) if uses_issue_maintenance else None
    commit_activity = validate_commit_activity(summary, rows) if uses_commit_activity else None
    uses_commits = bool(chosen_metrics & COMMIT_METRICS)
    basis = _commit_time_basis(summary) if uses_commits else None
    coverage_data = build_coverage(summary, rows, start_period=data["start_period"], end_period=data["end_period"])
    if uses_days:
        from .active_days_source import read_active_days
        active_days, days_token = read_active_days(directory, summary_bytes, metrics_bytes, summary, rows)
    else:
        active_days, days_token = None, None
    coverage = coverage_data["periods"]
    by_period = {row["period"]: row for row in rows}
    coverage_by_period = {item["period"]: item for item in coverage}
    months = []
    for number in range(start, end + 1):
        year, month = divmod(number - 1, 12)
        period = f"{year:04d}-{month + 1:02d}"
        selected, status = by_period.get(period), coverage_by_period.get(period)
        if selected is None or status is None or status["status"] != "full" or not status["has_metrics"]:
            raise ValueError("selected month lacks full validated coverage")
        values = {
            name: {item["metric"]: _metric_value(selected, item["metric"], active_days, release_timing, issue_maintenance, commit_activity)
                   for item in fixed[name]}
            for name in DIMENSIONS
        }
        months.append({"period": period, "values": values})
    _safe_existing_path(directory, directory=True)
    current_summary, current_summary_fingerprint = _read_source_file(directory / "summary.json")
    current_metrics, current_metrics_fingerprint = _read_source_file(directory / "metrics.jsonl")
    if (summary_fingerprint != current_summary_fingerprint or metrics_fingerprint != current_metrics_fingerprint
            or hashlib.sha256(summary_bytes).digest() != hashlib.sha256(current_summary).digest()
            or hashlib.sha256(metrics_bytes).digest() != hashlib.sha256(current_metrics).digest()):
        raise ValueError("curated source changed during trend preparation")
    if uses_days:
        from .active_days_source import recheck_active_days
        recheck_active_days(directory, days_token)
    source = {"repo": summary["repo"], "source_run_id": summary["source_run_id"],
              "repository_identity": summary.get("repository_identity"),
              "summary_sha256": hashlib.sha256(summary_bytes).hexdigest(),
              "metrics_sha256": hashlib.sha256(metrics_bytes).hexdigest(),
              "resource_coverage": coverage_data["resources"], "limitations": coverage_data["limitations"]}
    payload = {key: data[key] for key in ("baseline_id", "baseline_end", "baseline_source", "allow_imputed", "stable_threshold", "fast_decline_threshold")}
    payload.update(dimensions=fixed, months=months)
    result = evaluate_fixed_trend(payload)
    result["limitations"][0] = "Historical baseline, its cutoff, and source are caller declarations and are not authenticated."
    result["source"] = {key: source[key] for key in ("repo", "source_run_id", "repository_identity", "summary_sha256", "metrics_sha256", "resource_coverage", "limitations")}
    if uses_commits:
        result["source"]["commit_time_basis"] = basis
        result["limitations"].append("The historical baseline commit time basis is unknown and not independently verified.")
    if uses_days:
        result["source"]["activity_days_sha256"] = days_token[1] if days_token else None
        result["source"]["activity_days_provenance"] = "producer_recorded_unverified" if days_token else "unavailable"
        result["limitations"].append("Active development days are producer-recorded UTC commit dates; their digest does not authenticate origin or independently verify the count.")
    if uses_release_timing:
        result["source"]["release_timing"] = None if release_timing is None else {
            **{key: summary["release_timing"][key] for key in ("basis", "observed_at", "history_sha256")},
            "periods": [release_timing[month["period"]] for month in months],
        }
        result["limitations"].append("Release timing describes the releases visible when collected and does not recover releases that were hidden or deleted.")
    if uses_issue_maintenance:
        result["source"]["issue_maintenance"] = issue_maintenance_source(
            summary, issue_maintenance, (month["period"] for month in months),
        )
        result["limitations"].append("Issue maintenance metrics use reconciled GitHub lifecycle events visible when collected.")
    if uses_commit_activity:
        result["source"]["commit_activity"] = commit_activity_source(
            summary, commit_activity, (month["period"] for month in months),
        )
        result["limitations"].append("Commit intervals begin with the first commit observed within the run. Author retention compares the adjacent months' identifiable non-bot commit authors.")
    result["source"]["run_id"] = run.name
    result["source"]["period_coverage"] = coverage
    result["metric_units"] = {name: {item["metric"]: _METRICS[item["metric"]] for item in fixed[name]} for name in DIMENSIONS}
    if "commit_frequency_per_day" in chosen_metrics:
        result["limitations"].append("commit_frequency_per_day is derived from the same monthly commit_count divided by UTC calendar days, not an independent observation.")
    result["limitations"].extend(["Curated source rechecks cannot provide an atomic snapshot or detect change-and-restore races.",
                                  "Full recorded coverage does not prove complete collection or metric validity.",
                                  "Baseline cutoff and source are declarations; the absence of future leakage is not verified."])
    return result


def export_curated_trend(run: Path, config: Path) -> int:
    """Write a complete trend JSON to stdout without changing the source run."""
    try:
        if not run.is_absolute():
            raise ValueError("an absolute run path is required")
        with config.open("rb") as handle:
            raw = handle.read(128 * 1024 + 1)
        if len(raw) > 128 * 1024:
            raise ValueError("config too large")
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_object,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid JSON number")))
        result = evaluate_curated_trend(run, data)
        print(json.dumps(result, ensure_ascii=True, allow_nan=False, indent=2))
    except (OSError, UnicodeError, ValueError, TypeError, OverflowError, RecursionError, KeyError, _ReuseSourceChanged):
        print("Curated trend export failed: invalid or unreadable input, source, or coverage.", file=sys.stderr)
        return 1
    return 0
