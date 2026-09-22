from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

from project_health.analytics.longitudinal_export import (
    LongitudinalExportError,
    export_longitudinal_thesis_package,
)
from project_health.analytics.thesis_export import ThesisExportError


REPOSITORIES = (
    "pallets/flask",
    "fastapi/fastapi",
    "psf/requests",
    "django/django",
    "pandas-dev/pandas",
)


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _window(year: int) -> dict[str, str]:
    return {
        "since": f"{year}-01-01",
        "until": f"{year}-12-31",
        "start": f"{year}-01-01T00:00:00Z",
        "end_exclusive": f"{year + 1}-01-01T00:00:00Z",
    }


def _model_summary(score: float, year: int) -> dict[str, Any]:
    return {
        "overall_score": score,
        "overall_level": "stable",
        "latest_score": score + 1,
        "latest_period": f"{year}-12",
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


def _metric_row(repo: str, run_id: str, year: int, month: int) -> dict[str, Any]:
    period = f"{year}-{month:02d}"
    next_period = f"{year}-{month + 1:02d}" if month < 12 else f"{year + 1}-01"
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
    year: int,
    model_name: str,
    offset: float,
) -> dict[str, Any]:
    periods = []
    for month in range(1, 13):
        row = _metric_row(repo, run_id, year, month)
        periods.append(
            {
                "period": row["period"],
                "period_start": row["period_start"],
                "period_end": row["period_end"],
                "score": 60 + month + offset,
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


def _annual_payload(year: int, batch_id: str, curated_root: Path) -> dict[str, Any]:
    window = _window(year)
    items = []
    for index, repo in enumerate(REPOSITORIES, start=1):
        run_id = f"run-{year}-{index:03d}"
        item = {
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
                "period_start": window["start"],
                "period_end": window["end_exclusive"],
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
                "period_start": window["start"],
                "period_end": window["end_exclusive"],
                "period_count": 12,
            },
            "models": {
                "baseline-v1": _model_summary(60 + index + year - 2024, year),
                "calibrated-v1": _model_summary(61 + index + year - 2024, year),
            },
            "warnings": [],
        }
        items.append(item)

        run_dir = curated_root / repo.replace("/", "__", 1) / run_id
        metrics = [_metric_row(repo, run_id, year, month) for month in range(1, 13)]
        summary = {
            "schema_version": 1,
            "repo": repo,
            "source_run_id": run_id,
            "generated_at": "2026-09-22T00:00:00Z",
            "granularity": "month",
            "period_start": window["start"],
            "period_end": window["end_exclusive"],
            "period_count": 12,
            "totals": {
                "issue_closed_duration_sample_count": 12,
                "pr_merged_duration_sample_count": 12,
            },
        }
        _write_json(run_dir / "summary.json", summary)
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "metrics.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in metrics),
            encoding="utf-8",
        )
        _write_json(run_dir / "health.json", _health_document(repo, run_id, year, "baseline-v1", 0))
        _write_json(
            run_dir / "health-calibrated.json",
            _health_document(repo, run_id, year, "calibrated-v1", 1),
        )
    return {
        "schema_version": 1,
        "experiment_id": f"health-v1-{year}",
        "batch_id": batch_id,
        "generated_at": "2026-09-22T00:00:00Z",
        "provisional": True,
        "status": "success",
        "window": window,
        "repository_count": 5,
        "eligible_repository_count": 5,
        "excluded_repository_count": 0,
        "items": items,
    }


def _annotation_payload() -> dict[str, Any]:
    items = []
    for repo in REPOSITORIES:
        for month in range(1, 13):
            items.append(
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
    model = {
        "sample_count": 60,
        "human_label_count": 60,
        "unscored_prediction_count": 0,
        "accuracy": 0.8,
        "macro_f1": 0.75,
        "per_class": {},
        "confusion_matrix": {},
    }
    return {
        "schema_version": 1,
        "experiment_id": "health-v1-2025",
        "batch_id": "batch-2025",
        "generated_at": "2026-09-22T00:00:00Z",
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
        "items": items,
        "models": {"baseline-v1": model, "calibrated-v1": model},
        "comparison": {
            "accuracy_delta": 0.0,
            "macro_f1_delta": 0.0,
            "prediction_change_count": 0,
            "baseline_better_count": 0,
            "calibrated_better_count": 0,
            "tie_count": 60,
        },
    }


def _longitudinal_payload(annual: dict[int, dict[str, Any]]) -> dict[str, Any]:
    items = []
    for repo in REPOSITORIES:
        periods = {}
        models = {"baseline-v1": {}, "calibrated-v1": {}}
        for year in (2024, 2025):
            annual_item = next(item for item in annual[year]["items"] if item["repo"] == repo)
            periods[str(year)] = {
                "experiment_id": annual[year]["experiment_id"],
                "source_run_id": annual_item["source_run_id"],
                "period_start": annual_item["metrics"]["period_start"],
                "period_end": annual_item["metrics"]["period_end"],
                "period_count": 12,
                "metrics": {"totals": {}, "snapshot": {}},
                "data_quality": {},
            }
            for model_name in models:
                models[model_name][str(year)] = annual_item["models"][model_name]
        items.append({"repo": repo, "periods": periods, "models": models, "warnings": []})
    return {
        "schema_version": 1,
        "comparison_id": "health-v1-2024-2025",
        "generated_at": "2026-09-22T00:00:00Z",
        "provisional": True,
        "status": "success",
        "experiment_ids": ["health-v1-2024", "health-v1-2025"],
        "windows": [
            {"experiment_id": annual[year]["experiment_id"], "year": year, **annual[year]["window"]}
            for year in (2024, 2025)
        ],
        "repository_count": 5,
        "annotation_scope": {"2024": False, "2025": True},
        "items": items,
        "models": {},
        "data_quality": {},
    }


@pytest.fixture
def fixture(tmp_path: Path) -> dict[str, Any]:
    curated_root = tmp_path / "curated"
    annual_2024 = _annual_payload(2024, "batch-2024", curated_root)
    annual_2025 = _annual_payload(2025, "batch-2025", curated_root)
    annual_2024_path = tmp_path / "health-v1-2024.json"
    annual_2025_path = tmp_path / "health-v1-2025.json"
    longitudinal_path = tmp_path / "health-v1-2024-2025.json"
    annotation_path = tmp_path / "annotations.json"
    _write_json(annual_2024_path, annual_2024)
    _write_json(annual_2025_path, annual_2025)
    _write_json(longitudinal_path, _longitudinal_payload({2024: annual_2024, 2025: annual_2025}))
    _write_json(annotation_path, _annotation_payload())
    return {
        "annual_2024": annual_2024_path,
        "annual_2025": annual_2025_path,
        "longitudinal": longitudinal_path,
        "annotation": annotation_path,
        "curated": curated_root,
    }


def test_exports_complete_cross_year_package_and_keeps_inputs_unchanged(
    fixture: dict[str, Any],
    tmp_path: Path,
) -> None:
    input_bytes = {
        key: path.read_bytes()
        for key, path in fixture.items()
        if isinstance(path, Path) and path.is_file()
    }
    output = tmp_path / "reports" / "health-v1-2024-2025"

    result = export_longitudinal_thesis_package(
        fixture["longitudinal"],
        [fixture["annual_2024"], fixture["annual_2025"]],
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
    assert manifest["monthly_record_count"] == 120
    assert manifest["annotation_scope"] == {"2024": False, "2025": True}

    with (output / "monthly_metrics.csv").open(encoding="utf-8", newline="") as handle:
        monthly = list(csv.DictReader(handle))
    assert len(monthly) == 120
    assert (monthly[0]["repo"], monthly[0]["year"], monthly[0]["period"]) == (
        "django/django",
        "2024",
        "2024-01",
    )

    with (output / "data_quality.csv").open(encoding="utf-8", newline="") as handle:
        assert len(list(csv.DictReader(handle))) == 10
    with (output / "repository_comparison.csv").open(encoding="utf-8", newline="") as handle:
        repository_rows = list(csv.DictReader(handle))
    assert len(repository_rows) == 5
    assert repository_rows[0]["repo"] == "django/django"
    assert repository_rows[0]["baseline_score_delta"] == "1.0"

    evaluation = json.loads((output / "model_evaluation.json").read_text(encoding="utf-8"))
    assert evaluation["annotation_scope"]["2024"] is False
    assert evaluation["annotation_2025"]["models"]["baseline-v1"]["accuracy"] == 0.8
    assert "accuracy" not in evaluation["annual_models"]["2024"]["baseline-v1"]

    output_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in output.iterdir()
        if path.suffix in {".json", ".csv", ".md"}
    )
    assert "reason" not in output_text
    assert "annotator" not in output_text
    assert str(tmp_path) not in output_text
    for key, path in fixture.items():
        if isinstance(path, Path) and path.is_file():
            assert path.read_bytes() == input_bytes[key]


def test_rejects_failed_reports_and_existing_output(
    fixture: dict[str, Any],
    tmp_path: Path,
) -> None:
    payload = json.loads(fixture["longitudinal"].read_text(encoding="utf-8"))
    payload["status"] = "failed"
    failed = tmp_path / "failed.json"
    _write_json(failed, payload)
    with pytest.raises(LongitudinalExportError, match="successful"):
        export_longitudinal_thesis_package(
            failed,
            [fixture["annual_2024"], fixture["annual_2025"]],
            fixture["annotation"],
            tmp_path / "failed-output",
            fixture["curated"],
        )

    existing = tmp_path / "existing"
    existing.mkdir()
    (existing / "keep.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(LongitudinalExportError, match="already exists"):
        export_longitudinal_thesis_package(
            fixture["longitudinal"],
            [fixture["annual_2024"], fixture["annual_2025"]],
            fixture["annotation"],
            existing,
            fixture["curated"],
        )
    assert (existing / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_rejects_identity_mismatch_or_missing_curated_input(
    fixture: dict[str, Any],
    tmp_path: Path,
) -> None:
    payload = json.loads(fixture["annual_2025"].read_text(encoding="utf-8"))
    payload["items"][0]["source_run_id"] = "different-run"
    broken_annual = tmp_path / "broken-annual.json"
    _write_json(broken_annual, payload)
    with pytest.raises(LongitudinalExportError):
        export_longitudinal_thesis_package(
            fixture["longitudinal"],
            [fixture["annual_2024"], broken_annual],
            fixture["annotation"],
            tmp_path / "identity-output",
            fixture["curated"],
        )

    missing = fixture["curated"] / "pallets__flask" / "run-2024-001" / "metrics.jsonl"
    missing.unlink()
    with pytest.raises(ThesisExportError):
        export_longitudinal_thesis_package(
            fixture["longitudinal"],
            [fixture["annual_2024"], fixture["annual_2025"]],
            fixture["annotation"],
            tmp_path / "missing-output",
            fixture["curated"],
        )
    assert not (tmp_path / "missing-output").exists()


def test_cli_help_and_success(fixture: dict[str, Any], tmp_path: Path) -> None:
    source_root = Path(__file__).resolve().parents[1]
    environment = dict(__import__("os").environ)
    environment["PYTHONPATH"] = str(source_root / "src")
    help_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.longitudinal_export_cli",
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
            "project_health.analytics.longitudinal_export_cli",
            "--longitudinal-report",
            str(fixture["longitudinal"]),
            "--annual-reports",
            str(fixture["annual_2024"]),
            str(fixture["annual_2025"]),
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
    assert result.returncode == 0, result.stderr
    assert output.is_dir()


def test_provenance_fingerprints_and_agreement(fixture, tmp_path):
    labels = json.loads(fixture['annotation'].read_text(encoding='utf-8'))
    labels['coverage']['raw_agreement_rate'] = 0.1667
    _write_json(fixture['annotation'], labels)
    output = export_longitudinal_thesis_package(
        fixture['longitudinal'], [fixture['annual_2024'], fixture['annual_2025']],
        fixture['annotation'], tmp_path / 'with-provenance', fixture['curated'])
    manifest = json.loads((output / 'manifest.json').read_text(encoding='utf-8'))
    provenance = manifest['provenance']
    assert len(provenance['inputs']) == 44
    entry = next(x for x in provenance['inputs'] if x['role'] == 'report/labels')
    assert entry['sha256'] == hashlib.sha256(fixture['annotation'].read_bytes()).hexdigest()
    assert provenance['python_version']
    assert provenance['python_implementation']
    assert provenance['platform']
    assert 'fastapi' in provenance['dependencies']
    assert 'pyspark' in provenance['dependencies']
    assert '0.1667' in (output / 'report.md').read_text(encoding='utf-8')
    assert str(tmp_path) not in json.dumps(provenance)


def test_changed_source_aborts_export(fixture, tmp_path, monkeypatch):
    from project_health.analytics import longitudinal_export as module
    original = module._build_markdown
    def change_after_read(*args, **kwargs):
        fixture['annotation'].write_bytes(fixture['annotation'].read_bytes() + b' ')
        return original(*args, **kwargs)
    monkeypatch.setattr(module, '_build_markdown', change_after_read)
    output = tmp_path / 'changed-input'
    with pytest.raises(LongitudinalExportError, match='changed'):
        export_longitudinal_thesis_package(
            fixture['longitudinal'], [fixture['annual_2024'], fixture['annual_2025']],
            fixture['annotation'], output, fixture['curated'])
    assert not output.exists()
