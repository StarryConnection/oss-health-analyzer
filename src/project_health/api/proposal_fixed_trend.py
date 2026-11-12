"""Read-only curated fixed-basis trends; mount under authenticated control."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr
from starlette.concurrency import run_in_threadpool

from project_health.analytics.proposal_curated_trend import evaluate_curated_trend
from project_health.api import data_access
from project_health.api.context import current_project_root
from project_health.api.curated import CuratedDataError, _safe_component
from project_health.api.platform_curated import _plain_path
from project_health.api.proposal_batch import ProjectSelection, _unique_object
from project_health.application.curated_import import _contained_without_reparse


class FrozenMetric(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    metric: Annotated[StrictStr, Field(min_length=1, max_length=128)]
    reverse: StrictBool
    iqr_lower: float
    iqr_upper: float
    reference_min: float
    reference_max: float


class FixedTrendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    workspace_id: Annotated[StrictStr, Field(pattern=r"^workspace-[a-f0-9]{64}$")]
    project: ProjectSelection
    start_period: Annotated[StrictStr, Field(min_length=7, max_length=7)]
    end_period: Annotated[StrictStr, Field(min_length=7, max_length=7)]
    baseline_id: Annotated[StrictStr, Field(min_length=1, max_length=256)]
    baseline_end: Annotated[StrictStr, Field(min_length=7, max_length=7)]
    baseline_source: Annotated[StrictStr, Field(min_length=1, max_length=256)]
    dimensions: Annotated[dict[str, Annotated[list[FrozenMetric], Field(min_length=1, max_length=14)]], Field(min_length=5, max_length=5)]
    allow_imputed: StrictBool
    stable_threshold: float
    fast_decline_threshold: float


def _evaluate_in_workspace(body: FixedTrendRequest, workspace_root: Path) -> dict:
    root = workspace_root / "data" / "curated"
    item = body.project
    try:
        if item.schema_version == 1:
            owner, repo, run_id = (_safe_component(item.owner, "owner"), _safe_component(item.repo, "repo"),
                                   _safe_component(item.run_id, "run_id"))
            path = root / f"{owner}__{repo}" / run_id
            if not _contained_without_reparse(path, root) or not path.is_dir():
                raise ValueError("invalid source")
        else:
            path = _plain_path(root, item.repository_id, item.run_id)
        payload = body.model_dump(exclude={"workspace_id", "project"})
        result = evaluate_curated_trend(path.absolute(), payload)
        source = result["source"]
        identity = source["repository_identity"]
        if item.schema_version == 1:
            if identity is not None or source["repo"] != f"{item.owner}/{item.repo}":
                raise ValueError("source identity mismatch")
        elif not isinstance(identity, dict) or identity.get("repository_id") != item.repository_id:
            raise ValueError("source identity mismatch")
        return {"experimental": True, "workspace_id": body.workspace_id, "project_id": item.project_id, "result": result}
    except (ValueError, TypeError, OSError, RuntimeError, KeyError, OverflowError, RecursionError, CuratedDataError) as exc:
        raise HTTPException(status_code=400, detail="invalid or unavailable fixed trend") from exc


def _evaluate_guarded(body: FixedTrendRequest, runtime) -> dict:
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
        return _evaluate_in_workspace(body, Path(root))


def create_proposal_fixed_trend_router(runtime) -> APIRouter:
    router = APIRouter()

    @router.post("/proposal/fixed-trend")
    async def fixed_trend(request: Request) -> dict:
        try:
            raw = bytearray()
            async for chunk in request.stream():
                if len(raw) + len(chunk) > 128 * 1024:
                    raise HTTPException(status_code=413, detail="request too large")
                raw.extend(chunk)
            payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                                 parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid number")))
            body = FixedTrendRequest.model_validate(payload)
        except HTTPException:
            raise
        except (ValueError, TypeError, UnicodeError, RecursionError):
            raise HTTPException(status_code=400, detail="invalid fixed trend request") from None
        return await run_in_threadpool(_evaluate_guarded, body, runtime)

    return router
