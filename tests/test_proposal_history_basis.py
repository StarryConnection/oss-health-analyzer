import hashlib
import json
import math
from copy import deepcopy

import pytest

from project_health.analytics import proposal_history_basis
from project_health.analytics.proposal_ahp import DIMENSIONS
from project_health.analytics.proposal_curated_trend import evaluate_curated_trend, read_curated_trend
from project_health.analytics.proposal_history_basis import build_history_basis, evaluate_trend_with_history
from project_health.analytics.proposal_normalization import fit_historical_metric
from project_health.cli import main
from test_curated_backup import _make_v1_run, _make_v2_run
from test_proposal_commit_activity import RETENTION, commit_activity_run, trend_input
from test_proposal_curated import add_source


def _selection(run, *periods):
    return {"path": str(run), "periods": list(periods)}


def _history(runs, *, cutoff="2025-01"):
    return {"baseline_id": "synthetic-frozen", "baseline_end": cutoff, "runs": runs,
            "dimensions": {name: [{"metric": "commit_count", "reverse": False}] for name in DIMENSIONS}}


def _trend(start="2025-02", end="2025-02"):
    return {"start_period": start, "end_period": end, "allow_imputed": True,
            "stable_threshold": 2, "fast_decline_threshold": 5}


def _legacy_run(root, repo, *, run_id="run-001", january=1):
    run = _make_v1_run(root, repo=repo, run_id=run_id)
    add_source(run)
    metrics = run / "metrics.jsonl"
    rows = [json.loads(line) for line in metrics.read_text(encoding="utf-8").splitlines()]
    rows[0]["commit_count"] = january
    metrics.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    summary = run / "summary.json"
    data = json.loads(summary.read_bytes())
    data["totals"]["commit_count"] = sum(row["commit_count"] for row in rows)
    data["generated_at"] = "2025-03-01T00:00:00Z"
    summary.write_text(json.dumps(data), encoding="utf-8")
    return run


def test_historical_percentiles_stay_percentiles_even_with_five_selected_projects(tmp_path):
    runs = [_legacy_run(tmp_path, f"example/r{value}", january=value) for value in range(1, 6)]
    config = _history([_selection(run, "2025-01") for run in runs])
    summary_paths = [run / "summary.json" for run in runs]
    snapshots = {path: path.read_bytes() for path in summary_paths}
    basis = build_history_basis(config)
    reversed_order = {**config, "runs": config["runs"][::-1]}
    assert build_history_basis(reversed_order) == basis
    bounds = basis["dimensions"]["DA"][0]
    assert (bounds["iqr_lower"], bounds["iqr_upper"]) == (-1, 7)
    assert bounds["reference_min"] == pytest.approx(math.log(2) + 0.2 * (math.log(3) - math.log(2)))
    assert bounds["reference_max"] == pytest.approx(math.log(5) + 0.8 * (math.log(6) - math.log(5)))
    assert basis["metric_evidence"]["commit_count"]["sample_count"] == 5
    assert basis["commit_time_basis"] == "authored_with_committer_fallback"
    assert [item["periods"][0]["observations"]["commit_count"]["original"] for item in basis["sources"]] == list(range(1, 6))
    assert all(item["period_coverage"][0]["status"] == "full" for item in basis["sources"])
    assert all(item["recorded_by_cutoff"] is False for item in basis["sources"])
    assert all(path.read_bytes() == data for path, data in snapshots.items())
    assert basis["sources"][0]["summary_sha256"] == hashlib.sha256(snapshots[summary_paths[0]]).hexdigest()


def test_replay_produces_the_scoring_result_and_keeps_historical_imputation(tmp_path):
    _, _, run = commit_activity_run(tmp_path)
    config = _history([_selection(run, "2026-02", "2026-01")], cutoff="2026-02")
    config["dimensions"]["CA"] = [{"metric": RETENTION, "reverse": False}]
    basis = build_history_basis(config)
    evidence = basis["metric_evidence"][RETENTION]
    assert evidence["missing_filled_zero_count"] == 1 and evidence["count_metric"] is False
    jan = basis["sources"][0]["periods"][0]["observations"][RETENTION]
    assert (jan["original"], jan["quality"], jan["filled"]) == (None, "missing_filled_zero", 0.0)
    assert basis["dimensions"]["CA"][0]["reference_max"] == pytest.approx(0.475)
    scored = evaluate_trend_with_history(run, _trend("2026-03", "2026-04"), config, basis["sha256"])
    assert scored["historical_basis"] == basis
    assert [row["period"] for row in scored["months"]] == ["2026-03", "2026-04"]
    assert scored["months"][0]["metrics"]["CA"][0]["normalization"]["original"] == 0
    assert scored["months"][1]["metrics"]["CA"][0]["normalization"]["quality"] == "missing_filled_zero"
    assert scored["months"][1]["score"] is not None
    assert [row["period"] for row in evaluate_curated_trend(run, trend_input())["months"]] == [
        "2026-01", "2026-02", "2026-03", "2026-04",
    ]


def test_refuses_repeat_repo_month_leakage_and_incomplete_coverage(tmp_path):
    first = _legacy_run(tmp_path, "example/project")
    second = _legacy_run(tmp_path, "example/project", run_id="another-run")
    config = _history([_selection(first, "2025-01"), _selection(second, "2025-01")])
    with pytest.raises(ValueError, match="same repository and month"):
        build_history_basis(config)
    with pytest.raises(ValueError, match="exceeds the baseline cutoff"):
        build_history_basis(_history([_selection(first, "2025-01", "2025-02")]))
    with pytest.raises(ValueError, match="full validated coverage"):
        build_history_basis(_history([_selection(first, "2025-03")], cutoff="2025-03"))
    cohort = _history([_selection(first, "2025-01", "2025-02")], cutoff="2025-02")
    cohort["dimensions"]["IM"] = [{"metric": "issue_cohort_close_rate", "reverse": False}]
    with pytest.raises(ValueError, match="Issue follow-up"):
        build_history_basis(cohort)


def test_refuses_changed_basis_and_source_change_during_scoring(tmp_path, monkeypatch):
    run = _legacy_run(tmp_path, "example/project", january=2)
    config = _history([_selection(run, "2025-01", "2025-02")], cutoff="2025-02")
    basis = build_history_basis(config)
    with pytest.raises(ValueError, match="must end before"):
        evaluate_trend_with_history(run, _trend(), config, basis["sha256"])
    with pytest.raises(ValueError, match="digest mismatch"):
        evaluate_trend_with_history(run, _trend("2025-03", "2025-03"), config, "0" * 64)

    _, _, activity = commit_activity_run(tmp_path / "synthetic-new")
    capture = _history([_selection(activity, "2026-01", "2026-02")], cutoff="2026-02")
    captured = build_history_basis(capture)

    def mutate_source(*args):
        result = read_curated_trend(*args)
        source = activity / "summary.json"
        source.write_bytes(source.read_bytes() + b" ")
        return result

    monkeypatch.setattr(proposal_history_basis, "read_curated_trend", mutate_source)
    with pytest.raises(ValueError, match="source changed"):
        evaluate_trend_with_history(activity, _trend("2026-03", "2026-04"), capture, captured["sha256"])


def test_commit_time_basis_is_compared_for_history_and_scored_run(tmp_path):
    legacy = _legacy_run(tmp_path, "example/project", january=2)
    platform, _ = _make_v2_run(tmp_path, platform="gitee", instance_url="https://gitee.com", remote_id=42)
    path = platform / "summary.json"
    summary = json.loads(path.read_bytes())
    summary["source"]["commit_time_basis"] = "committed_at"
    summary["source"]["resources"]["commits"]["collection"]["time_field"] = "commit.committer.date"
    path.write_text(json.dumps(summary), encoding="utf-8")
    history = _history([_selection(legacy, "2025-01"), _selection(platform, "2025-01")])
    with pytest.raises(ValueError, match="historical time basis mismatch"):
        build_history_basis(history)
    history = _history([_selection(legacy, "2025-01"), _selection(_legacy_run(tmp_path, "example/other"), "2025-01")])
    basis = build_history_basis(history)
    with pytest.raises(ValueError, match="scored and historical commit time basis mismatch"):
        evaluate_trend_with_history(platform, _trend(), history, basis["sha256"])


def test_contributor_history_checks_single_run_commit_time_basis(tmp_path):
    legacy = _legacy_run(tmp_path, "example/project", january=2)
    other = _legacy_run(tmp_path, "example/other")
    platform, _ = _make_v2_run(tmp_path, platform="gitee", instance_url="https://gitee.com", remote_id=42)
    path = platform / "summary.json"
    summary = json.loads(path.read_bytes())
    summary["source"]["commit_time_basis"] = "committed_at"
    summary["source"]["resources"]["commits"]["collection"]["time_field"] = "commit.committer.date"
    path.write_text(json.dumps(summary), encoding="utf-8")
    history = _history([_selection(legacy, "2025-01"), _selection(other, "2025-01")])
    for items in history["dimensions"].values():
        items[0]["metric"] = "active_contributor_count"
    basis = build_history_basis(history)
    result = evaluate_trend_with_history(legacy, _trend(), history, basis["sha256"])
    assert "contributor_commit_time_basis" not in result["source"]

    with pytest.raises(ValueError, match="scored and historical contributor commit time basis mismatch"):
        evaluate_trend_with_history(platform, _trend(), history, basis["sha256"])
    history["runs"][1] = _selection(platform, "2025-01")
    with pytest.raises(ValueError, match="historical contributor commit time basis mismatch"):
        build_history_basis(history)


def test_constant_or_negative_calibration_preserves_quality():
    parameters, observations = fit_historical_metric([None, -1, 0], count_metric=False)
    assert parameters["reference_min"] == parameters["reference_max"] == 0
    assert [row["quality"] for row in observations] == ["missing_filled_zero", "negative_filled_zero", "observed"]


def test_cli_exports_a_basis_and_replays_the_pinned_digest(tmp_path, capsys):
    _, _, run = commit_activity_run(tmp_path)
    data = _history([_selection(run, "2026-01", "2026-02")], cutoff="2026-02")
    history = tmp_path / "history.json"
    score = tmp_path / "score.json"
    history.write_text(json.dumps(data), encoding="utf-8")
    score.write_text(json.dumps(_trend("2026-03", "2026-04")), encoding="utf-8")
    assert main(["proposal-history-basis", "--config", str(history)]) == 0
    basis = json.loads(capsys.readouterr().out)
    args = ["proposal-curated-trend", "--run", str(run), "--config", str(score), "--history-config", str(history),
            "--history-sha256", basis["sha256"]]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["historical_basis"]["sha256"] == basis["sha256"]
    changed = deepcopy(data)
    changed["baseline_id"] = "different"
    history.write_text(json.dumps(changed), encoding="utf-8")
    assert main(args) == 1
    failed = capsys.readouterr()
    assert not failed.out and "basis digest" in failed.err and str(tmp_path) not in failed.err
