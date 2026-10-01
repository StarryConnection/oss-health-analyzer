from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

from project_health import __version__
from project_health import build_identity


def test_source_identity_reads_git_from_module_root_not_current_directory(
    monkeypatch,
    tmp_path: Path,
) -> None:
    calls: list[tuple[list[str], dict[str, object]]] = []

    def run(args, **kwargs):
        calls.append((args, kwargs))
        stdout = "a" * 40 if args[1] == "rev-parse" else " M tracked.py\n?? new.py\n"
        return subprocess.CompletedProcess(args, 0, stdout=stdout)

    monkeypatch.setattr(build_identity.subprocess, "run", run)
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.chdir(tmp_path)

    result = build_identity.get_build_identity()

    assert result == {
        "product_version": __version__,
        "source_commit": "a" * 40,
        "source_dirty": True,
        "build_id": "source",
        "artifact_sha256": None,
        "metadata_valid": None,
    }
    assert [call[0][1] for call in calls] == ["rev-parse", "status"]
    assert all(
        kwargs["cwd"] == Path(build_identity.__file__).resolve().parents[2]
        for _, kwargs in calls
    )
    assert all(
        "--untracked-files=all" in args
        for args, _ in calls
        if "status" in args
    )


def test_frozen_identity_only_reports_manifest_after_executable_hash_matches(
    tmp_path: Path,
) -> None:
    executable = tmp_path / "ProjectHealthStudio.exe"
    executable.write_bytes(b"desktop executable bytes")
    manifest = executable.with_suffix(".build-info.json")
    digest = hashlib.sha256(executable.read_bytes()).hexdigest()
    manifest.write_text(
        json.dumps(
            {
                "product_version": __version__,
                "source_commit": "b" * 40,
                "source_dirty": False,
                "build_id": "plan60-test",
                "artifact_sha256": digest,
            }
        ),
        encoding="utf-8",
    )

    build_identity._frozen_identity.cache_clear()
    try:
        verified = build_identity._frozen_identity(executable)
        assert verified["metadata_valid"] is True
        assert verified["source_commit"] == "b" * 40
        assert verified["artifact_sha256"] == digest

        executable.write_bytes(b"changed executable bytes")
        build_identity._frozen_identity.cache_clear()
        changed = build_identity._frozen_identity(executable)
        assert changed["metadata_valid"] is False
        assert changed["source_commit"] is None
        assert changed["build_id"] is None
        assert changed["artifact_sha256"] is None
    finally:
        build_identity._frozen_identity.cache_clear()


def test_frozen_identity_marks_missing_metadata_unknown(tmp_path: Path) -> None:
    executable = tmp_path / "ProjectHealthStudio.exe"
    executable.write_bytes(b"desktop executable bytes")

    build_identity._frozen_identity.cache_clear()
    try:
        result = build_identity._frozen_identity(executable)
    finally:
        build_identity._frozen_identity.cache_clear()

    assert result["metadata_valid"] is False
    assert result["source_commit"] is None
    assert result["source_dirty"] is None
    assert result["build_id"] is None
    assert result["artifact_sha256"] is None


def test_windows_executable_version_resource_matches_product_version() -> None:
    repository_root = Path(__file__).resolve().parents[1]
    version_info = (repository_root / "packaging" / "windows_version_info.txt").read_text(
        encoding="utf-8"
    )
    numeric_version = tuple(int(part) for part in __version__.split(".")) + (0,)
    tuple_text = "(" + ", ".join(str(part) for part in numeric_version) + ")"

    assert f"filevers={tuple_text}" in version_info
    assert f"prodvers={tuple_text}" in version_info
    assert f'FileVersion", "{__version__}"' in version_info
    assert f'ProductVersion", "{__version__}"' in version_info
