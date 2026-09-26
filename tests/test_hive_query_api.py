from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from project_health.api import hive_query
from project_health.api.main import app
from project_health.api.reports import _HIVE_METRIC_FIELDS


client = TestClient(app)


def _report(*, status: str = "success") -> dict[str, Any]:
    table_names = (
        "commits", "issues", "pull_requests", "contributors", "releases",
        "run_summaries", "monthly_metrics",
    )
    table_counts = {name: 0 for name in table_names}
    table_counts.update({"run_summaries": 2, "monthly_metrics": 24})
    window = {
        "since": "2024-01-01",
        "until": "2024-12-31",
        "start": "2024-01-01T00:00:00Z",
        "end_exclusive": "2025-01-01T00:00:00Z",
    }
    repo_counts = []
    for repo, run_id in (("owner/main", "run-main"), ("owner/compare", "run-compare")):
        repo_table_counts = dict(table_counts, run_summaries=1, monthly_metrics=12)
        repo_counts.append({
            "experiment_id": "experiment-2024",
            "repo": repo,
            "source_run_id": run_id,
            "period_count": 12,
            "partial_window_periods": [],
            "table_record_counts": repo_table_counts,
        })
    return {
        "schema_version": 2,
        "attempt_id": "attempt-query",
        "generated_at": "2026-09-27T10:00:00Z",
        "status": status,
        "provisional": True,
        "experiment_count": 1,
        "experiment_ids": ["experiment-2024"],
        "repository_count": 2,
        "run_count": 2,
        "summary_rows": 2,
        "monthly_metric_rows": 24,
        "stack": {"hive": "4.2.1", "hadoop": "3.4.1"},
        "record_counts": {
            "by_experiment": [{
                "experiment_id": "experiment-2024",
                "batch_id": "batch-2024",
                "window": window,
                "repository_count": 2,
                "run_count": 2,
                "summary_rows": 2,
                "monthly_metric_rows": 24,
                "partial_window_period_count": 0,
                "table_record_counts": table_counts,
            }],
            "by_repository": repo_counts,
        },
        "comparison": {
            "metric_fields": list(_HIVE_METRIC_FIELDS),
            "mismatch_count": 0,
            "mismatches": [],
            "source_hashes_unchanged": True,
            "source_hash_count": 80,
            "changed_hash_count": 0,
        },
    }


def _row(repo: str, run_id: str, period: str, **changes: Any) -> dict[str, Any]:
    year, month = map(int, period.split("-"))
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
    values: dict[str, Any] = {
        "repo": repo,
        "source_run_id": run_id,
        "period": period,
        "period_start": f"{year:04d}-{month:02d}-01T00:00:00Z",
        "period_end": f"{next_year:04d}-{next_month:02d}-01T00:00:00Z",
    }
    for field in _HIVE_METRIC_FIELDS:
        values[field] = None if field in {
            "pr_merge_rate", "issue_closed_median_days", "pr_merged_median_days"
        } else 0
    values.update(changes)
    return values


@pytest.fixture
def query_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    report_path = tmp_path / "reports" / "hive-v2" / "attempt-query.json"
    report_path.parent.mkdir(parents=True)
    report_path.write_text(json.dumps(_report()), encoding="utf-8")
    monkeypatch.setenv("REPORTS_ROOT", str(tmp_path / "reports"))
    monkeypatch.setenv("HIVE_QUERY_ENABLED", "true")
    monkeypatch.setenv("HIVE_QUERY_GATEWAY_URL", "http://127.0.0.1:18765")
    return report_path


def test_monthly_query_checks_partition_and_returns_two_series(
    query_report: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, str]] = []

    def fetch(**params: str) -> list[dict[str, Any]]:
        calls.append(params)
        repo = params["repo"]
        run_id = "run-main" if repo.endswith("main") else "run-compare"
        return [
            _row(repo, run_id, "2024-04", commit_count=4),
            _row(repo, run_id, "2024-03", commit_count=3),
        ]

    monkeypatch.setattr(hive_query, "_fetch_gateway_rows", fetch)
    response = client.get(
        "/api/v1/hive/monthly-metrics",
        params={
            "report_id": query_report.name,
            "experiment_id": "experiment-2024",
            "repo": "owner/main",
            "comparison_repo": "owner/compare",
            "start_period": "2024-03",
            "end_period": "2024-04",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["attempt_id"] == "attempt-query"
    assert payload["series"][0]["source_run_id"] == "run-main"
    assert [row["period"] for row in payload["series"][0]["items"]] == ["2024-03", "2024-04"]
    assert payload["series"][0]["items"][1]["commit_count"] == 4
    assert len(payload["series"]) == 2
    assert [call["attempt_id"] for call in calls] == ["attempt-query", "attempt-query"]
    assert all(call["experiment_id"] == "experiment-2024" for call in calls)


@pytest.mark.parametrize(
    "selection",
    [
        {"experiment_id": "other"},
        {"repo": "owner/unknown"},
        {"comparison_repo": "owner/main"},
        {"start_period": "2023-12"},
        {"end_period": "2025-01"},
        {"start_period": "2024-13"},
        {"start_period": "2024-06", "end_period": "2024-05"},
    ],
)
def test_invalid_query_selection_is_rejected_before_gateway_call(
    query_report: Path,
    monkeypatch: pytest.MonkeyPatch,
    selection: dict[str, str],
) -> None:
    monkeypatch.setattr(
        hive_query,
        "_fetch_gateway_rows",
        lambda **params: pytest.fail("gateway must not be called for invalid selection"),
    )
    params = {
        "report_id": query_report.name,
        "experiment_id": "experiment-2024",
        "repo": "owner/main",
        "comparison_repo": "owner/compare",
    }
    params.update(selection)
    response = client.get("/api/v1/hive/monthly-metrics", params=params)
    assert response.status_code == 400


def test_hive_query_disabled_by_default(
    query_report: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HIVE_QUERY_ENABLED", "false")
    response = client.get(
        "/api/v1/hive/monthly-metrics",
        params={"report_id": query_report.name, "experiment_id": "experiment-2024", "repo": "owner/main"},
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "Hive query service is disabled"


def test_failed_report_is_not_queryable(
    query_report: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    query_report.write_text(json.dumps(_report(status="failed")), encoding="utf-8")
    monkeypatch.setattr(
        hive_query,
        "_fetch_gateway_rows",
        lambda **params: pytest.fail("gateway must not be called for failed report"),
    )
    response = client.get(
        "/api/v1/hive/monthly-metrics",
        params={"report_id": query_report.name, "experiment_id": "experiment-2024", "repo": "owner/main"},
    )
    assert response.status_code == 409


@pytest.mark.parametrize(
    "comparison_changes",
    [
        pytest.param({"mismatch_count": 1}, id="metric-mismatch"),
        pytest.param({"source_hashes_unchanged": False}, id="changed-source-hash"),
    ],
)
def test_unverified_report_is_not_queryable(
    query_report: Path,
    monkeypatch: pytest.MonkeyPatch,
    comparison_changes: dict[str, Any],
) -> None:
    report = _report()
    report["comparison"].update(comparison_changes)
    query_report.write_text(json.dumps(report), encoding="utf-8")
    monkeypatch.setattr(
        hive_query,
        "_fetch_gateway_rows",
        lambda **params: pytest.fail("gateway must not be called for an unverified report"),
    )

    response = client.get(
        "/api/v1/hive/monthly-metrics",
        params={"report_id": query_report.name, "experiment_id": "experiment-2024", "repo": "owner/main"},
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    "invalid_case",
    [
        "missing-field", "extra-field", "duplicate-period", "out-of-range", "period-bounds",
        "negative-count", "invalid-rate", "negative-duration", "nonfinite-duration",
        "empty-duration-with-median", "sampled-duration-without-median",
        "rate-zero-denominator", "rate-mismatch",
    ],
)
def test_invalid_gateway_rows_are_rejected(
    query_report: Path,
    monkeypatch: pytest.MonkeyPatch,
    invalid_case: str,
) -> None:
    first = _row("owner/main", "run-main", "2024-01")
    rows = [first]
    if invalid_case == "missing-field":
        first.pop("commit_count")
    elif invalid_case == "extra-field":
        first["unexpected"] = 1
    elif invalid_case == "duplicate-period":
        rows.append(_row("owner/main", "run-main", "2024-01"))
    elif invalid_case == "out-of-range":
        rows[0] = _row("owner/main", "run-main", "2025-01")
    elif invalid_case == "period-bounds":
        first["period_end"] = "2024-02-02T00:00:00Z"
    elif invalid_case == "negative-count":
        first["commit_count"] = -1
    elif invalid_case == "invalid-rate":
        first["pr_merge_rate"] = 1.01
    elif invalid_case == "negative-duration":
        first["issue_closed_median_days"] = -0.5
    elif invalid_case == "nonfinite-duration":
        first["pr_merged_median_days"] = float("nan")
    elif invalid_case == "empty-duration-with-median":
        first["issue_closed_median_days"] = 0.0
    elif invalid_case == "sampled-duration-without-median":
        first["pr_merged_duration_sample_count"] = 1
    elif invalid_case == "rate-zero-denominator":
        first["pr_merge_rate"] = 0.0
    elif invalid_case == "rate-mismatch":
        first["pr_closed_count"] = 2
        first["pr_merged_count"] = 1
        first["pr_merge_rate"] = 0.6
    monkeypatch.setattr(hive_query, "_fetch_gateway_rows", lambda **params: rows)

    response = client.get(
        "/api/v1/hive/monthly-metrics",
        params={"report_id": query_report.name, "experiment_id": "experiment-2024", "repo": "owner/main"},
    )

    assert response.status_code == 502


def test_empty_gateway_result_is_a_valid_empty_series(
    query_report: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(hive_query, "_fetch_gateway_rows", lambda **params: [])

    response = client.get(
        "/api/v1/hive/monthly-metrics",
        params={"report_id": query_report.name, "experiment_id": "experiment-2024", "repo": "owner/main"},
    )

    assert response.status_code == 200
    assert response.json()["series"][0]["period_count"] == 0
    assert response.json()["series"][0]["items"] == []


def test_invalid_gateway_row_identity_is_rejected(
    query_report: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        hive_query,
        "_fetch_gateway_rows",
        lambda **params: [_row("other/repo", "run-main", "2024-01")],
    )
    response = client.get(
        "/api/v1/hive/monthly-metrics",
        params={"report_id": query_report.name, "experiment_id": "experiment-2024", "repo": "owner/main"},
    )
    assert response.status_code == 502
    assert "other/repo" not in response.text


def test_gateway_timeout_is_safely_reported(
    query_report: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def timeout(*args: Any, **kwargs: Any) -> None:
        raise TimeoutError("secret token and local path")

    monkeypatch.setattr(hive_query, "build_opener", lambda *handlers: _TimeoutOpener())
    response = client.get(
        "/api/v1/hive/monthly-metrics",
        params={"report_id": query_report.name, "experiment_id": "experiment-2024", "repo": "owner/main"},
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "Hive query service is unavailable"
    assert "secret" not in response.text


class _TimeoutOpener:
    def open(self, request: Any, timeout: float) -> None:
        raise TimeoutError("secret token and local path")


def test_gateway_opener_disables_proxies_and_redirects(
    query_report: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_handlers: list[Any] = []

    class _Opener:
        def open(self, request: Any, timeout: float) -> Any:
            assert request.full_url.startswith("http://127.0.0.1:18765/")
            return _JsonResponse({"items": [_row("owner/main", "run-main", "2024-01")]})

    monkeypatch.setattr(
        hive_query,
        "build_opener",
        lambda *handlers: (captured_handlers.extend(handlers) or _Opener()),
    )
    response = client.get(
        "/api/v1/hive/monthly-metrics",
        params={"report_id": query_report.name, "experiment_id": "experiment-2024", "repo": "owner/main"},
    )
    assert response.status_code == 200
    assert any(isinstance(handler, hive_query.ProxyHandler) and handler.proxies == {} for handler in captured_handlers)
    assert any(isinstance(handler, hive_query._NoRedirectHandler) for handler in captured_handlers)


class _JsonResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def __enter__(self) -> "_JsonResponse":
        return self

    def __exit__(self, *args: Any) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        return self._body[:size]


def test_query_rejects_report_path_traversal(
    query_report: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        hive_query,
        "_fetch_gateway_rows",
        lambda **params: pytest.fail("gateway must not be called for an unsafe report id"),
    )
    response = client.get(
        "/api/v1/hive/monthly-metrics",
        params={"report_id": "..%2Fsecret.json", "experiment_id": "experiment-2024", "repo": "owner/main"},
    )
    assert response.status_code == 400


@pytest.mark.parametrize(
    "url",
    [
        "http://example.invalid:18765",
        "http://localhost:18765",
        "http://127.0.0.1:18766",
        "https://127.0.0.1:18765",
    ],
)
def test_gateway_url_must_be_local(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    monkeypatch.setenv("HIVE_QUERY_GATEWAY_URL", url)
    with pytest.raises(Exception) as error:
        hive_query._gateway_url()
    assert str(error.value) == "Hive query service is unavailable"
