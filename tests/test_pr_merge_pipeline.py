import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from project_health.application.analysis import AnalysisPaths, preflight_analysis, run_analysis
from project_health.application.curated_import import _validate_metrics_run
from project_health.ingestion import batch
from project_health.ingestion.github_client import GitHubClient
from project_health.storage.monthly_partitions import PartitionError, read_month_payload
from project_health.storage.mysql_monthly_sources import prepare_bundle


def test_pr_merge_history_flows_from_regular_analysis_to_monthly_storage(tmp_path, monkeypatch):
    repo = "owner/repo"
    repo_url = f"https://api.github.com/repos/{repo}"
    old_created_merge = {
        "number": 42, "repository_url": repo_url, "created_at": "2023-12-31T00:00:00Z",
        "pull_request": {"url": f"{repo_url}/pulls/42", "merged_at": "2024-01-01T00:00:00Z"},
    }
    observed = []

    def respond(url, **_):
        parsed = urlsplit(url)
        if url == repo_url:
            return {"id": 12, "full_name": repo, "private": False, "default_branch": "main"}, {}
        if parsed.path == "/search/issues":
            query = parse_qs(parsed.query)["q"][0]
            observed.append(query)
            items = [old_created_merge] if "merged:2024-01-01..2024-01-31" in query else []
            return {"total_count": len(items), "incomplete_results": False, "items": items}, {}
        assert parsed.path in {f"/repos/{repo}/{suffix}" for suffix in ("commits", "issues", "pulls", "contributors", "releases")}
        return [], {}

    client = GitHubClient(token="synthetic")
    monkeypatch.setattr(client, "_request_json", respond)
    monkeypatch.setattr(batch, "GitHubClient", lambda **kwargs: client)
    plan = preflight_analysis(repo, "2024-01-01", "2024-02-29", pr_merge_history=True)
    paths = AnalysisPaths(
        raw_root=tmp_path / "raw", processed_root=tmp_path / "processed", curated_root=tmp_path / "curated",
        reports_root=tmp_path / "reports", projection_root=tmp_path / "monthly",
    )
    result = run_analysis(plan, paths=paths, token="synthetic")
    assert result.status == "success"
    assert len(observed) == 4 and observed[0] == observed[1] and observed[2] == observed[3]
    run = Path("owner__repo") / result.items[0].source_run_id
    raw, processed, curated = (directory / run for directory in (paths.raw_root, paths.processed_root, paths.curated_root))
    summary_path = curated / "summary.json"
    summary, rows = _validate_metrics_run(summary_path.read_bytes(), (curated / "metrics.jsonl").read_bytes(),
        expected_repo=repo, expected_run_id=run.name, expected_repository_dir=run.parent.name)
    assert [row["period"] for row in rows] == ["2024-01", "2024-02"]
    assert [row["pr_merged_count"] for row in rows] == [0, 0]
    period_evidence = summary["pr_merge_history"]["periods"]
    assert [(row["pr_repository_merged_count"], row["pr_repository_merge_mean_days"]) for row in period_evidence] == [(1, 1.0), (0, None)]
    projection, = (paths.projection_root / result.batch_id).glob("*/metrics")
    assert read_month_payload(projection, "2024-01", "metrics")["pr_merge_history"]["periods"] == [period_evidence[0]]

    stage = tmp_path / "stage"
    stage.mkdir()
    prepare_bundle(raw, processed, curated, stage)

    # A summary can be internally consistent and still disagree with the archived input.
    evidence = summary["pr_merge_history"]
    evidence["periods"][0].update(pr_repository_merged_count=2, pr_repository_merge_mean_days=0.5)
    payload = {key: value for key, value in evidence.items() if key != "content_sha256"}
    evidence["content_sha256"] = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    altered_stage = tmp_path / "altered"
    altered_stage.mkdir()
    with pytest.raises(PartitionError, match="PR merge history differs"):
        prepare_bundle(raw, processed, curated, altered_stage)
