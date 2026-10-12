from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from project_health import __version__
from project_health.api.control import ControlRuntime, SESSION_HEADER
from project_health.api.main import app as read_only_app
from project_health.api.main import create_app
from project_health.application import (
    AnalysisItemResult,
    AnalysisPlan,
    AnalysisPaths,
    AnalysisResult,
    JobRecord,
    JobStore,
    RunnerBusyError,
    SerialJobRunner,
    preflight_analysis,
)


SESSION_TOKEN = "test-session-token-0123456789abcdef"
BASE_URL = "http://127.0.0.1:8765"
ORIGIN = "http://127.0.0.1:8765"


class FakeRunner:
    def __init__(self, store: JobStore, paths: AnalysisPaths | None = None) -> None:
        self.store = store
        self.paths = paths or AnalysisPaths()
        self.running = False
        self.start_count = 0
        self.stop_count = 0
        self.stop_timeout: float | None = 10.0
        self.submit_count = 0
        self.retry_count = 0
        self.cancel_count = 0
        self.recovery_count = 0

    @property
    def is_running(self) -> bool:
        return self.running

    def start(self) -> None:
        self.start_count += 1
        self.running = True

    def recover_running_if_idle(self) -> bool:
        self.recovery_count += 1
        return False

    def stop(self, *, wait: bool = True, timeout: float | None = None) -> None:
        assert wait is True
        self.stop_timeout = timeout
        self.stop_count += 1
        self.running = False

    def submit(self, plan: AnalysisPlan) -> JobRecord:
        self.submit_count += 1
        return self.store.create(plan)

    def retry(self, job_id: str) -> JobRecord:
        self.retry_count += 1
        return self.store.retry(job_id)

    def cancel(self, job_id: str) -> JobRecord:
        self.cancel_count += 1
        return self.store.request_cancel(job_id)


@pytest.fixture
def control_context(
    tmp_path: Path,
) -> tuple[TestClient, ControlRuntime, FakeRunner, JobStore]:
    counter = iter(range(1, 1000))
    store = JobStore(
        tmp_path / "data" / "runtime" / "jobs",
        id_factory=lambda: f"job-{next(counter):03d}",
        clock=lambda: datetime(2026, 9, 29, tzinfo=timezone.utc),
    )
    runner = FakeRunner(
        store,
        AnalysisPaths(
            raw_root=tmp_path / "data" / "raw",
            processed_root=tmp_path / "data" / "processed",
            curated_root=tmp_path / "data" / "curated",
            reports_root=tmp_path / "data" / "reports" / "batch_pipeline",
        ),
    )
    runtime = ControlRuntime(
        runner=runner,  # type: ignore[arg-type]
        session_token=SESSION_TOKEN,
        allowed_hosts=frozenset({"127.0.0.1:8765", "localhost:8765"}),
        allowed_origins=frozenset(
            {"http://127.0.0.1:8765", "http://localhost:8765"}
        ),
        workspace_root=tmp_path,
    )
    client = TestClient(create_app(runtime), base_url=BASE_URL)
    return client, runtime, runner, store


def read_headers(**extra: str) -> dict[str, str]:
    return {SESSION_HEADER: SESSION_TOKEN, **extra}


def write_headers(**extra: str) -> dict[str, str]:
    return {SESSION_HEADER: SESSION_TOKEN, "Origin": ORIGIN, **extra}


def analysis_payload(**changes: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "repositories": ["https://github.com/fastapi/fastapi"],
        "since": "2025-01-01",
        "until": "2025-12-31",
        "per_page": 50,
        "max_pages": 20,
    }
    payload.update(changes)
    return payload


def test_default_app_has_no_control_routes_or_openapi_capability() -> None:
    client = TestClient(read_only_app)

    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/v1/control/capabilities").status_code == 404
    assert client.post("/api/v1/control/preflight", json=analysis_payload()).status_code == 404
    assert not any(
        path.startswith("/api/v1/control")
        for path in client.get("/openapi.json").json()["paths"]
    )


def test_health_does_not_touch_the_control_runtime(control_context: Any) -> None:
    client, _, runner, store = control_context

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert runner.start_count == 0
    assert runner.submit_count == 0
    assert store.list() == []


@pytest.mark.parametrize(
    ("headers", "expected_status"),
    [
        ({}, 401),
        ({SESSION_HEADER: "wrong-session-token-that-is-long-enough"}, 401),
        ({SESSION_HEADER: SESSION_TOKEN, "Host": "evil.example"}, 403),
        ({SESSION_HEADER: SESSION_TOKEN, "Host": "evil.localhost:8765"}, 403),
        (
            {
                SESSION_HEADER: SESSION_TOKEN,
                "Host": "127.0.0.1.attacker:8765",
            },
            403,
        ),
        ({SESSION_HEADER: SESSION_TOKEN, "Origin": "https://evil.example"}, 403),
    ],
)
def test_capabilities_rejects_invalid_authority(
    control_context: Any,
    headers: dict[str, str],
    expected_status: int,
) -> None:
    client, _, runner, store = control_context

    response = client.get("/api/v1/control/capabilities", headers=headers)

    assert response.status_code == expected_status
    assert runner.start_count == 0
    assert store.list() == []


def test_capabilities_exposes_only_bounded_runtime_facts(
    control_context: Any,
    monkeypatch: Any,
) -> None:
    client, _, runner, store = control_context
    monkeypatch.setenv("GITHUB_TOKEN", "credential-value-must-not-be-returned")

    response = client.get(
        "/api/v1/control/capabilities",
        headers=read_headers(Origin=ORIGIN),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["app_version"] == __version__
    assert payload["build_identity"]["product_version"] == __version__
    assert payload["control_enabled"] is True
    assert payload["credential_configured"] is True
    assert payload["network_checked"] is False
    assert payload["runner_active"] is False
    assert payload["execution"] == "serial"
    assert payload["limits"] == {
        "repository_count": 50,
        "per_page": 100,
        "max_pages": 1000,
    }
    assert payload["directories"] == {
        "job_state": True,
        "raw": True,
        "processed": True,
        "curated": True,
        "reports": True,
    }
    serialized = json.dumps(payload)
    assert SESSION_TOKEN not in serialized
    assert "credential-value-must-not-be-returned" not in serialized
    assert str(store.root) not in serialized
    assert runner.start_count == 0


def test_workspace_status_uses_query_runs_and_distinguishes_mysql_import_visibility(
    control_context: Any,
    monkeypatch: Any,
) -> None:
    client, runtime, _, _ = control_context
    runs = [
        {
            "repo": "example/project",
            "source_run_id": "run-2025",
            "period_count": 3,
            "period_start": "2025-01-01T00:00:00Z",
            "period_end": "2025-04-01T00:00:00Z",
        },
        {
            "repo": "other/repo",
            "source_run_id": "run-2024",
            "period_count": 2,
            "period_start": "2024-12-01T00:00:00Z",
            "period_end": "2025-02-01T00:00:00Z",
        },
    ]
    backend = "files"
    monkeypatch.setattr("project_health.api.control.data_access.list_runs", lambda: runs)
    monkeypatch.setattr("project_health.api.control.data_access.get_backend", lambda: backend)

    local = client.get("/api/v1/control/workspace", headers=read_headers())

    assert local.status_code == 200
    payload = local.json()
    assert payload["schema_version"] == 1
    assert payload["workspace"]["name"]
    workspace_id = payload["workspace"]["id"]
    assert workspace_id.startswith("workspace-") and len(workspace_id) == 74
    assert all(char in "0123456789abcdef" for char in workspace_id[10:])
    assert payload["query"] == {
        "backend": "files",
        "source_label": "本地文件",
        "imports_visible": True,
        "message": None,
    }
    assert payload["runs"] == {
        "state": "available",
        "count": 2,
        "monthly_rows": 5,
        "start_month": "2024-12",
        "end_month": "2025-03",
    }
    assert payload["import"]["provenance"] in {"known", "not_recorded"}
    assert str(runtime.workspace_root) not in local.text

    backend = "mysql"
    mysql = client.get("/api/v1/control/workspace", headers=read_headers())
    assert mysql.status_code == 200
    assert mysql.json()["query"] == {
        "backend": "mysql",
        "source_label": "MySQL",
        "imports_visible": False,
        "message": "本地文件导入不会写入 MySQL",
    }

    backend = "files"
    monkeypatch.setattr("project_health.api.control.data_access.list_runs", lambda: [])
    empty = client.get("/api/v1/control/workspace", headers=read_headers())
    assert empty.status_code == 200
    assert empty.json()["runs"] == {
        "state": "empty",
        "count": 0,
        "monthly_rows": 0,
        "start_month": None,
        "end_month": None,
    }
    assert empty.json()["workspace"]["id"] == workspace_id
    assert mysql.json()["workspace"]["id"] != workspace_id


def test_workspace_id_is_stable_private_and_separates_same_named_roots(tmp_path: Path) -> None:
    from project_health.application.curated_import import CuratedImportService

    first_root = tmp_path / "first" / "same-name"
    second_root = tmp_path / "second" / "same-name"
    first = CuratedImportService(first_root, query_backend=lambda: "files")
    restarted = CuratedImportService(first_root, query_backend=lambda: "files")
    second = CuratedImportService(second_root, query_backend=lambda: "files")
    first_id = first.workspace_status([])["workspace"]["id"]
    assert first_id == restarted.workspace_status([])["workspace"]["id"]
    assert first_id != second.workspace_status([])["workspace"]["id"]
    assert str(first_root) not in first_id and "same-name" not in first_id


@pytest.mark.skipif(os.name != "nt", reason="requires a Windows directory junction")
def test_control_reads_reject_jobs_junction_before_query_or_state_lock_write(
    control_context: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, runtime, _runner, store = control_context
    job_root = store.root
    shutil.rmtree(job_root)
    external = tmp_path / "outside-workspace"
    external.mkdir()
    sentinel = external / "sentinel.txt"
    sentinel.write_text("unchanged", encoding="utf-8")
    sentinel_hash = hashlib.sha256(sentinel.read_bytes()).hexdigest()
    junction = job_root
    result = subprocess.run(
        f'mklink /J "{junction}" "{external}"',
        shell=True,
        capture_output=True,
        text=True,
        encoding="mbcs",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert junction.is_junction()

    def forbidden_run_query() -> list[dict[str, object]]:
        pytest.fail("workspace path validation must happen before the run query")

    monkeypatch.setattr(
        "project_health.api.control.data_access.list_runs", forbidden_run_query
    )

    try:
        responses = [
            client.get("/api/v1/control/workspace", headers=read_headers()),
            client.get("/api/v1/control/jobs", headers=read_headers()),
            client.get("/api/v1/control/jobs/job-000", headers=read_headers()),
            client.post(
                "/api/v1/control/jobs/job-000/cancel",
                headers=write_headers(),
            ),
        ]

        assert [response.status_code for response in responses] == [409, 409, 409, 409]
        assert all(
            response.json()["detail"]["code"] == "target_changed"
            for response in responses
        )
        assert sorted(path.name for path in external.iterdir()) == ["sentinel.txt"]
        assert hashlib.sha256(sentinel.read_bytes()).hexdigest() == sentinel_hash
        assert not (
            runtime.workspace_root
            / "data"
            / "runtime"
            / ".workspace-operation.lock"
        ).exists()
    finally:
        junction.rmdir()


def test_control_rejects_job_store_outside_explicit_workspace_before_reads(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    external_jobs = tmp_path / "external" / "jobs"
    store = JobStore(external_jobs)

    def snapshot_external_jobs() -> dict[str, str]:
        return {
            path.relative_to(external_jobs).as_posix(): (
                hashlib.sha256(path.read_bytes()).hexdigest()
                if path.is_file()
                else "directory"
            )
            for path in external_jobs.rglob("*")
        }

    external_before = snapshot_external_jobs()
    runner = FakeRunner(
        store,
        AnalysisPaths(
            raw_root=workspace / "data" / "raw",
            processed_root=workspace / "data" / "processed",
            curated_root=workspace / "data" / "curated",
            reports_root=workspace / "data" / "reports" / "batch_pipeline",
        ),
    )
    runtime = ControlRuntime(
        runner=runner,  # type: ignore[arg-type]
        session_token=SESSION_TOKEN,
        allowed_hosts=frozenset({"127.0.0.1:8765"}),
        allowed_origins=frozenset({ORIGIN}),
        workspace_root=workspace,
    )
    client = TestClient(create_app(runtime), base_url=BASE_URL)

    response = client.get("/api/v1/control/jobs", headers=read_headers())

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "workspace_unavailable"
    assert snapshot_external_jobs() == external_before


def test_curated_preview_route_accepts_only_one_use_opaque_selection(
    control_context: Any,
    tmp_path: Path,
) -> None:
    client, runtime, _, _ = control_context
    source = tmp_path / "selected-curated-source"
    source.mkdir()
    selection_id = runtime.register_curated_source(source)

    preview = client.post(
        "/api/v1/control/curated/previews",
        headers=write_headers(),
        json={"selection_id": selection_id},
    )
    path_attempt = client.post(
        "/api/v1/control/curated/previews",
        headers=write_headers(),
        json={"selection_id": "a" * 24, "path": str(source)},
    )
    replay = client.post(
        "/api/v1/control/curated/previews",
        headers=write_headers(),
        json={"selection_id": selection_id},
    )

    assert preview.status_code == 200
    assert preview.json()["status"] == "empty"
    assert preview.json()["can_import"] is False
    assert str(source) not in preview.text
    assert path_attempt.status_code == 422
    assert replay.status_code == 404
    assert replay.json()["detail"]["code"] == "selection_not_found"


def test_capabilities_reports_unavailable_directories_without_paths(
    control_context: Any,
    monkeypatch: Any,
) -> None:
    client, _, runner, store = control_context
    monkeypatch.setattr("project_health.api.control.os.access", lambda *_: False)

    response = client.get(
        "/api/v1/control/capabilities",
        headers=read_headers(),
    )

    assert response.status_code == 200
    assert response.json()["directories"] == {
        "job_state": False,
        "raw": False,
        "processed": False,
        "curated": False,
        "reports": False,
    }
    serialized = json.dumps(response.json())
    assert str(store.root) not in serialized
    assert runner.start_count == 0


def test_duplicate_session_headers_are_rejected(control_context: Any) -> None:
    client, _, runner, store = control_context

    response = client.get(
        "/api/v1/control/capabilities",
        headers=[
            (SESSION_HEADER, SESSION_TOKEN),
            (SESSION_HEADER, SESSION_TOKEN),
        ],
    )

    assert response.status_code == 401
    assert runner.start_count == 0
    assert store.list() == []


def test_each_configured_loopback_authority_is_accepted(control_context: Any) -> None:
    client, _, _, _ = control_context

    response = client.get(
        "/api/v1/control/capabilities",
        headers=read_headers(
            Host="localhost:8765",
            Origin="http://localhost:8765",
        ),
    )

    assert response.status_code == 200


def test_post_requires_an_allowed_origin(control_context: Any) -> None:
    client, _, runner, store = control_context

    missing = client.post(
        "/api/v1/control/preflight",
        headers=read_headers(),
        json=analysis_payload(),
    )
    hostile = client.post(
        "/api/v1/control/preflight",
        headers=read_headers(Origin="http://localhost.attacker:8765"),
        json=analysis_payload(),
    )

    assert missing.status_code == 403
    assert hostile.status_code == 403
    assert runner.start_count == 0
    assert store.list() == []


def test_preflight_is_local_and_normalizes_the_request(
    control_context: Any,
    monkeypatch: Any,
) -> None:
    client, _, runner, store = control_context
    monkeypatch.setenv("GITHUB_TOKEN", "configured-for-test")

    response = client.post(
        "/api/v1/control/preflight",
        headers=write_headers(),
        json=analysis_payload(),
    )

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "network_checked": False,
        "credential_configured": True,
        "plan": {
            "repositories": ["fastapi/fastapi"],
            "repository_count": 1,
            "since": "2025-01-01",
            "until": "2025-12-31",
            "per_page": 50,
            "max_pages": 20,
        },
    }
    assert runner.start_count == 0
    assert runner.submit_count == 0
    assert store.list() == []


def test_preflight_reports_missing_collection_credential(
    control_context: Any,
    monkeypatch: Any,
) -> None:
    client, _, runner, _ = control_context
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    response = client.post(
        "/api/v1/control/preflight",
        headers=write_headers(),
        json=analysis_payload(),
    )

    assert response.status_code == 200
    assert response.json()["status"] == "blocked"
    assert response.json()["credential_configured"] is False
    assert runner.start_count == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"repositories": []},
        {"repositories": ["not-a-repository"]},
        {"repositories": ["fastapi/fastapi", "FASTAPI/FASTAPI"]},
        {"since": "2025-13-01"},
        {"since": "2026-01-01", "until": "2025-01-01"},
        {"per_page": 0},
        {"per_page": "100"},
        {"max_pages": 1001},
        {"max_pages": True},
        {"command": "run arbitrary command"},
        {"sql": "select * from secrets"},
        {"output_path": "C:/private/data"},
    ],
)
def test_preflight_rejects_invalid_or_unstructured_inputs_without_side_effects(
    control_context: Any,
    monkeypatch: Any,
    changes: dict[str, Any],
) -> None:
    client, _, runner, store = control_context
    monkeypatch.setenv("GITHUB_TOKEN", "configured-for-test")

    response = client.post(
        "/api/v1/control/preflight",
        headers=write_headers(),
        json=analysis_payload(**changes),
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_request"
    assert runner.start_count == 0
    assert runner.submit_count == 0
    assert store.list() == []


def test_validation_errors_do_not_echo_request_values(
    control_context: Any,
    tmp_path: Path,
) -> None:
    client, _, _, _ = control_context
    sensitive_value = f"{SESSION_TOKEN}:{tmp_path}"

    response = client.post(
        "/api/v1/control/preflight",
        headers=write_headers(),
        json=analysis_payload(command=sensitive_value),
    )

    serialized = response.text
    assert response.status_code == 422
    assert SESSION_TOKEN not in serialized
    assert str(tmp_path) not in serialized


def test_create_requires_a_collection_credential_without_starting_runner(
    control_context: Any,
    monkeypatch: Any,
) -> None:
    client, _, runner, store = control_context
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    response = client.post(
        "/api/v1/control/jobs",
        headers=write_headers(),
        json=analysis_payload(),
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "credential_missing"
    assert runner.start_count == 0
    assert runner.submit_count == 0
    assert store.list() == []


def test_invalid_create_request_does_not_start_runner(
    control_context: Any,
    monkeypatch: Any,
) -> None:
    client, _, runner, store = control_context
    monkeypatch.setenv("GITHUB_TOKEN", "configured-for-test")

    response = client.post(
        "/api/v1/control/jobs",
        headers=write_headers(),
        json=analysis_payload(repositories=["not-a-repository"]),
    )

    assert response.status_code == 422
    assert runner.start_count == 0
    assert runner.submit_count == 0
    assert store.list() == []


def test_busy_runner_rejects_create_without_persisting_a_job(
    control_context: Any,
    monkeypatch: Any,
) -> None:
    client, _, runner, store = control_context
    monkeypatch.setenv("GITHUB_TOKEN", "configured-for-test")

    def reject_start() -> None:
        runner.start_count += 1
        raise RunnerBusyError("internal lock path must not be returned")

    monkeypatch.setattr(runner, "start", reject_start)

    response = client.post(
        "/api/v1/control/jobs",
        headers=write_headers(),
        json=analysis_payload(),
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "runner_busy"
    assert "internal lock path" not in response.text
    assert runner.submit_count == 0
    assert store.list() == []


def test_create_list_show_and_pagination_are_consistent(
    control_context: Any,
    monkeypatch: Any,
) -> None:
    client, _, runner, store = control_context
    monkeypatch.setenv("GITHUB_TOKEN", "configured-for-test")

    first = client.post(
        "/api/v1/control/jobs",
        headers=write_headers(),
        json=analysis_payload(),
    )
    second = client.post(
        "/api/v1/control/jobs",
        headers=write_headers(),
        json=analysis_payload(repositories=["django/django"]),
    )
    page = client.get(
        "/api/v1/control/jobs",
        headers=read_headers(),
        params={"offset": 1, "limit": 1, "status": "queued"},
    )
    newest = client.get(
        "/api/v1/control/jobs",
        headers=read_headers(),
        params={"limit": 1, "order": "desc"},
    )
    detail = client.get(
        f"/api/v1/control/jobs/{first.json()['job_id']}",
        headers=read_headers(),
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["status"] == "queued"
    assert first.json()["request"]["repositories"] == ["fastapi/fastapi"]
    assert runner.start_count == 1
    assert runner.submit_count == 2
    assert len(store.list()) == 2
    assert page.status_code == 200
    assert page.json()["total"] == 2
    assert page.json()["offset"] == 1
    assert page.json()["limit"] == 1
    assert page.json()["items"][0]["job_id"] == second.json()["job_id"]
    assert newest.status_code == 200
    assert newest.json()["items"][0]["job_id"] == second.json()["job_id"]
    assert detail.status_code == 200
    assert detail.json() == first.json()


def test_retry_and_cancel_map_job_state_without_rewriting_the_original(
    control_context: Any,
    monkeypatch: Any,
) -> None:
    client, _, runner, store = control_context
    monkeypatch.setenv("GITHUB_TOKEN", "configured-for-test")
    plan = analysis_payload(repositories=["pallets/flask"])
    original = store.create(
        AnalysisPlan(
            repositories=("pallets/flask",),
            since=datetime.strptime(plan["since"], "%Y-%m-%d").date(),
            until=datetime.strptime(plan["until"], "%Y-%m-%d").date(),
            per_page=50,
            max_pages=20,
        )
    )
    cancelled = store.request_cancel(original.job_id)

    retry = client.post(
        f"/api/v1/control/jobs/{cancelled.job_id}/retry",
        headers=write_headers(),
    )
    retry_id = retry.json()["job_id"]
    cancel_retry = client.post(
        f"/api/v1/control/jobs/{retry_id}/cancel",
        headers=write_headers(),
    )

    assert retry.status_code == 201
    assert retry.json()["retry_of"] == original.job_id
    assert retry.json()["request"] == original.plan.to_dict()
    assert retry_id != original.job_id
    assert store.get(original.job_id).status == "cancelled"
    assert cancel_retry.status_code == 200
    assert cancel_retry.json()["status"] == "cancelled"
    assert runner.start_count == 1
    assert runner.retry_count == 1
    assert runner.cancel_count == 1


def test_unknown_and_non_retryable_jobs_do_not_start_runner(
    control_context: Any,
    monkeypatch: Any,
) -> None:
    client, _, runner, store = control_context
    monkeypatch.setenv("GITHUB_TOKEN", "configured-for-test")
    queued = store.create(
        AnalysisPlan(
            repositories=("fastapi/fastapi",),
            since=datetime(2025, 1, 1).date(),
            until=datetime(2025, 12, 31).date(),
            per_page=100,
            max_pages=100,
        )
    )

    unknown = client.post(
        "/api/v1/control/jobs/job-missing/retry",
        headers=write_headers(),
    )
    conflict = client.post(
        f"/api/v1/control/jobs/{queued.job_id}/retry",
        headers=write_headers(),
    )

    assert unknown.status_code == 404
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "job_state_conflict"
    assert runner.start_count == 0
    assert runner.retry_count == 0


@pytest.mark.parametrize("job_id", ["bad$id", ".hidden", "a" * 97])
def test_invalid_job_ids_are_rejected_without_starting_runner(
    control_context: Any,
    monkeypatch: Any,
    job_id: str,
) -> None:
    client, _, runner, _ = control_context
    monkeypatch.setenv("GITHUB_TOKEN", "configured-for-test")

    detail = client.get(
        f"/api/v1/control/jobs/{job_id}",
        headers=read_headers(),
    )
    retry = client.post(
        f"/api/v1/control/jobs/{job_id}/retry",
        headers=write_headers(),
    )
    cancel = client.post(
        f"/api/v1/control/jobs/{job_id}/cancel",
        headers=write_headers(),
    )

    assert detail.status_code == 422
    assert retry.status_code == 422
    assert cancel.status_code == 422
    assert runner.start_count == 0
    assert runner.retry_count == 0
    assert runner.cancel_count == 0


@pytest.mark.parametrize(
    "encoded_job_id",
    ["%2E%2E%2Foutside", "%2E%2E%5Coutside"],
)
def test_encoded_path_escape_cannot_reach_job_storage(
    control_context: Any,
    encoded_job_id: str,
) -> None:
    client, _, runner, store = control_context

    response = client.get(
        f"/api/v1/control/jobs/{encoded_job_id}",
        headers=read_headers(),
    )

    assert response.status_code in {404, 422}
    assert runner.start_count == 0
    assert store.list() == []


def test_job_store_failures_are_generic_and_do_not_expose_local_paths(
    control_context: Any,
    tmp_path: Path,
) -> None:
    client, _, _, store = control_context
    corrupt = store.root / "job-corrupt.json"
    corrupt.write_text("not-json", encoding="utf-8")

    response = client.get("/api/v1/control/jobs", headers=read_headers())

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "job_storage_unavailable"
    assert str(tmp_path) not in response.text
    assert SESSION_TOKEN not in response.text


def test_unsupported_methods_and_cross_origin_preflight_have_no_cors_grant(
    control_context: Any,
) -> None:
    client, _, runner, store = control_context

    put_response = client.put(
        "/api/v1/control/jobs",
        headers=write_headers(),
        json=analysis_payload(),
    )
    options_response = client.options(
        "/api/v1/control/jobs",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": SESSION_HEADER,
        },
    )

    assert put_response.status_code == 405
    assert options_response.status_code == 405
    assert "access-control-allow-origin" not in options_response.headers
    assert "access-control-allow-credentials" not in options_response.headers
    assert runner.start_count == 0
    assert store.list() == []


def test_control_runtime_rejects_non_loopback_allowlists(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs")
    runner = FakeRunner(store)

    with pytest.raises(ValueError, match="loopback"):
        ControlRuntime(
            runner=runner,  # type: ignore[arg-type]
            session_token=SESSION_TOKEN,
            allowed_hosts=frozenset({"example.com:8765"}),
            allowed_origins=frozenset({ORIGIN}),
        )
    with pytest.raises(ValueError, match="loopback"):
        ControlRuntime(
            runner=runner,  # type: ignore[arg-type]
            session_token=SESSION_TOKEN,
            allowed_hosts=frozenset({"127.0.0.1:8765"}),
            allowed_origins=frozenset({"http://example.com:8765"}),
        )


def test_control_runtime_factory_uses_distinct_non_persistent_tokens(
    tmp_path: Path,
) -> None:
    runner = FakeRunner(JobStore(tmp_path / "jobs"))

    first = ControlRuntime.create(
        runner,  # type: ignore[arg-type]
        allowed_hosts=frozenset({"127.0.0.1:8765"}),
        allowed_origins=frozenset({ORIGIN}),
    )
    second = ControlRuntime.create(
        runner,  # type: ignore[arg-type]
        allowed_hosts=frozenset({"127.0.0.1:8765"}),
        allowed_origins=frozenset({ORIGIN}),
    )

    assert len(first.session_token) >= 32
    assert first.session_token != second.session_token
    assert first.session_token not in repr(first)


def test_app_shutdown_stops_an_activated_runner(
    control_context: Any,
    monkeypatch: Any,
) -> None:
    _, runtime, runner, _ = control_context
    monkeypatch.setenv("GITHUB_TOKEN", "configured-for-test")

    with TestClient(create_app(runtime), base_url=BASE_URL) as client:
        response = client.post(
            "/api/v1/control/jobs",
            headers=write_headers(),
            json=analysis_payload(),
        )
        assert response.status_code == 201
        assert runner.is_running is True

    assert runner.is_running is False
    assert runner.stop_count == 1
    assert runner.stop_timeout is None

    with pytest.raises(RunnerBusyError, match="runner is stopping"):
        runtime.ensure_runner_started()


def test_app_startup_recovers_stale_jobs_without_credentials(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    store = JobStore(
        tmp_path / "data" / "runtime" / "jobs",
        id_factory=iter(("job-stale", "job-queued")).__next__,
    )
    plan = preflight_analysis("one/repo", "2026-01-01", "2026-01-31")
    stale = store.create(plan)
    queued = store.create(plan)
    assert store.claim_next().job_id == stale.job_id
    runner = SerialJobRunner(
        store,
        paths=AnalysisPaths(
            raw_root=tmp_path / "data" / "raw",
            processed_root=tmp_path / "data" / "processed",
            curated_root=tmp_path / "data" / "curated",
            reports_root=tmp_path / "data" / "reports" / "batch_pipeline",
        ),
    )
    runtime = ControlRuntime(
        runner=runner,
        session_token=SESSION_TOKEN,
        allowed_hosts=frozenset({"127.0.0.1:8765"}),
        allowed_origins=frozenset({ORIGIN}),
        workspace_root=tmp_path,
    )

    with TestClient(create_app(runtime), base_url=BASE_URL) as client:
        capabilities = client.get(
            "/api/v1/control/capabilities",
            headers=read_headers(),
        )
        jobs = client.get("/api/v1/control/jobs", headers=read_headers())
        rejected_create = client.post(
            "/api/v1/control/jobs",
            headers=write_headers(),
            json=analysis_payload(),
        )

        assert capabilities.status_code == 200
        assert capabilities.json()["credential_configured"] is False
        assert capabilities.json()["runner_active"] is False
        assert jobs.status_code == 200
        assert {
            item["job_id"]: item["status"] for item in jobs.json()["items"]
        } == {
            stale.job_id: "interrupted",
            queued.job_id: "queued",
        }
        assert rejected_create.status_code == 409
        assert rejected_create.json()["detail"]["code"] == "credential_missing"

    assert runner.is_running is False
    assert store.get(stale.job_id).status == "interrupted"
    assert store.get(queued.job_id).status == "queued"


def test_app_shutdown_waits_for_active_job_without_blocking_lifespan_loop(
    tmp_path: Path,
) -> None:
    job_ids = iter(("job-shutdown-active", "job-shutdown-queued"))
    store = JobStore(
        tmp_path / "data" / "runtime" / "jobs",
        id_factory=lambda: next(job_ids),
    )
    active = store.create(
        preflight_analysis(
            "one/repo", "2026-01-01", "2026-01-31", per_page=50, max_pages=20
        )
    )
    queued = store.create(
        preflight_analysis(
            "two/repo", "2026-01-01", "2026-01-31", per_page=50, max_pages=20
        )
    )
    collection_started = threading.Event()
    release_collection = threading.Event()

    def execute(
        record: JobRecord,
        cancel_check: Any,
        stage_callback: Any,
    ) -> AnalysisResult:
        stage_callback("collection")
        collection_started.set()
        if not release_collection.wait(5):
            raise AssertionError("collection was not released")
        stage_callback("pipeline")
        return AnalysisResult(
            batch_id="batch-001",
            report_id="batch-001",
            status="success",
            collection_status="success",
            repository_count=1,
            success_count=1,
            failure_count=0,
            items=(
                AnalysisItemResult(
                    repo=record.plan.repositories[0],
                    source_run_id="run-001",
                    status="success",
                    stages=(("processing", "success"),),
                    errors=(),
                ),
            ),
        )

    runner = SerialJobRunner(
        store,
        executor=execute,
        paths=AnalysisPaths(
            raw_root=tmp_path / "data" / "raw",
            processed_root=tmp_path / "data" / "processed",
            curated_root=tmp_path / "data" / "curated",
            reports_root=tmp_path / "data" / "reports" / "batch_pipeline",
        ),
        poll_interval=0.01,
    )
    runtime = ControlRuntime(
        runner=runner,
        session_token=SESSION_TOKEN,
        allowed_hosts=frozenset({"127.0.0.1:8765"}),
        allowed_origins=frozenset({ORIGIN}),
        workspace_root=tmp_path,
    )
    app = create_app(runtime)

    async def exercise_lifespan() -> None:
        lifespan = app.router.lifespan_context(app)
        await lifespan.__aenter__()
        runner.start()
        assert await asyncio.to_thread(collection_started.wait, 2)
        shutdown = asyncio.create_task(lifespan.__aexit__(None, None, None))
        try:
            await asyncio.wait_for(asyncio.sleep(0.01), timeout=0.2)
            deadline = time.monotonic() + 2
            while not store.get(active.job_id).cancel_requested:
                assert time.monotonic() < deadline
                await asyncio.sleep(0.01)
            assert not shutdown.done()
            release_collection.set()
            await asyncio.wait_for(shutdown, timeout=2)
        finally:
            release_collection.set()
            if not shutdown.done():
                await shutdown

    asyncio.run(exercise_lifespan())

    assert store.get(active.job_id).status == "cancelled"
    assert store.get(queued.job_id).status == "queued"
    assert runner.is_running is False


def test_control_api_runs_through_the_real_serial_runner(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    counter = iter(range(1, 10))
    store = JobStore(
        tmp_path / "data" / "runtime" / "jobs",
        id_factory=lambda: f"job-real-{next(counter):03d}",
    )

    def execute(
        record: JobRecord,
        cancel_check: Any,
        stage_callback: Any,
    ) -> AnalysisResult:
        assert cancel_check() is False
        stage_callback("collection")
        stage_callback("pipeline")
        return AnalysisResult(
            batch_id="batch-001",
            report_id="batch-001",
            status="success",
            collection_status="success",
            repository_count=1,
            success_count=1,
            failure_count=0,
            items=(
                AnalysisItemResult(
                    repo=record.plan.repositories[0],
                    source_run_id="run-001",
                    status="success",
                    stages=(("processing", "success"),),
                    errors=(),
                ),
            ),
        )

    runner = SerialJobRunner(
        store,
        executor=execute,
        paths=AnalysisPaths(
            raw_root=tmp_path / "data" / "raw",
            processed_root=tmp_path / "data" / "processed",
            curated_root=tmp_path / "data" / "curated",
            reports_root=tmp_path / "data" / "reports" / "batch_pipeline",
        ),
        poll_interval=0.01,
    )
    runtime = ControlRuntime(
        runner=runner,
        session_token=SESSION_TOKEN,
        allowed_hosts=frozenset({"127.0.0.1:8765"}),
        allowed_origins=frozenset({ORIGIN}),
        workspace_root=tmp_path,
    )
    monkeypatch.setenv("GITHUB_TOKEN", "configured-for-test")

    with TestClient(create_app(runtime), base_url=BASE_URL) as client:
        created = client.post(
            "/api/v1/control/jobs",
            headers=write_headers(),
            json=analysis_payload(),
        )
        assert created.status_code == 201
        deadline = time.monotonic() + 2.0
        while store.get(created.json()["job_id"]).status != "success":
            assert time.monotonic() < deadline
            time.sleep(0.01)

    completed = store.get(created.json()["job_id"])
    assert completed.status == "success"
    assert completed.result is not None
    assert completed.result["items"][0]["repo"] == "fastapi/fastapi"
    assert runner.is_running is False
