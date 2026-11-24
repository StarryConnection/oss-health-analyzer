"""Collect GitHub repository activity into local JSONL files."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any
from urllib.parse import parse_qsl, quote, urlsplit

from project_health.commit_time import COMMITTED_TIME, GITHUB_COMMITTED_TIME_FIELD, github_committer_timestamp, github_timestamp

from .github_client import GitHubApiError, GitHubClient
from .release_history import ReleaseHistoryCollector
from .issue_history import MAX_ISSUE_HISTORY_MONTHS, capture_issue_history
from .github_page_checkpoint import (
    GitHubPageCheckpointV4, PAGE_RESUME_COPY_MARKER, PageCheckpointError, PUBLIC_PAGE_ENDPOINTS,
)
from .github_commit_page_rebuild import (
    build_public_page_request,
    iter_rebuilt_resource_lines,
    public_page_crosses_window,
)
from .platform_collector import (
    _ResourceReuseCancelled,
    _ReuseSourceChanged, _read_small_file, _safe_existing_child, _unique_manifest_object,
    _load_reuse_source,
    _measure_written_resource,
    _try_reuse_resource,
)
from .resource_reuse import (
    ResourceReuseContractError,
    build_request_descriptor,
    build_resource_proof,
    build_resource_reuse_contract,
)
from .sanitization import sanitize_error_message
from .storage import RunStorage


_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_RESOURCE_FILES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}


@dataclass(frozen=True)
class CollectionRequest:
    """Validated inputs for one repository collection run."""

    repo: str
    since: date
    until: date
    output_dir: Path = Path("data/raw")
    per_page: int = 100
    max_pages: int = 100

    def __post_init__(self) -> None:
        if not _REPOSITORY_PATTERN.fullmatch(self.repo):
            raise ValueError("repo must use the owner/name format")
        if self.since > self.until:
            raise ValueError("since must not be later than until")
        if not 1 <= self.per_page <= 100:
            raise ValueError("per_page must be between 1 and 100")
        if self.max_pages <= 0:
            raise ValueError("max_pages must be greater than 0")

    @classmethod
    def from_strings(
        cls,
        *,
        repo: str,
        since: str,
        until: str,
        output_dir: str | Path = "data/raw",
        per_page: int = 100,
        max_pages: int = 100,
    ) -> "CollectionRequest":
        try:
            since_date = date.fromisoformat(since)
            until_date = date.fromisoformat(until)
        except ValueError as exc:
            raise ValueError("since and until must use YYYY-MM-DD") from exc

        return cls(
            repo=repo,
            since=since_date,
            until=until_date,
            output_dir=Path(output_dir),
            per_page=per_page,
            max_pages=max_pages,
        )

    @property
    def owner(self) -> str:
        return self.repo.split("/", maxsplit=1)[0]

    @property
    def repository_name(self) -> str:
        return self.repo.split("/", maxsplit=1)[1]

    @property
    def window_start(self) -> datetime:
        return datetime.combine(self.since, time.min, tzinfo=timezone.utc)

    @property
    def window_end(self) -> datetime:
        return datetime.combine(self.until + timedelta(days=1), time.min, tzinfo=timezone.utc)


class RepositoryCollector:
    """Collect all supported GitHub activity resources serially."""

    def __init__(self, client: GitHubClient) -> None:
        self.client = client
        self.last_run_dir: Path | None = None

    def collect(
        self,
        request: CollectionRequest,
        *,
        reuse_source_run: Path | None = None,
        cancel_requested: Callable[[], bool] | None = None,
        public_commit_pages: bool = False,
        resume_commit_run: Path | None = None,
        page_resume_v2: bool = False,
        run_created: Callable[[Path], None] | None = None,
        issue_history: bool = False,
        pr_merge_history: bool = False,
    ) -> Path:
        if type(issue_history) is not bool or (issue_history and public_commit_pages):
            raise ValueError("Issue history requires explicit ordinary GitHub collection")
        if type(pr_merge_history) is not bool or (pr_merge_history and public_commit_pages):
            raise ValueError("PR merge history requires explicit ordinary GitHub collection")
        if page_resume_v2 and not public_commit_pages:
            raise ValueError("v2 requires explicit public page mode")
        if resume_commit_run is not None and not public_commit_pages:
            raise ValueError("commit resume requires explicit public page mode")
        if public_commit_pages and (self.client.base_url != "https://api.github.com" or getattr(self.client, "token", None)):
            raise ValueError("page resume requires anonymous GitHub access")
        self.last_run_dir = None
        storage = RunStorage.create(request.output_dir, request.owner, request.repository_name)
        self.last_run_dir = storage.run_dir
        started_at = _format_timestamp(datetime.now(timezone.utc))
        manifest: dict[str, Any] = {
            "status": "running",
            "repo": request.repo,
            "since": request.since.isoformat(),
            "until": request.until.isoformat(),
            "window": {
                "start": _format_timestamp(request.window_start),
                "end_exclusive": _format_timestamp(request.window_end),
            },
            "api_url": self.client.base_url,
            "started_at": started_at,
            "resource_provenance": {"schema_version": 2 if page_resume_v2 else 1, "resources": {}},
            "resources": {},
        }
        storage.write_manifest(manifest)

        try:
            copy_marker = None
            if page_resume_v2 and resume_commit_run is not None:
                # A retry cannot be used as a source until all inherited
                # resources are present, including those processed later.
                copy_marker = storage.run_dir / PAGE_RESUME_COPY_MARKER
                with copy_marker.open("x", encoding="ascii") as handle:
                    handle.write("copy in progress\n")
            if run_created is not None:
                run_created(storage.run_dir)
            if cancel_requested is not None and cancel_requested():
                raise GitHubApiError("GitHub collection cancelled")
            repository_detail = self.client.get_json(
                f"/repos/{quote(request.owner, safe='')}/{quote(request.repository_name, safe='')}"
            )
            release_exhaust = not public_commit_pages
            request_descriptor, descriptor_error = self._reuse_descriptor(
                request, repository_detail, release_exhaust=release_exhaust,
            )
            committed_time = (not public_commit_pages and request_descriptor is not None
                              and repository_detail.get("private") is False)
            if committed_time:
                request_descriptor["commit_time_basis"] = COMMITTED_TIME
                manifest["commit_time_basis"] = COMMITTED_TIME
                manifest["repository_detail"] = {"id": request_descriptor["repository_identity"]["remote_id"], "full_name": repository_detail["full_name"], "private": False}
                created_at = repository_detail.get("created_at")
                if github_timestamp(created_at) is not None:
                    manifest["repository_detail"]["created_at"] = created_at
            calendar_evidence = committed_time and "created_at" in manifest["repository_detail"]
            page_checkpoints = {}
            page_basis = None
            if public_commit_pages:
                if request_descriptor is None or repository_detail.get("private") is not False:
                    raise GitHubApiError("page resume requires a verified public repository")
                manifest["repository_detail"] = {"id": repository_detail["id"], "full_name": repository_detail["full_name"], "private": False}
                if page_resume_v2:
                    page_basis = (COMMITTED_TIME if resume_commit_run is None
                                  else self._resume_page_basis(Path(resume_commit_run)))
                    if page_basis == COMMITTED_TIME:
                        manifest["commit_time_basis"] = COMMITTED_TIME
                    manifest.update(schema_version=2, repository_identity=request_descriptor["repository_identity"])
                    manifest["resources"]["repository"] = {"path": None, "requests": 1, "pages": 1, "fetched": 1, "written": 0, "skipped": 0, "status": "complete", "end_reached": True, "time_field": None, "snapshot_at": started_at}
                manifest["collection_parameters"] = {"per_page": request.per_page, "max_pages": request.max_pages}
                storage.write_manifest(manifest)
                page_checkpoints = self._prepare_public_checkpoints(
                    request, repository_detail, storage.run_dir, resume_commit_run,
                    tuple(_RESOURCE_FILES) if page_resume_v2 else ("commits",),
                    commit_time_basis=page_basis,
                )
                if copy_marker is not None:
                    copy_marker.unlink()
            reuse_source = None
            if request_descriptor is not None:
                try:
                    reuse_source = _load_reuse_source(reuse_source_run, cancel_requested)
                except _ResourceReuseCancelled as exc:
                    raise GitHubApiError("GitHub collection cancelled") from exc

            resource_proofs: dict[str, dict[str, Any]] = {}
            for resource, filename in _RESOURCE_FILES.items():
                if cancel_requested is not None and cancel_requested():
                    raise GitHubApiError("GitHub collection cancelled")
                stats: dict[str, Any] = {
                    "path": filename,
                    "requests": 0,
                    "fetched": 0,
                    "written": 0,
                    "skipped": 0,
                    "snapshot_at": _format_timestamp(datetime.now(timezone.utc)),
                }

                if (committed_time or page_basis == COMMITTED_TIME) and resource == "commits":
                    stats["time_field"] = GITHUB_COMMITTED_TIME_FIELD
                if calendar_evidence and resource != "contributors":
                    stats["undated_skipped"] = 0

                reuse_decision: dict[str, Any] = {
                    "eligible": False,
                    "reason_code": descriptor_error or "source_contract_missing",
                }
                if request_descriptor is not None and reuse_source_run is not None and not page_resume_v2 and not (public_commit_pages and resource == "commits"):
                    try:
                        reuse_decision = _try_reuse_resource(
                            reuse_source,
                            resource=resource,
                            filename=filename,
                            target_request=request_descriptor,
                            target_run_dir=storage.run_dir,
                            current_access="confirmed",
                            cancel_requested=cancel_requested,
                        )
                    except _ResourceReuseCancelled as exc:
                        raise GitHubApiError("GitHub collection cancelled") from exc
                manifest["resource_provenance"]["resources"][resource] = {
                    "source": "collected",
                    **(
                        {"reason_code": reuse_decision["reason_code"]}
                        if reuse_source_run is not None or descriptor_error is not None
                        else {}
                    ),
                }

                if reuse_decision["eligible"]:
                    reuse_record = reuse_decision["reuse_record"]
                    source_stats = reuse_decision["source_stats"]
                    copied_file = reuse_decision["copied_file"]
                    stats.update(
                        requests=source_stats["requests"],
                        fetched=source_stats["fetched"],
                        written=source_stats["written"],
                        skipped=source_stats["skipped"],
                        status="success",
                        snapshot_at=reuse_record["source_snapshot_at"],
                    )
                    if "undated_skipped" in stats:
                        # A legacy resource with skips has no record of why they were excluded.
                        default_undated = 0 if source_stats["skipped"] == 0 else None
                        undated = source_stats.get("undated_skipped", default_undated)
                        if type(undated) is int and 0 <= undated <= stats["skipped"]:
                            stats["undated_skipped"] = undated
                        else:
                            del stats["undated_skipped"]
                    manifest["resources"][resource] = _public_stats(stats)
                    manifest["resource_provenance"]["resources"][resource] = {
                        "source": "reused",
                        "source_run_id": reuse_record["source_run_id"],
                        "source_repository_identity": reuse_record["source_repository_identity"],
                        "source_snapshot_at": reuse_record["source_snapshot_at"],
                        "reused_at": reuse_record["reused_at"],
                        "source_sha256": reuse_record["source_sha256"],
                        "parameter_fingerprint": reuse_record["parameter_fingerprint"],
                    }
                    resource_proofs[resource] = build_resource_proof(
                        request_descriptor,
                        resource,
                        sha256=copied_file["sha256"],
                        byte_count=copied_file["byte_count"],
                        record_count=copied_file["record_count"],
                        snapshot_at=reuse_record["source_snapshot_at"],
                    )
                    manifest["resource_reuse"] = build_resource_reuse_contract(
                        request_descriptor, resource_proofs
                    )
                    storage.write_manifest(manifest)
                    continue

                def on_page(page_count: int, *, current_stats: dict[str, Any] = stats) -> None:
                    current_stats["requests"] = page_count
                    if cancel_requested is not None and cancel_requested():
                        raise GitHubApiError("GitHub collection cancelled")

                history = (ReleaseHistoryCollector("github", stats["snapshot_at"])
                           if resource == "releases" and release_exhaust and request_descriptor is not None else None)
                try:
                    if resource in page_checkpoints:
                        descriptor, checkpoint, source_name = page_checkpoints[resource]
                        evidence = self._collect_public_pages(
                            request, descriptor, checkpoint, source_name, cancel_requested,
                            storage=storage, filename=filename,
                        )
                        stats.update(requests=evidence["page_count"], fetched=evidence["fetched"],
                                     written=evidence["written"], skipped=evidence["fetched"] - evidence["written"])
                        manifest["resource_provenance"]["resources"][resource] = evidence["provenance"]
                    else:
                        # The public Issues and Pulls requests specify creation
                        # order. Use that boundary only after checking whole pages.
                        check_creation_order = committed_time and resource in {"issues", "pull_requests"}
                        raw_records = self._records_for(
                            resource, request, on_page, check_creation_order=check_creation_order,
                        )
                        if history is not None:
                            raw_records = _observe_releases(raw_records, history)
                        filtered_records = self._filter_records(
                            resource, raw_records, request, stats, release_exhaust=release_exhaust,
                            committed_time=committed_time, check_creation_order=check_creation_order,
                        )
                        stats["written"] = storage.write_jsonl(filename, filtered_records)
                except Exception:
                    stats["written"] = stats.get("accepted", 0)
                    stats["status"] = "failed"
                    manifest["resources"][resource] = _public_stats(stats)
                    raise

                stats["status"] = "success"
                if page_resume_v2:
                    stats.update(status="incomplete", pages=stats["requests"], end_reached=False, reason="pagination_drift_unknown")
                manifest["resources"][resource] = _public_stats(stats)
                if request_descriptor is not None and not page_resume_v2 and not (public_commit_pages and resource == "commits"):
                    file_evidence = _measure_written_resource(storage.run_dir / filename)
                    if history is not None:
                        history_block = history.finish(
                            repo=request.repo, run_id=storage.run_dir.name, identity=None,
                            pages=stats["requests"], releases_sha256=file_evidence["sha256"],
                        )
                        if history_block is not None:
                            manifest["release_history"] = history_block
                    resource_proofs[resource] = build_resource_proof(
                        request_descriptor,
                        resource,
                        sha256=file_evidence["sha256"],
                        byte_count=file_evidence["byte_count"],
                        record_count=file_evidence["record_count"],
                        snapshot_at=stats["snapshot_at"],
                    )
                    manifest["resource_reuse"] = build_resource_reuse_contract(
                        request_descriptor, resource_proofs
                    )
                storage.write_manifest(manifest)

            if issue_history:
                if cancel_requested is not None and cancel_requested():
                    raise GitHubApiError("GitHub collection cancelled")
                manifest["issue_history"] = capture_issue_history(
                    self.client, repo=request.repo, run_id=storage.run_dir.name,
                    repository_detail=repository_detail if request_descriptor is not None else {},
                    supported=(not public_commit_pages and request_descriptor is not None
                               and repository_detail.get("private") is False),
                    per_page=request.per_page, max_pages=request.max_pages, cancel_requested=cancel_requested,
                    window_start=request.window_start, window_end=request.window_end,
                    capture_limit=((request.until.year - request.since.year) * 12
                                   + request.until.month - request.since.month + 1 > MAX_ISSUE_HISTORY_MONTHS),
                )
            if pr_merge_history and request_descriptor is not None:
                from .github_pr_merge_history import capture_pr_merge_history

                if cancel_requested is not None and cancel_requested():
                    raise GitHubApiError("GitHub collection cancelled")
                merges = capture_pr_merge_history(
                    self.client, repo=request.repo, run_id=storage.run_dir.name,
                    repository_detail=repository_detail,
                    window_start=request.window_start, window_end=request.window_end,
                    max_pages=request.max_pages, cancel_requested=cancel_requested,
                )
                if merges is not None:
                    manifest["pr_merge_history"] = merges
            manifest["completed_at"] = _format_timestamp(datetime.now(timezone.utc))
            if page_resume_v2:
                manifest["status"] = "partial_failure"
            if public_commit_pages:
                # Publish success only after the same validator used by the
                # normalizer verifies every page and the exact output bytes.
                from project_health.analytics.resource_provenance import verified_resource_page_snapshots
                with verified_resource_page_snapshots(
                    manifest, storage.run_dir, source_run_id=storage.run_dir.name
                ) as (_, verified):
                    if set(verified) != set(page_checkpoints):
                        raise GitHubApiError("page provenance validation failed")
            manifest["status"] = "partial_failure" if page_resume_v2 else "page_resume_pending_provenance" if public_commit_pages else "success"
            storage.write_manifest(manifest)
            return storage.run_dir
        except Exception as exc:
            manifest["status"] = "failed"
            manifest["completed_at"] = _format_timestamp(datetime.now(timezone.utc))
            manifest["error"] = {
                "type": type(exc).__name__,
                "message": sanitize_error_message(
                    str(exc),
                    secrets=(getattr(self.client, "token", None),),
                    paths=(
                        str(request.output_dir),
                        str(request.output_dir.resolve()),
                        str(Path.cwd()),
                        str(Path.cwd().resolve()),
                    ),
                ),
            }
            storage.write_manifest(manifest)
            raise

    @staticmethod
    def _resume_page_basis(source: Path) -> str | None:
        path = source / "manifest.json"
        try:
            try:
                path.lstat()
            except FileNotFoundError:
                return None
            path = _safe_existing_child(source, "manifest.json")
            data = _read_small_file(path, 16 * 1024 * 1024, None)
            document = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_manifest_object)
            if not isinstance(document, dict):
                raise ValueError("invalid manifest")
            if "commit_time_basis" not in document:
                return None
            if document["commit_time_basis"] != COMMITTED_TIME:
                raise ValueError("unsupported commit time basis")
            return COMMITTED_TIME
        except (OSError, ValueError, RecursionError, _ReuseSourceChanged) as exc:
            raise PageCheckpointError("invalid source commit time basis") from exc

    @staticmethod
    def _prepare_public_checkpoints(
        request: CollectionRequest,
        metadata: Mapping[str, Any],
        run_dir: Path,
        source: Path | None,
        resources: tuple[str, ...],
        *, commit_time_basis: str | None = None,
    ) -> dict[str, tuple[dict[str, Any], GitHubPageCheckpointV4, str | None]]:
        if source is not None:
            source = Path(source)
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", source.name) or ".." in source.name:
                raise PageCheckpointError("invalid source run identity")
            marker = source / PAGE_RESUME_COPY_MARKER
            if marker.exists() or marker.is_symlink():
                raise PageCheckpointError("source checkpoint copy is incomplete")
        checkpoints = {}
        reached_unfinished_resource = False
        for resource in resources:
            descriptor = build_public_page_request(
                resource, repo_id=metadata["id"], repo=metadata["full_name"],
                window_start=request.window_start, window_end=request.window_end,
                per_page=request.per_page, max_pages=request.max_pages,
                commit_time_basis=commit_time_basis if resource == "commits" else None,
            )
            encoded = json.dumps(descriptor, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
            kwargs = {
                "resource": resource,
                "identity": hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
                "initial_url": descriptor["initial_url"],
                "repository_id": descriptor["repository_id"],
            }
            target = GitHubPageCheckpointV4(run_dir, **kwargs)
            source_name = None
            if source is not None:
                old = GitHubPageCheckpointV4(source, **kwargs)
                saved, pages = old.read_pages()
                if saved["pages"]:
                    terminal_states = {"ready", "exhausted"}
                    if resource in {"issues", "pull_requests"}:
                        terminal_states.add("window_boundary")
                    if (reached_unfinished_resource or saved["termination"] not in terminal_states
                            or len(saved["pages"]) > request.max_pages):
                        raise PageCheckpointError("incomplete or unsafe source checkpoint")
                    old.copy_to(target)
                    source_name = source.name
                elif resource == "commits":
                    raise PageCheckpointError("source has no committed pages")
                else:
                    for _ in pages:
                        pass
                reached_unfinished_resource = not saved["pages"] or saved["termination"] == "ready"
            checkpoints[resource] = (descriptor, target, source_name)
        return checkpoints

    def _collect_public_pages(
        self, request: CollectionRequest, descriptor: Mapping[str, Any], target: GitHubPageCheckpointV4,
        source_name: str | None, cancel_requested: Callable[[], bool] | None, *,
        storage: RunStorage, filename: str,
    ) -> dict[str, Any]:
        resource = target.resource
        origin = hashlib.sha256(("github-page-origin-v1\n" + target.identity + "\n" + target.run_dir.name).encode()).hexdigest()
        with target.append_session() as state:
            if state["termination"] == "ready":
                initial = urlsplit(target.initial_url)
                endpoint = PUBLIC_PAGE_ENDPOINTS[resource]
                repository_id = descriptor["repository_id"]
                iterator = iter(self.client.stream_pages(
                    initial.path, params=dict(parse_qsl(initial.query)), max_pages=request.max_pages,
                    resume_url=state["next_url"], pagination_alias=f"/repositories/{repository_id}/{endpoint}",
                ))
                prior = state["stats"]
                while True:
                    if cancel_requested is not None and cancel_requested():
                        raise GitHubApiError("GitHub collection cancelled")
                    try:
                        page = next(iterator)
                    except StopIteration:
                        break
                    count = len(page["records"])
                    page_stats = {"requests": prior["requests"] + 1, "fetched": prior["fetched"] + count,
                                  "consumed": prior["consumed"] + count, "written": prior["written"] + count,
                                  "skipped": prior["skipped"]}
                    stop = page["next_url"] is not None and public_page_crosses_window(
                        resource, page["records"], window_start=request.window_start, window_end=request.window_end,
                    )
                    target.commit_page(
                        url=page["url"], records=page["records"], next_url=page["next_url"],
                        stats=page_stats, first_observed_at=_format_timestamp(datetime.now(timezone.utc)),
                        origin_run_id=origin, termination="window_boundary" if stop else "complete",
                    )
                    prior = page_stats
                    if stop:
                        break

        index_before = target._read_file(target.filename)
        state, pages = target.read_pages()
        observations: dict[str, str] = {}
        origins: dict[str, None] = {}
        digest = hashlib.sha256()

        def observed_pages() -> Iterator[dict[str, Any]]:
            for page in pages:
                if cancel_requested is not None and cancel_requested():
                    raise GitHubApiError("GitHub collection cancelled")
                observations.setdefault("first", page["first_observed_at"])
                observations["last"] = page["first_observed_at"]
                origins[page["origin_run_id"]] = None
                yield page

        def encoded_lines() -> Iterator[bytes]:
            for line in iter_rebuilt_resource_lines(
                state, window_start=request.window_start, window_end=request.window_end,
                commit_time_basis=descriptor.get("commit_time_basis"), pages=observed_pages(),
            ):
                digest.update(line)
                yield line
            if target._read_file(target.filename) != index_before:
                raise PageCheckpointError("checkpoint index changed before output publication")

        written = storage.write_jsonl_lines(filename, encoded_lines())
        count = len(state["pages"])
        provenance = {"source": "page_resumed", "schema_version": 1, "request": descriptor,
                      "request_sha256": target.identity,
                      "checkpoint_index_sha256": hashlib.sha256(index_before).hexdigest(),
                      "output_sha256": digest.hexdigest(), "page_count": count,
                      "first_observed_at": observations["first"], "last_observed_at": observations["last"],
                      "origin_run_ids": list(origins),
                      "source_run_id": source_name, "limitation": "pagination_drift_unknown"}
        return {"page_count": count, "fetched": state["stats"]["fetched"], "written": written, "provenance": provenance}

    def _reuse_descriptor(
        self,
        request: CollectionRequest,
        repository_detail: object,
        *, release_exhaust: bool = True,
    ) -> tuple[dict[str, Any] | None, str | None]:
        if not isinstance(repository_detail, Mapping):
            raise GitHubApiError("GitHub repository metadata response is invalid")
        remote_id = repository_detail.get("id")
        if isinstance(remote_id, bool) or not isinstance(remote_id, (str, int)):
            raise GitHubApiError("GitHub repository metadata has no stable numeric id")
        remote_id_text = str(remote_id)
        if not remote_id_text.isdigit() or int(remote_id_text) <= 0:
            raise GitHubApiError("GitHub repository metadata has no stable numeric id")
        full_name = repository_detail.get("full_name")
        if not isinstance(full_name, str):
            raise GitHubApiError("GitHub repository metadata has no canonical path")
        from project_health.platforms import normalize_platform_repository, repository_identity

        try:
            canonical_path = normalize_platform_repository(full_name, "github", "https://github.com")
        except (TypeError, ValueError) as exc:
            return None, "repository_path_unverified"
        if canonical_path.casefold() != request.repo.casefold():
            return None, "repository_path_unverified"
        if self.client.base_url != "https://api.github.com":
            return None, "repository_instance_unverified"
        private = repository_detail.get("private")
        visibility = "private" if private is True else "public" if private is False else "unknown"
        try:
            identity = repository_identity(
                "github", "https://github.com", remote_id_text, request.repo, visibility
            )
            descriptor = build_request_descriptor(
                platform="github",
                instance_url="https://github.com",
                repository_identity=identity,
                since=request.since,
                until=request.until,
                branch=None,
                api_url=self.client.base_url,
                per_page=request.per_page,
                max_pages=request.max_pages,
                format_version=1,
                **({"release_page_policy": "exhaust"} if release_exhaust else {}),
            )
        except ResourceReuseContractError as exc:
            return None, exc.reason_code
        except ValueError:
            return None, "request_parameters_invalid"
        return descriptor, None

    def _records_for(
        self,
        resource: str,
        request: CollectionRequest,
        on_page: Any,
        *,
        check_creation_order: bool = False,
    ) -> Iterator[dict[str, Any]]:
        owner = quote(request.owner, safe="")
        repo = quote(request.repository_name, safe="")
        resource_path = f"/repos/{owner}/{repo}"
        common_params: dict[str, str | int] = {"per_page": request.per_page}

        if resource == "commits":
            params = {
                **common_params,
                "since": _format_timestamp(request.window_start),
                "until": _format_timestamp(request.window_end),
            }
            path = f"{resource_path}/commits"
        elif resource == "issues":
            params = {
                **common_params,
                "since": _format_timestamp(request.window_start),
                "state": "all",
                "sort": "created",
                "direction": "asc",
            }
            path = f"{resource_path}/issues"
        elif resource == "pull_requests":
            # The pulls endpoint has no `since` filter, so page from newest to
            # oldest: pages before the window start no longer have to be fetched.
            params = {
                **common_params,
                "state": "all",
                "sort": "created",
                "direction": "desc",
            }
            path = f"{resource_path}/pulls"
        elif resource == "contributors":
            params = common_params
            path = f"{resource_path}/contributors"
        elif resource == "releases":
            params = common_params
            path = f"{resource_path}/releases"
        else:
            raise ValueError(f"unsupported resource: {resource}")

        page_options = {}
        if check_creation_order:
            page_options["stop_after_page"] = _creation_window_boundary(resource, request)
        yield from self.client.paginate(
            path, params=params, max_pages=request.max_pages, on_page=on_page, **page_options,
        )

    @staticmethod
    def _filter_records(
        resource: str,
        records: Iterator[dict[str, Any]],
        request: CollectionRequest,
        stats: dict[str, Any],
        *,
        release_exhaust: bool = False,
        committed_time: bool = False,
        check_creation_order: bool = False,
    ) -> Iterator[dict[str, Any]]:
        for record in records:
            stats["fetched"] += 1

            if resource == "contributors":
                stats["accepted"] = stats.get("accepted", 0) + 1
                yield record
                continue

            if resource == "issues" and "pull_request" in record:
                stats["skipped"] += 1
                continue

            if committed_time and resource == "commits":
                timestamp = github_committer_timestamp(record)
                if timestamp is None:
                    raise GitHubApiError("commit has no valid committer timestamp")
            else:
                timestamp_text = _record_timestamp(resource, record)
                timestamp = (github_timestamp(timestamp_text) if "undated_skipped" in stats
                             else _parse_timestamp(timestamp_text))
            if timestamp is None or not request.window_start <= timestamp < request.window_end:
                stats["skipped"] += 1
                if timestamp is None and "undated_skipped" in stats:
                    stats["undated_skipped"] += 1
                if timestamp is not None and not check_creation_order:
                    if resource == "issues":
                        # Ascending pages: everything after the window end is newer.
                        if timestamp >= request.window_end:
                            return
                    elif resource == "pull_requests" or (resource == "releases" and not release_exhaust):
                        # Descending pages: once past the window start nothing
                        # older can fall inside the window.
                        if timestamp < request.window_start:
                            return
                continue

            stats["accepted"] = stats.get("accepted", 0) + 1
            yield record


def _creation_window_boundary(
    resource: str, request: CollectionRequest,
) -> Callable[[list[dict[str, Any]]], bool]:
    """Stop at a window edge only while every observed page follows the requested order."""
    ascending = resource == "issues"
    window_edge = request.window_end if ascending else request.window_start
    last: datetime | None = None
    ordered = True

    def reached_edge(records: list[dict[str, Any]]) -> bool:
        nonlocal last, ordered
        if not ordered or not records:
            return False
        # The Issues endpoint includes PRs. They belong to the same ordered
        # page even though the writer will exclude them from Issue counts.
        for record in records:
            stamp = github_timestamp(record.get("created_at"))
            if stamp is None or (last is not None and (stamp < last if ascending else stamp > last)):
                ordered = False
                return False
            last = stamp
        return last >= window_edge if ascending else last < window_edge

    return reached_edge


def _observe_releases(records, history):
    for record in records:
        history.add(record)
        yield record


def _record_timestamp(resource: str, record: dict[str, Any]) -> str | None:
    if resource == "commits":
        commit = record.get("commit")
        if isinstance(commit, dict):
            author = commit.get("author")
            committer = commit.get("committer")
            if isinstance(author, dict) and isinstance(author.get("date"), str):
                return author["date"]
            if isinstance(committer, dict) and isinstance(committer.get("date"), str):
                return committer["date"]
    elif resource in {"issues", "pull_requests"}:
        value = record.get("created_at")
        if isinstance(value, str):
            return value
    elif resource == "releases":
        published_at = record.get("published_at")
        if isinstance(published_at, str):
            return published_at
        created_at = record.get("created_at")
        if isinstance(created_at, str):
            return created_at
    return None


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _public_stats(stats: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in stats.items() if key != "accepted"}
