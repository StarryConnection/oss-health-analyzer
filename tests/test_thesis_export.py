from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

from project_health.analytics.thesis_export import (
    ThesisExportError,
    export_thesis_package,
)


REPOSITORIES = (
    "pallets/flask",
    "fastapi/fastapi",
    "psf/requests",
    "django/django",
    "pandas-dev/pandas",
)
WINDOW = {
    "since": "2025-01-01",
    "until": "2025-12-31",
    "start": "2025-01-01T00:00:00Z",
    "end_exclusive": "2026-01-01T00:00:00Z",
}


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _model_summary(score: float) -> dict[str, Any]:
    return {
        "overall_score": score,
        "overall_level": "stable",
        "latest_score": score + 1,
        "latest_period": "2025-12",
        "period_count": 12,
        "scored_period_count": 12,
        "trend": "stable",
        "component_available_period_count": {
            "activity": 12,
            "collaboration": 12,
            "responsiveness": 12,
        },
        "component_average_scores": {
            "activity": 60,
            "collaboration": 70,
            "responsiveness": 80,
        },
    }


def _metric_row(repo: str, run_id: str, month: int) -> dict[str, Any]:
    period = f"2025-{month:02d}"
    next_period = (
        f"2025-{month + 1:02d}" if month < 12 else "2026-01"
    )
    return {
        "schema_version": 1,
        "repo": repo,
        "source_run_id": run_id,
        "period": period,
        "period_start": f"{period}-01T00:00:00Z",
        "period_end": f"{next_period}-01T00:00:00Z",
        "commit_count": month,
        "issue_opened_count": 2,
        "issue_closed_count": 1,
        "pr_opened_count": 3,
        "pr_closed_count": 2,
        "pr_merged_count": 1,
        "pr_merge_rate": 0.5,
        "active_contributor_count": 2,
        "release_count": 1,
        "issue_closed_duration_sample_count": 1,
        "issue_closed_median_days": 2.0,
        "pr_merged_duration_sample_count": 1,
        "pr_merged_median_days": 3.0,
    }


def _health_document(
    repo: str,
    run_id: str,
    model_name: str,
    score_offset: float,
) -> dict[str, Any]:
    periods = []
    for month in range(1, 13):
        period = f"2025-{month:02d}"
        periods.append(
            {
                "period": period,
                "period_start": f"{period}-01T00:00:00Z",
                "period_end": (
                    f"2025-{month + 1:02d}-01T00:00:00Z"
                    if month < 12
                    else "2026-01-01T00:00:00Z"
                ),
                "score": 60 + month + score_offset,
                "level": "stable",
                "components": {
                    "activity": 60,
                    "collaboration": 70,
                    "responsiveness": 80,
                },
            }
        )
    return {
        "schema_version": 1,
        "repo": repo,
        "source_run_id": run_id,
        "model": {"name": model_name},
        "period_count": 12,
        "periods": periods,
    }


def _make_fixture(tmp_path: Path) -> dict[str, Path]:
    curated_root = tmp_path / "curated"
    experiment_items = []
    annotation_items = []
    for index, repo in enumerate(REPOSITORIES, start=1):
        run_id = f"run-{index:03d}"
        score = 60 + index * 5
        experiment_items.append(
            {
                "repo": repo,
                "source_run_id": run_id,
                "eligible": True,
                "data_quality": {
                    "raw_status": "success",
                    "processed_status": "success",
                    "processing_invalid": 0,
                    "processing_duplicates": 0,
                    "processing_skipped": 0,
                    "window_audit": {
                        "out_of_window_close_events": 1,
                        "out_of_window_merge_events": 0,
                    },
                    "period_count": 12,
                    "period_start": WINDOW["start"],
                    "period_end": WINDOW["end_exclusive"],
                    "resource_counts": {
                        "commits": 78,
                        "issues": 24,
                        "pull_requests": 36,
                        "contributors": 12,
                        "releases": 12,
                    },
                    "no_responsiveness_sample_period_count": 0,
                },
                "metrics": {
                    "period_start": WINDOW["start"],
                    "period_end": WINDOW["end_exclusive"],
                    "period_count": 12,
                },
                "models": {
                    "baseline-v1": _model_summary(score),
                    "calibrated-v1": _model_summary(score + 1),
                },
                "warnings": [],
            }
        )
        run_dir = curated_root / repo.replace("/", "__", 1) / run_id
        metric_rows = [_metric_row(repo, run_id, month) for month in range(1, 13)]
        summary = {
            "schema_version": 1,
            "repo": repo,
            "source_run_id": run_id,
            "generated_at": "2026-09-17T00:00:00Z",
            "granularity": "month",
            "period_start": WINDOW["start"],
            "period_end": WINDOW["end_exclusive"],
            "period_count": 12,
            "totals": {
                "issue_closed_duration_sample_count": 12,
                "pr_merged_duration_sample_count": 12,
            },
        }
        _write_json(run_dir / "summary.json", summary)
        (run_dir / "metrics.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in metric_rows),
            encoding="utf-8",
        )
        _write_json(
            run_dir / "health.json",
            _health_document(repo, run_id, "baseline-v1", 0),
        )
        _write_json(
            run_dir / "health-calibrated.json",
            _health_document(repo, run_id, "calibrated-v1", 1),
        )
        for month in range(1, 13):
            annotation_items.append(
                {
                    "repo": repo,
                    "period": f"2025-{month:02d}",
                    "annotation_count": 4,
                    "consensus_level": "stable",
                    "conflict": False,
                    "unresolved_tie": False,
                    "baseline_level": "stable",
                    "calibrated_level": "stable",
                }
            )

    experiment = {
        "schema_version": 1,
        "experiment_id": "health-v1-2025",
        "batch_id": "batch-001",
        "generated_at": "2026-09-17T00:00:00Z",
        "provisional": True,
        "status": "success",
        "window": WINDOW,
        "repository_count": 5,
        "eligible_repository_count": 5,
        "excluded_repository_count": 0,
        "items": experiment_items,
    }
    model_report = {
        "sample_count": 60,
        "human_label_count": 60,
        "unscored_prediction_count": 0,
        "accuracy": 0.8,
        "macro_f1": 0.75,
        "per_class": {},
        "confusion_matrix": {},
    }
    annotation = {
        "schema_version": 1,
        "experiment_id": "health-v1-2025",
        "batch_id": "batch-001",
        "generated_at": "2026-09-17T00:00:00Z",
        "provisional": True,
        "status": "success",
        "usable_for_calibration": True,
        "cohort": {
            "repository_count": 5,
            "period_count": 12,
            "expected_sample_count": 60,
        },
        "readiness": {
            "expected_sample_count": 60,
            "usable_label_count": 60,
            "distinct_levels": ["healthy", "stable", "warning"],
            "all_samples_labeled": True,
            "at_least_three_levels": True,
            "ready": True,
        },
        "coverage": {
            "annotation_count": 186,
            "annotated_sample_count": 60,
            "pending_sample_count": 0,
            "unknown_consensus_count": 0,
            "conflicting_sample_count": 20,
            "unresolved_tie_count": 0,
            "multi_annotated_sample_count": 60,
            "unanimous_sample_count": 40,
            "raw_agreement_rate": 0.6667,
            "consensus_coverage": 1.0,
            "usable_consensus_count": 60,
            "distinct_consensus_levels": ["healthy", "stable", "warning"],
        },
        "agreement": {
            "annotation_count": 186,
            "annotated_sample_count": 60,
            "pending_sample_count": 0,
            "unknown_consensus_count": 0,
            "consensus_coverage": 1.0,
        },
        "items": annotation_items,
        "models": {
            "baseline-v1": model_report,
            "calibrated-v1": model_report,
        },
        "comparison": {
            "accuracy_delta": 0.0,
            "macro_f1_delta": 0.0,
            "prediction_change_count": 0,
            "baseline_better_count": 0,
            "calibrated_better_count": 0,
            "tie_count": 60,
        },
    }
    experiment_path = tmp_path / "experiment.json"
    annotation_path = tmp_path / "annotation.json"
    _write_json(experiment_path, experiment)
    _write_json(annotation_path, annotation)
    return {
        "experiment": experiment_path,
        "annotation": annotation_path,
        "curated": curated_root,
    }


@pytest.fixture
def fixture(tmp_path: Path) -> dict[str, Path]:
    return _make_fixture(tmp_path)


def test_exports_complete_package_with_stable_rows_and_privacy(
    fixture: dict[str, Path],
    tmp_path: Path,
) -> None:
    experiment_before = fixture["experiment"].read_bytes()
    annotation_before = fixture["annotation"].read_bytes()
    output = tmp_path / "reports" / "thesis" / "health-v1-2025"

    result = export_thesis_package(
        fixture["experiment"],
        fixture["annotation"],
        output,
        fixture["curated"],
    )

    assert result == output
    assert sorted(path.name for path in output.iterdir()) == [
        "data_quality.csv",
        "manifest.json",
        "model_evaluation.json",
        "monthly_metrics.csv",
        "report.md",
        "repository_comparison.csv",
    ]
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "success"
    assert manifest["provisional"] is True
    assert manifest["repository_count"] == 5
    assert manifest["annotation_sample_count"] == 60

    with (output / "monthly_metrics.csv").open(
        encoding="utf-8",
        newline="",
    ) as handle:
        monthly_rows = list(csv.DictReader(handle))
    assert len(monthly_rows) == 60
    assert monthly_rows[0]["repo"] == "django/django"
    assert monthly_rows[0]["period"] == "2025-01"
    assert monthly_rows[0]["baseline_score"] == "61"
    assert monthly_rows[0]["calibrated_score"] == "62"

    with (output / "repository_comparison.csv").open(
        encoding="utf-8",
        newline="",
    ) as handle:
        repository_rows = list(csv.DictReader(handle))
    assert [row["repo"] for row in repository_rows] == [
        "django/django",
        "fastapi/fastapi",
        "pallets/flask",
        "pandas-dev/pandas",
        "psf/requests",
    ]
    assert repository_rows[2]["baseline_rank"] == "5"
    assert repository_rows[3]["baseline_rank"] == "1"
    assert repository_rows[0]["score_delta"] == "1.0"

    model_evaluation = json.loads(
        (output / "model_evaluation.json").read_text(encoding="utf-8")
    )
    assert model_evaluation["models"]["baseline-v1"]["sample_count"] == 60
    report_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in output.iterdir()
        if path.suffix in {".json", ".csv", ".md"}
    )
    assert "reason" not in report_text
    assert "annotator" not in report_text
    assert str(tmp_path) not in report_text
    assert fixture["experiment"].read_bytes() == experiment_before
    assert fixture["annotation"].read_bytes() == annotation_before


def test_existing_output_is_not_overwritten(
    fixture: dict[str, Path],
    tmp_path: Path,
) -> None:
    output = tmp_path / "package"
    output.mkdir()
    sentinel = output / "sentinel.txt"
    sentinel.write_text("keep", encoding="utf-8")

    with pytest.raises(ThesisExportError, match="already exists"):
        export_thesis_package(
            fixture["experiment"],
            fixture["annotation"],
            output,
            fixture["curated"],
        )

    assert sentinel.read_text(encoding="utf-8") == "keep"


def test_failed_or_incomplete_annotation_report_does_not_create_output(
    fixture: dict[str, Path],
    tmp_path: Path,
) -> None:
    payload = json.loads(fixture["annotation"].read_text(encoding="utf-8"))
    payload["status"] = "draft"
    failed_annotation = tmp_path / "draft.json"
    _write_json(failed_annotation, payload)
    output = tmp_path / "package"

    with pytest.raises(ThesisExportError, match="successful"):
        export_thesis_package(
            fixture["experiment"],
            failed_annotation,
            output,
            fixture["curated"],
        )

    assert not output.exists()


def test_corrupt_curated_input_fails_without_partial_package(
    fixture: dict[str, Path],
    tmp_path: Path,
) -> None:
    broken = (
        fixture["curated"]
        / "django__django"
        / "run-004"
        / "metrics.jsonl"
    )
    broken.write_text("{broken\n", encoding="utf-8")
    output = tmp_path / "package"

    with pytest.raises(ThesisExportError):
        export_thesis_package(
            fixture["experiment"],
            fixture["annotation"],
            output,
            fixture["curated"],
        )

    assert not output.exists()
    assert not list(output.parent.glob(f".{output.name}.tmp-*"))


def test_invalid_model_summary_is_rejected(
    fixture: dict[str, Path],
    tmp_path: Path,
) -> None:
    payload = json.loads(fixture["experiment"].read_text(encoding="utf-8"))
    payload["items"][0]["models"]["baseline-v1"]["overall_score"] = "not-a-number"
    broken_experiment = tmp_path / "broken-experiment.json"
    _write_json(broken_experiment, payload)

    with pytest.raises(ThesisExportError, match="score"):
        export_thesis_package(
            broken_experiment,
            fixture["annotation"],
            tmp_path / "package",
            fixture["curated"],
        )


def test_cli_help_and_success(
    fixture: dict[str, Path],
    tmp_path: Path,
) -> None:
    source_root = Path(__file__).resolve().parents[1]
    environment = dict(__import__("os").environ)
    environment["PYTHONPATH"] = str(source_root / "src")
    help_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.thesis_export_cli",
            "--help",
        ],
        cwd=source_root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert help_result.returncode == 0
    output = tmp_path / "cli-package"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.thesis_export_cli",
            "--experiment-report",
            str(fixture["experiment"]),
            "--annotation-report",
            str(fixture["annotation"]),
            "--curated-root",
            str(fixture["curated"]),
            "--output-dir",
            str(output),
        ],
        cwd=source_root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert output.is_dir()
