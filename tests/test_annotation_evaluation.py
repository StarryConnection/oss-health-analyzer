from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest

from project_health.analytics.annotations import (
    ANNOTATION_FIELDS,
    AnnotationError,
    build_consensus,
    load_annotation_context,
    load_annotation_records,
    prepare_annotation_template,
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
