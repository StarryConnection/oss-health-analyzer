# Curated backup archive format

R3-06 produces offline ZIP archives for selected, already validated curated runs. The generator reads only the selected run identities inside the current workspace's `data/curated/` root. It returns immutable archive bytes and a detached, immutable copy of the archive manifest; it does not write a file, accept an output path, access the network, or restore an archive.

## Source selection and validation

The caller supplies the current workspace root and run identity records from the existing curated readers. A v1 record has `repo` and `source_run_id` (the v1 reader does not include `schema_version`). A v2 record has `schema_version: 2`, `repository_identity`, `repo`, and `source_run_id`. The generator derives the path from those identities:

```text
v1: data/curated/<owner>__<repo>/<source_run_id>/
v2: data/curated/<repository_identity.repository_id>/<source_run_id>/
```

It rechecks workspace storage paths, selected run directories, and every selected artifact. It validates v1 and v2 summaries, metrics, source coverage, and baseline/calibrated health documents through the existing `curated_import` strict validators. A present `contributor-structure.json` is also validated against its independent extension version, exact field allowlist, selected run identity, source reference and metric months before any archive is published. The archive is returned only if every selected artifact passes validation and remains unchanged through the final source check.

The current strict importer requires `summary.json`, `metrics.jsonl`, and `health.json`; `health-calibrated.json` is optional and remains optional in this format. The R3 plan's phrase “four required curated files” does not match that implemented contract: existing import tests confirm a missing calibrated result is a legal baseline-only run. Archives preserve this absence instead of manufacturing a file or rejecting the valid run.

`contributor-structure.json` is an additional optional filename. New archives containing it use archive `schema_version: 2`; archives containing only the original core/model files retain archive version 1. This archive version is distinct from each run's curated version and the extension's own `schema_version: 1`. Readers support both archive versions, including valid version-1 archives containing extensions produced before this format correction. Unknown archive versions return `unsupported_archive_version` before staging or target writes; preview metadata reports the actual input archive version.

`health-candidate-v1.json` is a third optional filename. Any new archive containing it uses archive version 3, including mixed candidate/contributor selections. Version-3 payloads must contain at least one candidate; candidate payloads are rejected under versions 1/2. Each candidate is strictly rebuilt from the complete run metrics and embedded parameters before publication/restoration. Versions 1/2 and their valid historical extension compatibility remain unchanged. Older readers reject version 3 as unsupported rather than silently dropping candidate results.

Only the three required filenames and three known optional filenames are read or included. Unselected runs, other filenames in a selected run (including the separately scoped offline `health-baseline-v2.json`), raw and processed data, configuration, environment files, runtime jobs, import state, old packages, and other workspace contents are outside the read set. A known extension with an unknown version or invalid payload is rejected, rather than omitted. Older binaries cannot restore archive version 2; they may report their historical generic invalid-manifest error. Direct-directory import by an older binary may still import only the core files, so use the versioned archive workflow when preservation of extensions is required. Selected v2 identity data may include private repository path and visibility information; the caller must treat the resulting archive as private local user data. Credentials and session values are not added to the manifest or read as inputs.

## ZIP members

The ZIP contains one root `manifest.json` and the actual curated files for each selected run. Curated members use forward-slash relative names:

```text
<repository-directory>/<source_run_id>/summary.json
<repository-directory>/<source_run_id>/metrics.jsonl
<repository-directory>/<source_run_id>/health.json
<repository-directory>/<source_run_id>/health-calibrated.json  # only when present
<repository-directory>/<source_run_id>/contributor-structure.json  # only when present
<repository-directory>/<source_run_id>/health-candidate-v1.json  # only when present; archive version 3
```

No explicit directory entries are written. V1 repository directories use the existing `owner__repo` layout; v2 directories use the canonical hashed `repository_id`.

Repository and run path components reject Windows device names and trailing dots or spaces. The whole selected set is checked for case-insensitive archive-path collisions before any source file is read, so `Run` and `run` cannot produce ambiguous Windows restoration targets.

The manifest has this versioned shape:

```json
{
  "archive_format": "project-health-curated-backup",
  "schema_version": 1,
  "generated_at": "2026-10-12T08:00:00Z",
  "run_count": 1,
  "payload_file_count": 4,
  "payload_total_uncompressed_bytes": 12345,
  "limits": {
    "max_runs": 32,
    "max_payload_files": 128,
    "max_file_bytes": 16777216,
    "max_total_uncompressed_bytes": 67108864,
    "max_manifest_bytes": 1048576,
    "max_archive_bytes": 69206016,
    "max_compression_ratio": 100
  },
  "runs": [
    {
      "schema_version": 2,
      "repo": "group/project",
      "source_run_id": "run-123",
      "repository_identity": {
        "platform": "gitlab",
        "instance_url": "https://gitlab.example.test",
        "remote_id": "123",
        "path": "group/project",
        "visibility": "private",
        "repository_id": "gitlab-<64 lowercase hexadecimal characters>"
      },
      "files": [
        {
          "path": "gitlab-<hash>/run-123/summary.json",
          "size_bytes": 4567,
          "sha256": "<64 lowercase hexadecimal characters>"
        }
      ]
    }
  ]
}
```

V1 run records omit `repository_identity` and use their existing `repo` and run identity. `payload_file_count` and `payload_total_uncompressed_bytes` count curated payload members, excluding `manifest.json`. File records cover every included curated member and contain its exact uncompressed byte length and SHA-256 digest. The manifest records no workspace root, source absolute path, PAT, session, job, configuration, or user-supplied metadata.

The root manifest filename is reserved. It is not listed in its own `runs[].files` array because a self-hash would be circular.

## Fixed generation limits

| Limit | Value | Basis |
| --- | ---: | --- |
| Runs | 32 | Bounded selection and manifest size |
| Curated payload files | 128 | Fixed aggregate ceiling, even when a run has all six allowed files |
| One curated file | 16 MiB | Matches the current strict importer limit |
| Total curated uncompressed payload | 64 MiB | Fixed aggregate in-memory bound; optional files do not increase it |
| Manifest | 1 MiB | Bounds identity and file inventory data |
| Final ZIP bytes | 66 MiB | Allows ZIP headers/deflate overhead over the payload and bounded manifest |
| Member and aggregate compression ratio | 100:1 | Shared archive-reader safety ceiling for R3-07 |

The current import tests' synthetic curated source is only a small fraction of these limits (the Plan61 synthetic import evidence recorded eight curated files at about 15 KiB); the existing 16 MiB per-file reader cap is the limiting legal-artifact evidence. Generation never reads or measures a user's real curated store to choose defaults.

ZIP members are deflated when their measured raw-deflate ratio stays within 100:1; an unusually compressible but otherwise valid member is stored instead. The finished archive is reopened and checked for exact member names, CRCs, lengths, ratio limits, and byte-for-byte payload equality before it can be returned. Future validation/restoration must enforce the same hard limits itself and must not trust the manifest's copy of the limits.

Any invalid selection, duplicate identity, missing required file, unsafe link/reparse point, schema failure, size excess, ZIP error, or source mutation aborts the whole operation. The generator does not return a partial archive or write a temporary destination.

## Current scope

This version defines archive generation only. Archive import, preview, recovery, CLI, HTTP, desktop chooser/save bridge, and restoration are handled by later R3 items. A user who saves an archive remains responsible for local storage and protection of any private repository identity it contains.
