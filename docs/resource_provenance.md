# Collected and reused resource provenance

The optional `resource_provenance` extension records whether a resource in a
collector run was fetched in that run or copied from an earlier, complete run.
It describes snapshot origin; it does not change metric values or health-model
parameters.

## Shape

The raw collector and the processed manifest use this independently versioned
object:

```json
{
  "schema_version": 1,
  "resources": {
    "commits": {"source": "collected"},
    "contributors": {
      "source": "reused",
      "source_run_id": "20261011T120000000000Z",
      "source_repository_identity": {
        "platform": "gitlab",
        "instance_url": "https://gitlab.example.test",
        "remote_id": "314159",
        "path": "group/project",
        "visibility": "private",
        "repository_id": "gitlab-<identity digest>"
      },
      "source_snapshot_at": "2026-10-11T12:00:00Z",
      "reused_at": "2026-10-12T03:04:05Z",
      "source_sha256": "<64 lowercase hex characters>",
      "parameter_fingerprint": "sha256:<64 lowercase hex characters>"
    }
  }
}
```

`resources` is a subset of the five supported resource names. A collected entry
may also contain a fixed `reason_code` emitted by the reuse/collection decision
path. Arbitrary text, filesystem locations, URLs, tokens, and credential hashes
are rejected. A reused entry must have the exact fields shown above. Its source
identity is the identity recorded by the earlier run; path and visibility may
have changed, while platform, normalized instance URL, remote ID, and stable
repository ID must still identify the same repository.

## Validation and propagation

When the extension is present, normalization validates its version and exact
field sets, the fixed resource names, source run ID, six-field identity, UTC
timestamps, digest and parameter fingerprint. It checks the current run's
request descriptor against its repository identity and requested window, then
checks each available resource-reuse proof against the corresponding raw
resource file's SHA-256, byte count, newline-record count, write count, and
original `snapshot_at`. A reused resource must be complete, have a matching
proof, retain the proof's original snapshot time, and have a reuse timestamp
between that snapshot and the target run's completion.

The original source run was read and verified by the collector before copying.
The normalizer receives only the target run and its copied files; it validates
that provenance claim and copied bytes but does not follow a stored path or
reopen the old source run. This keeps provenance self-contained and avoids
adding filesystem paths to processed or curated artifacts.

The processed manifest carries the validated extension without rewriting its
timestamps. The analytics `source` object permits this one optional extension
for both core source schema versions 1 and 2. Its own `schema_version` remains
1. The current repository identity remains at the enclosing summary/health
level; it is not duplicated in `source`. Validators accept an optional enclosing
identity to cross-check the stable identity fields of reused entries. For
source-v2, reuse must match the enclosing six-field identity by platform,
instance URL, remote ID, and repository ID; path or visibility changes remain
valid. Legacy source-v1 has no remote ID at the enclosing level, so a reused
entry is accepted only when its identity is GitHub.com and its path exactly
matches the enclosing `repo`. This is a repo-path boundary check, not proof of
a stable remote identity; legacy v1 reuse from other platforms is unsupported.

Older raw v1/v2 runs with no `resource_provenance` remain unchanged. Missing
provenance is unknown; it is never converted to `collected`, `reused`, or
complete. Once the extension is present, an unknown version, field, resource,
reason code, inconsistent identity/window, invalid proof, or changed copied
file fails validation rather than silently dropping provenance. Readers that
predate the optional extension may reject it as unsupported; they must not
silently interpret it as a legacy source object.

Health calculations continue using the existing monthly metrics and each
health document's embedded model parameters. The extension is carried as
source evidence only. In particular, reuse preserves the source snapshot time;
it is not relabeled with the target processing time.

## Reading and export

Protected platform summary and health reads retain the extension. Strict curated
import checks the same source validator, rejects unsupported versions, fields,
and mixed identities, and preserves the four selected artifact bytes. Import
does not register a platform instance or contact a remote server.

The coverage panel distinguishes collection in this run, reuse of an earlier
snapshot, and unknown provenance. It displays the original run, original UTC
snapshot, and UTC reuse time separately. Dashboard HTML and comparison CSV/HTML
retain that evidence. Legacy dashboard CSV adds `source_evidence_json` only when
the optional extension is present; the historical CSV prefix remains unchanged
when it is absent. V2 dashboard CSV already includes that column.

Fresh isolated checks on 2026-10-12 passed 141 Python tests covering provenance,
raw-to-dual-health processing, protected-reader validation and strict import,
resource reuse, coverage, and existing import contracts. The actual frontend
entry passed 193 tests and the production build completed. Logs are in
`build/acceptance/rounds-20261012-01a129b9/r3/integration-root01/`.
These checks are synthetic and automated; they do not claim current remote
permission, online request savings, or native dialog acceptance.
