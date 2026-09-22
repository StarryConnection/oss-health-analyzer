from __future__ import annotations

import csv
import json
from pathlib import Path
import shutil

import pytest

from project_health.analytics.thesis_audit import (
    EXPECTED_REPOSITORIES,
    REQUIRED_FILES,
    ThesisAuditError,
    audit_thesis_package,
)
from project_health.analytics.thesis_audit_cli import build_parser, main


REPOSITORIES = sorted(EXPECTED_REPOSITORIES)


def make_package(root: Path) -> Path:
    package = root / "package"
    package.mkdir()
    manifest = {
        "schema_version": 1,
        "package_id": "health-v1-2024-2025",
        "comparison_id": "health-v1-2024-2025",
        "generated_at": "2026-09-22T00:00:00Z",
        "provisional": True,
        "status": "success",
        "experiment_ids": ["health-v1-2024", "health-v1-2025"],
        "windows": [],
        "repository_count": 5,
        "annual_period_count": {"2024": 12, "2025": 12},
        "monthly_record_count": 120,
        "annotation_scope": {"2024": False, "2025": True},
        "annotation_sample_count": 60,
        "source_reports": {},
        "files": list(REQUIRED_FILES),
    }
    write_json(package / "manifest.json", manifest)

    repository_fields = (
        "repo",
        "source_run_id_2024",
        "source_run_id_2025",
        "period_count_2024",
        "period_count_2025",
        "baseline_rank_2024",
        "baseline_rank_2025",
        "baseline_rank_change",
        "baseline_score_2024",
        "baseline_score_2025",
        "baseline_score_delta",
        "baseline_level_2024",
        "baseline_level_2025",
        "baseline_level_changed",
        "baseline_trend_2024",
        "baseline_trend_2025",
        "baseline_trend_changed",
        "calibrated_rank_2024",
        "calibrated_rank_2025",
        "calibrated_rank_change",
        "calibrated_score_2024",
        "calibrated_score_2025",
        "calibrated_score_delta",
        "calibrated_level_2024",
        "calibrated_level_2025",
        "calibrated_level_changed",
        "calibrated_trend_2024",
        "calibrated_trend_2025",
        "calibrated_trend_changed",
    )
    repository_rows = []
    for index, repo in enumerate(REPOSITORIES, start=1):
        repository_rows.append(
            {
                "repo": repo,
                "source_run_id_2024": f"run-2024-{index}",
                "source_run_id_2025": f"run-2025-{index}",
                "period_count_2024": "12",
                "period_count_2025": "12",
                "baseline_rank_2024": str(index),
                "baseline_rank_2025": str(index),
                "baseline_rank_change": "0",
                "baseline_score_2024": str(90 - index),
                "baseline_score_2025": str(88 - index),
                "baseline_score_delta": "-2",
                "baseline_level_2024": "stable",
                "baseline_level_2025": "stable",
                "baseline_level_changed": "false",
                "baseline_trend_2024": "stable",
                "baseline_trend_2025": "stable",
                "baseline_trend_changed": "false",
                "calibrated_rank_2024": str(index),
                "calibrated_rank_2025": str(index),
                "calibrated_rank_change": "0",
                "calibrated_score_2024": str(91 - index),
                "calibrated_score_2025": str(89 - index),
                "calibrated_score_delta": "-2",
                "calibrated_level_2024": "stable",
                "calibrated_level_2025": "stable",
                "calibrated_level_changed": "false",
                "calibrated_trend_2024": "stable",
                "calibrated_trend_2025": "stable",
                "calibrated_trend_changed": "false",
            }
        )
    write_csv(package / "repository_comparison.csv", repository_fields, repository_rows)

    monthly_fields = (
        "repo",
        "year",
        "source_run_id",
        "period",
        "period_start",
        "period_end",
        "commit_count",
        "issue_opened_count",
        "issue_closed_count",
        "pr_opened_count",
        "pr_closed_count",
        "pr_merged_count",
        "pr_merge_rate",
        "active_contributor_count",
        "release_count",
        "issue_closed_duration_sample_count",
        "issue_closed_median_days",
        "pr_merged_duration_sample_count",
        "pr_merged_median_days",
        "baseline_score",
        "baseline_level",
        "baseline_activity_score",
        "baseline_collaboration_score",
        "baseline_responsiveness_score",
        "calibrated_score",
        "calibrated_level",
        "calibrated_activity_score",
        "calibrated_collaboration_score",
        "calibrated_responsiveness_score",
    )
    monthly_rows = []
    for index, repo in enumerate(REPOSITORIES, start=1):
        for year in (2024, 2025):
            for month in range(1, 13):
                period = f"{year}-{month:02d}"
                monthly_rows.append(
                    {
                        "repo": repo,
                        "year": str(year),
                        "source_run_id": f"run-{year}-{index}",
                        "period": period,
                        "period_start": f"{period}-01T00:00:00Z",
                        "period_end": f"{year + (month == 12):04d}-{(month % 12) + 1:02d}-01T00:00:00Z",
                        "commit_count": "1",
                        "issue_opened_count": "1",
                        "issue_closed_count": "1",
                        "pr_opened_count": "1",
                        "pr_closed_count": "1",
                        "pr_merged_count": "1",
                        "pr_merge_rate": "1.0",
                        "active_contributor_count": "1",
                        "release_count": "1",
                        "issue_closed_duration_sample_count": "1",
                        "issue_closed_median_days": "1.0",
                        "pr_merged_duration_sample_count": "1",
                        "pr_merged_median_days": "1.0",
                        "baseline_score": "80.0",
                        "baseline_level": "stable",
                        "baseline_activity_score": "80.0",
                        "baseline_collaboration_score": "80.0",
                        "baseline_responsiveness_score": "80.0",
                        "calibrated_score": "81.0",
                        "calibrated_level": "stable",
                        "calibrated_activity_score": "81.0",
                        "calibrated_collaboration_score": "81.0",
                        "calibrated_responsiveness_score": "81.0",
                    }
                )
    write_csv(package / "monthly_metrics.csv", monthly_fields, monthly_rows)

    quality_fields = (
        "repo",
        "year",
        "source_run_id",
        "raw_status",
        "processed_status",
        "processing_invalid",
        "processing_duplicates",
        "processing_skipped",
        "out_of_window_close_events",
        "out_of_window_merge_events",
        "period_count",
        "period_start",
        "period_end",
        "commit_records",
        "issue_records",
        "pull_request_records",
        "contributor_records",
        "release_records",
        "issue_closed_duration_sample_count",
        "pr_merged_duration_sample_count",
        "no_responsiveness_sample_period_count",
        "warnings",
    )
    quality_rows = []
    for index, repo in enumerate(REPOSITORIES, start=1):
        for year in (2024, 2025):
            quality_rows.append(
                {
                    "repo": repo,
                    "year": str(year),
                    "source_run_id": f"run-{year}-{index}",
                    "raw_status": "success",
                    "processed_status": "success",
                    "processing_invalid": "0",
                    "processing_duplicates": "0",
                    "processing_skipped": "0",
                    "out_of_window_close_events": "0",
                    "out_of_window_merge_events": "0",
                    "period_count": "12",
                    "period_start": f"{year}-01-01T00:00:00Z",
                    "period_end": f"{year + 1}-01-01T00:00:00Z",
                    "commit_records": "12",
                    "issue_records": "12",
                    "pull_request_records": "12",
                    "contributor_records": "12",
                    "release_records": "12",
                    "issue_closed_duration_sample_count": "12",
                    "pr_merged_duration_sample_count": "12",
                    "no_responsiveness_sample_period_count": "0",
                    "warnings": "",
                }
            )
    write_csv(package / "data_quality.csv", quality_fields, quality_rows)

    write_json(
        package / "model_evaluation.json",
        {
            "schema_version": 1,
            "comparison_id": "health-v1-2024-2025",
            "provisional": True,
            "annotation_scope": {"2024": False, "2025": True},
            "annual_models": {
                "2024": {"baseline-v1": {}, "calibrated-v1": {}},
                "2025": {"baseline-v1": {}, "calibrated-v1": {}},
            },
            "annotation_2025": {"accuracy": 0.6, "macro_f1": 0.5},
        },
    )
    (package / "report.md").write_text(
        "# health-v1-2024-2025\n\n"
        "2024 和 2025 的材料摘要。provisional=true。\n\n"
        "限制：2024 年没有人工标注。\n",
        encoding="utf-8",
    )
    return package


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_audit_success_and_preserves_package(tmp_path: Path) -> None:
    package = make_package(tmp_path)
    before = {
        path.name: path.read_bytes()
        for path in package.iterdir()
        if path.is_file()
    }
    output = tmp_path / "audit.json"

    result = audit_thesis_package(package, output)
    payload = json.loads(result.read_text(encoding="utf-8"))

    assert payload["status"] == "success"
    assert payload["provisional"] is True
    assert payload["summary"]["failed_count"] == 0
    assert payload["package"]["repository_count"] == 5
    assert payload["package"]["monthly_record_count"] == 120
    assert payload["package"]["quality_record_count"] == 10
    assert {item["name"] for item in payload["package"]["file_inventory"]} == set(REQUIRED_FILES)
    assert {path.name: path.read_bytes() for path in package.iterdir() if path.is_file()} == before
    checks = {item["name"]: item for item in payload["checks"]}
    assert checks["repository.identity_fields"]["actual"] == "valid"
    assert checks["repository.ranks"]["actual"] == "valid"
    assert checks["repository.score_deltas"]["actual"] == "valid"
    assert checks["monthly.period_values"]["actual"] == "valid"
    assert checks["monthly.run_id_alignment"]["actual"] == "valid"
    assert checks["quality.values"]["actual"] == "valid"
    assert checks["model.annual_models"]["actual"] == "valid"
    assert checks["model.annotation_2025"]["actual"] == "present"
    assert checks["model.no_2024_annotation_metrics"]["actual"] == "none"


@pytest.mark.parametrize(
    ("mutation", "expected_check"),
    [
        ("missing_monthly", "file.monthly_metrics.csv"),
        ("manifest_count", "manifest.monthly_record_count"),
        ("sensitive", "privacy.forbidden_content"),
    ],
)
def test_audit_reports_content_failure(
    tmp_path: Path, mutation: str, expected_check: str
) -> None:
    package = make_package(tmp_path)
    if mutation == "missing_monthly":
        (package / "monthly_metrics.csv").unlink()
    elif mutation == "manifest_count":
        manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
        manifest["monthly_record_count"] = 119
        write_json(package / "manifest.json", manifest)
    else:
        model = json.loads((package / "model_evaluation.json").read_text(encoding="utf-8"))
        model["annotation_2025"]["reason"] = "private note"
        write_json(package / "model_evaluation.json", model)

    output = tmp_path / "audit.json"
    result = audit_thesis_package(package, output)
    payload = json.loads(result.read_text(encoding="utf-8"))
    check = next(item for item in payload["checks"] if item["name"] == expected_check)

    assert payload["status"] == "failed"
    assert check["status"] == "failed"
    report_text = result.read_text(encoding="utf-8")
    assert "private note" not in report_text
    assert "C:\\" not in report_text


def test_invalid_boundary_and_existing_output_are_rejected(tmp_path: Path) -> None:
    package = make_package(tmp_path)
    with pytest.raises(ThesisAuditError):
        audit_thesis_package(tmp_path / "missing", tmp_path / "audit.json")

    output = tmp_path / "audit.json"
    audit_thesis_package(package, output)
    with pytest.raises(ThesisAuditError):
        audit_thesis_package(package, output)

    with pytest.raises(ThesisAuditError):
        audit_thesis_package(package, package / "inside.json")


def test_cli_help_and_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    package = make_package(tmp_path)
    output = tmp_path / "audit.json"

    assert "--package-dir" in build_parser().format_help()
    assert main(["--package-dir", str(package), "--output-file", str(output)]) == 0
    assert "status=success" not in capsys.readouterr().out
    assert main(["--package-dir", str(package), "--output-file", str(output)]) == 1
