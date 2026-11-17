from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import shutil
import struct
import stat
import tempfile
import warnings
import zipfile
import zlib

import pytest

from project_health.analytics.health import calculate_health
from project_health.analytics.metrics import RESOURCE_FILES, calculate_metrics
from project_health.application.curated_backup import (
    MAX_ARCHIVE_BYTES,
    MANIFEST_FILENAME,
    build_curated_backup,
)
from project_health.application.curated_import import CuratedImportError, CuratedImportService
from project_health.application import curated_restore
from project_health.application.curated_restore import (
    CuratedRestoreError,
    CuratedRestoreService,
)
from project_health.platforms import repository_identity


_COMMIT_EVENTS = (
    ("commit-jan", "2025-01-15T00:00:00Z"),
    ("commit-feb", "2025-02-15T00:00:00Z"),
)


def _make_v1_run(
    workspace: Path,
    *,
    repo: str = "example/project",
    run_id: str = "run-001",
    calibrated: bool = True,
) -> Path:
    repository_slug = repo.replace("/", "__", 1)
    processed = workspace / "data" / "processed" / repository_slug / run_id
    processed.mkdir(parents=True)
    manifest = {
        "schema_version": 1,
        "status": "success",
        "repo": repo,
        "source_run_id": run_id,
        "processed_at": "2026-10-12T00:00:00Z",
        "window": {"start": "2025-01-01T00:00:00Z", "end_exclusive": "2025-03-01T00:00:00Z"},
    }
    (processed / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for filename in RESOURCE_FILES.values():
        (processed / filename).write_text("", encoding="utf-8")
    commit_rows = [
        {
            "schema_version": 1,
            "resource": "commit",
            "repo": repo,
            "source_run_id": run_id,
            "record_id": record_id,
            "event_time": event_time,
            "collected_at": "2026-10-12T00:00:00Z",
            "actor_login": "synthetic-contributor",
            "sha": record_id,
            "raw": {"record_id": record_id},
        }
        for record_id, event_time in _COMMIT_EVENTS
    ]
    (processed / RESOURCE_FILES["commits"]).write_text(
        "".join(json.dumps(row) + "\n" for row in commit_rows), encoding="utf-8"
    )
    run_dir = calculate_metrics(processed, output_root=workspace / "data" / "curated")
    # Historical archive fixtures predate the activity-days extension.
    (run_dir / "activity-days.json").unlink()
    calculate_health(run_dir)
    if calibrated:
        calculate_health(run_dir, model_name="calibrated-v1")
    return run_dir


def _source_v2() -> dict[str, object]:
    resources: dict[str, object] = {}
    for resource in ("commits", "issues", "pull_requests", "contributors", "releases"):
        count = len(_COMMIT_EVENTS) if resource == "commits" else 0
        resources[resource] = {
            "collection": {
                "status": "complete",
                "page_count": 1,
                "fetched": count,
                "written": count,
                "skipped": 0,
                "end_reached": True,
            },
            "processing": {
                "status": "success",
                "input_records": count,
                "written": count,
                "invalid": 0,
                "duplicates": 0,
                "skipped": 0,
                "invalid_reasons": {},
                "filtered": 0,
                "filter_reasons": {},
            },
            "actor_identity": {"status": "complete", "reason": None},
        }
    return {
        "schema_version": 2,
        "requested_window": {"start": "2025-01-01T00:00:00Z", "end_exclusive": "2025-03-01T00:00:00Z"},
        "resources": resources,
    }


def _make_v2_run(
    workspace: Path,
    *,
    instance_url: str = "https://gitlab.example.test",
    remote_id: int = 501,
    repo: str = "acme/same-name",
    run_id: str = "shared-run",
    staging_id: str | None = None,
) -> tuple[Path, dict[str, str]]:
    staging_id = staging_id or f"staging-{remote_id}"
    staged = _make_v1_run(workspace, repo=repo, run_id=staging_id)
    identity = repository_identity("gitlab", instance_url, remote_id, repo, "private")
    source = _source_v2()
    summary_path = staged / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary.update(schema_version=2, source_run_id=run_id, repository_identity=identity, source=source)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
    metrics_path = staged / "metrics.jsonl"
    metrics_rows = [json.loads(line) for line in metrics_path.read_text(encoding="utf-8").splitlines()]
    for row in metrics_rows:
        row.update(schema_version=2, source_run_id=run_id, repository_id=identity["repository_id"])
    metrics_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in metrics_rows), encoding="utf-8"
    )
    for filename in ("health.json", "health-calibrated.json"):
        health_path = staged / filename
        health = json.loads(health_path.read_text(encoding="utf-8"))
        health.update(schema_version=2, source_run_id=run_id, repository_identity=identity, source=source)
        health_path.write_text(json.dumps(health, ensure_ascii=False), encoding="utf-8")
    final_dir = workspace / "data" / "curated" / identity["repository_id"] / run_id
    final_dir.parent.mkdir(parents=True, exist_ok=True)
    staged.replace(final_dir)
    return final_dir, identity


def _archive_for(
    workspace: Path,
    run_dir: Path,
    *,
    repo: str = "example/project",
    identity: dict[str, str] | None = None,
    calibrated: bool = True,
) -> bytes:
    if calibrated is False:
        (run_dir / "health-calibrated.json").unlink(missing_ok=True)
    selection: dict[str, object] = {
        "schema_version": 2 if identity is not None else 1,
        "repo": repo,
        "source_run_id": run_dir.name,
    }
    if identity is not None:
        selection["repository_identity"] = identity
    return build_curated_backup(
        workspace,
        [selection],
        generated_at="2026-10-12T08:00:00Z",
    ).archive


def _members(archive_bytes: bytes) -> list[tuple[str, bytes, int, int]]:
    with zipfile.ZipFile(BytesIO(archive_bytes), "r") as archive:
        return [
            (info.filename, archive.read(info), info.compress_type, info.external_attr)
            for info in archive.infolist()
        ]


def _rewrite_archive(
    archive_bytes: bytes,
    *,
    manifest_bytes: bytes | None = None,
    omit: str | None = None,
    extras: tuple[tuple[str, bytes, int], ...] = (),
    compression_by_name: dict[str, int] | None = None,
    duplicate_name: str | None = None,
    external_attr_by_name: dict[str, tuple[int, int]] | None = None,
) -> bytes:
    entries = _members(archive_bytes)
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", allowZip64=False) as archive:
        for name, data, original_compression, original_attr in entries:
            if name == omit:
                continue
            if name == MANIFEST_FILENAME and manifest_bytes is not None:
                data = manifest_bytes
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 0
            info.external_attr = original_attr
            compression = (compression_by_name or {}).get(name, zipfile.ZIP_STORED)
            if external_attr_by_name and name in external_attr_by_name:
                info.create_system, info.external_attr = external_attr_by_name[name]
            archive.writestr(info, data, compress_type=compression, compresslevel=9)
            if duplicate_name == name:
                duplicate_info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    archive.writestr(duplicate_info, data, compress_type=zipfile.ZIP_STORED)
        for name, data, compression in extras:
            archive.writestr(name, data, compress_type=compression)
    return buffer.getvalue()


def _mutate_manifest(archive_bytes: bytes, mutate) -> bytes:
    with zipfile.ZipFile(BytesIO(archive_bytes), "r") as archive:
        manifest = json.loads(archive.read(MANIFEST_FILENAME))
    mutate(manifest)
    return _rewrite_archive(archive_bytes, manifest_bytes=json.dumps(manifest, separators=(",", ":")).encode())


def _replace_zip_member_name(archive_bytes: bytes, original: str, replacement: str) -> bytes:
    old = original.encode("utf-8")
    new = replacement.encode("utf-8")
    assert len(old) == len(new)
    data = bytearray(archive_bytes)
    for signature, header_size, name_offset, extra_offset, comment_offset in (
        (b"PK\x03\x04", 30, 26, 28, None),
        (b"PK\x01\x02", 46, 28, 30, 32),
    ):
        cursor = 0
        while True:
            cursor = data.find(signature, cursor)
            if cursor < 0:
                break
            if signature == b"PK\x03\x04":
                name_length, extra_length = struct.unpack_from("<HH", data, cursor + name_offset)
                comment_length = 0
            else:
                name_length, extra_length, comment_length = struct.unpack_from(
                    "<HHH", data, cursor + name_offset
                )
            start = cursor + header_size
            if bytes(data[start:start + name_length]) == old:
                data[start:start + name_length] = new
            cursor = start + name_length + extra_length + comment_length
    return bytes(data)


def _service_with_temp(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    workspace: Path | None = None,
    *,
    ttl_seconds: int = 15 * 60,
) -> CuratedRestoreService:
    temp_root = tmp_path / "restore-private-temp"
    temp_root.mkdir(exist_ok=True)
    monkeypatch.setattr(curated_restore.tempfile, "tempdir", str(temp_root))
    return CuratedRestoreService(
        workspace or tmp_path / "target-workspace",
        ttl_seconds=ttl_seconds,
    )


def test_valid_v1_archive_preview_and_commit_use_existing_importer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    target = tmp_path / "target-workspace"
    service = _service_with_temp(monkeypatch, tmp_path, target)

    preview = service.preview(archive_bytes)

    assert preview["schema_version"] == 1
    assert preview["status"] == "ready"
    assert preview["can_restore"] is True
    assert preview["archive"] == {
        "archive_format": "project-health-curated-backup",
        "schema_version": 1,
        "generated_at": "2026-10-12T08:00:00Z",
        "run_count": 1,
        "payload_file_count": 4,
        "payload_total_uncompressed_bytes": preview["summary"]["byte_count"],
    }
    assert preview["runs"][0]["state"] == "copy"
    assert not (target / "data").exists()
    pending = service._pending[preview["preview_id"]]
    temp_path = Path(pending.temporary_directory.name)
    assert temp_path.exists()
    assert str(tmp_path) not in json.dumps(preview)

    committed = service.commit(preview["preview_id"])

    assert committed["status"] == "imported"
    assert committed["summary"]["imported_run_count"] == 1
    destination = target / "data" / "curated" / "example__project" / run_dir.name
    assert (destination / "summary.json").read_bytes() == (run_dir / "summary.json").read_bytes()
    assert not temp_path.exists()
    assert preview["preview_id"] not in service._pending
    service.close()


def test_preview_response_mutation_does_not_change_commit_ticket(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    service = _service_with_temp(monkeypatch, tmp_path)

    preview = service.preview(archive_bytes)
    preview["runs"][0]["state"] = "conflict"
    preview["summary"]["copy_count"] = 0
    preview["target_workspace"]["name"] = "mutated-response"

    committed = service.commit(preview["preview_id"])

    assert committed["status"] == "imported"
    assert committed["summary"]["imported_run_count"] == 1
    assert committed["target_workspace"]["name"] == "target-workspace"
    assert not service._pending
    assert not service._import_service._previews
    service.close()


def test_commit_reports_unchanged_and_copied_runs_without_overwrite(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    unchanged_run = _make_v1_run(source, run_id="run-unchanged")
    copied_run = _make_v1_run(source, run_id="run-copy")
    target = tmp_path / "target-workspace"
    unchanged_target = target / "data" / "curated" / "example__project" / unchanged_run.name
    unchanged_target.parent.mkdir(parents=True)
    shutil.copytree(unchanged_run, unchanged_target)
    archive_bytes = build_curated_backup(
        source,
        [
            {"schema_version": 1, "repo": "example/project", "source_run_id": unchanged_run.name},
            {"schema_version": 1, "repo": "example/project", "source_run_id": copied_run.name},
        ],
        generated_at="2026-10-12T08:00:00Z",
    ).archive
    service = _service_with_temp(monkeypatch, tmp_path, target)

    preview = service.preview(archive_bytes)
    preview_states = {run["source_run_id"]: run["state"] for run in preview["runs"]}
    assert preview["can_restore"] is True
    assert preview_states == {"run-unchanged": "unchanged", "run-copy": "copy"}
    assert preview["summary"]["unchanged_count"] == 1
    assert preview["summary"]["copy_count"] == 1

    committed = service.commit(preview["preview_id"])

    committed_states = {run["source_run_id"]: run["state"] for run in committed["runs"]}
    assert committed["status"] == "imported"
    assert committed["summary"]["imported_run_count"] == 1
    assert committed["summary"]["unchanged_run_count"] == 1
    assert committed_states == {"run-copy": "imported", "run-unchanged": "unchanged"}
    assert (unchanged_target / "summary.json").read_bytes() == (unchanged_run / "summary.json").read_bytes()
    assert (target / "data" / "curated" / "example__project" / copied_run.name / "summary.json").read_bytes() == (
        copied_run / "summary.json"
    ).read_bytes()
    assert not service._pending
    assert not service._import_service._previews
    service.close()


def test_all_unchanged_preview_can_be_confirmed_without_rewriting_target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    target = tmp_path / "target-workspace"
    destination = target / "data" / "curated" / "example__project" / run_dir.name
    destination.parent.mkdir(parents=True)
    shutil.copytree(run_dir, destination)
    archive_bytes = _archive_for(source, run_dir)
    service = _service_with_temp(monkeypatch, tmp_path, target)
    before = (destination / "summary.json").read_bytes()

    preview = service.preview(archive_bytes)
    assert preview["status"] == "ready"
    assert preview["can_restore"] is True
    assert preview["runs"][0]["state"] == "unchanged"

    committed = service.commit(preview["preview_id"])

    assert committed["status"] == "unchanged"
    assert committed["summary"]["imported_run_count"] == 0
    assert committed["summary"]["unchanged_run_count"] == 1
    assert committed["runs"][0]["state"] == "unchanged"
    assert (destination / "summary.json").read_bytes() == before
    assert not service._import_service._previews
    service.close()


@pytest.mark.parametrize("cancelled", [False, True])
def test_unchanged_run_is_rechecked_at_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cancelled: bool) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    target = tmp_path / "target-workspace"
    destination = target / "data" / "curated" / "example__project" / run_dir.name
    destination.parent.mkdir(parents=True)
    shutil.copytree(run_dir, destination)
    service = _service_with_temp(monkeypatch, tmp_path, target)
    preview = service.preview(_archive_for(source, run_dir))
    assert preview["runs"][0]["state"] == "unchanged"
    summary_path = destination / "summary.json"
    if not cancelled:
        summary_path.write_bytes(b"synthetic-target-changed-after-preview")
    before = summary_path.read_bytes()

    result = service.commit(preview["preview_id"], cancel_check=lambda: cancelled)

    assert result["status"] == ("cancelled" if cancelled else "failed")
    assert result["error"]["code"] == ("cancelled" if cancelled else "target_changed")
    assert result["summary"]["unchanged_run_count"] == 0
    assert result["summary"]["imported_run_count"] == 0
    assert result["runs"][0]["state"] == "failed"
    assert summary_path.read_bytes() == before
    assert not service._pending
    assert not service._import_service._previews
    service.close()


def test_v2_instances_with_same_path_and_run_stay_distinct_in_preview(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    left_dir, left_identity = _make_v2_run(
        source, instance_url="https://gitlab-a.example.test", remote_id=901, staging_id="stage-a"
    )
    right_dir, right_identity = _make_v2_run(
        source, instance_url="https://gitlab-b.example.test", remote_id=901, staging_id="stage-b"
    )
    archive_bytes = build_curated_backup(
        source,
        [
            {"schema_version": 2, "repository_identity": left_identity, "repo": left_identity["path"], "source_run_id": left_dir.name},
            {"schema_version": 2, "repository_identity": right_identity, "repo": right_identity["path"], "source_run_id": right_dir.name},
        ],
        generated_at="2026-10-12T08:00:00Z",
    ).archive
    service = _service_with_temp(monkeypatch, tmp_path)

    preview = service.preview(archive_bytes)

    assert preview["can_restore"] is True
    assert preview["summary"]["run_count"] == 2
    assert {item["repository_identity"]["instance_url"] for item in preview["runs"]} == {
        "https://gitlab-a.example.test",
        "https://gitlab-b.example.test",
    }
    service.discard(preview["preview_id"])
    assert not service._pending
    service.close()


def test_missing_optional_calibrated_file_remains_valid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source, calibrated=False)
    archive_bytes = _archive_for(source, run_dir, calibrated=False)
    service = _service_with_temp(monkeypatch, tmp_path)

    preview = service.preview(archive_bytes)

    assert preview["can_restore"] is True
    assert preview["archive"]["payload_file_count"] == 3
    assert preview["runs"][0]["models"] == ["baseline-v1"]
    service.discard(preview["preview_id"])
    service.close()


def test_conflicting_target_is_reported_without_overwrite(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    target = tmp_path / "target-workspace"
    destination = target / "data" / "curated" / "example__project" / run_dir.name
    destination.mkdir(parents=True)
    sentinel = destination / "summary.json"
    sentinel.write_text('{"existing":true}', encoding="utf-8")
    service = _service_with_temp(monkeypatch, tmp_path, target)

    preview = service.preview(archive_bytes)

    assert preview["status"] == "blocked"
    assert preview["can_restore"] is False
    assert preview["summary"]["conflict_count"] == 1
    assert preview["runs"][0]["state"] == "conflict"
    assert sentinel.read_text(encoding="utf-8") == '{"existing":true}'
    result = service.commit(preview["preview_id"])
    assert result["status"] == "partial"
    assert result["error"]["code"] == "blocked_runs_remain"
    assert result["summary"]["conflict_count"] == 1
    assert result["runs"][0]["state"] == "conflict"
    assert sentinel.read_text(encoding="utf-8") == '{"existing":true}'
    assert not service._pending
    assert not service._import_service._previews
    service.close()


def test_partial_preview_restores_copy_but_preserves_conflicting_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    copy_run = _make_v1_run(source, repo="example/copy", run_id="copy-run")
    conflict_run = _make_v1_run(source, repo="example/conflict", run_id="conflict-run")
    target = tmp_path / "target-workspace"
    conflict_target = target / "data" / "curated" / "example__conflict" / conflict_run.name
    conflict_target.mkdir(parents=True)
    sentinel = conflict_target / "summary.json"
    sentinel.write_text('{"keep":"existing"}', encoding="utf-8")
    archive_bytes = build_curated_backup(
        source,
        [
            {"schema_version": 1, "repo": "example/copy", "source_run_id": copy_run.name},
            {"schema_version": 1, "repo": "example/conflict", "source_run_id": conflict_run.name},
        ],
        generated_at="2026-10-12T08:00:00Z",
    ).archive
    service = _service_with_temp(monkeypatch, tmp_path, target)

    preview = service.preview(archive_bytes)
    assert preview["status"] == "partial"
    assert preview["can_restore"] is True
    assert [run["state"] for run in preview["runs"]] == ["copy", "conflict"]

    committed = service.commit(preview["preview_id"])

    assert committed["status"] == "partial"
    assert committed["error"]["code"] == "blocked_runs_remain"
    assert [run["state"] for run in committed["runs"]] == ["imported", "conflict"]
    assert committed["summary"]["imported_run_count"] == 1
    assert committed["summary"]["conflict_count"] == 1
    assert sentinel.read_text(encoding="utf-8") == '{"keep":"existing"}'
    assert (target / "data" / "curated" / "example__copy" / copy_run.name / "summary.json").read_bytes() == (
        copy_run / "summary.json"
    ).read_bytes()
    assert not service._import_service._previews
    service.close()


def test_second_run_failure_stops_batch_and_reports_unprocessed_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dirs = [
        _make_v1_run(source, repo="example/multi", run_id=run_id)
        for run_id in ("run-first", "run-fails", "run-later")
    ]
    archive_bytes = build_curated_backup(
        source,
        [
            {"schema_version": 1, "repo": "example/multi", "source_run_id": run_dir.name}
            for run_dir in run_dirs
        ],
        generated_at="2026-10-12T08:00:00Z",
    ).archive
    target = tmp_path / "target-workspace"
    service = _service_with_temp(monkeypatch, tmp_path, target)
    preview = service.preview(archive_bytes)
    temp_path = Path(service._pending[preview["preview_id"]].temporary_directory.name)
    original_commit = service._import_service.commit
    calls = [0]

    def fail_second(preview_id: str, *, cancel_check=None) -> dict[str, object]:
        calls[0] += 1
        if calls[0] == 2:
            raise CuratedImportError("source_changed", "synthetic", status_code=409)
        return original_commit(preview_id, cancel_check=cancel_check)

    monkeypatch.setattr(service._import_service, "commit", fail_second)
    result = service.commit(preview["preview_id"])

    assert calls[0] == 2
    assert result["status"] == "partial"
    assert result["error"]["code"] == "source_changed"
    assert [run["state"] for run in result["runs"]] == ["imported", "failed", "not_processed"]
    assert result["summary"]["imported_run_count"] == 1
    assert result["summary"]["failed_run_count"] == 1
    assert result["summary"]["not_processed_run_count"] == 1
    for run_dir, state in zip(run_dirs, ("imported", "failed", "not_processed"), strict=True):
        destination = target / "data" / "curated" / "example__multi" / run_dir.name
        assert destination.exists() is (state == "imported")
    assert not temp_path.exists()
    assert not service._import_service._previews
    service.close()


def test_failure_after_unchanged_run_is_reported_as_partial(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    unchanged_run = _make_v1_run(source, repo="example/multi", run_id="run-existing")
    failed_run = _make_v1_run(source, repo="example/multi", run_id="run-fails")
    archive_bytes = build_curated_backup(
        source,
        [
            {"schema_version": 1, "repo": "example/multi", "source_run_id": unchanged_run.name},
            {"schema_version": 1, "repo": "example/multi", "source_run_id": failed_run.name},
        ],
        generated_at="2026-10-12T08:00:00Z",
    ).archive
    target = tmp_path / "target-workspace"
    existing_target = target / "data" / "curated" / "example__multi" / unchanged_run.name
    existing_target.parent.mkdir(parents=True)
    shutil.copytree(unchanged_run, existing_target)
    service = _service_with_temp(monkeypatch, tmp_path, target)
    preview = service.preview(archive_bytes)
    assert [run["state"] for run in preview["runs"]] == ["unchanged", "copy"]

    actual_commit = service._import_service.commit
    existing_ticket = service._pending[preview["preview_id"]].runs[0].import_preview_id

    def fail_commit(_preview_id: str, *, cancel_check=None) -> dict[str, object]:
        if _preview_id == existing_ticket:
            return actual_commit(_preview_id, cancel_check=cancel_check)
        raise CuratedImportError("source_changed", "synthetic", status_code=409)

    monkeypatch.setattr(service._import_service, "commit", fail_commit)
    result = service.commit(preview["preview_id"])

    assert result["status"] == "partial"
    assert result["error"]["code"] == "source_changed"
    assert [run["state"] for run in result["runs"]] == ["unchanged", "failed"]
    assert result["summary"]["unchanged_run_count"] == 1
    assert result["summary"]["failed_run_count"] == 1
    assert result["imported_at"] is None
    assert (existing_target / "summary.json").read_bytes() == (unchanged_run / "summary.json").read_bytes()
    assert not service._pending
    assert not service._import_service._previews
    service.close()


def test_workspace_busy_stops_commit_and_cleans_ticket_and_temp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    service = _service_with_temp(monkeypatch, tmp_path)
    preview = service.preview(archive_bytes)
    pending = service._pending[preview["preview_id"]]
    temp_path = Path(pending.temporary_directory.name)
    original = service._import_service._ensure_workspace_idle

    def report_busy(_store) -> None:
        raise CuratedImportError("workspace_busy", "busy", status_code=409)

    monkeypatch.setattr(service._import_service, "_ensure_workspace_idle", report_busy)
    result = service.commit(preview["preview_id"])
    assert result["status"] == "failed"
    assert result["error"]["code"] == "workspace_busy"
    assert result["runs"][0]["state"] == "failed"
    assert not temp_path.exists()
    assert not service._pending
    assert not service._import_service._previews
    monkeypatch.setattr(service._import_service, "_ensure_workspace_idle", original)
    service.close()


def test_cancelled_commit_discards_only_owned_temp_and_writes_no_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    target = tmp_path / "target-workspace"
    service = _service_with_temp(monkeypatch, tmp_path, target)
    preview = service.preview(archive_bytes)
    temp_path = Path(service._pending[preview["preview_id"]].temporary_directory.name)

    result = service.commit(preview["preview_id"], cancel_check=lambda: True)

    assert result["status"] == "cancelled"
    assert result["error"]["code"] == "cancelled"
    assert result["runs"][0]["state"] == "failed"
    assert not temp_path.exists()
    assert not (target / "data" / "curated" / "example__project" / run_dir.name).exists()
    assert not service._pending
    service.close()


def test_unexpected_commit_failure_cleans_import_ticket_and_temp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    service = _service_with_temp(monkeypatch, tmp_path)
    preview = service.preview(archive_bytes)
    preview_id = preview["preview_id"]
    temp_path = Path(service._pending[preview_id].temporary_directory.name)

    def fail_before_commit(_preview_id: str, *, cancel_check=None) -> dict[str, object]:
        raise OSError("synthetic local path must not escape")

    monkeypatch.setattr(service._import_service, "commit", fail_before_commit)
    result = service.commit(preview_id)

    assert result["status"] == "failed"
    assert result["error"]["code"] == "restore_failed"
    assert "synthetic local path" not in json.dumps(result)
    assert not temp_path.exists()
    assert not service._pending
    assert not service._import_service._previews
    service.close()


def test_temp_cleanup_failure_is_reported_without_rolling_back_target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    target = tmp_path / "target-workspace"
    service = _service_with_temp(monkeypatch, tmp_path, target)
    preview = service.preview(archive_bytes)
    temporary = service._pending[preview["preview_id"]].temporary_directory
    temp_path = Path(temporary.name)
    original_cleanup = temporary.cleanup

    def refuse_cleanup() -> None:
        raise PermissionError("synthetic cleanup denial")

    monkeypatch.setattr(temporary, "cleanup", refuse_cleanup)
    result = service.commit(preview["preview_id"])

    destination = target / "data" / "curated" / "example__project" / run_dir.name
    assert result["status"] == "partial"
    assert result["error"]["code"] == "cleanup_failed"
    assert result["cleanup_error"]["code"] == "cleanup_failed"
    assert result["summary"]["imported_run_count"] == 1
    assert (destination / "summary.json").read_bytes() == (run_dir / "summary.json").read_bytes()
    assert temp_path.exists()
    assert not service._pending
    assert not service._import_service._previews

    monkeypatch.setattr(temporary, "cleanup", original_cleanup)
    service.close()
    assert not temp_path.exists()


def test_invalid_bytes_never_create_temp_or_target_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "target-workspace"
    service = _service_with_temp(monkeypatch, tmp_path, target)
    temp_root = tmp_path / "restore-private-temp"
    before = set(temp_root.iterdir())

    with pytest.raises(CuratedRestoreError) as error:
        service.preview(b"not a zip")

    assert error.value.code == "invalid_archive"
    assert set(temp_root.iterdir()) == before
    assert not (target / "data").exists()
    service.close()


@pytest.mark.parametrize(
    "unsafe_name",
    (
        "../escape.json",
        "C:/escape.json",
        "\\\\server\\share\\escape.json",
        "example__project/run-001/summary.json:stream",
        "example__project/run-001/summary.json.",
        "example__project/run-001/CON.txt",
    ),
)
def test_unsafe_zip_paths_are_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unsafe_name: str) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    malformed = _rewrite_archive(
        archive_bytes,
        extras=((unsafe_name, b"ignored", zipfile.ZIP_STORED),),
    )
    service = _service_with_temp(monkeypatch, tmp_path)

    with pytest.raises(CuratedRestoreError) as error:
        service.preview(malformed)

    assert error.value.code == "unsafe_archive_path"
    assert not service._pending
    service.close()


def test_backslash_zip_member_name_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    member = "example__project/run-001/summary.json"
    malformed = _replace_zip_member_name(archive_bytes, member, member.replace("/", "\\", 1))
    service = _service_with_temp(monkeypatch, tmp_path)

    with pytest.raises(CuratedRestoreError) as error:
        service.preview(malformed)

    assert error.value.code == "unsafe_archive_path"
    service.close()


def test_casefold_collision_and_duplicate_member_are_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    case_collision = _rewrite_archive(archive_bytes, extras=(("Manifest.json", b"{}", zipfile.ZIP_STORED),))
    duplicate = _rewrite_archive(archive_bytes, duplicate_name="manifest.json")
    service = _service_with_temp(monkeypatch, tmp_path)

    with pytest.raises(CuratedRestoreError) as case_error:
        service.preview(case_collision)
    assert case_error.value.code == "duplicate_archive_path"
    with pytest.raises(CuratedRestoreError) as duplicate_error:
        service.preview(duplicate)
    assert duplicate_error.value.code == "duplicate_archive_path"
    assert not service._pending
    service.close()


def test_symlink_zip_member_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    target_name = "example__project/run-001/summary.json"
    malformed = _rewrite_archive(
        archive_bytes,
        external_attr_by_name={target_name: (3, (stat.S_IFLNK | 0o777) << 16)},
    )
    service = _service_with_temp(monkeypatch, tmp_path)

    with pytest.raises(CuratedRestoreError) as error:
        service.preview(malformed)

    assert error.value.code == "unsafe_archive_member"
    service.close()


def test_dos_reparse_member_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    target_name = "example__project/run-001/summary.json"
    malformed = _rewrite_archive(
        archive_bytes,
        external_attr_by_name={target_name: (0, 0x400)},
    )
    service = _service_with_temp(monkeypatch, tmp_path)

    with pytest.raises(CuratedRestoreError) as error:
        service.preview(malformed)

    assert error.value.code == "unsafe_archive_member"
    service.close()


def test_encrypted_member_is_rejected_before_reading_payload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    encrypted = bytearray(archive_bytes)
    central = encrypted.find(b"PK\x01\x02")
    assert central > 0
    flags = struct.unpack_from("<H", encrypted, central + 8)[0]
    struct.pack_into("<H", encrypted, central + 8, flags | 1)
    service = _service_with_temp(monkeypatch, tmp_path)

    with pytest.raises(CuratedRestoreError) as error:
        service.preview(bytes(encrypted))

    assert error.value.code == "encrypted_archive"
    service.close()


@pytest.mark.parametrize(
    "change",
    (
        "unknown_field",
        "bad_version",
        "bad_limits",
        "duplicate_key",
        "duplicate_identity",
        "bad_digest",
        "missing_required",
    ),
)
def test_strict_manifest_and_digest_failures_are_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    if change == "unknown_field":
        malformed = _mutate_manifest(archive_bytes, lambda value: value.update(token="must-not-escape"))
        expected = "invalid_manifest"
    elif change == "bad_version":
        malformed = _mutate_manifest(archive_bytes, lambda value: value.update(schema_version=9))
        expected = "unsupported_archive_version"
    elif change == "bad_limits":
        malformed = _mutate_manifest(archive_bytes, lambda value: value["limits"].update(max_runs=33))
        expected = "invalid_manifest"
    elif change == "duplicate_key":
        with zipfile.ZipFile(BytesIO(archive_bytes), "r") as archive:
            original = archive.read(MANIFEST_FILENAME)
        malformed = _rewrite_archive(
            archive_bytes,
            manifest_bytes=original.replace(b'"schema_version":1', b'"schema_version":1,"schema_version":1', 1),
        )
        expected = "invalid_manifest"
    elif change == "duplicate_identity":
        def duplicate_run(value: dict[str, object]) -> None:
            value["runs"].append(json.loads(json.dumps(value["runs"][0])))
            value["run_count"] = 2
        malformed = _mutate_manifest(archive_bytes, duplicate_run)
        expected = "invalid_identity"
    elif change == "bad_digest":
        def bad_digest(value: dict[str, object]) -> None:
            value["runs"][0]["files"][0]["sha256"] = "0" * 64
        malformed = _mutate_manifest(archive_bytes, bad_digest)
        expected = "digest_mismatch"
    else:
        with zipfile.ZipFile(BytesIO(archive_bytes), "r") as archive:
            manifest = json.loads(archive.read(MANIFEST_FILENAME))
        missing_path = manifest["runs"][0]["files"][0]["path"]
        def omit_file(value: dict[str, object]) -> None:
            run_files = value["runs"][0]["files"]
            value["runs"][0]["files"] = [item for item in run_files if item["path"] != missing_path]
            value["payload_file_count"] -= 1
            value["payload_total_uncompressed_bytes"] -= next(
                item["size_bytes"] for item in run_files if item["path"] == missing_path
            )
        malformed = _mutate_manifest(archive_bytes, omit_file)
        malformed = _rewrite_archive(malformed, omit=missing_path)
        expected = "invalid_manifest"
    service = _service_with_temp(monkeypatch, tmp_path)
    temp_root = tmp_path / "restore-private-temp"
    before = set(temp_root.iterdir())

    with pytest.raises(CuratedRestoreError) as error:
        service.preview(malformed)

    assert error.value.code == expected
    assert not service._pending
    assert set(temp_root.iterdir()) == before
    service.close()


def test_compression_bomb_ratio_is_rejected_before_staging(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    with zipfile.ZipFile(BytesIO(archive_bytes), "r") as archive:
        manifest = json.loads(archive.read(MANIFEST_FILENAME))
        summary_path = manifest["runs"][0]["files"][0]["path"]
        files = {name: archive.read(name) for name in archive.namelist() if name != MANIFEST_FILENAME}
    if not summary_path.endswith("summary.json"):
        summary_path = next(name for name in files if name.endswith("summary.json"))
    files[summary_path] += b" " * 128_000
    for record in manifest["runs"][0]["files"]:
        if record["path"] == summary_path:
            record["size_bytes"] = len(files[summary_path])
            record["sha256"] = sha256(files[summary_path]).hexdigest()
    manifest["payload_total_uncompressed_bytes"] += 128_000
    entries = [(name, data, zipfile.ZIP_STORED) for name, data in files.items()]
    entries.append((MANIFEST_FILENAME, json.dumps(manifest, separators=(",", ":")).encode(), zipfile.ZIP_STORED))
    compressed = BytesIO()
    with zipfile.ZipFile(compressed, "w", allowZip64=False) as archive:
        for name, data, _ in entries:
            archive.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED if name == summary_path else zipfile.ZIP_STORED, compresslevel=9)
    assert len(compressed.getvalue()) < MAX_ARCHIVE_BYTES
    service = _service_with_temp(monkeypatch, tmp_path)
    temp_root = tmp_path / "restore-private-temp"
    before = set(temp_root.iterdir())

    with pytest.raises(CuratedRestoreError) as error:
        service.preview(compressed.getvalue())

    assert error.value.code == "compression_ratio_exceeded"
    assert not service._pending
    assert set(temp_root.iterdir()) == before
    service.close()


def test_false_declared_zip_size_is_rejected_by_digest_and_strict_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    with zipfile.ZipFile(BytesIO(archive_bytes), "r") as archive:
        manifest = json.loads(archive.read(MANIFEST_FILENAME))
        summary_path = next(item["path"] for item in manifest["runs"][0]["files"] if item["path"].endswith("summary.json"))
        summary = archive.read(summary_path)
    manifest_record = next(item for item in manifest["runs"][0]["files"] if item["path"] == summary_path)
    original_size = manifest_record["size_bytes"]
    manifest_record["size_bytes"] = 1
    manifest_record["sha256"] = sha256(summary[:1]).hexdigest()
    manifest["payload_total_uncompressed_bytes"] -= original_size - 1
    malformed = _rewrite_archive(archive_bytes, manifest_bytes=json.dumps(manifest, separators=(",", ":")).encode())
    raw = bytearray(malformed)
    cursor = 0
    while True:
        cursor = raw.find(b"PK\x01\x02", cursor)
        if cursor < 0:
            break
        name_length, extra_length, comment_length = struct.unpack_from("<HHH", raw, cursor + 28)
        name_start = cursor + 46
        member_name = bytes(raw[name_start:name_start + name_length]).decode("utf-8")
        if member_name == summary_path:
            struct.pack_into("<I", raw, cursor + 16, zlib.crc32(summary[:1]))
            struct.pack_into("<I", raw, cursor + 24, 1)
            break
        cursor = name_start + name_length + extra_length + comment_length
    service = _service_with_temp(monkeypatch, tmp_path)

    with pytest.raises(CuratedRestoreError):
        service.preview(bytes(raw))
    assert not service._pending
    service.close()


def test_expired_preview_ticket_and_temp_are_cleaned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source-workspace"
    run_dir = _make_v1_run(source)
    archive_bytes = _archive_for(source, run_dir)
    clock = [100.0]
    monkeypatch.setattr(curated_restore.time, "monotonic", lambda: clock[0])
    service = _service_with_temp(monkeypatch, tmp_path, ttl_seconds=10)
    preview = service.preview(archive_bytes)
    temp_path = Path(service._pending[preview["preview_id"]].temporary_directory.name)
    clock[0] = 111.0

    with pytest.raises(CuratedRestoreError) as error:
        service.commit(preview["preview_id"])

    assert error.value.code == "preview_not_found"
    assert not temp_path.exists()
    assert not service._pending
    assert not service._import_service._previews
    service.close()
