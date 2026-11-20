"""UTC month-end timing from a completed, locally recorded release history."""
from __future__ import annotations

from bisect import bisect_left
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any


RELEASE_TIMING_METRICS = frozenset({"days_since_latest_release", "latest_release_interval_days"})
_FIELDS = frozenset({"schema_version", "basis", "observed_at", "history_sha256", "periods", "content_sha256"})
_PERIOD_FIELDS = frozenset({"period", "latest_published_at", "previous_published_at", "reason"})


def build_release_timing(
    rows: Sequence[Mapping[str, Any]], validated_history: Mapping[str, Any],
) -> dict[str, Any]:
    """Calculate evidence for each emitted month, including prior-window releases."""
    observed_at = _timestamp(validated_history["observed_at"])
    dates = validated_history["published_at"]
    timestamps = [_timestamp(value) for value in dates]
    periods = []
    for row in rows:
        end = _timestamp(row["period_end"])
        count = bisect_left(timestamps, end) if end <= observed_at else 0
        latest = dates[count - 1] if count else None
        previous = dates[count - 2] if count >= 2 else None
        periods.append({
            "period": row["period"],
            "latest_published_at": latest,
            "previous_published_at": previous,
            "reason": _reason(end, observed_at, latest, previous),
        })
    evidence = {
        "schema_version": 1,
        "basis": "released_at" if validated_history["platform"] == "gitlab" else "published_at",
        "observed_at": validated_history["observed_at"],
        "history_sha256": validated_history["content_sha256"],
        "periods": periods,
    }
    return {**evidence, "content_sha256": _digest(evidence)}


def validate_release_timing(
    summary: Mapping[str, Any], rows: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, dict[str, Any]] | None:
    """Check recorded evidence and derive scalar values; absence remains unknown."""
    if "release_timing" not in summary:
        return None
    timing = summary["release_timing"]
    if not isinstance(timing, Mapping) or set(timing) != _FIELDS or type(timing["schema_version"]) is not int or timing["schema_version"] != 1:
        raise ValueError("invalid release timing evidence")
    if not isinstance(timing["history_sha256"], str) or not re.fullmatch(r"[a-f0-9]{64}", timing["history_sha256"]):
        raise ValueError("invalid release history digest")
    observed = _evidence_timestamp(timing["observed_at"])
    if observed > _timestamp(summary.get("generated_at")):
        raise ValueError("release history observed after metrics generation")
    _validate_basis(summary, timing["basis"], observed)
    periods = timing["periods"]
    if (not isinstance(periods, list) or len(periods) != summary["period_count"]
            or (rows is not None and len(periods) != len(rows))):
        raise ValueError("invalid release timing periods")
    if not periods:
        _verify_digest(timing)
        return {}

    start = _timestamp(summary["period_start"])
    if start != datetime(start.year, start.month, 1, tzinfo=timezone.utc):
        raise ValueError("invalid release timing month start")
    values = {}
    prior_end = prior_latest = prior_previous = None
    for index, item in enumerate(periods):
        if not isinstance(item, Mapping) or set(item) != _PERIOD_FIELDS:
            raise ValueError("invalid release timing period")
        period = start.date().isoformat()[:7]
        end = _next_month(start)
        if item["period"] != period or (rows is not None and (
            rows[index]["period"] != period or _timestamp(rows[index]["period_start"]) != start
            or _timestamp(rows[index]["period_end"]) != end
        )):
            raise ValueError("release timing does not match metric months")
        latest = _evidence_timestamp(item["latest_published_at"]) if item["latest_published_at"] is not None else None
        previous = _evidence_timestamp(item["previous_published_at"]) if item["previous_published_at"] is not None else None
        if (item["reason"] != _reason(end, observed, latest, previous)
                or (latest is not None and (end > observed or latest >= end))
                or (previous is not None and (latest is None or previous > latest))):
            raise ValueError("release timing exceeds the observation boundary")
        if prior_end is not None and end <= observed:
            if latest == prior_latest:
                if previous != prior_previous:
                    raise ValueError("release history changed between months")
            elif (latest is None or latest < prior_end
                  or (prior_latest is not None and (previous is None or previous < prior_latest))
                  or (previous is not None and previous != prior_latest and previous < prior_end)):
                raise ValueError("release history goes backward between months")
        values[period] = {
            **item,
            "days_since_latest_release": (end - latest).total_seconds() / 86400 if latest is not None else None,
            "latest_release_interval_days": (latest - previous).total_seconds() / 86400 if previous is not None else None,
        }
        prior_end, prior_latest, prior_previous = end, latest, previous
        start = end
    if start != _timestamp(summary["period_end"]):
        raise ValueError("release timing does not match metrics range")
    _verify_digest(timing)
    return values


def _validate_basis(summary: Mapping[str, Any], basis: Any, observed: datetime) -> None:
    identity = summary.get("repository_identity") or {}
    source = summary.get("source") or {}
    collection = source.get("resources", {}).get("releases", {}).get("collection", {})
    if summary.get("schema_version") == 1:
        if basis != "published_at" or collection.get("status") != "success":
            raise ValueError("release timing has no supported collection evidence")
    elif (identity.get("platform") not in {"gitee", "gitlab"}
          or basis != ("released_at" if identity["platform"] == "gitlab" else "published_at")
          or collection.get("status") != "complete"
          or _timestamp(collection.get("snapshot_at")) != observed):
        raise ValueError("release timing has no supported collection evidence")


def _reason(end: datetime, observed: datetime, latest, previous) -> str | None:
    if end > observed:
        return "month_after_capture"
    if latest is None:
        return "no_observed_release"
    return "one_observed_release" if previous is None else None


def _digest(evidence: Mapping[str, Any]) -> str:
    content = json.dumps(evidence, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _verify_digest(evidence: Mapping[str, Any]) -> None:
    if evidence["content_sha256"] != _digest({key: value for key, value in evidence.items() if key != "content_sha256"}):
        raise ValueError("release timing evidence digest is invalid")


def _timestamp(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("release timing timestamp is invalid")
    timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if timestamp.utcoffset() is None:
        raise ValueError("release timing timestamp requires timezone")
    return timestamp.astimezone(timezone.utc)


def _evidence_timestamp(value: Any) -> datetime:
    timestamp = _timestamp(value)
    precision = "microseconds" if timestamp.microsecond else "seconds"
    if value != timestamp.isoformat(timespec=precision).replace("+00:00", "Z"):
        raise ValueError("release timing evidence timestamp is not canonical UTC")
    return timestamp


def _next_month(start: datetime) -> datetime:
    year, month = (start.year + 1, 1) if start.month == 12 else (start.year, start.month + 1)
    return datetime(year, month, 1, tzinfo=timezone.utc)
