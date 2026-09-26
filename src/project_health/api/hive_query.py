"""Read-only proxy for fixed Hive v2 monthly-metric queries."""

from __future__ import annotations

import json
import math
import os
import re
from http.client import HTTPException
from datetime import date
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    ProxyHandler,
    Request,
    build_opener,
)

from dotenv import load_dotenv

from . import data_access, reports


_SAFE_REPORT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*\.json$")
_SAFE_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_SAFE_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_PERIOD = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_COUNT_FIELDS = {
    "commit_count",
    "issue_opened_count",
    "issue_closed_count",
    "pr_opened_count",
    "pr_closed_count",
    "pr_merged_count",
    "active_contributor_count",
    "release_count",
    "issue_closed_duration_sample_count",
    "pr_merged_duration_sample_count",
}
_NUMBER_FIELDS = {"pr_merge_rate", "issue_closed_median_days", "pr_merged_median_days"}
_IDENTITY_FIELDS = ("repo", "source_run_id", "period", "period_start", "period_end")
_ROW_FIELDS = (*_IDENTITY_FIELDS, *reports._HIVE_METRIC_FIELDS)
_GATEWAY_TIMEOUT_SECONDS = 8
_MAX_GATEWAY_RESPONSE_BYTES = 8 * 1024 * 1024


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def get_monthly_metrics(
    *,
    report_id: str,
    experiment_id: str,
    repo: str,
    comparison_repo: str | None = None,
    start_period: str | None = None,
    end_period: str | None = None,
) -> dict[str, Any]:
    """Query one or two repositories from a successful v2 report partition."""

    if not _query_enabled():
        raise reports.ReportDataError(503, "Hive query service is disabled")
    if (
        not isinstance(report_id, str)
        or not _SAFE_REPORT_ID.fullmatch(report_id)
        or ".." in report_id
        or not isinstance(experiment_id, str)
        or not _SAFE_IDENTIFIER.fullmatch(experiment_id)
        or not _valid_repository(repo)
        or (comparison_repo is not None and not _valid_repository(comparison_repo))
    ):
        raise reports.ReportDataError(400, "invalid Hive query selection")
    if comparison_repo == repo:
        raise reports.ReportDataError(400, "comparison repository must differ")

    report = data_access.get_hive_report("v2", report_id)
    if report["status"] != "success":
        raise reports.ReportDataError(409, "Hive validation report is not successful")
    if report["comparison"]["mismatch_count"] != 0 or not report["comparison"]["source_hashes_unchanged"]:
        raise reports.ReportDataError(409, "Hive validation report is not queryable")

    experiment = next(
        (item for item in report["experiment_summaries"] if item["experiment_id"] == experiment_id),
        None,
    )
    if experiment is None:
        raise reports.ReportDataError(400, "experiment is not in the selected Hive report")
    if experiment["table_record_counts"]["monthly_metrics"] == 0:
        raise reports.ReportDataError(409, "experiment has no monthly metrics")

    first_period = experiment["window"]["since"][:7]
    last_period = experiment["window"]["until"][:7]
    selected_start = _validate_period(start_period, "start_period") if start_period else first_period
    selected_end = _validate_period(end_period, "end_period") if end_period else last_period
    if selected_start > selected_end:
        raise reports.ReportDataError(400, "start_period must not be after end_period")
    if selected_start < first_period or selected_end > last_period:
        raise reports.ReportDataError(400, "period range is outside the selected experiment window")

    repository_map = {
        item["repo"]: item["source_run_id"]
        for item in report["repository_summaries"]
        if item["experiment_id"] == experiment_id
    }
    selected_repositories = [repo]
    if comparison_repo is not None:
        selected_repositories.append(comparison_repo)
    if any(repository not in repository_map for repository in selected_repositories):
        raise reports.ReportDataError(400, "repository is not in the selected Hive experiment")

    series = []
    for repository in selected_repositories:
        run_id = repository_map[repository]
        rows = _fetch_gateway_rows(
            attempt_id=report["attempt_id"],
            experiment_id=experiment_id,
            repo=repository,
            start_period=selected_start,
            end_period=selected_end,
        )
        items = _validate_rows(
            rows,
            repo=repository,
            source_run_id=run_id,
            start_period=selected_start,
            end_period=selected_end,
        )
        series.append(
            {
                "repo": repository,
                "source_run_id": run_id,
                "period_start": items[0]["period_start"] if items else None,
                "period_end": items[-1]["period_end"] if items else None,
                "period_count": len(items),
                "items": items,
            }
        )

    return {
        "report_id": report_id,
        "attempt_id": report["attempt_id"],
        "experiment_id": experiment_id,
        "start_period": selected_start,
        "end_period": selected_end,
        "series": series,
    }


def _query_enabled() -> bool:
    load_dotenv(Path.cwd() / ".env", override=False)
    return os.getenv("HIVE_QUERY_ENABLED", "false").strip().lower() in {"1", "true", "yes"}


def _gateway_url() -> str:
    value = os.getenv("HIVE_QUERY_GATEWAY_URL", "http://127.0.0.1:18765").strip()
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise reports.ReportDataError(503, "Hive query service is unavailable") from exc
    if (
        parsed.scheme != "http"
        or parsed.hostname != "127.0.0.1"
        or port != 18765
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise reports.ReportDataError(503, "Hive query service is unavailable")
    return value.rstrip("/")


def _fetch_gateway_rows(**params: str) -> list[Any]:
    url = _gateway_url() + "/monthly-metrics?" + urlencode(params)
    request = Request(url, headers={"Accept": "application/json"}, method="GET")
    try:
        opener = build_opener(ProxyHandler({}), _NoRedirectHandler())
        with opener.open(request, timeout=_GATEWAY_TIMEOUT_SECONDS) as response:
            raw = response.read(_MAX_GATEWAY_RESPONSE_BYTES + 1)
    except (HTTPError, URLError, TimeoutError, OSError, HTTPException) as exc:
        raise reports.ReportDataError(503, "Hive query service is unavailable") from exc
    if len(raw) > _MAX_GATEWAY_RESPONSE_BYTES:
        raise reports.ReportDataError(502, "Hive query response is invalid")
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise reports.ReportDataError(502, "Hive query response is invalid") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise reports.ReportDataError(502, "Hive query response is invalid")
    return payload["items"]


def _validate_rows(
    rows: list[Any],
    *,
    repo: str,
    source_run_id: str,
    start_period: str,
    end_period: str,
) -> list[dict[str, Any]]:
    validated: list[dict[str, Any]] = []
    seen_periods: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != set(_ROW_FIELDS):
            raise reports.ReportDataError(502, "Hive query response is invalid")
        period = _validate_period(row.get("period"), "period")
        if (
            row.get("repo") != repo
            or row.get("source_run_id") != source_run_id
            or not start_period <= period <= end_period
            or period in seen_periods
        ):
            raise reports.ReportDataError(502, "Hive query response identity is invalid")
        expected_start, expected_end = _period_bounds(period)
        if row.get("period_start") != expected_start or row.get("period_end") != expected_end:
            raise reports.ReportDataError(502, "Hive query response period is invalid")
        for field in _COUNT_FIELDS:
            value = row.get(field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise reports.ReportDataError(502, "Hive query response metric is invalid")
        for field in _NUMBER_FIELDS:
            value = row.get(field)
            if value is None:
                continue
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
                or (field == "pr_merge_rate" and value > 1)
            ):
                raise reports.ReportDataError(502, "Hive query response metric is invalid")
        for sample_field, median_field in (
            ("issue_closed_duration_sample_count", "issue_closed_median_days"),
            ("pr_merged_duration_sample_count", "pr_merged_median_days"),
        ):
            if (row[sample_field] == 0) != (row[median_field] is None):
                raise reports.ReportDataError(502, "Hive query response metric is invalid")
        expected_merge_rate = (
            round(row["pr_merged_count"] / row["pr_closed_count"], 4)
            if row["pr_closed_count"]
            else None
        )
        if row["pr_merge_rate"] != expected_merge_rate:
            raise reports.ReportDataError(502, "Hive query response metric is invalid")
        seen_periods.add(period)
        validated.append({field: row[field] for field in _ROW_FIELDS})

    validated.sort(key=lambda item: item["period"])
    return validated


def _validate_period(value: Any, field: str) -> str:
    if not isinstance(value, str) or _PERIOD.fullmatch(value) is None:
        raise reports.ReportDataError(400 if field != "period" else 502, "invalid month period")
    try:
        date.fromisoformat(value + "-01")
    except ValueError as exc:
        raise reports.ReportDataError(400 if field != "period" else 502, "invalid month period") from exc
    return value


def _period_bounds(period: str) -> tuple[str, str]:
    year, month = (int(value) for value in period.split("-"))
    start = date(year, month, 1)
    end = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
    return (
        start.isoformat() + "T00:00:00Z",
        end.isoformat() + "T00:00:00Z",
    )


def _valid_repository(value: str) -> bool:
    if not isinstance(value, str) or _SAFE_REPOSITORY.fullmatch(value) is None:
        return False
    return all(part not in {".", ".."} for part in value.split("/"))
