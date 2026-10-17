from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from project_health.analytics.health import calculate_health
from project_health.api.main import create_app
from project_health.local_app import _create_local_application
from project_health.storage import mysql_store


def _frontend_dist(root: Path) -> Path:
    dist = root / "frontend" / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text(
        '<!doctype html><html><head><meta name="project-health-session" content="">'
        '<meta name="project-health-commit-time-basis" content="1"></head></html>',
        encoding="utf-8",
    )
    return dist


def _write_empty_run(project_root: Path, repo: str, run_id: str) -> None:
    run_dir = (
        project_root
        / "data"
        / "curated"
        / repo.replace("/", "__", 1)
        / run_id
    )
    run_dir.mkdir(parents=True)
    (run_dir / "summary.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "repo": repo,
                "source_run_id": run_id,
                "granularity": "month",
                "period_start": None,
                "period_end": None,
                "period_count": 0,
                "totals": {
                    "pr_closed_count": 0,
                    "pr_merged_count": 0,
                    "pr_merge_rate": None,
                },
            }
        ),
        encoding="utf-8",
    )
    (run_dir / "metrics.jsonl").write_text("", encoding="utf-8")


def _write_metric_run(
    project_root: Path,
    repo: str,
    run_id: str,
    commit_count: int,
) -> None:
    run_dir = (
        project_root
        / "data"
        / "curated"
        / repo.replace("/", "__", 1)
        / run_id
    )
    run_dir.mkdir(parents=True)
    row = {
        "schema_version": 1,
        "repo": repo,
        "source_run_id": run_id,
        "period": "2026-01",
        "period_start": "2026-01-01T00:00:00Z",
        "period_end": "2026-02-01T00:00:00Z",
        "commit_count": commit_count,
        "issue_opened_count": 0,
        "issue_closed_count": 0,
        "pr_opened_count": 0,
        "pr_closed_count": 0,
        "pr_merged_count": 0,
        "pr_merge_rate": None,
        "active_contributor_count": 0,
        "release_count": 0,
        "issue_closed_duration_sample_count": 0,
        "issue_closed_median_days": None,
        "pr_merged_duration_sample_count": 0,
        "pr_merged_median_days": None,
    }
    (run_dir / "summary.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "repo": repo,
                "source_run_id": run_id,
                "granularity": "month",
                "period_start": row["period_start"],
                "period_end": row["period_end"],
                "period_count": 1,
                "totals": {
                    "pr_closed_count": 0,
                    "pr_merged_count": 0,
                    "pr_merge_rate": None,
                },
            }
        ),
        encoding="utf-8",
    )
    (run_dir / "metrics.jsonl").write_text(json.dumps(row), encoding="utf-8")
    calculate_health(run_dir)


def _write_experiment_report(project_root: Path, identity: str) -> None:
    report = {
        "schema_version": 1,
        "experiment_id": f"experiment-{identity}",
        "batch_id": f"batch-{identity}",
        "generated_at": "2026-09-30T00:00:00Z",
        "provisional": True,
        "status": "success",
        "repository_count": 0,
        "eligible_repository_count": 0,
        "excluded_repository_count": 0,
        "items": [],
        "comparison": {},
        "window": {
            "since": "2026-01-01",
            "until": "2026-01-31",
            "start": "2026-01-01T00:00:00Z",
            "end_exclusive": "2026-02-01T00:00:00Z",
        },
    }
    path = project_root / "data" / "reports" / "experiments" / f"{identity}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report), encoding="utf-8")


def test_local_apps_keep_curated_and_report_roots_isolated_concurrently(
    tmp_path: Path,
    monkeypatch,
) -> None:
    working_root = tmp_path / "working"
    working_root.mkdir()
    monkeypatch.chdir(working_root)

    roots = [tmp_path / "project-a", tmp_path / "project-b"]
    identities = ["project-a", "project-b"]
    apps = []
    for index, (root, identity) in enumerate(zip(roots, identities), start=1):
        root.mkdir()
        _write_empty_run(root, f"owner/{identity}", f"run-{identity}")
        _write_experiment_report(root, identity)
        apps.append(
            _create_local_application(
                _frontend_dist(root),
                host="127.0.0.1",
                port=18760 + index,
                project_root=root,
            )
        )

    # These process-wide settings must not override an app's bound workspace.
    _write_empty_run(tmp_path / "environment", "owner/environment", "run-env")
    _write_experiment_report(tmp_path / "environment", "environment")
    monkeypatch.setenv(
        "CURATED_DATA_ROOT",
        str(tmp_path / "environment" / "data" / "curated"),
    )
    monkeypatch.setenv(
        "REPORTS_ROOT",
        str(tmp_path / "environment" / "data" / "reports"),
    )

    async def fetch() -> tuple[httpx.Response, ...]:
        async with (
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=apps[0]),
                base_url="http://127.0.0.1:18761",
            ) as client_a,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=apps[1]),
                base_url="http://127.0.0.1:18762",
            ) as client_b,
        ):
            return tuple(
                await asyncio.gather(
                    client_a.get("/api/v1/runs"),
                    client_b.get("/api/v1/runs"),
                    client_a.get("/api/v1/reports/experiments"),
                    client_b.get("/api/v1/reports/experiments"),
                )
            )

    runs_a, runs_b, reports_a, reports_b = asyncio.run(fetch())

    assert [item["repo"] for item in runs_a.json()["items"]] == [
        "owner/project-a"
    ]
    assert [item["repo"] for item in runs_b.json()["items"]] == [
        "owner/project-b"
    ]
    assert [item["report_id"] for item in reports_a.json()["items"]] == [
        "project-a.json"
    ]
    assert [item["report_id"] for item in reports_b.json()["items"]] == [
        "project-b.json"
    ]


def test_default_api_still_uses_environment_then_cwd_data_roots(
    tmp_path: Path,
    monkeypatch,
) -> None:
    cwd = tmp_path / "working"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    env_root = tmp_path / "environment"
    env_root.mkdir()
    _write_empty_run(env_root, "owner/env", "run-env")
    _write_experiment_report(env_root, "env")
    monkeypatch.setenv("CURATED_DATA_ROOT", str(env_root / "data" / "curated"))
    monkeypatch.setenv("REPORTS_ROOT", str(env_root / "data" / "reports"))

    with TestClient(create_app()) as client:
        env_runs = client.get("/api/v1/runs")
        env_reports = client.get("/api/v1/reports/experiments")

    assert [item["repo"] for item in env_runs.json()["items"]] == ["owner/env"]
    assert [item["report_id"] for item in env_reports.json()["items"]] == [
        "env.json"
    ]

    monkeypatch.delenv("CURATED_DATA_ROOT")
    monkeypatch.delenv("REPORTS_ROOT")
    _write_empty_run(cwd, "owner/cwd", "run-cwd")
    _write_experiment_report(cwd, "cwd")
    with TestClient(create_app()) as client:
        cwd_runs = client.get("/api/v1/runs")
        cwd_reports = client.get("/api/v1/reports/experiments")

    assert [item["repo"] for item in cwd_runs.json()["items"]] == ["owner/cwd"]
    assert [item["report_id"] for item in cwd_reports.json()["items"]] == [
        "cwd.json"
    ]


def test_local_api_uses_bound_files_when_cwd_dotenv_selects_mysql(
    tmp_path: Path,
    monkeypatch,
) -> None:
    cwd = tmp_path / "working"
    selected = tmp_path / "selected"
    stale = tmp_path / "stale"
    cwd.mkdir()
    selected.mkdir()
    stale.mkdir()
    monkeypatch.chdir(cwd)
    (cwd / ".env").write_text(
        "API_DATA_BACKEND=mysql\n"
        f"CURATED_DATA_ROOT={stale / 'data' / 'curated'}\n"
        f"REPORTS_ROOT={stale / 'data' / 'reports'}\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("API_DATA_BACKEND", raising=False)
    _write_metric_run(selected, "owner/project", "selected-run", 7)
    _write_metric_run(stale, "owner/project", "selected-run", 99)
    _write_experiment_report(selected, "selected")
    _write_experiment_report(stale, "stale")
    app = _create_local_application(
        _frontend_dist(selected),
        host="127.0.0.1",
        port=18763,
        project_root=selected,
    )

    def unexpected_mysql(*args):
        raise mysql_store.MySQLStoreError("unexpected optional backend call")

    monkeypatch.setattr(mysql_store, "list_runs", unexpected_mysql)
    monkeypatch.setattr(mysql_store, "get_metrics", unexpected_mysql)
    monkeypatch.setattr(mysql_store, "get_health", unexpected_mysql)
    monkeypatch.setattr(mysql_store, "list_reports", unexpected_mysql)

    with TestClient(app, base_url="http://127.0.0.1:18763") as client:
        runs = client.get("/api/v1/runs")
        metrics = client.get(
            "/api/v1/projects/owner/project/runs/selected-run/metrics"
        )
        health = client.get(
            "/api/v1/projects/owner/project/runs/selected-run/health"
        )
        reports = client.get("/api/v1/reports/experiments")

        assert runs.status_code == 200
        assert [item["source_run_id"] for item in runs.json()["items"]] == [
            "selected-run"
        ]
        assert metrics.status_code == 200
        assert metrics.json()["items"][0]["commit_count"] == 7
        assert health.status_code == 200
        assert health.json()["period_count"] == 1
        assert reports.status_code == 200
        assert [item["report_id"] for item in reports.json()["items"]] == [
            "selected.json"
        ]
    assert "API_DATA_BACKEND" not in os.environ


def test_local_api_keeps_explicit_mysql_backend_available(
    tmp_path: Path,
    monkeypatch,
) -> None:
    cwd = tmp_path / "working"
    selected = tmp_path / "selected"
    cwd.mkdir()
    selected.mkdir()
    monkeypatch.chdir(cwd)
    (cwd / ".env").write_text("API_DATA_BACKEND=files\n", encoding="utf-8")
    monkeypatch.setenv("API_DATA_BACKEND", "mysql")
    run_item = {
        "repo": "owner/mysql",
        "source_run_id": "mysql-run",
        "period_start": None,
        "period_end": None,
        "period_count": 0,
        "health_available": False,
    }
    monkeypatch.setattr(mysql_store, "list_runs", lambda: [run_item])
    app = _create_local_application(
        _frontend_dist(selected),
        host="127.0.0.1",
        port=18764,
        project_root=selected,
    )

    with TestClient(app, base_url="http://127.0.0.1:18764") as client:
        response = client.get("/api/v1/runs")

    assert response.status_code == 200
    assert response.json() == {"items": [{**run_item, "coverage_status": "unknown"}]}


def test_default_api_still_loads_mysql_backend_from_cwd_dotenv(
    tmp_path: Path,
    monkeypatch,
) -> None:
    previous_backend = os.environ.get("API_DATA_BACKEND")
    cwd = tmp_path / "working"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    # This test explicitly reads only its own synthetic dotenv fixture.
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    (cwd / ".env").write_text("API_DATA_BACKEND=mysql\n", encoding="utf-8")
    monkeypatch.delenv("API_DATA_BACKEND", raising=False)
    run_item = {
        "repo": "owner/mysql",
        "source_run_id": "mysql-run",
        "period_start": None,
        "period_end": None,
        "period_count": 0,
        "health_available": False,
    }
    monkeypatch.setattr(mysql_store, "list_runs", lambda: [run_item])

    try:
        with TestClient(create_app()) as client:
            response = client.get("/api/v1/runs")

        assert response.status_code == 200
        assert response.json() == {"items": [{**run_item, "coverage_status": "unknown"}]}
        assert os.environ["API_DATA_BACKEND"] == "mysql"
    finally:
        if previous_backend is None:
            os.environ.pop("API_DATA_BACKEND", None)
        else:
            os.environ["API_DATA_BACKEND"] = previous_backend
