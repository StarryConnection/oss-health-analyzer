import json
from pathlib import Path
import pytest
from project_health.application.analysis import AnalysisRequestError, preflight_analysis
from project_health.application.jobs import JobStore
from project_health.api.control import AnalysisRequestBody
from project_health.cli import main
from project_health.ingestion import batch, cli

BASE = ("owner/repo", "2026-01-01", "2026-01-31")

def test_modes_and_api_cli(capsys):
    assert "pr_merge_history" not in preflight_analysis(*BASE).to_dict()
    plan = preflight_analysis(*BASE, pr_merge_history=True, issue_history=True)
    assert plan.to_dict()["pr_merge_history"] is True
    for options in ({"pr_merge_history": "true"}, {"pr_merge_history": True, "platform": "gitee"}, {"pr_merge_history": True, "page_resume_v2": True}):
        with pytest.raises(AnalysisRequestError):
            preflight_analysis(*BASE, **options)
    data = {"repositories": [BASE[0]], "since": BASE[1], "until": BASE[2]}
    assert AnalysisRequestBody(**data).to_plan().pr_merge_history is False
    assert AnalysisRequestBody(**data, pr_merge_history=True).to_plan().pr_merge_history is True
    assert main(["analyze", "--repo", BASE[0], "--since", BASE[1], "--until", BASE[2], "--pr-merge-history", "--dry-run", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["plan"]["pr_merge_history"] is True

def test_old_saved_job_and_retry(tmp_path):
    identifiers = iter(["job-old", "job-new", "job-retry"])
    store = JobStore(tmp_path / "jobs", id_factory=lambda: next(identifiers))
    old = store.create(preflight_analysis(*BASE))
    assert store.get(old.job_id).plan.pr_merge_history is False
    store.claim_next()
    store.fail(old.job_id, error_type="error", message="failed")
    original = store.create(preflight_analysis(*BASE, pr_merge_history=True, issue_history=True))
    store.claim_next()
    store.fail(original.job_id, error_type="error", message="failed")
    plan = store.get(store.retry(original.job_id).job_id).plan
    assert plan.pr_merge_history and plan.issue_history

def test_collector_entrypoints(monkeypatch, tmp_path):
    calls = []
    class Client:
        def __init__(self, **kwargs): self.base_url = kwargs["base_url"]
    class Collector:
        def __init__(self, client): pass
        def collect(self, request, **kwargs):
            calls.append(kwargs)
            return tmp_path / "run"
    monkeypatch.setattr(batch, "GitHubClient", Client)
    monkeypatch.setattr(batch, "RepositoryCollector", Collector)
    config = preflight_analysis(*BASE).to_batch_config()
    batch.run_batch_config(config, tmp_path / "default", token="dummy")
    batch.run_batch_config(config, tmp_path / "enabled", token="dummy", issue_history=True, pr_merge_history=True)
    assert calls == [{}, {"issue_history": True, "pr_merge_history": True}]
    monkeypatch.setattr(cli, "load_dotenv", lambda *args, **kwargs: None)
    monkeypatch.setenv("GITHUB_TOKEN", "dummy")
    monkeypatch.setattr(cli, "GitHubClient", Client)
    monkeypatch.setattr(cli, "RepositoryCollector", Collector)
    args = ["--repo", BASE[0], "--since", BASE[1], "--until", BASE[2]]
    assert cli.main(args + ["--pr-merge-history", "--issue-history"]) == 0
    assert calls[-1] == {"issue_history": True, "pr_merge_history": True}
    with pytest.raises(SystemExit):
        cli.main(args + ["--pr-merge-history", "--public-commit-pages"])
