"""Read-only curated fixed-basis trends; mount under authenticated control."""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr
from starlette.concurrency import run_in_threadpool

from project_health.analytics.proposal_curated_trend import CuratedObservations, read_curated_trend
from project_health.analytics.proposal_curated import COMMIT_METRICS, _METRICS
from project_health.analytics.proposal_history_basis import (
    evaluate_trend_on_history_basis, history_trend_parameters, read_history_basis,
)
from project_health.analytics.release_timing import RELEASE_TIMING_METRICS
from project_health.api import data_access
from project_health.api.context import current_project_root
from project_health.api.curated import CuratedDataError, _safe_component
from project_health.api.platform_curated import _plain_path
from project_health.api.proposal_batch import ProjectSelection, _unique_object
from project_health.application.curated_import import _contained_without_reparse
from project_health.application import proposal_trend_snapshots as snapshots


WorkspaceIdentity = Annotated[str, Query(pattern=r"^workspace-[a-f0-9]{64}$")]
WorkspaceField = Annotated[StrictStr, Field(pattern=r"^workspace-[a-f0-9]{64}$")]
_SOURCE_ERRORS = (ValueError, TypeError, OSError, RuntimeError, KeyError, OverflowError, RecursionError, CuratedDataError)


class HistoryMetric(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    metric: Annotated[StrictStr, Field(min_length=1, max_length=128)]
    reverse: StrictBool


class FrozenMetric(HistoryMetric):
    iqr_lower: float
    iqr_upper: float
    reference_min: float
    reference_max: float


class HistoryRun(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    project: ProjectSelection
    periods: Annotated[list[Annotated[StrictStr, Field(min_length=7, max_length=7)]], Field(min_length=1, max_length=24)]


HistoryRuns = Annotated[list[HistoryRun], Field(min_length=1, max_length=20)]


class HistoryBasisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    workspace_id: WorkspaceField
    baseline_id: Annotated[StrictStr, Field(min_length=1, max_length=256)]
    baseline_end: Annotated[StrictStr, Field(min_length=7, max_length=7)]
    runs: HistoryRuns
    dimensions: Annotated[dict[str, Annotated[list[HistoryMetric], Field(min_length=1, max_length=len(_METRICS))]], Field(min_length=5, max_length=5)]


class PinnedHistory(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    runs: HistoryRuns
    sha256: Annotated[StrictStr, Field(pattern=r"^[a-f0-9]{64}$")]


class FixedTrendParameters(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    workspace_id: WorkspaceField
    start_period: Annotated[StrictStr, Field(min_length=7, max_length=7)]
    end_period: Annotated[StrictStr, Field(min_length=7, max_length=7)]
    baseline_id: Annotated[StrictStr, Field(min_length=1, max_length=256)]
    baseline_end: Annotated[StrictStr, Field(min_length=7, max_length=7)]
    baseline_source: Annotated[StrictStr, Field(min_length=1, max_length=256)]
    dimensions: Annotated[dict[str, Annotated[list[FrozenMetric], Field(min_length=1, max_length=len(_METRICS))]], Field(min_length=5, max_length=5)]
    allow_imputed: StrictBool
    stable_threshold: float
    fast_decline_threshold: float
    baseline_history: PinnedHistory | None = None


class MonthlyTrendProject(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    project_id: Annotated[StrictStr, Field(min_length=1, max_length=128)]
    monthly_sources: Annotated[list[HistoryRun], Field(min_length=2, max_length=24)]


class FixedTrendRequest(FixedTrendParameters):
    project: ProjectSelection | MonthlyTrendProject


class FixedTrendCompareRequest(FixedTrendParameters):
    projects: Annotated[list[ProjectSelection], Field(min_length=2, max_length=20)]


def _selected_run(workspace_root: Path, item: ProjectSelection) -> Path:
    root = workspace_root / "data" / "curated"
    if item.schema_version == 2:
        return _plain_path(root, item.repository_id, item.run_id).absolute()
    owner, repo, run_id = (_safe_component(item.owner, "owner"), _safe_component(item.repo, "repo"),
                           _safe_component(item.run_id, "run_id"))
    path = root / f"{owner}__{repo}" / run_id
    if not _contained_without_reparse(path, root) or not path.is_dir():
        raise ValueError("invalid source")
    return path.absolute()


def _check_selected_source(item: ProjectSelection, source: dict) -> None:
    identity = source["repository_identity"]
    if source["source_run_id"] != item.run_id:
        raise ValueError("source run mismatch")
    if item.schema_version == 1:
        if identity is not None or source["repo"] != f"{item.owner}/{item.repo}":
            raise ValueError("source identity mismatch")
    elif not isinstance(identity, dict) or identity.get("repository_id") != item.repository_id:
        raise ValueError("source identity mismatch")


@dataclass(frozen=True)
class PreparedHistory:
    basis: dict
    evidence: dict
    observations: list[CuratedObservations]

    def recheck(self) -> None:
        for observation in self.observations:
            observation.recheck()


def _read_workspace_history(root: Path, selection: HistoryBasisRequest) -> PreparedHistory:
    try:
        config = selection.model_dump(exclude={"workspace_id", "runs"})
        config["runs"] = [{"path": str(_selected_run(root, item.project)), "periods": item.periods}
                          for item in selection.runs]
        basis, observations = read_history_basis(config)
        for item, observation in zip(selection.runs, observations, strict=True):
            _check_selected_source(item.project, observation.source)
    except _SOURCE_ERRORS as exc:
        raise HTTPException(status_code=400, detail="invalid or unavailable fixed historical basis") from exc
    sources = basis["sources"]
    evidence = {key: basis[key] for key in ("sha256", "commit_time_basis", "release_time_basis", "metric_evidence")}
    evidence.update(source_count=len(sources), sample_count=sum(len(source["periods"]) for source in sources),
                    recorded_by_cutoff_count=sum(source["recorded_by_cutoff"] for source in sources))
    return PreparedHistory(basis, evidence, observations)


def _prepare_pinned_history(body: FixedTrendParameters, root: Path, pinned: PinnedHistory) -> PreparedHistory:
    selection = HistoryBasisRequest(
        workspace_id=body.workspace_id, baseline_id=body.baseline_id, baseline_end=body.baseline_end,
        runs=pinned.runs, dimensions={name: [HistoryMetric(metric=item.metric, reverse=item.reverse) for item in items]
                                     for name, items in body.dimensions.items()},
    )
    history = _read_workspace_history(root, selection)
    params = history_trend_parameters(history.basis)
    if (history.evidence["sha256"] != pinned.sha256 or params["baseline_source"] != body.baseline_source
            or params["dimensions"] != body.model_dump(include={"dimensions"})["dimensions"]):
        raise HTTPException(status_code=409, detail="fixed historical basis changed")
    return history


def _evaluate_in_workspace(body: FixedTrendRequest, workspace_root: Path, *, legacy_imputation: bool = False) -> dict:
    return _read_in_workspace(body, workspace_root, legacy_imputation=legacy_imputation)[0]


def _read_in_workspace(
    body: FixedTrendRequest, workspace_root: Path, history: PreparedHistory | None = None,
    *, legacy_imputation: bool = False,
) -> tuple[dict, str | None]:
    item = body.project
    try:
        if isinstance(item, MonthlyTrendProject):
            if not item.project_id.strip():
                raise ValueError("invalid project identity")
            path = {}
            selected = {}
            directories = set()
            for group in item.monthly_sources:
                if group.project.project_id != item.project_id:
                    raise ValueError("project identity mismatch")
                directory = _selected_run(workspace_root, group.project)
                directory_key = os.path.normcase(str(directory.resolve()))
                if directory_key in directories:
                    raise ValueError("duplicate source run")
                directories.add(directory_key)
                for period in group.periods:
                    if period in path:
                        raise ValueError("duplicate source month")
                    path[period] = directory
                    selected[period] = group.project
        else:
            path = _selected_run(workspace_root, item)
        payload = body.model_dump(exclude={"workspace_id", "project", "baseline_history"})
        single_history = body.baseline_history is not None and history is None
        if single_history:
            history = _prepare_pinned_history(body, workspace_root, body.baseline_history)
        if history is None:
            result, contributor_basis = read_curated_trend(path, payload, legacy_imputation)
        else:
            result = evaluate_trend_on_history_basis(
                path, payload, history.basis, history_observations=history.observations,
                legacy_imputation=legacy_imputation,
            )
            contributor_basis = history.observations[0].contributor_commit_time_basis
            if single_history:
                history.recheck()
            result["historical_basis"] = history.evidence
        if isinstance(item, MonthlyTrendProject):
            source = result["source"]
            if source.get("mode") != "monthly_runs" or not isinstance(source.get("runs"), list):
                raise ValueError("invalid monthly source evidence")
            checked = set()
            for run in source["runs"]:
                for period in run["periods"]:
                    if period in checked or period not in selected:
                        raise ValueError("monthly source evidence mismatch")
                    _check_selected_source(selected[period], run["source"])
                    checked.add(period)
            if checked != set(selected):
                raise ValueError("monthly source evidence mismatch")
        else:
            _check_selected_source(item, result["source"])
        return {"experimental": True, "workspace_id": body.workspace_id, "project_id": item.project_id, "result": result}, contributor_basis
    except _SOURCE_ERRORS as exc:
        raise HTTPException(status_code=400, detail="invalid or unavailable fixed trend") from exc


def _evaluate_compare_in_workspace(body: FixedTrendCompareRequest, root: Path, *, legacy_imputation: bool = False) -> dict:
    projects = body.projects
    ids = [item.project_id for item in projects]
    if len(set(ids)) != len(ids):
        raise HTTPException(status_code=400, detail="invalid or unavailable fixed trend comparison")
    history = _prepare_pinned_history(body, root, body.baseline_history) if body.baseline_history is not None else None
    common = body.model_dump(exclude={"projects"})
    results = []
    identities, paths = set(), {}
    contributor_bases = set()
    for item in projects:
        single = FixedTrendRequest.model_validate({**common, "project": item.model_dump()})
        evaluated, contributor_basis = _read_in_workspace(single, root, history, legacy_imputation=legacy_imputation)
        contributor_bases.add(contributor_basis)
        source = evaluated["result"]["source"]
        identity = source["repository_identity"]
        key = ((identity["platform"], identity["instance_url"], identity["remote_id"])
               if identity else ("legacy", source["repo"].casefold()))
        path_key = source["repo"].casefold()
        kind = "v2" if identity else "legacy"
        if key in identities or (path_key in paths and paths[path_key] != kind):
            raise HTTPException(status_code=400, detail="invalid or unavailable fixed trend comparison")
        identities.add(key)
        paths[path_key] = kind
        results.append({"project_id": evaluated["project_id"], "result": evaluated["result"]})
    chosen = {metric.metric for metrics in body.dimensions.values() for metric in metrics}
    if chosen & COMMIT_METRICS:
        bases = {row["result"]["source"].get("commit_time_basis") for row in results}
        if len(bases) != 1 or not bases.issubset({"authored_with_committer_fallback", "committed_at"}):
            raise HTTPException(status_code=400, detail="invalid or unavailable fixed trend comparison")
    if "active_contributor_count" in chosen and (len(contributor_bases) != 1 or None in contributor_bases):
        raise HTTPException(status_code=400, detail="invalid or unavailable fixed trend comparison")
    if chosen & RELEASE_TIMING_METRICS:
        bases = {timing["basis"] for row in results
                 if (timing := row["result"]["source"].get("release_timing")) is not None}
        if len(bases) > 1:
            raise HTTPException(status_code=400, detail="invalid or unavailable fixed trend comparison")
    if history is not None:
        try:
            history.recheck()
        except _SOURCE_ERRORS as exc:
            raise HTTPException(status_code=409, detail="fixed historical basis changed") from exc
    return {"experimental": True, "workspace_id": body.workspace_id, "projects": results}


def _evaluate_guarded(body: FixedTrendRequest | FixedTrendCompareRequest | HistoryBasisRequest, runtime) -> dict:
    with runtime._activation_lock:
        if runtime._stopping:
            raise HTTPException(status_code=409, detail="workspace changing")
        root, bound_root = runtime.workspace_root, current_project_root()
        if root is None or bound_root is None or Path(root).resolve() != Path(bound_root).resolve():
            raise HTTPException(status_code=503, detail="workspace unavailable")
        try:
            runtime.ensure_workspace_paths_safe()
            backend = data_access.get_backend()
        except Exception as exc:
            raise HTTPException(status_code=503, detail="workspace unavailable") from exc
        if backend != "files":
            raise HTTPException(status_code=501, detail="files backend required")
        identity = "workspace-" + hashlib.sha256(("v1\n" + os.path.normcase(str(Path(root).resolve())) + "\n" + backend).encode("utf-8")).hexdigest()
        if body.workspace_id != identity:
            raise HTTPException(status_code=409, detail="workspace identity changed")
        if isinstance(body, HistoryBasisRequest):
            history = _read_workspace_history(Path(root), body)
            return {"workspace_id": identity, "basis": {**history_trend_parameters(history.basis),
                                                         "historical_basis": history.evidence}}
        if isinstance(body, FixedTrendCompareRequest):
            return _evaluate_compare_in_workspace(body, Path(root))
        return _evaluate_in_workspace(body, Path(root))


def _snapshot_guarded(runtime, workspace_id: str, operation):
    """Keep workspace selection and snapshot operations in one local critical section."""
    with runtime._activation_lock:
        if runtime._stopping:
            raise HTTPException(status_code=409, detail="workspace changing")
        root, bound_root = runtime.workspace_root, current_project_root()
        if root is None or bound_root is None or Path(root).resolve() != Path(bound_root).resolve():
            raise HTTPException(status_code=503, detail="workspace unavailable")
        try:
            runtime.ensure_workspace_paths_safe()
            backend = data_access.get_backend()
        except Exception as exc:
            raise HTTPException(status_code=503, detail="workspace unavailable") from exc
        if backend != "files":
            raise HTTPException(status_code=501, detail="files backend required")
        identity = "workspace-" + hashlib.sha256(
            ("v1\n" + os.path.normcase(str(Path(root).resolve())) + "\n" + backend).encode("utf-8")
        ).hexdigest()
        if workspace_id != identity:
            raise HTTPException(status_code=409, detail="workspace identity changed")
        with runtime.runner.store.workspace_operation_lock():
            return operation(Path(root))


def _save_trend_snapshot(body: FixedTrendRequest | FixedTrendCompareRequest, runtime) -> dict:
    from project_health.application.proposal_trend_snapshots import save_snapshot, load_snapshot

    def save(root):
        result = (_evaluate_compare_in_workspace(body, root) if isinstance(body, FixedTrendCompareRequest)
                  else _evaluate_in_workspace(body, root))
        try:
            snapshot_id = save_snapshot(root, body.model_dump(exclude_none=True), result)
            snapshot = load_snapshot(root, snapshot_id)
        except (ValueError, OSError, RuntimeError) as exc:
            raise HTTPException(status_code=503, detail="unable to save trend snapshot") from exc
        try:
            rechecked = (_evaluate_compare_in_workspace(body, root) if isinstance(body, FixedTrendCompareRequest)
                         else _evaluate_in_workspace(body, root))
            verified = rechecked == result
        except HTTPException:
            verified = False
        return {**snapshot, "verification": "verified" if verified else "source_changed_or_unavailable"}
    return _snapshot_guarded(runtime, body.workspace_id, save)


def _list_trend_snapshots(workspace_id: str, runtime) -> dict:
    from project_health.application.proposal_trend_snapshots import list_snapshots

    def list_items(root):
        try:
            snapshots, truncated, skipped_count = list_snapshots(root)
        except (ValueError, OSError, RuntimeError) as exc:
            raise HTTPException(status_code=503, detail="unable to read trend snapshots") from exc
        return {"items": [{"snapshot_id": item["snapshot_id"], "created_at": item["created_at"],
                           "mode": item["mode"]}
                          for item in snapshots if item["request"].get("workspace_id") == workspace_id],
                "truncated": truncated, "skipped_count": skipped_count}
    return _snapshot_guarded(runtime, workspace_id, list_items)


def _replay_trend(body, root: Path, response: dict) -> dict:
    """Recompute with the saved rule, then require full response equality."""
    compare = isinstance(body, FixedTrendCompareRequest)
    rows = response.get("projects") if compare else [response]
    if not isinstance(rows, list) or not rows or any(
        not isinstance(row, dict) or not isinstance(row.get("result"), dict) for row in rows
    ):
        raise HTTPException(status_code=409, detail="invalid snapshot results")
    legacy = all("imputation_policy" not in row["result"] for row in rows)
    evaluate = _evaluate_compare_in_workspace if compare else _evaluate_in_workspace
    return evaluate(body, root, legacy_imputation=legacy)


def _load_trend_snapshot(snapshot_id: str, workspace_id: str, runtime) -> dict:
    from project_health.application.proposal_trend_snapshots import load_snapshot

    def load(root):
        try:
            snapshot = load_snapshot(root, snapshot_id)
            request = snapshot["request"]
            if (request.get("workspace_id") != workspace_id
                    or snapshot["response"].get("workspace_id") != workspace_id):
                raise ValueError("snapshot workspace mismatch")
            model = FixedTrendCompareRequest if "projects" in request else FixedTrendRequest
            body = model.model_validate(request)
        except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
            raise HTTPException(status_code=404, detail="invalid or unavailable trend snapshot") from exc
        try:
            current = _replay_trend(body, root, snapshot["response"])
            verified = current == snapshot["response"]
        except HTTPException:
            verified = False
        return {**snapshot, "verification": "verified" if verified else "source_changed_or_unavailable"}
    return _snapshot_guarded(runtime, workspace_id, load)


def _download_trend_snapshot(snapshot_id: str, workspace_id: str, runtime) -> Response:
    def download(root):
        try:
            snapshot = snapshots.load_snapshot(root, snapshot_id)
            if (snapshot["request"].get("workspace_id") != workspace_id
                    or snapshot["response"].get("workspace_id") != workspace_id):
                raise ValueError("snapshot workspace mismatch")
            content = snapshots._encode(snapshot)
        except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
            raise HTTPException(status_code=404, detail="invalid or unavailable trend snapshot") from exc
        return Response(content, media_type="application/json", headers={
            "Content-Disposition": f'attachment; filename="project-health-trend-{snapshot_id}.json"',
            "Cache-Control": "no-store",
        })
    return _snapshot_guarded(runtime, workspace_id, download)


def _import_trend_snapshot(raw: bytes, workspace_id: str, runtime) -> dict:
    def import_file(root):
        try:
            original = snapshots.decode_snapshot(raw)
            request = original["request"]
            model = FixedTrendCompareRequest if "projects" in request else FixedTrendRequest
            source_body = model.model_validate(request)
            if original["response"].get("workspace_id") != source_body.workspace_id:
                raise ValueError("snapshot workspace mismatch")
        except (ValueError, TypeError, KeyError) as exc:
            raise HTTPException(status_code=400, detail="invalid trend snapshot file") from exc
        body = source_body.model_copy(update={"workspace_id": workspace_id})
        try:
            result = _replay_trend(body, root, original["response"])
        except HTTPException as exc:
            raise HTTPException(status_code=409, detail="snapshot source is missing or different") from exc
        try:
            snapshot, status = snapshots.transfer_snapshot(root, original, body.model_dump(exclude_none=True), result)
        except snapshots.SnapshotSourceMismatch as exc:
            raise HTTPException(status_code=409, detail="snapshot source is missing or different") from exc
        except snapshots.SnapshotConflict as exc:
            raise HTTPException(status_code=409, detail="snapshot ID already exists with different content") from exc
        except (ValueError, OSError, RuntimeError) as exc:
            raise HTTPException(status_code=503, detail="unable to save trend snapshot") from exc
        try:
            verified = _replay_trend(body, root, original["response"]) == result
        except HTTPException:
            verified = False
        return {**snapshot, "import_status": status,
                "verification": "verified" if verified else "source_changed_or_unavailable"}
    return _snapshot_guarded(runtime, workspace_id, import_file)


def create_proposal_fixed_trend_router(runtime) -> APIRouter:
    router = APIRouter()

    async def read_request(request: Request, max_bytes: int) -> bytes:
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > max_bytes:
                raise HTTPException(status_code=413, detail="request too large")
            raw.extend(chunk)
        return bytes(raw)

    async def parse_request(request: Request, model):
        try:
            raw = await read_request(request, 128 * 1024)
            payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                                 parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid number")))
            body = model.model_validate(payload)
        except HTTPException:
            raise
        except (ValueError, TypeError, UnicodeError, RecursionError):
            raise HTTPException(status_code=400, detail="invalid fixed trend request") from None
        return body

    @router.post("/proposal/fixed-trend")
    async def fixed_trend(request: Request) -> dict:
        body = await parse_request(request, FixedTrendRequest)
        return await run_in_threadpool(_evaluate_guarded, body, runtime)

    @router.post("/proposal/fixed-trend/compare")
    async def compare_fixed_trends(request: Request) -> dict:
        body = await parse_request(request, FixedTrendCompareRequest)
        return await run_in_threadpool(_evaluate_guarded, body, runtime)

    @router.post("/proposal/fixed-trend/history-basis")
    async def history_basis(request: Request) -> dict:
        body = await parse_request(request, HistoryBasisRequest)
        return await run_in_threadpool(_evaluate_guarded, body, runtime)

    @router.post("/proposal/fixed-trend/snapshots/single")
    async def save_single_snapshot(request: Request) -> dict:
        body = await parse_request(request, FixedTrendRequest)
        return await run_in_threadpool(_save_trend_snapshot, body, runtime)

    @router.post("/proposal/fixed-trend/snapshots/compare")
    async def save_compare_snapshot(request: Request) -> dict:
        body = await parse_request(request, FixedTrendCompareRequest)
        return await run_in_threadpool(_save_trend_snapshot, body, runtime)

    @router.get("/proposal/fixed-trend/snapshots")
    async def list_saved_snapshots(workspace_id: WorkspaceIdentity) -> dict:
        return await run_in_threadpool(_list_trend_snapshots, workspace_id, runtime)

    @router.post("/proposal/fixed-trend/snapshots/import")
    async def import_saved_snapshot(request: Request, workspace_id: WorkspaceIdentity) -> dict:
        raw = await read_request(request, snapshots.MAX_SNAPSHOT_BYTES)
        return await run_in_threadpool(_import_trend_snapshot, raw, workspace_id, runtime)

    @router.get("/proposal/fixed-trend/snapshots/{snapshot_id}/file")
    async def download_saved_snapshot(snapshot_id: str, workspace_id: WorkspaceIdentity) -> Response:
        return await run_in_threadpool(_download_trend_snapshot, snapshot_id, workspace_id, runtime)

    @router.get("/proposal/fixed-trend/snapshots/{snapshot_id}")
    async def load_saved_snapshot(snapshot_id: str, workspace_id: WorkspaceIdentity) -> dict:
        return await run_in_threadpool(_load_trend_snapshot, snapshot_id, workspace_id, runtime)

    return router
