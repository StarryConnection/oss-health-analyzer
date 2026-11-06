"""Build explicit proposal batches from validated, read-only curated runs.

Each dimension may select one or more existing metrics.
Coverage must be full for the selected month. Full coverage is
not proof of model validity or of complete platform-wide event collection.
No project, metric, direction, imputation policy or history is inferred.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from project_health.analytics.coverage import build_coverage
from project_health.analytics.proposal_ahp import DIMENSIONS
from project_health.application.curated_import import _read_source_file, _validate_metrics_run
from project_health.ingestion.platform_collector import _safe_existing_path

# These units follow the existing curated metric export contract.
_METRICS = {
    "commit_count": "count", "issue_opened_count": "count", "issue_closed_count": "count",
    "pr_opened_count": "count", "pr_closed_count": "count", "pr_merged_count": "count",
    "pr_merge_rate": "ratio", "active_contributor_count": "count", "release_count": "count",
    "issue_closed_duration_sample_count": "count", "issue_closed_median_days": "days",
    "pr_merged_duration_sample_count": "count", "pr_merged_median_days": "days",
}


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
        for name in DIMENSIONS:
            entries = specs[name].get("metrics")
            if entries is None:
                specs[name]["observations"][project] = selected[0][selections[name]["metric"]]
            else:
                for entry in entries:
                    entry["observations"][project] = selected[0][entry["metric"]]
        snapshots.append((directory, summary_fingerprint, hashlib.sha256(summary_bytes).digest(),
                          metrics_fingerprint, hashlib.sha256(metrics_bytes).digest()))
        sources[project] = {
            "repo": summary["repo"], "source_run_id": summary["source_run_id"],
            "repository_identity": identity, "period_coverage": matches[0],
            "resource_coverage": coverage["resources"], "limitations": coverage["limitations"],
            "summary_sha256": hashlib.sha256(summary_bytes).hexdigest(),
            "metrics_sha256": hashlib.sha256(metrics_bytes).hexdigest(),
        }
    # Re-read all inputs after building the batch, including the earliest run.
    # This detects ordinary changes, not adversarial change-and-restore races or
    # an atomic snapshot across independent files/projects.
    try:
        for directory, summary_fingerprint, summary_digest, metrics_fingerprint, metrics_digest in snapshots:
            _safe_existing_path(directory, directory=True)
            current_summary, current_summary_fingerprint = _read_source_file(directory / "summary.json")
            current_metrics, current_metrics_fingerprint = _read_source_file(directory / "metrics.jsonl")
            if (current_summary_fingerprint != summary_fingerprint
                    or hashlib.sha256(current_summary).digest() != summary_digest
                    or current_metrics_fingerprint != metrics_fingerprint
                    or hashlib.sha256(current_metrics).digest() != metrics_digest):
                raise ProposalCuratedError("curated source changed during batch preparation")
    except ProposalCuratedError:
        raise
    except (OSError, RuntimeError, ValueError) as exc:
        raise ProposalCuratedError("curated source is unavailable or invalid") from exc
    return {"batch": {"batch_id": batch_id, "period": period, "allow_imputed": allow_imputed, "dimensions": specs},
            "sources": sources,
            "metric_selections": selections,
            "limitations": [("Metrics within each dimension have equal weights." if any("metrics" in specs[name] for name in DIMENSIONS) else "Each dimension uses exactly one caller-selected metric; multiple metrics are not implemented."),
                            "Full source coverage does not establish metric suitability or score accuracy.",
                            "Historical renames across legacy and platform identities cannot be verified from path alone.",
                            "Rechecks do not guarantee an atomic multi-file or multi-project snapshot."]}
