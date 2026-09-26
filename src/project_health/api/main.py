"""FastAPI entry point for the local read-only query service."""

from fastapi import FastAPI
from fastapi import HTTPException
from pydantic import BaseModel

from .curated import CuratedDataError
from .data_access import (
    get_annotation_report,
    get_experiment_report,
    get_health,
    get_hive_report,
    get_metrics,
    get_summary,
    list_annotation_reports,
    list_experiment_reports,
    list_hive_reports,
    list_runs,
)
from .hive_query import get_monthly_metrics as query_hive_monthly_metrics
from .reports import ReportDataError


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


class ReportListItem(BaseModel):
    report_id: str
    experiment_id: str
    batch_id: str
    generated_at: str
    status: str
    provisional: bool


class ExperimentReportListItem(ReportListItem):
    repository_count: int
    eligible_repository_count: int
    excluded_repository_count: int


class AnnotationReportListItem(ReportListItem):
    usable_for_calibration: bool
    repository_count: int | None
    period_count: int | None
    expected_sample_count: int | None
    annotated_sample_count: int | None
    consensus_coverage: float | None


class ExperimentReportListResponse(BaseModel):
    items: list[ExperimentReportListItem]


class AnnotationReportListResponse(BaseModel):
    items: list[AnnotationReportListItem]


class HiveReportListItem(BaseModel):
    version: str
    report_id: str
    attempt_id: str
    generated_at: str
    status: str
    provisional: bool
    experiment_count: int
    experiment_ids: list[str]
    repository_count: int
    run_count: int
    summary_rows: int
    monthly_metric_rows: int
    metric_field_count: int
    mismatch_count: int
    source_hashes_unchanged: bool
    partial_window_period_count: int


class HiveReportListResponse(BaseModel):
    items: list[HiveReportListItem]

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


def _handle_report_error(error: ReportDataError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.detail)


@app.get("/api/v1/runs", response_model=RunListResponse, tags=["curated"])
def curated_runs() -> RunListResponse:
    """List complete curated metric runs."""

    try:
        return RunListResponse(items=list_runs())
    except CuratedDataError as exc:
        raise _handle_curated_error(exc) from exc


@app.get(
    "/api/v1/reports/experiments",
    response_model=ExperimentReportListResponse,
    tags=["reports"],
)
def experiment_reports() -> ExperimentReportListResponse:
    """List validated aggregate experiment reports."""

    try:
        return ExperimentReportListResponse(items=list_experiment_reports())
    except ReportDataError as exc:
        raise _handle_report_error(exc) from exc


@app.get(
    "/api/v1/reports/experiments/{report_id}",
    response_model=dict[str, object],
    tags=["reports"],
)
def experiment_report(report_id: str) -> dict[str, object]:
    """Return one aggregate-only experiment report."""

    try:
        return get_experiment_report(report_id)
    except ReportDataError as exc:
        raise _handle_report_error(exc) from exc


@app.get(
    "/api/v1/reports/annotations",
    response_model=AnnotationReportListResponse,
    tags=["reports"],
)
def annotation_reports() -> AnnotationReportListResponse:
    """List validated aggregate annotation reports."""

    try:
        return AnnotationReportListResponse(items=list_annotation_reports())
    except ReportDataError as exc:
        raise _handle_report_error(exc) from exc


@app.get(
    "/api/v1/reports/annotations/{report_id}",
    response_model=dict[str, object],
    tags=["reports"],
)
def annotation_report(report_id: str) -> dict[str, object]:
    """Return one aggregate-only annotation report."""

    try:
        return get_annotation_report(report_id)
    except ReportDataError as exc:
        raise _handle_report_error(exc) from exc


@app.get(
    "/api/v1/reports/hive",
    response_model=HiveReportListResponse,
    tags=["reports"],
)
def hive_reports() -> HiveReportListResponse:
    """List local aggregate Hive v1/v2 validation reports."""

    try:
        return HiveReportListResponse(items=list_hive_reports())
    except ReportDataError as exc:
        raise _handle_report_error(exc) from exc


@app.get(
    "/api/v1/reports/hive/{version}/{report_id}",
    response_model=dict[str, object],
    tags=["reports"],
)
def hive_report(version: str, report_id: str) -> dict[str, object]:
    """Return an aggregate-only Hive validation report."""

    try:
        return get_hive_report(version, report_id)
    except ReportDataError as exc:
        raise _handle_report_error(exc) from exc


@app.get(
    "/api/v1/hive/monthly-metrics",
    response_model=dict[str, object],
    tags=["hive"],
)
def hive_monthly_metrics(
    report_id: str,
    experiment_id: str,
    repo: str,
    comparison_repo: str | None = None,
    start_period: str | None = None,
    end_period: str | None = None,
) -> dict[str, object]:
    """Query fixed monthly metrics for repositories named by a valid v2 report."""

    try:
        return query_hive_monthly_metrics(
            report_id=report_id,
            experiment_id=experiment_id,
            repo=repo,
            comparison_repo=comparison_repo,
            start_period=start_period,
            end_period=end_period,
        )
    except ReportDataError as exc:
        raise _handle_report_error(exc) from exc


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
    model: str = "baseline-v1",
) -> dict[str, object]:
    """Return health data for an optional inclusive period range."""

    try:
        return get_health(owner, repo, run_id, start_period, end_period, model)
    except CuratedDataError as exc:
        raise _handle_curated_error(exc) from exc
