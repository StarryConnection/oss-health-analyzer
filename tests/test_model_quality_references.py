"""Blind M3 reference-material generation tests using synthetic curated runs only."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest

from project_health.analytics.platform_validation import REFERENCE_FIELDS
from project_health.platforms import repository_identity
from scripts import prepare_model_quality_references as references


def _month_offset(period: str, offset: int) -> str:
    year, month = map(int, period.split("-"))
    value = year * 12 + month - 1 + offset
    return f"{value // 12:04d}-{value % 12 + 1:02d}"


def _design(root: Path) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    development = list(references.DEVELOPMENT_REPOSITORIES)
    validation = list(references.VALIDATION_REPOSITORIES)
    value = {
        "protocol_version": "model-quality-v1",
        "latest_complete_period": "2026-09",
        "development": {
            "repositories": development,
            "start": "2024-10",
            "end": "2025-09",
            "history_start": "2024-07",
        },
        "validation": {
            "repositories": validation,
            "start": "2025-10",
            "end": "2026-09",
            "history_start": "2025-07",
        },
        "split_unit": "repository_family",
        "history_months": 3,
        "identity_registry": {
            repo: repository_identity("github", "https://github.com", 1000 + index, repo, "public")
            for index, repo in enumerate(development + validation)
        },
        "legacy_run_bindings": {},
    }
    value["design_signature"] = references._canonical_sha256(value)
    (root / "research").mkdir(parents=True, exist_ok=True)
    (root / "research" / "design-identity-freeze.json").write_text(
        json.dumps(value), encoding="utf-8"
    )
    return value


def _source(start: str, end: str) -> dict:
    resources = {}
    for name in ("commits", "issues", "pull_requests", "contributors", "releases"):
        resources[name] = {
            "collection": {
                "status": "success", "page_count": 1, "fetched": 0,
                "written": 0, "skipped": 0,
            },
            "processing": {
                "status": "success", "input_records": 0, "written": 0,
                "invalid": 0, "duplicates": 0, "skipped": 0,
                "invalid_reasons": {},
            },
        }
    return {
        "schema_version": 1,
        "requested_window": {
            "start": f"{start}-01T00:00:00Z",
            "end_exclusive": f"{end}-01T00:00:00Z",
        },
        "resources": resources,
    }


def _create_run(
    root: Path,
    repo: str,
    run_id: str = "synthetic-m3-run",
    *,
    omit_source: bool = False,
    omit_last_metric: bool = False,
    mismatch_repo: bool = False,
) -> tuple[str, int]:
    owner, name = repo.split("/", 1)
    relative = f"research/pilot/curated/{owner}__{name}/{run_id}"
    run_dir = root / relative
    run_dir.mkdir(parents=True)
    periods = [_month_offset("2024-07", index) for index in range(15)]
    if omit_last_metric:
        periods.pop()
    report_repo = "attacker/wrong-project" if mismatch_repo else repo
    rows = []
    for index, period in enumerate(periods):
        start = f"{period}-01T00:00:00Z"
        end_month = _month_offset(period, 1)
        row = {
            "schema_version": 1,
            "repo": report_repo,
            "source_run_id": run_id,
            "period": period,
            "period_start": start,
            "period_end": f"{end_month}-01T00:00:00Z",
            "commit_count": 0 if index == 0 else 1,
            "issue_opened_count": 0,
            "issue_closed_count": 0,
            "pr_opened_count": 0,
            "pr_closed_count": 0,
            "pr_merged_count": 0,
            "active_contributor_count": 0,
            "release_count": 0,
            "issue_closed_duration_sample_count": 0,
            "pr_merged_duration_sample_count": 0,
            "pr_merge_rate": None,
            "issue_closed_median_days": None,
            "pr_merged_median_days": None,
        }
        rows.append(row)
    source = _source("2024-07", "2025-10")
    summary = {
        "schema_version": 1,
        "repo": report_repo,
        "source_run_id": run_id,
        "generated_at": "2026-10-01T00:00:00Z",
        "granularity": "month",
        "period_start": rows[0]["period_start"],
        "period_end": rows[-1]["period_end"],
        "period_count": len(rows),
        "totals": {
            "commit_count": 0, "issue_opened_count": 0, "issue_closed_count": 0,
            "pr_opened_count": 0, "pr_closed_count": 0, "pr_merged_count": 0,
            "release_count": 0, "pr_merge_rate": None, "active_contributor_peak": 0,
            "issue_closed_duration_sample_count": 0, "pr_merged_duration_sample_count": 0,
        },
        "snapshot": {"contributor_count": 0, "contribution_total": 0, "collected_at": None},
    }
    if not omit_source:
        summary["source"] = source
    (run_dir / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (run_dir / "metrics.jsonl").write_text(
        "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows), encoding="utf-8"
    )
    # These opaque bytes must only be hashed, never parsed or exposed as labels.
    for filename in ("health.json", "health-calibrated.json", "health-candidate-v1.json"):
        (run_dir / filename).write_text(
            '{"model":"DO_NOT_READ_MODEL_ID","score":999,"weight":0.99}', encoding="utf-8"
        )
    return relative, len(rows)


def _write_pilot(root: Path, successful: dict[str, tuple[str, int]] | None = None) -> None:
    successful = successful or {}
    design_bytes = (root / "research/design-identity-freeze.json").read_bytes()
    design = json.loads(design_bytes)
    items, bindings = [], {}
    for repo in references.PILOT_REPOSITORIES:
        if repo in successful:
            path, count = successful[repo]
            run_id = path.rsplit("/", 1)[-1]
            material = [(root / path / name).read_bytes() for name in
                        ("summary.json", "metrics.jsonl", *references._MODEL_FILES.values(), references._CANDIDATE_FILE)]
            source_digest = references._sha256(b"\0".join(material))
            summary = json.loads(material[0])
            rows = [json.loads(line) for line in material[1].splitlines()]
            items.append({
                "repo": repo, "status": "success", "source_run_id": run_id,
                "curated_directory": path, "period_count": count,
                "source_status": references.coverage_summary_status(summary, rows),
                "source_evidence_sha256": source_digest,
            })
            bindings[references._canonical_sha256({"repo": repo, "source_run_id": run_id})] = {
                "repository_identity": design["identity_registry"][repo],
                "source_evidence_sha256": source_digest,
            }
        else:
            items.append({"repo": repo, "status": "failed"})
    report = {"schema_version": 1, "kind": "model-quality-public-pilot",
              "scope_design_sha256": references._sha256(design_bytes),
              "repositories": list(references.PILOT_REPOSITORIES),
              "status": "partial_failure", "items": items}
    if bindings:
        frozen = {**design, "parent_identity_scope_sha256": references._sha256(design_bytes),
                  "legacy_run_bindings": bindings}
        frozen.pop("design_signature")
        frozen["design_signature"] = references._canonical_sha256(frozen)
        (root / "research/design-pilot-inputs-freeze.json").write_text(json.dumps(frozen), encoding="utf-8")
        report["bound_scope"] = "research/design-pilot-inputs-freeze.json"
    (root / "outputs").mkdir(parents=True, exist_ok=True)
    (root / "outputs/m3-pilot.json").write_text(json.dumps(report), encoding="utf-8")


def _csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def test_empty_pilot_writes_144_pending_assignments_and_header_only_official_references(tmp_path: Path) -> None:
    root = tmp_path / "empty-evidence"
    _design(root)
    _write_pilot(root)
    output = references.prepare_references(root)

    fields, planned = _csv_rows(output / "planned-assignment.csv")
    assert len(planned) == 144
    assert {row["assignment_status"] for row in planned} == {"not_collected"}
    for reviewer in ("reviewer-1.csv", "reviewer-2.csv"):
        review_fields, rows = _csv_rows(output / reviewer)
        assert len(rows) == 144
        assert all(row["reviewer_slot"] == reviewer[:-4] for row in rows)
        assert all(row["expert_level"] == row["confidence"] == row["reason"] == row["annotator_token"] == "" for row in rows)
        assert all(row["commit_count"] == row["pr_merge_rate"] == "" for row in rows)
        assert "DO_NOT_READ_MODEL_ID" not in (output / reviewer).read_text(encoding="utf-8-sig")
        assert "baseline-v1" not in ",".join(review_fields)
    official_fields, official = _csv_rows(output / "references.csv")
    assert tuple(official_fields) == REFERENCE_FIELDS
    assert official == []
    assert set(fields) >= {"sample_id", "assignment_status", "period"}


def test_success_run_creates_only_12_official_periods_with_same_run_history_context(tmp_path: Path) -> None:
    root = tmp_path / "success-evidence"
    _design(root)
    repo = references.DEVELOPMENT_REPOSITORIES[0]
    relative, count = _create_run(root, repo)
    assert count == 15
    _write_pilot(root, {repo: (relative, count)})
    output = references.prepare_references(root)

    official_fields, official = _csv_rows(output / "references.csv")
    assert tuple(official_fields) == REFERENCE_FIELDS
    assert len(official) == 12
    assert all(row["reference_status"] == "pending" for row in official)
    assert all(all(row[field] == "" for field in REFERENCE_FIELDS[2:]) for row in official)
    _, rows = _csv_rows(output / "reviewer-1.csv")
    sample = next(row for row in rows if row["repo"] == repo and row["period"] == "2024-10")
    assert sample["history_1_period"] == "2024-07"
    assert sample["history_1_commit_count"] == "0"
    assert sample["pr_merge_rate"] == "null"
    assert sample["assignment_status"] == "source_full_metrics_present"
    assert sample["material_preparation_source"] == references._MATERIAL_SOURCE
    assert all(sample[field] == "" for field in ("expert_level", "confidence", "reason", "annotator_token"))
    assert sum(row["repo"] == repo for row in rows) == 12
    assert "split" not in rows[0] and "source_run_id" not in rows[0]
    final = next(row for row in rows if row["repo"] == repo and row["period"] == "2025-09")
    assert [final[f"history_{i}_period"] for i in (1, 2, 3)] == ["2025-06", "2025-07", "2025-08"]
    assert not any("DO_NOT_READ_MODEL_ID" in (output / name).read_text(encoding="utf-8-sig")
                   for name in ("reviewer-1.csv", "reviewer-2.csv", "references.csv", "planned-assignment.csv"))

    reviewer_fields_1, reviewer_1 = _csv_rows(output / "reviewer-1.csv")
    reviewer_fields_2, reviewer_2 = _csv_rows(output / "reviewer-2.csv")
    assert reviewer_fields_1 == reviewer_fields_2
    for first, second in zip(reviewer_1, reviewer_2):
        assert first["reviewer_slot"] == "reviewer-1"
        assert second["reviewer_slot"] == "reviewer-2"
        assert {key: value for key, value in first.items() if key != "reviewer_slot"} == {
            key: value for key, value in second.items() if key != "reviewer_slot"
        }

    index = json.loads((output / "selected-samples.json").read_text(encoding="utf-8"))
    assert index["selected_evaluation_sample_count"] == 12
    assert index["identity_and_exposure_audit"] == "not_asserted_by_reference_preparation"
    assert all(sample["relative_curated_directory"] == relative for sample in index["samples"])
    assert all(sample["source_run_id"] == "synthetic-m3-run" for sample in index["samples"])


def test_missing_metric_row_is_pending_and_not_zero(tmp_path: Path) -> None:
    root = tmp_path / "missing-metric-evidence"
    _design(root)
    repo = references.DEVELOPMENT_REPOSITORIES[0]
    relative, count = _create_run(root, repo, omit_last_metric=True)
    _write_pilot(root, {repo: (relative, count)})
    output = references.prepare_references(root)

    _, planned = _csv_rows(output / "planned-assignment.csv")
    missing = next(row for row in planned if row["repo"] == repo and row["period"] == "2025-09")
    assert missing["assignment_status"] == "metric_missing"
    assert missing["metric_row_present"] == "false"
    assert missing["period_coverage_status"] == "full"
    _, reviewer_rows = _csv_rows(output / "reviewer-1.csv")
    missing_review = next(row for row in reviewer_rows if row["repo"] == repo and row["period"] == "2025-09")
    assert missing_review["commit_count"] == ""
    _, official = _csv_rows(output / "references.csv")
    pending = next(row for row in official if row["sample_id"] == missing["sample_id"])
    assert pending["reference_status"] == "pending"


def test_partial_source_coverage_remains_partial(tmp_path: Path) -> None:
    root = tmp_path / "partial-source-evidence"
    _design(root)
    repo = references.DEVELOPMENT_REPOSITORIES[0]
    relative, count = _create_run(root, repo)
    summary = json.loads((root / relative / "summary.json").read_text(encoding="utf-8"))
    summary["source"]["requested_window"]["start"] = "2024-07-02T00:00:00Z"
    (root / relative / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    _write_pilot(root, {repo: (relative, count)})
    output = references.prepare_references(root)

    _, planned = _csv_rows(output / "planned-assignment.csv")
    sample = next(row for row in planned if row["repo"] == repo and row["period"] == "2024-10")
    assert sample["assignment_status"] == "source_partial"
    assert sample["run_coverage_status"] == "partial"


def test_source_unknown_is_explicit_even_when_metric_row_exists(tmp_path: Path) -> None:
    root = tmp_path / "unknown-source-evidence"
    _design(root)
    repo = references.DEVELOPMENT_REPOSITORIES[0]
    relative, count = _create_run(root, repo, omit_source=True)
    _write_pilot(root, {repo: (relative, count)})
    output = references.prepare_references(root)

    _, planned = _csv_rows(output / "planned-assignment.csv")
    sample = next(row for row in planned if row["repo"] == repo and row["period"] == "2024-10")
    assert sample["assignment_status"] == "source_unknown"
    assert sample["run_coverage_status"] == "unknown"
    assert sample["metric_row_present"] == "true"
    _, review_rows = _csv_rows(output / "reviewer-1.csv")
    evidence = next(row for row in review_rows if row["repo"] == repo and row["period"] == "2024-10")
    assert evidence["commit_count"] == "1"


def test_fixed_curated_path_and_run_identity_are_enforced(tmp_path: Path) -> None:
    root = tmp_path / "unsafe-evidence"
    _design(root)
    repo = references.DEVELOPMENT_REPOSITORIES[0]
    relative, count = _create_run(root, repo)
    _write_pilot(root, {repo: (relative, count)})
    pilot_path = root / "outputs" / "m3-pilot.json"
    pilot = json.loads(pilot_path.read_text(encoding="utf-8"))
    pilot["items"][0]["curated_directory"] = "research/pilot/curated/../../elsewhere/run"
    pilot_path.write_text(json.dumps(pilot), encoding="utf-8")
    with pytest.raises(references.ReferencePreparationError, match="fixed repo/run path"):
        references.prepare_references(root)
    assert not (root / "research" / "references").exists()

    pilot["items"][0]["curated_directory"] = relative
    pilot_path.write_text(json.dumps(pilot), encoding="utf-8")
    summary = root / relative / "summary.json"
    value = json.loads(summary.read_text(encoding="utf-8"))
    value["source_run_id"] = "different-run"
    summary.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(references.ReferencePreparationError, match="identity or schema"):
        references.prepare_references(root)

    other_root = tmp_path / "mismatched-repo-evidence"
    _design(other_root)
    wrong_relative, wrong_count = _create_run(other_root, repo, mismatch_repo=True)
    _write_pilot(other_root, {repo: (wrong_relative, wrong_count)})
    with pytest.raises(references.ReferencePreparationError, match="identity or schema"):
        references.prepare_references(other_root)


def test_linked_curated_file_and_existing_output_are_rejected(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / "linked-evidence"
    _design(root)
    repo = references.DEVELOPMENT_REPOSITORIES[0]
    relative, count = _create_run(root, repo)
    _write_pilot(root, {repo: (relative, count)})
    linked = root / relative / "summary.json"
    real_check = references._is_link_or_junction
    monkeypatch.setattr(
        references,
        "_is_link_or_junction",
        lambda path: Path(path) == linked or real_check(path),
    )
    with pytest.raises(references.ReferencePreparationError, match="unlinked regular file"):
        references.prepare_references(root)
    monkeypatch.setattr(references, "_is_link_or_junction", real_check)

    target = root / "research" / "references"
    target.mkdir()
    marker = target / "keep.txt"
    marker.write_text("preserve", encoding="utf-8")
    with pytest.raises(references.ReferencePreparationError, match="already exists"):
        references.prepare_references(root)
    assert marker.read_text(encoding="utf-8") == "preserve"


def test_csv_formula_injection_is_escaped() -> None:
    payload = references._csv_bytes(["cell"], [{"cell": " =HYPERLINK(\"https://example.test\")"}])
    text = payload.decode("utf-8-sig")
    assert "' =HYPERLINK" in text
    parsed = list(csv.DictReader(io.StringIO(text, newline="")))
    assert parsed[0]["cell"].startswith("' ")


@pytest.mark.parametrize("field,value", [("schema_version", True), ("schema_version", 2),
    ("kind", "different-pilot"), ("scope_design_sha256", "a" * 64),
    ("repositories", list(references.DEVELOPMENT_REPOSITORIES))])
def test_report_envelope_is_bound_to_fixed_pilot(tmp_path, field, value):
    root = tmp_path / "evidence"
    _design(root); _write_pilot(root)
    path = root / "outputs/m3-pilot.json"
    report = json.loads(path.read_text()); report[field] = value
    path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(references.ReferencePreparationError, match="frozen scope"):
        references.prepare_references(root)
    assert not (root / "research/references").exists()


@pytest.mark.parametrize("repo", [references.DEVELOPMENT_REPOSITORIES[2], references.VALIDATION_REPOSITORIES[0]])
def test_success_cannot_import_uncollected_development_or_validation_repo(tmp_path, repo):
    root = tmp_path / "evidence"
    _design(root); _write_pilot(root)
    path = root / "outputs/m3-pilot.json"
    report = json.loads(path.read_text()); report["items"][0] = {"repo": repo, "status": "success"}
    path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(references.ReferencePreparationError, match="unknown or duplicated"):
        references.prepare_references(root)
    assert not (root / "research/references").exists()


@pytest.mark.parametrize("filename", ["summary.json", "metrics.jsonl", "health.json", "health-calibrated.json", "health-candidate-v1.json"])
def test_every_frozen_source_byte_is_checked_before_material_creation(tmp_path, filename):
    root = tmp_path / "evidence"
    _design(root); repo = references.PILOT_REPOSITORIES[0]
    relative, count = _create_run(root, repo); _write_pilot(root, {repo: (relative, count)})
    path = root / relative / filename
    body = path.read_bytes()
    path.write_bytes(b" " + body if filename == "metrics.jsonl" else body + b"\n")  # Valid JSON whitespace, not an extra JSONL row.
    with pytest.raises(references.ReferencePreparationError, match="frozen bytes"):
        references.prepare_references(root)
    assert not (root / "research/references").exists()


@pytest.mark.parametrize("change", ["parent", "identity", "binding_digest", "missing_binding", "signature", "missing_file", "redirect"])
def test_m3_freeze_binding_cannot_be_replaced_or_redirected(tmp_path, change):
    root = tmp_path / "evidence"
    _design(root); repo = references.PILOT_REPOSITORIES[0]
    relative, count = _create_run(root, repo); _write_pilot(root, {repo: (relative, count)})
    path = root / "research/design-pilot-inputs-freeze.json"
    frozen = json.loads(path.read_text())
    key = next(iter(frozen["legacy_run_bindings"]))
    if change == "parent": frozen["parent_identity_scope_sha256"] = "a" * 64
    elif change == "identity": frozen["legacy_run_bindings"][key]["repository_identity"] = frozen["identity_registry"][references.PILOT_REPOSITORIES[1]]
    elif change == "binding_digest": frozen["legacy_run_bindings"][key]["source_evidence_sha256"] = "a" * 64
    elif change == "missing_binding": frozen["legacy_run_bindings"] = {}
    elif change == "signature": frozen["design_signature"] = "a" * 64
    elif change == "missing_file": path.unlink()
    elif change == "redirect":
        report_path = root / "outputs/m3-pilot.json"; report = json.loads(report_path.read_text())
        report["bound_scope"] = "../different.json"; report_path.write_text(json.dumps(report), encoding="utf-8")
    if change not in {"signature", "missing_file", "redirect"}:
        frozen.pop("design_signature"); frozen["design_signature"] = references._canonical_sha256(frozen)
    if change not in {"missing_file", "redirect"}: path.write_text(json.dumps(frozen), encoding="utf-8")
    with pytest.raises(references.ReferencePreparationError): references.prepare_references(root)
    assert not (root / "research/references").exists()
