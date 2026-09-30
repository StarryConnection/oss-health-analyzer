"""Request-scoped paths for apps bound to one local project workspace."""

from __future__ import annotations

from contextvars import ContextVar
from pathlib import Path

from starlette.types import ASGIApp, Receive, Scope, Send


_PROJECT_ROOT: ContextVar[Path | None] = ContextVar(
    "project_health_project_root",
    default=None,
)


class ProjectRootMiddleware:
    """Bind one immutable project root to each HTTP request context."""

    def __init__(self, app: ASGIApp, *, project_root: Path) -> None:
        self.app = app
        self.project_root = Path(project_root).resolve()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        token = _PROJECT_ROOT.set(self.project_root)
        try:
            await self.app(scope, receive, send)
        finally:
            _PROJECT_ROOT.reset(token)


def current_project_root() -> Path | None:
    """Return the project root bound to this request, if any."""

    return _PROJECT_ROOT.get()
