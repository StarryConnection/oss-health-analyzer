import json
from datetime import date

import pytest

from project_health.analytics.coverage import build_coverage
from project_health.analytics.metrics import calculate_metrics
from project_health.analytics.proposal_curated_trend import read_curated_observations
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.ingestion.github_client import GitHubApiError
from project_health.processing.normalizer import complete_github_month_window, process_run


class Client:
    base_url = "https://api.github.com"
    token = None

    def __init__(self, commits, private=False, *, created_at=None, issues=()):
        self.commits, self.private = commits, private
        self.created_at, self.issues = created_at, issues

    def get_json(self, path):
        return {"id": 42, "full_name": "Owner/Repo", "private": self.private, "created_at": self.created_at}

    def paginate(self, path, **kwargs):
        kwargs["on_page"](1)
        resource = path.rsplit("/", 1)[1]
        return iter({"commits": self.commits, "issues": self.issues}.get(resource, ()))


def record(sha, author, committer):
    return {"sha": sha, "commit": {"author": {"date": author}, "committer": {"date": committer}}}


def test_public_committer_window_and_reuse(tmp_path):
    records = [
        record("inside", "2023-12-01T00:00:00Z", "2024-01-01T01:00:00+01:00"),
        record("end", "2024-01-01T00:00:00Z", "2024-02-01T00:00:00Z"),
    ]
    request = CollectionRequest("owner/repo", date(2024, 1, 1), date(2024, 1, 31), tmp_path)
    source = RepositoryCollector(Client(records)).collect(request)
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["commit_time_basis"] == "committed_at"
    assert manifest["resources"]["commits"]["time_field"] == "commit.committer.date"
    assert [json.loads(x)["sha"] for x in (source / "commits.jsonl").read_text().splitlines()] == ["inside"]
    target = RepositoryCollector(Client([])).collect(request, reuse_source_run=source)
    reused = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    assert reused["resource_provenance"]["resources"]["commits"]["source"] == "reused"
    assert reused["resources"]["commits"]["time_field"] == "commit.committer.date"


def test_committer_time_survives_cleaning_and_monthly_metrics(tmp_path):
    commit = record("cross", "2024-01-30T03:00:00Z", "2024-02-01T08:00:00+08:00")
    request = CollectionRequest("owner/repo", date(2024, 1, 1), date(2024, 2, 29), tmp_path / "raw")
    raw = RepositoryCollector(Client([commit])).collect(request)
    processed = process_run(raw, tmp_path / "processed")
    normalized = json.loads((processed / "commits.jsonl").read_bytes())
    assert normalized["event_time"] == "2024-02-01T00:00:00Z"
    assert normalized["event_time_basis"] == "commit.committer.date"
    curated = calculate_metrics(processed, tmp_path / "curated")
    metrics = [json.loads(line) for line in (curated / "metrics.jsonl").read_bytes().splitlines()]
    assert [(row["period"], row["commit_count"]) for row in metrics] == [("2024-02", 1)]


@pytest.mark.parametrize("include_commit", [True, False])
def test_materialized_empty_months_are_observed_zeros(tmp_path, include_commit):
    excluded = record("boundary", "2024-03-31T23:00:00Z", "2024-04-01T00:00:00Z")
    inside = record("inside", "2024-02-01T00:00:00Z", "2024-02-02T00:00:00Z")
    records = [excluded, inside] if include_commit else [excluded]
    client = Client(records, created_at="2023-12-31T23:00:00Z")
    request = CollectionRequest("owner/repo", date(2024, 1, 1), date(2024, 3, 31), tmp_path / "raw")
    raw = RepositoryCollector(client).collect(request)
    processed = process_run(raw, tmp_path / "processed")
    curated = calculate_metrics(processed, tmp_path / "curated")
    months = ["2024-01", "2024-02", "2024-03"]
    observed = read_curated_observations(curated, months, {"commit_count", "active_development_days"})
    assert [observed.observations[month]["active_development_days"] for month in months] == [0, int(include_commit), 0]
    assert observed.observations[months[2]]["commit_count"] == 0
    metrics = [json.loads(line) for line in (curated / "metrics.jsonl").read_bytes().splitlines()]
    assert metrics[0]["pr_merge_rate"] is None
    assert metrics[0]["issue_closed_median_days"] is None
    reused = RepositoryCollector(Client([], created_at=client.created_at)).collect(request, reuse_source_run=raw)
    reused_manifest = json.loads((reused / "manifest.json").read_bytes())
    assert reused_manifest["resource_provenance"]["resources"]["commits"]["source"] == "reused"
    assert complete_github_month_window(reused_manifest) == {
        "start": "2024-01-01T00:00:00Z",
        "end_exclusive": "2024-04-01T00:00:00Z",
    }


def test_unexplained_missing_date_does_not_produce_calendar_zeros(tmp_path):
    client = Client([], created_at="2023-01-01T00:00:00Z", issues=[{"id": 1, "created_at": "2024-01-03"}])
    request = CollectionRequest("owner/repo", date(2024, 1, 1), date(2024, 2, 29), tmp_path / "raw")
    raw = RepositoryCollector(client).collect(request)
    detail = json.loads((raw / "manifest.json").read_bytes())
    assert detail["resources"]["issues"]["undated_skipped"] == 1
    processed = process_run(raw, tmp_path / "processed")
    assert "complete_month_window" not in json.loads((processed / "manifest.json").read_bytes())
    curated = calculate_metrics(processed, tmp_path / "curated")
    assert (curated / "metrics.jsonl").read_bytes() == b""
    summary = json.loads((curated / "summary.json").read_bytes())
    coverage = build_coverage(summary, [])
    assert coverage["status"] == "partial"
    assert "undated_records_excluded" in coverage["periods"][0]["reasons"]


def test_full_month_bounds_respect_creation_and_oldest_resource_snapshot(tmp_path):
    client = Client([], created_at="2024-01-10T12:00:00Z")
    request = CollectionRequest("owner/repo", date(2024, 1, 1), date(2024, 4, 30), tmp_path / "raw")
    raw = RepositoryCollector(client).collect(request)
    manifest = json.loads((raw / "manifest.json").read_bytes())
    manifest["resources"]["pull_requests"]["snapshot_at"] = "2024-03-12T00:00:00Z"
    assert complete_github_month_window(manifest) == {
        "start": "2024-02-01T00:00:00Z",
        "end_exclusive": "2024-03-01T00:00:00Z",
    }
    manifest["resources"]["pull_requests"]["status"] = "failed"
    assert complete_github_month_window(manifest) is None


@pytest.mark.parametrize("invalid", [None, "bad", "2024-01-01T00:00:00"])
def test_public_missing_committer_fails_closed(tmp_path, invalid):
    request = CollectionRequest("owner/repo", date(2024, 1, 1), date(2024, 1, 31), tmp_path)
    with pytest.raises(GitHubApiError, match="committer timestamp"):
        RepositoryCollector(Client([record("x", "2024-01-01T00:00:00Z", invalid)])).collect(request)


def test_private_keeps_legacy_filter(tmp_path):
    request = CollectionRequest("owner/repo", date(2024, 1, 1), date(2024, 1, 31), tmp_path)
    run = RepositoryCollector(Client([record("x", "2024-01-01T00:00:00Z", None)], private=True)).collect(request)
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    assert "commit_time_basis" not in manifest
    assert manifest["resources"]["commits"]["written"] == 1
