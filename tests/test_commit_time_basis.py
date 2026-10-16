"""New committed-time v2 contracts, immutable legacy semantics and safe paging."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from project_health.analytics.coverage import validate_source
from project_health.analytics.health import calculate_health
from project_health.analytics.health_explanation import explain_health
from project_health.analytics.metrics import calculate_metrics
from project_health.commit_time import COMMITTED_TIME, COMMITTED_TIME_FIELDS
from project_health.ingestion.platform_collector import PlatformApiError, PlatformRestClient
from project_health.processing.normalizer import ProcessingError, process_run
from project_health.application.curated_import import CuratedImportService
from project_health.pipeline import _build_comparison
from test_platform_processing import _platform_run
from test_resource_reuse import _evaluate, _manifest, _request


def _commits(platform):
    times = [("author-only", "2024-01-15T00:00:00Z", "2024-02-01T00:00:00Z"),
             ("committer-only", "2023-12-31T00:00:00Z", "2024-01-15T00:00:00Z"),
             ("committer-start", "2023-12-30T00:00:00Z", "2024-01-01T00:00:00Z")]
    if platform == "gitlab":
        return [{"id": key, "authored_date": author, "committed_date": committer} for key, author, committer in times]
    return [{"sha": key, "commit": {"author": {"date": author}, "committer": {"date": committer}}}
            for key, author, committer in times]


def _raw(root, platform, new):
    raw, identity = _platform_run(root, platform=platform, records={"commits": _commits(platform)})
    if new:
        renamed = raw.with_name(raw.name + "-committed")
        raw.rename(renamed)
        raw = renamed
        path = raw / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["source_run_id"] = raw.name
        manifest["commit_time_basis"] = COMMITTED_TIME
        manifest["resources"]["commits"]["time_field"] = COMMITTED_TIME_FIELDS[platform]
        path.write_text(json.dumps(manifest), encoding="utf-8")
    return raw, identity


@pytest.mark.parametrize("platform", ["gitee", "gitlab"])
def test_explicit_new_basis_differs_from_unchanged_legacy_and_flows_to_health(tmp_path, platform):
    for new, expected_ids, count in [(False, ["author-only"], 1),
                                     (True, ["committer-only", "committer-start"], 2)]:
        root = tmp_path / ("new" if new else "legacy")
        raw, identity = _raw(root, platform, new)
        original = (raw / "manifest.json").read_bytes()
        processed = process_run(raw, root / "processed")
        records = [json.loads(line) for line in (processed / "commits.jsonl").read_text(encoding="utf-8").splitlines()]
        assert [record["sha"] for record in records] == expected_ids
        assert (raw / "manifest.json").read_bytes() == original
        curated = calculate_metrics(processed, root / "curated")
        summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
        rows = [json.loads(line) for line in (curated / "metrics.jsonl").read_text(encoding="utf-8").splitlines()]
        assert rows[0]["commit_count"] == count
        assert validate_source(summary["source"], repository_identity=identity) == summary["source"]
        if new:
            assert summary["source"]["commit_time_basis"] == COMMITTED_TIME
            with pytest.raises(ValueError, match="platform identity"):
                validate_source(summary["source"])
            stripped = dict(summary["source"])
            stripped.pop("commit_time_basis")
            with pytest.raises(ValueError, match="explicit basis"):
                validate_source(stripped, repository_identity=identity)
            assert all(record["event_time_basis"] == COMMITTED_TIME_FIELDS[platform] for record in records)
        else:
            assert "commit_time_basis" not in summary["source"]
        for model in ("baseline-v1", "calibrated-v1"):
            health = json.loads(calculate_health(curated, model_name=model).read_text(encoding="utf-8"))
            assert health["source"] == summary["source"]
            explanation = explain_health(rows, health)
            assert explanation["commit_time_basis"] == (COMMITTED_TIME if new else "authored_with_committer_fallback")


@pytest.mark.parametrize("platform", ["gitee", "gitlab"])
def test_new_basis_never_falls_back_to_author_timestamp(tmp_path, platform):
    raw, _ = _raw(tmp_path, platform, True)
    record = ({"id": "missing", "authored_date": "2024-01-15T00:00:00Z"} if platform == "gitlab" else
              {"sha": "missing", "commit": {"author": {"date": "2024-01-15T00:00:00Z"}}})
    (raw / "commits.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
    processed = process_run(raw, tmp_path / "processed")
    stats = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))["resources"]["commits"]
    assert stats["invalid_reasons"] == {"invalid_timestamp": 1}
    assert stats["written"] == 0


@pytest.mark.parametrize("change", ["missing_marker", "wrong_marker", "wrong_field", "wrong_platform"])
def test_new_basis_marker_and_native_field_are_strictly_paired(tmp_path, change):
    raw, identity = _raw(tmp_path, "gitlab", True)
    path = raw / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if change == "missing_marker":
        del manifest["commit_time_basis"]
    elif change == "wrong_marker":
        manifest["commit_time_basis"] = "unknown_future_basis"
    elif change == "wrong_field":
        manifest["resources"]["commits"]["time_field"] = "authored_date"
    else:
        manifest["resources"]["commits"]["time_field"] = "commit.committer.date"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ProcessingError, match="Commit time basis"):
        process_run(raw, tmp_path / "processed")


def test_committed_resource_cannot_reuse_legacy_window_proof():
    request = _request(platform="gitlab")
    source = _manifest(request, resource="commits")
    source.pop("commit_time_basis", None)
    source["resources"]["commits"]["time_field"] = "authored_date"
    assert _evaluate(source, target=request, resource="commits")["eligible"] is False
    source["commit_time_basis"] = COMMITTED_TIME
    source["resources"]["commits"]["time_field"] = "committed_date"
    assert _evaluate(source, target=request, resource="commits")["eligible"] is True


@pytest.mark.parametrize("platform", ["gitee", "gitlab"])
def test_import_keeps_old_and_new_separate(tmp_path, platform):
    outputs = []
    for new in (False, True):
        root = tmp_path / ("new" if new else "old")
        raw, identity = _raw(root, platform, new)
        processed = process_run(raw, root / "processed")
        curated = calculate_metrics(processed, root / "curated")
        for model in ("baseline-v1", "calibrated-v1"):
            calculate_health(curated, model_name=model)
        outputs.append((root, curated, identity))
    old_bytes = {path.name: path.read_bytes() for path in outputs[0][1].iterdir()}
    target = tmp_path / "target"
    service = CuratedImportService(target)
    for root, curated, identity in outputs:
        preview = service.preview(root / "curated")
        assert preview["can_import"] is True
        service.commit(preview["preview_id"])
    legacy = target / "data/curated" / outputs[0][2]["repository_id"] / outputs[0][1].name
    assert {path.name: path.read_bytes() for path in legacy.iterdir()} == old_bytes
    assert {path.name: path.read_bytes() for path in outputs[0][1].iterdir()} == old_bytes
    assert len(list(legacy.parent.iterdir())) == 2
    new_summary = json.loads((legacy.parent / outputs[1][1].name / "summary.json").read_text(encoding="utf-8"))
    assert new_summary["source"]["commit_time_basis"] == COMMITTED_TIME


@pytest.mark.parametrize("bases", [("authored_with_committer_fallback", COMMITTED_TIME),
                                    (COMMITTED_TIME, "authored_with_committer_fallback"),
                                    ("unknown", "unknown")])
def test_batch_report_refuses_mixed_or_unknown_basis_rankings_and_deltas(bases):
    items = [{"repo": f"acme/repo{i}", "source_run_id": str(i), "metrics": {"commit_time_basis": basis},
              "models": {"baseline-v1": {"commit_time_basis": basis}}} for i, basis in enumerate(bases)]
    comparison = _build_comparison(items)
    assert comparison["comparable"] is False
    assert comparison["reason"] in {"commit_time_basis_mismatch", "commit_time_basis_unknown"}
    assert all(model["ranking"] == [] for model in comparison["models"])
    assert comparison["score_deltas"] == []


class Response:
    def __init__(self, records, headers=None):
        self.body = json.dumps(records).encode()
        self.headers = headers or {}
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return self.body


def test_window_link_preserves_frozen_filters_and_branch_instead_of_trusting_link_query():
    client = PlatformRestClient(platform="gitlab", instance_url="https://example.org", token="token")
    responses = [Response([{"id": 1}], {"Link": '<https://example.org/api/v4/projects/1/repository/commits?page=2&since=2099-01-01&ref_name=other>; rel="next"'}), Response([])]
    requested = []
    def respond(request, timeout):
        requested.append(parse_qs(urlsplit(request.full_url).query))
        return responses.pop(0)
    client._opener.open = respond
    params = {"page": 1, "per_page": 1, "since": "2024-01-01T00:00:00Z", "until": "2024-02-01T00:00:00Z", "ref_name": "main"}
    assert list(client.paginate("projects/1/repository/commits", params=params, max_pages=2)) == [{"id": 1}]
    for field in ("since", "until", "ref_name", "per_page"):
        assert requested[1][field] == [str(params[field])]
    assert requested[1]["page"] == ["2"]


@pytest.mark.parametrize("records", [
    [{"id": 1, "created_at": "2024-01-01T00:00:00Z"}, {"id": 2, "created_at": "2023-12-31T23:59:59Z"}],
])
def test_creation_boundary_can_complete_requested_window_without_crawling_history(records):
    client = PlatformRestClient(platform="gitee", instance_url="https://gitee.com", token="token")
    requested = []
    def respond(request, timeout):
        requested.append(request.full_url)
        return Response(records, {"Link": '<https://gitee.com/api/v5/repos/acme/demo/issues?page=2>; rel="next"'})
    client._opener.open = respond
    result = list(client.paginate("repos/acme/demo/issues", params={"page": 1, "per_page": 2, "sort": "created", "direction": "desc"}, max_pages=1,
                                  created_since=datetime(2024, 1, 1, tzinfo=timezone.utc)))
    assert result == records
    assert len(requested) == 1


@pytest.mark.parametrize("headers", [
    {"Link": '<https://example.org/api/v4/projects/1/issues?page=4>; rel="next"'},
    {"Link": '<https://example.org/api/v4/projects/2/issues?page=2>; rel="next"'},
    {"X-Next-Page": "1"},
    {"X-Next-Page": "4"},
    {"X-Next-Page": "invalid"},
])
def test_window_pagination_cannot_skip_pages_or_switch_endpoint(headers):
    client = PlatformRestClient(platform="gitlab", instance_url="https://example.org", token="token")
    client._opener.open = lambda request, timeout: Response([{"id": 1}], headers)
    with pytest.raises(PlatformApiError, match="window pagination"):
        list(client.paginate("projects/1/issues", params={"per_page": 1, "page": 1, "created_after": "2024-01-01T00:00:00Z"}, max_pages=20))


def test_creation_boundary_equal_start_does_not_skip_next_page():
    client = PlatformRestClient(platform="gitee", instance_url="https://gitee.com", token="token")
    responses = [Response([{"id": 1, "created_at": "2024-01-01T00:00:00Z"}]), Response([])]
    requested = []
    def respond(request, timeout):
        requested.append(request.full_url)
        return responses.pop(0)
    client._opener.open = respond
    assert len(list(client.paginate("repos/acme/demo/issues", params={"per_page": 1, "page": 1, "sort": "created", "direction": "desc"}, max_pages=2,
                                   created_since=datetime(2024, 1, 1, tzinfo=timezone.utc)))) == 1
    assert len(requested) == 2


@pytest.mark.parametrize("records", [
    [{"created_at": "2024-01-01T00:00:00Z"}, {"created_at": "2024-01-02T00:00:00Z"}],
    [{"created_at": "not-a-time"}],
])
def test_creation_window_never_claims_complete_for_unordered_or_missing_dates(records):
    client = PlatformRestClient(platform="gitee", instance_url="https://gitee.com", token="token")
    client._opener.open = lambda request, timeout: Response(records)
    with pytest.raises(PlatformApiError, match="out-of-order"):
        list(client.paginate("repos/acme/demo/pulls", params={"page": 1, "per_page": 100, "sort": "created", "direction": "desc"}, max_pages=20,
                             created_since=datetime(2024, 1, 1, tzinfo=timezone.utc)))
