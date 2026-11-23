"""Run the local raw-to-health pipeline for one batch manifest."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
import re
from typing import Any

from .analytics.health import HealthError, calculate_health, load_model_config
from .analytics.metrics import calculate_metrics
from .processing.normalizer import process_run
from .platforms import normalize_platform_repository, validate_repository_identity
from .commit_time import COMMITTED_TIME, LEGACY_COMMIT_TIME
from .storage.monthly_partitions import PartitionError, _check_path, create_monthly_projection
from .storage.raw_monthly_partitions import create_raw_monthly_projection


class PipelineError(RuntimeError):
    """Raised when a batch pipeline input or report cannot be handled."""


MODEL_NAMES = ("baseline-v1", "calibrated-v1")
_PROJECTION_KINDS = ("raw", "processed", "metrics")
_REPOSITORY_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$"
)
_SAFE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_WINDOWS_PATH_PATTERN = re.compile(r"(?i)(?:[A-Z]:[\\/]|\\\\)[^\r\n]*")
_TOKEN_PATTERN = re.compile(
    r"(?i)\b(?:gh[opusr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+|bearer\s+[A-Za-z0-9._-]+)\b"
)


@dataclass(frozen=True)
class _BatchItem:
    repo: str
    source_status: str
    run_id: str | None
    run_directory: str | None
    raw_directory: Path | None
    source_error: dict[str, Any] | None
    repository_identity: dict[str, str] | None = None
    page_resume_layout: bool = False
    raw_access_path: Path | None = None


def run_batch_pipeline(
    input_manifest: Path,
    raw_root: Path = Path("data/raw"),
    processed_root: Path = Path("data/processed"),
    curated_root: Path = Path("data/curated"),
    report_file: Path | None = None,
    model_config: Path | None = None,
    projection_root: Path | None = None,
    mysql_monthly_config: Path | None = None,
) -> Path:
    """Process one batch manifest and atomically write a comparison report."""

    manifest, items = _load_batch_manifest(Path(input_manifest), Path(raw_root))
    batch_id = manifest["batch_id"]
    target = (
        Path(report_file)
        if report_file is not None
        else Path("data/reports") / "batch_pipeline" / f"{batch_id}.json"
    )
    if target.exists():
        raise PipelineError("report file already exists")
    projection_batch = Path(projection_root) / batch_id if projection_root is not None else None

    report_items = [
        _run_item(
            item,
            processed_root=Path(processed_root),
            curated_root=Path(curated_root),
            model_config=model_config,
            projection_batch=projection_batch,
            mysql_monthly_config=mysql_monthly_config,
        )
        for item in items
    ]
    success_count = sum(item["status"] == "success" for item in report_items)
    failure_count = len(report_items) - success_count
    report = {
        "schema_version": 1,
        "batch_id": batch_id,
        "generated_at": _format_timestamp(datetime.now(timezone.utc)),
        "status": (
            "success"
            if manifest["status"] == "success" and failure_count == 0
            else "failed"
        ),
        "input_status": manifest["status"],
        "repository_count": len(report_items),
        "success_count": success_count,
        "failure_count": failure_count,
        "items": report_items,
        "comparison": _build_comparison(report_items),
    }
    _write_json_atomic(target, report)
    return target


def _load_batch_manifest(
    manifest_path: Path,
    raw_root: Path,
) -> tuple[Mapping[str, Any], list[_BatchItem]]:
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise PipelineError("input batch manifest does not exist") from exc
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PipelineError("unable to read input batch manifest") from exc

    if not isinstance(payload, Mapping):
        raise PipelineError("input batch manifest must be a JSON object")
    if payload.get("schema_version") not in {1, 2}:
        raise PipelineError("input batch manifest schema_version must be 1")

    batch_id = payload.get("batch_id")
    if not _is_safe_name(batch_id):
        raise PipelineError("input batch manifest batch_id is invalid")

    batch_status = payload.get("status")
    if batch_status not in ({"success", "partial_failure", "failed"} if payload.get("schema_version") == 2 else {"success", "failed"}):
        raise PipelineError("input batch manifest status is invalid")

    raw_items = payload.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise PipelineError("input batch manifest items must be a non-empty list")

    root = raw_root.resolve()
    items: list[_BatchItem] = []
    seen_repositories: set[str] = set()
    for index, raw_item in enumerate(raw_items):
        if not isinstance(raw_item, Mapping):
            raise PipelineError(f"input batch manifest item {index} is invalid")
        repo = raw_item.get("repo")
        identity = None
        if payload.get("schema_version") == 2:
            try:
                normalize_platform_repository(repo, payload["platform"], payload["instance_url"])
                if raw_item.get("status") != "failed":
                    identity = validate_repository_identity(raw_item.get("repository_identity"))
                    if identity["platform"] != payload["platform"] or identity["instance_url"] != payload["instance_url"]:
                        raise ValueError("batch instance mismatch")
            except (ValueError, KeyError, TypeError) as exc:
                raise PipelineError("platform batch identity is invalid") from exc
        elif not isinstance(repo, str) or not _REPOSITORY_PATTERN.fullmatch(repo):
            raise PipelineError(f"input batch manifest item {index} repo is invalid")
        if repo.casefold() in seen_repositories:
            raise PipelineError(f"input batch manifest contains duplicate repo: {repo}")
        seen_repositories.add(repo.casefold())

        source_status = raw_item.get("status")
        if source_status not in ({"success", "partial_failure", "failed"} if payload.get("schema_version") == 2 else {"success", "failed"}):
            raise PipelineError(f"input batch manifest item {index} status is invalid")

        if source_status == "failed":
            error = raw_item.get("error")
            if not isinstance(error, str) or not error.strip():
                raise PipelineError(
                    f"input batch manifest failed item {index} has no error"
                )
            items.append(
                _BatchItem(
                    repo=repo,
                    source_status=source_status,
                    run_id=None,
                    run_directory=None,
                    raw_directory=None,
                    source_error={
                        "type": raw_item.get("error_type", "CollectionError"),
                        "message": _sanitize_error(error),
                    },
                )
            )
            continue

        source_error = None
        if source_status == "partial_failure":
            has_error = "error" in raw_item
            has_error_type = "error_type" in raw_item
            if has_error != has_error_type:
                raise PipelineError(
                    f"input batch manifest partial item {index} error fields are invalid"
                )
            if has_error:
                error_type = raw_item.get("error_type")
                error = raw_item.get("error")
                if (
                    error_type != "PartialCollectionError"
                    or not isinstance(error, str)
                    or not error.strip()
                    or len(error) > 4096
                ):
                    raise PipelineError(
                        f"input batch manifest partial item {index} error is invalid"
                    )
                source_error = {
                    "type": error_type,
                    "message": _sanitize_error(error),
                }

        run_id = raw_item.get("run_id")
        run_directory = raw_item.get("run_directory")
        if not _is_safe_name(run_id):
            raise PipelineError(f"input batch manifest item {index} run_id is invalid")
        if not isinstance(run_directory, str) or not run_directory.strip():
            raise PipelineError(
                f"input batch manifest item {index} run_directory is missing"
            )
        normalized_directory = run_directory.replace("\\", "/")
        expected_directory = f"{identity['repository_id'] if identity else _repository_slug(repo)}/{run_id}"
        page_resume_layout = bool(
            identity and identity["platform"] == "github" and source_status == "partial_failure"
            and normalized_directory == f"{_repository_slug(identity['path'])}/{run_id}"
        )
        if normalized_directory != expected_directory and not page_resume_layout:
            raise PipelineError(
                f"input batch manifest item {index} run_directory does not match repo"
            )
        raw_directory = _safe_child(root, normalized_directory)
        items.append(
            _BatchItem(
                repo=repo,
                source_status=source_status,
                run_id=run_id,
                run_directory=normalized_directory,
                raw_directory=raw_directory,
                source_error=source_error,
                repository_identity=identity,
                page_resume_layout=page_resume_layout,
                raw_access_path=raw_root.absolute() / normalized_directory,
            )
        )

    return payload, items


def _run_item(
    item: _BatchItem,
    *,
    processed_root: Path,
    curated_root: Path,
    model_config: Path | None,
    projection_batch: Path | None,
    mysql_monthly_config: Path | None,
) -> dict[str, Any]:
    stages = {
        "processing": "skipped",
        "metrics": "skipped",
        "baseline-v1": "skipped",
        "calibrated-v1": "skipped",
        "candidate-v1": "skipped",
    }
    if projection_batch is not None:
        stages.update({f"{kind}_projection": "skipped" for kind in _PROJECTION_KINDS})
    if mysql_monthly_config is not None:
        stages["mysql_monthly"] = "skipped"
    result: dict[str, Any] = {
        "repo": item.repo,
        "source_run_id": item.run_id,
        "source_status": item.source_status,
        "status": "failed",
        "run_directory": item.run_directory,
        "processed_directory": None,
        "curated_directory": None,
        "stages": stages,
        "metrics": None,
        "models": {},
        "errors": [],
    }
    if item.repository_identity is not None:
        result["repository_identity"] = item.repository_identity

    if item.source_status == "failed":
        stages["source"] = "failed"
        result["errors"].append(
            {
                "stage": "source_collection",
                "type": item.source_error["type"],
                "message": item.source_error["message"],
            }
        )
        return result

    if item.source_error is not None:
        result["errors"].append(
            {
                "stage": "source_collection",
                "type": item.source_error["type"],
                "message": item.source_error["message"],
            }
        )

    try:
        if item.repository_identity is None:
            processed_directory = process_run(item.raw_directory, processed_root)
        else:
            processed_directory = process_run(
                item.raw_directory, processed_root,
                expected_identity=item.repository_identity,
                expected_source_status=item.source_status,
                require_page_resumed=item.page_resume_layout,
            )
        stages["processing"] = "success"
        result["processed_directory"] = _run_directory(item)
    except Exception as exc:  # ponytail: isolate one run; add retries if stages become remote
        _record_error(result, stages, "processing", exc)

    if projection_batch is not None:
        _project_layer(result, item, item.raw_access_path, projection_batch, "raw")
    if stages["processing"] != "success":
        return result
    if projection_batch is not None:
        _project_layer(result, item, processed_directory, projection_batch, "processed")

    try:
        curated_directory = calculate_metrics(processed_directory, curated_root)
        result["curated_directory"] = _run_directory(item)
        result["metrics"] = _read_metrics_summary(
            curated_directory,
            item.repository_identity["path"] if item.repository_identity else item.repo,
            item.run_id,
        )
        stages["metrics"] = "success"
    except Exception as exc:
        _record_error(result, stages, "metrics", exc)
        return result

    if projection_batch is not None:
        _project_layer(result, item, curated_directory, projection_batch, "metrics")

    try:
        baseline_file = calculate_health(
            curated_directory,
            curated_directory / "health.json",
            "baseline-v1",
            model_config,
        )
        result["models"]["baseline-v1"] = _read_model_summary(
            baseline_file,
            item.repository_identity["path"] if item.repository_identity else item.repo,
            item.run_id,
            "baseline-v1",
        )
        stages["baseline-v1"] = "success"
    except Exception as exc:
        _record_error(result, stages, "baseline-v1", exc)
        return result

    try:
        calibrated_file = calculate_health(
            curated_directory,
            curated_directory / "health-calibrated.json",
            "calibrated-v1",
            model_config,
        )
        result["models"]["calibrated-v1"] = _read_model_summary(
            calibrated_file,
            item.repository_identity["path"] if item.repository_identity else item.repo,
            item.run_id,
            "calibrated-v1",
        )
        stages["calibrated-v1"] = "success"
    except Exception as exc:
        _record_error(result, stages, "calibrated-v1", exc)
        return result

    _append_candidate_result(result, stages, curated_directory, item, model_config)
    if mysql_monthly_config is not None:
        _import_mysql_monthly(result, item, processed_directory, curated_directory, mysql_monthly_config)

    from project_health.analytics.coverage import coverage_summary_status
    summary_document = _read_json_object(curated_directory / "summary.json", "metrics summary")
    processing_partial = bool(item.repository_identity and coverage_summary_status(summary_document) == "partial")
    storage_failed = stages.get("mysql_monthly") == "failed" or any(
        stages.get(f"{kind}_projection") == "failed" for kind in _PROJECTION_KINDS
    )
    result["status"] = "partial_failure" if item.source_status == "partial_failure" or processing_partial or storage_failed else "success"
    return result


def _project_layer(
    result: dict[str, Any], item: _BatchItem, source: Path | None,
    projection_batch: Path, kind: str,
) -> None:
    stage = f"{kind}_projection"
    stages = result["stages"]
    try:
        if item.run_id is None or source is None:
            raise PartitionError("invalid projection identity")
        repo = item.repository_identity["path"] if item.repository_identity else item.repo
        identity = item.repository_identity["repository_id"] if item.repository_identity else item.repo.casefold()
        run_key = hashlib.sha256(f"{identity}\n{item.run_id}".encode("utf-8")).hexdigest()
        parent = projection_batch / run_key
        _check_path(parent)
        parent.mkdir(parents=True, exist_ok=True)
        _check_path(parent)
        if kind == "raw":
            create_raw_monthly_projection(source, parent / kind,
                                          expected_repo=repo, expected_run_id=item.run_id,
                                          expected_repository_identity=item.repository_identity)
        else:
            create_monthly_projection(source, parent / kind,
                                      kind=kind, expected_repo=repo, expected_run_id=item.run_id,
                                      expected_repository_identity=item.repository_identity)
        stages[stage] = "success"
    except Exception as exc:
        message = None if isinstance(exc, PartitionError) else "unable to generate monthly projection"
        _record_error(result, stages, stage, exc, message=message)


def _import_mysql_monthly(
    result: dict[str, Any], item: _BatchItem, processed: Path, curated: Path, config: Path,
) -> None:
    stages = result["stages"]
    try:
        from .storage.mysql_monthly import import_run, read_writer_settings

        if item.raw_access_path is None:
            raise PipelineError("raw run path missing")
        config = Path(config)
        import_run(
            item.raw_access_path, processed, curated,
            settings=read_writer_settings(config), staging_parent=config.parent,
        )
        stages["mysql_monthly"] = "success"
    except Exception as exc:
        _record_error(
            result, stages, "mysql_monthly", exc,
            message="MySQL 月度资料写入失败，可继续查看本地评分。请检查当前工作区的数据库配置和服务。",
        )


def _append_candidate_result(
    result: dict[str, Any],
    stages: dict[str, str],
    curated_directory: Path,
    item: _BatchItem,
    model_config: Path | None,
) -> None:
    """An optional candidate failure never invalidates historical model outputs."""
    try:
        load_model_config("candidate-v1", model_config)
    except HealthError as exc:
        if str(exc) == "unknown health model: candidate-v1":
            result["errors"].append({
                "stage": "candidate-v1", "type": "OptionalModelNotConfigured",
                "message": "candidate-v1 skipped: this model configuration does not include the optional candidate",
            })
        else:
            _record_error(result, stages, "candidate-v1", exc)
        return
    try:
        path = calculate_health(
            curated_directory, curated_directory / "health-candidate-v1.json",
            "candidate-v1", model_config,
        )
        result["models"]["candidate-v1"] = _read_model_summary(
            path, item.repository_identity["path"] if item.repository_identity else item.repo,
            item.run_id, "candidate-v1",
        )
        stages["candidate-v1"] = "success"
    except Exception as exc:
        _record_error(result, stages, "candidate-v1", exc)


def _read_metrics_summary(
    curated_directory: Path,
    repo: str,
    run_id: str | None,
) -> dict[str, Any]:
    path = curated_directory / "summary.json"
    document = _read_json_object(path, "metrics summary")
    if document.get("schema_version") not in {1, 2}:
        raise PipelineError("metrics summary schema_version must be 1")
    if document.get("repo") != repo or document.get("source_run_id") != run_id:
        raise PipelineError("metrics summary identity does not match batch item")
    if not isinstance(document.get("totals"), Mapping):
        raise PipelineError("metrics summary totals are invalid")
    if not isinstance(document.get("snapshot"), Mapping):
        raise PipelineError("metrics summary snapshot is invalid")
    period_count = document.get("period_count")
    if isinstance(period_count, bool) or not isinstance(period_count, int) or period_count < 0:
        raise PipelineError("metrics summary period_count is invalid")
    source = document.get("source") or {}
    return {
        "period_start": document.get("period_start"),
        "period_end": document.get("period_end"),
        "period_count": period_count,
        "totals": dict(document["totals"]),
        "snapshot": dict(document["snapshot"]),
        **({"commit_time_basis": source.get("commit_time_basis", LEGACY_COMMIT_TIME)}
           if document["schema_version"] == 2 or "commit_time_basis" in source else {}),
    }


def _read_model_summary(
    path: Path,
    repo: str,
    run_id: str | None,
    model_name: str,
) -> dict[str, Any]:
    document = _read_json_object(path, f"{model_name} health")
    if document.get("schema_version") not in {1, 2}:
        raise PipelineError(f"{model_name} health schema_version must be 1")
    if document.get("repo") != repo or document.get("source_run_id") != run_id:
        raise PipelineError(f"{model_name} health identity does not match batch item")
    model = document.get("model")
    if not isinstance(model, Mapping) or model.get("name") != model_name:
        raise PipelineError(f"{model_name} health model metadata is invalid")
    if model_name == "candidate-v1" and (
        document.get("provisional") is not True
        or not isinstance(document.get("candidate"), Mapping)
        or document["candidate"].get("status") != "candidate"
        or document["candidate"].get("calibration_status") != "unvalidated"
    ):
        raise PipelineError("candidate health status metadata is invalid")
    trend = document.get("trend")
    if not isinstance(trend, Mapping) or not isinstance(trend.get("direction"), str):
        raise PipelineError(f"{model_name} health trend is invalid")
    source = document.get("source") or {}
    return {
        "overall_score": _optional_number(document.get("overall_score")),
        "overall_level": document.get("overall_level"),
        "latest_score": _optional_number(document.get("latest_score")),
        "latest_period": document.get("latest_period"),
        "period_count": document.get("period_count"),
        "scored_period_count": document.get("scored_period_count"),
        "trend": trend["direction"],
        **({"provisional": True, "calibration_status": "unvalidated"}
           if model_name == "candidate-v1" else {}),
        **({"commit_time_basis": source.get("commit_time_basis", LEGACY_COMMIT_TIME)}
           if document["schema_version"] == 2 or "commit_time_basis" in source else {}),
    }


def _build_comparison(items: list[dict[str, Any]]) -> dict[str, Any]:
    bases = set()
    for item in items:
        if item["models"]:
            basis = (item.get("metrics") or {}).get("commit_time_basis", LEGACY_COMMIT_TIME)
            bases.add(basis)
            bases.update(model.get("commit_time_basis", basis) for model in item["models"].values())
    if len(bases) > 1 or bases - {LEGACY_COMMIT_TIME, COMMITTED_TIME}:
        return {"models": [{"name": name, "available_count": 0, "ranking": []} for name in MODEL_NAMES],
                "score_deltas": [], "comparable": False,
                "reason": "commit_time_basis_mismatch" if len(bases) > 1 else "commit_time_basis_unknown"}
    model_comparisons = []
    for model_name in MODEL_NAMES:
        ranking = []
        for item in items:
            model = item["models"].get(model_name)
            if model is None:
                continue
            ranking.append(
                {
                    "repo": item["repo"],
                    "source_run_id": item["source_run_id"],
                    "overall_score": model["overall_score"],
                    "overall_level": model["overall_level"],
                    "latest_score": model["latest_score"],
                    "latest_period": model["latest_period"],
                    "period_count": model["period_count"],
                    "trend": model["trend"],
                    **({"commit_time_basis": model["commit_time_basis"]} if "commit_time_basis" in model else {}),
                }
            )
        ranking.sort(key=_ranking_key)
        model_comparisons.append(
            {
                "name": model_name,
                "available_count": len(ranking),
                "ranking": ranking,
            }
        )

    deltas = []
    for item in items:
        baseline = item["models"].get("baseline-v1")
        calibrated = item["models"].get("calibrated-v1")
        baseline_score = baseline["overall_score"] if baseline else None
        calibrated_score = calibrated["overall_score"] if calibrated else None
        delta = (
            round(calibrated_score - baseline_score, 2)
            if baseline_score is not None and calibrated_score is not None
            else None
        )
        deltas.append(
            {
                "repo": item["repo"],
                "source_run_id": item["source_run_id"],
                "baseline_score": baseline_score,
                "calibrated_score": calibrated_score,
                "delta": delta,
                **({"commit_time_basis": item["metrics"]["commit_time_basis"]}
                   if item.get("metrics") and "commit_time_basis" in item["metrics"] else {}),
            }
        )
    return {"models": model_comparisons, "score_deltas": deltas}


def _ranking_key(item: Mapping[str, Any]) -> tuple[bool, float, str, str]:
    score = item["overall_score"]
    return (
        score is None,
        0.0 if score is None else -float(score),
        item["repo"],
        item["source_run_id"],
    )


def _record_error(
    result: dict[str, Any],
    stages: dict[str, str],
    stage: str,
    error: Exception,
    *,
    message: str | None = None,
) -> None:
    stages[stage] = "failed"
    result["errors"].append(
        {
            "stage": stage,
            "type": type(error).__name__,
            "message": _sanitize_error(str(error) if message is None else message),
        }
    )


def _read_json_object(path: Path, name: str) -> Mapping[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PipelineError(f"unable to read {name}") from exc
    if not isinstance(value, Mapping):
        raise PipelineError(f"{name} must be a JSON object")
    return value


def _write_json_atomic(target: Path, value: Mapping[str, Any]) -> None:
    if target.exists():
        raise PipelineError("report file already exists")
    partial = target.with_suffix(f"{target.suffix}.partial")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with partial.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        partial.replace(target)
    except OSError as exc:
        partial.unlink(missing_ok=True)
        raise PipelineError("unable to write batch pipeline report") from exc


def _safe_child(root: Path, relative: str) -> Path:
    relative_path = Path(relative)
    if relative_path.is_absolute() or ".." in relative_path.parts:
        raise PipelineError("batch run directory must stay inside raw_root")
    candidate = (root / relative_path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise PipelineError("batch run directory must stay inside raw_root") from exc
    return candidate


def _is_safe_name(value: Any) -> bool:
    return isinstance(value, str) and _SAFE_NAME_PATTERN.fullmatch(value) is not None


def _repository_slug(repo: str) -> str:
    owner, repository = repo.split("/", maxsplit=1)
    return f"{owner}__{repository}"


def _run_directory(item: _BatchItem) -> str:
    if item.run_directory is None:
        raise PipelineError("successful batch item has no run directory")
    if item.repository_identity is not None:
        return f"{item.repository_identity['repository_id']}/{item.run_id}"
    return item.run_directory


def _optional_number(value: Any) -> float | int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PipelineError("health score must be a number or null")
    return value


def _sanitize_error(message: str) -> str:
    message = re.sub(
        r"(?i)\b[A-Z0-9_]*(?:token|password|secret)[A-Z0-9_]*\s*[:=]\s*[^,;\s]+",
        "[REDACTED]",
        message,
    )
    message = _TOKEN_PATTERN.sub("[REDACTED]", message)
    return _WINDOWS_PATH_PATTERN.sub("[PATH]", message)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
