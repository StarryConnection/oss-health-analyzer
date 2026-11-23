import hashlib
import json

import pytest

from project_health.analytics.health import calculate_health
from project_health.analytics.metrics import calculate_metrics
from project_health.analytics.proposal_curated_trend import evaluate_curated_trend
from project_health.application.curated_backup import build_curated_backup
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.ingestion.github_client import GitHubApiError
from project_health.processing.normalizer import process_run
from project_health.storage.monthly_partitions import PartitionError, read_month_payload
from project_health.storage.mysql_monthly_sources import prepare_bundle
from test_curated_backup import _selection
from test_curated_restore import _service_with_temp
from test_ingestion import FakeClient
from test_proposal_curated import build, selections
from test_proposal_curated_trend import request


MONTHS = ["2026-01", "2026-02", "2026-03"]
CLOSED = "issue_repository_closed_count"
BACKLOG = "issue_backlog_at_month_end"


def issue(issue_id, opened, closed=None, **fields):
    return {"id": issue_id, "number": issue_id, "created_at": opened, "updated_at": closed or opened,
            "state": "closed" if closed else "open", "closed_at": closed, **fields}


ISSUES = [
    issue(1, "2025-12-01T00:00:00Z", "2026-02-01T00:00:00Z"),
    issue(2, "2026-01-12T00:00:00Z", "2026-01-18T00:00:00Z"),
    issue(3, "2026-02-05T00:00:00Z"),
    issue(4, "2026-02-06T00:00:00Z", "2026-02-09T00:00:00Z", pull_request={"url": "synthetic"}),
]


def event(event_id, issue_row, kind, at):
    return {"id": event_id, "issue": issue_row, "event": kind, "created_at": at}


EVENTS = [
    event(15, ISSUES[3], "closed", "2026-02-09T00:00:00Z"),
    event(14, ISSUES[0], "closed", "2026-02-01T00:00:00Z"),
    event(13, ISSUES[0], "reopened", "2026-01-20T00:00:00Z"),
    event(12, ISSUES[1], "closed", "2026-01-18T00:00:00Z"),
    event(11, ISSUES[0], "closed", "2026-01-10T00:00:00Z"),
]


def issue_run(root, *, mode="complete"):
    issue_rows = [] if mode == "empty" else ISSUES
    event_rows = [] if mode == "empty" else EVENTS

    class HistoryClient(FakeClient):
        def stream_pages(self, path, *, params, max_pages, pagination_alias):
            assert params["per_page"] == 50 and max_pages == 2
            if path.endswith("/issues"):
                assert params["state"] == "all" and pagination_alias == "/repositories/1296269/issues"
                yield {"records": issue_rows, "next_url": None}
            elif mode == "truncated":
                yield {"records": event_rows[:2], "next_url": "synthetic-next"}
                raise GitHubApiError("pagination limit reached before the last page")
            else:
                yield {"records": event_rows, "next_url": None}

    client = HistoryClient({
        "commits": [{"sha": month, "commit": {"author": {"date": month + "-15T12:00:00Z"}, "committer": {"date": month + "-15T12:00:00Z"}}}
                    for month in (MONTHS if mode == "truncated" else [])],
        "issues": issue_rows, "pulls": [], "contributors": [], "releases": [],
    })
    raw = RepositoryCollector(client).collect(CollectionRequest.from_strings(
        repo="octocat/Hello-World", since="2026-01-01", until="2026-03-31",
        output_dir=root / "data" / "raw", per_page=50, max_pages=2,
    ), issue_history=mode != "legacy")
    processed = process_run(raw, root / "data" / "processed")
    curated = calculate_metrics(processed, root / "data" / "curated")
    return raw, processed, curated


def test_issue_history_through_scoring_trend_archive_and_partitions(tmp_path, monkeypatch):
    source = tmp_path / "input"
    raw, processed, curated = issue_run(source)
    before = (curated / "summary.json").read_bytes()
    dimensions = selections()
    dimensions["IM"]["metric"] = CLOSED
    batch = build({"p": curated}, period=MONTHS[0], dimensions=dimensions)
    assert batch["batch"]["dimensions"]["IM"]["observations"]["p"] == 2
    assert batch["sources"]["p"]["issue_maintenance"]["periods"][0][BACKLOG] == 1

    trend_input = request("unused")
    trend_input.pop("workspace_id")
    trend_input.pop("project")
    trend_input.update(start_period=MONTHS[0], end_period=MONTHS[-1], baseline_end="2025-12")
    template = trend_input["dimensions"]["IM"][0]
    trend_input["dimensions"]["IM"] = [{**template, "metric": name} for name in (CLOSED, BACKLOG)]
    trend = evaluate_curated_trend(curated, trend_input)
    originals = [[item["normalization"]["original"] for item in month["metrics"]["IM"]] for month in trend["months"]]
    assert originals == [[2, 1], [1, 1], [0, 1]]
    assert trend["months"][2]["metrics"]["IM"][0]["normalization"]["quality"] == "observed"

    calculate_health(curated, curated / "health.json", "baseline-v1")
    archive = build_curated_backup(source, [_selection(curated, "octocat/Hello-World")])
    target = tmp_path / "target"
    restore = _service_with_temp(monkeypatch, tmp_path, target)
    preview = restore.preview(archive.archive)
    assert restore.commit(preview["preview_id"])["status"] == "imported"
    restored = target / "data" / "curated" / curated.parent.name / curated.name
    assert (restored / "summary.json").read_bytes() == before

    stage = tmp_path / "stage"
    stage.mkdir()
    prepare_bundle(raw, processed, curated, stage)
    selected = read_month_payload(stage / "metrics", "2026-02", "metrics")
    assert selected["issue_maintenance"]["periods"] == trend["source"]["issue_maintenance"]["periods"][1:2]
    assert selected["records"][0]["issue_closed_count"] == 0

    forged = json.loads(before)
    timing = forged["issue_maintenance"]
    timing["periods"][0][CLOSED] = 7
    data = {key: value for key, value in timing.items() if key != "content_sha256"}
    timing["content_sha256"] = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    (curated / "summary.json").write_text(json.dumps(forged), encoding="utf-8")
    invalid_stage = tmp_path / "invalid-stage"
    invalid_stage.mkdir()
    with pytest.raises(PartitionError, match="issue maintenance differs"):
        prepare_bundle(raw, processed, curated, invalid_stage)


def test_issue_history_known_zero_and_truncated_or_legacy_remain_distinct(tmp_path):
    dimensions = selections()
    dimensions["IM"]["metric"] = BACKLOG
    for mode, expected in [("empty", 0), ("truncated", None), ("legacy", None)]:
        raw, _, curated = issue_run(tmp_path / mode, mode=mode)
        result = build({"p": curated}, period=MONTHS[0], dimensions=dimensions)
        assert result["batch"]["dimensions"]["IM"]["observations"]["p"] == expected
        evidence = result["sources"]["p"]["issue_maintenance"]
        if mode == "legacy":
            assert evidence is None
            assert "issue_history" not in json.loads((raw / "manifest.json").read_bytes())
        else:
            assert evidence["periods"][0]["reason"] == ("capture_limit" if mode == "truncated" else None)
