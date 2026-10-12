from types import SimpleNamespace
import threading

import pytest

from project_health.application.curated_backup import build_curated_backup
from project_health.application.curated_restore import CuratedRestoreError
from project_health.application import RunnerBusyError
from test_control_api import control_context, write_headers
from test_curated_backup import _make_v1_run


SELECTION = {"schema_version": 1, "repo": "example/project", "source_run_id": "run-001"}


def test_archive_routes_require_session_host_origin_and_strict_path_free_payload(control_context):
    client, runtime, _, _ = control_context
    paths = ["/archives/backups", "/archives/restore/preview", "/archives/restore/commit", "/archives/restore/cancel"]
    for path in paths:
        assert client.post("/api/v1/control" + path, json={}).status_code == 403
        assert client.post("/api/v1/control" + path, headers=write_headers(Origin="https://outside.invalid"), json={}).status_code == 403
        assert client.post("/api/v1/control" + path, headers=write_headers(Host="outside.invalid"), json={}).status_code == 403
    for extra in ({"source_path": "C:/private.zip"}, {"archive": "PK binary"}):
        assert client.post("/api/v1/control/archives/restore/preview", headers=write_headers(), json=extra).status_code == 422
    for item in ({**SELECTION, "path": "../private"}, {**SELECTION, "schema_version": True},
                 {**SELECTION, "schema_version": 2}, {**SELECTION, "repository_identity": None}):
        assert client.post("/api/v1/control/archives/backups", headers=write_headers(), json={"selections": [item]}).status_code == 422
    assert runtime._archive_service is None


def test_real_api_backup_opaque_restore_cancel_then_exact_import(control_context, tmp_path):
    client, runtime, _, _ = control_context
    source = tmp_path / "external"
    _make_v1_run(source)
    archive = tmp_path / "selected.zip"
    archive.write_bytes(build_curated_backup(source, [SELECTION]).archive)
    selected = runtime.register_archive_source(archive)
    assert str(archive) not in str(selected)
    preview = client.post("/api/v1/control/archives/restore/preview", headers=write_headers(), json={"selection_id": selected["selection_id"]})
    assert preview.status_code == 200 and preview.json()["can_restore"] is True
    cancelled = client.post("/api/v1/control/archives/restore/cancel", headers=write_headers(), json={"preview_id": preview.json()["preview_id"]})
    assert cancelled.json() == {"status": "discarded"}
    assert not (tmp_path / "data" / "curated").exists()
    assert client.post("/api/v1/control/archives/restore/commit", headers=write_headers(), json={"preview_id": preview.json()["preview_id"]}).status_code == 404
    selected = runtime.register_archive_source(archive)
    preview = client.post("/api/v1/control/archives/restore/preview", headers=write_headers(), json={"selection_id": selected["selection_id"]}).json()
    result = client.post("/api/v1/control/archives/restore/commit", headers=write_headers(), json={"preview_id": preview["preview_id"]})
    assert result.status_code == 200 and result.json()["status"] == "imported"
    backup = client.post("/api/v1/control/archives/backups", headers=write_headers(), json={"selections": [SELECTION]})
    assert backup.status_code == 200 and backup.json()["file_count"] == 4
    assert "archive" not in backup.json() and str(tmp_path) not in str(backup.json())
    assert client.get("/api/v1/control/archives/backups/" + backup.json()["backup_id"], headers=write_headers()).status_code == 404
    payload = runtime.take_archive_backup(backup.json()["backup_id"])
    assert isinstance(payload, bytes) and payload[:4] == b"PK\x03\x04"
    runtime.stop()
    with pytest.raises(RunnerBusyError):
        runtime.take_archive_backup(backup.json()["backup_id"])


def test_cancel_route_reaches_event_while_commit_holds_activation_lock(control_context):
    client, runtime, _, _ = control_context
    entered, release = threading.Event(), threading.Event()
    def commit(_ticket):
        entered.set()
        assert release.wait(10)
        return {"status": "cancelled"}
    def cancel(_ticket):
        release.set()
        return {"status": "cancelling"}
    runtime._archive_service = SimpleNamespace(commit_restore=commit, discard_restore=cancel)
    result = []
    thread = threading.Thread(target=lambda: result.append(runtime.commit_archive_restore("x" * 32)))
    thread.start()
    try:
        assert entered.wait(10)
        response = client.post("/api/v1/control/archives/restore/cancel", headers=write_headers(), json={"preview_id": "x" * 32})
        assert response.status_code == 200 and response.json()["status"] == "cancelling"
        thread.join(10)
        assert not thread.is_alive() and result == [{"status": "cancelled"}]
    finally:
        release.set(); thread.join(10)


def test_missing_backup_run_is_safe_error_not_an_internal_failure(control_context):
    client, _, _, _ = control_context
    response = client.post("/api/v1/control/archives/backups", headers=write_headers(), json={"selections": [SELECTION]})
    assert response.status_code == 422
    assert response.json()["detail"]["code"]
    assert "Traceback" not in response.text
