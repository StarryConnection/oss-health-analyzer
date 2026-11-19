"""MySQL schema, imports, and read-only query functions.

The connector is imported lazily so the default file backend has no MySQL
runtime dependency.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Literal

from dotenv import load_dotenv

from project_health.analytics.coverage import coverage_summary_status
from project_health.analytics.health import select_health_periods
from project_health.api import curated, reports


class MySQLStoreError(RuntimeError):
    """A sanitized connection or database operation failure."""


class IdentityConflict(MySQLStoreError):
    """A database identity already exists with different public content."""


_MIGRATION_VERSION = 1
_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS curated_runs (
        repo VARCHAR(191) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        source_run_id VARCHAR(191) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        summary_json JSON NOT NULL,
        fingerprint CHAR(64) NOT NULL,
        health_available BOOLEAN NOT NULL,
        PRIMARY KEY (repo, source_run_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS curated_metrics (
        repo VARCHAR(191) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        source_run_id VARCHAR(191) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        period CHAR(7) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        metric_json JSON NOT NULL,
        PRIMARY KEY (repo, source_run_id, period),
        CONSTRAINT fk_metrics_run FOREIGN KEY (repo, source_run_id)
            REFERENCES curated_runs (repo, source_run_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS curated_health (
        repo VARCHAR(191) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        source_run_id VARCHAR(191) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        model_name VARCHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        health_json JSON NOT NULL,
        PRIMARY KEY (repo, source_run_id, model_name),
        CONSTRAINT fk_health_run FOREIGN KEY (repo, source_run_id)
            REFERENCES curated_runs (repo, source_run_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS aggregate_reports (
        report_type VARCHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        report_id VARCHAR(191) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        experiment_id VARCHAR(191) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        batch_id VARCHAR(191) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        generated_at VARCHAR(40) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        payload_json JSON NOT NULL,
        list_json JSON NOT NULL,
        fingerprint CHAR(64) NOT NULL,
        PRIMARY KEY (report_type, report_id),
        INDEX idx_report_list (report_type, generated_at, report_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
)


def _connect(access: Literal["writer", "reader"]) -> Any:
    load_dotenv(Path.cwd() / ".env", override=False)
    return _connect_settings(access, os.environ)


def _connect_settings(access: Literal["writer", "reader"], settings: Mapping[str, str]) -> Any:
    host = settings.get("MYSQL_HOST", "127.0.0.1").strip()
    database = settings.get("MYSQL_DATABASE", "").strip()
    if access == "writer":
        user = settings.get("MYSQL_USER", "").strip()
        password = settings.get("MYSQL_PASSWORD", "")
    elif access == "reader":
        user = settings.get("MYSQL_API_USER", "").strip()
        password = settings.get("MYSQL_API_PASSWORD", "")
    else:
        raise MySQLStoreError("MySQL access mode is invalid")
    try:
        port = int(settings.get("MYSQL_PORT", "3307"))
    except ValueError as exc:
        raise MySQLStoreError("MySQL backend configuration is invalid") from exc
    if not host or not database or not user or not password or not 1 <= port <= 65535:
        raise MySQLStoreError("MySQL backend is not configured")
    try:
        import mysql.connector

        return mysql.connector.connect(
            host=host,
            port=port,
            database=database,
            user=user,
            password=password,
            connection_timeout=4,
            autocommit=False,
        )
    except Exception as exc:
        raise MySQLStoreError("MySQL backend is unavailable") from exc


@contextmanager
def _connection(
    access: Literal["writer", "reader"], *, settings: Mapping[str, str] | None = None,
) -> Iterator[Any]:
    connection = _connect(access) if settings is None else _connect_settings(access, settings)
    try:
        yield connection
    finally:
        connection.close()


def _json_text(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _json_object(value: Any, label: str) -> dict[str, Any]:
    if isinstance(value, (str, bytes, bytearray)):
        try:
            value = json.loads(value)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CuratedDataCorruption(label) from exc
    if not isinstance(value, dict):
        raise CuratedDataCorruption(label)
    return value


class CuratedDataCorruption(RuntimeError):
    """Stored JSON cannot satisfy the existing API contract."""


def initialize_schema() -> int:
    """Apply the current idempotent schema migration and return its version."""

    try:
        with _connection("writer") as connection:
            cursor = connection.cursor()
            cursor.execute(
                """CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INT NOT NULL PRIMARY KEY,
                    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB"""
            )
            cursor.execute("SELECT MAX(version) FROM schema_migrations")
            row = cursor.fetchone()
            current = row[0] if row and row[0] is not None else 0
            if current > _MIGRATION_VERSION:
                raise MySQLStoreError("database schema is newer than this application")
            for statement in _SCHEMA:
                cursor.execute(statement)
            if current < _MIGRATION_VERSION:
                cursor.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)",
                    (_MIGRATION_VERSION,),
                )
            connection.commit()
            cursor.close()
        return _MIGRATION_VERSION
    except MySQLStoreError:
        raise
    except Exception as exc:
        raise MySQLStoreError("unable to initialize MySQL schema") from exc


def check_connection() -> None:
    """Fail early if MySQL is not reachable or configured."""

    try:
        with _connection("writer") as connection:
            cursor = connection.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.close()
    except MySQLStoreError:
        raise
    except Exception as exc:
        raise MySQLStoreError("MySQL backend is unavailable") from exc


def check_schema() -> None:
    """Require the schema to be initialized explicitly before data import."""

    try:
        with _connection("writer") as connection:
            cursor = connection.cursor()
            cursor.execute("SELECT MAX(version) FROM schema_migrations")
            row = cursor.fetchone()
            cursor.close()
    except Exception as exc:
        if isinstance(exc, MySQLStoreError):
            raise
        raise MySQLStoreError("MySQL schema is not initialized") from exc
    version = row[0] if row and row[0] is not None else 0
    if version != _MIGRATION_VERSION:
        raise MySQLStoreError("MySQL schema is not initialized")


def save_run(
    repo: str,
    run_id: str,
    summary: Mapping[str, Any],
    metrics: list[Mapping[str, Any]],
    health: Mapping[str, Mapping[str, Any]],
    fingerprint: str,
) -> str:
    """Insert a complete curated run or report an idempotent/conflict result."""

    if summary.get("schema_version") != 1:
        raise MySQLStoreError("MySQL does not support schema v2 platform results; use the files backend")
    if "candidate-v1" in health:
        raise MySQLStoreError("MySQL does not support candidate-v1 health results; use the files backend")

    try:
        with _connection("writer") as connection:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT fingerprint FROM curated_runs WHERE repo=%s AND source_run_id=%s",
                (repo, run_id),
            )
            row = cursor.fetchone()
            if row is not None:
                connection.rollback()
                if row[0] == fingerprint:
                    return "unchanged"
                raise IdentityConflict("curated run identity has different content")
            cursor.execute(
                """INSERT INTO curated_runs
                    (repo, source_run_id, summary_json, fingerprint, health_available)
                    VALUES (%s, %s, %s, %s, %s)""",
                (repo, run_id, _json_text(summary), fingerprint, "baseline-v1" in health),
            )
            for metric in metrics:
                cursor.execute(
                    """INSERT INTO curated_metrics
                        (repo, source_run_id, period, metric_json)
                        VALUES (%s, %s, %s, %s)""",
                    (repo, run_id, metric["period"], _json_text(metric)),
                )
            for model_name, document in health.items():
                cursor.execute(
                    """INSERT INTO curated_health
                        (repo, source_run_id, model_name, health_json)
                        VALUES (%s, %s, %s, %s)""",
                    (repo, run_id, model_name, _json_text(document)),
                )
            connection.commit()
            cursor.close()
            return "imported"
    except MySQLStoreError:
        raise
    except Exception as exc:
        raise MySQLStoreError("unable to import curated run") from exc


def save_report(
    report_type: str,
    report_id: str,
    report: Mapping[str, Any],
    list_item: Mapping[str, Any],
    fingerprint: str,
) -> str:
    """Insert one public aggregate report without replacing existing content."""

    if report_type not in {"experiments", "annotations"}:
        raise ValueError("invalid report type")
    try:
        with _connection("writer") as connection:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT fingerprint FROM aggregate_reports WHERE report_type=%s AND report_id=%s",
                (report_type, report_id),
            )
            row = cursor.fetchone()
            if row is not None:
                connection.rollback()
                if row[0] == fingerprint:
                    return "unchanged"
                raise IdentityConflict("report identity has different content")
            cursor.execute(
                """INSERT INTO aggregate_reports
                    (report_type, report_id, experiment_id, batch_id, generated_at,
                     payload_json, list_json, fingerprint)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    report_type,
                    report_id,
                    report["experiment_id"],
                    report["batch_id"],
                    report["generated_at"],
                    _json_text(report),
                    _json_text(list_item),
                    fingerprint,
                ),
            )
            connection.commit()
            cursor.close()
            return "imported"
    except (MySQLStoreError, IdentityConflict):
        raise
    except Exception as exc:
        raise MySQLStoreError("unable to import aggregate report") from exc


def _fetch_run(owner: str, repo: str, run_id: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    full_repo = f"{owner}/{repo}"
    try:
        with _connection("reader") as connection:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT summary_json FROM curated_runs WHERE repo=%s AND source_run_id=%s",
                (full_repo, run_id),
            )
            summary_row = cursor.fetchone()
            if summary_row is None:
                cursor.close()
                raise curated.CuratedDataError(404, "curated run not found")
            summary_value = summary_row[0]
            cursor.execute(
                """SELECT metric_json FROM curated_metrics
                    WHERE repo=%s AND source_run_id=%s ORDER BY period""",
                (full_repo, run_id),
            )
            metric_values = [row[0] for row in cursor.fetchall()]
            cursor.close()
    except curated.CuratedDataError:
        raise
    except MySQLStoreError:
        raise
    except Exception as exc:
        raise MySQLStoreError("MySQL backend is unavailable") from exc

    return _validate_run_documents(full_repo, run_id, summary_value, metric_values)


def _validate_run_documents(
    repo: str,
    run_id: str,
    summary_value: Any,
    metric_values: list[Any],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    try:
        summary = _json_object(summary_value, "summary.json")
        curated._validate_summary(
            summary,
            expected_repo=repo,
            expected_run_id=run_id,
            expected_repository_dir=repo.replace("/", "__", 1),
        )
        metrics = [_json_object(value, "metrics.jsonl") for value in metric_values]
        if len(metrics) != summary["period_count"]:
            raise CuratedDataCorruption("metrics.jsonl")
        for index, metric in enumerate(metrics, start=1):
            curated._validate_metric_row(metric, summary, index)
        if metrics:
            if metrics[0]["period_start"] != summary["period_start"]:
                raise CuratedDataCorruption("metrics.jsonl")
            if metrics[-1]["period_end"] != summary["period_end"]:
                raise CuratedDataCorruption("metrics.jsonl")
            if any(
                left["period_end"] != right["period_start"]
                for left, right in zip(metrics, metrics[1:])
            ):
                raise CuratedDataCorruption("metrics.jsonl")
        elif summary["period_start"] is not None or summary["period_end"] is not None:
            raise CuratedDataCorruption("metrics.jsonl")
    except CuratedDataCorruption as exc:
        raise curated.CuratedDataError(500, f"stored {exc} is invalid") from exc
    return summary, metrics


def list_runs() -> list[dict[str, Any]]:
    try:
        with _connection("reader") as connection:
            cursor = connection.cursor()
            cursor.execute(
                """SELECT r.repo, r.source_run_id, r.summary_json, r.health_available,
                          m.metric_json
                    FROM curated_runs AS r
                    LEFT JOIN curated_metrics AS m
                      ON m.repo=r.repo AND m.source_run_id=r.source_run_id
                    ORDER BY r.repo, r.source_run_id, m.period"""
            )
            entries = cursor.fetchall()
            cursor.close()
    except MySQLStoreError:
        raise
    except Exception as exc:
        raise MySQLStoreError("MySQL backend is unavailable") from exc

    grouped: dict[tuple[str, str], tuple[Any, bool, list[Any]]] = {}
    for repo, run_id, summary_value, health_available, metric_value in entries:
        key = (repo, run_id)
        if key not in grouped:
            grouped[key] = (summary_value, bool(health_available), [])
        if metric_value is not None:
            grouped[key][2].append(metric_value)

    items: list[dict[str, Any]] = []
    for (repo, run_id), (summary_value, health_available, metric_values) in grouped.items():
        summary, _ = _validate_run_documents(repo, run_id, summary_value, metric_values)
        items.append(
            {
                "repo": summary["repo"],
                "source_run_id": summary["source_run_id"],
                "period_start": summary["period_start"],
                "period_end": summary["period_end"],
                "period_count": summary["period_count"],
                "health_available": bool(health_available),
                "coverage_status": coverage_summary_status(summary, metric_values),
            }
        )
    return items


def get_summary(owner: str, repo: str, run_id: str) -> dict[str, Any]:
    _validate_run_request(owner, repo, run_id)
    return _fetch_run(owner, repo, run_id)[0]


def get_metrics(
    owner: str,
    repo: str,
    run_id: str,
    start_period: str | None = None,
    end_period: str | None = None,
) -> dict[str, Any]:
    _validate_run_request(owner, repo, run_id)
    summary, rows = _fetch_run(owner, repo, run_id)
    selected = curated._filter_periods(rows, start_period, end_period)
    return {
        "repo": summary["repo"],
        "source_run_id": summary["source_run_id"],
        "period_start": selected[0]["period_start"] if selected else None,
        "period_end": selected[-1]["period_end"] if selected else None,
        "period_count": len(selected),
        "items": selected,
    }


def get_health(
    owner: str,
    repo: str,
    run_id: str,
    start_period: str | None = None,
    end_period: str | None = None,
    model_name: str = "baseline-v1",
) -> dict[str, Any]:
    if model_name == "candidate-v1":
        raise curated.CuratedDataError(
            501, "candidate-v1 health results require the files backend; MySQL is not supported"
        )
    if model_name not in curated._HEALTH_FILES:
        raise curated.CuratedDataError(400, "invalid health model")
    _validate_run_request(owner, repo, run_id)
    summary, rows = _fetch_run(owner, repo, run_id)
    try:
        with _connection("reader") as connection:
            cursor = connection.cursor()
            cursor.execute(
                """SELECT health_json FROM curated_health
                    WHERE repo=%s AND source_run_id=%s AND model_name=%s""",
                (summary["repo"], run_id, model_name),
            )
            row = cursor.fetchone()
            cursor.close()
    except MySQLStoreError:
        raise
    except Exception as exc:
        raise MySQLStoreError("MySQL backend is unavailable") from exc
    if row is None:
        raise curated.CuratedDataError(
            404, f"{curated._HEALTH_FILES[model_name]} not found"
        )
    try:
        health = _json_object(row[0], curated._HEALTH_FILES[model_name])
        curated._validate_health(health, summary, rows, model_name)
    except CuratedDataCorruption as exc:
        raise curated.CuratedDataError(500, f"stored {exc} is invalid") from exc
    curated._validate_period_filter(start_period, end_period)
    return select_health_periods(health, start_period, end_period)


def list_reports(report_type: str) -> list[dict[str, Any]]:
    _validate_report_type(report_type)
    try:
        with _connection("reader") as connection:
            cursor = connection.cursor()
            cursor.execute(
                """SELECT list_json FROM aggregate_reports
                    WHERE report_type=%s ORDER BY generated_at DESC, report_id DESC""",
                (report_type,),
            )
            values = [row[0] for row in cursor.fetchall()]
            cursor.close()
    except MySQLStoreError:
        raise
    except Exception as exc:
        raise MySQLStoreError("MySQL backend is unavailable") from exc
    result: list[dict[str, Any]] = []
    for value in values:
        try:
            item = _json_object(value, "report list item")
            if not reports._safe_identifier(item.get("report_id")):
                raise CuratedDataCorruption("report list item")
            result.append(item)
        except CuratedDataCorruption as exc:
            raise reports.ReportDataError(500, "stored report data is invalid") from exc
    return result


def get_report(report_type: str, report_id: str) -> dict[str, Any]:
    _validate_report_type(report_type)
    reports._validate_report_id(report_id)
    try:
        with _connection("reader") as connection:
            cursor = connection.cursor()
            cursor.execute(
                """SELECT payload_json FROM aggregate_reports
                    WHERE report_type=%s AND report_id=%s""",
                (report_type, report_id),
            )
            row = cursor.fetchone()
            cursor.close()
    except MySQLStoreError:
        raise
    except Exception as exc:
        raise MySQLStoreError("MySQL backend is unavailable") from exc
    if row is None:
        raise reports.ReportDataError(404, "report not found")
    try:
        document = _json_object(row[0], "report")
        if document.get("report_id") != report_id:
            raise CuratedDataCorruption("report")
        if report_type == "experiments":
            reports._validate_experiment_report(document)
        else:
            validation_document = {**document, "items": []}
            reports._validate_annotation_report(validation_document)
        return document
    except CuratedDataCorruption as exc:
        raise reports.ReportDataError(500, "stored report data is invalid") from exc


def _validate_run_request(owner: str, repo: str, run_id: str) -> None:
    curated._safe_component(owner, "owner")
    curated._safe_component(repo, "repo")
    curated._safe_component(run_id, "run_id")


def _validate_report_type(report_type: str) -> None:
    if report_type not in {"experiments", "annotations"}:
        raise reports.ReportDataError(500, "report type is invalid")
