"""Create bounded, versioned ZIP archives of selected curated runs."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
import zlib
from types import MappingProxyType
from typing import Any
import zipfile

from project_health.platforms import validate_repository_identity

from .curated_import import (
    CuratedImportError,
    _ACTIVE_DAYS_FILE,
    _CANDIDATE_FILE,
    _IMPORT_SUPPORTED_FILES,
    _OPTIONAL_FILES,
    _OversizedCuratedFile,
    _REQUIRED_FILES,
    _SAFE_RUN_ID,
    _contained_without_reparse,
    _fingerprint,
    _is_link_or_junction,
    _parse_object,
    _read_source_file,
    _validate_health_document,
    _validate_active_days,
    _validate_metrics_run,
    validate_workspace_paths,
)


ARCHIVE_FORMAT = "project-health-curated-backup"
ARCHIVE_SCHEMA_VERSION = 1
CONTRIBUTOR_ARCHIVE_SCHEMA_VERSION = 2
CANDIDATE_ARCHIVE_SCHEMA_VERSION = 3
ACTIVE_DAYS_ARCHIVE_SCHEMA_VERSION = 4
MANIFEST_FILENAME = "manifest.json"

MAX_RUNS = 32
LEGACY_MAX_PAYLOAD_FILES = 128
MAX_PAYLOAD_FILES = MAX_RUNS * len(_IMPORT_SUPPORTED_FILES)
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_TOTAL_UNCOMPRESSED_BYTES = 64 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_ARCHIVE_BYTES = 66 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100
_MAX_IDENTITY_BYTES = 4096
_MAX_REPOSITORY_COMPONENTS = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
_COMPRESSION_LEVEL = 6
_WINDOWS_RESERVED_NAMES = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{number}" for number in range(1, 10)}
    | {f"lpt{number}" for number in range(1, 10)}
)

_ARCHIVE_LIMITS = MappingProxyType(
    {
        "max_runs": MAX_RUNS,
        "max_payload_files": LEGACY_MAX_PAYLOAD_FILES,
        "max_file_bytes": MAX_FILE_BYTES,
        "max_total_uncompressed_bytes": MAX_TOTAL_UNCOMPRESSED_BYTES,
        "max_manifest_bytes": MAX_MANIFEST_BYTES,
        "max_archive_bytes": MAX_ARCHIVE_BYTES,
        "max_compression_ratio": MAX_COMPRESSION_RATIO,
    }
)


class CuratedBackupError(ValueError):
    """A safe backup-generation failure with a stable machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class CuratedBackup:
    """The complete archive and a detached, recursively immutable manifest."""

    archive: bytes
    manifest: Mapping[str, Any]


@dataclass(frozen=True)
class _SelectedRun:
    schema_version: int
    repo: str
    run_id: str
    repository_dir: str
    identity_key: str
    repository_identity: Mapping[str, str] | None


@dataclass(frozen=True)
class _PayloadFile:
    archive_path: str
    data: bytes
    fingerprint: tuple[int, int, int, int]


def build_curated_backup(
    workspace_root: Path,
    selections: Sequence[Mapping[str, Any]],
    *,
    generated_at: str | None = None,
) -> CuratedBackup:
    """Build one all-or-nothing ZIP from selected runs in a validated workspace.

    ``selections`` accepts the run identity fields returned by the existing
    curated readers. V1 readers omit ``schema_version``; v2 readers include it
    and the canonical six-field ``repository_identity``. Extra display fields
    are ignored. No caller-supplied source file or output path is accepted.
    """

    selected = _select_runs(selections)
    timestamp = _normalize_generated_at(generated_at)
    workspace = Path(workspace_root)
    try:
        validate_workspace_paths(workspace)
        workspace = Path(os.path.abspath(workspace))
    except (CuratedImportError, OSError, RuntimeError, ValueError) as exc:
        raise CuratedBackupError("invalid_workspace", "当前工作区不可安全读取") from exc

    curated_root = workspace / "data" / "curated"
    if (
        _is_link_or_junction(curated_root)
        or not curated_root.is_dir()
        or not _contained_without_reparse(curated_root, workspace)
    ):
        raise CuratedBackupError("curated_unavailable", "当前工作区没有可安全读取的curated成果")

    run_directories: dict[tuple[int, str, str], tuple[Path, tuple[int, int, int, int]]] = {}
    payload_files: list[_PayloadFile] = []
    run_records: list[dict[str, Any]] = []
    total_bytes = 0

    try:
        for item in selected:
            run_dir = curated_root / item.repository_dir / item.run_id
            directory_fingerprint = _safe_directory_fingerprint(run_dir, curated_root)
            identity_key = (item.schema_version, item.identity_key, item.run_id)
            run_directories[identity_key] = (run_dir, directory_fingerprint)

            contents: dict[str, bytes] = {}
            file_fingerprints: dict[str, tuple[int, int, int, int] | None] = {}
            for filename in _REQUIRED_FILES:
                data, fingerprint = _read_artifact(run_dir / filename, optional=False)
                contents[filename] = data
                file_fingerprints[filename] = fingerprint
                total_bytes = _accumulate_size(total_bytes, len(data))

            for filename in _OPTIONAL_FILES:
                data, fingerprint = _read_artifact(run_dir / filename, optional=True)
                file_fingerprints[filename] = fingerprint
                if data is not None:
                    contents[filename] = data
                    total_bytes = _accumulate_size(total_bytes, len(data))

            summary, rows = _validate_metrics_run(
                contents["summary.json"],
                contents["metrics.jsonl"],
                expected_repo=item.repo,
                expected_run_id=item.run_id,
                expected_repository_dir=item.repository_dir,
            )
            _validate_selection_summary(item, summary)
            baseline = _parse_object(contents["health.json"], "health.json")
            _validate_health_document(baseline, summary, rows, "baseline-v1")
            if "health-calibrated.json" in contents:
                calibrated = _parse_object(contents["health-calibrated.json"], "health-calibrated.json")
                _validate_health_document(calibrated, summary, rows, "calibrated-v1")
            _validate_candidate_health(contents, summary, rows)
            _validate_contributor_structure(contents, summary, rows)
            _validate_active_days(contents, summary, rows)

            if not set(contents).issubset(_IMPORT_SUPPORTED_FILES):
                raise CuratedBackupError("invalid_curated_run", "所选运行包含不允许的成果文件")
            archive_paths: list[str] = []
            file_records: list[dict[str, Any]] = []
            for filename in (*_REQUIRED_FILES, *_OPTIONAL_FILES):
                data = contents.get(filename)
                if data is None:
                    continue
                archive_path = f"{item.repository_dir}/{item.run_id}/{filename}"
                archive_paths.append(archive_path)
                payload_files.append(
                    _PayloadFile(
                        archive_path=archive_path,
                        data=data,
                        fingerprint=file_fingerprints[filename] or (0, 0, 0, 0),
                    )
                )
                file_records.append(
                    {
                        "path": archive_path,
                        "size_bytes": len(data),
                        "sha256": sha256(data).hexdigest(),
                    }
                )
            if len(payload_files) > MAX_PAYLOAD_FILES:
                raise CuratedBackupError("too_many_files", "所选成果文件数超过备份上限")
            run_record: dict[str, Any] = {
                "schema_version": item.schema_version,
                "repo": item.repo,
                "source_run_id": item.run_id,
                "files": file_records,
            }
            if item.repository_identity is not None:
                run_record["repository_identity"] = dict(item.repository_identity)
            run_records.append(run_record)

            # Verify every selected filename, including an absent optional file,
            # still has the same state after the read/validation boundary.
            for filename, original in file_fingerprints.items():
                current_data, current_fingerprint = _read_artifact(
                    run_dir / filename, optional=filename in _OPTIONAL_FILES
                )
                if original is None:
                    if current_data is not None or current_fingerprint is not None:
                        raise CuratedBackupError("source_changed", "所选成果在生成备份时发生变化")
                elif (
                    current_data is None
                    or current_fingerprint != original
                    or sha256(current_data).digest() != sha256(contents[filename]).digest()
                ):
                    raise CuratedBackupError("source_changed", "所选成果在生成备份时发生变化")
            if _safe_directory_fingerprint(run_dir, curated_root) != directory_fingerprint:
                raise CuratedBackupError("source_changed", "所选成果在生成备份时发生变化")

    except CuratedBackupError:
        raise
    except (_OversizedPayloadError, OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        raise CuratedBackupError("invalid_curated_run", "所选运行未通过严格成果校验") from exc

    if len(payload_files) > MAX_PAYLOAD_FILES:
        raise CuratedBackupError("too_many_files", "所选成果文件数超过备份上限")
    if total_bytes > MAX_TOTAL_UNCOMPRESSED_BYTES:
        raise CuratedBackupError("archive_too_large", "所选成果总解压大小超过备份上限")

    archive_version = (
        ACTIVE_DAYS_ARCHIVE_SCHEMA_VERSION
        if any(item.archive_path.endswith(f"/{_ACTIVE_DAYS_FILE}") for item in payload_files)
        else CANDIDATE_ARCHIVE_SCHEMA_VERSION
        if any(item.archive_path.endswith(f"/{_CANDIDATE_FILE}") for item in payload_files)
        else CONTRIBUTOR_ARCHIVE_SCHEMA_VERSION
        if any(item.archive_path.endswith("/contributor-structure.json") for item in payload_files)
        else ARCHIVE_SCHEMA_VERSION
    )
    limits = dict(_ARCHIVE_LIMITS)
    if archive_version == ACTIVE_DAYS_ARCHIVE_SCHEMA_VERSION:
        limits["max_payload_files"] = MAX_PAYLOAD_FILES
    if len(payload_files) > limits["max_payload_files"]:
        raise CuratedBackupError("too_many_files", "所选成果文件数超过备份上限")
    manifest: dict[str, Any] = {
        "archive_format": ARCHIVE_FORMAT,
        "schema_version": archive_version,
        "generated_at": timestamp,
        "run_count": len(selected),
        "payload_file_count": len(payload_files),
        "payload_total_uncompressed_bytes": total_bytes,
        "limits": limits,
        "runs": run_records,
    }
    manifest_bytes = _json_bytes(manifest)
    if len(manifest_bytes) > MAX_MANIFEST_BYTES:
        raise CuratedBackupError("manifest_too_large", "备份清单超过大小上限")

    archive_bytes = _write_archive(payload_files, manifest_bytes)
    if len(archive_bytes) > MAX_ARCHIVE_BYTES:
        raise CuratedBackupError("archive_too_large", "生成的备份超过归档大小上限")
    _validate_generated_archive(archive_bytes, payload_files, manifest_bytes)

    # Recheck the workspace chain and all selected files at the last boundary
    # before publishing the immutable result to the caller.
    try:
        validate_workspace_paths(workspace)
        for item in selected:
            run_dir = curated_root / item.repository_dir / item.run_id
            identity_key = (item.schema_version, item.identity_key, item.run_id)
            prior_dir, prior_dir_fingerprint = run_directories[identity_key]
            if run_dir != prior_dir or _safe_directory_fingerprint(run_dir, curated_root) != prior_dir_fingerprint:
                raise CuratedBackupError("source_changed", "所选成果在生成备份时发生变化")
        for item in payload_files:
            path = curated_root.joinpath(*item.archive_path.split("/"))
            data, fingerprint = _read_artifact(path, optional=False)
            if (
                data is None
                or fingerprint != item.fingerprint
                or sha256(data).digest() != sha256(item.data).digest()
            ):
                raise CuratedBackupError("source_changed", "所选成果在生成备份时发生变化")
    except CuratedBackupError:
        raise
    except (CuratedImportError, OSError, RuntimeError, ValueError) as exc:
        raise CuratedBackupError("source_changed", "所选成果在生成备份时发生变化") from exc

    return CuratedBackup(archive=archive_bytes, manifest=_freeze_json(manifest))


def _validate_candidate_health(
    contents: Mapping[str, bytes], summary: Mapping[str, Any], rows: Sequence[Mapping[str, Any]],
) -> None:
    if _CANDIDATE_FILE not in contents:
        return
    candidate = _parse_object(contents[_CANDIDATE_FILE], _CANDIDATE_FILE)
    _validate_health_document(candidate, summary, rows, "candidate-v1")


def _validate_contributor_structure(
    contents: Mapping[str, bytes], summary: Mapping[str, Any], rows: Sequence[Mapping[str, Any]],
) -> None:
    if "contributor-structure.json" not in contents:
        return
    from project_health.analytics.contributor_extensions import validate_contributor_extensions

    extension = _parse_object(contents["contributor-structure.json"], "contributor-structure.json")
    validate_contributor_extensions(extension, summary=summary, metric_rows=rows)


def _select_runs(selections: Sequence[Mapping[str, Any]]) -> tuple[_SelectedRun, ...]:
    if not isinstance(selections, Sequence) or isinstance(selections, (str, bytes, bytearray)):
        raise CuratedBackupError("invalid_selection", "运行选择无效")
    if not selections:
        raise CuratedBackupError("empty_selection", "至少选择一个已验证运行")
    if len(selections) > MAX_RUNS:
        raise CuratedBackupError("too_many_runs", "所选运行数超过备份上限")

    selected: list[_SelectedRun] = []
    seen: set[tuple[int, str, str]] = set()
    seen_paths: set[tuple[str, str]] = set()
    for value in selections:
        if not isinstance(value, Mapping):
            raise CuratedBackupError("invalid_selection", "运行选择无效")
        repo = value.get("repo")
        run_id = value.get("source_run_id")
        version = value.get("schema_version")
        repository_identity: Mapping[str, str] | None = None
        if "repository_identity" in value:
            if type(version) is not int or version != 2:
                raise CuratedBackupError("invalid_selection", "v2运行选择缺少有效版本")
            try:
                repository_identity = validate_repository_identity(value["repository_identity"])
            except (TypeError, ValueError) as exc:
                raise CuratedBackupError("invalid_selection", "v2运行身份无效") from exc
            if repository_identity["platform"] not in {"github", "gitee", "gitlab"}:
                raise CuratedBackupError("invalid_selection", "仅支持已验证的v2平台运行")
            if repo != repository_identity["path"]:
                raise CuratedBackupError("invalid_selection", "运行路径与v2身份不一致")
            repository_dir = repository_identity["repository_id"]
            identity_key = repository_dir
        else:
            if version is not None and (type(version) is not int or version != 1):
                raise CuratedBackupError("invalid_selection", "v1运行选择版本无效")
            if (
                not isinstance(repo, str)
                or not _MAX_REPOSITORY_COMPONENTS.fullmatch(repo)
                or any(".." in part for part in repo.split("/"))
            ):
                raise CuratedBackupError("invalid_selection", "v1仓库身份无效")
            repository_dir = repo.replace("/", "__", 1)
            identity_key = repo
        if not isinstance(repo, str) or not isinstance(run_id, str) or not _SAFE_RUN_ID.fullmatch(run_id) or ".." in run_id:
            raise CuratedBackupError("invalid_selection", "运行身份无效")
        if any(
            component.endswith((".", " "))
            or component.split(".", 1)[0].casefold() in _WINDOWS_RESERVED_NAMES
            for component in (repository_dir, run_id)
        ):
            raise CuratedBackupError("invalid_selection", "运行路径不符合Windows归档规则")
        identity_json = (
            _json_bytes(dict(repository_identity))
            if repository_identity is not None
            else repo.encode("utf-8")
        )
        if len(identity_json) > _MAX_IDENTITY_BYTES:
            raise CuratedBackupError("invalid_selection", "运行身份超过长度上限")
        key = (2 if repository_identity is not None else 1, identity_key, run_id)
        if key in seen:
            raise CuratedBackupError("duplicate_selection", "运行选择包含重复身份")
        path_key = (repository_dir.casefold(), run_id.casefold())
        if path_key in seen_paths:
            raise CuratedBackupError("duplicate_archive_path", "运行选择包含Windows路径冲突")
        seen.add(key)
        seen_paths.add(path_key)
        selected.append(
            _SelectedRun(
                schema_version=key[0],
                repo=repo,
                run_id=run_id,
                repository_dir=repository_dir,
                identity_key=identity_key,
                repository_identity=repository_identity,
            )
        )
    return tuple(selected)


def _validate_selection_summary(item: _SelectedRun, summary: Mapping[str, Any]) -> None:
    if summary.get("schema_version") != item.schema_version or summary.get("repo") != item.repo:
        raise CuratedBackupError("identity_mismatch", "运行文件与所选身份不一致")
    if item.repository_identity is not None and summary.get("repository_identity") != dict(item.repository_identity):
        raise CuratedBackupError("identity_mismatch", "运行文件与所选v2身份不一致")
    if item.repository_identity is None and "repository_identity" in summary:
        raise CuratedBackupError("identity_mismatch", "v1运行含有额外的平台身份")


def _read_artifact(path: Path, *, optional: bool) -> tuple[bytes | None, tuple[int, int, int, int] | None]:
    try:
        data, fingerprint = _read_source_file(path)
    except _OversizedCuratedFile as exc:
        raise CuratedBackupError("file_too_large", "成果文件超过16MiB限制") from exc
    except FileNotFoundError:
        if optional:
            return None, None
        raise
    except CuratedImportError:
        raise
    except OSError:
        try:
            exists = path.lstat()
        except FileNotFoundError:
            if optional:
                return None, None
            raise
        if _is_link_or_junction(path) or not stat.S_ISREG(exists.st_mode):
            raise OSError("curated artifact is unsafe")
        raise
    if len(data) > MAX_FILE_BYTES:
        raise _OversizedPayloadError("curated artifact exceeds backup limit")
    return data, fingerprint


def _safe_directory_fingerprint(path: Path, root: Path) -> tuple[int, int, int, int]:
    if _is_link_or_junction(path) or not path.is_dir() or not _contained_without_reparse(path, root):
        raise OSError("curated run path is unsafe")
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise OSError("curated run is not a plain directory")
    return _fingerprint(info)


def _accumulate_size(current: int, size: int) -> int:
    if size > MAX_FILE_BYTES:
        raise CuratedBackupError("file_too_large", "成果文件超过16MiB限制")
    result = current + size
    if result > MAX_TOTAL_UNCOMPRESSED_BYTES:
        raise CuratedBackupError("archive_too_large", "所选成果总解压大小超过备份上限")
    return result


def _normalize_generated_at(value: str | None) -> str:
    if value is None:
        parsed = datetime.now(timezone.utc)
    else:
        if not isinstance(value, str):
            raise CuratedBackupError("invalid_timestamp", "备份时间必须是UTC时间")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise CuratedBackupError("invalid_timestamp", "备份时间必须是UTC时间") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise CuratedBackupError("invalid_timestamp", "备份时间必须带有时区")
        parsed = parsed.astimezone(timezone.utc)
    return parsed.isoformat(timespec="seconds").replace("+00:00", "Z")


def _json_bytes(value: Mapping[str, Any]) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise CuratedBackupError("invalid_manifest", "备份清单无法安全编码") from exc


def _freeze_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_json(child) for key, child in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_json(child) for child in value)
    return value


def _write_archive(payload_files: Sequence[_PayloadFile], manifest_bytes: bytes) -> bytes:
    archive_buffer = BytesIO()
    entries = [(item.archive_path, item.data) for item in payload_files]
    entries.append((MANIFEST_FILENAME, manifest_bytes))
    if len(entries) > MAX_PAYLOAD_FILES + 1:
        raise CuratedBackupError("too_many_files", "归档文件数超过备份上限")
    if len({name for name, _ in entries}) != len(entries):
        raise CuratedBackupError("duplicate_archive_path", "归档中出现重复文件路径")

    try:
        with zipfile.ZipFile(archive_buffer, "w", allowZip64=False) as archive:
            for name, data in entries:
                info = zipfile.ZipInfo(name, date_time=_ZIP_TIMESTAMP)
                info.create_system = 0
                info.external_attr = 0
                info.flag_bits = 0
                info.compress_type = _compression_method(data)
                archive.writestr(
                    info,
                    data,
                    compress_type=info.compress_type,
                    compresslevel=_COMPRESSION_LEVEL,
                )
    except (OSError, RuntimeError, ValueError, zipfile.BadZipFile, zipfile.LargeZipFile) as exc:
        raise CuratedBackupError("archive_failed", "无法生成完整备份归档") from exc
    return archive_buffer.getvalue()


def _compression_method(data: bytes) -> int:
    if not data:
        return zipfile.ZIP_STORED
    compressor = zlib.compressobj(_COMPRESSION_LEVEL, zlib.DEFLATED, -15)
    compressed_size = len(compressor.compress(data) + compressor.flush())
    if compressed_size == 0 or len(data) / compressed_size > MAX_COMPRESSION_RATIO:
        return zipfile.ZIP_STORED
    return zipfile.ZIP_DEFLATED


def _validate_generated_archive(
    archive_bytes: bytes,
    payload_files: Sequence[_PayloadFile],
    manifest_bytes: bytes,
) -> None:
    expected = {item.archive_path: item.data for item in payload_files}
    expected[MANIFEST_FILENAME] = manifest_bytes
    try:
        with zipfile.ZipFile(BytesIO(archive_bytes), "r") as archive:
            infos = archive.infolist()
            names = [info.filename for info in infos]
            if len(names) != len(expected) or len(set(names)) != len(names) or set(names) != set(expected):
                raise CuratedBackupError("archive_failed", "生成的归档文件清单不一致")
            if len(names) > MAX_PAYLOAD_FILES + 1:
                raise CuratedBackupError("too_many_files", "归档文件数超过备份上限")
            compressed_total = 0
            uncompressed_total = 0
            for info in infos:
                member_limit = MAX_MANIFEST_BYTES if info.filename == MANIFEST_FILENAME else MAX_FILE_BYTES
                if info.file_size > member_limit:
                    raise CuratedBackupError("archive_failed", "归档成员超过大小上限")
                if info.file_size and info.compress_size == 0:
                    raise CuratedBackupError("archive_failed", "归档压缩信息无效")
                ratio = info.file_size / max(info.compress_size, 1)
                if ratio > MAX_COMPRESSION_RATIO:
                    raise CuratedBackupError("archive_failed", "归档成员压缩比超过上限")
                compressed_total += info.compress_size
                uncompressed_total += info.file_size
                if archive.read(info.filename) != expected[info.filename]:
                    raise CuratedBackupError("archive_failed", "归档成员与所选成果不一致")
            if uncompressed_total > MAX_TOTAL_UNCOMPRESSED_BYTES + MAX_MANIFEST_BYTES:
                raise CuratedBackupError("archive_failed", "归档总解压大小超过上限")
            if uncompressed_total / max(compressed_total, 1) > MAX_COMPRESSION_RATIO:
                raise CuratedBackupError("archive_failed", "归档总压缩比超过上限")
            if archive.testzip() is not None:
                raise CuratedBackupError("archive_failed", "生成的归档校验失败")
    except CuratedBackupError:
        raise
    except (OSError, RuntimeError, ValueError, zipfile.BadZipFile) as exc:
        raise CuratedBackupError("archive_failed", "生成的归档无法重新读取") from exc


class _OversizedPayloadError(ValueError):
    pass
