from hashlib import sha256
from io import BytesIO
import json
import shutil
import zipfile

import pytest

from project_health.application.curated_backup import build_curated_backup, CuratedBackupError
from project_health.application.curated_import import CuratedImportError, CuratedImportService
from project_health.application import curated_restore
from project_health.application.curated_restore import CuratedRestoreError, CuratedRestoreService
from test_curated_backup import _make_v1_run, _selection
from test_curated_restore import _service_with_temp, _mutate_manifest
from test_curated_restore import _make_v2_run
from test_contributor_archive_compat import _add_extension
from test_candidate_import import _attach_candidate


def test_activity_days_import_backup_restore_and_legacy(tmp_path, monkeypatch):
    workspace = tmp_path / 'source'
    run = _make_v1_run(workspace, include_active_days=True)
    sidecar = (run / 'activity-days.json').read_bytes()
    source = workspace / 'data' / 'curated'
    imported = tmp_path / 'imported'
    importer = CuratedImportService(imported)
    preview = importer.preview(source)
    assert preview['can_import'], preview['errors']
    assert importer.commit(preview['preview_id'])['status'] == 'imported'
    assert (imported / 'data/curated/example__project/run-001/activity-days.json').read_bytes() == sidecar
    backup = build_curated_backup(workspace, [_selection(run)])
    assert backup.manifest['schema_version'] == 4
    target = tmp_path / 'restored'
    restore = _service_with_temp(monkeypatch, tmp_path, target)
    preview = restore.preview(backup.archive)
    assert preview['can_restore']
    assert restore.commit(preview['preview_id'])['status'] == 'imported'
    assert (target / 'data/curated/example__project/run-001/activity-days.json').read_bytes() == sidecar
    invalid_version = _mutate_manifest(backup.archive, lambda m: m.update(schema_version=1))
    with pytest.raises(CuratedRestoreError):
        restore.preview(invalid_version)
    (run / 'activity-days.json').unlink()
    legacy = build_curated_backup(workspace, [_selection(run)])
    assert legacy.manifest['schema_version'] == 1
    assert legacy.manifest['limits']['max_payload_files'] == 128
    assert _service_with_temp(monkeypatch, tmp_path, tmp_path / 'legacy-target').preview(legacy.archive)['can_restore']


def test_corrupt_activity_days_is_rejected_at_all_boundaries(tmp_path, monkeypatch):
    workspace = tmp_path / 'source'
    run = _make_v1_run(workspace, include_active_days=True)
    backup = build_curated_backup(workspace, [_selection(run)])
    sidecar = run / 'activity-days.json'
    broken = json.loads(sidecar.read_bytes())
    broken['summary_sha256'] = '0' * 64
    raw = json.dumps(broken).encode()
    sidecar.write_bytes(raw)
    assert not CuratedImportService(tmp_path / 'imported').preview(workspace / 'data/curated')['can_import']
    with pytest.raises(CuratedBackupError):
        build_curated_backup(workspace, [_selection(run)])
    # Change both payload and manifest digest, so restoration must validate semantics.
    with zipfile.ZipFile(BytesIO(backup.archive)) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    name = next(name for name in files if name.endswith('/activity-days.json'))
    manifest = json.loads(files['manifest.json'])
    record = next(f for f in manifest['runs'][0]['files'] if f['path'] == name)
    manifest['payload_total_uncompressed_bytes'] += len(raw) - record['size_bytes']
    record.update(size_bytes=len(raw), sha256=sha256(raw).hexdigest())
    files[name] = raw
    files['manifest.json'] = json.dumps(manifest, separators=(',', ':')).encode()
    stream = BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        for filename, data in files.items():
            archive.writestr(filename, data)
    with pytest.raises(CuratedRestoreError):
        _service_with_temp(monkeypatch, tmp_path).preview(stream.getvalue())


def test_sidecar_conflict_and_change_after_preview_are_safe(tmp_path):
    workspace = tmp_path / 'source'
    run = _make_v1_run(workspace, include_active_days=True)
    source = workspace / 'data/curated'
    target = tmp_path / 'target'
    existing = target / 'data/curated/example__project/run-001'
    existing.parent.mkdir(parents=True)
    shutil.copytree(run, existing)
    (existing / 'activity-days.json').write_bytes(b'{}')
    preview = CuratedImportService(target).preview(source)
    assert not preview['can_import']
    assert preview['items'][0]['state'] == 'conflict'

    new_target = tmp_path / 'new-target'
    service = CuratedImportService(new_target)
    preview = service.preview(source)
    assert preview['can_import']
    (run / 'activity-days.json').write_bytes(b'{}')
    with pytest.raises(CuratedImportError):
        service.commit(preview['preview_id'])
    assert not (new_target / 'data/curated/example__project/run-001').exists()


def test_bulk_version_four_and_versioned_limits(tmp_path, monkeypatch):
    workspace = tmp_path / 'source'
    runs = [_make_v1_run(workspace, run_id=f'run-{i:03}', include_active_days=True) for i in range(26)]
    backup = build_curated_backup(workspace, [_selection(run) for run in runs])
    assert backup.manifest['schema_version'] == 4
    assert backup.manifest['payload_file_count'] == 26 * 5
    assert backup.manifest['limits']['max_payload_files'] == 32 * 7
    target = tmp_path / 'target'
    service = _service_with_temp(monkeypatch, tmp_path, target)
    preview = service.preview(backup.archive)
    assert preview['can_restore']
    assert service.commit(preview['preview_id'])['status'] == 'imported'
    for run in runs:
        assert (target / 'data/curated/example__project' / run.name / 'activity-days.json').read_bytes() == (run / 'activity-days.json').read_bytes()
    malformed = _mutate_manifest(backup.archive, lambda m: m['limits'].update(max_payload_files=128))
    with pytest.raises(CuratedRestoreError):
        service.preview(malformed)


@pytest.mark.parametrize('version', [2, 3])
def test_legacy_extension_archives_keep_original_limits(tmp_path, monkeypatch, version):
    workspace = tmp_path / 'source'
    if version == 2:
        run, identity = _make_v2_run(workspace)
        (run / 'activity-days.json').unlink(missing_ok=True)
        _add_extension(run)
        selection = {'schema_version': 2, 'repo': identity['path'],
                     'source_run_id': run.name, 'repository_identity': identity}
    else:
        run = _make_v1_run(workspace)
        (run / 'activity-days.json').unlink(missing_ok=True)
        _attach_candidate(run)
        selection = _selection(run)
    backup = build_curated_backup(workspace, [selection])
    assert backup.manifest['schema_version'] == version
    assert backup.manifest['limits']['max_payload_files'] == 128
    staging = tmp_path.parent / f's{version}'
    staging.mkdir()
    monkeypatch.setattr(curated_restore.tempfile, 'tempdir', str(staging))
    service = CuratedRestoreService(tmp_path.parent / f't{version}')
    preview = service.preview(backup.archive)
    assert preview['can_restore']
    assert service.commit(preview['preview_id'])['status'] == 'imported'
    malformed = _mutate_manifest(backup.archive, lambda m: m['limits'].update(max_payload_files=224))
    with pytest.raises(CuratedRestoreError):
        service.preview(malformed)
