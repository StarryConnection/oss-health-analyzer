from types import SimpleNamespace

import pytest

from project_health import desktop_app
from project_health.application.curated_archive_workflow import CuratedArchiveWorkflow
from project_health.application.curated_restore import CuratedRestoreError
from test_curated_archive_workflow import archive_fixture


def bridge_for(tmp_path, workflow, selected, *, url="http://127.0.0.1:8766/"):
    calls = []
    window = SimpleNamespace(get_current_url=lambda: url,
        create_file_dialog=lambda *args, **kwargs: calls.append((args, kwargs)) or selected)
    runtime = SimpleNamespace(take_archive_backup=workflow.take_backup, register_archive_source=workflow.register_source)
    bridge = desktop_app.DesktopBridge(SimpleNamespace(FileDialog=SimpleNamespace(SAVE=30, OPEN=10)), runtime,
                                      8766, tmp_path, desktop_app._DesktopSession(original_environment={}))
    bridge._bind_window(window)
    return bridge, calls


def test_native_archive_saves_exact_server_owned_bytes_and_selects_opaque_source(tmp_path):
    source, selections, path, _ = archive_fixture(tmp_path)
    workflow = CuratedArchiveWorkflow(source)
    try:
        ticket = workflow.prepare_backup(selections)
        target = tmp_path / "中文归档.zip"
        bridge, calls = bridge_for(tmp_path, workflow, [str(target)])
        result = bridge.save_curated_archive(ticket["backup_id"], "backup.zip")
        assert result["status"] == "saved" and result["archive_byte_count"] == target.stat().st_size
        assert calls[0][0] == (30,) and calls[0][1]["file_types"] == ("ZIP (*.zip)",)
        preview_bridge, calls = bridge_for(tmp_path, workflow, [str(target)])
        selection = preview_bridge.choose_archive_file()
        assert selection["status"] == "selected" and str(target) not in str(selection)
        assert calls[0][0] == (10,) and calls[0][1]["allow_multiple"] is False
        assert workflow.preview_restore(selection["selection_id"])["status"] == "ready"
        assert not list(tmp_path.glob(".project-health-archive-*"))
    finally:
        workflow.close()


def test_native_cancel_failure_busy_and_old_target_preservation(tmp_path, monkeypatch):
    source, selections, _, _ = archive_fixture(tmp_path)
    workflow = CuratedArchiveWorkflow(source)
    try:
        ticket = workflow.prepare_backup(selections)
        cancelled, _ = bridge_for(tmp_path, workflow, None)
        assert cancelled.save_curated_archive(ticket["backup_id"], "backup.zip")["status"] == "cancelled"
        with pytest.raises(CuratedRestoreError):
            workflow.take_backup(ticket["backup_id"])
        target = tmp_path / "old.zip"
        target.write_bytes(b"old bytes")
        ticket = workflow.prepare_backup(selections)
        bridge, calls = bridge_for(tmp_path, workflow, [str(target)])
        bridge._report_save_lock.acquire()
        assert bridge.save_curated_archive(ticket["backup_id"], "backup.zip")["code"] == "archive_dialog_busy"
        assert not calls
        bridge._report_save_lock.release()
        def fail_replace(*_args):
            raise PermissionError("private path must never escape")
        monkeypatch.setattr(desktop_app.os, "replace", fail_replace)
        result = bridge.save_curated_archive(ticket["backup_id"], "backup.zip")
        assert result["code"] == "archive_save_failed" and "private path" not in str(result)
        assert target.read_bytes() == b"old bytes"
        assert not list(tmp_path.glob(".project-health-archive-*"))
    finally:
        workflow.close()


def test_native_authority_rechecked_after_dialog_and_rejects_foreign_windows(tmp_path):
    source, selections, _, _ = archive_fixture(tmp_path)
    workflow = CuratedArchiveWorkflow(source)
    try:
        ticket = workflow.prepare_backup(selections)
        foreign, calls = bridge_for(tmp_path, workflow, None, url="https://outside.invalid/")
        assert foreign.choose_archive_file()["code"] == "unauthorized_origin"
        assert foreign.save_curated_archive(ticket["backup_id"], "backup.zip")["code"] == "unauthorized_origin"
        assert not calls
        target = tmp_path / "never.zip"
        bridge, _ = bridge_for(tmp_path, workflow, [str(target)])
        def dialog(*_args, **_kwargs):
            bridge._window.get_current_url = lambda: "https://outside.invalid/"
            return [str(target)]
        bridge._window.create_file_dialog = dialog
        assert bridge.save_curated_archive(ticket["backup_id"], "backup.zip")["code"] == "workspace_restarting"
        assert not target.exists()
    finally:
        workflow.close()


@pytest.mark.parametrize("filename", ["../bad.zip", "backup.exe", "", "C:/private.zip"])
def test_native_invalid_filename_never_opens_dialog(tmp_path, filename):
    source, selections, _, _ = archive_fixture(tmp_path)
    workflow = CuratedArchiveWorkflow(source)
    try:
        ticket = workflow.prepare_backup(selections)
        bridge, calls = bridge_for(tmp_path, workflow, None)
        assert bridge.save_curated_archive(ticket["backup_id"], filename)["code"] == "invalid_archive"
        assert not calls
    finally:
        workflow.close()
