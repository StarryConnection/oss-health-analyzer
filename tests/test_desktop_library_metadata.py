from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

import pytest

from project_health import desktop_library_metadata as library_metadata
from project_health.desktop_library_metadata import (
    LibraryMetadataError,
    clear_library_metadata,
    load_library_metadata,
    save_library_metadata,
)


WORKSPACE_A = f"workspace-{'a' * 64}"
WORKSPACE_B = f"workspace-{'b' * 64}"
REPOSITORY_ID_A = f"gitlab-{'c' * 64}"
REPOSITORY_ID_B = f"gitlab-{'d' * 64}"
RUN_ID_A = json.dumps([REPOSITORY_ID_A, "20261011T000000Z"], separators=(",", ":"))


def _environment(tmp_path: Path) -> dict[str, str]:
    local_app_data = tmp_path / "LocalAppData"
    local_app_data.mkdir()
    return {"LOCALAPPDATA": str(local_app_data)}


def _payload(
    workspace_id: str = WORKSPACE_A,
    *,
    repository_id: str = REPOSITORY_ID_A,
    note: str = "本地备注",
    alias: str = "展示名称",
) -> dict[str, object]:
    run_identity = json.dumps([repository_id, "20261011T000000Z"], separators=(",", ":"))
    return {
        "version": 1,
        "workspaceId": workspace_id,
        "repositories": {repository_id: {"favorite": True, "alias": alias}},
        "runs": {run_identity: {"note": note}},
    }


def _file_path(environ: dict[str, str], workspace_id: str) -> Path:
    return (
        Path(environ["LOCALAPPDATA"])
        / "ProjectHealthStudio"
        / "library-metadata"
        / f"{workspace_id}.json"
    )


def _write_payload(environ: dict[str, str], workspace_id: str, value: object) -> Path:
    path = _file_path(environ, workspace_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return path


def test_metadata_round_trips_per_workspace_and_clear_touches_metadata_only(tmp_path):
    environ = _environment(tmp_path)
    first = _payload()
    second = _payload(WORKSPACE_B, repository_id=REPOSITORY_ID_B, note="另一工作区")
    curated = tmp_path / "curated" / "sentinel.json"
    curated.parent.mkdir()
    curated.write_text("curated sentinel", encoding="utf-8")

    save_library_metadata(WORKSPACE_A, first, environ)
    save_library_metadata(WORKSPACE_B, second, environ)

    assert load_library_metadata(WORKSPACE_A, environ) == first
    assert load_library_metadata(WORKSPACE_B, environ) == second
    assert _file_path(environ, WORKSPACE_A).parent == _file_path(environ, WORKSPACE_B).parent
    clear_library_metadata(WORKSPACE_A, environ)
    assert load_library_metadata(WORKSPACE_A, environ) is None
    assert load_library_metadata(WORKSPACE_B, environ) == second
    assert curated.read_text(encoding="utf-8") == "curated sentinel"


def test_legacy_and_v2_identity_keys_are_accepted_without_display_aliases(tmp_path):
    environ = _environment(tmp_path)
    payload = {
        "version": 1,
        "workspaceId": WORKSPACE_A,
        "repositories": {
            "legacy:github:acme/demo": {"favorite": True, "alias": "别名"},
            REPOSITORY_ID_A: {"favorite": False, "alias": ""},
        },
        "runs": {
            "acme/demo::run-1": {"note": "旧格式备注"},
            RUN_ID_A: {"note": "新格式备注"},
        },
    }

    save_library_metadata(WORKSPACE_A, payload, environ)

    assert load_library_metadata(WORKSPACE_A, environ) == {
        **payload,
        "repositories": {"legacy:github:acme/demo": {"favorite": True, "alias": "别名"}},
    }


@pytest.mark.parametrize(
    "update",
    [
        {"version": True},
        {"version": 2},
        {"workspaceId": WORKSPACE_B},
        {"extra": "unknown field"},
        {"repositories": {REPOSITORY_ID_A: {"favorite": 1, "alias": "x"}}},
        {"repositories": {"legacy:github:../outside": {"favorite": True, "alias": ""}}},
        {"repositories": {REPOSITORY_ID_A: {"favorite": True, "alias": "token=example"}}},
        {"repositories": {REPOSITORY_ID_A: {"favorite": True, "alias": "pat_" + "a" * 24}}},
        {"repositories": {REPOSITORY_ID_A: {"favorite": True, "alias": "C:\\private\\project"}}},
        {"repositories": {REPOSITORY_ID_A: {"favorite": True}}},
        {"runs": {"broken::run": {"note": "unknown identity"}}},
        {"runs": {RUN_ID_A: {"note": "Authorization: Bearer example"}}},
        {"runs": {RUN_ID_A: {"note": "token=example-only"}}},
        {"runs": {RUN_ID_A: {"note": "https://user:example@example.invalid"}}},
        {"runs": {RUN_ID_A: {"note": "../private/project"}}},
        {"runs": {RUN_ID_A: {"note": "bad\u0001control"}}},
        {"runs": {RUN_ID_A: {"note": "x" * 1001}}},
        {"repositories": {REPOSITORY_ID_A: {"favorite": False, "alias": "x" * 81}}},
    ],
)
def test_invalid_schema_identity_and_display_values_are_rejected(tmp_path, update):
    environ = _environment(tmp_path)
    payload = _payload()
    payload.update(update)

    with pytest.raises(LibraryMetadataError) as raised:
        save_library_metadata(WORKSPACE_A, payload, environ)

    assert raised.value.code == "invalid_payload"
    assert str(raised.value) == raised.value.code
    assert not _file_path(environ, WORKSPACE_A).exists()


@pytest.mark.parametrize(
    "workspace_id",
    ["", " workspace-" + "a" * 64, "workspace-" + "A" * 64, "C:\\private", "workspace-short"],
)
def test_workspace_id_never_becomes_an_arbitrary_path(tmp_path, workspace_id):
    environ = _environment(tmp_path)
    with pytest.raises(LibraryMetadataError) as raised:
        save_library_metadata(workspace_id, _payload(), environ)
    assert raised.value.code == "invalid_workspace_id"
    assert not list(Path(environ["LOCALAPPDATA"]).rglob("*.json"))


def test_unknown_or_corrupt_files_fail_safe_and_duplicate_fields_are_rejected(tmp_path):
    environ = _environment(tmp_path)
    path = _file_path(environ, WORKSPACE_A)
    path.parent.mkdir(parents=True)
    for invalid in (
        "{broken",
        json.dumps({**_payload(), "version": 2}),
        json.dumps(_payload(WORKSPACE_B)),
        '{"version":1,"version":1}',
        "x" * (64 * 1024 + 1),
    ):
        path.write_text(invalid, encoding="utf-8")
        assert load_library_metadata(WORKSPACE_A, environ) is None


def test_entry_limits_and_aggregate_json_size_are_enforced(tmp_path):
    environ = _environment(tmp_path)
    repositories = {
        f"github-{index:064x}": {"favorite": True, "alias": ""}
        for index in range(257)
    }
    with pytest.raises(LibraryMetadataError) as too_many_repositories:
        save_library_metadata(WORKSPACE_A, {
            "version": 1,
            "workspaceId": WORKSPACE_A,
            "repositories": repositories,
            "runs": {},
        }, environ)
    assert too_many_repositories.value.code == "invalid_payload"

    runs = {
        json.dumps([REPOSITORY_ID_A, f"run-{index}"], separators=(",", ":")): {"note": "n"}
        for index in range(513)
    }
    with pytest.raises(LibraryMetadataError) as too_many_runs:
        save_library_metadata(WORKSPACE_A, {
            "version": 1,
            "workspaceId": WORKSPACE_A,
            "repositories": {},
            "runs": runs,
        }, environ)
    assert too_many_runs.value.code == "invalid_payload"

    oversized = {
        "version": 1,
        "workspaceId": WORKSPACE_A,
        "repositories": {},
        "runs": {
            json.dumps([REPOSITORY_ID_A, f"run-{index}"], separators=(",", ":")): {
                "note": "n" * 1000
            }
            for index in range(70)
        },
    }
    with pytest.raises(LibraryMetadataError) as too_large:
        save_library_metadata(WORKSPACE_A, oversized, environ)
    assert too_large.value.code == "payload_too_large"


def test_documented_unicode_character_boundaries_round_trip(tmp_path):
    environ = _environment(tmp_path)
    alias = "界" * 80
    note = "😀" * 500
    run_identity = json.dumps([REPOSITORY_ID_A, "run-boundary"], separators=(",", ":"))
    payload = {
        "version": 1,
        "workspaceId": WORKSPACE_A,
        "repositories": {REPOSITORY_ID_A: {"favorite": True, "alias": alias}},
        "runs": {run_identity: {"note": note}},
    }

    save_library_metadata(WORKSPACE_A, payload, environ)

    assert load_library_metadata(WORKSPACE_A, environ) == payload


def test_failed_atomic_replace_preserves_previous_file_and_cleans_temporary(tmp_path, monkeypatch):
    environ = _environment(tmp_path)
    path = _file_path(environ, WORKSPACE_A)
    original = _payload()
    save_library_metadata(WORKSPACE_A, original, environ)
    original_bytes = path.read_bytes()

    def fail_replace(*args, **kwargs):
        raise OSError(str(path))

    monkeypatch.setattr(library_metadata.os, "replace", fail_replace)
    with pytest.raises(LibraryMetadataError) as raised:
        save_library_metadata(WORKSPACE_A, _payload(alias="new alias"), environ)

    assert raised.value.code == "storage_unavailable"
    assert str(path) not in str(raised.value)
    assert path.read_bytes() == original_bytes
    assert [entry.name for entry in path.parent.iterdir()] == [path.name]


def test_missing_environment_permissions_and_missing_root_use_safe_behavior(tmp_path, monkeypatch):
    with pytest.raises(LibraryMetadataError) as missing:
        load_library_metadata(WORKSPACE_A, {})
    assert missing.value.code == "storage_unavailable"
    assert str(tmp_path) not in str(missing.value)

    local_app_data = tmp_path / "new-local-app-data"
    environ = {"LOCALAPPDATA": str(local_app_data)}
    save_library_metadata(WORKSPACE_A, _payload(), environ)
    assert load_library_metadata(WORKSPACE_A, environ) == _payload()

    denied_root = tmp_path / "denied"
    denied_root.mkdir()
    denied_env = _environment(denied_root)
    save_library_metadata(WORKSPACE_A, _payload(), denied_env)

    def denied_open(*args, **kwargs):
        raise PermissionError("private path detail")

    monkeypatch.setattr(library_metadata.os, "open", denied_open)
    with pytest.raises(LibraryMetadataError) as denied:
        load_library_metadata(WORKSPACE_A, denied_env)
    assert denied.value.code == "storage_unavailable"
    assert "private path detail" not in str(denied.value)


def test_symlink_hardlink_and_storage_reparse_points_are_refused(tmp_path):
    environ = _environment(tmp_path)
    save_library_metadata(WORKSPACE_B, _payload(WORKSPACE_B, repository_id=REPOSITORY_ID_B), environ)
    path = _file_path(environ, WORKSPACE_A)
    outside = tmp_path / "outside.json"
    outside.write_text("outside sentinel", encoding="utf-8")
    try:
        path.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("file symlinks are unavailable")

    for operation in (
        lambda: load_library_metadata(WORKSPACE_A, environ),
        lambda: save_library_metadata(WORKSPACE_A, _payload(), environ),
        lambda: clear_library_metadata(WORKSPACE_A, environ),
    ):
        with pytest.raises(LibraryMetadataError) as raised:
            operation()
        assert raised.value.code == "unsafe_storage"

    assert path.is_symlink()
    assert outside.read_text(encoding="utf-8") == "outside sentinel"
    assert load_library_metadata(WORKSPACE_B, environ) == _payload(
        WORKSPACE_B, repository_id=REPOSITORY_ID_B
    )


def test_symlinked_library_storage_directory_is_rejected(tmp_path):
    environ = _environment(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    app_directory = Path(environ["LOCALAPPDATA"]) / "ProjectHealthStudio"
    try:
        app_directory.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks are unavailable")

    with pytest.raises(LibraryMetadataError) as raised:
        save_library_metadata(WORKSPACE_A, _payload(), environ)

    assert raised.value.code == "unsafe_storage"
    assert not (outside / "library-metadata").exists()


def test_hardlinked_metadata_is_never_read_replaced_or_removed(tmp_path):
    environ = _environment(tmp_path)
    save_library_metadata(WORKSPACE_B, _payload(WORKSPACE_B, repository_id=REPOSITORY_ID_B), environ)
    target = _file_path(environ, WORKSPACE_A)
    outside = tmp_path / "outside.json"
    outside.write_text("outside sentinel", encoding="utf-8")
    os.link(outside, target)

    for operation in (
        lambda: load_library_metadata(WORKSPACE_A, environ),
        lambda: save_library_metadata(WORKSPACE_A, _payload(), environ),
        lambda: clear_library_metadata(WORKSPACE_A, environ),
    ):
        with pytest.raises(LibraryMetadataError) as rejected:
            operation()
        assert rejected.value.code == "unsafe_storage"

    assert outside.read_text(encoding="utf-8") == "outside sentinel"


@pytest.mark.skipif(os.name != "nt", reason="requires a Windows directory junction")
def test_actual_windows_junction_library_directory_is_rejected(tmp_path):
    environ = _environment(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "sentinel.txt"
    sentinel.write_text("unchanged", encoding="utf-8")
    junction = Path(environ["LOCALAPPDATA"]) / "ProjectHealthStudio"
    created = subprocess.run(
        f'mklink /J "{junction}" "{outside}"', shell=True,
        capture_output=True, text=True, errors="replace",
    )
    assert created.returncode == 0, "Unable to create isolated junction"
    assert junction.is_junction()
    try:
        for operation in (
            lambda: load_library_metadata(WORKSPACE_A, environ),
            lambda: save_library_metadata(WORKSPACE_A, _payload(), environ),
            lambda: clear_library_metadata(WORKSPACE_A, environ),
        ):
            with pytest.raises(LibraryMetadataError) as rejected:
                operation()
            assert rejected.value.code == "unsafe_storage"
        assert [path.name for path in outside.iterdir()] == ["sentinel.txt"]
        assert sentinel.read_text(encoding="utf-8") == "unchanged"
    finally:
        if junction.is_junction():
            junction.rmdir()
