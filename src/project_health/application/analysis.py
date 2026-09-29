"""Shared repository-analysis orchestration for local adapters."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlsplit

from project_health.ingestion.batch import (
    BatchConfig,
    BatchConfigError,
    run_batch_config,
)
from project_health.ingestion.collector import CollectionRequest
from project_health.pipeline import run_batch_pipeline


_SAFE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class AnalysisRequestError(ValueError):
    """Raised when a local analysis request is invalid."""


class AnalysisCancelled(RuntimeError):
    """Raised when an analysis is cancelled at a safe stage boundary."""


@dataclass(frozen=True)
class AnalysisPlan:
    """Validated, side-effect-free inputs for one repository analysis batch."""

    repositories: tuple[str, ...]
    since: date
    until: date
    per_page: int
    max_pages: int

    def to_batch_config(self) -> BatchConfig:
        try:
            return BatchConfig.from_mapping(
                {
                    "schema_version": 1,
                    "since": self.since.isoformat(),
                    "until": self.until.isoformat(),
                    "per_page": self.per_page,
                    "max_pages": self.max_pages,
                    "repositories": list(self.repositories),
                }
            )
        except BatchConfigError as exc:
            raise AnalysisRequestError(str(exc)) from exc

    def to_dict(self) -> dict[str, Any]:
        return {
            "repositories": list(self.repositories),
            "repository_count": len(self.repositories),
            "since": self.since.isoformat(),
            "until": self.until.isoformat(),
            "per_page": self.per_page,
            "max_pages": self.max_pages,
        }


@dataclass(frozen=True)
class AnalysisPaths:
    """Internal output roots for one local analysis invocation."""

    raw_root: Path = Path("data/raw")
    processed_root: Path = Path("data/processed")
    curated_root: Path = Path("data/curated")
    reports_root: Path = Path("data/reports/batch_pipeline")


@dataclass(frozen=True)
class AnalysisError:
    stage: str
    error_type: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "stage": self.stage,
            "type": self.error_type,
            "message": self.message,
        }


@dataclass(frozen=True)
class AnalysisItemResult:
    repo: str
    source_run_id: str | None
    status: str
    stages: tuple[tuple[str, str], ...]
    errors: tuple[AnalysisError, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "repo": self.repo,
            "source_run_id": self.source_run_id,
            "status": self.status,
            "stages": dict(self.stages),
            "errors": [error.to_dict() for error in self.errors],
        }


@dataclass(frozen=True)
class AnalysisResult:
    batch_id: str
    report_id: str
    status: str
    collection_status: str
    repository_count: int
    success_count: int
    failure_count: int
    items: tuple[AnalysisItemResult, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "report_id": self.report_id,
            "status": self.status,
            "collection_status": self.collection_status,
            "repository_count": self.repository_count,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "items": [item.to_dict() for item in self.items],
        }


def normalize_repository(value: str) -> str:
    """Normalize an ``owner/repo`` value or a canonical GitHub HTTPS URL."""

    if not isinstance(value, str) or not value.strip():
        raise AnalysisRequestError("repository must not be empty")
    candidate = value.strip()

    if "://" in candidate:
        try:
            parsed = urlsplit(candidate)
            hostname = parsed.hostname
            port = parsed.port
        except ValueError as exc:
            raise AnalysisRequestError("repository URL is invalid") from exc
        if (
            parsed.scheme.casefold() != "https"
            or hostname is None
            or hostname.casefold() != "github.com"
            or parsed.netloc.casefold() != "github.com"
            or parsed.username is not None
            or parsed.password is not None
            or port is not None
            or parsed.query
            or parsed.fragment
        ):
            raise AnalysisRequestError("repository URL must be a plain https://github.com/owner/repo URL")
        path = parsed.path.rstrip("/").lstrip("/")
        parts = path.split("/")
        if len(parts) != 2 or not all(parts):
            raise AnalysisRequestError("repository URL must identify one GitHub owner/repo")
        candidate = "/".join(parts)

    if candidate.endswith(".git"):
        candidate = candidate[:-4]

    try:
        CollectionRequest(
            repo=candidate,
            since=date(2000, 1, 1),
            until=date(2000, 1, 1),
        )
    except ValueError as exc:
        raise AnalysisRequestError(str(exc)) from exc
    return candidate


def preflight_analysis(
    repositories: str | Sequence[str],
    since: str,
    until: str,
    *,
    per_page: int = 100,
    max_pages: int = 100,
) -> AnalysisPlan:
    """Validate inputs without credentials, network access, or filesystem writes."""

    values = [repositories] if isinstance(repositories, str) else list(repositories)
    try:
        normalized = [normalize_repository(value) for value in values]
        config = BatchConfig.from_mapping(
            {
                "schema_version": 1,
                "since": since,
                "until": until,
                "per_page": per_page,
                "max_pages": max_pages,
                "repositories": normalized,
            }
        )
    except (AnalysisRequestError, BatchConfigError) as exc:
        raise AnalysisRequestError(str(exc)) from exc

    return AnalysisPlan(
        repositories=config.repositories,
        since=config.since,
        until=config.until,
        per_page=config.per_page,
        max_pages=config.max_pages,
    )


def run_analysis(
    plan: AnalysisPlan,
    *,
    paths: AnalysisPaths | None = None,
    model_config: Path | None = None,
    cancel_check: Callable[[], bool] | None = None,
    stage_callback: Callable[[str], None] | None = None,
) -> AnalysisResult:
    """Collect and process one validated batch into dashboard-ready results."""

    selected_paths = paths or AnalysisPaths()
    _check_cancelled(cancel_check)
    _emit_stage(stage_callback, "collection")
    batch_dir = run_batch_config(plan.to_batch_config(), selected_paths.raw_root)
    batch_id = batch_dir.name
    manifest_file = batch_dir / "manifest.json"
    report_file = selected_paths.reports_root / f"{batch_id}.json"
    _check_cancelled(cancel_check)
    _emit_stage(stage_callback, "pipeline")
    report_path = run_batch_pipeline(
        manifest_file,
        raw_root=selected_paths.raw_root,
        processed_root=selected_paths.processed_root,
        curated_root=selected_paths.curated_root,
        report_file=report_file,
        model_config=model_config,
    )
    manifest = _read_object(manifest_file, "batch manifest")
    report = _read_object(report_path, "pipeline report")
    return _build_result(manifest, report, report_path)


def run_existing_batch(
    batch_id: str,
    *,
    paths: AnalysisPaths | None = None,
    model_config: Path | None = None,
    cancel_check: Callable[[], bool] | None = None,
    stage_callback: Callable[[str], None] | None = None,
) -> AnalysisResult:
    """Process one known local collection batch without GitHub access."""

    if not isinstance(batch_id, str) or not _SAFE_ID_PATTERN.fullmatch(batch_id):
        raise AnalysisRequestError("batch_id is invalid")
    selected_paths = paths or AnalysisPaths()
    raw_root = selected_paths.raw_root.resolve()
    manifest_file = (
        raw_root / "batches" / batch_id / "manifest.json"
    ).resolve()
    try:
        manifest_file.relative_to(raw_root)
    except ValueError as exc:
        raise AnalysisRequestError("batch_id is invalid") from exc
    if not manifest_file.is_file():
        raise AnalysisRequestError("local batch does not exist")

    report_file = selected_paths.reports_root / f"{batch_id}.json"
    _check_cancelled(cancel_check)
    _emit_stage(stage_callback, "pipeline")
    report_path = run_batch_pipeline(
        manifest_file,
        raw_root=selected_paths.raw_root,
        processed_root=selected_paths.processed_root,
        curated_root=selected_paths.curated_root,
        report_file=report_file,
        model_config=model_config,
    )
    manifest = _read_object(manifest_file, "batch manifest")
    report = _read_object(report_path, "pipeline report")
    return _build_result(manifest, report, report_path)


def _check_cancelled(cancel_check: Callable[[], bool] | None) -> None:
    if cancel_check is not None and cancel_check():
        raise AnalysisCancelled("analysis cancelled at a safe stage boundary")


def _emit_stage(stage_callback: Callable[[str], None] | None, stage: str) -> None:
    if stage_callback is not None:
        stage_callback(stage)


def _read_object(path: Path, label: str) -> Mapping[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"unable to read {label}") from exc
    if not isinstance(payload, Mapping):
        raise RuntimeError(f"{label} must be a JSON object")
    return payload


def _build_result(
    manifest: Mapping[str, Any],
    report: Mapping[str, Any],
    report_path: Path,
) -> AnalysisResult:
    batch_id = report.get("batch_id")
    if not isinstance(batch_id, str) or manifest.get("batch_id") != batch_id:
        raise RuntimeError("analysis batch identity is invalid")

    collection_status = manifest.get("status")
    if collection_status not in {"success", "failed"}:
        raise RuntimeError("analysis collection status is invalid")

    raw_items = report.get("items")
    if not isinstance(raw_items, list):
        raise RuntimeError("analysis report items are invalid")
    items = tuple(_build_item(item) for item in raw_items)

    repository_count = _count(report, "repository_count")
    success_count = _count(report, "success_count")
    failure_count = _count(report, "failure_count")
    if repository_count != len(items) or success_count + failure_count != repository_count:
        raise RuntimeError("analysis report counts are invalid")

    report_status = report.get("status")
    if report_status not in {"success", "failed"}:
        raise RuntimeError("analysis report status is invalid")
    if report_status == "success":
        status = "success"
    elif success_count:
        status = "partial_failure"
    else:
        status = "failed"

    return AnalysisResult(
        batch_id=batch_id,
        report_id=report_path.stem,
        status=status,
        collection_status=collection_status,
        repository_count=repository_count,
        success_count=success_count,
        failure_count=failure_count,
        items=items,
    )


def _build_item(payload: Any) -> AnalysisItemResult:
    if not isinstance(payload, Mapping):
        raise RuntimeError("analysis report item is invalid")
    repo = payload.get("repo")
    status = payload.get("status")
    source_run_id = payload.get("source_run_id")
    if not isinstance(repo, str) or status not in {"success", "failed"}:
        raise RuntimeError("analysis report item identity is invalid")
    if source_run_id is not None and not isinstance(source_run_id, str):
        raise RuntimeError("analysis report item run identity is invalid")

    raw_stages = payload.get("stages")
    if not isinstance(raw_stages, Mapping) or not all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in raw_stages.items()
    ):
        raise RuntimeError("analysis report item stages are invalid")

    raw_errors = payload.get("errors")
    if not isinstance(raw_errors, list):
        raise RuntimeError("analysis report item errors are invalid")
    errors: list[AnalysisError] = []
    for error in raw_errors:
        if not isinstance(error, Mapping):
            raise RuntimeError("analysis report item error is invalid")
        stage = error.get("stage")
        error_type = error.get("type")
        message = error.get("message")
        if not all(isinstance(value, str) for value in (stage, error_type, message)):
            raise RuntimeError("analysis report item error is invalid")
        errors.append(AnalysisError(stage=stage, error_type=error_type, message=message))

    return AnalysisItemResult(
        repo=repo,
        source_run_id=source_run_id,
        status=status,
        stages=tuple((str(key), str(value)) for key, value in raw_stages.items()),
        errors=tuple(errors),
    )


def _count(payload: Mapping[str, Any], key: str) -> int:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RuntimeError(f"analysis report {key} is invalid")
    return value
