"""Shared repository-analysis orchestration for local adapters."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re
from typing import Any, TYPE_CHECKING
from urllib.parse import urlsplit

from project_health.ingestion.batch import (
    BatchConfig,
    BatchConfigError,
    run_batch_config,
)
from project_health.ingestion.collector import CollectionRequest
from project_health.pipeline import run_batch_pipeline
from project_health.platforms import DEFAULT_INSTANCES, DEFAULT_URLS, normalize_instance_url, normalize_platform_repository, validate_instance_id


if TYPE_CHECKING:
    from project_health.ingestion.github_segmented_run import SegmentedPlan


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
    platform: str = "github"
    instance_id: str = "github-com"
    instance_url: str = "https://github.com"
    reuse_source_job_id: str | None = None
    page_resume_v2: bool = False
    issue_history: bool = False
    pr_merge_history: bool = False
    resume_source_job_id: str | None = None
    segmented_plan_id: str | None = None

    def to_batch_config(self) -> BatchConfig:
        if self.platform != "github":
            raise AnalysisRequestError("platform analysis requires the platform collector")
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
        payload = {
            "repositories": list(self.repositories),
            "repository_count": len(self.repositories),
            "since": self.since.isoformat(),
            "until": self.until.isoformat(),
            "per_page": self.per_page,
            "max_pages": self.max_pages,
        }
        if self.platform != "github":
            payload.update(platform=self.platform, instance_id=self.instance_id, instance_url=self.instance_url)
        if self.reuse_source_job_id is not None:
            payload["reuse_source_job_id"] = self.reuse_source_job_id
        if self.issue_history:
            payload["issue_history"] = True
        if self.pr_merge_history:
            payload["pr_merge_history"] = True
        if self.page_resume_v2:
            payload["page_resume_v2"] = True
        if self.resume_source_job_id is not None:
            payload["resume_source_job_id"] = self.resume_source_job_id
        if self.segmented_plan_id is not None:
            payload["segmented_plan_id"] = self.segmented_plan_id
        return payload


@dataclass(frozen=True)
class AnalysisPaths:
    """Internal output roots for one local analysis invocation."""

    raw_root: Path = Path("data/raw")
    processed_root: Path = Path("data/processed")
    curated_root: Path = Path("data/curated")
    reports_root: Path = Path("data/reports/batch_pipeline")
    projection_root: Path | None = None
    mysql_monthly_config: Path | None = None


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
    repository_identity: dict[str, str] | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "repo": self.repo,
            "source_run_id": self.source_run_id,
            "status": self.status,
            "stages": dict(self.stages),
            "errors": [error.to_dict() for error in self.errors],
        }
        if self.repository_identity is not None:
            payload["repository_identity"] = dict(self.repository_identity)
        return payload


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
    platform: str = "github",
    instance_id: str | None = None,
    instance_url: str | None = None,
    reuse_source_job_id: str | None = None,
    page_resume_v2: bool = False,
    issue_history: bool = False,
    pr_merge_history: bool = False,
    resume_source_job_id: str | None = None,
    segmented_plan_id: str | None = None,
) -> AnalysisPlan:
    """Validate inputs without credentials, network access, or filesystem writes."""

    values = [repositories] if isinstance(repositories, str) else list(repositories)
    try:
        if segmented_plan_id is not None:
            if not isinstance(segmented_plan_id, str) or not re.fullmatch(r"[0-9a-f]{64}", segmented_plan_id):
                raise AnalysisRequestError("segmented plan ID is invalid")
            if (platform != "github" or len(values) != 1 or per_page != 100
                    or max_pages > 10000 or page_resume_v2 or issue_history or pr_merge_history
                    or reuse_source_job_id is not None or resume_source_job_id is not None):
                raise AnalysisRequestError("segmented collection requires one public GitHub repository and cannot be combined with other modes")
        if type(pr_merge_history) is not bool:
            raise AnalysisRequestError("PR merge history mode must be a boolean")
        if pr_merge_history and (platform != "github" or page_resume_v2):
            raise AnalysisRequestError("PR merge history only supports regular GitHub collection")
        if type(issue_history) is not bool:
            raise AnalysisRequestError("issue history mode must be a boolean")
        if issue_history and (platform != "github" or page_resume_v2):
            raise AnalysisRequestError("issue history only supports regular GitHub collection")
        if type(page_resume_v2) is not bool:
            raise AnalysisRequestError("page resume mode must be a boolean")
        if page_resume_v2 and platform != "github":
            raise AnalysisRequestError("page resume mode only supports public GitHub")
        if resume_source_job_id is not None and (
            not page_resume_v2 or reuse_source_job_id is not None
            or not isinstance(resume_source_job_id, str)
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,95}", resume_source_job_id)
        ):
            raise AnalysisRequestError("page resume source job ID is invalid")
        if page_resume_v2 and reuse_source_job_id is not None:
            raise AnalysisRequestError("page resume and resource reuse cannot be combined")
        if reuse_source_job_id is not None and (
            not isinstance(reuse_source_job_id, str)
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,95}", reuse_source_job_id)
        ):
            raise AnalysisRequestError("reuse source job ID is invalid")
        if platform not in DEFAULT_INSTANCES:
            raise AnalysisRequestError("unsupported platform")
        selected_id = validate_instance_id(instance_id or DEFAULT_INSTANCES[platform])
        selected_url = normalize_instance_url(instance_url or DEFAULT_URLS[platform])
        if platform != "gitlab" and (selected_id != DEFAULT_INSTANCES[platform] or selected_url != DEFAULT_URLS[platform]):
            raise AnalysisRequestError("selected platform instance is invalid")
        if platform == "gitlab" and selected_id == "gitlab-com" and selected_url != DEFAULT_URLS[platform]:
            raise AnalysisRequestError("built-in instance address is invalid")
        if not 1 <= len(values) <= 50:
            raise AnalysisRequestError("a batch must contain between 1 and 50 repositories")
        normalized = ([normalize_repository(value) for value in values] if platform == "github" else
                      [normalize_platform_repository(value, platform, selected_url) for value in values])
        if len({v.casefold() for v in normalized}) != len(normalized):
            raise AnalysisRequestError("duplicate repository")
        config = BatchConfig.from_mapping(
            {
                "schema_version": 1,
                "since": since,
                "until": until,
                "per_page": per_page,
                "max_pages": max_pages,
                "repositories": normalized if platform == "github" else [f"validation/repository{i}" for i in range(len(normalized))],
            }
        )
    except (ValueError, TypeError) as exc:
        raise AnalysisRequestError(str(exc)) from exc

    return AnalysisPlan(
        repositories=tuple(normalized),
        since=config.since,
        until=config.until,
        per_page=config.per_page,
        max_pages=config.max_pages,
        platform=platform, instance_id=selected_id, instance_url=selected_url,
        reuse_source_job_id=reuse_source_job_id,
        page_resume_v2=page_resume_v2, issue_history=issue_history, pr_merge_history=pr_merge_history, resume_source_job_id=resume_source_job_id,
        segmented_plan_id=segmented_plan_id,
    )


def run_analysis(
    plan: AnalysisPlan,
    *,
    paths: AnalysisPaths | None = None,
    model_config: Path | None = None,
    cancel_check: Callable[[], bool] | None = None,
    stage_callback: Callable[[str], None] | None = None,
    token: str | None = None,
    reuse_source_runs: Mapping[str, Path] | None = None,
    resume_source_runs: Mapping[str, Path | None] | None = None,
    batch_created: Callable[[str], None] | None = None,
    run_registered: Callable[[str, str], None] | None = None,
    segmented_plan: SegmentedPlan | None = None,
) -> AnalysisResult:
    """Collect and process one validated batch into dashboard-ready results."""

    selected_paths = paths or AnalysisPaths()
    _check_cancelled(cancel_check)
    _emit_stage(stage_callback, "collection")
    if plan.segmented_plan_id is not None:
        from .github_segmented_batch import collect_github_segmented_batch, segmented_plan_id
        from project_health.ingestion.github_segmented_run import SegmentedPlan
        validated = preflight_analysis(
            plan.repositories, plan.since.isoformat(), plan.until.isoformat(),
            per_page=plan.per_page, max_pages=plan.max_pages, platform=plan.platform,
            instance_id=plan.instance_id, instance_url=plan.instance_url,
            reuse_source_job_id=plan.reuse_source_job_id, page_resume_v2=plan.page_resume_v2,
            issue_history=plan.issue_history, pr_merge_history=plan.pr_merge_history,
            resume_source_job_id=plan.resume_source_job_id, segmented_plan_id=plan.segmented_plan_id,
        )
        if (not isinstance(segmented_plan, SegmentedPlan) or token is not None
                or reuse_source_runs is not None or resume_source_runs is not None
                or batch_created is not None or run_registered is not None):
            raise AnalysisRequestError("segmented collection requires anonymous access and a validated plan")
        request = CollectionRequest(repo=validated.repositories[0], since=validated.since, until=validated.until,
                                    per_page=validated.per_page, max_pages=validated.max_pages)
        if (segmented_plan_id(segmented_plan) != plan.segmented_plan_id
                or segmented_plan.identity.get("path") != request.repo
                or segmented_plan.window_start != request.window_start.isoformat(timespec="seconds").replace("+00:00", "Z")
                or segmented_plan.window_end_exclusive != request.window_end.isoformat(timespec="seconds").replace("+00:00", "Z")):
            raise AnalysisRequestError("segmented plan does not match analysis request")
        batch_dir = collect_github_segmented_batch(plan, segmented_plan, selected_paths.raw_root,
                                                   cancel_check=cancel_check)
    elif segmented_plan is not None:
        raise AnalysisRequestError("segmented plan requires segmented collection mode")
    elif plan.page_resume_v2:
        if token is not None or reuse_source_runs is not None:
            raise AnalysisRequestError("public page mode requires anonymous access")
        from .github_page_batch import collect_github_page_batch
        batch_dir = collect_github_page_batch(plan, selected_paths.raw_root, cancel_check=cancel_check,
                                              resume_source_runs=resume_source_runs, batch_created=batch_created,
                                              run_registered=run_registered)
    elif plan.platform == "github":
        kwargs = {"token": token} if token is not None else {}
        if plan.issue_history:
            kwargs["issue_history"] = True
        if plan.pr_merge_history:
            kwargs["pr_merge_history"] = True
        if reuse_source_runs:
            kwargs["reuse_source_runs"] = reuse_source_runs
        if cancel_check is not None:
            kwargs["cancel_check"] = cancel_check
        batch_dir = run_batch_config(plan.to_batch_config(), selected_paths.raw_root, **kwargs)
    else:
        from .platform_analysis import collect_platform_batch
        batch_dir = collect_platform_batch(plan, selected_paths.raw_root, token=token, cancel_check=cancel_check,
                                           **({"reuse_source_runs": reuse_source_runs} if reuse_source_runs else {}))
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
        **({"projection_root": selected_paths.projection_root} if selected_paths.projection_root is not None else {}),
        **({"mysql_monthly_config": selected_paths.mysql_monthly_config} if selected_paths.mysql_monthly_config is not None else {}),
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
        **({"projection_root": selected_paths.projection_root} if selected_paths.projection_root is not None else {}),
        **({"mysql_monthly_config": selected_paths.mysql_monthly_config} if selected_paths.mysql_monthly_config is not None else {}),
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
    if collection_status not in {"success", "partial_failure", "failed"}:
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
    if report_status not in {"success", "partial_failure", "failed"}:
        raise RuntimeError("analysis report status is invalid")
    if report_status == "success":
        status = "success"
    elif success_count or any(item.status == "partial_failure" for item in items):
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
    if not isinstance(repo, str) or status not in {"success", "partial_failure", "failed"}:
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
        repository_identity=payload.get("repository_identity"),
    )


def _count(payload: Mapping[str, Any], key: str) -> int:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RuntimeError(f"analysis report {key} is invalid")
    return value
