"""Explicit experimental proposal batch evaluation and monthly history.

Mount only as a child of the authenticated control router. The workspace root
is supplied by the trusted application runtime, never by the request.
"""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, model_validator
from starlette.concurrency import run_in_threadpool

from project_health.analytics.proposal_curated_cli import evaluate_curated_config
from project_health.analytics.proposal_curated import _METRICS
from project_health.api import data_access
from project_health.api.context import current_project_root
from project_health.api.curated import CuratedDataError, _safe_component
from project_health.api.platform_curated import _plain_path
from project_health.application import proposal_trend_snapshots as snapshots
from project_health.application.curated_import import _contained_without_reparse
from project_health.storage import mysql_monthly, mysql_proposal_batches
from project_health.storage.mysql_store import IdentityConflict

_MAX_BODY = 512 * 1024
WorkspaceIdentity = Annotated[str, Query(pattern=r"^workspace-[a-f0-9]{64}$")]


class ProjectSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    project_id: Annotated[StrictStr, Field(min_length=1, max_length=128)]
    schema_version: Annotated[StrictInt, Field(ge=1, le=2)]
    run_id: Annotated[StrictStr, Field(min_length=1, max_length=128)]
    owner: Annotated[StrictStr, Field(min_length=1, max_length=128)] | None = None
    repo: Annotated[StrictStr, Field(min_length=1, max_length=128)] | None = None
    repository_id: Annotated[StrictStr, Field(min_length=1, max_length=128)] | None = None

    @model_validator(mode="after")
    def valid_selection(self):
        if not self.project_id.strip():
            raise ValueError("invalid project ID")
        if self.schema_version == 1:
            if not self.owner or not self.repo or self.repository_id is not None:
                raise ValueError("invalid legacy selection")
        elif not self.repository_id or self.owner is not None or self.repo is not None:
            raise ValueError("invalid platform selection")
        return self


class DimensionSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    metric: Annotated[StrictStr, Field(min_length=1, max_length=128)]
    reverse: StrictBool
    historical_values: Annotated[list[float], Field(min_length=2, max_length=10000)] | None = None
    historical_baseline_id: Annotated[StrictStr, Field(min_length=1, max_length=128)] | None = None

    @model_validator(mode="after")
    def explicit_history(self):
        if (self.historical_values is None) != (self.historical_baseline_id is None):
            raise ValueError("historical values and ID must be supplied together")
        return self


class MultiDimensionSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    metrics: Annotated[list[DimensionSelection], Field(min_length=1, max_length=len(_METRICS))]

    @model_validator(mode="after")
    def unique_metrics(self):
        if len({item.metric for item in self.metrics}) != len(self.metrics):
            raise ValueError("duplicate metric")
        return self


class ProposalBatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    workspace_id: Annotated[StrictStr, Field(pattern=r"^workspace-[a-f0-9]{64}$")]
    projects: Annotated[list[ProjectSelection], Field(min_length=1, max_length=50)]
    period: Annotated[StrictStr, Field(min_length=7, max_length=7)]
    batch_id: Annotated[StrictStr, Field(min_length=1, max_length=128)]
    dimensions: Annotated[dict[str, DimensionSelection | MultiDimensionSelection], Field(min_length=5, max_length=5)]
    allow_imputed: StrictBool


class SaveProposalBatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    evaluation: ProposalBatchRequest
    evaluation_sha256: Annotated[StrictStr, Field(pattern=r"^[a-f0-9]{64}$")]


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _evaluate_in_workspace(body: ProposalBatchRequest, workspace_root: Path, *, legacy_imputation: bool = False) -> dict:
    root = workspace_root / "data" / "curated"
    runs: dict[str, str] = {}
    expected: dict[str, ProjectSelection] = {}
    try:
        for item in body.projects:
            if item.project_id in runs:
                raise ValueError("duplicate project ID")
            if item.schema_version == 1:
                owner = _safe_component(item.owner, "owner")
                repo = _safe_component(item.repo, "repo")
                run_id = _safe_component(item.run_id, "run_id")
                path = root / f"{owner}__{repo}" / run_id
                if not _contained_without_reparse(path, root) or not path.is_dir():
                    raise ValueError("invalid source")
            else:
                path = _plain_path(root, item.repository_id, item.run_id)
            runs[item.project_id] = str(path.absolute())
            expected[item.project_id] = item
        config = {"batch_id": body.batch_id, "period": body.period,
                  "allow_imputed": body.allow_imputed,
                  "dimensions": {name: selection.model_dump(exclude_none=True) for name, selection in body.dimensions.items()},
                  "runs": runs}
        result = evaluate_curated_config(config, legacy_imputation=legacy_imputation)
        for project, item in expected.items():
            source = result["sources"][project]
            identity = source["repository_identity"]
            if item.schema_version == 1:
                if identity is not None or source["repo"] != f"{item.owner}/{item.repo}":
                    raise ValueError("source identity mismatch")
            elif not isinstance(identity, dict) or identity.get("repository_id") != item.repository_id:
                raise ValueError("source identity mismatch")
        return {"experimental": True, "workspace_id": body.workspace_id, "result": result}
    except (ValueError, TypeError, OSError, RuntimeError, KeyError, OverflowError, RecursionError, CuratedDataError) as exc:
        raise HTTPException(status_code=400, detail="invalid or unavailable proposal batch") from exc


def _in_active_workspace(workspace_id, runtime, operation):
    # Activation holds this same lock, so one request cannot span a switch.
    with runtime._activation_lock:
        if runtime._stopping:
            raise HTTPException(status_code=409, detail="workspace changing")
        root = runtime.workspace_root
        bound_root = current_project_root()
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
        return operation(Path(root))


async def _read_request(request: Request, model, *, limit=_MAX_BODY):
    try:
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > limit:
                raise HTTPException(status_code=413, detail="request too large")
            raw.extend(chunk)
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                             parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid number")))
        return model.model_validate(payload)
    except HTTPException:
        raise
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise HTTPException(status_code=400, detail="invalid proposal request") from None


def _verification(doc, body, root):
    try:
        saved = doc["response"].get("result")
        legacy = isinstance(saved, dict) and "imputation_policy" not in saved
        response = _evaluate_in_workspace(body, root, legacy_imputation=legacy)
    except HTTPException:
        return "source_changed_or_unavailable"
    if snapshots.evaluation_digest(response) != snapshots.evaluation_digest(doc["response"]):
        return "source_changed_or_unavailable"
    return "verified"


def _batch_database(root, operation, *, read=False):
    config = root / "data" / "runtime" / "monthly-mysql.env"
    if not os.path.lexists(config):
        return None, None
    try:
        settings = mysql_monthly.read_workspace_settings(config)
        if read and "MYSQL_API_USER" not in settings:
            return None, "reader_unconfigured"
        return operation(settings), "available"
    except IdentityConflict:
        return None, "conflict"
    except (ValueError, OSError, RuntimeError):
        return None, "unavailable"


def _save_batch(root, body: SaveProposalBatchRequest):
    try:
        response = _evaluate_in_workspace(body.evaluation, root)
    except HTTPException as exc:
        if exc.status_code != 400:
            raise
        raise HTTPException(status_code=409, detail="proposal batch changed or unavailable") from None
    if snapshots.evaluation_digest(response) != body.evaluation_sha256:
        raise HTTPException(status_code=409, detail="proposal batch changed")
    request_body = body.evaluation.model_dump(exclude_none=True)
    try:
        doc, status = snapshots.save_batch_snapshot(root, request_body, response)
    except snapshots.SnapshotConflict:
        raise HTTPException(status_code=409, detail="proposal batch snapshot conflict") from None
    except (ValueError, OSError, RuntimeError):
        raise HTTPException(status_code=409, detail="proposal batch snapshot unavailable") from None
    stored, mysql_status = _batch_database(
        root, lambda settings: mysql_proposal_batches.save_snapshot(doc, settings=settings)
    )
    if stored is not None:
        doc, mysql_status = stored
    result = {**doc, "status": status, "verification": _verification(doc, body.evaluation, root)}
    if mysql_status is not None:
        result["mysql_status"] = mysql_status
    return result


def _list_batches(root, period, workspace_id):
    try:
        items, truncated, skipped = snapshots.list_snapshots(root, period=period)
    except (ValueError, OSError, RuntimeError):
        raise HTTPException(status_code=404, detail="proposal batch month unavailable") from None
    matched = {item["snapshot_id"]: item for item in items if item["request"]["workspace_id"] == workspace_id}
    skipped += len(items) - len(matched)
    stored, mysql_status = _batch_database(
        root, lambda settings: mysql_proposal_batches.list_snapshots(workspace_id, period, settings=settings),
        read=True,
    )
    if stored is not None:
        db_items, db_truncated, db_skipped = stored
        matched.update((item["snapshot_id"], item) for item in db_items)
        skipped += db_skipped
        truncated = truncated or db_truncated or len(matched) > snapshots.MAX_LIST
    latest = sorted(
        matched.values(),
        key=lambda item: (datetime.fromisoformat(item["created_at"]), item["snapshot_id"]),
        reverse=True,
    )
    result = {"items": latest[:snapshots.MAX_LIST], "truncated": truncated, "skipped_count": skipped}
    if mysql_status is not None:
        result["mysql_status"] = mysql_status
    return result


def _read_batch(root, period, snapshot_id, workspace_id):
    try:
        snapshots._valid_id(snapshot_id)
        if not snapshots._BATCH_PERIOD.fullmatch(period):
            raise ValueError("invalid batch month")
    except ValueError:
        raise HTTPException(status_code=404, detail="proposal batch snapshot unavailable") from None

    doc, mysql_status = _batch_database(
        root,
        lambda settings: mysql_proposal_batches.get_snapshot(workspace_id, period, snapshot_id, settings=settings),
        read=True,
    )
    try:
        if doc is None:
            doc = snapshots.load_batch_snapshot(root, period, snapshot_id)
        body = ProposalBatchRequest.model_validate(doc["request"])
        if body.workspace_id != workspace_id:
            raise ValueError("workspace identity does not match snapshot")
    except (ValueError, OSError, RuntimeError):
        if mysql_status in ("unavailable", "reader_unconfigured"):
            raise HTTPException(status_code=503, detail="proposal batch database unavailable") from None
        raise HTTPException(status_code=404, detail="proposal batch snapshot unavailable") from None
    result = {**doc, "verification": _verification(doc, body, root)}
    if mysql_status is not None:
        result["mysql_status"] = mysql_status
    return result


def create_proposal_batch_router(runtime) -> APIRouter:
    """Return a child router; caller MUST mount under authenticated control router."""
    router = APIRouter()

    @router.post("/proposal/batch")
    async def proposal_batch(request: Request) -> dict:
        body = await _read_request(request, ProposalBatchRequest)
        response = await run_in_threadpool(
            _in_active_workspace, body.workspace_id, runtime, lambda root: _evaluate_in_workspace(body, root)
        )
        return {**response, "evaluation_sha256": snapshots.evaluation_digest(response)}

    @router.post("/proposal/batch/snapshots")
    async def save_batch(request: Request) -> dict:
        body = await _read_request(request, SaveProposalBatchRequest, limit=_MAX_BODY + 512)
        return await run_in_threadpool(
            _in_active_workspace, body.evaluation.workspace_id, runtime, lambda root: _save_batch(root, body)
        )

    @router.get("/proposal/batch/snapshots/{period}")
    async def list_batches(period: str, workspace_id: WorkspaceIdentity) -> dict:
        return await run_in_threadpool(
            _in_active_workspace, workspace_id, runtime, lambda root: _list_batches(root, period, workspace_id)
        )

    @router.get("/proposal/batch/snapshots/{period}/{snapshot_id}")
    async def read_batch(period: str, snapshot_id: str, workspace_id: WorkspaceIdentity) -> dict:
        return await run_in_threadpool(
            _in_active_workspace, workspace_id, runtime, lambda root: _read_batch(root, period, snapshot_id, workspace_id)
        )

    return router
