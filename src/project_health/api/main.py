"""Minimal local API entry point for the project skeleton."""

from fastapi import FastAPI
from fastapi import HTTPException
from pydantic import BaseModel

from .curated import (
    CuratedDataError,
    get_health,
    get_metrics,
    get_summary,
    list_runs,
)


class RunListItem(BaseModel):
    repo: str
    source_run_id: str
    period_start: str | None
    period_end: str | None
    period_count: int
    health_available: bool


class RunListResponse(BaseModel):
    items: list[RunListItem]


class MetricsResponse(BaseModel):
    repo: str
    source_run_id: str
    period_start: str | None
    period_end: str | None
    period_count: int
    items: list[dict[str, object]]

app = FastAPI(
    title="Open Source Project Health API",
    version="0.1.0",
    description="Local development API for project activity and health analysis.",
)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Return a lightweight readiness response."""

    return {"status": "ok"}


def _handle_curated_error(error: CuratedDataError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.detail)


@app.get("/api/v1/runs", response_model=RunListResponse, tags=["curated"])
def curated_runs() -> RunListResponse:
    """List complete curated metric runs."""

    try:
        return RunListResponse(items=list_runs())
    except CuratedDataError as exc:
        raise _handle_curated_error(exc) from exc


@app.get(
    "/api/v1/projects/{owner}/{repo}/runs/{run_id}/summary",
    response_model=dict[str, object],
    tags=["curated"],
)
def curated_summary(owner: str, repo: str, run_id: str) -> dict[str, object]:
    """Return one curated run summary."""

    try:
        return get_summary(owner, repo, run_id)
    except CuratedDataError as exc:
        raise _handle_curated_error(exc) from exc


@app.get(
    "/api/v1/projects/{owner}/{repo}/runs/{run_id}/metrics",
    response_model=MetricsResponse,
    tags=["curated"],
)
def curated_metrics(
    owner: str,
    repo: str,
    run_id: str,
    start_period: str | None = None,
    end_period: str | None = None,
) -> MetricsResponse:
    """Return monthly metrics for an optional inclusive period range."""

    try:
        return MetricsResponse(
            **get_metrics(owner, repo, run_id, start_period, end_period)
        )
    except CuratedDataError as exc:
        raise _handle_curated_error(exc) from exc


@app.get(
    "/api/v1/projects/{owner}/{repo}/runs/{run_id}/health",
    response_model=dict[str, object],
    tags=["curated"],
)
def curated_health(
    owner: str,
    repo: str,
    run_id: str,
    start_period: str | None = None,
    end_period: str | None = None,
) -> dict[str, object]:
    """Return health data for an optional inclusive period range."""

    try:
        return get_health(owner, repo, run_id, start_period, end_period)
    except CuratedDataError as exc:
        raise _handle_curated_error(exc) from exc
