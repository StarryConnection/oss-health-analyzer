"""Persistent local jobs and a single-worker analysis runner."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import threading
from typing import Any, BinaryIO
from uuid import uuid4

from project_health.ingestion.sanitization import sanitize_error_message

from .analysis import (
    AnalysisCancelled,
    AnalysisPaths,
    AnalysisPlan,
    AnalysisResult,
    preflight_analysis,
    run_analysis,
)


JOB_STATUSES = frozenset(
    {
        "queued",
        "running",
        "success",
        "partial_failure",
        "failed",
        "interrupted",
        "cancelled",
    }
)
TERMINAL_JOB_STATUSES = JOB_STATUSES - {"queued", "running"}
RETRYABLE_JOB_STATUSES = frozenset(
    {"partial_failure", "failed", "interrupted", "cancelled"}
)

_JOB_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,95}$")
_SAFE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_REPOSITORY_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$"
)
_STAGES = frozenset(
    {
        "queued",
        "starting",
        "collection",
        "pipeline",
        "complete",
        "cancelled",
        "interrupted",
        "failed",
    }
)
_OPERATION_LOCKS_GUARD = threading.Lock()
_OPERATION_THREAD_LOCKS: dict[str, threading.Lock] = {}


class JobError(RuntimeError):
    """Base error for persistent local jobs."""


class JobNotFoundError(JobError):
    """Raised when a requested job does not exist."""


class JobStateError(JobError):
    """Raised when an operation is invalid for the current job state."""


class JobStoreError(JobError):
    """Raised when persistent job state is invalid or cannot be written."""


class RunnerBusyError(JobError):
    """Raised when another process already owns the serial runner lease."""


def validate_workspace_storage_paths(
    workspace_root: Path,
    *,
    jobs_root: Path | None = None,
) -> None:
    """Reject links in workspace data paths and job-lock paths."""

    root = Path(os.path.abspath(workspace_root))
    expected_jobs = root / "data" / "runtime" / "jobs"
    if jobs_root is not None and os.path.normcase(os.path.abspath(jobs_root)) != os.path.normcase(
        os.path.abspath(expected_jobs)
    ):
        raise JobStoreError("job store is outside its workspace")

    if not _canonical_path_matches(root) or _is_reparse_point(root):
        raise JobStoreError("workspace path is unsafe")

    runtime = root / "data" / "runtime"
    candidates = (
        root / "data",
        root / "data" / "curated",
        root / "data" / "monthly",
        runtime,
        expected_jobs,
        expected_jobs / ".state.lock",
        runtime / ".workspace-operation.lock",
    )
    if any(not _contained_without_reparse(candidate, root) for candidate in candidates):
        raise JobStoreError("workspace storage path is unsafe")


@dataclass(frozen=True)
class JobRecord:
    """Validated public state for one local analysis job."""

    job_id: str
    status: str
    created_at: str
    updated_at: str
    started_at: str | None
    completed_at: str | None
    retry_of: str | None
    current_stage: str
    cancel_requested: bool
    plan: AnalysisPlan
    result: dict[str, Any] | None
    error: dict[str, str] | None
    collection_batch_id: str | None = None
    collection_runs: dict[str, str] | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "schema_version": 1,
            "job_id": self.job_id,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "retry_of": self.retry_of,
            "current_stage": self.current_stage,
            "cancel_requested": self.cancel_requested,
            "request": self.plan.to_dict(),
            "result": self.result,
            "error": self.error,
        }
        if self.collection_batch_id is not None:
            payload["collection_batch_id"] = self.collection_batch_id
        if self.collection_runs is not None:
            payload["collection_runs"] = dict(self.collection_runs)
        return payload


JobExecutor = Callable[
    [JobRecord, Callable[[], bool], Callable[[str], None]],
    AnalysisResult,
]


class JobStore:
    """Atomically persist one JSON document per local analysis job."""

    def __init__(
        self,
        root: Path = Path("data/runtime/jobs"),
        *,
        workspace_root: Path | None = None,
        id_factory: Callable[[], str] | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.workspace_root = (
            Path(workspace_root).resolve() if workspace_root is not None else None
        )
        if self.workspace_root is None:
            self.root = Path(root).resolve()
        else:
            expected_jobs = self.workspace_root / "data" / "runtime" / "jobs"
            if os.path.normcase(os.path.abspath(root)) != os.path.normcase(
                os.path.abspath(expected_jobs)
            ):
                raise JobStoreError("job store is outside its workspace")
            self.root = expected_jobs
        self._state_lock_path = self.root / ".state.lock"
        self._operation_lock_path = self.root.parent / ".workspace-operation.lock"
        self._validate_storage_paths()
        self.root.mkdir(parents=True, exist_ok=True)
        self._id_factory = id_factory or _new_job_id
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._thread_lock = threading.RLock()
        self._validate_storage_paths()

    def create(self, plan: AnalysisPlan, *, retry_of: str | None = None) -> JobRecord:
        if plan.reuse_source_job_id is not None and plan.reuse_source_job_id != retry_of:
            raise JobStateError("resource reuse requires a retry source")
        if plan.resume_source_job_id is not None and plan.resume_source_job_id != retry_of:
            raise JobStateError("page resume requires a retry source")
        if retry_of is not None:
            _validate_job_id(retry_of, error_type=JobStateError)
        with self.workspace_operation_lock():
            with self._mutation_lock():
                record = self._new_record(plan, retry_of=retry_of)
                if self._path_for(record.job_id).exists():
                    raise JobStoreError("job ID already exists")
                self._write_unlocked(record)
                return record

    def get(self, job_id: str) -> JobRecord:
        with self._mutation_lock():
            return self._get_unlocked(job_id)

    def _get_unlocked(self, job_id: str) -> JobRecord:
        path = self._path_for(job_id)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise JobNotFoundError("job does not exist") from exc
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise JobStoreError("unable to read job state") from exc
        record = _record_from_payload(payload)
        if record.job_id != job_id:
            raise JobStoreError("job file identity does not match its name")
        return record

    def list(self, *, status: str | None = None) -> list[JobRecord]:
        if status is not None and status not in JOB_STATUSES:
            raise JobStateError("job status filter is invalid")
        with self._mutation_lock():
            records = self._list_unlocked()
        records.sort(key=lambda item: (item.created_at, item.job_id))
        if status is not None:
            records = [record for record in records if record.status == status]
        return records

    def recover_running(self) -> list[JobRecord]:
        recovered: list[JobRecord] = []
        with self._mutation_lock():
            for record in self._list_unlocked():
                if record.status != "running":
                    continue
                now = self._timestamp()
                updated = replace(
                    record,
                    status="interrupted",
                    updated_at=now,
                    completed_at=now,
                    current_stage="interrupted",
                    cancel_requested=False,
                    error={
                        "type": "Interrupted",
                        "message": "application stopped before the task completed",
                    },
                )
                self._write_unlocked(updated)
                recovered.append(updated)
        return recovered

    def claim_next(self) -> JobRecord | None:
        with self.workspace_operation_lock():
            with self._mutation_lock():
                queued = [record for record in self._list_unlocked() if record.status == "queued"]
                if not queued:
                    return None
                queued.sort(key=lambda item: (item.created_at, item.job_id))
                record = queued[0]
                now = self._timestamp()
                updated = replace(
                    record,
                    status="running",
                    updated_at=now,
                    started_at=now,
                    current_stage="starting",
                )
                self._write_unlocked(updated)
                return updated

    def set_stage(self, job_id: str, stage: str) -> JobRecord:
        if stage not in {"collection", "pipeline"}:
            raise JobStateError("job stage is invalid")
        with self._mutation_lock():
            record = self._get_unlocked(job_id)
            if record.status != "running":
                raise JobStateError("only a running job can change stage")
            if record.cancel_requested:
                raise AnalysisCancelled("analysis cancelled at a safe stage boundary")
            updated = replace(record, current_stage=stage, updated_at=self._timestamp())
            self._write_unlocked(updated)
            return updated

    def request_cancel(self, job_id: str) -> JobRecord:
        with self._mutation_lock():
            record = self._get_unlocked(job_id)
            if record.status == "queued":
                now = self._timestamp()
                updated = replace(
                    record,
                    status="cancelled",
                    updated_at=now,
                    completed_at=now,
                    current_stage="cancelled",
                    cancel_requested=False,
                )
                self._write_unlocked(updated)
                return updated
            if record.status == "running" and not record.cancel_requested:
                updated = replace(
                    record,
                    cancel_requested=True,
                    updated_at=self._timestamp(),
                )
                self._write_unlocked(updated)
                return updated
            return record

    def complete(self, job_id: str, result: AnalysisResult) -> JobRecord:
        if result.status not in {"success", "partial_failure", "failed"}:
            raise JobStateError("analysis result status is invalid")
        with self._mutation_lock():
            record = self._get_unlocked(job_id)
            if record.status != "running":
                raise JobStateError("only a running job can complete")
            now = self._timestamp()
            public_result = result.to_dict()
            for item in public_result["items"]:
                for error in item["errors"]:
                    error["message"] = self._sanitize_error(error["message"])
            updated = replace(
                record,
                status=result.status,
                updated_at=now,
                completed_at=now,
                current_stage="complete",
                cancel_requested=False,
                result=public_result,
                error=None,
            )
            self._write_unlocked(updated)
            return updated

    def fail(self, job_id: str, *, error_type: str, message: str) -> JobRecord:
        with self._mutation_lock():
            record = self._get_unlocked(job_id)
            if record.status != "running":
                raise JobStateError("only a running job can fail")
            now = self._timestamp()
            updated = replace(
                record,
                status="failed",
                updated_at=now,
                completed_at=now,
                current_stage="failed",
                cancel_requested=False,
                error={"type": error_type, "message": self._sanitize_error(message)},
            )
            self._write_unlocked(updated)
            return updated

    def mark_cancelled(self, job_id: str) -> JobRecord:
        with self._mutation_lock():
            record = self._get_unlocked(job_id)
            if record.status in TERMINAL_JOB_STATUSES:
                return record
            now = self._timestamp()
            updated = replace(
                record,
                status="cancelled",
                updated_at=now,
                completed_at=now,
                current_stage="cancelled",
                cancel_requested=False,
            )
            self._write_unlocked(updated)
            return updated

    def retry(self, job_id: str, *, reuse_complete_resources: bool = False, resume_commit_pages: bool = False) -> JobRecord:
        if type(reuse_complete_resources) is not bool or type(resume_commit_pages) is not bool:
            raise JobStateError("resource reuse choice must be a boolean")
        with self.workspace_operation_lock():
            with self._mutation_lock():
                original = self._get_unlocked(job_id)
                if original.status not in RETRYABLE_JOB_STATUSES:
                    raise JobStateError("job is not retryable")
                if original.plan.segmented_plan_id is not None and (reuse_complete_resources or resume_commit_pages):
                    raise JobStateError("segmented jobs do not support resource reuse or page resume")
                if resume_commit_pages and (not original.plan.page_resume_v2 or reuse_complete_resources or original.collection_batch_id is None):
                    raise JobStateError("no recorded public page checkpoint is available for this retry")
                if reuse_complete_resources and original.plan.page_resume_v2:
                    raise JobStateError("page resume and resource reuse cannot be combined")
                repositories = _retry_repositories(original)
                plan = preflight_analysis(
                    repositories,
                    original.plan.since.isoformat(),
                    original.plan.until.isoformat(),
                    per_page=original.plan.per_page,
                    max_pages=original.plan.max_pages,
                    platform=original.plan.platform, instance_id=original.plan.instance_id, instance_url=original.plan.instance_url,
                    reuse_source_job_id=original.job_id if reuse_complete_resources else None,
                    page_resume_v2=original.plan.page_resume_v2, issue_history=original.plan.issue_history,
                    pr_merge_history=original.plan.pr_merge_history,
                    resume_source_job_id=original.job_id if resume_commit_pages else None,
                    segmented_plan_id=original.plan.segmented_plan_id,
                )
                record = self._new_record(plan, retry_of=original.job_id)
                if self._path_for(record.job_id).exists():
                    raise JobStoreError("job ID already exists")
                self._write_unlocked(record)
                return record

    def set_collection_batch_id(self, job_id: str, batch_id: str) -> JobRecord:
        if not isinstance(batch_id, str) or not _SAFE_ID_PATTERN.fullmatch(batch_id):
            raise JobStateError("collection batch ID is invalid")
        with self._mutation_lock():
            record = self._get_unlocked(job_id)
            if record.status != "running" or not record.plan.page_resume_v2 or record.collection_batch_id is not None:
                raise JobStateError("collection batch cannot be recorded")
            updated = replace(record, collection_batch_id=batch_id, updated_at=self._timestamp())
            self._write_unlocked(updated)
            return updated

    def register_collection_run(self, job_id: str, repo: str, run_id: str) -> JobRecord:
        if not isinstance(run_id, str) or not _SAFE_ID_PATTERN.fullmatch(run_id):
            raise JobStateError("collection run ID is invalid")
        with self._mutation_lock():
            record = self._get_unlocked(job_id)
            runs = dict(record.collection_runs or {})
            if (record.status != "running" or not record.plan.page_resume_v2
                    or record.collection_batch_id is None or repo not in record.plan.repositories or repo in runs):
                raise JobStateError("collection run cannot be recorded")
            runs[repo] = run_id
            updated = replace(record, collection_runs=runs, updated_at=self._timestamp())
            self._write_unlocked(updated)
            return updated

    def _new_record(self, plan: AnalysisPlan, *, retry_of: str | None) -> JobRecord:
        job_id = self._id_factory()
        _validate_job_id(job_id)
        now = self._next_creation_timestamp()
        return JobRecord(
            job_id=job_id,
            status="queued",
            created_at=now,
            updated_at=now,
            started_at=None,
            completed_at=None,
            retry_of=retry_of,
            current_stage="queued",
            cancel_requested=False,
            plan=plan,
            result=None,
            error=None,
        )

    def _list_unlocked(self) -> list[JobRecord]:
        records: list[JobRecord] = []
        for path in self.root.glob("*.json"):
            try:
                records.append(self._get_unlocked(path.stem))
            except JobStateError as exc:
                raise JobStoreError("job filename is invalid") from exc
        return records

    def _path_for(self, job_id: str) -> Path:
        _validate_job_id(job_id, error_type=JobStateError)
        candidate = (self.root / f"{job_id}.json").resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise JobStoreError("job path escapes the runtime directory") from exc
        return candidate

    def _write_unlocked(self, record: JobRecord) -> None:
        target = self._path_for(record.job_id)
        partial = target.with_suffix(".json.partial")
        payload = record.to_dict()
        _record_from_payload(payload)
        try:
            with partial.open("w", encoding="utf-8", newline="\n") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            partial.replace(target)
        except OSError as exc:
            partial.unlink(missing_ok=True)
            raise JobStoreError("unable to write job state") from exc

    def _timestamp(self) -> str:
        return _format_timestamp(self._clock())

    def _next_creation_timestamp(self) -> str:
        candidate = self._clock().astimezone(timezone.utc)
        existing = self._list_unlocked()
        if existing:
            latest = max(_parse_timestamp(record.created_at) for record in existing)
            if candidate <= latest:
                candidate = latest + timedelta(microseconds=1)
        return _format_timestamp(candidate)

    def _sanitize_error(self, message: str) -> str:
        cwd = Path.cwd()
        return sanitize_error_message(
            message,
            secrets=(os.getenv("GITHUB_TOKEN"),),
            paths=(
                str(cwd),
                str(cwd.resolve()),
                str(self.root),
                str(self.root.parent),
            ),
        )

    def _mutation_lock(self) -> AbstractContextManager[None]:
        return _CombinedLock(self._thread_lock, self._state_lock_path, self)

    def workspace_operation_lock(self, *, blocking: bool = True) -> "WorkspaceOperationLock":
        """Serialize imports against enqueue/retry and worker claims in this workspace."""

        return WorkspaceOperationLock(
            self._operation_lock_path,
            blocking=blocking,
            store=self,
        )

    def _validate_storage_paths(self) -> None:
        if self.workspace_root is not None:
            validate_workspace_storage_paths(
                self.workspace_root,
                jobs_root=self.root,
            )
            return

        # Generic JobStore users may choose any storage directory. Keep the
        # boundary to that root and its two lock locations, not its ancestors.
        if (
            not _canonical_path_matches(self.root)
            or _is_reparse_point(self.root)
            or _is_reparse_point(self.root.parent)
            or _is_reparse_point(self._state_lock_path)
            or _is_reparse_point(self._operation_lock_path)
        ):
            raise JobStoreError("job storage path is unsafe")

    def _validate_runner_lock_path(self, path: Path) -> None:
        self._validate_storage_paths()
        candidate = Path(os.path.abspath(path))
        if self.workspace_root is not None:
            data_root = self.workspace_root / "data"
            if not _contained_without_reparse(candidate, data_root):
                raise JobStoreError("runner lock path is outside safe workspace data")
        elif _is_reparse_point(candidate.parent):
            raise JobStoreError("runner lock directory is unsafe")
        if _is_reparse_point(candidate):
            raise JobStoreError("runner lock path is unsafe")

    @property
    def has_pending_or_running(self) -> bool:
        return any(record.status in {"queued", "running"} for record in self.list())


class SerialJobRunner:
    """Run persisted analysis jobs one at a time in this local workspace."""

    def __init__(
        self,
        store: JobStore,
        *,
        executor: JobExecutor | None = None,
        paths: AnalysisPaths | None = None,
        model_config: Path | None = None,
        poll_interval: float = 0.25,
    ) -> None:
        self.store = store
        self.paths = paths or AnalysisPaths()
        self.model_config = model_config
        self.executor = executor or self._execute_analysis
        self.credential_provider: Callable[[AnalysisPlan], str | None] | None = None
        self.poll_interval = poll_interval
        self.runner_lock_paths = _analysis_runner_lock_paths(self.paths)
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._worker_lock = threading.Lock()
        self._active_job_id: str | None = None
        self._thread: threading.Thread | None = None
        self._runner_lease: _FileLockSet | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def submit(self, plan: AnalysisPlan) -> JobRecord:
        record = self.store.create(plan)
        self._wake_event.set()
        return record

    def retry(self, job_id: str, *, reuse_complete_resources: bool = False, resume_commit_pages: bool = False) -> JobRecord:
        record = self.store.retry(job_id, reuse_complete_resources=reuse_complete_resources, resume_commit_pages=resume_commit_pages)
        self._wake_event.set()
        return record

    def cancel(self, job_id: str) -> JobRecord:
        record = self.store.request_cancel(job_id)
        self._wake_event.set()
        return record

    def run_next(self, *, recover: bool = True) -> JobRecord | None:
        if self.is_running:
            raise JobStateError("background runner is already active")
        lease = _FileLockSet(self.runner_lock_paths, blocking=False, store=self.store)
        try:
            lease.acquire()
        except OSError as exc:
            raise RunnerBusyError("another local job runner is active") from exc
        try:
            if recover:
                self.store.recover_running()
            return self._run_claimed_job()
        finally:
            lease.release()

    def recover_running_if_idle(self) -> bool:
        """Recover stale running jobs only while this runner lease is available."""

        with self._worker_lock:
            if self.is_running:
                return False
            lease = _FileLockSet(self.runner_lock_paths, blocking=False, store=self.store)
            try:
                lease.acquire()
            except OSError:
                return False
            try:
                self.store.recover_running()
            finally:
                lease.release()
            return True

    def start(self) -> None:
        with self._worker_lock:
            if self.is_running:
                return
            lease = _FileLockSet(self.runner_lock_paths, blocking=False, store=self.store)
            try:
                lease.acquire()
            except OSError as exc:
                raise RunnerBusyError("another local job runner is active") from exc
            self._runner_lease = lease
            try:
                self.store.recover_running()
            except BaseException:
                lease.release()
                self._runner_lease = None
                raise
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._worker_loop,
                name="project-health-job-runner",
                daemon=True,
            )
            self._thread.start()

    def stop(self, *, wait: bool = True, timeout: float | None = None) -> None:
        with self._worker_lock:
            self._stop_event.set()
            self._wake_event.set()
            thread = self._thread
            active_job_id = self._active_job_id
        try:
            if active_job_id is not None:
                self.store.request_cancel(active_job_id)
        finally:
            if wait and thread is not None:
                thread.join(timeout)

    def _worker_loop(self) -> None:
        try:
            while not self._stop_event.is_set():
                record = self._run_claimed_job(worker=True)
                if record is None:
                    self._wake_event.wait(self.poll_interval)
                    self._wake_event.clear()
        finally:
            if self._runner_lease is not None:
                self._runner_lease.release()
                self._runner_lease = None

    def _run_claimed_job(self, *, worker: bool = False) -> JobRecord | None:
        with self._worker_lock:
            if worker and self._stop_event.is_set():
                return None
        record = self.store.claim_next()
        if record is None:
            return None
        with self._worker_lock:
            if worker and self._stop_event.is_set():
                cancelled_during_claim = True
            else:
                cancelled_during_claim = False
                if worker:
                    self._active_job_id = record.job_id
        if cancelled_during_claim:
            return self.store.mark_cancelled(record.job_id)

        def cancellation_requested() -> bool:
            return self.store.get(record.job_id).cancel_requested

        def stage_changed(stage: str) -> None:
            self.store.set_stage(record.job_id, stage)

        try:
            if cancellation_requested():
                raise AnalysisCancelled("analysis cancelled before execution")
            result = self.executor(record, cancellation_requested, stage_changed)
            if not isinstance(result, AnalysisResult):
                raise TypeError("job executor returned an invalid result")
            return self.store.complete(record.job_id, result)
        except AnalysisCancelled:
            return self.store.mark_cancelled(record.job_id)
        except Exception as exc:  # keep one failed task from stopping the queue
            return self.store.fail(
                record.job_id,
                error_type=type(exc).__name__,
                message=self._sanitize_error(str(exc)),
            )
        finally:
            if worker:
                with self._worker_lock:
                    if self._active_job_id == record.job_id:
                        self._active_job_id = None

    def _execute_analysis(
        self,
        record: JobRecord,
        cancel_check: Callable[[], bool],
        stage_callback: Callable[[str], None],
    ) -> AnalysisResult:
        token = (self.credential_provider(record.plan)
                 if self.credential_provider is not None and not record.plan.page_resume_v2
                 and record.plan.segmented_plan_id is None else None)
        try:
            segmented_plan = None
            if record.plan.segmented_plan_id is not None:
                from .github_segmented_batch import load_saved_segmented_plan
                request = record.plan.to_batch_config().request_for(record.plan.repositories[0], self.paths.raw_root)
                segmented_plan = load_saved_segmented_plan(self.store.root.parent, record.plan.segmented_plan_id, request)
            return run_analysis(
                record.plan,
                paths=self.paths,
                model_config=self.model_config,
                cancel_check=cancel_check,
                stage_callback=stage_callback,
                **({"segmented_plan": segmented_plan} if segmented_plan is not None else {}),
                **({"reuse_source_runs": resolve_retry_source_runs(self.store, record.plan, self.paths.raw_root)}
                   if record.plan.reuse_source_job_id is not None else {}),
                **({"resume_source_runs": resolve_page_resume_runs(self.store, record.plan, self.paths.raw_root)}
                   if record.plan.resume_source_job_id is not None else {}),
                **({"batch_created": lambda batch_id: self.store.set_collection_batch_id(record.job_id, batch_id)}
                   if record.plan.page_resume_v2 else {}),
                **({"run_registered": lambda repo, run_id: self.store.register_collection_run(record.job_id, repo, run_id)}
                   if record.plan.page_resume_v2 else {}),
                **({"token": token} if token is not None or record.plan.platform != "github" else {}),
            )
        except AnalysisCancelled:
            raise
        except Exception as exc:
            safe = sanitize_error_message(str(exc), secrets=(token,))
            if safe != str(exc):
                raise RuntimeError(safe) from None
            raise

    def _sanitize_error(self, message: str) -> str:
        cwd = Path.cwd()
        paths = (
            cwd,
            cwd.resolve(),
            self.store.root,
            self.paths.raw_root,
            self.paths.processed_root,
            self.paths.curated_root,
            self.paths.reports_root,
            self.paths.projection_root,
        )
        return sanitize_error_message(
            message,
            secrets=tuple(v for k, v in os.environ.items() if k in {"GITHUB_TOKEN", "GITEE_TOKEN", "GITLAB_TOKEN"} or k.startswith("GITLAB_TOKEN_")),
            paths=(str(path) for path in paths if path is not None),
        )


class _CombinedLock(AbstractContextManager[None]):
    def __init__(
        self,
        thread_lock: threading.RLock,
        path: Path,
        store: JobStore,
    ) -> None:
        self.thread_lock = thread_lock
        self.file_lock = _FileLock(path, blocking=True)
        self.store = store

    def __enter__(self) -> None:
        self.thread_lock.acquire()
        try:
            self.store._validate_storage_paths()
            self.file_lock.acquire()
        except BaseException:
            self.thread_lock.release()
            raise
        return None

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.file_lock.release()
        self.thread_lock.release()


class _FileLock(AbstractContextManager[None]):
    """Small cross-platform advisory lock with no third-party dependency."""

    def __init__(self, path: Path, *, blocking: bool) -> None:
        self.path = path
        self.blocking = blocking
        self.handle: BinaryIO | None = None

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open("a+b")
        try:
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            if os.name == "nt":
                import msvcrt

                mode = msvcrt.LK_LOCK if self.blocking else msvcrt.LK_NBLCK
                msvcrt.locking(handle.fileno(), mode, 1)
            else:
                import fcntl

                flags = fcntl.LOCK_EX | (0 if self.blocking else fcntl.LOCK_NB)
                fcntl.flock(handle.fileno(), flags)
        except BaseException:
            handle.close()
            raise
        self.handle = handle

    def release(self) -> None:
        handle = self.handle
        if handle is None:
            return
        try:
            handle.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()
            self.handle = None

    def __enter__(self) -> None:
        self.acquire()
        return None

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.release()


class _FileLockSet(AbstractContextManager[None]):
    """Acquire all output-root leases as one non-overlapping runner lease."""

    def __init__(
        self,
        paths: tuple[Path, ...],
        *,
        blocking: bool,
        store: JobStore,
    ) -> None:
        self.locks = tuple(_FileLock(path, blocking=blocking) for path in paths)
        self.store = store
        self.acquired: list[_FileLock] = []

    def acquire(self) -> None:
        try:
            for lock in self.locks:
                self.store._validate_runner_lock_path(lock.path)
            for lock in self.locks:
                self.store._validate_runner_lock_path(lock.path)
                lock.acquire()
                self.acquired.append(lock)
        except BaseException:
            self.release()
            raise

    def release(self) -> None:
        while self.acquired:
            self.acquired.pop().release()

    def __enter__(self) -> None:
        self.acquire()
        return None

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.release()


class WorkspaceOperationLock(AbstractContextManager[None]):
    """Cross-process workspace lock shared by imports and job mutations."""

    def __init__(
        self,
        path: Path,
        *,
        blocking: bool = True,
        store: JobStore | None = None,
    ) -> None:
        self.path = Path(path)
        self.store = store
        key = os.path.normcase(str(self.path.resolve()))
        with _OPERATION_LOCKS_GUARD:
            self._thread_lock = _OPERATION_THREAD_LOCKS.setdefault(key, threading.Lock())
        self._file_lock = _FileLock(self.path, blocking=blocking)
        self._acquired_thread_lock = False

    def acquire(self) -> None:
        if not self._thread_lock.acquire(blocking=self._file_lock.blocking):
            raise BlockingIOError("workspace operation is busy")
        self._acquired_thread_lock = True
        try:
            if self.store is not None:
                if os.path.normcase(os.path.abspath(self.path)) != os.path.normcase(
                    os.path.abspath(self.store._operation_lock_path)
                ):
                    raise JobStoreError("workspace operation lock path is unsafe")
                self.store._validate_storage_paths()
            self._file_lock.acquire()
        except BaseException:
            self._thread_lock.release()
            self._acquired_thread_lock = False
            raise

    def release(self) -> None:
        try:
            self._file_lock.release()
        finally:
            if self._acquired_thread_lock:
                self._thread_lock.release()
                self._acquired_thread_lock = False

    def __enter__(self) -> None:
        self.acquire()
        return None

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.release()


def _is_reparse_point(path: Path) -> bool:
    candidate = Path(path)
    try:
        info = candidate.lstat()
    except FileNotFoundError:
        return False
    except OSError:
        return True
    if stat.S_ISLNK(info.st_mode):
        return True
    if getattr(info, "st_file_attributes", 0) & getattr(
        stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400
    ):
        return True
    is_junction = getattr(candidate, "is_junction", None)
    try:
        return bool(is_junction()) if callable(is_junction) else False
    except OSError:
        return True


def _canonical_path_matches(path: Path) -> bool:
    candidate = Path(os.path.abspath(path))
    try:
        resolved = candidate.resolve(strict=False)
    except (OSError, RuntimeError):
        return False
    return os.path.normcase(os.path.abspath(resolved)) == os.path.normcase(
        os.path.abspath(candidate)
    )


def _contained_without_reparse(candidate: Path, root: Path) -> bool:
    root_path = Path(os.path.abspath(root))
    candidate_path = Path(os.path.abspath(candidate))
    try:
        candidate_path.relative_to(root_path)
    except ValueError:
        return False
    if not _canonical_path_matches(root_path):
        return False

    current = candidate_path
    while True:
        if _is_reparse_point(current):
            return False
        if current == root_path:
            break
        if current == current.parent:
            return False
        current = current.parent

    try:
        resolved_root = os.path.normcase(os.path.abspath(root_path.resolve(strict=False)))
        resolved_candidate = os.path.normcase(
            os.path.abspath(candidate_path.resolve(strict=False))
        )
        return os.path.commonpath((resolved_root, resolved_candidate)) == resolved_root
    except (OSError, RuntimeError, ValueError):
        return False


def _record_from_payload(payload: Any) -> JobRecord:
    if not isinstance(payload, Mapping):
        raise JobStoreError("job state must be a JSON object")
    expected = {
        "schema_version",
        "job_id",
        "status",
        "created_at",
        "updated_at",
        "started_at",
        "completed_at",
        "retry_of",
        "current_stage",
        "cancel_requested",
        "request",
        "result",
        "error",
    }
    if (not expected.issubset(payload) or set(payload) - expected - {"collection_batch_id", "collection_runs"}
            or payload.get("schema_version") != 1):
        raise JobStoreError("job state schema is invalid")

    job_id = payload.get("job_id")
    _validate_job_id(job_id)
    status = payload.get("status")
    if status not in JOB_STATUSES:
        raise JobStoreError("job status is invalid")
    current_stage = payload.get("current_stage")
    if current_stage not in _STAGES:
        raise JobStoreError("job stage is invalid")
    cancel_requested = payload.get("cancel_requested")
    if not isinstance(cancel_requested, bool):
        raise JobStoreError("job cancellation flag is invalid")

    timestamps = {
        key: _validate_timestamp(
            payload.get(key), optional=key in {"started_at", "completed_at"}
        )
        for key in ("created_at", "updated_at", "started_at", "completed_at")
    }
    if status in TERMINAL_JOB_STATUSES and timestamps["completed_at"] is None:
        raise JobStoreError("terminal job has no completion time")
    if status == "running" and timestamps["started_at"] is None:
        raise JobStoreError("running job has no start time")
    if status != "running" and cancel_requested:
        raise JobStoreError("only a running job may have cancellation requested")

    retry_of = payload.get("retry_of")
    if retry_of is not None:
        _validate_job_id(retry_of)
    request = payload.get("request")
    request_fields = {
        "repositories",
        "repository_count",
        "since",
        "until",
        "per_page",
        "max_pages",
    }
    platform_fields = {"platform", "instance_id", "instance_url"}
    optional_fields = {"reuse_source_job_id", "page_resume_v2", "issue_history", "pr_merge_history", "resume_source_job_id", "segmented_plan_id"}
    if (not isinstance(request, Mapping) or not request_fields.issubset(request)
            or set(request) - request_fields - platform_fields - optional_fields
            or (set(request) & platform_fields and not platform_fields.issubset(request))):
        raise JobStoreError("job request is invalid")
    segmented_plan_id = request.get("segmented_plan_id")
    if "segmented_plan_id" in request and (
        not isinstance(segmented_plan_id, str) or not re.fullmatch(r"[0-9a-f]{64}", segmented_plan_id)
    ):
        raise JobStoreError("job segmented plan ID is invalid")
    try:
        plan = preflight_analysis(
            request.get("repositories"),
            request.get("since"),
            request.get("until"),
            per_page=request.get("per_page"),
            max_pages=request.get("max_pages"),
            platform=request.get("platform", "github"), instance_id=request.get("instance_id"), instance_url=request.get("instance_url"),
            reuse_source_job_id=request.get("reuse_source_job_id"),
            page_resume_v2=request.get("page_resume_v2", False), issue_history=request.get("issue_history", False),
            pr_merge_history=request.get("pr_merge_history", False),
            resume_source_job_id=request.get("resume_source_job_id"),
            segmented_plan_id=segmented_plan_id,
        )
    except (TypeError, ValueError) as exc:
        raise JobStoreError("job request is invalid") from exc
    if request.get("repository_count") != len(plan.repositories):
        raise JobStoreError("job repository count is invalid")
    if "reuse_source_job_id" in request and (
        plan.reuse_source_job_id is None or plan.reuse_source_job_id != retry_of or retry_of == job_id
    ):
        raise JobStoreError("job reuse source does not match retry identity")
    if "resume_source_job_id" in request and (
        plan.resume_source_job_id is None or plan.resume_source_job_id != retry_of or retry_of == job_id
    ):
        raise JobStoreError("page resume source does not match retry identity")
    if "page_resume_v2" in request and request["page_resume_v2"] is not True:
        raise JobStoreError("job page resume mode is invalid")
    if "issue_history" in request and request["issue_history"] is not True:
        raise JobStoreError("job issue history mode is invalid")
    if "pr_merge_history" in request and request["pr_merge_history"] is not True:
        raise JobStoreError("job PR merge history mode is invalid")
    collection_batch_id = payload.get("collection_batch_id")
    if "collection_batch_id" in payload and (
        not plan.page_resume_v2 or not isinstance(collection_batch_id, str)
        or not _SAFE_ID_PATTERN.fullmatch(collection_batch_id) or status == "queued"
    ):
        raise JobStoreError("job collection batch ID is invalid")
    collection_runs = payload.get("collection_runs")
    if "collection_runs" in payload and (
        collection_batch_id is None or not isinstance(collection_runs, Mapping) or not collection_runs
        or any(repo not in plan.repositories or not isinstance(run_id, str) or not _SAFE_ID_PATTERN.fullmatch(run_id)
               for repo, run_id in collection_runs.items())
    ):
        raise JobStoreError("job collection runs are invalid")

    result = payload.get("result")
    if result is not None:
        result = _validate_result(result, status, plan)
        if [item["repo"] for item in result["items"]] != list(plan.repositories):
            raise JobStoreError("job result repositories do not match the request")
    error = payload.get("error")
    if error is not None:
        if (
            not isinstance(error, Mapping)
            or set(error) != {"type", "message"}
            or not isinstance(error.get("type"), str)
            or not isinstance(error.get("message"), str)
        ):
            raise JobStoreError("job error is invalid")
        error = {"type": error["type"], "message": error["message"]}

    if status == "queued" and (
        timestamps["started_at"] is not None
        or timestamps["completed_at"] is not None
        or current_stage != "queued"
    ):
        raise JobStoreError("queued job state is inconsistent")
    if status == "running" and (
        timestamps["completed_at"] is not None
        or current_stage not in {"starting", "collection", "pipeline"}
    ):
        raise JobStoreError("running job state is inconsistent")
    if status in {"success", "partial_failure"} and (
        result is None or error is not None or current_stage != "complete"
    ):
        raise JobStoreError("completed job state is inconsistent")
    if status == "failed" and (
        (result is None) == (error is None)
        or current_stage not in {"complete", "failed"}
    ):
        raise JobStoreError("failed job state is inconsistent")
    if status == "interrupted" and (
        result is not None or error is None or current_stage != "interrupted"
    ):
        raise JobStoreError("interrupted job state is inconsistent")
    if status == "cancelled" and (
        result is not None or error is not None or current_stage != "cancelled"
    ):
        raise JobStoreError("cancelled job state is inconsistent")
    if status in {"queued", "running"} and (result is not None or error is not None):
        raise JobStoreError("active job contains a terminal result")

    return JobRecord(
        job_id=job_id,
        status=status,
        created_at=timestamps["created_at"],
        updated_at=timestamps["updated_at"],
        started_at=timestamps["started_at"],
        completed_at=timestamps["completed_at"],
        retry_of=retry_of,
        current_stage=current_stage,
        cancel_requested=cancel_requested,
        plan=plan,
        result=result,
        error=error,
        collection_batch_id=collection_batch_id,
        collection_runs=dict(collection_runs) if collection_runs is not None else None,
    )


def _validate_result(payload: Any, job_status: str, plan: AnalysisPlan | None = None) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise JobStoreError("job result is invalid")
    required = {
        "batch_id",
        "report_id",
        "status",
        "collection_status",
        "repository_count",
        "success_count",
        "failure_count",
        "items",
    }
    if set(payload) != required or payload.get("status") != job_status:
        raise JobStoreError("job result schema is invalid")
    for key in ("batch_id", "report_id"):
        value = payload.get(key)
        if not isinstance(value, str) or not _SAFE_ID_PATTERN.fullmatch(value):
            raise JobStoreError("job result identity is invalid")
    if payload["batch_id"] != payload["report_id"]:
        raise JobStoreError("job result identities do not match")
    if payload.get("collection_status") not in {"success", "partial_failure", "failed"}:
        raise JobStoreError("job collection status is invalid")
    items = payload.get("items")
    counts = [
        payload.get(key)
        for key in ("repository_count", "success_count", "failure_count")
    ]
    if (
        not isinstance(items, list)
        or any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in counts
        )
        or counts[0] != len(items)
        or counts[1] + counts[2] != counts[0]
    ):
        raise JobStoreError("job result counts are invalid")
    item_success_count = 0
    for item in items:
        if (
            not isinstance(item, Mapping)
            or set(item) not in ({"repo", "source_run_id", "status", "stages", "errors"},
                                {"repo", "source_run_id", "status", "stages", "errors", "repository_identity"})
            or not isinstance(item.get("repo"), str)
            or item.get("status") not in {"success", "partial_failure", "failed"}
        ):
            raise JobStoreError("job result item is invalid")
        if "repository_identity" in item:
            from project_health.platforms import normalize_platform_repository, validate_repository_identity
            try:
                identity = validate_repository_identity(item["repository_identity"])
                normalize_platform_repository(item["repo"], identity["platform"], identity["instance_url"])
            except ValueError as exc:
                raise JobStoreError("job result platform identity is invalid") from exc
            if plan is not None and (identity["platform"] != plan.platform or identity["instance_url"] != plan.instance_url):
                raise JobStoreError("job result instance does not match the request")
        elif plan is not None and plan.platform != "github" and item.get("status") != "failed":
            raise JobStoreError("platform job result identity is missing")
        elif not _REPOSITORY_PATTERN.fullmatch(item["repo"]):
            # A failed GitLab lookup has no remote identity yet; allow its validated namespace path.
            if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)+", item["repo"]) or ".." in item["repo"]:
                raise JobStoreError("job result repository is invalid")
        source_run_id = item.get("source_run_id")
        if source_run_id is not None and (
            not isinstance(source_run_id, str)
            or not _SAFE_ID_PATTERN.fullmatch(source_run_id)
        ):
            raise JobStoreError("job result run identity is invalid")
        stages = item.get("stages")
        if not isinstance(stages, Mapping) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in stages.items()
        ):
            raise JobStoreError("job result stages are invalid")
        errors = item.get("errors")
        if not isinstance(errors, list):
            raise JobStoreError("job result errors are invalid")
        for error in errors:
            if (
                not isinstance(error, Mapping)
                or set(error) != {"stage", "type", "message"}
                or not all(isinstance(value, str) for value in error.values())
            ):
                raise JobStoreError("job result error is invalid")
        item_success_count += item["status"] == "success"
    if item_success_count != counts[1]:
        raise JobStoreError("job result success count is invalid")
    if job_status == "success" and counts[2] != 0:
        raise JobStoreError("successful job contains failures")
    if job_status == "partial_failure" and not ((counts[1] and counts[2]) or any(i["status"] == "partial_failure" for i in items)):
        raise JobStoreError("partial failure counts are invalid")
    if job_status == "failed" and counts[1] != 0:
        raise JobStoreError("failed job contains successful repositories")
    return dict(payload)


def resolve_page_resume_runs(store: JobStore, plan: AnalysisPlan, raw_root: Path) -> dict[str, Path | None]:
    """Resolve only checkpoints registered by the explicitly selected source job."""
    if plan.resume_source_job_id is None or not plan.page_resume_v2:
        raise JobStateError("page resume source is missing")
    original = store.get(plan.resume_source_job_id)
    fields = ("platform", "instance_id", "instance_url", "since", "until", "per_page", "max_pages")
    if (original.status not in RETRYABLE_JOB_STATUSES or not original.plan.page_resume_v2
            or original.collection_batch_id is None
            or any(getattr(original.plan, name) != getattr(plan, name) for name in fields)
            or not set(plan.repositories).issubset(_retry_repositories(original))):
        raise JobStateError("page resume source request has changed")
    root = Path(os.path.abspath(raw_root))
    batch = root / "batches" / original.collection_batch_id / "manifest.json"
    if not _contained_without_reparse(batch, root):
        raise JobStateError("page resume batch path is unsafe")
    try:
        if batch.stat().st_size > 1024 * 1024:
            raise ValueError("batch manifest too large")
        payload = json.loads(batch.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise JobStateError("page resume batch is unavailable") from exc
    expected_request = {"repositories": list(original.plan.repositories),
                        "since": original.plan.since.isoformat(), "until": original.plan.until.isoformat(),
                        "per_page": original.plan.per_page, "max_pages": original.plan.max_pages}
    if (not isinstance(payload, Mapping) or payload.get("schema_version") != 2
            or payload.get("batch_id") != original.collection_batch_id
            or payload.get("platform") != "github" or payload.get("instance_url") != "https://github.com"
            or payload.get("instance_id") != "github-com" or payload.get("request") != expected_request
            or not isinstance(payload.get("items"), list)):
        raise JobStateError("page resume batch does not match the source job")
    found: dict[str, Path | None] = {}
    seen: set[str] = set()
    for index_number, item in enumerate(payload["items"]):
        if (not isinstance(item, Mapping) or item.get("repo") not in original.plan.repositories
                or index_number >= len(original.plan.repositories)
                or item.get("repo") != original.plan.repositories[index_number]
                or item["repo"] in seen or item.get("status") not in {"running", "failed", "partial_failure"}
                or (item.get("status") == "running" and index_number != len(payload["items"]) - 1)):
            raise JobStateError("page resume batch item is invalid")
        repo = item["repo"]
        seen.add(repo)
        if "run_id" not in item and "run_directory" not in item:
            if repo in plan.repositories:
                found[repo] = None
            continue
        run_id = item.get("run_id")
        if not isinstance(run_id, str) or not _SAFE_ID_PATTERN.fullmatch(run_id):
            raise JobStateError("page resume run ID is invalid")
        relative = f"{repo.replace('/', '__')}/{run_id}"
        if item.get("run_directory") != relative:
            raise JobStateError("page resume run identity is invalid")
        registered_run = (original.collection_runs or {}).get(repo)
        if registered_run != run_id:
            if registered_run is None and item["status"] == "running":
                if repo in plan.repositories:
                    found[repo] = None
                continue
            raise JobStateError("page resume run does not match its source job")
        candidate = root / repo.replace("/", "__") / run_id
        index = candidate / "commits.pages.index.json"
        if not _contained_without_reparse(index, root):
            raise JobStateError("page resume checkpoint path is unsafe")
        if repo in plan.repositories and index.is_file():
            found[repo] = candidate
        elif repo in plan.repositories:
            found[repo] = None
    if any(repo not in seen for repo in (original.collection_runs or {})):
        raise JobStateError("page resume batch is missing a registered run")
    if not found:
        raise JobStateError("no recorded page checkpoint is available for this retry")
    return found


def resolve_retry_source_runs(store: JobStore, plan: AnalysisPlan, raw_root: Path) -> dict[str, Path]:
    """Resolve only the retry's own recorded runs inside this workspace's raw root.

    Files and current remote access are rechecked by the collector immediately
    before reuse. Missing recorded runs fall back to fresh collection; unsafe
    paths or a changed source job fail before any network operation.
    """
    if plan.reuse_source_job_id is None:
        return {}
    original = store.get(plan.reuse_source_job_id)
    if original.status not in RETRYABLE_JOB_STATUSES:
        raise JobStateError("resource reuse source is not retryable")
    attributes = ("platform", "instance_id", "instance_url", "since", "until", "per_page", "max_pages")
    if any(getattr(original.plan, name) != getattr(plan, name) for name in attributes):
        raise JobStateError("resource reuse source request has changed")
    if not set(plan.repositories).issubset(_retry_repositories(original)):
        raise JobStateError("resource reuse repositories do not match the source job")
    raw_root = Path(os.path.abspath(raw_root))
    if not _contained_without_reparse(raw_root, raw_root):
        raise JobStateError("resource reuse source path is unsafe")
    result: dict[str, Path] = {}
    for item in (original.result or {}).get("items", []):
        repo = item["repo"]
        run_id = item.get("source_run_id")
        if repo not in plan.repositories or run_id is None:
            continue
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", run_id):
            raise JobStateError("resource reuse source run ID is invalid")
        if plan.platform == "github":
            directory = repo.replace("/", "__")
        else:
            from project_health.platforms import validate_repository_identity
            try:
                identity = validate_repository_identity(item.get("repository_identity"))
            except (TypeError, ValueError) as exc:
                raise JobStateError("resource reuse source identity is missing") from exc
            if identity["path"] != repo or identity["platform"] != plan.platform or identity["instance_url"] != plan.instance_url:
                raise JobStateError("resource reuse source identity has changed")
            directory = identity["repository_id"]
        candidate = raw_root / directory / run_id
        if not _contained_without_reparse(candidate, raw_root):
            raise JobStateError("resource reuse source path is unsafe")
        result[repo] = candidate
    return result


def preview_retry_resource_reuse(store: JobStore, job_id: str, raw_root: Path) -> dict[str, Any]:
    """Inspect local candidate evidence without claiming current network access."""
    from project_health.ingestion.platform_collector import _load_reuse_source, _inspect_resource_file
    from project_health.ingestion.resource_reuse import (
        RESOURCE_FILENAMES, evaluate_resource_reuse, validate_request_descriptor,
    )

    original = store.get(job_id)
    if original.plan.segmented_plan_id is not None:
        raise JobStateError("segmented jobs do not support resource reuse")
    plan = replace(original.plan, repositories=tuple(_retry_repositories(original)), reuse_source_job_id=job_id)
    sources = resolve_retry_source_runs(store, plan, raw_root)
    items = []
    for repo in plan.repositories:
        source = _load_reuse_source(sources[repo], None) if repo in sources else None
        source_manifest = (source or {}).get("manifest", {})
        rows = []
        for resource, filename in RESOURCE_FILENAMES.items():
            reason = (source or {}).get("reason_code", "source_run_not_recorded")
            decision = {"eligible": False, "reason_code": reason}
            try:
                if source and "manifest" in source:
                    descriptor = validate_request_descriptor(source_manifest.get("resource_reuse", {}).get("request"))
                    if descriptor["platform"] != plan.platform or descriptor["instance_url"] != plan.instance_url or descriptor["repository_identity"]["path"] != repo:
                        raise ValueError("source identity mismatch")
                    descriptor.update(since=plan.since.isoformat(), until=plan.until.isoformat(),
                                      per_page=plan.per_page, max_pages=plan.max_pages)
                    if plan.platform == "github" and not plan.page_resume_v2:
                        descriptor["release_page_policy"] = "exhaust"
                    observed = _inspect_resource_file(source["run_dir"], filename, None)
                    decision = evaluate_resource_reuse(
                        source_manifest, source_run_id=source["run_id"], resource=resource,
                        target_request=descriptor,
                        observed_file={key: observed[key] for key in ("sha256", "byte_count", "record_count")},
                        current_access="confirmed",  # Local qualification only; explicitly pending below.
                        reused_at=_format_timestamp(datetime.now(timezone.utc)),
                    )
            except Exception:
                decision = {"eligible": False, "reason_code": "source_evidence_invalid"}
            record = decision.get("reuse_record") or {}
            rows.append({"resource": resource, "candidate": decision["eligible"],
                         "reason_code": decision["reason_code"],
                         "source_snapshot_at": record.get("source_snapshot_at")})
        items.append({"repo": repo, "source_run_id": source.get("run_id") if source else None, "resources": rows})
    return {"schema_version": 1, "source_job_id": job_id, "network_checked": False,
            "current_access": "pending", "candidate_count": sum(row["candidate"] for item in items for row in item["resources"]),
            "items": items}


def _retry_repositories(record: JobRecord) -> list[str]:
    if record.result is not None:
        failed = [
            item["repo"]
            for item in record.result["items"]
            if item.get("status") in {"failed", "partial_failure"}
        ]
        if failed:
            return failed
        if record.status == "partial_failure":
            raise JobStateError("partial failure has no failed repositories")
    return list(record.plan.repositories)


def _validate_job_id(
    value: Any,
    *,
    error_type: type[JobError] = JobStoreError,
) -> None:
    if not isinstance(value, str) or not _JOB_ID_PATTERN.fullmatch(value):
        raise error_type("job ID is invalid")


def _analysis_runner_lock_paths(paths: AnalysisPaths) -> tuple[Path, ...]:
    """Create one stable lease per output root so any shared root is serialized."""

    roots = {
        path.resolve()
        for path in (
            paths.raw_root,
            paths.processed_root,
            paths.curated_root,
            paths.reports_root,
            paths.projection_root,
        )
        if path is not None
    }
    locks: list[Path] = []
    for root in roots:
        identity = os.path.normcase(str(root)).encode("utf-8")
        digest = hashlib.sha256(identity).hexdigest()[:16]
        locks.append(root.parent / "runtime" / f".analysis-{digest}.lock")
    return tuple(sorted(locks, key=lambda path: os.path.normcase(str(path))))


def _validate_timestamp(value: Any, *, optional: bool) -> str | None:
    if value is None and optional:
        return None
    if not isinstance(value, str) or not value.endswith("Z"):
        raise JobStoreError("job timestamp is invalid")
    try:
        datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise JobStoreError("job timestamp is invalid") from exc
    return value


def _parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value[:-1] + "+00:00")


def _new_job_id() -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ").lower()
    return f"job-{timestamp}-{uuid4().hex[:8]}"


def _format_timestamp(value: datetime) -> str:
    return (
        value.astimezone(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )
