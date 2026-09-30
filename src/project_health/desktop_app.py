"""Windows desktop entry point for the single-port local dashboard."""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import logging
import os
from pathlib import Path
import queue
import socket
import sys
import threading
import time
from typing import Callable, Mapping
from urllib.parse import urlsplit
import webbrowser

from dotenv import load_dotenv
import uvicorn

from project_health import local_app


DEFAULT_DESKTOP_PORT = 8766
_HOST = local_app.DEFAULT_APP_HOST
_SERVER_START_TIMEOUT = 30.0
_NULL_STREAMS: list[object] = []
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
        root = _resolve_project_root(args.project_root)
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
        url = _app_url(args.port)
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
                if not _run_window(webview, url, args.port, notify):
                    return 1
        finally:
            _stop_server(server, thread, listeners)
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


def _run_window(webview, url: str, port: int, notify: Notifier) -> bool:
    failures: list[str] = []
    window = webview.create_window(
        "Project Health Studio",
        url=url,
        js_api=None,
        width=1280,
        height=860,
        min_size=(820, 600),
        menu=[],
        confirm_close=False,
    )
    if window is None:
        notify("Project Health Studio", "无法创建桌面窗口。")
        return False

    def install_guards() -> None:
        try:
            native = window.native
            control = native.webview

            def on_navigation_start(_sender, args) -> None:
                allowed = _allowed_navigation(str(args.Uri), port)
                args.Cancel = not allowed

            def on_core_initialized(_sender, args) -> None:
                if not args.IsSuccess:
                    failures.append("webview_runtime")
                    native.Close()

            # pywebview 6.2.1 calls this event after constructing the WinForms
            # window and before showing it, so handlers are installed before its
            # first page navigation.
            control.NavigationStarting += on_navigation_start
            control.CoreWebView2InitializationCompleted += on_core_initialized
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
    if failures:
        if failures[-1] == "webview_runtime":
            notify(
                "Project Health Studio",
                "WebView2 初始化失败。请安装 Microsoft Edge WebView2 Runtime，"
                "或运行 ProjectHealthStudio.exe --browser 使用浏览器应用模式；"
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
