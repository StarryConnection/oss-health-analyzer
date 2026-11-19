"""Single-port, loopback-only server for the local dashboard application."""

from __future__ import annotations

import asyncio
import errno
import html
from html.parser import HTMLParser
import os
from pathlib import Path
import re
import socket
import webbrowser

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from project_health.api.control import ControlRuntime
from project_health.api.context import ProjectRootMiddleware
from project_health.api.main import create_app
from project_health.application import AnalysisPaths, JobStore, SerialJobRunner
from project_health.application.curated_import import validate_workspace_paths


DEFAULT_APP_HOST = "127.0.0.1"
DEFAULT_APP_PORT = 8765
_SESSION_META = re.compile(
    r"<meta\b(?=[^>]*\sname\s*=\s*(['\"])project-health-session\1)[^>]*>",
    re.IGNORECASE,
)
class _FrontendContractParser(HTMLParser):
    """Read real meta elements, not lookalikes in comments or script strings."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.versions: list[str | None] = []
        self.parents: list[str] = []
        self.head_seen = False
        self.body_seen = False
        self.document_head = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "head":
            self.document_head = not self.head_seen and not self.body_seen and self.parents in ([], ["html"])
            self.head_seen = True
        elif tag == "body":
            self.body_seen = True
            self.document_head = False
        if tag == "meta" and self.document_head and self.parents in (["head"], ["html", "head"]):
            names = [value.casefold() if value is not None else None for key, value in attrs if key == "name"]
            if "project-health-commit-time-basis" in names:
                contents = [value for key, value in attrs if key == "content"]
                self.versions.append(contents[0] if len(names) == len(contents) == 1 else None)
        if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}:
            self.parents.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag == "head":
            self.document_head = False
        if tag in self.parents:
            index = len(self.parents) - 1 - self.parents[::-1].index(tag)
            del self.parents[index:]


_CONTENT_ATTRIBUTE = re.compile(
    r"(?P<prefix>\scontent\s*=\s*)(?P<quote>['\"])(?P<value>.*?)(?P=quote)",
    re.IGNORECASE,
)


class LocalAppError(RuntimeError):
    """A safe, user-facing local-app configuration or startup error."""

    def __init__(
        self,
        safe_message: str,
        *,
        exit_code: int = 2,
        code: str = "local_app_error",
    ) -> None:
        super().__init__(safe_message)
        self.safe_message = safe_message
        self.exit_code = exit_code
        self.code = code


def create_local_application(
    frontend_dist: str | Path,
    host: str = DEFAULT_APP_HOST,
    port: int = DEFAULT_APP_PORT,
    model_config: Path | None = None,
) -> FastAPI:
    """Build the local UI and existing read/control APIs on one FastAPI app."""

    return _create_local_application(
        frontend_dist,
        host=host,
        port=port,
        project_root=Path.cwd(),
        model_config=model_config,
    )


def _create_local_application(
    frontend_dist: str | Path,
    *,
    host: str,
    port: int,
    project_root: Path,
    model_config: Path | None = None,
) -> FastAPI:
    _validate_host_port(host, port)
    dist = Path(frontend_dist).resolve()
    index_path = dist / "index.html"
    assets_path = dist / "assets"
    if not index_path.is_file() or not assets_path.is_dir():
        raise LocalAppError(
            "本地前端构建资源不完整；需要 frontend/dist/index.html 和 assets/。",
            code="frontend_resources_missing",
        )
    if not index_path.resolve().is_relative_to(dist) or not assets_path.resolve().is_relative_to(dist):
        raise LocalAppError(
            "本地前端构建资源必须位于 frontend/dist 内。",
            code="frontend_resources_invalid",
        )
    try:
        index_template = index_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise LocalAppError(
            "无法读取本地前端 index.html。",
            code="frontend_resources_invalid",
        ) from exc
    if len(_SESSION_META.findall(index_template)) != 1:
        raise LocalAppError(
            "本地前端 index.html 必须包含一个 project-health-session meta。",
            code="frontend_resources_invalid",
        )

    contract = _FrontendContractParser()
    contract.feed(index_template)
    contract.close()
    if contract.versions != ["1"]:
        raise LocalAppError(
            "前端构建不支持当前 Commit 时间口径契约。请构建新前端到独立目录，并用 --frontend-dist 指定；旧构建不会被替换。",
            code="frontend_contract_unsupported",
        )

    root = project_root.resolve()
    mysql_monthly_config = root / "data" / "runtime" / "monthly-mysql.env"
    paths = AnalysisPaths(
        raw_root=root / "data" / "raw",
        processed_root=root / "data" / "processed",
        curated_root=root / "data" / "curated",
        reports_root=root / "data" / "reports" / "batch_pipeline",
        projection_root=root / "data" / "monthly",
        mysql_monthly_config=mysql_monthly_config if os.path.lexists(mysql_monthly_config) else None,
    )
    try:
        validate_workspace_paths(root)
        runner = SerialJobRunner(
            JobStore(
                root / "data" / "runtime" / "jobs",
                workspace_root=root,
            ),
            paths=paths,
            model_config=model_config,
        )
        authority = _format_authority(host, port)
        runtime = ControlRuntime.create(
            runner,
            allowed_hosts=frozenset({authority}),
            allowed_origins=frozenset({f"http://{authority}"}),
            workspace_root=root,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        raise LocalAppError(
            "无法初始化本地应用运行时。",
            exit_code=1,
            code="runtime_init_failed",
        ) from exc

    application = create_app(runtime)
    application.state.control_runtime = runtime
    application.add_middleware(ProjectRootMiddleware, project_root=root)
    application.mount(
        "/assets",
        StaticFiles(directory=str(assets_path)),
        name="frontend-assets",
    )

    def index_response() -> HTMLResponse:
        rendered = _inject_session(index_template, runtime.session_token)
        return HTMLResponse(
            rendered,
            headers={"Cache-Control": "no-store"},
        )

    @application.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def frontend_index() -> HTMLResponse:
        return index_response()

    @application.api_route(
        "/{path:path}",
        methods=["GET", "HEAD"],
        include_in_schema=False,
    )
    def frontend_route(path: str) -> HTMLResponse:
        if (
            path == "api"
            or path.startswith("api/")
            or path == "health"
            or path.startswith("health/")
        ):
            raise HTTPException(status_code=404, detail="Not Found")
        return index_response()

    return application


def run_local_application(
    host: str = DEFAULT_APP_HOST,
    port: int = DEFAULT_APP_PORT,
    open_browser: bool = True,
    project_root: str | Path | None = None,
    model_config: Path | None = None,
    frontend_dist: str | Path | None = None,
) -> None:
    """Load local credentials, then serve the dashboard until shutdown."""

    _validate_host_port(host, port)
    root = Path(project_root or Path.cwd()).resolve()
    load_dotenv(root / ".env", override=False)
    frontend_dist = Path(frontend_dist) if frontend_dist is not None else root / "frontend" / "dist"
    application = _create_local_application(
        frontend_dist,
        host=host,
        port=port,
        project_root=root,
        model_config=model_config,
    )
    listeners = _bind_listeners(host, port)
    try:
        config = uvicorn.Config(
            application,
            host=host,
            port=port,
            workers=1,
            proxy_headers=False,
            access_log=False,
            server_header=False,
        )
        server = uvicorn.Server(config)
        url = f"http://{_format_authority(host, port)}"

        async def serve() -> None:
            async def open_when_ready() -> None:
                while not server.started and not server.should_exit:
                    await asyncio.sleep(0.01)
                if server.started and open_browser:
                    await asyncio.to_thread(webbrowser.open, url, new=2)

            browser_task = asyncio.create_task(open_when_ready())
            try:
                await server.serve(sockets=listeners)
            finally:
                browser_task.cancel()
                try:
                    await browser_task
                except asyncio.CancelledError:
                    pass

        asyncio.run(serve())
    except SystemExit as exc:
        raise LocalAppError(
            "本地应用服务无法启动。",
            exit_code=1,
            code="server_start_failed",
        ) from exc
    except LocalAppError:
        raise
    except OSError as exc:
        raise LocalAppError(
            "本地应用服务运行失败。",
            exit_code=1,
            code="server_start_failed",
        ) from exc
    except Exception as exc:
        raise LocalAppError(
            "本地应用服务无法启动。",
            exit_code=1,
            code="server_start_failed",
        ) from exc
    finally:
        for listener in listeners:
            listener.close()


def _validate_host_port(host: str, port: int) -> None:
    if host != DEFAULT_APP_HOST:
        raise LocalAppError(
            "本地应用仅允许绑定到 127.0.0.1。",
            code="invalid_host",
        )
    if type(port) is not int or not 1024 <= port <= 65535:
        raise LocalAppError(
            "本地应用端口必须是 1024–65535 范围内的整数。",
            code="invalid_port",
        )


def _format_authority(host: str, port: int) -> str:
    return f"{host}:{port}"


def _bind_listeners(host: str, port: int) -> list[socket.socket]:
    _validate_host_port(host, port)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        listener.bind((host, port))
        listener.listen(2048)
        listener.setblocking(False)
        return [listener]
    except OSError as exc:
        listener.close()
        if exc.errno == errno.EADDRINUSE:
            raise LocalAppError(
                f"本地端口 {port} 已被占用。",
                exit_code=1,
                code="port_in_use",
            ) from exc
        raise LocalAppError(
            "无法绑定本地应用端口。",
            exit_code=1,
            code="server_start_failed",
        ) from exc


def _inject_session(index_template: str, token: str) -> str:
    safe_token = html.escape(token, quote=True)

    def replace_meta(match: re.Match[str]) -> str:
        tag = match.group(0)
        content = _CONTENT_ATTRIBUTE.search(tag)
        if content is None:
            return f'{tag[:-1]} content="{safe_token}">'
        return _CONTENT_ATTRIBUTE.sub(
            f'{content.group("prefix")}{content.group("quote")}{safe_token}{content.group("quote")}',
            tag,
            count=1,
        )

    return _SESSION_META.sub(replace_meta, index_template, count=1)
