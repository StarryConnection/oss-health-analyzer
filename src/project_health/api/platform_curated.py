"""Strict schema-v2 file reads behind the existing local control authority."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import math
from pathlib import Path
from typing import Any

from project_health.analytics.coverage import build_coverage, coverage_summary_status, validate_source
from project_health.analytics.health import select_health_periods
from project_health.analytics.candidate_health import (
    CandidateHealthError,
    candidate_signature_material,
    select_candidate_periods,
)
from project_health.analytics.health_explanation import explain_health
from project_health.analytics.metrics_staging import is_metrics_staging_name
from project_health.commit_time import segmented_commit_entry
from project_health.ingestion.github_contributor_snapshot import contributor_snapshot_entry
from project_health.platforms import REPOSITORY_ID_PATTERN, validate_repository_identity
from . import curated


def _invalid(message: str = "platform curated data is invalid") -> None:
    raise curated.CuratedDataError(500, message)


def _keys(value: object, expected: frozenset[str] | set[str]) -> None:
    if not isinstance(value, Mapping) or set(value) != expected:
        _invalid("platform curated fields are invalid")


def _number(value: object, *, count: bool = False, limit: float | None = None) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int if count else (int, float)):
        _invalid("platform curated number is invalid")
    try:
        valid = math.isfinite(float(value)) and value >= 0 and (limit is None or value <= limit)
    except (OverflowError, ValueError):
        valid = False
    if not valid:
        _invalid("platform curated number is invalid")


def validate_summary_v2(summary: Mapping[str, Any], *, expected_repo: str | None = None,
                        expected_run_id: str | None = None, expected_repository_dir: str | None = None) -> None:
    from project_health.application.curated_import import _SUMMARY_SOURCE_FIELDS, _SUMMARY_TOTAL_FIELDS, _SUMMARY_SNAPSHOT_FIELDS
    required = _SUMMARY_SOURCE_FIELDS | {"repository_identity"}
    _keys(summary, required | (summary.keys() & {"release_timing", "commit_activity"}))
    try:
        identity = validate_repository_identity(summary["repository_identity"])
        validate_source(summary["source"], repository_identity=summary.get("repository_identity"), repo=summary.get("repo"))
    except (ValueError, TypeError) as exc:
        raise curated.CuratedDataError(500, "platform source or identity is invalid") from exc
    if identity["platform"] == "github" and segmented_commit_entry(summary["source"]) is None:
        source = summary["source"]
        provenance = source.get("resource_provenance", {})
        page = provenance.get("resources", {}).get("commits", {})
        resources = source["resources"]
        if page.get("source") != "page_resumed" or any(
            resources[name]["collection"].get("status") != "incomplete"
            or resources[name]["collection"].get("end_reached") is not False
            or resources[name]["collection"].get("reason") != (
                "pagination_drift_unknown"
                if name == "commits" or provenance.get("schema_version") == 2
                else "pagination_completion_unverified"
            )
            for name in ("commits", "issues", "pull_requests", "contributors", "releases")
        ):
            _invalid("GitHub v2 page source must remain incomplete")
    if (summary.get("schema_version") != 2 or summary["source"].get("schema_version") != 2
            or identity["platform"] not in {"github", "gitee", "gitlab"} or summary["repo"] != identity["path"]
            or (expected_repo is not None and summary["repo"] != expected_repo)
            or (expected_run_id is not None and summary["source_run_id"] != expected_run_id)
            or (expected_repository_dir is not None and identity["repository_id"] != expected_repository_dir)):
        _invalid("platform summary identity does not match the path")
    curated._safe_component(summary["source_run_id"], "source_run_id")
    curated._parse_timestamp(summary["generated_at"], "generated_at")
    if summary["granularity"] != "month":
        _invalid("platform summary granularity is invalid")
    count = summary["period_count"]
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        _invalid("platform summary period count is invalid")
    if count == 0:
        if summary["period_start"] is not None or summary["period_end"] is not None:
            _invalid("platform empty range is invalid")
    else:
        if curated._parse_timestamp(summary["period_start"], "period_start") >= curated._parse_timestamp(summary["period_end"], "period_end"):
            _invalid("platform period range is invalid")
    _keys(summary["totals"], _SUMMARY_TOTAL_FIELDS)
    for key, value in summary["totals"].items():
        _number(value, count=key != "pr_merge_rate", limit=1 if key == "pr_merge_rate" else None)
    _check_merge_rate(summary["totals"])
    _keys(summary["snapshot"], _SUMMARY_SNAPSHOT_FIELDS)
    for key in ("contributor_count", "contribution_total"):
        _number(summary["snapshot"][key], count=True)
    if summary["snapshot"]["collected_at"] is not None:
        curated._parse_timestamp(summary["snapshot"]["collected_at"], "collected_at")
    proof = contributor_snapshot_entry(summary["source"])
    if proof is not None and summary["snapshot"] != {
        "contributor_count": proof["record_count"],
        "contribution_total": proof["contribution_total"],
        "collected_at": proof["snapshot_at"],
    }:
        _invalid("platform contributor summary differs from the verified snapshot")


def _check_merge_rate(row: Mapping[str, Any]) -> None:
    merged, closed = row["pr_merged_count"], row["pr_closed_count"]
    rate = round(merged / closed, 4) if merged is not None and closed else None
    if row["pr_merge_rate"] != rate or (merged is not None and closed is not None and merged > closed):
        _invalid("platform merge rate is inconsistent")


def validate_metric_v2(row: Mapping[str, Any], summary: Mapping[str, Any], line_number: int) -> None:
    from project_health.application.curated_import import _METRIC_FIELDS
    _keys(row, _METRIC_FIELDS | {"repository_id"})
    if (row["schema_version"] != 2 or row["repository_id"] != summary["repository_identity"]["repository_id"]
            or row["repo"] != summary["repo"] or row["source_run_id"] != summary["source_run_id"]):
        _invalid("platform metric identity mismatch")
    start = curated._parse_period(row["period"], "period")
    if curated._parse_timestamp(row["period_start"], "period_start") != start or curated._parse_timestamp(row["period_end"], "period_end") != curated._next_month(start):
        _invalid("platform metric period is invalid")
    for name in curated._COUNT_FIELDS:
        _number(row[name], count=True)
    for name in curated._NUMBER_FIELDS:
        _number(row[name], limit=1 if name == "pr_merge_rate" else None)
    _check_merge_rate(row)
    for prefix in ("issue_closed", "pr_merged"):
        samples = row[prefix + "_duration_sample_count"]
        median = row[prefix + "_median_days"]
        if (samples is None or samples == 0) and median is not None or samples is not None and samples > 0 and median is None:
            _invalid("platform response samples are inconsistent")
    dependencies = {"commits": ("commit_count",), "issues": ("issue_opened_count", "issue_closed_count", "issue_closed_duration_sample_count", "issue_closed_median_days"),
                    "pull_requests": ("pr_opened_count", "pr_closed_count", "pr_merged_count", "pr_merge_rate", "pr_merged_duration_sample_count", "pr_merged_median_days"), "releases": ("release_count",)}
    for resource, fields in dependencies.items():
        source = summary["source"]["resources"][resource]
        if (source["collection"]["status"] != "complete" or source["processing"]["status"] not in {"success", "complete"}
                or source["processing"].get("invalid", 0) > 0):
            if any(row[name] is not None for name in fields):
                _invalid("incomplete resource contains formal metrics")
    if row["active_contributor_count"] is not None:
        for resource in dependencies:
            source = summary["source"]["resources"][resource]
            if (source["collection"]["status"] != "complete" or source["processing"]["status"] != "success"
                    or source["processing"].get("invalid", 0) > 0 or source["actor_identity"]["status"] != "complete"):
                _invalid("unreliable actor identity contains a formal contributor count")


def validate_health_v2(health: Mapping[str, Any], summary: Mapping[str, Any], rows: list[dict[str, Any]], model: str) -> None:
    if (health.get("schema_version") != 2 or health.get("repository_identity") != summary["repository_identity"]
            or health.get("source") != summary["source"]):
        _invalid("platform health identity mismatch")
    # Preserve the established range/score/component validator; v2 adds identity, not a new model.
    projected = {k: v for k, v in health.items() if k != "repository_identity"}
    projected["schema_version"] = 1
    curated._validate_health(projected, {**summary, "schema_version": 1}, rows, model)


def _plain_path(root: Path, repository_id: str, run_id: str) -> Path:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise curated.CuratedDataError(400, "repository ID is invalid")
    curated._safe_component(run_id, "run_id")
    candidate = root / repository_id / run_id
    from project_health.application.curated_import import _contained_without_reparse
    if not _contained_without_reparse(candidate, root):
        raise curated.CuratedDataError(400, "platform curated path is unsafe")
    if not candidate.is_dir():
        raise curated.CuratedDataError(404, "platform run not found")
    return candidate


def load_platform_run(run_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    from project_health.application.curated_import import _validate_metrics_run, _validate_health_document, _read_source_file, _parse_object, _contained_without_reparse
    try:
        for filename in ("summary.json", "metrics.jsonl", *curated._HEALTH_FILES.values()):
            if not _contained_without_reparse(run_dir / filename, curated._curated_root()):
                _invalid("platform curated file path is unsafe")
        summary_bytes, _ = _read_source_file(run_dir / "summary.json")
        metrics_bytes, _ = _read_source_file(run_dir / "metrics.jsonl")
        summary, rows = _validate_metrics_run(summary_bytes, metrics_bytes, expected_repo=None,
                                             expected_run_id=run_dir.name, expected_repository_dir=run_dir.parent.name)
        if summary["schema_version"] != 2:
            _invalid("platform run must use schema v2")
        for model, filename in curated._HEALTH_FILES.items():
            health_path = run_dir / filename
            if health_path.exists() or health_path.is_symlink():
                health_bytes, _ = _read_source_file(run_dir / filename)
                health = _parse_object(health_bytes, filename)
                _validate_health_document(health, summary, rows, model)
        return summary, rows
    except curated.CuratedDataError:
        raise
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        raise curated.CuratedDataError(500, "platform curated run failed strict validation") from exc


def list_platform_runs() -> list[dict[str, Any]]:
    from project_health.application.curated_import import _is_link_or_junction
    from .data_access import get_backend
    if get_backend() != "files":
        return []
    root = curated._curated_root()
    if not root.is_dir():
        return []
    items = []
    for repository_dir in sorted(root.iterdir()):
        if not REPOSITORY_ID_PATTERN.fullmatch(repository_dir.name) or not repository_dir.is_dir():
            continue
        for child in sorted(repository_dir.iterdir()):
            if not child.is_dir():
                continue
            if is_metrics_staging_name(child.name) and not _is_link_or_junction(child):
                continue
            run_dir = _plain_path(root, repository_dir.name, child.name)
            summary, rows = load_platform_run(run_dir)
            item = {"schema_version": 2, "repository_identity": summary["repository_identity"],
                    "repo": summary["repo"], "source_run_id": summary["source_run_id"],
                    "period_start": summary["period_start"], "period_end": summary["period_end"], "period_count": summary["period_count"],
                    "health_available": (run_dir / "health.json").is_file(),
                    "coverage_status": coverage_summary_status(summary, rows)}
            if (run_dir / curated._HEALTH_FILES["candidate-v1"]).is_file():
                item["candidate_health_available"] = True
            items.append(item)
    return items


def get_platform_detail(repository_id: str, run_id: str, kind: str, start_period: str | None = None,
                        end_period: str | None = None, model: str = "baseline-v1") -> dict[str, Any]:
    from .data_access import get_backend
    if get_backend() != "files":
        raise curated.CuratedDataError(501, "schema v2 platform results require the files backend; MySQL is not supported")
    run_dir = _plain_path(curated._curated_root(), repository_id, run_id)
    summary, rows = load_platform_run(run_dir)
    selected = curated._filter_periods(rows, start_period, end_period)
    identity = {"schema_version": 2, "repository_identity": summary["repository_identity"], "repo": summary["repo"], "source_run_id": run_id}
    if kind == "summary":
        return summary
    if kind == "metrics":
        return {**identity, "period_start": selected[0]["period_start"] if selected else None,
                "period_end": selected[-1]["period_end"] if selected else None, "period_count": len(selected), "items": selected}
    if kind == "coverage":
        return {**build_coverage(summary, rows, start_period, end_period), **identity}
    if kind == "contributor-structure":
        return _contributor_structure_detail(run_dir, summary, rows, identity)
    filename = curated._HEALTH_FILES.get(model)
    if filename is None:
        raise curated.CuratedDataError(400, "invalid health model")
    health_path = run_dir / filename
    if not (health_path.exists() or health_path.is_symlink()):
        raise curated.CuratedDataError(404, "platform health model not found")
    from project_health.application.curated_import import _read_source_file, _parse_object, _validate_health_document
    try:
        health_bytes, _ = _read_source_file(run_dir / filename)
        health = _parse_object(health_bytes, filename)
        _validate_health_document(health, summary, rows, model)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise curated.CuratedDataError(500, "platform health failed strict validation") from exc
    select_periods = select_candidate_periods if model == "candidate-v1" else select_health_periods
    health_selection = select_periods(health, start_period, end_period)
    if kind == "health":
        if model == "candidate-v1":
            try:
                health_selection["signature_material"] = candidate_signature_material(health_selection)
            except CandidateHealthError as exc:
                raise curated.CuratedDataError(500, "candidate signature material is invalid") from exc
        return {**health_selection, **identity}
    if kind == "health-explanation":
        explanation_rows = rows if model == "candidate-v1" else selected
        return {**explain_health(explanation_rows, health_selection), **identity}
    raise curated.CuratedDataError(404, "platform detail not found")


def _contributor_structure_detail(
    run_dir: Path,
    summary: Mapping[str, Any],
    rows: list[dict[str, Any]],
    identity: Mapping[str, Any],
) -> dict[str, Any]:
    """Read the optional contributor structure extension under strict validation.

    A run without the extension stays valid; the caller sees an explicit 404
    instead of an empty structure, so absence is never confused with a real
    all-zero result.
    """

    path = run_dir / "contributor-structure.json"
    if not path.is_file():
        raise curated.CuratedDataError(404, "platform contributor structure not found")
    from project_health.analytics.contributor_extensions import (
        validate_contributor_extensions,
    )
    from project_health.application.curated_import import _parse_object, _read_source_file

    try:
        payload, _ = _read_source_file(path)
        extension = _parse_object(payload, "contributor-structure.json")
        validate_contributor_extensions(extension, summary=summary, metric_rows=rows)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise curated.CuratedDataError(
            500, "platform contributor structure failed strict validation"
        ) from exc
    # The extension version is independent from the curated schema version:
    # it stays schema_version=1 when attached to a v2 repository identity.
    return {**identity, **extension}
