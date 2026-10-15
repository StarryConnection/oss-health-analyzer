# Curated backup restore contract

R3-07 validates the R3-06 ZIP format and previews restoration through the existing strict `CuratedImportService`. It accepts ZIP bytes, not a source path, and delegates every target write to that importer. This module does not add an HTTP file path, a CLI, a native file chooser, or a registry/network import path; those are separate integration work.

The archive format and generator-side contract are documented in [curated_backup_format.md](curated_backup_format.md). Restoring accepts both v1 GitHub curated runs and v2 platform runs. Each run is validated against its own schema and identity. A v1 run cannot carry a v2 identity, a v2 run must match its six-field `repository_identity`, and repeated or Windows-colliding destinations are rejected. An archive may contain independently valid v1 and v2 runs when their canonical destinations do not collide.

Archive schema versions 1 and 2 are supported. New archives containing the optional contributor structure use version 2; previously generated valid version-1 archives, including those with this known optional extension, remain readable. Every present extension is strictly validated before materializing the private preview source. Unknown archive versions fail as `unsupported_archive_version` before target writes. The API response envelope stays at version 1, while `archive.schema_version` reports the actual input archive version.

## Public service API

`CuratedRestoreService(workspace_root, import_service=None, ttl_seconds=900)` fixes the target workspace at construction. When no importer is supplied, the service creates a `CuratedImportService` configured for the local files backend. Its public operations are:

| Operation | Input | Result |
| --- | --- | --- |
| `preview(archive_bytes)` | Exact `bytes` containing one bounded ZIP | A detached preview projection with a short-lived `preview_id` |
| `commit(preview_id, cancel_check=None)` | A live preview ID and optional cancellation check | A detached commit projection, or a typed `CuratedRestoreError` |
| `discard(preview_id)` | A preview ID | Removes that preview and its service-owned temporary source |
| `close()` | None | Discards every pending preview and removes only this service's temporary sources |

The service accepts no arbitrary source or destination path argument. Its preview response reports only the target workspace name, not an absolute path. Repository identity fields in selected runs remain intact because they are part of the curated results and are needed to show exactly what will be restored; private repository names and paths should therefore be treated as local user data.

### Preview projection

The response has `schema_version: 1` and these top-level fields:

```json
{
  "schema_version": 1,
  "status": "ready",
  "can_restore": true,
  "preview_id": "opaque service ticket",
  "archive": {
    "archive_format": "project-health-curated-backup",
    "schema_version": 1,
    "generated_at": "2026-10-12T08:00:00Z",
    "run_count": 1,
    "payload_file_count": 4,
    "payload_total_uncompressed_bytes": 12345
  },
  "target_workspace": {"name": "workspace-name"},
  "summary": {
    "repository_count": 1,
    "run_count": 1,
    "file_count": 4,
    "byte_count": 12345,
    "copy_count": 1,
    "unchanged_count": 0,
    "conflict_count": 0,
    "invalid_count": 0,
    "restorable_count": 1
  },
  "runs": [],
  "errors": []
}
```

`status` is `ready` when every run is `copy` or `unchanged`, `partial` when at least one run is restorable and one or more runs are blocked, and `blocked` when no run is `copy` and at least one run is `conflict` or `invalid`. `can_restore` is true when a run can be copied or every run is already unchanged; this permits an all-unchanged archive to be confirmed and reported as unchanged. `restorable_count` counts only `copy` runs. Each item in `runs` preserves `repo` and `source_run_id`, and v2 items also preserve `schema_version: 2` and `repository_identity`. The item state is one of `copy`, `unchanged`, `conflict`, or `invalid`. The importer may include period bounds, period count, and model names as evidence for the selected run. `errors` contains each run's fixed error classification and explanation; it is where conflicts and invalid source items remain visible.

### Commit projection

Commits return `schema_version: 1`, `status`, `target_workspace`, `summary`, `runs`, `imported_at`, `error`, and `cleanup_error`. Status is `imported`, `unchanged`, `partial`, `failed`, or `cancelled`. Summary reports repository/run/file/byte totals plus `imported_run_count`, `unchanged_run_count`, `not_processed_run_count`, `failed_run_count`, `conflict_count`, and `invalid_count`. Per-run state is `imported`, `unchanged`, `conflict`, `invalid`, `failed`, `not_processed`, or `recovery_required`. `error` and `cleanup_error` are null or fixed `{code, message}` objects. A run that cannot be imported because rollback was incomplete is `recovery_required`; later eligible runs are `not_processed`.

`imported_at` is the timestamp returned for the last imported run in archive processing order, or null when no run was imported.

An archive containing `copy`, `unchanged`, and conflicting runs is processed per run. Each `copy` or `unchanged` run gets its own strict importer preview and existing atomic commit. Unchanged curated files stay untouched, while their source/target fingerprints, workspace safety, busy state, and cancellation are rechecked at commit time; unchanged runs do not acquire a new data-import timestamp. Conflicts or invalid runs remain in the result without being submitted to commit. A legal archive with at least one copy remains restorable even if another run conflicts. The service visits runs in archive order. After the first cancellation or commit failure, it stops, marks later eligible runs `not_processed`, and reports already imported runs, verified unchanged runs, remaining conflicts, and the failure. A commit with remaining conflict/invalid runs is always `partial`, even if all copy runs succeeded; it never reports the entire selected archive as imported.

After commit returns, the restore service discards every child preview ticket and removes its temporary source, including after a partial result. To retry an unprocessed run, create a fresh preview. Cancellation and run failures use the importer's source/target fingerprint checks and rollback path. A target change detected after preview is reported on that run and is not overwritten.

## Archive validation and bounds

All members are validated before a temporary directory is created. Validation checks ZIP structure, exact allowlisted member inventory, strict JSON keys and duplicate JSON-key rejection, archive/manifest versions, repository identities, file sizes, SHA-256 digests, and the existing strict curated validators for each run. No member is written before all archive payloads have passed those checks.

The reader uses the limits declared by the R3-06 implementation, not values supplied by the archive:

| Limit | Maximum |
| --- | ---: |
| Compressed archive bytes | 66 MiB |
| Runs | 32 |
| Curated payload files | 128 |
| One member's uncompressed bytes | 16 MiB |
| Total curated payload bytes | 64 MiB |
| Root manifest bytes | 1 MiB |
| Per-member and aggregate compression ratio | 100:1 |

The manifest is additional to `payload_file_count` and `payload_total_uncompressed_bytes`. Only `summary.json`, `metrics.jsonl`, `health.json`, and an optional `health-calibrated.json` are allowed for each run. The optional calibrated artifact stays absent when it was absent in the source; restore never fabricates it.

Unsafe entries include absolute, drive, UNC, parent-traversal, backslash, ADS, NUL/control, trailing-dot/space, Windows device-name, and unsupported-depth paths; exact, case-folded, or Windows-normalized collisions; directories; encrypted members; symlinks, reparse points, and other special files; unknown members or compression methods; ZIP comments and unsupported extra attributes. `extractall` is not used.

## Temporary source and lifecycle

After complete in-memory validation, the service creates a unique `TemporaryDirectory` under the operating system temp root. It verifies that the root is a plain directory outside the target workspace, then writes only the validated allowlisted paths with exclusive file creation (`xb`). The temporary root and its source files are owned by the service and the pending preview; callers receive no filesystem path.

The strict importer reads the staged source and captures source and target fingerprints in its preview. At commit it rechecks those fingerprints, workspace safety, and workspace-idle conditions before writing. It remains the only component that writes into `data/curated/` or updates its import state. Archive parsing and restore validation make no network requests and do not inspect or import environment files, raw/processed data, credentials, session values, tasks, old packages, or unrelated configuration.

The default preview lifetime is 15 minutes. Expired tickets and temporary sources are removed when a later successful preview is registered, when commit is called, when that preview is discarded, or when `close()` runs; there is no background cleanup thread. A caller that abandons a preview should call `discard`, and the application should close the service during shutdown. Temporary files are deleted as part of cleanup; this is ordinary filesystem deletion, not a secure-wipe guarantee. If cleanup fails, the service returns the fixed `cleanup_failed` limitation (`cleanup_error` after a commit) and keeps an internal cleanup handle for a later `close()` retry. It never removes or rewrites target data to work around a temp cleanup failure.

## Current boundaries

This module supplies byte validation, preview, and safe local restore through the strict importer. It does not select or save a user archive, expose a browser upload route, publish an arbitrary-path API, manage workspace switching or task-busy UI gating, or register a remote instance. The later R3-08 integration owns those authorized entry points and must pass only bytes and the current fixed workspace to this service.
