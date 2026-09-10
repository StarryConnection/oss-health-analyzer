from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any

import pytest

from project_health.analytics.calibration import evaluate_models
from project_health.analytics.health import (
    HealthError,
    HealthModelConfig,
    calculate_health,
    load_model_config,
)


def metric_row(
    period: str,
    period_start: str,
    period_end: str,
    **values: Any,
) -> dict[str, Any]:
    row = {
        "schema_version": 1,
        "repo": "example/project",
        "source_run_id": "run-001",
        "period": period,
        "period_start": period_start,
        "period_end": period_end,
        "commit_count": 1,
        "issue_opened_count": 1,
        "issue_closed_count": 1,
        "pr_opened_count": 1,
        "pr_closed_count": 1,
        "pr_merged_count": 1,
        "pr_merge_rate": 0.5,
        "active_contributor_count": 1,
        "release_count": 0,
        "issue_closed_duration_sample_count": 1,
        "issue_closed_median_days": 5.0,
        "pr_merged_duration_sample_count": 1,
        "pr_merged_median_days": 10.0,
    }
    row.update(values)
    return row


def make_run(tmp_path: Path, rows: list[dict[str, Any]]) -> Path:
    run_dir = tmp_path / "curated" / "example__project" / "run-001"
    run_dir.mkdir(parents=True)
    summary = {
        "schema_version": 1,
        "repo": "example/project",
        "source_run_id": "run-001",
        "generated_at": "2026-03-01T00:00:00Z",
        "granularity": "month",
        "period_start": rows[0]["period_start"] if rows else None,
        "period_end": rows[-1]["period_end"] if rows else None,
        "period_count": len(rows),
        "totals": {},
        "snapshot": {},
    }
    (run_dir / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (run_dir / "metrics.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8",
    )
    return run_dir


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_models_are_configured_and_calibrated_output_is_separate(
    tmp_path: Path,
) -> None:
    rows = [
        metric_row(
            "2026-01",
            "2026-01-01T00:00:00Z",
            "2026-02-01T00:00:00Z",
            commit_count=10,
            active_contributor_count=3,
            pr_merge_rate=0.5,
        )
    ]
    run_dir = make_run(tmp_path, rows)

    baseline_file = calculate_health(run_dir)
    baseline_bytes = baseline_file.read_bytes()
    calibrated_file = calculate_health(run_dir, model_name="calibrated-v1")

    assert baseline_file == run_dir / "health.json"
    assert calibrated_file == run_dir / "health-calibrated.json"
    assert baseline_file.read_bytes() == baseline_bytes
    assert read_json(baseline_file)["model"]["name"] == "baseline-v1"
    assert read_json(calibrated_file)["model"] == {
        "name": "calibrated-v1",
        "score_range": [0.0, 100.0],
        "component_weights": {
            "activity": 0.35,
            "collaboration": 0.35,
            "responsiveness": 0.3,
        },
        "activity_caps": {
            "commit_count": 10,
            "issue_opened_count": 10,
            "pr_opened_count": 10,
            "release_count": 1,
        },
        "active_contributor_cap": 5,
        "duration_cap_days": 30.0,
        "level_thresholds": {
            "healthy": 80.0,
            "stable": 60.0,
            "warning": 40.0,
        },
        "trend_threshold": 5.0,
    }

    config = load_model_config()
    assert isinstance(config, HealthModelConfig)
    with pytest.raises(TypeError):
        config.component_weights["activity"] = 0.5  # type: ignore[index]
    with pytest.raises(FrozenInstanceError):
        config.name = "changed"  # type: ignore[misc]


def test_invalid_model_configurations_are_rejected(tmp_path: Path) -> None:
    config_path = tmp_path / "models.json"
    config_file_in_repo = (
        Path(__file__).resolve().parents[1]
        / "config"
        / "health_models.json"
    )
    config = json.loads(config_file_in_repo.read_text(encoding="utf-8"))

    config["models"]["baseline-v1"]["component_weights"]["activity"] = 0.3
    config_path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(HealthError, match="sum to 1"):
        load_model_config(config_file=config_path)

    config_path.write_text("not json", encoding="utf-8")
    with pytest.raises(HealthError, match="unable to read model configuration"):
        load_model_config(config_file=config_path)

    with pytest.raises(HealthError, match="unknown health model"):
        load_model_config("missing-v1")

    config = json.loads(config_file_in_repo.read_text(encoding="utf-8"))
    config["models"]["baseline-v1"]["duration_cap_days"] = 0
    config_path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(HealthError, match="duration_cap_days"):
        load_model_config(config_file=config_path)

    with pytest.raises(HealthError, match="unable to read model configuration"):
        load_model_config(config_file=tmp_path / "missing.json")


def test_evaluation_report_contains_checks_comparison_and_sensitivity(
    tmp_path: Path,
) -> None:
    rows = [
        metric_row(
            "2026-01",
            "2026-01-01T00:00:00Z",
            "2026-02-01T00:00:00Z",
        ),
        metric_row(
            "2026-02",
            "2026-02-01T00:00:00Z",
            "2026-03-01T00:00:00Z",
            commit_count=10,
            active_contributor_count=5,
            pr_merge_rate=1.0,
            issue_closed_median_days=1.0,
            pr_merged_median_days=1.0,
        ),
    ]
    run_dir = make_run(tmp_path, rows)
    source_bytes = {
        name: (run_dir / name).read_bytes()
        for name in ("summary.json", "metrics.jsonl")
    }
    report_file = tmp_path / "reports" / "health_calibration.json"

    output_file = evaluate_models(run_dir, report_file)
    report = read_json(output_file)

    assert output_file == report_file
    assert report["schema_version"] == 1
    assert report["repo"] == "example/project"
    assert report["source_run_id"] == "run-001"
    assert report["method"] == "scenario_constraints_and_sensitivity"
    assert report["provisional"] is True
    assert report["checks_passed"] is True
    assert [item["name"] for item in report["models"]] == [
        "baseline-v1",
        "calibrated-v1",
    ]
    assert all(item["period_count"] == 2 for item in report["models"])
    assert report["comparison"]["periods"][1]["period"] == "2026-02"
    assert len(report["sensitivity"]) == 10
    assert {item["factor"] for item in report["sensitivity"]} == {
        "commit_count",
        "active_contributor_count",
        "pr_merge_rate",
        "issue_closed_median_days",
        "pr_merged_median_days",
    }
    assert all(item["passed"] for item in report["scenario_checks"])
    assert all(item["passed"] for item in report["sensitivity"])
    assert all(
        (run_dir / name).read_bytes() == content
        for name, content in source_bytes.items()
    )

    report_file.write_text("keep", encoding="utf-8")
    with pytest.raises(HealthError, match="already exists"):
        evaluate_models(run_dir, report_file)
    assert report_file.read_text(encoding="utf-8") == "keep"


def test_cli_help_success_and_failure(tmp_path: Path) -> None:
    run_dir = make_run(tmp_path, [])
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")

    help_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.calibration_cli",
            "--help",
        ],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert help_result.returncode == 0
    assert "--input-dir" in help_result.stdout
    assert "--output-file" in help_result.stdout

    health_output = tmp_path / "health-calibrated.json"
    health_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.health_cli",
            "--input-dir",
            str(run_dir),
            "--model",
            "calibrated-v1",
            "--output-file",
            str(health_output),
        ],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert health_result.returncode == 0
    assert read_json(health_output)["model"]["name"] == "calibrated-v1"

    output_file = tmp_path / "reports" / "report.json"
    success_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.calibration_cli",
            "--input-dir",
            str(run_dir),
            "--output-file",
            str(output_file),
        ],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert success_result.returncode == 0
    assert output_file.is_file()
    assert "Health model evaluation completed:" in success_result.stdout

    failure_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.calibration_cli",
            "--input-dir",
            str(tmp_path / "missing"),
            "--output-file",
            str(tmp_path / "missing-report.json"),
        ],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert failure_result.returncode == 1
    assert "Health model evaluation failed:" in failure_result.stderr
