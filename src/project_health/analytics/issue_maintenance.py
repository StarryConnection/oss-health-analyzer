"""Auditable monthly repository-wide Issue lifecycle metrics."""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any

from project_health.ingestion.issue_history import ISSUE_HISTORY_BASIS, ISSUE_HISTORY_FAILURES, MAX_ISSUE_HISTORY_MONTHS

ISSUE_MAINTENANCE_METRICS = frozenset({"issue_repository_closed_count", "issue_backlog_at_month_end"})
_FIELDS = frozenset({"schema_version", "basis", "repository_id", "observed_at", "history_sha256", "status", "reason", "periods", "content_sha256"})
_PERIOD_FIELDS = frozenset({"period", "issue_repository_closed_count", "issue_backlog_at_month_end", "reason"})


def _time(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("invalid timestamp")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.utcoffset() is None:
            raise ValueError("timestamp has no timezone")
        return result.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ValueError("invalid timestamp") from exc


def _canonical(value: Any) -> datetime:
    result = _time(value)
    if value != result.isoformat(timespec="microseconds" if result.microsecond else "seconds").replace("+00:00", "Z"):
        raise ValueError("noncanonical timestamp")
    return result


def _next(value: datetime) -> datetime:
    return datetime(value.year + (value.month == 12), value.month % 12 + 1, 1, tzinfo=timezone.utc)


def closed_month_window(start: datetime, end: datetime, observed: datetime) -> tuple[datetime, datetime] | None:
    """Return the complete observable UTC months as one half-open interval."""
    first = datetime(start.year, start.month, 1, tzinfo=timezone.utc)
    if first < start:
        first = _next(first)
    cutoff = min(end, observed)
    last = datetime(cutoff.year, cutoff.month, 1, tzinfo=timezone.utc)
    span = (last.year - first.year) * 12 + last.month - first.month
    return (first, last) if 0 < span <= MAX_ISSUE_HISTORY_MONTHS else None


def _digest(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def _reason(start: datetime, end: datetime, window_start: datetime, window_end: datetime, observed: datetime, status: str, reason: str | None) -> str | None:
    if status == "unavailable":
        return reason
    if start < window_start or end > window_end:
        return "window_partial"
    if end > observed:
        return "month_after_capture"
    return None


def build_issue_maintenance(rows: Sequence[Mapping[str, Any]], history: Mapping[str, Any], *, window_start: datetime, window_end: datetime) -> dict[str, Any]:
    """Replay creations and transitions once, using half-open UTC months."""
    observed = _canonical(history["observed_at"])
    timeline = []
    for issue in history.get("issues", []):
        timeline.append((_canonical(issue["created_at"]), 0, issue["id"], "created"))
    for event in history.get("events", []):
        timeline.append((_canonical(event["at"]), 1, event["issue_id"], event["type"]))
    timeline.sort(key=lambda item: (item[0], item[1]))
    position = 0
    opened: set[Any] = set()
    periods = []
    for row in rows:
        start, end = _time(row["period_start"]), _time(row["period_end"])
        closed = set()
        while position < len(timeline) and timeline[position][0] < end:
            at, _, issue_id, kind = timeline[position]
            if kind in {"created", "reopened"}:
                opened.add(issue_id)
            else:
                opened.discard(issue_id)
                if at >= start:
                    closed.add(issue_id)
            position += 1
        reason = _reason(start, end, window_start, window_end, observed, history["status"], history["reason"])
        periods.append({"period": row["period"], "issue_repository_closed_count": len(closed) if reason is None else None,
                        "issue_backlog_at_month_end": len(opened) if reason is None else None, "reason": reason})
    result = {"schema_version": 1, "basis": ISSUE_HISTORY_BASIS, "repository_id": history["repository_id"],
              "observed_at": history["observed_at"], "history_sha256": history["content_sha256"],
              "status": history["status"], "reason": history["reason"], "periods": periods}
    return {**result, "content_sha256": _digest(result)}


def validate_issue_maintenance(summary: Mapping[str, Any], rows: Sequence[Mapping[str, Any]] | None = None) -> dict[str, dict[str, Any]] | None:
    """Validate the persisted evidence and its relationship to the metric rows."""
    try:
        return _validate_issue_maintenance(summary, rows)
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid issue maintenance evidence") from exc


def _validate_issue_maintenance(summary: Mapping[str, Any], rows: Sequence[Mapping[str, Any]] | None = None) -> dict[str, dict[str, Any]] | None:
    if "issue_maintenance" not in summary:
        return None
    evidence = summary["issue_maintenance"]
    if not isinstance(evidence, Mapping) or set(evidence) != _FIELDS or type(evidence["schema_version"]) is not int or evidence["schema_version"] != 1 or evidence["basis"] != ISSUE_HISTORY_BASIS:
        raise ValueError("invalid issue maintenance evidence")
    for key in ("history_sha256", "content_sha256"):
        if not isinstance(evidence[key], str) or not re.fullmatch(r"[0-9a-f]{64}", evidence[key]):
            raise ValueError("invalid issue evidence digest")
    if evidence["content_sha256"] != _digest({k: v for k, v in evidence.items() if k != "content_sha256"}):
        raise ValueError("issue evidence digest mismatch")
    status, reason, repo_id = evidence["status"], evidence["reason"], evidence["repository_id"]
    if (not isinstance(status, str) or status not in {"complete", "unavailable"}
            or (status == "complete" and reason is not None)
            or (status == "unavailable" and (not isinstance(reason, str) or reason not in ISSUE_HISTORY_FAILURES))):
        raise ValueError("invalid issue evidence status")
    if repo_id is not None and (not isinstance(repo_id, str) or not re.fullmatch(r"[1-9][0-9]*", repo_id)):
        raise ValueError("invalid issue repository id")
    if status == "complete" and repo_id is None:
        raise ValueError("missing issue repository id")
    observed = _canonical(evidence["observed_at"])
    if observed > _time(summary.get("generated_at")):
        raise ValueError("issue capture after generation")
    source = summary.get("source")
    if not isinstance(source, Mapping):
        raise ValueError("issue evidence requires source")
    window = source.get("requested_window")
    if not isinstance(window, Mapping):
        raise ValueError("issue evidence requires source window")
    window_start, window_end = _time(window.get("start")), _time(window.get("end_exclusive"))
    if window_start >= window_end:
        raise ValueError("invalid issue source window")
    if status == "complete" and (summary.get("schema_version") != 1 or source.get("resources", {}).get("issues", {}).get("collection", {}).get("status") != "success"):
        raise ValueError("unsupported issue source")
    periods = evidence["periods"]
    if not isinstance(periods, list) or type(summary.get("period_count")) is not int or len(periods) != summary["period_count"] or (rows is not None and len(rows) != len(periods)):
        raise ValueError("invalid issue periods")
    expected_months = closed_month_window(window_start, window_end, observed) if status == "complete" else None
    if not periods:
        if expected_months is not None:
            raise ValueError("issue metrics omit requested months")
        if summary.get("period_start") is not None or summary.get("period_end") is not None:
            raise ValueError("invalid empty issue period range")
        return {}
    start = _time(summary.get("period_start"))
    if expected_months is not None and (start > expected_months[0] or _time(summary.get("period_end")) < expected_months[1]):
        raise ValueError("issue metrics omit requested months")
    if start != datetime(start.year, start.month, 1, tzinfo=timezone.utc):
        raise ValueError("invalid issue period start")
    result = {}
    for index, item in enumerate(periods):
        end = _next(start)
        period = start.strftime("%Y-%m")
        if not isinstance(item, Mapping) or set(item) != _PERIOD_FIELDS or item["period"] != period:
            raise ValueError("invalid issue period")
        if rows is not None and (rows[index].get("period") != period or _time(rows[index].get("period_start")) != start or _time(rows[index].get("period_end")) != end):
            raise ValueError("issue period does not match metrics")
        expected = _reason(start, end, window_start, window_end, observed, status, reason)
        if item["reason"] != expected:
            raise ValueError("issue period quality mismatch")
        for key in ISSUE_MAINTENANCE_METRICS:
            value = item[key]
            if (expected is None and (type(value) is not int or value < 0)) or (expected is not None and value is not None):
                raise ValueError("invalid issue metric value")
        result[period] = dict(item)
        start = end
    if start != _time(summary.get("period_end")):
        raise ValueError("issue period range mismatch")
    return result


def issue_maintenance_source(summary: Mapping[str, Any], validated_periods: Mapping[str, dict[str, Any]] | None, periods: Iterable[str]) -> dict[str, Any] | None:
    """Project validated evidence to the selected months for downstream consumers."""
    if validated_periods is None:
        return None
    evidence = summary["issue_maintenance"]
    return {**{key: evidence[key] for key in ("basis", "repository_id", "observed_at", "history_sha256", "status", "reason")},
            "periods": [validated_periods[period] for period in periods]}
