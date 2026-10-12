from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

import pytest

from project_health import desktop_view_preferences as preferences
from project_health.desktop_view_preferences import (
    ViewPreferenceError,
    clear_view_preferences,
    load_view_preferences,
    save_view_preferences,
)


WORKSPACE_A = f"workspace-{'a' * 64}"
WORKSPACE_B = f"workspace-{'b' * 64}"


def _environment(tmp_path: Path) -> dict[str, str]:
    local_app_data = tmp_path / "LocalAppData"
    local_app_data.mkdir()
    return {"LOCALAPPDATA": str(local_app_data)}


def _file_path(environ: dict[str, str], workspace_id: str) -> Path:
    return (
        Path(environ["LOCALAPPDATA"])
        / "ProjectHealthStudio"
        / "view-preferences"
        / f"{workspace_id}.json"
    )


def _payload(
    workspace_id: str,
    *,
    run_identity: str = "same/project::run-001",
    search: str = "same/project",
) -> dict[str, object]:
    return {
        "version": 1,
        "workspaceId": workspace_id,
        "runIdentity": run_identity,
        "periodRange": {"startPeriod": "2025-01", "endPeriod": "2025-03"},
        "view": "workspace",
        "tab": "data",
        "search": search,
    }


def _write_payload(environ: dict[str, str], workspace_id: str, payload: object) -> Path:
    path = _file_path(environ, workspace_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def test_preferences_are_bounded_versioned_and_scoped_per_workspace(tmp_path):
    environ = _environment(tmp_path)
    first = _payload(WORKSPACE_A)
    second = _payload(WORKSPACE_B, search="different view")

    save_view_preferences(WORKSPACE_A, first, environ)
    save_view_preferences(WORKSPACE_B, second, environ)

    assert load_view_preferences(WORKSPACE_A, environ) == first
    assert load_view_preferences(WORKSPACE_B, environ) == second
    assert _file_path(environ, WORKSPACE_A).parent == _file_path(environ, WORKSPACE_B).parent
    assert sorted(path.name for path in _file_path(environ, WORKSPACE_A).parent.iterdir()) == sorted(
        [f"{WORKSPACE_A}.json", f"{WORKSPACE_B}.json"]
    )

    clear_view_preferences(WORKSPACE_A, environ)
    assert load_view_preferences(WORKSPACE_A, environ) is None
    assert load_view_preferences(WORKSPACE_B, environ) == second


def test_comparison_view_is_persisted_in_its_workspace_only(tmp_path):
    environ = _environment(tmp_path)
    payload = {**_payload(WORKSPACE_A), "view": "comparison"}
    save_view_preferences(WORKSPACE_A, payload, environ)
    assert load_view_preferences(WORKSPACE_A, environ) == payload
    assert load_view_preferences(WORKSPACE_B, environ) is None
    with pytest.raises(ViewPreferenceError):
        save_view_preferences(WORKSPACE_A, {**payload, "view": "untrusted-page"}, environ)
    assert load_view_preferences(WORKSPACE_A, environ) == payload


def test_save_creates_only_the_missing_localappdata_root(tmp_path):
    local_app_data = tmp_path / "fresh-local-app-data"
    environ = {"LOCALAPPDATA": str(local_app_data)}

    save_view_preferences(WORKSPACE_A, _payload(WORKSPACE_A), environ)

    assert load_view_preferences(WORKSPACE_A, environ) == _payload(WORKSPACE_A)
    assert local_app_data.is_dir()
    assert (local_app_data / "ProjectHealthStudio" / "view-preferences").is_dir()


def test_save_does_not_recursively_create_missing_localappdata_ancestors(tmp_path):
    local_app_data = tmp_path / "missing-parent" / "local-app-data"
    environ = {"LOCALAPPDATA": str(local_app_data)}

    with pytest.raises(ViewPreferenceError) as raised:
        save_view_preferences(WORKSPACE_A, _payload(WORKSPACE_A), environ)

    assert raised.value.code == "storage_unavailable"
    assert not local_app_data.parent.exists()


def test_stable_legacy_and_v2_run_identities_are_accepted(tmp_path):
    environ = _environment(tmp_path)
    safe_repository_id = "gitlab-" + "c" * 64
    v2_identity = json.dumps([safe_repository_id, "run:002"], separators=(",", ":"))
    payload = _payload(WORKSPACE_A, run_identity=v2_identity, search=safe_repository_id)

    save_view_preferences(WORKSPACE_A, payload, environ)

    assert load_view_preferences(WORKSPACE_A, environ) == payload
    empty_identity = _payload(WORKSPACE_B, run_identity="")
    save_view_preferences(WORKSPACE_B, empty_identity, environ)
    assert load_view_preferences(WORKSPACE_B, environ) == empty_identity


@pytest.mark.parametrize(
    "stored",
    [
        "{broken-json",
        '{"version":0,"workspaceId":"workspace-' + "a" * 64 + '"}',
        json.dumps(_payload(WORKSPACE_B)),
        "x" * 4097,
    ],
)
def test_corrupt_old_mismatched_and_oversized_preferences_default_to_none(
    tmp_path, stored
):
    environ = _environment(tmp_path)
    path = _file_path(environ, WORKSPACE_A)
    path.parent.mkdir(parents=True)
    path.write_text(stored, encoding="utf-8")

    assert load_view_preferences(WORKSPACE_A, environ) is None


def test_byte_limit_is_checked_before_json_parsing(tmp_path):
    environ = _environment(tmp_path)
    path = _file_path(environ, WORKSPACE_A)
    path.parent.mkdir(parents=True)
    valid_json = json.dumps(_payload(WORKSPACE_A), separators=(",", ":"))
    path.write_text(valid_json + " " * (16 * 1024 + 1 - len(valid_json)), encoding="utf-8")

    assert path.stat().st_size == 16 * 1024 + 1
    assert load_view_preferences(WORKSPACE_A, environ) is None


def test_json_character_limit_defaults_to_none(tmp_path):
    environ = _environment(tmp_path)
    path = _file_path(environ, WORKSPACE_A)
    path.parent.mkdir(parents=True)
    valid_json = json.dumps(_payload(WORKSPACE_A), separators=(",", ":"))
    padded = valid_json + " " * (4097 - len(valid_json))
    path.write_text(padded, encoding="utf-8")

    assert len(padded) == 4097
    assert path.stat().st_size < 16 * 1024
    assert load_view_preferences(WORKSPACE_A, environ) is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("search", "ghp_" + "a" * 20),
        ("search", "glpat-" + "a" * 20),
        ("search", "session=private-session-value"),
        ("search", "https://user:secret@example.invalid/path"),
        ("search", "line\nbreak"),
        ("search", "a" * 32),
        ("search", "C:\\Users\\person\\project"),
        ("search", "/home/person/project"),
        ("search", "../private/project"),
        ("search", "x" * 121),
        ("runIdentity", "C:\\private\\project::run-001"),
        ("runIdentity", "../private/project::run-001"),
        ("view", "settings"),
        ("tab", "unknown"),
    ],
)
def test_invalid_values_and_credentials_are_rejected_without_persistence(
    tmp_path, field, value
):
    environ = _environment(tmp_path)
    payload = _payload(WORKSPACE_A)
    payload[field] = value

    with pytest.raises(ViewPreferenceError) as raised:
        save_view_preferences(WORKSPACE_A, payload, environ)

    assert raised.value.code == "invalid_payload"
    assert str(raised.value) == raised.value.code
    assert not _file_path(environ, WORKSPACE_A).exists()


def test_payload_schema_version_month_and_identity_must_match(tmp_path):
    environ = _environment(tmp_path)
    invalid_payloads = []
    for update in (
        {"version": True},
        {"version": 2},
        {"workspaceId": WORKSPACE_B},
        {"workspacePath": "C:\\private\\workspace"},
        {"periodRange": {"startPeriod": "2025-13", "endPeriod": "2026-01"}},
        {"periodRange": {"startPeriod": "2025-02", "endPeriod": "2025-01"}},
        {"periodRange": {"startPeriod": "", "endPeriod": "2025-01"}},
        {"periodRange": {"startPeriod": "2025-01", "endPeriod": "2025-01", "path": "x"}},
    ):
        payload = _payload(WORKSPACE_A)
        payload.update(update)
        invalid_payloads.append(payload)

    for payload in invalid_payloads:
        with pytest.raises(ViewPreferenceError) as raised:
            save_view_preferences(WORKSPACE_A, payload, environ)
        assert raised.value.code == "invalid_payload"
    assert not _file_path(environ, WORKSPACE_A).exists()


@pytest.mark.parametrize(
    "workspace_id",
    ["", " workspace-" + "a" * 64, "workspace-" + "A" * 64, "C:\\private", "workspace-short"],
)
def test_invalid_workspace_ids_never_become_paths(tmp_path, workspace_id):
    environ = _environment(tmp_path)
    with pytest.raises(ViewPreferenceError) as raised:
        save_view_preferences(workspace_id, _payload(WORKSPACE_A), environ)
    assert raised.value.code == "invalid_workspace_id"
    assert not list(Path(environ["LOCALAPPDATA"]).rglob("*.json"))


def test_missing_localappdata_and_permission_errors_use_safe_codes(tmp_path, monkeypatch):
    with pytest.raises(ViewPreferenceError) as missing:
        load_view_preferences(WORKSPACE_A, {})
    assert missing.value.code == "storage_unavailable"
    assert "LOCALAPPDATA" not in str(missing.value)
    assert str(tmp_path) not in str(missing.value)
    for operation in (
        lambda: save_view_preferences(WORKSPACE_A, _payload(WORKSPACE_A), {}),
        lambda: clear_view_preferences(WORKSPACE_A, {}),
    ):
        with pytest.raises(ViewPreferenceError) as missing_storage:
            operation()
        assert missing_storage.value.code == "storage_unavailable"
        assert str(tmp_path) not in str(missing_storage.value)

    environ = _environment(tmp_path)
    save_view_preferences(WORKSPACE_A, _payload(WORKSPACE_A), environ)

    def deny_open(*args, **kwargs):
        raise PermissionError(str(tmp_path / "private"))

    monkeypatch.setattr(preferences.os, "open", deny_open)
    with pytest.raises(ViewPreferenceError) as denied:
        load_view_preferences(WORKSPACE_A, environ)
    assert denied.value.code == "storage_unavailable"
    assert str(tmp_path) not in str(denied.value)


def test_failed_atomic_replace_preserves_previous_file_and_cleans_temp(
    tmp_path, monkeypatch
):
    environ = _environment(tmp_path)
    path = _file_path(environ, WORKSPACE_A)
    old = _payload(WORKSPACE_A, search="previous")
    save_view_preferences(WORKSPACE_A, old, environ)
    previous_bytes = path.read_bytes()

    def fail_replace(*args, **kwargs):
        raise OSError(str(path))

    monkeypatch.setattr(preferences.os, "replace", fail_replace)
    with pytest.raises(ViewPreferenceError) as raised:
        save_view_preferences(WORKSPACE_A, _payload(WORKSPACE_A, search="replacement"), environ)

    assert raised.value.code == "storage_unavailable"
    assert str(path) not in str(raised.value)
    assert path.read_bytes() == previous_bytes
    assert [entry.name for entry in path.parent.iterdir()] == [path.name]


def test_symlinked_workspace_file_is_never_read_replaced_or_removed(tmp_path):
    environ = _environment(tmp_path)
    save_view_preferences(WORKSPACE_B, _payload(WORKSPACE_B), environ)
    path = _file_path(environ, WORKSPACE_A)
    outside = tmp_path / "outside.json"
    outside.write_text("outside sentinel", encoding="utf-8")
    try:
        path.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("file symlinks are unavailable")

    for operation in (
        lambda: load_view_preferences(WORKSPACE_A, environ),
        lambda: save_view_preferences(WORKSPACE_A, _payload(WORKSPACE_A), environ),
        lambda: clear_view_preferences(WORKSPACE_A, environ),
    ):
        with pytest.raises(ViewPreferenceError) as raised:
            operation()
        assert raised.value.code == "unsafe_storage"

    assert path.is_symlink()
    assert outside.read_text(encoding="utf-8") == "outside sentinel"
    assert load_view_preferences(WORKSPACE_B, environ) == _payload(WORKSPACE_B)


def test_symlinked_storage_directory_is_rejected(tmp_path):
    environ = _environment(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    app_directory = Path(environ["LOCALAPPDATA"]) / "ProjectHealthStudio"
    try:
        app_directory.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks are unavailable")

    with pytest.raises(ViewPreferenceError) as raised:
        save_view_preferences(WORKSPACE_A, _payload(WORKSPACE_A), environ)

    assert raised.value.code == "unsafe_storage"
    assert not (outside / "view-preferences").exists()


def test_hardlinked_preferences_are_never_read_replaced_or_removed(tmp_path):
    environ = _environment(tmp_path)
    save_view_preferences(WORKSPACE_B, _payload(WORKSPACE_B), environ)
    target = _file_path(environ, WORKSPACE_A)
    outside = tmp_path / "outside.json"
    outside.write_text("outside sentinel", encoding="utf-8")
    os.link(outside, target)
    for operation in (
        lambda: load_view_preferences(WORKSPACE_A, environ),
        lambda: save_view_preferences(WORKSPACE_A, _payload(WORKSPACE_A), environ),
        lambda: clear_view_preferences(WORKSPACE_A, environ),
    ):
        with pytest.raises(ViewPreferenceError) as rejected:
            operation()
        assert rejected.value.code == "unsafe_storage"
    assert target.read_text(encoding="utf-8") == "outside sentinel"
    assert outside.read_text(encoding="utf-8") == "outside sentinel"


@pytest.mark.skipif(os.name != "nt", reason="requires a Windows directory junction")
def test_actual_windows_junction_storage_is_rejected_without_external_writes(tmp_path):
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
            lambda: load_view_preferences(WORKSPACE_A, environ),
            lambda: save_view_preferences(WORKSPACE_A, _payload(WORKSPACE_A), environ),
            lambda: clear_view_preferences(WORKSPACE_A, environ),
        ):
            with pytest.raises(ViewPreferenceError) as rejected:
                operation()
            assert rejected.value.code == "unsafe_storage"
        assert [path.name for path in outside.iterdir()] == ["sentinel.txt"]
        assert sentinel.read_text(encoding="utf-8") == "unchanged"
    finally:
        if junction.is_junction():
            junction.rmdir()
