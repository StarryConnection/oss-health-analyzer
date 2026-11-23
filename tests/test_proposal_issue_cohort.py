import hashlib
import json

from project_health.analytics.health import calculate_health
from project_health.analytics.metrics import calculate_metrics
from project_health.analytics.proposal_curated_trend import evaluate_curated_trend
from project_health.application.curated_backup import build_curated_backup
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.ingestion.github_client import GitHubApiError
from project_health.processing.normalizer import process_run
from project_health.storage.monthly_partitions import read_month_payload
from project_health.storage.mysql_monthly_sources import prepare_bundle
from test_curated_backup import _selection
from test_curated_restore import _service_with_temp
from test_ingestion import FakeClient
from test_proposal_curated import build, selections
from test_proposal_curated_trend import request
from test_proposal_issue_maintenance import MONTHS, event, issue


RATE = "issue_cohort_close_rate"
RESPONSE = "issue_first_response_mean_days"
BASE_URL = "https://api.github.com/repos/octocat/Hello-World/issues"


def account(identifier, kind="User"):
    return {"id": identifier, "type": kind}


def comment(identifier, number, at, user):
    return {"id": identifier, "issue_url": f"{BASE_URL}/{number}", "created_at": at, "user": user}


def issue_cohort_run(root, *, mode="complete"):
    issues = [
        issue(1, "2026-01-01T00:00:00Z", user=account(500, "Bot"), comments=3),
        issue(2, "2026-01-15T00:00:00Z", "2026-02-14T00:00:00Z", user=account(12), comments=1),
        issue(3, "2026-02-05T00:00:00Z", user=account(13), comments=0),
        issue(4, "2026-03-10T14:00:00Z", "2026-03-11T14:00:00Z", user=account(14), comments=1),
        issue(5, "2026-03-12T00:00:00Z", user=account(15), comments=1, pull_request={"url": "synthetic"}),
    ]
    events = [
        event(21, issues[0], "closed", "2026-01-03T00:00:00Z"),
        event(22, issues[0], "reopened", "2026-01-10T00:00:00Z"),
        event(23, issues[1], "closed", "2026-02-14T00:00:00Z"),
        event(24, issues[3], "closed", "2026-03-11T14:00:00Z"),
    ]
    comments = [
        comment(31, 1, "2026-01-01T00:00:00Z", account(500, "Bot")),
        comment(32, 1, "2026-01-01T06:00:00Z", account(16, "Bot")),
        comment(33, 1, "2026-01-01T12:00:00Z", account(17)),
        comment(34, 2, "2026-02-14T00:00:00Z", account(18)),
        comment(35, 4, "2026-03-10T14:00:00Z", account(19)),
        comment(36, 5, "2026-03-12T01:00:00Z", account(20)),
    ]

    class CohortClient(FakeClient):
        def stream_pages(self, path, *, params, max_pages, pagination_alias):
            assert params["per_page"] == 50 and max_pages == 2
            if path.endswith("/comments"):
                assert params["since"] == "2025-12-31T23:59:59Z"
                assert pagination_alias == "/repositories/1296269/issues/comments"
                if mode == "comment_limit":
                    yield {"records": comments[:3], "next_url": "synthetic-next"}
                    raise GitHubApiError("pagination limit reached before the last page")
                records = comments
            else:
                records = events if path.endswith("/events") else issues
            yield {"records": records, "next_url": None}

    client = CohortClient({
        "commits": [{"sha": month, "commit": {"author": {"date": month + "-15T12:00:00Z"}, "committer": {"date": month + "-15T12:00:00Z"}}} for month in MONTHS],
        "issues": issues, "pulls": [], "contributors": [], "releases": [],
    })
    raw = RepositoryCollector(client).collect(CollectionRequest.from_strings(
        repo="octocat/Hello-World", since="2026-01-01", until="2026-03-31",
        output_dir=root / "data" / "raw", per_page=50, max_pages=2,
    ), issue_history=True)
    if mode == "legacy_issue":
        # Construct the exact previous lifecycle-only file shape without touching a real run.
        path = raw / "manifest.json"
        manifest = json.loads(path.read_bytes())
        history = manifest["issue_history"]
        del history["response_evidence"], history["content_sha256"]
        data = json.dumps(history, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        history["content_sha256"] = hashlib.sha256(data).hexdigest()
        path.write_text(json.dumps(manifest), encoding="utf-8")
    processed = process_run(raw, root / "data" / "processed")
    curated = calculate_metrics(processed, root / "data" / "curated")
    return raw, processed, curated


def trend_input():
    data = request("unused")
    del data["workspace_id"], data["project"]
    data.update(start_period=MONTHS[0], end_period=MONTHS[-1], baseline_end="2025-12")
    template = data["dimensions"]["IM"][0]
    data["dimensions"]["IM"] = [{**template, "metric": metric} for metric in (RATE, RESPONSE)]
    return data


def test_cohort_rates_and_response_survive_scoring_storage_and_archive(tmp_path, monkeypatch):
    source = tmp_path / "input"
    raw, processed, curated = issue_cohort_run(source)
    dimensions = selections()
    dimensions["IM"]["metric"] = RESPONSE
    batch = build({"p": curated}, period=MONTHS[0], dimensions=dimensions)
    assert batch["batch"]["dimensions"]["IM"]["observations"]["p"] == 0.5
    assert batch["batch"]["dimensions"]["IM"]["count_metric"] is False

    trend = evaluate_curated_trend(curated, trend_input())
    issue_source = trend["source"]["issue_maintenance"]
    assert issue_source["cohort_basis"]["observation_days"] == 30
    assert [(row[RATE], row[RESPONSE]) for row in issue_source["periods"]] == [(0.5, 0.5), (0, None), (1, 0)]
    assert [(row["cohort"]["opened"], row["cohort"]["closed"], row["cohort"]["responded"], row["cohort"]["unanswered"])
            for row in issue_source["periods"]] == [(2, 1, 1, 1), (1, 0, 0, 1), (1, 1, 1, 0)]
    assert trend["months"][2]["metrics"]["IM"][1]["normalization"]["original"] == 0
    assert trend["months"][2]["metrics"]["IM"][1]["normalization"]["quality"] == "observed"

    stage = tmp_path / "stage"
    stage.mkdir()
    prepare_bundle(raw, processed, curated, stage)
    month = read_month_payload(stage / "metrics", MONTHS[0], "metrics")
    assert month["issue_maintenance"]["periods"] == issue_source["periods"][:1]
    calculate_health(curated, curated / "health.json", "baseline-v1")
    archive = build_curated_backup(source, [_selection(curated, "octocat/Hello-World")])
    target = tmp_path / "restore"
    restore = _service_with_temp(monkeypatch, tmp_path, target)
    preview = restore.preview(archive.archive)
    assert restore.commit(preview["preview_id"])["status"] == "imported"
    restored = target / "data" / "curated" / curated.parent.name / curated.name
    assert evaluate_curated_trend(restored, trend_input())["source"]["issue_maintenance"] == issue_source


def test_limited_comments_preserve_rate_and_old_evidence_stays_readable(tmp_path):
    raw, processed, curated = issue_cohort_run(tmp_path / "limited", mode="comment_limit")
    issue_source = evaluate_curated_trend(curated, trend_input())["source"]["issue_maintenance"]
    assert issue_source["cohort_basis"]["comment_reason"] == "capture_limit"
    assert [row[RATE] for row in issue_source["periods"]] == [0.5, 0, 1]
    assert all(row[RESPONSE] is None and row["cohort"]["unknown"] == row["cohort"]["opened"] for row in issue_source["periods"])

    raw, processed, legacy = issue_cohort_run(tmp_path / "legacy", mode="legacy_issue")
    old = evaluate_curated_trend(legacy, trend_input())
    assert "cohort_basis" not in old["source"]["issue_maintenance"]
    assert all(item["normalization"]["original"] is None for month in old["months"] for item in month["metrics"]["IM"])
    stage = tmp_path / "stage-legacy"
    stage.mkdir()
    prepare_bundle(raw, processed, legacy, stage)
