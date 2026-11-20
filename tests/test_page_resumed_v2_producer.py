import copy
import json
from datetime import date

import pytest
from project_health.analytics.resource_provenance import ResourceProvenanceError, validate_raw_resource_provenance_with_pages
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.ingestion.github_client import GitHubClient
from test_public_commit_resume_v4 import Client as CommitClient


class V2Client(CommitClient):
    def stream_pages(self, path, *, params, max_pages=100, resume_url=None, pagination_alias=None):
        if path.endswith('/commits'):
            yield from super().stream_pages(path, params=params, max_pages=max_pages,
                                            resume_url=resume_url, pagination_alias=pagination_alias)
        else:
            yield {'url': resume_url or self._build_url(path, params), 'records': [], 'next_url': None}


class Client(GitHubClient):
    def __init__(self, *, private=False):
        super().__init__(token=None)
        self.private = private
    def get_json(self, path):
        return {"id": 42, "full_name": "owner/repo", "private": self.private}
    def _request_json(self, url, *, opener=None):
        if '/commits?' not in url:
            return [], {}
        return [{"sha": "1" * 40, "commit": {"author": {"date": "2024-01-02T00:00:00Z"}}}], {}
    def paginate(self, *args, **kwargs):
        kwargs["on_page"](1)
        return iter([])


def produce(tmp_path, **kwargs):
    request = CollectionRequest("owner/repo", date(2024, 1, 1), date(2024, 1, 31), tmp_path, per_page=2)
    run = RepositoryCollector(Client()).collect(request, public_commit_pages=True, **kwargs)
    return run, json.loads((run / "manifest.json").read_text(encoding="utf-8"))


def test_produce_and_verify_v2(tmp_path):
    run, manifest = produce(tmp_path, page_resume_v2=True)
    assert manifest["status"] == "partial_failure"
    assert manifest["schema_version"] == 2
    assert manifest["resource_provenance"]["schema_version"] == 2
    assert manifest["repository_identity"]["remote_id"] == "42"
    assert all(manifest["resources"][r]["status"] == "incomplete" for r in ("commits", "issues", "pull_requests", "contributors", "releases"))
    assert all(manifest["resources"][r]["reason"] == "pagination_drift_unknown"
               and manifest["resource_provenance"]["resources"][r]["source"] == "page_resumed"
               for r in ("commits", "issues", "pull_requests", "contributors", "releases"))
    _, data = validate_raw_resource_provenance_with_pages(manifest, run, source_run_id=run.name)
    assert data == (run / "commits.jsonl").read_bytes()
    for field, value in (("repo", "owner/other"), ("api_url", "https://example.com"), ("since", "2024-01-02"), ("status", "success")):
        bad = copy.deepcopy(manifest); bad[field] = value
        with pytest.raises(ResourceProvenanceError):
            validate_raw_resource_provenance_with_pages(bad, run, source_run_id=run.name)
    for field, value in (("id", 43), ("private", True), ("full_name", "owner/other")):
        bad = copy.deepcopy(manifest); bad["repository_detail"][field] = value
        with pytest.raises(ResourceProvenanceError):
            validate_raw_resource_provenance_with_pages(bad, run, source_run_id=run.name)
    for field, value in (("visibility", "private"), ("remote_id", "43"), ("instance_url", "https://example.com")):
        bad = copy.deepcopy(manifest); bad["repository_identity"][field] = value
        with pytest.raises(ResourceProvenanceError):
            validate_raw_resource_provenance_with_pages(bad, run, source_run_id=run.name)
    for name in ("commits", "issues", "pull_requests", "contributors", "releases"):
        bad = copy.deepcopy(manifest)
        bad["resources"][name].update(status="complete", end_reached=True)
        with pytest.raises(ResourceProvenanceError):
            validate_raw_resource_provenance_with_pages(bad, run, source_run_id=run.name)
    bad = copy.deepcopy(manifest); bad["collection_parameters"]["per_page"] = 3
    with pytest.raises(ResourceProvenanceError):
        validate_raw_resource_provenance_with_pages(bad, run, source_run_id=run.name)
    index = json.loads((run / "commits.pages.index.json").read_text(encoding="utf-8"))
    page = run / index["state"]["pages"][0]["name"]
    original = page.read_bytes(); page.write_bytes(b"tampered")
    with pytest.raises(ResourceProvenanceError):
        validate_raw_resource_provenance_with_pages(manifest, run, source_run_id=run.name)
    page.write_bytes(original)
    (run / "commits.jsonl").write_bytes(b"tampered\n")
    with pytest.raises(ResourceProvenanceError):
        validate_raw_resource_provenance_with_pages(manifest, run, source_run_id=run.name)


def test_default_v1_and_no_unverified_public(tmp_path):
    run, manifest = produce(tmp_path)
    assert manifest["status"] == "page_resume_pending_provenance"
    assert validate_raw_resource_provenance_with_pages(manifest, run, source_run_id=run.name)[1]
    request = CollectionRequest("owner/repo", date(2024, 1, 1), date(2024, 1, 31), tmp_path)
    with pytest.raises(Exception):
        RepositoryCollector(Client(private=True)).collect(request, public_commit_pages=True, page_resume_v2=True)


def test_v2_public_repository_preserves_canonical_mixed_case(tmp_path):
    class MixedCaseClient(Client):
        def get_json(self, path):
            return {"id": 42, "full_name": "Owner/Repo", "private": False}

    request = CollectionRequest("Owner/Repo", date(2024, 1, 1), date(2024, 1, 31), tmp_path, per_page=2)
    run = RepositoryCollector(MixedCaseClient()).collect(request, public_commit_pages=True, page_resume_v2=True)
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["repository_identity"]["path"] == "Owner/Repo"
    _, data = validate_raw_resource_provenance_with_pages(manifest, run, source_run_id=run.name)
    assert data == (run / "commits.jsonl").read_bytes()


def test_v2_public_repository_accepts_case_insensitive_input(tmp_path):
    class MixedCaseClient(Client):
        def get_json(self, path):
            return {"id": 42, "full_name": "Owner/Repo", "private": False}

    request = CollectionRequest("owner/repo", date(2024, 1, 1), date(2024, 1, 31), tmp_path, per_page=2)
    run = RepositoryCollector(MixedCaseClient()).collect(request, public_commit_pages=True, page_resume_v2=True)
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["repo"] == "owner/repo"
    assert manifest["repository_detail"]["full_name"] == "Owner/Repo"
    assert validate_raw_resource_provenance_with_pages(manifest, run, source_run_id=run.name)[1]
    from project_health.processing.normalizer import process_run
    from project_health.analytics.metrics import calculate_metrics

    processed = process_run(run, tmp_path / "processed")
    curated = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
    assert summary["repo"] == "owner/repo"
    assert summary["totals"]["commit_count"] is None
