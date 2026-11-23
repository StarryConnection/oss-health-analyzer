from copy import deepcopy
import json

import pytest

from project_health.analytics.health import calculate_health
from project_health.analytics.metrics import MetricsError, calculate_metrics
from project_health.analytics.proposal_curated_trend import evaluate_curated_trend
from project_health.analytics.release_timing import build_release_timing, validate_release_timing
from project_health.application.curated_backup import build_curated_backup
from project_health.application.curated_import import _validate_metrics_run
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.processing.normalizer import process_run
from project_health.storage.mysql_monthly_sources import prepare_bundle
from test_curated_backup import _selection
from test_curated_restore import _service_with_temp
from test_ingestion import FakeClient
from test_proposal_curated import build, selections
from test_proposal_curated_trend import request


RELEASES = [
    {"id": 4, "published_at": "2026-02-18T00:00:00Z"},
    {"id": 1, "published_at": "2025-12-25T00:00:00Z"},
    {"id": 3, "published_at": "2026-02-01T08:00:00+08:00", "prerelease": True},
    {"id": 2, "published_at": "2026-01-20T12:00:00Z"},
    {"id": 5, "published_at": "2026-02-22T00:00:00Z", "draft": True},
]


def release_run(root, *, releases=RELEASES):
    client = FakeClient({
        "commits": [{"sha": period, "commit": {"committer": {"date": f"{period}-04T00:00:00Z"}}}
                    for period in ("2026-01", "2026-02", "2026-03")],
        "issues": [], "pulls": [], "contributors": [], "releases": releases,
    })
    raw = RepositoryCollector(client).collect(CollectionRequest.from_strings(
        repo="octocat/Hello-World", since="2026-01-01", until="2026-03-31",
        output_dir=root / "data" / "raw",
    ))
    processed = process_run(raw, root / "data" / "processed")
    curated = calculate_metrics(processed, root / "data" / "curated")
    return raw, processed, curated


def read_run(run):
    return _validate_metrics_run(
        (run / "summary.json").read_bytes(), (run / "metrics.jsonl").read_bytes(),
        expected_repo="octocat/Hello-World", expected_run_id=run.name, expected_repository_dir=run.parent.name,
    )


def test_release_timing_preserves_boundary_and_flows_into_scores(tmp_path):
    _, _, curated = release_run(tmp_path)
    summary, rows = read_run(curated)
    evidence = validate_release_timing(summary, rows)
    january, february, march = [evidence[period] for period in ("2026-01", "2026-02", "2026-03")]
    assert [row["release_count"] for row in rows] == [1, 3, 0]
    assert january["latest_published_at"] == "2026-01-20T12:00:00Z"
    assert january["previous_published_at"] == "2025-12-25T00:00:00Z"
    assert january["days_since_latest_release"] == 11.5 and january["latest_release_interval_days"] == 26.5
    assert february["latest_published_at"] == "2026-02-18T00:00:00Z"
    assert february["previous_published_at"] == "2026-02-01T00:00:00Z"
    assert february["days_since_latest_release"] == 11 and february["latest_release_interval_days"] == 17
    assert march["latest_release_interval_days"] == 17 and march["days_since_latest_release"] == 42

    dimensions = selections()
    dimensions["RM"]["metric"] = "days_since_latest_release"
    scored = build({"p": curated}, period="2026-01", dimensions=dimensions)
    assert scored["batch"]["dimensions"]["RM"]["observations"]["p"] == 11.5
    assert scored["sources"]["p"]["release_timing"]["previous_published_at"] == january["previous_published_at"]

    trend_input = request("unused")
    trend_input.pop("workspace_id")
    trend_input.pop("project")
    trend_input.update(start_period="2026-01", end_period="2026-03", baseline_end="2025-12")
    trend_input["dimensions"]["RM"][0]["metric"] = "latest_release_interval_days"
    trend = evaluate_curated_trend(curated, trend_input)
    assert [row["metrics"]["RM"][0]["normalization"]["original"] for row in trend["months"]] == [26.5, 17, 17]
    assert trend["source"]["release_timing"]["periods"] == [january, february, march]


def test_no_release_one_release_and_future_month_are_unknown(tmp_path):
    _, _, curated = release_run(tmp_path, releases=[])
    summary, rows = read_run(curated)
    values = validate_release_timing(summary, rows)
    assert values["2026-01"]["latest_published_at"] is None
    assert values["2026-01"]["reason"] == "no_observed_release"
    history = {"platform": "github", "published_at": ["2026-01-30T00:00:00Z"],
               "observed_at": "2026-02-09T00:00:00Z", "content_sha256": "0" * 64}
    summary["release_timing"] = build_release_timing(rows, history)
    values = validate_release_timing(summary, rows)
    assert values["2026-01"]["days_since_latest_release"] == 2
    assert values["2026-01"]["latest_release_interval_days"] is None
    assert values["2026-01"]["reason"] == "one_observed_release"
    assert values["2026-02"]["days_since_latest_release"] is None
    assert values["2026-02"]["reason"] == "month_after_capture"
    forged = deepcopy(summary)
    forged["release_timing"]["periods"][0]["latest_published_at"] = "2026-02-01T00:00:00Z"
    with pytest.raises(ValueError, match="boundary"):
        validate_release_timing(forged, rows)


def test_processed_release_change_refused(tmp_path):
    _, processed, _ = release_run(tmp_path)
    path = processed / "releases.jsonl"
    path.write_bytes(path.read_bytes().replace(b'"raw":{', b'"raw":{"synthetic_extra":true,', 1))
    with pytest.raises(MetricsError, match="do not match"):
        calculate_metrics(processed, tmp_path / "other")
    assert not (tmp_path / "other").exists()


def test_release_timing_survives_archive_and_mysql_sources(tmp_path, monkeypatch):
    source = tmp_path / "source"
    raw, processed, curated = release_run(source)
    before = (curated / "summary.json").read_bytes()
    calculate_health(curated, curated / "health.json", "baseline-v1")
    archive = build_curated_backup(source, [_selection(curated, "octocat/Hello-World")])
    target = tmp_path / "target"
    restore = _service_with_temp(monkeypatch, tmp_path, target)
    preview = restore.preview(archive.archive)
    assert restore.commit(preview["preview_id"])["status"] == "imported"
    restored = target / "data" / "curated" / curated.parent.name / curated.name
    assert (restored / "summary.json").read_bytes() == before
    summary, rows = read_run(restored)
    assert validate_release_timing(summary, rows)["2026-02"]["latest_release_interval_days"] == 17

    stage = tmp_path / "stage"
    stage.mkdir()
    catalog = prepare_bundle(raw, processed, curated, stage)
    assert "metrics/activity-days.json" in catalog["files"]
    assert (stage / "metrics" / "summary.json").read_bytes() == before
