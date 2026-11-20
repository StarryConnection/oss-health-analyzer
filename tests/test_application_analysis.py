from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from project_health import pipeline as pipeline_module
from project_health.application import (
    AnalysisPaths,
    AnalysisRequestError,
    normalize_repository,
    preflight_analysis,
    run_analysis,
    run_existing_batch,
)
from project_health.ingestion import batch as batch_module
from project_health.ingestion.batch import BatchCollectionError


class FakeClient:
    def __init__(self, *, base_url: str, token: str | None) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token


class FakeCollector:
    counter = 0

    def __init__(self, client: FakeClient) -> None:
        self.client = client

    def collect(self, request: Any) -> Path:
        self.__class__.counter += 1
        run_dir = (
            request.output_dir
            / f"{request.owner}__{request.repository_name}"
            / f"run-{self.__class__.counter:03d}"
        )
        run_dir.mkdir(parents=True)
        return run_dir


def patch_successful_analysis(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeCollector.counter = 0
    monkeypatch.setenv("GITHUB_TOKEN", "unit-test-token")
    monkeypatch.setattr(batch_module, "GitHubClient", FakeClient)
    monkeypatch.setattr(batch_module, "RepositoryCollector", FakeCollector)

    def fake_process(input_dir: Path, output_root: Path) -> Path:
        destination = Path(output_root) / input_dir.parent.name / input_dir.name
        destination.mkdir(parents=True)
        return destination

    def fake_metrics(input_dir: Path, output_root: Path) -> Path:
        destination = Path(output_root) / input_dir.parent.name / input_dir.name
        destination.mkdir(parents=True)
        repo = input_dir.parent.name.replace("__", "/", 1)
        summary = {
            "schema_version": 1,
            "repo": repo,
            "source_run_id": input_dir.name,
            "period_start": "2026-01-01T00:00:00Z",
            "period_end": "2026-03-01T00:00:00Z",
            "period_count": 2,
            "totals": {"commit_count": 4},
            "snapshot": {"contributor_count": 2},
        }
        (destination / "summary.json").write_text(
            json.dumps(summary), encoding="utf-8"
        )
        return destination

    def fake_health(
        input_dir: Path,
        output_file: Path,
        model_name: str,
        config_file: Path | None = None,
    ) -> Path:
        repo = input_dir.parent.name.replace("__", "/", 1)
        score = 70.0 if model_name == "baseline-v1" else 72.0
        document = {
            "schema_version": 1,
            "repo": repo,
            "source_run_id": input_dir.name,
            "model": {"name": model_name},
            "overall_score": score,
            "overall_level": "stable",
            "latest_score": score + 1,
            "latest_period": "2026-02",
            "period_count": 2,
            "scored_period_count": 2,
            "trend": {"direction": "up"},
        }
        if model_name == "candidate-v1":
            document.update(provisional=True, candidate={"status": "candidate", "calibration_status": "unvalidated"})
        output_file.write_text(json.dumps(document), encoding="utf-8")
        return output_file

    monkeypatch.setattr(pipeline_module, "process_run", fake_process)
    monkeypatch.setattr(pipeline_module, "calculate_metrics", fake_metrics)
    monkeypatch.setattr(pipeline_module, "calculate_health", fake_health)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("fastapi/fastapi", "fastapi/fastapi"),
        (" fastapi/fastapi ", "fastapi/fastapi"),
        ("https://github.com/fastapi/fastapi", "fastapi/fastapi"),
        ("https://github.com/fastapi/fastapi/", "fastapi/fastapi"),
        ("https://github.com/fastapi/fastapi.git", "fastapi/fastapi"),
    ],
)
def test_normalize_repository_accepts_supported_inputs(value: str, expected: str) -> None:
    assert normalize_repository(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "",
        "fastapi",
        "https://example.com/fastapi/fastapi",
        "http://github.com/fastapi/fastapi",
        "https://user@github.com/fastapi/fastapi",
        "https://github.com:443/fastapi/fastapi",
        "https://github.com/fastapi/fastapi/issues",
        "https://github.com/fastapi/fastapi?tab=readme",
        "https://github.com:invalid/fastapi/fastapi",
        "https://[invalid/fastapi/fastapi",
        "https://github.com:/fastapi/fastapi",
    ],
)
def test_normalize_repository_rejects_unsafe_or_ambiguous_inputs(value: str) -> None:
    with pytest.raises(AnalysisRequestError):
        normalize_repository(value)


def test_preflight_is_side_effect_free_and_preserves_order(tmp_path: Path) -> None:
    plan = preflight_analysis(
        ["https://github.com/zeta/project", "alpha/project"],
        "2026-01-01",
        "2026-02-28",
        per_page=50,
        max_pages=20,
    )

    assert plan.repositories == ("zeta/project", "alpha/project")
    assert plan.to_dict() == {
        "repositories": ["zeta/project", "alpha/project"],
        "repository_count": 2,
        "since": "2026-01-01",
        "until": "2026-02-28",
        "per_page": 50,
        "max_pages": 20,
    }
    assert list(tmp_path.iterdir()) == []


def test_preflight_rejects_duplicates_after_url_normalization() -> None:
    with pytest.raises(AnalysisRequestError, match="duplicate repository"):
        preflight_analysis(
            ["fastapi/fastapi", "https://github.com/FASTAPI/FASTAPI"],
            "2026-01-01",
            "2026-01-31",
        )


def test_missing_token_fails_before_client_or_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = preflight_analysis("fastapi/fastapi", "2026-01-01", "2026-01-31")
    paths = AnalysisPaths(
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
        curated_root=tmp_path / "curated",
        reports_root=tmp_path / "reports",
    )

    def fail_if_constructed(**_: Any) -> None:
        raise AssertionError("client must not be constructed")

    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(batch_module, "GitHubClient", fail_if_constructed)

    with pytest.raises(BatchCollectionError, match="GITHUB_TOKEN is not configured"):
        run_analysis(plan, paths=paths)

    assert not paths.raw_root.exists()
    assert not paths.processed_root.exists()
    assert not paths.curated_root.exists()
    assert not paths.reports_root.exists()


def test_analysis_service_runs_existing_batch_and_pipeline_without_public_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_successful_analysis(monkeypatch)
    plan = preflight_analysis("https://github.com/fastapi/fastapi", "2026-01-01", "2026-02-28")
    paths = AnalysisPaths(
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
        curated_root=tmp_path / "curated",
        reports_root=tmp_path / "reports",
    )

    result = run_analysis(plan, paths=paths)
    public_result = result.to_dict()
    serialized = json.dumps(public_result)

    assert result.status == "success"
    assert result.collection_status == "success"
    assert result.repository_count == 1
    assert result.success_count == 1
    assert result.failure_count == 0
    assert result.report_id == result.batch_id
    assert public_result["items"][0]["repo"] == "fastapi/fastapi"
    assert public_result["items"][0]["source_run_id"] == "run-001"
    assert public_result["items"][0]["stages"] == {
        "processing": "success",
        "metrics": "success",
        "baseline-v1": "success",
        "calibrated-v1": "success",
        "candidate-v1": "success",
    }
    assert str(tmp_path) not in serialized
    assert "unit-test-token" not in serialized
    assert (paths.reports_root / f"{result.batch_id}.json").is_file()
    assert (paths.curated_root / "fastapi__fastapi" / "run-001" / "health.json").is_file()


def test_repeated_analysis_creates_new_batch_run_and_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_successful_analysis(monkeypatch)
    plan = preflight_analysis("fastapi/fastapi", "2026-01-01", "2026-02-28")
    paths = AnalysisPaths(
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
        curated_root=tmp_path / "curated",
        reports_root=tmp_path / "reports",
    )

    first = run_analysis(plan, paths=paths)
    second = run_analysis(plan, paths=paths)

    assert first.batch_id != second.batch_id
    assert first.items[0].source_run_id == "run-001"
    assert second.items[0].source_run_id == "run-002"
    assert len(list((paths.raw_root / "batches").glob("*/manifest.json"))) == 2
    assert len(list(paths.reports_root.glob("*.json"))) == 2
    assert (paths.curated_root / "fastapi__fastapi" / "run-001").is_dir()
    assert (paths.curated_root / "fastapi__fastapi" / "run-002").is_dir()


def test_existing_local_batch_runs_without_token_or_github_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_successful_analysis(monkeypatch)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    def fail_if_constructed(**_: Any) -> None:
        raise AssertionError("local batch analysis must not construct a GitHub client")

    monkeypatch.setattr(batch_module, "GitHubClient", fail_if_constructed)
    paths = AnalysisPaths(
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
        curated_root=tmp_path / "curated",
        reports_root=tmp_path / "reports",
    )
    run_dir = paths.raw_root / "fastapi__fastapi" / "local-001"
    run_dir.mkdir(parents=True)
    batch_dir = paths.raw_root / "batches" / "batch-local"
    batch_dir.mkdir(parents=True)
    manifest = {
        "schema_version": 1,
        "batch_id": "batch-local",
        "status": "success",
        "items": [
            {
                "repo": "fastapi/fastapi",
                "status": "success",
                "run_id": "local-001",
                "run_directory": "fastapi__fastapi/local-001",
            }
        ],
    }
    (batch_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    result = run_existing_batch("batch-local", paths=paths)

    assert result.status == "success"
    assert result.batch_id == "batch-local"
    assert result.items[0].source_run_id == "local-001"
    assert (paths.curated_root / "fastapi__fastapi" / "local-001").is_dir()


@pytest.mark.parametrize("batch_id", ["", "../escape", "batch/path", "C:drive"])
def test_existing_local_batch_rejects_unsafe_identity(
    tmp_path: Path, batch_id: str
) -> None:
    with pytest.raises(AnalysisRequestError, match="batch_id is invalid"):
        run_existing_batch(
            batch_id,
            paths=AnalysisPaths(raw_root=tmp_path / "raw"),
        )


def test_issue_history_requires_explicit_supported_mode() -> None:
    base = ("owner/repo", "2026-01-01", "2026-01-31")
    assert "issue_history" not in preflight_analysis(*base).to_dict()
    assert preflight_analysis(*base, issue_history=True).to_dict()["issue_history"] is True
    for options in ({"issue_history": "true"}, {"issue_history": True, "platform": "gitee"},
                    {"issue_history": True, "page_resume_v2": True}):
        with pytest.raises(AnalysisRequestError):
            preflight_analysis(*base, **options)


def test_batch_passes_issue_history_only_when_requested(monkeypatch, tmp_path: Path) -> None:
    calls = []
    class Collector:
        def __init__(self, client):
            pass
        def collect(self, request, **kwargs):
            calls.append(kwargs)
            return request.output_dir / "run"
    monkeypatch.setattr(batch_module, "GitHubClient", FakeClient)
    monkeypatch.setattr(batch_module, "RepositoryCollector", Collector)
    config = preflight_analysis("owner/repo", "2026-01-01", "2026-01-31").to_batch_config()
    batch_module.run_batch_config(config, tmp_path / "default", token="test")
    batch_module.run_batch_config(config, tmp_path / "enabled", token="test", issue_history=True)
    assert calls == [{}, {"issue_history": True}]


def test_issue_history_api_and_cli_dry_run(capsys) -> None:
    from project_health.api.control import AnalysisRequestBody
    from project_health.cli import main
    payload = {"repositories": ["owner/repo"], "since": "2026-01-01", "until": "2026-01-31"}
    assert AnalysisRequestBody(**payload).to_plan().issue_history is False
    assert AnalysisRequestBody(**payload, issue_history=True).to_plan().issue_history is True
    assert main(["analyze", "--repo", "owner/repo", "--since", "2026-01-01", "--until", "2026-01-31", "--issue-history", "--dry-run", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["plan"]["issue_history"] is True
