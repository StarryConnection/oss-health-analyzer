"""Import and read a three-layer monthly run through the optional MySQL store."""

from __future__ import annotations

import base64
from collections.abc import Mapping
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from dotenv import dotenv_values

from . import mysql_monthly_store
from .monthly_partitions import _MONTH, _check_path
from .mysql_monthly_sources import prepare_bundle
from .mysql_store import MySQLStoreError
from .raw_monthly_partitions import RESOURCE_FILENAMES, _read, reconstruct_raw_from_reader


_WRITER_SETTINGS = {"MYSQL_HOST", "MYSQL_PORT", "MYSQL_DATABASE", "MYSQL_USER", "MYSQL_PASSWORD"}
_READER_SETTINGS = {"MYSQL_API_USER", "MYSQL_API_PASSWORD"}


def read_workspace_settings(path: Path) -> dict[str, str]:
    """Read the workspace's writer and optional paired reader settings."""
    _check_path(path)
    content = _read(path, 16 * 1024).decode("utf-8-sig")
    values = dotenv_values(stream=StringIO(content), interpolate=False)
    if set(values) not in (_WRITER_SETTINGS, _WRITER_SETTINGS | _READER_SETTINGS) or any(
        not value or not value.strip() for value in values.values()
    ):
        raise ValueError("monthly MySQL settings are incomplete")
    return {key: value for key, value in values.items() if value is not None}


def read_writer_settings(path: Path) -> dict[str, str]:
    settings = read_workspace_settings(path)
    return {key: settings[key] for key in _WRITER_SETTINGS}


def import_run(
    raw_run: Path,
    processed_run: Path,
    curated_run: Path,
    *,
    staging_parent: Path | None = None,
    settings: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Validate all three sources; publish all of the run's parts together."""
    if staging_parent is not None:
        _check_path(staging_parent)
    with TemporaryDirectory(prefix="ph-months-", dir=staging_parent) as temporary:
        staging = Path(temporary)
        catalog = prepare_bundle(raw_run, processed_run, curated_run, staging)
        status = mysql_monthly_store.import_bundle(staging, catalog, settings=settings)
    return {
        "status": status,
        "repository_key": catalog["repository_key"],
        "source_run_id": catalog["source_run_id"],
    }


def read_month(
    repository_key: str,
    source_run_id: str,
    *,
    layer: str,
    month: str,
    resource: str,
) -> dict[str, Any]:
    if not isinstance(month, str) or not _MONTH.fullmatch(month) or month < "1000-01":
        raise ValueError("month must be YYYY-MM with a year of at least 1000")
    if layer == "metrics" and resource == "metrics":
        filename = "metrics.jsonl"
    elif layer in {"raw", "processed"} and resource in RESOURCE_FILENAMES and resource != "contributors":
        filename = RESOURCE_FILENAMES[resource]
    else:
        raise ValueError("invalid resource for a monthly layer")

    store = mysql_monthly_store
    catalog = store.get_catalog(repository_key, source_run_id)
    info = {"layer": layer, "month": month, "resource": resource}
    if catalog is None:
        return {"status": "not_imported", "coverage": "unknown", **info, **_payload(layer, None)}
    path = f"{layer}/months/{month}/{filename}"
    content = store.get_file(repository_key, source_run_id, path)
    coverage = _coverage(catalog, layer, month, resource)
    if content is None:
        status = "empty" if layer == "processed" and coverage == "full" else "unknown"
    else:
        status = "success"
    result = {"status": status, "coverage": coverage, **info, **_payload(layer, content)}
    if layer == "metrics" and content is not None:
        from project_health.analytics.commit_activity import commit_activity_source, validate_commit_activity
        from project_health.analytics.issue_maintenance import issue_maintenance_source, validate_issue_maintenance
        from project_health.analytics.pr_merge_history import pr_merge_source, validate_pr_merge_summary
        from project_health.analytics.release_timing import validate_release_timing

        summary_bytes = store.get_file(repository_key, source_run_id, "metrics/summary.json")
        if summary_bytes is None:
            raise MySQLStoreError("stored metric summary is unavailable")
        try:
            summary = json.loads(summary_bytes)
            timing = validate_release_timing(summary)
            if timing is not None:
                result["release_timing"] = {
                    **{key: summary["release_timing"][key] for key in ("basis", "observed_at", "history_sha256")},
                    **timing[month],
                }
            issue_months = validate_issue_maintenance(summary)
            if issue_months is not None:
                rows = result["records"]
                if len(rows) != 1 or rows[0].get("period") != month:
                    raise ValueError("issue maintenance does not match the partition")
                result["issue_maintenance"] = issue_maintenance_source(summary, issue_months, [month])
            pr_months = validate_pr_merge_summary(summary)
            if pr_months is not None:
                rows = result["records"]
                if len(rows) != 1 or rows[0].get("period") != month:
                    raise ValueError("PR merge history does not match the partition")
                result["pr_merge_history"] = pr_merge_source(summary, pr_months, [month])
            activity = validate_commit_activity(summary)
            if activity is not None:
                rows = result["records"]
                if len(rows) != 1 or rows[0]["period"] != month or rows[0]["commit_count"] != activity[month]["commit_count"]:
                    raise ValueError("commit activity does not match the partition")
                result["commit_activity"] = commit_activity_source(summary, activity, [month])
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise MySQLStoreError("stored monthly evidence is invalid") from exc
    return result


def read_group(
    repository_key: str,
    source_run_id: str,
    *,
    layer: str,
    group: str,
    resource: str,
) -> dict[str, Any]:
    if group == "snapshot" and resource == "contributors" and layer in {"raw", "processed"}:
        path = f"{layer}/{'snapshots' if layer == 'processed' else 'snapshot'}/contributors.jsonl"
    elif group == "unassigned" and layer == "raw" and resource in RESOURCE_FILENAMES:
        path = f"raw/unassigned/{RESOURCE_FILENAMES[resource]}"
    else:
        raise ValueError("invalid resource for a group")
    catalog = mysql_monthly_store.get_catalog(repository_key, source_run_id)
    if catalog is None:
        status, content = "not_imported", None
    else:
        content = mysql_monthly_store.get_file(repository_key, source_run_id, path)
        status = "success" if content is not None else "unknown"
    return {"status": status, "coverage": "unknown", "layer": layer, "group": group,
            "resource": resource, **_payload(layer, content)}


def reconstruct_raw(repository_key: str, source_run_id: str, resource: str) -> bytes | None:
    if resource != "manifest" and resource not in RESOURCE_FILENAMES:
        raise ValueError("invalid raw resource")
    if mysql_monthly_store.get_catalog(repository_key, source_run_id) is None:
        return None

    def read_file(name: str, limit: int) -> bytes:
        value = mysql_monthly_store.get_file(
            repository_key, source_run_id, f"raw/{name}", max_bytes=limit,
        )
        if value is None:
            raise MySQLStoreError("raw file required for reconstruction is unavailable")
        return value

    return reconstruct_raw_from_reader(read_file, resource)


def _coverage(catalog: dict[str, Any], layer: str, month: str, resource: str) -> str:
    if layer == "raw":
        return "unknown"
    coverage = catalog["coverage"]
    period = next((item for item in coverage["periods"] if item["period"] == month), None)
    if period is None:
        return "unknown"
    status = period["status"]
    if layer == "metrics" or status != "full":
        return status
    if period["window_status"] != "full":
        return "unknown"
    return coverage["resources"][resource]["status"]


def _payload(layer: str, content: bytes | None) -> dict[str, Any]:
    if layer == "raw":
        return {"bytes_base64": None if content is None else base64.b64encode(content).decode("ascii")}
    if content is None:
        return {"records": []}
    records = [json.loads(line) for line in content.decode("utf-8").split("\n") if line.strip()]
    if any(not isinstance(record, dict) for record in records):
        raise MySQLStoreError("monthly row is invalid")
    return {"records": records}
