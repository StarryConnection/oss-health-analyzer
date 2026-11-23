from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json

import pytest

from project_health.ingestion.resource_reuse import (
    ResourceReuseContractError,
    build_request_descriptor,
    build_resource_proof,
    build_resource_reuse_contract,
    evaluate_resource_reuse,
    parameter_fingerprint,
)
from project_health.platforms import DEFAULT_URLS, repository_identity


SNAPSHOT_AT = "2026-10-11T12:00:00Z"
REUSED_AT = "2026-10-12T03:04:05Z"
BODY = b'{"id":1}\n'


def _request(
    *,
    platform: str = "gitlab",
    instance_url: str | None = None,
    remote_id: int = 41,
    path: str = "group/subgroup/project",
    visibility: str = "private",
    since: str = "2026-10-01",
    until: str = "2026-10-11",
    branch: str | None = "main",
    per_page: int = 50,
    max_pages: int = 20,
) -> dict:
    instance = instance_url or DEFAULT_URLS[platform]
    identity = repository_identity(platform, instance, remote_id, path, visibility)
    api_url = {
        "github": "https://api.github.com",
        "gitee": instance + "/api/v5",
        "gitlab": instance + "/api/v4",
    }[platform]
    return build_request_descriptor(
        platform=platform,
        instance_url=instance,
        repository_identity=identity,
        since=since,
        until=until,
        branch=branch,
        api_url=api_url,
        per_page=per_page,
        max_pages=max_pages,
        format_version=1 if platform == "github" else 2,
    )


def _file_evidence(body: bytes = BODY, *, record_count: int = 1) -> dict:
    return {
        "sha256": hashlib.sha256(body).hexdigest(),
        "byte_count": len(body),
        "record_count": record_count,
    }


def _manifest(
    request: dict | None = None,
    *,
    resource: str = "issues",
    body: bytes = BODY,
    record_count: int = 1,
    resource_status: str | None = None,
    run_status: str = "success",
    include_contract: bool = True,
) -> dict:
    request = request or _request()
    identity = request["repository_identity"]
    proof = build_resource_proof(
        request,
        resource,
        sha256=hashlib.sha256(body).hexdigest(),
        byte_count=len(body),
        record_count=record_count,
        snapshot_at=SNAPSHOT_AT,
    )
    contract = build_resource_reuse_contract(request, {resource: proof})
    since = date.fromisoformat(request["since"])
    until = date.fromisoformat(request["until"])
    start = datetime.combine(since, time.min, tzinfo=timezone.utc)
    end = datetime.combine(until + timedelta(days=1), time.min, tzinfo=timezone.utc)
    platform = request["platform"]
    status = resource_status or ("success" if platform == "github" else "complete")
    resource_entry = {
        "path": f"{resource}.jsonl" if resource != "pull_requests" else "pull_requests.jsonl",
        "requests": 1,
        "fetched": record_count,
        "written": record_count,
        "skipped": 0,
        "status": status,
    }
    if platform != "github":
        resource_entry["end_reached"] = status == "complete"
    result = {
        "status": run_status,
        "repo": identity["path"],
        "since": request["since"],
        "until": request["until"],
        "window": {
            "start": start.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "end_exclusive": end.isoformat(timespec="seconds").replace("+00:00", "Z"),
        },
        "api_url": request["api_url"],
        "started_at": "2026-10-11T12:00:00Z",
        "completed_at": "2026-10-11T12:00:05Z",
        "resources": {resource: resource_entry},
    }
    if request["format_version"] == 2:
        result["schema_version"] = 2
        result["repository_identity"] = identity
        detail = {
            "id": int(identity["remote_id"]),
            "default_branch": request["branch"],
            "visibility": identity["visibility"],
        }
        detail["full_name" if platform == "gitee" else "path_with_namespace"] = identity["path"]
        result["repository_detail"] = detail
        if resource == "commits":
            result["commit_time_basis"] = "committed_at"
            resource_entry["time_field"] = "committed_date" if platform == "gitlab" else "commit.committer.date"
    if include_contract:
        result["resource_reuse"] = contract
    return result


def _evaluate(
    source: dict | None = None,
    *,
    target: dict | None = None,
    resource: str = "issues",
    observed: dict | None = None,
    access: str = "confirmed",
    run_id: str = "20261011T120000Z",
) -> dict:
    body = BODY if observed is None else observed.pop("_body", BODY)
    return evaluate_resource_reuse(
        source or _manifest(resource=resource, body=body),
        source_run_id=run_id,
        resource=resource,
        target_request=target or _request(),
        observed_file=observed or _file_evidence(body),
        current_access=access,
        reused_at=REUSED_AT,
    )


def test_gitee_snapshot_policy_invalidates_only_its_legacy_resource_proof(monkeypatch):
    from project_health.ingestion import resource_reuse as reuse

    request = _request(platform="gitee", path="acme/demo")
    semantics = reuse._resource_semantics(request, "contributors")
    assert semantics["requests"] == [{"label": "all", "params": {}}]
    assert semantics["pagination"] == "single_response_snapshot"
    assert semantics["deduplication"] == "id-or-gitee-name-email-or-unmerged-row"
    current = {resource: parameter_fingerprint(request, resource) for resource in ("contributors", "commits", "issues")}
    original = reuse._resource_semantics

    def legacy(descriptor, resource):
        value = original(descriptor, resource)
        if descriptor["platform"] == "gitee" and resource == "contributors":
            value.pop("pagination")
            value["requests"] = [{"label": "all", "params": {"page": 1, "per_page": descriptor["per_page"]}}]
            value["deduplication"] = "id"
        return value

    with monkeypatch.context() as context:
        context.setattr(reuse, "_resource_semantics", legacy)
        legacy_fingerprint = parameter_fingerprint(request, "contributors")
        for resource in ("commits", "issues"):
            assert parameter_fingerprint(request, resource) == current[resource]
    assert legacy_fingerprint != current["contributors"]
    source = _manifest(request, resource="contributors")
    source["resource_reuse"]["resources"]["contributors"]["parameter_fingerprint"] = legacy_fingerprint
    decision = _evaluate(source, target=request, resource="contributors")
    assert decision["eligible"] is False
    assert decision["reason_code"] == "source_contract_invalid"


def test_complete_resource_reuse_keeps_source_identity_digest_and_snapshot_time():
    source_request = _request()
    source = _manifest(source_request)
    target = _request(
        path="new-group/project-renamed",
        visibility="public",
    )

    result = _evaluate(source, target=target)

    assert result["eligible"] is True
    assert result["reason_code"] == "eligible"
    assert result["reuse_record"] == {
        "status": "reused",
        "source_run_id": "20261011T120000Z",
        "source_resource": "issues",
        "source_repository_identity": source_request["repository_identity"],
        "source_started_at": "2026-10-11T12:00:00Z",
        "source_completed_at": "2026-10-11T12:00:05Z",
        "source_snapshot_at": SNAPSHOT_AT,
        "source_sha256": hashlib.sha256(BODY).hexdigest(),
        "parameter_fingerprint": parameter_fingerprint(source_request, "issues"),
        "record_count": 1,
        "reused_at": REUSED_AT,
    }


def test_complete_empty_resource_is_reusable_without_becoming_missing():
    empty = b""
    source = _manifest(body=empty, record_count=0)

    result = _evaluate(source, observed=_file_evidence(empty, record_count=0))

    assert result["eligible"] is True
    assert result["reuse_record"]["record_count"] == 0
    assert result["reuse_record"]["source_sha256"] == hashlib.sha256(b"").hexdigest()


@pytest.mark.parametrize("status", ["incomplete", "unavailable", "failed", "running", "unknown"])
def test_non_complete_resource_is_not_reused(status: str):
    platform_status = status
    if status == "running":
        platform_status = "running"
    result = _evaluate(_manifest(resource_status=platform_status))
    assert result["eligible"] is False
    assert result["reason_code"] == "resource_not_complete"


def test_partial_source_run_can_reuse_only_its_individually_complete_resource():
    source = _manifest(run_status="partial_failure")
    result = _evaluate(source)
    assert result["eligible"] is True

    source["resources"]["issues"]["status"] = "incomplete"
    assert _evaluate(source)["reason_code"] == "resource_not_complete"


def test_cancelled_or_failed_source_can_reuse_previously_completed_resource_only():
    source = _manifest(run_status="failed")
    source["resources"]["pull_requests"] = {
        "path": "pull_requests.jsonl",
        "status": "incomplete",
        "end_reached": False,
        "written": 0,
        "requests": 1,
        "fetched": 0,
        "skipped": 0,
    }
    assert _evaluate(source)["eligible"] is True

    source["resources"]["issues"]["status"] = "incomplete"
    assert _evaluate(source)["reason_code"] == "resource_not_complete"


@pytest.mark.parametrize("field,value", [
    ("since", "2026-09-30"),
    ("until", "2026-10-10"),
    ("branch", "release"),
    ("per_page", 25),
    ("max_pages", 21),
])
def test_any_changed_window_branch_or_page_parameter_refuses_reuse(field, value):
    source = _manifest()
    target_values = {field: value}
    result = _evaluate(source, target=_request(**target_values))
    assert result["eligible"] is False
    assert result["reason_code"] == "request_parameters_mismatch"


def test_changed_remote_identity_or_instance_refuses_reuse():
    source = _manifest()
    different_remote_id = _request(remote_id=42)
    assert _evaluate(source, target=different_remote_id)["reason_code"] == "repository_identity_mismatch"

    other_instance = _request(instance_url="https://git.example.net")
    assert _evaluate(source, target=other_instance)["reason_code"] == "repository_identity_mismatch"


def test_source_proof_is_bound_to_its_original_full_identity_even_when_target_renamed():
    source_request = _request(path="old-group/old-name", visibility="private")
    source = _manifest(source_request)
    result = _evaluate(source, target=_request(path="new-group/new-name", visibility="public"))
    assert result["eligible"] is True
    assert result["reuse_record"]["source_repository_identity"] == source_request["repository_identity"]
    assert result["reuse_record"]["source_repository_identity"]["path"] == "old-group/old-name"


def test_legacy_github_v1_and_platform_v2_without_new_proof_fail_closed():
    for request in (_request(platform="github", path="owner/project", branch=None), _request()):
        legacy = _manifest(request, include_contract=False)
        assert _evaluate(legacy, target=request)["reason_code"] == "source_contract_missing"


def test_unauthenticated_or_denied_current_access_never_allows_reuse():
    source = _manifest()
    assert _evaluate(source, access="unknown")["reason_code"] == "current_access_unverified"
    assert _evaluate(source, access="denied")["reason_code"] == "current_access_denied"


def test_source_run_must_be_finalized_and_have_safe_identifier():
    source = _manifest(run_status="running")
    assert _evaluate(source)["reason_code"] == "source_run_unfinished"

    source = _manifest()
    source.pop("completed_at")
    assert _evaluate(source)["reason_code"] == "source_run_unfinished"
    assert _evaluate(source, run_id="..\\..\\secret")["reason_code"] == "source_run_id_invalid"


def test_wrong_source_manifest_identity_or_resource_path_is_rejected():
    source = _manifest()
    source["repository_identity"]["path"] = "other/project"
    assert _evaluate(source)["reason_code"] == "source_manifest_mismatch"

    source = _manifest()
    source["resources"]["issues"]["path"] = "../secret.jsonl"
    assert _evaluate(source)["reason_code"] == "source_manifest_mismatch"


@pytest.mark.parametrize("field,value", [
    ("id", 99),
    ("default_branch", "other-branch"),
    ("path_with_namespace", "other/project"),
    ("visibility", "public"),
])
def test_platform_source_identity_must_match_allowlisted_repository_detail(field, value):
    source = _manifest()
    source["repository_detail"][field] = value
    assert _evaluate(source)["reason_code"] == "source_manifest_mismatch"


def test_platform_resource_requires_pagination_end_evidence():
    source = _manifest()
    source["resources"]["issues"]["end_reached"] = False
    assert _evaluate(source)["reason_code"] == "resource_not_complete"


@pytest.mark.parametrize("observed", [
    {**_file_evidence(), "sha256": "0" * 64},
    {**_file_evidence(), "byte_count": len(BODY) + 1},
    {**_file_evidence(), "record_count": 2},
])
def test_modified_or_miscounted_source_file_is_not_reused(observed):
    assert _evaluate(observed=observed)["reason_code"] == "source_file_digest_mismatch"


def test_missing_or_malformed_proof_and_unknown_resources_fail_closed():
    source = _manifest()
    del source["resource_reuse"]["resources"]["issues"]["snapshot_at"]
    assert _evaluate(source)["reason_code"] == "source_contract_invalid"
    assert _evaluate(_manifest(), resource="unknown")["reason_code"] == "resource_unknown"


def test_unknown_request_parameters_and_unimplemented_filters_are_rejected():
    request = _request()
    request["token"] = "synthetic-not-a-credential"
    with pytest.raises(ResourceReuseContractError) as error:
        parameter_fingerprint(request, "issues")
    assert error.value.reason_code == "request_parameters_unknown"

    result = _evaluate(_manifest(), target=request)
    assert result["reason_code"] == "request_parameters_unknown"

    request = _request()
    request["filters"] = {"state": "closed"}
    assert _evaluate(_manifest(), target=request)["reason_code"] == "request_parameters_unknown"


def test_provenance_contains_no_credentials_or_local_paths():
    result = _evaluate(_manifest())
    encoded = json.dumps(result, sort_keys=True)
    assert "token" not in encoded.casefold()
    assert "session" not in encoded.casefold()
    assert "C:\\" not in encoded
    assert "D:\\" not in encoded

    rejected = _evaluate(_manifest(), target={**_request(), "token": "synthetic-not-a-credential"})
    assert "synthetic-not-a-credential" not in json.dumps(rejected, sort_keys=True)


def test_malformed_json_shaped_status_and_boolean_versions_fail_closed():
    source = _manifest()
    source["status"] = []
    assert _evaluate(source)["reason_code"] == "source_run_unfinished"

    source = _manifest()
    source["schema_version"] = True
    assert _evaluate(source)["reason_code"] == "source_manifest_mismatch"

    request = _request()
    request["schema_version"] = True
    with pytest.raises(ResourceReuseContractError) as error:
        parameter_fingerprint(request, "issues")
    assert error.value.reason_code == "request_contract_unsupported"

    request = _request()
    request["schema_version"] = 1.0
    with pytest.raises(ResourceReuseContractError) as error:
        parameter_fingerprint(request, "issues")
    assert error.value.reason_code == "request_contract_unsupported"

    source = _manifest()
    source["resource_reuse"]["schema_version"] = True
    assert _evaluate(source)["reason_code"] == "source_contract_unsupported"


def test_platform_specific_formats_and_github_branch_limit_are_explicit():
    github = _request(platform="github", path="owner/project", branch=None)
    source = _manifest(github)
    assert _evaluate(source, target=github)["eligible"] is True
    with pytest.raises(ResourceReuseContractError) as branch_error:
        _request(platform="github", path="owner/project", branch="main")
    assert branch_error.value.reason_code == "request_parameters_unsupported"

    with pytest.raises(ResourceReuseContractError) as overflow_error:
        _request(until="9999-12-31")
    assert overflow_error.value.reason_code == "request_parameters_invalid"


def test_gitee_resources_use_the_platform_v2_identity_and_fixed_state_queries():
    request = _request(platform="gitee", path="owner/project")
    source = _manifest(request, resource="commits")

    result = _evaluate(source, target=request, resource="commits")

    assert result["eligible"] is True
    assert parameter_fingerprint(request, "issues") != parameter_fingerprint(request, "pull_requests")


def test_github_committed_basis_changes_only_commit_reuse_and_checks_source_identity():
    legacy = _request(platform="github", path="acme/demo", visibility="public", branch=None)
    new = {**legacy, "commit_time_basis": "committed_at"}
    assert parameter_fingerprint(legacy, "commits") != parameter_fingerprint(new, "commits")
    for resource in ("issues", "pull_requests", "contributors", "releases"):
        assert parameter_fingerprint(legacy, resource) == parameter_fingerprint(new, resource)
    old_source = _manifest(legacy, resource="commits")
    assert not _evaluate(old_source, target=new, resource="commits")["eligible"]
    source = _manifest(new, resource="commits")
    source["commit_time_basis"] = "committed_at"
    source["repository_detail"] = {"id": 41, "full_name": "acme/demo", "private": False}
    source["resources"]["commits"]["time_field"] = "commit.committer.date"
    assert _evaluate(source, target=new, resource="commits")["eligible"]
    assert not _evaluate(source, target=legacy, resource="commits")["eligible"]
    source["repository_detail"]["id"] = 42
    assert not _evaluate(source, target=new, resource="commits")["eligible"]


def test_github_committed_descriptor_requires_public_repository():
    request = _request(platform="github", path="acme/demo", visibility="private", branch=None)
    with pytest.raises(ResourceReuseContractError):
        parameter_fingerprint({**request, "commit_time_basis": "committed_at"}, "commits")
