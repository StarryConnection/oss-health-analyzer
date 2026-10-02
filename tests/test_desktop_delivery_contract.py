from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from project_health.api.context import ProjectRootMiddleware
from project_health.api.control import ControlRuntime, WorkspaceBusyError
from project_health.api.main import create_app
from project_health.application import AnalysisPaths, JobStore, SerialJobRunner, preflight_analysis
from project_health.application.curated_import import CuratedImportError, CuratedImportService
from test_control_api import BASE_URL, ORIGIN, SESSION_TOKEN, write_headers
from test_curated_import import _make_curated_source


def _paths(workspace: Path) -> AnalysisPaths:
    data = workspace / "data"
    return AnalysisPaths(
        raw_root=data / "raw",
        processed_root=data / "processed",
        curated_root=data / "curated",
        reports_root=data / "reports" / "batch_pipeline",
    )


def _control_client(tmp_path: Path) -> tuple[TestClient, ControlRuntime, SerialJobRunner, Path]:
    workspace = tmp_path / "workspace"
    paths = _paths(workspace)
    store = JobStore(workspace / "data" / "runtime" / "jobs")
    runner = SerialJobRunner(store, paths=paths)
    runtime = ControlRuntime(
        runner=runner,
        session_token=SESSION_TOKEN,
        allowed_hosts=frozenset({"127.0.0.1:8765"}),
        allowed_origins=frozenset({ORIGIN}),
    )
    app = create_app(runtime)
    app.add_middleware(ProjectRootMiddleware, project_root=workspace)
    return TestClient(app, base_url=BASE_URL), runtime, runner, workspace


@pytest.mark.parametrize(
    "missing_file",
    ["summary.json", "metrics.jsonl", "health.json"],
)
def test_mixed_import_batch_with_each_missing_required_file_publishes_nothing(
    tmp_path: Path,
    missing_file: str,
) -> None:
    source = _make_curated_source(
        tmp_path,
        run_ids=("run-valid", "run-missing"),
    )
    (source / "example__project" / "run-missing" / missing_file).unlink()
    workspace = tmp_path / "workspace"
    service = CuratedImportService(workspace)

    preview = service.preview(source)
    items = {item["source_run_id"]: item for item in preview["items"]}

    assert preview["status"] == "blocked"
    assert preview["can_import"] is False
    assert items["run-valid"]["state"] == "copy"
    assert items["run-missing"]["state"] == "invalid"
    assert any(error["code"] == "missing_required_file" for error in preview["errors"])
    with pytest.raises(CuratedImportError) as error:
        service.commit(preview["preview_id"])
    assert error.value.code == "preview_not_importable"
    assert not (workspace / "data" / "curated" / "example__project" / "run-valid").exists()
    assert not (workspace / "data" / "curated" / "example__project" / "run-missing").exists()
    assert not (workspace / "data" / "runtime" / "curated-imports.json").exists()


def test_mixed_import_batch_identity_conflict_keeps_old_run_and_publishes_nothing(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(
        tmp_path,
        run_ids=("run-valid", "run-conflict"),
    )
    workspace = tmp_path / "workspace"
    conflict_dir = workspace / "data" / "curated" / "example__project" / "run-conflict"
    conflict_dir.mkdir(parents=True)
    old_summary = conflict_dir / "summary.json"
    old_summary.write_bytes(b'{"existing":"keep"}\n')
    before_conflict_files = {
        path.relative_to(conflict_dir).as_posix(): path.read_bytes()
        for path in conflict_dir.rglob("*")
        if path.is_file()
    }
    service = CuratedImportService(workspace)

    preview = service.preview(source)
    items = {item["source_run_id"]: item for item in preview["items"]}

    assert preview["status"] == "blocked"
    assert preview["can_import"] is False
    assert items["run-valid"]["state"] == "copy"
    assert items["run-conflict"]["state"] == "conflict"
    assert preview["summary"]["conflict_count"] == 1
    with pytest.raises(CuratedImportError) as error:
        service.commit(preview["preview_id"])
    assert error.value.code == "identity_conflict"
    assert not (workspace / "data" / "curated" / "example__project" / "run-valid").exists()
    after_conflict_files = {
        path.relative_to(conflict_dir).as_posix(): path.read_bytes()
        for path in conflict_dir.rglob("*")
        if path.is_file()
    }
    assert after_conflict_files == before_conflict_files
    assert not (workspace / "data" / "runtime" / "curated-imports.json").exists()


def test_control_import_route_confirms_real_copy_and_lists_the_imported_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    source = _make_curated_source(tmp_path)
    source_run = source / "example__project" / "run-001"
    client, runtime, runner, workspace = _control_client(tmp_path)

    with client:
        selection_id = runtime.register_curated_source(source)
        preview_response = client.post(
            "/api/v1/control/curated/previews",
            headers=write_headers(),
            json={"selection_id": selection_id},
        )
        assert preview_response.status_code == 200
        preview = preview_response.json()
        assert preview["status"] == "ready"
        assert preview["can_import"] is True
        preview_id = preview["preview_id"]

        selection_replay = client.post(
            "/api/v1/control/curated/previews",
            headers=write_headers(),
            json={"selection_id": selection_id},
        )
        assert selection_replay.status_code == 404
        assert selection_replay.json()["detail"]["code"] == "selection_not_found"

        bad_preview = client.post(
            "/api/v1/control/curated/imports",
            headers=write_headers(),
            json={"preview_id": "missing-preview-token-000000000000"},
        )
        assert bad_preview.status_code == 404
        assert bad_preview.json()["detail"]["code"] == "preview_not_found"

        unauthorized = client.post(
            "/api/v1/control/curated/imports",
            headers={"Origin": ORIGIN},
            json={"preview_id": preview_id},
        )
        assert unauthorized.status_code == 401
        assert unauthorized.json()["detail"]["code"] == "invalid_session"

        import_response = client.post(
            "/api/v1/control/curated/imports",
            headers=write_headers(),
            json={"preview_id": preview_id},
        )
        assert import_response.status_code == 200
        imported = import_response.json()
        assert imported["status"] == "imported"
        assert imported["summary"]["imported_run_count"] == 1

        target_run = workspace / "data" / "curated" / "example__project" / "run-001"
        source_files = {
            path.relative_to(source).as_posix(): path
            for path in source_run.iterdir()
            if path.is_file()
        }
        copied_files = {path.name: path.read_bytes() for path in target_run.iterdir() if path.is_file()}
        assert set(copied_files) == {path.name for path in source_files.values()}
        assert all(copied_files[path.name] == path.read_bytes() for path in source_files.values())

        manifest = json.loads(
            (workspace / "data" / "runtime" / "curated-imports.json").read_text(
                encoding="utf-8"
            )
        )
        recorded_files = {
            item["source_relative_path"]: item["sha256"]
            for item in manifest["imports"][0]["files"]
        }
        expected_hashes = {
            relative_path: hashlib.sha256(path.read_bytes()).hexdigest()
            for relative_path, path in source_files.items()
        }
        assert recorded_files == expected_hashes
        assert imported["summary"]["file_count"] == len(expected_hashes)

        run_list = client.get("/api/v1/runs")
        assert run_list.status_code == 200
        listed = run_list.json()["items"]
        imported_items = imported["items"]
        assert [(item["repo"], item["source_run_id"]) for item in listed] == [
            (item["repo"], item["source_run_id"]) for item in imported_items
        ]
        assert listed[0]["period_count"] == imported_items[0]["period_count"] == 2
        assert listed[0]["health_available"] is True

        preview_replay = client.post(
            "/api/v1/control/curated/imports",
            headers=write_headers(),
            json={"preview_id": preview_id},
        )
        assert preview_replay.status_code == 404
        assert preview_replay.json()["detail"]["code"] == "preview_not_found"

    assert runner.is_running is False


@pytest.mark.parametrize("active_state", ["queued", "running"])
def test_workspace_activation_waits_for_jobs_without_starting_runner_or_executor(
    tmp_path: Path,
    active_state: str,
) -> None:
    workspace = tmp_path / "workspace"
    paths = _paths(workspace)
    store = JobStore(workspace / "data" / "runtime" / "jobs")
    job = store.create(preflight_analysis("example/project", "2025-01-01", "2025-01-31"))
    if active_state == "running":
        job = store.claim_next()
    assert job is not None and job.status == active_state

    executor_calls: list[str] = []

    def forbidden_executor(*_args: object) -> None:
        executor_calls.append("called")
        raise AssertionError("workspace activation must not run collection")

    runner = SerialJobRunner(
        store,
        paths=paths,
        executor=forbidden_executor,  # type: ignore[arg-type]
    )
    runtime = ControlRuntime(
        runner=runner,
        session_token=SESSION_TOKEN,
        allowed_hosts=frozenset({"127.0.0.1:8765"}),
        allowed_origins=frozenset({ORIGIN}),
    )
    selected_workspace = tmp_path / "next-workspace"
    selected_workspace.mkdir()
    selection_id = runtime.register_workspace_selection(selected_workspace, "window-1")

    try:
        assert runner.is_running is False
        with pytest.raises(WorkspaceBusyError):
            runtime.activate_workspace_if_idle(selection_id, "window-1")
        assert store.get(job.job_id).status == active_state
        assert runner.is_running is False

        if active_state == "queued":
            store.request_cancel(job.job_id)
        else:
            store.fail(job.job_id, error_type="SyntheticEnd", message="finished locally")

        assert runtime.activate_workspace_if_idle(selection_id, "window-1") == selected_workspace.resolve()
        assert store.get(job.job_id).status not in {"queued", "running"}
        assert runner.is_running is False
        assert executor_calls == []
    finally:
        runtime.stop()
