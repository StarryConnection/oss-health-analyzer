"""Strict optional summaries of identifiable contributors."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import datetime, timezone
import math
import re
from typing import Any

from project_health.analytics.contributor_structure import (
    calculate_contribution_concentration,
    calculate_contributor_retention,
)
from project_health.analytics.coverage import validate_source
from project_health.platforms import DEFAULT_URLS, normalize_platform_repository, validate_repository_identity


_MONTH = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_PERIOD_FIELDS = frozenset({
    "period", "status", "reason", "resource_status", "window_status", "invalid_count",
    "observed_commit_count", "identified_account_commit_count",
    "identified_account_author_count", "account_id_coverage_share",
    "unknown_author_commit_count", "known_bot_commit_count", "known_bot_author_count",
    "known_bot_without_account_id_commit_count", "bot_status_unknown_commit_count",
    "bot_status_unknown_author_count", "author_identity_status", "author_identity_reason",
    "concentration", "retention", "retention_reason",
})
_CONCENTRATION_FIELDS = frozenset({
    "scope", "denominator_commit_count", "denominator_author_count", "top1_commit_count",
    "top3_commit_count", "top1_share", "top3_share", "reason",
})
_RETENTION_FIELDS = frozenset({
    "status", "reason", "base_month", "current_month", "base", "current",
    "base_author_count", "current_author_count", "observed_intersection_author_count",
    "retention_share",
})
_SIDE_FIELDS = frozenset({
    "month", "resource_status", "window_status", "invalid_count", "status", "reason",
    "observed_commit_count", "identified_account_commit_count",
    "identified_account_author_count", "account_id_coverage_share",
    "unknown_author_commit_count", "known_bot_commit_count", "known_bot_author_count",
    "known_bot_without_account_id_commit_count", "bot_status_unknown_commit_count",
    "bot_status_unknown_author_count", "author_identity_status", "author_identity_reason",
    "identifiable_non_bot_commit_count", "identifiable_non_bot_author_count",
})
_STATUS = frozenset({"complete", "incomplete", "unavailable", "missing"})
_RESOURCE = _STATUS | {"unknown"}
_WINDOW = frozenset({"full", "partial", "unknown"})
_REASONS = frozenset({
    None, "commit_resource_missing",
    "commit_resource_unavailable", "commit_resource_incomplete",
    "invalid_commit_records", "month_window_partial", "month_window_unknown",
    "concentration_evidence_incomplete",
})
_AUTHOR_STATUS = frozenset({"complete", "incomplete", "no_samples"})
_AUTHOR_REASON = frozenset({
    None, "no_commit_samples", "author_id_unavailable",
    "known_bot_id_unavailable", "bot_status_unknown", "multiple_identity_limitations",
})
_RETENTION_REASONS = frozenset({
    None, "months_not_adjacent", "base_no_identifiable_non_bot_authors",
    "base_commit_resource_missing", "base_commit_resource_unavailable",
    "base_commit_resource_incomplete", "base_invalid_commit_records",
    "base_month_window_partial", "base_month_window_unknown",
    "base_concentration_evidence_incomplete", "current_commit_resource_missing",
    "current_commit_resource_unavailable", "current_commit_resource_incomplete",
    "current_invalid_commit_records", "current_month_window_partial",
    "current_month_window_unknown", "current_concentration_evidence_incomplete",
})
def build_contributor_extensions(
    summary: Mapping[str, Any],
    metric_rows: Sequence[Mapping[str, Any]],
    commits: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Build an additive summary from normalized commits in the selected run."""

    context = _context(summary, metric_rows)
    if isinstance(commits, (str, bytes, bytearray)) or not isinstance(commits, Sequence):
        raise ValueError("commits must be a sequence of normalized records")
    if len(commits) != context["source"]["processing_written"]:
        raise ValueError("processed commits do not match the curated source count")
    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    seen: set[str] = set()
    months = set(context["months"])
    window = context["source"]["requested_window"]
    bounds = (
        (_timestamp(window["start"], "source window start"), _timestamp(window["end_exclusive"], "source window end"))
        if window is not None else None
    )
    for record in commits:
        if not isinstance(record, Mapping):
            raise ValueError("commit record must be an object")
        record_id = record.get("record_id")
        if not isinstance(record_id, str) or not record_id or record_id != record_id.strip():
            raise ValueError("commit record_id is invalid")
        if record_id in seen:
            raise ValueError("commit record_id is duplicated")
        seen.add(record_id)
        event_time = _timestamp(record.get("event_time"), "commit event_time")
        month = event_time.strftime("%Y-%m")
        if month not in months:
            raise ValueError("commit event_time is outside the selected metric months")
        if bounds is not None and not bounds[0] <= event_time < bounds[1]:
            raise ValueError("commit event_time is outside the source window")
        groups[month].append(record)

    scope = {
        "platform": context["platform"],
        "instance_url": context["instance_url"],
        "repo": context["repo"],
        "source_run_id": context["source_run_id"],
    }
    if context["repository_identity"] is not None:
        scope["repository_identity"] = context["repository_identity"]

    source = context["source"]
    resource_status = _resource_status(source)
    invalid = source["processing_invalid"] or 0
    periods = []
    for index, month in enumerate(context["months"]):
        window_status = _window_status(month, source["requested_window"])
        current = groups.get(month, [])
        calculated = calculate_contribution_concentration(
            scope, month, current,
            resource_status if resource_status != "unknown" else "incomplete",
            invalid_count=invalid,
            window_status=window_status,
        )
        retention = None
        if index and _next_month(context["months"][index - 1]) == month:
            base_month = context["months"][index - 1]
            base = {
                "month": base_month, "commits": groups.get(base_month, []),
                "resource_status": resource_status if resource_status != "unknown" else "incomplete",
                "invalid_count": invalid,
                "window_status": _window_status(base_month, source["requested_window"]),
            }
            recent = {
                "month": month, "commits": current,
                "resource_status": resource_status if resource_status != "unknown" else "incomplete",
                "invalid_count": invalid, "window_status": window_status,
            }
            retention = _retention_summary(calculate_contributor_retention(scope, base, recent))
        periods.append(_period_summary(calculated, retention, source))

    output = {
        "schema_version": 1,
        "kind": "contributor_structure",
        "curated_schema_version": context["curated_schema_version"],
        "repo": context["repo"],
        "source_run_id": context["source_run_id"],
        "source": source,
        "periods": periods,
    }
    if context["repository_identity"] is not None:
        output["repository_identity"] = context["repository_identity"]
    return validate_contributor_extensions(output, summary=summary, metric_rows=metric_rows)


def validate_contributor_extensions(
    value: Mapping[str, Any],
    *,
    summary: Mapping[str, Any],
    metric_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Validate the extension against its strict summary and metric scope."""

    context = _context(summary, metric_rows)
    if not isinstance(value, Mapping):
        raise ValueError("contributor extension must be an object")
    required = {
        "schema_version", "kind", "curated_schema_version", "repo", "source_run_id",
        "source", "periods",
    }
    if context["repository_identity"] is not None:
        required.add("repository_identity")
    if set(value) != required:
        raise ValueError("contributor extension fields are invalid")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise ValueError("contributor extension schema_version is unsupported")
    if value.get("kind") != "contributor_structure":
        raise ValueError("contributor extension kind is unsupported")
    if value.get("curated_schema_version") != context["curated_schema_version"] or type(value.get("curated_schema_version")) is not int:
        raise ValueError("contributor extension curated schema version does not match")
    if value.get("repo") != context["repo"] or value.get("source_run_id") != context["source_run_id"]:
        raise ValueError("contributor extension scope does not match the curated source")
    if context["repository_identity"] is not None:
        try:
            identity = validate_repository_identity(value.get("repository_identity"))
        except (TypeError, ValueError) as exc:
            raise ValueError("contributor extension repository identity is invalid") from exc
        if identity != context["repository_identity"]:
            raise ValueError("contributor extension repository identity does not match")
    if value.get("source") != context["source"]:
        raise ValueError("contributor extension source reference does not match")
    periods = value.get("periods")
    if not isinstance(periods, list) or len(periods) != len(context["months"]):
        raise ValueError("contributor extension periods do not match curated metrics")
    for index, (period, month) in enumerate(zip(periods, context["months"], strict=True)):
        previous = periods[index - 1] if index else None
        _validate_period(period, month, context["source"], context["months"], index, previous)
    return deepcopy(dict(value))


def _context(summary: Mapping[str, Any], metric_rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if not isinstance(summary, Mapping):
        raise ValueError("curated summary must be an object")
    version = summary.get("schema_version")
    if type(version) is not int or version not in {1, 2}:
        raise ValueError("curated summary schema_version is unsupported")
    repo, run_id = summary.get("repo"), summary.get("source_run_id")
    if not isinstance(repo, str) or not isinstance(run_id, str) or not _RUN_ID.fullmatch(run_id) or ".." in run_id:
        raise ValueError("curated summary scope is invalid")

    identity = None
    if version == 2:
        try:
            identity = validate_repository_identity(summary.get("repository_identity"))
        except (TypeError, ValueError) as exc:
            raise ValueError("curated summary repository identity is invalid") from exc
        if repo != identity["path"]:
            raise ValueError("curated summary repo does not match repository identity")
        platform, instance = identity["platform"], identity["instance_url"]
    else:
        if "repository_identity" in summary:
            raise ValueError("legacy curated summary cannot carry repository identity")
        platform, instance = "github", DEFAULT_URLS["github"]
        try:
            if normalize_platform_repository(repo, platform, instance) != repo:
                raise ValueError
        except ValueError as exc:
            raise ValueError("legacy curated summary scope is unsupported") from exc

    if "source" not in summary:
        raise ValueError("curated summary source is missing; contributor extension cannot be rebuilt")
    try:
        validated_source = validate_source(summary["source"], repository_identity=identity, repo=repo)
    except (TypeError, ValueError) as exc:
        raise ValueError("curated summary source is invalid") from exc
    if validated_source["schema_version"] != version:
        raise ValueError("curated summary and source schema versions do not match")
    source = _source_reference(validated_source)

    if isinstance(metric_rows, (str, bytes, bytearray)) or not isinstance(metric_rows, Sequence):
        raise ValueError("metric_rows must be a sequence")
    months = []
    for row in metric_rows:
        if not isinstance(row, Mapping):
            raise ValueError("metric row must be an object")
        if (
            type(row.get("schema_version")) is not int or row["schema_version"] != version
            or row.get("repo") != repo or row.get("source_run_id") != run_id
        ):
            raise ValueError("metric row does not match the curated source")
        if version == 2 and row.get("repository_id") != identity["repository_id"]:
            raise ValueError("metric row repository identity does not match")
        if version == 1 and "repository_id" in row:
            raise ValueError("legacy metric row cannot carry repository identity")
        month = row.get("period")
        _validate_month(month)
        if months and month <= months[-1]:
            raise ValueError("metric months must be unique and ordered")
        months.append(month)

    if type(summary.get("period_count")) is not int or summary["period_count"] != len(months):
        raise ValueError("curated summary period_count does not match metric rows")
    if months:
        if summary.get("period_start") != _month_start(months[0]) or summary.get("period_end") != _month_start(_next_month(months[-1])):
            raise ValueError("curated summary period range does not match metrics")
        window = source["requested_window"]
        if window is not None:
            start, end = _timestamp(window["start"], "source window start"), _timestamp(window["end_exclusive"], "source window end")
            for month in months:
                if _timestamp(_month_start(_next_month(month)), "metric month end") <= start or _timestamp(_month_start(month), "metric month start") >= end:
                    raise ValueError("metric month is outside the source window")
    elif summary.get("period_start") is not None or summary.get("period_end") is not None:
        raise ValueError("empty curated metrics must not declare a period range")

    return {
        "curated_schema_version": version, "platform": platform, "instance_url": instance,
        "repo": repo, "source_run_id": run_id, "repository_identity": identity,
        "source": source, "months": months,
    }


def _source_reference(source: Mapping[str, Any]) -> dict[str, Any]:
    resource = source["resources"]["commits"]
    collection, processing = resource["collection"], resource["processing"]
    source_version = source["schema_version"]
    processing_invalid = processing["invalid"]
    result = {
        "status": "known", "source_schema_version": source_version, "resource": "commits",
        "requested_window": deepcopy(source["requested_window"]),
        "collection_status": "complete" if source_version == 1 else collection["status"],
        "processing_status": "incomplete" if processing_invalid else "complete",
        "actor_identity_status": resource.get("actor_identity", {}).get("status", "unknown"),
        "page_count": collection["page_count"], "fetched": collection["fetched"],
        "collection_written": collection["written"], "collection_skipped": collection["skipped"],
        "processing_written": processing["written"], "processing_invalid": processing_invalid,
        "processing_duplicates": processing["duplicates"], "processing_skipped": processing["skipped"],
        "processing_filtered": processing.get("filtered"), "snapshot_at": collection.get("snapshot_at"),
    }
    provenance = source.get("resource_provenance")
    provenance_resources = provenance.get("resources") if isinstance(provenance, Mapping) else None
    if isinstance(provenance_resources, Mapping) and "commits" in provenance_resources:
        # validate_source has already reduced this to the strict public schema.
        result["resource_provenance"] = deepcopy(provenance_resources["commits"])
    return result


def _resource_status(source: Mapping[str, Any]) -> str:
    if source.get("resource_provenance", {}).get("source") == "page_resumed":
        return "incomplete"
    if source["collection_status"] == "unavailable":
        return "unavailable"
    if source["collection_status"] != "complete":
        return "incomplete"
    return "complete"


def _window_status(month: str, window: Mapping[str, str] | None) -> str:
    if window is None:
        return "unknown"
    start = _timestamp(window["start"], "source window start")
    end = _timestamp(window["end_exclusive"], "source window end")
    month_start = _timestamp(_month_start(month), "metric month start")
    month_end = _timestamp(_month_start(_next_month(month)), "metric month end")
    return "full" if start <= month_start and end >= month_end else "partial"


def _period_summary(result: Mapping[str, Any], retention: Mapping[str, Any] | None, source: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "period": result["month"], "status": result["status"],
        "reason": result["reason"],
        "resource_status": result["resource_status"],
        "window_status": result["window_status"],
        "invalid_count": source["processing_invalid"],
        **{
            field: result[field] for field in (
                "observed_commit_count", "identified_account_commit_count",
                "identified_account_author_count", "account_id_coverage_share",
                "unknown_author_commit_count", "known_bot_commit_count", "known_bot_author_count",
                "known_bot_without_account_id_commit_count", "bot_status_unknown_commit_count",
                "bot_status_unknown_author_count", "author_identity_status", "author_identity_reason",
            )
        },
        "concentration": {key: result["concentration"][key] for key in _CONCENTRATION_FIELDS},
        "retention": retention,
        "retention_reason": retention["reason"] if retention is not None else "previous_month_not_in_metrics",
    }


def _retention_summary(result: Mapping[str, Any]) -> dict[str, Any]:
    def side(source: Mapping[str, Any]) -> dict[str, Any]:
        keys = (
            "month", "resource_status", "window_status", "invalid_count", "status", "reason",
            "observed_commit_count", "identified_account_commit_count",
            "identified_account_author_count", "account_id_coverage_share",
            "unknown_author_commit_count", "known_bot_commit_count", "known_bot_author_count",
            "known_bot_without_account_id_commit_count", "bot_status_unknown_commit_count",
            "bot_status_unknown_author_count", "author_identity_status", "author_identity_reason",
            "identifiable_non_bot_commit_count", "identifiable_non_bot_author_count",
        )
        return {key: deepcopy(source[key]) for key in keys}

    values = result["retention"]
    return {
        "status": result["status"], "reason": result["reason"],
        "base_month": result["base_month"], "current_month": result["current_month"],
        "base": side(result["base"]), "current": side(result["current"]),
        "base_author_count": values["base_author_count"],
        "current_author_count": values["current_author_count"],
        "observed_intersection_author_count": values["observed_intersection_author_count"],
        "retention_share": values["retention_share"],
    }


def _validate_period(
    period: Any,
    month: str,
    source: Mapping[str, Any],
    months: Sequence[str],
    index: int,
    previous_period: Mapping[str, Any] | None,
) -> None:
    if not isinstance(period, Mapping) or set(period) != _PERIOD_FIELDS:
        raise ValueError("contributor extension period fields are invalid")
    if period["period"] != month:
        raise ValueError("contributor extension months do not match curated metrics")
    if not _member(period["status"], _STATUS) or not _member(period["resource_status"], _RESOURCE) or not _member(period["window_status"], _WINDOW):
        raise ValueError("contributor extension period status is invalid")
    if not _member(period["reason"], _REASONS):
        raise ValueError("contributor extension period reason is invalid")
    _count(period["invalid_count"])
    if period["resource_status"] != _resource_status(source):
        raise ValueError("contributor extension resource status does not match source")
    if period["window_status"] != _window_status(month, source["requested_window"]):
        raise ValueError("contributor extension window status does not match source")
    expected_status, expected_reason = _status_reason(
        period["resource_status"], period["invalid_count"], period["window_status"]
    )
    if (period["status"], period["reason"]) != (expected_status, expected_reason):
        raise ValueError("contributor extension period status and reason are inconsistent")

    for key in (
        "observed_commit_count", "identified_account_commit_count", "identified_account_author_count",
        "unknown_author_commit_count", "known_bot_commit_count", "known_bot_author_count",
        "known_bot_without_account_id_commit_count", "bot_status_unknown_commit_count",
        "bot_status_unknown_author_count",
    ):
        _count(period[key])
    if not _member(period["author_identity_status"], _AUTHOR_STATUS) or not _member(period["author_identity_reason"], _AUTHOR_REASON):
        raise ValueError("contributor extension author identity evidence is invalid")
    if (period["author_identity_status"], period["author_identity_reason"]) != _author_identity_status_reason(
        period["observed_commit_count"], period["unknown_author_commit_count"],
        period["known_bot_without_account_id_commit_count"],
        period["bot_status_unknown_commit_count"],
    ):
        raise ValueError("contributor extension author identity status is inconsistent")
    _ratio(period["account_id_coverage_share"])
    concentration = period["concentration"]
    if not isinstance(concentration, Mapping) or set(concentration) != _CONCENTRATION_FIELDS:
        raise ValueError("contributor extension concentration fields are invalid")
    if concentration["scope"] != "identified_non_bot_commits" or not _member(concentration["reason"], _REASONS | {"no_identifiable_non_bot_commits"}):
        raise ValueError("contributor extension concentration scope or reason is invalid")
    for key in ("denominator_commit_count", "denominator_author_count"):
        _count(concentration[key])
    for key in ("top1_commit_count", "top3_commit_count"):
        _count(concentration[key], none=True)
    for key in ("top1_share", "top3_share"):
        _ratio(concentration[key])
    _validate_concentration_relations(period, concentration)
    expected_concentration_reason = (
        "no_identifiable_non_bot_commits"
        if period["status"] == "complete" and concentration["denominator_commit_count"] == 0
        else period["reason"]
    )
    if concentration["reason"] != expected_concentration_reason:
        raise ValueError("contributor extension concentration reason is inconsistent")

    has_previous = index > 0 and months[index - 1] == _previous_month(month)
    if not has_previous:
        if period["retention"] is not None or period["retention_reason"] != "previous_month_not_in_metrics":
            raise ValueError("missing previous metric month must have null retention")
    else:
        _validate_retention(period["retention"], months[index - 1], month, previous_period, period)
        if period["retention_reason"] != period["retention"]["reason"]:
            raise ValueError("contributor extension retention reason is inconsistent")


def _validate_concentration_relations(period: Mapping[str, Any], concentration: Mapping[str, Any]) -> None:
    observed, identified = period["observed_commit_count"], period["identified_account_commit_count"]
    if identified > observed or period["identified_account_author_count"] > identified:
        raise ValueError("contributor extension identified account counts are inconsistent")
    if identified + period["unknown_author_commit_count"] + period["known_bot_without_account_id_commit_count"] != observed:
        raise ValueError("contributor extension observed commit counts are inconsistent")
    if period["known_bot_commit_count"] > observed or period["known_bot_author_count"] > period["known_bot_commit_count"]:
        raise ValueError("contributor extension bot counts are inconsistent")
    if period["known_bot_without_account_id_commit_count"] > period["known_bot_commit_count"]:
        raise ValueError("contributor extension bot ID counts are inconsistent")
    if period["bot_status_unknown_commit_count"] > identified or period["bot_status_unknown_author_count"] > period["bot_status_unknown_commit_count"]:
        raise ValueError("contributor extension unknown bot counts are inconsistent")
    expected_coverage = identified / observed if observed else None
    if not _same_ratio(period["account_id_coverage_share"], expected_coverage):
        raise ValueError("contributor extension account coverage is inconsistent")
    denominator, author_count = concentration["denominator_commit_count"], concentration["denominator_author_count"]
    if denominator > identified or author_count > denominator:
        raise ValueError("contributor extension concentration denominator is inconsistent")
    expected_non_bot_commits = (
        identified
        - (period["known_bot_commit_count"] - period["known_bot_without_account_id_commit_count"])
        - period["bot_status_unknown_commit_count"]
    )
    if denominator != expected_non_bot_commits:
        raise ValueError("contributor extension non-bot denominator is inconsistent")
    top1, top3 = concentration["top1_commit_count"], concentration["top3_commit_count"]
    share1, share3 = concentration["top1_share"], concentration["top3_share"]
    complete = (
        period["status"] == "complete" and period["resource_status"] == "complete"
        and period["window_status"] == "full" and period["invalid_count"] == 0
        and denominator > 0
    )
    if complete:
        if (top1 is None or top3 is None or share1 is None or share3 is None
                or not 1 <= top1 <= top3 <= denominator
                or top3 > min(denominator, 3 * top1)
                or not _same_ratio(share1, top1 / denominator)
                or not _same_ratio(share3, top3 / denominator)):
            raise ValueError("contributor extension concentration ratios are inconsistent")
    elif any(item is not None for item in (top1, top3, share1, share3)):
        raise ValueError("incomplete concentration evidence must keep shares null")
    if period["status"] == "complete" and denominator == 0 and any(
        item is not None for item in (top1, top3, share1, share3)
    ):
        raise ValueError("empty concentration denominator must keep shares null")


def _validate_retention(
    value: Any,
    base_month: str,
    current_month: str,
    base_period: Mapping[str, Any] | None,
    current_period: Mapping[str, Any],
) -> None:
    if not isinstance(value, Mapping) or set(value) != _RETENTION_FIELDS:
        raise ValueError("contributor extension retention fields are invalid")
    if value["base_month"] != base_month or value["current_month"] != current_month:
        raise ValueError("contributor extension retention months are invalid")
    if not _member(value["status"], _STATUS) or not _member(value["reason"], _RETENTION_REASONS):
        raise ValueError("contributor extension retention status or reason is invalid")
    for label in ("base", "current"):
        side = value[label]
        if not isinstance(side, Mapping) or set(side) != _SIDE_FIELDS:
            raise ValueError("contributor extension retention side fields are invalid")
        if side["month"] != (base_month if label == "base" else current_month):
            raise ValueError("contributor extension retention side month is invalid")
        if not _member(side["status"], _STATUS) or not _member(side["resource_status"], _RESOURCE) or not _member(side["window_status"], _WINDOW):
            raise ValueError("contributor extension retention side status is invalid")
        if not _member(side["reason"], _REASONS) or not _member(side["author_identity_status"], _AUTHOR_STATUS) or not _member(side["author_identity_reason"], _AUTHOR_REASON):
            raise ValueError("contributor extension retention side evidence is invalid")
        for key in (
            "invalid_count", "observed_commit_count", "identified_account_commit_count",
            "identified_account_author_count", "unknown_author_commit_count",
            "known_bot_commit_count", "known_bot_author_count",
            "known_bot_without_account_id_commit_count", "bot_status_unknown_commit_count",
            "bot_status_unknown_author_count", "identifiable_non_bot_commit_count",
            "identifiable_non_bot_author_count",
        ):
            _count(side[key])
        _ratio(side["account_id_coverage_share"])
        expected_coverage = side["identified_account_commit_count"] / side["observed_commit_count"] if side["observed_commit_count"] else None
        if side["identified_account_commit_count"] > side["observed_commit_count"] or not _same_ratio(side["account_id_coverage_share"], expected_coverage):
            raise ValueError("contributor extension retention coverage is inconsistent")
        if side["identifiable_non_bot_author_count"] > side["identifiable_non_bot_commit_count"]:
            raise ValueError("contributor extension retention author counts are inconsistent")
        if side["identifiable_non_bot_commit_count"] != (
            side["identified_account_commit_count"]
            - (side["known_bot_commit_count"] - side["known_bot_without_account_id_commit_count"])
            - side["bot_status_unknown_commit_count"]
        ):
            raise ValueError("contributor extension retention non-bot commits are inconsistent")
        if (side["author_identity_status"], side["author_identity_reason"]) != _author_identity_status_reason(
            side["observed_commit_count"], side["unknown_author_commit_count"],
            side["known_bot_without_account_id_commit_count"],
            side["bot_status_unknown_commit_count"],
        ):
            raise ValueError("contributor extension retention author identity status is inconsistent")
        expected_status, expected_reason = _status_reason(
            side["resource_status"], side["invalid_count"], side["window_status"]
        )
        if (side["status"], side["reason"]) != (expected_status, expected_reason):
            raise ValueError("contributor extension retention side status is inconsistent")

    if base_period is None:
        raise ValueError("contributor extension retention base period is missing")
    _validate_retention_side_matches(value["base"], base_period)
    _validate_retention_side_matches(value["current"], current_period)

    base_count, current_count, intersection = (
        value["base_author_count"], value["current_author_count"],
        value["observed_intersection_author_count"],
    )
    for count in (base_count, current_count, intersection):
        _count(count)
    if (
        base_count != value["base"]["identifiable_non_bot_author_count"]
        or current_count != value["current"]["identifiable_non_bot_author_count"]
        or intersection > min(base_count, current_count)
    ):
        raise ValueError("contributor extension retention counts are inconsistent")
    share = value["retention_share"]
    _ratio(share)
    if value["reason"] is None:
        if base_count == 0 or share is None or not _same_ratio(share, intersection / base_count):
            raise ValueError("contributor extension retention ratio is inconsistent")
    elif share is not None:
        raise ValueError("unavailable retention evidence must keep its share null")
    expected_status, expected_reason = _retention_status_reason(value)
    if (value["status"], value["reason"]) != (expected_status, expected_reason):
        raise ValueError("contributor extension retention status is inconsistent")


def _validate_retention_side_matches(side: Mapping[str, Any], period: Mapping[str, Any]) -> None:
    matching_fields = (
        ("month", "period"), ("resource_status", "resource_status"),
        ("window_status", "window_status"), ("invalid_count", "invalid_count"),
        ("status", "status"), ("reason", "reason"),
        ("observed_commit_count", "observed_commit_count"),
        ("identified_account_commit_count", "identified_account_commit_count"),
        ("identified_account_author_count", "identified_account_author_count"),
        ("account_id_coverage_share", "account_id_coverage_share"),
        ("unknown_author_commit_count", "unknown_author_commit_count"),
        ("known_bot_commit_count", "known_bot_commit_count"),
        ("known_bot_author_count", "known_bot_author_count"),
        ("known_bot_without_account_id_commit_count", "known_bot_without_account_id_commit_count"),
        ("bot_status_unknown_commit_count", "bot_status_unknown_commit_count"),
        ("bot_status_unknown_author_count", "bot_status_unknown_author_count"),
        ("author_identity_status", "author_identity_status"),
        ("author_identity_reason", "author_identity_reason"),
    )
    if any(side[side_key] != period[period_key] for side_key, period_key in matching_fields):
        raise ValueError("contributor extension retention side does not match its period")
    concentration = period["concentration"]
    if (
        side["identifiable_non_bot_commit_count"] != concentration["denominator_commit_count"]
        or side["identifiable_non_bot_author_count"] != concentration["denominator_author_count"]
    ):
        raise ValueError("contributor extension retention counts do not match its period")


def _status_reason(resource_status: str, invalid_count: int, window_status: str) -> tuple[str, str | None]:
    if resource_status == "missing":
        return "missing", "commit_resource_missing"
    if resource_status == "unavailable":
        return "unavailable", "commit_resource_unavailable"
    if resource_status == "incomplete":
        return "incomplete", "commit_resource_incomplete"
    if invalid_count:
        return "incomplete", "invalid_commit_records"
    if window_status == "partial":
        return "incomplete", "month_window_partial"
    if window_status == "unknown":
        return "incomplete", "month_window_unknown"
    return "complete", None


def _author_identity_status_reason(
    observed: int,
    unknown_author: int,
    known_bot_without_account: int,
    bot_status_unknown: int,
) -> tuple[str, str | None]:
    if observed == 0:
        return "no_samples", "no_commit_samples"
    reasons = []
    if unknown_author:
        reasons.append("author_id_unavailable")
    if known_bot_without_account:
        reasons.append("known_bot_id_unavailable")
    if bot_status_unknown:
        reasons.append("bot_status_unknown")
    if not reasons:
        return "complete", None
    return "incomplete", reasons[0] if len(reasons) == 1 else "multiple_identity_limitations"


def _retention_status_reason(value: Mapping[str, Any]) -> tuple[str, str | None]:
    for label in ("base", "current"):
        side = value[label]
        if side["status"] != "complete":
            return side["status"], f"{label}_{side['reason']}"
    if value["base_author_count"] == 0:
        return "complete", "base_no_identifiable_non_bot_authors"
    return "complete", None


def _member(value: Any, choices: frozenset[Any] | set[Any]) -> bool:
    try:
        return value in choices
    except TypeError:
        return False


def _count(value: Any, *, none: bool = False) -> None:
    if none and value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("contributor extension count is invalid")


def _ratio(value: Any) -> None:
    if value is not None and (
        isinstance(value, bool) or not isinstance(value, (int, float))
        or not math.isfinite(value) or not 0 <= value <= 1
    ):
        raise ValueError("contributor extension ratio is invalid")


def _same_ratio(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return left is right
    return (
        not isinstance(left, bool) and isinstance(left, (int, float))
        and math.isfinite(left) and math.isclose(left, right, rel_tol=1e-9, abs_tol=1e-12)
    )


def _validate_month(value: Any) -> None:
    if not isinstance(value, str) or not _MONTH.fullmatch(value):
        raise ValueError("metric period must be a UTC YYYY-MM value")
    try:
        datetime.strptime(value, "%Y-%m")
    except ValueError as exc:
        raise ValueError("metric period must be a valid UTC YYYY-MM value") from exc


def _timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{label} is invalid")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError as exc:
        raise ValueError(f"{label} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{label} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _month_start(month: str) -> str:
    _validate_month(month)
    return f"{month}-01T00:00:00Z"


def _next_month(month: str) -> str:
    _validate_month(month)
    year, number = (int(part) for part in month.split("-"))
    return f"{year + (number == 12):04d}-{1 if number == 12 else number + 1:02d}"


def _previous_month(month: str) -> str:
    _validate_month(month)
    year, number = (int(part) for part in month.split("-"))
    return f"{year - (number == 1):04d}-{12 if number == 1 else number - 1:02d}"
