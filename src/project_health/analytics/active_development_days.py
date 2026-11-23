"""Validate the versioned activity-days sidecar against one curated snapshot.

Digests bind bytes together; they do not authenticate their origin or prove the
reported days. The caller must first strictly validate summary and metric rows.
"""
from __future__ import annotations

import calendar
import hashlib
import json
import re

from .coverage import build_coverage

_MAX_BYTES = 16 * 1024 * 1024
_FIELDS = {"schema_version", "kind", "repo", "source_run_id", "repository_identity", "commit_time_basis", "processed_commits_sha256", "summary_sha256", "metrics_sha256", "periods", "content_sha256"}
_PERIOD_FIELDS = {"period", "status", "active_days", "reason", "commit_count"}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _basis(summary):
    # Import lazily: proposal evaluation may itself consume this module.
    from .proposal_curated import _commit_time_basis
    try:
        return _commit_time_basis(summary)
    except (ValueError, TypeError, AttributeError, KeyError):
        return None


def _reason(summary, row, coverage, basis):
    source = summary.get("source")
    if source is None:
        return "source_metadata_unavailable"
    if basis is None:
        return "commit_time_basis_unknown"
    commits = source["resources"]["commits"]
    window = source.get("complete_month_window")
    checked_filtering = window is not None and window["start"][:7] <= row["period"] < window["end_exclusive"][:7]
    if (coverage.get("status") != "full" or coverage.get("window_status") != "full"
            or row["commit_count"] is None or (commits["collection"]["skipped"] != 0 and not checked_filtering)
            or commits["processing"]["skipped"] != 0 or commits["processing"]["invalid"] != 0):
        return "coverage_incomplete"
    return None


def derive_reasons(summary, rows):
    """Return the time basis and required unknown reason for each metric month."""
    basis = _basis(summary)
    coverage = {item["period"]: item for item in build_coverage(summary, rows)["periods"]}
    result = {}
    for row in rows:
        period = row["period"]
        if period in result:
            raise ValueError("metric period duplicated")
        result[period] = _reason(summary, row, coverage.get(period, {}), basis)
    return basis, result


def derive_reason(summary, rows, period):
    """Return the required unknown reason, or None if a value may be reported."""
    _, reasons = derive_reasons(summary, rows)
    if period not in reasons:
        raise ValueError("metric period missing")
    return reasons[period]


def validate_active_days(extension_bytes, summary_bytes, metrics_bytes, summary, rows):
    """Validate an extension against already validated summary and rows; return it."""
    if any(type(raw) is not bytes or len(raw) > _MAX_BYTES for raw in (extension_bytes, summary_bytes, metrics_bytes)):
        raise ValueError("active-day input is not bounded bytes")
    def invalid_constant(_):
        raise ValueError("invalid JSON number")
    try:
        value = json.loads(extension_bytes.decode("utf-8"), object_pairs_hook=_unique_object,
                           parse_constant=invalid_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("invalid active-day JSON") from exc
    if (not isinstance(value, dict) or set(value) != _FIELDS
            or type(value["schema_version"]) is not int or value["schema_version"] != 1
            or value["kind"] != "utc_active_commit_days"):
        raise ValueError("invalid active-day extension")
    content_digest = value["content_sha256"]
    if not isinstance(content_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", content_digest):
        raise ValueError("invalid active-day content digest")
    try:
        content_bytes = json.dumps(
            {key: item for key, item in value.items() if key != "content_sha256"},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ValueError("invalid active-day content") from exc
    if hashlib.sha256(content_bytes).hexdigest() != content_digest:
        raise ValueError("active-day content digest mismatch")
    for key in ("repo", "source_run_id", "repository_identity"):
        # JSON serialization distinguishes booleans from integers in nested identities.
        if json.dumps(value[key], sort_keys=True) != json.dumps(summary.get(key), sort_keys=True):
            raise ValueError("active-day identity mismatch")
    for key, raw in (("summary_sha256", summary_bytes), ("metrics_sha256", metrics_bytes)):
        if value[key] != hashlib.sha256(raw).hexdigest():
            raise ValueError("active-day digest mismatch")
    if not isinstance(value["processed_commits_sha256"], str) or not re.fullmatch(r"[a-f0-9]{64}", value["processed_commits_sha256"]):
        raise ValueError("invalid processed digest")
    if "commit_activity" in summary and value["processed_commits_sha256"] != summary["commit_activity"]["processed_commits_sha256"]:
        raise ValueError("commit activity and active days refer to different processed commits")
    basis, reasons = derive_reasons(summary, rows)
    if value["commit_time_basis"] != basis:
        raise ValueError("commit time basis mismatch")
    periods = value["periods"]
    if not isinstance(periods, list) or len(periods) != len(rows):
        raise ValueError("active-day periods mismatch")
    for item, row in zip(periods, rows):
        if not isinstance(item, dict) or set(item) != _PERIOD_FIELDS or item["period"] != row["period"]:
            raise ValueError("invalid active-day period")
        count = row["commit_count"]
        if item["commit_count"] != count or (item["commit_count"] is not None and type(item["commit_count"]) is not int):
            raise ValueError("commit count mismatch")
        reason = reasons[row["period"]]
        if reason is not None:
            if item["status"] != "unknown" or item["active_days"] is not None or item["reason"] != reason:
                raise ValueError("unavailable active days must remain unknown")
        else:
            days = item["active_days"]
            year, month = map(int, row["period"].split("-"))
            if (item["status"] != "complete" or item["reason"] is not None or type(days) is not int
                    or not 0 <= days <= min(count, calendar.monthrange(year, month)[1])
                    or (count > 0 and days == 0)):
                raise ValueError("invalid active days")
    return value
