"""Validate bounded curated backup ZIPs and preview safe local restoration."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
import stat
import struct
import tempfile
import threading
import time
import unicodedata
import zipfile
import zlib
from typing import Any

from . import curated_backup
from .curated_backup import (
    ARCHIVE_FORMAT,
    ARCHIVE_SCHEMA_VERSION,
    ACTIVE_DAYS_ARCHIVE_SCHEMA_VERSION,
    CANDIDATE_ARCHIVE_SCHEMA_VERSION,
    CONTRIBUTOR_ARCHIVE_SCHEMA_VERSION,
    CuratedBackupError,
    MAX_ARCHIVE_BYTES,
    MAX_COMPRESSION_RATIO,
    MAX_FILE_BYTES,
    LEGACY_MAX_PAYLOAD_FILES,
    MAX_MANIFEST_BYTES,
    MAX_PAYLOAD_FILES,
    MAX_RUNS,
    MAX_TOTAL_UNCOMPRESSED_BYTES,
    MANIFEST_FILENAME,
    _SelectedRun,
    _select_runs,
    _validate_selection_summary,
)
from .curated_import import (
    CuratedImportError,
    CuratedImportService,
    _ACTIVE_DAYS_FILE,
    _CANDIDATE_FILE,
    _IMPORT_SUPPORTED_FILES,
    _REQUIRED_FILES,
    _is_link_or_junction,
    _parse_object,
    _validate_health_document,
    _validate_active_days,
    _validate_metrics_run,
    validate_workspace_paths,
)


_MANIFEST_FIELDS = frozenset(
    {
        "archive_format",
        "schema_version",
        "generated_at",
        "run_count",
        "payload_file_count",
        "payload_total_uncompressed_bytes",
        "limits",
        "runs",
    }
)
_RUN_V1_FIELDS = frozenset({"schema_version", "repo", "source_run_id", "files"})
_RUN_V2_FIELDS = _RUN_V1_FIELDS | {"repository_identity"}
_FILE_FIELDS = frozenset({"path", "size_bytes", "sha256"})
_HASH = re.compile(r"^[0-9a-f]{64}$")
_WINDOWS_RESERVED = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{number}" for number in range(1, 10)}
    | {f"lpt{number}" for number in range(1, 10)}
)
_WINDOWS_FORBIDDEN = frozenset('<>:"|?*')
_ENCRYPTION_FLAGS = 0x0001 | 0x0040 | 0x2000
_INVALID_ARCHIVE_MESSAGE = "备份归档无法通过安全校验"


class CuratedRestoreError(RuntimeError):
    """A safe, stable restore failure suitable for local API presentation."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 422,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class _ValidatedArchive:
    schema_version: int
    generated_at: str
    selections: tuple[_SelectedRun, ...]
    files: Mapping[str, bytes]
    payload_file_count: int
    payload_total_uncompressed_bytes: int


@dataclass
class _PendingRun:
    import_preview_id: str
    item: dict[str, Any]
    errors: list[dict[str, Any]]


@dataclass
class _PendingPreview:
    temporary_directory: tempfile.TemporaryDirectory[str]
    expires_at: float
    runs: tuple[_PendingRun, ...]
    response: dict[str, Any]


class CuratedRestoreService:
    """Keep validated per-run sources private until commit, discard, or expiry.

    The existing ``CuratedImportService`` remains the only writer to the target
    workspace. It receives one source root per run so commits can be atomic per
    run while the archive itself is rejected as a whole if any payload is bad.
    This service accepts archive bytes only; it exposes no path parameter.
    """

    def __init__(
        self,
        workspace_root: Path,
        *,
        import_service: CuratedImportService | None = None,
        ttl_seconds: int = 15 * 60,
    ) -> None:
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or ttl_seconds <= 0:
            raise ValueError("预览有效期无效")
        self.workspace_root = Path(workspace_root).resolve()
        validate_workspace_paths(self.workspace_root)
        if import_service is None:
            self._import_service = CuratedImportService(
                self.workspace_root,
                query_backend=lambda: "files",
                ttl_seconds=ttl_seconds,
            )
        else:
            service_workspace = Path(import_service.workspace_root).resolve()
            if os.path.normcase(os.path.abspath(service_workspace)) != os.path.normcase(
                os.path.abspath(self.workspace_root)
            ):
                raise ValueError("导入服务工作区与恢复目标不一致")
            self._import_service = import_service
            ttl_seconds = import_service._ttl_seconds
            if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or ttl_seconds <= 0:
                raise ValueError("导入服务预览有效期无效")
        self._ttl_seconds = ttl_seconds
        self._pending: dict[str, _PendingPreview] = {}
        self._cleanup_only: list[tempfile.TemporaryDirectory[str]] = []
        self._cleanup_only_tickets: set[str] = set()
        self._lock = threading.RLock()

    def preview(self, archive_bytes: bytes) -> dict[str, Any]:
        """Validate a full archive, then preview each run independently."""

        validated = _validate_archive(archive_bytes)
        validate_workspace_paths(self.workspace_root)
        temporary = _temporary_directory_outside_workspace(self.workspace_root)
        child_preview_ids: list[str] = []
        try:
            source_parent = Path(temporary.name) / "sources"
            source_parent.mkdir()
            runs: list[_PendingRun] = []
            for index, selection in enumerate(validated.selections):
                source_root = source_parent / f"{index:04d}"
                source_root.mkdir()
                prefix = f"{selection.repository_dir}/{selection.run_id}/"
                run_files = {
                    path: payload
                    for path, payload in validated.files.items()
                    if path.startswith(prefix)
                }
                if not len(_REQUIRED_FILES) <= len(run_files) <= len(_IMPORT_SUPPORTED_FILES):
                    raise CuratedRestoreError("invalid_manifest", "归档运行文件数量无效")
                _materialize(run_files, source_root)
                importer_preview = self._import_service.preview(source_root)
                child_preview_id = importer_preview.get("preview_id")
                if not isinstance(child_preview_id, str) or not child_preview_id:
                    raise CuratedRestoreError(
                        "preview_failed", "严格成果导入器没有返回有效预览", status_code=503
                    )
                child_preview_ids.append(child_preview_id)
                run_items = importer_preview.get("items")
                if not isinstance(run_items, list) or len(run_items) != 1:
                    raise CuratedRestoreError(
                        "preview_failed", "严格成果导入器未返回单运行预览", status_code=503
                    )
                item = _preview_run_item(selection, run_items[0])
                errors = _preview_run_errors(importer_preview.get("errors"), selection)
                if (item["state"] in {"copy", "unchanged"}) != (importer_preview.get("can_import") is True):
                    raise CuratedRestoreError(
                        "preview_failed", "严格成果导入器预览状态不一致", status_code=503
                    )
                item["errors"] = deepcopy(errors)
                runs.append(_PendingRun(child_preview_id, item, errors))

            with self._lock:
                if not self._purge_expired_unlocked():
                    raise _cleanup_failed()
                preview_id = secrets.token_urlsafe(24)
                while preview_id in self._pending:
                    preview_id = secrets.token_urlsafe(24)
                response = _preview_response(
                    validated,
                    tuple(runs),
                    self.workspace_root.name,
                    preview_id,
                )
                pending = _PendingPreview(
                    temporary_directory=temporary,
                    expires_at=time.monotonic() + self._ttl_seconds,
                    runs=tuple(runs),
                    response=deepcopy(response),
                )
                self._pending[preview_id] = pending
            return response
        except CuratedRestoreError as exc:
            cleanup_ok = self._discard_child_previews(child_preview_ids)
            cleanup_ok = self._cleanup_temporary(temporary) and cleanup_ok
            if not cleanup_ok:
                raise _cleanup_failed() from exc
            raise
        except CuratedImportError as exc:
            cleanup_ok = self._discard_child_previews(child_preview_ids)
            cleanup_ok = self._cleanup_temporary(temporary) and cleanup_ok
            if not cleanup_ok:
                raise _cleanup_failed() from exc
            raise _import_error(exc) from exc
        except Exception as exc:
            cleanup_ok = self._discard_child_previews(child_preview_ids)
            cleanup_ok = self._cleanup_temporary(temporary) and cleanup_ok
            if not cleanup_ok:
                raise _cleanup_failed() from exc
            raise CuratedRestoreError(
                "preview_failed", "无法生成安全恢复预览", status_code=503
            ) from exc
        except BaseException:
            self._discard_child_previews(child_preview_ids)
            self._cleanup_temporary(temporary)
            raise

    def commit(
        self,
        preview_id: str,
        *,
        cancel_check: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        """Commit eligible runs separately and stop after the first failed run."""

        if not isinstance(preview_id, str) or not preview_id:
            raise CuratedRestoreError("preview_not_found", "预览已过期或不存在", status_code=404)
        with self._lock:
            if not self._purge_expired_unlocked():
                raise _cleanup_failed()
            pending = self._pending.pop(preview_id, None)
            if pending is None:
                raise CuratedRestoreError("preview_not_found", "预览已过期或不存在", status_code=404)
            try:
                response = self._commit_runs(pending, cancel_check)
            except BaseException as exc:
                if not self._cleanup_pending(pending):
                    raise _cleanup_failed() from exc
                raise
            if not self._cleanup_pending(pending):
                cleanup_error = _cleanup_error_document()
                response["cleanup_error"] = cleanup_error
                response["status"] = "partial"
                if response["error"] is None:
                    response["error"] = cleanup_error
            return response

    def discard(self, preview_id: str) -> None:
        """Release a preview and its private source without changing the target."""

        if not isinstance(preview_id, str) or not preview_id:
            return
        with self._lock:
            pending = self._pending.pop(preview_id, None)
            if pending is not None and not self._cleanup_pending(pending):
                raise _cleanup_failed()

    def close(self) -> None:
        """Discard every outstanding preview and remove only owned temp roots."""

        with self._lock:
            pending = tuple(self._pending.items())
            self._pending.clear()
            cleanup_ok = True
            for _, item in pending:
                cleanup_ok = self._cleanup_pending(item) and cleanup_ok
            cleanup_only = tuple(self._cleanup_only)
            self._cleanup_only.clear()
            for temporary in cleanup_only:
                cleanup_ok = self._cleanup_temporary(temporary) and cleanup_ok
            tickets_ok = self._discard_child_previews(tuple(self._cleanup_only_tickets))
            cleanup_ok = tickets_ok and cleanup_ok
            if not cleanup_ok:
                raise _cleanup_failed()

    def __enter__(self) -> CuratedRestoreService:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _purge_expired_unlocked(self) -> bool:
        now = time.monotonic()
        expired = [key for key, value in self._pending.items() if value.expires_at <= now]
        cleanup_ok = True
        for preview_id in expired:
            item = self._pending.pop(preview_id)
            cleanup_ok = self._cleanup_pending(item) and cleanup_ok
        return cleanup_ok

    def _cleanup_pending(self, item: _PendingPreview) -> bool:
        tickets_ok = self._discard_child_previews(
            run.import_preview_id for run in item.runs
        )
        return self._cleanup_temporary(item.temporary_directory) and tickets_ok

    def _discard_child_previews(self, preview_ids: Any) -> bool:
        tickets_ok = True
        for child_preview_id in preview_ids:
            try:
                self._import_service.discard(child_preview_id)
                with self._lock:
                    self._cleanup_only_tickets.discard(child_preview_id)
            except Exception:
                with self._lock:
                    self._cleanup_only_tickets.add(child_preview_id)
                tickets_ok = False
        return tickets_ok

    def _cleanup_temporary(self, temporary: tempfile.TemporaryDirectory[str]) -> bool:
        try:
            temporary.cleanup()
        except Exception:
            pass
        try:
            os.lstat(temporary.name)
        except FileNotFoundError:
            with self._lock:
                self._cleanup_only[:] = [existing for existing in self._cleanup_only if existing is not temporary]
            return True
        except OSError:
            pass
        with self._lock:
            if all(existing is not temporary for existing in self._cleanup_only):
                self._cleanup_only.append(temporary)
        return False

    def _commit_runs(
        self,
        pending: _PendingPreview,
        cancel_check: Callable[[], bool] | None,
    ) -> dict[str, Any]:
        completed: list[dict[str, Any]] = []
        runtime_error: dict[str, str] | None = None
        stopped = False
        for pending_run in pending.runs:
            item = deepcopy(pending_run.item)
            if item["state"] not in {"copy", "unchanged"}:
                completed.append(item)
                continue
            if stopped:
                item["state"] = "not_processed"
                completed.append(item)
                continue
            try:
                imported = self._import_service.commit(
                    pending_run.import_preview_id,
                    cancel_check=cancel_check,
                )
                imported_items = imported.get("items")
                if not isinstance(imported_items, list) or len(imported_items) != 1:
                    raise CuratedRestoreError(
                        "restore_failed", "严格成果导入器提交结果无效", status_code=503
                    )
                item = deepcopy(imported_items[0])
                result_status = imported.get("status")
                if result_status not in {"imported", "unchanged"}:
                    raise CuratedRestoreError(
                        "restore_failed", "严格成果导入器未完成运行恢复", status_code=503
                    )
                item["state"] = result_status
                item["errors"] = []
                item["imported_at"] = (
                    imported.get("imported_at") if result_status == "imported" else None
                )
            except CuratedImportError as exc:
                restore_error = _import_error(exc)
                item["state"] = "recovery_required" if exc.code == "rollback_incomplete" else "failed"
                item["errors"] = [_run_error(restore_error)]
                runtime_error = {"code": restore_error.code, "message": restore_error.message}
                stopped = True
            except CuratedRestoreError as exc:
                item["state"] = "recovery_required" if exc.code == "rollback_incomplete" else "failed"
                item["errors"] = [_run_error(exc)]
                runtime_error = {"code": exc.code, "message": exc.message}
                stopped = True
            except Exception as exc:
                restore_error = CuratedRestoreError(
                    "restore_failed", "无法完成安全恢复", status_code=503
                )
                item["state"] = "failed"
                item["errors"] = [_run_error(restore_error)]
                runtime_error = {"code": restore_error.code, "message": restore_error.message}
                stopped = True
            completed.append(item)

        blockers = any(run["state"] in {"conflict", "invalid"} for run in completed)
        imported_count = sum(run["state"] == "imported" for run in completed)
        unchanged_count = sum(run["state"] == "unchanged" for run in completed)
        not_processed_count = sum(run["state"] == "not_processed" for run in completed)
        failed_count = sum(run["state"] in {"failed", "recovery_required"} for run in completed)
        conflict_count = sum(run["state"] == "conflict" for run in completed)
        invalid_count = sum(run["state"] == "invalid" for run in completed)
        error = runtime_error
        if error is None and blockers:
            error = {"code": "blocked_runs_remain", "message": "部分运行因目标冲突或校验问题未恢复"}
        if blockers or not_processed_count or (
            runtime_error is not None and (imported_count > 0 or unchanged_count > 0)
        ):
            status = "partial"
        elif runtime_error is not None:
            status = "cancelled" if runtime_error["code"] == "cancelled" else "failed"
        else:
            status = "imported" if imported_count else "unchanged"
        source_summary = pending.response["summary"]
        imported_times = [run.get("imported_at") for run in completed if run.get("imported_at")]
        return {
            "schema_version": 1,
            "status": status,
            "target_workspace": deepcopy(pending.response["target_workspace"]),
            "summary": {
                "repository_count": source_summary["repository_count"],
                "run_count": source_summary["run_count"],
                "file_count": source_summary["file_count"],
                "byte_count": source_summary["byte_count"],
                "imported_run_count": imported_count,
                "unchanged_run_count": unchanged_count,
                "not_processed_run_count": not_processed_count,
                "failed_run_count": failed_count,
                "conflict_count": conflict_count,
                "invalid_count": invalid_count,
            },
            "runs": completed,
            "imported_at": imported_times[-1] if imported_times else None,
            "error": error,
            "cleanup_error": None,
        }


def _validate_archive(archive_bytes: bytes) -> _ValidatedArchive:
    if not isinstance(archive_bytes, bytes):
        raise CuratedRestoreError("invalid_archive", "备份内容必须是ZIP字节")
    if not archive_bytes or len(archive_bytes) > MAX_ARCHIVE_BYTES:
        raise CuratedRestoreError("archive_too_large", "备份归档为空或超过大小上限")
    if len(archive_bytes) < 22 or archive_bytes[:4] != b"PK\x03\x04" or archive_bytes[-22:-18] != b"PK\x05\x06":
        raise CuratedRestoreError("invalid_archive", _INVALID_ARCHIVE_MESSAGE)

    try:
        with zipfile.ZipFile(BytesIO(archive_bytes), "r") as archive:
            if archive.comment:
                raise CuratedRestoreError("invalid_archive", _INVALID_ARCHIVE_MESSAGE)
            infos = archive.infolist()
            if not 1 <= len(infos) <= MAX_PAYLOAD_FILES + 1:
                raise CuratedRestoreError("archive_too_large", "归档成员数量超过上限")
            _validate_zip_members(infos)
            by_name = {info.filename: info for info in infos}
            manifest_info = by_name.get(MANIFEST_FILENAME)
            if manifest_info is None:
                raise CuratedRestoreError("invalid_manifest", "归档缺少根清单")
            manifest_bytes = _read_member_bounded(archive, manifest_info, MAX_MANIFEST_BYTES)
            manifest = _parse_object(manifest_bytes, "manifest.json")
            selections = _manifest_selections(manifest)
            files, payload_bytes = _manifest_files(manifest, selections)

            expected_names = {MANIFEST_FILENAME, *files.keys()}
            if set(by_name) != expected_names:
                raise CuratedRestoreError("invalid_manifest", "归档文件与清单不一致")
            payload_total = 0
            for path, payload in files.items():
                info = by_name[path]
                value = _read_member_bounded(archive, info, MAX_FILE_BYTES)
                record = payload_bytes[path]
                if len(value) != record[0] or sha256(value).hexdigest() != record[1]:
                    raise CuratedRestoreError("digest_mismatch", "归档文件长度或SHA-256校验失败")
                files[path] = value
                payload_total += len(value)
            if payload_total != manifest["payload_total_uncompressed_bytes"]:
                raise CuratedRestoreError("invalid_manifest", "归档总大小与清单不一致")
            _validate_curated_runs(selections, files)
            return _ValidatedArchive(
                schema_version=manifest["schema_version"],
                generated_at=manifest["generated_at"],
                selections=selections,
                files=files,
                payload_file_count=len(files),
                payload_total_uncompressed_bytes=payload_total,
            )
    except CuratedRestoreError:
        raise
    except (CuratedBackupError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError, KeyError) as exc:
        raise CuratedRestoreError("invalid_manifest", _INVALID_ARCHIVE_MESSAGE) from exc
    except (
        OSError,
        RuntimeError,
        EOFError,
        struct.error,
        zlib.error,
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        NotImplementedError,
    ) as exc:
        raise CuratedRestoreError("invalid_archive", _INVALID_ARCHIVE_MESSAGE) from exc


def _validate_zip_members(infos: list[zipfile.ZipInfo]) -> None:
    exact_names: set[str] = set()
    normalized_names: set[str] = set()
    compressed_total = 0
    uncompressed_total = 0
    if len(infos) > MAX_PAYLOAD_FILES + 1:
        raise CuratedRestoreError("archive_too_large", "归档成员数量超过上限")
    for info in infos:
        name = getattr(info, "orig_filename", info.filename)
        if name != info.filename or not isinstance(name, str):
            raise CuratedRestoreError("unsafe_archive_path", "归档路径无效")
        normalized = _normalized_archive_name(name)
        if name in exact_names or normalized in normalized_names:
            raise CuratedRestoreError("duplicate_archive_path", "归档包含重复或Windows冲突路径")
        exact_names.add(name)
        normalized_names.add(normalized)
        if info.is_dir() or name.endswith("/"):
            raise CuratedRestoreError("unsafe_archive_path", "归档不允许目录项")
        if info.flag_bits & _ENCRYPTION_FLAGS:
            raise CuratedRestoreError("encrypted_archive", "不支持加密或受保护的ZIP成员")
        if info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
            raise CuratedRestoreError("unsupported_compression", "ZIP压缩方式不受支持")
        if info.extra or info.comment or info.create_system not in {0, 3}:
            raise CuratedRestoreError("unsafe_archive_member", "ZIP成员包含不受支持的扩展属性")
        dos_attributes = info.external_attr & 0xFFFF
        unix_mode = info.external_attr >> 16
        unix_type = stat.S_IFMT(unix_mode)
        if dos_attributes & (0x10 | 0x40 | 0x400) or unix_type not in {0, stat.S_IFREG}:
            raise CuratedRestoreError("unsafe_archive_member", "归档包含链接、重解析点或特殊文件")
        member_limit = MAX_MANIFEST_BYTES if name == MANIFEST_FILENAME else MAX_FILE_BYTES
        if info.file_size < 0 or info.compress_size < 0 or info.file_size > member_limit:
            raise CuratedRestoreError("archive_too_large", "归档成员超过解压大小上限")
        if info.file_size and info.compress_size == 0:
            raise CuratedRestoreError("invalid_archive", "归档压缩长度无效")
        if info.file_size / max(info.compress_size, 1) > MAX_COMPRESSION_RATIO:
            raise CuratedRestoreError("compression_ratio_exceeded", "归档成员压缩比超过上限")
        compressed_total += info.compress_size
        uncompressed_total += info.file_size
        if uncompressed_total > MAX_TOTAL_UNCOMPRESSED_BYTES + MAX_MANIFEST_BYTES:
            raise CuratedRestoreError("archive_too_large", "归档总解压大小超过上限")
    if uncompressed_total / max(compressed_total, 1) > MAX_COMPRESSION_RATIO:
        raise CuratedRestoreError("compression_ratio_exceeded", "归档总压缩比超过上限")


def _normalized_archive_name(name: str) -> str:
    if (
        not name
        or name.startswith("/")
        or "\\" in name
        or ":" in name
        or "\x00" in name
        or len(name) > 512
        or any(ord(char) < 32 or ord(char) == 127 for char in name)
    ):
        raise CuratedRestoreError("unsafe_archive_path", "归档路径包含不安全字符")
    parts = name.split("/")
    if len(parts) not in {1, 3} or any(not part or part in {".", ".."} for part in parts):
        raise CuratedRestoreError("unsafe_archive_path", "归档路径层级无效")
    normalized_parts: list[str] = []
    for part in parts:
        if (
            len(part) > 255
            or part.endswith((".", " "))
            or any(char in _WINDOWS_FORBIDDEN for char in part)
            or part.split(".", 1)[0].casefold() in _WINDOWS_RESERVED
        ):
            raise CuratedRestoreError("unsafe_archive_path", "归档路径不符合Windows文件名规则")
        normalized_parts.append(unicodedata.normalize("NFKC", part).casefold().rstrip(" ."))
    return "/".join(normalized_parts)


def _read_member_bounded(
    archive: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    maximum: int,
) -> bytes:
    if info.file_size > maximum:
        raise CuratedRestoreError("archive_too_large", "归档成员超过解压大小上限")
    payload = bytearray()
    try:
        with archive.open(info, "r") as member:
            while True:
                chunk = member.read(min(64 * 1024, maximum + 1 - len(payload)))
                if not chunk:
                    break
                payload.extend(chunk)
                if len(payload) > maximum:
                    raise CuratedRestoreError("archive_too_large", "归档成员超过解压大小上限")
    except CuratedRestoreError:
        raise
    except (OSError, RuntimeError, EOFError, zipfile.BadZipFile, NotImplementedError) as exc:
        raise CuratedRestoreError("invalid_archive", _INVALID_ARCHIVE_MESSAGE) from exc
    if len(payload) != info.file_size:
        raise CuratedRestoreError("invalid_archive", "归档成员实际长度与ZIP记录不一致")
    return bytes(payload)


def _manifest_selections(manifest: Mapping[str, Any]) -> tuple[_SelectedRun, ...]:
    if set(manifest) != _MANIFEST_FIELDS:
        raise CuratedRestoreError("invalid_manifest", "备份清单字段或版本无效")
    if manifest["archive_format"] != ARCHIVE_FORMAT or type(manifest["schema_version"]) is not int:
        raise CuratedRestoreError("invalid_manifest", "备份清单字段或版本无效")
    if manifest["schema_version"] not in {
        ARCHIVE_SCHEMA_VERSION,
        CONTRIBUTOR_ARCHIVE_SCHEMA_VERSION,
        CANDIDATE_ARCHIVE_SCHEMA_VERSION,
        ACTIVE_DAYS_ARCHIVE_SCHEMA_VERSION,
    }:
        raise CuratedRestoreError("unsupported_archive_version", "此备份归档版本尚不受支持，请使用兼容版本的应用")
    generated_at = manifest["generated_at"]
    if not _is_canonical_utc_timestamp(generated_at):
        raise CuratedRestoreError("invalid_manifest", "备份清单时间无效")
    _require_int(manifest["run_count"], minimum=1, maximum=MAX_RUNS)
    payload_limit = MAX_PAYLOAD_FILES if manifest["schema_version"] == ACTIVE_DAYS_ARCHIVE_SCHEMA_VERSION else LEGACY_MAX_PAYLOAD_FILES
    _require_int(manifest["payload_file_count"], minimum=1, maximum=payload_limit)
    _require_int(
        manifest["payload_total_uncompressed_bytes"],
        minimum=0,
        maximum=MAX_TOTAL_UNCOMPRESSED_BYTES,
    )
    _validate_manifest_limits(manifest["limits"], manifest["schema_version"])
    runs = manifest["runs"]
    if not isinstance(runs, list) or len(runs) != manifest["run_count"]:
        raise CuratedRestoreError("invalid_manifest", "备份运行清单数量无效")
    selections: list[dict[str, Any]] = []
    for run in runs:
        if not isinstance(run, Mapping):
            raise CuratedRestoreError("invalid_manifest", "备份运行身份无效")
        version = run.get("schema_version")
        expected_fields = _RUN_V2_FIELDS if type(version) is int and version == 2 else _RUN_V1_FIELDS
        if set(run) != expected_fields or type(version) is not int or version not in {1, 2}:
            raise CuratedRestoreError("invalid_manifest", "备份运行字段或版本无效")
        selection = {
            "schema_version": version,
            "repo": run.get("repo"),
            "source_run_id": run.get("source_run_id"),
        }
        if version == 2:
            selection["repository_identity"] = run.get("repository_identity")
        selections.append(selection)
    try:
        selected = _select_runs(selections)
    except CuratedBackupError as exc:
        raise CuratedRestoreError("invalid_identity", "归档运行身份重复或无效") from exc
    if len(selected) != len(runs):
        raise CuratedRestoreError("invalid_manifest", "备份运行清单数量无效")
    return selected


def _manifest_files(
    manifest: Mapping[str, Any],
    selections: tuple[_SelectedRun, ...],
) -> tuple[dict[str, bytes], dict[str, tuple[int, str]]]:
    runs = manifest["runs"]
    if manifest["payload_file_count"] < len(selections) * len(_REQUIRED_FILES):
        raise CuratedRestoreError("invalid_manifest", "归档缺少必需成果文件")
    expected_files: dict[str, bytes] = {}
    record_by_path: dict[str, tuple[int, str]] = {}
    total = 0
    for record, selection in zip(runs, selections, strict=True):
        files = record.get("files")
        if not isinstance(files, list) or not len(_REQUIRED_FILES) <= len(files) <= len(_IMPORT_SUPPORTED_FILES):
            raise CuratedRestoreError("invalid_manifest", "归档运行缺少必需成果文件")
        expected_names: set[str] = set()
        for file_record in files:
            if not isinstance(file_record, Mapping) or set(file_record) != _FILE_FIELDS:
                raise CuratedRestoreError("invalid_manifest", "归档文件清单字段无效")
            path = file_record["path"]
            if not isinstance(path, str):
                raise CuratedRestoreError("unsafe_archive_path", "归档文件路径无效")
            _normalized_archive_name(path)
            if file_record["size_bytes"] is None:
                raise CuratedRestoreError("invalid_manifest", "归档文件长度无效")
            size = _require_int(file_record["size_bytes"], minimum=0, maximum=MAX_FILE_BYTES)
            digest = file_record["sha256"]
            if not isinstance(digest, str) or _HASH.fullmatch(digest) is None:
                raise CuratedRestoreError("invalid_manifest", "归档文件摘要无效")
            prefix = f"{selection.repository_dir}/{selection.run_id}/"
            if not path.startswith(prefix):
                raise CuratedRestoreError("identity_mismatch", "归档路径与运行身份不一致")
            filename = path[len(prefix):]
            if filename not in _IMPORT_SUPPORTED_FILES or path != f"{prefix}{filename}":
                raise CuratedRestoreError("invalid_manifest", "归档包含不允许的成果文件")
            if filename in expected_names or path in record_by_path:
                raise CuratedRestoreError("duplicate_archive_path", "清单包含重复文件路径")
            expected_names.add(filename)
            expected_files[path] = b""
            record_by_path[path] = (size, digest)
            total += size
            if total > MAX_TOTAL_UNCOMPRESSED_BYTES:
                raise CuratedRestoreError("archive_too_large", "归档成果总解压大小超过上限")
        if not set(_REQUIRED_FILES).issubset(expected_names):
            raise CuratedRestoreError("invalid_manifest", "归档运行缺少必需成果文件")
        if expected_names - _IMPORT_SUPPORTED_FILES:
            raise CuratedRestoreError("invalid_manifest", "归档运行包含未知成果文件")
        _require_int(manifest["run_count"], minimum=1, maximum=MAX_RUNS)
    has_candidate = any(
        path.rsplit("/", 1)[-1] == _CANDIDATE_FILE for path in expected_files
    )
    has_active_days = any(path.rsplit("/", 1)[-1] == _ACTIVE_DAYS_FILE for path in expected_files)
    if has_active_days != (manifest["schema_version"] == ACTIVE_DAYS_ARCHIVE_SCHEMA_VERSION):
        raise CuratedRestoreError("invalid_manifest", "活跃天数成果必须使用归档版本4")
    if has_candidate and manifest["schema_version"] not in {CANDIDATE_ARCHIVE_SCHEMA_VERSION, ACTIVE_DAYS_ARCHIVE_SCHEMA_VERSION}:
        raise CuratedRestoreError("invalid_manifest", "候选模型文件必须使用归档版本3")
    if manifest["schema_version"] == CANDIDATE_ARCHIVE_SCHEMA_VERSION and not has_candidate:
        raise CuratedRestoreError("invalid_manifest", "归档版本3必须包含候选模型成果")
    if len(expected_files) != manifest["payload_file_count"]:
        raise CuratedRestoreError("invalid_manifest", "归档文件数量与清单不一致")
    if total != manifest["payload_total_uncompressed_bytes"]:
        raise CuratedRestoreError("invalid_manifest", "归档总大小与文件清单不一致")
    return expected_files, record_by_path


def _validate_curated_runs(
    selections: tuple[_SelectedRun, ...],
    files: Mapping[str, bytes],
) -> None:
    for selection in selections:
        prefix = f"{selection.repository_dir}/{selection.run_id}/"
        by_name = {path[len(prefix):]: data for path, data in files.items() if path.startswith(prefix)}
        try:
            summary, rows = _validate_metrics_run(
                by_name["summary.json"],
                by_name["metrics.jsonl"],
                expected_repo=selection.repo,
                expected_run_id=selection.run_id,
                expected_repository_dir=selection.repository_dir,
            )
            _validate_selection_summary(selection, summary)
            baseline = _parse_object(by_name["health.json"], "health.json")
            _validate_health_document(baseline, summary, rows, "baseline-v1")
            if "health-calibrated.json" in by_name:
                calibrated = _parse_object(by_name["health-calibrated.json"], "health-calibrated.json")
                _validate_health_document(calibrated, summary, rows, "calibrated-v1")
            if _CANDIDATE_FILE in by_name:
                candidate = _parse_object(by_name[_CANDIDATE_FILE], _CANDIDATE_FILE)
                _validate_health_document(candidate, summary, rows, "candidate-v1")
            curated_backup._validate_contributor_structure(by_name, summary, rows)
            _validate_active_days(by_name, summary, rows)
        except (KeyError, UnicodeDecodeError, ValueError, TypeError, OverflowError) as exc:
            raise CuratedRestoreError("invalid_curated_run", "归档成果未通过严格curated校验") from exc


def _materialize(files: Mapping[str, bytes], source_root: Path) -> None:
    root = Path(os.path.abspath(source_root))
    if not _is_plain_directory(root):
        raise CuratedRestoreError("staging_unsafe", "私有预览根目录不安全")
    for relative_path, payload in files.items():
        _normalized_archive_name(relative_path)
        parts = relative_path.split("/")
        parent = root
        for component in parts[:-1]:
            parent = parent / component
            try:
                parent.mkdir()
            except FileExistsError:
                pass
            if not _is_plain_directory(parent) or not _path_is_within(parent, root):
                raise CuratedRestoreError("staging_unsafe", "无法安全准备预览目录")
        destination = parent / parts[-1]
        if destination.exists() or destination.is_symlink() or _is_link_or_junction(destination):
            raise CuratedRestoreError("staging_failed", "预览暂存路径冲突")
        try:
            with destination.open("xb") as handle:
                handle.write(payload)
        except OSError as exc:
            raise CuratedRestoreError("staging_failed", "无法写入私有预览暂存区", status_code=503) from exc


def _temporary_directory_outside_workspace(workspace_root: Path) -> tempfile.TemporaryDirectory[str]:
    workspace = Path(os.path.abspath(workspace_root))
    temp_base = Path(os.path.abspath(tempfile.gettempdir()))
    if (
        not _is_plain_directory(temp_base)
        or _has_reparse_ancestor(temp_base)
        or _path_is_within(temp_base, workspace)
    ):
        raise CuratedRestoreError("staging_unsafe", "系统临时目录不安全或位于目标工作区内")
    try:
        temporary = tempfile.TemporaryDirectory(prefix="ph-restore-")
        path = Path(os.path.abspath(temporary.name))
        if (
            not _is_plain_directory(path)
            or _has_reparse_ancestor(path)
            or not _path_is_within(path, temp_base)
        ):
            temporary.cleanup()
            raise CuratedRestoreError("staging_unsafe", "系统临时目录不安全")
        if _path_is_within(path, workspace):
            temporary.cleanup()
            raise CuratedRestoreError("staging_unsafe", "系统临时目录位于目标工作区内")
        return temporary
    except CuratedRestoreError:
        raise
    except (OSError, RuntimeError, ValueError) as exc:
        raise CuratedRestoreError("staging_failed", "无法创建受控临时预览目录", status_code=503) from exc


def _preview_run_item(selection: _SelectedRun, value: object) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise CuratedRestoreError("preview_failed", "严格成果导入器返回了无效运行")
    item = deepcopy(dict(value))
    if item.get("repo") != selection.repo or item.get("source_run_id") != selection.run_id:
        raise CuratedRestoreError("identity_mismatch", "严格成果导入器运行身份与归档不一致")
    if selection.schema_version == 2:
        if item.get("schema_version") != 2 or item.get("repository_identity") != dict(selection.repository_identity or {}):
            raise CuratedRestoreError("identity_mismatch", "严格成果导入器平台身份与归档不一致")
    elif "repository_identity" in item or (
        "schema_version" in item
        and (type(item["schema_version"]) is not int or item["schema_version"] != 1)
    ):
        raise CuratedRestoreError("identity_mismatch", "严格成果导入器v1身份与归档不一致")
    if item.get("state") not in {"copy", "unchanged", "conflict", "invalid"}:
        raise CuratedRestoreError("preview_failed", "严格成果导入器运行状态无效")
    return item


def _preview_run_errors(value: object, selection: _SelectedRun) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise CuratedRestoreError("preview_failed", "严格成果导入器错误列表无效")
    context: dict[str, Any] = {
        "repo": selection.repo,
        "source_run_id": selection.run_id,
    }
    if selection.repository_identity is not None:
        context["repository_identity"] = dict(selection.repository_identity)
    errors: list[dict[str, Any]] = []
    for entry in value:
        if not isinstance(entry, Mapping):
            raise CuratedRestoreError("preview_failed", "严格成果导入器错误项无效")
        code = entry.get("code")
        relative_path = entry.get("relative_path")
        message = entry.get("message")
        if (
            not isinstance(code, str)
            or not isinstance(message, str)
            or (relative_path is not None and not isinstance(relative_path, str))
        ):
            raise CuratedRestoreError("preview_failed", "严格成果导入器错误项无效")
        errors.append(
            {
                **context,
                "code": code,
                "relative_path": relative_path,
                "message": message,
            }
        )
    return errors


def _preview_response(
    validated: _ValidatedArchive,
    runs: tuple[_PendingRun, ...],
    target_workspace_name: str,
    preview_id: str,
) -> dict[str, Any]:
    states = [run.item["state"] for run in runs]
    copy_count = sum(state == "copy" for state in states)
    unchanged_count = sum(state == "unchanged" for state in states)
    conflict_count = sum(state == "conflict" for state in states)
    invalid_count = sum(state == "invalid" for state in states)
    has_blockers = conflict_count > 0 or invalid_count > 0
    status = "partial" if has_blockers and copy_count else "blocked" if has_blockers else "ready"
    can_restore = copy_count > 0 or (bool(states) and unchanged_count == len(states))
    repository_keys = {
        (
            selection.schema_version,
            selection.identity_key,
        )
        for selection in validated.selections
    }
    return {
        "schema_version": 1,
        "status": status,
        "can_restore": can_restore,
        "preview_id": preview_id,
        "archive": {
            "archive_format": ARCHIVE_FORMAT,
            "schema_version": validated.schema_version,
            "generated_at": validated.generated_at,
            "run_count": len(validated.selections),
            "payload_file_count": validated.payload_file_count,
            "payload_total_uncompressed_bytes": validated.payload_total_uncompressed_bytes,
        },
        "target_workspace": {"name": target_workspace_name},
        "summary": {
            "repository_count": len(repository_keys),
            "run_count": len(runs),
            "file_count": validated.payload_file_count,
            "byte_count": validated.payload_total_uncompressed_bytes,
            "copy_count": copy_count,
            "unchanged_count": unchanged_count,
            "conflict_count": conflict_count,
            "invalid_count": invalid_count,
            "restorable_count": copy_count,
        },
        "runs": [deepcopy(run.item) for run in runs],
        "errors": [deepcopy(error) for run in runs for error in run.errors],
    }


def _run_error(error: CuratedRestoreError) -> dict[str, str]:
    return {"code": error.code, "message": error.message}


def _cleanup_error_document() -> dict[str, str]:
    return {
        "code": "cleanup_failed",
        "message": "恢复临时数据未能完全清理，清理状态需要检查",
    }


def _cleanup_failed() -> CuratedRestoreError:
    error = _cleanup_error_document()
    return CuratedRestoreError(error["code"], error["message"], status_code=503)


def _import_error(error: CuratedImportError) -> CuratedRestoreError:
    return CuratedRestoreError(error.code, error.message, status_code=error.status_code)


def _is_canonical_utc_timestamp(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return (
        parsed.tzinfo is not None
        and parsed.utcoffset() is not None
        and parsed.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z") == value
    )


def _require_int(value: object, *, minimum: int, maximum: int) -> int:
    if type(value) is not int or value < minimum or value > maximum:
        raise CuratedRestoreError("invalid_manifest", "备份清单数字字段无效")
    return value


def _validate_manifest_limits(value: object, version: int) -> None:
    expected = dict(curated_backup._ARCHIVE_LIMITS)
    if version == ACTIVE_DAYS_ARCHIVE_SCHEMA_VERSION:
        expected["max_payload_files"] = MAX_PAYLOAD_FILES
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise CuratedRestoreError("invalid_manifest", "备份清单限制与当前格式不一致")
    if any(type(value[name]) is not int or value[name] != limit for name, limit in expected.items()):
        raise CuratedRestoreError("invalid_manifest", "备份清单限制与当前格式不一致")


def _is_plain_directory(path: Path) -> bool:
    try:
        info = path.lstat()
    except OSError:
        return False
    return stat.S_ISDIR(info.st_mode) and not _is_link_or_junction(path)


def _path_is_within(path: Path, root: Path) -> bool:
    try:
        candidate = os.path.normcase(os.path.abspath(path))
        parent = os.path.normcase(os.path.abspath(root))
        return os.path.commonpath((candidate, parent)) == parent
    except (OSError, ValueError):
        return False


def _has_reparse_ancestor(path: Path) -> bool:
    current = path
    while True:
        if _is_link_or_junction(current):
            return True
        if current == current.parent:
            return False
        current = current.parent
