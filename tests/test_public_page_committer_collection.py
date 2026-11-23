import json
from dataclasses import replace
from datetime import date, datetime, timezone

import pytest

from project_health.analytics.coverage import build_coverage
from project_health.analytics.metrics import MetricsError, calculate_metrics
from project_health.analytics.resource_provenance import (
    ResourceProvenanceError,
    validate_raw_resource_provenance_with_resource_pages,
)
from project_health.commit_time import COMMITTED_TIME, GITHUB_COMMITTED_TIME_FIELD
from project_health.ingestion.collector import RepositoryCollector
from project_health.ingestion.github_client import GitHubApiError
from project_health.ingestion.github_page_checkpoint import PageCheckpointError
from project_health.ingestion.github_commit_page_rebuild import build_public_page_request, rebuild_commit_pages
from project_health.processing.normalizer import process_run
from test_public_commit_resume_v4 import commit, req
from test_page_resumed_v2_producer import V2Client

START = datetime(2024, 1, 1, tzinfo=timezone.utc)
END = datetime(2024, 2, 1, tzinfo=timezone.utc)


def test_descriptor_and_rebuild_keep_legacy_and_change_only_commits():
    args = dict(repo_id=42, repo="owner/repo", window_start=START, window_end=END, per_page=2, max_pages=10)
    old = build_public_page_request("commits", **args)
    new = build_public_page_request("commits", **args, commit_time_basis=COMMITTED_TIME)
    assert new == {**old, "commit_time_basis": COMMITTED_TIME}
    assert build_public_page_request("issues", **args) == build_public_page_request("issues", **args, commit_time_basis=COMMITTED_TIME)
    records = [
        commit(1, author="2023-12-01T00:00:00Z", committer="2024-01-01T01:00:00+01:00"),
        commit(2, author="2024-01-01T00:00:00Z", committer="2024-02-01T00:00:00Z"),
    ]
    state = {"version": 4, "resource": "commits", "termination": "exhausted", "next_url": None,
             "pages": [{"records": records, "termination": "complete", "consumed": 2}]}
    for basis, expected in ((None, records[1]), (COMMITTED_TIME, records[0])):
        assert json.loads(rebuild_commit_pages(state, window_start=START, window_end=END, commit_time_basis=basis)) == expected
    records[0]["commit"]["committer"]["date"] = "2024-01-01T00:00:00"
    with pytest.raises(ValueError, match="committer timestamp"):
        rebuild_commit_pages(state, window_start=START, window_end=END, commit_time_basis=COMMITTED_TIME)


def test_v2_interrupted_resume_preserves_committer_month_but_not_full_coverage(tmp_path):
    request = replace(req(tmp_path), until=date(2024, 2, 29))
    first_row = commit(1, author="2023-12-01T00:00:00Z", committer="2024-01-31T23:30:00-02:00")
    second_row = commit(2, committer="2024-03-01T00:00:00Z")
    first = RepositoryCollector(V2Client([([first_row], True), GitHubApiError("interrupted")]))
    with pytest.raises(GitHubApiError):
        first.collect(request, public_commit_pages=True, page_resume_v2=True)
    manifest = json.loads((first.last_run_dir / "manifest.json").read_bytes())
    assert manifest["commit_time_basis"] == COMMITTED_TIME
    run = RepositoryCollector(V2Client([([second_row], False)])).collect(
        request, public_commit_pages=True, page_resume_v2=True, resume_commit_run=first.last_run_dir
    )
    manifest = json.loads((run / "manifest.json").read_bytes())
    assert manifest["resources"]["commits"]["time_field"] == GITHUB_COMMITTED_TIME_FIELD
    assert manifest["resources"]["commits"]["reason"] == "pagination_drift_unknown"
    assert manifest["resource_provenance"]["resources"]["commits"]["request"]["commit_time_basis"] == COMMITTED_TIME
    assert [json.loads(line) for line in (run / "commits.jsonl").read_bytes().splitlines()] == [first_row]
    processed = process_run(run, tmp_path / "processed")
    normalized = json.loads((processed / "commits.jsonl").read_bytes())
    assert normalized["event_time"] == "2024-02-01T01:30:00Z"
    assert normalized["event_time_basis"] == GITHUB_COMMITTED_TIME_FIELD
    curated = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated / "summary.json").read_bytes())
    metrics = [json.loads(line) for line in (curated / "metrics.jsonl").read_bytes().splitlines()]
    assert summary["source"]["commit_time_basis"] == COMMITTED_TIME
    coverage = build_coverage(summary, metrics)
    assert [row["period"] for row in metrics] == ["2024-01", "2024-02"]
    assert all(row["commit_count"] is None for row in metrics)
    assert all(row["status"] in {"partial", "unknown"} for row in coverage["periods"])

    del manifest["commit_time_basis"]
    with pytest.raises(ResourceProvenanceError, match="page provenance cannot be verified"):
        validate_raw_resource_provenance_with_resource_pages(manifest, run, source_run_id=run.name)

    normalized["event_time"] = "2024-01-31T23:30:00Z"
    (processed / "commits.jsonl").write_text(json.dumps(normalized) + "\n", encoding="utf-8")
    with pytest.raises(MetricsError, match="event_time disagrees with the GitHub committer timestamp"):
        calculate_metrics(processed, tmp_path / "invalid-curated")


def test_resume_rejects_bad_basis_and_tampered_basis_cannot_cross_identity(tmp_path):
    first = RepositoryCollector(V2Client([([commit(1)], True), GitHubApiError("interrupted")]))
    with pytest.raises(GitHubApiError):
        first.collect(req(tmp_path), public_commit_pages=True, page_resume_v2=True)
    path = first.last_run_dir / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["commit_time_basis"] = "unsupported"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(PageCheckpointError):
        RepositoryCollector(V2Client([])).collect(req(tmp_path), public_commit_pages=True, page_resume_v2=True, resume_commit_run=first.last_run_dir)
    del manifest["commit_time_basis"]
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(PageCheckpointError):
        RepositoryCollector(V2Client([])).collect(req(tmp_path), public_commit_pages=True, page_resume_v2=True, resume_commit_run=first.last_run_dir)


def test_legacy_source_resumes_with_legacy_basis(tmp_path):
    first_row = commit(1, committer="2024-02-01T00:00:00Z")
    first = RepositoryCollector(V2Client([([first_row], True), GitHubApiError("interrupted")]))
    with pytest.raises(GitHubApiError):
        first.collect(req(tmp_path), public_commit_pages=True)
    run = RepositoryCollector(V2Client([([], False)])).collect(req(tmp_path), public_commit_pages=True, page_resume_v2=True, resume_commit_run=first.last_run_dir)
    manifest = json.loads((run / "manifest.json").read_bytes())
    assert "commit_time_basis" not in manifest
    assert "time_field" not in manifest["resources"]["commits"]
    assert [json.loads(line) for line in (run / "commits.jsonl").read_bytes().splitlines()] == [first_row]
    processed = process_run(run, tmp_path / "processed")
    normalized = json.loads((processed / "commits.jsonl").read_bytes())
    assert normalized["event_time"] == "2024-01-02T00:00:00Z"
    assert normalized["event_time_basis"] == "commit.author.date"
    curated = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated / "summary.json").read_bytes())
    assert "commit_time_basis" not in summary["source"]
