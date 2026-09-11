from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

from project_health.analytics.annotations import (
    ANNOTATION_FIELDS,
    AnnotationError,
    build_consensus,
    load_annotation_context,
    load_annotation_records,
    prepare_annotation_template,
    evaluate_annotations,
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
    path.write_text(json.dumps(value), encoding="utf-8")


def _experiment_report() -> dict[str, Any]:
    items = []
    for index, repo in enumerate(REPOSITORIES, start=1):
        items.append(
            {
                "repo": repo,
                "source_run_id": f"run-{index:03d}",
                "eligible": True,
                "metrics": {
                    "period_start": "2025-01-01T00:00:00Z",
                    "period_end": "2026-01-01T00:00:00Z",
                    "period_count": 12,
                },
                "models": {
                    "baseline-v1": {"period_count": 12},
                    "calibrated-v1": {"period_count": 12},
                },
            }
        )
    return {
        "schema_version": 1,
        "experiment_id": "health-v1-2025",
        "batch_id": "batch-001",
        "status": "success",
        "repository_count": 5,
        "eligible_repository_count": 5,
        "items": items,
    }


def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=ANNOTATION_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def _health_levels() -> list[str]:
    return ["healthy"] * 4 + ["stable"] * 4 + ["warning"] * 4


def _write_health_results(root: Path, *, calibrated_shift: bool = False) -> None:
    for index, repo in enumerate(REPOSITORIES, start=1):
        run_id = f"run-{index:03d}"
        run_dir = root / repo.replace("/", "__", 1) / run_id
        levels = _health_levels()
        calibrated_levels = list(levels)
        if calibrated_shift and index == 1:
            calibrated_levels[0] = "stable"
        for model_name, filename, model_levels in (
            ("baseline-v1", "health.json", levels),
            ("calibrated-v1", "health-calibrated.json", calibrated_levels),
        ):
            _write_json(
                run_dir / filename,
                {
                    "schema_version": 1,
                    "repo": repo,
                    "source_run_id": run_id,
                    "model": {"name": model_name},
                    "period_count": 12,
                    "periods": [
                        {
                            "period": f"2025-{month:02d}",
                            "level": level,
                        }
                        for month, level in enumerate(model_levels, start=1)
                    ],
                },
            )


def _complete_annotation_rows() -> list[dict[str, str]]:
    rows = []
    for repo in REPOSITORIES:
        for month, level in enumerate(_health_levels(), start=1):
            rows.append(
                _row(
                    repo=repo,
                    period=f"2025-{month:02d}",
                    expert_level=level,
                )
            )
    return rows


def _row(
    repo: str = REPOSITORIES[0],
    period: str = "2025-01",
    expert_level: str = "stable",
    confidence: str = "0.8",
    reason: str = "reason",
    annotator: str = "alice",
) -> dict[str, str]:
    return {
        "repo": repo,
        "period": period,
        "expert_level": expert_level,
        "confidence": confidence,
        "reason": reason,
        "annotator": annotator,
    }


def test_prepare_template_contains_all_60_samples_and_only_prefills_identity(
    tmp_path: Path,
) -> None:
    report_file = tmp_path / "experiment.json"
    output_file = tmp_path / "data" / "annotations.csv"
    _write_json(report_file, _experiment_report())

    result = prepare_annotation_template(report_file, output_file)

    assert result == output_file
    with output_file.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 60
    assert tuple(rows[0]) == ANNOTATION_FIELDS
    assert rows[0]["repo"] == "django/django"
    assert rows[0]["period"] == "2025-01"
    assert all(
        row[field] == ""
        for row in rows
        for field in ("expert_level", "confidence", "reason", "annotator")
    )
    assert [(row["repo"], row["period"]) for row in rows] == sorted(
        (row["repo"], row["period"]) for row in rows
    )


def test_template_rejects_invalid_report_and_existing_output(tmp_path: Path) -> None:
    report_file = tmp_path / "experiment.json"
    output_file = tmp_path / "annotations.csv"
    _write_json(report_file, _experiment_report())
    output_file.write_text("keep", encoding="utf-8")

    with pytest.raises(AnnotationError, match="already exists"):
        prepare_annotation_template(report_file, output_file)

    output_file.unlink()
    payload = _experiment_report()
    payload["status"] = "failed"
    _write_json(report_file, payload)
    with pytest.raises(AnnotationError, match="status"):
        prepare_annotation_template(report_file, output_file)


def test_annotation_parser_accepts_pending_rows_and_rejects_structural_errors(
    tmp_path: Path,
) -> None:
    expected = ((REPOSITORIES[0], "2025-01"), (REPOSITORIES[0], "2025-02"))
    path = tmp_path / "annotations.csv"
    _write_csv(
        path,
        [
            _row(),
            {
                "repo": REPOSITORIES[0],
                "period": "2025-02",
                "expert_level": "",
                "confidence": "",
                "reason": "",
                "annotator": "",
            },
        ],
    )
    records = load_annotation_records(path, expected)
    assert len(records) == 1
    assert records[0]["confidence"] == 0.8

    invalid = _row(expert_level="not-a-level")
    _write_csv(path, [invalid])
    with pytest.raises(AnnotationError, match="expert_level"):
        load_annotation_records(path, expected)

    duplicate = [_row(), _row()]
    _write_csv(path, duplicate)
    with pytest.raises(AnnotationError, match="duplicated"):
        load_annotation_records(path, expected)


def test_consensus_uses_majority_and_marks_ties_unknown() -> None:
    expected = (
        (REPOSITORIES[0], "2025-01"),
        (REPOSITORIES[0], "2025-02"),
        (REPOSITORIES[0], "2025-03"),
    )
    records = [
        _row(annotator="alice"),
        _row(annotator="bob", expert_level="warning"),
        _row(annotator="carol", expert_level="stable"),
        _row(period="2025-02", annotator="alice", expert_level="healthy"),
        _row(period="2025-02", annotator="bob", expert_level="warning"),
    ]

    items, stats = build_consensus(records, expected)

    assert items[0]["consensus_level"] == "stable"
    assert items[0]["conflict"] is True
    assert items[1]["consensus_level"] == "unknown"
    assert items[1]["unresolved_tie"] is True
    assert items[2]["consensus_level"] is None
    assert stats["annotation_count"] == 5
    assert stats["annotated_sample_count"] == 2
    assert stats["pending_sample_count"] == 1
    assert stats["conflicting_sample_count"] == 2
    assert stats["unresolved_tie_count"] == 1
    assert stats["multi_annotated_sample_count"] == 2
    assert stats["raw_agreement_rate"] == 0.0
    assert stats["consensus_coverage"] == 0.3333


def test_load_annotation_context_rejects_wrong_cohort(tmp_path: Path) -> None:
    report_file = tmp_path / "experiment.json"
    payload = _experiment_report()
    payload["items"] = payload["items"][:-1]
    payload["repository_count"] = 4
    payload["eligible_repository_count"] = 4
    _write_json(report_file, payload)

    with pytest.raises(AnnotationError, match="five repositories"):
        load_annotation_context(report_file)


def test_evaluate_annotations_generates_draft_without_copying_annotation_details(
    tmp_path: Path,
) -> None:
    report_file = tmp_path / "experiment.json"
    annotations_file = tmp_path / "annotations.csv"
    curated_root = tmp_path / "curated"
    output_file = tmp_path / "reports" / "annotation.json"
    _write_json(report_file, _experiment_report())
    _write_csv(annotations_file, [])
    _write_health_results(curated_root)
    source_bytes = {
        path: path.read_bytes()
        for path in (report_file, annotations_file)
    }

    result = evaluate_annotations(
        report_file,
        annotations_file,
        output_file,
        curated_root,
    )
    report = json.loads(result.read_text(encoding="utf-8"))

    assert report["status"] == "draft"
    assert report["usable_for_calibration"] is False
    assert report["coverage"]["pending_sample_count"] == 60
    assert report["models"]["baseline-v1"]["sample_count"] == 0
    assert report["models"]["baseline-v1"]["accuracy"] is None
    report_text = result.read_text(encoding="utf-8")
    assert '"reason":' not in report_text
    assert '"annotator":' not in report_text
    assert all(path.read_bytes() == content for path, content in source_bytes.items())


def test_evaluate_annotations_computes_model_metrics_and_prediction_changes(
    tmp_path: Path,
) -> None:
    report_file = tmp_path / "experiment.json"
    annotations_file = tmp_path / "annotations.csv"
    curated_root = tmp_path / "curated"
    output_file = tmp_path / "reports" / "annotation.json"
    _write_json(report_file, _experiment_report())
    _write_csv(annotations_file, _complete_annotation_rows())
    _write_health_results(curated_root, calibrated_shift=True)

    report = json.loads(
        evaluate_annotations(
            report_file,
            annotations_file,
            output_file,
            curated_root,
        ).read_text(encoding="utf-8")
    )

    assert report["status"] == "success"
    assert report["usable_for_calibration"] is True
    assert report["readiness"]["distinct_levels"] == [
        "healthy",
        "stable",
        "warning",
    ]
    assert report["models"]["baseline-v1"]["sample_count"] == 60
    assert report["models"]["baseline-v1"]["accuracy"] == 1.0
    assert report["models"]["baseline-v1"]["macro_f1"] == 1.0
    assert report["models"]["baseline-v1"]["confusion_matrix"]["labels"] == [
        "healthy",
        "stable",
        "warning",
        "risk",
    ]
    assert report["models"]["calibrated-v1"]["sample_count"] == 60
    assert report["comparison"]["prediction_change_count"] == 1
    assert report["comparison"]["baseline_better_count"] == 1
    assert report["comparison"]["calibrated_better_count"] == 0


def test_evaluate_annotations_rejects_missing_health_or_existing_report(
    tmp_path: Path,
) -> None:
    report_file = tmp_path / "experiment.json"
    annotations_file = tmp_path / "annotations.csv"
    curated_root = tmp_path / "curated"
    output_file = tmp_path / "reports" / "annotation.json"
    _write_json(report_file, _experiment_report())
    _write_csv(annotations_file, _complete_annotation_rows())
    _write_health_results(curated_root)

    output_file.parent.mkdir(parents=True)
    output_file.write_text("keep", encoding="utf-8")
    with pytest.raises(AnnotationError, match="already exists"):
        evaluate_annotations(report_file, annotations_file, output_file, curated_root)

    output_file.unlink()
    (curated_root / "pallets__flask" / "run-001" / "health-calibrated.json").unlink()
    with pytest.raises(AnnotationError, match="health result"):
        evaluate_annotations(report_file, annotations_file, output_file, curated_root)


def test_annotation_cli_help_prepare_and_draft_evaluate(tmp_path: Path) -> None:
    report_file = tmp_path / "experiment.json"
    annotations_file = tmp_path / "annotations.csv"
    curated_root = tmp_path / "curated"
    template_file = tmp_path / "template.csv"
    output_file = tmp_path / "report.json"
    _write_json(report_file, _experiment_report())
    _write_health_results(curated_root)

    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    help_result = subprocess.run(
        [sys.executable, "-m", "project_health.analytics.annotation_cli", "--help"],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert help_result.returncode == 0
    assert "prepare" in help_result.stdout
    assert "evaluate" in help_result.stdout

    prepare_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.annotation_cli",
            "prepare",
            "--experiment-report",
            str(report_file),
            "--output-file",
            str(template_file),
        ],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert prepare_result.returncode == 0
    annotations_file.write_text(template_file.read_text(encoding="utf-8"), encoding="utf-8")

    evaluate_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.annotation_cli",
            "evaluate",
            "--experiment-report",
            str(report_file),
            "--annotations",
            str(annotations_file),
            "--curated-root",
            str(curated_root),
            "--output-file",
            str(output_file),
        ],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert evaluate_result.returncode == 0
    assert json.loads(output_file.read_text(encoding="utf-8"))["status"] == "draft"
