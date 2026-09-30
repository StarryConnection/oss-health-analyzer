from __future__ import annotations

from pathlib import Path
import socket
import sys
import threading
from types import SimpleNamespace
from urllib.parse import urlsplit
from urllib.request import urlopen

import pytest

from project_health import desktop_app
from project_health.local_app import LocalAppError


def _frontend_dist(root: Path) -> Path:
    dist = root / "frontend" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(
        '<!doctype html><meta name="project-health-session" content="">',
        encoding="utf-8",
    )
    return dist


def _free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def test_data_root_precedence_and_frozen_default(tmp_path: Path) -> None:
    explicit = tmp_path / "explicit"
    configured = tmp_path / "configured"
    local_app_data = tmp_path / "local-app-data"

    assert desktop_app._resolve_project_root(
        explicit,
        environ={"PROJECT_HEALTH_HOME": str(configured), "LOCALAPPDATA": str(local_app_data)},
        frozen=True,
    ) == explicit.resolve()
    assert desktop_app._resolve_project_root(
        None,
        environ={"PROJECT_HEALTH_HOME": str(configured), "LOCALAPPDATA": str(local_app_data)},
        frozen=True,
    ) == configured.resolve()
    assert desktop_app._resolve_project_root(
        None,
        environ={"LOCALAPPDATA": str(local_app_data)},
        frozen=True,
    ) == (local_app_data / "ProjectHealth").resolve()


def test_source_data_root_uses_cwd_but_frozen_root_never_falls_back_to_cwd(
    tmp_path: Path,
) -> None:
    cwd = tmp_path / "working-directory"
    cwd.mkdir()

    assert desktop_app._resolve_project_root(
        None,
        environ={},
        frozen=False,
        cwd=cwd,
    ) == cwd.resolve()
    with pytest.raises(LocalAppError) as error:
        desktop_app._resolve_project_root(
            None,
            environ={},
            frozen=True,
            cwd=cwd,
        )
    assert error.value.code == "project_root_missing"


def test_frozen_start_keeps_user_data_and_bundled_resources_separate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundle = tmp_path / "_MEI12345"
    dist = _frontend_dist(bundle)
    model_config = bundle / "config" / "health_models.json"
    model_config.parent.mkdir(parents=True)
    model_config.write_text("{}", encoding="utf-8")
    local_app_data = tmp_path / "LocalAppData"
    expected_data_root = local_app_data / "ProjectHealth"
    events = []

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data))
    monkeypatch.delenv("PROJECT_HEALTH_HOME", raising=False)
    monkeypatch.setattr(desktop_app, "load_dotenv", lambda *args, **kwargs: None)

    def start_server(frontend, project_root, port, *, model_config=None):
        events.append((frontend, project_root, port, model_config))
        return object(), object(), []

    monkeypatch.setattr(desktop_app, "_start_server", start_server)
    monkeypatch.setattr(desktop_app, "_stop_server", lambda *_: events.append("stop"))
    monkeypatch.setattr(desktop_app.webbrowser, "open", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(desktop_app, "_native_notifier", lambda *_: None)

    assert desktop_app.main(["--browser"]) == 0

    assert events[0] == (
        dist,
        expected_data_root.resolve(),
        desktop_app.DEFAULT_DESKTOP_PORT,
        model_config.resolve(),
    )
    assert events[1] == "stop"


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        ("http://127.0.0.1:8766/", True),
        ("http://127.0.0.1:8766/dashboard?tab=health#month", True),
        ("http://localhost:8766/", False),
        ("http://127.0.0.1:8765/", False),
        ("https://127.0.0.1:8766/", False),
        ("file:///C:/Users/example/index.html", False),
        ("http://user@127.0.0.1:8766/", False),
        ("http://127.0.0.1.evil.example:8766/", False),
        ("javascript:alert(1)", False),
        ("not a URL", False),
    ],
)
def test_navigation_policy_requires_the_instance_origin(url: str, allowed: bool) -> None:
    assert desktop_app._allowed_navigation(url, 8766) is allowed


def test_console_false_streams_get_a_discard_sink(monkeypatch: pytest.MonkeyPatch) -> None:
    stream_start = len(desktop_app._NULL_STREAMS)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    try:
        desktop_app._ensure_stdio()
        assert sys.stdout is not None
        assert sys.stderr is not None
        sys.stdout.write("discarded output")
        sys.stderr.write("discarded error")
    finally:
        for stream in desktop_app._NULL_STREAMS[stream_start:]:
            stream.close()
        del desktop_app._NULL_STREAMS[stream_start:]


def test_source_cli_help_prints_and_exits_without_starting_desktop(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    notices = []
    monkeypatch.setattr(desktop_app.sys, "frozen", False, raising=False)
    monkeypatch.setattr(desktop_app, "_native_notifier", lambda *args: notices.append(args))
    monkeypatch.setattr(
        desktop_app,
        "_import_webview",
        lambda: pytest.fail("--help must not import pywebview"),
    )
    monkeypatch.setattr(
        desktop_app,
        "_start_server",
        lambda *_args, **_kwargs: pytest.fail("--help must not start the local server"),
    )

    assert desktop_app.main(["--help"]) == 0
    output = capsys.readouterr().out
    assert "--project-root" in output
    assert "--browser" in output
    assert notices == []


def test_invalid_arguments_use_a_safe_native_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    notices = []
    monkeypatch.setattr(desktop_app.sys, "frozen", False, raising=False)
    monkeypatch.setattr(desktop_app, "_native_notifier", lambda *args: notices.append(args))

    assert desktop_app.main(["--port", "not-a-port"]) == 2
    assert "命令行参数无效" in notices[0][1]
    assert "not-a-port" not in notices[0][1]


def test_frozen_cli_help_uses_native_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    notices = []
    monkeypatch.setattr(desktop_app.sys, "frozen", True, raising=False)
    monkeypatch.setattr(desktop_app, "_native_notifier", lambda *args: notices.append(args))

    assert desktop_app.main(["--help"]) == 0
    assert len(notices) == 1
    assert notices[0][0] == "启动参数"
    assert "--project-root" in notices[0][1]


def test_browser_lifetime_notification_uses_information_icon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []
    user32 = SimpleNamespace(MessageBoxW=lambda *args: calls.append(args))
    monkeypatch.setattr(
        desktop_app.ctypes,
        "windll",
        SimpleNamespace(user32=user32),
        raising=False,
    )

    desktop_app._native_notifier("浏览器应用运行中", "running")
    desktop_app._native_notifier("Project Health Studio", "failed")

    assert [call[-1] for call in calls] == [0x40, 0x10]


class _FakeEvent:
    def __init__(self) -> None:
        self.callbacks = []

    def __iadd__(self, callback):
        self.callbacks.append(callback)
        return self

    def __isub__(self, callback):
        self.callbacks.remove(callback)
        return self

    def emit(self, *args) -> None:
        for callback in self.callbacks:
            callback(*args)


class _FakeTimer:
    def __init__(self) -> None:
        self.Interval = None
        self.Tick = _FakeEvent()
        self.running = False
        self.disposed = False

    def Start(self) -> None:
        self.running = True

    def Stop(self) -> None:
        self.running = False

    def Dispose(self) -> None:
        self.disposed = True

    def tick(self) -> None:
        if self.running:
            self.Tick.emit(self, None)


class _FakeWebView:
    def __init__(
        self,
        *,
        initialization_succeeds: bool = True,
        emit_initialization_event: bool = True,
        close_before_initialization: bool = False,
    ) -> None:
        self.settings = {
            "ALLOW_DOWNLOADS": True,
            "ALLOW_FILE_URLS": True,
            "IGNORE_SSL_ERRORS": True,
            "OPEN_DEVTOOLS_IN_DEBUG": True,
            "OPEN_EXTERNAL_LINKS_IN_BROWSER": True,
            "REMOTE_DEBUGGING_PORT": 9222,
            "SHOW_DEFAULT_MENUS": True,
        }
        self.initialization_succeeds = initialization_succeeds
        self.emit_initialization_event = emit_initialization_event
        self.close_before_initialization = close_before_initialization
        self.create_args = None
        self.start_args = None
        self.window = None
        self.initialization_timer = None

    def create_window(self, _title, **kwargs):
        self.create_args = kwargs
        control = SimpleNamespace(
            NavigationStarting=_FakeEvent(),
            CoreWebView2InitializationCompleted=_FakeEvent(),
            CoreWebView2=None,
        )
        native = SimpleNamespace(webview=control, close_count=0)
        native.Close = lambda: setattr(native, "close_count", native.close_count + 1)
        self.window = SimpleNamespace(
            native=native,
            events=SimpleNamespace(before_show=_FakeEvent()),
        )
        return self.window

    def start(self, **kwargs):
        self.start_args = kwargs
        assert threading.current_thread() is threading.main_thread()
        self.window.events.before_show.emit()
        self.initialization_timer.tick()
        if self.close_before_initialization:
            self.window.native.IsDisposed = True
            self.initialization_timer.tick()
            return
        control = self.window.native.webview
        port = urlsplit(self.create_args["url"]).port
        allowed = SimpleNamespace(Uri=f"http://127.0.0.1:{port}/", Cancel=False)
        blocked = SimpleNamespace(Uri="https://example.com/", Cancel=False)
        control.NavigationStarting.emit(control, allowed)
        control.NavigationStarting.emit(control, blocked)
        if self.emit_initialization_event:
            if self.initialization_succeeds:
                control.CoreWebView2 = object()
            initialized = SimpleNamespace(IsSuccess=self.initialization_succeeds)
            control.CoreWebView2InitializationCompleted.emit(control, initialized)
        self.initialization_timer.tick()
        self.allowed_args = allowed
        self.blocked_args = blocked


def _install_fake_initialization_timer(
    monkeypatch: pytest.MonkeyPatch, webview: _FakeWebView
) -> _FakeTimer:
    timer = _FakeTimer()
    webview.initialization_timer = timer
    monkeypatch.setattr(desktop_app, "_new_webview_initialization_timer", lambda: timer)
    return timer


def test_webview_is_locked_down_and_uses_only_the_loopback_origin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    webview = _FakeWebView()
    timer = _install_fake_initialization_timer(monkeypatch, webview)
    desktop_app._configure_webview(webview)

    assert desktop_app._run_window(
        webview, "http://127.0.0.1:8766/", 8766, lambda *_: None
    )

    assert webview.settings == {
        "ALLOW_DOWNLOADS": False,
        "ALLOW_FILE_URLS": False,
        "IGNORE_SSL_ERRORS": False,
        "OPEN_DEVTOOLS_IN_DEBUG": False,
        "OPEN_EXTERNAL_LINKS_IN_BROWSER": False,
        "REMOTE_DEBUGGING_PORT": None,
        "SHOW_DEFAULT_MENUS": False,
    }
    assert webview.create_args["js_api"] is None
    assert webview.create_args["url"] == "http://127.0.0.1:8766/"
    assert webview.start_args == {
        "gui": "edgechromium",
        "debug": False,
        "http_server": False,
        "private_mode": True,
    }
    assert webview.allowed_args.Cancel is False
    assert webview.blocked_args.Cancel is True
    assert timer.disposed is True
    assert timer.Tick.callbacks == []
    assert webview.window.native.webview.CoreWebView2InitializationCompleted.callbacks == []


def test_webview_runtime_failure_closes_window_with_browser_fallback_guidance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    webview = _FakeWebView(initialization_succeeds=False)
    timer = _install_fake_initialization_timer(monkeypatch, webview)
    notices = []

    assert not desktop_app._run_window(
        webview,
        "http://127.0.0.1:8766/",
        8766,
        lambda *args: notices.append(args),
    )

    assert webview.window.native.close_count == 1
    assert "--browser" in notices[0][1]
    assert "不会自动下载" in notices[0][1]
    assert timer.disposed is True
    assert timer.Tick.callbacks == []


def test_webview_init_timeout_closes_window_without_claiming_runtime_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    webview = _FakeWebView(
        initialization_succeeds=False,
        emit_initialization_event=False,
    )
    timer = _install_fake_initialization_timer(monkeypatch, webview)
    monkeypatch.setattr(desktop_app, "_WEBVIEW_INIT_TIMEOUT_SECONDS", 0)
    notices = []

    assert not desktop_app._run_window(
        webview,
        "http://127.0.0.1:8766/",
        8766,
        lambda *args: notices.append(args),
    )

    assert webview.window.native.close_count == 1
    assert "未能在 30 秒内完成初始化" in notices[0][1]
    assert "--browser" in notices[0][1]
    assert timer.disposed is True


def test_webview_waits_for_slow_initialization_before_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    webview = _FakeWebView()
    timer = _install_fake_initialization_timer(monkeypatch, webview)
    monotonic_values = iter((100.0, 129.9))
    monkeypatch.setattr(desktop_app.time, "monotonic", lambda: next(monotonic_values))
    notices = []

    assert desktop_app._run_window(
        webview,
        "http://127.0.0.1:8766/",
        8766,
        lambda *args: notices.append(args),
    )

    assert notices == []
    assert webview.window.native.close_count == 0
    assert timer.disposed is True
    assert timer.Tick.callbacks == []


def test_user_close_before_initialization_is_not_reported_as_runtime_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    webview = _FakeWebView(close_before_initialization=True)
    timer = _install_fake_initialization_timer(monkeypatch, webview)
    notices = []

    assert desktop_app._run_window(
        webview,
        "http://127.0.0.1:8766/",
        8766,
        lambda *args: notices.append(args),
    )

    assert notices == []
    assert timer.disposed is True
    assert timer.Tick.callbacks == []


@pytest.mark.parametrize(
    ("initialization_succeeds", "raise_during_start", "expected_exit"),
    [(True, False, 0), (False, False, 1), (True, True, 1)],
)
def test_main_stops_server_after_window_exit_or_webview_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    initialization_succeeds: bool,
    raise_during_start: bool,
    expected_exit: int,
) -> None:
    events = []
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    webview = _FakeWebView(initialization_succeeds=initialization_succeeds)
    timer = _install_fake_initialization_timer(monkeypatch, webview)
    start_window = webview.start

    def run_window(**kwargs):
        if raise_during_start:
            webview.window.events.before_show.emit()
            raise RuntimeError("synthetic startup failure")
        start_window(**kwargs)
        events.append("window-exit")

    webview.start = run_window
    monkeypatch.setattr(desktop_app, "load_dotenv", lambda *args, **kwargs: None)
    monkeypatch.setattr(desktop_app, "_resolve_frontend_dist", lambda: tmp_path / "dist")
    monkeypatch.setattr(desktop_app, "_import_webview", lambda: webview)
    monkeypatch.setattr(
        desktop_app,
        "_start_server",
        lambda *_args, **_kwargs: (object(), object(), [listener]),
    )

    def stop_server(_server, _thread, listeners):
        for owned_listener in listeners:
            owned_listener.close()
        events.append("server-stop")

    monkeypatch.setattr(
        desktop_app,
        "_stop_server",
        stop_server,
    )

    def notify(title, message):
        events.append(("notice", title, message))
        if expected_exit:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as rebound:
                rebound.bind(("127.0.0.1", port))
            events.append("port-released-at-notice")

    monkeypatch.setattr(desktop_app, "_native_notifier", notify)

    assert desktop_app.main(
        ["--project-root", str(tmp_path), "--port", str(port)]
    ) == expected_exit

    if expected_exit:
        notice_index = next(
            index
            for index, entry in enumerate(events)
            if isinstance(entry, tuple) and entry[0] == "notice"
        )
        assert events.index("server-stop") < notice_index
        assert "port-released-at-notice" in events
        assert timer.disposed is True
        if raise_during_start:
            notice = next(entry for entry in events if isinstance(entry, tuple) and entry[0] == "notice")
            assert "桌面视图初始化失败" in notice[2]
            assert "初始化失败。请安装 Microsoft Edge WebView2 Runtime" not in notice[2]
        else:
            notice = next(entry for entry in events if isinstance(entry, tuple) and entry[0] == "notice")
            assert "WebView2 初始化失败" in notice[2]
    else:
        assert events[-1] == "server-stop"
        assert events.index("window-exit") < events.index("server-stop")
        assert not any(isinstance(entry, tuple) and entry[0] == "notice" for entry in events)
        assert timer.disposed is True


def test_browser_fallback_holds_server_until_user_confirms_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    events = []
    project_root = tmp_path / "user-data"
    monkeypatch.setattr(desktop_app, "load_dotenv", lambda *args, **kwargs: None)
    monkeypatch.setattr(desktop_app, "_resolve_frontend_dist", lambda: tmp_path / "dist")
    monkeypatch.setattr(
        desktop_app,
        "_start_server",
        lambda *_args, **_kwargs: (object(), object(), []),
    )
    monkeypatch.setattr(
        desktop_app,
        "_stop_server",
        lambda *_args: events.append("stop"),
    )
    monkeypatch.setattr(
        desktop_app.webbrowser,
        "open",
        lambda url, new: events.append(("open", url, new)) or True,
    )
    monkeypatch.setattr(
        desktop_app,
        "_native_notifier",
        lambda title, message: events.append(("prompt", title, message)),
    )
    monkeypatch.setattr(
        desktop_app,
        "_import_webview",
        lambda: pytest.fail("browser fallback must not import pywebview"),
    )

    result = desktop_app.main(
        ["--browser", "--project-root", str(project_root), "--port", "18766"]
    )

    assert result == 0
    assert events[0] == ("open", "http://127.0.0.1:18766/", 2)
    assert events[1][0:2] == ("prompt", "浏览器应用运行中")
    assert "保持此提示框打开" in events[1][2]
    assert "点击“确定”退出" in events[1][2]
    assert events[2] == "stop"


def test_browser_launch_failure_still_stops_owned_server(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    events = []
    monkeypatch.setattr(desktop_app, "load_dotenv", lambda *args, **kwargs: None)
    monkeypatch.setattr(desktop_app, "_resolve_frontend_dist", lambda: tmp_path / "dist")
    monkeypatch.setattr(
        desktop_app,
        "_start_server",
        lambda *_args, **_kwargs: (object(), object(), []),
    )
    monkeypatch.setattr(
        desktop_app,
        "_stop_server",
        lambda *_args: events.append("stop"),
    )
    monkeypatch.setattr(desktop_app.webbrowser, "open", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(
        desktop_app,
        "_native_notifier",
        lambda title, message: events.append((title, message)),
    )

    result = desktop_app.main(["--browser", "--project-root", str(tmp_path)])

    assert result == 1
    assert events[0] == "stop"
    assert "无法启动系统浏览器" in events[1][1]


def test_desktop_server_serves_and_releases_only_its_bound_port(tmp_path: Path) -> None:
    dist = _frontend_dist(tmp_path)
    port = _free_loopback_port()
    server, thread, listeners = desktop_app._start_server(dist, tmp_path, port)

    try:
        assert thread.daemon is False
        with urlopen(desktop_app._app_url(port), timeout=5) as response:
            assert response.status == 200
            assert b"project-health-session" in response.read()
    finally:
        desktop_app._stop_server(server, thread, listeners)

    assert not thread.is_alive()
    assert server.should_exit is True
    assert all(listener.fileno() == -1 for listener in listeners)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as rebound:
        rebound.bind(("127.0.0.1", port))


def test_occupied_port_is_not_taken_over_or_closed(tmp_path: Path) -> None:
    occupied = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    occupied.bind(("127.0.0.1", 0))
    occupied.listen(1)
    port = occupied.getsockname()[1]
    try:
        with pytest.raises(LocalAppError) as error:
            desktop_app._start_server(tmp_path / "missing", tmp_path, port)
        assert error.value.code == "port_in_use"
        assert occupied.fileno() >= 0
        assert occupied.getsockname()[1] == port
    finally:
        occupied.close()


def test_main_does_not_log_or_display_raw_exception_details(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    secret_marker = "absolute-path-or-token-sentinel"
    notices = []
    monkeypatch.setattr(desktop_app, "load_dotenv", lambda *args, **kwargs: None)
    monkeypatch.setattr(desktop_app, "_resolve_frontend_dist", lambda: tmp_path / "dist")
    monkeypatch.setattr(
        desktop_app,
        "_start_server",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError(secret_marker)),
    )
    monkeypatch.setattr(desktop_app, "_native_notifier", lambda *args: notices.append(args))

    assert desktop_app.main(["--project-root", str(tmp_path)]) == 1

    assert secret_marker not in caplog.text
    assert secret_marker not in repr(notices)
