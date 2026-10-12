# Raw resource reuse contract, version 1

This document defines the offline qualification and provenance contract in
[`resource_reuse.py`](../src/project_health/ingestion/resource_reuse.py). It is
the R3-01 contract only; collector, job, CLI, and control-route integration is
R3-02 or later work.

## Eligibility boundary

Reuse is evaluated per resource. A finalized run may have an overall
`partial_failure` or `failed` status and still contain a different resource
that completed successfully. That resource can qualify only when its own
status proves completion and its file and request proof validate. An
`incomplete`, `unavailable`, `failed`, `running`, missing, or unknown resource
does not qualify. An explicitly complete empty JSONL file is valid evidence
when its digest, byte count, record count, and `written` count all agree at
zero.

Every reuse attempt must first authenticate the current task normally and
verify current access to repository metadata. The caller passes
`current_access="confirmed"` only after that request returns the same stable
repository identity. `denied` and `unknown` fail closed. This helper accepts no
token, reads no environment variables, performs no requests, and stores neither
credentials nor credential hashes.

## Request descriptor

`build_request_descriptor(...)` creates a strict object with these exact keys:

| Field | Meaning |
| --- | --- |
| `schema_version` | Reuse contract version `1`. |
| `platform` | `github`, `gitee`, or `gitlab`. |
| `instance_url` | Canonical HTTPS instance base. |
| `repository_identity` | Canonical six-field platform identity from `project_health.platforms`. |
| `since`, `until` | Inclusive UTC analysis dates in `YYYY-MM-DD`. |
| `branch` | Effective default branch for the current Gitee/GitLab commit query; `null` for the current GitHub collector, which has no branch selector. |
| `api_url` | Canonical API root: GitHub `https://api.github.com`, Gitee instance plus `/api/v5`, or GitLab instance plus `/api/v4`. |
| `per_page`, `max_pages` | Exact request page-size and total page budget. A changed value refuses reuse. |
| `format_version` | GitHub raw v1 uses `1`; Gitee/GitLab raw v2 use `2`. |

No arbitrary filter or query object is accepted. `parameter_fingerprint()`
includes the fixed endpoint, state requests, page parameters, date-window and
timestamp rules, early-stop behavior, and deduplication semantics currently
implemented by each collector. A future configurable filter or semantic change
must be represented explicitly in this contract before it can qualify old
resources. Unknown request keys fail with `request_parameters_unknown`.

The fingerprint binds platform, normalized instance, stable repository
identity (`platform`, `instance_url`, `remote_id`, `repository_id`), analysis
window, branch, API root, page settings, raw format, resource name, and that
resource's fixed collection/filter semantics. Repository `path` and
`visibility` are excluded from the comparison fingerprint because they can
change while the stable remote ID and repository ID remain the same. The
source's complete six-field identity is still validated against the source
manifest and retained in the reuse record, so provenance points to the exact
source path and visibility that produced the file.

## Manifest proof and file evidence

The collector adds this extension to a new manifest:

```json
{
  "resource_reuse": {
    "schema_version": 1,
    "request": { "...": "the exact request descriptor above" },
    "resources": {
      "issues": {
        "parameter_fingerprint": "sha256:<64 lowercase hex characters>",
        "sha256": "<64 lowercase hex characters>",
        "byte_count": 123,
        "record_count": 4,
        "snapshot_at": "2026-10-11T12:00:00Z"
      }
    }
  }
}
```

Only fully written resources belong in `resources`. The helper's
`build_resource_proof()` validates the parameter fingerprint and the
nonnegative file counters. The source manifest must also agree with the saved
request descriptor: raw schema, repository path/identity, API root, date window,
and collection dates. Platform-v2 resources must have `status="complete"` and
`end_reached=true`; their allowlisted repository detail ID, effective default
branch, source path, and visibility must agree with the saved identity.
GitHub-v1 resources must have `status="success"`; a new GitHub proof carries
the remote ID from the metadata response while preserving the existing raw-v1
top-level shape. The resource's fixed filename and `written` count are checked
as well.

Before evaluation, the caller securely reads the source resource under its
existing run boundary and supplies `observed_file={sha256, byte_count,
record_count}`. The helper compares those measurements to the manifest proof.
The caller remains responsible for bounded file access, link/reparse defenses,
and rechecking the digest immediately before copying into a new run to close
the validation-to-use race. The helper accepts no path and never opens a file.

Older GitHub v1 and platform v2 manifests do not include all request
parameters and digest evidence. They return `source_contract_missing` and are
not upgraded from their apparent success/complete status. New GitHub proofs
must include a repository metadata response's actual stable remote ID; the
existing raw-v1 top-level shape may remain v1.

## Decision and provenance result

`evaluate_resource_reuse(...)` returns the same three keys in every case:

```json
{"eligible": false, "reason_code": "resource_not_complete", "reuse_record": null}
```

An eligible result has `reason_code="eligible"` and a `reuse_record` with
`status`, `source_run_id`, `source_resource`, `source_repository_identity`,
`source_started_at`, `source_completed_at`, `source_snapshot_at`,
`source_sha256`, `parameter_fingerprint`, `record_count`, and caller-supplied
`reused_at`. The source collection times and `source_snapshot_at` remain the
source times; they are never replaced by reuse time. The source run ID must be
a safe run identifier, not a path.

Fixed reason codes are:

`eligible`, `resource_unknown`, `source_run_id_invalid`,
`current_access_denied`, `current_access_unverified`,
`reuse_timestamp_invalid`, `request_parameters_invalid`,
`request_parameters_unknown`, `request_contract_unsupported`,
`request_parameters_unsupported`, `source_manifest_invalid`,
`source_contract_missing`, `source_contract_invalid`,
`source_contract_unsupported`, `repository_identity_mismatch`,
`request_parameters_mismatch`, `source_manifest_mismatch`,
`source_run_unfinished`, `resource_not_complete`,
`source_file_evidence_invalid`, and `source_file_digest_mismatch`.

## Integration responsibilities

R3-02 callers must write proofs only after a resource reaches the existing
collector's complete terminal state, after the final raw file is in place. A
new retry always creates a separate run; it copies a validated file and its
source record rather than modifying the old run. The current task's access
check and stable identity comparison happen before reuse. Reused results retain
the source snapshot time, and any resource without a valid proof is collected
from its first page.
