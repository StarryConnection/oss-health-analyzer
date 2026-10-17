from __future__ import annotations

import asyncio
import os
from pathlib import Path
import re
import socket
from typing import Any

import pytest
from fastapi.testclient import TestClient

from project_health import local_app
from project_health.api.control import SESSION_HEADER


SESSION_META = re.compile(
    r'<meta\s+name="project-health-session"\s+content="([^"]*)"\s*/?>'
)


def frontend_dist(tmp_path: Path) -> Path:
    dist = tmp_path / "frontend" / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text(
        '<!doctype html><html><head><meta name="project-health-session" content="">'
        '<meta name="project-health-commit-time-basis" content="1">'
        "</head><body><div id=app></div></body></html>",
        encoding="utf-8",
    )
    (assets / "app.js").write_text("window.ready = true", encoding="utf-8")
    return dist


@pytest.mark.parametrize("replacement", ["", '<meta name="project-health-commit-time-basis" content="0">',
                                        '<meta name="project-health-commit-time-basis" content="2">',
                                        '<meta name="project-health-commit-time-basis" content="1">' * 2,
                                        '<!-- <meta name="project-health-commit-time-basis" content="1"> -->',
                                        '<script>const fake = \'<meta name="project-health-commit-time-basis" content="1">\';</script>',
                                        '<meta name="project-health-commit-time-basis" content="1" content="0">',
                                        '<meta name="project-health-commit-time-basis" name="project-health-commit-time-basis" content="1">',
                                        '<template><meta name="project-health-commit-time-basis" content="1"></template>',
                                        '<div><meta name="project-health-commit-time-basis" content="1"></div>'])
def test_local_app_refuses_stale_or_ambiguous_frontend_contract_without_writes(tmp_path, replacement):
    dist = frontend_dist(tmp_path)
    index = dist / "index.html"
    original = index.read_text(encoding="utf-8").replace('<meta name="project-health-commit-time-basis" content="1">', replacement)
    index.write_text(original, encoding="utf-8")
    with pytest.raises(local_app.LocalAppError) as error:
        local_app._create_local_application(dist, host="127.0.0.1", port=18760, project_root=tmp_path)
    assert error.value.code == "frontend_contract_unsupported"
    assert "--frontend-dist" in error.value.safe_message
    assert index.read_text(encoding="utf-8") == original
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize("tag", ['<META content="1" name="PROJECT-HEALTH-COMMIT-TIME-BASIS">',
                                  '<meta name=project-health-commit-time-basis content=1>'])
def test_frontend_contract_uses_html_attributes_not_serialization_style(tag):
    parser = local_app._FrontendContractParser()
    parser.feed("<html><head>" + tag + "</head></html>")
    parser.close()
    assert parser.versions == ["1"]


def test_local_application_passes_optional_model_config_to_runner(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dist = frontend_dist(tmp_path)
    model_config = tmp_path / "config" / "health_models.json"
    seen: list[dict[str, Any]] = []
    serial_runner = local_app.SerialJobRunner

    def capture_model_config(*args: Any, **kwargs: Any) -> Any:
        seen.append(kwargs)
        return serial_runner(*args, **kwargs)

    monkeypatch.setattr(local_app, "SerialJobRunner", capture_model_config)
    monkeypatch.chdir(tmp_path)
    local_app._create_local_application(
        dist,
        host="127.0.0.1",
        port=18760,
        project_root=tmp_path,
        model_config=model_config,
    )
    local_app.create_local_application(dist, port=18761, model_config=model_config)

    assert [item["model_config"] for item in seen] == [model_config, model_config]
    assert all(
        item["paths"].curated_root == tmp_path / "data" / "curated"
        for item in seen
    )


def test_local_application_serves_index_assets_and_existing_apis(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    dist = frontend_dist(tmp_path)
    app = local_app.create_local_application(dist, port=18761)

    with TestClient(app, base_url="http://127.0.0.1:18761") as client:
        index = client.get("/")
        assert index.status_code == 200
        assert index.headers["cache-control"] == "no-store"
        match = SESSION_META.search(index.text)
        assert match is not None
        token = match.group(1)
        assert len(token) >= 32

        assert client.get("/runs/example/client/route").text == index.text
        assert client.head("/").content == b""
        asset = client.get("/assets/app.js")
        assert asset.status_code == 200
        assert asset.text == "window.ready = true"
        assert client.get("/api/v1/not-a-route").status_code == 404
        assert client.get("/api").status_code == 404
        assert client.post("/api/v1/not-a-route").status_code == 405
        assert client.post("/api/v1/runs").status_code == 405
        assert client.get("/health/unknown").status_code == 404
        assert client.post("/health/unknown").status_code == 405
        assert client.get("/health").json() == {"status": "ok"}

        capabilities = client.get(
            "/api/v1/control/capabilities",
            headers={SESSION_HEADER: token},
        )
        assert capabilities.status_code == 200
        assert token not in capabilities.text

    assert token not in (dist / "index.html").read_text(encoding="utf-8")
    captured = capsys.readouterr()
    assert token not in captured.out + captured.err
    assert all(
        token not in file.read_text(encoding="utf-8")
        for file in tmp_path.rglob("*")
        if file.is_file()
    )


def test_local_application_enforces_session_host_and_origin_boundaries(
    tmp_path: Path,
) -> None:
    dist = frontend_dist(tmp_path)
    app = local_app._create_local_application(
        dist,
        host="127.0.0.1",
        port=18765,
        project_root=tmp_path,
    )
    payload = {
        "repositories": ["https://github.com/fastapi/fastapi"],
        "since": "2025-01-01",
        "until": "2025-12-31",
        "per_page": 50,
        "max_pages": 20,
    }

    with TestClient(app, base_url="http://127.0.0.1:18765") as client:
        index = client.get("/")
        match = SESSION_META.search(index.text)
        assert match is not None
        token = match.group(1)
        endpoint = "/api/v1/control/capabilities"

        assert client.get(endpoint).status_code == 401
        assert client.get(endpoint, headers={SESSION_HEADER: "x" * 40}).status_code == 401
        assert client.get(
            endpoint,
            headers={
                SESSION_HEADER: token,
                "Host": "evil.example",
                "X-Forwarded-Host": "127.0.0.1:18765",
            },
        ).status_code == 403
        assert client.get(
            endpoint,
            headers={SESSION_HEADER: token, "Origin": "http://evil.example"},
        ).status_code == 403

        capabilities = client.get(endpoint, headers={SESSION_HEADER: token})
        assert capabilities.status_code == 200
        assert capabilities.json()["runner_active"] is False

        no_origin = client.post(
            "/api/v1/control/preflight",
            headers={SESSION_HEADER: token},
            json=payload,
        )
        assert no_origin.status_code == 403
        valid = client.post(
            "/api/v1/control/preflight",
            headers={
                SESSION_HEADER: token,
                "Origin": "http://127.0.0.1:18765",
            },
            json=payload,
        )
        assert valid.status_code == 200
        assert valid.json()["network_checked"] is False

        after = client.get(endpoint, headers={SESSION_HEADER: token})
        assert after.json()["runner_active"] is False


@pytest.mark.parametrize(
    "request_path",
    [
        "/assets/%2e%2e/%2e%2e/outside-secret.txt",
        "/assets/..%2f..%2foutside-secret.txt",
        "/assets/%2e%2e%5coutside-secret.txt",
        "/assets/C:%5cWindows%5cwin.ini",
    ],
)
def test_static_asset_requests_cannot_escape_the_dist_directory(
    tmp_path: Path,
    request_path: str,
) -> None:
    secret = "outside-dist-secret-value"
    (tmp_path / "outside-secret.txt").write_text(secret, encoding="utf-8")
    dist = frontend_dist(tmp_path)
    app = local_app._create_local_application(
        dist,
        host="127.0.0.1",
        port=18766,
        project_root=tmp_path,
    )

    with TestClient(app, base_url="http://127.0.0.1:18766") as client:
        response = client.get(request_path)

    assert response.status_code == 404
    assert secret not in response.text


def test_local_application_rejects_bad_host_port_and_incomplete_dist(
    tmp_path: Path,
) -> None:
    dist = frontend_dist(tmp_path)
    with pytest.raises(local_app.LocalAppError) as host_error:
        local_app.create_local_application(dist, host="0.0.0.0")
    assert host_error.value.code == "invalid_host"
    assert host_error.value.exit_code == 2

    with pytest.raises(local_app.LocalAppError) as port_error:
        local_app.create_local_application(dist, port=80)
    assert port_error.value.code == "invalid_port"

    with pytest.raises(local_app.LocalAppError) as resource_error:
        local_app.create_local_application(tmp_path / "missing", port=18762)
    assert resource_error.value.code == "frontend_resources_missing"


def test_dist_symlink_cannot_serve_files_outside_dist(tmp_path: Path) -> None:
    dist = frontend_dist(tmp_path)
    outside = tmp_path / "outside-assets"
    outside.mkdir()
    try:
        (dist / "assets").rename(dist / "assets-real")
        (dist / "assets").symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks are unavailable")

    with pytest.raises(local_app.LocalAppError) as error:
        local_app.create_local_application(dist, port=18763)
    assert error.value.code == "frontend_resources_invalid"


def test_bind_rejects_an_occupied_loopback_port() -> None:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    try:
        with pytest.raises(local_app.LocalAppError) as error:
            local_app._bind_listeners("127.0.0.1", port)
        assert error.value.code == "port_in_use"
        assert error.value.exit_code == 1
    finally:
        listener.close()


@pytest.mark.parametrize(
    ("open_browser", "expected_opened"),
    [(True, [True]), (False, [])],
)
def test_dotenv_and_browser_open_happen_only_after_uvicorn_is_ready(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    open_browser: bool,
    expected_opened: list[bool],
) -> None:
    dist = frontend_dist(tmp_path)
    # Only the explicit temporary project_root below may load this fixture.
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    (tmp_path / ".env").write_text(
        "LOCAL_APP_TEST_VALUE=loaded\nLOCAL_APP_TEST_EXISTING=file\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("LOCAL_APP_TEST_VALUE", raising=False)
    monkeypatch.setenv("LOCAL_APP_TEST_EXISTING", "process")

    class FakeSocket:
        closed = False

        def close(self) -> None:
            self.closed = True

    listener = FakeSocket()
    monkeypatch.setattr(local_app, "_bind_listeners", lambda *_: [listener])

    opened_after_ready: list[bool] = []
    server_instance: FakeServer | None = None

    def fake_open(*_: object, **__: object) -> bool:
        opened_after_ready.append(bool(server_instance and server_instance.started))
        return True

    monkeypatch.setattr(local_app.webbrowser, "open", fake_open)

    class FakeServer:
        def __init__(self, config: object) -> None:
            nonlocal server_instance
            self.config = config
            self.started = False
            self.should_exit = False
            server_instance = self

        async def serve(self, *, sockets: list[FakeSocket]) -> None:
            assert sockets == [listener]
            assert self.config.workers == 1  # type: ignore[attr-defined]
            assert self.config.proxy_headers is False  # type: ignore[attr-defined]
            assert self.config.access_log is False  # type: ignore[attr-defined]
            assert self.config.server_header is False  # type: ignore[attr-defined]
            assert not opened_after_ready
            self.started = True
            for _ in range(20):
                if opened_after_ready:
                    break
                await asyncio.sleep(0.01)
            self.should_exit = True

    monkeypatch.setattr(local_app.uvicorn, "Server", FakeServer)

    local_app.run_local_application(
        host="127.0.0.1",
        port=18764,
        open_browser=open_browser,
        project_root=tmp_path,
    )

    assert os.getenv("LOCAL_APP_TEST_VALUE") == "loaded"
    assert os.getenv("LOCAL_APP_TEST_EXISTING") == "process"
    assert opened_after_ready == expected_opened
    assert listener.closed


def test_startup_failures_never_open_a_browser(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opened: list[str] = []
    monkeypatch.setattr(
        local_app.webbrowser,
        "open",
        lambda url, **_: opened.append(url),
    )

    with pytest.raises(local_app.LocalAppError) as missing_error:
        local_app.run_local_application(project_root=tmp_path)
    assert missing_error.value.code == "frontend_resources_missing"

    frontend_dist(tmp_path)
    occupied = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    occupied.bind(("127.0.0.1", 0))
    occupied.listen(1)
    try:
        port = occupied.getsockname()[1]
        with pytest.raises(local_app.LocalAppError) as port_error:
            local_app.run_local_application(port=port, project_root=tmp_path)
        assert port_error.value.code == "port_in_use"
    finally:
        occupied.close()

    assert opened == []


def test_listener_closes_when_uvicorn_config_construction_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frontend_dist(tmp_path)
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()

    def fail_config(*_: object, **__: object) -> None:
        raise RuntimeError("config failure")

    monkeypatch.setattr(local_app.uvicorn, "Config", fail_config)
    with pytest.raises(local_app.LocalAppError) as error:
        local_app.run_local_application(
            host="127.0.0.1",
            port=port,
            open_browser=False,
            project_root=tmp_path,
        )
    assert error.value.code == "server_start_failed"

    rebound = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        rebound.bind(("127.0.0.1", port))
    finally:
        rebound.close()
