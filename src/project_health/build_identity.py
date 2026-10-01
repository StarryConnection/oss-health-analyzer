"""Product and source identity shown by the local desktop application."""

from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from project_health import __version__


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_GIT_COMMIT = re.compile(r"^[0-9a-f]{40,64}$")
_MAX_MANIFEST_BYTES = 16_384


def get_build_identity() -> dict[str, str | bool | None]:
    """Return verified artifact identity or the current source checkout identity."""

    if getattr(sys, "frozen", False):
        return _frozen_identity(Path(sys.executable))

    source_root = Path(__file__).resolve().parents[2]
    commit, dirty = _source_status(source_root)
    return {
        "product_version": __version__,
        "source_commit": commit,
        "source_dirty": dirty,
        "build_id": "source",
        "artifact_sha256": None,
        "metadata_valid": None,
    }


@lru_cache(maxsize=4)
def _frozen_identity(executable: Path) -> dict[str, str | bool | None]:
    manifest_path = executable.with_suffix(".build-info.json")
    base: dict[str, str | bool | None] = {
        "product_version": __version__,
        "source_commit": None,
        "source_dirty": None,
        "build_id": None,
        "artifact_sha256": None,
        "metadata_valid": False,
    }
    try:
        if manifest_path.stat().st_size > _MAX_MANIFEST_BYTES:
            return base
        payload = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return base
    if not isinstance(payload, dict):
        return base

    commit = payload.get("source_commit")
    dirty = payload.get("source_dirty")
    build_id = payload.get("build_id")
    digest = payload.get("artifact_sha256")
    version = payload.get("product_version")
    if not (
        isinstance(commit, str)
        and _GIT_COMMIT.fullmatch(commit)
        and isinstance(dirty, bool)
        and isinstance(build_id, str)
        and 1 <= len(build_id) <= 128
        and isinstance(digest, str)
        and _SHA256.fullmatch(digest)
        and version == __version__
    ):
        return base

    try:
        actual_digest = _sha256(executable)
    except OSError:
        return base
    if actual_digest != digest:
        return base

    return {
        **base,
        "source_commit": commit,
        "source_dirty": dirty,
        "build_id": build_id,
        "artifact_sha256": digest,
        "metadata_valid": True,
    }


def _source_status(root: Path) -> tuple[str | None, bool | None]:
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
            timeout=3,
        ).stdout.strip()
        if not _GIT_COMMIT.fullmatch(commit):
            return None, None
        dirty = bool(
            subprocess.run(
                ["git", "status", "--porcelain=v1", "--untracked-files=all"],
                cwd=root,
                capture_output=True,
                text=True,
                check=True,
                timeout=5,
            ).stdout
        )
    except (OSError, subprocess.SubprocessError):
        return None, None
    return commit, dirty


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
