"""Protected local control routes for the optional application workspace."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import secrets
import threading
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field, StrictStr

from project_health import __version__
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

    def to_plan(self) -> AnalysisPlan:
        return preflight_analysis(
            self.repositories,
            self.since,
            self.until,
            per_page=self.per_page,
            max_pages=self.max_pages,
        )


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
    _activation_lock: threading.Lock = field(
        default_factory=threading.Lock,
        init=False,
        repr=False,
    )
    _stopping: bool = field(default=False, init=False, repr=False)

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

    @classmethod
    def create(
        cls,
        runner: SerialJobRunner,
        *,
        allowed_hosts: frozenset[str],
        allowed_origins: frozenset[str],
    ) -> "ControlRuntime":
        """Create one runtime with a cryptographically random session token."""

        return cls(
            runner=runner,
            session_token=secrets.token_urlsafe(32),
            allowed_hosts=allowed_hosts,
            allowed_origins=allowed_origins,
        )

    @property
    def credential_configured(self) -> bool:
        token = os.getenv("GITHUB_TOKEN")
        return bool(token and token.strip())

    def ensure_runner_started(self) -> None:
        """Start the worker only after an authenticated explicit run action."""

        with self._activation_lock:
            if self._stopping:
                raise RunnerBusyError("local job runner is stopping")
            if not self.runner.is_running:
                self.runner.start()

    def stop(self) -> None:
        with self._activation_lock:
            self._stopping = True
            if self.runner.is_running:
                self.runner.stop(wait=True, timeout=None)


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

    @router.get("/capabilities", response_model=dict[str, object])
    def capabilities() -> dict[str, object]:
        paths = getattr(runtime.runner, "paths", AnalysisPaths())
        return {
            "app_version": __version__,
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

    @router.post("/preflight", response_model=PreflightResponse)
    def preflight(payload: AnalysisRequestBody) -> PreflightResponse:
        plan = _plan_from_payload(payload)
        credential_configured = runtime.credential_configured
        return PreflightResponse(
            status="ready" if credential_configured else "blocked",
            credential_configured=credential_configured,
            plan=plan.to_dict(),
        )

    @router.post(
        "/jobs",
        response_model=JobResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_job(payload: AnalysisRequestBody) -> JobResponse:
        if not runtime.credential_configured:
            raise _credential_missing()
        plan = _plan_from_payload(payload)
        try:
            runtime.ensure_runner_started()
            record = runtime.runner.submit(plan)
        except RunnerBusyError as exc:
            raise _runner_busy() from exc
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
            records = runtime.runner.store.list(status=status_filter)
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
            return _job_response(runtime.runner.store.get(job_id))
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
    def retry_job(job_id: str) -> JobResponse:
        if not runtime.credential_configured:
            raise _credential_missing()
        try:
            original = runtime.runner.store.get(job_id)
            if original.status not in RETRYABLE_JOB_STATUSES:
                raise JobStateError("job is not retryable")
            runtime.ensure_runner_started()
            return _job_response(runtime.runner.retry(job_id))
        except JobNotFoundError as exc:
            raise _job_not_found() from exc
        except RunnerBusyError as exc:
            raise _runner_busy() from exc
        except JobStateError as exc:
            raise _job_state_conflict(exc) from exc
        except JobStoreError as exc:
            raise _storage_unavailable() from exc

    @router.post("/jobs/{job_id}/cancel", response_model=JobResponse)
    def cancel_job(job_id: str) -> JobResponse:
        try:
            runtime.runner.store.get(job_id)
            return _job_response(runtime.runner.cancel(job_id))
        except JobNotFoundError as exc:
            raise _job_not_found() from exc
        except JobStateError as exc:
            raise _invalid_job_id() from exc
        except JobStoreError as exc:
            raise _storage_unavailable() from exc

    return router


def _plan_from_payload(payload: AnalysisRequestBody) -> AnalysisPlan:
    try:
        return payload.to_plan()
    except AnalysisRequestError as exc:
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
            "message": "GitHub token is not configured for this app session",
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
