"""Read-only access to curated metric and health result files."""

from __future__ import annotations

import json
import math
import os
import re
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from project_health.analytics.coverage import coverage_summary_status, validate_source
from project_health.analytics.health import select_health_periods
from project_health.analytics.candidate_health import select_candidate_periods
from project_health.analytics.metrics_staging import is_metrics_staging_name

from .context import current_project_root


_SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9_.-]+$")
_PERIOD_PATTERN = re.compile(r"^(\d{4})-(\d{2})$")
_COUNT_FIELDS = (
    "commit_count",
    "issue_opened_count",
    "issue_closed_count",
    "pr_opened_count",
    "pr_closed_count",
    "pr_merged_count",
    "active_contributor_count",
    "release_count",
    "issue_closed_duration_sample_count",
    "pr_merged_duration_sample_count",
)
_NUMBER_FIELDS = (
    "pr_merge_rate",
    "issue_closed_median_days",
    "pr_merged_median_days",
)
_HEALTH_FILES = {
    "baseline-v1": "health.json",
    "calibrated-v1": "health-calibrated.json",
    "candidate-v1": "health-candidate-v1.json",
}


class CuratedDataError(RuntimeError):
    """An expected HTTP-facing error while reading curated data."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def list_runs() -> list[dict[str, Any]]:
    """List complete curated runs in deterministic order."""

    from project_health.application.curated_import import _is_link_or_junction

    root = _curated_root()
    if not root.is_dir():
        return []

    items: list[dict[str, Any]] = []
    try:
        repository_dirs = sorted(root.iterdir(), key=lambda path: path.name)
        for repository_dir in repository_dirs:
            if "__" not in repository_dir.name:
                continue
            if not repository_dir.is_dir() or repository_dir.is_symlink():
                continue
            run_dirs = sorted(repository_dir.iterdir(), key=lambda path: path.name)
            for run_dir in run_dirs:
                if not run_dir.is_dir() or run_dir.is_symlink():
                    continue
                if is_metrics_staging_name(run_dir.name) and not _is_link_or_junction(run_dir):
                    continue
                summary_path = run_dir / "summary.json"
                metrics_path = run_dir / "metrics.jsonl"
                if not summary_path.is_file() or not metrics_path.is_file():
                    continue
                summary = _read_json(summary_path, "summary.json", 500)
                if summary.get("schema_version") == 2:
                    continue
                _validate_summary(
                    summary,
                    expected_run_id=run_dir.name,
                    expected_repository_dir=repository_dir.name,
                )
                rows = _read_metrics(metrics_path, summary)
                candidate_path = run_dir / _HEALTH_FILES["candidate-v1"]
                candidate_available = False
                if candidate_path.exists() or candidate_path.is_symlink():
                    _load_candidate_run(
                        run_dir,
                        expected_repo=summary["repo"],
                        expected_run_id=summary["source_run_id"],
                        expected_repository_dir=repository_dir.name,
                    )
                    candidate_available = True
                item = {
                    "repo": summary["repo"],
                    "source_run_id": summary["source_run_id"],
                    "period_start": summary["period_start"],
                    "period_end": summary["period_end"],
                    "period_count": summary["period_count"],
                    "health_available": (run_dir / "health.json").is_file(),
                    "coverage_status": coverage_summary_status(summary, rows),
                }
                if candidate_available:
                    item["candidate_health_available"] = True
                items.append(item)
    except OSError as exc:
        raise CuratedDataError(500, "unable to read curated data") from exc
    return sorted(items, key=lambda item: (item["repo"], item["source_run_id"]))


def get_summary(owner: str, repo: str, run_id: str) -> dict[str, Any]:
    """Return one validated run summary without changing its fields."""

    run_dir = _run_directory(owner, repo, run_id)
    summary, _ = _load_run(run_dir, owner, repo, run_id)
    return summary


def get_metrics(
    owner: str,
    repo: str,
    run_id: str,
    start_period: str | None = None,
    end_period: str | None = None,
) -> dict[str, Any]:
    """Return monthly metrics, optionally filtered by an inclusive range."""

    run_dir = _run_directory(owner, repo, run_id)
    summary, rows = _load_run(run_dir, owner, repo, run_id)
    selected = _filter_periods(rows, start_period, end_period)
    return {
        "repo": summary["repo"],
        "source_run_id": summary["source_run_id"],
        "period_start": selected[0]["period_start"] if selected else None,
        "period_end": selected[-1]["period_end"] if selected else None,
        "period_count": len(selected),
        "items": selected,
    }


def get_health(
    owner: str,
    repo: str,
    run_id: str,
    start_period: str | None = None,
    end_period: str | None = None,
    model_name: str = "baseline-v1",
) -> dict[str, Any]:
    """Return health data, rebuilding summary fields for a filtered range."""

    health_file = _HEALTH_FILES.get(model_name)
    if health_file is None:
        raise CuratedDataError(400, "invalid health model")
    if model_name == "candidate-v1":
        run_dir = _candidate_run_directory(owner, repo, run_id)
        summary, rows, health = _load_candidate_run(
            run_dir,
            expected_repo=f"{owner}/{repo}",
            expected_run_id=run_id,
            expected_repository_dir=f"{owner}__{repo}",
        )
        _validate_period_filter(start_period, end_period)
        return select_candidate_periods(health, start_period, end_period)

    run_dir = _run_directory(owner, repo, run_id)
    summary, rows = _load_run(run_dir, owner, repo, run_id)
    health = _read_json(run_dir / health_file, health_file, 404)
    _validate_health(health, summary, rows, model_name)
    _validate_period_filter(start_period, end_period)
    return select_health_periods(health, start_period, end_period)


def get_contributor_structure(owner: str, repo: str, run_id: str) -> dict[str, Any]:
    """Return a strictly validated optional extension from a legacy v1 run."""

    from project_health.application.curated_import import (
        _contained_without_reparse,
        _parse_object,
        _read_source_file,
        _validate_metrics_run,
    )

    owner = _safe_component(owner, "owner")
    repo = _safe_component(repo, "repo")
    run_id = _safe_component(run_id, "run_id")
    root = _curated_root()
    try:
        root = root.resolve(strict=False)
    except OSError as exc:
        raise CuratedDataError(500, "unable to resolve curated data path") from exc
    run_dir = root / f"{owner}__{repo}" / run_id
    if not _contained_without_reparse(run_dir, root):
        raise CuratedDataError(400, "invalid curated data path")
    if not run_dir.is_dir():
        raise CuratedDataError(404, "curated run not found")

    summary_path = run_dir / "summary.json"
    metrics_path = run_dir / "metrics.jsonl"
    extension_path = run_dir / "contributor-structure.json"
    if not summary_path.is_file() or not metrics_path.is_file() or not extension_path.is_file():
        raise CuratedDataError(404, "contributor structure not found")
    try:
        summary_bytes, _ = _read_source_file(summary_path)
        metrics_bytes, _ = _read_source_file(metrics_path)
        summary, rows = _validate_metrics_run(
            summary_bytes,
            metrics_bytes,
            expected_repo=f"{owner}/{repo}",
            expected_run_id=run_id,
            expected_repository_dir=f"{owner}__{repo}",
        )
        if summary["schema_version"] != 1:
            raise CuratedDataError(404, "curated run not found")
        extension_bytes, _ = _read_source_file(extension_path)
        extension = _parse_object(extension_bytes, "contributor-structure.json")
    except CuratedDataError:
        raise
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise CuratedDataError(500, "contributor-structure.json failed strict validation") from exc

    from project_health.analytics.contributor_extensions import validate_contributor_extensions

    try:
        return validate_contributor_extensions(extension, summary=summary, metric_rows=rows)
    except (ValueError, TypeError, KeyError) as exc:
        raise CuratedDataError(500, "contributor-structure.json failed strict validation") from exc


def _curated_root() -> Path:
    project_root = current_project_root()
    if project_root is not None:
        return project_root / "data" / "curated"
    load_dotenv(Path.cwd() / ".env", override=False)
    configured = os.getenv("CURATED_DATA_ROOT", "").strip() or "data/curated"
    return Path(configured).expanduser()


def _run_directory(owner: str, repo: str, run_id: str) -> Path:
    owner = _safe_component(owner, "owner")
    repo = _safe_component(repo, "repo")
    run_id = _safe_component(run_id, "run_id")
    root = _curated_root()
    try:
        resolved_root = root.resolve()
        candidate = (resolved_root / f"{owner}__{repo}" / run_id).resolve()
        candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise CuratedDataError(400, "invalid curated data path") from exc
    except OSError as exc:
        raise CuratedDataError(500, "unable to resolve curated data path") from exc
    if not candidate.is_dir():
        raise CuratedDataError(404, "curated run not found")
    return candidate


def _safe_component(value: str, field_name: str) -> str:
    if (
        not _SAFE_COMPONENT.fullmatch(value)
        or value in {".", ".."}
        or ".." in value
    ):
        raise CuratedDataError(400, f"invalid {field_name}")
    return value


def _candidate_run_directory(owner: str, repo: str, run_id: str) -> Path:
    from project_health.application.curated_import import _contained_without_reparse

    owner = _safe_component(owner, "owner")
    repo = _safe_component(repo, "repo")
    run_id = _safe_component(run_id, "run_id")
    root = _curated_root()
    run_dir = root / f"{owner}__{repo}" / run_id
    if not _contained_without_reparse(run_dir, root):
        raise CuratedDataError(400, "invalid curated data path")
    if not run_dir.is_dir():
        raise CuratedDataError(404, "curated run not found")
    return run_dir


def _load_candidate_run(
    run_dir: Path,
    *,
    expected_repo: str,
    expected_run_id: str,
    expected_repository_dir: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    from project_health.application.curated_import import (
        _contained_without_reparse,
        _parse_object,
        _read_source_file,
        _validate_health_document,
        _validate_metrics_run,
    )

    root = _curated_root()
    filename = _HEALTH_FILES["candidate-v1"]
    candidate_path = run_dir / filename
    if not (candidate_path.exists() or candidate_path.is_symlink()):
        raise CuratedDataError(404, f"{filename} not found")
    try:
        for path in (run_dir, run_dir / "summary.json", run_dir / "metrics.jsonl", candidate_path):
            if not _contained_without_reparse(path, root):
                raise CuratedDataError(400, "invalid curated data path")
        summary_bytes, _ = _read_source_file(run_dir / "summary.json")
        metrics_bytes, _ = _read_source_file(run_dir / "metrics.jsonl")
        summary, rows = _validate_metrics_run(
            summary_bytes,
            metrics_bytes,
            expected_repo=expected_repo,
            expected_run_id=expected_run_id,
            expected_repository_dir=expected_repository_dir,
        )
        health_bytes, _ = _read_source_file(candidate_path)
        health = _parse_object(health_bytes, filename)
        _validate_health_document(health, summary, rows, "candidate-v1")
    except CuratedDataError:
        raise
    except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError, OverflowError) as exc:
        raise CuratedDataError(500, f"{filename} failed strict validation") from exc
    return summary, rows, health


def _load_run(
    run_dir: Path,
    owner: str,
    repo: str,
    run_id: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    summary = _read_json(run_dir / "summary.json", "summary.json", 404)
    if summary.get("schema_version") == 2:
        raise CuratedDataError(404, "curated run not found")
    _validate_summary(
        summary,
        expected_repo=f"{owner}/{repo}",
        expected_run_id=run_id,
        expected_repository_dir=f"{owner}__{repo}",
    )
    metrics_path = run_dir / "metrics.jsonl"
    if not metrics_path.is_file():
        raise CuratedDataError(404, "metrics.jsonl not found")
    rows = _read_metrics(metrics_path, summary)
    return summary, rows


def _read_json(path: Path, label: str, missing_status: int) -> dict[str, Any]:
    if not path.is_file():
        raise CuratedDataError(missing_status, f"{label} not found")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CuratedDataError(500, f"{label} is invalid") from exc
    if not isinstance(value, dict):
        raise CuratedDataError(500, f"{label} is invalid")
    return value


def _validate_summary(
    summary: Mapping[str, Any],
    *,
    expected_repo: str | None = None,
    expected_run_id: str | None = None,
    expected_repository_dir: str | None = None,
) -> None:
    if summary.get("schema_version") == 2:
        from .platform_curated import validate_summary_v2
        validate_summary_v2(summary, expected_repo=expected_repo, expected_run_id=expected_run_id, expected_repository_dir=expected_repository_dir)
        _validate_release_timing(summary)
        _validate_commit_activity(summary)
        return
    if summary.get("schema_version") != 1:
        raise CuratedDataError(500, "summary.json has an unsupported schema")
    if "source" in summary:
        try:
            validate_source(summary["source"], repo=summary.get("repo"))
        except (TypeError, ValueError) as exc:
            raise CuratedDataError(500, "summary.json source metadata is invalid") from exc
    repo = summary.get("repo")
    if not isinstance(repo, str) or not re.fullmatch(
        r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", repo
    ):
        raise CuratedDataError(500, "summary.json has an invalid repo")
    source_run_id = summary.get("source_run_id")
    if not isinstance(source_run_id, str) or not _SAFE_COMPONENT.fullmatch(source_run_id):
        raise CuratedDataError(500, "summary.json has an invalid source run")
    if summary.get("granularity") != "month":
        raise CuratedDataError(500, "summary.json has an invalid granularity")
    period_count = summary.get("period_count")
    if isinstance(period_count, bool) or not isinstance(period_count, int) or period_count < 0:
        raise CuratedDataError(500, "summary.json has an invalid period count")
    if expected_repo is not None and repo != expected_repo:
        raise CuratedDataError(500, "summary.json identity does not match the request")
    if expected_run_id is not None and source_run_id != expected_run_id:
        raise CuratedDataError(500, "summary.json identity does not match the path")
    if expected_repository_dir is not None and repo.replace("/", "__", 1) != expected_repository_dir:
        raise CuratedDataError(500, "summary.json repository does not match the path")

    totals = summary.get("totals")
    if not isinstance(totals, Mapping):
        raise CuratedDataError(500, "summary.json totals are invalid")
    closed_count = totals.get("pr_closed_count")
    merged_count = totals.get("pr_merged_count")
    rate = totals.get("pr_merge_rate")
    if any(
        isinstance(value, bool) or not isinstance(value, int) or value < 0
        for value in (closed_count, merged_count)
    ):
        raise CuratedDataError(500, "summary.json pull request totals are invalid")
    if rate is not None and (
        isinstance(rate, bool)
        or not isinstance(rate, (int, float))
        or not math.isfinite(float(rate))
        or not 0 <= rate <= 1
    ):
        raise CuratedDataError(500, "summary.json pull request merge rate is invalid")
    expected_merge_rate = round(merged_count / closed_count, 4) if closed_count else None
    if rate != expected_merge_rate:
        raise CuratedDataError(500, "summary.json pull request merge rate is inconsistent")

    period_start = summary.get("period_start")
    period_end = summary.get("period_end")
    if period_count == 0:
        if period_start is not None or period_end is not None:
            raise CuratedDataError(500, "summary.json has an invalid empty period")
    else:
        _parse_timestamp(period_start, "summary period_start")
        _parse_timestamp(period_end, "summary period_end")
    _validate_release_timing(summary)
    _validate_commit_activity(summary)
    if "issue_maintenance" in summary:
        from project_health.analytics.issue_maintenance import validate_issue_maintenance

        try:
            validate_issue_maintenance(summary)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            raise CuratedDataError(500, "summary.json issue maintenance is invalid") from exc
    if "pr_merge_history" in summary:
        from project_health.analytics.pr_merge_history import validate_pr_merge_summary

        try:
            validate_pr_merge_summary(summary)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            raise CuratedDataError(500, "summary.json PR merge history is invalid") from exc


def _validate_commit_activity(summary: Mapping[str, Any]) -> None:
    if "commit_activity" in summary:
        from project_health.analytics.commit_activity import validate_commit_activity

        try:
            validate_commit_activity(summary)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            raise CuratedDataError(500, "summary.json commit activity is invalid") from exc


def _validate_release_timing(summary: Mapping[str, Any]) -> None:
    if "release_timing" in summary:
        from project_health.analytics.release_timing import validate_release_timing

        try:
            validate_release_timing(summary)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            raise CuratedDataError(500, "summary.json release timing is invalid") from exc


def _read_metrics(path: Path, summary: Mapping[str, Any]) -> list[dict[str, Any]]:
    try:
        handle = path.open("r", encoding="utf-8")
    except OSError as exc:
        raise CuratedDataError(500, "metrics.jsonl cannot be read") from exc

    rows: list[dict[str, Any]] = []
    with handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                raise CuratedDataError(500, f"metrics.jsonl line {line_number} is invalid")
            try:
                value = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise CuratedDataError(500, f"metrics.jsonl line {line_number} is invalid") from exc
            if not isinstance(value, dict):
                raise CuratedDataError(500, f"metrics.jsonl line {line_number} is invalid")
            _validate_metric_row(value, summary, line_number)
            rows.append(value)

    if summary["period_count"] != len(rows):
        raise CuratedDataError(500, "metrics.jsonl count does not match summary")
    if not rows:
        if summary["period_start"] is not None or summary["period_end"] is not None:
            raise CuratedDataError(500, "metrics.jsonl empty range does not match summary")
        return rows

    if _parse_timestamp(summary["period_start"], "summary period_start") != _parse_timestamp(
        rows[0]["period_start"], "period_start"
    ):
        raise CuratedDataError(500, "metrics.jsonl start does not match summary")
    if _parse_timestamp(summary["period_end"], "summary period_end") != _parse_timestamp(
        rows[-1]["period_end"], "period_end"
    ):
        raise CuratedDataError(500, "metrics.jsonl end does not match summary")
    for previous, current in zip(rows, rows[1:]):
        if previous["period_end"] != current["period_start"]:
            raise CuratedDataError(500, "metrics.jsonl periods are not contiguous")
    if "commit_activity" in summary:
        from project_health.analytics.commit_activity import validate_commit_activity

        try:
            validate_commit_activity(summary, rows)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            raise CuratedDataError(500, "summary.json commit activity does not match metrics.jsonl") from exc
    return rows


def _validate_metric_row(
    row: Mapping[str, Any],
    summary: Mapping[str, Any],
    line_number: int,
) -> None:
    location = f"metrics.jsonl line {line_number}"
    if row.get("schema_version") == 2 or summary.get("schema_version") == 2:
        from .platform_curated import validate_metric_v2
        return validate_metric_v2(row, summary, line_number)
    if row.get("schema_version") != 1:
        raise CuratedDataError(500, f"{location} has an unsupported schema")
    if row.get("repo") != summary["repo"] or row.get("source_run_id") != summary["source_run_id"]:
        raise CuratedDataError(500, f"{location} identity is invalid")
    period_start = _parse_period(row.get("period"), f"{location} period")
    if _parse_timestamp(row.get("period_start"), "period_start") != period_start:
        raise CuratedDataError(500, f"{location} start is invalid")
    if _parse_timestamp(row.get("period_end"), "period_end") != _next_month(period_start):
        raise CuratedDataError(500, f"{location} end is invalid")
    for field_name in _COUNT_FIELDS:
        value = row.get(field_name)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise CuratedDataError(500, f"{location} {field_name} is invalid")
    for field_name in _NUMBER_FIELDS:
        value = row.get(field_name)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise CuratedDataError(500, f"{location} {field_name} is invalid")
        if not math.isfinite(float(value)) or value < 0:
            raise CuratedDataError(500, f"{location} {field_name} is invalid")
        if field_name == "pr_merge_rate" and value > 1:
            raise CuratedDataError(500, f"{location} {field_name} is invalid")
    if row["issue_closed_duration_sample_count"] == 0 and row["issue_closed_median_days"] is not None:
        raise CuratedDataError(500, f"{location} issue duration is invalid")
    if row["pr_merged_duration_sample_count"] == 0 and row["pr_merged_median_days"] is not None:
        raise CuratedDataError(500, f"{location} PR duration is invalid")
    if row["issue_closed_duration_sample_count"] > 0 and row["issue_closed_median_days"] is None:
        raise CuratedDataError(500, f"{location} issue duration is incomplete")
    if row["pr_merged_duration_sample_count"] > 0 and row["pr_merged_median_days"] is None:
        raise CuratedDataError(500, f"{location} PR duration is incomplete")
    expected_merge_rate = (
        round(row["pr_merged_count"] / row["pr_closed_count"], 4)
        if row["pr_closed_count"]
        else None
    )
    if row["pr_merge_rate"] != expected_merge_rate:
        raise CuratedDataError(500, f"{location} PR merge rate is inconsistent")


def _validate_health(
    health: Mapping[str, Any],
    summary: Mapping[str, Any],
    rows: list[dict[str, Any]],
    expected_model: str = "baseline-v1",
) -> None:
    if summary.get("schema_version") == 2:
        from .platform_curated import validate_health_v2
        return validate_health_v2(health, summary, rows, expected_model)
    if health.get("schema_version") != 1:
        raise CuratedDataError(500, "health.json has an unsupported schema")
    if health.get("repo") != summary["repo"] or health.get("source_run_id") != summary["source_run_id"]:
        raise CuratedDataError(500, "health.json identity is invalid")
    expected_source = summary.get("source") or {}
    if ("commit_time_basis" in expected_source or "source" in health) and health.get("source") != expected_source:
        raise CuratedDataError(500, "health source does not match summary")
    model = health.get("model")
    if not isinstance(model, Mapping) or model.get("name") != expected_model:
        raise CuratedDataError(500, "health model identity is invalid")
    if health.get("period_count") != len(rows):
        raise CuratedDataError(500, "health.json count does not match metrics")
    periods = health.get("periods")
    if not isinstance(periods, list) or len(periods) != len(rows):
        raise CuratedDataError(500, "health.json periods are invalid")
    if health.get("period_start") != summary["period_start"] or health.get("period_end") != summary["period_end"]:
        raise CuratedDataError(500, "health.json range does not match summary")
    for index, period in enumerate(periods, start=1):
        source_row = rows[index - 1]
        if (
            not isinstance(period, dict)
            or period.get("period") != source_row["period"]
            or period.get("period_start") != source_row["period_start"]
            or period.get("period_end") != source_row["period_end"]
        ):
            raise CuratedDataError(500, f"health.json period {index} is invalid")
        score = period.get("score")
        if score is not None and (
            isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not math.isfinite(float(score))
            or not 0 <= score <= 100
        ):
            raise CuratedDataError(500, f"health.json period {index} score is invalid")
        components = period.get("components")
        if not isinstance(components, Mapping):
            raise CuratedDataError(500, f"health.json period {index} components are invalid")
        for component in ("activity", "collaboration", "responsiveness"):
            if component not in components:
                raise CuratedDataError(500, f"health.json period {index} component is invalid")
            value = components.get(component)
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
                or not 0 <= value <= 100
            ):
                raise CuratedDataError(500, f"health.json period {index} component is invalid")


def _filter_periods(
    rows: list[dict[str, Any]],
    start_period: str | None,
    end_period: str | None,
) -> list[dict[str, Any]]:
    _validate_period_filter(start_period, end_period)
    if start_period is None and end_period is None:
        return rows
    return [
        row
        for row in rows
        if (start_period is None or row["period"] >= start_period)
        and (end_period is None or row["period"] <= end_period)
    ]


def _validate_period_filter(
    start_period: str | None,
    end_period: str | None,
) -> None:
    if start_period is not None:
        _parse_period(start_period, "start_period")
    if end_period is not None:
        _parse_period(end_period, "end_period")
    if start_period is not None and end_period is not None and start_period > end_period:
        raise CuratedDataError(400, "start_period must not be after end_period")


def _parse_period(value: Any, field_name: str) -> datetime:
    if not isinstance(value, str):
        raise CuratedDataError(500, f"{field_name} is invalid")
    match = _PERIOD_PATTERN.fullmatch(value)
    if match is None:
        status_code = 400 if field_name in {"start_period", "end_period"} else 500
        raise CuratedDataError(status_code, f"{field_name} must be YYYY-MM")
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        status_code = 400 if field_name in {"start_period", "end_period"} else 500
        raise CuratedDataError(status_code, f"{field_name} must be YYYY-MM")
    return datetime(year, month, 1, tzinfo=timezone.utc)


def _parse_timestamp(value: Any, field_name: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise CuratedDataError(500, f"{field_name} is invalid")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise CuratedDataError(500, f"{field_name} is invalid") from exc
    if parsed.tzinfo is None:
        raise CuratedDataError(500, f"{field_name} is invalid")
    return parsed.astimezone(timezone.utc)


def _next_month(value: datetime) -> datetime:
    if value.month == 12:
        return datetime(value.year + 1, 1, 1, tzinfo=timezone.utc)
    return datetime(value.year, value.month + 1, 1, tzinfo=timezone.utc)
