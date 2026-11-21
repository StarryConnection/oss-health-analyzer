"""Build explicit proposal batches from validated, read-only curated runs.

Each dimension may select one or more existing metrics.
Coverage must be full for the selected month. Full coverage is
not proof of model validity or of complete platform-wide event collection.
No project, metric, direction, imputation policy or history is inferred.
"""
from __future__ import annotations

import hashlib
import calendar
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from project_health.analytics.coverage import build_coverage
from project_health.analytics.proposal_ahp import DIMENSIONS
from project_health.application.curated_import import _read_source_file, _validate_metrics_run
from project_health.ingestion.platform_collector import _safe_existing_path
from .commit_activity import COMMIT_ACTIVITY_METRICS, commit_activity_source, validate_commit_activity
from .issue_maintenance import ISSUE_MAINTENANCE_METRICS, issue_maintenance_source, validate_issue_maintenance
from .pr_merge_history import PR_MERGE_METRICS, pr_merge_source, validate_pr_merge_summary
from .release_timing import RELEASE_TIMING_METRICS, validate_release_timing

# These units follow the existing curated metric export contract.
_METRICS = {
    "active_development_days": "count", "commit_frequency_per_day": "commits_per_day", "commit_count": "count", "issue_opened_count": "count", "issue_closed_count": "count",
    "pr_opened_count": "count", "pr_closed_count": "count", "pr_merged_count": "count",
    "pr_merge_rate": "ratio", "active_contributor_count": "count", "release_count": "count",
    "issue_closed_duration_sample_count": "count", "issue_closed_median_days": "days",
    "pr_merged_duration_sample_count": "count", "pr_merged_median_days": "days",
    "days_since_latest_release": "days", "latest_release_interval_days": "days",
    "issue_repository_closed_count": "count", "issue_backlog_at_month_end": "count",
    "issue_cohort_close_rate": "ratio", "issue_first_response_mean_days": "days",
    "pr_repository_merged_count": "count", "pr_repository_merge_mean_days": "days",
    "commit_mean_interval_days": "days", "commit_author_retention_rate": "ratio",
}

COMMIT_METRICS = COMMIT_ACTIVITY_METRICS | {"commit_count", "commit_frequency_per_day", "active_development_days"}



def _commit_time_basis(summary: Mapping[str, Any]) -> str:
    source = summary.get("source")
    if not isinstance(source, Mapping):
        raise ProposalCuratedError("commit time basis unavailable")
    version = summary.get("schema_version")
    collection = source.get("resources", {}).get("commits", {}).get("collection", {})
    marker = source.get("commit_time_basis")
    if version == 1:
        basis = "authored_with_committer_fallback"
    elif version == 2:
        field = collection.get("time_field")
        if "time_field" not in collection and "commit_time_basis" not in source:
            basis = "authored_with_committer_fallback"
        elif field in {"commit.author.date|authored_date|commit.committer.date|committed_date", "author_time", "authored_date", "commit.author.date"}:
            basis = "authored_with_committer_fallback"
        elif ((summary.get("repository_identity") or {}).get("platform"), field) in {("gitee", "commit.committer.date"), ("gitlab", "committed_date")} and marker == "committed_at":
            basis = "committed_at"
        else:
            raise ProposalCuratedError("commit time basis unavailable")
    else:
        raise ProposalCuratedError("commit time basis unavailable")
    if marker is not None and marker != basis:
        raise ProposalCuratedError("commit time basis conflict")
    return basis

def _metric_value(row: Mapping[str, Any], metric: str, active_days: Mapping[str, int | None] | None = None,
                  release_timing: Mapping[str, Mapping[str, Any]] | None = None,
                  issue_maintenance: Mapping[str, Mapping[str, Any]] | None = None,
                  commit_activity: Mapping[str, Mapping[str, Any]] | None = None,
                  pr_merge: Mapping[str, Mapping[str, Any]] | None = None) -> int | float | None:
    if metric == "active_development_days":
        return None if active_days is None else active_days.get(row["period"])
    if metric in PR_MERGE_METRICS:
        return None if pr_merge is None else pr_merge[row["period"]][metric]
    if metric in RELEASE_TIMING_METRICS:
        return None if release_timing is None else release_timing[row["period"]][metric]
    if metric in ISSUE_MAINTENANCE_METRICS:
        return None if issue_maintenance is None else issue_maintenance[row["period"]].get(metric)
    if metric in COMMIT_ACTIVITY_METRICS:
        if commit_activity is None:
            return None
        activity = commit_activity[row["period"]]
        if metric == "commit_mean_interval_days":
            return activity["interval"]["mean_days"]
        return activity["authors"]["retention_rate"]
    if metric != "commit_frequency_per_day":
        return row[metric]
    count = row["commit_count"]
    if count is None:
        return None
    if count > 2**52:
        raise ValueError("commit count exceeds safe precision for daily frequency")
    year, month = (int(part) for part in row["period"].split("-"))
    return count / calendar.monthrange(year, month)[1]


class ProposalCuratedError(ValueError):
    """A safe, user-facing curated bridge failure; its cause may be sensitive."""


def build_proposal_batch(
    runs: Mapping[str, Path], *, period: str, batch_id: str,
    dimensions: Mapping[str, Mapping[str, Any]], allow_imputed: bool,
) -> dict[str, Any]:
    """Return ``batch`` for proposal_cli.evaluate_batch and separate ``sources``.

    ``runs`` maps caller-selected project IDs to curated run directories. Each
    dimension specifies exactly ``metric`` and boolean ``reverse``, optionally
    both explicit ``historical_values`` and ``historical_baseline_id`` in the
    normalization module's already-transformed scale. The caller explicitly
    chooses ``allow_imputed``; null metric values are never replaced here.
    """
    if not isinstance(runs, Mapping) or not runs:
        raise ProposalCuratedError("runs must be a nonempty project mapping")
    if not isinstance(period, str) or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", period) or period.startswith("0000"):
        raise ProposalCuratedError("period must be YYYY-MM")
    if not isinstance(batch_id, str) or not batch_id.strip() or not isinstance(allow_imputed, bool):
        raise ProposalCuratedError("batch_id and explicit allow_imputed are required")
    if not isinstance(dimensions, Mapping) or set(dimensions) != set(DIMENSIONS):
        raise ProposalCuratedError("exactly five dimension selections are required")
    specs = {}
    selections = {}
    for name in DIMENSIONS:
        spec = dimensions[name]
        multi = isinstance(spec, Mapping) and set(spec) == {"metrics"}
        items = spec["metrics"] if multi else [spec]
        if not isinstance(items, list) or not 1 <= len(items) <= len(_METRICS):
            raise ProposalCuratedError(f"invalid metric selections for {name}")
        built, chosen, seen_metrics = [], [], set()
        for item in items:
            if not isinstance(item, Mapping) or set(item) not in ({"metric", "reverse"}, {"metric", "reverse", "historical_values", "historical_baseline_id"}):
                raise ProposalCuratedError(f"metric and direction are required for {name}")
            metric = item["metric"]
            if not isinstance(metric, str) or metric not in _METRICS or not isinstance(item["reverse"], bool):
                raise ProposalCuratedError(f"invalid metric or direction for {name}")
            if metric in seen_metrics:
                raise ProposalCuratedError(f"duplicate metric for {name}")
            seen_metrics.add(metric)
            entry = {"observations": {}, "count_metric": _METRICS[metric] == "count", "reverse": item["reverse"]}
            if "historical_values" in item:
                entry.update(historical_values=item["historical_values"], historical_baseline_id=item["historical_baseline_id"])
            built.append(entry)
            chosen.append({"metric": metric, "unit": _METRICS[metric], "reverse": item["reverse"]})
        specs[name] = {"metrics": [dict(entry, metric=choice["metric"], unit=choice["unit"]) for entry, choice in zip(built, chosen)]} if multi else built[0]
        selections[name] = {"metrics": chosen} if multi else chosen[0]
    chosen_metrics = {choice["metric"] for selection in selections.values() for choice in selection.get("metrics", [selection])}
    uses_days = "active_development_days" in chosen_metrics
    uses_release_timing = bool(chosen_metrics & RELEASE_TIMING_METRICS)
    uses_issue_maintenance = bool(chosen_metrics & ISSUE_MAINTENANCE_METRICS)
    uses_commit_activity = bool(chosen_metrics & COMMIT_ACTIVITY_METRICS)
    uses_pr_merge = bool(chosen_metrics & PR_MERGE_METRICS)
    uses_commits = bool(chosen_metrics & COMMIT_METRICS)
    common_commit_basis = None
    common_release_basis = None
    sources = {}
    seen = set()
    seen_paths: dict[str, set[str]] = {}
    snapshots = []
    for project, run in runs.items():
        if not isinstance(project, str) or not project.strip() or not isinstance(run, Path):
            raise ProposalCuratedError("project IDs and explicit Path runs are required")
        try:
            directory = _safe_existing_path(run, directory=True)
            summary_bytes, summary_fingerprint = _read_source_file(directory / "summary.json")
            metrics_bytes, metrics_fingerprint = _read_source_file(directory / "metrics.jsonl")
            summary, rows = _validate_metrics_run(summary_bytes, metrics_bytes, expected_repo=None,
                                                  expected_run_id=directory.name,
                                                  expected_repository_dir=directory.parent.name)
            coverage = build_coverage(summary, rows, start_period=period, end_period=period)
            release_timing = validate_release_timing(summary, rows) if uses_release_timing else None
            issue_maintenance = validate_issue_maintenance(summary, rows) if uses_issue_maintenance else None
            commit_activity = validate_commit_activity(summary, rows) if uses_commit_activity else None
            pr_merge = validate_pr_merge_summary(summary, rows) if uses_pr_merge else None
            if uses_days:
                from .active_days_source import read_active_days
                active_days, days_token = read_active_days(directory, summary_bytes, metrics_bytes, summary, rows)
            else:
                active_days, days_token = None, None
        except (OSError, RuntimeError, ValueError) as exc:
            raise ProposalCuratedError("curated source is unavailable or invalid") from exc
        identity = summary.get("repository_identity")
        project_identity = (identity["platform"], identity["instance_url"], identity["remote_id"]) if identity else ("legacy", summary["repo"].casefold())
        if project_identity in seen:
            raise ProposalCuratedError("duplicate repository in batch")
        path_key = summary["repo"].casefold()
        version_kind = "v2" if identity else "legacy"
        prior_kinds = seen_paths.setdefault(path_key, set())
        if prior_kinds and version_kind not in prior_kinds:
            raise ProposalCuratedError("cross-version repository identity cannot be established for the same path")
        prior_kinds.add(version_kind)
        seen.add(project_identity)
        matches = [item for item in coverage["periods"] if item["period"] == period]
        selected = [row for row in rows if row["period"] == period]
        if len(matches) != 1 or matches[0]["status"] != "full" or not matches[0]["has_metrics"] or len(selected) != 1:
            raise ProposalCuratedError("selected month lacks full validated coverage")
        if uses_commits:
            basis = _commit_time_basis(summary)
            if common_commit_basis is not None and basis != common_commit_basis:
                raise ProposalCuratedError("commit time basis mismatch")
            common_commit_basis = basis
        if release_timing is not None:
            release_basis = summary["release_timing"]["basis"]
            if common_release_basis is not None and release_basis != common_release_basis:
                raise ProposalCuratedError("release time basis mismatch")
            common_release_basis = release_basis
        inputs = (active_days, release_timing, issue_maintenance, commit_activity, pr_merge)
        for name in DIMENSIONS:
            entries = specs[name].get("metrics")
            if entries is None:
                specs[name]["observations"][project] = _metric_value(selected[0], selections[name]["metric"], *inputs)
            else:
                for entry in entries:
                    entry["observations"][project] = _metric_value(selected[0], entry["metric"], *inputs)
        snapshots.append((directory, summary_fingerprint, hashlib.sha256(summary_bytes).digest(),
                          metrics_fingerprint, hashlib.sha256(metrics_bytes).digest(), days_token))
        sources[project] = {
            "repo": summary["repo"], "source_run_id": summary["source_run_id"],
            "repository_identity": identity, "period_coverage": matches[0],
            "resource_coverage": coverage["resources"], "limitations": coverage["limitations"],
            "summary_sha256": hashlib.sha256(summary_bytes).hexdigest(),
            "metrics_sha256": hashlib.sha256(metrics_bytes).hexdigest(),
        }
        if uses_commits:
            sources[project]["commit_time_basis"] = basis
        if uses_days:
            sources[project]["activity_days_sha256"] = days_token[1] if days_token else None
            sources[project]["activity_days_provenance"] = "producer_recorded_unverified" if days_token else "unavailable"
        if uses_release_timing:
            sources[project]["release_timing"] = None if release_timing is None else {
                **{key: summary["release_timing"][key] for key in ("basis", "observed_at", "history_sha256")},
                **release_timing[period],
            }
        if uses_issue_maintenance:
            sources[project]["issue_maintenance"] = issue_maintenance_source(summary, issue_maintenance, [period])
        if uses_commit_activity:
            sources[project]["commit_activity"] = commit_activity_source(summary, commit_activity, [period])
        if uses_pr_merge:
            sources[project]["pr_merge_history"] = pr_merge_source(summary, pr_merge, [period])
    # Re-read all inputs after building the batch, including the earliest run.
    # This detects ordinary changes, not adversarial change-and-restore races or
    # an atomic snapshot across independent files/projects.
    try:
        for directory, summary_fingerprint, summary_digest, metrics_fingerprint, metrics_digest, days_token in snapshots:
            _safe_existing_path(directory, directory=True)
            current_summary, current_summary_fingerprint = _read_source_file(directory / "summary.json")
            current_metrics, current_metrics_fingerprint = _read_source_file(directory / "metrics.jsonl")
            if (current_summary_fingerprint != summary_fingerprint
                    or hashlib.sha256(current_summary).digest() != summary_digest
                    or current_metrics_fingerprint != metrics_fingerprint
                    or hashlib.sha256(current_metrics).digest() != metrics_digest):
                raise ProposalCuratedError("curated source changed during batch preparation")
            if uses_days:
                from .active_days_source import recheck_active_days
                recheck_active_days(directory, days_token)
    except ProposalCuratedError:
        raise
    except (OSError, RuntimeError, ValueError) as exc:
        raise ProposalCuratedError("curated source is unavailable or invalid") from exc
    result = {"batch": {"batch_id": batch_id, "period": period, "allow_imputed": allow_imputed, "dimensions": specs},
            "sources": sources,
            "metric_selections": selections,
            "limitations": [("Metrics within each dimension have equal weights." if any("metrics" in specs[name] for name in DIMENSIONS) else "Each dimension uses exactly one caller-selected metric; multiple metrics are not implemented."),
                            "Full source coverage does not establish metric suitability or score accuracy.",
                            "Historical renames across legacy and platform identities cannot be verified from path alone.",
                            "Rechecks do not guarantee an atomic multi-file or multi-project snapshot."]}
    if "commit_frequency_per_day" in chosen_metrics:
        result["limitations"].append("commit_frequency_per_day is derived from the same monthly commit_count divided by UTC calendar days, not an independent observation.")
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
    return result
