"""Freeze a reproducible fixed trend basis from selected local curated months."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .issue_maintenance import ISSUE_COHORT_METRICS, _FOLLOW_UP_DAYS
from .proposal_ahp import DIMENSIONS
from .proposal_cli import _unique_object
from .proposal_curated import _METRICS
from .proposal_curated_trend import (
    MANUAL_BASELINE_LIMITATION, MANUAL_CUTOFF_LIMITATION, MANUAL_TIME_BASIS_LIMITATION,
    CuratedObservations, read_curated_observations, read_curated_trend,
)
from .proposal_fixed_trend import _month
from .proposal_normalization import fit_historical_metric


_HISTORY_FIELDS = {"baseline_id", "baseline_end", "runs", "dimensions"}
_TREND_FIELDS = {"start_period", "end_period", "allow_imputed", "stable_threshold", "fast_decline_threshold"}
_MAX_CONFIG_BYTES = 128 * 1024
_READ_ERRORS = (OSError, ValueError, TypeError, OverflowError, KeyError, RuntimeError)


def _after_month(period: str) -> datetime:
    year, month = divmod(_month(period), 12)
    return datetime(year, month + 1, 1, tzinfo=timezone.utc)


def _selected_dimensions(value) -> dict:
    if not isinstance(value, Mapping) or set(value) != set(DIMENSIONS):
        raise ValueError("exactly five historical dimensions are required")
    dimensions = {}
    for name in DIMENSIONS:
        metrics = value[name]
        if not isinstance(metrics, list) or not 1 <= len(metrics) <= len(_METRICS):
            raise ValueError("invalid historical metric selections")
        seen = set()
        for item in metrics:
            if not isinstance(item, Mapping) or set(item) != {"metric", "reverse"}:
                raise ValueError("each historical selection requires a metric and direction")
            metric = item["metric"]
            if not isinstance(metric, str) or metric not in _METRICS or metric in seen or type(item["reverse"]) is not bool:
                raise ValueError("invalid or repeated historical metric")
            seen.add(metric)
        dimensions[name] = [dict(item) for item in metrics]
    return dimensions


def _source_entry(snapshot: CuratedObservations, cutoff: datetime) -> dict:
    source = snapshot.source
    fields = ("repo", "source_run_id", "repository_identity", "summary_sha256", "metrics_sha256", "period_coverage",
              "commit_time_basis", "activity_days_sha256", "activity_days_provenance")
    entry = {field: source[field] for field in fields if field in source}
    entry["generated_at"] = snapshot.generated_at
    observed_times = [snapshot.generated_at]
    for key in ("release_timing", "issue_maintenance", "commit_activity", "pr_merge_history"):
        if key in source and source[key] is not None:
            entry[key] = {name: value for name, value in source[key].items() if name != "periods" or key == "pr_merge_history"}
            if "observed_at" in entry[key]:
                observed_times.append(entry[key]["observed_at"])
    entry["recorded_by_cutoff"] = all(datetime.fromisoformat(value.strip().replace("Z", "+00:00")) <= cutoff
                                      for value in observed_times)
    entry["periods"] = [{"period": period, "observations": dict(observations)}
                        for period, observations in snapshot.observations.items()]
    return entry


def read_history_basis(config: Mapping) -> tuple[dict, list[CuratedObservations]]:
    """Fit selected months and retain the source checks for a subsequent read."""
    if not isinstance(config, Mapping) or set(config) != _HISTORY_FIELDS:
        raise ValueError("invalid historical basis configuration")
    baseline_id = config["baseline_id"]
    if not isinstance(baseline_id, str) or not baseline_id.strip() or len(baseline_id) > 256:
        raise ValueError("invalid historical basis identifier")
    cutoff = _after_month(config["baseline_end"])
    dimensions = _selected_dimensions(config["dimensions"])
    metrics = {item["metric"] for items in dimensions.values() for item in items}
    runs = config["runs"]
    if not isinstance(runs, list) or not 1 <= len(runs) <= 20:
        raise ValueError("one to twenty explicitly selected historical runs are required")

    snapshots = []
    keyed_sources = []
    observed = set()
    path_kinds: dict[str, str] = {}
    commit_bases, release_bases = set(), set()
    for spec in runs:
        if (not isinstance(spec, Mapping) or set(spec) != {"path", "periods"}
                or not isinstance(spec["path"], str) or not Path(spec["path"]).is_absolute()
                or not isinstance(spec["periods"], list) or not 1 <= len(spec["periods"]) <= 24):
            raise ValueError("absolute historical run path and explicit months are required")
        periods = sorted(spec["periods"], key=_month)
        if len(set(periods)) != len(periods):
            raise ValueError("repeated historical month selection")
        if _after_month(periods[-1]) > cutoff:
            raise ValueError("historical month exceeds the baseline cutoff")
        if metrics & ISSUE_COHORT_METRICS and _after_month(periods[-1]) + timedelta(days=_FOLLOW_UP_DAYS) > cutoff:
            raise ValueError("historical Issue follow-up exceeds the baseline cutoff")

        snapshot = read_curated_observations(Path(spec["path"]), periods, metrics)
        snapshots.append(snapshot)
        source = _source_entry(snapshot, cutoff)
        identity = source["repository_identity"]
        repo = source["repo"].casefold()
        kind = "platform" if identity else "legacy"
        if path_kinds.setdefault(repo, kind) != kind:
            raise ValueError("historical repository identity cannot be matched across versions")
        key = (kind, identity["platform"], identity["instance_url"], str(identity["remote_id"])) if identity else (kind, repo)
        selected = {(key, period) for period in periods}
        if selected & observed:
            raise ValueError("same repository and month selected more than once")
        observed.update(selected)
        keyed_sources.append(((key, source["source_run_id"], tuple(periods)), source))
        if "commit_time_basis" in source:
            commit_bases.add(source["commit_time_basis"])
        if "release_timing" in source:
            release_bases.add(source["release_timing"]["basis"])

    if len(observed) < 2:
        raise ValueError("at least two historical repository months are required")
    if len(commit_bases) > 1 or len(release_bases) > 1:
        raise ValueError("historical time basis mismatch")
    if "active_contributor_count" in metrics:
        contributor_bases = {snapshot.contributor_commit_time_basis for snapshot in snapshots}
        if len(contributor_bases) != 1 or None in contributor_bases:
            raise ValueError("historical contributor commit time basis mismatch")

    sources = [item[1] for item in sorted(keyed_sources, key=lambda item: item[0])]
    samples = [period["observations"] for source in sources for period in source["periods"]]
    parameters, evidence = {}, {}
    for metric in sorted(metrics):
        count_metric = _METRICS[metric] == "count"
        raw_values = [sample[metric] for sample in samples]
        bounds, prepared = fit_historical_metric(raw_values, count_metric=count_metric)
        parameters[metric] = bounds
        for sample, raw, observation in zip(samples, raw_values, prepared):
            sample[metric] = {**observation, "original": raw}
        clipped = sum(item["filled"] != item["clipped"] for item in prepared)
        evidence[metric] = {"unit": _METRICS[metric], "count_metric": count_metric, "sample_count": len(prepared),
                            "missing_filled_zero_count": sum(x["quality"] == "missing_filled_zero" for x in prepared),
                            "negative_filled_zero_count": sum(x["quality"] == "negative_filled_zero" for x in prepared),
                            "clipped_count": clipped, "clipped_fraction": clipped / len(prepared),
                            "equal_reference_bounds": bounds["reference_min"] == bounds["reference_max"]}

    for snapshot in snapshots:
        snapshot.recheck()
    basis = {
        "schema_version": 1, "kind": "proposal_curated_history", "baseline_id": baseline_id,
        "baseline_end": config["baseline_end"], "sources": sources, "metric_evidence": evidence,
        "dimensions": {name: [{**item, **parameters[item["metric"]]} for item in items]
                       for name, items in dimensions.items()},
        "commit_time_basis": next(iter(commit_bases), None), "release_time_basis": next(iter(release_bases), None),
        "limitations": ["Source hashes describe verified local contents, not external origin.",
                        "Recorded cutoff checks do not authenticate upstream collection times or exclude later changes to historical records.",
                        "Historical missing and negative observations contribute flagged zero values during fitting."],
    }
    canonical = json.dumps(basis, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return {**basis, "sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest()}, snapshots


def build_history_basis(config: Mapping) -> dict:
    """Read the selected historical sources and reproduce one immutable basis."""
    return read_history_basis(config)[0]


def history_trend_parameters(basis: Mapping) -> dict:
    return {"baseline_id": basis["baseline_id"], "baseline_end": basis["baseline_end"],
            "baseline_source": "Reproduced local history SHA-256 " + basis["sha256"], "dimensions": basis["dimensions"]}


def evaluate_trend_on_history_basis(
    run: Path | Mapping[str, Path], trend_config: Mapping, basis: Mapping, *,
    history_observations: Sequence[CuratedObservations] = (), legacy_imputation: bool = False,
) -> dict:
    """Apply one fitted basis and verify that the target uses the same time conventions."""
    if _month(basis["baseline_end"]) >= _month(trend_config["start_period"]):
        raise ValueError("historical basis must end before the first scored month")
    result, contributor_basis = read_curated_trend(run, {**trend_config, **history_trend_parameters(basis)}, legacy_imputation)
    source = result["source"]
    if source.get("commit_time_basis") != basis["commit_time_basis"]:
        raise ValueError("scored and historical commit time basis mismatch")
    if "active_contributor_count" in basis["metric_evidence"]:
        historical_bases = {snapshot.contributor_commit_time_basis for snapshot in history_observations}
        if contributor_basis is None or historical_bases != {contributor_basis}:
            raise ValueError("scored and historical contributor commit time basis mismatch")
        if "contributor_commit_time_basis" in source:
            source["historical_contributor_commit_time_basis"] = contributor_basis
    timing = source.get("release_timing")
    release_basis = source.get("release_time_basis") if source.get("mode") == "monthly_runs" else (timing["basis"] if timing is not None else None)
    if release_basis is not None and basis["release_time_basis"] is not None and release_basis != basis["release_time_basis"]:
        raise ValueError("scored and historical release time basis mismatch")
    result["limitations"] = [
        message for message in result["limitations"] if message not in {
            MANUAL_BASELINE_LIMITATION, MANUAL_TIME_BASIS_LIMITATION, MANUAL_CUTOFF_LIMITATION,
        }
    ] + basis["limitations"]
    return result


def evaluate_trend_with_history(run: Path | Mapping[str, Path], trend_config: Mapping, history_config: Mapping, expected_sha256: str) -> dict:
    """Use reproduced parameters only when the pinned basis digest matches."""
    if not isinstance(trend_config, Mapping) or set(trend_config) != _TREND_FIELDS:
        raise ValueError("invalid trend configuration for a reproduced basis")
    if not isinstance(expected_sha256, str) or not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
        raise ValueError("expected historical basis digest is required")
    basis, snapshots = read_history_basis(history_config)
    if not hmac.compare_digest(basis["sha256"], expected_sha256):
        raise ValueError("historical basis digest mismatch")
    result = evaluate_trend_on_history_basis(run, trend_config, basis, history_observations=snapshots)
    for snapshot in snapshots:
        snapshot.recheck()
    return {**result, "historical_basis": basis}


def _read_config(path: Path):
    with path.open("rb") as handle:
        raw = handle.read(_MAX_CONFIG_BYTES + 1)
    if len(raw) > _MAX_CONFIG_BYTES:
        raise ValueError("config too large")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_object,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid JSON number")))


def export_history_basis(config: Path) -> int:
    try:
        print(json.dumps(build_history_basis(_read_config(config)), ensure_ascii=True, allow_nan=False, indent=2))
    except _READ_ERRORS:
        print("Historical basis export failed: invalid configuration, source, coverage or cutoff.", file=sys.stderr)
        return 1
    return 0


def export_trend_with_history(run: Path, config: Path, history_config: Path, expected_sha256: str) -> int:
    try:
        if not run.is_absolute():
            raise ValueError("an absolute run path is required")
        result = evaluate_trend_with_history(run, _read_config(config), _read_config(history_config), expected_sha256)
        print(json.dumps(result, ensure_ascii=True, allow_nan=False, indent=2))
    except _READ_ERRORS:
        print("Historical trend export failed: invalid source, coverage, cutoff or basis digest.", file=sys.stderr)
        return 1
    return 0
