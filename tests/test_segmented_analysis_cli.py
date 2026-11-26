import json
import sys
from hashlib import sha256
from types import ModuleType, SimpleNamespace

import pytest

from project_health import cli
from project_health.application import analysis


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    module = ModuleType("project_health.application.github_segmented_batch")
    module.segmented_plan_id = lambda plan: "a" * 64
    monkeypatch.setitem(sys.modules, module.__name__, module)
    monkeypatch.setattr(cli, "load_dotenv", lambda *a, **k: pytest.fail("dotenv was loaded"))
    reference = b"b" * 40 + b"\t2025-01-15T00:00:00Z\n"
    (tmp_path / "reference.tsv").write_bytes(reference)
    plan_file = tmp_path / "secret-plan.json"
    plan_file.write_text(json.dumps({"schema_version": 1, "repository": "owner/repo", "repository_id": "42",
        "window_start": "2025-01-01T00:00:00Z", "window_end_exclusive": "2025-02-01T00:00:00Z",
        "anchor": "a" * 40, "segment_ends": ["2025-02-01T00:00:00Z"],
        "reference": {"path": "reference.tsv", "sha256": sha256(reference).hexdigest()}}), encoding="utf-8")
    args = ["analyze", "--repo", "owner/repo", "--since", "2025-01-01", "--until", "2025-01-31",
            "--segmented-commits-plan", str(plan_file), "--json"]
    return module, plan_file, args


def test_preflight_restricts_segmented_modes():
    base = ("owner/repo", "2025-01-01", "2025-01-31")
    assert "segmented_plan_id" not in analysis.preflight_analysis(*base).to_dict()
    assert analysis.preflight_analysis(*base, segmented_plan_id="a" * 64).to_dict()["segmented_plan_id"] == "a" * 64
    for options in ({"segmented_plan_id": "A" * 64}, {"segmented_plan_id": "a" * 63},
                    {"segmented_plan_id": "a" * 64, "per_page": 50},
                    {"segmented_plan_id": "a" * 64, "max_pages": 10001},
                    {"segmented_plan_id": "a" * 64, "issue_history": True},
                    {"segmented_plan_id": "a" * 64, "pr_merge_history": True},
                    {"segmented_plan_id": "a" * 64, "page_resume_v2": True},
                    {"segmented_plan_id": "a" * 64, "reuse_source_job_id": "job-1"},
                    {"segmented_plan_id": "a" * 64, "platform": "gitee"}):
        with pytest.raises(analysis.AnalysisRequestError):
            analysis.preflight_analysis(*base, **options)
    with pytest.raises(analysis.AnalysisRequestError):
        analysis.preflight_analysis(["owner/repo", "another/repo"], *base[1:], segmented_plan_id="a" * 64)


def test_dry_run_validates_without_writing_or_disclosing_paths(inputs, tmp_path, capsys):
    _, _, args = inputs
    before = sorted(p.name for p in tmp_path.iterdir())
    assert cli.main(args + ["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert json.loads(out)["plan"]["segmented_plan_id"] == "a" * 64
    assert "secret-plan" not in out and "reference.tsv" not in out
    assert sorted(p.name for p in tmp_path.iterdir()) == before


def test_invalid_plan_does_not_disclose_paths(inputs, capsys):
    _, plan_file, args = inputs
    plan_file.write_text('{"bad": true}', encoding="utf-8")
    assert cli.main(args + ["--dry-run"]) == 2
    text = capsys.readouterr().err
    assert "secret-plan" not in text and "reference.tsv" not in text


def test_direct_passes_validated_plan_without_dotenv(inputs, monkeypatch, capsys):
    _, _, args = inputs
    seen = []
    def execute(plan, *, segmented_plan):
        seen.append((plan, segmented_plan))
        return SimpleNamespace(status="success", to_dict=lambda: {"status": "success"})
    monkeypatch.setattr(cli, "run_analysis", execute)
    assert cli.main(args) == 0
    assert seen[0][0].segmented_plan_id == "a" * 64
    assert seen[0][1].identity["path"] == "owner/repo"


def test_run_analysis_rejects_missing_mismatched_or_token(inputs):
    module, path, _ = inputs
    from project_health.ingestion.collector import CollectionRequest
    from project_health.ingestion.github_segmented_run import load_segmented_plan
    plan = analysis.preflight_analysis("owner/repo", "2025-01-01", "2025-01-31", segmented_plan_id="a" * 64)
    request = CollectionRequest(repo=plan.repositories[0], since=plan.since, until=plan.until)
    segmented = load_segmented_plan(path, request)
    module.collect_github_segmented_batch = lambda *a, **k: pytest.fail("unexpected collection")
    with pytest.raises(analysis.AnalysisRequestError):
        analysis.run_analysis(plan)
    with pytest.raises(analysis.AnalysisRequestError):
        analysis.run_analysis(plan, segmented_plan=segmented, token="secret")
    module.segmented_plan_id = lambda plan: "b" * 64
    with pytest.raises(analysis.AnalysisRequestError):
        analysis.run_analysis(plan, segmented_plan=segmented)


def test_enqueue_saves_plan_before_job(inputs, tmp_path, monkeypatch, capsys):
    module, _, args = inputs
    calls = []
    module.save_segmented_plan = lambda root, plan: calls.append(("save", root, plan)) or "a" * 64
    class Store:
        root = tmp_path / "runtime" / "jobs"
        def create(self, plan):
            calls.append(("create", plan))
            return SimpleNamespace(to_dict=lambda: {"status": "queued", "plan": plan.to_dict()})
    monkeypatch.setattr(cli, "JobStore", Store)
    assert cli.main(args + ["--enqueue"]) == 0
    assert [call[0] for call in calls] == ["save", "create"]
    assert calls[0][1] == Store.root.parent
    assert calls[1][1].segmented_plan_id == "a" * 64
    assert "secret-plan" not in capsys.readouterr().out


def test_segmented_run_forwards_to_existing_pipeline(inputs, tmp_path, monkeypatch):
    module, path, _ = inputs
    from project_health.ingestion.collector import CollectionRequest
    from project_health.ingestion.github_segmented_run import load_segmented_plan
    plan = analysis.preflight_analysis("owner/repo", "2025-01-01", "2025-01-31", segmented_plan_id="a" * 64)
    segmented = load_segmented_plan(path, CollectionRequest(repo=plan.repositories[0], since=plan.since, until=plan.until))
    seen = []
    batch_dir = tmp_path / "batch-1"
    module.collect_github_segmented_batch = lambda p, s, root, **kw: seen.append((p, s, root, kw)) or batch_dir
    monkeypatch.setattr(analysis, "run_batch_pipeline", lambda manifest, **kw: tmp_path / "report.json")
    monkeypatch.setattr(analysis, "_read_object", lambda *args: {})
    monkeypatch.setattr(analysis, "_build_result", lambda *args: "result")
    paths = analysis.AnalysisPaths(raw_root=tmp_path / "raw")
    assert analysis.run_analysis(plan, segmented_plan=segmented, paths=paths) == "result"
    assert seen[0][:3] == (plan, segmented, paths.raw_root)


def test_jobs_run_next_uses_default_segmented_executor(inputs, monkeypatch):
    plan = analysis.preflight_analysis("owner/repo", "2025-01-01", "2025-01-31", segmented_plan_id="a" * 64)
    calls = []
    class Runner:
        def __init__(self, store, executor):
            self.executor = executor
        def _execute_analysis(self, record, cancel_check, stage_callback):
            calls.append((record, cancel_check, stage_callback))
        def run_next(self):
            record = SimpleNamespace(plan=plan, status="success", to_dict=lambda: {"status": "success"})
            self.executor(record, lambda: False, lambda stage: None)
            return record
    monkeypatch.setattr(cli, "JobStore", lambda: object())
    monkeypatch.setattr(cli, "SerialJobRunner", Runner)
    assert cli.main(["jobs", "run-next", "--json"]) == 0
    assert calls[0][0].plan is plan
    assert not calls[0][1]()


def test_segmented_batch_id_conflict_is_specific(inputs, capsys):
    assert cli.main(["analyze", "--batch-id", "batch-1", "--segmented-commits-plan", "secret"]) == 2
    error = capsys.readouterr().err
    assert "--batch-id cannot be combined with --segmented-commits-plan" in error
    assert "secret" not in error


def test_unsupported_mode_rejected_before_reading_plan(inputs, monkeypatch):
    _, _, args = inputs
    from project_health.ingestion import github_segmented_run
    monkeypatch.setattr(github_segmented_run, "load_segmented_plan", lambda *a: pytest.fail("plan read"))
    assert cli.main(args + ["--per-page", "20", "--dry-run"]) == 2
