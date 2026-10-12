from __future__ import annotations

from copy import deepcopy
import json
from typing import Any

import pytest

from project_health.analytics.contributor_structure import (
    calculate_contribution_concentration,
    calculate_contributor_retention,
)
from project_health.platforms import repository_identity


def _scope(
    *,
    platform: str = "github",
    instance_url: str = "https://github.com",
    repo: str = "owner/project",
    source_run_id: str = "run-2026-01",
    identity: dict[str, str] | None = None,
) -> dict[str, Any]:
    value: dict[str, Any] = {
        "platform": platform,
        "instance_url": instance_url,
        "repo": repo,
        "source_run_id": source_run_id,
    }
    if identity is not None:
        value["repository_identity"] = identity
    return value


def _record(
    number: int,
    author: dict[str, Any] | None,
    *,
    scope: dict[str, Any] | None = None,
    event_time: str = "2026-01-15T12:00:00Z",
    actor_login: str | None = None,
    author_login: str | None = None,
    raw_extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    selected = scope or _scope()
    raw: dict[str, Any] = {"sha": f"sha-{number}"}
    if author is not None:
        raw["author"] = deepcopy(author)
    if raw_extra:
        raw.update(deepcopy(raw_extra))
    return {
        "schema_version": 2 if "repository_identity" in selected else 1,
        "resource": "commit",
        "repo": selected["repo"],
        "source_run_id": selected["source_run_id"],
        "record_id": f"sha-{number}",
        "event_time": event_time,
        "actor_login": actor_login,
        "author_login": author_login,
        "raw": raw,
    }


def _calculate(
    commits: list[dict[str, Any]],
    *,
    scope: dict[str, Any] | None = None,
    month: str = "2026-01",
    resource_status: str = "complete",
    invalid_count: int = 0,
    window_status: str = "full",
) -> dict[str, Any]:
    return calculate_contribution_concentration(
        scope or _scope(),
        month,
        commits,
        resource_status,
        invalid_count=invalid_count,
        window_status=window_status,
    )


def _retention_period(
    month: str,
    commits: list[dict[str, Any]],
    *,
    resource_status: str = "complete",
    invalid_count: int = 0,
    window_status: str = "full",
) -> dict[str, Any]:
    return {
        "month": month,
        "commits": commits,
        "resource_status": resource_status,
        "invalid_count": invalid_count,
        "window_status": window_status,
    }


def _month_record(
    number: int,
    month: str,
    author: dict[str, Any] | None,
    *,
    scope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _record(number, author, scope=scope, event_time=f"{month}-15T12:00:00Z")


def test_hand_calculated_concentration_uses_only_identified_non_bots() -> None:
    commits = [
        _record(1, {"id": 101, "login": "same-handle", "name": "Private One", "type": "User"}),
        _record(2, {"id": 101, "login": "same-handle", "name": "Private One", "type": "user"}),
        _record(3, {"id": 101, "login": "same-handle", "name": "Private One", "type": "User"}),
        _record(4, {"id": 202, "login": "second", "bot": False}),
        _record(5, {"id": 202, "login": "second", "bot": False}),
        _record(6, {"id": 303, "type": "USER"}),
        _record(7, {"id": 404, "type": "Bot"}),
        _record(8, {"id": 505, "bot": True}),
        _record(9, {"id": 606, "type": "automation"}),
        _record(10, {"id": 707, "type": "Bot", "bot": False}),
        _record(11, None),
    ]

    result = _calculate(commits)

    assert result["status"] == "complete"
    assert result["observed_commit_count"] == 11
    assert result["identified_account_commit_count"] == 10
    assert result["identified_account_author_count"] == 7
    assert result["account_id_coverage_share"] == pytest.approx(10 / 11)
    assert result["unknown_author_commit_count"] == 1
    assert result["known_bot_commit_count"] == 2
    assert result["known_bot_author_count"] == 2
    assert result["bot_status_unknown_commit_count"] == 2
    assert result["bot_status_unknown_author_count"] == 2
    assert result["author_identity_status"] == "incomplete"
    assert result["concentration"] == {
        "scope": "identified_non_bot_commits",
        "denominator_commit_count": 6,
        "denominator_author_count": 3,
        "top1_commit_count": 3,
        "top3_commit_count": 6,
        "top1_share": 0.5,
        "top3_share": 1.0,
        "reason": None,
    }


def test_ties_and_top_three_share_are_hand_checkable() -> None:
    commits = [_record(i, {"id": i, "type": "User"}) for i in range(1, 5)]

    result = _calculate(commits)["concentration"]

    assert result["denominator_commit_count"] == 4
    assert result["denominator_author_count"] == 4
    assert result["top1_commit_count"] == 1
    assert result["top3_commit_count"] == 3
    assert result["top1_share"] == 0.25
    assert result["top3_share"] == 0.75
    assert result["top3_share"] <= 1.0


def test_same_name_and_login_with_different_ids_are_distinct_authors() -> None:
    commits = [
        _record(1, {"id": 1001, "login": "same", "name": "same name", "type": "User"}),
        _record(2, {"id": 1002, "login": "same", "name": "same name", "type": "User"}),
    ]

    concentration = _calculate(commits)["concentration"]

    assert concentration["denominator_author_count"] == 2
    assert concentration["top1_share"] == 0.5
    assert concentration["top3_share"] == 1.0


def test_account_id_not_login_or_name_controls_author_grouping() -> None:
    commits = [
        _record(1, {"id": 1001, "login": "before-rename", "name": "Old Name", "type": "User"}),
        _record(2, {"id": 1001, "login": "after-rename", "name": "New Name", "type": "User"}),
    ]

    concentration = _calculate(commits)["concentration"]

    assert concentration["denominator_author_count"] == 1
    assert concentration["denominator_commit_count"] == 2
    assert concentration["top1_share"] == 1.0


def test_complete_empty_month_and_all_unknown_authors_keep_null_distinct_from_zero() -> None:
    empty = _calculate([])
    unknown = _calculate([_record(1, None), _record(2, {"login": "no-id", "type": "User"})])

    assert empty["status"] == "complete"
    assert empty["observed_commit_count"] == 0
    assert empty["account_id_coverage_share"] is None
    assert empty["author_identity_status"] == "no_samples"
    assert empty["concentration"]["top1_share"] is None
    assert empty["concentration"]["reason"] == "no_identifiable_non_bot_commits"
    assert unknown["status"] == "complete"
    assert unknown["unknown_author_commit_count"] == 2
    assert unknown["author_identity_status"] == "incomplete"
    assert unknown["concentration"]["top1_share"] is None
    assert unknown["concentration"]["denominator_commit_count"] == 0


@pytest.mark.parametrize(
    ("resource_status", "invalid_count", "window_status", "expected_status", "expected_reason"),
    (
        ("incomplete", 0, "full", "incomplete", "commit_resource_incomplete"),
        ("complete", 1, "full", "incomplete", "invalid_commit_records"),
        ("complete", 0, "partial", "incomplete", "month_window_partial"),
        ("complete", 0, "unknown", "incomplete", "month_window_unknown"),
        ("unavailable", 0, "full", "unavailable", "commit_resource_unavailable"),
        ("missing", 0, "full", "missing", "commit_resource_missing"),
    ),
)
def test_incomplete_evidence_keeps_observed_counts_but_suppresses_shares(
    resource_status: str,
    invalid_count: int,
    window_status: str,
    expected_status: str,
    expected_reason: str,
) -> None:
    result = _calculate(
        [_record(1, {"id": 77, "type": "User"})],
        resource_status=resource_status,
        invalid_count=invalid_count,
        window_status=window_status,
    )

    assert result["status"] == expected_status
    assert result["observed_commit_count"] == 1
    assert result["identified_account_commit_count"] == 1
    assert result["concentration"]["denominator_commit_count"] == 1
    assert result["concentration"]["top1_commit_count"] is None
    assert result["concentration"]["top3_commit_count"] is None
    assert result["concentration"]["top1_share"] is None
    assert result["concentration"]["top3_share"] is None
    assert result["reason"] == expected_reason
    assert result["concentration"]["reason"] == expected_reason


def test_unknown_window_is_the_safe_default() -> None:
    result = calculate_contribution_concentration(
        _scope(),
        "2026-01",
        [_record(1, {"id": 77, "type": "User"})],
        "complete",
    )

    assert result["window_status"] == "unknown"
    assert result["status"] == "incomplete"
    assert result["concentration"]["top1_share"] is None
    assert result["reason"] == "month_window_unknown"


def test_gitlab_commit_names_and_committer_identity_never_become_author_identity() -> None:
    identity = repository_identity(
        "gitlab", "https://code.example.test/git", "812", "group/project", "private"
    )
    scope = _scope(
        platform="gitlab",
        instance_url=identity["instance_url"],
        repo=identity["path"],
        source_run_id="gitlab-run-jan",
        identity=identity,
    )
    record = _record(
        1,
        None,
        scope=scope,
        actor_login="gitlab:https://code.example.test/git:901",
        author_login="gitlab:https://code.example.test/git:901",
        raw_extra={
            "author": {"id": 902, "username": "undocumented-author-object", "type": "User"},
            "author_name": "Private Author",
            "author_email": "author-private@example.test",
            "committer": {"id": 901, "username": "committer-only", "type": "User"},
        },
    )

    result = _calculate([record], scope=scope)

    assert result["scope"]["repository_identity"] == identity
    assert result["unknown_author_commit_count"] == 1
    assert result["identified_account_commit_count"] == 0
    assert result["account_id_coverage_share"] == 0.0
    assert result["concentration"]["top1_share"] is None
    assert result["policy"]["committer_fallback"] == "never_used_as_author"


def test_explicit_bot_type_is_excluded_even_without_an_account_id() -> None:
    result = _calculate([_record(1, {"type": "Bot"})])

    assert result["known_bot_commit_count"] == 1
    assert result["known_bot_without_account_id_commit_count"] == 1
    assert result["unknown_author_commit_count"] == 0
    assert result["author_identity_status"] == "incomplete"
    assert result["concentration"]["top1_share"] is None


def test_v2_platform_identity_and_instance_are_carried_into_the_scope() -> None:
    identity = repository_identity("gitee", "https://gitee.com", 72, "org/project")
    scope = _scope(
        platform="gitee",
        instance_url=identity["instance_url"],
        repo=identity["path"],
        source_run_id="gitee-run-jan",
        identity=identity,
    )
    record = _record(1, {"id": 42, "type": "User"}, scope=scope)

    assert not {
        "repository_identity",
        "repository_id",
        "platform",
        "instance_url",
        "remote_id",
    }.intersection(record)
    result = _calculate([record], scope=scope)

    assert result["scope"]["repository_identity"] == identity
    assert result["schema_version"] == 1
    assert result["concentration"]["denominator_author_count"] == 1
    assert result["concentration"]["top1_share"] == 1.0


def test_same_path_and_run_on_different_gitlab_instances_stays_scoped() -> None:
    results = []
    for instance_url in ("https://one.example.test", "https://two.example.test"):
        identity = repository_identity("gitlab", instance_url, "812", "group/project")
        scope = _scope(
            platform="gitlab",
            instance_url=instance_url,
            repo="group/project",
            source_run_id="same-run-name",
            identity=identity,
        )
        results.append(
            _calculate(
                [_record(1, {"id": 88, "login": "same-login", "type": "User"}, scope=scope)],
                scope=scope,
            )
        )

    assert results[0]["scope"]["instance_url"] != results[1]["scope"]["instance_url"]
    assert (
        results[0]["scope"]["repository_identity"]["repository_id"]
        != results[1]["scope"]["repository_identity"]["repository_id"]
    )
    assert [result["unknown_author_commit_count"] for result in results] == [1, 1]
    assert [result["concentration"]["denominator_author_count"] for result in results] == [0, 0]
    assert [result["concentration"]["top1_share"] for result in results] == [None, None]


@pytest.mark.parametrize("bad_id", (True, -1, 0, "0", "000", "", "42x", " 42"))
def test_malformed_author_ids_are_unknown_not_merged(bad_id: Any) -> None:
    result = _calculate([_record(1, {"id": bad_id, "type": "User"})])

    assert result["unknown_author_commit_count"] == 1
    assert result["identified_account_commit_count"] == 0
    assert result["concentration"]["denominator_author_count"] == 0
    assert result["concentration"]["top1_share"] is None


@pytest.mark.parametrize(
    "field",
    (
        "repository_id",
        "platform",
        "instance_url",
        "remote_id",
        "path",
        "visibility",
        "repository_identity",
    ),
)
def test_v2_rows_with_conflicting_identity_evidence_are_rejected(field: str) -> None:
    selected_identity = repository_identity(
        "gitlab", "https://one.example.test", "812", "group/project", "private"
    )
    other_identity = repository_identity(
        "gitlab", "https://two.example.test", "812", "group/project", "private"
    )
    scope = _scope(
        platform="gitlab",
        instance_url=selected_identity["instance_url"],
        repo=selected_identity["path"],
        source_run_id="same-run-name",
        identity=selected_identity,
    )
    record = _record(1, {"id": 77, "type": "User"}, scope=scope)
    wrong_values = {
        "repository_id": other_identity["repository_id"],
        "platform": "gitee",
        "instance_url": other_identity["instance_url"],
        "remote_id": "813",
        "path": "group/other-project",
        "visibility": "public",
        "repository_identity": other_identity,
    }
    record[field] = wrong_values[field]

    with pytest.raises(ValueError, match="repository identity does not match the selected run"):
        _calculate([record], scope=scope)


@pytest.mark.parametrize(
    "bad_run_id",
    (
        "",
        "../run",
        "run..suffix",
        "../",
        ".hidden",
        "-leading",
        "run/name",
        "run\\name",
        "run\tname",
        "x" * 129,
    ),
)
def test_source_run_id_uses_curated_import_safe_character_and_length_rules(bad_run_id: str) -> None:
    scope = _scope(source_run_id=bad_run_id)

    with pytest.raises(ValueError, match="scope source_run_id is invalid"):
        _calculate([], scope=scope)


def test_source_run_id_accepts_curated_import_maximum_length() -> None:
    run_id = "a" + "x" * 127
    result = _calculate([], scope=_scope(source_run_id=run_id))

    assert result["scope"]["source_run_id"] == run_id


def test_utc_month_membership_uses_normalized_event_time() -> None:
    before_utc_month_boundary = _record(
        1, {"id": 77, "type": "User"}, event_time="2026-02-01T07:59:59+08:00"
    )

    result = _calculate([before_utc_month_boundary], month="2026-01")

    assert result["concentration"]["top1_share"] == 1.0
    with pytest.raises(ValueError, match="outside the selected UTC month"):
        _calculate([_record(2, {"id": 77, "type": "User"}, event_time="2026-02-01T08:00:00+08:00")])


def test_records_must_match_the_selected_run_and_commit_resource() -> None:
    wrong_resource = _record(1, {"id": 77, "type": "User"})
    wrong_resource["resource"] = "issue"
    with pytest.raises(ValueError, match="does not match the selected run"):
        _calculate([wrong_resource])

    wrong_run = _record(2, {"id": 77, "type": "User"})
    wrong_run["source_run_id"] = "other-run"
    with pytest.raises(ValueError, match="does not match the selected run"):
        _calculate([wrong_run])


def test_duplicate_commit_ids_are_rejected() -> None:
    first = _record(1, {"id": 77, "type": "User"})
    duplicate = deepcopy(first)

    with pytest.raises(ValueError, match="record_id is duplicated"):
        _calculate([first, duplicate])


def test_input_is_not_mutated_and_result_contains_no_personal_actor_fields() -> None:
    commits = [
        _record(
            1,
            {
                "id": 998877665544332211,
                "login": "login-private-sentinel",
                "name": "name-private-sentinel",
                "email": "email-private-sentinel@example.test",
                "type": "User",
            },
        )
    ]
    scope = _scope()
    original_commits = deepcopy(commits)
    original_scope = deepcopy(scope)

    result = calculate_contribution_concentration(
        scope, "2026-01", commits, "complete", window_status="full"
    )

    assert commits == original_commits
    assert scope == original_scope
    serialized = json.dumps(result, sort_keys=True)
    for secret in (
        "998877665544332211",
        "login-private-sentinel",
        "name-private-sentinel",
        "email-private-sentinel@example.test",
    ):
        assert secret not in serialized


@pytest.mark.parametrize(
    ("scope", "month", "resource_status", "invalid_count", "window_status"),
    (
        (_scope(instance_url="https://GitHub.com"), "2026-01", "complete", 0, "full"),
        (_scope(), "2026-13", "complete", 0, "full"),
        (_scope(), "2026-01", "complete", True, "full"),
        (_scope(), "2026-01", "complete", 0, "monthly"),
        ({**_scope(), "repository_identity": None}, "2026-01", "complete", 0, "full"),
    ),
)
def test_invalid_scope_month_or_completeness_values_are_rejected(
    scope: dict[str, Any],
    month: str,
    resource_status: str,
    invalid_count: int,
    window_status: str,
) -> None:
    with pytest.raises(ValueError):
        calculate_contribution_concentration(
            scope,
            month,
            [],
            resource_status,
            invalid_count=invalid_count,
            window_status=window_status,
        )


def test_v2_identity_must_match_the_scope_and_repo() -> None:
    identity = repository_identity("gitlab", "https://one.example.test", "12", "group/project")
    bad_scope = _scope(
        platform="gitlab",
        instance_url=identity["instance_url"],
        repo="group/renamed",
        source_run_id="run-1",
        identity=identity,
    )

    with pytest.raises(ValueError, match="does not match its fields"):
        calculate_contribution_concentration(bad_scope, "2026-01", [], "complete", window_status="full")


def test_hand_calculated_retention_uses_only_identifiable_non_bot_authors() -> None:
    scope = _scope()
    base_commits = [
        _month_record(1, "2025-12", {"id": 101, "login": "old", "type": "User"}),
        _month_record(2, "2025-12", {"id": 101, "login": "renamed", "type": "user"}),
        _month_record(3, "2025-12", {"id": 202, "bot": False}),
        _month_record(4, "2025-12", {"id": 303, "type": "Bot"}),
        _month_record(5, "2025-12", None),
        _month_record(6, "2025-12", {"id": 404, "type": "automation"}),
    ]
    current_commits = [
        _month_record(7, "2026-01", {"id": 101, "login": "new-name", "type": "User"}),
        _month_record(8, "2026-01", {"id": 505, "type": "User"}),
        _month_record(9, "2026-01", {"id": 303, "type": "Bot"}),
        _month_record(10, "2026-01", None),
    ]

    result = calculate_contributor_retention(
        scope,
        _retention_period("2025-12", base_commits),
        _retention_period("2026-01", current_commits),
    )

    assert result["status"] == "complete"
    assert result["reason"] is None
    assert result["base_month"] == "2025-12"
    assert result["current_month"] == "2026-01"
    assert result["base"]["observed_commit_count"] == 6
    assert result["base"]["identifiable_non_bot_commit_count"] == 3
    assert result["base"]["identifiable_non_bot_author_count"] == 2
    assert result["base"]["account_id_coverage_share"] == pytest.approx(5 / 6)
    assert result["base"]["unknown_author_commit_count"] == 1
    assert result["base"]["known_bot_commit_count"] == 1
    assert result["base"]["bot_status_unknown_commit_count"] == 1
    assert result["base"]["author_identity_status"] == "incomplete"
    assert result["current"]["identifiable_non_bot_author_count"] == 2
    assert result["current"]["unknown_author_commit_count"] == 1
    assert result["current"]["known_bot_commit_count"] == 1
    assert result["retention"] == {
        "scope": "identifiable_non_bot_authors",
        "base_author_count": 2,
        "current_author_count": 2,
        "observed_intersection_author_count": 1,
        "retention_share": 0.5,
        "reason": None,
    }


def test_complete_empty_current_month_has_zero_retention_when_base_is_nonempty() -> None:
    base = _retention_period(
        "2026-01",
        [_month_record(1, "2026-01", {"id": 77, "type": "User"})],
    )
    current = _retention_period("2026-02", [])

    result = calculate_contributor_retention(_scope(), base, current)

    assert result["status"] == "complete"
    assert result["current"]["observed_commit_count"] == 0
    assert result["current"]["account_id_coverage_share"] is None
    assert result["retention"]["observed_intersection_author_count"] == 0
    assert result["retention"]["retention_share"] == 0.0


@pytest.mark.parametrize(
    "base_commits",
    (
        [],
        [_month_record(1, "2026-01", None)],
        [_month_record(1, "2026-01", {"id": 77, "type": "Bot"})],
        [_month_record(1, "2026-01", {"id": 0, "type": "User"})],
    ),
)
def test_empty_or_unidentifiable_base_set_keeps_retention_null(
    base_commits: list[dict[str, Any]],
) -> None:
    result = calculate_contributor_retention(
        _scope(),
        _retention_period("2026-01", base_commits),
        _retention_period(
            "2026-02", [_month_record(2, "2026-02", {"id": 77, "type": "User"})]
        ),
    )

    assert result["status"] == "complete"
    assert result["reason"] == "base_no_identifiable_non_bot_authors"
    assert result["retention"]["retention_share"] is None


def test_zero_author_id_is_unknown_and_cannot_enter_retention_sets() -> None:
    result = calculate_contributor_retention(
        _scope(),
        _retention_period("2026-01", [_month_record(1, "2026-01", {"id": "000", "type": "User"})]),
        _retention_period("2026-02", []),
    )

    assert result["base"]["unknown_author_commit_count"] == 1
    assert result["base"]["identified_account_commit_count"] == 0
    assert result["base"]["author_identity_reason"] == "author_id_unavailable"
    assert result["retention"]["base_author_count"] == 0
    assert result["retention"]["retention_share"] is None


def test_same_name_different_account_ids_are_not_merged_for_retention() -> None:
    base = _retention_period(
        "2026-01",
        [
            _month_record(1, "2026-01", {"id": 101, "login": "same", "name": "Same", "type": "User"}),
            _month_record(2, "2026-01", {"id": 202, "login": "same", "name": "Same", "type": "User"}),
        ],
    )
    current = _retention_period(
        "2026-02", [_month_record(3, "2026-02", {"id": 101, "login": "same", "name": "Same", "type": "User"})]
    )

    result = calculate_contributor_retention(_scope(), base, current)

    assert result["base"]["identifiable_non_bot_author_count"] == 2
    assert result["retention"]["observed_intersection_author_count"] == 1
    assert result["retention"]["retention_share"] == 0.5


def test_non_adjacent_months_suppress_share_even_when_both_resources_are_complete() -> None:
    result = calculate_contributor_retention(
        _scope(),
        _retention_period("2026-01", [_month_record(1, "2026-01", {"id": 77, "type": "User"})]),
        _retention_period("2026-03", [_month_record(2, "2026-03", {"id": 77, "type": "User"})]),
    )

    assert result["status"] == "incomplete"
    assert result["reason"] == "months_not_adjacent"
    assert result["retention"]["observed_intersection_author_count"] == 1
    assert result["retention"]["retention_share"] is None


def test_partial_month_keeps_only_observed_intersection_and_nulls_share() -> None:
    base = _retention_period(
        "2026-01",
        [_month_record(1, "2026-01", {"id": 77, "type": "User"})],
        window_status="partial",
    )
    current = _retention_period(
        "2026-02", [_month_record(2, "2026-02", {"id": 77, "type": "User"})]
    )

    result = calculate_contributor_retention(_scope(), base, current)

    assert result["reason"] == "base_month_window_partial"
    assert result["retention"]["observed_intersection_author_count"] == 1
    assert result["retention"]["retention_share"] is None


@pytest.mark.parametrize(
    ("label", "period_values", "expected_status", "expected_reason"),
    (
        ("base", {"resource_status": "missing"}, "missing", "base_commit_resource_missing"),
        ("base", {"resource_status": "unavailable"}, "unavailable", "base_commit_resource_unavailable"),
        ("base", {"resource_status": "incomplete"}, "incomplete", "base_commit_resource_incomplete"),
        ("base", {"invalid_count": 1}, "incomplete", "base_invalid_commit_records"),
        ("base", {"window_status": "partial"}, "incomplete", "base_month_window_partial"),
        ("base", {"window_status": "unknown"}, "incomplete", "base_month_window_unknown"),
        ("current", {"resource_status": "missing"}, "missing", "current_commit_resource_missing"),
        ("current", {"resource_status": "unavailable"}, "unavailable", "current_commit_resource_unavailable"),
        ("current", {"resource_status": "incomplete"}, "incomplete", "current_commit_resource_incomplete"),
        ("current", {"invalid_count": 1}, "incomplete", "current_invalid_commit_records"),
        ("current", {"window_status": "partial"}, "incomplete", "current_month_window_partial"),
        ("current", {"window_status": "unknown"}, "incomplete", "current_month_window_unknown"),
    ),
)
def test_month_evidence_blockers_suppress_retention_share(
    label: str,
    period_values: dict[str, Any],
    expected_status: str,
    expected_reason: str,
) -> None:
    base_values = {"month": "2026-01", "commits": []}
    current_values = {"month": "2026-02", "commits": []}
    (base_values if label == "base" else current_values).update(period_values)

    result = calculate_contributor_retention(
        _scope(),
        _retention_period(**base_values),
        _retention_period(**current_values),
    )

    assert result["status"] == expected_status
    assert result["reason"] == expected_reason
    assert result["retention"]["retention_share"] is None


def test_reason_priority_is_month_gap_then_base_then_current_then_empty_base() -> None:
    base = _retention_period("2026-01", [], window_status="partial")
    current = _retention_period("2026-03", [], resource_status="missing")

    result = calculate_contributor_retention(_scope(), base, current)

    assert result["reason"] == "months_not_adjacent"
    assert result["retention"]["retention_share"] is None

    current["month"] = "2026-02"
    result = calculate_contributor_retention(_scope(), base, current)
    assert result["reason"] == "base_month_window_partial"

    base["window_status"] = "full"
    result = calculate_contributor_retention(_scope(), base, current)
    assert result["reason"] == "current_commit_resource_missing"

    current["resource_status"] = "complete"
    result = calculate_contributor_retention(_scope(), base, current)
    assert result["reason"] == "base_no_identifiable_non_bot_authors"


def test_retention_uses_same_account_coverage_and_identity_status_as_concentration() -> None:
    commits = [
        _month_record(1, "2026-01", {"id": 77, "type": "User"}),
        _month_record(2, "2026-01", None),
        _month_record(3, "2026-01", {"id": 88, "type": "automation"}),
    ]

    retention = calculate_contributor_retention(
        _scope(),
        _retention_period("2026-01", commits),
        _retention_period("2026-02", []),
    )
    concentration = _calculate(commits, month="2026-01")

    for field in ("account_id_coverage_share", "author_identity_status", "author_identity_reason"):
        assert retention["base"][field] == concentration[field]


def test_retention_rejects_rows_from_another_run_or_instance() -> None:
    identity = repository_identity("gitlab", "https://one.example.test", "81", "group/project")
    other_identity = repository_identity("gitlab", "https://two.example.test", "81", "group/project")
    scope = _scope(
        platform="gitlab",
        instance_url=identity["instance_url"],
        repo=identity["path"],
        source_run_id="shared-run",
        identity=identity,
    )
    wrong_run = _month_record(2, "2026-02", None, scope=scope)
    wrong_run["source_run_id"] = "another-run"
    wrong_instance = _month_record(3, "2026-02", None, scope=scope)
    wrong_instance["instance_url"] = other_identity["instance_url"]

    for record in (wrong_run, wrong_instance):
        with pytest.raises(ValueError, match="does not match the selected run"):
            calculate_contributor_retention(
                scope,
                _retention_period("2026-01", []),
                _retention_period("2026-02", [record]),
            )


def test_retention_rejects_a_commit_id_repeated_across_months() -> None:
    base_record = _month_record(1, "2026-01", {"id": 77, "type": "User"})
    current_record = _month_record(2, "2026-02", {"id": 77, "type": "User"})
    current_record["record_id"] = base_record["record_id"]

    with pytest.raises(ValueError, match="record_id is duplicated"):
        calculate_contributor_retention(
            _scope(),
            _retention_period("2026-01", [base_record]),
            _retention_period("2026-02", [current_record]),
        )


def test_gitlab_commit_author_names_and_emails_do_not_create_retention_identity() -> None:
    identity = repository_identity("gitlab", "https://git.example.test", "91", "group/project")
    scope = _scope(
        platform="gitlab",
        instance_url=identity["instance_url"],
        repo=identity["path"],
        source_run_id="gitlab-run",
        identity=identity,
    )
    base_record = _month_record(1, "2026-01", None, scope=scope)
    base_record["raw"].update({"author_name": "same", "author_email": "same@example.test"})
    current_record = _month_record(2, "2026-02", None, scope=scope)
    current_record["raw"].update({"author_name": "same", "author_email": "same@example.test"})

    result = calculate_contributor_retention(
        scope,
        _retention_period("2026-01", [base_record]),
        _retention_period("2026-02", [current_record]),
    )

    assert result["base"]["unknown_author_commit_count"] == 1
    assert result["current"]["unknown_author_commit_count"] == 1
    assert result["retention"]["base_author_count"] == 0
    assert result["retention"]["retention_share"] is None


def test_retention_rejects_invalid_period_objects_and_months() -> None:
    with pytest.raises(ValueError, match="retention period fields are invalid"):
        calculate_contributor_retention(_scope(), {"month": "2026-01"}, _retention_period("2026-02", []))

    with pytest.raises(ValueError, match="month must be a UTC YYYY-MM value"):
        calculate_contributor_retention(
            _scope(), _retention_period("2026-13", []), _retention_period("2027-01", [])
        )


def test_retention_is_pure_and_does_not_export_author_identifiers() -> None:
    scope = _scope()
    base_commits = [
        _month_record(
            1,
            "2026-01",
            {
                "id": 998877665544332211,
                "login": "retention-login-private",
                "name": "retention-name-private",
                "email": "retention-email-private@example.test",
                "type": "User",
            },
        )
    ]
    current_commits = [
        _month_record(2, "2026-02", {"id": 998877665544332211, "type": "User"})
    ]
    original_scope = deepcopy(scope)
    original_base = deepcopy(base_commits)
    original_current = deepcopy(current_commits)

    result = calculate_contributor_retention(
        scope,
        _retention_period("2026-01", base_commits),
        _retention_period("2026-02", current_commits),
    )

    assert scope == original_scope
    assert base_commits == original_base
    assert current_commits == original_current
    assert result["retention"]["retention_share"] == 1.0
    serialized = json.dumps(result, sort_keys=True)
    for secret in (
        "998877665544332211",
        "retention-login-private",
        "retention-name-private",
        "retention-email-private@example.test",
    ):
        assert secret not in serialized
