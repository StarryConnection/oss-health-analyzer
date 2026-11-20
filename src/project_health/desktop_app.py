"""Windows desktop entry point for the single-port local dashboard."""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
import queue
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from typing import Callable, Mapping
from urllib.parse import urlsplit
import webbrowser

from dotenv import load_dotenv
import uvicorn

from project_health import local_app
from project_health.desktop_view_preferences import (
    ViewPreferenceError,
    clear_view_preferences,
    load_view_preferences,
    save_view_preferences,
)
from project_health.desktop_library_metadata import (
    LibraryMetadataError,
    clear_library_metadata,
    load_library_metadata,
    save_library_metadata,
)


DEFAULT_DESKTOP_PORT = 8766
_HOST = local_app.DEFAULT_APP_HOST
_SERVER_START_TIMEOUT = 30.0
_WEBVIEW_INIT_TIMEOUT_SECONDS = 30.0
_WEBVIEW_INIT_POLL_INTERVAL_MS = 250
_NULL_STREAMS: list[object] = []
_DIALOG_ERROR = object()
_LOGGER = logging.getLogger(__name__)
Notifier = Callable[[str, str], None]


def main(argv: list[str] | None = None) -> int:
    """Run the desktop shell, or its browser-app fallback, from an EXE entry."""

    _ensure_stdio()
    notify = _native_notifier
    parser = _build_parser()
    arguments = list(sys.argv[1:] if argv is None else argv)
    if "-h" in arguments or "--help" in arguments:
        help_text = parser.format_help()
        if getattr(sys, "frozen", False):
            notify("启动参数", help_text)
        else:
            print(help_text, end="")
        return 0
    try:
        args = parser.parse_args(arguments)
    except ValueError:
        notify(
            "Project Health Studio",
            "命令行参数无效。请传入有效的端口和目录；使用 --help 查看选项。",
        )
        return 2

    try:
        local_app._validate_host_port(_HOST, args.port)
        original_environment = dict(os.environ)
        remembered_root = None
        if (
            args.project_root is None
            and not original_environment.get("PROJECT_HEALTH_HOME", "").strip()
        ):
            remembered_root = _load_remembered_root(original_environment)
        root = _resolve_project_root(
            args.project_root,
            environ=original_environment,
            remembered_root=remembered_root,
        )
        frozen = bool(getattr(sys, "frozen", False))
        frontend_dist = _resolve_frontend_dist()
        model_config = _resolve_model_config(frozen)
        if model_config is not None and not model_config.is_file():
            raise local_app.LocalAppError(
                "桌面程序缺少内置健康度模型配置，无法启动。",
                exit_code=1,
                code="model_config_missing",
            )

        load_dotenv(root / ".env", override=False)

        webview = None
        if not args.browser:
            webview = _import_webview()
            _configure_webview(webview)

        service = _start_server(
            frontend_dist,
            root,
            args.port,
            model_config=model_config,
        )
        server, thread, listeners = service
        desktop_session = _DesktopSession(original_environment=original_environment)
        url = _app_url(args.port)
        webview_notices: list[tuple[str, str]] = []
        window_started = True
        try:
            if args.browser:
                if not webbrowser.open(url, new=2):
                    raise local_app.LocalAppError(
                        "无法启动系统浏览器；本次本地服务已关闭。",
                        exit_code=1,
                        code="browser_launch_failed",
                    )
                notify(
                    "浏览器应用运行中",
                    f"本地应用已在浏览器打开：{url}\n"
                    "使用期间请保持此提示框打开；用完后点击“确定”退出并停止本地服务。",
                )
            else:
                assert webview is not None
                window_started = _run_window(
                    webview,
                    url,
                    args.port,
                    lambda title, message: webview_notices.append((title, message)),
                    runtime=_server_control_runtime(server),
                    project_root=root,
                    session=desktop_session,
                )
        finally:
            _stop_server(server, thread, listeners)
        if desktop_session.restart_root is not None:
            if _spawn_desktop(
                desktop_session.restart_root,
                args.port,
                desktop_session.original_environment,
                frozen=frozen,
            ):
                return 0
            notify(
                "Project Health Studio",
                "无法重新打开所选工作区。正在尝试恢复原工作区。",
            )
            _save_remembered_root(root, desktop_session.original_environment)
            if _spawn_desktop(
                root,
                args.port,
                desktop_session.original_environment,
                frozen=frozen,
            ):
                return 1
            notify(
                "Project Health Studio",
                "桌面应用无法重新启动。请从原启动方式再次打开应用。",
            )
            return 1
        for notice in webview_notices:
            notify(*notice)
        if not window_started:
            return 1
        return 0
    except local_app.LocalAppError as exc:
        notify("Project Health Studio", exc.safe_message)
        return exc.exit_code
    except DesktopDependencyError as exc:
        notify("Project Health Studio", str(exc))
        return 1
    except Exception:
        _LOGGER.error("Desktop application startup failed")
        notify(
            "Project Health Studio",
            "桌面应用启动失败。请检查安装与本地构建资源后重试。",
        )
        return 1


class DesktopDependencyError(RuntimeError):
    """Raised when the optional pywebview desktop dependency is unavailable."""


def _build_parser() -> argparse.ArgumentParser:
    parser = _QuietArgumentParser(
        description="Start the Project Health Studio desktop app."
    )
    parser.add_argument(
        "--project-root",
        type=_project_root_argument,
        help="directory for this app's local data (overrides PROJECT_HEALTH_HOME)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_DESKTOP_PORT,
        help=f"loopback port for this app (default: {DEFAULT_DESKTOP_PORT})",
    )
    parser.add_argument(
        "--browser",
        action="store_true",
        help="open the local app in the system browser without loading pywebview",
    )
    return parser


class _QuietArgumentParser(argparse.ArgumentParser):
    """Keep parse failures visible through a native dialog in console-less EXEs."""

    def error(self, message: str) -> None:
        raise ValueError(message)


def _project_root_argument(value: str) -> Path:
    if not value.strip():
        raise argparse.ArgumentTypeError("project root cannot be empty")
    return Path(value)


def _resolve_project_root(
    explicit_root: str | Path | None,
    *,
    environ: Mapping[str, str] | None = None,
    remembered_root: str | Path | None = None,
    frozen: bool | None = None,
    cwd: Path | None = None,
) -> Path:
    """Resolve the writable data root without treating bundled files as user data."""

    env = os.environ if environ is None else environ
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if explicit_root is not None:
        value = str(explicit_root).strip()
        if not value:
            raise local_app.LocalAppError(
                "项目数据目录不能为空。",
                code="invalid_project_root",
            )
        candidate = Path(value)
    elif env.get("PROJECT_HEALTH_HOME", "").strip():
        candidate = Path(env["PROJECT_HEALTH_HOME"].strip())
    elif remembered_root is not None:
        candidate = Path(remembered_root)
    elif is_frozen:
        local_app_data = env.get("LOCALAPPDATA", "").strip()
        if not local_app_data:
            raise local_app.LocalAppError(
                "无法确定 Windows 本地数据目录；请设置 PROJECT_HEALTH_HOME 或传入 --project-root。",
                code="project_root_missing",
            )
        candidate = Path(local_app_data) / "ProjectHealth"
    else:
        candidate = cwd or Path.cwd()

    try:
        return candidate.expanduser().resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise local_app.LocalAppError(
            "无法解析项目数据目录。",
            code="invalid_project_root",
        ) from exc


def _workspace_preference_path(environ: Mapping[str, str] | None = None) -> Path | None:
    env = os.environ if environ is None else environ
    local_app_data = env.get("LOCALAPPDATA", "").strip()
    if not local_app_data:
        return None
    return Path(local_app_data).expanduser() / "ProjectHealthStudio" / "workspace.json"


def _load_remembered_root(environ: Mapping[str, str] | None = None) -> Path | None:
    preference_path = _workspace_preference_path(environ)
    if preference_path is None:
        return None
    try:
        if preference_path.stat().st_size > 4096:
            return None
        preference = json.loads(preference_path.read_text(encoding="utf-8"))
        if not isinstance(preference, dict) or preference.get("schema_version") != 1:
            return None
        root_value = preference.get("workspace_root")
        if not isinstance(root_value, str) or not root_value.strip():
            return None
        root = Path(root_value).expanduser().resolve(strict=True)
        return root if root.is_dir() else None
    except (OSError, RuntimeError, ValueError, UnicodeError, json.JSONDecodeError):
        return None


def _save_remembered_root(root: str | Path, environ: Mapping[str, str]) -> bool:
    preference_path = _workspace_preference_path(environ)
    if preference_path is None:
        return False
    try:
        resolved_root = Path(root).expanduser().resolve(strict=True)
        if not resolved_root.is_dir():
            return False
        preference_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = preference_path.with_name(
            f"workspace.{secrets.token_hex(6)}.tmp"
        )
        try:
            temporary_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "workspace_root": str(resolved_root),
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                encoding="utf-8",
            )
            os.replace(temporary_path, preference_path)
        finally:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass
        return True
    except (OSError, RuntimeError, ValueError):
        return False


@dataclass
class _DesktopSession:
    original_environment: dict[str, str]
    restart_root: Path | None = None


def _server_control_runtime(server: object):
    app = getattr(getattr(server, "config", None), "app", None)
    return getattr(getattr(app, "state", None), "control_runtime", None)


def _spawn_desktop(
    project_root: Path,
    port: int,
    original_environment: Mapping[str, str],
    *,
    frozen: bool,
) -> bool:
    """Open a fresh process with the pre-dotenv environment snapshot."""

    environment = dict(original_environment)
    command = [sys.executable]
    working_directory: str | None = None
    if frozen:
        environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        command.extend(["--project-root", str(project_root)])
    else:
        source_root = Path(__file__).resolve().parents[1]
        existing_python_path = environment.get("PYTHONPATH", "")
        environment["PYTHONPATH"] = os.pathsep.join(
            part
            for part in (str(source_root), existing_python_path)
            if part
        )
        working_directory = str(source_root.parent)
        command.extend(
            ["-m", "project_health.desktop_app", "--project-root", str(project_root)]
        )
    command.extend(["--port", str(port)])
    try:
        subprocess.Popen(
            command,
            cwd=working_directory,
            env=environment,
            close_fds=True,
        )
    except (OSError, ValueError):
        return False
    return True


class DesktopBridge:
    """Narrow native chooser bridge; all paths stay in the desktop process."""

    def __init__(
        self,
        webview,
        runtime,
        port: int,
        project_root: Path,
        session: _DesktopSession,
    ) -> None:
        self._webview = webview
        self._runtime = runtime
        self._port = port
        self._project_root = project_root
        self._session = session
        self._window = None
        self._window_key = secrets.token_urlsafe(24)
        self._close_timer = None
        self._report_save_lock = threading.Lock()

    def _bind_window(self, window) -> None:
        self._window = window

    def _view_preference_access(self, workspace_id: str) -> dict[str, str] | None:
        if not self._authorized_window():
            return self._failed("unauthorized_origin", "请从本应用窗口操作。")
        if self._runtime is None or self._session.restart_root is not None:
            return self._failed("workspace_unavailable", "当前工作区不可用，请重新打开后操作。")
        try:
            trusted_id = self._runtime.workspace_status([])["workspace"]["id"]
        except Exception:
            return self._failed("workspace_unavailable", "当前工作区身份尚未确认。")
        if not isinstance(workspace_id, str) or workspace_id != trusted_id:
            return self._failed("workspace_mismatch", "工作区身份已变化，请重新读取。")
        return None

    def load_view_preferences(self, workspace_id: str) -> dict[str, object]:
        denied = self._view_preference_access(workspace_id)
        if denied is not None:
            return denied
        try:
            preferences = load_view_preferences(workspace_id, self._session.original_environment)
            return {"status": "loaded", "preferences": preferences}
        except ViewPreferenceError:
            return self._failed("preference_read_failed", "本机视图偏好读取失败，本次使用默认视图。")

    def save_view_preferences(self, workspace_id: str, payload: object) -> dict[str, str]:
        denied = self._view_preference_access(workspace_id)
        if denied is not None:
            return denied
        try:
            save_view_preferences(workspace_id, payload, self._session.original_environment)
            return {"status": "saved"}
        except ViewPreferenceError:
            return self._failed("preference_save_failed", "本机视图偏好保存失败，请重试。")

    def clear_view_preferences(self, workspace_id: str) -> dict[str, str]:
        denied = self._view_preference_access(workspace_id)
        if denied is not None:
            return denied
        try:
            clear_view_preferences(workspace_id, self._session.original_environment)
            return {"status": "cleared"}
        except ViewPreferenceError:
            return self._failed("preference_clear_failed", "本机视图偏好重置失败，请重试。")

    def load_library_metadata(self, workspace_id: str) -> dict[str, object]:
        denied = self._view_preference_access(workspace_id)
        if denied is not None:
            return denied
        try:
            metadata = load_library_metadata(workspace_id, self._session.original_environment)
            return {"status": "loaded", "metadata": metadata}
        except LibraryMetadataError:
            return self._failed("metadata_read_failed", "收藏和备注读取失败，请重新读取。")

    def save_library_metadata(self, workspace_id: str, payload: object) -> dict[str, str]:
        denied = self._view_preference_access(workspace_id)
        if denied is not None:
            return denied
        try:
            save_library_metadata(workspace_id, payload, self._session.original_environment)
            return {"status": "saved"}
        except LibraryMetadataError:
            return self._failed("metadata_save_failed", "收藏和备注保存失败，请重试。")

    def clear_library_metadata(self, workspace_id: str) -> dict[str, str]:
        denied = self._view_preference_access(workspace_id)
        if denied is not None:
            return denied
        try:
            clear_library_metadata(workspace_id, self._session.original_environment)
            return {"status": "cleared"}
        except LibraryMetadataError:
            return self._failed("metadata_clear_failed", "收藏和备注清除失败，请重试。")

    def select_curated_source(self) -> dict[str, str]:
        if not self._authorized_window():
            return self._failed("unauthorized_origin", "请从本应用窗口操作。")
        if self._runtime is None:
            return self._failed("bridge_unavailable", "当前应用实例不支持原生目录选择。")
        selected = self._choose_directory()
        if selected is _DIALOG_ERROR:
            return self._failed("native_dialog_failed", "无法打开系统目录选择器，请稍后重试。")
        if selected is None:
            return {"status": "cancelled"}
        try:
            selection_id = self._runtime.register_curated_source(selected)
        except Exception:
            return self._failed("selection_failed", "无法登记所选来源，请重新选择。")
        return {"status": "selected", "selection_id": selection_id}

    def save_report(self, format: str, filename: str, content: str) -> dict[str, str]:
        """Save a report or validated trend snapshot through the native dialog."""
        if not self._authorized_window():
            return self._failed("unauthorized_origin", "请从本应用窗口操作。")
        if (
            format not in ("csv", "html", "json")
            or not isinstance(filename, str)
            or re.fullmatch(r'[^<>:"/\\|?*\x00-\x1f]{1,180}', filename) is None
            or not filename.endswith("." + format)
            or not isinstance(content, str)
        ):
            return self._failed("invalid_report", "报告格式或文件名无效。")
        try:
            payload = content.encode("utf-8")
        except UnicodeError:
            return self._failed("invalid_report", "报告包含无法保存的文字。")
        file_types = {"csv": "CSV (*.csv)", "html": "HTML (*.html)", "json": "趋势快照 (*.json)"}
        if format == "json":
            from project_health.application.proposal_trend_snapshots import decode_snapshot

            match = re.fullmatch(r"project-health-trend-([a-f0-9]{32})\.json", filename)
            try:
                if match is None:
                    raise ValueError("invalid trend snapshot filename")
                decode_snapshot(payload, match.group(1))
            except ValueError:
                return self._failed("invalid_report", "趋势快照文件无效或超过 16 MiB 保存上限。")
        elif not payload or len(payload) > 8 * 1024 * 1024:
            return self._failed("invalid_report", "报告为空或超过 8 MiB 保存上限。")
        if not self._report_save_lock.acquire(blocking=False):
            return self._failed("report_save_busy", "报告保存窗口已经打开，请先完成或取消。")
        temporary_path = None
        try:
            if self._session.restart_root is not None:
                return self._failed("workspace_restarting", "工作区正在切换，请重新打开后导出。")
            try:
                selection = self._window.create_file_dialog(
                    self._webview.FileDialog.SAVE,
                    allow_multiple=False,
                    save_filename=filename,
                    file_types=(file_types[format],),
                )
            except Exception:
                return self._failed("native_dialog_failed", "无法打开系统保存窗口，请稍后重试。")
            if selection is None or selection == [] or selection == ():
                return {"status": "cancelled", "message": "已取消保存。"}
            if isinstance(selection, (str, Path)):
                selection = [selection]
            if not isinstance(selection, (list, tuple)) or len(selection) != 1:
                return self._failed("invalid_report_target", "请选择一个报告文件。")
            target = Path(selection[0])
            if not target.is_absolute():
                return self._failed("invalid_report_target", "请选择有效的保存位置。")
            if not target.suffix:
                target = target.with_suffix("." + format)
            if target.suffix.lower() != "." + format:
                return self._failed("invalid_report_target", "保存文件的扩展名必须与报告格式一致。")
            if not self._authorized_window() or self._session.restart_root is not None:
                return self._failed("workspace_restarting", "应用状态已经变化，请重新导出。")
            with tempfile.NamedTemporaryFile(
                mode="wb", prefix=".project-health-report-", suffix=".tmp",
                dir=target.parent, delete=False,
            ) as output:
                temporary_path = Path(output.name)
                output.write(payload)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary_path, target)
            temporary_path = None
            return {"status": "saved", "message": "报告已保存。"}
        except (OSError, TypeError, ValueError):
            return self._failed("report_save_failed", "无法保存报告，请检查目标目录权限后重试。")
        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    _LOGGER.warning("Unable to remove a temporary report file")
            self._report_save_lock.release()

    def choose_archive_file(self) -> dict[str, object]:
        """Only a native OPEN dialog can register an archive source path."""
        if not self._authorized_window():
            return self._failed("unauthorized_origin", "请从本应用窗口操作。")
        if self._runtime is None or self._session.restart_root is not None:
            return self._failed("workspace_unavailable", "当前工作区不可用，请重新打开后操作。")
        if not self._report_save_lock.acquire(blocking=False):
            return self._failed("archive_dialog_busy", "保存或选择窗口已经打开，请先完成或取消。")
        try:
            try:
                selected = self._window.create_file_dialog(
                    self._webview.FileDialog.OPEN, allow_multiple=False, file_types=("ZIP (*.zip)",)
                )
            except Exception:
                return self._failed("native_dialog_failed", "无法打开系统文件窗口，请稍后重试。")
            if selected is None or selected == [] or selected == ():
                return {"status": "cancelled"}
            if isinstance(selected, (str, Path)):
                selected = [selected]
            if (not isinstance(selected, (list, tuple)) or len(selected) != 1
                    or not isinstance(selected[0], (str, Path)) or not Path(selected[0]).is_absolute()):
                return self._failed("invalid_archive_source", "请选择一个 ZIP 归档文件。")
            if not self._authorized_window() or self._session.restart_root is not None:
                return self._failed("workspace_restarting", "应用状态已经变化，请重新选择归档。")
            return {"status": "selected", **self._runtime.register_archive_source(selected[0])}
        except Exception as exc:
            from project_health.application.curated_restore import CuratedRestoreError
            if isinstance(exc, CuratedRestoreError):
                return self._failed(exc.code, exc.message)
            return self._failed("archive_selection_failed", "无法登记归档，请重新选择。")
        finally:
            self._report_save_lock.release()

    def save_curated_archive(self, backup_id: str, filename: str) -> dict[str, object]:
        """Consume server-owned bytes and save them through a native ZIP dialog."""
        if not self._authorized_window():
            return self._failed("unauthorized_origin", "请从本应用窗口操作。")
        if self._runtime is None or self._session.restart_root is not None:
            return self._failed("workspace_unavailable", "当前工作区不可用，请重新打开后操作。")
        if (not isinstance(backup_id, str) or not 24 <= len(backup_id) <= 128
                or not isinstance(filename, str) or re.fullmatch(r'[^<>:"/\\|?*\x00-\x1f]{1,180}\.zip', filename) is None):
            return self._failed("invalid_archive", "归档标识或文件名无效。")
        if not self._report_save_lock.acquire(blocking=False):
            return self._failed("archive_dialog_busy", "保存或选择窗口已经打开，请先完成或取消。")
        temporary = None
        try:
            payload = self._runtime.take_archive_backup(backup_id)
            try:
                selected = self._window.create_file_dialog(
                    self._webview.FileDialog.SAVE, allow_multiple=False,
                    save_filename=filename, file_types=("ZIP (*.zip)",)
                )
            except Exception:
                return self._failed("native_dialog_failed", "无法打开系统保存窗口，请重新生成归档。")
            if selected is None or selected == [] or selected == ():
                return {"status": "cancelled", "message": "已取消保存；再次保存请重新生成归档。"}
            if isinstance(selected, (str, Path)):
                selected = [selected]
            if not isinstance(selected, (list, tuple)) or len(selected) != 1 or not isinstance(selected[0], (str, Path)):
                return self._failed("invalid_archive_target", "请选择一个 ZIP 文件。")
            target = Path(selected[0])
            if not target.is_absolute():
                return self._failed("invalid_archive_target", "请选择有效的保存位置。")
            if not target.suffix:
                target = target.with_suffix(".zip")
            if target.suffix.lower() != ".zip":
                return self._failed("invalid_archive_target", "保存文件的扩展名必须为 ZIP。")
            if not self._authorized_window() or self._session.restart_root is not None:
                return self._failed("workspace_restarting", "应用状态已经变化，请重新生成归档。")
            with tempfile.NamedTemporaryFile(mode="wb", prefix=".project-health-archive-", suffix=".tmp",
                                             dir=target.parent, delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
            temporary = None
            return {"status": "saved", "message": "归档已保存。", "archive_byte_count": len(payload)}
        except Exception as exc:
            from project_health.application.curated_restore import CuratedRestoreError
            if isinstance(exc, CuratedRestoreError):
                return self._failed(exc.code, exc.message)
            return self._failed("archive_save_failed", "无法保存归档；旧目标保留，请检查目标目录后重新生成。")
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    _LOGGER.warning("Unable to remove a temporary archive file")
            self._report_save_lock.release()

    def select_workspace(self) -> dict[str, str]:
        if not self._authorized_window():
            return self._failed("unauthorized_origin", "请从本应用窗口操作。")
        if self._runtime is None:
            return self._failed("bridge_unavailable", "当前应用实例不支持工作区切换。")
        selected = self._choose_directory()
        if selected is _DIALOG_ERROR:
            return self._failed("native_dialog_failed", "无法打开系统目录选择器，请稍后重试。")
        if selected is None:
            return {"status": "cancelled"}
        try:
            selection_id = self._runtime.register_workspace_selection(
                selected,
                window_key=self._window_key,
            )
        except Exception:
            return self._failed("selection_failed", "无法登记所选工作区，请重新选择。")
        return {
            "status": "selected",
            "selection_id": selection_id,
            "name": selected.name or "所选工作区",
        }

    def activate_workspace(self, selection_id: str) -> dict[str, str]:
        if not self._authorized_window():
            return self._failed("unauthorized_origin", "请从本应用窗口操作。")
        if self._runtime is None:
            return self._failed("bridge_unavailable", "当前应用实例不支持工作区切换。")
        if not isinstance(selection_id, str) or not 1 <= len(selection_id) <= 256:
            return self._failed("selection_not_found", "工作区选择已失效，请重新选择。")
        if self._session.restart_root is not None:
            return {
                "status": "restarting",
                "message": "应用正在安全关闭并重新打开所选工作区。",
            }

        try:
            target_root = self._runtime.activate_workspace_if_idle(
                selection_id,
                window_key=self._window_key,
            )
        except Exception as exc:
            code = getattr(exc, "code", None)
            if code == "workspace_busy" or type(exc).__name__ == "WorkspaceBusyError":
                return {
                    "status": "blocked",
                    "code": "workspace_busy",
                    "message": "当前工作区操作暂不可用；请刷新状态后重试。",
                }
            if (
                code == "selection_not_found"
                or type(exc).__name__ == "InvalidWorkspaceSelection"
            ):
                return self._failed(
                    "selection_not_found",
                    "工作区选择已失效，请重新选择。",
                )
            return self._failed("workspace_switch_failed", "无法切换工作区，请重新选择后重试。")

        try:
            resolved_root = Path(target_root).expanduser().resolve(strict=True)
        except (OSError, RuntimeError, TypeError, ValueError):
            # Activation owns the shutdown gate now, so restart the current root
            # to release it safely even if the selected directory disappeared.
            self._session.restart_root = self._project_root
            self._schedule_window_close()
            return {
                "status": "restarting",
                "message": "所选工作区暂不可用；应用将重新打开当前工作区。",
            }
        if not resolved_root.is_dir():
            self._session.restart_root = self._project_root
            self._schedule_window_close()
            return {
                "status": "restarting",
                "message": "所选工作区暂不可用；应用将重新打开当前工作区。",
            }

        self._session.restart_root = resolved_root
        remembered = _save_remembered_root(
            resolved_root,
            self._session.original_environment,
        )
        message = "应用正在安全关闭并重新打开所选工作区。"
        if not remembered:
            message += " 本次可用，但未能保存为下次启动的默认工作区。"
        self._schedule_window_close()
        return {"status": "restarting", "message": message}

    def _authorized_window(self) -> bool:
        window = self._window
        if window is None:
            return False
        try:
            return _allowed_navigation(str(window.get_current_url()), self._port)
        except Exception:
            return False

    def _choose_directory(self):
        try:
            dialog_type = self._webview.FileDialog.FOLDER
            result = self._window.create_file_dialog(
                dialog_type,
                allow_multiple=False,
            )
        except Exception:
            return _DIALOG_ERROR
        if result is None or result == []:
            return None
        if isinstance(result, (str, Path)):
            selections = [result]
        else:
            try:
                selections = list(result)
            except TypeError:
                return _DIALOG_ERROR
        if len(selections) != 1 or not isinstance(selections[0], (str, Path)):
            return _DIALOG_ERROR
        try:
            # Keep the native chooser's lexical path until ControlRuntime has
            # rejected a root symlink/junction; resolving here would erase that
            # evidence before the import boundary can inspect it.
            selected = Path(selections[0]).expanduser()
            return selected if selected.is_dir() else _DIALOG_ERROR
        except (OSError, RuntimeError, ValueError):
            return _DIALOG_ERROR

    def _schedule_window_close(self) -> None:
        if self._close_timer is not None:
            return
        self._close_timer = threading.Timer(0.7, self._close_window)
        self._close_timer.daemon = True
        try:
            self._close_timer.start()
        except RuntimeError:
            self._close_window()

    def _close_window(self) -> None:
        try:
            self._window.destroy()
        except Exception:
            _LOGGER.warning("Failed to close the native window after workspace activation")

    @staticmethod
    def _failed(code: str, message: str) -> dict[str, str]:
        return {"status": "failed", "code": code, "message": message}


def _resolve_frontend_dist(
    *, frozen: bool | None = None, bundle_dir: str | Path | None = None
) -> Path:
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if is_frozen:
        bundled_root = bundle_dir or getattr(sys, "_MEIPASS", None)
        if not bundled_root:
            raise local_app.LocalAppError(
                "桌面程序缺少内置前端资源目录。",
                exit_code=1,
                code="frontend_resources_missing",
            )
        return Path(bundled_root).resolve() / "frontend" / "dist"
    return Path(__file__).resolve().parents[2] / "frontend" / "dist"


def _resolve_model_config(frozen: bool) -> Path | None:
    if not frozen:
        return None
    bundle_root = getattr(sys, "_MEIPASS", None)
    if not bundle_root:
        raise local_app.LocalAppError(
            "桌面程序缺少内置资源目录。",
            exit_code=1,
            code="model_config_missing",
        )
    return Path(bundle_root).resolve() / "config" / "health_models.json"


def _app_url(port: int) -> str:
    return f"http://{_HOST}:{port}/"


def _allowed_navigation(url: str, port: int) -> bool:
    """Allow only the exact loopback origin owned by this desktop instance."""

    try:
        parsed = urlsplit(url)
        return (
            parsed.scheme == "http"
            and parsed.netloc == f"{_HOST}:{port}"
            and parsed.username is None
            and parsed.password is None
            and parsed.port == port
        )
    except (TypeError, ValueError):
        return False


def _ensure_stdio() -> None:
    """Give logging and argparse a sink when PyInstaller disables the console."""

    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            stream = open(os.devnull, "w", encoding="utf-8", errors="replace")
            setattr(sys, name, stream)
            _NULL_STREAMS.append(stream)


def _native_notifier(title: str, message: str) -> None:
    user32 = getattr(ctypes, "windll", None)
    if user32 is not None:
        icon = 0x40 if title == "浏览器应用运行中" else 0x10
        user32.user32.MessageBoxW(0, message, title, icon)
    else:
        _LOGGER.error("%s: %s", title, message)


def _import_webview():
    try:
        import webview
    except (ImportError, OSError) as exc:
        raise DesktopDependencyError(
            "无法加载桌面 WebView2 组件。请安装 Microsoft Edge WebView2 Runtime，"
            "或运行 ProjectHealthStudio.exe --browser 使用浏览器应用模式；本程序不会自动下载组件。"
        ) from exc
    return webview


def _configure_webview(webview) -> None:
    settings = webview.settings
    settings["ALLOW_DOWNLOADS"] = False
    settings["ALLOW_FILE_URLS"] = False
    settings["IGNORE_SSL_ERRORS"] = False
    settings["OPEN_DEVTOOLS_IN_DEBUG"] = False
    settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
    settings["REMOTE_DEBUGGING_PORT"] = None
    settings["SHOW_DEFAULT_MENUS"] = False


def _new_webview_initialization_timer():
    from System.Windows.Forms import Timer

    return Timer()


def _run_window(
    webview,
    url: str,
    port: int,
    notify: Notifier,
    *,
    runtime=None,
    project_root: Path | None = None,
    session: _DesktopSession | None = None,
) -> bool:
    failures: list[str] = []
    timers: list[object] = []
    subscriptions: list[tuple[object, str, Callable[..., None]]] = []
    desktop_session = session or _DesktopSession(original_environment=dict(os.environ))
    bridge = DesktopBridge(
        webview,
        runtime,
        port,
        Path(project_root or Path.cwd()),
        desktop_session,
    )
    window = webview.create_window(
        "Project Health Studio",
        url=url,
        js_api=bridge,
        width=1280,
        height=860,
        min_size=(820, 600),
        menu=[],
        confirm_close=False,
    )
    if window is None:
        notify("Project Health Studio", "无法创建桌面窗口。")
        return False
    bridge._bind_window(window)

    initialization_started = time.monotonic()

    def install_guards() -> None:
        try:
            native = window.native
            control = native.webview
            initialization = {"ready": False, "failed": False, "reported": False}
            timer = _new_webview_initialization_timer()
            timer.Interval = _WEBVIEW_INIT_POLL_INTERVAL_MS
            timers.append(timer)

            def close_for_initialization_failure(code: str) -> None:
                if initialization["reported"]:
                    return
                initialization["reported"] = True
                failures.append(code)
                timer.Stop()
                native.Close()

            def on_navigation_start(_sender, args) -> None:
                allowed = _allowed_navigation(str(args.Uri), port)
                args.Cancel = not allowed

            def on_core_initialized(_sender, args) -> None:
                if args.IsSuccess:
                    initialization["ready"] = True
                else:
                    initialization["failed"] = True

            def check_initialization(_sender, _args) -> None:
                if getattr(native, "IsDisposed", False):
                    timer.Stop()
                    return
                if initialization["ready"] or control.CoreWebView2 is not None:
                    timer.Stop()
                    return
                if initialization["failed"]:
                    close_for_initialization_failure("webview_runtime")
                elif time.monotonic() - initialization_started >= _WEBVIEW_INIT_TIMEOUT_SECONDS:
                    close_for_initialization_failure("webview_init_timeout")

            control.NavigationStarting += on_navigation_start
            subscriptions.append((control, "NavigationStarting", on_navigation_start))
            control.CoreWebView2InitializationCompleted += on_core_initialized
            subscriptions.append(
                (control, "CoreWebView2InitializationCompleted", on_core_initialized)
            )
            timer.Tick += check_initialization
            subscriptions.append((timer, "Tick", check_initialization))
            timer.Start()
        except Exception as exc:
            failures.append("navigation_policy")
            try:
                window.native.Close()
            except Exception:
                pass

    window.events.before_show += install_guards
    try:
        webview.start(
            gui="edgechromium",
            debug=False,
            http_server=False,
            private_mode=True,
        )
    except Exception as exc:
        notify(
            "Project Health Studio",
            "桌面视图初始化失败。请确认 WebView2 Runtime 可用，或运行 "
            "ProjectHealthStudio.exe --browser 使用浏览器应用模式；本程序不会自动下载组件。",
        )
        return False
    finally:
        for timer in timers:
            try:
                timer.Stop()
            except Exception:
                pass
        for owner, event_name, callback in subscriptions:
            try:
                getattr(owner, event_name).__isub__(callback)
            except Exception:
                pass
        for timer in timers:
            try:
                timer.Dispose()
            except Exception:
                pass
        subscriptions.clear()
        timers.clear()
    if failures:
        if failures[-1] == "webview_runtime":
            notify(
                "Project Health Studio",
                "WebView2 初始化失败。请安装 Microsoft Edge WebView2 Runtime，"
                "或运行 ProjectHealthStudio.exe --browser 使用浏览器应用模式；"
                "本程序不会自动下载组件。",
            )
        elif failures[-1] == "webview_init_timeout":
            notify(
                "Project Health Studio",
                "WebView2 桌面视图未能在 30 秒内完成初始化，应用已停止。"
                "请稍后重试，或运行 ProjectHealthStudio.exe --browser 使用浏览器应用模式；"
                "本程序不会自动下载组件。",
            )
        else:
            notify(
                "Project Health Studio",
                "无法启用桌面导航安全策略；应用已停止。",
            )
        return False
    return True


def _run_server(server: uvicorn.Server, listeners: list[socket.socket], errors: queue.Queue) -> None:
    try:
        asyncio.run(server.serve(sockets=listeners))
    except BaseException as exc:
        errors.put(exc)


def _start_server(
    frontend_dist: Path,
    project_root: Path,
    port: int,
    *,
    model_config: Path | None = None,
) -> tuple[uvicorn.Server, threading.Thread, list[socket.socket]]:
    local_app._validate_host_port(_HOST, port)
    listeners = local_app._bind_listeners(_HOST, port)
    server = None
    thread = None
    errors: queue.Queue[BaseException] = queue.Queue()
    stopped = threading.Event()
    try:
        application = local_app._create_local_application(
            frontend_dist,
            host=_HOST,
            port=port,
            project_root=project_root,
            model_config=model_config,
        )
        config = uvicorn.Config(
            application,
            host=_HOST,
            port=port,
            workers=1,
            proxy_headers=False,
            access_log=False,
            server_header=False,
            log_config=None,
        )
        server = uvicorn.Server(config)

        def serve() -> None:
            try:
                _run_server(server, listeners, errors)
            finally:
                stopped.set()

        thread = threading.Thread(
            target=serve,
            name="project-health-desktop-server",
            daemon=False,
        )
        thread.start()
        deadline = time.monotonic() + _SERVER_START_TIMEOUT
        while not server.started:
            if stopped.wait(0.01):
                error = errors.get_nowait() if not errors.empty() else None
                if isinstance(error, local_app.LocalAppError):
                    raise error
                raise local_app.LocalAppError(
                    "本地应用服务无法启动。",
                    exit_code=1,
                    code="server_start_failed",
                ) from error
            if time.monotonic() >= deadline:
                raise local_app.LocalAppError(
                    "本地应用服务启动超时。",
                    exit_code=1,
                    code="server_start_timeout",
                )
        return server, thread, listeners
    except BaseException:
        if server is not None and thread is not None and thread.is_alive():
            server.should_exit = True
            thread.join()
        _close_listeners(listeners)
        raise


def _stop_server(
    server: uvicorn.Server,
    thread: threading.Thread,
    listeners: list[socket.socket],
) -> None:
    if thread.is_alive():
        server.should_exit = True
        thread.join()
    _close_listeners(listeners)


def _close_listeners(listeners: list[socket.socket]) -> None:
    for listener in listeners:
        try:
            listener.close()
        except OSError:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
