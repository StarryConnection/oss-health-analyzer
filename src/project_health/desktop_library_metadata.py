"""Bounded, workspace-scoped persistence for local library display metadata."""

from __future__ import annotations

from collections.abc import Mapping
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from typing import Any

from . import desktop_view_preferences as _view_preferences


_VERSION = 1
_WORKSPACE_ID = re.compile(r"^workspace-[a-f0-9]{64}$")
_REPOSITORY_ID = re.compile(r"^(?:github|gitee|gitlab)-[a-f0-9]{64}$")
_LEGACY_REPOSITORY_KEY = re.compile(r"^legacy:github:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_V1_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_RUN_PART = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,239}$")
_SENSITIVE_PATTERNS = (
    re.compile(r"\b(?:gh[pousr]_[a-z0-9_]{12,}|github_pat_[a-z0-9_]{12,}|glpat-[a-z0-9_-]{12,})\b", re.IGNORECASE),
    re.compile(r"\bpat[-_][a-z0-9_-]{12,}\b", re.IGNORECASE),
    re.compile(r"\b(?:access[_-]?token|private[_-]?token|oauth[_-]?token|refresh[_-]?token|token|pat|api[_-]?key|authorization|session(?:[_-]?(?:id|token))?|password|secret)\s*[:=]\s*\S+", re.IGNORECASE),
    re.compile(r"\bbearer\s+\S+", re.IGNORECASE),
    re.compile(r"\bhttps?://\S+", re.IGNORECASE),
)
_LOCAL_PATH_PATTERNS = (
    re.compile(r"(?:^|[\s\"'(])(?:[a-z]:[\\/]|\\\\)[^\s<>\"']+", re.IGNORECASE),
    re.compile(r"(?:^|[\s\"'(])/(?!/)[^\s<>\"']+"),
    re.compile(r"(?:^|[\s\"'(])(?:\.\.?[\\/]|~[\\/]|file:[\\/])", re.IGNORECASE),
)
_TOP_LEVEL_FIELDS = frozenset({"version", "workspaceId", "repositories", "runs"})
_MAX_ALIAS_CHARACTERS = 80
_MAX_NOTE_CHARACTERS = 1000
_MAX_REPOSITORIES = 256
_MAX_RUNS = 512
_MAX_FILE_BYTES = 64 * 1024
_MAX_JSON_CHARACTERS = 64 * 1024


class LibraryMetadataError(RuntimeError):
    """A path-free error with a stable machine-readable code."""

    _CODES = frozenset(
        {
            "invalid_workspace_id",
            "invalid_payload",
            "payload_too_large",
            "storage_unavailable",
            "unsafe_storage",
        }
    )

    def __init__(self, code: str):
        self.code = code if code in self._CODES else "storage_unavailable"
        super().__init__(self.code)


def load_library_metadata(
    workspace_id: str, environ: Mapping[str, str]
) -> dict[str, Any] | None:
    """Load this workspace's version-1 metadata, or return ``None`` if absent/bad."""

    filename = _workspace_filename(workspace_id)
    directory = _library_directory(environ, create=False)
    if directory is None:
        return None
    target = directory / filename
    file_info = _entry_info(target)
    if file_info is None:
        return None
    if not _is_regular_file(file_info):
        raise LibraryMetadataError("unsafe_storage")
    if file_info.st_size > _MAX_FILE_BYTES:
        return None

    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(target, flags)
    except FileNotFoundError:
        return None
    except OSError:
        raise LibraryMetadataError("storage_unavailable") from None

    try:
        with os.fdopen(descriptor, "rb") as handle:
            descriptor = -1
            opened_info = os.fstat(handle.fileno())
            current_info = _entry_info(target)
            if (
                not _is_regular_file(opened_info)
                or current_info is None
                or not _is_regular_file(current_info)
                or not _same_file_entry(file_info, opened_info)
                or not _same_file_entry(opened_info, current_info)
            ):
                raise LibraryMetadataError("unsafe_storage")
            contents = handle.read(_MAX_FILE_BYTES + 1)
    except LibraryMetadataError:
        raise
    except OSError:
        raise LibraryMetadataError("storage_unavailable") from None
    finally:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError:
                pass

    if len(contents) > _MAX_FILE_BYTES:
        return None
    try:
        text = contents.decode("utf-8")
        if _utf16_length(text) > _MAX_JSON_CHARACTERS:
            return None
        payload = json.loads(text, object_pairs_hook=_unique_object)
        clean = _validate_metadata(workspace_id, payload)
        if clean is None:
            return None
        _serialize(clean)
        return clean
    except (UnicodeDecodeError, UnicodeEncodeError, json.JSONDecodeError, ValueError, TypeError):
        return None
    except LibraryMetadataError as error:
        if error.code == "payload_too_large":
            return None
        raise


def save_library_metadata(
    workspace_id: str, payload: object, environ: Mapping[str, str]
) -> None:
    """Validate and atomically replace only this workspace's metadata file."""

    filename = _workspace_filename(workspace_id)
    clean = _validate_metadata(workspace_id, payload)
    if clean is None:
        raise LibraryMetadataError("invalid_payload")
    encoded = _serialize(clean)

    directory = _library_directory(environ, create=True)
    if directory is None:
        raise LibraryMetadataError("storage_unavailable")
    target = directory / filename
    _ensure_replaceable_target(target)

    descriptor = -1
    temporary: Path | None = None
    temporary_info = None
    try:
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".library-metadata-", suffix=".tmp", dir=directory
        )
        temporary = Path(temporary_name)
        temporary_info = os.fstat(descriptor)
        if not _is_regular_file(temporary_info):
            raise LibraryMetadataError("unsafe_storage")
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = -1
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())

        if _library_directory(environ, create=False) is None:
            raise LibraryMetadataError("unsafe_storage")
        _ensure_replaceable_target(target)
        current_temporary_info = _entry_info(temporary)
        if (
            current_temporary_info is None
            or not _is_regular_file(current_temporary_info)
            or not _same_file_entry(temporary_info, current_temporary_info)
        ):
            raise LibraryMetadataError("unsafe_storage")
        os.replace(temporary, target)
        temporary = None
    except LibraryMetadataError:
        raise
    except OSError:
        raise LibraryMetadataError("storage_unavailable") from None
    finally:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError:
                pass
        if temporary is not None:
            try:
                temporary.unlink()
            except OSError:
                pass


def clear_library_metadata(workspace_id: str, environ: Mapping[str, str]) -> None:
    """Clear this workspace's metadata file only; curated results are untouched."""

    filename = _workspace_filename(workspace_id)
    directory = _library_directory(environ, create=False)
    if directory is None:
        return
    target = directory / filename
    file_info = _entry_info(target)
    if file_info is None:
        return
    if not _is_regular_file(file_info):
        raise LibraryMetadataError("unsafe_storage")
    if _library_directory(environ, create=False) is None:
        raise LibraryMetadataError("unsafe_storage")
    try:
        current_info = _entry_info(target)
        if current_info is None:
            return
        if not _is_regular_file(current_info) or not _same_file_entry(file_info, current_info):
            raise LibraryMetadataError("unsafe_storage")
        target.unlink()
    except LibraryMetadataError:
        raise
    except FileNotFoundError:
        return
    except OSError:
        raise LibraryMetadataError("storage_unavailable") from None


def _workspace_filename(workspace_id: str) -> str:
    if type(workspace_id) is not str or _WORKSPACE_ID.fullmatch(workspace_id) is None:
        raise LibraryMetadataError("invalid_workspace_id")
    return f"{workspace_id}.json"


def _library_directory(environ: Mapping[str, str], *, create: bool) -> Path | None:
    if not isinstance(environ, Mapping):
        raise LibraryMetadataError("storage_unavailable")
    local_app_data = environ.get("LOCALAPPDATA")
    if (
        type(local_app_data) is not str
        or not local_app_data
        or local_app_data != local_app_data.strip()
    ):
        raise LibraryMetadataError("storage_unavailable")
    root = Path(local_app_data)
    if not root.is_absolute() or any(part in {".", ".."} for part in root.parts):
        raise LibraryMetadataError("storage_unavailable")

    info = _entry_info(root)
    if info is None:
        if not create:
            return None
        try:
            root.mkdir()
        except FileExistsError:
            pass
        except OSError:
            raise LibraryMetadataError("storage_unavailable") from None
        info = _entry_info(root)
        if info is None:
            raise LibraryMetadataError("storage_unavailable")
    if not _is_real_directory(info):
        raise LibraryMetadataError("unsafe_storage")

    directory = root
    for name in ("ProjectHealthStudio", "library-metadata"):
        directory = directory / name
        info = _entry_info(directory)
        if info is None:
            if not create:
                return None
            try:
                directory.mkdir()
            except FileExistsError:
                pass
            except OSError:
                raise LibraryMetadataError("storage_unavailable") from None
            info = _entry_info(directory)
        if info is None or not _is_real_directory(info):
            raise LibraryMetadataError("unsafe_storage")
    return directory


def _entry_info(path: Path):
    try:
        return _view_preferences._entry_info(path)
    except _view_preferences.ViewPreferenceError as error:
        raise LibraryMetadataError(error.code) from None


def _is_reparse_point(info: os.stat_result) -> bool:
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & reparse_flag)


def _is_real_directory(info: os.stat_result) -> bool:
    return _view_preferences._is_real_directory(info) and not _is_reparse_point(info)


def _is_regular_file(info: os.stat_result) -> bool:
    return _view_preferences._is_regular_file(info) and not _is_reparse_point(info)


def _same_file_entry(left: os.stat_result, right: os.stat_result) -> bool:
    return _view_preferences._same_file_entry(left, right)


def _ensure_replaceable_target(target: Path) -> None:
    try:
        _view_preferences._ensure_replaceable_target(target)
    except _view_preferences.ViewPreferenceError as error:
        raise LibraryMetadataError(error.code) from None


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    try:
        return _view_preferences._unique_object(pairs)
    except ValueError:
        raise


def _validate_metadata(workspace_id: str, value: object) -> dict[str, Any] | None:
    if (
        type(value) is not dict
        or set(value) != _TOP_LEVEL_FIELDS
        or type(value.get("version")) is not int
        or value["version"] != _VERSION
        or type(value.get("workspaceId")) is not str
        or value["workspaceId"] != workspace_id
        or type(value.get("repositories")) is not dict
        or type(value.get("runs")) is not dict
    ):
        return None
    repositories_raw = value["repositories"]
    runs_raw = value["runs"]
    if len(repositories_raw) > _MAX_REPOSITORIES or len(runs_raw) > _MAX_RUNS:
        return None
    if any(type(key) is not str for key in repositories_raw) or any(
        type(key) is not str for key in runs_raw
    ):
        return None

    repositories: dict[str, dict[str, Any]] = {}
    for key in sorted(repositories_raw):
        entry = repositories_raw[key]
        if (
            type(key) is not str
            or not _valid_repository_key(key)
            or type(entry) is not dict
            or set(entry) != {"favorite", "alias"}
            or type(entry["favorite"]) is not bool
            or not _valid_text(entry["alias"], _MAX_ALIAS_CHARACTERS, allow_newlines=False)
        ):
            return None
        if entry["favorite"] or entry["alias"]:
            repositories[key] = {"favorite": entry["favorite"], "alias": entry["alias"]}

    runs: dict[str, dict[str, str]] = {}
    for key in sorted(runs_raw):
        entry = runs_raw[key]
        if (
            type(key) is not str
            or not _valid_run_identity(key)
            or type(entry) is not dict
            or set(entry) != {"note"}
            or not _valid_text(entry["note"], _MAX_NOTE_CHARACTERS, allow_newlines=True)
        ):
            return None
        if entry["note"]:
            runs[key] = {"note": entry["note"]}

    return {
        "version": _VERSION,
        "workspaceId": workspace_id,
        "repositories": repositories,
        "runs": runs,
    }


def _valid_repository_key(value: str) -> bool:
    if _REPOSITORY_ID.fullmatch(value):
        return True
    if _LEGACY_REPOSITORY_KEY.fullmatch(value) is None:
        return False
    repository = value.removeprefix("legacy:github:")
    return all(part not in {".", ".."} for part in repository.split("/"))


def _valid_run_identity(value: str) -> bool:
    if (
        not value
        or _utf16_length(value) > 512
        or value != value.strip()
        or _has_control_character(value)
        or any(0xD800 <= ord(character) <= 0xDFFF for character in value)
        or _has_secret_or_path(value)
    ):
        return False
    if value.startswith("["):
        try:
            parts = json.loads(value, object_pairs_hook=_unique_object)
        except (json.JSONDecodeError, ValueError, TypeError):
            return False
        return (
            type(parts) is list
            and len(parts) == 2
            and type(parts[0]) is str
            and _REPOSITORY_ID.fullmatch(parts[0]) is not None
            and type(parts[1]) is str
            and _RUN_PART.fullmatch(parts[1]) is not None
            and _utf16_length(parts[1]) <= 240
            and json.dumps(parts, ensure_ascii=False, separators=(",", ":")) == value
        )
    separator = value.find("::")
    if separator <= 0:
        return False
    repository = value[:separator]
    run_id = value[separator + 2 :]
    return (
        _V1_REPOSITORY.fullmatch(repository) is not None
        and _RUN_PART.fullmatch(run_id) is not None
        and all(part not in {".", ".."} for part in repository.split("/"))
    )


def _valid_text(value: object, maximum: int, *, allow_newlines: bool) -> bool:
    if type(value) is not str or _utf16_length(value) > maximum:
        return False
    if any(0xD800 <= ord(character) <= 0xDFFF for character in value):
        return False
    if _has_control_character(value, allow_newlines=allow_newlines):
        return False
    return not _has_secret_or_path(value)


def _has_control_character(value: str, *, allow_newlines: bool = False) -> bool:
    allowed = {0x09, 0x0A, 0x0D} if allow_newlines else set()
    return any((ord(character) < 0x20 and ord(character) not in allowed) or ord(character) == 0x7F for character in value)


def _has_secret_or_path(value: str) -> bool:
    return any(pattern.search(value) is not None for pattern in _SENSITIVE_PATTERNS) or "\\" in value or any(
        pattern.search(value) is not None for pattern in _LOCAL_PATH_PATTERNS
    )


def _serialize(payload: dict[str, Any]) -> bytes:
    try:
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        encoded = text.encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError):
        raise LibraryMetadataError("invalid_payload") from None
    if _utf16_length(text) > _MAX_JSON_CHARACTERS or len(encoded) > _MAX_FILE_BYTES:
        raise LibraryMetadataError("payload_too_large")
    return encoded


def _utf16_length(value: str) -> int:
    return len(value.encode("utf-16-le", errors="surrogatepass")) // 2
