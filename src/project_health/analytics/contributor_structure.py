"""Coverage-aware, offline summaries of identifiable commit authors."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import datetime, timezone
import re
from typing import Any

from project_health.platforms import (
    PLATFORMS,
    normalize_instance_url,
    normalize_platform_repository,
    validate_repository_identity,
)


_MONTH = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
_DECIMAL_ID = re.compile(r"^[0-9]+$")
_SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_SCOPE_REQUIRED = frozenset({"platform", "instance_url", "repo", "source_run_id"})
_SCOPE_ALLOWED = _SCOPE_REQUIRED | {"repository_identity"}
_RESOURCE_STATUSES = frozenset({"complete", "incomplete", "unavailable", "missing"})
_WINDOW_STATUSES = frozenset({"full", "partial", "unknown"})


def calculate_contribution_concentration(
    scope: Mapping[str, Any],
    month: str,
    commits: Sequence[Mapping[str, Any]],
    resource_status: str,
    *,
    invalid_count: int = 0,
    window_status: str = "unknown",
) -> dict[str, Any]:
    """Calculate Top-1/Top-3 shares without guessing author or bot identity.

    ``scope`` binds one repository, source run, platform, and instance. Legacy
    scope is restricted to GitHub.com v1; v2 scope must carry a verified six-
    field repository identity. The records are already-normalized commit rows.
    Incomplete evidence keeps observed counts but suppresses concentration
    shares, so an incomplete window cannot be presented as a full-month result.
    """

    output_scope, schema_version = _validate_scope(scope)
    _validate_month(month)
    if not isinstance(resource_status, str) or resource_status not in _RESOURCE_STATUSES:
        raise ValueError("resource_status is unsupported")
    if not isinstance(window_status, str) or window_status not in _WINDOW_STATUSES:
        raise ValueError("window_status is unsupported")
    if isinstance(invalid_count, bool) or not isinstance(invalid_count, int) or invalid_count < 0:
        raise ValueError("invalid_count must be a non-negative integer")
    if isinstance(commits, (str, bytes, bytearray)) or not isinstance(commits, Sequence):
        raise ValueError("commits must be a sequence of normalized records")

    author_commits: Counter[str] = Counter()
    known_bot_accounts: set[str] = set()
    unknown_bot_accounts: set[str] = set()
    identified_accounts: set[str] = set()
    seen_record_ids: set[str] = set()
    unknown_author_commit_count = 0
    known_bot_commit_count = 0
    known_bot_without_account_id_commit_count = 0
    bot_status_unknown_commit_count = 0
    identified_account_commit_count = 0

    for record in commits:
        _validate_commit_record(record, output_scope, schema_version, month, seen_record_ids)
        raw = record["raw"]
        account_key, classification = _classify_author(
            raw,
            output_scope["platform"],
            output_scope["instance_url"],
        )
        if classification == "bot":
            known_bot_commit_count += 1
            if account_key is None:
                known_bot_without_account_id_commit_count += 1
            else:
                identified_account_commit_count += 1
                identified_accounts.add(account_key)
                known_bot_accounts.add(account_key)
            continue
        if account_key is None:
            unknown_author_commit_count += 1
            continue

        identified_account_commit_count += 1
        identified_accounts.add(account_key)
        if classification == "non_bot":
            author_commits[account_key] += 1
        else:
            bot_status_unknown_commit_count += 1
            unknown_bot_accounts.add(account_key)

    observed_commit_count = len(commits)
    complete = resource_status == "complete" and invalid_count == 0 and window_status == "full"
    status, reason = _result_status(
        resource_status,
        invalid_count,
        window_status,
        complete=complete,
    )
    denominator_commit_count = sum(author_commits.values())
    denominator_author_count = len(author_commits)
    top1_commit_count: int | None = None
    top3_commit_count: int | None = None
    top1_share: float | None = None
    top3_share: float | None = None
    concentration_reason = reason
    if complete and denominator_commit_count == 0:
        concentration_reason = "no_identifiable_non_bot_commits"
    elif complete:
        ranked = sorted(author_commits.values(), reverse=True)
        top1_commit_count = ranked[0]
        top3_commit_count = sum(ranked[:3])
        top1_share = top1_commit_count / denominator_commit_count
        top3_share = top3_commit_count / denominator_commit_count
        concentration_reason = None

    identity_status = "complete"
    identity_reason: str | None = None
    if observed_commit_count == 0:
        identity_status = "no_samples"
        identity_reason = "no_commit_samples"
    else:
        identity_reasons = []
        if unknown_author_commit_count:
            identity_reasons.append("author_id_unavailable")
        if known_bot_without_account_id_commit_count:
            identity_reasons.append("known_bot_id_unavailable")
        if bot_status_unknown_commit_count:
            identity_reasons.append("bot_status_unknown")
        if identity_reasons:
            identity_status = "incomplete"
            identity_reason = (
                identity_reasons[0]
                if len(identity_reasons) == 1
                else "multiple_identity_limitations"
            )

    return {
        "schema_version": 1,
        "scope": output_scope,
        "month": month,
        "status": status,
        "reason": reason,
        "resource_status": resource_status,
        "window_status": window_status,
        "invalid_count": invalid_count,
        "observed_commit_count": observed_commit_count,
        "identified_account_commit_count": identified_account_commit_count,
        "identified_account_author_count": len(identified_accounts),
        "account_id_coverage_share": (
            identified_account_commit_count / observed_commit_count
            if observed_commit_count
            else None
        ),
        "unknown_author_commit_count": unknown_author_commit_count,
        "known_bot_commit_count": known_bot_commit_count,
        "known_bot_author_count": len(known_bot_accounts),
        "known_bot_without_account_id_commit_count": known_bot_without_account_id_commit_count,
        "bot_status_unknown_commit_count": bot_status_unknown_commit_count,
        "bot_status_unknown_author_count": len(unknown_bot_accounts),
        "identified_account_with_unknown_bot_status": {
            "commit_count": bot_status_unknown_commit_count,
            "author_count": len(unknown_bot_accounts),
        },
        "author_identity_status": identity_status,
        "author_identity_reason": identity_reason,
        "concentration": {
            "scope": "identified_non_bot_commits",
            "denominator_commit_count": denominator_commit_count,
            "denominator_author_count": denominator_author_count,
            "top1_commit_count": top1_commit_count,
            "top3_commit_count": top3_commit_count,
            "top1_share": top1_share,
            "top3_share": top3_share,
            "reason": concentration_reason,
        },
        "policy": {
            "author_identity": "platform_instance_author_account_id",
            "author_field": "raw.author.id",
            "bot_evidence": ["raw.author.type=User", "raw.author.type=Bot", "raw.author.bot boolean"],
            "unknown_bot_status": "excluded_from_concentration_denominator",
            "names_logins_and_emails": "never_used_as_identity",
            "committer_fallback": "never_used_as_author",
        },
    }


def calculate_contributor_retention(
    scope: Mapping[str, Any],
    base_period: Mapping[str, Any],
    current_period: Mapping[str, Any],
) -> dict[str, Any]:
    """Compare identifiable non-bot author sets across adjacent UTC months.

    Each period contains ``month``, ``commits``, ``resource_status``,
    ``invalid_count``, and ``window_status``. Counts and observed set overlap
    remain visible for incomplete input, but a retention share is available
    only when both adjacent months are complete and the base set is non-empty.
    """

    output_scope, schema_version = _validate_scope(scope)
    seen_record_ids: set[str] = set()
    base, base_authors = _analyze_retention_period(
        base_period, output_scope, schema_version, seen_record_ids
    )
    current, current_authors = _analyze_retention_period(
        current_period, output_scope, schema_version, seen_record_ids
    )

    if _month_index(current["month"]) - _month_index(base["month"]) != 1:
        status = "incomplete"
        reason = "months_not_adjacent"
    else:
        blocked_period = next(
            (
                (label, period)
                for label, period in (("base", base), ("current", current))
                if period["status"] != "complete"
            ),
            None,
        )
        if blocked_period is not None:
            label, period = blocked_period
            status = period["status"]
            reason = f"{label}_{period['reason']}"
        elif base["identifiable_non_bot_author_count"] == 0:
            status = "complete"
            reason = "base_no_identifiable_non_bot_authors"
        else:
            status = "complete"
            reason = None

    observed_intersection = len(base_authors & current_authors)
    retention_share = (
        observed_intersection / base["identifiable_non_bot_author_count"]
        if reason is None
        else None
    )
    return {
        "schema_version": 1,
        "scope": output_scope,
        "base_month": base["month"],
        "current_month": current["month"],
        "status": status,
        "reason": reason,
        "base": base,
        "current": current,
        "retention": {
            "scope": "identifiable_non_bot_authors",
            "base_author_count": base["identifiable_non_bot_author_count"],
            "current_author_count": current["identifiable_non_bot_author_count"],
            "observed_intersection_author_count": observed_intersection,
            "retention_share": retention_share,
            "reason": reason,
        },
        "policy": {
            "author_identity": "platform_instance_author_account_id",
            "author_field": "raw.author.id",
            "bot_evidence": ["raw.author.type=User", "raw.author.type=Bot", "raw.author.bot boolean"],
            "retained_population": "identifiable_non_bot_authors_only",
            "unknown_and_bots": "excluded_from_retained_population",
            "names_logins_and_emails": "never_used_as_identity",
            "committer_fallback": "never_used_as_author",
        },
    }


def _analyze_retention_period(
    period: Mapping[str, Any],
    scope: Mapping[str, Any],
    schema_version: int,
    seen_record_ids: set[str],
) -> tuple[dict[str, Any], set[str]]:
    required_fields = {"month", "commits", "resource_status", "invalid_count", "window_status"}
    if not isinstance(period, Mapping) or set(period) != required_fields:
        raise ValueError("retention period fields are invalid")
    month = period["month"]
    commits = period["commits"]
    resource_status = period["resource_status"]
    invalid_count = period["invalid_count"]
    window_status = period["window_status"]
    _validate_month(month)
    if not isinstance(resource_status, str) or resource_status not in _RESOURCE_STATUSES:
        raise ValueError("retention resource_status is unsupported")
    if not isinstance(window_status, str) or window_status not in _WINDOW_STATUSES:
        raise ValueError("retention window_status is unsupported")
    if isinstance(invalid_count, bool) or not isinstance(invalid_count, int) or invalid_count < 0:
        raise ValueError("retention invalid_count must be a non-negative integer")
    if isinstance(commits, (str, bytes, bytearray)) or not isinstance(commits, Sequence):
        raise ValueError("retention commits must be a sequence of normalized records")

    author_keys: set[str] = set()
    identified_accounts: set[str] = set()
    known_bot_accounts: set[str] = set()
    unknown_bot_accounts: set[str] = set()
    identifiable_non_bot_commit_count = 0
    identified_account_commit_count = 0
    unknown_author_commit_count = 0
    known_bot_commit_count = 0
    known_bot_without_account_id_commit_count = 0
    bot_status_unknown_commit_count = 0
    for record in commits:
        _validate_commit_record(record, scope, schema_version, month, seen_record_ids)
        account_key, classification = _classify_author(
            record["raw"], scope["platform"], scope["instance_url"]
        )
        if classification == "bot":
            known_bot_commit_count += 1
            if account_key is None:
                known_bot_without_account_id_commit_count += 1
            else:
                identified_account_commit_count += 1
                identified_accounts.add(account_key)
                known_bot_accounts.add(account_key)
            continue
        if account_key is None:
            unknown_author_commit_count += 1
            continue
        identified_account_commit_count += 1
        identified_accounts.add(account_key)
        if classification == "non_bot":
            identifiable_non_bot_commit_count += 1
            author_keys.add(account_key)
        else:
            bot_status_unknown_commit_count += 1
            unknown_bot_accounts.add(account_key)

    observed_commit_count = len(commits)
    complete = resource_status == "complete" and invalid_count == 0 and window_status == "full"
    status, reason = _result_status(resource_status, invalid_count, window_status, complete=complete)
    if observed_commit_count == 0:
        author_identity_status = "no_samples"
        author_identity_reason = "no_commit_samples"
    else:
        identity_reasons = []
        if unknown_author_commit_count:
            identity_reasons.append("author_id_unavailable")
        if known_bot_without_account_id_commit_count:
            identity_reasons.append("known_bot_id_unavailable")
        if bot_status_unknown_commit_count:
            identity_reasons.append("bot_status_unknown")
        author_identity_status = "incomplete" if identity_reasons else "complete"
        if len(identity_reasons) == 1:
            author_identity_reason = identity_reasons[0]
        elif identity_reasons:
            author_identity_reason = "multiple_identity_limitations"
        else:
            author_identity_reason = None

    result = {
        "month": month,
        "resource_status": resource_status,
        "window_status": window_status,
        "invalid_count": invalid_count,
        "status": status,
        "reason": reason,
        "observed_commit_count": observed_commit_count,
        "identified_account_commit_count": identified_account_commit_count,
        "identified_account_author_count": len(identified_accounts),
        "account_id_coverage_share": (
            identified_account_commit_count / observed_commit_count
            if observed_commit_count
            else None
        ),
        "unknown_author_commit_count": unknown_author_commit_count,
        "known_bot_commit_count": known_bot_commit_count,
        "known_bot_author_count": len(known_bot_accounts),
        "known_bot_without_account_id_commit_count": known_bot_without_account_id_commit_count,
        "bot_status_unknown_commit_count": bot_status_unknown_commit_count,
        "bot_status_unknown_author_count": len(unknown_bot_accounts),
        "identified_account_with_unknown_bot_status": {
            "commit_count": bot_status_unknown_commit_count,
            "author_count": len(unknown_bot_accounts),
        },
        "author_identity_status": author_identity_status,
        "author_identity_reason": author_identity_reason,
        "identifiable_non_bot_commit_count": identifiable_non_bot_commit_count,
        "identifiable_non_bot_author_count": len(author_keys),
    }
    return result, author_keys


def _month_index(month: str) -> int:
    year, month_number = month.split("-", 1)
    return int(year) * 12 + int(month_number)


def _validate_scope(scope: Mapping[str, Any]) -> tuple[dict[str, Any], int]:
    if not isinstance(scope, Mapping) or not _SCOPE_REQUIRED.issubset(scope) or set(scope) - _SCOPE_ALLOWED:
        raise ValueError("scope fields are invalid")
    platform = scope["platform"]
    instance_url = scope["instance_url"]
    repo = scope["repo"]
    source_run_id = scope["source_run_id"]
    if not isinstance(platform, str) or platform not in PLATFORMS:
        raise ValueError("scope platform is unsupported")
    if not isinstance(instance_url, str) or normalize_instance_url(instance_url) != instance_url:
        raise ValueError("scope instance_url must be normalized")
    if not isinstance(repo, str) or normalize_platform_repository(repo, platform, instance_url) != repo:
        raise ValueError("scope repo must be normalized")
    if (
        not isinstance(source_run_id, str)
        or _SAFE_RUN_ID.fullmatch(source_run_id) is None
        or ".." in source_run_id
    ):
        raise ValueError("scope source_run_id is invalid")

    identity = scope.get("repository_identity")
    if "repository_identity" not in scope:
        if platform != "github" or instance_url != "https://github.com":
            raise ValueError("legacy scope is supported only for GitHub.com")
        schema_version = 1
        detached_scope: dict[str, Any] = {
            "platform": platform,
            "instance_url": instance_url,
            "repo": repo,
            "source_run_id": source_run_id,
        }
    else:
        if identity is None:
            raise ValueError("repository_identity must be an object for v2 scope")
        canonical = validate_repository_identity(identity)
        if (
            canonical["platform"] != platform
            or canonical["instance_url"] != instance_url
            or canonical["path"] != repo
        ):
            raise ValueError("scope repository identity does not match its fields")
        schema_version = 2
        detached_scope = {
            "platform": platform,
            "instance_url": instance_url,
            "repo": repo,
            "source_run_id": source_run_id,
            "repository_identity": deepcopy(canonical),
        }
    return detached_scope, schema_version


def _validate_month(month: str) -> None:
    if not isinstance(month, str) or not _MONTH.fullmatch(month):
        raise ValueError("month must be a UTC YYYY-MM value")
    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError as exc:
        raise ValueError("month must be a valid UTC YYYY-MM value") from exc


def _validate_commit_record(
    record: Mapping[str, Any],
    scope: Mapping[str, Any],
    schema_version: int,
    month: str,
    seen_record_ids: set[str],
) -> None:
    if not isinstance(record, Mapping):
        raise ValueError("commit record must be an object")
    if (
        type(record.get("schema_version")) is not int
        or record.get("schema_version") != schema_version
        or record.get("resource") != "commit"
        or record.get("repo") != scope["repo"]
        or record.get("source_run_id") != scope["source_run_id"]
    ):
        raise ValueError("commit record does not match the selected run")
    _validate_record_identity(record, scope, schema_version)
    record_id = record.get("record_id")
    if not isinstance(record_id, str) or not record_id or record_id != record_id.strip():
        raise ValueError("commit record_id is invalid")
    if record_id in seen_record_ids:
        raise ValueError("commit record_id is duplicated")
    seen_record_ids.add(record_id)

    event_time = record.get("event_time")
    if not isinstance(event_time, str):
        raise ValueError("commit event_time is invalid")
    try:
        parsed = datetime.fromisoformat(event_time[:-1] + "+00:00" if event_time.endswith("Z") else event_time)
    except ValueError as exc:
        raise ValueError("commit event_time is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("commit event_time must have a timezone")
    if parsed.astimezone(timezone.utc).strftime("%Y-%m") != month:
        raise ValueError("commit event_time is outside the selected UTC month")
    if not isinstance(record.get("raw"), Mapping):
        raise ValueError("commit raw source record is invalid")


def _validate_record_identity(
    record: Mapping[str, Any],
    scope: Mapping[str, Any],
    schema_version: int,
) -> None:
    row_identity_fields = {
        "repository_identity",
        "repository_id",
        "platform",
        "instance_url",
        "remote_id",
        "path",
        "visibility",
    }
    present = row_identity_fields.intersection(record)
    selected_identity = scope.get("repository_identity")
    if selected_identity is None:
        if present:
            raise ValueError("commit record repository identity does not match the selected run")
        return

    if schema_version != 2:
        raise ValueError("commit record repository identity does not match the selected run")
    if "repository_identity" in record:
        try:
            record_identity = validate_repository_identity(record["repository_identity"])
        except ValueError as exc:
            raise ValueError(
                "commit record repository identity does not match the selected run"
            ) from exc
        if record_identity != selected_identity:
            raise ValueError("commit record repository identity does not match the selected run")

    for field in (
        "repository_id",
        "platform",
        "instance_url",
        "remote_id",
        "path",
        "visibility",
    ):
        if field in record and record[field] != selected_identity[field]:
            raise ValueError("commit record repository identity does not match the selected run")


def _canonical_account_id(value: Any) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        if value < 0:
            return None
        text = str(value)
    elif isinstance(value, str) and _DECIMAL_ID.fullmatch(value):
        text = value
    else:
        return None
    canonical = text.lstrip("0")
    return canonical or None


def _classify_author(
    raw: Mapping[str, Any],
    platform: str,
    instance_url: str,
) -> tuple[str | None, str]:
    """Return an internal platform-scoped account key and bot classification."""

    if platform == "gitlab":
        # The verified GitLab commit contract has author_name/email only. The
        # normalizer deliberately exposes no account object for this resource.
        return None, "unknown_author"
    author = raw.get("author")
    if not isinstance(author, Mapping):
        return None, "unknown_author"
    classification = _classify_bot_status(author)
    account_id = _canonical_account_id(author.get("id"))
    if account_id is None:
        if classification == "bot":
            return None, "bot"
        return None, "unknown_author"
    account_key = f"{platform}\n{instance_url}\n{account_id}"
    return account_key, classification


def _classify_bot_status(author: Mapping[str, Any]) -> str:
    author_type_value = author.get("type")
    author_type = author_type_value.casefold() if isinstance(author_type_value, str) else None
    is_user = author_type == "user"
    is_bot_type = author_type == "bot"
    bot_flag = author.get("bot")
    is_bot_flag = bot_flag is True
    is_non_bot_flag = bot_flag is False
    positive_bot = is_bot_type or is_bot_flag
    positive_non_bot = is_user or is_non_bot_flag
    if positive_bot and positive_non_bot:
        return "unknown"
    if positive_bot:
        return "bot"
    if positive_non_bot:
        return "non_bot"
    return "unknown"


def _result_status(
    resource_status: str,
    invalid_count: int,
    window_status: str,
    *,
    complete: bool,
) -> tuple[str, str | None]:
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
    if not complete:
        return "incomplete", "concentration_evidence_incomplete"
    return "complete", None
