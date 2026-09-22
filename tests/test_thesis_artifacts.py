from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from project_health.analytics.thesis_artifacts import (
    ThesisArtifactsError,
    export_thesis_artifacts,
)


def _write_package(root: Path) -> Path:
    package = root / "package"
    package.mkdir()
    comparison = [
        {
            "repo": "owner/one",
            "source_run_id_2024": "r24",
            "source_run_id_2025": "r25",
            "baseline_rank_change": "-1",
            "baseline_score_2024": "70.0",
            "baseline_score_2025": "72.0",
            "baseline_score_delta": "2.0",
            "calibrated_rank_change": "0",
            "calibrated_score_2024": "71.0",
            "calibrated_score_2025": "73.0",
            "calibrated_score_delta": "2.0",
        }
    ]
    monthly = []
    for year in (2024, 2025):
        monthly.append(
            {
                "repo": "owner/one",
                "year": str(year),
                "period": f"{year}-01",
                "commit_count": "2",
                "issue_opened_count": "1",
                "pr_opened_count": "3",
                "release_count": "1",
                "baseline_score": "70.0",
            }
        )
    quality = [
        {
            "repo": "owner/one",
            "year": str(year),
            "processing_invalid": "0",
            "processing_duplicates": "0",
            "processing_skipped": "0",
            "out_of_window_close_events": "0",
            "out_of_window_merge_events": "0",
            "period_count": "1",
            "commit_records": "2",
            "issue_records": "1",
            "pull_request_records": "3",
            "contributor_records": "2",
            "release_records": "1",
            "warnings": "",
        }
        for year in (2024, 2025)
    ]
    _write_csv(package / "repository_comparison.csv", comparison)
    _write_csv(package / "monthly_metrics.csv", monthly)
    _write_csv(package / "data_quality.csv", quality)
    evaluation = {
        "provisional": True,
        "annual_models": {
            year: {
                model: {"average_score": score}
                for model, score in (
                    ("baseline-v1", 70.0 if year == "2024" else 72.0),
                    ("calibrated-v1", 71.0 if year == "2024" else 73.0),
                )
            }
            for year in ("2024", "2025")
        },
        "annotation_2025": {
            "coverage": {
                "annotation_count": 1,
                "consensus_coverage": 1.0,
                "conflicting_sample_count": 0,
                "multi_annotated_sample_count": 0,
                "raw_agreement_rate": None,
            },
            "models": {
                model: {"sample_count": 1, "accuracy": score, "macro_f1": score}
                for model, score in (
                    ("baseline-v1", 1.0),
                    ("calibrated-v1", 0.0),
                )
            },
        },
    }
    _write_json(package / "model_evaluation.json", evaluation)
    files = [
        "manifest.json",
        "repository_comparison.csv",
        "monthly_metrics.csv",
        "data_quality.csv",
        "model_evaluation.json",
    ]
    _write_json(
        package / "manifest.json",
        {
            "schema_version": 1,
            "status": "success",
            "provisional": True,
            "comparison_id": "health-v1-2024-2025",
            "files": files,
        },
    )
    return package


def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False) + "\n", encoding="utf-8")


def test_export_writes_tables_figures_and_safe_manifest(tmp_path: Path) -> None:
    package = _write_package(tmp_path)
    output = export_thesis_artifacts(package, tmp_path / "paper-assets")

    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "success"
    assert manifest["provisional"] is True
    assert len(manifest["generator_code_sha256"]) == 64
    assert len(list((output / "figures").glob("*.svg"))) == 4
    assert len(list((output / "tables").glob("*.md"))) == 3
    content = "\n".join(
        path.read_text(encoding="utf-8")
        for path in output.rglob("*")
        if path.is_file()
    )
    assert "<svg" in content
    assert "reason" not in content
    assert "annotator" not in content
    assert str(tmp_path) not in content


def test_existing_output_is_not_overwritten(tmp_path: Path) -> None:
    package = _write_package(tmp_path)
    output = tmp_path / "paper-assets"
    output.mkdir()

    with pytest.raises(ThesisArtifactsError, match="already exists"):
        export_thesis_artifacts(package, output)
