"""Audit a generated cross-year thesis material package."""

from __future__ import annotations

import csv
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any


EXPECTED_PACKAGE_ID = "health-v1-2024-2025"
EXPECTED_REPOSITORIES = {
    "pallets/flask",
    "fastapi/fastapi",
    "psf/requests",
    "django/django",
    "pandas-dev/pandas",
}
EXPECTED_YEARS = (2024, 2025)
EXPECTED_PERIODS_PER_YEAR = 12
EXPECTED_MONTHLY_RECORDS = 120
EXPECTED_QUALITY_RECORDS = 10

REQUIRED_FILES = (
    "manifest.json",
    "report.md",
    "repository_comparison.csv",
    "monthly_metrics.csv",
    "data_quality.csv",
    "model_evaluation.json",
)

REPOSITORY_FIELDS = (
    "repo",
    "source_run_id_2024",
    "source_run_id_2025",
    "period_count_2024",
    "period_count_2025",
    "baseline_rank_2024",
    "baseline_rank_2025",
    "baseline_rank_change",
    "baseline_score_2024",
    "baseline_score_2025",
    "baseline_score_delta",
    "baseline_level_2024",
    "baseline_level_2025",
    "baseline_level_changed",
    "baseline_trend_2024",
    "baseline_trend_2025",
    "baseline_trend_changed",
    "calibrated_rank_2024",
    "calibrated_rank_2025",
    "calibrated_rank_change",
    "calibrated_score_2024",
    "calibrated_score_2025",
    "calibrated_score_delta",
    "calibrated_level_2024",
    "calibrated_level_2025",
    "calibrated_level_changed",
    "calibrated_trend_2024",
    "calibrated_trend_2025",
    "calibrated_trend_changed",
)

MONTHLY_FIELDS = (
    "repo",
    "year",
    "source_run_id",
    "period",
    "period_start",
    "period_end",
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
    "baseline_score",
    "baseline_level",
    "baseline_activity_score",
    "baseline_collaboration_score",
    "baseline_responsiveness_score",
    "calibrated_score",
    "calibrated_level",
    "calibrated_activity_score",
    "calibrated_collaboration_score",
    "calibrated_responsiveness_score",
)

QUALITY_FIELDS = (
    "repo",
    "year",
    "source_run_id",
    "raw_status",
    "processed_status",
    "processing_invalid",
    "processing_duplicates",
    "processing_skipped",
    "out_of_window_close_events",
    "out_of_window_merge_events",
    "period_count",
    "period_start",
    "period_end",
    "commit_records",
    "issue_records",
    "pull_request_records",
    "contributor_records",
    "release_records",
    "issue_closed_duration_sample_count",
    "pr_merged_duration_sample_count",
    "no_responsiveness_sample_period_count",
    "warnings",
)

_MONTH_PATTERN = re.compile(r"^(20\d{2})-(0[1-9]|1[0-2])$")
_RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_SENSITIVE_PATTERNS = (
    re.compile(r'(?i)"(?:reason|annotator)"\s*:'),
    re.compile(r"(?i)\b(?:GITHUB_TOKEN|API_KEY|PASSWORD)\s*=\s*\S+"),
    re.compile(r"[A-Za-z]:[\\/]+"),
    re.compile(r"-----BEGIN (?:RSA|OPENSSH|EC) PRIVATE KEY-----"),
)


class ThesisAuditError(ValueError):
    """Raised when the audit cannot read or write its required boundary."""


def audit_thesis_package(package_dir: Path, output_file: Path) -> Path:
    """Audit one generated thesis package and atomically write its audit report.

    Content problems are represented in the returned report with status=failed.
    Boundary failures, such as a missing package or existing output, raise.
    """

    package = Path(package_dir)
    target = Path(output_file)
    if not package.is_dir():
        raise ThesisAuditError("package directory does not exist")
    if target.exists():
        raise ThesisAuditError("audit output already exists")
    if _is_within(target, package):
        raise ThesisAuditError("audit output must be outside the package directory")

    checks: list[dict[str, Any]] = []
    package_data: dict[str, Any] = {
        "repository_count": 0,
        "monthly_record_count": 0,
        "quality_record_count": 0,
        "years": [],
        "files": [],
    }
    raw_texts: dict[str, str] = {}

    for name in REQUIRED_FILES:
        path = package / name
        if path.is_file():
            package_data["files"].append(name)
            try:
                raw_texts[name] = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                raw_texts[name] = ""
        else:
            _check(checks, f"file.{name}", False, "present", "missing")

    extra_files = sorted(
        item.name
        for item in package.iterdir()
        if item.is_file() and item.name not in REQUIRED_FILES
    )
    _check(
        checks,
        "package.required_files",
        set(package_data["files"]) == set(REQUIRED_FILES),
        list(REQUIRED_FILES),
        sorted(package_data["files"]),
    )
    _check(
        checks,
        "package.extra_files",
        not extra_files,
        "none",
        extra_files,
        failure_status="warning",
    )

    manifest = _load_json(package / "manifest.json", checks, "manifest")
    model_evaluation = _load_json(
        package / "model_evaluation.json", checks, "model_evaluation"
    )
    repository_rows = _load_csv(
        package / "repository_comparison.csv",
        checks,
        "repository_comparison",
        REPOSITORY_FIELDS,
    )
    monthly_rows = _load_csv(
        package / "monthly_metrics.csv",
        checks,
        "monthly_metrics",
        MONTHLY_FIELDS,
    )
    quality_rows = _load_csv(
        package / "data_quality.csv",
        checks,
        "data_quality",
        QUALITY_FIELDS,
    )

    report_text = raw_texts.get("report.md", "")
    package_id = _safe_string(manifest.get("package_id"), "unknown-package")

    _check(checks, "manifest.schema_version", manifest.get("schema_version") == 1, 1, manifest.get("schema_version"))
    _check(checks, "manifest.package_id", manifest.get("package_id") == EXPECTED_PACKAGE_ID, EXPECTED_PACKAGE_ID, package_id)
    _check(checks, "manifest.comparison_id", manifest.get("comparison_id") == EXPECTED_PACKAGE_ID, EXPECTED_PACKAGE_ID, _safe_string(manifest.get("comparison_id")))
    _check(checks, "manifest.status", manifest.get("status") == "success", "success", _safe_string(manifest.get("status")))
    _check(checks, "manifest.provisional", manifest.get("provisional") is True, True, manifest.get("provisional"))
    _check(checks, "manifest.experiment_ids", manifest.get("experiment_ids") == ["health-v1-2024", "health-v1-2025"], ["health-v1-2024", "health-v1-2025"], manifest.get("experiment_ids"))
    _check(checks, "manifest.annotation_scope", manifest.get("annotation_scope") == {"2024": False, "2025": True}, {"2024": False, "2025": True}, manifest.get("annotation_scope"))
    _check(checks, "manifest.annual_period_count", manifest.get("annual_period_count") == {"2024": 12, "2025": 12}, {"2024": 12, "2025": 12}, manifest.get("annual_period_count"))
    _check(checks, "manifest.repository_count", manifest.get("repository_count") == 5, 5, manifest.get("repository_count"))
    _check(checks, "manifest.monthly_record_count", manifest.get("monthly_record_count") == EXPECTED_MONTHLY_RECORDS, EXPECTED_MONTHLY_RECORDS, manifest.get("monthly_record_count"))
    _check(checks, "manifest.files", manifest.get("files") == list(REQUIRED_FILES), list(REQUIRED_FILES), manifest.get("files"))

    repository_state = _audit_repository_rows(repository_rows, checks)
    monthly_state = _audit_monthly_rows(monthly_rows, repository_state, checks)
    quality_state = _audit_quality_rows(quality_rows, repository_state, checks)
    _audit_cross_file_counts(
        manifest,
        repository_rows,
        monthly_rows,
        quality_rows,
        checks,
    )
    _audit_model_evaluation(model_evaluation, checks)
    required_report_phrases = ("2024", "2025", "provisional=true", "限制")
    _check(
        checks,
        "report.required_sections",
        all(phrase in report_text for phrase in required_report_phrases),
        list(required_report_phrases),
        [phrase for phrase in required_report_phrases if phrase not in report_text],
    )

    all_text = "\n".join(raw_texts.values())
    sensitive_found = any(pattern.search(all_text) for pattern in _SENSITIVE_PATTERNS)
    _check(
        checks,
        "privacy.forbidden_content",
        not sensitive_found,
        "none",
        "present" if sensitive_found else "none",
    )

    package_data.update(
        {
            "repository_count": len(repository_state["repos"]),
            "monthly_record_count": len(monthly_rows),
            "quality_record_count": len(quality_rows),
            "years": sorted(monthly_state["years"]),
            "annual_rows": dict(sorted(monthly_state["annual_counts"].items())),
            "quality_rows": dict(sorted(quality_state["annual_counts"].items())),
            "file_inventory": _file_inventory(package),
        }
    )

    failed = sum(item["status"] == "failed" for item in checks)
    warnings = sum(item["status"] == "warning" for item in checks)
    passed = sum(item["status"] == "passed" for item in checks)
    report = {
        "schema_version": 1,
        "audit_id": f"{package_id}-audit",
        "generated_at": _now(),
        "package_id": package_id,
        "status": "success" if failed == 0 else "failed",
        "provisional": True,
        "summary": {
            "check_count": len(checks),
            "passed_count": passed,
            "failed_count": failed,
            "warning_count": warnings,
        },
        "package": package_data,
        "checks": checks,
    }
    _write_atomic(target, report)
    return target


def _audit_repository_rows(
    rows: list[dict[str, str]],
    checks: list[dict[str, Any]],
) -> dict[str, Any]:
    repos = {row.get("repo", "") for row in rows}
    _check(checks, "repository.row_count", len(rows) == len(EXPECTED_REPOSITORIES), len(EXPECTED_REPOSITORIES), len(rows))
    _check(checks, "repository.unique_repositories", repos == EXPECTED_REPOSITORIES, sorted(EXPECTED_REPOSITORIES), sorted(repos))
    rank_valid = True
    delta_valid = True
    identity_valid = True
    for row in rows:
        repo = row.get("repo", "")
        for year in EXPECTED_YEARS:
            if row.get(f"source_run_id_{year}") and not _RUN_ID_PATTERN.fullmatch(row[f"source_run_id_{year}"]):
                identity_valid = False
            for model in ("baseline", "calibrated"):
                rank = _parse_int(row.get(f"{model}_rank_{year}"))
                if rank not in range(1, len(EXPECTED_REPOSITORIES) + 1):
                    rank_valid = False
            for model in ("baseline", "calibrated"):
                score_2024 = _parse_float(row.get(f"{model}_score_2024"))
                score_2025 = _parse_float(row.get(f"{model}_score_2025"))
                delta = _parse_float(row.get(f"{model}_score_delta"))
                if score_2024 is not None and score_2025 is not None:
                    if delta is None or not math.isclose(delta, score_2025 - score_2024, abs_tol=0.011):
                        delta_valid = False
        if repo not in EXPECTED_REPOSITORIES:
            identity_valid = False
    for model in ("baseline", "calibrated"):
        for year in EXPECTED_YEARS:
            ranks = [_parse_int(row.get(f"{model}_rank_{year}")) for row in rows]
            if sorted(rank for rank in ranks if rank is not None) != list(range(1, len(EXPECTED_REPOSITORIES) + 1)):
                rank_valid = False
    _check(
        checks,
        "repository.identity_fields",
        identity_valid,
        "safe repo and run identifiers",
        "valid" if identity_valid else "invalid",
    )
    _check(
        checks,
        "repository.ranks",
        rank_valid,
        "1..5 per model and year",
        "valid" if rank_valid else "invalid",
    )
    _check(
        checks,
        "repository.score_deltas",
        delta_valid,
        "2025 score - 2024 score",
        "valid" if delta_valid else "invalid",
    )
    return {"repos": repos, "rows_by_repo": {row.get("repo", ""): row for row in rows}}


def _audit_monthly_rows(
    rows: list[dict[str, str]],
    repository_state: dict[str, Any],
    checks: list[dict[str, Any]],
) -> dict[str, Any]:
    keys: list[tuple[str, int, str]] = []
    run_ids_valid = True
    period_valid = True
    for row in rows:
        repo = row.get("repo", "")
        year = _parse_int(row.get("year"))
        period = row.get("period", "")
        keys.append((repo, year or 0, period))
        if repo not in repository_state["repos"]:
            run_ids_valid = False
        if year not in EXPECTED_YEARS or not _MONTH_PATTERN.fullmatch(period) or int(period[:4]) != year:
            period_valid = False
        if year in EXPECTED_YEARS and repo in repository_state["rows_by_repo"]:
            expected_run = repository_state["rows_by_repo"][repo].get(f"source_run_id_{year}")
            if row.get("source_run_id") != expected_run:
                run_ids_valid = False
    counts = Counter((repo, year) for repo, year, _ in keys)
    duplicate_count = len(keys) - len(set(keys))
    _check(checks, "monthly.row_count", len(rows) == EXPECTED_MONTHLY_RECORDS, EXPECTED_MONTHLY_RECORDS, len(rows))
    _check(checks, "monthly.unique_keys", duplicate_count == 0, 0, duplicate_count)
    _check(
        checks,
        "monthly.period_values",
        period_valid,
        "2024/2025 YYYY-MM",
        "valid" if period_valid else "invalid",
    )
    _check(
        checks,
        "monthly.run_id_alignment",
        run_ids_valid,
        "matches repository comparison",
        "valid" if run_ids_valid else "invalid",
    )
    annual_valid = (
        set(year for _, year, _ in keys) == set(EXPECTED_YEARS)
        and all(counts[(repo, year)] == EXPECTED_PERIODS_PER_YEAR for repo in EXPECTED_REPOSITORIES for year in EXPECTED_YEARS)
    )
    _check(checks, "monthly.annual_coverage", annual_valid, "5 repositories x 2 years x 12 months", dict(sorted(counts.items())))
    return {
        "years": set(year for _, year, _ in keys),
        "annual_counts": {f"{repo}:{year}": count for (repo, year), count in sorted(counts.items())},
    }


def _audit_quality_rows(
    rows: list[dict[str, str]],
    repository_state: dict[str, Any],
    checks: list[dict[str, Any]],
) -> dict[str, Any]:
    keys: list[tuple[str, int]] = []
    values_valid = True
    for row in rows:
        repo = row.get("repo", "")
        year = _parse_int(row.get("year"))
        keys.append((repo, year or 0))
        if repo not in repository_state["repos"] or year not in EXPECTED_YEARS:
            values_valid = False
        if row.get("raw_status") != "success" or row.get("processed_status") != "success":
            values_valid = False
        if _parse_int(row.get("period_count")) != EXPECTED_PERIODS_PER_YEAR:
            values_valid = False
        if not row.get("source_run_id"):
            values_valid = False
    counts = Counter(year for _, year in keys)
    _check(checks, "quality.row_count", len(rows) == EXPECTED_QUALITY_RECORDS, EXPECTED_QUALITY_RECORDS, len(rows))
    _check(checks, "quality.unique_keys", len(keys) == len(set(keys)), "unique repo/year", len(keys) - len(set(keys)))
    _check(
        checks,
        "quality.values",
        values_valid,
        "success status and 12 periods",
        "valid" if values_valid else "invalid",
    )
    _check(checks, "quality.annual_coverage", counts == Counter({2024: 5, 2025: 5}), {str(year): 5 for year in EXPECTED_YEARS}, dict(sorted(counts.items())))
    return {"annual_counts": {str(year): count for year, count in sorted(counts.items())}}


def _audit_cross_file_counts(
    manifest: dict[str, Any],
    repository_rows: list[dict[str, str]],
    monthly_rows: list[dict[str, str]],
    quality_rows: list[dict[str, str]],
    checks: list[dict[str, Any]],
) -> None:
    _check(checks, "cross_file.repository_count", manifest.get("repository_count") == len({row.get("repo") for row in repository_rows}), len({row.get("repo") for row in repository_rows}), manifest.get("repository_count"))
    _check(checks, "cross_file.monthly_count", manifest.get("monthly_record_count") == len(monthly_rows), len(monthly_rows), manifest.get("monthly_record_count"))
    _check(checks, "cross_file.quality_count", len(quality_rows) == EXPECTED_QUALITY_RECORDS, EXPECTED_QUALITY_RECORDS, len(quality_rows))


def _audit_model_evaluation(
    payload: dict[str, Any],
    checks: list[dict[str, Any]],
) -> None:
    _check(checks, "model.schema_version", payload.get("schema_version") == 1, 1, payload.get("schema_version"))
    _check(checks, "model.provisional", payload.get("provisional") is True, True, payload.get("provisional"))
    _check(checks, "model.annotation_scope", payload.get("annotation_scope") == {"2024": False, "2025": True}, {"2024": False, "2025": True}, payload.get("annotation_scope"))
    annual = payload.get("annual_models")
    models_valid = isinstance(annual, dict) and all(
        isinstance(annual.get(str(year)), dict)
        and all(model in annual[str(year)] for model in ("baseline-v1", "calibrated-v1"))
        for year in EXPECTED_YEARS
    )
    _check(
        checks,
        "model.annual_models",
        models_valid,
        "2024/2025 baseline-v1 and calibrated-v1",
        "valid" if models_valid else "invalid",
    )
    annotation_present = isinstance(payload.get("annotation_2025"), dict)
    _check(
        checks,
        "model.annotation_2025",
        annotation_present,
        "aggregate 2025 annotation summary",
        "present" if annotation_present else "missing",
    )
    forbidden_2024 = any(_contains_key(payload, key) for key in ("annotation_2024", "accuracy_2024", "macro_f1_2024", "confusion_matrix_2024"))
    _check(
        checks,
        "model.no_2024_annotation_metrics",
        not forbidden_2024,
        "no 2024 annotation metrics",
        "present" if forbidden_2024 else "none",
    )


def _load_json(
    path: Path,
    checks: list[dict[str, Any]],
    label: str,
) -> dict[str, Any]:
    if not path.is_file():
        _check(checks, f"{label}.readable", False, "valid JSON object", "missing")
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        _check(checks, f"{label}.readable", False, "valid JSON object", "invalid")
        return {}
    valid = isinstance(payload, dict)
    _check(checks, f"{label}.readable", valid, "valid JSON object", "invalid" if not valid else "object")
    return payload if valid else {}


def _load_csv(
    path: Path,
    checks: list[dict[str, Any]],
    label: str,
    expected_fields: tuple[str, ...],
) -> list[dict[str, str]]:
    if not path.is_file():
        _check(checks, f"{label}.readable", False, "UTF-8 CSV", "missing")
        return []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = tuple(reader.fieldnames or ())
            rows = list(reader)
    except (OSError, UnicodeError, csv.Error):
        _check(checks, f"{label}.readable", False, "UTF-8 CSV", "invalid")
        return []
    _check(checks, f"{label}.header", fields == expected_fields, list(expected_fields), list(fields))
    rectangular = all(None not in row and all(value is not None for value in row.values()) for row in rows)
    _check(checks, f"{label}.rectangular", rectangular, "same column count", "invalid" if not rectangular else "valid")
    return rows


def _file_inventory(package: Path) -> list[dict[str, Any]]:
    inventory: list[dict[str, Any]] = []
    for name in REQUIRED_FILES:
        path = package / name
        if not path.is_file():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        inventory.append({"name": name, "size_bytes": path.stat().st_size, "sha256": digest})
    return inventory


def _write_atomic(target: Path, payload: dict[str, Any]) -> None:
    if target.exists():
        raise ThesisAuditError("audit output already exists")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temp_dir = Path(tempfile.mkdtemp(prefix=".thesis-audit-", dir=str(target.parent)))
    except OSError as exc:
        raise ThesisAuditError("unable to create audit output directory") from exc
    temp_file = temp_dir / target.name
    try:
        temp_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temp_file, target)
    except OSError as exc:
        raise ThesisAuditError("unable to write audit report") from exc
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _check(
    checks: list[dict[str, Any]],
    name: str,
    passed: bool,
    expected: Any,
    actual: Any,
    *,
    failure_status: str = "failed",
) -> None:
    checks.append(
        {
            "name": name,
            "status": "passed" if passed else failure_status,
            "expected": _clean_value(expected),
            "actual": _clean_value(actual),
        }
    )


def _clean_value(value: Any) -> Any:
    if isinstance(value, str):
        value = re.sub(r"[A-Za-z]:[\\/]+[^\s,;]*", "<local-path>", value)
        value = re.sub(r"(?i)(token|password|api[_-]?key)\s*[:=]\s*\S+", "<redacted>", value)
        return value[:200]
    if isinstance(value, dict):
        return {str(key): _clean_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_clean_value(item) for item in value]
    return value


def _safe_string(value: Any, default: str = "") -> str:
    return value if isinstance(value, str) else default


def _parse_int(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def _contains_key(value: Any, target: str) -> bool:
    if isinstance(value, dict):
        return target in value or any(_contains_key(item, target) for item in value.values())
    if isinstance(value, list):
        return any(_contains_key(item, target) for item in value)
    return False


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve(strict=False).relative_to(parent.resolve(strict=True))
        return True
    except (OSError, ValueError):
        return False


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
