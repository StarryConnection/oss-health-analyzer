from hashlib import sha256
import threading
from types import SimpleNamespace

import pytest

from project_health.application import curated_archive_workflow as workflow_module
from project_health.application.curated_archive_workflow import CuratedArchiveWorkflow, read_archive_file, write_new_archive
from project_health.application.curated_backup import build_curated_backup
from project_health.application.curated_import import CuratedImportService
from project_health.application.curated_restore import CuratedRestoreError
from test_curated_backup import _make_v1_run, _make_v2_run


def archive_fixture(tmp_path, *, count=1):
    source = tmp_path / "source"
    selections = []
    for index in range(count):
        _make_v1_run(source, run_id=f"run-{index:03d}")
        selections.append({"schema_version": 1, "repo": "example/project", "source_run_id": f"run-{index:03d}"})
    archive = build_curated_backup(source, selections)
    path = tmp_path / "selected.zip"
    path.write_bytes(archive.archive)
    return source, selections, path, archive.archive


def curated_hashes(workspace):
    return {str(path.relative_to(workspace / "data" / "curated")): sha256(path.read_bytes()).hexdigest()
            for path in (workspace / "data" / "curated").rglob("*") if path.is_file()}


def test_opaque_one_use_tickets_restore_exact_v1_v2_bytes(tmp_path):
    source, selections, path, _ = archive_fixture(tmp_path)
    _, identity = _make_v2_run(source, platform="gitlab", instance_url="https://gitlab.com", remote_id=42)
    selections.append({"schema_version": 2, "repo": identity["path"], "source_run_id": "shared-run", "repository_identity": identity})
    producer = CuratedArchiveWorkflow(source)
    try:
        ticket = producer.prepare_backup(selections)
        assert ticket["run_count"] == 2 and ticket["file_count"] == 8
        assert str(source) not in str(ticket) and "payload" not in ticket
        payload = producer.take_backup(ticket["backup_id"])
        assert sha256(payload).hexdigest() == ticket["archive_sha256"]
        with pytest.raises(CuratedRestoreError):
            producer.take_backup(ticket["backup_id"])
        path.write_bytes(payload)
    finally:
        producer.close()
    target = tmp_path / "target"
    workflow = CuratedArchiveWorkflow(target)
    other = CuratedArchiveWorkflow(tmp_path / "other-session")
    try:
        selected = workflow.register_source(path)
        assert str(path) not in str(selected)
        with pytest.raises(CuratedRestoreError):
            other.preview_restore(selected["selection_id"])
        preview = workflow.preview_restore(selected["selection_id"])
        assert preview["can_restore"] is True and preview["summary"]["copy_count"] == 2
        with pytest.raises(CuratedRestoreError):
            workflow.preview_restore(selected["selection_id"])
        result = workflow.commit_restore(preview["preview_id"])
        assert result["status"] == "imported" and result["summary"]["imported_run_count"] == 2
        assert curated_hashes(target) == curated_hashes(source)
        selected = workflow.register_source(path)
        preview = workflow.preview_restore(selected["selection_id"])
        assert workflow.commit_restore(preview["preview_id"])["status"] == "unchanged"
    finally:
        workflow.close(); other.close()


def test_reselection_expiry_and_close_never_reuse_old_tickets(tmp_path, monkeypatch):
    source, selections, path, _ = archive_fixture(tmp_path)
    clock = [100.0]
    monkeypatch.setattr(workflow_module, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    workflow = CuratedArchiveWorkflow(source, ttl_seconds=1)
    first = workflow.prepare_backup(selections)
    second = workflow.prepare_backup(selections)
    with pytest.raises(CuratedRestoreError):
        workflow.take_backup(first["backup_id"])
    clock[0] = 102.0
    with pytest.raises(CuratedRestoreError):
        workflow.take_backup(second["backup_id"])
    selected = workflow.register_source(path)
    replacement = workflow.register_source(path)
    with pytest.raises(CuratedRestoreError):
        workflow.preview_restore(selected["selection_id"])
    preview = workflow.preview_restore(replacement["selection_id"])
    assert workflow.discard_restore(preview["preview_id"])["status"] == "discarded"
    with pytest.raises(CuratedRestoreError):
        workflow.commit_restore(preview["preview_id"])
    workflow.close()
    with pytest.raises(CuratedRestoreError, match="工作区已关闭"):
        workflow.register_source(path)


@pytest.mark.parametrize("stage", ["selection", "preview"])
def test_archive_change_before_preview_or_commit_leaves_target_empty(tmp_path, stage):
    _, _, path, payload = archive_fixture(tmp_path)
    target = tmp_path / "target"
    workflow = CuratedArchiveWorkflow(target)
    try:
        selection = workflow.register_source(path)
        preview = workflow.preview_restore(selection["selection_id"]) if stage == "preview" else None
        path.write_bytes(payload + b"changed")
        with pytest.raises(CuratedRestoreError) as error:
            if preview:
                workflow.commit_restore(preview["preview_id"])
            else:
                workflow.preview_restore(selection["selection_id"])
        assert error.value.code == "archive_changed"
        assert not (target / "data" / "curated").exists()
    finally:
        workflow.close()


def test_concurrent_cancellation_preserves_completed_run_and_stops_later_runs(tmp_path):
    _, _, path, _ = archive_fixture(tmp_path, count=3)
    target = tmp_path / "target"
    importer = CuratedImportService(target, query_backend=lambda: "files")
    workflow = CuratedArchiveWorkflow(target, import_service=importer)
    entered, release = threading.Event(), threading.Event()
    commit = importer.commit
    calls = [0]
    def delayed_commit(ticket, *, cancel_check=None):
        calls[0] += 1
        if calls[0] == 2:
            entered.set()
            assert release.wait(10)
        return commit(ticket, cancel_check=cancel_check)
    importer.commit = delayed_commit
    preview = workflow.preview_restore(workflow.register_source(path)["selection_id"])
    results, failures = [], []
    def execute():
        try:
            results.append(workflow.commit_restore(preview["preview_id"]))
        except Exception as exc:
            failures.append(exc)
    thread = threading.Thread(target=execute)
    thread.start()
    try:
        assert entered.wait(10)
        assert workflow.discard_restore(preview["preview_id"])["status"] == "cancelling"
        release.set(); thread.join(10)
        assert not thread.is_alive() and not failures
        result = results[0]
        assert result["status"] == "partial"
        assert result["summary"]["imported_run_count"] == 1
        assert result["summary"]["failed_run_count"] == 1
        assert result["summary"]["not_processed_run_count"] == 1
        assert [run["state"] for run in result["runs"]] == ["imported", "failed", "not_processed"]
        assert (target / "data" / "curated" / "example__project" / "run-000").is_dir()
        assert not (target / "data" / "curated" / "example__project" / "run-001").exists()
        assert not (target / "data" / "curated" / "example__project" / "run-002").exists()
    finally:
        release.set(); thread.join(10); workflow.close()


def test_cli_writer_is_exclusive_atomic_and_reader_rejects_linked_sources(tmp_path):
    _, _, path, payload = archive_fixture(tmp_path)
    target = tmp_path / "new.zip"
    write_new_archive(target, payload)
    assert read_archive_file(target) == payload
    with pytest.raises(CuratedRestoreError):
        write_new_archive(target, b"replacement")
    assert target.read_bytes() == payload and not list(tmp_path.glob(".project-health-archive-*"))
    linked = tmp_path / "linked.zip"
    linked.hardlink_to(path)
    with pytest.raises(CuratedRestoreError) as error:
        read_archive_file(linked)
    assert error.value.code == "archive_unreadable"


def test_archive_reader_enforces_capacity_and_cancellation(tmp_path, monkeypatch):
    _, _, path, payload = archive_fixture(tmp_path)
    monkeypatch.setattr(workflow_module, "MAX_ARCHIVE_BYTES", len(payload) - 1)
    with pytest.raises(CuratedRestoreError):
        read_archive_file(path)
    monkeypatch.setattr(workflow_module, "MAX_ARCHIVE_BYTES", len(payload))
    with pytest.raises(CuratedRestoreError) as error:
        read_archive_file(path, cancel_check=lambda: True)
    assert error.value.code == "cancelled"


def test_archive_reader_rechecks_directory_safety_after_reading(tmp_path, monkeypatch):
    _, _, path, _ = archive_fixture(tmp_path)
    checks = iter((True, False))
    monkeypatch.setattr(workflow_module, "_contained_without_reparse", lambda *_: next(checks))
    with pytest.raises(CuratedRestoreError) as error:
        read_archive_file(path)
    assert error.value.code == "archive_unreadable"
