"""Fixed, secret-free v2 window query semantics shared with reuse proofs."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone


def window_parameters(platform: str, resource: str, since: date, until: date) -> dict[str, str]:
    start = datetime.combine(since, time.min, tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
    end = datetime.combine(until + timedelta(days=1), time.min, tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
    if resource == "commits":
        # APIs include the end instant; the authoritative local filter remains
        # UTC half-open and discards an event exactly at end_exclusive.
        return {"since": start, "until": end}
    if platform == "gitlab" and resource in {"issues", "pull_requests"}:
        return {"created_after": start, "created_before": end, "order_by": "created_at", "sort": "desc"}
    if platform == "gitee" and resource == "issues":
        # This is an updated-at lower bound, not a creation-time metric. Retain
        # local created_at filtering and the explicit descending creation order.
        return {"since": start, "sort": "created", "direction": "desc"}
    if platform == "gitee" and resource == "pull_requests":
        return {"sort": "created", "direction": "desc"}
    return {}
