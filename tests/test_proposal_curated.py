import hashlib
import json
from pathlib import Path

import pytest

from project_health.analytics.proposal_cli import evaluate_batch
from project_health.analytics.proposal_curated import ProposalCuratedError, build_proposal_batch
from test_curated_backup import _make_v1_run, _make_v2_run
from test_curated_import import _source_metadata


def selections():
    return {name: {"metric": metric, "reverse": reverse,
                   "historical_values": [0.0, 2.0], "historical_baseline_id": "explicit-synthetic"}
            for name, metric, reverse in [("DA", "commit_count", False), ("IM", "issue_closed_median_days", True),
                                          ("PR", "pr_merge_rate", False), ("CA", "active_contributor_count", False),
                                          ("RM", "release_count", False)]}


def build(runs, **kwargs):
    return build_proposal_batch(runs, period=kwargs.get("period", "2025-01"), batch_id="synthetic",
                                dimensions=kwargs.get("dimensions", selections()), allow_imputed=False)


def add_source(run):
    path = run / "summary.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["source"] = _source_metadata()
    path.write_text(json.dumps(data), encoding="utf-8")


def test_valid_read_only_batch_and_cli_contract(tmp_path: Path):
    a = _make_v1_run(tmp_path, repo="example/a")
    b = _make_v1_run(tmp_path, repo="example/b")
    for run in (a, b):
        add_source(run)
    before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for run in (a, b) for p in run.iterdir() if p.is_file()}
    result = build({"a": a, "b": b})
    assert result["batch"]["dimensions"]["IM"]["observations"]["a"] is None
    assert result["batch"]["dimensions"]["DA"]["observations"]["a"] == 1
    assert result["metric_selections"]["PR"]["unit"] == "ratio"
    assert result["sources"]["a"]["period_coverage"]["status"] == "full"
    scored = evaluate_batch(result["batch"])
    assert scored["projects"]["a"]["score"] is None
    assert before == {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for run in (a, b) for p in run.iterdir() if p.is_file()}


def test_contributor_comparison_requires_matching_commit_time(tmp_path):
    legacy = _make_v1_run(tmp_path, repo="example/a")
    add_source(legacy)
    platform, _ = _make_v2_run(tmp_path, platform="gitee", instance_url="https://gitee.com", remote_id=123)
    dimensions = selections()
    dimensions["DA"]["metric"] = "issue_opened_count"
    runs = {"legacy": legacy, "platform": platform}
    result = build(runs, dimensions=dimensions)
    assert all("commit_time_basis" not in source for source in result["sources"].values())

    path = platform / "summary.json"
    summary = json.loads(path.read_bytes())
    summary["source"]["commit_time_basis"] = "committed_at"
    summary["source"]["resources"]["commits"]["collection"]["time_field"] = "commit.committer.date"
    path.write_text(json.dumps(summary), encoding="utf-8")
    with pytest.raises(ProposalCuratedError, match="commit time basis mismatch"):
        build(runs, dimensions=dimensions)


def test_unknown_partial_and_missing_month_blocked(tmp_path: Path):
    run = _make_v1_run(tmp_path)
    with pytest.raises(ValueError, match="coverage"):
        build({"p": run})
    add_source(run)
    with pytest.raises(ValueError, match="coverage"):
        build({"p": run}, period="2025-04")
    path = run / "summary.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    summary["source"]["requested_window"]["start"] = "2025-01-02T00:00:00Z"
    path.write_text(json.dumps(summary), encoding="utf-8")
    with pytest.raises(ValueError, match="coverage"):
        build({"p": run})


def test_partial_collection_blocks_v2(tmp_path: Path):
    run, _ = _make_v2_run(tmp_path, platform="gitee", instance_url="https://gitee.com", remote_id=123)
    path = run / "summary.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    summary["source"]["resources"]["issues"]["collection"].update(status="incomplete", end_reached=False, reason="pagination_limit")
    path.write_text(json.dumps(summary), encoding="utf-8")
    metrics = run / "metrics.jsonl"
    rows = [json.loads(line) for line in metrics.read_text(encoding="utf-8").splitlines()]
    for row in rows:
        for key in ("issue_opened_count", "issue_closed_count", "issue_closed_duration_sample_count", "issue_closed_median_days", "active_contributor_count"):
            row[key] = None
    metrics.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    with pytest.raises(ValueError, match="coverage"):
        build({"p": run})


def test_identity_corruption_and_selection_rejected(tmp_path: Path):
    run = _make_v1_run(tmp_path)
    add_source(run)
    with pytest.raises(ValueError, match="duplicate"):
        build({"a": run, "b": run})
    bad = selections()
    bad["DA"]["metric"] = "made_up"
    with pytest.raises(ValueError, match="metric"):
        build({"a": run}, dimensions=bad)
    path = run / "metrics.jsonl"
    path.write_text("{broken\n", encoding="utf-8")
    with pytest.raises(ProposalCuratedError, match="source is unavailable or invalid") as exc:
        build({"a": run})
    assert exc.value.__cause__ is not None



def test_run_identity_mismatch_rejected(tmp_path: Path):
    from project_health.api.curated import CuratedDataError
    run = _make_v1_run(tmp_path)
    add_source(run)
    path = run / "summary.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    summary["source_run_id"] = "other-run"
    path.write_text(json.dumps(summary), encoding="utf-8")
    with pytest.raises(ProposalCuratedError, match="source is unavailable or invalid") as exc:
        build({"p": run})
    assert isinstance(exc.value.__cause__, CuratedDataError)


@pytest.mark.parametrize("legacy_first", [True, False])
def test_cross_version_same_path_refuses_unverifiable_identity(tmp_path: Path, legacy_first: bool):
    legacy = _make_v1_run(tmp_path, repo="acme/same-name")
    add_source(legacy)
    platform, _ = _make_v2_run(tmp_path, platform="gitee", instance_url="https://gitee.com", remote_id=123)
    pairs = [("legacy", legacy), ("platform", platform)]
    if not legacy_first:
        pairs.reverse()
    with pytest.raises(ValueError, match="identity cannot be established"):
        build(dict(pairs))


def test_same_path_distinct_verified_platform_or_instance_remains_distinct(tmp_path: Path):
    a, _ = _make_v2_run(tmp_path, platform="gitee", instance_url="https://gitee.com", remote_id=123)
    b, _ = _make_v2_run(tmp_path, platform="gitlab", instance_url="https://gitlab.com", remote_id=123)
    c, _ = _make_v2_run(tmp_path / "other-instance", platform="gitlab", instance_url="https://gitlab.example", remote_id=123)
    result = build({"a": a, "b": b, "c": c})
    assert set(result["sources"]) == {"a", "b", "c"}
    assert any("Historical renames" in item for item in result["limitations"])



@pytest.mark.parametrize("failure", [OSError, RuntimeError, ValueError])
def test_read_failure_is_chained_but_public_message_is_safe(tmp_path: Path, monkeypatch, failure):
    import project_health.analytics.proposal_curated as bridge
    secret = "PRIVATE_PATH_AND_TOKEN"
    def fail(*args, **kwargs):
        raise failure(secret)
    monkeypatch.setattr(bridge, "_read_source_file", fail)
    with pytest.raises(ProposalCuratedError) as error:
        build({"p": tmp_path})
    assert secret not in str(error.value)
    assert isinstance(error.value.__cause__, failure)
    assert secret in str(error.value.__cause__)


def test_missing_source_and_coverage_errors_do_not_echo_user_values(tmp_path: Path):
    with pytest.raises(ProposalCuratedError) as error:
        build({"TOKEN_IN_PROJECT": tmp_path / "PRIVATE_PATH"})
    assert "PRIVATE_PATH" not in str(error.value)
    run = _make_v1_run(tmp_path)
    with pytest.raises(ProposalCuratedError, match="coverage") as error:
        build({"TOKEN_IN_PROJECT": run})
    assert "TOKEN_IN_PROJECT" not in str(error.value)


def test_symlink_run_rejected(tmp_path: Path):
    run = _make_v1_run(tmp_path)
    link = tmp_path / "link"
    try:
        link.symlink_to(run, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(ProposalCuratedError, match="source is unavailable or invalid"):
        build({"p": link})


@pytest.mark.parametrize("changed", ["summary.json", "metrics.jsonl"])
def test_source_change_between_reads_rejected(tmp_path: Path, monkeypatch, changed: str):
    import project_health.analytics.proposal_curated as bridge
    run = _make_v1_run(tmp_path)
    add_source(run)
    original_read = bridge._read_source_file
    calls = 0
    def mutate_before_recheck(path):
        nonlocal calls
        calls += 1
        if calls == 3:
            target = run / changed
            target.write_bytes(target.read_bytes() + b" ")
        return original_read(path)
    monkeypatch.setattr(bridge, "_read_source_file", mutate_before_recheck)
    with pytest.raises(ProposalCuratedError, match="source changed") as error:
        build({"secret-project": run})
    assert str(run) not in str(error.value)
    assert "secret-project" not in str(error.value)


@pytest.mark.parametrize("metric", ["days_since_latest_release", "latest_release_interval_days"])
def test_release_timing_absent_is_unknown_for_legacy_run(tmp_path: Path, metric: str):
    run = _make_v1_run(tmp_path)
    add_source(run)
    dimensions = selections()
    dimensions["RM"]["metric"] = metric
    result = build({"p": run}, dimensions=dimensions)
    assert result["metric_selections"]["RM"]["unit"] == "days"
    assert result["batch"]["dimensions"]["RM"]["count_metric"] is False
    assert result["batch"]["dimensions"]["RM"]["observations"]["p"] is None
    assert result["sources"]["p"]["release_timing"] is None
    assert "release_timing" not in build({"p": run})["sources"]["p"]
