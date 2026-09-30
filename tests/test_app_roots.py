from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from project_health.api.main import create_app
from project_health.local_app import _create_local_application


def _frontend_dist(root: Path) -> Path:
    dist = root / "frontend" / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text(
        '<!doctype html><meta name="project-health-session" content="">',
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
