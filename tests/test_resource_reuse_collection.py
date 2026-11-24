from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from project_health.ingestion import collector as github_collector
from project_health.ingestion import platform_collector
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.ingestion.github_client import GitHubApiError, GitHubClient
from project_health.ingestion.platform_collector import (
    PlatformApiError,
    PlatformCollectionCancelled,
    collect_platform_repository,
)


class FakePlatformClient:
    instances: list["FakePlatformClient"] = []
    metadata_failure: str | None = None
    default_branch: str | None = "main"
    empty_repo = False
    records: dict[str, list[dict[str, Any]]] = {}
    failed_resources: set[str] = set()

    def __init__(self, *, platform: str, instance_url: str, token: str, cancel_requested=None):
        self.platform = platform
        self.api_url = instance_url.rstrip("/") + "/api/v4"
        self.token = token
        self.calls: list[tuple[str, dict[str, Any], int]] = []
        self.instances.append(self)

    def get_json(self, path: str, *, params=None):
        self.calls.append((path, dict(params or {}), 0))
        if self.metadata_failure:
            raise PlatformApiError(self.metadata_failure, status=403)
        return {
            "id": 314,
            "path_with_namespace": "group/reuse-demo",
            "visibility": "private",
            "default_branch": self.default_branch,
            "empty_repo": self.empty_repo,
            "issues_enabled": True,
            "merge_requests_enabled": True,
        }

    def paginate(self, path, *, params, max_pages, on_request=None, on_page=None):
        page = int(params.get("page", 1))
        self.calls.append((path, dict(params), page))
        if on_request:
            on_request(page)
        if on_page:
            on_page(page)
        resource = path.rsplit("/", 1)[-1]
        if resource in self.failed_resources:
            raise PlatformApiError("GitLab returned HTTP 503", status=503)
        yield from self.records.get(resource, [])


@pytest.fixture(autouse=True)
def reset_fake_platform_client(monkeypatch: pytest.MonkeyPatch):
    FakePlatformClient.instances = []
    FakePlatformClient.metadata_failure = None
    FakePlatformClient.default_branch = "main"
    FakePlatformClient.empty_repo = False
    FakePlatformClient.records = {}
    FakePlatformClient.failed_resources = set()
    monkeypatch.setattr(platform_collector, "PlatformRestClient", FakePlatformClient)


def _config(output_dir: Path, *, per_page: int = 10, max_pages: int = 4):
    return SimpleNamespace(
        since="2026-01-01",
        until="2026-01-31",
        output_dir=output_dir,
        per_page=per_page,
        max_pages=max_pages,
    )


def _collect_gitlab(output_dir: Path, *, reuse_source_run: Path | None = None, **kwargs: Any) -> Path:
    return collect_platform_repository(
        _config(output_dir, per_page=kwargs.pop("per_page", 10), max_pages=kwargs.pop("max_pages", 4)),
        platform="gitlab",
        instance_url="https://git.example.org",
        repo="group/reuse-demo",
        token=kwargs.pop("token", "synthetic-gitlab-session-token"),
        reuse_source_run=reuse_source_run,
        **kwargs,
    )


def _manifest(run_dir: Path) -> dict[str, Any]:
    return json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))


def _resource_bytes(run_dir: Path) -> dict[str, bytes]:
    return {
        filename: (run_dir / filename).read_bytes()
        for filename in (
            "commits.jsonl",
            "issues.jsonl",
            "pull_requests.jsonl",
            "contributors.jsonl",
            "releases.jsonl",
        )
    }


def _partialize_resources(run_dir: Path, resources: tuple[str, ...]) -> None:
    path = run_dir / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["status"] = "partial_failure"
    for resource in resources:
        stats = manifest["resources"][resource]
        stats.update(
            status="incomplete",
            end_reached=False,
            reason="synthetic incomplete source resource",
        )
        for state in stats.get("state_requests", {}).values():
            state.update(
                status="incomplete",
                end_reached=False,
                reason="synthetic incomplete source state",
            )
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _seed_records() -> None:
    FakePlatformClient.records = {
        "commits": [
            {"id": "commit-1", "authored_date": "2026-01-08T10:00:00Z", "committed_date": "2026-01-08T10:00:00Z", "message": "commit"}
        ],
        "issues": [{"id": 1, "created_at": "2026-01-09T10:00:00Z", "title": "issue"}],
        "merge_requests": [
            {"id": 2, "created_at": "2026-01-10T10:00:00Z", "title": "merge request"}
        ],
        "contributors": [{"id": 3, "name": "contributor", "commits": 2}],
        "releases": [{"id": 4, "released_at": "2026-01-11T10:00:00Z", "tag_name": "v1"}],
    }


def test_full_run_partial_source_reuses_complete_resources_and_restarts_incomplete_ones(tmp_path: Path):
    _seed_records()
    source = _collect_gitlab(tmp_path / "raw-source")
    source_before = _resource_bytes(source)
    _partialize_resources(source, ("issues", "pull_requests"))
    source_id = source.name

    FakePlatformClient.instances = []
    target = _collect_gitlab(tmp_path / "raw-target", reuse_source_run=source)
    target_manifest = _manifest(target)
    target_client = FakePlatformClient.instances[-1]
    requested_resources = [
        path.rsplit("/", 1)[-1]
        for path, _params, _page in target_client.calls
        if path.startswith("projects/314/")
    ]

    assert requested_resources == ["issues", "merge_requests"]
    assert all(
        page == 1
        for path, _params, page in target_client.calls
        if path.startswith("projects/314/")
    )
    assert set(target_manifest["resource_reuse"]["resources"]) == {
        "commits",
        "issues",
        "pull_requests",
        "contributors",
        "releases",
    }
    for resource in ("commits", "contributors", "releases"):
        entry = target_manifest["resource_provenance"]["resources"][resource]
        assert entry["source_repository_identity"] == _manifest(source)["repository_identity"]
        assert entry["source"] == "reused"
        assert entry["source_run_id"] == source_id
        assert entry["source_snapshot_at"] == target_manifest["resources"][resource]["snapshot_at"]
        filename = f"{resource}.jsonl"
        assert (target / filename).read_bytes() == source_before[filename]
    for resource in ("issues", "pull_requests"):
        assert target_manifest["resource_provenance"]["resources"][resource]["source"] == "collected"
        assert target_manifest["resources"][resource]["status"] == "complete"
    assert _resource_bytes(source) == source_before
    assert target != source
    assert target_manifest["repository_identity"] == _manifest(source)["repository_identity"]


def test_missing_default_branch_incomplete_commit_is_never_proven_or_reused(tmp_path: Path):
    _seed_records()
    FakePlatformClient.default_branch = None
    source = _collect_gitlab(tmp_path / "raw-source")
    source_manifest = _manifest(source)

    assert source_manifest["resources"]["commits"]["status"] == "incomplete"
    assert "commits" not in source_manifest["resource_reuse"]["resources"]

    FakePlatformClient.default_branch = "main"
    FakePlatformClient.instances = []
    target = _collect_gitlab(tmp_path / "raw-target", reuse_source_run=source)
    target_manifest = _manifest(target)
    commit_calls = [
        page
        for path, _params, page in FakePlatformClient.instances[-1].calls
        if path.endswith("/commits")
    ]
    assert commit_calls == [1]
    assert target_manifest["resources"]["commits"]["status"] == "complete"
    assert target_manifest["resource_provenance"]["resources"]["commits"] == {
        "source": "collected",
        "reason_code": "resource_not_complete",
    }


def test_request_parameter_mismatch_recollects_every_resource_from_page_one(tmp_path: Path):
    _seed_records()
    source = _collect_gitlab(tmp_path / "raw-source")
    FakePlatformClient.instances = []

    target = _collect_gitlab(tmp_path / "raw-target", reuse_source_run=source, per_page=5)
    target_client = FakePlatformClient.instances[-1]
    target_manifest = _manifest(target)
    requests = [
        (path.rsplit("/", 1)[-1], page)
        for path, _params, page in target_client.calls
        if path.startswith("projects/314/")
    ]

    assert len(requests) == 5
    assert all(page == 1 for _resource, page in requests)
    assert all(
        entry["source"] == "collected"
        and entry["reason_code"] == "request_parameters_mismatch"
        for entry in target_manifest["resource_provenance"]["resources"].values()
    )


def test_unrepresentable_reuse_parameters_do_not_block_normal_collection(tmp_path: Path):
    _seed_records()

    run = _collect_gitlab(tmp_path / "raw", max_pages=1_000_001)
    manifest = _manifest(run)

    assert manifest["status"] == "success"
    assert "resource_reuse" not in manifest
    assert all(
        entry == {"source": "collected", "reason_code": "request_parameters_invalid"}
        for entry in manifest["resource_provenance"]["resources"].values()
    )


def test_missing_resource_proof_recollects_only_that_resource(tmp_path: Path):
    _seed_records()
    source = _collect_gitlab(tmp_path / "raw-source")
    manifest_path = source / "manifest.json"
    source_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    del source_manifest["resource_reuse"]["resources"]["issues"]
    manifest_path.write_text(
        json.dumps(source_manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    FakePlatformClient.instances = []

    target = _collect_gitlab(tmp_path / "raw-target", reuse_source_run=source)
    target_manifest = _manifest(target)
    target_client = FakePlatformClient.instances[-1]
    requests = [
        (path.rsplit("/", 1)[-1], page)
        for path, _params, page in target_client.calls
        if path.startswith("projects/314/")
    ]

    assert requests == [("issues", 1)]
    assert target_manifest["resource_provenance"]["resources"]["issues"] == {
        "source": "collected",
        "reason_code": "source_file_evidence_invalid",
    }


@pytest.mark.parametrize("source_status", ["failed", "unavailable"])
def test_noncomplete_source_resource_restarts_at_first_page(
    tmp_path: Path, source_status: str
):
    _seed_records()
    source = _collect_gitlab(tmp_path / "raw-source")
    manifest_path = source / "manifest.json"
    source_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    stats = source_manifest["resources"]["issues"]
    stats.update(
        status=source_status,
        end_reached=False,
        reason="synthetic unavailable or failed source resource",
    )
    source_manifest["status"] = "partial_failure"
    manifest_path.write_text(
        json.dumps(source_manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    FakePlatformClient.instances = []

    target = _collect_gitlab(tmp_path / "raw-target", reuse_source_run=source)
    target_client = FakePlatformClient.instances[-1]
    target_manifest = _manifest(target)
    requests = [
        (path.rsplit("/", 1)[-1], page)
        for path, _params, page in target_client.calls
        if path.startswith("projects/314/")
    ]

    assert requests == [("issues", 1)]
    assert target_manifest["resource_provenance"]["resources"]["issues"] == {
        "source": "collected",
        "reason_code": "resource_not_complete",
    }


def test_hardlinked_source_file_is_rejected_and_recollected(tmp_path: Path):
    _seed_records()
    source = _collect_gitlab(tmp_path / "raw-source")
    issue_file = source / "issues.jsonl"
    original_bytes = issue_file.read_bytes()
    outside_alias = tmp_path / "outside-issue-link.jsonl"
    os.link(issue_file, outside_alias)
    FakePlatformClient.instances = []

    target = _collect_gitlab(tmp_path / "raw-target", reuse_source_run=source)
    target_manifest = _manifest(target)
    target_client = FakePlatformClient.instances[-1]

    issue_calls = [
        (path, page)
        for path, _params, page in target_client.calls
        if path.endswith("/issues")
    ]
    assert len(issue_calls) == 1
    assert issue_calls[0][1] == 1
    assert target_manifest["resource_provenance"]["resources"]["issues"]["reason_code"] == (
        "source_file_evidence_invalid"
    )
    assert issue_file.read_bytes() == original_bytes
    assert outside_alias.read_bytes() == original_bytes


def test_source_change_between_inspection_and_copy_recollects_from_first_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _seed_records()
    source = _collect_gitlab(tmp_path / "raw-source")
    issue_file = source / "issues.jsonl"
    original = issue_file.read_bytes()
    target_records = FakePlatformClient.records["issues"]
    original_copy = platform_collector._copy_verified_resource

    def replace_after_inspection(source_run_dir, filename, *args, **kwargs):
        if filename == "issues.jsonl":
            replacement = issue_file.with_suffix(".jsonl.replacement")
            replacement.write_bytes(original.replace(b'"title":"issue"', b'"title":"tamper"'))
            os.replace(replacement, issue_file)
        return original_copy(source_run_dir, filename, *args, **kwargs)

    monkeypatch.setattr(platform_collector, "_copy_verified_resource", replace_after_inspection)
    FakePlatformClient.instances = []
    target = _collect_gitlab(tmp_path / "raw-target", reuse_source_run=source)

    target_manifest = _manifest(target)
    target_client = FakePlatformClient.instances[-1]
    issue_calls = [
        page
        for path, _params, page in target_client.calls
        if path.endswith("/issues")
    ]
    assert issue_calls == [1]
    assert target_manifest["resource_provenance"]["resources"]["issues"] == {
        "source": "collected",
        "reason_code": "source_file_digest_mismatch",
    }
    assert json.loads((target / "issues.jsonl").read_text(encoding="utf-8").splitlines()[0]) == (
        target_records[0]
    )
    assert b"tamper" not in (target / "issues.jsonl").read_bytes()


def test_selected_run_file_path_is_not_treated_as_a_run_directory(tmp_path: Path):
    _seed_records()
    source = _collect_gitlab(tmp_path / "raw-source")
    FakePlatformClient.instances = []

    target = _collect_gitlab(
        tmp_path / "raw-target",
        reuse_source_run=source / "manifest.json",
    )
    target_manifest = _manifest(target)
    target_client = FakePlatformClient.instances[-1]
    page_calls = [
        page
        for path, _params, page in target_client.calls
        if path.startswith("projects/314/")
    ]

    assert len(page_calls) == 5
    assert set(page_calls) == {1}
    assert all(
        entry["reason_code"] == "source_path_unsafe"
        for entry in target_manifest["resource_provenance"]["resources"].values()
    )


def test_metadata_permission_failure_does_not_reuse_or_leak_token(tmp_path: Path):
    _seed_records()
    source = _collect_gitlab(tmp_path / "raw-source")
    source_before = _resource_bytes(source)
    FakePlatformClient.metadata_failure = "GitLab returned HTTP 403"
    target_root = tmp_path / "raw-denied"
    token = "synthetic-secret-token"

    with pytest.raises(PlatformApiError) as error:
        _collect_gitlab(target_root, reuse_source_run=source, token=token)

    assert error.value.status == 403
    assert token not in str(error.value)
    assert not target_root.exists()
    assert _resource_bytes(source) == source_before


def test_cancel_during_large_source_copy_removes_partial_and_preserves_source(tmp_path: Path):
    FakePlatformClient.records = {
        "commits": [],
        "issues": [],
        "merge_requests": [],
        "contributors": [],
        "releases": [
            {
                "tag_name": "v1",
                "released_at": "2026-01-11T10:00:00Z",
                "description": "x" * 70_000,
            }
        ],
    }
    source = _collect_gitlab(tmp_path / "raw-source")
    source_before = _resource_bytes(source)
    _partialize_resources(source, ("commits", "issues", "pull_requests", "contributors"))

    checks = 0

    def cancel_during_copy() -> bool:
        nonlocal checks
        checks += 1
        return checks >= 16

    target_root = tmp_path / "raw-cancelled"
    with pytest.raises(PlatformCollectionCancelled, match="cancelled"):
        _collect_gitlab(
            target_root,
            reuse_source_run=source,
            cancel_requested=cancel_during_copy,
        )

    target_runs = list(target_root.rglob("manifest.json"))
    assert len(target_runs) == 1
    target_run = target_runs[0].parent
    assert _manifest(target_run)["status"] == "failed"
    assert not (target_run / "releases.jsonl.partial").exists()
    assert not (target_run / "releases.jsonl").exists()
    assert _resource_bytes(source) == source_before


class FakeGitHubClient:
    base_url = "https://api.github.com"
    token = "synthetic-github-session-token"
    records: dict[str, list[dict[str, Any]]] = {}
    metadata_failure: str | None = None

    def __init__(self):
        self.calls: list[tuple[str, dict[str, Any] | None]] = []
        self.metadata_calls: list[str] = []

    def get_json(self, path: str) -> dict[str, Any]:
        self.metadata_calls.append(path)
        if self.metadata_failure:
            raise GitHubApiError(self.metadata_failure, status=403)
        return {"id": 1296269, "full_name": "octocat/Hello-World", "private": False}

    def paginate(self, path, *, params, max_pages, on_page=None, stop_after_page=None):
        self.calls.append((path, dict(params)))
        if on_page:
            on_page(1)
        resource = path.rsplit("/", 1)[-1]
        yield from self.records.get(resource, [])


def _github_request(output_dir: Path) -> CollectionRequest:
    return CollectionRequest.from_strings(
        repo="octocat/Hello-World",
        since="2026-01-01",
        until="2026-01-31",
        output_dir=output_dir,
        per_page=20,
        max_pages=4,
    )


def test_github_collector_writes_proof_and_reuses_explicit_complete_run(tmp_path: Path, monkeypatch):
    FakeGitHubClient.records = {
        "commits": [{"sha": "c1", "commit": {"committer": {"date": "2026-01-08T10:00:00Z"}}}],
        "issues": [{"id": 1, "created_at": "2026-01-09T10:00:00Z"}],
        "pulls": [{"id": 2, "created_at": "2026-01-10T10:00:00Z"}],
        "contributors": [{"id": 3, "login": "octocat"}],
        "releases": [{"id": 4, "published_at": "2026-01-11T10:00:00Z"}],
    }
    monkeypatch.setattr(github_collector, "GitHubClient", FakeGitHubClient)
    source_client = FakeGitHubClient()
    source = RepositoryCollector(source_client).collect(_github_request(tmp_path / "gh-source"))
    source_manifest = _manifest(source)
    source_files = _resource_bytes(source)

    target_client = FakeGitHubClient()
    target = RepositoryCollector(target_client).collect(
        _github_request(tmp_path / "gh-target"), reuse_source_run=source
    )
    target_manifest = _manifest(target)

    assert target_client.metadata_calls == ["/repos/octocat/Hello-World"]
    assert target_client.calls == []
    assert set(source_manifest["resource_reuse"]["resources"]) == {
        "commits",
        "issues",
        "pull_requests",
        "contributors",
        "releases",
    }
    assert all(
        entry["source"] == "reused"
        and entry["source_run_id"] == source.name
        for entry in target_manifest["resource_provenance"]["resources"].values()
    )
    assert _resource_bytes(target) == source_files
    assert _resource_bytes(source) == source_files
    assert all(
        target_manifest["resources"][resource]["snapshot_at"]
        == source_manifest["resources"][resource]["snapshot_at"]
        for resource in source_manifest["resources"]
    )
    assert target_manifest.get("schema_version") is None
    identity = target_manifest["resource_reuse"]["request"]["repository_identity"]
    assert identity["remote_id"] == "1296269"
    assert identity["instance_url"] == "https://github.com"


def test_github_custom_api_collects_normally_without_claiming_reuse_identity(tmp_path: Path, monkeypatch):
    class EnterpriseClient(FakeGitHubClient):
        base_url = "https://ghe.example.org/api/v3"

    monkeypatch.setattr(github_collector, "GitHubClient", EnterpriseClient)
    source_client = FakeGitHubClient()
    source = RepositoryCollector(source_client).collect(_github_request(tmp_path / "gh-source"))

    target = RepositoryCollector(EnterpriseClient()).collect(
        _github_request(tmp_path / "ghe-target"), reuse_source_run=source
    )
    manifest = _manifest(target)

    assert len(manifest["resources"]) == 5
    assert "resource_reuse" not in manifest
    assert all(
        entry == {"source": "collected", "reason_code": "repository_instance_unverified"}
        for entry in manifest["resource_provenance"]["resources"].values()
    )


def test_github_client_get_json_uses_authenticated_same_origin_transport(monkeypatch):
    client = GitHubClient(token="secret-header-token")
    captured = []

    class Response:
        status = 200
        headers: dict[str, str] = {}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"id":1296269,"full_name":"octocat/Hello-World","private":false}'

    def fake_open(request, timeout):
        captured.append((request, timeout))
        return Response()

    monkeypatch.setattr(client._opener, "open", fake_open)

    metadata = client.get_json("/repos/octocat/Hello-World")

    assert metadata["id"] == 1296269
    request = captured[0][0]
    assert request.full_url == "https://api.github.com/repos/octocat/Hello-World"
    assert request.get_method() == "GET"
    assert request.get_header("Authorization") == "Bearer secret-header-token"
    assert "secret-header-token" not in request.full_url


@pytest.mark.parametrize("metadata", [
    {"id": True, "full_name": "octocat/Hello-World", "private": False},
    {"id": "invalid", "full_name": "octocat/Hello-World", "private": False},
    {"id": 1296269, "full_name": None, "private": False},
])
def test_github_invalid_metadata_fails_safely_before_resource_collection(tmp_path: Path, metadata):
    class InvalidClient(FakeGitHubClient):
        def get_json(self, path):
            return metadata

    client = InvalidClient()
    collector = RepositoryCollector(client)
    with pytest.raises(GitHubApiError, match="repository metadata"):
        collector.collect(_github_request(tmp_path / "gh-invalid"))
    stored = _manifest(collector.last_run_dir)
    assert stored["status"] == "failed"
    assert stored["resources"] == {}
    assert client.calls == []
    assert stored["error"]["type"] == "GitHubApiError"


def test_duplicate_source_manifest_fields_force_fresh_collection(tmp_path: Path):
    source = _collect_gitlab(tmp_path / "source")
    manifest_path = source / "manifest.json"
    content = manifest_path.read_text(encoding="utf-8")
    manifest_path.write_text(content.replace("{", '{"resource_reuse":null,', 1), encoding="utf-8")
    original = manifest_path.read_bytes()
    result = _collect_gitlab(tmp_path / "target", reuse_source_run=source)
    stored = _manifest(result)
    assert stored["status"] == "success"
    provenance = stored["resource_provenance"]["resources"]
    assert all(item["source"] == "collected" for item in provenance.values())
    assert all(provenance[name]["reason_code"] == "source_manifest_invalid"
               for name, stats in stored["resources"].items()
               if name in provenance and stats["status"] == "complete")
    assert manifest_path.read_bytes() == original
    assert len(FakePlatformClient.instances[-1].calls) > 1


def test_github_metadata_permission_failure_is_sanitized(tmp_path: Path, monkeypatch):
    class DeniedClient(FakeGitHubClient):
        token = "secret-metadata-token"
        metadata_failure = "GitHub returned HTTP 403"

    monkeypatch.setattr(github_collector, "GitHubClient", DeniedClient)
    collector = RepositoryCollector(DeniedClient())
    with pytest.raises(GitHubApiError) as error:
        collector.collect(_github_request(tmp_path / "gh-denied"))

    assert error.value.status == 403
    assert "secret-metadata-token" not in str(error.value)
    assert collector.last_run_dir is not None
    stored = _manifest(collector.last_run_dir)
    assert stored["status"] == "failed"
    assert "secret-metadata-token" not in json.dumps(stored)
