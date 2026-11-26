"""Protected local control routes for the optional application workspace."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import secrets
import stat
import threading
import time
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, model_validator

from project_health import __version__
from project_health.api import curated
from project_health.application import (
    AnalysisPlan,
    AnalysisPaths,
    AnalysisRequestError,
    JOB_STATUSES,
    RETRYABLE_JOB_STATUSES,
    JobNotFoundError,
    JobRecord,
    JobStateError,
    JobStoreError,
    RunnerBusyError,
    SerialJobRunner,
    preflight_analysis,
)
from project_health.api import data_access
from project_health.application.curated_import import (
    CuratedImportError,
    CuratedImportService,
    validate_workspace_paths as _validate_workspace_paths,
)
from project_health.application.jobs import WorkspaceOperationLock
from project_health.application.curated_archive_workflow import CuratedArchiveWorkflow
from project_health.application.curated_backup import CuratedBackupError, MAX_RUNS
from project_health.application.curated_restore import CuratedRestoreError
from project_health.build_identity import get_build_identity
from project_health.application.platform_registry import PlatformRegistry
from project_health.platforms import DEFAULT_INSTANCES, validate_repository_identity


SESSION_HEADER = "X-Project-Health-Session"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
JobStatus = Literal[
    "queued",
    "running",
    "success",
    "partial_failure",
    "failed",
    "interrupted",
    "cancelled",
]


class AnalysisRequestBody(BaseModel):
    """Strict, path-free inputs accepted by the local analysis control API."""

    model_config = ConfigDict(extra="forbid", strict=True)

    repositories: Annotated[
        list[StrictStr],
        Field(min_length=1, max_length=50),
    ]
    since: Annotated[StrictStr, Field(min_length=10, max_length=10)]
    until: Annotated[StrictStr, Field(min_length=10, max_length=10)]
    per_page: Annotated[int, Field(ge=1, le=100)] = 100
    max_pages: Annotated[int, Field(ge=1, le=1000)] = 100
    platform: Literal["github", "gitee", "gitlab"] = "github"
    instance_id: Annotated[StrictStr, Field(min_length=1, max_length=64)] | None = None
    page_resume_v2: StrictBool = False
    issue_history: StrictBool = False
    pr_merge_history: StrictBool = False

    def to_plan(self, instance_url: str | None = None) -> AnalysisPlan:
        return preflight_analysis(
            self.repositories,
            self.since,
            self.until,
            per_page=self.per_page,
            max_pages=self.max_pages,
            platform=self.platform, instance_id=self.instance_id, instance_url=instance_url,
            page_resume_v2=self.page_resume_v2, issue_history=self.issue_history, pr_merge_history=self.pr_merge_history,
        )


class CredentialRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    platform: Literal["github", "gitee", "gitlab"]
    instance_id: Annotated[StrictStr, Field(min_length=1, max_length=64)]
    token: Annotated[StrictStr, Field(max_length=4096)]


class InstanceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: Annotated[StrictStr, Field(min_length=1, max_length=100)]
    base_url: Annotated[StrictStr, Field(min_length=8, max_length=512)]


class CuratedPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    selection_id: Annotated[StrictStr, Field(min_length=24, max_length=128)]


class RetryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    reuse_complete_resources: bool = False
    resume_commit_pages: bool = False


class CuratedImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    preview_id: Annotated[StrictStr, Field(min_length=24, max_length=128)]


class ArchiveRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    schema_version: Annotated[StrictInt, Field(ge=1, le=2)]
    repo: Annotated[StrictStr, Field(min_length=1, max_length=1024)]
    source_run_id: Annotated[StrictStr, Field(min_length=1, max_length=128)]
    repository_identity: dict[str, StrictStr] | None = None

    @model_validator(mode="after")
    def check_identity(self):
        if self.schema_version == 1:
            if "repository_identity" in self.model_fields_set:
                raise ValueError("v1 selection cannot carry a v2 identity")
        else:
            identity = validate_repository_identity(self.repository_identity)
            if identity["platform"] not in {"github", "gitee", "gitlab"} or identity["path"] != self.repo:
                raise ValueError("repository identity does not match this run")
        return self


class ArchiveBackupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    selections: Annotated[list[ArchiveRunRequest], Field(min_length=1, max_length=MAX_RUNS)]


class WorkspaceBusyError(RuntimeError):
    """The selected workspace has pending/running work or an active mutation."""


class InvalidWorkspaceSelection(RuntimeError):
    """A native workspace ticket is missing, expired, or belongs to another window."""


class PreflightResponse(BaseModel):
    status: Literal["ready", "blocked"]
    network_checked: Literal[False] = False
    credential_configured: bool
    plan: dict[str, object]


class JobResponse(BaseModel):
    schema_version: Literal[1] = 1
    job_id: str
    status: JobStatus
    created_at: str
    updated_at: str
    started_at: str | None
    completed_at: str | None
    retry_of: str | None
    current_stage: str
    cancel_requested: bool
    request: dict[str, object]
    result: dict[str, object] | None
    error: dict[str, str] | None
    collection_batch_id: str | None = None


class JobListResponse(BaseModel):
    items: list[JobResponse]
    total: int
    offset: int
    limit: int


@dataclass
class ControlRuntime:
    """In-memory authority and runner adapter for one local app session."""

    runner: SerialJobRunner
    session_token: str = field(repr=False)
    allowed_hosts: frozenset[str]
    allowed_origins: frozenset[str]
    workspace_root: Path | None = field(default=None, repr=False)
    _activation_lock: threading.RLock = field(
        default_factory=threading.RLock,
        init=False,
        repr=False,
    )
    _stopping: bool = field(default=False, init=False, repr=False)
    _curated_sources: dict[str, tuple[Path, float]] = field(
        default_factory=dict, init=False, repr=False
    )
    _workspace_selections: dict[str, tuple[Path, str, float]] = field(
        default_factory=dict, init=False, repr=False
    )
    _curated_service: CuratedImportService | None = field(
        default=None, init=False, repr=False
    )
    _archive_service: CuratedArchiveWorkflow | None = field(
        default=None, init=False, repr=False
    )
    _activation_operation_lock: WorkspaceOperationLock | None = field(
        default=None, init=False, repr=False
    )
    platforms: PlatformRegistry = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.session_token, str) or len(self.session_token) < 32:
            raise ValueError("control session token must contain at least 32 characters")
        self.allowed_hosts = frozenset(
            _normalize_host(value) for value in self.allowed_hosts
        )
        self.allowed_origins = frozenset(
            _normalize_origin(value) for value in self.allowed_origins
        )
        if not self.allowed_hosts or not self.allowed_origins:
            raise ValueError("control host and origin allowlists must not be empty")
        if self.workspace_root is None:
            paths = getattr(self.runner, "paths", None)
            curated_root = getattr(paths, "curated_root", None)
            if curated_root is not None:
                configured_curated = Path(curated_root)
                if (
                    configured_curated.is_absolute()
                    and configured_curated.name == "curated"
                    and configured_curated.parent.name == "data"
                ):
                    # Compatibility for manually assembled runtimes. The local
                    # launcher always supplies the configured workspace root.
                    self.workspace_root = configured_curated.parent.parent
        if self.workspace_root is not None:
            self.workspace_root = Path(self.workspace_root).resolve()
        self.platforms = PlatformRegistry(self.workspace_root)
        self.runner.credential_provider = self.credential_for_plan

    def credential_for_plan(self, plan: AnalysisPlan) -> str | None:
        self.platforms.check_plan(plan)
        return self.platforms.token(plan.platform, plan.instance_id)

    def configure_instance(self, instance_id: str, payload: InstanceRequest | None) -> dict[str, object]:
        with self._activation_lock:
            self._ensure_mutations_enabled()
            self.ensure_workspace_paths_safe()
            with self.runner.store.workspace_operation_lock(blocking=False):
                active = [r for r in self.runner.store.list() if r.status in {"queued", "running"}
                          and r.plan.platform == "gitlab" and r.plan.instance_id == instance_id]
                if active:
                    old = self.platforms.get("gitlab", instance_id)
                    from project_health.platforms import normalize_instance_url
                    if payload is None or normalize_instance_url(payload.base_url) != old["base_url"]:
                        raise ValueError("instance has queued or running tasks; its address cannot change")
                if payload is None:
                    self.platforms.delete(instance_id)
                    return {"instance_id": instance_id, "deleted": True}
                return self.platforms.save(instance_id, payload.name, payload.base_url)

    @classmethod
    def create(
        cls,
        runner: SerialJobRunner,
        *,
        allowed_hosts: frozenset[str],
        allowed_origins: frozenset[str],
        workspace_root: Path | None = None,
    ) -> "ControlRuntime":
        """Create one runtime with a cryptographically random session token."""

        return cls(
            runner=runner,
            session_token=secrets.token_urlsafe(32),
            allowed_hosts=allowed_hosts,
            allowed_origins=allowed_origins,
            workspace_root=workspace_root,
        )

    @property
    def credential_configured(self) -> bool:
        return bool(self.platforms.token("github"))

    def ensure_runner_started(self) -> None:
        """Start the worker only after an authenticated explicit run action."""

        with self._activation_lock:
            if self._stopping:
                raise RunnerBusyError("local job runner is stopping")
            self.ensure_workspace_paths_safe()
            if not self.runner.is_running:
                self.runner.start()

    def submit_job(self, plan: AnalysisPlan) -> JobRecord:
        """Keep activation and the persisted enqueue in one local critical section."""

        with self._activation_lock:
            self._ensure_mutations_enabled()
            self.ensure_workspace_paths_safe()
            self.platforms.check_plan(plan)
            if not self.runner.is_running:
                self.runner.start()
            return self.runner.submit(plan)

    def retry_job(self, job_id: str, *, reuse_complete_resources: bool = False, resume_commit_pages: bool = False) -> JobRecord:
        with self._activation_lock:
            self._ensure_mutations_enabled()
            self.ensure_workspace_paths_safe()
            original = self.runner.store.get(job_id)
            if original.status not in RETRYABLE_JOB_STATUSES:
                raise JobStateError("job is not retryable")
            _ensure_platform_backend(original.plan)
            if original.plan.segmented_plan_id is not None and (reuse_complete_resources or resume_commit_pages):
                raise JobStateError("segmented jobs do not support resource reuse or page resume")
            try:
                self.platforms.check_plan(original.plan)
                if (not original.plan.page_resume_v2 and original.plan.segmented_plan_id is None
                        and not self.credential_for_plan(original.plan)):
                    raise JobStateError("platform credential is not configured")
            except ValueError as exc:
                raise JobStateError(str(exc)) from exc
            if not self.runner.is_running:
                self.runner.start()
            if resume_commit_pages:
                return self.runner.retry(job_id, resume_commit_pages=True,
                                         reuse_complete_resources=reuse_complete_resources)
            if reuse_complete_resources:
                return self.runner.retry(job_id, reuse_complete_resources=True)
            return self.runner.retry(job_id)

    def register_curated_source(self, path: str | Path, window_key: str | None = None) -> str:
        """Store a native-selected source directory behind a one-use opaque id."""

        del window_key  # REST consumption is protected by the same app-session authority.
        try:
            source = _selected_directory(path)
        except InvalidWorkspaceSelection as exc:
            raise CuratedImportError(
                "invalid_source", "所选目录不可读取", status_code=422
            ) from exc
        with self._activation_lock:
            self._ensure_mutations_enabled()
            self._purge_selections()
            selection_id = secrets.token_urlsafe(24)
            self._curated_sources[selection_id] = (source, time.monotonic() + 10 * 60)
            return selection_id

    def preview_curated_source(self, selection_id: str) -> dict[str, object]:
        with self._activation_lock:
            self._purge_selections()
            selected = self._curated_sources.pop(selection_id, None)
        if selected is None:
            raise CuratedImportError(
                "selection_not_found", "目录选择已过期或不存在", status_code=404
            )
        return self._curated_import_service().preview(selected[0])

    def commit_curated_import(self, preview_id: str) -> dict[str, object]:
        with self._activation_lock:
            self._ensure_mutations_enabled()
            return self._curated_import_service().commit(preview_id)

    def prepare_archive_backup(self, selections: list[dict[str, object]]) -> dict[str, object]:
        with self._activation_lock:
            self._ensure_mutations_enabled()
            self.ensure_workspace_paths_safe()
            return self._archive_workflow().prepare_backup(selections)

    def take_archive_backup(self, backup_id: str) -> bytes:
        """Native-only binary consumption; never exposed as an HTTP download."""
        with self._activation_lock:
            self._ensure_mutations_enabled()
            self.ensure_workspace_paths_safe()
            return self._archive_workflow().take_backup(backup_id)

    def register_archive_source(self, path: str | Path) -> dict[str, object]:
        """Native-only path registration; public callers receive an opaque ticket."""
        with self._activation_lock:
            self._ensure_mutations_enabled()
            self.ensure_workspace_paths_safe()
            return self._archive_workflow().register_source(Path(path))

    def preview_archive_restore(self, selection_id: str) -> dict[str, object]:
        with self._activation_lock:
            self._ensure_mutations_enabled()
            self.ensure_workspace_paths_safe()
            return self._archive_workflow().preview_restore(selection_id)

    def commit_archive_restore(self, preview_id: str) -> dict[str, object]:
        with self._activation_lock:
            self._ensure_mutations_enabled()
            self.ensure_workspace_paths_safe()
            return self._archive_workflow().commit_restore(preview_id)

    def cancel_archive_restore(self, preview_id: str) -> dict[str, str]:
        # Commit holds the activation lock. Cancellation must reach its event
        # without waiting for that lock or starting a different workflow.
        service = self._archive_service
        return service.discard_restore(preview_id) if service is not None else {"status": "discarded"}

    def register_workspace_selection(self, path: str | Path, window_key: str) -> str:
        """Bind a native-selected workspace root to the owning desktop window."""

        selected_root = _selected_directory(path)
        if not isinstance(window_key, str) or not window_key or len(window_key) > 128:
            raise InvalidWorkspaceSelection("workspace selection is invalid")
        with self._activation_lock:
            self._ensure_mutations_enabled()
            self._purge_selections()
            selection_id = secrets.token_urlsafe(24)
            self._workspace_selections[selection_id] = (
                selected_root,
                window_key,
                time.monotonic() + 10 * 60,
            )
            return selection_id

    def activate_workspace_if_idle(self, selection_id: str, window_key: str) -> Path:
        """Gate new writes and reserve shutdown only if no queued/running task exists."""

        with self._activation_lock:
            self._ensure_mutations_enabled()
            self.ensure_workspace_paths_safe()
            self._purge_selections()
            ticket = self._workspace_selections.get(selection_id)
            if ticket is None or ticket[1] != window_key:
                raise InvalidWorkspaceSelection("workspace selection is invalid")
            operation_lock = self.runner.store.workspace_operation_lock(blocking=False)
            try:
                operation_lock.acquire()
            except (OSError, BlockingIOError) as exc:
                raise WorkspaceBusyError("workspace is busy") from exc
            try:
                records = self.runner.store.list()
                if any(record.status in {"queued", "running"} for record in records):
                    raise WorkspaceBusyError("workspace has pending tasks")
                self._workspace_selections.pop(selection_id, None)
                self._stopping = True
                self._activation_operation_lock = operation_lock
                return ticket[0]
            except BaseException:
                operation_lock.release()
                raise

    def stop(self) -> None:
        archive_service = self._archive_service
        try:
            if archive_service is not None:
                archive_service.close()
        finally:
            with self._activation_lock:
                self._stopping = True
                activation_lock = self._activation_operation_lock
                self._activation_operation_lock = None
                if activation_lock is not None and self.runner.is_running:
                    self.runner.stop(wait=False, timeout=None)
                if activation_lock is not None:
                    activation_lock.release()
                if self.runner.is_running:
                    self.runner.stop(wait=True, timeout=None)

    def _ensure_mutations_enabled(self) -> None:
        if self._stopping:
            raise RunnerBusyError("local job runner is stopping")

    def _purge_selections(self) -> None:
        now = time.monotonic()
        for selection_id, value in list(self._curated_sources.items()):
            if value[1] <= now:
                self._curated_sources.pop(selection_id, None)
        for selection_id, value in list(self._workspace_selections.items()):
            if value[2] <= now:
                self._workspace_selections.pop(selection_id, None)

    def _curated_import_service(self) -> CuratedImportService:
        with self._activation_lock:
            if self._curated_service is None:
                if self.workspace_root is None:
                    raise CuratedImportError(
                        "workspace_unavailable", "当前工作区不可用", status_code=503
                    )
                self._curated_service = CuratedImportService(
                    self.workspace_root,
                    query_backend=data_access.get_backend,
                )
            return self._curated_service

    def _archive_workflow(self) -> CuratedArchiveWorkflow:
        with self._activation_lock:
            if self._archive_service is None:
                self.ensure_workspace_paths_safe()
                self._archive_service = CuratedArchiveWorkflow(
                    self.workspace_root, import_service=self._curated_import_service()
                )
            return self._archive_service

    def workspace_status(self, runs: list[dict[str, object]]) -> dict[str, object]:
        self.ensure_workspace_paths_safe()
        return self._curated_import_service().workspace_status(
            runs,
            job_store=self.runner.store,
            runner_worker_active=self.runner.is_running,
        )

    def ensure_workspace_paths_safe(self) -> None:
        if self.workspace_root is None:
            raise CuratedImportError(
                "workspace_unavailable", "当前工作区不可用", status_code=503
            )
        expected_jobs = self.workspace_root / "data" / "runtime" / "jobs"
        try:
            configured_jobs = Path(self.runner.store.root)
        except (AttributeError, TypeError, ValueError) as exc:
            raise CuratedImportError(
                "workspace_unavailable", "当前工作区任务状态不可用", status_code=503
            ) from exc
        if os.path.normcase(os.path.abspath(configured_jobs)) != os.path.normcase(
            os.path.abspath(expected_jobs)
        ):
            raise CuratedImportError(
                "workspace_unavailable", "当前工作区任务状态不可用", status_code=503
            )
        _validate_workspace_paths(self.workspace_root)


def create_control_router(runtime: ControlRuntime) -> APIRouter:
    """Build control routes bound to one non-persistent session authority."""

    def authorize_control_request(
        request: Request,
        session_token: Annotated[
            str | None,
            Header(alias=SESSION_HEADER),
        ] = None,
    ) -> None:
        hosts = request.headers.getlist("host")
        if len(hosts) != 1:
            raise _rejected_request()
        try:
            request_host = _normalize_host(hosts[0])
        except ValueError as exc:
            raise _rejected_request() from exc
        if request_host not in runtime.allowed_hosts:
            raise _rejected_request()

        origins = request.headers.getlist("origin")
        if len(origins) > 1:
            raise _rejected_request()
        if origins:
            try:
                request_origin = _normalize_origin(origins[0])
            except ValueError as exc:
                raise _rejected_request() from exc
            if request_origin not in runtime.allowed_origins:
                raise _rejected_request()
        elif request.method not in {"GET", "HEAD"}:
            raise _rejected_request()

        session_tokens = request.headers.getlist(SESSION_HEADER)
        if (
            len(session_tokens) != 1
            or session_token is None
            or session_token != session_tokens[0]
            or not secrets.compare_digest(session_token, runtime.session_token)
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "code": "invalid_session",
                    "message": "control session is missing or invalid",
                },
            )

    router = APIRouter(
        prefix="/api/v1/control",
        tags=["control"],
        dependencies=[Depends(authorize_control_request)],
    )

    from .proposal_batch import create_proposal_batch_router
    router.include_router(create_proposal_batch_router(runtime))
    from .proposal_fixed_trend import create_proposal_fixed_trend_router
    router.include_router(create_proposal_fixed_trend_router(runtime))

    @router.get("/capabilities", response_model=dict[str, object])
    def capabilities() -> dict[str, object]:
        paths = getattr(runtime.runner, "paths", AnalysisPaths())
        build_identity = get_build_identity()
        return {
            "app_version": __version__,
            "build_identity": build_identity,
            "control_enabled": True,
            "credential_configured": runtime.credential_configured,
            "network_checked": False,
            "runner_active": runtime.runner.is_running,
            "execution": "serial",
            "actions": [
                "preflight",
                "create_job",
                "list_jobs",
                "show_job",
                "retry_job",
                "cancel_job",
                "workspace_status",
                "preview_curated_import",
                "commit_curated_import",
                "prepare_archive_backup",
                "preview_archive_restore",
                "commit_archive_restore",
                "cancel_archive_restore",
            ],
            "limits": {
                "repository_count": 50,
                "per_page": 100,
                "max_pages": 1000,
            },
            "directories": {
                "job_state": _directory_available(runtime.runner.store.root),
                "raw": _directory_available(paths.raw_root),
                "processed": _directory_available(paths.processed_root),
                "curated": _directory_available(paths.curated_root),
                "reports": _directory_available(paths.reports_root),
            },
        }

    @router.get("/platforms")
    def platforms() -> dict[str, object]:
        try:
            runtime.ensure_workspace_paths_safe()
            return runtime.platforms.public_settings()
        except ValueError as exc:
            raise HTTPException(409, detail={"code": "invalid_instance", "message": str(exc)}) from exc
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc

    @router.put("/credentials")
    def credentials(payload: CredentialRequest) -> dict[str, object]:
        try:
            with runtime._activation_lock:
                runtime._ensure_mutations_enabled()
                return runtime.platforms.set_token(payload.platform, payload.instance_id, payload.token)
        except ValueError as exc:
            raise HTTPException(422, detail={"code": "invalid_credential", "message": str(exc)}) from exc
        except RunnerBusyError as exc:
            raise _runner_busy() from exc

    @router.put("/instances/{instance_id}")
    def save_instance(instance_id: str, payload: InstanceRequest) -> dict[str, object]:
        try:
            return runtime.configure_instance(instance_id, payload)
        except (ValueError, OSError) as exc:
            raise HTTPException(409, detail={"code": "instance_configuration_rejected", "message": "实例配置无效、不可保存或依赖任务仍在排队/运行"}) from exc
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc
        except JobStoreError as exc:
            raise _storage_unavailable() from exc
        except RunnerBusyError as exc:
            raise _runner_busy() from exc

    @router.delete("/instances/{instance_id}")
    def delete_instance(instance_id: str) -> dict[str, object]:
        try:
            return runtime.configure_instance(instance_id, None)
        except (ValueError, OSError) as exc:
            raise HTTPException(409, detail={"code": "instance_configuration_rejected", "message": "实例不可删除或依赖任务仍在排队/运行"}) from exc
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc
        except JobStoreError as exc:
            raise _storage_unavailable() from exc
        except RunnerBusyError as exc:
            raise _runner_busy() from exc

    def read_workspace_runs() -> list[dict[str, object]]:
        from .platform_curated import list_platform_runs

        runtime.ensure_workspace_paths_safe()
        return [*data_access.list_runs(), *list_platform_runs()]

    def platform_limitations() -> list[str]:
        return ([] if data_access.get_backend() == "files" else
                ["Gitee / GitLab schema v2 results require the files backend; MySQL is not supported"])

    @router.get("/runs")
    def protected_runs() -> dict[str, object]:
        try:
            return {"items": read_workspace_runs(),
                    "platform_limitations": platform_limitations()}
        except curated.CuratedDataError as exc:
            raise HTTPException(exc.status_code, detail=exc.detail) from exc
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc

    @router.get("/library", response_model=dict[str, object])
    def library_bootstrap() -> dict[str, object]:
        """Read the guarded workspace identity and strict run list once."""
        try:
            runs = read_workspace_runs()
            return {"schema_version": 1, "workspace_status": runtime.workspace_status(runs),
                    "items": runs, "platform_results_included": True,
                    "platform_limitations": platform_limitations()}
        except curated.CuratedDataError as exc:
            raise HTTPException(exc.status_code, detail=exc.detail) from exc
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc

    def detail_handler(kind: str):
        def read_detail(repository_id: str, run_id: str, start_period: str | None = None,
                        end_period: str | None = None, model: str = "baseline-v1",
                        rule_version: str = "activity-alert-v1") -> dict[str, object]:
            from .platform_curated import get_platform_detail
            try:
                runtime.ensure_workspace_paths_safe()
                if kind == "activity-alerts":
                    from .activity_alerts import get_activity_alerts_detail
                    return get_activity_alerts_detail(run_id, repository_id=repository_id,
                        start_period=start_period, end_period=end_period, rule_version=rule_version)
                return get_platform_detail(repository_id, run_id, kind, start_period, end_period, model)
            except curated.CuratedDataError as exc:
                raise HTTPException(exc.status_code, detail=exc.detail) from exc
            except CuratedImportError as exc:
                raise _curated_import_http_error(exc) from exc
        return read_detail

    for detail_kind in ("summary", "metrics", "health", "coverage", "health-explanation",
                        "contributor-structure", "activity-alerts"):
        router.add_api_route("/repositories/{repository_id}/runs/{run_id}/" + detail_kind,
                             detail_handler(detail_kind), methods=["GET"], name="platform_" + detail_kind)

    @router.get("/projects/{owner}/{repo}/runs/{run_id}/contributor-structure")
    def read_legacy_contributor_structure(owner: str, repo: str, run_id: str) -> dict[str, object]:
        try:
            runtime.ensure_workspace_paths_safe()
            return curated.get_contributor_structure(owner, repo, run_id)
        except curated.CuratedDataError as exc:
            raise HTTPException(exc.status_code, detail=exc.detail) from exc

    @router.get("/workspace", response_model=dict[str, object])
    def workspace_status() -> dict[str, object]:
        try:
            return runtime.workspace_status(read_workspace_runs())
        except curated.CuratedDataError as exc:
            raise _workspace_unavailable() from exc
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc

    @router.post("/curated/previews", response_model=dict[str, object])
    def curated_preview(payload: CuratedPreviewRequest) -> dict[str, object]:
        try:
            return runtime.preview_curated_source(payload.selection_id)
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc

    @router.post("/curated/imports", response_model=dict[str, object])
    def curated_import(payload: CuratedImportRequest) -> dict[str, object]:
        try:
            return runtime.commit_curated_import(payload.preview_id)
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc

    @router.post("/archives/backups")
    def archive_backup(payload: ArchiveBackupRequest) -> dict[str, object]:
        try:
            selections = [item.model_dump(exclude_unset=True) for item in payload.selections]
            return runtime.prepare_archive_backup(selections)
        except (CuratedBackupError, CuratedRestoreError, CuratedImportError) as exc:
            raise _curated_import_http_error(exc) from exc
        except RunnerBusyError as exc:
            raise _runner_busy() from exc

    @router.post("/archives/restore/preview")
    def archive_restore_preview(payload: CuratedPreviewRequest) -> dict[str, object]:
        try:
            return runtime.preview_archive_restore(payload.selection_id)
        except (CuratedRestoreError, CuratedImportError) as exc:
            raise _curated_import_http_error(exc) from exc
        except RunnerBusyError as exc:
            raise _runner_busy() from exc

    @router.post("/archives/restore/commit")
    def archive_restore_commit(payload: CuratedImportRequest) -> dict[str, object]:
        try:
            return runtime.commit_archive_restore(payload.preview_id)
        except (CuratedRestoreError, CuratedImportError) as exc:
            raise _curated_import_http_error(exc) from exc
        except RunnerBusyError as exc:
            raise _runner_busy() from exc

    @router.post("/archives/restore/cancel")
    def archive_restore_cancel(payload: CuratedImportRequest) -> dict[str, str]:
        try:
            return runtime.cancel_archive_restore(payload.preview_id)
        except CuratedRestoreError as exc:
            raise _curated_import_http_error(exc) from exc

    @router.post("/preflight", response_model=PreflightResponse)
    def preflight(payload: AnalysisRequestBody) -> PreflightResponse:
        plan = _plan_from_payload(payload, runtime)
        _ensure_platform_backend(plan)
        credential_configured = bool(runtime.credential_for_plan(plan)) if not plan.page_resume_v2 else False
        return PreflightResponse(
            status="ready" if credential_configured or plan.page_resume_v2 else "blocked",
            credential_configured=credential_configured,
            plan=plan.to_dict(),
        )

    @router.post(
        "/jobs",
        response_model=JobResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_job(payload: AnalysisRequestBody) -> JobResponse:
        plan = _plan_from_payload(payload, runtime)
        _ensure_platform_backend(plan)
        if not plan.page_resume_v2 and not runtime.credential_for_plan(plan):
            raise _credential_missing()
        try:
            record = runtime.submit_job(plan)
        except RunnerBusyError as exc:
            raise _runner_busy() from exc
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc
        except JobStoreError as exc:
            raise _storage_unavailable() from exc
        return _job_response(record)

    @router.get("/jobs", response_model=JobListResponse)
    def list_jobs(
        status_filter: Annotated[JobStatus | None, Query(alias="status")] = None,
        offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        order: Annotated[Literal["asc", "desc"], Query()] = "asc",
    ) -> JobListResponse:
        try:
            runtime.ensure_workspace_paths_safe()
            records = runtime.runner.store.list(status=status_filter)
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc
        except (JobStateError, JobStoreError) as exc:
            raise _storage_unavailable() from exc
        total = len(records)
        if order == "desc":
            records = list(reversed(records))
        return JobListResponse(
            items=[_job_response(record) for record in records[offset : offset + limit]],
            total=total,
            offset=offset,
            limit=limit,
        )

    @router.get("/jobs/{job_id}", response_model=JobResponse)
    def show_job(job_id: str) -> JobResponse:
        try:
            runtime.ensure_workspace_paths_safe()
            return _job_response(runtime.runner.store.get(job_id))
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc
        except JobNotFoundError as exc:
            raise _job_not_found() from exc
        except JobStateError as exc:
            raise _invalid_job_id() from exc
        except JobStoreError as exc:
            raise _storage_unavailable() from exc

    @router.post(
        "/jobs/{job_id}/retry",
        response_model=JobResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def retry_job(job_id: str, body: RetryRequest | None = None) -> JobResponse:
        try:
            return _job_response(runtime.retry_job(job_id, reuse_complete_resources=bool(body and body.reuse_complete_resources),
                                                   resume_commit_pages=bool(body and body.resume_commit_pages)))
        except JobNotFoundError as exc:
            raise _job_not_found() from exc
        except RunnerBusyError as exc:
            raise _runner_busy() from exc
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc
        except JobStateError as exc:
            raise _job_state_conflict(exc) from exc
        except JobStoreError as exc:
            raise _storage_unavailable() from exc

    @router.get("/jobs/{job_id}/resource-reuse")
    def preview_resource_reuse(job_id: str) -> dict:
        from project_health.application.jobs import preview_retry_resource_reuse
        try:
            runtime.ensure_workspace_paths_safe()
            return preview_retry_resource_reuse(runtime.runner.store, job_id, runtime.runner.paths.raw_root)
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc
        except JobNotFoundError as exc:
            raise _job_not_found() from exc
        except JobStateError as exc:
            raise _job_state_conflict(exc) from exc
        except JobStoreError as exc:
            raise _storage_unavailable() from exc

    @router.post("/jobs/{job_id}/cancel", response_model=JobResponse)
    def cancel_job(job_id: str) -> JobResponse:
        try:
            runtime.ensure_workspace_paths_safe()
            runtime.runner.store.get(job_id)
            return _job_response(runtime.runner.cancel(job_id))
        except CuratedImportError as exc:
            raise _curated_import_http_error(exc) from exc
        except JobNotFoundError as exc:
            raise _job_not_found() from exc
        except JobStateError as exc:
            raise _invalid_job_id() from exc
        except JobStoreError as exc:
            raise _storage_unavailable() from exc

    return router


def _ensure_platform_backend(plan: AnalysisPlan) -> None:
    if (plan.platform != "github" or plan.page_resume_v2 or plan.segmented_plan_id is not None) and data_access.get_backend() != "files":
        raise HTTPException(409, detail={"code": "unsupported_platform_backend", "message": "此 v2 分析与读取需要 files 后端；MySQL 暂未支持"})


def _plan_from_payload(payload: AnalysisRequestBody, runtime: ControlRuntime | None = None) -> AnalysisPlan:
    try:
        instance = runtime.platforms.get(payload.platform, payload.instance_id) if runtime is not None else None
        return payload.to_plan(instance["base_url"] if instance else None)
    except (AnalysisRequestError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "invalid_request", "message": str(exc)},
        ) from exc


def _job_response(record: JobRecord) -> JobResponse:
    return JobResponse.model_validate(record.to_dict())


def _rejected_request() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={"code": "request_rejected", "message": "control request rejected"},
    )


def _credential_missing() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={
            "code": "credential_missing",
            "message": "Selected platform instance token is not configured for this app session",
        },
    )


def _runner_busy() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={
            "code": "runner_busy",
            "message": "another local analysis runner is active",
        },
    )


def _job_not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": "job_not_found", "message": "job does not exist"},
    )


def _invalid_job_id() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={"code": "invalid_job_id", "message": "job ID is invalid"},
    )


def _job_state_conflict(error: JobStateError) -> HTTPException:
    message = str(error)
    if message == "job ID is invalid":
        return _invalid_job_id()
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={"code": "job_state_conflict", "message": message},
    )


def _storage_unavailable() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail={
            "code": "job_storage_unavailable",
            "message": "local job state is unavailable",
        },
    )


def _curated_import_http_error(error: CuratedImportError | CuratedBackupError | CuratedRestoreError) -> HTTPException:
    return HTTPException(
        status_code=getattr(error, "status_code", 422),
        detail={"code": error.code, "message": error.message},
    )


def _workspace_unavailable() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail={"code": "workspace_unavailable", "message": "当前数据源不可用"},
    )


def _selected_directory(path: str | Path) -> Path:
    candidate = Path(path)
    try:
        if _is_link_or_junction(candidate) or not candidate.is_dir():
            raise OSError("not a plain directory")
        return candidate.resolve(strict=True)
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        raise InvalidWorkspaceSelection("selected directory is invalid") from exc


def _is_link_or_junction(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if callable(is_junction) and is_junction():
        return True
    attributes = getattr(path.lstat(), "st_file_attributes", 0)
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _directory_available(path: Path) -> bool:
    candidate = Path(path)
    while not candidate.exists() and candidate != candidate.parent:
        candidate = candidate.parent
    return candidate.is_dir() and os.access(candidate, os.R_OK | os.W_OK)


def _normalize_host(value: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or any(char.isspace() for char in value)
    ):
        raise ValueError("host is invalid")
    try:
        parsed = urlsplit(f"//{value}")
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError("host is invalid") from exc
    if (
        hostname is None
        or hostname.casefold() not in _LOOPBACK_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("host is not loopback")
    normalized_hostname = hostname.casefold()
    authority = (
        f"[{normalized_hostname}]"
        if ":" in normalized_hostname
        else normalized_hostname
    )
    return f"{authority}:{port}" if port is not None else authority


def _normalize_origin(value: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or any(char.isspace() for char in value)
    ):
        raise ValueError("origin is invalid")
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError("origin is invalid") from exc
    if (
        parsed.scheme.casefold() not in {"http", "https"}
        or hostname is None
        or hostname.casefold() not in _LOOPBACK_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("origin is not a plain loopback origin")
    normalized_hostname = hostname.casefold()
    authority = (
        f"[{normalized_hostname}]"
        if ":" in normalized_hostname
        else normalized_hostname
    )
    if port is not None:
        authority = f"{authority}:{port}"
    return f"{parsed.scheme.casefold()}://{authority}"


if set(JobStatus.__args__) != JOB_STATUSES:
    raise RuntimeError("control API job status schema is out of sync")
