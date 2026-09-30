"""Read-only access to aggregate analysis and Hive validation reports."""

from __future__ import annotations

import json
import math
import os
import re
from collections.abc import Mapping
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from .context import current_project_root


_SAFE_REPORT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*\.json$")
_SAFE_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_REPORT_STATUSES = {"success", "failed", "draft"}
_SENSITIVE_KEYS = {"reason", "annotator", "raw", "token", "password", "secret"}
_HIVE_VERSIONS = {"v1": ("hive", 1), "v2": ("hive-v2", 2)}
_HIVE_TABLES = {
    "commits",
    "issues",
    "pull_requests",
    "contributors",
    "releases",
    "run_summaries",
    "monthly_metrics",
}
_HIVE_METRIC_FIELDS = (
    "commit_count",
    "issue_opened_count",
    "issue_closed_count",
    "pr_opened_count",
    "pr_closed_count",
    "pr_merged_count",
    "pr_merge_rate",
    "active_contributor_count",
    "release_count",
    "issue_closed_duration_sample_count",
    "issue_closed_median_days",
    "pr_merged_duration_sample_count",
    "pr_merged_median_days",
)


class ReportDataError(RuntimeError):
    """An expected HTTP-facing error while reading a report."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def list_experiment_reports() -> list[dict[str, Any]]:
    """List structurally valid experiment reports in stable order."""

    return _list_reports("experiments", _experiment_list_item)


def get_experiment_report(report_id: str) -> dict[str, Any]:
    """Return one validated, aggregate-only experiment report."""

    report = _load_report("experiments", report_id)
    _validate_experiment_report(report)
    return _public_experiment_report(report_id, report)


def list_annotation_reports() -> list[dict[str, Any]]:
    """List structurally valid annotation evaluation reports in stable order."""

    return _list_reports("annotations", _annotation_list_item)


def get_annotation_report(report_id: str) -> dict[str, Any]:
    """Return one validated aggregate-only annotation report."""

    report = _load_report("annotations", report_id)
    _validate_annotation_report(report)
    return _public_annotation_report(report_id, report)


def list_hive_reports() -> list[dict[str, Any]]:
    """List valid v1 and v2 Hive verification reports without exposing inputs."""

    items: list[dict[str, Any]] = []
    root = _reports_root()
    try:
        for version, (directory_name, schema_version) in _HIVE_VERSIONS.items():
            directory = root / directory_name
            if not directory.is_dir() or directory.is_symlink():
                continue
            for path in sorted(directory.glob("*.json"), key=lambda item: item.name):
                if path.is_symlink() or not path.is_file():
                    continue
                try:
                    path.resolve().relative_to(root.resolve())
                    report = _read_report_file(path)
                    _validate_hive_report(report, schema_version)
                except (ReportDataError, ValueError, OSError):
                    # A partially written or unsupported report must not hide valid runs.
                    continue
                items.append(_hive_list_item(version, path.name, report))
    except OSError as exc:
        raise ReportDataError(500, "unable to read Hive report directory") from exc

    return sorted(
        items,
        key=lambda item: (
            -_parse_timestamp(item["generated_at"]).timestamp(),
            item["version"],
            item["report_id"],
        ),
    )


def get_hive_report(version: str, report_id: str) -> dict[str, Any]:
    """Return a whitelisted aggregate projection of one Hive report."""

    if version not in _HIVE_VERSIONS:
        raise ReportDataError(400, "invalid Hive report version")
    _validate_report_id(report_id)
    root = _reports_root()
    directory_name, schema_version = _HIVE_VERSIONS[version]
    directory = root / directory_name
    candidate = directory / report_id
    try:
        resolved_root = root.resolve()
        resolved_directory = directory.resolve()
        resolved_directory.relative_to(resolved_root)
        if directory.is_symlink() or candidate.is_symlink():
            raise ReportDataError(404, "Hive report not found")
        resolved_candidate = candidate.resolve()
        resolved_candidate.relative_to(resolved_directory)
    except ReportDataError:
        raise
    except ValueError as exc:
        raise ReportDataError(400, "invalid Hive report path") from exc
    except OSError as exc:
        raise ReportDataError(500, "unable to resolve Hive report path") from exc

    if not resolved_candidate.is_file():
        raise ReportDataError(404, "Hive report not found")
    report = _read_report_file(resolved_candidate)
    _validate_hive_report(report, schema_version)
    return _public_hive_report(version, report_id, report)


def _list_reports(
    directory_name: str,
    item_builder: Any,
) -> list[dict[str, Any]]:
    directory = _reports_root() / directory_name
    if not directory.is_dir() or directory.is_symlink():
        return []

    items: list[dict[str, Any]] = []
    try:
        report_paths = sorted(directory.glob("*.json"), key=lambda path: path.name)
        for path in report_paths:
            if path.is_symlink() or not path.is_file():
                continue
            try:
                report = _read_report_file(path)
                if directory_name == "experiments":
                    _validate_experiment_report(report)
                else:
                    _validate_annotation_report(report)
            except ReportDataError:
                # A temporary or corrupted report must not make the list unusable.
                continue
            items.append(item_builder(path.name, report))
    except OSError as exc:
        raise ReportDataError(500, "unable to read report directory") from exc

    return sorted(
        items,
        key=lambda item: (
            item.get("generated_at", ""),
            item.get("report_id", ""),
        ),
        reverse=True,
    )


def _load_report(directory_name: str, report_id: str) -> dict[str, Any]:
    path = _report_path(directory_name, report_id)
    try:
        report = _read_report_file(path)
    except ReportDataError:
        raise
    if directory_name == "experiments":
        _validate_experiment_report(report)
    else:
        _validate_annotation_report(report)
    return report


def _report_path(directory_name: str, report_id: str) -> Path:
    _validate_report_id(report_id)
    if directory_name not in {"experiments", "annotations"}:
        raise ReportDataError(500, "report directory is invalid")

    root = _reports_root()
    try:
        resolved_root = root.resolve()
        candidate = (resolved_root / directory_name / report_id).resolve()
        candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise ReportDataError(400, "invalid report path") from exc
    except OSError as exc:
        raise ReportDataError(500, "unable to resolve report path") from exc

    if not candidate.is_file() or candidate.is_symlink():
        raise ReportDataError(404, "report not found")
    return candidate


def _validate_report_id(report_id: str) -> None:
    if (
        not isinstance(report_id, str)
        or _SAFE_REPORT_ID.fullmatch(report_id) is None
        or ".." in report_id
    ):
        raise ReportDataError(400, "invalid report id")


def _reports_root() -> Path:
    project_root = current_project_root()
    if project_root is not None:
        return project_root / "data" / "reports"
    load_dotenv(Path.cwd() / ".env", override=False)
    configured = os.getenv("REPORTS_ROOT", "").strip() or "data/reports"
    return Path(configured).expanduser()


def _read_report_file(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReportDataError(500, "report JSON is invalid") from exc
    if not isinstance(value, dict):
        raise ReportDataError(500, "report JSON is invalid")
    return value


def _validate_common_report(report: Mapping[str, Any]) -> None:
    if report.get("schema_version") != 1:
        raise ReportDataError(500, "report schema_version is invalid")
    if not _safe_identifier(report.get("experiment_id")):
        raise ReportDataError(500, "report experiment_id is invalid")
    if not _safe_identifier(report.get("batch_id")):
        raise ReportDataError(500, "report batch_id is invalid")
    if not isinstance(report.get("generated_at"), str):
        raise ReportDataError(500, "report generated_at is invalid")
    _parse_timestamp(report["generated_at"])
    if report.get("status") not in _REPORT_STATUSES:
        raise ReportDataError(500, "report status is invalid")
    if not isinstance(report.get("provisional"), bool):
        raise ReportDataError(500, "report provisional flag is invalid")


def _validate_experiment_report(report: Mapping[str, Any]) -> None:
    _validate_common_report(report)
    for field_name in (
        "repository_count",
        "eligible_repository_count",
        "excluded_repository_count",
    ):
        _non_negative_int(report.get(field_name), field_name)
    items = report.get("items")
    if not isinstance(items, list):
        raise ReportDataError(500, "experiment report items are invalid")
    if not isinstance(report.get("comparison"), Mapping):
        raise ReportDataError(500, "experiment report comparison is invalid")
    window = report.get("window")
    if not isinstance(window, Mapping):
        raise ReportDataError(500, "experiment report window is invalid")
    for key in ("since", "until", "start", "end_exclusive"):
        if not isinstance(window.get(key), str):
            raise ReportDataError(500, "experiment report window is invalid")
    for item in items:
        _validate_experiment_item(item)


def _validate_experiment_item(value: Any) -> None:
    if not isinstance(value, Mapping):
        raise ReportDataError(500, "experiment report item is invalid")
    if not _REPOSITORY.fullmatch(value.get("repo", "")):
        raise ReportDataError(500, "experiment report item repo is invalid")
    if not _safe_identifier(value.get("source_run_id")):
        raise ReportDataError(500, "experiment report item run is invalid")
    if not isinstance(value.get("eligible"), bool):
        raise ReportDataError(500, "experiment report item eligibility is invalid")
    if not isinstance(value.get("exclusion_reasons", []), list):
        raise ReportDataError(500, "experiment report item exclusions are invalid")
    if not isinstance(value.get("warnings", []), list):
        raise ReportDataError(500, "experiment report item warnings are invalid")
    if "score_delta" in value and not _finite_number_or_none(value["score_delta"]):
        raise ReportDataError(500, "experiment report score delta is invalid")


def _validate_annotation_report(report: Mapping[str, Any]) -> None:
    _validate_common_report(report)
    if not isinstance(report.get("usable_for_calibration"), bool):
        raise ReportDataError(500, "annotation report readiness is invalid")
    for field_name in ("cohort", "readiness", "coverage", "agreement", "models", "comparison"):
        if not isinstance(report.get(field_name), Mapping):
            raise ReportDataError(500, f"annotation report {field_name} is invalid")
    if not isinstance(report.get("items"), list):
        raise ReportDataError(500, "annotation report items are invalid")


def _validate_hive_report(report: Mapping[str, Any], expected_schema: int) -> None:
    if report.get("schema_version") != expected_schema:
        raise ReportDataError(500, "Hive report schema_version is invalid")
    if not _safe_identifier(report.get("attempt_id")):
        raise ReportDataError(500, "Hive report attempt_id is invalid")
    generated_at = report.get("generated_at")
    if not isinstance(generated_at, str):
        raise ReportDataError(500, "Hive report generated_at is invalid")
    _parse_timestamp(generated_at)
    if report.get("status") not in {"success", "failed"}:
        raise ReportDataError(500, "Hive report status is invalid")
    if not isinstance(report.get("provisional"), bool):
        raise ReportDataError(500, "Hive report provisional flag is invalid")
    if not isinstance(report.get("stack"), Mapping):
        raise ReportDataError(500, "Hive report stack is invalid")

    experiment_ids = report.get("experiment_ids")
    if (
        not isinstance(experiment_ids, list)
        or not experiment_ids
        or any(not _safe_identifier(value) for value in experiment_ids)
        or len(set(experiment_ids)) != len(experiment_ids)
    ):
        raise ReportDataError(500, "Hive report experiment_ids are invalid")
    for field_name in ("repository_count", "run_count", "summary_rows", "monthly_metric_rows"):
        _non_negative_int(report.get(field_name), field_name)

    comparison = report.get("comparison")
    if not isinstance(comparison, Mapping):
        raise ReportDataError(500, "Hive report comparison is invalid")
    _non_negative_int(comparison.get("mismatch_count"), "mismatch_count")
    if not isinstance(comparison.get("source_hashes_unchanged"), bool):
        raise ReportDataError(500, "Hive report source hash status is invalid")
    fields = report.get("metric_fields_compared")
    if expected_schema == 2:
        fields = comparison.get("metric_fields")
    if not isinstance(fields, list) or tuple(fields) != _HIVE_METRIC_FIELDS:
        raise ReportDataError(500, "Hive report metric fields are invalid")

    if expected_schema == 1:
        _validate_hive_v1(report, comparison)
    else:
        _validate_hive_v2(report)


def _validate_hive_v1(report: Mapping[str, Any], comparison: Mapping[str, Any]) -> None:
    windows = report.get("windows")
    batch_ids = report.get("batch_ids")
    table_counts = report.get("table_counts")
    if not isinstance(windows, Mapping) or not isinstance(batch_ids, Mapping):
        raise ReportDataError(500, "Hive v1 experiment metadata is invalid")
    if set(windows) != set(batch_ids):
        raise ReportDataError(500, "Hive v1 experiment identities are inconsistent")
    for year, window in windows.items():
        if not re.fullmatch(r"20\d{2}", str(year)):
            raise ReportDataError(500, "Hive v1 experiment window is invalid")
        if not _safe_identifier(batch_ids[year]):
            raise ReportDataError(500, "Hive v1 batch id is invalid")
        _validate_hive_window(window)
    _validate_hive_table_counts(table_counts)
    for field_name in (
        "count_mismatch_count",
        "summary_mismatch_count",
        "monthly_mismatch_count",
        "grouped_mismatch_count",
        "source_hash_mismatch_count",
    ):
        _non_negative_int(comparison.get(field_name), field_name)


def _validate_hive_v2(report: Mapping[str, Any]) -> None:
    experiment_count = report.get("experiment_count")
    _non_negative_int(experiment_count, "experiment_count")
    if experiment_count != len(report["experiment_ids"]):
        raise ReportDataError(500, "Hive v2 experiment count is inconsistent")
    record_counts = report.get("record_counts")
    if not isinstance(record_counts, Mapping):
        raise ReportDataError(500, "Hive v2 record counts are invalid")
    by_experiment = record_counts.get("by_experiment")
    by_repository = record_counts.get("by_repository")
    if not isinstance(by_experiment, list) or not isinstance(by_repository, list):
        raise ReportDataError(500, "Hive v2 record counts are invalid")

    experiment_ids: set[str] = set()
    for experiment in by_experiment:
        if not isinstance(experiment, Mapping):
            raise ReportDataError(500, "Hive v2 experiment count item is invalid")
        experiment_id = experiment.get("experiment_id")
        if not _safe_identifier(experiment_id) or experiment_id in experiment_ids:
            raise ReportDataError(500, "Hive v2 experiment identity is invalid")
        experiment_ids.add(experiment_id)
        if not _safe_identifier(experiment.get("batch_id")):
            raise ReportDataError(500, "Hive v2 batch id is invalid")
        _validate_hive_window(experiment.get("window"))
        for field_name in (
            "repository_count", "run_count", "summary_rows", "monthly_metric_rows",
            "partial_window_period_count",
        ):
            _non_negative_int(experiment.get(field_name), field_name)
        _validate_hive_table_count_map(experiment.get("table_record_counts"))
    if experiment_ids != set(report["experiment_ids"]):
        raise ReportDataError(500, "Hive v2 experiment identities are inconsistent")

    run_keys: set[tuple[str, str, str]] = set()
    for item in by_repository:
        if not isinstance(item, Mapping):
            raise ReportDataError(500, "Hive v2 repository count item is invalid")
        experiment_id = item.get("experiment_id")
        repo = item.get("repo")
        run_id = item.get("source_run_id")
        if (
            experiment_id not in experiment_ids
            or not _valid_repository(repo)
            or not _safe_identifier(run_id)
            or (experiment_id, repo, run_id) in run_keys
        ):
            raise ReportDataError(500, "Hive v2 repository identity is invalid")
        run_keys.add((experiment_id, repo, run_id))
        _non_negative_int(item.get("period_count"), "period_count")
        partial_periods = item.get("partial_window_periods")
        if not isinstance(partial_periods, list) or any(
            not isinstance(period, str) or not re.fullmatch(r"\d{4}-\d{2}", period)
            for period in partial_periods
        ):
            raise ReportDataError(500, "Hive v2 partial periods are invalid")
        _validate_hive_table_count_map(item.get("table_record_counts"))

    if len(by_repository) != report["run_count"]:
        raise ReportDataError(500, "Hive v2 run count is inconsistent")
    expected_summary_rows = sum(item["summary_rows"] for item in by_experiment)
    expected_monthly_rows = sum(item["monthly_metric_rows"] for item in by_experiment)
    if report["summary_rows"] != expected_summary_rows or report["monthly_metric_rows"] != expected_monthly_rows:
        raise ReportDataError(500, "Hive v2 row counts are inconsistent")
    if report["repository_count"] != len({item[1] for item in run_keys}):
        raise ReportDataError(500, "Hive v2 repository count is inconsistent")


def _validate_hive_window(value: Any) -> None:
    if not isinstance(value, Mapping):
        raise ReportDataError(500, "Hive report window is invalid")
    try:
        since = date.fromisoformat(value["since"])
        until = date.fromisoformat(value["until"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ReportDataError(500, "Hive report window is invalid") from exc
    if since.isoformat() != value["since"] or until.isoformat() != value["until"] or since > until:
        raise ReportDataError(500, "Hive report window is invalid")
    start_text = value.get("start")
    end_text = value.get("end_exclusive")
    if not isinstance(start_text, str) or not isinstance(end_text, str):
        raise ReportDataError(500, "Hive report window is invalid")
    start = _parse_timestamp(start_text)
    end = _parse_timestamp(end_text)
    expected_start = datetime.combine(since, datetime.min.time(), tzinfo=timezone.utc)
    expected_end = datetime.combine(until + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    if start != expected_start or end != expected_end:
        raise ReportDataError(500, "Hive report window is inconsistent")


def _validate_hive_table_counts(value: Any) -> None:
    if not isinstance(value, Mapping) or set(value) != _HIVE_TABLES:
        raise ReportDataError(500, "Hive v1 table counts are invalid")
    for counts in value.values():
        if not isinstance(counts, Mapping) or not counts:
            raise ReportDataError(500, "Hive v1 year counts are invalid")
        for year, count in counts.items():
            if not isinstance(year, str) or not re.fullmatch(r"20\d{2}", year):
                raise ReportDataError(500, "Hive v1 year count is invalid")
            _non_negative_int(count, "year_record_count")


def _validate_hive_table_count_map(value: Any) -> None:
    if not isinstance(value, Mapping) or set(value) != _HIVE_TABLES:
        raise ReportDataError(500, "Hive table record counts are invalid")
    for count in value.values():
        _non_negative_int(count, "table_record_count")


def _valid_repository(value: Any) -> bool:
    if not isinstance(value, str) or _REPOSITORY.fullmatch(value) is None:
        return False
    return all(part not in {".", ".."} for part in value.split("/"))


def _experiment_list_item(report_id: str, report: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "report_id": report_id,
        "experiment_id": report["experiment_id"],
        "batch_id": report["batch_id"],
        "generated_at": report["generated_at"],
        "status": report["status"],
        "provisional": report["provisional"],
        "window": _public_aggregate(report.get("window", {})),
        "repository_count": report["repository_count"],
        "eligible_repository_count": report["eligible_repository_count"],
        "excluded_repository_count": report["excluded_repository_count"],
    }


def _annotation_list_item(report_id: str, report: Mapping[str, Any]) -> dict[str, Any]:
    cohort = report["cohort"]
    coverage = report["coverage"]
    return {
        "report_id": report_id,
        "experiment_id": report["experiment_id"],
        "batch_id": report["batch_id"],
        "generated_at": report["generated_at"],
        "status": report["status"],
        "provisional": report["provisional"],
        "usable_for_calibration": report["usable_for_calibration"],
        "repository_count": cohort.get("repository_count"),
        "period_count": cohort.get("period_count"),
        "expected_sample_count": cohort.get("expected_sample_count"),
        "annotated_sample_count": coverage.get("annotated_sample_count"),
        "consensus_coverage": coverage.get("consensus_coverage"),
    }


def _hive_list_item(
    version: str,
    report_id: str,
    report: Mapping[str, Any],
) -> dict[str, Any]:
    comparison = report["comparison"]
    fields = (
        report.get("metric_fields_compared", [])
        if version == "v1"
        else comparison.get("metric_fields", [])
    )
    partial_count = 0
    if version == "v2":
        partial_count = sum(
            item["partial_window_period_count"]
            for item in report["record_counts"]["by_experiment"]
        )
    return {
        "version": version,
        "report_id": report_id,
        "attempt_id": report["attempt_id"],
        "generated_at": report["generated_at"],
        "status": report["status"],
        "provisional": report["provisional"],
        "experiment_count": len(report["experiment_ids"]),
        "experiment_ids": list(report["experiment_ids"]),
        "repository_count": report["repository_count"],
        "run_count": report["run_count"],
        "summary_rows": report["summary_rows"],
        "monthly_metric_rows": report["monthly_metric_rows"],
        "metric_field_count": len(fields),
        "mismatch_count": comparison["mismatch_count"],
        "source_hashes_unchanged": comparison["source_hashes_unchanged"],
        "partial_window_period_count": partial_count,
    }


def _public_experiment_report(
    report_id: str,
    report: Mapping[str, Any],
) -> dict[str, Any]:
    result = {
        "report_id": report_id,
        "schema_version": report["schema_version"],
        "experiment_id": report["experiment_id"],
        "batch_id": report["batch_id"],
        "generated_at": report["generated_at"],
        "provisional": report["provisional"],
        "status": report["status"],
        "input_status": report.get("input_status"),
        "window": _public_aggregate(report.get("window", {})),
        "repository_count": report["repository_count"],
        "eligible_repository_count": report["eligible_repository_count"],
        "excluded_repository_count": report["excluded_repository_count"],
        "items": [_public_experiment_item(item) for item in report["items"]],
        "comparison": _public_aggregate(report["comparison"]),
    }
    return result


def _public_experiment_item(value: Mapping[str, Any]) -> dict[str, Any]:
    allowed = (
        "repo",
        "source_run_id",
        "eligible",
        "exclusion_reasons",
        "data_quality",
        "metrics",
        "models",
        "score_delta",
        "warnings",
    )
    return {
        key: _public_aggregate(value.get(key))
        for key in allowed
        if key in value
    }


def _public_annotation_report(
    report_id: str,
    report: Mapping[str, Any],
) -> dict[str, Any]:
    # Deliberately omit item-level annotations, reasons, and annotator identifiers.
    allowed = (
        "schema_version",
        "experiment_id",
        "batch_id",
        "generated_at",
        "provisional",
        "status",
        "usable_for_calibration",
        "cohort",
        "readiness",
        "coverage",
        "agreement",
        "models",
        "comparison",
    )
    result = {"report_id": report_id}
    result.update(
        {
            key: _public_aggregate(report[key])
            for key in allowed
            if key in report
        }
    )
    return result


def _public_hive_report(
    version: str,
    report_id: str,
    report: Mapping[str, Any],
) -> dict[str, Any]:
    comparison = report["comparison"]
    fields = (
        report.get("metric_fields_compared", [])
        if version == "v1"
        else comparison.get("metric_fields", [])
    )
    result: dict[str, Any] = {
        "version": version,
        "report_id": report_id,
        "schema_version": report["schema_version"],
        "attempt_id": report["attempt_id"],
        "generated_at": report["generated_at"],
        "status": report["status"],
        "provisional": report["provisional"],
        "stack": {
            key: report["stack"][key]
            for key in ("hive", "hadoop", "postgres", "postgres_jdbc")
            if isinstance(report["stack"].get(key), str)
        },
        "experiment_ids": list(report["experiment_ids"]),
        "repository_count": report["repository_count"],
        "run_count": report["run_count"],
        "summary_rows": report["summary_rows"],
        "monthly_metric_rows": report["monthly_metric_rows"],
        "metric_fields": list(fields),
        "partial_window_period_count": _hive_list_item(version, report_id, report)[
            "partial_window_period_count"
        ],
        "comparison": {
            "mismatch_count": comparison["mismatch_count"],
            "source_hashes_unchanged": comparison["source_hashes_unchanged"],
            "source_hash_count": _optional_non_negative_int(
                comparison.get("source_hash_count", comparison.get("source_hashes_checked"))
            ),
            "changed_hash_count": _optional_non_negative_int(
                comparison.get("changed_hash_count", comparison.get("source_hash_mismatch_count"))
            ),
        },
    }

    if version == "v1":
        result["batch_ids"] = dict(report["batch_ids"])
        result["windows"] = {
            str(year): _public_hive_window(window)
            for year, window in report["windows"].items()
        }
        result["table_counts"] = _public_aggregate(report["table_counts"])
        result["comparison"].update(
            {
                field_name: comparison[field_name]
                for field_name in (
                    "count_mismatch_count",
                    "summary_mismatch_count",
                    "monthly_mismatch_count",
                    "grouped_mismatch_count",
                    "source_hash_mismatch_count",
                )
            }
        )
    else:
        result["experiment_summaries"] = [
            {
                "experiment_id": item["experiment_id"],
                "batch_id": item["batch_id"],
                "window": _public_hive_window(item["window"]),
                "repository_count": item["repository_count"],
                "run_count": item["run_count"],
                "summary_rows": item["summary_rows"],
                "monthly_metric_rows": item["monthly_metric_rows"],
                "partial_window_period_count": item["partial_window_period_count"],
                "table_record_counts": dict(item["table_record_counts"]),
            }
            for item in report["record_counts"]["by_experiment"]
        ]
        result["repository_summaries"] = [
            {
                "experiment_id": item["experiment_id"],
                "repo": item["repo"],
                "source_run_id": item["source_run_id"],
                "period_count": item["period_count"],
                "partial_window_periods": list(item["partial_window_periods"]),
                "table_record_counts": dict(item["table_record_counts"]),
            }
            for item in report["record_counts"]["by_repository"]
        ]
    return result


def _public_hive_window(value: Mapping[str, Any]) -> dict[str, str]:
    return {key: value[key] for key in ("since", "until", "start", "end_exclusive")}


def _optional_non_negative_int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _public_aggregate(value: Any) -> Any:
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.lower()
            if any(token in lowered for token in _SENSITIVE_KEYS):
                continue
            if lowered.endswith("path") or lowered.endswith("directory"):
                continue
            public_value = _public_aggregate(nested)
            if public_value is not _OMIT:
                result[key_text] = public_value
        return result
    if isinstance(value, list):
        return [
            public_value
            for item in value
            if (public_value := _public_aggregate(item)) is not _OMIT
        ]
    if isinstance(value, str):
        if _looks_like_absolute_path(value):
            return _OMIT
        return value
    if value is None or isinstance(value, (bool, int, float)):
        return value if not isinstance(value, float) or math.isfinite(value) else _OMIT
    return _OMIT


def _safe_identifier(value: Any) -> bool:
    return isinstance(value, str) and _SAFE_IDENTIFIER.fullmatch(value) is not None and ".." not in value


def _non_negative_int(value: Any, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ReportDataError(500, f"report {field_name} is invalid")


def _finite_number_or_none(value: Any) -> bool:
    return value is None or (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
    )


def _parse_timestamp(value: str) -> datetime:
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ReportDataError(500, "report generated_at is invalid") from exc
    if parsed.tzinfo is None:
        raise ReportDataError(500, "report generated_at is invalid")
    return parsed


def _looks_like_absolute_path(value: str) -> bool:
    return bool(
        re.match(r"^[A-Za-z]:[\\/]", value)
        or value.startswith("/")
        or value.startswith("\\\\")
    )


class _Omit:
    pass


_OMIT = _Omit()
