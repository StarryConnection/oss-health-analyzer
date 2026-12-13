"""Read selected curated observations and apply frozen trend parameters."""
from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .proposal_ahp import DIMENSIONS
from .proposal_curated import COMMIT_METRICS, ProposalCuratedError, _METRICS, _metric_value, _commit_time_basis
from .commit_activity import COMMIT_ACTIVITY_METRICS, commit_activity_source, validate_commit_activity
from .issue_maintenance import ISSUE_MAINTENANCE_METRICS, issue_maintenance_source, validate_issue_maintenance
from .pr_merge_history import PR_MERGE_METRICS, pr_merge_source, validate_pr_merge_summary
from .release_timing import RELEASE_TIMING_METRICS, validate_release_timing
from .coverage import build_coverage
from project_health.application.curated_import import _read_source_file, _validate_metrics_run
from project_health.ingestion.platform_collector import _ReuseSourceChanged, _safe_existing_path
from .proposal_fixed_trend import _month, evaluate_fixed_trend
from .proposal_cli import _unique_object

MANUAL_BASELINE_LIMITATION = "Historical baseline, its cutoff, and source are caller declarations and are not authenticated."
MANUAL_TIME_BASIS_LIMITATION = "The historical baseline commit time basis is unknown and not independently verified."
MANUAL_CUTOFF_LIMITATION = "Baseline cutoff and source are declarations; the absence of future leakage is not verified."


@dataclass(frozen=True)
class CuratedObservations:
    observations: dict[str, dict[str, int | float | None]]
    source: dict
    generated_at: str
    _recheck: Callable[[], None]
    requested_window: dict | None = None
    stable_ids: frozenset[str] = frozenset()
    contributor_commit_time_basis: str | None = None

    def recheck(self) -> None:
        self._recheck()


def read_curated_observations(
    run: Path, periods: Sequence[str], chosen_metrics: set[str], *, _monthly: bool = False,
) -> CuratedObservations:
    """Read selected raw values and evidence, retaining a lightweight recheck."""
    if not isinstance(run, Path) or not periods or not chosen_metrics or not chosen_metrics <= _METRICS.keys():
        raise ValueError("invalid curated observation input")
    for period in periods:
        _month(period)
    if len(set(periods)) != len(periods):
        raise ValueError("duplicate observation period")
    directory = _safe_existing_path(run, directory=True)
    summary_bytes, summary_fingerprint = _read_source_file(directory / "summary.json")
    metrics_bytes, metrics_fingerprint = _read_source_file(directory / "metrics.jsonl")
    summary, rows = _validate_metrics_run(summary_bytes, metrics_bytes, expected_repo=None,
                                          expected_run_id=directory.name,
                                          expected_repository_dir=directory.parent.name)
    uses_days = "active_development_days" in chosen_metrics
    uses_release_timing = bool(chosen_metrics & RELEASE_TIMING_METRICS)
    uses_issue_maintenance = bool(chosen_metrics & ISSUE_MAINTENANCE_METRICS)
    uses_commit_activity = bool(chosen_metrics & COMMIT_ACTIVITY_METRICS)
    uses_pr_merge = bool(chosen_metrics & PR_MERGE_METRICS)
    release_timing = validate_release_timing(summary, rows) if uses_release_timing else None
    issue_maintenance = validate_issue_maintenance(summary, rows) if uses_issue_maintenance else None
    commit_activity = validate_commit_activity(summary, rows) if uses_commit_activity else None
    pr_merge = validate_pr_merge_summary(summary, rows) if uses_pr_merge else None
    uses_commits = bool(chosen_metrics & COMMIT_METRICS)
    basis = _commit_time_basis(summary) if uses_commits else None
    coverage_data = build_coverage(summary, rows, start_period=min(periods), end_period=max(periods))
    if uses_days:
        from .active_days_source import read_active_days
        active_days, days_token = read_active_days(directory, summary_bytes, metrics_bytes, summary, rows)
    else:
        active_days, days_token = None, None
    by_period = {row["period"]: row for row in rows}
    coverage_by_period = {item["period"]: item for item in coverage_data["periods"]}
    observations = {}
    for period in periods:
        selected, status = by_period.get(period), coverage_by_period.get(period)
        if selected is None or status is None or status["status"] != "full" or not status["has_metrics"]:
            raise ValueError("selected month lacks full validated coverage")
        observations[period] = {
            metric: _metric_value(selected, metric, active_days, release_timing, issue_maintenance, commit_activity, pr_merge)
            for metric in chosen_metrics
        }
    summary_hash = hashlib.sha256(summary_bytes).hexdigest()
    metrics_hash = hashlib.sha256(metrics_bytes).hexdigest()

    def recheck() -> None:
        _safe_existing_path(directory, directory=True)
        current_summary, current_summary_fingerprint = _read_source_file(directory / "summary.json")
        current_metrics, current_metrics_fingerprint = _read_source_file(directory / "metrics.jsonl")
        if (summary_fingerprint != current_summary_fingerprint or metrics_fingerprint != current_metrics_fingerprint
                or summary_hash != hashlib.sha256(current_summary).hexdigest()
                or metrics_hash != hashlib.sha256(current_metrics).hexdigest()):
            raise ValueError("curated source changed during trend preparation")
        if uses_days:
            from .active_days_source import recheck_active_days
            recheck_active_days(directory, days_token)

    source = {"repo": summary["repo"], "source_run_id": summary["source_run_id"],
              "repository_identity": summary.get("repository_identity"),
              "summary_sha256": summary_hash, "metrics_sha256": metrics_hash,
              "resource_coverage": coverage_data["resources"], "limitations": coverage_data["limitations"]}
    if uses_commits:
        source["commit_time_basis"] = basis
    if uses_days:
        source["activity_days_sha256"] = days_token[1] if days_token else None
        source["activity_days_provenance"] = "producer_recorded_unverified" if days_token else "unavailable"
    if uses_release_timing:
        source["release_timing"] = None if release_timing is None else {
            **{key: summary["release_timing"][key] for key in ("basis", "observed_at", "history_sha256")},
            "periods": [release_timing[period] for period in periods],
        }
    if uses_issue_maintenance:
        source["issue_maintenance"] = issue_maintenance_source(summary, issue_maintenance, iter(periods))
    if uses_commit_activity:
        source["commit_activity"] = commit_activity_source(summary, commit_activity, iter(periods))
    if uses_pr_merge:
        source["pr_merge_history"] = pr_merge_source(summary, pr_merge, iter(periods))
    source["run_id"] = run.name
    source["period_coverage"] = [coverage_by_period[period] for period in periods]
    window, ids = None, set()
    if _monthly:
        window = dict(summary["source"]["requested_window"])
        identity = summary.get("repository_identity")
        if identity:
            ids.add(str(identity["remote_id"]))
        for evidence in summary["source"].get("resource_provenance", {}).get("resources", {}).values():
            if evidence.get("source") == "page_resumed":
                ids.add(evidence["request"]["repository_id"])
            elif evidence.get("source") == "reused":
                ids.add(str(evidence["source_repository_identity"]["remote_id"]))
        if "pr_merge_history" in summary:
            validate_pr_merge_summary(summary, rows)
            ids.add(summary["pr_merge_history"]["repository_id"])
        if len(ids) > 1:
            raise ValueError("conflicting repository IDs within a run")
    contributor_basis = None
    if "active_contributor_count" in chosen_metrics:
        try:
            contributor_basis = basis if uses_commits else _commit_time_basis(summary)
        except ProposalCuratedError:
            if _monthly:
                raise
    return CuratedObservations(observations, source, summary["generated_at"], recheck, window, frozenset(ids), contributor_basis)


def evaluate_curated_trend(run: Path | Mapping[str, Path], data: Mapping[str, Any]) -> dict[str, Any]:
    return read_curated_trend(run, data)[0]


def read_curated_trend(
    run: Path | Mapping[str, Path], data: Mapping[str, Any], legacy_imputation: bool = False,
) -> tuple[dict[str, Any], str | None]:
    """Return the result and contributor time evidence for callers comparing runs."""
    required = {"start_period", "end_period", "baseline_id", "baseline_end", "baseline_source",
                "dimensions", "allow_imputed", "stable_threshold", "fast_decline_threshold"}
    if not isinstance(data, Mapping) or set(data) != required or not isinstance(run, (Path, Mapping)):
        raise ValueError("invalid curated trend input")
    start, end = _month(data["start_period"]), _month(data["end_period"])
    if start > end or end - start >= 24 or _month(data["baseline_end"]) >= start:
        raise ValueError("invalid trend period or baseline")
    dimensions = data["dimensions"]
    if not isinstance(dimensions, Mapping) or set(dimensions) != set(DIMENSIONS):
        raise ValueError("invalid dimensions")
    fixed = {}
    for name in DIMENSIONS:
        items = dimensions[name]
        required_metric = {"metric", "reverse", "iqr_lower", "iqr_upper", "reference_min", "reference_max"}
        if not isinstance(items, list) or not 1 <= len(items) <= len(_METRICS):
            raise ValueError("invalid metric selection")
        fixed[name], seen = [], set()
        for item in items:
            if not isinstance(item, Mapping) or set(item) != required_metric:
                raise ValueError("invalid metric selection")
            metric = item["metric"]
            if not isinstance(metric, str) or metric not in _METRICS or metric in seen or not isinstance(item["reverse"], bool):
                raise ValueError("invalid metric selection")
            seen.add(metric)
            fixed[name].append({**item, "count_metric": _METRICS[metric] == "count"})
    chosen_metrics = {item["metric"] for items in fixed.values() for item in items}
    periods = []
    for number in range(start, end + 1):
        year, month = divmod(number - 1, 12)
        periods.append(f"{year:04d}-{month + 1:02d}")
    if isinstance(run, Path):
        curated = read_curated_observations(run, periods, chosen_metrics)
    else:
        from .proposal_monthly_sources import read_monthly_sources
        curated = read_monthly_sources(run, periods, chosen_metrics)
    months = [
        {"period": period, "values": {
            name: {item["metric"]: curated.observations[period][item["metric"]] for item in fixed[name]}
            for name in DIMENSIONS
        }} for period in periods
    ]
    curated.recheck()
    uses_commits = bool(chosen_metrics & COMMIT_METRICS)
    uses_days = "active_development_days" in chosen_metrics
    uses_release_timing = bool(chosen_metrics & RELEASE_TIMING_METRICS)
    uses_issue_maintenance = bool(chosen_metrics & ISSUE_MAINTENANCE_METRICS)
    uses_commit_activity = bool(chosen_metrics & COMMIT_ACTIVITY_METRICS)
    uses_pr_merge = bool(chosen_metrics & PR_MERGE_METRICS)
    payload = {key: data[key] for key in ("baseline_id", "baseline_end", "baseline_source", "allow_imputed", "stable_threshold", "fast_decline_threshold")}
    payload.update(dimensions=fixed, months=months)
    result = evaluate_fixed_trend(payload, legacy_imputation=legacy_imputation)
    result["limitations"][0] = MANUAL_BASELINE_LIMITATION
    result["source"] = curated.source
    if uses_commits:
        result["limitations"].append(MANUAL_TIME_BASIS_LIMITATION)
    if uses_days:
        result["limitations"].append("Active development days are producer-recorded UTC commit dates; their digest does not authenticate origin or independently verify the count.")
    if uses_release_timing:
        result["limitations"].append("Release timing describes the releases visible when collected and does not recover releases that were hidden or deleted.")
    if uses_issue_maintenance:
        result["limitations"].append("Issue maintenance metrics use reconciled GitHub lifecycle events visible when collected.")
    if uses_commit_activity:
        result["limitations"].append("Commit intervals begin with the first commit observed within the run. Author retention compares the adjacent months' identifiable non-bot commit authors.")
    if uses_pr_merge:
        result["limitations"].append("PR merge metrics describe public GitHub search results observed at capture time.")
    result["metric_units"] = {name: {item["metric"]: _METRICS[item["metric"]] for item in fixed[name]} for name in DIMENSIONS}
    if "commit_frequency_per_day" in chosen_metrics:
        result["limitations"].append("commit_frequency_per_day is derived from the same monthly commit_count divided by UTC calendar days, not an independent observation.")
    result["limitations"].extend(["Curated source rechecks cannot provide an atomic snapshot or detect change-and-restore races.",
                                  "Full recorded coverage does not prove complete collection or metric validity.",
                                  MANUAL_CUTOFF_LIMITATION])
    return result, curated.contributor_commit_time_basis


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
