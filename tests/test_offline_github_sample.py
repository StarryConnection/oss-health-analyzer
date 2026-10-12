from __future__ import annotations

import hashlib
import json
import secrets
import socket
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from project_health.application import AnalysisPaths, preflight_analysis, run_analysis

from scripts.serve_offline_github import (
    REPOSITORY,
    RESOURCES,
    UNAVAILABLE_REPOSITORY,
    create_server,
    main,
)


METRIC_FIELDS = {
    "commit_count",
    "issue_opened_count",
    "issue_closed_count",
    "pr_opened_count",
    "pr_closed_count",
    "pr_merged_count",
    "pr_merge_rate",
    "active_contributor_count",
    "release_count",
    "issue_closed_duration_sample_count",
    "issue_closed_median_days",
    "pr_merged_duration_sample_count",
    "pr_merged_median_days",
}


def _json_request(url: str, token: str | None = None) -> dict[str, object]:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with urlopen(Request(url, headers=headers), timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def test_fixture_requires_a_process_token_and_safe_port(monkeypatch) -> None:
    monkeypatch.delenv("OFFLINE_GITHUB_TOKEN", raising=False)
    with pytest.raises(ValueError, match="OFFLINE_GITHUB_TOKEN is not configured"):
        create_server(port=0)

    monkeypatch.setenv("OFFLINE_GITHUB_TOKEN", "synthetic-test-token")
    for port in (True, -1, 1, 65536):
        with pytest.raises(ValueError, match="port must be"):
            create_server(port=port)
    with pytest.raises(SystemExit) as error:
        main(["--port", "0"])
    assert error.value.code == 2


def test_fixture_repository_metadata_is_authenticated_and_synthetic() -> None:
    token = f"synthetic-{secrets.token_hex(16)}"
    server = create_server(token=token, port=0)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    try:
        api_url = f"http://127.0.0.1:{server.server_port}"
        metadata_url = f"{api_url}/repos/{REPOSITORY}"
        for supplied_token in (None, "synthetic-wrong-token"):
            with pytest.raises(HTTPError) as error:
                _json_request(metadata_url, token=supplied_token)
            assert error.value.code == 401
            assert token not in error.value.read().decode("utf-8")

        metadata = _json_request(metadata_url, token=token)
        assert metadata == {"id": 4001, "full_name": REPOSITORY, "private": False}
        assert _json_request(metadata_url, token=token) == metadata
        for repo in (UNAVAILABLE_REPOSITORY, "fixture/not-in-dataset"):
            with pytest.raises(HTTPError) as error:
                _json_request(f"{api_url}/repos/{repo}", token=token)
            assert error.value.code == 404
            body = error.value.read().decode("utf-8")
            assert token not in body
            assert "github.com" not in body

        counts = _json_request(f"{api_url}/__fixture/status")["request_counts"]
        assert counts == {
            repo: {resource: 0 for resource in RESOURCES}
            for repo in (REPOSITORY, UNAVAILABLE_REPOSITORY)
        }
    finally:
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=5)
        assert not server_thread.is_alive()


def test_synthetic_fixture_runs_the_real_analysis_pipeline_offline(
    tmp_path: Path, monkeypatch
) -> None:
    real_create_connection = socket.create_connection

    def loopback_only(address, *args, **kwargs):
        assert address[0] in {"127.0.0.1", "localhost", "::1"}, (
            "offline acceptance attempted a non-loopback connection"
        )
        return real_create_connection(address, *args, **kwargs)

    monkeypatch.setattr(socket, "create_connection", loopback_only)
    token = f"synthetic-{secrets.token_hex(16)}"
    monkeypatch.setenv("OFFLINE_GITHUB_TOKEN", token)
    monkeypatch.setenv("GITHUB_TOKEN", token)
    server = create_server(token=token, port=0)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    try:
        assert server.server_address[0] == "127.0.0.1"
        api_url = f"http://127.0.0.1:{server.server_port}"
        monkeypatch.setenv("GITHUB_API_URL", api_url)

        paths = AnalysisPaths(
            raw_root=tmp_path / "raw",
            processed_root=tmp_path / "processed",
            curated_root=tmp_path / "curated",
            reports_root=tmp_path / "reports",
        )
        paths.raw_root.mkdir(parents=True)
        original = paths.raw_root / "preexisting-original.jsonl"
        original.write_text('{"provenance":"keep"}\n', encoding="utf-8")
        original_hash = hashlib.sha256(original.read_bytes()).hexdigest()

        plan = preflight_analysis(REPOSITORY, "2026-03-01", "2026-08-31")
        assert not (paths.raw_root / "batches").exists()
        before = _json_request(f"{api_url}/__fixture/status")
        assert before["synthetic"] is True
        assert before["request_counts"] == {
            repo: {resource: 0 for resource in RESOURCES}
            for repo in (REPOSITORY, UNAVAILABLE_REPOSITORY)
        }

        try:
            _json_request(f"{api_url}/repos/fixture/studio-demo/commits")
        except HTTPError as error:
            assert error.code == 401
            assert token not in error.read().decode("utf-8")
        else:
            raise AssertionError("fixture accepted a missing Authorization header")

        try:
            _json_request(
                f"{api_url}/repos/fixture/unavailable/issues", token=token
            )
        except HTTPError as error:
            assert error.code == 404
            assert "github.com" not in error.read().decode("utf-8")
        else:
            raise AssertionError("unavailable fixture repository unexpectedly succeeded")

        first = run_analysis(plan, paths=paths)
        second = run_analysis(plan, paths=paths)

        assert first.status == second.status == "success"
        assert first.success_count == second.success_count == 1
        assert first.failure_count == second.failure_count == 0
        assert first.items[0].repo == second.items[0].repo == REPOSITORY
        assert first.items[0].source_run_id != second.items[0].source_run_id

        for result in (first, second):
            source_run_id = result.items[0].source_run_id
            assert source_run_id is not None
            batch_manifest = json.loads(
                (paths.raw_root / "batches" / result.batch_id / "manifest.json")
                .read_text(encoding="utf-8")
            )
            assert batch_manifest["api_url"] == api_url
            assert batch_manifest["items"][0]["run_id"] == source_run_id

            raw_run = paths.raw_root / "fixture__studio-demo" / source_run_id
            source_manifest = json.loads(
                (raw_run / "manifest.json").read_text(encoding="utf-8")
            )
            assert source_manifest["api_url"] == api_url
            assert source_manifest["status"] == "success"
            expected_counts = {
                "commits": 6,
                "issues": 6,
                "pull_requests": 6,
                "contributors": 3,
                "releases": 6,
            }
            assert {
                resource: source_manifest["resources"][resource]["written"]
                for resource in RESOURCES
            } == expected_counts
            for resource, count in expected_counts.items():
                rows = (raw_run / f"{resource}.jsonl").read_text(
                    encoding="utf-8"
                ).splitlines()
                assert len(rows) == count
                assert all("fixture-" in row for row in rows)

            curated_run = paths.curated_root / "fixture__studio-demo" / source_run_id
            summary = json.loads(
                (curated_run / "summary.json").read_text(encoding="utf-8")
            )
            assert summary["repo"] == REPOSITORY
            assert summary["source_run_id"] == source_run_id
            assert summary["period_count"] == 6
            assert summary["snapshot"]["contributor_count"] == 3

            metric_rows = [
                json.loads(line)
                for line in (curated_run / "metrics.jsonl")
                .read_text(encoding="utf-8")
                .splitlines()
            ]
            assert [row["period"] for row in metric_rows] == [
                "2026-03",
                "2026-04",
                "2026-05",
                "2026-06",
                "2026-07",
                "2026-08",
            ]
            assert all(METRIC_FIELDS <= row.keys() for row in metric_rows)
            assert all(row["repo"] == REPOSITORY for row in metric_rows)
            assert all(row["source_run_id"] == source_run_id for row in metric_rows)

            for filename, model_name in (
                ("health.json", "baseline-v1"),
                ("health-calibrated.json", "calibrated-v1"),
            ):
                health = json.loads(
                    (curated_run / filename).read_text(encoding="utf-8")
                )
                assert health["repo"] == REPOSITORY
                assert health["source_run_id"] == source_run_id
                assert health["model"]["name"] == model_name
                assert health["period_count"] == 6

        after = _json_request(f"{api_url}/__fixture/status")
        assert after["record_counts"] == {
            "commits": 6,
            "issues": 6,
            "pull_requests": 6,
            "contributors": 3,
            "releases": 6,
        }
        assert after["request_counts"] == {
            REPOSITORY: {resource: 2 for resource in RESOURCES},
            UNAVAILABLE_REPOSITORY: {
                resource: int(resource == "issues") for resource in RESOURCES
            },
        }
        assert hashlib.sha256(original.read_bytes()).hexdigest() == original_hash
        assert all(
            token.encode() not in path.read_bytes()
            for path in tmp_path.rglob("*")
            if path.is_file()
        )
    finally:
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=5)
