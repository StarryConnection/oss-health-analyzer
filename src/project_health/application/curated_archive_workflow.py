"""Session-bound archive tickets for native selection, save and restoration."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import secrets
import stat
import tempfile
import threading
import time
from typing import Any, Callable, Mapping, Sequence

from .curated_backup import MAX_ARCHIVE_BYTES, build_curated_backup
from .curated_import import CuratedImportService, _contained_without_reparse
from .curated_restore import CuratedRestoreError, CuratedRestoreService


@dataclass(frozen=True)
class _ArchiveSource:
    path: Path
    digest: str
    expires_at: float


def read_archive_file(path: Path, *, cancel_check: Callable[[], bool] | None = None) -> bytes:
    """Read one explicitly selected plain ZIP, with a hard byte limit."""
    path = Path(os.path.abspath(os.fspath(path)))
    try:
        if path.suffix.lower() != ".zip" or not _contained_without_reparse(path, path.parent):
            raise ValueError("unsafe archive path")
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > MAX_ARCHIVE_BYTES:
            raise ValueError("invalid archive file")
        chunks = []
        length = 0
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            # Python/Windows path stat and handle stat can expose different
            # ctime semantics. Compare ctime only within the same mechanism.
            if _signature(before, include_ctime=False) != _signature(opened, include_ctime=False):
                raise ValueError("archive changed")
            while chunk := stream.read(min(1024 * 1024, MAX_ARCHIVE_BYTES + 1 - length)):
                if cancel_check is not None and cancel_check():
                    raise CuratedRestoreError("cancelled", "已取消归档恢复", status_code=409)
                chunks.append(chunk)
                length += len(chunk)
                if length > MAX_ARCHIVE_BYTES:
                    raise ValueError("archive too large")
            after_open = os.fstat(stream.fileno())
        after_path = path.lstat()
        if (_signature(opened) != _signature(after_open) or _signature(before) != _signature(after_path)
                or not _contained_without_reparse(path, path.parent)):
            raise ValueError("archive changed")
        return b"".join(chunks)
    except CuratedRestoreError:
        raise
    except (OSError, TypeError, ValueError) as exc:
        raise CuratedRestoreError("archive_unreadable", "归档文件不可读取、超限或已变化", status_code=422) from exc


def _signature(value: os.stat_result, *, include_ctime: bool = True) -> tuple[int, ...]:
    fixed = (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_nlink)
    return fixed + (value.st_ctime_ns,) if include_ctime else fixed


def write_new_archive(path: Path, payload: bytes) -> None:
    """Atomically create a new CLI target without replacing an existing file."""
    target = Path(path).absolute()
    if (target.suffix.lower() != ".zip" or not isinstance(payload, bytes) or not payload
            or len(payload) > MAX_ARCHIVE_BYTES or not _contained_without_reparse(target.parent, target.parent)):
        raise CuratedRestoreError("invalid_archive_target", "请选择新的 ZIP 归档文件")
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", prefix=".project-health-archive-", dir=target.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, target)  # Atomic and exclusive on both supported OS families.
    except (OSError, TypeError, ValueError) as exc:
        raise CuratedRestoreError("archive_save_failed", "归档无法保存；目标必须不存在且目录可写", status_code=409) from exc
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as exc:
                raise CuratedRestoreError("archive_cleanup_failed", "归档暂存文件未能清理，请检查保存目录", status_code=503) from exc


class CuratedArchiveWorkflow:
    """Keep at most one backup, file selection and restoration preview per session.

    Paths and binary payloads never appear in public ticket documents. Native
    callers own the file dialogs; HTTP callers can only consume opaque tickets.
    """
    def __init__(self, workspace_root: Path, *, import_service: CuratedImportService | None = None,
                 ttl_seconds: int = 10 * 60) -> None:
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or ttl_seconds <= 0:
            raise ValueError("invalid archive ticket lifetime")
        self.workspace_root = Path(workspace_root)
        self.ttl_seconds = ttl_seconds
        self.restore_service = CuratedRestoreService(workspace_root, import_service=import_service, ttl_seconds=ttl_seconds)
        self._backup: tuple[str, bytes, float] | None = None
        self._selection: tuple[str, _ArchiveSource] | None = None
        self._preview: tuple[str, _ArchiveSource] | None = None
        self._active: tuple[str, threading.Event] | None = None
        self._lock = threading.RLock()
        self._closed = False

    def prepare_backup(self, selections: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        with self._lock:
            self._ensure_open()
            self._backup = None
            backup = build_curated_backup(self.workspace_root, selections)
            ticket = secrets.token_urlsafe(24)
            self._backup = (ticket, backup.archive, time.monotonic() + self.ttl_seconds)
            return {"schema_version": 1, "backup_id": ticket, "run_count": backup.manifest["run_count"],
                    "file_count": backup.manifest["payload_file_count"],
                    "payload_byte_count": backup.manifest["payload_total_uncompressed_bytes"],
                    "archive_byte_count": len(backup.archive), "archive_sha256": sha256(backup.archive).hexdigest(),
                    "generated_at": backup.manifest["generated_at"], "expires_in_seconds": self.ttl_seconds}

    def take_backup(self, backup_id: str) -> bytes:
        with self._lock:
            self._ensure_open()
            backup = self._backup
            if backup is None or backup[0] != backup_id or backup[2] <= time.monotonic():
                if backup is not None and backup[2] <= time.monotonic():
                    self._backup = None
                raise _expired()
            self._backup = None
            return backup[1]

    def register_source(self, path: Path) -> dict[str, Any]:
        with self._lock:
            self._ensure_open()
            if self._active is not None:
                raise _busy()
            payload = read_archive_file(path)
            ticket = secrets.token_urlsafe(24)
            selected = _ArchiveSource(Path(os.path.abspath(path)), sha256(payload).hexdigest(), time.monotonic() + self.ttl_seconds)
            self._selection = (ticket, selected)
            return {"selection_id": ticket, "name": selected.path.name,
                    "archive_byte_count": len(payload), "archive_sha256": selected.digest}

    def preview_restore(self, selection_id: str) -> dict[str, Any]:
        with self._lock:
            self._ensure_open()
            if self._active is not None:
                raise _busy()
            selection = self._selection
            if selection is None or selection[0] != selection_id or selection[1].expires_at <= time.monotonic():
                raise _expired()
            self._selection = None
            source = selection[1]
            payload = read_archive_file(source.path)
            if sha256(payload).hexdigest() != source.digest:
                raise _changed()
            if self._preview is not None:
                self.restore_service.discard(self._preview[0])
                self._preview = None
            result = self.restore_service.preview(payload)
            source = _ArchiveSource(source.path, source.digest, time.monotonic() + self.ttl_seconds)
            self._preview = (result["preview_id"], source)
            return {**result, "archive_sha256": source.digest}

    def commit_restore(self, preview_id: str) -> dict[str, Any]:
        with self._lock:
            self._ensure_open()
            if self._active is not None:
                raise _busy()
            preview = self._preview
            if preview is None or preview[0] != preview_id:
                raise _expired()
            if preview[1].expires_at <= time.monotonic():
                self.restore_service.discard(preview_id)
                self._preview = None
                raise _expired()
            self._preview = None
            event = threading.Event()
            self._active = (preview_id, event)
        try:
            payload = read_archive_file(preview[1].path, cancel_check=event.is_set)
            if sha256(payload).hexdigest() != preview[1].digest:
                raise _changed()
            return self.restore_service.commit(preview_id, cancel_check=event.is_set)
        finally:
            try:
                self.restore_service.discard(preview_id)
            finally:
                with self._lock:
                    self._active = None

    def discard_restore(self, preview_id: str) -> dict[str, str]:
        with self._lock:
            if self._active is not None and self._active[0] == preview_id:
                self._active[1].set()
                return {"status": "cancelling"}
            if self._preview is not None and self._preview[0] == preview_id:
                self.restore_service.discard(preview_id)
                self._preview = None
            return {"status": "discarded"}

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._backup = self._selection = self._preview = None
            if self._active is not None:
                self._active[1].set()
        self.restore_service.close()

    def _ensure_open(self) -> None:
        if self._closed:
            raise CuratedRestoreError("workspace_unavailable", "工作区已关闭，请重新选择归档", status_code=503)


def _expired() -> CuratedRestoreError:
    return CuratedRestoreError("selection_not_found", "归档选择或预览已失效，请重新选择", status_code=404)


def _changed() -> CuratedRestoreError:
    return CuratedRestoreError("archive_changed", "归档文件已变化，请重新选择和预览", status_code=409)


def _busy() -> CuratedRestoreError:
    return CuratedRestoreError("restore_busy", "归档恢复正在执行，请等待完成或取消", status_code=409)
