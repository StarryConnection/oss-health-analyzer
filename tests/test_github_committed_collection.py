import json
from datetime import date

import pytest

from project_health.analytics.metrics import calculate_metrics
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.ingestion.github_client import GitHubApiError
from project_health.processing.normalizer import process_run


class Client:
    base_url = "https://api.github.com"
    token = None

    def __init__(self, commits, private=False):
        self.commits, self.private = commits, private

    def get_json(self, path):
        return {"id": 42, "full_name": "Owner/Repo", "private": self.private}

    def paginate(self, path, **kwargs):
        kwargs["on_page"](1)
        return iter(self.commits if path.endswith("/commits") else [])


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
