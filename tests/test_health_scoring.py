from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from project_health.analytics.health import HealthError, calculate_health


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
        "commit_count": 0,
        "issue_opened_count": 0,
        "issue_closed_count": 0,
        "pr_opened_count": 0,
        "pr_closed_count": 0,
        "pr_merged_count": 0,
        "pr_merge_rate": None,
        "active_contributor_count": 0,
        "release_count": 0,
        "issue_closed_duration_sample_count": 0,
        "issue_closed_median_days": None,
        "pr_merged_duration_sample_count": 0,
        "pr_merged_median_days": None,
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
    (run_dir / "summary.json").write_text(
        json.dumps(summary), encoding="utf-8"
    )
    (run_dir / "metrics.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8",
    )
    return run_dir


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_calculate_health_scores_components_and_trend(tmp_path: Path) -> None:
    rows = [
        metric_row(
            "2026-01",
            "2026-01-01T00:00:00Z",
            "2026-02-01T00:00:00Z",
            commit_count=10,
            issue_opened_count=5,
            pr_opened_count=5,
            pr_closed_count=2,
            pr_merged_count=1,
            pr_merge_rate=0.5,
            active_contributor_count=3,
            release_count=1,
            issue_closed_duration_sample_count=1,
            issue_closed_median_days=5.0,
            pr_merged_duration_sample_count=1,
            pr_merged_median_days=10.0,
        ),
        metric_row(
            "2026-02",
            "2026-02-01T00:00:00Z",
            "2026-03-01T00:00:00Z",
            commit_count=1,
            pr_opened_count=1,
            active_contributor_count=1,
        ),
    ]
    run_dir = make_run(tmp_path, rows)

    output_file = calculate_health(run_dir)
    result = read_json(output_file)

    assert output_file == run_dir / "health.json"
    assert result["model"]["name"] == "baseline-v1"
    assert result["period_count"] == 2
    assert result["scored_period_count"] == 2
    assert result["periods"][0]["components"] == {
        "activity": 75.0,
        "collaboration": 55.0,
        "responsiveness": 75.0,
    }
    assert result["periods"][0]["score"] == 68.0
    assert result["periods"][0]["trend"] == "baseline"
    assert result["periods"][1]["components"]["responsiveness"] is None
    assert result["periods"][1]["score"] == 12.0
    assert result["periods"][1]["trend"] == "down"
    assert result["periods"][1]["score_change"] == -56.0
    assert result["periods"][1]["drivers"] == [
        {"component": "activity", "change": -70.0, "direction": "down"},
        {"component": "collaboration", "change": -35.0, "direction": "down"},
    ]
    assert result["overall_score"] == 40.0
    assert result["overall_level"] == "warning"
    assert result["trend"] == {
        "direction": "down",
        "score_change": -56.0,
        "from_period": "2026-01",
        "to_period": "2026-02",
    }


def test_empty_metrics_produce_unknown_health(tmp_path: Path) -> None:
    run_dir = make_run(tmp_path, [])

    result = read_json(calculate_health(run_dir))

    assert result["period_count"] == 0
    assert result["scored_period_count"] == 0
    assert result["overall_score"] is None
    assert result["overall_level"] == "unknown"
    assert result["trend"]["direction"] == "unknown"
    assert result["periods"] == []


def test_invalid_input_and_existing_output_are_rejected(tmp_path: Path) -> None:
    invalid_row = metric_row(
        "2026-01",
        "2026-01-01T00:00:00Z",
        "2026-02-01T00:00:00Z",
        pr_merge_rate=1.5,
    )
    invalid_dir = make_run(tmp_path / "invalid", [invalid_row])
    with pytest.raises(HealthError, match="between 0 and 1"):
        calculate_health(invalid_dir)

    valid_dir = make_run(tmp_path / "valid", [])
    output_file = calculate_health(valid_dir)
    output_file.write_text("keep", encoding="utf-8")
    with pytest.raises(HealthError, match="already exists"):
        calculate_health(valid_dir)
    assert output_file.read_text(encoding="utf-8") == "keep"


def test_cli_help_and_success(tmp_path: Path) -> None:
    run_dir = make_run(tmp_path, [])
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")

    help_result = subprocess.run(
        [sys.executable, "-m", "project_health.analytics.health_cli", "--help"],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert help_result.returncode == 0
    assert "--input-dir" in help_result.stdout

    output_file = tmp_path / "result" / "health.json"
    success_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.health_cli",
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
    assert "Health scoring completed:" in success_result.stdout
