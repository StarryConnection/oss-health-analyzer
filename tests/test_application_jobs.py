from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
import json
import multiprocessing
from pathlib import Path
import threading
import time
from typing import Any

import pytest

from project_health.application import analysis as analysis_module
from project_health.application.analysis import (
    AnalysisCancelled,
    AnalysisError,
    AnalysisItemResult,
    AnalysisPaths,
    AnalysisResult,
    preflight_analysis,
    run_analysis,
)
from project_health.application.jobs import (
    JobRecord,
    JobStateError,
    JobStore,
    JobStoreError,
    RunnerBusyError,
    SerialJobRunner,
)


def make_result(statuses: list[tuple[str, str]]) -> AnalysisResult:
    success_count = sum(status == "success" for _, status in statuses)
    failure_count = len(statuses) - success_count
    if failure_count == 0:
        status = "success"
    elif success_count:
        status = "partial_failure"
    else:
        status = "failed"
    return AnalysisResult(
        batch_id="batch-001",
        report_id="batch-001",
        status=status,
        collection_status="success" if failure_count == 0 else "failed",
        repository_count=len(statuses),
        success_count=success_count,
        failure_count=failure_count,
        items=tuple(
            AnalysisItemResult(
                repo=repo,
                source_run_id=f"run-{index:03d}" if item_status == "success" else None,
                status=item_status,
                stages=(("processing", item_status),),
                errors=(),
            )
            for index, (repo, item_status) in enumerate(statuses, start=1)
        ),
    )


def ids(*values: str) -> Callable[[], str]:
    iterator = iter(values)
    return lambda: next(iterator)


def analysis_paths(root: Path, projection_root: Path | None = None) -> AnalysisPaths:
    return AnalysisPaths(
        raw_root=root / "raw",
        processed_root=root / "processed",
        curated_root=root / "curated",
        reports_root=root / "reports",
        projection_root=projection_root,
    )


def hold_runner_in_child(
    store_root: str,
    output_root: str,
    ready: Any,
    release: Any,
    projection_root: str | None = None,
) -> None:
    store = JobStore(Path(store_root), id_factory=ids("job-child"))
    plan = preflight_analysis("child/repo", "2026-01-01", "2026-01-31")
    store.create(plan)

    def execute(
        record: JobRecord,
        cancel_check: Callable[[], bool],
        stage_callback: Callable[[str], None],
    ) -> AnalysisResult:
        stage_callback("collection")
        ready.set()
        if not release.wait(10):
            raise RuntimeError("parent did not release child runner")
        return make_result([(record.plan.repositories[0], "success")])

    runner = SerialJobRunner(
        store,
        executor=execute,
        paths=analysis_paths(Path(output_root), Path(projection_root) if projection_root else None),
        poll_interval=0.01,
    )
    runner.start()
    wait_until(lambda: store.get("job-child").status == "success", timeout=12)
    runner.stop()


def wait_until(predicate: Callable[[], bool], timeout: float = 2.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("condition was not reached before timeout")


def test_job_store_writes_atomic_validated_public_state(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs", id_factory=ids("job-001"))
    plan = preflight_analysis("fastapi/fastapi", "2026-01-01", "2026-01-31")

    record = store.create(plan)

    job_file = store.root / "job-001.json"
    payload = json.loads(job_file.read_text(encoding="utf-8"))
    serialized = json.dumps(payload)
    assert record.status == "queued"
    assert store.get("job-001") == record
    assert payload["request"]["repositories"] == ["fastapi/fastapi"]
    assert not list(store.root.glob("*.partial"))
    assert str(tmp_path) not in serialized
    assert "GITHUB_TOKEN" not in serialized


def test_job_store_rejects_unsafe_identity_and_invalid_schema(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs", id_factory=ids("job-001"))
    record = store.create(
        preflight_analysis("fastapi/fastapi", "2026-01-01", "2026-01-31")
    )

    with pytest.raises(JobStateError, match="job ID is invalid"):
        store.get("../escape")

    path = store.root / f"{record.job_id}.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["schema_version"] = 2
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(JobStoreError, match="schema"):
        store.get(record.job_id)


def test_job_list_rejects_invalid_filename_as_store_corruption(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs")
    (store.root / "INVALID.json").write_text("{}", encoding="utf-8")

    with pytest.raises(JobStoreError, match="filename"):
        store.list()


def test_failed_atomic_replace_preserves_previous_job_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = JobStore(tmp_path / "jobs", id_factory=ids("job-001"))
    store.create(
        preflight_analysis("fastapi/fastapi", "2026-01-01", "2026-01-31")
    )
    original_replace = Path.replace

    def fail_partial_replace(path: Path, target: Path) -> Path:
        if path.name.endswith(".partial"):
            raise OSError("simulated replace failure")
        return original_replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_partial_replace)

    with pytest.raises(JobStoreError, match="unable to write job state"):
        store.claim_next()

    assert store.get("job-001").status == "queued"
    assert not list(store.root.glob("*.partial"))


def test_recovery_marks_only_running_jobs_interrupted(tmp_path: Path) -> None:
    store = JobStore(
        tmp_path / "jobs",
        id_factory=ids("job-001", "job-002"),
    )
    plan = preflight_analysis(
        "fastapi/fastapi",
        "2026-01-01",
        "2026-01-31",
        per_page=50,
        max_pages=20,
    )
    running = store.create(plan)
    queued = store.create(plan)
    assert store.claim_next().job_id == running.job_id

    recovery_store = JobStore(store.root, id_factory=ids("job-retry"))
    recovered = recovery_store.recover_running()
    retry = recovery_store.retry(running.job_id)

    assert [record.job_id for record in recovered] == [running.job_id]
    assert store.get(running.job_id).status == "interrupted"
    assert store.get(running.job_id).error == {
        "type": "Interrupted",
        "message": "application stopped before the task completed",
    }
    assert store.get(queued.job_id).status == "queued"
    assert retry.retry_of == running.job_id
    assert retry.plan.to_dict() == plan.to_dict()
    assert recovery_store.get(running.job_id).status == "interrupted"


def test_idle_runner_recovery_uses_lease_and_preserves_queued_jobs(
    tmp_path: Path,
) -> None:
    store = JobStore(
        tmp_path / "jobs",
        id_factory=ids("job-stale", "job-queued"),
    )
    plan = preflight_analysis("one/repo", "2026-01-01", "2026-01-31")
    stale = store.create(plan)
    queued = store.create(plan)
    assert store.claim_next().job_id == stale.job_id
    runner = SerialJobRunner(store, paths=analysis_paths(tmp_path / "outputs"))

    assert runner.recover_running_if_idle() is True

    assert runner.is_running is False
    assert store.get(stale.job_id).status == "interrupted"
    assert store.get(queued.job_id).status == "queued"


def test_recovery_skips_when_another_same_root_runner_holds_lease(
    tmp_path: Path,
) -> None:
    store = JobStore(tmp_path / "jobs", id_factory=ids("job-active"))
    store.create(preflight_analysis("one/repo", "2026-01-01", "2026-01-31"))
    entered = threading.Event()
    release = threading.Event()

    def blocking(
        record: JobRecord,
        cancel_check: Callable[[], bool],
        stage_callback: Callable[[str], None],
    ) -> AnalysisResult:
        entered.set()
        if not release.wait(3):
            raise AssertionError("active runner was not released")
        return make_result([(record.plan.repositories[0], "success")])

    paths = analysis_paths(tmp_path / "shared-outputs")
    active_runner = SerialJobRunner(store, executor=blocking, paths=paths)
    recovery_runner = SerialJobRunner(store, paths=paths)
    active_runner.start()
    try:
        assert entered.wait(2)
        assert store.get("job-active").status == "running"

        assert recovery_runner.recover_running_if_idle() is False
        assert store.get("job-active").status == "running"
    finally:
        release.set()
        active_runner.stop(wait=True, timeout=3)

    assert store.get("job-active").status == "success"


def test_runner_start_waits_for_same_instance_recovery(tmp_path: Path) -> None:
    store = JobStore(
        tmp_path / "jobs",
        id_factory=ids("job-stale", "job-queued"),
    )
    plan = preflight_analysis("one/repo", "2026-01-01", "2026-01-31")
    stale = store.create(plan)
    queued = store.create(plan)
    assert store.claim_next().job_id == stale.job_id
    recovery_entered = threading.Event()
    allow_recovery = threading.Event()
    execution_entered = threading.Event()
    release_execution = threading.Event()
    recover = store.recover_running

    def slow_recover() -> list[JobRecord]:
        recovery_entered.set()
        if not allow_recovery.wait(2):
            raise AssertionError("recovery was not released")
        return recover()

    store.recover_running = slow_recover  # type: ignore[method-assign]

    def execute(
        record: JobRecord,
        cancel_check: Callable[[], bool],
        stage_callback: Callable[[str], None],
    ) -> AnalysisResult:
        assert store.get(stale.job_id).status == "interrupted"
        execution_entered.set()
        if not release_execution.wait(3):
            raise AssertionError("queued execution was not released")
        return make_result([(record.plan.repositories[0], "success")])

    runner = SerialJobRunner(
        store,
        executor=execute,
        paths=analysis_paths(tmp_path / "outputs"),
    )
    recovery_result: list[bool] = []
    recovery_thread = threading.Thread(
        target=lambda: recovery_result.append(runner.recover_running_if_idle())
    )
    recovery_thread.start()
    assert recovery_entered.wait(2)
    start_thread = threading.Thread(target=runner.start)
    start_thread.start()
    try:
        assert not execution_entered.wait(0.1)
        assert store.get(stale.job_id).status == "running"
        allow_recovery.set()
        assert execution_entered.wait(2)
    finally:
        allow_recovery.set()
        release_execution.set()
        recovery_thread.join(2)
        start_thread.join(2)
        runner.stop(wait=True, timeout=2)

    assert not recovery_thread.is_alive()
    assert not start_thread.is_alive()
    assert recovery_result == [True]
    assert store.get(stale.job_id).status == "interrupted"
    assert store.get(queued.job_id).status == "success"


def test_fifo_order_is_stable_when_clock_values_are_equal(tmp_path: Path) -> None:
    fixed = datetime(2026, 1, 1, tzinfo=timezone.utc)
    store = JobStore(
        tmp_path / "jobs",
        id_factory=ids("job-z", "job-a"),
        clock=lambda: fixed,
    )
    first = store.create(
        preflight_analysis("first/repo", "2026-01-01", "2026-01-31")
    )
    second = store.create(
        preflight_analysis("second/repo", "2026-01-01", "2026-01-31")
    )

    claimed = store.claim_next()

    assert first.created_at < second.created_at
    assert claimed.job_id == first.job_id


def test_background_runner_is_fifo_and_never_overlaps_jobs(tmp_path: Path) -> None:
    store = JobStore(
        tmp_path / "jobs",
        id_factory=ids("job-001", "job-002", "job-003"),
    )
    order: list[str] = []
    active = 0
    maximum_active = 0
    guard = threading.Lock()

    def execute(
        record: JobRecord,
        cancel_check: Callable[[], bool],
        stage_callback: Callable[[str], None],
    ) -> AnalysisResult:
        nonlocal active, maximum_active
        assert cancel_check() is False
        stage_callback("collection")
        with guard:
            active += 1
            maximum_active = max(maximum_active, active)
        order.append(record.plan.repositories[0])
        time.sleep(0.02)
        with guard:
            active -= 1
        stage_callback("pipeline")
        return make_result([(record.plan.repositories[0], "success")])

    for repo in ("one/repo", "two/repo", "three/repo"):
        store.create(preflight_analysis(repo, "2026-01-01", "2026-01-31"))
    runner = SerialJobRunner(
        store,
        executor=execute,
        paths=analysis_paths(tmp_path / "outputs"),
        poll_interval=0.01,
    )
    runner.start()
    wait_until(lambda: all(record.status == "success" for record in store.list()))
    runner.stop()

    assert order == ["one/repo", "two/repo", "three/repo"]
    assert maximum_active == 1
    assert runner.is_running is False


def test_runner_stop_cancels_active_job_and_releases_lease_before_return(
    tmp_path: Path,
) -> None:
    store = JobStore(
        tmp_path / "jobs",
        id_factory=ids("job-active", "job-queued"),
    )
    plan = preflight_analysis("one/repo", "2026-01-01", "2026-01-31")
    active = store.create(plan)
    queued = store.create(plan)
    collection_started = threading.Event()
    release_collection = threading.Event()
    stop_started = threading.Event()
    stop_finished = threading.Event()
    stages: list[str] = []

    def execute(
        record: JobRecord,
        cancel_check: Callable[[], bool],
        stage_callback: Callable[[str], None],
    ) -> AnalysisResult:
        stage_callback("collection")
        stages.append("collection")
        collection_started.set()
        if not release_collection.wait(5):
            raise AssertionError("collection was not released")
        stage_callback("pipeline")
        stages.append("pipeline")
        return make_result([(record.plan.repositories[0], "success")])

    runner = SerialJobRunner(
        store,
        executor=execute,
        paths=analysis_paths(tmp_path / "outputs"),
        poll_interval=0.01,
    )
    runner.start()
    try:
        assert collection_started.wait(2)

        def stop_runner() -> None:
            stop_started.set()
            runner.stop(wait=True, timeout=None)
            stop_finished.set()

        stop_thread = threading.Thread(target=stop_runner)
        stop_thread.start()
        assert stop_started.wait(2)
        wait_until(lambda: store.get(active.job_id).cancel_requested)

        assert not stop_finished.is_set()
        assert store.get(active.job_id).status == "running"
        assert store.get(queued.job_id).status == "queued"

        release_collection.set()
        stop_thread.join(3)
        assert not stop_thread.is_alive()
        assert stop_finished.is_set()
    finally:
        release_collection.set()
        runner.stop(wait=True, timeout=3)

    assert store.get(active.job_id).status == "cancelled"
    assert store.get(queued.job_id).status == "queued"
    assert stages == ["collection"]
    assert runner.is_running is False

    next_runner = SerialJobRunner(
        store,
        executor=lambda record, *_: make_result(
            [(record.plan.repositories[0], "success")]
        ),
        paths=analysis_paths(tmp_path / "outputs"),
    )
    assert next_runner.run_next().job_id == queued.job_id


def test_partial_failure_retry_contains_only_failed_repositories(tmp_path: Path) -> None:
    store = JobStore(
        tmp_path / "jobs",
        id_factory=ids("job-original", "job-retry"),
    )
    original = store.create(
        preflight_analysis(
            ["one/repo", "two/repo", "three/repo"],
            "2026-01-01",
            "2026-02-28",
            per_page=50,
            max_pages=20,
        )
    )
    store.claim_next()
    store.complete(
        original.job_id,
        make_result(
            [
                ("one/repo", "success"),
                ("two/repo", "failed"),
                ("three/repo", "failed"),
            ]
        ),
    )

    retry = store.retry(original.job_id)

    assert retry.job_id != original.job_id
    assert retry.retry_of == original.job_id
    assert retry.status == "queued"
    assert retry.plan.repositories == ("two/repo", "three/repo")
    assert retry.plan.per_page == 50
    assert retry.plan.max_pages == 20
    assert store.get(original.job_id).status == "partial_failure"


def test_successful_job_cannot_be_retried(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs", id_factory=ids("job-001"))
    record = store.create(
        preflight_analysis("one/repo", "2026-01-01", "2026-01-31")
    )
    store.claim_next()
    store.complete(record.job_id, make_result([("one/repo", "success")]))

    with pytest.raises(JobStateError, match="not retryable"):
        store.retry(record.job_id)


def test_queued_and_running_jobs_cancel_at_safe_boundaries(tmp_path: Path) -> None:
    store = JobStore(
        tmp_path / "jobs",
        id_factory=ids("job-queued", "job-running"),
    )
    plan = preflight_analysis("one/repo", "2026-01-01", "2026-01-31")
    queued = store.create(plan)
    assert store.request_cancel(queued.job_id).status == "cancelled"

    running = store.create(plan)

    def execute(
        record: JobRecord,
        cancel_check: Callable[[], bool],
        stage_callback: Callable[[str], None],
    ) -> AnalysisResult:
        stage_callback("collection")
        assert cancel_check() is False
        store.request_cancel(record.job_id)
        stage_callback("pipeline")
        raise AssertionError("pipeline stage must not start after cancellation")

    result = SerialJobRunner(
        store,
        executor=execute,
        paths=analysis_paths(tmp_path / "outputs"),
    ).run_next()

    assert result.job_id == running.job_id
    assert result.status == "cancelled"
    assert result.cancel_requested is False
    assert result.result is None


def test_running_cancel_waits_for_active_collection_before_safe_boundary(
    tmp_path: Path,
) -> None:
    store = JobStore(tmp_path / "jobs", id_factory=ids("job-001"))
    store.create(
        preflight_analysis("one/repo", "2026-01-01", "2026-01-31")
    )
    request_started = threading.Event()
    release_request = threading.Event()
    stages: list[str] = []

    def execute(
        record: JobRecord,
        cancel_check: Callable[[], bool],
        stage_callback: Callable[[str], None],
    ) -> AnalysisResult:
        stage_callback("collection")
        stages.append("collection")
        request_started.set()
        assert release_request.wait(2)
        if cancel_check():
            raise AnalysisCancelled("cancelled after active request completed")
        stage_callback("pipeline")
        stages.append("pipeline")
        return make_result([(record.plan.repositories[0], "success")])

    runner = SerialJobRunner(
        store,
        executor=execute,
        paths=analysis_paths(tmp_path / "outputs"),
        poll_interval=0.01,
    )
    runner.start()
    assert request_started.wait(2)
    requested = runner.cancel("job-001")

    assert requested.status == "running"
    assert requested.cancel_requested is True
    assert store.get("job-001").status == "running"

    release_request.set()
    wait_until(lambda: store.get("job-001").status == "cancelled")
    runner.stop()
    assert stages == ["collection"]


def test_runner_redacts_fatal_errors_and_retry_uses_original_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = "github_pat_" + "x" * 24
    store = JobStore(
        tmp_path / "jobs", id_factory=ids("job-original", "job-retry")
    )
    original = store.create(
        preflight_analysis(
            ["one/repo", "two/repo"], "2026-01-01", "2026-01-31"
        )
    )
    monkeypatch.setenv("GITHUB_TOKEN", secret)

    def fail(*_: Any) -> AnalysisResult:
        raise RuntimeError(f"{secret} https://private.example/api {tmp_path}")

    failed = SerialJobRunner(
        store,
        executor=fail,
        paths=analysis_paths(tmp_path / "outputs"),
    ).run_next()
    retry = store.retry(original.job_id)
    serialized = (store.root / f"{original.job_id}.json").read_text(encoding="utf-8")

    assert failed.status == "failed"
    assert failed.error["type"] == "RuntimeError"
    assert "[REDACTED]" in failed.error["message"]
    assert "[URL]" in failed.error["message"]
    assert secret not in serialized
    assert "private.example" not in serialized
    assert str(tmp_path) not in serialized
    assert retry.plan.repositories == ("one/repo", "two/repo")


def test_invalid_executor_result_becomes_valid_failed_job(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs", id_factory=ids("job-001"))
    store.create(
        preflight_analysis("one/repo", "2026-01-01", "2026-01-31")
    )
    invalid = AnalysisResult(
        batch_id="batch-001",
        report_id="batch-001",
        status="success",
        collection_status="success",
        repository_count=2,
        success_count=2,
        failure_count=0,
        items=make_result([("one/repo", "success")]).items,
    )

    failed = SerialJobRunner(
        store,
        executor=lambda *args: invalid,
        paths=analysis_paths(tmp_path / "outputs"),
    ).run_next()

    assert failed.status == "failed"
    assert failed.error["type"] == "JobStoreError"
    assert store.get("job-001").status == "failed"


def test_store_redacts_item_errors_before_persisting_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = "github_pat_" + "y" * 24
    store = JobStore(tmp_path / "jobs", id_factory=ids("job-001"))
    record = store.create(
        preflight_analysis("one/repo", "2026-01-01", "2026-01-31")
    )
    store.claim_next()
    monkeypatch.setenv("GITHUB_TOKEN", secret)
    failed = AnalysisResult(
        batch_id="batch-001",
        report_id="batch-001",
        status="failed",
        collection_status="failed",
        repository_count=1,
        success_count=0,
        failure_count=1,
        items=(
            AnalysisItemResult(
                repo="one/repo",
                source_run_id=None,
                status="failed",
                stages=(("processing", "failed"),),
                errors=(
                    AnalysisError(
                        stage="processing",
                        error_type="RuntimeError",
                        message=f"{secret} https://private.example/api {tmp_path}",
                    ),
                ),
            ),
        ),
    )

    completed = store.complete(record.job_id, failed)
    serialized = (store.root / "job-001.json").read_text(encoding="utf-8")

    message = completed.result["items"][0]["errors"][0]["message"]
    assert "[REDACTED]" in message
    assert "[URL]" in message
    assert secret not in serialized
    assert "private.example" not in serialized
    assert str(tmp_path) not in serialized


def test_second_runner_is_rejected_while_worker_lease_is_held(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs-one", id_factory=ids("job-001"))
    other_store = JobStore(tmp_path / "jobs-two", id_factory=ids("job-002"))
    plan = preflight_analysis("one/repo", "2026-01-01", "2026-01-31")
    store.create(plan)
    other_store.create(plan)
    entered = threading.Event()
    release = threading.Event()

    def blocking(
        record: JobRecord,
        cancel_check: Callable[[], bool],
        stage_callback: Callable[[str], None],
    ) -> AnalysisResult:
        entered.set()
        release.wait(2)
        return make_result([(record.plan.repositories[0], "success")])

    paths = analysis_paths(tmp_path / "outputs-one")
    other_paths = AnalysisPaths(
        raw_root=tmp_path / "outputs-two" / "raw",
        processed_root=paths.processed_root,
        curated_root=tmp_path / "outputs-two" / "curated",
        reports_root=tmp_path / "outputs-two" / "reports",
    )
    first = SerialJobRunner(store, executor=blocking, paths=paths, poll_interval=0.01)
    first.start()
    assert entered.wait(2)
    second = SerialJobRunner(other_store, executor=blocking, paths=other_paths)

    with pytest.raises(RunnerBusyError, match="another local job runner"):
        second.run_next()

    release.set()
    wait_until(lambda: store.get("job-001").status == "success")
    first.stop()


@pytest.mark.parametrize("only_share_projection", [False, True])
def test_runner_output_leases_are_enforced_across_processes(
    tmp_path: Path, only_share_projection: bool,
) -> None:
    context = multiprocessing.get_context("spawn")
    ready = context.Event()
    release = context.Event()
    output_root = tmp_path / "shared-outputs"
    projection = tmp_path / "shared-monthly" if only_share_projection else None
    parent_root = tmp_path / "parent-outputs" if only_share_projection else output_root
    process = context.Process(
        target=hold_runner_in_child,
        args=(str(tmp_path / "child-jobs"), str(output_root), ready, release, str(projection) if projection else None),
    )
    process.start()
    try:
        assert ready.wait(10)
        store = JobStore(tmp_path / "parent-jobs", id_factory=ids("job-parent"))
        store.create(
            preflight_analysis("parent/repo", "2026-01-01", "2026-01-31")
        )
        runner = SerialJobRunner(store, paths=analysis_paths(parent_root, projection))
        with pytest.raises(RunnerBusyError, match="another local job runner"):
            runner.run_next()
    finally:
        release.set()
        process.join(12)
        if process.is_alive():
            process.terminate()
            process.join(5)
    assert process.exitcode == 0


def test_analysis_cancellation_stops_between_collection_and_pipeline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = AnalysisPaths(
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
        curated_root=tmp_path / "curated",
        reports_root=tmp_path / "reports",
    )
    cancelled = False
    stages: list[str] = []

    def collect(*_: Any, **__: Any) -> Path:
        nonlocal cancelled
        batch = paths.raw_root / "batches" / "batch-001"
        batch.mkdir(parents=True)
        cancelled = True
        return batch

    monkeypatch.setattr(analysis_module, "run_batch_config", collect)
    monkeypatch.setattr(
        analysis_module,
        "run_batch_pipeline",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("pipeline must not start after cancellation")
        ),
    )

    with pytest.raises(AnalysisCancelled):
        run_analysis(
            preflight_analysis("one/repo", "2026-01-01", "2026-01-31"),
            paths=paths,
            cancel_check=lambda: cancelled,
            stage_callback=stages.append,
        )

    assert stages == ["collection"]


def test_issue_history_persists_and_retries(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs", id_factory=ids("job-original", "job-retry"))
    plan = preflight_analysis("one/repo", "2026-01-01", "2026-02-28", issue_history=True)
    original = store.create(plan)
    assert store.get(original.job_id).plan.issue_history is True
    store.claim_next()
    store.complete(original.job_id, make_result([("one/repo", "failed")]))
    retry = store.retry(original.job_id)
    assert store.get(retry.job_id).plan.to_dict()["issue_history"] is True
