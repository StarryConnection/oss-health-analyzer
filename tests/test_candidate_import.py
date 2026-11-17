from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from project_health.analytics.candidate_health import build_candidate_result
from project_health.analytics.health import calculate_health, load_model_config
from project_health.application.curated_import import CuratedImportError, CuratedImportService
from project_health.platforms import repository_identity
from test_curated_import import _make_curated_source
from test_health_candidate import _v2_rows, _v2_source, _v2_summary


def _attach_candidate(run_dir: Path) -> dict:
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    rows = [
        json.loads(line)
        for line in (run_dir / "metrics.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    document = build_candidate_result(summary, rows, load_model_config("candidate-v1"))
    (run_dir / "health-candidate-v1.json").write_text(
        json.dumps(document, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    return document


def test_optional_candidate_is_strictly_validated_and_copied_from_fixed_allowlist(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(tmp_path)
    run_dir = source / "example__project" / "run-001"
    _attach_candidate(run_dir)
    (run_dir / "private-extra.json").write_text('{"ignored":true}', encoding="utf-8")
    workspace = tmp_path / "target-workspace"
    service = CuratedImportService(workspace)

    preview = service.preview(source)
    assert preview["can_import"] is True, preview["errors"]
    item = preview["items"][0]
    assert item["models"] == ["baseline-v1", "calibrated-v1", "candidate-v1"]
    names = {Path(file["relative_path"]).name for file in item["files"]}
    assert "health-candidate-v1.json" in names
    assert "private-extra.json" not in names
    assert "health-candidate-v1.json" not in item["missing_files"]

    result = service.commit(preview["preview_id"])
    destination = workspace / "data/curated/example__project/run-001"
    assert result["status"] == "imported"
    assert {path.name for path in destination.iterdir()} == {
        "summary.json",
        "metrics.jsonl",
        "health.json",
        "health-calibrated.json",
        "health-candidate-v1.json",
        "activity-days.json",
    }


def test_strict_import_accepts_candidate_v2_with_fixed_model_files(tmp_path: Path) -> None:
    identity = repository_identity("gitee", "https://gitee.com", "27", "acme/demo")
    rows = _v2_rows(["2025-01"], identity)
    summary = _v2_summary(
        rows,
        _v2_source("2025-01-01T00:00:00Z", "2025-02-01T00:00:00Z"),
        identity,
    )
    summary["totals"] = {
        "commit_count": 10,
        "issue_opened_count": 10,
        "issue_closed_count": 0,
        "pr_opened_count": 10,
        "pr_closed_count": 0,
        "pr_merged_count": 0,
        "pr_merge_rate": None,
        "release_count": 1,
        "active_contributor_peak": 5,
        "issue_closed_duration_sample_count": 0,
        "pr_merged_duration_sample_count": 0,
    }
    summary["snapshot"] = {
        "contributor_count": 5,
        "contribution_total": 50,
        "collected_at": None,
    }
    source = tmp_path / "v2-source"
    run_dir = source / identity["repository_id"] / "run-candidate"
    run_dir.mkdir(parents=True)
    (run_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    (run_dir / "metrics.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    calculate_health(run_dir)
    calculate_health(run_dir, model_name="calibrated-v1")
    _attach_candidate(run_dir)

    preview = CuratedImportService(tmp_path / "v2-workspace").preview(source)

    assert preview["can_import"] is True, preview["errors"]
    assert preview["items"][0]["schema_version"] == 2
    assert preview["items"][0]["models"] == ["baseline-v1", "calibrated-v1", "candidate-v1"]


def test_candidate_remains_optional_and_old_two_model_import_stays_unchanged(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(tmp_path)
    service = CuratedImportService(tmp_path / "target-workspace")

    preview = service.preview(source)

    assert preview["can_import"] is True
    assert preview["items"][0]["models"] == ["baseline-v1", "calibrated-v1"]
    assert preview["items"][0]["missing_files"] == []


@pytest.mark.parametrize("tamper", ["unknown-key", "identity", "timestamp", "source", "score", "history", "evidence", "duplicate-key"])
def test_import_rejects_candidate_mutation_without_creating_target(
    tmp_path: Path, tamper: str
) -> None:
    source = _make_curated_source(tmp_path)
    run_dir = source / "example__project" / "run-001"
    document = _attach_candidate(run_dir)
    path = run_dir / "health-candidate-v1.json"
    changed = deepcopy(document)
    if tamper == "unknown-key":
        changed["unregistered"] = "rejected"
    elif tamper == "identity":
        changed["repo"] = "other/project"
    elif tamper == "timestamp":
        changed["generated_at"] = "not-a-timestamp"
    elif tamper == "source":
        changed["source"] = {"schema_version": 99}
    elif tamper == "score":
        changed["periods"][0]["score"] = 17.0
    elif tamper == "history":
        changed["periods"][1]["evidence"]["history_basis"]["median"] = 12.0
    elif tamper == "evidence":
        changed["periods"][0]["evidence"]["subitems"]["commit_count"]["score"] = 1.0
    if tamper == "duplicate-key":
        encoded = json.dumps(document, ensure_ascii=False, allow_nan=False)
        path.write_text(encoded[:-1] + ',"provisional":true}', encoding="utf-8")
    else:
        path.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")

    workspace = tmp_path / "target-workspace"
    preview = CuratedImportService(workspace).preview(source)

    assert preview["can_import"] is False
    assert preview["summary"]["invalid_count"] == 1
    assert preview["items"][0]["state"] == "invalid"
    assert not (workspace / "data/curated/example__project/run-001").exists()


def test_candidate_file_link_is_rejected_by_existing_source_path_boundary(tmp_path: Path) -> None:
    source = _make_curated_source(tmp_path)
    run_dir = source / "example__project" / "run-001"
    _attach_candidate(run_dir)
    candidate = run_dir / "health-candidate-v1.json"
    candidate.unlink()
    junction_target = run_dir / "candidate-target"
    junction_target.mkdir()
    result = subprocess.run(
        f'mklink /J "{candidate}" "{junction_target}"',
        shell=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stdout + result.stderr

    preview = CuratedImportService(tmp_path / "target-workspace").preview(source)

    assert preview["can_import"] is False
    assert preview["items"][0]["state"] == "invalid"
    assert any(error["code"] == "unsafe_file" for error in preview["errors"])


def test_candidate_participates_in_identity_conflict_and_cancellation_is_atomic(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(tmp_path)
    source_run = source / "example__project" / "run-001"
    _attach_candidate(source_run)

    conflict_workspace = tmp_path / "conflict-workspace"
    existing = conflict_workspace / "data/curated/example__project/run-001"
    existing.parent.mkdir(parents=True)
    shutil.copytree(source_run, existing)
    (existing / "health-candidate-v1.json").write_text("{}", encoding="utf-8")
    conflict_preview = CuratedImportService(conflict_workspace).preview(source)
    assert conflict_preview["can_import"] is False
    assert conflict_preview["items"][0]["state"] == "conflict"
    assert any(error["code"] == "identity_conflict" for error in conflict_preview["errors"])

    cancel_workspace = tmp_path / "cancel-workspace"
    service = CuratedImportService(cancel_workspace)
    preview = service.preview(source)
    with pytest.raises(CuratedImportError) as error:
        service.commit(preview["preview_id"], cancel_check=lambda: True)
    assert error.value.code == "cancelled"
    assert not (cancel_workspace / "data/curated/example__project/run-001").exists()
