"""Validate source completeness evidence and derive month coverage."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
import re
from typing import Any

from project_health.platforms import validate_repository_identity
from project_health.commit_time import COMMITTED_TIME, GITHUB_SEGMENTED_COMMITS, segmented_commit_entry, validate_commit_time_basis, validate_github_v1_commit_time_basis
from project_health.ingestion.github_commit_segments import require_segment_collection, validate_commit_segments
from project_health.ingestion.github_contributor_snapshot import (
    GITHUB_CONTRIBUTOR_SNAPSHOT, contributor_snapshot_entry, require_contributor_collection, validate_contributor_snapshot,
)
from project_health.analytics.resource_provenance import (
    ResourceProvenanceError,
    validate_resource_provenance_extension,
)


SOURCE_SCHEMA_VERSION = 1
RESOURCE_NAMES = (
    "commits",
    "issues",
    "pull_requests",
    "contributors",
    "releases",
)

_SOURCE_FIELDS = frozenset({"schema_version", "requested_window", "resources"})
_WINDOW_FIELDS = frozenset({"start", "end_exclusive"})
_RESOURCE_FIELDS = frozenset({"collection", "processing"})
_COLLECTION_FIELDS = frozenset(
    {"status", "page_count", "fetched", "written", "skipped"}
)
_PROCESSING_FIELDS = frozenset(
    {
        "status",
        "input_records",
        "written",
        "invalid",
        "duplicates",
        "skipped",
        "invalid_reasons",
    }
)
_V2_COLLECTION_FIELDS = frozenset(
    {
        "status",
        "page_count",
        "fetched",
        "written",
        "skipped",
        "end_reached",
        "time_field",
        "snapshot_at",
        "reason",
        "state_requests",
    }
)
_V2_REQUIRED_COLLECTION_FIELDS = frozenset(
    {"status", "page_count", "fetched", "written", "skipped", "end_reached"}
)
_V2_PROCESSING_FIELDS = _PROCESSING_FIELDS | frozenset(
    {"filtered", "filter_reasons"}
)
_V2_RESOURCE_FIELDS = frozenset({"collection", "processing", "actor_identity"})
_ACTOR_IDENTITY_FIELDS = frozenset({"status", "reason"})
_PERIOD_PATTERN = re.compile(r"^(\d{4})-(\d{2})$")
_INVALID_REASON_CODES = frozenset(
    {
        "invalid_json",
        "not_object",
        "missing_commit_object",
        "invalid_timestamp",
        "issue_is_pull_request",
        "missing_id",
        "invalid_id",
        "missing_required_field",
        "invalid_field_type",
        "invalid_actor",
        "outside_source_window",
    }
)
_MAX_COVERAGE_MONTHS = 1200
_LATEST_EXCLUSIVE_BOUNDARY = datetime(9999, 12, 1, tzinfo=timezone.utc)


def validate_source(
    source: Any,
    *,
    repository_identity: Mapping[str, Any] | None = None,
    repo: str | None = None,
) -> dict[str, Any]:
    """Validate a fixed source-v1 or source-v2 completeness object."""

    if not isinstance(source, Mapping):
        raise ValueError("summary source fields are invalid")
    version = source.get("schema_version")
    if isinstance(version, bool) or not isinstance(version, int) or version not in {1, 2}:
        raise ValueError("summary source schema_version is unsupported")
    allowed_source_fields = _SOURCE_FIELDS | frozenset({"resource_provenance"})
    allowed_source_fields |= frozenset({"commit_time_basis"})
    if version == 1:
        allowed_source_fields |= {"complete_month_window"}
    if not _SOURCE_FIELDS <= set(source) or set(source) - allowed_source_fields:
        raise ValueError("summary source fields are invalid")

    canonical_source = dict(source)
    if "resource_provenance" in source:
        extension = source["resource_provenance"]
        provenance_resources = (
            extension.get("resources") if isinstance(extension, Mapping) else None
        )
        has_reused = (
            isinstance(provenance_resources, Mapping)
            and any(
                isinstance(entry, Mapping) and entry.get("source") in {"reused", "page_resumed", GITHUB_SEGMENTED_COMMITS, GITHUB_CONTRIBUTOR_SNAPSHOT}
                for entry in provenance_resources.values()
            )
        )
        if has_reused and version == 2 and repository_identity is None:
            raise ValueError(
                "summary source resource provenance requires repository identity"
            )
        if has_reused and version == 1 and (
            not isinstance(repo, str) or not repo or repo != repo.strip()
        ):
            raise ValueError("summary source resource provenance requires legacy repo")
        try:
            canonical_source["resource_provenance"] = validate_resource_provenance_extension(
                source.get("resource_provenance"),
                repository_identity=repository_identity if version == 2 else None,
                repo=repo if version == 1 else None,
            )
        except ResourceProvenanceError as exc:
            detail = "unsupported" if "unsupported" in str(exc) else "invalid"
            raise ValueError(f"summary source resource provenance is {detail}") from exc
        except (TypeError, ValueError) as exc:
            raise ValueError("summary source resource provenance is invalid") from exc

    window = source.get("requested_window")
    for page_entry in canonical_source.get("resource_provenance", {}).get("resources", {}).values():
        if page_entry.get("source") == "page_resumed":
            request = page_entry["request"]
            if not isinstance(window, Mapping) or window.get("start") != request["window_start"] or window.get("end_exclusive") != request["window_end_exclusive"]:
                raise ValueError("page provenance window mismatch")
    if not isinstance(window, Mapping) or set(window) != _WINDOW_FIELDS:
        raise ValueError("summary source requested_window is invalid")
    start = _parse_utc_timestamp(window.get("start"), "source window start")
    end = _parse_utc_timestamp(window.get("end_exclusive"), "source window end")
    if start >= end:
        raise ValueError("summary source requested_window must have positive duration")
    if end > _LATEST_EXCLUSIVE_BOUNDARY:
        raise ValueError("summary source requested_window exceeds the supported metric range")
    if _month_span(start, end) > _MAX_COVERAGE_MONTHS:
        raise ValueError("summary source requested_window exceeds the supported coverage range")

    resources = source.get("resources")
    if not isinstance(resources, Mapping) or set(resources) != set(RESOURCE_NAMES):
        raise ValueError("summary source resources are invalid")
    segmented = segmented_commit_entry(canonical_source)
    if segmented is not None:
        if version != 2 or repository_identity is None:
            raise ValueError("segmented Commits require canonical GitHub identity")
        validate_commit_segments(segmented, identity=repository_identity, repo=repo, window=window)
        if not isinstance(resources["commits"], Mapping) or not isinstance(resources["commits"].get("collection"), Mapping):
            raise ValueError("segmented Commit collection evidence is missing")
        require_segment_collection(segmented, resources["commits"]["collection"])
        verified_resources = {"commits"}
        snapshot = contributor_snapshot_entry(canonical_source)
        if snapshot is not None:
            validate_contributor_snapshot(snapshot, identity=repository_identity, repo=repo)
            contributor = resources["contributors"]
            collection = contributor.get("collection") if isinstance(contributor, Mapping) else None
            require_contributor_collection(snapshot, collection)
            verified_resources.add("contributors")
        for name in set(RESOURCE_NAMES) - verified_resources:
            resource = resources[name].get("collection") if isinstance(resources[name], Mapping) else None
            if (not isinstance(resource, Mapping) or resource.get("status") not in {"unavailable", "incomplete"}
                    or resource.get("end_reached") is not False):
                raise ValueError("unverified GitHub resource claims complete coverage")
    page_extension = canonical_source.get("resource_provenance", {})
    if page_extension.get("schema_version") == 2:
        if version != 2:
            raise ValueError("page resource provenance requires source schema 2")
        for name in RESOURCE_NAMES:
            entry = resources.get(name)
            collection = entry.get("collection") if isinstance(entry, Mapping) else None
            if (not isinstance(collection, Mapping) or collection.get("status") != "incomplete"
                    or collection.get("end_reached") is not False
                    or collection.get("reason") != "pagination_drift_unknown"):
                raise ValueError("page resource provenance requires incomplete collection")
    if version == 2:
        result = _validate_v2_source_resources(canonical_source, resources)
        validate_commit_time_basis(result, resources["commits"]["collection"],
                                   repository_identity.get("platform") if repository_identity is not None else None)
        return result

    for name in RESOURCE_NAMES:
        entry = resources.get(name)
        if not isinstance(entry, Mapping) or set(entry) != _RESOURCE_FIELDS:
            raise ValueError(f"summary source resource {name} is invalid")
        collection = entry.get("collection")
        optional_fields = {"time_field"} if name == "commits" else set()
        if name != "contributors" and source.get("commit_time_basis") == COMMITTED_TIME:
            optional_fields.add("undated_skipped")
        if (not isinstance(collection, Mapping) or not _COLLECTION_FIELDS <= set(collection)
                or set(collection) - _COLLECTION_FIELDS - optional_fields):
            raise ValueError(f"summary source resource {name} collection is invalid")
        if collection.get("status") != "success":
            raise ValueError(f"summary source resource {name} collection is incomplete")
        page_count, fetched, collected, collection_skipped = (
            collection.get("page_count"),
            collection.get("fetched"),
            collection.get("written"),
            collection.get("skipped"),
        )
        _require_nonnegative_int(page_count, f"{name} page_count")
        _require_nonnegative_int(fetched, f"{name} fetched")
        _require_nonnegative_int(collected, f"{name} collected")
        _require_nonnegative_int(collection_skipped, f"{name} collection skipped")
        if page_count < 1 or fetched != collected + collection_skipped:
            raise ValueError(f"summary source resource {name} collection counts are inconsistent")
        undated = collection.get("undated_skipped", 0)
        if type(undated) is not int or not 0 <= undated <= collection_skipped:
            raise ValueError(f"summary source resource {name} undated count is invalid")

        processing = entry.get("processing")
        if not isinstance(processing, Mapping) or set(processing) != _PROCESSING_FIELDS:
            raise ValueError(f"summary source resource {name} processing is invalid")
        if processing.get("status") != "success":
            raise ValueError(f"summary source resource {name} processing is incomplete")
        input_records = processing.get("input_records")
        normalized = processing.get("written")
        invalid = processing.get("invalid")
        duplicates = processing.get("duplicates")
        processing_skipped = processing.get("skipped")
        for field_name, value in (
            ("input_records", input_records),
            ("written", normalized),
            ("invalid", invalid),
            ("duplicates", duplicates),
            ("skipped", processing_skipped),
        ):
            _require_nonnegative_int(value, f"{name} {field_name}")
        if (
            input_records != normalized + invalid + duplicates
            or processing_skipped != invalid + duplicates
            or input_records != collected
        ):
            raise ValueError(f"summary source resource {name} processing counts are inconsistent")

        reasons = processing.get("invalid_reasons")
        if not isinstance(reasons, Mapping):
            raise ValueError(f"summary source resource {name} invalid_reasons is invalid")
        reason_total = 0
        for reason, count in reasons.items():
            if not isinstance(reason, str) or reason not in _INVALID_REASON_CODES:
                raise ValueError(f"summary source resource {name} invalid reason is invalid")
            _require_nonnegative_int(count, f"{name} invalid reason count")
            if count == 0:
                raise ValueError(f"summary source resource {name} invalid reason count is invalid")
            reason_total += count
        if reason_total != invalid:
            raise ValueError(f"summary source resource {name} invalid reasons are inconsistent")

    basis = validate_github_v1_commit_time_basis(canonical_source, resources["commits"]["collection"])
    if "complete_month_window" in source:
        complete = source["complete_month_window"]
        if (basis != COMMITTED_TIME or not isinstance(complete, Mapping) or set(complete) != _WINDOW_FIELDS
                or any(item["processing"]["skipped"] for item in resources.values())
                or any(item["collection"].get("undated_skipped") != 0
                       for name, item in resources.items() if name != "contributors")):
            raise ValueError("complete month window lacks complete GitHub collection evidence")
        first = _parse_utc_timestamp(complete["start"], "complete month window start")
        last = _parse_utc_timestamp(complete["end_exclusive"], "complete month window end")
        if not (start <= first < last <= end and _is_month_boundary(first) and _is_month_boundary(last)):
            raise ValueError("complete month window exceeds the requested months")
    return canonical_source


def _validate_v2_source_resources(
    source: Mapping[str, Any],
    resources: Mapping[str, Any],
) -> dict[str, Any]:
    for name in RESOURCE_NAMES:
        entry = resources.get(name)
        if not isinstance(entry, Mapping) or set(entry) != _V2_RESOURCE_FIELDS:
            raise ValueError(f"summary source resource {name} is invalid")
        collection = entry.get("collection")
        if (
            not isinstance(collection, Mapping)
            or set(collection) - _V2_COLLECTION_FIELDS
            or not _V2_REQUIRED_COLLECTION_FIELDS <= set(collection)
        ):
            raise ValueError(f"summary source resource {name} collection is invalid")
        status = collection.get("status")
        if not isinstance(status, str) or status not in {"complete", "unavailable", "incomplete"}:
            raise ValueError(f"summary source resource {name} collection status is invalid")
        page_count, fetched, written, skipped = (
            collection.get("page_count"),
            collection.get("fetched"),
            collection.get("written"),
            collection.get("skipped"),
        )
        for field_name, value in (
            ("page_count", page_count),
            ("fetched", fetched),
            ("written", written),
            ("skipped", skipped),
        ):
            _require_nonnegative_int(value, f"{name} {field_name}")
        if fetched != written + skipped:
            raise ValueError(f"summary source resource {name} collection counts are inconsistent")
        if not isinstance(collection.get("end_reached"), bool):
            raise ValueError(f"summary source resource {name} end_reached is invalid")
        reason = collection.get("reason")
        if status == "complete" and not collection["end_reached"]:
            raise ValueError(f"summary source resource {name} is falsely complete")
        if status == "complete" and page_count < 1:
            raise ValueError(f"summary source resource {name} has no completion request")
        if status != "complete" and (not isinstance(reason, str) or not reason.strip()):
            raise ValueError(f"summary source resource {name} reason is missing")
        time_field = collection.get("time_field")
        if time_field is not None and (not isinstance(time_field, str) or not time_field.strip()):
            raise ValueError(f"summary source resource {name} time_field is invalid")
        snapshot_at = collection.get("snapshot_at")
        if snapshot_at is not None:
            _parse_utc_timestamp(snapshot_at, f"{name} snapshot_at")
        _validate_state_requests(name, collection.get("state_requests"))

        processing = entry.get("processing")
        if not isinstance(processing, Mapping) or set(processing) != _V2_PROCESSING_FIELDS:
            raise ValueError(f"summary source resource {name} processing is invalid")
        if processing.get("status") != "success":
            raise ValueError(f"summary source resource {name} processing is incomplete")
        input_records = processing.get("input_records")
        normalized = processing.get("written")
        invalid = processing.get("invalid")
        duplicates = processing.get("duplicates")
        processing_skipped = processing.get("skipped")
        filtered = processing.get("filtered")
        for field_name, value in (
            ("input_records", input_records),
            ("written", normalized),
            ("invalid", invalid),
            ("duplicates", duplicates),
            ("skipped", processing_skipped),
            ("filtered", filtered),
        ):
            _require_nonnegative_int(value, f"{name} {field_name}")
        if (
            input_records != normalized + invalid + duplicates + filtered
            or processing_skipped != invalid + duplicates + filtered
            or input_records != written
        ):
            raise ValueError(f"summary source resource {name} processing counts are inconsistent")
        invalid_reasons = processing.get("invalid_reasons")
        _validate_reason_counts(name, invalid_reasons, _INVALID_REASON_CODES, invalid)
        filter_reasons = processing.get("filter_reasons")
        _validate_reason_counts(
            name,
            filter_reasons,
            {"outside_source_window", "future_release", "release_not_yet_published"},
            filtered,
        )

        actor_identity = entry.get("actor_identity")
        if not isinstance(actor_identity, Mapping) or set(actor_identity) != _ACTOR_IDENTITY_FIELDS:
            raise ValueError(f"summary source resource {name} actor_identity is invalid")
        actor_status = actor_identity.get("status")
        actor_reason = actor_identity.get("reason")
        if not isinstance(actor_status, str) or actor_status not in {"complete", "incomplete", "unavailable"}:
            raise ValueError(f"summary source resource {name} actor identity status is invalid")
        if actor_status == "complete":
            if actor_reason is not None:
                raise ValueError(f"summary source resource {name} complete actor identity has a reason")
        elif not isinstance(actor_reason, str) or not actor_reason.strip():
            raise ValueError(f"summary source resource {name} actor identity reason is missing")

    return dict(source)


def _validate_state_requests(resource: str, value: Any) -> None:
    if value is None:
        return
    if not isinstance(value, Mapping):
        raise ValueError(f"summary source resource {resource} state_requests is invalid")
    if not value:
        raise ValueError(f"summary source resource {resource} state_requests is empty")
    for label, state in value.items():
        expected = {"status", "page_count", "fetched", "end_reached", "reason"}
        if (
            not isinstance(label, str)
            or not label.strip()
            or not isinstance(state, Mapping)
            or set(state) - expected
            or not {"status", "page_count", "fetched", "end_reached"} <= set(state)
        ):
            raise ValueError(f"summary source resource {resource} state request is invalid")
        status = state.get("status")
        if not isinstance(status, str) or status not in {"complete", "incomplete"}:
            raise ValueError(f"summary source resource {resource} state status is invalid")
        _require_nonnegative_int(state.get("page_count"), f"{resource} state page_count")
        _require_nonnegative_int(state.get("fetched"), f"{resource} state fetched")
        if not isinstance(state.get("end_reached"), bool):
            raise ValueError(f"summary source resource {resource} state end_reached is invalid")
        reason = state.get("reason")
        if status == "complete" and not state["end_reached"]:
            raise ValueError(f"summary source resource {resource} state is falsely complete")
        if status == "complete" and state["page_count"] < 1:
            raise ValueError(f"summary source resource {resource} state has no completion request")
        if status == "incomplete" and (not isinstance(reason, str) or not reason.strip()):
            raise ValueError(f"summary source resource {resource} state reason is missing")


def _validate_reason_counts(
    resource: str,
    value: Any,
    allowed_codes: set[str] | frozenset[str],
    expected_total: int,
) -> None:
    if not isinstance(value, Mapping):
        raise ValueError(f"summary source resource {resource} reason counts are invalid")
    total = 0
    for reason, count in value.items():
        if not isinstance(reason, str) or reason not in allowed_codes:
            raise ValueError(f"summary source resource {resource} reason code is invalid")
        _require_nonnegative_int(count, f"{resource} reason count")
        if count == 0:
            raise ValueError(f"summary source resource {resource} reason count is invalid")
        total += count
    if total != expected_total:
        raise ValueError(f"summary source resource {resource} reason counts are inconsistent")


def coverage_summary_status(
    summary: Mapping[str, Any],
    metric_rows: Sequence[Mapping[str, Any]] | None = None,
) -> str:
    """Return a short list status without inferring coverage from metric rows."""

    del metric_rows  # A known empty result can still cover the full request window.
    source = summary.get("source")
    if source is None:
        return "unknown"
    source = validate_source(
        source,
        repository_identity=summary.get("repository_identity"),
        repo=summary.get("repo"),
    )
    if any(item.get("source") == "page_resumed" for item in source.get("resource_provenance", {}).get("resources", {}).values()):
        return "partial"
    if source["schema_version"] == 2:
        start, end = _source_bounds(source)
        if not _is_month_boundary(start) or not _is_month_boundary(end):
            return "partial"
        for resource in source["resources"].values():
            if (
                resource["collection"]["status"] != "complete"
                or resource["processing"]["invalid"] > 0
                or resource["actor_identity"]["status"] != "complete"
            ):
                return "partial"
        return "full"
    start, end = _source_bounds(source)
    if not _is_month_boundary(start) or not _is_month_boundary(end):
        return "partial"
    if any(
        resource["processing"]["invalid"] > 0 or resource["collection"].get("undated_skipped", 0) > 0
        for resource in source["resources"].values()
    ):
        return "partial"
    return "full"


def build_coverage(
    summary: Mapping[str, Any],
    metric_rows: Sequence[Mapping[str, Any]],
    start_period: str | None = None,
    end_period: str | None = None,
) -> dict[str, Any]:
    """Build coverage facts without adding, changing, or synthesizing metrics."""

    _validate_period_filter(start_period, end_period)
    metric_periods = _metric_periods(metric_rows)
    selected_metric_periods = {
        period
        for period in metric_periods
        if _period_selected(period, start_period, end_period)
    }
    source_value = summary.get("source")
    source = (
        validate_source(
            source_value,
            repository_identity=summary.get("repository_identity"),
            repo=summary.get("repo"),
        )
        if source_value is not None
        else None
    )
    if source is not None and source["schema_version"] == 2:
        return _build_v2_coverage(
            summary,
            source,
            metric_rows,
            metric_periods,
            selected_metric_periods,
            start_period,
            end_period,
        )
    if source is None:
        periods = [
            {
                "period": period,
                "window_status": "unknown",
                "status": "unknown",
                "has_metrics": True,
                "reasons": ["source_metadata_unavailable"],
            }
            for period in sorted(selected_metric_periods)
        ]
        resources = {
            name: {
                "status": "unknown",
                "collection": None,
                "processing": None,
                "reasons": ["source_metadata_unavailable"],
            }
            for name in RESOURCE_NAMES
        }
        limitations = [
            {"code": "source_metadata_unavailable"},
            {"code": "observed_months_do_not_prove_requested_window"},
        ]
        requested_window = None
        overall_status = "unknown"
    else:
        start, end = _source_bounds(source)
        requested_periods = _window_periods(start, end)
        all_periods = requested_periods | metric_periods
        selected_periods = {
            period
            for period in all_periods
            if _period_selected(period, start_period, end_period)
        }
        page_resumed = any(item.get("source") == "page_resumed" for item in source.get("resource_provenance", {}).get("resources", {}).values())
        has_invalid = any(
            resource["processing"]["invalid"] > 0
            for resource in source["resources"].values()
        )
        has_undated = any(
            resource["collection"].get("undated_skipped", 0) > 0
            for resource in source["resources"].values()
        )
        periods = []
        for period in sorted(selected_periods):
            window_status = _window_status(period, start, end)
            reasons: list[str] = []
            if window_status == "partial":
                reasons.append("partial_month_window")
            if window_status == "missing":
                reasons.append("outside_requested_window")
            if has_invalid and window_status in {"full", "partial"}:
                reasons.append("invalid_records_excluded")
            if has_undated and window_status in {"full", "partial"}:
                reasons.append("undated_records_excluded")
            if page_resumed and window_status in {"full", "partial"}:
                reasons.append("pagination_drift_unknown")
            has_metrics = period in selected_metric_periods
            if not has_metrics and window_status in {"full", "partial"}:
                reasons.append("no_materialized_metrics")
            if window_status == "missing":
                status = "missing"
            elif window_status == "unknown":
                status = "unknown"
            elif window_status == "partial" or has_invalid or has_undated or page_resumed:
                status = "partial"
            else:
                status = "full"
            periods.append(
                {
                    "period": period,
                    "window_status": window_status,
                    "status": status,
                    "has_metrics": has_metrics,
                    "reasons": reasons,
                }
            )

        resources = {}
        limitations = [{"code": "scope_limited_to_supported_resources"}]
        for name in RESOURCE_NAMES:
            evidence = source["resources"][name]
            processing = evidence["processing"]
            reasons = []
            status = "full"
            if source.get("resource_provenance", {}).get("resources", {}).get(name, {}).get("source") == "page_resumed":
                status = "partial"
                reasons.append("pagination_drift_unknown")
                limitations.append({"code": "pagination_drift_unknown", "resource": name})
            if processing["invalid"] > 0:
                status = "partial"
                reasons.append("invalid_records_excluded")
                limitations.append(
                    {
                        "code": "invalid_records_excluded",
                        "resource": name,
                        "count": processing["invalid"],
                    }
                )
            if evidence["collection"]["skipped"] > 0:
                limitations.append(
                    {
                        "code": "collection_records_excluded",
                        "resource": name,
                        "count": evidence["collection"]["skipped"],
                    }
                )
            undated = evidence["collection"].get("undated_skipped", 0)
            if undated > 0:
                status = "partial"
                reasons.append("undated_records_excluded")
                limitations.append({"code": "undated_records_excluded", "resource": name, "count": undated})
            if processing["duplicates"] > 0:
                limitations.append(
                    {
                        "code": "duplicate_records_removed",
                        "resource": name,
                        "count": processing["duplicates"],
                    }
                )
            resources[name] = {
                "status": status,
                "collection": evidence["collection"],
                "processing": processing,
                "reasons": reasons,
            }
            provenance = source.get("resource_provenance", {}).get("resources", {}).get(name)
            if provenance and provenance.get("source") == "page_resumed":
                resources[name]["provenance"] = provenance
        requested_window = dict(source["requested_window"])
        overall_status = _aggregate_status(periods)

    return {
        "version": 1,
        "repo": summary.get("repo"),
        "source_run_id": summary.get("source_run_id"),
        "requested_window": requested_window,
        "status": overall_status,
        "periods": periods,
        "resources": resources,
        "limitations": limitations,
    }


def _build_v2_coverage(
    summary: Mapping[str, Any],
    source: Mapping[str, Any],
    metric_rows: Sequence[Mapping[str, Any]],
    metric_periods: set[str],
    selected_metric_periods: set[str],
    start_period: str | None,
    end_period: str | None,
) -> dict[str, Any]:
    del metric_rows
    identity = validate_repository_identity(summary.get("repository_identity"))
    if identity["path"] != summary.get("repo"):
        raise ValueError("summary repository_identity does not match repo")
    start, end = _source_bounds(source)
    selected_periods = {
        period
        for period in (_window_periods(start, end) | metric_periods)
        if _period_selected(period, start_period, end_period)
    }
    resources: dict[str, dict[str, Any]] = {}
    limitations: list[dict[str, Any]] = [
        {"code": "scope_limited_to_supported_resources"}
    ]
    any_incomplete = False
    has_invalid = False
    restriction_reasons: list[str] = []
    for name in RESOURCE_NAMES:
        evidence = source["resources"][name]
        collection = evidence["collection"]
        processing = evidence["processing"]
        actor_identity = evidence["actor_identity"]
        reasons: list[str] = []
        resource_status = "full"
        if collection["status"] == "unavailable":
            resource_status = "partial"
            reasons.append("resource_unavailable")
            limitations.append({"code": "resource_unavailable", "resource": name, "reason": collection.get("reason")})
        elif collection["status"] == "incomplete":
            resource_status = "partial"
            reasons.append("collection_incomplete")
            limitations.append({"code": "collection_incomplete", "resource": name, "reason": collection.get("reason")})
        if processing["invalid"] > 0:
            resource_status = "partial"
            has_invalid = True
            reasons.append("invalid_records_excluded")
            limitations.append({"code": "invalid_records_excluded", "resource": name, "count": processing["invalid"]})
        if actor_identity["status"] != "complete":
            resource_status = "partial"
            reasons.append("actor_identity_incomplete")
            limitations.append({"code": "actor_identity_incomplete", "resource": name, "reason": actor_identity.get("reason")})
        if collection["skipped"] > 0:
            limitations.append({"code": "collection_records_excluded", "resource": name, "count": collection["skipped"]})
        if processing["duplicates"] > 0:
            limitations.append({"code": "duplicate_records_removed", "resource": name, "count": processing["duplicates"]})
        resources[name] = {
            "status": resource_status,
            "collection": collection,
            "processing": processing,
            "actor_identity": actor_identity,
            "reasons": reasons,
        }
        any_incomplete |= resource_status != "full"
        for reason in reasons:
            if reason not in restriction_reasons:
                restriction_reasons.append(reason)

    periods: list[dict[str, Any]] = []
    for period in sorted(selected_periods):
        window_status = _window_status(period, start, end)
        reasons = []
        if window_status == "partial":
            reasons.append("partial_month_window")
        if window_status == "missing":
            reasons.append("outside_requested_window")
        if has_invalid:
            reasons.append("invalid_records_excluded")
        reasons.extend(reason for reason in restriction_reasons if reason not in reasons)
        if any_incomplete:
            reasons.append("source_incomplete")
        has_metrics = period in selected_metric_periods
        if not has_metrics and window_status in {"full", "partial"}:
            reasons.append("no_materialized_metrics")
        if window_status == "missing":
            status = "missing"
        elif window_status == "unknown":
            status = "unknown"
        elif window_status == "partial" or any_incomplete or has_invalid:
            status = "partial"
        else:
            status = "full"
        periods.append({
            "period": period,
            "window_status": window_status,
            "status": status,
            "has_metrics": has_metrics,
            "reasons": reasons,
        })

    status = _aggregate_status(periods)
    if any_incomplete and status == "full":
        status = "partial"
    return {
        "version": 2,
        "schema_version": 2,
        "repository_identity": identity,
        "repo": summary.get("repo"),
        "source_run_id": summary.get("source_run_id"),
        "requested_window": dict(source["requested_window"]),
        "status": status,
        "periods": periods,
        "resources": resources,
        "limitations": limitations,
    }


def _source_bounds(source: Mapping[str, Any]) -> tuple[datetime, datetime]:
    window = source["requested_window"]
    return (
        _parse_utc_timestamp(window["start"], "source window start"),
        _parse_utc_timestamp(window["end_exclusive"], "source window end"),
    )


def _parse_utc_timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a timestamp")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{label} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError(f"{label} must use UTC")
    return parsed.astimezone(timezone.utc)


def _require_nonnegative_int(value: Any, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{label} must be a non-negative integer")


def _metric_periods(rows: Sequence[Mapping[str, Any]]) -> set[str]:
    periods: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("metric row is invalid")
        period = row.get("period")
        if not isinstance(period, str) or _period_start(period) is None:
            raise ValueError("metric period must use YYYY-MM")
        if period == "9999-12":
            raise ValueError("metric period exceeds the supported metric range")
        periods.add(period)
    return periods


def _validate_period_filter(start_period: str | None, end_period: str | None) -> None:
    if start_period is not None and _period_start(start_period) is None:
        raise ValueError("start_period must use YYYY-MM")
    if end_period is not None and _period_start(end_period) is None:
        raise ValueError("end_period must use YYYY-MM")
    if start_period is not None and end_period is not None and start_period > end_period:
        raise ValueError("start_period must not be after end_period")


def _period_start(period: str) -> datetime | None:
    if not isinstance(period, str):
        return None
    match = _PERIOD_PATTERN.fullmatch(period)
    if match is None:
        return None
    year, month = int(match.group(1)), int(match.group(2))
    if year < 1 or not 1 <= month <= 12:
        return None
    return datetime(year, month, 1, tzinfo=timezone.utc)


def _period_selected(
    period: str,
    start_period: str | None,
    end_period: str | None,
) -> bool:
    return (start_period is None or period >= start_period) and (
        end_period is None or period <= end_period
    )


def _aggregate_status(periods: Sequence[Mapping[str, Any]]) -> str:
    if not periods:
        return "missing"
    statuses = {period["status"] for period in periods}
    if statuses == {"full"}:
        return "full"
    if statuses == {"missing"}:
        return "missing"
    return "partial"


def _window_periods(start: datetime, end: datetime) -> set[str]:
    current = datetime(start.year, start.month, 1, tzinfo=timezone.utc)
    periods: set[str] = set()
    while current < end:
        if _next_month(current) > start:
            periods.add(current.strftime("%Y-%m"))
        current = _next_month(current)
    return periods


def _month_span(start: datetime, end: datetime) -> int:
    months = (end.year - start.year) * 12 + end.month - start.month
    if not _is_month_boundary(end):
        months += 1
    return months


def _window_status(period: str, start: datetime, end: datetime) -> str:
    month_start = _period_start(period)
    if month_start is None:
        return "unknown"
    month_end = _next_month(month_start)
    if month_end <= start or month_start >= end:
        return "missing"
    if start <= month_start and month_end <= end:
        return "full"
    return "partial"


def _is_month_boundary(value: datetime) -> bool:
    return value == datetime(value.year, value.month, 1, tzinfo=timezone.utc)


def _next_month(value: datetime) -> datetime:
    if value.month == 12:
        return datetime(value.year + 1, 1, 1, tzinfo=timezone.utc)
    return datetime(value.year, value.month + 1, 1, tzinfo=timezone.utc)
