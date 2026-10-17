from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit
from urllib.request import urlopen

import pytest

from project_health import desktop_app
from project_health.api.control import (
    ControlRuntime,
    InvalidWorkspaceSelection,
    WorkspaceBusyError,
)
from project_health.application import AnalysisPaths, JobStore, SerialJobRunner
from project_health.local_app import LocalAppError


def _frontend_dist(root: Path) -> Path:
    dist = root / "frontend" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(
        '<!doctype html><html><head><meta name="project-health-session" content="">'
        '<meta name="project-health-commit-time-basis" content="1"></head></html>',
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

    remembered = tmp_path / "remembered"
    assert desktop_app._resolve_project_root(
        None,
        environ={"LOCALAPPDATA": str(local_app_data)},
        remembered_root=remembered,
        frozen=True,
    ) == remembered.resolve()
    assert desktop_app._resolve_project_root(
        None,
        environ={"PROJECT_HEALTH_HOME": str(configured)},
        remembered_root=remembered,
        frozen=True,
    ) == configured.resolve()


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


def test_frozen_restart_requests_a_fresh_pyinstaller_onefile_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    launches = []
    original_environment = {"KEEP_VALUE": "before-dotenv"}
    monkeypatch.setattr(
        desktop_app.subprocess,
        "Popen",
        lambda command, **kwargs: launches.append((command, kwargs)),
    )

    assert desktop_app._spawn_desktop(
        tmp_path,
        8766,
        original_environment,
        frozen=True,
    )

    command, kwargs = launches[0]
    assert command[1:] == ["--project-root", str(tmp_path), "--port", "8766"]
    assert kwargs["env"]["KEEP_VALUE"] == "before-dotenv"
    assert kwargs["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    assert "PYINSTALLER_RESET_ENVIRONMENT" not in original_environment


def test_remembered_workspace_preference_contains_only_nonsecret_root(
    tmp_path: Path,
) -> None:
    local_app_data = tmp_path / "local-app-data"
    root = tmp_path / "selected-workspace"
    root.mkdir()
    environ = {"LOCALAPPDATA": str(local_app_data)}

    assert desktop_app._save_remembered_root(root, environ)
    preference_path = desktop_app._workspace_preference_path(environ)
    assert preference_path is not None
    assert desktop_app._load_remembered_root(environ) == root.resolve()
    assert json.loads(preference_path.read_text(encoding="utf-8")) == {
        "schema_version": 1,
        "workspace_root": str(root.resolve()),
    }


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
            get_current_url=lambda: self.create_args["url"],
            create_file_dialog=lambda *_args, **_kwargs: None,
            destroy=lambda: None,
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


def _desktop_bridge(tmp_path: Path, runtime, selected_path: Path | None = None):
    webview = SimpleNamespace(FileDialog=SimpleNamespace(FOLDER=20))
    selected = [str(selected_path)] if selected_path is not None else None
    window = SimpleNamespace(
        get_current_url=lambda: "http://127.0.0.1:8766/",
        create_file_dialog=lambda *_args, **_kwargs: selected,
        destroy=lambda: None,
    )
    session = desktop_app._DesktopSession(
        original_environment={"LOCALAPPDATA": str(tmp_path / "local-app-data")}
    )
    bridge = desktop_app.DesktopBridge(
        webview,
        runtime,
        8766,
        tmp_path,
        session,
    )
    bridge._bind_window(window)
    return bridge, session, window


def test_native_view_preferences_are_bound_to_the_current_workspace_and_origin(tmp_path: Path) -> None:
    workspace_id = "workspace-" + "a" * 64

    class Runtime:
        def workspace_status(self, runs):
            assert runs == []
            return {"workspace": {"id": workspace_id}}

    bridge, session, window = _desktop_bridge(tmp_path, Runtime())
    payload = {
        "version": 1, "workspaceId": workspace_id,
        "runIdentity": "acme/demo::run-1",
        "periodRange": {"startPeriod": "2025-01", "endPeriod": "2025-02"},
        "view": "workspace", "tab": "data", "search": "demo",
    }
    assert bridge.load_view_preferences(workspace_id) == {"status": "loaded", "preferences": None}
    assert bridge.save_view_preferences(workspace_id, payload) == {"status": "saved"}
    assert bridge.load_view_preferences(workspace_id)["preferences"] == payload
    wrong_id = "workspace-" + "b" * 64
    for method, args in (
        (bridge.load_view_preferences, (wrong_id,)),
        (bridge.save_view_preferences, (wrong_id, payload)),
        (bridge.clear_view_preferences, (wrong_id,)),
    ):
        assert method(*args)["code"] == "workspace_mismatch"
    window.get_current_url = lambda: "https://example.com/"
    assert bridge.clear_view_preferences(workspace_id)["code"] == "unauthorized_origin"
    assert bridge.load_view_preferences(workspace_id)["code"] == "unauthorized_origin"
    window.get_current_url = lambda: "http://127.0.0.1:8766/"
    session.restart_root = tmp_path / "next"
    assert bridge.clear_view_preferences(workspace_id)["code"] == "workspace_unavailable"
    session.restart_root = None
    assert bridge.load_view_preferences(workspace_id)["preferences"] == payload
    assert bridge.clear_view_preferences(workspace_id) == {"status": "cleared"}
    assert bridge.load_view_preferences(workspace_id)["preferences"] is None


def test_native_view_preferences_do_not_expose_storage_failure_details(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace_id = "workspace-" + "a" * 64
    runtime = SimpleNamespace(workspace_status=lambda _: {"workspace": {"id": workspace_id}})
    bridge, _session, _window = _desktop_bridge(tmp_path, runtime)

    def failed(*_args):
        raise desktop_app.ViewPreferenceError("safe_failure") from OSError("private-path-token")

    monkeypatch.setattr(desktop_app, "load_view_preferences", failed)
    monkeypatch.setattr(desktop_app, "save_view_preferences", failed)
    monkeypatch.setattr(desktop_app, "clear_view_preferences", failed)
    responses = [bridge.load_view_preferences(workspace_id),
                 bridge.save_view_preferences(workspace_id, {}),
                 bridge.clear_view_preferences(workspace_id)]
    assert all(item["status"] == "failed" for item in responses)
    assert "private-path-token" not in repr(responses)


def test_native_library_metadata_is_bound_to_workspace_origin_and_original_environment(tmp_path: Path) -> None:
    workspace_id = "workspace-" + "a" * 64
    runtime = SimpleNamespace(workspace_status=lambda _: {"workspace": {"id": workspace_id}})
    bridge, session, window = _desktop_bridge(tmp_path, runtime)
    payload = {"version": 1, "workspaceId": workspace_id,
               "repositories": {"legacy:github:acme/demo": {"favorite": True, "alias": "样本 {{原样}}"}},
               "runs": {"acme/demo::run-1": {"note": "离线核对"}}}
    assert bridge.load_library_metadata(workspace_id) == {"status": "loaded", "metadata": None}
    assert bridge.save_library_metadata(workspace_id, payload) == {"status": "saved"}
    assert bridge.load_library_metadata(workspace_id)["metadata"] == payload
    wrong_id = "workspace-" + "b" * 64
    for method, args in ((bridge.load_library_metadata, (wrong_id,)),
                         (bridge.save_library_metadata, (wrong_id, payload)),
                         (bridge.clear_library_metadata, (wrong_id,))):
        assert method(*args)["code"] == "workspace_mismatch"
    window.get_current_url = lambda: "https://example.com/"
    assert bridge.clear_library_metadata(workspace_id)["code"] == "unauthorized_origin"
    window.get_current_url = lambda: "http://127.0.0.1:8766/"
    session.restart_root = tmp_path / "next"
    assert bridge.clear_library_metadata(workspace_id)["code"] == "workspace_unavailable"
    session.restart_root = None
    assert bridge.load_library_metadata(workspace_id)["metadata"] == payload
    assert bridge.clear_library_metadata(workspace_id) == {"status": "cleared"}
    assert bridge.load_library_metadata(workspace_id)["metadata"] is None


def test_native_library_metadata_storage_failure_preserves_safe_messages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace_id = "workspace-" + "a" * 64
    runtime = SimpleNamespace(workspace_status=lambda _: {"workspace": {"id": workspace_id}})
    bridge, _session, _window = _desktop_bridge(tmp_path, runtime)

    def failed(*_args):
        raise desktop_app.LibraryMetadataError("safe_failure") from OSError("private-path-token")

    for name in ("load_library_metadata", "save_library_metadata", "clear_library_metadata"):
        monkeypatch.setattr(desktop_app, name, failed)
    responses = [bridge.load_library_metadata(workspace_id), bridge.save_library_metadata(workspace_id, {}),
                 bridge.clear_library_metadata(workspace_id)]
    assert all(item["status"] == "failed" for item in responses)
    assert "private-path-token" not in repr(responses)


def test_native_source_chooser_returns_only_a_windowless_opaque_ticket(
    tmp_path: Path,
) -> None:
    selected = tmp_path / "curated-source"
    selected.mkdir()
    calls = []

    class Runtime:
        def register_curated_source(self, path):
            calls.append(path)
            return "opaque-source-ticket"

    bridge, _session, window = _desktop_bridge(tmp_path, Runtime(), selected)

    result = bridge.select_curated_source()

    assert result == {"status": "selected", "selection_id": "opaque-source-ticket"}
    assert calls == [selected]
    assert str(selected) not in repr(result)
    assert window.create_file_dialog


@pytest.mark.skipif(os.name != "nt", reason="requires an isolated Windows directory junction")
def test_native_junction_root_keeps_path_evidence_and_is_rejected_before_writes(
    tmp_path: Path,
) -> None:
    outside = tmp_path / "outside-source"
    outside.mkdir()
    selected = tmp_path / "selected-junction"
    result = subprocess.run(
        f'mklink /J "{selected}" "{outside}"',
        shell=True,
        capture_output=True,
        text=True,
        encoding="mbcs",
    )
    if result.returncode != 0:
        pytest.skip("Windows could not create an isolated junction in the temp directory")

    workspace = tmp_path / "workspace"
    paths = AnalysisPaths(
        raw_root=workspace / "data" / "raw",
        processed_root=workspace / "data" / "processed",
        curated_root=workspace / "data" / "curated",
        reports_root=workspace / "data" / "reports" / "batch_pipeline",
    )
    control_runtime = ControlRuntime(
        runner=SerialJobRunner(JobStore(workspace / "data" / "runtime" / "jobs"), paths=paths),
        session_token="test-session-token-0123456789abcdef",
        allowed_hosts=frozenset({"127.0.0.1:8766"}),
        allowed_origins=frozenset({"http://127.0.0.1:8766"}),
    )
    before = sorted(path.relative_to(workspace) for path in workspace.rglob("*"))
    registrations: list[tuple[str, Path]] = []

    class RuntimeProxy:
        def register_curated_source(self, path: Path) -> str:
            registrations.append(("source", path))
            return control_runtime.register_curated_source(path)

        def register_workspace_selection(self, path: Path, *, window_key: str) -> str:
            registrations.append(("workspace", path))
            return control_runtime.register_workspace_selection(path, window_key)

    bridge, _session, _window = _desktop_bridge(tmp_path, RuntimeProxy(), selected)

    source_result = bridge.select_curated_source()
    workspace_result = bridge.select_workspace()

    assert source_result["status"] == "failed"
    assert source_result["code"] == "selection_failed"
    assert workspace_result["status"] == "failed"
    assert workspace_result["code"] == "selection_failed"
    assert registrations == [("source", selected), ("workspace", selected)]
    assert control_runtime._curated_sources == {}
    assert control_runtime._workspace_selections == {}
    assert sorted(path.relative_to(workspace) for path in workspace.rglob("*")) == before
    assert list(outside.iterdir()) == []


def test_native_dialog_failure_is_not_reported_as_user_cancellation(
    tmp_path: Path,
) -> None:
    class Runtime:
        def register_curated_source(self, *_args, **_kwargs):
            pytest.fail("a failed directory chooser must not register a ticket")

    bridge, _session, window = _desktop_bridge(tmp_path, Runtime())

    def fail_to_open(*_args, **_kwargs):
        raise RuntimeError("private native dialog failure")

    window.create_file_dialog = fail_to_open

    result = bridge.select_curated_source()

    assert result == {
        "status": "failed",
        "code": "native_dialog_failed",
        "message": "无法打开系统目录选择器，请稍后重试。",
    }


def test_native_workspace_selection_and_activation_use_opaque_window_bound_ids(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    selected = tmp_path / "my-workspace"
    selected.mkdir()
    calls = []

    class Runtime:
        def register_workspace_selection(self, path, *, window_key):
            calls.append(("select", path, window_key))
            return "opaque-workspace-ticket"

        def activate_workspace_if_idle(self, selection_id, *, window_key):
            calls.append(("activate", selection_id, window_key))
            raise WorkspaceBusyError("private runtime details")

    bridge, session, _window = _desktop_bridge(tmp_path, Runtime(), selected)
    close_requests = []
    monkeypatch.setattr(bridge, "_schedule_window_close", lambda: close_requests.append(True))

    selection = bridge.select_workspace()
    activation = bridge.activate_workspace(selection["selection_id"])

    assert selection == {
        "status": "selected",
        "selection_id": "opaque-workspace-ticket",
        "name": "my-workspace",
    }
    assert str(selected) not in repr(selection)
    assert activation == {
        "status": "blocked",
        "code": "workspace_busy",
        "message": "当前工作区操作暂不可用；请刷新状态后重试。",
    }
    assert calls[0][0:2] == ("select", selected.resolve())
    assert calls[0][2] == calls[1][2] == bridge._window_key
    assert calls[1][1] == "opaque-workspace-ticket"
    assert session.restart_root is None
    assert close_requests == []


def test_expired_workspace_ticket_is_reported_as_resolve_and_requires_reselection(
    tmp_path: Path,
) -> None:
    class Runtime:
        def activate_workspace_if_idle(self, *_args, **_kwargs):
            raise InvalidWorkspaceSelection("private path or ticket details")

    bridge, session, _window = _desktop_bridge(tmp_path, Runtime())

    result = bridge.activate_workspace("expired-ticket")

    assert result == {
        "status": "failed",
        "code": "selection_not_found",
        "message": "工作区选择已失效，请重新选择。",
    }
    assert session.restart_root is None


def test_workspace_activation_requires_the_current_exact_app_origin(
    tmp_path: Path,
) -> None:
    class Runtime:
        def activate_workspace_if_idle(self, *_args, **_kwargs):
            pytest.fail("a foreign-origin page must not activate a workspace")

    bridge, _session, window = _desktop_bridge(tmp_path, Runtime())
    window.get_current_url = lambda: "http://127.0.0.1:8765/"

    result = bridge.activate_workspace("opaque-ticket")

    assert result == {
        "status": "failed",
        "code": "unauthorized_origin",
        "message": "请从本应用窗口操作。",
    }


def test_successful_workspace_activation_saves_then_requests_relaunch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "next-workspace"
    target.mkdir()
    calls = []

    class Runtime:
        def activate_workspace_if_idle(self, selection_id, *, window_key):
            calls.append((selection_id, window_key))
            return target

    bridge, session, _window = _desktop_bridge(tmp_path, Runtime())
    close_requests = []
    monkeypatch.setattr(bridge, "_schedule_window_close", lambda: close_requests.append(True))
    monkeypatch.setattr(
        desktop_app,
        "_save_remembered_root",
        lambda root, environ: calls.append((root, environ)) or True,
    )

    result = bridge.activate_workspace("opaque-ticket")

    assert result["status"] == "restarting"
    assert str(target) not in result["message"]
    assert session.restart_root == target.resolve()
    assert calls[0] == ("opaque-ticket", bridge._window_key)
    assert calls[1][0] == target.resolve()
    assert close_requests == [True]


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
    bridge = webview.create_args["js_api"]
    assert isinstance(bridge, desktop_app.DesktopBridge)
    assert {
        name for name in dir(bridge) if not name.startswith("_")
    } == {
        "activate_workspace", "select_curated_source", "select_workspace", "save_report",
        "load_view_preferences", "save_view_preferences", "clear_view_preferences",
        "load_library_metadata", "save_library_metadata", "clear_library_metadata",
        # R3-08 归档功能有意新增的原生文件桥方法（8f82851）
        "choose_archive_file", "save_curated_archive",
    }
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


def test_workspace_restart_waits_for_server_shutdown_and_uses_prel_dotenv_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    old_root = tmp_path / "old-workspace"
    new_root = tmp_path / "new-workspace"
    old_root.mkdir()
    new_root.mkdir()
    events = []
    monkeypatch.setenv("PLAN60_ORIGINAL_ENV_SENTINEL", "original")
    monkeypatch.delenv("PLAN60_DOTENV_SENTINEL", raising=False)
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setattr(
        desktop_app,
        "load_dotenv",
        lambda *_args, **_kwargs: os.environ.__setitem__(
            "PLAN60_DOTENV_SENTINEL", "must-not-inherit"
        ),
    )
    monkeypatch.setattr(desktop_app, "_resolve_frontend_dist", lambda: tmp_path / "dist")
    monkeypatch.setattr(desktop_app, "_import_webview", lambda: object())
    monkeypatch.setattr(desktop_app, "_configure_webview", lambda *_args: None)
    monkeypatch.setattr(
        desktop_app,
        "_start_server",
        lambda *_args, **_kwargs: (object(), object(), []),
    )

    def close_window(*_args, session, **_kwargs):
        session.restart_root = new_root
        events.append("window-closed")
        return True

    def stop_server(*_args):
        events.append("server-stopped-and-joined")

    def spawn(root, port, environment, *, frozen):
        events.append(("spawn", root, port, environment, frozen))
        return True

    monkeypatch.setattr(desktop_app, "_run_window", close_window)
    monkeypatch.setattr(desktop_app, "_stop_server", stop_server)
    monkeypatch.setattr(desktop_app, "_spawn_desktop", spawn)
    monkeypatch.setattr(desktop_app, "_native_notifier", lambda *_args: None)

    assert desktop_app.main(["--project-root", str(old_root)]) == 0

    assert events[0] == "window-closed"
    assert events[1] == "server-stopped-and-joined"
    assert events[2][0:3] == ("spawn", new_root, desktop_app.DEFAULT_DESKTOP_PORT)
    assert events[2][3]["PLAN60_ORIGINAL_ENV_SENTINEL"] == "original"
    assert "PLAN60_DOTENV_SENTINEL" not in events[2][3]
    assert events[2][4] is False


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
        assert server.config.app.state.control_runtime is not None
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
