"""Synthetic raw-to-health checks for the optional reuse provenance extension."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from project_health.analytics.coverage import (
    build_coverage,
    coverage_summary_status,
    validate_source,
)
from project_health.analytics.health import calculate_health
from project_health.analytics.health_explanation import explain_health
from project_health.analytics.metrics import calculate_metrics
from project_health.analytics.resource_provenance import (
    ResourceProvenanceError,
    validate_resource_provenance_extension,
)
from project_health.ingestion.resource_reuse import (
    build_request_descriptor,
    build_resource_proof,
    build_resource_reuse_contract,
)
from project_health.platforms import DEFAULT_URLS, repository_identity
from project_health.processing.normalizer import ProcessingError, process_run
from project_health.api import curated, platform_curated
from project_health.application.curated_import import CuratedImportService


RESOURCE_FILES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}
SINCE = "2024-01-01"
UNTIL = "2024-01-31"
START = "2024-01-01T00:00:00Z"
END = "2024-02-01T00:00:00Z"
COMPLETED_AT = "2024-02-01T01:01:00Z"
CURRENT_SNAPSHOT = "2024-02-01T01:00:00Z"
SOURCE_SNAPSHOT = "2024-01-31T23:59:59Z"
REUSED_AT = "2024-02-01T01:00:30Z"


def _events() -> dict[str, list[dict[str, Any]]]:
    actor = {"id": 7, "login": "alice"}
    issues = []
    for index, state in enumerate(("open", "progressing", "closed", "rejected"), start=1):
        issues.append(
            {
                "id": 100 + index,
                "number": str(900 + index),
                "title": f"Issue {index}",
                "state": state,
                "created_at": f"2024-01-{index + 1:02d}T00:00:00Z",
                "finished_at": {
                    "open": "2024-01-03T00:00:00Z",
                    "progressing": "2024-01-04T00:00:00Z",
                    "closed": "2024-01-05T00:00:00Z",
                    "rejected": "2024-01-11T00:00:00Z",
                }[state],
                "user": actor,
            }
        )
    return {
        "commits": [
            {
                "sha": "commit-1",
                "commit": {
                    "author": {"name": "Alice", "date": "2024-01-01T00:00:00Z"},
                    "committer": {"name": "Other", "date": "2024-02-01T00:00:00Z"},
                    "message": "Synthetic commit",
                },
                "author": actor,
                "committer": {"id": 8, "login": "other"},
            }
        ],
        "issues": issues,
        "pull_requests": [
            {
                "id": 501,
                "number": "22",
                "title": "Synthetic PR",
                "state": "merged",
                "created_at": "2024-01-02T00:00:00Z",
                "closed_at": "2024-01-04T00:00:00Z",
                "merged_at": "2024-01-04T00:00:00Z",
                "user": actor,
            }
        ],
        "contributors": [{"id": 7, "login": "alice", "contributions": 6}],
        "releases": [
            {
                "id": 601,
                "tag_name": "v1.0",
                "name": "Synthetic release",
                "created_at": "2024-01-19T00:00:00Z",
                "published_at": "2024-01-20T00:00:00Z",
                "author": actor,
            }
        ],
    }


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> bytes:
    body = "".join(
        json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
        for row in rows
    ).encode("utf-8")
    path.write_bytes(body)
    return body


def _request(identity: dict[str, str]) -> dict[str, Any]:
    return build_request_descriptor(
        platform="gitee",
        instance_url="https://gitee.com",
        repository_identity=identity,
        since=SINCE,
        until=UNTIL,
        branch="main",
        api_url="https://gitee.com/api/v5",
        per_page=50,
        max_pages=5,
        format_version=2,
    )


def _make_raw_run(
    root: Path,
    *,
    reused: tuple[str, ...] = ("commits", "contributors"),
    include_provenance: bool = True,
    run_id: str = "target-run-01",
) -> tuple[Path, dict[str, Any]]:
    identity = repository_identity("gitee", "https://gitee.com", 314159, "owner/project", "public")
    raw_dir = root / identity["repository_id"] / run_id
    raw_dir.mkdir(parents=True)
    records = _events()
    rows_by_state: dict[str, Any] = {}
    resources: dict[str, Any] = {
        "repository": {
            "path": None,
            "requests": 1,
            "pages": 1,
            "fetched": 1,
            "written": 0,
            "skipped": 0,
            "status": "complete",
            "end_reached": True,
            "time_field": None,
            "snapshot_at": CURRENT_SNAPSHOT,
        }
    }
    provenance_resources: dict[str, Any] = {}
    rows_bytes: dict[str, bytes] = {}

    for name, filename in RESOURCE_FILES.items():
        rows = records[name]
        rows_bytes[name] = _write_jsonl(raw_dir / filename, rows)
        pages = 1
        state_requests: dict[str, Any] | None = None
        if name == "commits":
            labels = {"default_branch": len(rows)}
        elif name == "issues":
            labels = {
                label: sum(row["state"] == label for row in rows)
                for label in ("open", "progressing", "closed", "rejected")
            }
        elif name == "pull_requests":
            labels = {
                label: sum(row["state"] == label for row in rows)
                for label in ("open", "closed", "merged")
            }
        else:
            labels = {}
        if labels:
            pages = len(labels)
            state_requests = {
                label: {
                    "status": "complete",
                    "requests": 1,
                    "pages": 1,
                    "fetched": fetched,
                    "end_reached": True,
                }
                for label, fetched in labels.items()
            }
        snapshot_at = SOURCE_SNAPSHOT if name in reused else CURRENT_SNAPSHOT
        stats: dict[str, Any] = {
            "path": filename,
            "requests": pages,
            "pages": pages,
            "fetched": len(rows),
            "written": len(rows),
            "skipped": 0,
            "status": "complete",
            "end_reached": True,
            "time_field": {
                "commits": "commit.author.date",
                "issues": "created_at",
                "pull_requests": "created_at",
                "contributors": "snapshot",
                "releases": "published_at",
            }[name],
            "snapshot_at": snapshot_at,
        }
        if state_requests is not None:
            stats["state_requests"] = state_requests
        resources[name] = stats
        provenance_resources[name] = (
            {"source": "collected", "reason_code": "source_contract_missing"}
            if name == "releases"
            else {"source": "collected"}
        )

    detail = {
        "id": 314159,
        "full_name": "owner/project",
        "private": False,
        "default_branch": "main",
    }
    request = _request(identity)
    proofs: dict[str, Any] = {}
    for name in RESOURCE_FILES:
        body = rows_bytes[name]
        proof = build_resource_proof(
            request,
            name,
            sha256=hashlib.sha256(body).hexdigest(),
            byte_count=len(body),
            record_count=body.count(b"\n"),
            snapshot_at=resources[name]["snapshot_at"],
        )
        proofs[name] = proof
        if name in reused and include_provenance:
            previous_identity = repository_identity(
                "gitee", "https://gitee.com", 314159, "owner/renamed-project", "private"
            )
            provenance_resources[name] = {
                "source": "reused",
                "source_run_id": f"source-{name}-01",
                "source_repository_identity": previous_identity,
                "source_snapshot_at": SOURCE_SNAPSHOT,
                "reused_at": REUSED_AT,
                "source_sha256": proof["sha256"],
                "parameter_fingerprint": proof["parameter_fingerprint"],
            }

    manifest: dict[str, Any] = {
        "schema_version": 2,
        "status": "success",
        "repo": identity["path"],
        "since": SINCE,
        "until": UNTIL,
        "window": {"start": START, "end_exclusive": END},
        "api_url": "https://gitee.com/api/v5",
        "started_at": "2024-02-01T01:00:00Z",
        "completed_at": COMPLETED_AT,
        "repository_identity": identity,
        "repository_detail": detail,
        "resources": resources,
        "resource_reuse": build_resource_reuse_contract(request, proofs),
    }
    if include_provenance:
        manifest["resource_provenance"] = {
            "schema_version": 1,
            "resources": provenance_resources,
        }
    (raw_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return raw_dir, manifest


def _rewrite_contract_for_request(
    raw_dir: Path,
    manifest: dict[str, Any],
    request: dict[str, Any],
) -> None:
    proofs = {}
    for name, filename in RESOURCE_FILES.items():
        body = (raw_dir / filename).read_bytes()
        proofs[name] = build_resource_proof(
            request,
            name,
            sha256=hashlib.sha256(body).hexdigest(),
            byte_count=len(body),
            record_count=body.count(b"\n"),
            snapshot_at=manifest["resources"][name]["snapshot_at"],
        )
    manifest["resource_reuse"] = build_resource_reuse_contract(request, proofs)
    (raw_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_normalizer_preserves_valid_provenance_and_the_original_snapshot(
    tmp_path: Path,
) -> None:
    raw_dir, raw_manifest = _make_raw_run(tmp_path / "raw")
    processed = process_run(raw_dir, tmp_path / "processed")
    processed_manifest = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))
    assert processed_manifest["resource_provenance"] == raw_manifest["resource_provenance"]
    assert processed_manifest["resource_provenance"]["resources"]["contributors"][
        "source_snapshot_at"
    ] == SOURCE_SNAPSHOT


def test_provenance_survives_raw_processing_metrics_coverage_and_both_health_models(
    tmp_path: Path,
) -> None:
    raw_dir, raw_manifest = _make_raw_run(tmp_path / "raw")
    processed = process_run(raw_dir, tmp_path / "processed")
    processed_manifest = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))

    assert processed_manifest["resource_provenance"] == raw_manifest["resource_provenance"]
    assert processed_manifest["resource_provenance"]["resources"]["commits"][
        "source_snapshot_at"
    ] == SOURCE_SNAPSHOT

    curated = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
    metrics = _read_jsonl(curated / "metrics.jsonl")
    assert summary["source"]["resource_provenance"] == raw_manifest["resource_provenance"]
    assert summary["snapshot"]["collected_at"] == SOURCE_SNAPSHOT
    assert metrics[0]["period"] == "2024-01"
    assert metrics[0]["commit_count"] == 1
    assert metrics[0]["issue_closed_count"] == 2
    assert metrics[0]["pr_merged_count"] == 1
    assert metrics[0]["release_count"] == 1

    coverage = build_coverage(summary, metrics)
    assert coverage["status"] == "full"
    assert coverage["version"] == 2

    baseline_path = calculate_health(curated)
    calibrated_path = tmp_path / "health-calibrated.json"
    calculate_health(curated, calibrated_path, model_name="calibrated-v1")
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    calibrated = json.loads(calibrated_path.read_text(encoding="utf-8"))
    assert baseline["source"]["resource_provenance"] == raw_manifest["resource_provenance"]
    assert calibrated["source"]["resource_provenance"] == raw_manifest["resource_provenance"]
    assert baseline["periods"][0]["score"] == 59.71
    assert calibrated["model"]["name"] == "calibrated-v1"
    assert explain_health(metrics, baseline)["schema_version"] == 2
    assert explain_health(metrics, calibrated)["schema_version"] == 2


def test_historical_raw_without_provenance_stays_without_extension(tmp_path: Path) -> None:
    raw_dir, _ = _make_raw_run(tmp_path / "raw", include_provenance=False)
    processed = process_run(raw_dir, tmp_path / "processed")
    processed_manifest = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))
    assert "resource_provenance" not in processed_manifest

    curated = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
    assert "resource_provenance" not in summary["source"]
    assert "resource_provenance" not in validate_source(summary["source"])


@pytest.mark.parametrize("invalid", (None, "version", "identity", "field"))
def test_api_read_and_strict_import_keep_or_reject_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, invalid: str | None,
) -> None:
    raw_dir, raw_manifest = _make_raw_run(tmp_path / "raw")
    processed = process_run(raw_dir, tmp_path / "processed")
    source_root = tmp_path / "source-curated"
    run_dir = calculate_metrics(processed, source_root)
    calculate_health(run_dir)
    calculate_health(run_dir, run_dir / "health-calibrated.json", model_name="calibrated-v1")
    identity = raw_manifest["repository_identity"]
    summary_path = run_dir / "summary.json"
    if invalid is not None:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        provenance = summary["source"]["resource_provenance"]
        if invalid == "version":
            provenance["schema_version"] = 99
        elif invalid == "identity":
            provenance["resources"]["commits"]["source_repository_identity"] = repository_identity(
                "gitee", "https://gitee.com", 271828, "owner/project", "public"
            )
        else:
            provenance["resources"]["commits"]["local_path"] = "forbidden"
        summary_path.write_text(json.dumps(summary), encoding="utf-8")
    source_hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in run_dir.iterdir()}
    monkeypatch.setenv("CURATED_DATA_ROOT", str(source_root))
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    destination = tmp_path / "restored-workspace"
    service = CuratedImportService(destination)
    preview = service.preview(source_root)
    if invalid is not None:
        assert preview["can_import"] is False
        assert preview["summary"]["invalid_count"] == 1
        with pytest.raises(curated.CuratedDataError):
            platform_curated.get_platform_detail(identity["repository_id"], run_dir.name, "summary")
        assert not (destination / "data" / "curated").exists()
    else:
        assert preview["can_import"] is True
        read_summary = platform_curated.get_platform_detail(identity["repository_id"], run_dir.name, "summary")
        read_health = platform_curated.get_platform_detail(identity["repository_id"], run_dir.name, "health")
        assert read_summary["source"]["resource_provenance"] == raw_manifest["resource_provenance"]
        assert read_health["source"]["resource_provenance"] == raw_manifest["resource_provenance"]
        # 未生成可选贡献扩展的运行仍是合法成果：读取必须给出明确的不存在，
        # 而不是返回空结构让人误以为该运行真的没有可辨识作者。
        with pytest.raises(curated.CuratedDataError) as missing_structure:
            platform_curated.get_platform_detail(
                identity["repository_id"], run_dir.name, "contributor-structure"
            )
        assert missing_structure.value.status_code == 404
        result = service.commit(preview["preview_id"])
        assert result["status"] == "imported"
        restored = destination / "data" / "curated" / identity["repository_id"] / run_dir.name
        assert {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in restored.iterdir()} == source_hashes
        assert not (destination / "config" / "platforms.json").exists()
    assert {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in run_dir.iterdir()} == source_hashes


@pytest.mark.parametrize(
    "mutation",
    ("identity", "tampered_bytes", "window", "incomplete", "unknown_field"),
)
def test_raw_provenance_rejects_mixed_or_unverifiable_resource_evidence(
    tmp_path: Path,
    mutation: str,
) -> None:
    raw_dir, manifest = _make_raw_run(tmp_path / mutation)
    manifest = deepcopy(manifest)
    if mutation == "identity":
        manifest["resource_provenance"]["resources"]["commits"][
            "source_repository_identity"
        ] = repository_identity("gitee", "https://gitee.com", 999, "other/project", "private")
    elif mutation == "tampered_bytes":
        path = raw_dir / "commits.jsonl"
        path.write_bytes(path.read_bytes().replace(b"Synthetic commit", b"Changed commit"))
    elif mutation == "window":
        request = _request(manifest["repository_identity"])
        request = build_request_descriptor(
            platform=request["platform"],
            instance_url=request["instance_url"],
            repository_identity=request["repository_identity"],
            since="2024-01-02",
            until=request["until"],
            branch=request["branch"],
            api_url=request["api_url"],
            per_page=request["per_page"],
            max_pages=request["max_pages"],
            format_version=request["format_version"],
        )
        _rewrite_contract_for_request(raw_dir, manifest, request)
    elif mutation == "incomplete":
        manifest["resources"]["commits"]["status"] = "incomplete"
        manifest["resources"]["commits"]["reason"] = "synthetic partial resource"
    elif mutation == "unknown_field":
        manifest["resource_provenance"]["resources"]["commits"]["source_path"] = "D:/private/path"
    (raw_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ProcessingError, match="resource provenance is invalid"):
        process_run(raw_dir, tmp_path / f"processed-{mutation}")


def test_source_extension_is_strict_versioned_and_identity_bound() -> None:
    identity = repository_identity("gitee", "https://gitee.com", 314159, "owner/project", "public")
    previous = repository_identity("gitee", "https://gitee.com", 314159, "owner/old-name", "private")
    extension = {
        "schema_version": 1,
        "resources": {
            "commits": {
                "source": "reused",
                "source_run_id": "old-run-01",
                "source_repository_identity": previous,
                "source_snapshot_at": SOURCE_SNAPSHOT,
                "reused_at": REUSED_AT,
                "source_sha256": "a" * 64,
                "parameter_fingerprint": "sha256:" + "b" * 64,
            }
        },
    }
    assert validate_resource_provenance_extension(
        extension, repository_identity=identity
    ) == extension
    bad = deepcopy(extension)
    bad["resources"]["commits"]["unapproved"] = "private/path"
    with pytest.raises(ResourceProvenanceError):
        validate_resource_provenance_extension(bad, repository_identity=identity)
    bad = deepcopy(extension)
    bad["resources"]["commits"]["source_sha256"] = "sha256:" + "a" * 64
    with pytest.raises(ResourceProvenanceError):
        validate_resource_provenance_extension(bad, repository_identity=identity)
    other = repository_identity("gitee", "https://gitee.com", 271828, "owner/project", "public")
    with pytest.raises(ResourceProvenanceError):
        validate_resource_provenance_extension(extension, repository_identity=other)


def test_source_v1_accepts_only_the_optional_provenance_extension() -> None:
    resources = {}
    for name in RESOURCE_FILES:
        resources[name] = {
            "collection": {
                "status": "success",
                "page_count": 1,
                "fetched": 1,
                "written": 1,
                "skipped": 0,
            },
            "processing": {
                "status": "success",
                "input_records": 1,
                "written": 1,
                "invalid": 0,
                "duplicates": 0,
                "skipped": 0,
                "invalid_reasons": {},
            },
        }
    source = {
        "schema_version": 1,
        "requested_window": {"start": START, "end_exclusive": END},
        "resources": resources,
        "resource_provenance": {
            "schema_version": 1,
            "resources": {
                "releases": {"source": "collected", "reason_code": "source_contract_missing"}
            },
        },
    }
    assert validate_source(source)["resource_provenance"] == source["resource_provenance"]
    bad = deepcopy(source)
    bad["resource_provenance"]["resources"]["releases"]["reason_code"] = (
        "reuse failed at D:/private/source"
    )
    with pytest.raises(ValueError, match="resource provenance is unsupported"):
        validate_source(bad)


def test_source_v1_reused_provenance_is_bound_to_the_outer_repo() -> None:
    resources = {}
    for name in RESOURCE_FILES:
        resources[name] = {
            "collection": {
                "status": "success",
                "page_count": 1,
                "fetched": 1,
                "written": 1,
                "skipped": 0,
            },
            "processing": {
                "status": "success",
                "input_records": 1,
                "written": 1,
                "invalid": 0,
                "duplicates": 0,
                "skipped": 0,
                "invalid_reasons": {},
            },
        }
    entry = {
        "source": "reused",
        "source_run_id": "old-run-01",
        "source_repository_identity": repository_identity(
            "github", DEFAULT_URLS["github"], 7, "owner/project", "public"
        ),
        "source_snapshot_at": SOURCE_SNAPSHOT,
        "reused_at": REUSED_AT,
        "source_sha256": "a" * 64,
        "parameter_fingerprint": "sha256:" + "b" * 64,
    }
    source = {
        "schema_version": 1,
        "requested_window": {"start": START, "end_exclusive": END},
        "resources": resources,
        "resource_provenance": {
            "schema_version": 1,
            "resources": {"commits": entry},
        },
    }

    assert validate_source(source, repo="owner/project")["resource_provenance"] == source[
        "resource_provenance"
    ]
    with pytest.raises(ValueError, match="requires legacy repo"):
        validate_source(source)
    with pytest.raises(ValueError, match="resource provenance is invalid"):
        validate_source(source, repo="owner/other")

    summary = {"repo": "owner/project", "source": source}
    assert coverage_summary_status(summary) == "full"
    assert build_coverage(summary, [])["version"] == 1
    mismatched_summary = {**summary, "repo": "owner/other"}
    with pytest.raises(ValueError, match="resource provenance is invalid"):
        coverage_summary_status(mismatched_summary)
    with pytest.raises(ValueError, match="resource provenance is invalid"):
        build_coverage(mismatched_summary, [])

    unsupported_identity = repository_identity(
        "gitee", DEFAULT_URLS["gitee"], 7, "owner/project", "public"
    )
    bad_platform = deepcopy(source)
    bad_platform["resource_provenance"]["resources"]["commits"][
        "source_repository_identity"
    ] = unsupported_identity
    with pytest.raises(ValueError, match="resource provenance is invalid"):
        validate_source(bad_platform, repo="owner/project")
