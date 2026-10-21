"""Files-only, read-only projection of immutable activity-alert-v1 evidence."""
from __future__ import annotations

from typing import Any

from project_health.analytics.activity_alerts import RULE_VERSION, build_activity_alerts, select_activity_periods
from . import curated


def _transport(value: Any) -> Any:
    # Never let JSON.parse silently round a legal large count in evidence/exports.
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) > 9007199254740991:
        return str(value)
    if isinstance(value, dict):
        return {key: _transport(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_transport(item) for item in value]
    return value


def get_activity_alerts_detail(run_id: str, *, owner: str | None = None, repo: str | None = None,
        repository_id: str | None = None, start_period: str | None = None,
        end_period: str | None = None, rule_version: str = RULE_VERSION) -> dict[str, Any]:
    from .data_access import get_backend
    from .platform_curated import _plain_path
    from project_health.application.curated_import import (
        _contained_without_reparse, _read_source_file, _validate_metrics_run,
    )
    if get_backend() != "files":
        raise curated.CuratedDataError(501, "activity diagnostics require the files backend; MySQL is not supported")
    if rule_version != RULE_VERSION:
        raise curated.CuratedDataError(400, "activity alert rule version is unsupported")
    # Existing date validation reports bad queries as 400, not bad source data.
    curated._filter_periods([], start_period, end_period)
    if repository_id is not None:
        run_dir = _plain_path(curated._curated_root(), repository_id, run_id)
        expected_repo = None
        expected_dir = repository_id
    else:
        run_dir = curated._candidate_run_directory(owner, repo, run_id)
        expected_repo = f"{owner}/{repo}"
        expected_dir = f"{owner}__{repo}"
    try:
        for filename in ("summary.json", "metrics.jsonl"):
            if not _contained_without_reparse(run_dir / filename, curated._curated_root()):
                raise ValueError("unsafe curated path")
        summary, rows = _validate_metrics_run(_read_source_file(run_dir / "summary.json")[0],
            _read_source_file(run_dir / "metrics.jsonl")[0], expected_repo=expected_repo,
            expected_run_id=run_id, expected_repository_dir=expected_dir)
        if repository_id is not None:
            if summary["schema_version"] != 2 or summary["repository_identity"]["repository_id"] != repository_id:
                raise ValueError("platform identity mismatch")
        elif summary["schema_version"] != 1:
            raise curated.CuratedDataError(404, "legacy curated run not found")
        result = select_activity_periods(build_activity_alerts(summary, rows), start_period, end_period)
        return {**_transport(result), "transport_schema_version": 1,
                "count_encoding": "decimal-string-if-unsafe-v1",
                "selection": {"start_period": start_period, "end_period": end_period}}
    except curated.CuratedDataError:
        raise
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        raise curated.CuratedDataError(500, "activity source failed strict validation") from exc
