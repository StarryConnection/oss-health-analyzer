"""Read-only access to aggregate experiment and annotation reports."""

from __future__ import annotations

import json
import math
import os
import re
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv


_SAFE_REPORT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*\.json$")
_SAFE_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_REPORT_STATUSES = {"success", "failed", "draft"}
_SENSITIVE_KEYS = {"reason", "annotator", "raw", "token", "password", "secret"}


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
