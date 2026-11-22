"""Auditable monthly repository-wide Issue lifecycle metrics."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import re
from typing import Any

from project_health.ingestion.issue_history import ISSUE_FOLLOW_UP_DAYS as _FOLLOW_UP_DAYS
from project_health.ingestion.issue_history import ISSUE_HISTORY_BASIS, ISSUE_HISTORY_FAILURES, MAX_ISSUE_HISTORY_MONTHS

ISSUE_LIFECYCLE_METRICS = frozenset({"issue_repository_closed_count", "issue_backlog_at_month_end"})
ISSUE_COHORT_METRICS = frozenset({"issue_cohort_close_rate", "issue_first_response_mean_days"})
ISSUE_MAINTENANCE_METRICS = ISSUE_LIFECYCLE_METRICS | ISSUE_COHORT_METRICS
_COHORT_FIELDS = frozenset({"opened", "pending", "closed", "responded", "unanswered", "unknown", "confirmed_mean_days", "reason", "response_reason"})
_RESPONSE_FAILURES = frozenset({"capture_failed", "capture_limit", "history_unverifiable"})
_FOLLOW_UP = timedelta(days=_FOLLOW_UP_DAYS)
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


def _cohort(issues, first_closes, observed, response, metadata, comments, reason):
    cohort = dict.fromkeys(_COHORT_FIELDS)
    if reason is not None:
        cohort["reason"] = reason
        return cohort, None, None
    cohort["opened"] = len(issues)
    cohort["pending"] = sum(observed - created < _FOLLOW_UP for _, created in issues)
    if cohort["pending"]:
        cohort["reason"] = "follow_up_pending"
        return cohort, None, None
    cohort["closed"] = sum(key in first_closes and timedelta(0) <= first_closes[key] - created < _FOLLOW_UP
                           for key, created in issues)
    close_rate = cohort["closed"] / len(issues) if issues else None
    cohort.update(responded=0, unanswered=0, unknown=0)
    durations = []
    if issues and response["status"] == "unavailable":
        cohort["unknown"] = len(issues)
        cohort["response_reason"] = response["reason"]
    elif issues:
        for key, created in issues:
            meta, entries = metadata[key], comments.get(key, ())
            if meta["expected_count"] is None or len(entries) != meta["expected_count"]:
                cohort["unknown"] += 1
                continue
            first, ambiguous = None, None
            for comment in entries:
                at = _canonical(comment["at"])
                if not timedelta(0) <= at - created < _FOLLOW_UP:
                    continue
                author = comment["author_id"]
                if comment["kind"] == "excluded" or (author is not None and author == meta["author_id"]):
                    continue
                if comment["kind"] == "unknown" or author is None or meta["author_id"] is None:
                    ambiguous = at if ambiguous is None else min(ambiguous, at)
                elif first is None or at < first:
                    first = at
            if ambiguous is not None and (first is None or ambiguous < first):
                cohort["unknown"] += 1
            elif first is None:
                cohort["unanswered"] += 1
            else:
                cohort["responded"] += 1
                durations.append((first - created).total_seconds())
        if cohort["unknown"]:
            cohort["response_reason"] = "unknown_samples"
    if durations:
        cohort["confirmed_mean_days"] = sum(durations) / (86400 * len(durations))
    if cohort["response_reason"] is None and not durations:
        cohort["response_reason"] = "no_responses"
    response = cohort["confirmed_mean_days"] if not cohort["unknown"] else None
    return cohort, close_rate, response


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
    if "response_evidence" in history:
        response = history["response_evidence"]
        by_month, first_closes, comments = defaultdict(list), {}, defaultdict(list)
        for instant, _, key, kind in timeline:
            if kind == "created":
                by_month[instant.strftime("%Y-%m")].append((key, instant))
            elif kind == "closed":
                first_closes.setdefault(key, instant)
        metadata = {item["issue_id"]: item for item in response.get("issues", ())}
        for comment in response.get("comments", ()):
            comments[comment["issue_id"]].append(comment)
        for item in periods:
            cohort, close_rate, response_mean = _cohort(
                by_month.get(item["period"], ()), first_closes, observed, response, metadata, comments, item["reason"],
            )
            item.update(cohort=cohort, issue_cohort_close_rate=close_rate, issue_first_response_mean_days=response_mean)
    result = {"schema_version": 1, "basis": ISSUE_HISTORY_BASIS, "repository_id": history["repository_id"],
              "observed_at": history["observed_at"], "history_sha256": history["content_sha256"],
              "status": history["status"], "reason": history["reason"], "periods": periods}
    if "response_evidence" in history:
        result["cohort_basis"] = {"observation_days": _FOLLOW_UP_DAYS, "response_basis": "other_github_user_v1", "comment_status": response["status"], "comment_reason": response["reason"]}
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
    if not isinstance(evidence, Mapping) or set(evidence) not in (_FIELDS, _FIELDS | {"cohort_basis"}) or type(evidence["schema_version"]) is not int or evidence["schema_version"] != 1 or evidence["basis"] != ISSUE_HISTORY_BASIS:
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
    has_cohort = "cohort_basis" in evidence
    if has_cohort:
        basis = evidence["cohort_basis"]
        if (status != "complete" or not isinstance(basis, Mapping)
                or set(basis) != {"observation_days", "response_basis", "comment_status", "comment_reason"}
                or type(basis["observation_days"]) is not int or basis["observation_days"] != _FOLLOW_UP_DAYS
                or basis["response_basis"] != "other_github_user_v1"
                or basis["comment_status"] not in {"complete", "unavailable"}
                or (basis["comment_status"] == "complete" and basis["comment_reason"] is not None)
                or (basis["comment_status"] == "unavailable" and basis["comment_reason"] not in _RESPONSE_FAILURES)):
            raise ValueError("invalid cohort basis")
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
        if not isinstance(item, Mapping) or set(item) != (_PERIOD_FIELDS | (ISSUE_COHORT_METRICS | {"cohort"} if has_cohort else set())) or item["period"] != period:
            raise ValueError("invalid issue period")
        if rows is not None and (rows[index].get("period") != period or _time(rows[index].get("period_start")) != start or _time(rows[index].get("period_end")) != end):
            raise ValueError("issue period does not match metrics")
        expected = _reason(start, end, window_start, window_end, observed, status, reason)
        if item["reason"] != expected:
            raise ValueError("issue period quality mismatch")
        for key in ISSUE_LIFECYCLE_METRICS:
            value = item[key]
            if (expected is None and (type(value) is not int or value < 0)) or (expected is not None and value is not None):
                raise ValueError("invalid issue metric value")
        if has_cohort:
            _validate_cohort(item, expected, evidence["cohort_basis"], start, end, observed)
        result[period] = dict(item)
        start = end
    if start != _time(summary.get("period_end")):
        raise ValueError("issue period range mismatch")
    return result


def _validate_cohort(item: Mapping[str, Any], reason: str | None, basis: Mapping[str, Any], start: datetime, end: datetime, observed: datetime) -> None:
    cohort = item["cohort"]
    if not isinstance(cohort, Mapping) or set(cohort) != _COHORT_FIELDS:
        raise ValueError("invalid issue cohort")
    close, response = item["issue_cohort_close_rate"], item["issue_first_response_mean_days"]
    if reason is not None:
        if cohort != {**dict.fromkeys(_COHORT_FIELDS), "reason": reason} or close is not None or response is not None:
            raise ValueError("invalid unavailable cohort")
        return
    opened, pending = cohort["opened"], cohort["pending"]
    if type(opened) is not int or type(pending) is not int or not 0 <= pending <= opened:
        raise ValueError("invalid cohort counts")
    if pending:
        if observed - end >= _FOLLOW_UP or cohort != {**dict.fromkeys(_COHORT_FIELDS), "opened": opened, "pending": pending, "reason": "follow_up_pending"} or close is not None or response is not None:
            raise ValueError("invalid pending cohort")
        return
    if cohort["reason"] is not None or (opened and observed - start < _FOLLOW_UP):
        raise ValueError("invalid mature cohort")
    counts = [cohort[k] for k in ("closed", "responded", "unanswered", "unknown")]
    if any(type(v) is not int or v < 0 or v > opened for v in counts) or sum(counts[1:]) != opened:
        raise ValueError("invalid mature cohort counts")
    if close != (counts[0] / opened if opened else None) or isinstance(close, bool):
        raise ValueError("invalid cohort close rate")
    mean = cohort["confirmed_mean_days"]
    if counts[1]:
        if isinstance(mean, bool) or not isinstance(mean, (int, float)) or not math.isfinite(mean) or not 0 <= mean < _FOLLOW_UP_DAYS:
            raise ValueError("invalid confirmed response mean")
    elif mean is not None:
        raise ValueError("invalid empty response mean")
    expected_reason = (basis["comment_reason"] if opened and basis["comment_status"] == "unavailable" else
                       "unknown_samples" if counts[3] else "no_responses" if not counts[1] else None)
    if basis["comment_status"] == "unavailable" and opened and (counts[3] != opened or counts[1] or counts[2]):
        raise ValueError("invalid unavailable responses")
    if cohort["response_reason"] != expected_reason or response != (mean if not counts[3] else None) or isinstance(response, bool):
        raise ValueError("invalid response quality")


def issue_maintenance_source(summary: Mapping[str, Any], validated_periods: Mapping[str, dict[str, Any]] | None, periods: Iterable[str]) -> dict[str, Any] | None:
    """Project validated evidence to the selected months for downstream consumers."""
    if validated_periods is None:
        return None
    evidence = summary["issue_maintenance"]
    return {**{key: evidence[key] for key in ("basis", "repository_id", "observed_at", "history_sha256", "status", "reason")},
            **({"cohort_basis": evidence["cohort_basis"]} if "cohort_basis" in evidence else {}),
            "periods": [validated_periods[period] for period in periods]}
