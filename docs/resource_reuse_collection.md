# Collector resource reuse

R3-02 adds explicit, per-resource reuse to the GitHub, Gitee, and GitLab
collectors. It does not search the raw-data tree for a likely match. A caller
must pass one selected source run with the keyword-only
`reuse_source_run: Path | None` argument:

- `RepositoryCollector.collect(request, reuse_source_run=...)` for GitHub.
- `collect_platform_repository(config, platform=..., instance_url=..., repo=..., token=..., reuse_source_run=...)` for Gitee and GitLab.

The caller still starts a new run. Before considering any source file, each
collector makes its normal authenticated repository metadata request and
validates the stable remote repository identity. Failure of that request
fails the new collection; it does not count as authorization to reuse. GitHub
reuse is enabled only for the official `https://api.github.com` API and binds
identity to the corresponding `https://github.com` website instance. A custom
GitHub API URL remains usable for ordinary collection, but its website
identity is not assumed and it cannot produce or consume reuse proof.

## Per-resource decision

Each resource is considered separately. The saved request descriptor binds
platform, canonical instance, stable remote and repository IDs, analysis
window, effective Gitee/GitLab default branch, API root, page size, page
budget, raw format, and the collector's fixed endpoint and filtering rules.
Mutable repository path and visibility may change, but the source's full
identity must still agree with its own manifest and allowlisted repository
metadata. Credentials are neither recorded nor hashed.

A resource is copied only when the selected finalized source run has a
complete resource status and a matching frozen `resource_reuse` proof. The
collector validates the source manifest and JSONL digest/count, checks that
the run and resource files are regular, contained files without symlink,
reparse-point, or hard-link aliases, rechecks source identity and digest while
copying, then verifies the new file before retaining it. Copies go into the
new run and preserve the source `snapshot_at`; `reused_at` is recorded
separately. The old run is not changed by collector code. A resource without
valid proof, or whose request parameters differ, is fetched again from page
one. Multi-state Gitee resources retain their shared `max_pages` budget.
Cancellation while inspecting or copying aborts the new run and removes its
temporary partial file.
If the current collector parameters cannot be represented by the frozen
descriptor, the collector records a fixed refusal reason and proceeds with
ordinary collection without creating reuse proof.

New manifests retain their existing platform-specific top-level schema and
add two bounded-purpose extensions:

- `resource_reuse` contains the frozen request and digest proof for each
  complete raw resource, including resources newly collected in this run.
- `resource_provenance.resources[resource]` records `source="collected"` or
  `source="reused"`. Reused entries include `source_run_id`,
  `source_repository_identity`, `source_snapshot_at`, `reused_at`, `source_sha256`, and
  `parameter_fingerprint`. Resources that had to be recollected after a
  rejected reuse may include a fixed `reason_code`.

Raw JSONL rows remain the original API objects. The collector does not embed a
source run ID into rows copied from another run; downstream code derives the
current run identity from the new run directory. `resources[...].snapshot_at`
continues to identify the snapshot that produced the records, not the reuse
operation.

The platform collector does not attempt reuse for a resource that the current
repository metadata says is unavailable. A repository with no default branch
continues through its existing explicit-empty or incomplete behavior. Old
manifests without proof, partial/unavailable/failed resources, and invalid
source paths are never upgraded from apparent success alone.

## Validation boundary

Automated tests use synthetic GitHub, Gitee, and GitLab metadata and page
responses. They cover complete and partial runs, parameter mismatch, missing
proof, non-complete statuses, metadata permission failures, current-run
identity, custom GitHub API refusal, authenticated metadata transport,
hard-link/path rejection, cancellation, and copy-time source changes. No
project repository is contacted by these tests. The official GitHub metadata
shape used for the GitHub remote-ID bridge is documented by GitHub's
[Get a repository REST endpoint](https://docs.github.com/en/rest/repos/repos?apiVersion=2022-11-28#get-a-repository).
