"""Read and recheck optional, locally recorded active-day evidence."""
from __future__ import annotations

import hashlib
from pathlib import Path

from project_health.application.curated_import import _read_source_file
from project_health.ingestion.platform_collector import _safe_existing_path
from .active_development_days import validate_active_days


ACTIVE_DAYS_FILENAME = "activity-days.json"


def read_active_days(directory: Path, summary_bytes: bytes, metrics_bytes: bytes, summary, rows):
    """Return values and a recheck token; a genuinely absent old extension is unknown."""
    path = directory / ACTIVE_DAYS_FILENAME
    try:
        path.lstat()
    except FileNotFoundError:
        return None, None
    _safe_existing_path(path, directory=False)
    data, fingerprint = _read_source_file(path)
    result = validate_active_days(data, summary_bytes, metrics_bytes, summary, rows)
    values = {item["period"]: item["active_days"] for item in result["periods"]}
    return values, (fingerprint, hashlib.sha256(data).hexdigest())


def recheck_active_days(directory: Path, token) -> None:
    """Detect ordinary changes, including creation of a previously absent extension."""
    path = directory / ACTIVE_DAYS_FILENAME
    if token is None:
        try:
            path.lstat()
        except FileNotFoundError:
            return
        raise ValueError("active-day extension appeared during evaluation")
    _safe_existing_path(path, directory=False)
    current, fingerprint = _read_source_file(path)
    if fingerprint != token[0] or hashlib.sha256(current).hexdigest() != token[1]:
        raise ValueError("active-day extension changed during evaluation")
