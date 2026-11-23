"""Preview and copy validated curated runs into a fixed local workspace."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import secrets
import threading
from typing import Any

from project_health.api import curated
from project_health.analytics.metrics_staging import is_metrics_staging_name
from project_health.platforms import REPOSITORY_ID_PATTERN, validate_repository_identity

from .jobs import JobStore, JobStoreError, validate_workspace_storage_paths


_REPOSITORY_DIR = re.compile(r"^([A-Za-z0-9_.-]+)__([A-Za-z0-9_.-]+)$")
_SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_REQUIRED_FILES = ("summary.json", "metrics.jsonl", "health.json")
_CANDIDATE_FILE = "health-candidate-v1.json"
_ACTIVE_DAYS_FILE = "activity-days.json"
_OPTIONAL_FILES = ("health-calibrated.json", "contributor-structure.json", _CANDIDATE_FILE, _ACTIVE_DAYS_FILE)
# Preserve the earlier optional-file set for private callers; import paths use the
# complete fixed allowlist below, including the candidate-only extension.
_SUPPORTED_FILES = frozenset(
    (*_REQUIRED_FILES, "health-calibrated.json", "contributor-structure.json")
)
_IMPORT_SUPPORTED_FILES = _SUPPORTED_FILES | {_CANDIDATE_FILE, _ACTIVE_DAYS_FILE}
_SUMMARY_FIELDS = frozenset(
    {
        "schema_version", "repo", "source_run_id", "generated_at", "granularity",
        "period_start", "period_end", "period_count", "totals", "snapshot",
    }
)
_SUMMARY_SOURCE_FIELDS = _SUMMARY_FIELDS | {"source"}
_SUMMARY_TOTAL_FIELDS = frozenset(
    {
        "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
        "pr_closed_count", "pr_merged_count", "release_count", "pr_merge_rate",
        "active_contributor_peak", "issue_closed_duration_sample_count",
        "pr_merged_duration_sample_count",
    }
)
_SUMMARY_SNAPSHOT_FIELDS = frozenset(
    {"contributor_count", "contribution_total", "collected_at"}
)
_METRIC_FIELDS = frozenset(
    {
        "schema_version", "repo", "source_run_id", "period", "period_start", "period_end",
        *curated._COUNT_FIELDS, *curated._NUMBER_FIELDS,
    }
)
_HEALTH_FIELDS = frozenset(
    {
        "schema_version", "repo", "source_run_id", "generated_at", "model",
        "period_start", "period_end", "period_count", "scored_period_count",
        "overall_score", "overall_level", "latest_score", "latest_period", "trend", "periods",
    }
)
_MODEL_FIELDS = frozenset(
    {
        "name", "score_range", "component_weights", "activity_caps", "active_contributor_cap",
        "duration_cap_days", "level_thresholds", "trend_threshold",
    }
)
_ACTIVITY_CAP_FIELDS = frozenset(
    {"commit_count", "issue_opened_count", "pr_opened_count", "release_count"}
)
_HEALTH_PERIOD_FIELDS = frozenset(
    {
        "period", "period_start", "period_end", "score", "level", "components", "trend",
        "score_change", "drivers",
    }
)
_HEALTH_TREND_FIELDS = frozenset(
    {"direction", "score_change", "from_period", "to_period"}
)
_COMPONENT_FIELDS = frozenset({"activity", "collaboration", "responsiveness"})
_DRIVER_FIELDS = frozenset({"component", "change", "direction"})
_ID_TTL_SECONDS = 15 * 60
_MANIFEST_SCHEMA_VERSION = 1
_MAX_CURATED_FILE_BYTES = 16 * 1024 * 1024
_MAX_MANIFEST_BYTES = 4 * 1024 * 1024
_RECOVERY_MARKER = "curated-import-recovery.json"


class CuratedImportError(RuntimeError):
    """An expected, safe-to-display curated import failure."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 409,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class _OversizedCuratedFile(ValueError):
    pass


@dataclass(frozen=True)
class _SourceFile:
    path: Path
    relative_path: str
    name: str
    size_bytes: int
    sha256: str
    fingerprint: tuple[int, int, int, int]


@dataclass
class _PreparedRun:
    public: dict[str, Any]
    source_files: tuple[_SourceFile, ...]
    target_fingerprints: dict[str, str] | None


@dataclass
class _StoredPreview:
    public: dict[str, Any]
    source_root: Path
    runs: tuple[_PreparedRun, ...]
    expires_at: float


class CuratedImportService:
    """Shared preview/commit service; its destination is always workspace/data/curated."""

    def __init__(
        self,
        workspace_root: Path,
        *,
        query_backend: Callable[[], str] | None = None,
        now: Callable[[], datetime] | None = None,
        ttl_seconds: int = _ID_TTL_SECONDS,
    ) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.curated_root = self.workspace_root / "data" / "curated"
        self._query_backend = query_backend or (lambda: "files")
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._ttl_seconds = ttl_seconds
        self._previews: dict[str, _StoredPreview] = {}
        self._lock = threading.Lock()

    def preview(self, source_root: Path) -> dict[str, Any]:
        """Validate every recognized run without writing to either workspace."""

        validate_workspace_paths(self.workspace_root)
        source = Path(source_root)
        try:
            if _is_link_or_junction(source) or not source.is_dir():
                raise CuratedImportError(
                    "invalid_source", "所选目录不可读取", status_code=422
                )
            source = source.resolve(strict=True)
        except OSError as exc:
            raise CuratedImportError(
                "invalid_source", "所选目录不可读取", status_code=422
            ) from exc

        errors: list[dict[str, str | None]] = []
        prepared = self._scan_source(source, errors)
        identities: dict[tuple[str, str], list[_PreparedRun]] = {}
        for item in prepared:
            repo, run_id = item.public["repo"], item.public["source_run_id"]
            if repo is not None and run_id is not None:
                identities.setdefault((_item_repository_dir(item.public), run_id), []).append(item)
        for copies in identities.values():
            if len(copies) > 1:
                for item in copies:
                    item.public["state"] = "invalid"
                    item.public["repo"] = item.public["repo"]
                errors.append(
                    self._error("duplicate_identity", None, "来源中存在重复运行身份")
                )

        for item in prepared:
            if item.public["state"] == "invalid":
                continue
            item.target_fingerprints = self._target_fingerprints(item.public)
            if item.target_fingerprints is None:
                item.public["state"] = "copy"
            elif self._matches_source(item.source_files, item.target_fingerprints):
                item.public["state"] = "unchanged"
            else:
                item.public["state"] = "conflict"
                errors.append(
                    self._error(
                        "identity_conflict",
                        f"{_item_repository_dir(item.public)}/{item.public['source_run_id']}",
                        "目标工作区已有内容不同的同身份运行",
                    )
                )

        items = [item.public for item in prepared]
        valid_identities = [item for item in items if item["repo"] and item["source_run_id"]]
        all_files = [file for item in prepared for file in item.source_files]
        copy_count = sum(item["state"] == "copy" for item in items)
        unchanged_count = sum(item["state"] == "unchanged" for item in items)
        conflict_count = sum(item["state"] == "conflict" for item in items)
        invalid_count = sum(item["state"] == "invalid" for item in items)
        can_import = bool(items) and not errors and all(
            item["state"] in {"copy", "unchanged"} for item in items
        )
        status_value = (
            "empty" if not items else "ready" if can_import else "blocked"
        )
        if not items:
            errors.append(self._error("no_runs", None, "所选目录中没有可识别的运行"))

        preview_id = secrets.token_urlsafe(24)
        backend_info = self._backend_info()
        response: dict[str, Any] = {
            "schema_version": 1,
            "preview_id": preview_id,
            "status": status_value,
            "can_import": can_import,
            "target_workspace": {"name": self.workspace_root.name},
            "query": backend_info,
            "summary": {
                "repository_count": len({_item_repository_dir(item) for item in valid_identities}),
                "run_count": len(valid_identities),
                "file_count": len(all_files),
                "byte_count": sum(item.size_bytes for item in all_files),
                "copy_count": copy_count,
                "unchanged_count": unchanged_count,
                "conflict_count": conflict_count,
                "invalid_count": invalid_count,
            },
            "items": items,
            "errors": errors,
        }
        stored = _StoredPreview(
            public=response,
            source_root=source,
            runs=tuple(prepared),
            expires_at=self._monotonic() + self._ttl_seconds,
        )
        with self._lock:
            self._purge_expired_unlocked()
            self._previews[preview_id] = stored
        return response

    def commit(
        self,
        preview_id: str,
        *,
        cancel_check: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        """Recheck sources and targets, then atomically add the whole import batch."""

        stored = self._take_preview(preview_id)
        if not stored.public["can_import"]:
            states = {item["state"] for item in stored.public["items"]}
            code = "identity_conflict" if "conflict" in states else "preview_not_importable"
            raise CuratedImportError(
                code, "预览批次未通过校验", status_code=409
            )
        cancellation = cancel_check or (lambda: False)
        self._ensure_target_runtime_safe()
        try:
            store = JobStore(
                self.workspace_root / "data" / "runtime" / "jobs",
                workspace_root=self.workspace_root,
            )
        except JobStoreError as exc:
            raise CuratedImportError(
                "target_changed", "目标工作区目录不安全", status_code=409
            ) from exc
        moved: list[Path] = []
        stage_root: Path | None = None
        manifest_path = self.workspace_root / "data" / "runtime" / "curated-imports.json"
        previous_manifest: dict[str, Any] = {
            "schema_version": _MANIFEST_SCHEMA_VERSION,
            "imports": [],
        }
        manifest_written = False

        try:
            with store.workspace_operation_lock():
                try:
                    self._ensure_target_runtime_safe()
                    recovery_marker = self.workspace_root / "data" / "runtime" / _RECOVERY_MARKER
                    if recovery_marker.exists():
                        raise CuratedImportError(
                            "workspace_unavailable", "工作区需要检查，暂不能导入", status_code=503
                        )
                    self._ensure_workspace_idle(store)
                    previous_manifest = self._read_manifest_bytes(manifest_path)
                    self._recheck_source(stored)
                    self._recheck_targets(stored)
                    if cancellation():
                        raise CuratedImportError(
                            "cancelled", "导入已取消", status_code=409
                        )

                    self._ensure_curated_root()
                    stage_root = self.curated_root.parent / (
                        f".curated-import-{secrets.token_hex(12)}.tmp"
                    )
                    stage_root.mkdir()
                    imported_at = self._timestamp()
                    for item in stored.runs:
                        if item.public["state"] != "copy":
                            continue
                        if cancellation():
                            raise CuratedImportError(
                                "cancelled", "导入已取消", status_code=409
                            )
                        repo = item.public["repo"]
                        run_id = item.public["source_run_id"]
                        repo_dir = _item_repository_dir(item.public)
                        run_stage = stage_root / repo_dir / run_id
                        run_stage.mkdir(parents=True)
                        for source_file in item.source_files:
                            self._ensure_source_path_safe(source_file.path, stored.source_root)
                            try:
                                payload, _ = _read_source_file(source_file.path)
                            except (OSError, _OversizedCuratedFile) as exc:
                                raise CuratedImportError(
                                    "source_changed", "来源文件在预览后发生变化", status_code=409
                                ) from exc
                            if hashlib.sha256(payload).hexdigest() != source_file.sha256:
                                raise CuratedImportError(
                                    "source_changed", "来源文件在复制期间发生变化", status_code=409
                                )
                            target = run_stage / source_file.name
                            with target.open("xb") as handle:
                                handle.write(payload)

                    self._recheck_source(stored)
                    if cancellation():
                        raise CuratedImportError(
                            "cancelled", "导入已取消", status_code=409
                        )

                    for item in stored.runs:
                        if item.public["state"] != "copy":
                            continue
                        if cancellation():
                            raise CuratedImportError(
                                "cancelled", "导入已取消", status_code=409
                            )
                        repo_dir = _item_repository_dir(item.public)
                        run_id = item.public["source_run_id"]
                        staged = stage_root / repo_dir / run_id
                        destination = self.curated_root / repo_dir / run_id
                        self._ensure_target_parent_safe(destination.parent)
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        if destination.exists() or _is_link_or_junction(destination):
                            raise CuratedImportError(
                                "target_changed", "目标工作区在预览后发生变化", status_code=409
                            )
                        staged.replace(destination)
                        moved.append(destination)

                    manifest = self._updated_manifest(
                        previous_manifest,
                        stored,
                        imported_at=imported_at,
                    )
                    self._write_manifest(manifest_path, manifest)
                    manifest_written = True
                    self._recheck_source(stored)
                    shutil.rmtree(stage_root)
                    stage_root = None
                    return self._import_response(stored, imported_at)
                except BaseException as exc:
                    rollback_failed = self._rollback_import(
                        moved,
                        stage_root,
                        manifest_path,
                        previous_manifest,
                        manifest_written,
                    )
                    stage_root = None
                    if rollback_failed:
                        raise CuratedImportError(
                            "rollback_incomplete",
                            "导入失败且清理未完成，工作区需要检查",
                            status_code=503,
                        ) from exc
                    if isinstance(exc, CuratedImportError):
                        if exc.code == "workspace_busy":
                            self._restore_preview(preview_id, stored)
                        raise
                    if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                        raise
                    raise CuratedImportError(
                        "import_failed", "导入失败，已清除本次新增结果", status_code=503
                    ) from exc
        except CuratedImportError:
            raise
        except JobStoreError as exc:
            raise CuratedImportError(
                "target_changed", "目标工作区目录不安全", status_code=409
            ) from exc
        except (OSError, BlockingIOError) as exc:
            raise CuratedImportError(
                "workspace_busy", "工作区正在执行其他操作，请稍后重试", status_code=409
            ) from exc

    def _scan_source(
        self,
        source: Path,
        errors: list[dict[str, str | None]],
    ) -> list[_PreparedRun]:
        runs: list[_PreparedRun] = []
        try:
            repository_entries = sorted(source.iterdir(), key=lambda entry: entry.name)
        except OSError as exc:
            raise CuratedImportError(
                "invalid_source", "所选目录不可读取", status_code=422
            ) from exc
        for repository_dir in repository_entries:
            if _is_link_or_junction(repository_dir):
                errors.append(self._error("unsafe_entry", None, "已忽略不安全的目录项"))
                continue
            match = _REPOSITORY_DIR.fullmatch(repository_dir.name)
            platform_dir = REPOSITORY_ID_PATTERN.fullmatch(repository_dir.name) is not None
            if not repository_dir.is_dir() or (match is None and not platform_dir):
                continue
            if not _contained_without_reparse(repository_dir, source):
                errors.append(self._error("unsafe_entry", None, "已忽略不安全的目录项"))
                continue
            if match is not None and any(part in {".", ".."} or ".." in part for part in match.groups()):
                errors.append(self._error("invalid_identity", None, "来源包含无效仓库身份"))
                continue
            repo = f"{match.group(1)}/{match.group(2)}" if match else None
            try:
                run_entries = sorted(repository_dir.iterdir(), key=lambda entry: entry.name)
            except OSError:
                errors.append(self._error("unreadable_directory", None, "来源目录不可读取"))
                continue
            for run_dir in run_entries:
                if _is_link_or_junction(run_dir):
                    errors.append(self._error("unsafe_entry", None, "已忽略不安全的目录项"))
                    continue
                if not run_dir.is_dir():
                    continue
                if is_metrics_staging_name(run_dir.name):
                    continue
                if not _contained_without_reparse(run_dir, source):
                    errors.append(self._error("unsafe_entry", None, "已忽略不安全的目录项"))
                    continue
                if _SAFE_RUN_ID.fullmatch(run_dir.name) is None or run_dir.name in {".", ".."} or ".." in run_dir.name:
                    errors.append(self._error("invalid_identity", None, "来源包含无效运行身份"))
                    continue
                runs.append(self._prepare_run(source, repository_dir, run_dir, repo, errors))
        return runs

    def _prepare_run(
        self,
        source: Path,
        repository_dir: Path,
        run_dir: Path,
        repo: str,
        errors: list[dict[str, str | None]],
    ) -> _PreparedRun:
        files: list[_SourceFile] = []
        contents: dict[str, bytes] = {}
        missing = []
        for name in (*_REQUIRED_FILES, *_OPTIONAL_FILES):
            path = run_dir / name
            if not path.exists() and not path.is_symlink():
                if name in _REQUIRED_FILES or name == "health-calibrated.json":
                    missing.append(name)
                continue
            if _is_link_or_junction(path) or not path.is_file() or not _contained_without_reparse(path, source):
                errors.append(self._error("unsafe_file", _relative_file(repository_dir.name, run_dir.name, name), "来源文件不可安全读取"))
                return _PreparedRun(
                    self._invalid_item(repo, run_dir.name, missing, []), tuple(files), None
                )
            try:
                data, fingerprint = _read_source_file(path)
            except _OversizedCuratedFile:
                errors.append(self._error("file_too_large", _relative_file(repository_dir.name, run_dir.name, name), "来源聚合文件超过16MiB限制"))
                return _PreparedRun(
                    self._invalid_item(repo, run_dir.name, missing, files), tuple(files), None
                )
            except OSError:
                errors.append(self._error("unreadable_file", _relative_file(repository_dir.name, run_dir.name, name), "来源文件不可读取"))
                return _PreparedRun(
                    self._invalid_item(repo, run_dir.name, missing, []), tuple(files), None
                )
            relative_path = _relative_file(repository_dir.name, run_dir.name, name)
            files.append(
                _SourceFile(
                    path=path,
                    relative_path=relative_path,
                    name=name,
                    size_bytes=len(data),
                    sha256=hashlib.sha256(data).hexdigest(),
                    fingerprint=fingerprint,
                )
            )
            contents[name] = data

        item = self._invalid_item(repo, run_dir.name, missing, files)
        required_missing = [name for name in missing if name in _REQUIRED_FILES]
        if required_missing:
            errors.append(self._error("missing_required_file", _relative_file(repository_dir.name, run_dir.name, required_missing[0]), "运行缺少必需文件"))
            return _PreparedRun(item, tuple(files), None)

        try:
            by_name = contents
            summary, metrics = _validate_metrics_run(
                by_name["summary.json"],
                by_name["metrics.jsonl"],
                expected_repo=repo,
                expected_run_id=run_dir.name,
                expected_repository_dir=repository_dir.name,
            )
            baseline = _parse_object(by_name["health.json"], "health.json")
            _validate_health_document(baseline, summary, metrics, "baseline-v1")
            models = ["baseline-v1"]
            if "health-calibrated.json" in by_name:
                calibrated = _parse_object(by_name["health-calibrated.json"], "health-calibrated.json")
                _validate_health_document(calibrated, summary, metrics, "calibrated-v1")
                models.append("calibrated-v1")
            if _CANDIDATE_FILE in by_name:
                candidate = _parse_object(by_name[_CANDIDATE_FILE], _CANDIDATE_FILE)
                _validate_health_document(candidate, summary, metrics, "candidate-v1")
                models.append("candidate-v1")
            if "contributor-structure.json" in by_name:
                # The optional extension has its own strict whitelist; it is
                # never validated by ignoring extra fields.
                from project_health.analytics.contributor_extensions import (
                    validate_contributor_extensions,
                )

                structure = _parse_object(
                    by_name["contributor-structure.json"], "contributor-structure.json"
                )
                validate_contributor_extensions(
                    structure, summary=summary, metric_rows=metrics
                )
            _validate_active_days(by_name, summary, metrics)
            periods = [row["period"] for row in metrics]
            if summary["schema_version"] == 2:
                item.update(schema_version=2, repository_identity=summary["repository_identity"])
            item.update(
                {
                    "repo": summary["repo"],
                    "source_run_id": summary["source_run_id"],
                    "period_start": periods[0] if periods else None,
                    "period_end": periods[-1] if periods else None,
                    "period_count": len(periods),
                    "models": models,
                    "state": "copy",
                }
            )
        except Exception as exc:
            from project_health.analytics.health import HealthError

            if not isinstance(
                exc,
                (
                    UnicodeDecodeError,
                    ValueError,
                    TypeError,
                    KeyError,
                    OverflowError,
                    curated.CuratedDataError,
                    HealthError,
                ),
            ):
                raise
            errors.append(self._error("invalid_curated_run", _relative_file(repository_dir.name, run_dir.name, "summary.json"), "运行文件未通过curated契约校验"))
            item["state"] = "invalid"
            return _PreparedRun(item, tuple(files), None)

        return _PreparedRun(item, tuple(files), None)

    @staticmethod
    def _invalid_item(
        repo: str | None,
        run_id: str | None,
        missing: list[str],
        files: list[_SourceFile],
    ) -> dict[str, Any]:
        return {
            "repo": repo,
            "source_run_id": run_id,
            "period_start": None,
            "period_end": None,
            "period_count": None,
            "models": [],
            "missing_files": list(missing),
            "state": "invalid",
            "files": [
                {
                    "relative_path": entry.relative_path,
                    "size_bytes": entry.size_bytes,
                    "sha256": entry.sha256,
                }
                for entry in files
            ],
        }

    def _target_fingerprints(self, item: Mapping[str, Any]) -> dict[str, str] | None:
        repository_dir = self.curated_root / _item_repository_dir(item)
        target = repository_dir / item["source_run_id"]
        if (
            not _contained_without_reparse(target, self.workspace_root)
            or _is_link_or_junction(target)
        ):
            return {"__unsafe__": ""}
        if not target.exists():
            return None
        if not target.is_dir():
            return {"__unsafe__": ""}
        result: dict[str, str] = {}
        try:
            entries = list(target.iterdir())
        except OSError:
            return {"__unsafe__": ""}
        for entry in entries:
            if _is_link_or_junction(entry) or not entry.is_file() or entry.name not in _IMPORT_SUPPORTED_FILES:
                return {"__unsafe__": ""}
            try:
                data, _ = _read_source_file(entry)
            except (OSError, _OversizedCuratedFile):
                return {"__unsafe__": ""}
            result[entry.name] = hashlib.sha256(data).hexdigest()
        return result

    @staticmethod
    def _matches_source(files: tuple[_SourceFile, ...], target: dict[str, str]) -> bool:
        source = {entry.name: entry.sha256 for entry in files}
        return target != {"__unsafe__": ""} and source == target

    def _ensure_workspace_idle(self, store: JobStore) -> None:
        try:
            records = store.list()
        except Exception as exc:
            raise CuratedImportError(
                "workspace_unavailable", "工作区任务状态不可读取", status_code=503
            ) from exc
        if any(record.status in {"queued", "running"} for record in records):
            raise CuratedImportError(
                "workspace_busy", "存在排队或运行中的任务，请稍后重试", status_code=409
            )

    def _recheck_source(self, stored: _StoredPreview) -> None:
        for run in stored.runs:
            for entry in run.source_files:
                try:
                    self._ensure_source_path_safe(entry.path, stored.source_root)
                    data, fingerprint = _read_source_file(entry.path)
                except (OSError, _OversizedCuratedFile) as exc:
                    raise CuratedImportError(
                        "source_changed", "来源文件在预览后发生变化", status_code=409
                    ) from exc
                if (
                    fingerprint != entry.fingerprint
                    or hashlib.sha256(data).hexdigest() != entry.sha256
                ):
                    raise CuratedImportError(
                        "source_changed", "来源文件在预览后发生变化", status_code=409
                    )

    @staticmethod
    def _ensure_source_path_safe(path: Path, source_root: Path) -> None:
        if not _contained_without_reparse(path, source_root):
            raise OSError("source path left selected directory")

    def _recheck_targets(self, stored: _StoredPreview) -> None:
        if _is_link_or_junction(self.curated_root):
            raise CuratedImportError(
                "target_changed", "目标工作区在预览后发生变化", status_code=409
            )
        for item in stored.runs:
            if item.public["state"] == "invalid":
                continue
            current = self._target_fingerprints(item.public)
            if current != item.target_fingerprints:
                raise CuratedImportError(
                    "target_changed", "目标工作区在预览后发生变化", status_code=409
                )

    def _ensure_curated_root(self) -> None:
        validate_workspace_paths(self.workspace_root)
        self.curated_root.mkdir(parents=True, exist_ok=True)

    def _ensure_target_runtime_safe(self) -> None:
        validate_workspace_paths(self.workspace_root)

    def _take_preview(self, preview_id: str) -> _StoredPreview:
        with self._lock:
            self._purge_expired_unlocked()
            stored = self._previews.pop(preview_id, None)
        if stored is None:
            raise CuratedImportError(
                "preview_not_found", "预览已过期或不存在", status_code=404
            )
        return stored

    def _restore_preview(self, preview_id: str, stored: _StoredPreview) -> None:
        if stored.expires_at <= self._monotonic():
            return
        with self._lock:
            self._previews[preview_id] = stored

    def discard(self, preview_id: str) -> None:
        with self._lock:
            self._previews.pop(preview_id, None)

    def _purge_expired_unlocked(self) -> None:
        now = self._monotonic()
        for preview_id in [
            key for key, preview in self._previews.items() if preview.expires_at <= now
        ]:
            self._previews.pop(preview_id, None)

    def _updated_manifest(
        self,
        previous: dict[str, Any],
        stored: _StoredPreview,
        *,
        imported_at: str,
    ) -> dict[str, Any]:
        marker = _source_marker(stored.runs)
        identities = [
            {
                "repo": run.public["repo"],
                "source_run_id": run.public["source_run_id"],
                **({"repository_identity": run.public["repository_identity"]} if "repository_identity" in run.public else {}),
            }
            for run in stored.runs
        ]
        files = [
            {
                "source_relative_path": file.relative_path,
                "sha256": file.sha256,
            }
            for run in stored.runs
            for file in run.source_files
        ]
        imports = list(previous.get("imports", []))
        if not any(item.get("source_marker") == marker for item in imports):
            imports.append(
                {
                    "source_marker": marker,
                    "imported_at": imported_at,
                    "run_count": len(identities),
                    "identities": identities,
                    "files": files,
                }
            )
        return {"schema_version": _MANIFEST_SCHEMA_VERSION, "imports": imports}

    def _read_manifest_bytes(self, path: Path) -> dict[str, Any]:
        if not _contained_without_reparse(path, self.workspace_root):
            raise CuratedImportError(
                "workspace_unavailable", "导入来源记录不可读取", status_code=503
            )
        if not path.exists():
            return {"schema_version": _MANIFEST_SCHEMA_VERSION, "imports": []}
        try:
            info = path.lstat()
            if _is_link_or_junction(path) or not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_MANIFEST_BYTES:
                raise OSError("manifest file is unsafe or too large")
            payload = path.read_bytes()
            value = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_object)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise CuratedImportError(
                "workspace_unavailable", "导入来源记录不可读取", status_code=503
            ) from exc
        if not isinstance(value, dict) or set(value) != {"schema_version", "imports"} or value.get("schema_version") != _MANIFEST_SCHEMA_VERSION or not isinstance(value.get("imports"), list):
            raise CuratedImportError(
                "workspace_unavailable", "导入来源记录不可读取", status_code=503
            )
        for item in value["imports"]:
            if (
                not isinstance(item, dict)
                or set(item) != {"source_marker", "imported_at", "run_count", "identities", "files"}
                or not isinstance(item.get("source_marker"), str)
                or not isinstance(item.get("imported_at"), str)
                or not isinstance(item.get("identities"), list)
                or not isinstance(item.get("files"), list)
            ):
                raise CuratedImportError(
                    "workspace_unavailable", "导入来源记录不可读取", status_code=503
                )
            if (
                re.fullmatch(r"[0-9a-f]{64}", item["source_marker"]) is None
                or item["imported_at"] != _normalized_timestamp(item["imported_at"])
                or isinstance(item.get("run_count"), bool)
                or not isinstance(item.get("run_count"), int)
                or item["run_count"] != len(item["identities"])
            ):
                raise CuratedImportError(
                    "workspace_unavailable", "导入来源记录不可读取", status_code=503
                )
            identities: set[tuple[str, str]] = set()
            for identity in item["identities"]:
                if (
                    not isinstance(identity, dict)
                    or set(identity) not in ({"repo", "source_run_id"}, {"repo", "source_run_id", "repository_identity"})
                    or not isinstance(identity.get("repo"), str)
                    or not isinstance(identity.get("source_run_id"), str)
                    or ("repository_identity" not in identity and _REPOSITORY_DIR.fullmatch(identity["repo"].replace("/", "__", 1)) is None)
                    or _SAFE_RUN_ID.fullmatch(identity["source_run_id"]) is None
                    or ".." in identity["source_run_id"]
                ):
                    raise CuratedImportError(
                        "workspace_unavailable", "导入来源记录不可读取", status_code=503
                    )
                if "repository_identity" in identity:
                    try:
                        validated_identity = validate_repository_identity(identity["repository_identity"])
                        if identity["repo"] != validated_identity["path"]:
                            raise ValueError("import path mismatch")
                    except ValueError as exc:
                        raise CuratedImportError("workspace_unavailable", "导入来源身份无效", status_code=503) from exc
                identities.add((_item_repository_dir(identity), identity["source_run_id"]))
            if len(identities) != len(item["identities"]):
                raise CuratedImportError(
                    "workspace_unavailable", "导入来源记录不可读取", status_code=503
                )
            for file in item["files"]:
                if (
                    not isinstance(file, dict)
                    or set(file) != {"source_relative_path", "sha256"}
                    or not isinstance(file.get("source_relative_path"), str)
                    or not isinstance(file.get("sha256"), str)
                    or re.fullmatch(r"[0-9a-f]{64}", file["sha256"]) is None
                    or not _valid_curated_relative_path(file["source_relative_path"])
                ):
                    raise CuratedImportError(
                        "workspace_unavailable", "导入来源记录不可读取", status_code=503
                    )
        return value

    def _write_manifest(self, path: Path, manifest: dict[str, Any]) -> None:
        if not _contained_without_reparse(path.parent, self.workspace_root) or _is_link_or_junction(path):
            raise CuratedImportError(
                "import_failed", "导入来源记录无法保存", status_code=503
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
        try:
            with temporary.open("x", encoding="utf-8", newline="\n") as handle:
                json.dump(manifest, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.write("\n")
            temporary.replace(path)
        except OSError as exc:
            temporary.unlink(missing_ok=True)
            raise CuratedImportError(
                "import_failed", "导入来源记录无法保存", status_code=503
            ) from exc

    def _rollback_import(
        self,
        moved: list[Path],
        stage_root: Path | None,
        manifest_path: Path,
        previous_manifest: dict[str, Any],
        manifest_written: bool,
    ) -> bool:
        failures: list[str] = []
        for destination in reversed(moved):
            relative = destination.relative_to(self.curated_root).as_posix()
            try:
                if _is_link_or_junction(destination):
                    failures.append(relative)
                    continue
                if destination.exists():
                    shutil.rmtree(destination)
                    if destination.exists():
                        failures.append(relative)
            except OSError:
                failures.append(relative)
            parent = destination.parent
            try:
                parent.rmdir()
            except OSError:
                pass
        if manifest_written:
            try:
                if previous_manifest.get("imports"):
                    self._write_manifest(manifest_path, previous_manifest)
                else:
                    manifest_path.unlink(missing_ok=True)
                    if manifest_path.exists() or _is_link_or_junction(manifest_path):
                        failures.append("data/runtime/curated-imports.json")
            except OSError:
                failures.append("data/runtime/curated-imports.json")
            except CuratedImportError:
                failures.append("data/runtime/curated-imports.json")
        if stage_root is not None:
            try:
                if _is_link_or_junction(stage_root) or not _contained_without_reparse(
                    stage_root, self.workspace_root
                ):
                    failures.append(stage_root.name)
                elif stage_root.exists():
                    shutil.rmtree(stage_root)
                    if stage_root.exists():
                        failures.append(stage_root.name)
            except OSError:
                failures.append(stage_root.name)
        if failures:
            self._write_recovery_marker(failures)
        return bool(failures)

    def _write_recovery_marker(self, paths: list[str]) -> None:
        marker = self.workspace_root / "data" / "runtime" / _RECOVERY_MARKER
        payload = {
            "schema_version": 1,
            "created_at": self._timestamp(),
            "code": "rollback_incomplete",
            "remaining_relative_paths": sorted(set(paths)),
        }
        try:
            if not _contained_without_reparse(marker.parent, self.workspace_root):
                return
            marker.parent.mkdir(parents=True, exist_ok=True)
            if (
                not _contained_without_reparse(marker.parent, self.workspace_root)
                or _is_link_or_junction(marker.parent)
                or _is_link_or_junction(marker)
            ):
                return
            temporary = marker.with_name(f".{marker.name}.{secrets.token_hex(8)}.tmp")
            with temporary.open("x", encoding="utf-8", newline="\n") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            temporary.replace(marker)
        except OSError:
            return

    def _ensure_target_parent_safe(self, path: Path) -> None:
        if not _contained_without_reparse(path, self.workspace_root):
            raise CuratedImportError(
                "target_changed", "目标工作区目录不安全", status_code=409
            )

    def _import_response(self, stored: _StoredPreview, imported_at: str) -> dict[str, Any]:
        imported = [run for run in stored.runs if run.public["state"] == "copy"]
        unchanged = [run for run in stored.runs if run.public["state"] == "unchanged"]
        files = [file for run in stored.runs for file in run.source_files]
        backend_info = self._backend_info()
        return {
            "schema_version": 1,
            "status": "imported" if imported else "unchanged",
            "target_workspace": {"name": self.workspace_root.name},
            "query": {
                "backend": backend_info["backend"],
                "imports_visible": backend_info["imports_visible"],
                "message": backend_info["message"],
            },
            "summary": {
                "imported_run_count": len(imported),
                "unchanged_run_count": len(unchanged),
                "file_count": len(files),
                "byte_count": sum(file.size_bytes for file in files),
            },
            "items": [
                {
                    "repo": run.public["repo"],
                    "source_run_id": run.public["source_run_id"],
                    **({"schema_version": 2, "repository_identity": run.public["repository_identity"]} if "repository_identity" in run.public else {}),
                    "state": "imported" if run.public["state"] == "copy" else "unchanged",
                    "period_start": run.public["period_start"],
                    "period_end": run.public["period_end"],
                    "period_count": run.public["period_count"],
                    "models": list(run.public["models"]),
                }
                for run in (*imported, *unchanged)
            ],
            "imported_at": imported_at,
        }

    def workspace_status(
        self,
        runs: list[dict[str, Any]],
        *,
        job_store: JobStore | None = None,
        runner_worker_active: bool = False,
    ) -> dict[str, Any]:
        backend_info = self._backend_info()
        months: list[str] = []
        monthly_rows = 0
        for run in runs:
            count = run.get("period_count")
            if isinstance(count, int) and not isinstance(count, bool):
                monthly_rows += max(0, count)
            start = _month_from_timestamp(run.get("period_start"))
            end_exclusive = _month_from_timestamp(run.get("period_end"))
            if start:
                months.append(start)
            if end_exclusive:
                months.append(_previous_month(end_exclusive))
        manifest_path = self.workspace_root / "data" / "runtime" / "curated-imports.json"
        provenance = "not_recorded"
        last_import_at = None
        source_marker = None
        imported_run_count = 0
        recovery_marker = manifest_path.with_name(_RECOVERY_MARKER)
        try:
            manifest = self._read_manifest_bytes(manifest_path)
            imports = manifest["imports"]
            if imports:
                provenance = "known"
                latest = imports[-1]
                last_import_at = latest["imported_at"]
                source_marker = latest["source_marker"]
                identities = {
                    (_item_repository_dir(item), item.get("source_run_id"))
                    for record in imports
                    for item in record.get("identities", [])
                    if isinstance(item, dict)
                }
                imported_run_count = len(identities)
        except CuratedImportError:
            provenance = "unavailable"
        if _is_link_or_junction(recovery_marker) or recovery_marker.exists():
            provenance = "unavailable"
        try:
            if job_store is None:
                raise RuntimeError("job store is unavailable")
            jobs = job_store.list()
            queued = sum(record.status == "queued" for record in jobs)
            running = sum(record.status == "running" for record in jobs)
            jobs_available = True
        except Exception:
            queued = running = 0
            jobs_available = False
        operation_available = False
        operation_lock = None
        if job_store is not None:
            try:
                operation_lock = job_store.workspace_operation_lock(blocking=False)
                operation_lock.acquire()
                operation_available = True
            except Exception:
                operation_available = False
            finally:
                if operation_lock is not None:
                    operation_lock.release()
        return {
            "schema_version": 1,
            "workspace": {
                "name": self.workspace_root.name,
                "root_kind": "local",
                "id": "workspace-" + hashlib.sha256(
                    ("v1\n" + os.path.normcase(str(self.workspace_root.resolve()))
                     + "\n" + str(backend_info["backend"])).encode("utf-8")
                ).hexdigest(),
            },
            "query": backend_info,
            "runs": {
                "state": "available" if runs else "empty",
                "count": len(runs),
                "monthly_rows": monthly_rows,
                "start_month": min(months) if months else None,
                "end_month": max(months) if months else None,
            },
            "import": {
                "provenance": provenance,
                "last_import_at": last_import_at,
                "source_marker": source_marker,
                "imported_run_count": imported_run_count,
            },
            "jobs": {
                "queued": queued,
                "running": running,
                "runner_worker_active": runner_worker_active,
                "can_import": (
                    jobs_available
                    and operation_available
                    and queued == 0
                    and running == 0
                    and not recovery_marker.exists()
                ),
            },
        }

    def _backend_info(self) -> dict[str, Any]:
        try:
            backend = self._query_backend()
        except Exception:
            raise CuratedImportError(
                "workspace_unavailable", "当前数据源不可用", status_code=503
            ) from None
        if backend not in {"files", "mysql"}:
            raise CuratedImportError(
                "workspace_unavailable", "当前数据源不可用", status_code=503
            )
        mysql = backend == "mysql"
        return {
            "backend": backend,
            "source_label": "MySQL" if mysql else "本地文件",
            "imports_visible": not mysql,
            "message": "本地文件导入不会写入 MySQL" if mysql else None,
        }

    def _timestamp(self) -> str:
        return self._now().astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

    @staticmethod
    def _error(code: str, relative_path: str | None, message: str) -> dict[str, str | None]:
        return {"code": code, "relative_path": relative_path, "message": message}

    @staticmethod
    def _monotonic() -> float:
        import time

        return time.monotonic()


def _validate_active_days(contents, summary, rows):
    if _ACTIVE_DAYS_FILE in contents:
        from project_health.analytics.active_development_days import validate_active_days

        validate_active_days(
            contents[_ACTIVE_DAYS_FILE], contents["summary.json"],
            contents["metrics.jsonl"], summary, rows,
        )


def _validate_metrics_run(
    summary_bytes: bytes,
    metrics_bytes: bytes,
    *,
    expected_repo: str | None,
    expected_run_id: str,
    expected_repository_dir: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    summary = _parse_object(summary_bytes, "summary.json")
    required = (_SUMMARY_SOURCE_FIELDS | {"repository_identity"}) if summary.get("schema_version") == 2 else (
        _SUMMARY_SOURCE_FIELDS if "source" in summary else _SUMMARY_FIELDS
    )
    optional = {"release_timing", "commit_activity"}
    if summary.get("schema_version") == 1:
        optional.update({"issue_maintenance", "pr_merge_history"})
    _require_keys(summary, required | (summary.keys() & optional))
    _require_keys(summary["totals"], _SUMMARY_TOTAL_FIELDS)
    _require_keys(summary["snapshot"], _SUMMARY_SNAPSHOT_FIELDS)
    curated._validate_summary(
        summary,
        expected_repo=expected_repo,
        expected_run_id=expected_run_id,
        expected_repository_dir=expected_repository_dir,
    )
    curated._parse_timestamp(summary["generated_at"], "generated_at")
    snapshot = summary["snapshot"]
    for key in ("contributor_count", "contribution_total"):
        value = snapshot[key]
        if value is None and summary.get("schema_version") == 2:
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("summary snapshot invalid")
    if snapshot["collected_at"] is not None:
        curated._parse_timestamp(snapshot["collected_at"], "snapshot collected_at")

    rows: list[dict[str, Any]] = []
    text = metrics_bytes.decode("utf-8")
    for index, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            raise ValueError("metrics line invalid")
        row = _parse_object(line.encode("utf-8"), "metrics.jsonl")
        _require_keys(row, _METRIC_FIELDS | {"repository_id"} if summary.get("schema_version") == 2 else _METRIC_FIELDS)
        curated._validate_metric_row(row, summary, index)
        rows.append(row)
    if summary["period_count"] != len(rows):
        raise ValueError("metrics count mismatch")
    if not rows:
        if summary["period_start"] is not None or summary["period_end"] is not None:
            raise ValueError("empty metrics range mismatch")
    else:
        if curated._parse_timestamp(summary["period_start"], "summary period_start") != curated._parse_timestamp(rows[0]["period_start"], "period_start"):
            raise ValueError("metrics start mismatch")
        if curated._parse_timestamp(summary["period_end"], "summary period_end") != curated._parse_timestamp(rows[-1]["period_end"], "period_end"):
            raise ValueError("metrics end mismatch")
        for previous, current in zip(rows, rows[1:]):
            if previous["period_end"] != current["period_start"]:
                raise ValueError("metrics periods mismatch")
    if "issue_maintenance" in summary:
        from project_health.analytics.issue_maintenance import validate_issue_maintenance

        validate_issue_maintenance(summary, rows)
    if "pr_merge_history" in summary:
        from project_health.analytics.pr_merge_history import validate_pr_merge_summary

        validate_pr_merge_summary(summary, rows)
    if "commit_activity" in summary:
        from project_health.analytics.commit_activity import validate_commit_activity

        validate_commit_activity(summary, rows)
    return summary, rows


def _validate_health_document(
    health: dict[str, Any],
    summary: Mapping[str, Any],
    rows: list[dict[str, Any]],
    model_name: str,
) -> None:
    if model_name == "candidate-v1":
        from project_health.analytics.candidate_health import validate_candidate_document

        validate_candidate_document(health, summary, rows)
        return
    required = _HEALTH_FIELDS
    if summary.get("schema_version") == 2:
        required = required | {"repository_identity", "source"}
    elif "commit_time_basis" in (summary.get("source") or {}):
        required = required | {"source"}
    _require_keys(health, required)
    if "source" in required and health["source"] != summary["source"]:
        raise ValueError("health source does not match summary")
    model = health["model"]
    if not isinstance(model, Mapping) or set(model) not in {
        _MODEL_FIELDS,
        _MODEL_FIELDS - {"active_contributor_cap"},
    }:
        raise ValueError("health model fields are invalid")
    _require_keys(model["component_weights"], _COMPONENT_FIELDS)
    _require_keys(model["activity_caps"], frozenset(curated._COUNT_FIELDS[:0]) | {
        "commit_count", "issue_opened_count", "pr_opened_count", "release_count"
    })
    _require_keys(model["level_thresholds"], frozenset({"healthy", "stable", "warning"}))
    if health["repo"] != summary["repo"] or health["source_run_id"] != summary["source_run_id"]:
        raise ValueError("health identity mismatch")
    if model["name"] != model_name:
        raise ValueError("health model mismatch")
    if model["score_range"] != [0, 100]:
        raise ValueError("health score range invalid")
    curated._parse_timestamp(health["generated_at"], "health generated_at")
    for name in ("baseline-v1", "calibrated-v1"):
        if name == model_name:
            from project_health.analytics.health import HealthModelConfig

            HealthModelConfig.from_mapping(
                name,
                model,
                allow_legacy_active_cap=True,
            )
    curated._validate_health(health, summary, rows, model_name)
    if isinstance(health["scored_period_count"], bool) or not isinstance(health["scored_period_count"], int):
        raise ValueError("health scored_period_count invalid")
    _validate_optional_score(health["overall_score"])
    _validate_optional_score(health["latest_score"])
    _require_keys(health["trend"], _HEALTH_TREND_FIELDS)
    for period in health["periods"]:
        _require_keys(period, _HEALTH_PERIOD_FIELDS)
        _require_keys(period["components"], _COMPONENT_FIELDS)
        _validate_optional_score(period["score"])
        _validate_optional_score(period["score_change"])
        if not isinstance(period["drivers"], list):
            raise ValueError("health drivers invalid")
        for driver in period["drivers"]:
            _require_keys(driver, _DRIVER_FIELDS)


def _validate_optional_score(value: Any) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError("health score invalid")


def _parse_object(payload: bytes, label: str) -> dict[str, Any]:
    value = json.loads(
        payload.decode("utf-8"),
        object_pairs_hook=_unique_object,
        parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid number")),
    )
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    return value


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _require_keys(value: Any, expected: frozenset[str]) -> None:
    if not isinstance(value, Mapping) or set(value) != expected:
        raise ValueError("curated object fields are invalid")


def _read_source_file(path: Path) -> tuple[bytes, tuple[int, int, int, int]]:
    before = path.lstat()
    if _is_link_or_junction(path) or not stat.S_ISREG(before.st_mode):
        raise OSError("source is not a regular file")
    if before.st_size > _MAX_CURATED_FILE_BYTES:
        raise _OversizedCuratedFile("curated file exceeds the size limit")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags)
    try:
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode) or _fingerprint(opened) != _fingerprint(before):
            raise OSError("source changed during open")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            payload = handle.read(_MAX_CURATED_FILE_BYTES + 1)
        after = os.fstat(descriptor)
        if len(payload) > _MAX_CURATED_FILE_BYTES or after.st_size > _MAX_CURATED_FILE_BYTES:
            raise _OversizedCuratedFile("curated file exceeds the size limit")
        if _fingerprint(after) != _fingerprint(opened) or len(payload) != after.st_size:
            raise OSError("source changed during read")
        return payload, _fingerprint(after)
    finally:
        os.close(descriptor)


def _fingerprint(info: os.stat_result) -> tuple[int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _is_link_or_junction(path: Path) -> bool:
    try:
        if path.is_symlink():
            return True
        is_junction = getattr(path, "is_junction", None)
        if callable(is_junction) and is_junction():
            return True
        attributes = getattr(path.lstat(), "st_file_attributes", 0)
        return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))
    except OSError:
        return False


def _contained_without_reparse(path: Path, root: Path) -> bool:
    try:
        root = root.resolve(strict=False)
        candidate = Path(path)
        current = candidate
        while current != root and current != current.parent:
            if _is_link_or_junction(current):
                return False
            current = current.parent
        if current != root:
            return False
        candidate.resolve(strict=False).relative_to(root)
        return True
    except (OSError, RuntimeError, ValueError):
        return False


def validate_workspace_paths(workspace_root: Path) -> None:
    """Reject reparse points in the local data/import/job storage chain."""

    try:
        validate_workspace_storage_paths(workspace_root)
    except JobStoreError as exc:
        raise CuratedImportError(
            "target_changed", "目标工作区目录不安全", status_code=409
        ) from exc


def _repository_dir_name(repo: str) -> str:
    owner, name = repo.split("/", 1)
    return f"{owner}__{name}"


def _item_repository_dir(item: Mapping[str, Any]) -> str:
    if "repository_identity" in item:
        return validate_repository_identity(item["repository_identity"])["repository_id"]
    return _repository_dir_name(item["repo"])


def _relative_file(repository: str, run_id: str, filename: str) -> str:
    return f"{repository}/{run_id}/{filename}"


def _source_marker(runs: tuple[_PreparedRun, ...]) -> str:
    digest = hashlib.sha256()
    for run in sorted(runs, key=lambda item: (item.public.get("repo") or "", item.public.get("source_run_id") or "")):
        for file in sorted(run.source_files, key=lambda item: item.relative_path):
            digest.update(file.relative_path.encode("utf-8"))
            digest.update(b"\0")
            digest.update(file.sha256.encode("ascii"))
            digest.update(b"\n")
    return digest.hexdigest()


def _month_from_timestamp(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.strftime("%Y-%m")


def _previous_month(value: str) -> str:
    year, month = (int(part) for part in value.split("-", 1))
    if month == 1:
        return f"{year - 1:04d}-12"
    return f"{year:04d}-{month - 1:02d}"


def _normalized_timestamp(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CuratedImportError(
            "workspace_unavailable", "导入来源记录不可读取", status_code=503
        ) from exc
    if parsed.tzinfo is None:
        raise CuratedImportError(
            "workspace_unavailable", "导入来源记录不可读取", status_code=503
        )
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _valid_curated_relative_path(value: str) -> bool:
    if "\\" in value:
        return False
    parts = value.split("/")
    if len(parts) != 3 or parts[2] not in _IMPORT_SUPPORTED_FILES:
        return False
    repository = _REPOSITORY_DIR.fullmatch(parts[0])
    return (
        ((repository is not None and all(part not in {".", ".."} and ".." not in part for part in repository.groups()))
         or REPOSITORY_ID_PATTERN.fullmatch(parts[0]) is not None)
        and _SAFE_RUN_ID.fullmatch(parts[1]) is not None
        and ".." not in parts[1]
    )
