from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess
import threading
import time
from collections.abc import Callable
from typing import Any

import pytest

from project_health.application.analysis import AnalysisPaths
from project_health.application.jobs import JobStore, JobStoreError, SerialJobRunner


def _create_junction(link: Path, target: Path) -> None:
    if os.name != "nt":
        pytest.skip("requires a Windows directory junction")
    result = subprocess.run(
        f'mklink /J "{link}" "{target}"',
        shell=True,
        capture_output=True,
        text=True,
        encoding="mbcs",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert link.is_junction()


def _tree_snapshot(root: Path) -> dict[str, str]:
    entries: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink() or path.is_junction():
            entries[relative] = "reparse"
        elif path.is_dir():
            entries[relative] = "directory"
        elif path.is_file():
            try:
                entries[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
            except PermissionError:
                entries[relative] = f"locked-file:{path.stat().st_size}"
    return entries


def _make_external_sentinel(root: Path) -> dict[str, str]:
    root.mkdir()
    (root / "sentinel.txt").write_text("external fixture sentinel\n", encoding="utf-8")
    return _tree_snapshot(root)


def _restore_workspace_path(link: Path, backup: Path) -> None:
    if link.is_junction():
        link.rmdir()
    if backup.exists():
        backup.rename(link)


@pytest.mark.parametrize(
    ("relative_path", "operation"),
    [
        ("data", "claim"),
        ("data/curated", "claim"),
        ("data/runtime", "claim"),
        ("data/runtime/jobs", "claim"),
        ("data/runtime/jobs/.state.lock", "list"),
        ("data/runtime/.workspace-operation.lock", "claim"),
    ],
)
def test_job_store_rejects_workspace_junctions_before_lock_writes(
    tmp_path: Path,
    relative_path: str,
    operation: str,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    jobs_root = workspace / "data" / "runtime" / "jobs"
    store = JobStore(jobs_root, workspace_root=workspace)
    workspace_before = _tree_snapshot(workspace)
    external = tmp_path / "outside"
    before = _make_external_sentinel(external)
    link = workspace / relative_path
    backup = link.with_name(f"{link.name}.qa-saved")

    try:
        if link.exists():
            link.rename(backup)
        _create_junction(link, external)
        with pytest.raises(JobStoreError):
            store.list() if operation == "list" else store.claim_next()
        assert _tree_snapshot(external) == before
        assert set(path.name for path in external.iterdir()) == {"sentinel.txt"}
    finally:
        _restore_workspace_path(link, backup)
        assert _tree_snapshot(workspace) == workspace_before


def test_job_store_revalidates_operation_lock_after_it_is_created(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    store = JobStore(workspace / "data" / "runtime" / "jobs", workspace_root=workspace)
    operation_lock = store.workspace_operation_lock()
    workspace_before = _tree_snapshot(workspace)
    external = tmp_path / "outside"
    before = _make_external_sentinel(external)
    link = workspace / "data" / "runtime" / ".workspace-operation.lock"
    backup = link.with_name(f"{link.name}.qa-saved")

    try:
        if link.exists():
            link.rename(backup)
        _create_junction(link, external)
        with pytest.raises(JobStoreError):
            operation_lock.acquire()
        assert _tree_snapshot(external) == before
    finally:
        operation_lock.release()
        _restore_workspace_path(link, backup)
        assert _tree_snapshot(workspace) == workspace_before


def test_job_store_revalidates_state_lock_after_lock_object_creation(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    store = JobStore(workspace / "data" / "runtime" / "jobs", workspace_root=workspace)
    mutation_lock = store._mutation_lock()
    workspace_before = _tree_snapshot(workspace)
    external = tmp_path / "outside"
    before = _make_external_sentinel(external)
    link = workspace / "data" / "runtime" / "jobs" / ".state.lock"
    backup = link.with_name(f"{link.name}.qa-saved")

    try:
        if link.exists():
            link.rename(backup)
        _create_junction(link, external)
        with pytest.raises(JobStoreError):
            mutation_lock.__enter__()
        assert _tree_snapshot(external) == before
    finally:
        _restore_workspace_path(link, backup)
        assert _tree_snapshot(workspace) == workspace_before


def _wait_for(predicate: Callable[[], bool], timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_idle_serial_runner_stops_before_writing_through_jobs_junction(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    jobs_root = workspace / "data" / "runtime" / "jobs"
    store = JobStore(jobs_root, workspace_root=workspace)
    paths = AnalysisPaths(
        raw_root=workspace / "data" / "raw",
        processed_root=workspace / "data" / "processed",
        curated_root=workspace / "data" / "curated",
        reports_root=workspace / "data" / "reports",
    )
    call_count = 0
    call_lock = threading.Lock()
    errors: list[BaseException] = []
    error_seen = threading.Event()
    original_claim = store.claim_next

    def observed_claim() -> Any:
        nonlocal call_count
        with call_lock:
            call_count += 1
        return original_claim()

    def record_thread_error(args: Any) -> None:
        errors.append(args.exc_value)
        error_seen.set()

    monkeypatch.setattr(store, "claim_next", observed_claim)
    monkeypatch.setattr(threading, "excepthook", record_thread_error)
    runner = SerialJobRunner(store, paths=paths, poll_interval=0.01)
    runner.start()
    assert _wait_for(lambda: call_count >= 1), "worker did not enter its idle poll"
    runner.stop(wait=True, timeout=3)
    assert not runner.is_running
    workspace_before = _tree_snapshot(workspace)

    runner.start()
    assert _wait_for(lambda: call_count >= 2), "worker did not resume its idle poll"

    external = tmp_path / "outside"
    before = _make_external_sentinel(external)
    saved_jobs = jobs_root.with_name("jobs.qa-saved")
    operation_lock = store.workspace_operation_lock()
    operation_lock.acquire()

    try:
        jobs_root.rename(saved_jobs)
        try:
            _create_junction(jobs_root, external)
        except BaseException:
            if saved_jobs.exists():
                saved_jobs.rename(jobs_root)
            runner.stop(wait=False)
            raise
        operation_lock.release()
        assert error_seen.wait(3), "worker did not reject the replaced jobs path"
        runner.stop(wait=True, timeout=3)
        assert len(errors) == 1
        assert isinstance(errors[0], JobStoreError)
        assert _wait_for(lambda: call_count >= 2)
        assert _tree_snapshot(external) == before
        assert set(path.name for path in external.iterdir()) == {"sentinel.txt"}
    finally:
        operation_lock.release()
        runner.stop(wait=True, timeout=3)
        if jobs_root.is_junction():
            jobs_root.rmdir()
        if saved_jobs.exists():
            saved_jobs.rename(jobs_root)
        assert _tree_snapshot(workspace) == workspace_before


def test_job_store_rejects_a_jobs_root_outside_explicit_workspace_before_mkdir(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    outside_jobs = tmp_path / "outside" / "jobs"

    with pytest.raises(JobStoreError, match="outside its workspace"):
        JobStore(outside_jobs, workspace_root=workspace)

    assert not outside_jobs.parent.exists()


@pytest.mark.parametrize("entrypoint", ["start", "run_next", "recover_running_if_idle"])
@pytest.mark.parametrize(
    "replaced_path", ["runtime", "first_runner_lock", "last_runner_lock"]
)
def test_runner_lease_rejects_workspace_runtime_junction_before_lock_writes(
    tmp_path: Path,
    entrypoint: str,
    replaced_path: str,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    store = JobStore(
        workspace / "data" / "runtime" / "jobs",
        workspace_root=workspace,
    )
    paths = AnalysisPaths(
        raw_root=workspace / "data" / "raw",
        processed_root=workspace / "data" / "processed",
        curated_root=workspace / "data" / "curated",
        reports_root=workspace / "data" / "reports" / "batch_pipeline",
    )
    runner = SerialJobRunner(store, paths=paths)
    for lock_path in runner.runner_lock_paths:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
    external = tmp_path / "outside"
    external_before = _make_external_sentinel(external)

    if replaced_path == "runtime":
        link = workspace / "data" / "runtime"
    elif replaced_path == "first_runner_lock":
        link = runner.runner_lock_paths[0]
    else:
        link = runner.runner_lock_paths[-1]
    workspace_before = _tree_snapshot(workspace)
    backup = link.with_name(f"{link.name}.qa-saved")

    try:
        if link.exists():
            link.rename(backup)
        _create_junction(link, external)
        with pytest.raises(JobStoreError):
            if entrypoint == "start":
                runner.start()
            elif entrypoint == "run_next":
                runner.run_next()
            else:
                runner.recover_running_if_idle()
        assert not runner.is_running
        assert _tree_snapshot(external) == external_before
        assert {path.name for path in external.iterdir()} == {"sentinel.txt"}
    finally:
        if link.is_junction():
            link.rmdir()
        if backup.exists():
            backup.rename(link)
    assert _tree_snapshot(workspace) == workspace_before


def test_serial_runner_accepts_local_app_analysis_paths(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    store = JobStore(
        workspace / "data" / "runtime" / "jobs",
        workspace_root=workspace,
    )
    paths = AnalysisPaths(
        raw_root=workspace / "data" / "raw",
        processed_root=workspace / "data" / "processed",
        curated_root=workspace / "data" / "curated",
        reports_root=workspace / "data" / "reports" / "batch_pipeline",
    )
    runner = SerialJobRunner(store, paths=paths, poll_interval=0.01)

    runner.start()
    assert _wait_for(lambda: runner.is_running)
    runner.stop(wait=True, timeout=3)
    assert not runner.is_running
    assert runner.run_next() is None
    assert runner.recover_running_if_idle()
