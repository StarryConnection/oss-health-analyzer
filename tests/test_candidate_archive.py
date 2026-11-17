from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import shutil
import zipfile

import pytest

from project_health.application import curated_backup, curated_restore
from project_health.application.curated_backup import CuratedBackupError, build_curated_backup
from project_health.application.curated_restore import CuratedRestoreError, CuratedRestoreService
from test_candidate_import import _attach_candidate
from test_contributor_archive_compat import _add_extension
from test_curated_restore import (
    _make_v1_run,
    _make_v2_run,
    _members,
    _mutate_manifest,
)


_TIMESTAMP = "2026-10-17T12:00:00Z"


def _selection(run_dir: Path, repo: str, identity: dict[str, str] | None = None) -> dict[str, object]:
    selection: dict[str, object] = {
        "schema_version": 2 if identity is not None else 1,
        "repo": repo,
        "source_run_id": run_dir.name,
    }
    if identity is not None:
        selection["repository_identity"] = identity
    return selection


def _archive(workspace: Path, selection: dict[str, object]) -> bytes:
    return build_curated_backup(workspace, [selection], generated_at=_TIMESTAMP).archive


def _short_target(tmp_path: Path) -> Path:
    suffix = sha256(tmp_path.name.encode("utf-8")).hexdigest()[:8]
    return tmp_path.parent / f"w-{suffix}"


def _restore_service(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, workspace: Path,
) -> CuratedRestoreService:
    # Keep Windows staging paths short even for v2 hashed repository IDs.
    monkeypatch.setattr(curated_restore.tempfile, "tempdir", str(tmp_path))
    return CuratedRestoreService(workspace)


def _rewrite_member(archive_bytes: bytes, member_name: str, replacement: bytes) -> bytes:
    entries = {name: content for name, content, _, _ in _members(archive_bytes)}
    manifest = json.loads(entries["manifest.json"])
    record = next(
        file_record
        for run in manifest["runs"]
        for file_record in run["files"]
        if file_record["path"] == member_name
    )
    record["size_bytes"] = len(replacement)
    record["sha256"] = sha256(replacement).hexdigest()
    manifest["payload_total_uncompressed_bytes"] = sum(
        file_record["size_bytes"]
        for run in manifest["runs"]
        for file_record in run["files"]
    )
    entries[member_name] = replacement
    entries["manifest.json"] = json.dumps(
        manifest, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    output = BytesIO()
    with zipfile.ZipFile(output, "w", allowZip64=False) as archive:
        for name, content in entries.items():
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 0
            info.external_attr = 0
            archive.writestr(info, content, compress_type=zipfile.ZIP_STORED)
    return output.getvalue()


def _invalid_candidate(document: dict, mutation: str) -> bytes:
    changed = deepcopy(document)
    if mutation == "identity":
        changed["repo"] = "other/project"
    elif mutation == "signature":
        changed["candidate"]["parameter_signature"] = "0" * 64
    elif mutation == "history":
        changed["periods"][0]["evidence"]["history_basis"]["periods"] = ["2024-01"]
    elif mutation == "duplicate-key":
        encoded = json.dumps(document, ensure_ascii=False, allow_nan=False)
        return (encoded[:-1] + ',"provisional":false}').encode("utf-8")
    else:
        raise AssertionError(mutation)
    return json.dumps(changed, ensure_ascii=False, allow_nan=False).encode("utf-8")


def test_candidate_archive_v3_round_trips_all_five_files_byte_for_byte(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source"
    run_dir = _make_v1_run(source)
    _attach_candidate(run_dir)
    original = {path.name: path.read_bytes() for path in run_dir.iterdir()}

    backup = build_curated_backup(source, [_selection(run_dir, "example/project")], generated_at=_TIMESTAMP)

    assert backup.manifest["schema_version"] == 3
    assert backup.manifest["payload_file_count"] == 5
    with zipfile.ZipFile(BytesIO(backup.archive)) as archive:
        assert set(archive.namelist()) == {
            "manifest.json",
            *(f"example__project/{run_dir.name}/{name}" for name in original),
        }
        for name, content in original.items():
            assert archive.read(f"example__project/{run_dir.name}/{name}") == content

    target = tmp_path / "target"
    service = _restore_service(monkeypatch, tmp_path, target)
    try:
        preview = service.preview(backup.archive)
        assert preview["archive"]["schema_version"] == 3
        assert preview["archive"]["payload_file_count"] == 5
        assert preview["runs"][0]["models"] == ["baseline-v1", "calibrated-v1", "candidate-v1"]
        result = service.commit(preview["preview_id"])
        assert result["status"] == "imported"
        restored = target / "data/curated/example__project" / run_dir.name
        assert {path.name: path.read_bytes() for path in restored.iterdir()} == original
    finally:
        service.close()


def test_candidate_archive_same_contents_are_unchanged_and_not_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source"
    run_dir = _make_v1_run(source)
    _attach_candidate(run_dir)
    archive = _archive(source, _selection(run_dir, "example/project"))
    target = tmp_path / "target"
    existing = target / "data/curated/example__project" / run_dir.name
    existing.parent.mkdir(parents=True)
    shutil.copytree(run_dir, existing)
    candidate = existing / "health-candidate-v1.json"
    original_bytes = candidate.read_bytes()
    original_mtime = candidate.stat().st_mtime_ns
    service = _restore_service(monkeypatch, tmp_path, target)
    try:
        preview = service.preview(archive)
        assert preview["runs"][0]["state"] == "unchanged"
        result = service.commit(preview["preview_id"])
        assert result["status"] == "unchanged"
        assert candidate.read_bytes() == original_bytes
        assert candidate.stat().st_mtime_ns == original_mtime
    finally:
        service.close()


def test_candidate_and_contributor_archive_support_mixed_v1_v2_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source"
    legacy = _make_v1_run(source, repo="legacy/project", run_id="legacy-run", calibrated=False)
    modern, identity = _make_v2_run(source, repo="acme/modern", run_id="modern-run")
    _attach_candidate(modern)
    _add_extension(modern)
    selections = [
        _selection(legacy, "legacy/project"),
        _selection(modern, identity["path"], identity),
    ]

    backup = build_curated_backup(source, selections, generated_at=_TIMESTAMP)

    assert backup.manifest["schema_version"] == 3
    assert backup.manifest["payload_file_count"] == 9
    assert [run["schema_version"] for run in backup.manifest["runs"]] == [1, 2]
    target = _short_target(tmp_path)
    service = _restore_service(monkeypatch, tmp_path, target)
    try:
        preview = service.preview(backup.archive)
        assert preview["status"] == "ready"
        assert preview["archive"]["schema_version"] == 3
        result = service.commit(preview["preview_id"])
        assert result["status"] == "imported", json.dumps(result, ensure_ascii=False)
        for source_run in (legacy, modern):
            restored = target / "data/curated" / source_run.parent.name / source_run.name
            assert {path.name: path.read_bytes() for path in restored.iterdir()} == {
                path.name: path.read_bytes() for path in source_run.iterdir()
            }
    finally:
        service.close()
        shutil.rmtree(target, ignore_errors=True)


@pytest.mark.parametrize("archive_schema", [1, 2])
def test_archives_without_candidate_keep_old_versions_and_legacy_v1_extensions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, archive_schema: int,
) -> None:
    source = tmp_path / "source"
    legacy = _make_v1_run(source, calibrated=False)
    old_archive = _archive(source, _selection(legacy, "example/project"))
    with zipfile.ZipFile(BytesIO(old_archive)) as archive:
        assert json.loads(archive.read("manifest.json"))["schema_version"] == 1

    modern, identity = _make_v2_run(source)
    _add_extension(modern)
    extension_archive = _archive(source, _selection(modern, identity["path"], identity))
    with zipfile.ZipFile(BytesIO(extension_archive)) as archive:
        assert json.loads(archive.read("manifest.json"))["schema_version"] == 2
    if archive_schema == 1:
        extension_archive = _mutate_manifest(
            extension_archive, lambda manifest: manifest.update(schema_version=1)
        )

    target = _short_target(tmp_path)
    service = _restore_service(monkeypatch, tmp_path, target)
    try:
        preview = service.preview(extension_archive)
        assert preview["archive"]["schema_version"] == archive_schema
        assert preview["runs"][0]["state"] == "copy"
        result = service.commit(preview["preview_id"])
        assert result["status"] == "imported", json.dumps(result, ensure_ascii=False)
        restored = target / "data/curated" / modern.parent.name / modern.name
        assert (restored / "contributor-structure.json").read_bytes() == (
            modern / "contributor-structure.json"
        ).read_bytes()
        assert not (restored / "health-candidate-v1.json").exists()
    finally:
        service.close()
        shutil.rmtree(target, ignore_errors=True)


def test_candidate_is_optional_and_baseline_only_archive_remains_v1(tmp_path: Path) -> None:
    source = tmp_path / "source"
    run_dir = _make_v1_run(source, calibrated=False)

    backup = build_curated_backup(
        source, [_selection(run_dir, "example/project")], generated_at=_TIMESTAMP
    )

    assert backup.manifest["schema_version"] == 1
    assert backup.manifest["payload_file_count"] == 3
    with zipfile.ZipFile(BytesIO(backup.archive)) as archive:
        assert not any(name.endswith("health-candidate-v1.json") for name in archive.namelist())


@pytest.mark.parametrize("mutation", ["identity", "signature", "history", "duplicate-key"])
def test_backup_rejects_bad_candidate_as_whole_run(tmp_path: Path, mutation: str) -> None:
    source = tmp_path / "source"
    run_dir = _make_v1_run(source)
    document = _attach_candidate(run_dir)
    candidate = run_dir / "health-candidate-v1.json"
    candidate.write_bytes(_invalid_candidate(document, mutation))

    with pytest.raises(CuratedBackupError) as error:
        _archive(source, _selection(run_dir, "example/project"))

    assert error.value.code == "invalid_curated_run"


@pytest.mark.parametrize("mutation", ["identity", "signature", "history", "duplicate-key"])
def test_restore_revalidates_bad_candidate_with_correct_zip_hashes_before_target_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str,
) -> None:
    source = tmp_path / "source"
    run_dir, identity = _make_v2_run(source)
    document = _attach_candidate(run_dir)
    archive = _archive(source, _selection(run_dir, identity["path"], identity))
    candidate_path = f"{identity['repository_id']}/{run_dir.name}/health-candidate-v1.json"
    malformed = _rewrite_member(archive, candidate_path, _invalid_candidate(document, mutation))
    target = tmp_path / "target"
    service = _restore_service(monkeypatch, tmp_path, target)
    try:
        with pytest.raises(CuratedRestoreError) as error:
            service.preview(malformed)
        assert error.value.code == "invalid_curated_run"
        assert not (target / "data/curated").exists()
    finally:
        service.close()


@pytest.mark.parametrize("version", [1, 2])
def test_candidate_cannot_be_disguised_as_legacy_archive_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: int,
) -> None:
    source = tmp_path / "source"
    run_dir = _make_v1_run(source)
    _attach_candidate(run_dir)
    archive = _archive(source, _selection(run_dir, "example/project"))
    disguised = _mutate_manifest(archive, lambda manifest: manifest.update(schema_version=version))
    target = tmp_path / f"target-{version}"
    service = _restore_service(monkeypatch, tmp_path, target)
    try:
        with pytest.raises(CuratedRestoreError) as error:
            service.preview(disguised)
        assert error.value.code == "invalid_manifest"
        assert not (target / "data/curated").exists()
    finally:
        service.close()


def test_unknown_archive_version_with_candidate_is_explicitly_unsupported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source"
    run_dir = _make_v1_run(source)
    _attach_candidate(run_dir)
    archive = _archive(source, _selection(run_dir, "example/project"))
    unknown = _mutate_manifest(archive, lambda manifest: manifest.update(schema_version=99))
    target = tmp_path / "target"
    service = _restore_service(monkeypatch, tmp_path, target)
    try:
        with pytest.raises(CuratedRestoreError) as error:
            service.preview(unknown)
        assert error.value.code == "unsupported_archive_version"
        assert not (target / "data/curated").exists()
    finally:
        service.close()


def test_candidate_files_preserve_legacy_128_file_archive_limit(tmp_path: Path) -> None:
    source = tmp_path / "source"
    selections: list[dict[str, object]] = []
    for index in range(26):
        run_dir = _make_v1_run(source, run_id=f"candidate-{index:02d}")
        _attach_candidate(run_dir)
        selections.append(_selection(run_dir, "example/project"))

    assert curated_backup.MAX_PAYLOAD_FILES == 224
    assert curated_backup.LEGACY_MAX_PAYLOAD_FILES == 128
    with pytest.raises(CuratedBackupError) as error:
        build_curated_backup(source, selections, generated_at=_TIMESTAMP)
    assert error.value.code == "too_many_files"


def test_candidate_source_change_aborts_backup_and_does_not_touch_existing_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source"
    run_dir = _make_v1_run(source)
    _attach_candidate(run_dir)
    target = tmp_path / "target"
    target.mkdir()
    sentinel = target / "existing-output.txt"
    sentinel.write_bytes(b"keep-existing-target")
    read_artifact = curated_backup._read_artifact
    changed = False

    def change_after_read(path: Path, *, optional: bool):
        nonlocal changed
        result = read_artifact(path, optional=optional)
        if path.name == "health-candidate-v1.json" and result[0] is not None and not changed:
            changed = True
            path.write_bytes(b"candidate changed during archive generation")
        return result

    monkeypatch.setattr(curated_backup, "_read_artifact", change_after_read)
    with pytest.raises(CuratedBackupError) as error:
        _archive(source, _selection(run_dir, "example/project"))

    assert error.value.code == "source_changed"
    assert sentinel.read_bytes() == b"keep-existing-target"


def test_candidate_restore_cancel_and_conflict_preserve_old_target_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source"
    run_dir = _make_v1_run(source)
    _attach_candidate(run_dir)
    archive = _archive(source, _selection(run_dir, "example/project"))

    cancel_target = tmp_path / "cancel-target"
    cancel_target.mkdir()
    sentinel = cancel_target / "existing-output.txt"
    sentinel.write_bytes(b"keep-after-cancel")
    cancel_service = _restore_service(monkeypatch, tmp_path, cancel_target)
    try:
        preview = cancel_service.preview(archive)
        result = cancel_service.commit(preview["preview_id"], cancel_check=lambda: True)
        assert result["status"] == "cancelled"
        assert sentinel.read_bytes() == b"keep-after-cancel"
        assert not (cancel_target / "data/curated/example__project" / run_dir.name).exists()
    finally:
        cancel_service.close()

    conflict_target = tmp_path / "conflict-target"
    existing = conflict_target / "data/curated/example__project" / run_dir.name
    existing.parent.mkdir(parents=True)
    shutil.copytree(run_dir, existing)
    old_candidate = b"pre-existing-target-candidate"
    (existing / "health-candidate-v1.json").write_bytes(old_candidate)
    conflict_service = _restore_service(monkeypatch, tmp_path, conflict_target)
    try:
        preview = conflict_service.preview(archive)
        assert preview["runs"][0]["state"] == "conflict"
        result = conflict_service.commit(preview["preview_id"])
        assert result["status"] == "partial"
        assert (existing / "health-candidate-v1.json").read_bytes() == old_candidate
        assert (existing / "summary.json").read_bytes() == (run_dir / "summary.json").read_bytes()
    finally:
        conflict_service.close()
