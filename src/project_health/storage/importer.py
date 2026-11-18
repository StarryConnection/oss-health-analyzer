"""Explicit, append-only import of API-visible JSON/JSONL snapshots."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from project_health.api import curated, reports
from project_health.analytics.metrics_staging import is_metrics_staging_name
from project_health.storage import mysql_store


_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def import_sources(curated_root: Path, reports_root: Path) -> dict[str, Any]:
    """Import complete curated runs and aggregate reports, one transaction each."""

    curated_root = _source_root(curated_root, "curated")
    reports_root = _source_root(reports_root, "reports")
    if any(
        (run_dir / curated._HEALTH_FILES["candidate-v1"]).exists()
        or (run_dir / curated._HEALTH_FILES["candidate-v1"]).is_symlink()
        for run_dir, _ in _run_directories(curated_root)
    ):
        raise mysql_store.MySQLStoreError(
            "MySQL does not support candidate-v1 health results; use the files backend"
        )
    mysql_store.check_schema()

    result: dict[str, Any] = {
        "curated": _empty_counts(),
        "reports": _empty_counts(),
        "failures": [],
    }
    for run_dir, repository_dir in _run_directories(curated_root):
        counts = result["curated"]
        try:
            run = _read_run(run_dir, repository_dir)
            if run is None:
                counts["skipped"] += 1
                continue
            status = mysql_store.save_run(**run)
            counts["unchanged" if status == "unchanged" else "imported"] += 1
        except mysql_store.IdentityConflict:
            counts["failed"] += 1
            result["failures"].append(_failure("curated", run_dir.name, "identity_conflict"))
        except (curated.CuratedDataError, OSError, ValueError, TypeError):
            counts["failed"] += 1
            result["failures"].append(_failure("curated", run_dir.name, "invalid_source"))
        except mysql_store.MySQLStoreError:
            counts["failed"] += 1
            result["failures"].append(_failure("curated", run_dir.name, "database_error"))

    for report_type in ("experiments", "annotations"):
        directory = reports_root / report_type
        if not directory.is_dir() or directory.is_symlink():
            continue
        for path in sorted(directory.glob("*.json"), key=lambda item: item.name):
            counts = result["reports"]
            if path.is_symlink() or not path.is_file():
                counts["skipped"] += 1
                continue
            try:
                record = _read_report(report_type, path)
                status = mysql_store.save_report(**record)
                counts["unchanged" if status == "unchanged" else "imported"] += 1
            except mysql_store.IdentityConflict:
                counts["failed"] += 1
                result["failures"].append(
                    _failure(report_type, path.name, "identity_conflict")
                )
            except (reports.ReportDataError, OSError, ValueError, TypeError):
                counts["failed"] += 1
                result["failures"].append(
                    _failure(report_type, path.name, "invalid_source")
                )
            except mysql_store.MySQLStoreError:
                counts["failed"] += 1
                result["failures"].append(
                    _failure(report_type, path.name, "database_error")
                )
    return result


def _source_root(path: Path, label: str) -> Path:
    root = path.expanduser()
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"{label} source root must exist and be a directory")
    return root


def _run_directories(root: Path):
    from project_health.application.curated_import import _is_link_or_junction

    for repository_dir in sorted(root.iterdir(), key=lambda item: item.name):
        if repository_dir.is_symlink() or not repository_dir.is_dir():
            continue
        for run_dir in sorted(repository_dir.iterdir(), key=lambda item: item.name):
            if run_dir.is_dir() and not run_dir.is_symlink() and not (
                is_metrics_staging_name(run_dir.name) and not _is_link_or_junction(run_dir)
            ):
                yield run_dir, repository_dir


def _read_run(run_dir: Path, repository_dir: Path) -> dict[str, Any] | None:
    candidate_path = run_dir / curated._HEALTH_FILES["candidate-v1"]
    if candidate_path.exists() or candidate_path.is_symlink():
        raise ValueError("MySQL does not support candidate-v1 health results; use the files backend")
    summary_path = run_dir / "summary.json"
    metrics_path = run_dir / "metrics.jsonl"
    if not summary_path.is_file() or not metrics_path.is_file():
        return None
    if summary_path.is_symlink() or metrics_path.is_symlink():
        raise ValueError("symlink source file")
    summary = curated._read_json(summary_path, "summary.json", 404)
    if summary.get("schema_version") != 1:
        raise ValueError("MySQL does not support schema v2 platform results; use the files backend")
    curated._validate_summary(
        summary,
        expected_run_id=run_dir.name,
        expected_repository_dir=repository_dir.name,
    )
    metrics = curated._read_metrics(metrics_path, summary)
    health: dict[str, dict[str, Any]] = {}
    for model_name, filename in curated._HEALTH_FILES.items():
        path = run_dir / filename
        if not path.exists():
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError("invalid health source")
        document = curated._read_json(path, filename, 404)
        curated._validate_health(document, summary, metrics, model_name)
        health[model_name] = document
    identity = (summary["repo"], summary["source_run_id"])
    source_payload = {
        "summary": summary,
        "metrics": metrics,
        "health": health,
    }
    return {
        "repo": identity[0],
        "run_id": identity[1],
        "summary": summary,
        "metrics": metrics,
        "health": health,
        "fingerprint": _fingerprint(source_payload),
    }


def _read_report(report_type: str, path: Path) -> dict[str, Any]:
    report_id = path.name
    reports._validate_report_id(report_id)
    report = reports._read_report_file(path)
    if report_type == "experiments":
        reports._validate_experiment_report(report)
        public = reports._public_experiment_report(report_id, report)
        list_item = reports._experiment_list_item(report_id, report)
    else:
        reports._validate_annotation_report(report)
        public = reports._public_annotation_report(report_id, report)
        list_item = reports._annotation_list_item(report_id, report)
    return {
        "report_type": report_type,
        "report_id": report_id,
        "report": public,
        "list_item": list_item,
        "fingerprint": _fingerprint({"payload": public, "list": list_item}),
    }


def _fingerprint(value: Any) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _empty_counts() -> dict[str, int]:
    return {"imported": 0, "unchanged": 0, "skipped": 0, "failed": 0}


def _failure(kind: str, identifier: str, code: str) -> dict[str, str]:
    safe_id = identifier if re.fullmatch(r"[A-Za-z0-9_.-]{1,191}", identifier) else "unknown"
    return {"kind": kind, "id": safe_id, "code": code}
