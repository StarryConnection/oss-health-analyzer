from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import subprocess

from fastapi.testclient import TestClient

from project_health.analytics import cli as analytics_cli
from project_health.api.control import ControlRuntime, SESSION_HEADER
from project_health.api.main import create_app
from project_health.api.context import ProjectRootMiddleware
from project_health.application import AnalysisPaths, JobStore, SerialJobRunner
from project_health.application.curated_import import CuratedImportService
from test_curated_import import _make_curated_source, _source_metadata


SESSION = "synthetic-contributor-session-0123456789abcdef"
BASE = "http://127.0.0.1:19271"
READ = {SESSION_HEADER: SESSION}


def _legacy_v1_source(root: Path) -> tuple[Path, Path]:
    source_root = _make_curated_source(root)
    run_id = "run-001"
    curated_run = source_root / "example__project" / run_id
    processed = root / "processed" / "example__project" / run_id
    summary_path = curated_run / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["source"] = _source_metadata()
    summary_path.write_text(json.dumps(summary), encoding="utf-8")

    commits_path = processed / "commits.jsonl"
    commits = [json.loads(line) for line in commits_path.read_text(encoding="utf-8").splitlines()]
    for index, commit in enumerate(commits, start=1001):
        commit["raw"]["author"] = {"id": index, "type": "User"}
    commits_path.write_text("".join(json.dumps(commit) + "\n" for commit in commits), encoding="utf-8")
    analytics_cli.calculate_contributor_structure(processed, curated_run)
    return source_root, curated_run


def _client_for(root: Path) -> TestClient:
    paths = AnalysisPaths(
        raw_root=root / "data/raw",
        processed_root=root / "data/processed",
        curated_root=root / "data/curated",
        reports_root=root / "data/reports/batch_pipeline",
    )
    store = JobStore(root / "data/runtime/jobs", workspace_root=root)
    runtime = ControlRuntime(
        runner=SerialJobRunner(store, paths=paths),
        session_token=SESSION,
        allowed_hosts=frozenset({"127.0.0.1:19271"}),
        allowed_origins=frozenset({BASE}),
        workspace_root=root,
    )
    app = create_app(runtime)
    app.add_middleware(ProjectRootMiddleware, project_root=root)
    return TestClient(app, base_url=BASE)


def _read_export_projection(snapshot: dict[str, object]) -> dict[str, str]:
    module = (Path(__file__).resolve().parents[1] / "frontend/src/export.js").as_uri()
    script = f'''import {{ generateDashboardExport }} from {json.dumps(module)};
let input = "";
for await (const chunk of process.stdin) input += chunk;
const snapshot = JSON.parse(input);
const csv = generateDashboardExport("csv", snapshot).content;
const html = generateDashboardExport("html", snapshot).content;
process.stdout.write(JSON.stringify({{ csv, html }}));
'''
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        input=json.dumps(snapshot),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_v1_extension_survives_import_protected_read_and_csv_html_projection(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("API_DATA_BACKEND", raising=False)
    source_root, source_run = _legacy_v1_source(tmp_path / "source")
    source_extension = json.loads((source_run / "contributor-structure.json").read_text(encoding="utf-8"))
    assert source_extension["schema_version"] == 1
    assert source_extension["curated_schema_version"] == 1
    assert "repository_identity" not in source_extension

    workspace = tmp_path / "workspace"
    importer = CuratedImportService(workspace)
    preview = importer.preview(source_root)
    assert preview["can_import"] is True, preview
    assert importer.commit(preview["preview_id"])["summary"]["imported_run_count"] == 1

    client = _client_for(workspace)
    with client:
        protected_path = "/api/v1/control/projects/example/project/runs/run-001/contributor-structure"
        assert client.get(protected_path).status_code == 401
        assert client.get(protected_path, headers={**READ, "Host": "evil.example"}).status_code == 403
        assert client.get(protected_path, headers={**READ, "Origin": "https://evil.example"}).status_code == 403

        extension_response = client.get(protected_path, headers=READ)
        assert extension_response.status_code == 200, extension_response.text
        extension = extension_response.json()
        assert extension == source_extension
        # The old anonymous project API remains unchanged; the new extension has no public route.
        assert client.get("/api/v1/projects/example/project/runs/run-001/contributor-structure").status_code == 404

        summary = client.get("/api/v1/projects/example/project/runs/run-001/summary").json()
        metrics = client.get("/api/v1/projects/example/project/runs/run-001/metrics").json()
        health = client.get("/api/v1/projects/example/project/runs/run-001/health").json()
        coverage = client.get("/api/v1/projects/example/project/runs/run-001/coverage").json()
        snapshot = {
            "schemaVersion": 1,
            "repo": "example/project",
            "runId": "run-001",
            "startPeriod": metrics["items"][0]["period"],
            "endPeriod": metrics["items"][-1]["period"],
            "summary": summary,
            "metrics": metrics,
            "health": health,
            "calibratedHealth": None,
            "coverage": coverage,
            "healthExplanation": None,
            "calibratedExplanation": None,
            "contributorStructure": extension,
        }
        projection = _read_export_projection(snapshot)

    csv_rows = list(csv.reader(io.StringIO(projection["csv"].lstrip("\ufeff"))))
    headers, rows = csv_rows[0], csv_rows[1:]
    assert len(rows) == 2
    assert rows[0][headers.index("contributor_structure_observed_commit_count")] == "1"
    assert rows[0][headers.index("contributor_structure_top1_share")] == "1"
    assert "贡献结构（可选扩展）" in projection["html"]
    assert "100.0%" in projection["html"]


def test_v1_extension_reader_rejects_cross_scope_and_malformed_known_extension(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("API_DATA_BACKEND", raising=False)
    source_root, _ = _legacy_v1_source(tmp_path / "source")
    workspace = tmp_path / "workspace"
    importer = CuratedImportService(workspace)
    preview = importer.preview(source_root)
    assert preview["can_import"] is True, preview
    importer.commit(preview["preview_id"])

    client = _client_for(workspace)
    path = workspace / "data/curated/example__project/run-001/contributor-structure.json"
    original = json.loads(path.read_text(encoding="utf-8"))
    api_path = "/api/v1/control/projects/example/project/runs/run-001/contributor-structure"
    with client:
        assert client.get("/api/v1/control/projects/other/project/runs/run-001/contributor-structure", headers=READ).status_code == 404
        assert client.get("/api/v1/control/projects/example/project/runs/other-run/contributor-structure", headers=READ).status_code == 404

        malformed = []
        for key, value in (("repo", "other/project"), ("source_run_id", "other-run"),
                           ("schema_version", 2), ("curated_schema_version", 2), ("extra", True)):
            changed = dict(original)
            changed[key] = value
            malformed.append(changed)
        mixed_v2_identity = dict(original)
        mixed_v2_identity["repository_identity"] = {
            "platform": "gitee", "instance_url": "https://gitee.com", "remote_id": "42",
            "path": "example/project", "visibility": "public",
            "repository_id": "gitee-" + "a" * 64,
        }
        malformed.append(mixed_v2_identity)
        missing_field = dict(original)
        del missing_field["source"]
        malformed.append(missing_field)

        for value in malformed:
            path.write_text(json.dumps(value), encoding="utf-8")
            response = client.get(api_path, headers=READ)
            assert response.status_code == 500, response.text

        duplicated_repo = json.dumps(original, separators=(",", ":"))[:-1] + ',"repo":"example/project"}'
        path.write_text(duplicated_repo, encoding="utf-8")
        duplicate_response = client.get(api_path, headers=READ)
        assert duplicate_response.status_code == 500, duplicate_response.text

        path.write_text(json.dumps(original), encoding="utf-8")
        assert client.get(api_path, headers=READ).status_code == 200

        summary_path = path.with_name("summary.json")
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        del summary["source"]
        summary_path.write_text(json.dumps(summary), encoding="utf-8")
        path.unlink()
        missing = client.get(api_path, headers=READ)
        assert missing.status_code == 404, missing.text
