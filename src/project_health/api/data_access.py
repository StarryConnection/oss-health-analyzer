"""Select the configured read-only API backend without changing wire contracts."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from project_health.api import curated, reports
from project_health.api.context import current_project_root
from project_health.storage import mysql_store


def _backend() -> str:
    if current_project_root() is None:
        load_dotenv(Path.cwd() / ".env", override=False)
    backend = os.getenv("API_DATA_BACKEND", "files").strip().lower() or "files"
    if backend not in {"files", "mysql"}:
        raise ValueError("API_DATA_BACKEND must be files or mysql")
    return backend


def get_backend() -> str:
    """Return the active read backend using the same root-scoped config as queries."""

    try:
        return _backend()
    except ValueError as exc:
        raise curated.CuratedDataError(500, "invalid API data backend") from exc


def _mysql_curated(function: Any, *args: Any) -> Any:
    try:
        return function(*args)
    except mysql_store.MySQLStoreError as exc:
        raise curated.CuratedDataError(503, "MySQL query backend unavailable") from exc


def _mysql_report(function: Any, *args: Any) -> Any:
    try:
        return function(*args)
    except mysql_store.MySQLStoreError as exc:
        raise reports.ReportDataError(503, "MySQL query backend unavailable") from exc


def list_runs() -> list[dict[str, Any]]:
    try:
        use_mysql = _backend() == "mysql"
    except ValueError as exc:
        raise curated.CuratedDataError(500, "invalid API data backend") from exc
    return _mysql_curated(mysql_store.list_runs) if use_mysql else curated.list_runs()


def get_summary(owner: str, repo: str, run_id: str) -> dict[str, Any]:
    try:
        use_mysql = _backend() == "mysql"
    except ValueError as exc:
        raise curated.CuratedDataError(500, "invalid API data backend") from exc
    function = mysql_store.get_summary if use_mysql else curated.get_summary
    return _mysql_curated(function, owner, repo, run_id) if use_mysql else function(owner, repo, run_id)


def get_metrics(
    owner: str,
    repo: str,
    run_id: str,
    start_period: str | None = None,
    end_period: str | None = None,
) -> dict[str, Any]:
    try:
        use_mysql = _backend() == "mysql"
    except ValueError as exc:
        raise curated.CuratedDataError(500, "invalid API data backend") from exc
    function = mysql_store.get_metrics if use_mysql else curated.get_metrics
    args = (owner, repo, run_id, start_period, end_period)
    return _mysql_curated(function, *args) if use_mysql else function(*args)


def get_health(
    owner: str,
    repo: str,
    run_id: str,
    start_period: str | None = None,
    end_period: str | None = None,
    model_name: str = "baseline-v1",
) -> dict[str, Any]:
    try:
        use_mysql = _backend() == "mysql"
    except ValueError as exc:
        raise curated.CuratedDataError(500, "invalid API data backend") from exc
    if use_mysql and model_name == "candidate-v1":
        raise curated.CuratedDataError(
            501, "candidate-v1 health results require the files backend; MySQL is not supported"
        )
    function = mysql_store.get_health if use_mysql else curated.get_health
    args = (owner, repo, run_id, start_period, end_period, model_name)
    return _mysql_curated(function, *args) if use_mysql else function(*args)


def list_experiment_reports() -> list[dict[str, Any]]:
    try:
        use_mysql = _backend() == "mysql"
    except ValueError as exc:
        raise reports.ReportDataError(500, "invalid API data backend") from exc
    return (
        _mysql_report(mysql_store.list_reports, "experiments")
        if use_mysql
        else reports.list_experiment_reports()
    )


def get_experiment_report(report_id: str) -> dict[str, Any]:
    try:
        use_mysql = _backend() == "mysql"
    except ValueError as exc:
        raise reports.ReportDataError(500, "invalid API data backend") from exc
    return (
        _mysql_report(mysql_store.get_report, "experiments", report_id)
        if use_mysql
        else reports.get_experiment_report(report_id)
    )


def list_annotation_reports() -> list[dict[str, Any]]:
    try:
        use_mysql = _backend() == "mysql"
    except ValueError as exc:
        raise reports.ReportDataError(500, "invalid API data backend") from exc
    return (
        _mysql_report(mysql_store.list_reports, "annotations")
        if use_mysql
        else reports.list_annotation_reports()
    )


def get_annotation_report(report_id: str) -> dict[str, Any]:
    try:
        use_mysql = _backend() == "mysql"
    except ValueError as exc:
        raise reports.ReportDataError(500, "invalid API data backend") from exc
    return (
        _mysql_report(mysql_store.get_report, "annotations", report_id)
        if use_mysql
        else reports.get_annotation_report(report_id)
    )


def list_hive_reports() -> list[dict[str, Any]]:
    """Read Hive verification reports from their local JSON archive.

    Hive validation artifacts are not part of the optional MySQL API mirror.
    """

    return reports.list_hive_reports()


def get_hive_report(version: str, report_id: str) -> dict[str, Any]:
    """Read one Hive report from its local JSON archive, regardless of backend."""

    return reports.get_hive_report(version, report_id)
