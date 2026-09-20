import json
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

from project_health.analytics.longitudinal import (
    LongitudinalError,
    compare_experiments,
)


REPOSITORIES = (
    "pallets/flask",
    "fastapi/fastapi",
    "psf/requests",
    "django/django",
    "pandas-dev/pandas",
)


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _annual_report(
    path: Path,
    year: int,
    *,
    score_offset: float = 0,
    repositories: tuple[str, ...] = REPOSITORIES,
    status: str = "success",
) -> Path:
    next_year = year + 1
    run_items = []
    for index, repo in enumerate(repositories, start=1):
        run_id = f"run-{year}-{index:03d}"
        score = 50 + index + score_offset
        level = "warning" if index == 1 and year == 2024 else "stable"
        trend = "down" if index == 2 and year == 2024 else "up"
        model_summary = {
            "overall_score": score,
            "overall_level": level,
            "latest_score": score + 1,
            "latest_period": f"{year}-12",
            "period_count": 12,
            "scored_period_count": 12,
            "trend": trend,
            "component_available_period_count": {
                "activity": 12,
                "collaboration": 12,
                "responsiveness": 12,
            },
            "component_average_scores": {
                "activity": score,
                "collaboration": score + 1,
                "responsiveness": score + 2,
            },
        }
        totals = {
            "commit_count": index * 10,
            "issue_opened_count": index,
            "issue_closed_count": index,
            "pr_opened_count": index * 2,
            "pr_closed_count": index,
            "pr_merged_count": index - 1,
            "release_count": 1,
        }
        run_items.append(
            {
                "repo": repo,
                "source_run_id": run_id,
                "eligible": True,
                "exclusion_reasons": [],
                "data_quality": {
                    "raw_status": "success",
                    "processed_status": "success",
                    "processing_invalid": 0,
                    "processing_duplicates": 0,
                    "processing_skipped": 0,
                    "window_audit": {
                        "out_of_window_close_events": index,
                        "out_of_window_merge_events": 0,
                    },
                    "period_count": 12,
                    "period_start": f"{year}-01-01T00:00:00Z",
                    "period_end": f"{next_year}-01-01T00:00:00Z",
                    "resource_counts": {
                        "commits": index * 10,
                        "issues": index,
                        "pull_requests": index * 2,
                        "contributors": index + 1,
                        "releases": 1,
                    },
                    "no_responsiveness_sample_period_count": 0,
                },
                "metrics": {
                    "period_start": f"{year}-01-01T00:00:00Z",
                    "period_end": f"{next_year}-01-01T00:00:00Z",
                    "period_count": 12,
                    "totals": totals,
                    "snapshot": {
                        "contributor_count": index + 1,
                        "contribution_total": index * 10,
                    },
                },
                "models": {
                    "baseline-v1": model_summary,
                    "calibrated-v1": {
                        **model_summary,
                        "overall_score": score + 2,
                    },
                },
                "score_delta": 2,
                "warnings": [],
            }
        )

    _write_json(
        path,
        {
            "schema_version": 1,
            "experiment_id": f"health-v1-{year}",
            "batch_id": f"batch-{year}",
            "generated_at": "2026-09-20T00:00:00Z",
            "provisional": True,
            "status": status,
            "input_status": "success",
            "window": {
                "since": f"{year}-01-01",
                "until": f"{year}-12-31",
                "start": f"{year}-01-01T00:00:00Z",
                "end_exclusive": f"{next_year}-01-01T00:00:00Z",
            },
            "repository_count": len(run_items),
            "eligible_repository_count": len(run_items),
            "excluded_repository_count": 0,
            "items": run_items,
            "comparison": {},
        },
    )
    return path


def test_compare_experiments_builds_stable_two_year_report(tmp_path: Path) -> None:
    report_2024 = _annual_report(tmp_path / "2024.json", 2024)
    report_2025 = _annual_report(tmp_path / "2025.json", 2025, score_offset=5)
    output = compare_experiments(
        [report_2025, report_2024],
        tmp_path / "comparison.json",
    )
    payload = json.loads(output.read_text(encoding="utf-8"))

    assert payload["status"] == "success"
    assert payload["provisional"] is True
    assert payload["experiment_ids"] == ["health-v1-2024", "health-v1-2025"]
    assert payload["annotation_scope"] == {"2024": False, "2025": True}
    assert payload["repository_count"] == 5
    assert len(payload["items"]) == 5
    assert payload["models"]["baseline-v1"]["score_delta"]["available_count"] == 5
    assert payload["models"]["baseline-v1"]["score_delta"]["average"] == 5.0
    assert payload["models"]["baseline-v1"]["level_change_count"] == 1
    assert payload["models"]["baseline-v1"]["trend_change_count"] == 1
    assert payload["models"]["baseline-v1"]["rankings"][0]["items"][0]["rank"] == 1
    assert payload["data_quality"]["paired_repository_count"] == 5
    assert str(tmp_path) not in output.read_text(encoding="utf-8")


def test_compare_experiments_rejects_mismatched_repository_cohort(
    tmp_path: Path,
) -> None:
    report_2024 = _annual_report(tmp_path / "2024.json", 2024)
    report_2025 = _annual_report(
        tmp_path / "2025.json",
        2025,
        repositories=REPOSITORIES[:-1] + ("octocat/Hello-World",),
    )

    with pytest.raises(LongitudinalError, match="same repositories"):
        compare_experiments([report_2024, report_2025], tmp_path / "comparison.json")


def test_compare_experiments_rejects_failed_report_and_existing_output(
    tmp_path: Path,
) -> None:
    report_2024 = _annual_report(tmp_path / "2024.json", 2024)
    failed_2025 = _annual_report(
        tmp_path / "failed-2025.json",
        2025,
        status="failed",
    )
    with pytest.raises(LongitudinalError, match="success status"):
        compare_experiments([report_2024, failed_2025], tmp_path / "comparison.json")

    valid_2025 = _annual_report(tmp_path / "2025.json", 2025)
    output = tmp_path / "comparison.json"
    output.write_text("{}", encoding="utf-8")
    with pytest.raises(LongitudinalError, match="already exists"):
        compare_experiments([report_2024, valid_2025], output)


def test_longitudinal_cli_help_and_success(tmp_path: Path) -> None:
    report_2024 = _annual_report(tmp_path / "2024.json", 2024)
    report_2025 = _annual_report(tmp_path / "2025.json", 2025)
    environment = dict(__import__("os").environ)
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    help_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.longitudinal_cli",
            "--help",
        ],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert help_result.returncode == 0
    assert "--reports" in help_result.stdout

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.longitudinal_cli",
            "--reports",
            str(report_2024),
            str(report_2025),
            "--output-file",
            str(tmp_path / "cli-comparison.json"),
        ],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert result.returncode == 0
