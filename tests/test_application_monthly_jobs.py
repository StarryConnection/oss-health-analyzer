import json
import os
from pathlib import Path
import subprocess
import time

import pytest
from fastapi.testclient import TestClient

from project_health import local_app, pipeline
from project_health.api.control import SESSION_HEADER
from project_health.application.analysis import AnalysisPaths, preflight_analysis, run_existing_batch
from project_health.ingestion import batch
from project_health.storage.monthly_partitions import read_month
from project_health.storage.raw_monthly_partitions import reconstruct_raw_file
from test_ingestion import FakeClient
from test_local_app import frontend_dist


def _synthetic_collection(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    stamp = "2026-01-03T00:00:00Z"
    commit = {"sha": "1234567890", "commit": {"author": {"date": stamp}, "committer": {"date": stamp}}}
    client = FakeClient({"commits": [commit], "issues": [], "pulls": [], "contributors": [], "releases": []})
    monkeypatch.setenv("GITHUB_TOKEN", "synthetic-credential")
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    monkeypatch.setattr(batch, "GitHubClient", lambda **_: client)
    return commit


@pytest.mark.parametrize("metrics_failure", [False, True])
def test_job_projections(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, metrics_failure: bool) -> None:
    commit = _synthetic_collection(monkeypatch)
    dist = frontend_dist(tmp_path)
    root = tmp_path / "ws"
    base_url = "http://127.0.0.1:18761"
    app = local_app._create_local_application(dist, host="127.0.0.1", port=18761, project_root=root)
    runtime = app.state.control_runtime
    assert not (root / "data" / "monthly").exists()
    if metrics_failure:
        create_projection = pipeline.create_monthly_projection

        def project(source, target, *, kind, **expected):
            if kind == "metrics":
                raise OSError("synthetic metrics projection write failure")
            return create_projection(source, target, kind=kind, **expected)

        monkeypatch.setattr(pipeline, "create_monthly_projection", project)

    with TestClient(app, base_url=base_url) as client:
        endpoint = "/api/v1/control/jobs"
        headers = {SESSION_HEADER: runtime.session_token}
        response = client.post(
            endpoint,
            headers={**headers, "Origin": base_url},
            json={"repositories": ["octocat/Hello-World"], "since": "2026-01-01", "until": "2026-01-31"},
        )
        assert response.status_code == 201, response.text
        job_id = response.json()["job_id"]
        end = time.monotonic() + 10
        while True:
            response = client.get(f"{endpoint}/{job_id}", headers=headers)
            assert response.status_code == 200, response.text
            job = response.json()
            if job["status"] not in {"queued", "running"}:
                break
            assert time.monotonic() < end, "synthetic job did not finish"
            time.sleep(0.05)

    assert job["status"] == ("partial_failure" if metrics_failure else "success"), job
    item = job["result"]["items"][0]
    assert "mysql_monthly" not in item["stages"]
    assert item["stages"]["raw_projection"] == item["stages"]["processed_projection"] == "success"
    assert item["stages"]["metrics_projection"] == ("failed" if metrics_failure else "success")
    assert item["stages"]["metrics"] == item["stages"]["calibrated-v1"] == "success"
    run_dirs = list((root / "data" / "monthly" / job["result"]["batch_id"]).iterdir())
    assert len(run_dirs) == 1
    projection = run_dirs[0]
    assert json.loads(reconstruct_raw_file(projection / "raw", "commits")) == commit
    processed = read_month(projection / "processed", "2026-01", "commits")
    assert [row["source_run_id"] for row in processed] == [item["source_run_id"]]
    curated = root / "data" / "curated" / "octocat__Hello-World" / item["source_run_id"]
    authoritative_metric = json.loads((curated / "metrics.jsonl").read_bytes())
    assert authoritative_metric["commit_count"] == 1 and (curated / "health.json").is_file()
    if metrics_failure:
        assert not (projection / "metrics").exists()
        assert item["errors"][0]["stage"] == "metrics_projection"
    else:
        assert read_month(projection / "metrics", "2026-01", "metrics") == [authoritative_metric]


def test_local_batch_uses_optional_projection_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _synthetic_collection(monkeypatch)
    plan = preflight_analysis("octocat/Hello-World", "2026-01-01", "2026-01-31")
    paths = AnalysisPaths(
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "proc",
        curated_root=tmp_path / "cur",
        reports_root=tmp_path / "report",
        projection_root=tmp_path / "monthly",
    )
    existing = batch.run_batch_config(plan.to_batch_config(), paths.raw_root)
    monkeypatch.setattr(batch, "GitHubClient", lambda **_: pytest.fail("local batch must not collect"))
    result = run_existing_batch(existing.name, paths=paths)
    assert result.status == "success"
    assert set(dict(result.items[0].stages)) >= {"raw_projection", "processed_projection", "metrics_projection"}
    assert len(list(paths.projection_root.glob("*/*/*/projection.json"))) == 3


def test_local_app_rejects_linked_monthly_root(tmp_path: Path) -> None:
    dist = frontend_dist(tmp_path)
    root = tmp_path / "ws"
    (root / "data").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "sentinel"
    sentinel.write_bytes(b"keep")
    link = root / "data" / "monthly"
    if os.name == "nt":
        result = subprocess.run(f'mklink /J "{link}" "{outside}"', shell=True, capture_output=True)
        if result.returncode != 0:
            pytest.skip("Windows directory junction could not be created")
    else:
        link.symlink_to(outside, target_is_directory=True)

    try:
        with pytest.raises(local_app.LocalAppError) as error:
            local_app._create_local_application(dist, host="127.0.0.1", port=18761, project_root=root)
        assert error.value.code == "runtime_init_failed"
        assert list(outside.iterdir()) == [sentinel]
        assert sentinel.read_bytes() == b"keep"
    finally:
        if os.name == "nt":
            link.rmdir()
        else:
            link.unlink()
