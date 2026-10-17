from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from project_health import pipeline as pipeline_module
from project_health import pipeline_cli as pipeline_cli_module
from project_health.pipeline import PipelineError, run_batch_pipeline
from project_health.pipeline_cli import main as pipeline_cli_main


def write_manifest(
    path: Path,
    *,
    items: list[dict[str, Any]] | None = None,
    status: str = "success",
    batch_id: str = "batch-001",
) -> Path:
    if items is None:
        items = [success_item("alpha/project", "run-001")]
    payload = {
        "schema_version": 1,
        "batch_id": batch_id,
        "status": status,
        "items": items,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def success_item(repo: str, run_id: str) -> dict[str, Any]:
    return {
        "repo": repo,
        "status": "success",
        "run_id": run_id,
        "run_directory": f"{repo.replace('/', '__', 1)}/{run_id}",
    }


def failed_item(repo: str) -> dict[str, Any]:
    return {
        "repo": repo,
        "status": "failed",
        "error_type": "GitHubApiError",
        "error": "source collection failed",
    }


def repo_from_directory(path: Path) -> str:
    return path.parent.name.replace("__", "/", 1)


def patch_successful_stages(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    calls: list[tuple[str, str]],
    *,
    fail_stage: tuple[str, str] | None = None,
    scores: dict[str, tuple[float, float]] | None = None,
) -> None:
    scores = scores or {}

    def should_fail(stage: str, repo: str) -> None:
        if fail_stage == (stage, repo):
            raise RuntimeError(f"{stage} failed for {repo}")

    def fake_process(input_dir: Path, output_root: Path) -> Path:
        repo = repo_from_directory(input_dir)
        calls.append(("processing", repo))
        should_fail("processing", repo)
        destination = Path(output_root) / input_dir.parent.name / input_dir.name
        destination.mkdir(parents=True, exist_ok=True)
        return destination

    def fake_metrics(input_dir: Path, output_root: Path) -> Path:
        repo = repo_from_directory(input_dir)
        calls.append(("metrics", repo))
        should_fail("metrics", repo)
        destination = Path(output_root) / input_dir.parent.name / input_dir.name
        destination.mkdir(parents=True, exist_ok=True)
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
        repo = repo_from_directory(input_dir)
        calls.append((model_name, repo))
        should_fail(model_name, repo)
        baseline_score, calibrated_score = scores.get(repo, (70.0, 72.0))
        score = baseline_score if model_name == "baseline-v1" else calibrated_score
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
        output_file.parent.mkdir(parents=True, exist_ok=True)
        output_file.write_text(json.dumps(document), encoding="utf-8")
        return output_file

    monkeypatch.setattr(pipeline_module, "process_run", fake_process)
    monkeypatch.setattr(pipeline_module, "calculate_metrics", fake_metrics)
    monkeypatch.setattr(pipeline_module, "calculate_health", fake_health)


def test_successful_pipeline_runs_in_manifest_order_and_builds_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, str]] = []
    patch_successful_stages(
        monkeypatch,
        tmp_path,
        calls,
        scores={"alpha/project": (70.0, 72.0), "beta/project": (90.0, 88.0)},
    )
    manifest = write_manifest(
        tmp_path / "raw" / "batches" / "batch-001" / "manifest.json",
        items=[success_item("alpha/project", "run-001"), success_item("beta/project", "run-002")],
    )
    report_file = tmp_path / "reports" / "batch.json"

    report_path = run_batch_pipeline(
        manifest,
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
        curated_root=tmp_path / "curated",
        report_file=report_file,
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))

    assert report_path == report_file
    assert report["status"] == "success"
    assert report["repository_count"] == 2
    assert report["success_count"] == 2
    assert report["failure_count"] == 0
    assert calls == [
        ("processing", "alpha/project"),
        ("metrics", "alpha/project"),
        ("baseline-v1", "alpha/project"),
        ("calibrated-v1", "alpha/project"),
        ("candidate-v1", "alpha/project"),
        ("processing", "beta/project"),
        ("metrics", "beta/project"),
        ("baseline-v1", "beta/project"),
        ("calibrated-v1", "beta/project"),
        ("candidate-v1", "beta/project"),
    ]
    assert report["comparison"]["models"][0]["ranking"][0]["repo"] == "beta/project"
    assert report["comparison"]["score_deltas"] == [
        {
            "repo": "alpha/project",
            "source_run_id": "run-001",
            "baseline_score": 70.0,
            "calibrated_score": 72.0,
            "delta": 2.0,
        },
        {
            "repo": "beta/project",
            "source_run_id": "run-002",
            "baseline_score": 90.0,
            "calibrated_score": 88.0,
            "delta": -2.0,
        },
    ]


def test_source_failures_are_preserved_and_success_items_continue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, str]] = []
    patch_successful_stages(monkeypatch, tmp_path, calls)
    manifest = write_manifest(
        tmp_path / "raw" / "batches" / "batch-001" / "manifest.json",
        status="failed",
        items=[failed_item("failed/project"), success_item("ok/project", "run-002")],
    )

    report_file = run_batch_pipeline(
        manifest,
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
        curated_root=tmp_path / "curated",
        report_file=tmp_path / "reports" / "batch.json",
    )
    report = json.loads(report_file.read_text(encoding="utf-8"))

    assert report["status"] == "failed"
    assert report["input_status"] == "failed"
    assert report["success_count"] == 1
    assert report["failure_count"] == 1
    assert report["items"][0]["source_status"] == "failed"
    assert report["items"][0]["stages"]["source"] == "failed"
    assert report["comparison"]["score_deltas"][0] == {
        "repo": "failed/project",
        "source_run_id": None,
        "baseline_score": None,
        "calibrated_score": None,
        "delta": None,
    }
    assert calls == [
        ("processing", "ok/project"),
        ("metrics", "ok/project"),
        ("baseline-v1", "ok/project"),
        ("calibrated-v1", "ok/project"),
        ("candidate-v1", "ok/project"),
    ]


@pytest.mark.parametrize(
    "failed_stage",
    ["processing", "metrics", "baseline-v1", "calibrated-v1"],
)
def test_stage_failure_isolated_and_recorded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failed_stage: str,
) -> None:
    calls: list[tuple[str, str]] = []
    patch_successful_stages(
        monkeypatch,
        tmp_path,
        calls,
        fail_stage=(failed_stage, "alpha/project"),
    )
    manifest = write_manifest(
        tmp_path / "raw" / "batches" / "batch-001" / "manifest.json",
        items=[success_item("alpha/project", "run-001"), success_item("beta/project", "run-002")],
    )

    report_file = run_batch_pipeline(
        manifest,
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
        curated_root=tmp_path / "curated",
        report_file=tmp_path / "reports" / f"{failed_stage}.json",
    )
    report = json.loads(report_file.read_text(encoding="utf-8"))
    first = report["items"][0]

    assert report["status"] == "failed"
    assert first["status"] == "failed"
    assert first["stages"][failed_stage] == "failed"
    assert first["errors"][0]["stage"] == failed_stage
    assert report["items"][1]["status"] == "success"
    if failed_stage == "processing":
        assert [stage for stage, repo in calls if repo == "alpha/project"] == [
            "processing"
        ]
    elif failed_stage == "metrics":
        assert [stage for stage, repo in calls if repo == "alpha/project"] == [
            "processing",
            "metrics",
        ]
    elif failed_stage == "baseline-v1":
        assert [stage for stage, repo in calls if repo == "alpha/project"] == [
            "processing",
            "metrics",
            "baseline-v1",
        ]
    else:
        assert [stage for stage, repo in calls if repo == "alpha/project"] == [
            "processing",
            "metrics",
            "baseline-v1",
            "calibrated-v1",
        ]


@pytest.mark.parametrize(
    "payload",
    [
        {"schema_version": 2, "batch_id": "batch", "status": "success", "items": []},
        {"schema_version": 1, "batch_id": "batch", "status": "running", "items": []},
        {"schema_version": 1, "batch_id": "batch", "status": "success", "items": []},
        {
            "schema_version": 1,
            "batch_id": "batch",
            "status": "success",
            "items": [
                {
                    "repo": "alpha/project",
                    "status": "success",
                    "run_id": "run-001",
                    "run_directory": "../outside/run-001",
                }
            ],
        },
    ],
)
def test_invalid_manifest_is_rejected_before_processing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    payload: dict[str, Any],
) -> None:
    process_called = False

    def fail_if_called(*args: Any, **kwargs: Any) -> None:
        nonlocal process_called
        process_called = True

    monkeypatch.setattr(pipeline_module, "process_run", fail_if_called)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(PipelineError):
        run_batch_pipeline(manifest, raw_root=tmp_path / "raw")

    assert process_called is False


def test_duplicate_repository_and_missing_failed_error_are_rejected(tmp_path: Path) -> None:
    duplicate_manifest = write_manifest(
        tmp_path / "duplicate.json",
        items=[success_item("alpha/project", "run-001"), success_item("ALPHA/PROJECT", "run-002")],
    )
    with pytest.raises(PipelineError, match="duplicate"):
        run_batch_pipeline(duplicate_manifest, raw_root=tmp_path / "raw")

    failed_manifest = write_manifest(
        tmp_path / "failed.json",
        items=[{"repo": "alpha/project", "status": "failed"}],
    )
    with pytest.raises(PipelineError, match="no error"):
        run_batch_pipeline(failed_manifest, raw_root=tmp_path / "raw")


def test_existing_report_is_rejected_without_processing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    process_called = False

    def fail_if_called(*args: Any, **kwargs: Any) -> None:
        nonlocal process_called
        process_called = True

    monkeypatch.setattr(pipeline_module, "process_run", fail_if_called)
    manifest = write_manifest(tmp_path / "manifest.json")
    report_file = tmp_path / "report.json"
    report_file.write_text("{}", encoding="utf-8")

    with pytest.raises(PipelineError, match="already exists"):
        run_batch_pipeline(manifest, raw_root=tmp_path / "raw", report_file=report_file)

    assert process_called is False


def test_errors_are_sanitized_and_raw_input_is_not_modified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw_root = tmp_path / "raw"
    raw_dir = raw_root / "alpha__project" / "run-001"
    raw_dir.mkdir(parents=True)
    source_file = raw_dir / "commits.jsonl"
    source_file.write_text("original", encoding="utf-8")
    manifest = write_manifest(
        raw_root / "batches" / "batch-001" / "manifest.json",
        items=[success_item("alpha/project", "run-001")],
    )

    def fail_process(input_dir: Path, output_root: Path) -> Path:
        secret_name = "GITHUB_" + "TOKEN"
        raise RuntimeError(f"{secret_name}=placeholder C:\\private\\secret.txt")

    monkeypatch.setattr(pipeline_module, "process_run", fail_process)
    report_file = run_batch_pipeline(
        manifest,
        raw_root=raw_root,
        report_file=tmp_path / "reports" / "batch.json",
    )
    report_text = report_file.read_text(encoding="utf-8")

    assert "placeholder" not in report_text
    assert "C:\\private" not in report_text
    assert source_file.read_text(encoding="utf-8") == "original"


def test_cli_help_and_status_exit_codes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as help_error:
        pipeline_cli_main(["--help"])
    assert help_error.value.code == 0

    manifest = tmp_path / "manifest.json"
    report_file = tmp_path / "report.json"
    report_file.write_text(json.dumps({"status": "success"}), encoding="utf-8")
    monkeypatch.setattr(pipeline_cli_module, "run_batch_pipeline", lambda *args: report_file)
    assert pipeline_cli_main(["--input-manifest", str(manifest)]) == 0

    report_file.write_text(json.dumps({"status": "failed"}), encoding="utf-8")
    assert pipeline_cli_main(["--input-manifest", str(manifest)]) == 1
    assert "failures" in capsys.readouterr().err
