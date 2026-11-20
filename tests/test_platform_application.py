"""Offline platform pipeline, control authorization and strict import integration."""
from __future__ import annotations

import json
from pathlib import Path
import time

import pytest
from fastapi.testclient import TestClient

from project_health.application import AnalysisPaths, JobStore, SerialJobRunner, preflight_analysis, run_analysis
from project_health.application.curated_import import CuratedImportService
from project_health.application.platform_registry import PlatformRegistry
from project_health.api.control import ControlRuntime, SESSION_HEADER
from project_health.api.main import create_app
from project_health.api.context import ProjectRootMiddleware
from project_health.ingestion import platform_collector
from project_health import cli
from project_health.analytics import cli as analytics_cli
from test_platform_ingestion import FakeClient, _payload_key

SESSION = "synthetic-platform-session-0123456789abcdef"
BASE = "http://127.0.0.1:19271"
READ = {SESSION_HEADER: SESSION}
WRITE = {**READ, "Origin": BASE}


def paths_for(root: Path) -> AnalysisPaths:
    return AnalysisPaths(raw_root=root / "data/raw", processed_root=root / "data/processed",
                         curated_root=root / "data/curated", reports_root=root / "data/reports/batch_pipeline")


def configure_synthetic(platform: str, repo: str = "acme/demo", *, remote_id: int = 27, empty: bool = False, unavailable: bool = False):
    """Feed the real collector synthetic native records; no external transport."""
    root = f"repos/{repo}" if platform == "gitee" else f"projects/{remote_id}"
    detail_path = root if platform == "gitee" else "projects/" + repo.replace("/", "%2F")
    detail = {"id": remote_id, "default_branch": "main", "visibility": "public", "empty_repo": empty,
              "issues_enabled": not unavailable, "pull_requests_enabled": True, "merge_requests_enabled": True}
    detail["full_name" if platform == "gitee" else "path_with_namespace"] = repo
    FakeClient.details[detail_path] = detail
    if platform == "gitee":
        commit = {"sha": "a" * 40, "author": {"id": 100, "login": "one"},
                  "commit": {"author": {"date": "2025-01-10T12:00:00Z"}, "committer": {"date": "2025-02-01T00:00:00Z"}}}
        endpoint, branch = f"{root}/commits", "sha"
        for state in ("open", "progressing", "closed", "rejected"):
            FakeClient.payloads[_payload_key(f"{root}/issues", per_page=100, page=1, state=state)] = ([] if empty or state != "closed" else
                [{"id": 201, "number": "I9ABC", "state": state, "created_at": "2025-01-11T00:00:00Z", "finished_at": "2025-01-13T00:00:00Z", "user": {"id": 100, "login": "one"}}])
        for state in ("open", "closed", "merged"):
            FakeClient.payloads[_payload_key(f"{root}/pulls", per_page=100, page=1, state=state)] = ([] if empty or state != "merged" else
                [{"id": 301, "number": 3, "state": "merged", "created_at": "2025-01-12T00:00:00Z", "closed_at": "2025-01-14T00:00:00Z", "merged_at": "2025-01-14T00:00:00Z", "user": {"id": 101, "login": "two"}}])
        FakeClient.payloads[_payload_key(f"{root}/contributors", per_page=100, page=1)] = [] if empty else [{"id": 100, "login": "one", "contributions": 1}]
        release = {"id": 401, "tag_name": "v1", "published_at": "2025-01-15T00:00:00Z", "author": {"id": 100, "login": "one"}}
    else:
        commit = {"id": "a" * 40, "authored_date": "2025-01-10T12:00:00Z", "committed_date": "2025-02-01T00:00:00Z", "author_name": "one", "author_email": "one@example.invalid"}
        endpoint, branch = f"{root}/repository/commits", "ref_name"
        FakeClient.payloads[_payload_key(f"{root}/issues", per_page=100, page=1, scope="all", state="all")] = [] if empty else [{"id": 201, "iid": 1, "state": "closed", "created_at": "2025-01-11T00:00:00Z", "closed_at": "2025-01-13T00:00:00Z", "author": {"id": 100, "username": "one"}}]
        FakeClient.payloads[_payload_key(f"{root}/merge_requests", per_page=100, page=1, scope="all", state="all")] = [] if empty else [{"id": 301, "iid": 3, "state": "merged", "created_at": "2025-01-12T00:00:00Z", "closed_at": None, "merged_at": "2025-01-14T00:00:00Z", "author": {"id": 101, "username": "two"}}]
        FakeClient.payloads[_payload_key(f"{root}/repository/contributors", per_page=100, page=1)] = [] if empty else [{"name": "one", "email": "one@example.invalid", "commits": 1}]
        release = {"tag_name": "v1", "released_at": "2025-01-15T00:00:00Z", "author": {"id": 100, "username": "one"}}
    FakeClient.payloads[_payload_key(endpoint, per_page=100, page=1, **{branch: "main"})] = [] if empty else [commit]
    FakeClient.payloads[_payload_key(f"{root}/releases", per_page=100, page=1)] = [] if empty else [release]


@pytest.fixture(autouse=True)
def isolated_platforms(monkeypatch):
    for key in ("GITHUB_TOKEN", "GITEE_TOKEN", "GITLAB_TOKEN", "API_DATA_BACKEND"):
        monkeypatch.delenv(key, raising=False)
    FakeClient.payloads, FakeClient.details, FakeClient.failures, FakeClient.page_counts, FakeClient.requests = {}, {}, set(), {}, []
    FakeClient.page_payloads = {}
    monkeypatch.setattr(platform_collector, "PlatformRestClient", FakeClient)


def run_synthetic(root: Path, platform: str = "gitee", *, repo="acme/demo", remote_id=27, instance_id=None, instance_url=None, empty=False, unavailable=False, max_pages=10):
    configure_synthetic(platform, repo, remote_id=remote_id, empty=empty, unavailable=unavailable)
    plan = preflight_analysis([repo], "2025-01-01", "2025-01-31", platform=platform, instance_id=instance_id,
                              instance_url=instance_url, per_page=100, max_pages=max_pages)
    result = run_analysis(plan, paths=paths_for(root), token="synthetic-test-pat")
    item = result.items[0]
    assert item.source_run_id is not None, result.to_dict()
    run_dir = root / "data/curated" / item.repository_identity["repository_id"] / item.source_run_id
    return result, run_dir


def client_for(root: Path):
    store = JobStore(root / "data/runtime/jobs", workspace_root=root)
    runtime = ControlRuntime(runner=SerialJobRunner(store, paths=paths_for(root)), session_token=SESSION,
                             allowed_hosts=frozenset({"127.0.0.1:19271"}), allowed_origins=frozenset({BASE}), workspace_root=root)
    app = create_app(runtime)
    app.add_middleware(ProjectRootMiddleware, project_root=root)
    return TestClient(app, base_url=BASE), runtime


@pytest.mark.parametrize("platform", ["gitee", "gitlab"])
def test_synthetic_collection_to_models_control_api_and_explanations(tmp_path, platform):
    result, run_dir = run_synthetic(tmp_path, platform)
    assert result.status == ("success" if platform == "gitee" else "partial_failure"), result.to_dict()
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    # The fixture's author is in January but committer is exactly February 1.
    # New collected v2 runs use the explicitly declared committed-time window.
    assert summary["totals"]["commit_count"] == 0
    assert summary["source"]["commit_time_basis"] == "committed_at"
    assert summary["totals"]["issue_closed_count"] == 1
    assert summary["totals"]["pr_merged_count"] == 1
    assert summary["totals"]["release_count"] == 1
    if platform == "gitlab":
        processed = next((tmp_path / "data/processed" / summary["repository_identity"]["repository_id"]).glob("*/manifest.json"))
        manifest = json.loads(processed.read_text(encoding="utf-8"))
        assert manifest["source_collection"]["contributors"]["status"] == "complete"
        assert manifest["source_collection"]["releases"]["status"] == "complete"
        row = json.loads((run_dir / "metrics.jsonl").read_text(encoding="utf-8"))
        assert row["release_count"] == 1
        # The only unidentified commit is outside this new committed window;
        # the remaining Issue/MR/Release actors are two stable accounts.
        assert row["active_contributor_count"] == 2
    assert (run_dir / "health.json").is_file() and (run_dir / "health-calibrated.json").is_file()
    client, runtime = client_for(tmp_path)
    with client:
        assert client.get("/api/v1/runs").json()["items"] == []
        assert client.get("/api/v1/control/runs").status_code == 401
        runs = client.get("/api/v1/control/runs", headers=READ)
        assert runs.status_code == 200, runs.text
        assert runs.json()["items"][0]["repository_identity"] == summary["repository_identity"]
        base = f'/api/v1/control/repositories/{summary["repository_identity"]["repository_id"]}/runs/{run_dir.name}'
        for kind in ("summary", "metrics", "coverage", "health", "health-explanation"):
            assert client.get(base + "/" + kind).status_code == 401
            response = client.get(base + "/" + kind, headers=READ)
            assert response.status_code == 200, response.text
            assert response.json()["schema_version"] == 2
            assert response.json()["repository_identity"] == summary["repository_identity"]
        for model in ("baseline-v1", "calibrated-v1"):
            explanation = client.get(base + "/health-explanation", params={"model": model}, headers=READ)
            assert explanation.json()["periods"][0]["available"] is True, explanation.text


@pytest.mark.parametrize("platform", ["gitee", "gitlab"])
def test_contributor_structure_route_is_registered_and_optional(tmp_path, platform):
    """可选扩展必须真的能通过受保护路由读到。

    路由漏登记时读取端只会在前端表现为 404：面板退回中性文案、导出静默丢列，
    而 `get_platform_detail(kind="contributor-structure")` 自身的单元测试仍然通过。
    """

    _, run_dir = run_synthetic(tmp_path, platform)
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    repository_id = summary["repository_identity"]["repository_id"]
    base = f"/api/v1/control/repositories/{repository_id}/runs/{run_dir.name}"
    client, _ = client_for(tmp_path)
    with client:
        # 未生成扩展的运行：明确 404，不是空结构。
        assert client.get(base + "/contributor-structure").status_code == 401
        missing = client.get(base + "/contributor-structure", headers=READ)
        assert missing.status_code == 404, missing.text
        assert client.get(base + "/summary", headers=READ).status_code == 200

        processed = next((tmp_path / "data/processed" / repository_id).glob("*/commits.jsonl")).parent
        analytics_cli.calculate_contributor_structure(processed, run_dir)
        response = client.get(base + "/contributor-structure", headers=READ)
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["schema_version"] == 1, payload.keys()
        assert payload["curated_schema_version"] == 2
        assert payload["repo"] == summary["repo"]
        assert payload["source_run_id"] == run_dir.name
        assert payload["repository_identity"] == summary["repository_identity"]
        assert [period["period"] for period in payload["periods"]] == [
            row["period"] for row in map(json.loads, (run_dir / "metrics.jsonl").read_text(encoding="utf-8").splitlines())
        ]
        assert client.get(
            f"/api/v1/projects/{summary['repo']}/runs/{run_dir.name}/contributor-structure"
        ).status_code == 404


def test_v2_contributor_structure_keeps_same_name_instances_isolated(tmp_path):
    registry = PlatformRegistry(tmp_path)
    registry.save("lab-one", "Lab One", "https://one.example/git")
    registry.save("lab-two", "Lab Two", "https://two.example/git")
    runs = [
        run_synthetic(tmp_path, "gitlab", repo="group/shared", remote_id=41,
                      instance_id="lab-one", instance_url="https://one.example/git"),
        run_synthetic(tmp_path, "gitlab", repo="group/shared", remote_id=41,
                      instance_id="lab-two", instance_url="https://two.example/git"),
    ]
    expected = []
    for _, run_dir in runs:
        summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
        repository_id = summary["repository_identity"]["repository_id"]
        processed = next((tmp_path / "data/processed" / repository_id).glob("*/commits.jsonl")).parent
        analytics_cli.calculate_contributor_structure(processed, run_dir)
        expected.append((summary, run_dir))

    client, _ = client_for(tmp_path)
    with client:
        responses = []
        for summary, run_dir in expected:
            identity = summary["repository_identity"]
            response = client.get(
                f"/api/v1/control/repositories/{identity['repository_id']}/runs/{run_dir.name}/contributor-structure",
                headers=READ,
            )
            assert response.status_code == 200, response.text
            payload = response.json()
            assert payload["schema_version"] == 1
            assert payload["curated_schema_version"] == 2
            assert payload["repository_identity"] == identity
            responses.append(payload)
        assert responses[0]["repo"] == responses[1]["repo"] == "group/shared"
        assert responses[0]["repository_identity"]["repository_id"] != responses[1]["repository_identity"]["repository_id"]
        first_identity = expected[0][0]["repository_identity"]
        assert client.get(
            f"/api/v1/control/repositories/{first_identity['repository_id']}/runs/{expected[1][1].name}/contributor-structure",
            headers=READ,
        ).status_code == 404


@pytest.mark.parametrize("empty,unavailable,max_pages", [(True, False, 10), (False, True, 10), (False, False, 1)])
def test_empty_unavailable_and_truncated_runs_are_distinct(tmp_path, empty, unavailable, max_pages):
    result, run_dir = run_synthetic(tmp_path, empty=empty, unavailable=unavailable, max_pages=max_pages)
    row = json.loads((run_dir / "metrics.jsonl").read_text(encoding="utf-8").splitlines()[0])
    health = json.loads((run_dir / "health.json").read_text(encoding="utf-8"))
    if empty:
        assert row["commit_count"] == row["issue_opened_count"] == row["active_contributor_count"] == 0
        assert row["issue_closed_median_days"] is None
        assert result.status == "success"
    else:
        assert row["issue_opened_count"] is None
        assert health["periods"][0]["components"]["activity"] is None
        assert health["periods"][0]["components"]["collaboration"] is None
        assert result.status == "partial_failure"
    client, _ = client_for(tmp_path)
    with client:
        response = client.get("/api/v1/control/runs", headers=READ)
        assert response.status_code == 200, response.text


def test_import_is_offline_and_homonyms_do_not_conflict(tmp_path):
    source, target = tmp_path / "source", tmp_path / "target"
    first, first_dir = run_synthetic(source, "gitee")
    second, second_dir = run_synthetic(source, "gitlab")
    # Reuse the same run ID to exercise the compound identity, not timestamp luck.
    common = first_dir.name
    new_dir = second_dir.with_name(common)
    second_dir.rename(new_dir)
    for path in new_dir.iterdir():
        text = path.read_text(encoding="utf-8").replace(second_dir.name, common)
        path.write_text(text, encoding="utf-8")
    # Rebind the evidence to the deliberately renamed synthetic run.
    import hashlib
    summary_path = new_dir / "summary.json"
    summary = json.loads(summary_path.read_bytes())
    activity = summary["commit_activity"]
    del activity["content_sha256"]
    canonical_activity = json.dumps(activity, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    activity["content_sha256"] = hashlib.sha256(canonical_activity).hexdigest()
    summary_path.write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
    sidecar_path = new_dir / "activity-days.json"
    sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
    for field, filename in (("summary_sha256", "summary.json"), ("metrics_sha256", "metrics.jsonl")):
        sidecar[field] = hashlib.sha256((new_dir / filename).read_bytes()).hexdigest()
    canonical = json.dumps({k: v for k, v in sidecar.items() if k != "content_sha256"}, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    sidecar["content_sha256"] = hashlib.sha256(canonical).hexdigest()
    sidecar_path.write_text(json.dumps(sidecar, ensure_ascii=False), encoding="utf-8")
    service = CuratedImportService(target)
    preview = service.preview(source / "data/curated")
    assert preview["can_import"], preview
    assert len(preview["items"]) == 2
    assert not (target / "data/curated").exists()
    response = service.commit(preview["preview_id"])
    assert response["summary"]["imported_run_count"] == 2
    assert not (target / "data/runtime/platform-instances.json").exists()
    client, _ = client_for(target)
    with client:
        assert len(client.get("/api/v1/control/runs", headers=READ).json()["items"]) == 2
        assert client.get("/api/v1/runs").json()["items"] == []


@pytest.mark.parametrize("kind", ["metric_identity", "health_identity", "version", "extra_field", "directory", "invalid_nonnull"])
def test_strict_import_rejects_mixed_identity_version_fields_and_incomplete_counts(tmp_path, kind):
    source, target = tmp_path / "source", tmp_path / "target"
    _, run_dir = run_synthetic(source, unavailable=kind == "invalid_nonnull")
    if kind in {"metric_identity", "invalid_nonnull"}:
        path = run_dir / "metrics.jsonl"
        row = json.loads(path.read_text(encoding="utf-8"))
        row["repository_id"] = "gitee-" + "0" * 64 if kind == "metric_identity" else row["repository_id"]
        if kind == "invalid_nonnull":
            row["issue_opened_count"] = 0
        path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    elif kind == "directory":
        run_dir.parent.rename(run_dir.parent.with_name("gitee-" + "0" * 64))
    else:
        path = run_dir / ("health.json" if kind == "health_identity" else "summary.json")
        document = json.loads(path.read_text(encoding="utf-8"))
        if kind == "health_identity":
            document["repository_identity"]["visibility"] = "private"
        elif kind == "version":
            document["schema_version"] = 1
        else:
            document["token"] = "forbidden-field"
        path.write_text(json.dumps(document), encoding="utf-8")
    preview = CuratedImportService(target).preview(source / "data/curated")
    assert preview["can_import"] is False, preview
    assert not (target / "data/curated").exists()


def test_new_routes_keep_session_host_origin_checks_and_optional_backend_limit(tmp_path, monkeypatch):
    _, run_dir = run_synthetic(tmp_path)
    client, _ = client_for(tmp_path)
    with client:
        base = f"/api/v1/control/repositories/{run_dir.parent.name}/runs/{run_dir.name}/summary"
        assert client.get(base, headers={**READ, "Host": "evil.example"}).status_code == 403
        assert client.get(base, headers={**READ, "Origin": "https://evil.example"}).status_code == 403
        assert client.get(f"/api/v1/repositories/acme/demo/runs/{run_dir.name}/summary").status_code == 404
        monkeypatch.setenv("API_DATA_BACKEND", "mysql")
        response = client.get(base, headers=READ)
        assert response.status_code == 501 and "files backend" in response.text
        request = {"platform": "gitee", "repositories": ["acme/demo"], "since": "2025-01-01", "until": "2025-01-31", "per_page": 100, "max_pages": 10}
        assert client.post("/api/v1/control/preflight", json=request, headers=WRITE).status_code == 409


@pytest.mark.parametrize("status", ["queued", "running"])
def test_pending_instance_tasks_prevent_reconfiguration_and_delete(tmp_path, status):
    client, runtime = client_for(tmp_path)
    with client:
        runtime.platforms.save("lab", "Lab", "https://lab.example/git")
        plan = preflight_analysis(["group/sub/demo"], "2025-01-01", "2025-01-31", platform="gitlab", instance_id="lab", instance_url="https://lab.example/git")
        record = runtime.runner.store.create(plan)
        if status == "running":
            runtime.runner.store.claim_next()
        path = "/api/v1/control/instances/lab"
        assert client.put(path, json={"name": "New name", "base_url": "https://lab.example/git"}, headers=WRITE).status_code == 200
        assert client.put(path, json={"name": "Lab", "base_url": "https://other.example"}, headers=WRITE).status_code == 409
        assert client.delete(path, headers=WRITE).status_code == 409
        assert runtime.runner.store.get(record.job_id).plan.instance_url == "https://lab.example/git"


def test_github_session_readiness_matches_actual_execution(tmp_path, monkeypatch):
    client, runtime = client_for(tmp_path)
    captured = []
    def capture(*args, **kwargs):
        captured.append(kwargs.get("token"))
        raise RuntimeError("synthetic stopped with github-session-secret")
    monkeypatch.setattr("project_health.application.jobs.run_analysis", capture)
    with client:
        response = client.put("/api/v1/control/credentials", json={"platform": "github", "instance_id": "github-com", "token": "github-session-secret"}, headers=WRITE)
        assert response.json()["credential_ready"] is True
        assert client.get("/api/v1/control/capabilities", headers=READ).json()["credential_configured"] is True
        plan = preflight_analysis(["acme/demo"], "2025-01-01", "2025-01-31")
        runtime.runner.store.create(plan)
        runtime.runner.run_next()
        assert captured == ["github-session-secret"]
        assert "github-session-secret" not in "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "data/runtime/jobs").glob("*.json"))


def test_cli_v2_batch_preserves_instance_and_rejects_tokens(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    PlatformRegistry(tmp_path).save("lab", "Lab", "https://lab.example/git")
    config = {"schema_version": 2, "platform": "gitlab", "instance_id": "lab", "instance_url": "https://lab.example/git", "repositories": ["group/sub/demo"], "since": "2025-01-01", "until": "2025-01-31", "per_page": 100, "max_pages": 10}
    path = tmp_path / "batch.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    assert cli.main(["batch", "--config", str(path), "--enqueue", "--json"]) == 0
    request = json.loads(capsys.readouterr().out)["request"]
    assert request["instance_url"] == config["instance_url"]
    path.write_text(json.dumps({**config, "token": "not-allowed"}), encoding="utf-8")
    assert cli.main(["batch", "--config", str(path), "--dry-run", "--json"]) == 2
    assert "not-allowed" not in capsys.readouterr().err


def test_v2_job_runs_with_session_pat_and_reload_preserves_identity(tmp_path):
    configure_synthetic("gitee")
    client, runtime = client_for(tmp_path)
    with client:
        client.put("/api/v1/control/credentials", json={"platform": "gitee", "instance_id": "gitee-com", "token": "job-session-secret"}, headers=WRITE)
        response = client.post("/api/v1/control/jobs", json={"platform": "gitee", "repositories": ["acme/demo"], "since": "2025-01-01", "until": "2025-01-31", "per_page": 100, "max_pages": 10}, headers=WRITE)
        assert response.status_code == 201, response.text
        job_id = response.json()["job_id"]
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            record = runtime.runner.store.get(job_id)
            if record.status not in {"queued", "running"}:
                break
            time.sleep(0.02)
        assert record.status == "success", record.to_dict()
        assert record.result["items"][0]["repository_identity"]["platform"] == "gitee"
        assert "job-session-secret" not in json.dumps(record.to_dict())
        assert len(client.get("/api/v1/control/runs", headers=READ).json()["items"]) == 1


def test_retry_rejects_changed_instance_before_creating_job(tmp_path):
    client, runtime = client_for(tmp_path)
    with client:
        runtime.platforms.save("lab", "Lab", "https://lab.example")
        plan = preflight_analysis(["group/sub/demo"], "2025-01-01", "2025-01-31", platform="gitlab", instance_id="lab", instance_url="https://lab.example")
        original = runtime.runner.store.create(plan)
        runtime.runner.store.claim_next()
        runtime.runner.store.fail(original.job_id, error_type="Synthetic", message="failed")
        runtime.platforms.save("lab", "Changed", "https://new.example")
        runtime.platforms.set_token("gitlab", "lab", "new-instance-secret")
        response = client.post(f"/api/v1/control/jobs/{original.job_id}/retry", headers=WRITE)
        assert response.status_code == 409 and "address has changed" in response.text
        assert len(runtime.runner.store.list()) == 1


def test_optional_backends_refuse_v2_before_external_io(tmp_path, monkeypatch):
    from project_health.bigdata.spark_parity import _load_reference_run, SparkParityError
    from project_health.storage import mysql_store
    _, run_dir = run_synthetic(tmp_path)
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    with pytest.raises(SparkParityError, match="does not support schema v2"):
        _load_reference_run(run_dir)
    monkeypatch.setattr(mysql_store, "_connection", lambda *_: pytest.fail("v2 must be rejected before connecting"))
    with pytest.raises(mysql_store.MySQLStoreError, match="does not support schema v2"):
        mysql_store.save_run(repo=summary["repo"], run_id=run_dir.name, summary=summary, metrics=[], health={}, fingerprint="synthetic")
