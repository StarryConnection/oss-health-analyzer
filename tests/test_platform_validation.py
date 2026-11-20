"""Synthetic contract and end-to-end tests for platform validation."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from project_health.analytics.annotations import EVALUATION_LEVELS
from project_health.analytics.health import calculate_health
from project_health.analytics.metrics import calculate_metrics
from project_health.analytics.platform_validation import (
    PROTOCOL_VERSION,
    REFERENCE_FIELDS,
    REFERENCE_VERSION,
    STUDY_KIND,
    PlatformValidationError,
    _read_references,
    _validate_study,
    _build_model_results,
    _metric_row_is_zero,
    evaluate_platform_validation,
    repository_group_key,
    write_platform_validation_report,
)
from project_health.platforms import repository_identity
from project_health.processing.normalizer import process_run


_START = "2024-01-01T00:00:00Z"
_END = "2024-02-01T00:00:00Z"
_RESOURCE_FILES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows),
        encoding="utf-8",
    )


def _model_config(path: Path, *, baseline_trend: float = 5.0) -> Path:
    common = {
        "activity_caps": {
            "commit_count": 10,
            "issue_opened_count": 10,
            "pr_opened_count": 10,
            "release_count": 1,
        },
        "active_contributor_cap": 5,
        "duration_cap_days": 30,
        "level_thresholds": {"healthy": 80, "stable": 60, "warning": 40},
    }
    value = {
        "schema_version": 1,
        "models": {
            "baseline-v1": {
                **common,
                "component_weights": {
                    "activity": 0.4,
                    "collaboration": 0.35,
                    "responsiveness": 0.25,
                },
                "trend_threshold": baseline_trend,
            },
            "calibrated-v1": {
                **common,
                "component_weights": {
                    "activity": 0.35,
                    "collaboration": 0.35,
                    "responsiveness": 0.30,
                },
                "trend_threshold": 5,
            },
        },
    }
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def _create_curated_run(
    base: Path,
    *,
    platform: str = "gitee",
    instance_url: str = "https://gitee.com",
    repo: str = "owner/project",
    remote_id: int = 314159,
    run_id: str = "synthetic-run-01",
    commit_count: int = 1,
    baseline_trend: float = 5.0,
    incomplete_resource: str | None = None,
) -> tuple[Path, dict[str, Any]]:
    identity = repository_identity(platform, instance_url, remote_id, repo, "public")
    raw_dir = base / "raw" / identity["repository_id"] / run_id
    raw_dir.mkdir(parents=True)
    if platform == "gitlab":
        commits = [
            {
                "id": f"synthetic-commit-{index}",
                "short_id": f"synthetic-{index}",
                "title": "Synthetic fixture",
                "message": "Synthetic fixture",
                "author_name": "Synthetic Author",
                "author_email": "author@example.test",
                "committer_name": "Synthetic Committer",
                "committer_email": "committer@example.test",
                "authored_date": f"2024-01-{index:02d}T00:00:00Z",
                "committed_date": f"2024-01-{index:02d}T00:00:00Z",
            }
            for index in range(1, commit_count + 1)
        ]
    else:
        commits = [
            {
                "sha": f"synthetic-commit-{index}",
                "commit": {
                    "author": {
                        "name": "Synthetic Author",
                        "date": f"2024-01-{index:02d}T00:00:00Z",
                    },
                    "committer": {
                        "name": "Synthetic Committer",
                        "date": f"2024-01-{index:02d}T00:00:00Z",
                    },
                    "message": "Synthetic fixture",
                },
                "author": {"id": 7, "login": "fixture-author"},
            }
            for index in range(1, commit_count + 1)
        ]
    records: dict[str, list[dict[str, Any]]] = {
        "commits": commits,
        "issues": [],
        "pull_requests": [],
        "contributors": (
            [{"id": 7, "login": "fixture-author", "contributions": commit_count}]
            if commit_count
            else []
        ),
        "releases": [],
    }
    resources: dict[str, Any] = {
        "repository": {"status": "complete", "fetched": 1, "written": 1}
    }
    for name, filename in _RESOURCE_FILES.items():
        rows = records[name]
        _write_jsonl(raw_dir / filename, rows)
        resource_status = "incomplete" if name == incomplete_resource else "complete"
        resource: dict[str, Any] = {
            "status": resource_status,
            "pages": 1,
            "requests": 1,
            "fetched": len(rows),
            "written": len(rows),
            "skipped": 0,
            "end_reached": resource_status == "complete",
            "time_field": {
                "commits": "authored_date" if platform == "gitlab" else "author_time",
                "issues": "created_at",
                "pull_requests": "created_at",
                "contributors": "snapshot",
                "releases": "released_at" if platform == "gitlab" else "published_at",
            }[name],
        }
        if resource_status != "complete":
            resource["reason"] = "synthetic_page_limit"
        if name == "contributors":
            resource["snapshot_at"] = "2024-02-01T01:00:00Z"
        if name == "commits":
            resource["state_requests"] = {
                "default_branch": {
                    "status": "complete",
                    "requests": 1,
                    "pages": 1,
                    "fetched": len(rows),
                    "end_reached": True,
                }
            }
        if name in {"issues", "pull_requests"}:
            labels = (
                ("all",)
                if platform == "gitlab"
                else ("open", "progressing", "closed", "rejected")
                if name == "issues"
                else ("open", "closed", "merged")
            )
            resource["state_requests"] = {
                label: {
                    "status": "complete",
                    "requests": 1,
                    "pages": 1,
                    "fetched": 0,
                    "end_reached": True,
                }
                for label in labels
            }
            resource["pages"] = len(labels)
            resource["requests"] = len(labels)
        resources[name] = resource

    (raw_dir / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "status": "partial_failure" if incomplete_resource else "success",
                "repo": identity["path"],
                "repository_identity": identity,
                "source_run_id": run_id,
                "since": "2024-01-01",
                "until": "2024-01-31",
                "window": {"start": _START, "end_exclusive": _END},
                "api_url": instance_url,
                "started_at": "2024-02-01T00:59:00Z",
                "completed_at": "2024-02-01T01:00:00Z",
                "resources": resources,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    processed = process_run(raw_dir, base / "processed")
    curated = calculate_metrics(processed, base / "curated")
    config = _model_config(base / f"models-{run_id}.json", baseline_trend=baseline_trend)
    calculate_health(curated, model_name="baseline-v1", config_file=config)
    calculate_health(curated, model_name="calibrated-v1", config_file=config)
    summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
    return curated, summary


def _sample(
    *, sample_id: str, repo: str, run_id: str, identity: dict[str, Any]
) -> dict[str, Any]:
    return {
        "sample_id": sample_id,
        "repo": repo,
        "source_run_id": run_id,
        "period": "2024-01",
        "curated_schema_version": 2,
        "repository_identity": identity,
    }


def _write_study(path: Path, samples: list[dict[str, Any]]) -> Path:
    groups = {
        repository_group_key(
            curated_schema_version=sample["curated_schema_version"],
            repo=sample["repo"],
            repository_identity=sample.get("repository_identity"),
        ): "validation"
        for sample in samples
    }
    opaque = hashlib.sha256(b"synthetic-study").hexdigest()[:16]
    path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "kind": STUDY_KIND,
                "study_id": f"study-{opaque}",
                "protocol_version": PROTOCOL_VERSION,
                "reference_version": REFERENCE_VERSION,
                "window": {"start": _START, "end_exclusive": _END},
                "split": {
                    "split_version": 1,
                    "assignment_version": "explicit-group-temporal-v1",
                    "temporal_cutoff": "2024-01",
                    "groups": groups,
                },
                "samples": samples,
                "synthetic_fixture": True,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return path


def _write_references(path: Path, rows: list[tuple[str, str, str]]) -> Path:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(REFERENCE_FIELDS)
    for sample_id, level, suffix in rows:
        writer.writerow(
            (sample_id, "provided", "synthetic_fixture", level, "1.0", f"a-{suffix:0<16}")
        )
    path.write_text(output.getvalue(), encoding="utf-8", newline="")
    return path


def _copy_as_legacy_v1(source_run: Path, curated_root: Path, repo: str) -> Path:
    run_id = source_run.name
    target = curated_root / repo.replace("/", "__", 1) / run_id
    target.mkdir(parents=True)
    summary = json.loads((source_run / "summary.json").read_text(encoding="utf-8"))
    summary["schema_version"] = 1
    summary["repo"] = repo
    summary.pop("repository_identity")
    summary.pop("source")
    summary.pop("commit_activity")
    (target / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    rows = [
        json.loads(line)
        for line in (source_run / "metrics.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    for row in rows:
        row.pop("repository_id")
        row["schema_version"] = 1
        row["repo"] = repo
    _write_jsonl(target / "metrics.jsonl", rows)
    for filename in ("health.json", "health-calibrated.json"):
        health = json.loads((source_run / filename).read_text(encoding="utf-8"))
        health["schema_version"] = 1
        health["repo"] = repo
        health.pop("repository_identity")
        health.pop("source")
        if filename == "health.json":
            health["model"].pop("active_contributor_cap")
        (target / filename).write_text(json.dumps(health), encoding="utf-8")
    return target


def test_v2_validation_uses_frozen_health_parameters_and_aggregate_confusion(
    tmp_path: Path,
) -> None:
    base_run, base_summary = _create_curated_run(tmp_path / "fixture-a")
    second_run, second_summary = _create_curated_run(
        tmp_path / "fixture-b",
        repo="owner/other",
        remote_id=271828,
        run_id="synthetic-run-02",
        commit_count=0,
        baseline_trend=6.0,
    )
    assert base_summary["repository_identity"]["repository_id"] != second_summary["repository_identity"]["repository_id"]

    base_health = json.loads((base_run / "health.json").read_text(encoding="utf-8"))
    second_health = json.loads((second_run / "health.json").read_text(encoding="utf-8"))
    base_level = base_health["periods"][0]["level"]
    second_level = second_health["periods"][0]["level"]
    assert base_level in EVALUATION_LEVELS
    assert second_level in EVALUATION_LEVELS

    samples = [
        _sample(
            sample_id="sample-a",
            repo=base_summary["repo"],
            run_id=base_summary["source_run_id"],
            identity=base_summary["repository_identity"],
        ),
        _sample(
            sample_id="sample-b",
            repo=second_summary["repo"],
            run_id=second_summary["source_run_id"],
            identity=second_summary["repository_identity"],
        ),
    ]
    study = _write_study(tmp_path / "study-manifest.json", samples)
    references = _write_references(
        tmp_path / "references.csv",
        [("sample-a", base_level, "0000000000000001"), ("sample-b", second_level, "0000000000000002")],
    )

    # The selected curated root contains both explicit identity directories.
    curated_root = tmp_path / "curated-all"
    curated_root.mkdir()
    import shutil

    for source_run in (base_run, second_run):
        relative = source_run.relative_to(source_run.parents[1])
        target = curated_root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source_run, target)
    report = evaluate_platform_validation(
        study,
        curated_root,
        references,
        generated_at=datetime(2026, 10, 12, tzinfo=timezone.utc),
    )
    assert report["models"]["baseline-v1"]["parameter_signature_count"] == 2
    assert len(report["model_results"]["baseline-v1"]) == 2
    assert all(group["sample_count"] == 1 for group in report["model_results"]["baseline-v1"])
    baseline_groups = report["model_results"]["baseline-v1"]
    assert all(group["accuracy"] == 1.0 for group in baseline_groups)
    assert all(
        sum(group["confusion_matrix"]["rows"][index][index] for index in range(4)) == 1
        for group in baseline_groups
    )
    assert report["confidence_intervals"] == {
        "status": "unavailable",
        "value": None,
        "reason_code": "cluster_bootstrap_not_implemented",
    }
    serialized = json.dumps(report)
    for private_value in (
        "owner/project",
        "owner/other",
        "sample-a",
        "sample-b",
        "fixture-author",
    ):
        assert private_value not in serialized


def test_v2_same_path_and_remote_id_from_different_instances_read_separately(
    tmp_path: Path,
) -> None:
    import shutil

    first_run, first_summary = _create_curated_run(
        tmp_path / "instance-a",
        platform="gitlab",
        instance_url="https://gitlab-a.example.test",
        repo="team/project",
        remote_id=73,
        run_id="synthetic-run-a",
        commit_count=0,
    )
    second_run, second_summary = _create_curated_run(
        tmp_path / "instance-b",
        platform="gitlab",
        instance_url="https://gitlab-b.example.test",
        repo="team/project",
        remote_id=73,
        run_id="synthetic-run-b",
        commit_count=0,
    )
    first_identity = first_summary["repository_identity"]
    second_identity = second_summary["repository_identity"]
    assert first_summary["repo"] == second_summary["repo"] == "team/project"
    assert first_identity["remote_id"] == second_identity["remote_id"]
    assert first_identity["repository_id"] != second_identity["repository_id"]

    curated_root = tmp_path / "curated-all"
    curated_root.mkdir()
    for source_run in (first_run, second_run):
        relative = source_run.relative_to(source_run.parents[1])
        shutil.copytree(source_run, curated_root / relative)

    samples = [
        _sample(
            sample_id="instance-a-sample",
            repo=first_summary["repo"],
            run_id=first_summary["source_run_id"],
            identity=first_identity,
        ),
        _sample(
            sample_id="instance-b-sample",
            repo=second_summary["repo"],
            run_id=second_summary["source_run_id"],
            identity=second_identity,
        ),
    ]
    study = _write_study(tmp_path / "study-manifest.json", samples)
    first_level = json.loads((first_run / "health.json").read_text(encoding="utf-8"))["periods"][0]["level"]
    second_level = json.loads((second_run / "health.json").read_text(encoding="utf-8"))["periods"][0]["level"]
    references = _write_references(
        tmp_path / "references.csv",
        [
            ("instance-a-sample", first_level, "0000000000000001"),
            ("instance-b-sample", second_level, "0000000000000002"),
        ],
    )

    report = evaluate_platform_validation(
        study,
        curated_root,
        references,
        generated_at=datetime(2026, 10, 12, tzinfo=timezone.utc),
    )

    assert report["status"] == "draft"
    assert report["decision"] == "not_assessed"
    assert report["calibration_status"] == "unvalidated"
    assert report["sample_counts"]["repository_group_count"] == 2
    assert report["sample_counts"]["platform_sample_counts"]["gitlab"] == 2
    assert report["model_results"]["baseline-v1"][0]["sample_count"] == 2
    serialized = json.dumps(report)
    for private_value in (
        "team/project",
        "gitlab-a.example.test",
        "gitlab-b.example.test",
    ):
        assert private_value not in serialized
    assert '"remote_id": "73"' not in serialized
    assert '"repository_identity"' not in serialized


def test_missing_reference_is_insufficient_and_metric_null_is_not_zero(
    tmp_path: Path,
) -> None:
    curated, summary = _create_curated_run(tmp_path / "empty", commit_count=0)
    samples = [
        _sample(
            sample_id="empty-sample",
            repo=summary["repo"],
            run_id=summary["source_run_id"],
            identity=summary["repository_identity"],
        )
    ]
    study = _write_study(tmp_path / "study-manifest.json", samples)
    report = evaluate_platform_validation(
        study,
        tmp_path / "empty" / "curated",
        generated_at=datetime(2026, 10, 12, tzinfo=timezone.utc),
    )
    assert report["status"] == "insufficient"
    assert report["decision"] == "not_assessed"
    assert report["calibration_status"] == "unvalidated"
    assert report["references"]["usable_validation_consensus_count"] == 0
    assert report["references"]["explicit_pending_row_count"] == 0
    assert report["model_results"]["baseline-v1"] == []
    assert report["confidence_intervals"]["value"] is None

    pending_dir = tmp_path / "pending-reference-bundle"
    pending_dir.mkdir()
    pending_path = pending_dir / "references.csv"
    pending_csv = io.StringIO(newline="")
    pending_writer = csv.writer(pending_csv, lineterminator="\n")
    pending_writer.writerow(REFERENCE_FIELDS)
    pending_writer.writerow(("empty-sample", "pending", "", "", "", ""))
    pending_path.write_text(pending_csv.getvalue(), encoding="utf-8", newline="")
    pending_report = evaluate_platform_validation(
        study,
        tmp_path / "empty" / "curated",
        pending_path,
        generated_at=datetime(2026, 10, 12, tzinfo=timezone.utc),
    )
    assert pending_report["status"] == "insufficient"
    assert pending_report["references"]["explicit_pending_row_count"] == 1
    assert pending_report["references"]["pending_validation_sample_count"] == 1
    assert pending_report["references"]["usable_validation_consensus_count"] == 0

    rows = [json.loads(line) for line in (curated / "metrics.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows
    assert rows[0]["commit_count"] == 0
    assert rows[0]["pr_merge_rate"] is None
    assert _metric_row_is_zero(rows[0]) is False
    assert report["sample_counts"]["metric_row_present_count"] == 1
    assert report["sample_counts"]["metric_row_missing_count"] == 0
    assert report["sample_counts"]["metric_row_with_null_values_count"] == 1
    assert report["sample_counts"]["complete_source_zero_metric_row_count"] == 0


def test_legacy_v1_run_remains_readable_with_unknown_source_coverage(tmp_path: Path) -> None:
    generated, _summary = _create_curated_run(tmp_path / "generated")
    curated_root = tmp_path / "legacy-curated"
    legacy_run = _copy_as_legacy_v1(generated, curated_root, "legacy/project")
    study_path = tmp_path / "study-manifest.json"
    key = repository_group_key(curated_schema_version=1, repo="legacy/project")
    study_path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "kind": STUDY_KIND,
                "study_id": "study-0123456789abcdef",
                "protocol_version": PROTOCOL_VERSION,
                "reference_version": None,
                "window": {"start": _START, "end_exclusive": _END},
                "split": {
                    "split_version": 1,
                    "assignment_version": "explicit-group-temporal-v1",
                    "temporal_cutoff": "2024-01",
                    "groups": {key: "validation"},
                },
                "samples": [
                    {
                        "sample_id": "legacy-sample",
                        "repo": "legacy/project",
                        "source_run_id": legacy_run.name,
                        "period": "2024-01",
                        "curated_schema_version": 1,
                    }
                ],
                "synthetic_fixture": True,
            }
        ),
        encoding="utf-8",
    )
    report = evaluate_platform_validation(
        study_path,
        curated_root,
        generated_at=datetime(2026, 10, 12, tzinfo=timezone.utc),
    )
    assert report["status"] == "insufficient"
    assert report["sample_counts"]["v1_sample_count"] == 1
    assert report["sample_counts"]["platform_sample_counts"]["legacy_v1"] == 1
    assert report["sample_counts"]["source_coverage_counts"]["unknown"] == 1
    assert report["model_results"]["baseline-v1"] == []
    assert report["models"]["baseline-v1"]["unknown_parameter_document_count"] == 1
    assert report["models"]["baseline-v1"]["parameter_signature_count"] == 0


def test_partial_v2_source_is_counted_but_never_scored_as_full(tmp_path: Path) -> None:
    curated, summary = _create_curated_run(
        tmp_path / "partial", incomplete_resource="releases"
    )
    health = json.loads((curated / "health.json").read_text(encoding="utf-8"))
    sample = _sample(
        sample_id="partial-sample",
        repo=summary["repo"],
        run_id=summary["source_run_id"],
        identity=summary["repository_identity"],
    )
    study = _write_study(tmp_path / "study-manifest.json", [sample])
    references = _write_references(
        tmp_path / "references.csv",
        [("partial-sample", health["periods"][0]["level"], "0000000000000001")],
    )
    report = evaluate_platform_validation(
        study,
        tmp_path / "partial" / "curated",
        references,
        generated_at=datetime(2026, 10, 12, tzinfo=timezone.utc),
    )
    assert report["status"] == "insufficient"
    assert report["sample_counts"]["source_coverage_counts"]["partial"] == 1
    assert report["models"]["baseline-v1"]["source_complete_sample_count"] == 0
    assert report["model_results"]["baseline-v1"] == []
    assert "source_coverage_excludes_samples" in report["limitations"]


def test_grouping_and_manifest_reject_identity_time_and_schema_leaks(tmp_path: Path) -> None:
    identity_a = repository_identity("gitlab", "https://gitlab.example.test", 42, "team/project", "public")
    renamed = repository_identity("gitlab", "https://gitlab.example.test", 42, "team/renamed", "private")
    identity_b = repository_identity("gitlab", "https://other.example.test", 42, "team/project", "public")
    key_a = repository_group_key(curated_schema_version=2, repo="team/project", repository_identity=identity_a)
    assert repository_group_key(curated_schema_version=2, repo="team/renamed", repository_identity=renamed) == key_a
    key_b = repository_group_key(curated_schema_version=2, repo="team/project", repository_identity=identity_b)
    assert key_a != key_b
    assert repository_group_key(curated_schema_version=1, repo="team/project") != key_a
    with pytest.raises(PlatformValidationError, match="curated_schema_unsupported"):
        repository_group_key(curated_schema_version=True, repo="team/project")
    with pytest.raises(PlatformValidationError, match="repository_identity_mismatch"):
        repository_group_key(
            curated_schema_version=2,
            repo="team/wrong-path",
            repository_identity=identity_a,
        )

    valid = _sample(sample_id="first", repo="team/project", run_id="run-first", identity=identity_a)
    duplicate = {**valid, "sample_id": "second", "source_run_id": "run-second"}
    manifest = json.loads(_write_study(tmp_path / "study-manifest.json", [valid]).read_text(encoding="utf-8"))
    manifest["samples"].append(duplicate)
    path = tmp_path / "study-manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(PlatformValidationError, match="duplicate_repository_month"):
        evaluate_platform_validation(path, tmp_path)

    legacy_key = repository_group_key(curated_schema_version=1, repo="old/project")
    mixed = {
        "schema_version": 2,
        "kind": STUDY_KIND,
        "study_id": "study-0123456789abcdef",
        "protocol_version": PROTOCOL_VERSION,
        "reference_version": None,
        "window": {"start": _START, "end_exclusive": _END},
        "split": {
            "split_version": 1,
            "assignment_version": "explicit-group-temporal-v1",
            "temporal_cutoff": "2024-01",
            "groups": {key_a: "validation", legacy_key: "validation"},
        },
        "samples": [
            valid,
            {
                "sample_id": "legacy",
                "repo": "old/project",
                "source_run_id": "legacy-run",
                "period": "2024-01",
                "curated_schema_version": 1,
            },
        ],
        "synthetic_fixture": True,
    }
    path.write_text(json.dumps(mixed), encoding="utf-8")
    with pytest.raises(PlatformValidationError, match="mixed_v1_v2_requires_identity_mapping"):
        evaluate_platform_validation(path, tmp_path)

    unsafe = _write_study(tmp_path / "study-manifest.json", [valid])
    invalid = json.loads(unsafe.read_text(encoding="utf-8"))
    invalid["samples"][0]["source_run_id"] = "../outside"
    unsafe.write_text(json.dumps(invalid), encoding="utf-8")
    with pytest.raises(PlatformValidationError, match="study_run_id_invalid"):
        evaluate_platform_validation(unsafe, tmp_path)

    leakage = _write_study(tmp_path / "study-manifest.json", [valid])
    split_invalid = json.loads(leakage.read_text(encoding="utf-8"))
    split_invalid["split"]["groups"][key_a] = "development"
    leakage.write_text(json.dumps(split_invalid), encoding="utf-8")
    with pytest.raises(PlatformValidationError, match="development_after_temporal_cutoff"):
        evaluate_platform_validation(leakage, tmp_path)

    validation_before_cutoff = _write_study(tmp_path / "study-manifest.json", [valid])
    split_invalid = json.loads(validation_before_cutoff.read_text(encoding="utf-8"))
    split_invalid["split"]["temporal_cutoff"] = "2024-02"
    validation_before_cutoff.write_text(json.dumps(split_invalid), encoding="utf-8")
    with pytest.raises(PlatformValidationError, match="validation_before_temporal_cutoff"):
        evaluate_platform_validation(validation_before_cutoff, tmp_path)

    bool_version = _write_study(tmp_path / "study-manifest.json", [valid])
    bool_manifest = json.loads(bool_version.read_text(encoding="utf-8"))
    bool_manifest["schema_version"] = True
    bool_version.write_text(json.dumps(bool_manifest), encoding="utf-8")
    with pytest.raises(PlatformValidationError, match="study_version_unsupported"):
        evaluate_platform_validation(bool_version, tmp_path)

    bool_sample_version = _write_study(tmp_path / "study-manifest.json", [valid])
    bool_manifest = json.loads(bool_sample_version.read_text(encoding="utf-8"))
    bool_manifest["samples"][0]["curated_schema_version"] = True
    bool_sample_version.write_text(json.dumps(bool_manifest), encoding="utf-8")
    with pytest.raises(PlatformValidationError, match="study_sample_fields_invalid"):
        evaluate_platform_validation(bool_sample_version, tmp_path)


def test_model_comparison_keeps_component_mismatches_out_of_paired_denominator() -> None:
    reference = {"sample": {"consensus_level": "healthy"}}
    sample = {
        "sample_id": "sample",
        "source_status": "full",
        "period_source_status": "full",
        "metric_row_present": True,
        "models": {
            "baseline-v1": {
                "parameter_signature": "a" * 64,
                "components": ("activity", "collaboration"),
                "level": "healthy",
            },
            "calibrated-v1": {
                "parameter_signature": "b" * 64,
                "components": ("activity",),
                "level": "healthy",
            },
        },
    }
    results, paired, _inventory, counts = _build_model_results([sample], reference)
    assert results["baseline-v1"][0]["sample_count"] == 1
    assert results["calibrated-v1"][0]["sample_count"] == 1
    assert paired == []
    assert counts["component_mismatch_count"] == 1


def test_ai_annotations_are_countable_but_never_used_as_reference(tmp_path: Path) -> None:
    _curated, summary = _create_curated_run(tmp_path / "ai-run")
    sample = _sample(
        sample_id="ai-only-sample",
        repo=summary["repo"],
        run_id=summary["source_run_id"],
        identity=summary["repository_identity"],
    )
    study_path = _write_study(tmp_path / "study-manifest.json", [sample])
    raw_study = json.loads(study_path.read_text(encoding="utf-8"))
    raw_study["synthetic_fixture"] = False
    study_path.write_text(json.dumps(raw_study), encoding="utf-8")
    study = _validate_study(raw_study)
    references = tmp_path / "references.csv"
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(REFERENCE_FIELDS)
    writer.writerow(
        ("ai-only-sample", "provided", "ai_generated", "healthy", "0.9", "a-0000000000000001")
    )
    references.write_text(output.getvalue(), encoding="utf-8", newline="")

    parsed = _read_references(references, study)
    assert parsed["records"] == []
    assert parsed["row_counts"]["ai_generated_rows"] == 1

    report = evaluate_platform_validation(
        study_path,
        tmp_path / "ai-run" / "curated",
        references,
        generated_at=datetime(2026, 10, 12, tzinfo=timezone.utc),
    )
    assert report["status"] == "insufficient"
    assert report["decision"] == "not_assessed"
    assert report["calibration_status"] == "unvalidated"
    assert report["references"]["provided_ai_annotation_count"] == 1
    assert report["references"]["usable_validation_consensus_count"] == 0
    assert report["model_results"]["baseline-v1"] == []

    raw_study["synthetic_fixture"] = True
    with pytest.raises(PlatformValidationError, match="reference_origin_invalid"):
        _read_references(references, _validate_study(raw_study))


def test_report_write_never_overwrites(tmp_path: Path) -> None:
    path = tmp_path / "report.json"
    path.write_text("existing", encoding="utf-8")
    with pytest.raises(PlatformValidationError, match="output_already_exists"):
        write_platform_validation_report({"status": "draft"}, path)
    assert path.read_text(encoding="utf-8") == "existing"
