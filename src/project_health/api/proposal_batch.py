"""Explicit, read-only experimental proposal batch endpoint.

Mount only as a child of the authenticated control router. The workspace root
is supplied by the trusted application runtime, never by the request.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, model_validator
from starlette.concurrency import run_in_threadpool

from project_health.analytics.proposal_curated_cli import evaluate_curated_config
from project_health.analytics.proposal_curated import _METRICS
from project_health.api import data_access
from project_health.api.context import current_project_root
from project_health.api.curated import CuratedDataError, _safe_component
from project_health.api.platform_curated import _plain_path
from project_health.application.curated_import import _contained_without_reparse

_MAX_BODY = 512 * 1024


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


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _evaluate_in_workspace(body: ProposalBatchRequest, workspace_root: Path) -> dict:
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
        result = evaluate_curated_config(config)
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


def _evaluate_guarded(body: ProposalBatchRequest, runtime) -> dict:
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
        if body.workspace_id != identity:
            raise HTTPException(status_code=409, detail="workspace identity changed")
        return _evaluate_in_workspace(body, Path(root))


def create_proposal_batch_router(runtime) -> APIRouter:
    """Return a child router; caller MUST mount under authenticated control router."""
    router = APIRouter()

    @router.post("/proposal/batch")
    async def proposal_batch(request: Request) -> dict:
        try:
            raw = bytearray()
            async for chunk in request.stream():
                if len(raw) + len(chunk) > _MAX_BODY:
                    raise HTTPException(status_code=413, detail="request too large")
                raw.extend(chunk)
            payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                                 parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid number")))
            body = ProposalBatchRequest.model_validate(payload)
        except HTTPException:
            raise
        except (ValueError, TypeError, UnicodeError, RecursionError):
            raise HTTPException(status_code=400, detail="invalid proposal request") from None
        return await run_in_threadpool(_evaluate_guarded, body, runtime)

    return router
