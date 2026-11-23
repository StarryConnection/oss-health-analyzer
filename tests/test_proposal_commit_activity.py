import hashlib
import json

import pytest

from project_health.analytics.health import calculate_health
from project_health.analytics.metrics import calculate_metrics
from project_health.analytics.proposal_curated_trend import evaluate_curated_trend
from project_health.application.curated_backup import build_curated_backup
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.processing.normalizer import process_run
from project_health.storage.monthly_partitions import PartitionError, read_month_payload
from project_health.storage.mysql_monthly_sources import prepare_bundle
from test_curated_backup import _selection
from test_curated_restore import _service_with_temp
from test_ingestion import FakeClient
from test_proposal_curated import build, selections
from test_proposal_curated_trend import request


GAP = "commit_mean_interval_days"
RETENTION = "commit_author_retention_rate"
MONTHS = ["2026-01", "2026-02", "2026-03", "2026-04"]


def commit_activity_run(root, *, mode="known", repo="octocat/Hello-World"):
    def commit(sha, stamp, author_id, login, kind="User"):
        author = {"id": author_id, "login": login, "type": kind} if author_id is not None else None
        return {"sha": sha, "commit": {"author": {"date": stamp}}, "author": author}

    # Reverse chronological order follows the collection path. January's
    # two records use different timezones and land on the same UTC instant.
    commits = [
        commit("apr", "2026-04-01T03:00:00Z", 11, "renamed"),
        commit("feb-bot", "2026-02-01T03:00:00Z", 500, "bot", "Bot"),
        commit("feb-2", "2026-02-01T03:00:00Z", None if mode == "unknown" else 13, "new"),
        commit("feb-1", "2026-02-01T01:00:00Z", 11, "renamed"),
        commit("jan-2", "2026-02-01T07:00:00+08:00", 12, "inactive"),
        commit("jan-1", "2026-01-31T23:00:00Z", 11, "old-login"),
    ]
    client = FakeClient({"commits": commits, "issues": [], "pulls": [], "contributors": [], "releases": []}, private=True)
    raw = RepositoryCollector(client).collect(CollectionRequest.from_strings(
        repo=repo, since="2026-01-01", until="2026-04-30", output_dir=root / "data" / "raw",
    ))
    processed = process_run(raw, root / "data" / "processed")
    curated = calculate_metrics(processed, root / "data" / "curated")
    if mode == "legacy":
        # Recreate the prior summary shape, with no optional sidecar on the fixture.
        path = curated / "summary.json"
        summary = json.loads(path.read_bytes())
        del summary["commit_activity"]
        path.write_text(json.dumps(summary), encoding="utf-8")
        (curated / "activity-days.json").unlink()
    return raw, processed, curated


def trend_input():
    data = request("unused")
    del data["workspace_id"], data["project"]
    data.update(start_period=MONTHS[0], end_period=MONTHS[-1], baseline_end="2025-12")
    for dimension, metric in (("DA", GAP), ("CA", RETENTION)):
        data["dimensions"][dimension][0].update(metric=metric, reverse=dimension == "DA")
    return data


def activity_selections():
    dimensions = selections()
    dimensions["DA"].update(metric=GAP, reverse=True)
    dimensions["CA"].update(metric=RETENTION)
    return dimensions


def test_commit_activity_survives_scoring_storage_and_archive(tmp_path, monkeypatch):
    workspace = tmp_path / "input"
    raw, processed, curated = commit_activity_run(workspace)
    trend = evaluate_curated_trend(curated, trend_input())
    evidence = trend["source"]["commit_activity"]
    assert evidence["processed_commits_sha256"] == hashlib.sha256((processed / "commits.jsonl").read_bytes()).hexdigest()
    assert evidence["commit_time_basis"] == "authored_with_committer_fallback"
    assert [row["interval"]["mean_days"] for row in evidence["periods"]] == [0, pytest.approx(1 / 18), None, 59]
    assert [row["interval"]["cross_month_count"] for row in evidence["periods"]] == [0, 1, 0, 1]
    assert [row["authors"]["retention_rate"] for row in evidence["periods"]] == [None, 0.5, 0, None]
    assert evidence["periods"][3]["authors"]["reason"] == "no_previous_authors"
    assert evidence["periods"][3]["authors"]["joined_count"] == 1
    assert evidence["periods"][1]["authors"] == {
        "reason": None, "previous_period": MONTHS[0], "previous_count": 2, "current_count": 2,
        "retained_count": 1, "joined_count": 1, "inactive_count": 1, "retention_rate": 0.5,
    }
    assert trend["months"][0]["metrics"]["DA"][0]["normalization"]["quality"] == "observed"
    batch = build({"p": curated}, period=MONTHS[1], dimensions=activity_selections())
    assert batch["batch"]["dimensions"]["DA"]["observations"]["p"] == pytest.approx(1 / 18)
    assert batch["batch"]["dimensions"]["CA"]["observations"]["p"] == 0.5
    assert batch["batch"]["dimensions"]["DA"]["count_metric"] is False
    assert batch["sources"]["p"]["commit_activity"]["periods"] == evidence["periods"][1:2]

    stage = tmp_path / "stage"
    stage.mkdir()
    prepare_bundle(raw, processed, curated, stage)
    for month, expected in zip(MONTHS, evidence["periods"]):
        assert read_month_payload(stage / "metrics", month, "metrics")["commit_activity"]["periods"] == [expected]
    calculate_health(curated, curated / "health.json", "baseline-v1")
    archive = build_curated_backup(workspace, [_selection(curated, "octocat/Hello-World")])
    restore = _service_with_temp(monkeypatch, tmp_path, tmp_path / "restore")
    preview = restore.preview(archive.archive)
    assert restore.commit(preview["preview_id"])["status"] == "imported"
    restored = tmp_path / "restore" / "data" / "curated" / curated.parent.name / curated.name
    assert evaluate_curated_trend(restored, trend_input())["source"]["commit_activity"] == evidence


def test_partial_identity_and_legacy_sources_keep_raw_values_unknown(tmp_path):
    _, _, unknown = commit_activity_run(tmp_path / "unknown", mode="unknown")
    evidence = evaluate_curated_trend(unknown, trend_input())["source"]["commit_activity"]["periods"]
    assert evidence[1]["interval"]["mean_days"] == pytest.approx(1 / 18)
    assert [row["authors"]["reason"] for row in evidence[1:3]] == ["author_identity_incomplete"] * 2
    assert all(row["authors"]["retention_rate"] is None for row in evidence[1:3])

    _, _, legacy = commit_activity_run(tmp_path / "legacy", mode="legacy")
    result = evaluate_curated_trend(legacy, trend_input())
    assert result["source"]["commit_activity"] is None
    assert all(row["metrics"]["CA"][0]["normalization"]["original"] is None for row in result["months"])
    assert "commit_activity" not in build({"p": legacy}, period=MONTHS[1])["sources"]["p"]


def test_mysql_bundle_recalculates_even_when_forged_summary_is_self_consistent(tmp_path):
    raw, processed, curated = commit_activity_run(tmp_path / "input")
    path = curated / "summary.json"
    summary = json.loads(path.read_bytes())
    activity = summary["commit_activity"]
    activity["periods"][0]["interval"]["mean_days"] = 0.25
    del activity["content_sha256"]
    activity["content_sha256"] = hashlib.sha256(json.dumps(
        activity, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode()).hexdigest()
    path.write_text(json.dumps(summary), encoding="utf-8")
    stage = tmp_path / "stage"
    stage.mkdir()
    with pytest.raises(PartitionError, match="commit activity differs from the stored source"):
        prepare_bundle(raw, processed, curated, stage)
