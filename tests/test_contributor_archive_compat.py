from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import zipfile

import pytest

from project_health.analytics.contributor_extensions import build_contributor_extensions
from project_health.application.curated_backup import CuratedBackupError, build_curated_backup
from project_health.application.curated_restore import CuratedRestoreError
from test_curated_restore import (
    _COMMIT_EVENTS, _archive_for, _make_v1_run, _make_v2_run,
    _members, _mutate_manifest, _service_with_temp,
)


def _add_extension(run_dir: Path) -> dict:
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (run_dir / "metrics.jsonl").read_text(encoding="utf-8").splitlines()]
    commits = [{
        "schema_version": 2, "resource": "commit", "repo": summary["repo"],
        "source_run_id": run_dir.name, "repository_id": summary["repository_identity"]["repository_id"],
        "record_id": record_id, "event_time": event_time,
        "raw": {"author": {"id": index + 1, "type": "User"}},
    } for index, (record_id, event_time) in enumerate(_COMMIT_EVENTS)]
    extension = build_contributor_extensions(summary, rows, commits)
    (run_dir / "contributor-structure.json").write_text(json.dumps(extension), encoding="utf-8")
    return extension


@pytest.mark.parametrize("archive_schema", [1, 2])
def test_mixed_runs_with_extension_round_trip_and_report_actual_archive_schema(tmp_path, monkeypatch, archive_schema):
    source = tmp_path / "source"
    legacy = _make_v1_run(source, run_id="legacy-run")
    run_dir, identity = _make_v2_run(source)
    _add_extension(run_dir)
    selections = [
        {"schema_version": 1, "repo": "example/project", "source_run_id": legacy.name},
        {"schema_version": 2, "repo": identity["path"], "source_run_id": run_dir.name,
         "repository_identity": identity},
    ]
    archive = build_curated_backup(source, selections)
    assert archive.manifest["schema_version"] == 2
    assert archive.manifest["payload_file_count"] == 9
    # Releases before the format correction could produce valid extensions in
    # schema-1 archives. They remain readable, including their actual metadata.
    payload = _mutate_manifest(archive.archive, lambda manifest: manifest.update(schema_version=archive_schema))
    target = tmp_path / "target"
    service = _service_with_temp(monkeypatch, tmp_path, target)
    try:
        preview = service.preview(payload)
        assert preview["archive"]["schema_version"] == archive_schema
        assert preview["status"] == "ready"
        result = service.commit(preview["preview_id"])
        assert result["status"] == "imported"
        assert result["summary"]["imported_run_count"] == 2
        for original in (legacy, run_dir):
            restored = target / "data" / "curated" / original.parent.name / original.name
            assert {p.name: sha256(p.read_bytes()).hexdigest() for p in restored.iterdir()} == {
                p.name: sha256(p.read_bytes()).hexdigest() for p in original.iterdir()
            }
    finally:
        service.close()


@pytest.mark.parametrize("mutation", ["empty", "version", "identity", "source", "unknown_field"])
def test_backup_refuses_invalid_extension_before_publishing_archive(tmp_path, mutation):
    source = tmp_path / "source"
    run_dir, identity = _make_v2_run(source)
    extension = _add_extension(run_dir)
    if mutation == "empty":
        extension = {}
    elif mutation == "version":
        extension["schema_version"] = 99
    elif mutation == "identity":
        extension["repository_identity"] = {**identity, "remote_id": "999"}
    elif mutation == "source":
        extension["source"]["requested_window"]["start"] = "2024-01-01T00:00:00Z"
    else:
        extension["unrecognized_payload"] = "must-not-be-packed"
    (run_dir / "contributor-structure.json").write_text(json.dumps(extension), encoding="utf-8")
    with pytest.raises(CuratedBackupError) as error:
        _archive_for(source, run_dir, repo=identity["path"], identity=identity)
    assert error.value.code == "invalid_curated_run"


def test_restore_revalidates_extension_before_materializing_even_with_correct_zip_hashes(tmp_path, monkeypatch):
    source = tmp_path / "source"
    run_dir, identity = _make_v2_run(source)
    extension = _add_extension(run_dir)
    archive = _archive_for(source, run_dir, repo=identity["path"], identity=identity)
    entries = {name: value for name, value, _, _ in _members(archive)}
    manifest = json.loads(entries["manifest.json"])
    path = next(name for name in entries if name.endswith("/contributor-structure.json"))
    invalid = deepcopy(extension)
    invalid["schema_version"] = 99
    replacement = json.dumps(invalid).encode()
    old_size = len(entries[path])
    entries[path] = replacement
    for record in manifest["runs"][0]["files"]:
        if record["path"] == path:
            record.update(size_bytes=len(replacement), sha256=sha256(replacement).hexdigest())
    manifest["payload_total_uncompressed_bytes"] += len(replacement) - old_size
    entries["manifest.json"] = json.dumps(manifest).encode()
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as output:
        for name, content in entries.items():
            output.writestr(name, content)
    monkeypatch.setattr("project_health.application.curated_restore._materialize",
                        lambda *_: pytest.fail("invalid extension must be rejected before staging"))
    target = tmp_path / "target"
    service = _service_with_temp(monkeypatch, tmp_path, target)
    try:
        with pytest.raises(CuratedRestoreError) as error:
            service.preview(buffer.getvalue())
        assert error.value.code == "invalid_curated_run"
        assert not (target / "data" / "curated").exists()
    finally:
        service.close()


def test_unknown_archive_version_is_explicitly_unsupported_before_target_write(tmp_path, monkeypatch):
    source = tmp_path / "source"
    run_dir = _make_v1_run(source)
    archive = _archive_for(source, run_dir)
    target = tmp_path / "target"
    service = _service_with_temp(monkeypatch, tmp_path, target)
    try:
        with pytest.raises(CuratedRestoreError) as error:
            service.preview(_mutate_manifest(archive, lambda manifest: manifest.update(schema_version=99)))
        assert error.value.code == "unsupported_archive_version"
        assert not (target / "data" / "curated").exists()
    finally:
        service.close()
