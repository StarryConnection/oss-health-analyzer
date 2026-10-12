"""Bounded, workspace-scoped persistence for desktop view preferences."""

from __future__ import annotations

from collections.abc import Mapping
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from typing import Any


_VERSION = 1
_WORKSPACE_ID = re.compile(r"^workspace-[a-f0-9]{64}$")
_RUN_IDENTITY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,239}$")
_V1_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_MONTH = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
_OPAQUE = re.compile(r"[A-Za-z0-9_-]{32,}")
_SAFE_REPOSITORY_ID = re.compile(r"^(?:github|gitee|gitlab)-[a-f0-9]{64}$", re.IGNORECASE)
_SENSITIVE_PATTERNS = (
    re.compile(r"\b(?:gh[pousr]_[a-z0-9_]{12,}|github_pat_[a-z0-9_]{12,}|glpat-[a-z0-9_-]{12,})\b", re.IGNORECASE),
    re.compile(r"\b(?:access[_-]?token|private[_-]?token|authorization|session(?:[_-]?(?:id|token))?|password|secret)\s*[:=]\s*\S+", re.IGNORECASE),
    re.compile(r"\bbearer\s+\S+", re.IGNORECASE),
    re.compile(r"\bhttps?://\S+", re.IGNORECASE),
)
_PATH_PATTERNS = (
    re.compile(r"(?i)(?:^|[\s(])(?:[a-z]:[\\/]|\\\\)[^\s<>\"']+"),
    re.compile(r"(?:^|[\s(])/(?!/)[^\s<>\"']+"),
)
_TOP_LEVEL_FIELDS = frozenset(
    {"version", "workspaceId", "runIdentity", "periodRange", "view", "tab", "search"}
)
_VIEWS = frozenset({"dashboard", "analysis", "workspace", "comparison", "guide"})
_TABS = frozenset({"tasks", "data", "diagnostics"})
_MAX_FILE_BYTES = 16 * 1024
_MAX_JSON_CHARACTERS = 4096
_MAX_RUN_IDENTITY = 512
_MAX_RUN_ID_PART = 240
_MAX_SEARCH = 120
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


class ViewPreferenceError(RuntimeError):
    """A path-free error with a stable, machine-readable code."""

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


def load_view_preferences(
    workspace_id: str, environ: Mapping[str, str]
) -> dict[str, Any] | None:
    """Return a validated version-1 payload, or ``None`` for absent/old data."""

    filename = _workspace_filename(workspace_id)
    directory = _preferences_directory(environ, create=False)
    if directory is None:
        return None
    target = directory / filename
    file_info = _entry_info(target)
    if file_info is None:
        return None
    if not _is_regular_file(file_info):
        raise ViewPreferenceError("unsafe_storage")
    if file_info.st_size > _MAX_FILE_BYTES:
        return None

    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(target, flags)
    except FileNotFoundError:
        return None
    except OSError:
        raise ViewPreferenceError("storage_unavailable") from None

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
                raise ViewPreferenceError("unsafe_storage")
            contents = handle.read(_MAX_FILE_BYTES + 1)
    except ViewPreferenceError:
        raise
    except OSError:
        raise ViewPreferenceError("storage_unavailable") from None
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
        return _validate_payload(workspace_id, payload)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError, ViewPreferenceError):
        return None


def save_view_preferences(
    workspace_id: str, payload: object, environ: Mapping[str, str]
) -> None:
    """Validate and atomically replace this workspace's preference file."""

    filename = _workspace_filename(workspace_id)
    clean_payload = _validate_payload(workspace_id, payload)
    try:
        text = json.dumps(clean_payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        encoded = text.encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError):
        raise ViewPreferenceError("invalid_payload") from None
    if _utf16_length(text) > _MAX_JSON_CHARACTERS or len(encoded) > _MAX_FILE_BYTES:
        raise ViewPreferenceError("payload_too_large")

    directory = _preferences_directory(environ, create=True)
    if directory is None:
        raise ViewPreferenceError("storage_unavailable")
    target = directory / filename
    _ensure_replaceable_target(target)

    descriptor = -1
    temporary: Path | None = None
    temporary_info = None
    try:
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".view-preferences-", suffix=".tmp", dir=directory
        )
        temporary = Path(temporary_name)
        temporary_info = os.fstat(descriptor)
        if not _is_regular_file(temporary_info):
            raise ViewPreferenceError("unsafe_storage")
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = -1
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())

        _preferences_directory(environ, create=False)
        _ensure_replaceable_target(target)
        current_temporary_info = _entry_info(temporary)
        if (
            current_temporary_info is None
            or not _is_regular_file(current_temporary_info)
            or not _same_file_entry(temporary_info, current_temporary_info)
        ):
            raise ViewPreferenceError("unsafe_storage")
        os.replace(temporary, target)
        temporary = None
    except ViewPreferenceError:
        raise
    except OSError:
        raise ViewPreferenceError("storage_unavailable") from None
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


def clear_view_preferences(workspace_id: str, environ: Mapping[str, str]) -> None:
    """Remove only the validated file for the selected workspace."""

    filename = _workspace_filename(workspace_id)
    directory = _preferences_directory(environ, create=False)
    if directory is None:
        return
    target = directory / filename
    file_info = _entry_info(target)
    if file_info is None:
        return
    if not _is_regular_file(file_info):
        raise ViewPreferenceError("unsafe_storage")
    _preferences_directory(environ, create=False)
    try:
        target.unlink()
    except FileNotFoundError:
        return
    except OSError:
        raise ViewPreferenceError("storage_unavailable") from None


def _workspace_filename(workspace_id: str) -> str:
    if type(workspace_id) is not str or _WORKSPACE_ID.fullmatch(workspace_id) is None:
        raise ViewPreferenceError("invalid_workspace_id")
    return f"{workspace_id}.json"


def _preferences_directory(environ: Mapping[str, str], *, create: bool) -> Path | None:
    if not isinstance(environ, Mapping):
        raise ViewPreferenceError("storage_unavailable")
    local_app_data = environ.get("LOCALAPPDATA")
    if (
        type(local_app_data) is not str
        or not local_app_data
        or local_app_data != local_app_data.strip()
    ):
        raise ViewPreferenceError("storage_unavailable")
    root = Path(local_app_data)
    if not root.is_absolute() or any(part in {".", ".."} for part in root.parts):
        raise ViewPreferenceError("storage_unavailable")

    info = _entry_info(root)
    if info is None:
        if not create:
            return None
        # Windows normally provides LOCALAPPDATA already.  Desktop bridge
        # callers may supply a fresh profile root (for example in a portable
        # session), so create exactly that directory when its parent exists;
        # never recursively create an arbitrary environment path.
        try:
            root.mkdir()
        except FileExistsError:
            pass
        except OSError:
            raise ViewPreferenceError("storage_unavailable") from None
        info = _entry_info(root)
        if info is None:
            raise ViewPreferenceError("storage_unavailable")
    if not _is_real_directory(info):
        raise ViewPreferenceError("unsafe_storage")

    directory = root
    for name in ("ProjectHealthStudio", "view-preferences"):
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
                raise ViewPreferenceError("storage_unavailable") from None
            info = _entry_info(directory)
        if info is None or not _is_real_directory(info):
            raise ViewPreferenceError("unsafe_storage")
    return directory


def _entry_info(path: Path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None
    except OSError:
        raise ViewPreferenceError("storage_unavailable") from None


def _is_reparse_point(info: os.stat_result) -> bool:
    attributes = getattr(info, "st_file_attributes", 0)
    return stat.S_ISLNK(info.st_mode) or bool(attributes & _REPARSE_POINT)


def _is_real_directory(info: os.stat_result) -> bool:
    return stat.S_ISDIR(info.st_mode) and not _is_reparse_point(info)


def _is_regular_file(info: os.stat_result) -> bool:
    return (
        stat.S_ISREG(info.st_mode)
        and not _is_reparse_point(info)
        and getattr(info, "st_nlink", 1) == 1
    )


def _same_file_entry(left: os.stat_result, right: os.stat_result) -> bool:
    for field in ("st_dev", "st_ino"):
        left_value = getattr(left, field, None)
        right_value = getattr(right, field, None)
        if left_value not in (None, 0) and right_value not in (None, 0) and left_value != right_value:
            return False
    return True


def _ensure_replaceable_target(target: Path) -> None:
    info = _entry_info(target)
    if info is not None and not _is_regular_file(info):
        raise ViewPreferenceError("unsafe_storage")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _validate_payload(workspace_id: str, payload: object) -> dict[str, Any]:
    if type(payload) is not dict or set(payload) != _TOP_LEVEL_FIELDS:
        raise ViewPreferenceError("invalid_payload")
    if type(payload["version"]) is not int or payload["version"] != _VERSION:
        raise ViewPreferenceError("invalid_payload")
    if type(payload["workspaceId"]) is not str or payload["workspaceId"] != workspace_id:
        raise ViewPreferenceError("invalid_payload")

    run_identity = payload["runIdentity"]
    if not _valid_run_identity(run_identity):
        raise ViewPreferenceError("invalid_payload")

    period_range = payload["periodRange"]
    if type(period_range) is not dict or set(period_range) != {"startPeriod", "endPeriod"}:
        raise ViewPreferenceError("invalid_payload")
    start = period_range["startPeriod"]
    end = period_range["endPeriod"]
    if type(start) is not str or type(end) is not str:
        raise ViewPreferenceError("invalid_payload")
    if not (start == end == "") and not (
        _MONTH.fullmatch(start) is not None
        and _MONTH.fullmatch(end) is not None
        and start <= end
    ):
        raise ViewPreferenceError("invalid_payload")

    view = payload["view"]
    tab = payload["tab"]
    if type(view) is not str or view not in _VIEWS or type(tab) is not str or tab not in _TABS:
        raise ViewPreferenceError("invalid_payload")

    search = payload["search"]
    if not _valid_search(search):
        raise ViewPreferenceError("invalid_payload")
    return {
        "version": _VERSION,
        "workspaceId": workspace_id,
        "runIdentity": run_identity,
        "periodRange": {"startPeriod": start, "endPeriod": end},
        "view": view,
        "tab": tab,
        "search": search,
    }


def _valid_run_identity(value: object) -> bool:
    if (
        type(value) is not str
    ):
        return False
    if not value:
        return True
    if (
        _utf16_length(value) > _MAX_RUN_IDENTITY
        or value != value.strip()
        or _has_control_character(value)
        or _has_sensitive_text(value)
    ):
        return False
    if value.startswith("["):
        try:
            parts = json.loads(value, object_pairs_hook=_unique_object)
        except (json.JSONDecodeError, ValueError, TypeError):
            return False
        if (
            type(parts) is not list
            or len(parts) != 2
            or any(
                type(part) is not str
                or _utf16_length(part) > _MAX_RUN_ID_PART
                or _RUN_IDENTITY.fullmatch(part) is None
                for part in parts
            )
        ):
            return False
        return json.dumps(parts, ensure_ascii=False, separators=(",", ":")) == value

    separator = value.find("::")
    if separator <= 0:
        return False
    repository = value[:separator]
    run_id = value[separator + 2 :]
    if _V1_REPOSITORY.fullmatch(repository) is None or _RUN_IDENTITY.fullmatch(run_id) is None:
        return False
    return all(part not in {".", ".."} for part in repository.split("/"))


def _valid_search(value: object) -> bool:
    if type(value) is not str or value != value.strip():
        return False
    if not value:
        return True
    if _utf16_length(value) > _MAX_SEARCH or _has_control_character(value):
        return False
    if _has_sensitive_text(value) or _looks_like_path(value):
        return False
    return all(
        _SAFE_REPOSITORY_ID.fullmatch(match.group(0)) is not None
        for match in _OPAQUE.finditer(value)
    )


def _has_control_character(value: str) -> bool:
    return any(ord(character) <= 0x1F or ord(character) == 0x7F for character in value)


def _has_sensitive_text(value: str) -> bool:
    return any(pattern.search(value) is not None for pattern in _SENSITIVE_PATTERNS)


def _looks_like_path(value: str) -> bool:
    return (
        "\\" in value
        or value.startswith(("./", "../", "~/"))
        or re.search(r"(?:^|[\s\"'(])(?:\.\.?/|~/|file:[\\/])", value, re.IGNORECASE) is not None
        or any(pattern.search(value) is not None for pattern in _PATH_PATTERNS)
    )


def _utf16_length(value: str) -> int:
    return len(value.encode("utf-16-le", errors="surrogatepass")) // 2
