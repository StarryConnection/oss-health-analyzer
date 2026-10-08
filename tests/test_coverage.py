from __future__ import annotations

from typing import Any

import pytest

from project_health.analytics.coverage import build_coverage, validate_source


RESOURCE_NAMES = ("commits", "issues", "pull_requests", "contributors", "releases")


def _source(
    start: str = "2025-01-01T00:00:00Z",
    end_exclusive: str = "2025-04-01T00:00:00Z",
    *,
    invalid_resource: str | None = None,
) -> dict[str, Any]:
    resources: dict[str, Any] = {}
    for name in RESOURCE_NAMES:
        invalid = 1 if name == invalid_resource else 0
        resources[name] = {
            "collection": {
                "status": "success",
                "page_count": 1,
                "fetched": 2 if invalid else 1,
                "written": 2 if invalid else 1,
                "skipped": 0,
            },
            "processing": {
                "status": "success",
                "input_records": 2 if invalid else 1,
                "written": 1,
                "invalid": invalid,
                "duplicates": 0,
                "skipped": invalid,
                "invalid_reasons": {"invalid_timestamp": 1} if invalid else {},
            },
        }
    return {
        "schema_version": 1,
        "requested_window": {"start": start, "end_exclusive": end_exclusive},
        "resources": resources,
    }


def _summary(source: dict[str, Any] | None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "schema_version": 1,
        "repo": "example/project",
        "source_run_id": "run-001",
    }
    if source is not None:
        result["source"] = source
    return result


def test_build_coverage_unions_window_months_and_metric_months_without_filling_values() -> None:
    summary = _summary(
        _source("2025-01-15T00:00:00Z", "2025-04-01T00:00:00Z")
    )
    rows = [{"period": "2025-01"}, {"period": "2025-03"}]

    coverage = build_coverage(summary, rows)

    assert coverage["version"] == 1
    assert coverage["status"] == "partial"
    assert [period["period"] for period in coverage["periods"]] == [
        "2025-01",
        "2025-02",
        "2025-03",
    ]
    assert [period["window_status"] for period in coverage["periods"]] == [
        "partial",
        "full",
        "full",
    ]
    assert [period["has_metrics"] for period in coverage["periods"]] == [
        True,
        False,
        True,
    ]
    assert "no_materialized_metrics" in coverage["periods"][1]["reasons"]
    assert "value" not in coverage["periods"][1]


def test_known_full_window_can_have_no_monthly_metrics() -> None:
    coverage = build_coverage(_summary(_source()), [])

    assert coverage["status"] == "full"
    assert len(coverage["periods"]) == 3
    assert all(period["status"] == "full" for period in coverage["periods"])
    assert all(not period["has_metrics"] for period in coverage["periods"])


def test_legacy_summary_does_not_infer_window_from_observed_metrics() -> None:
    coverage = build_coverage(
        _summary(None), [{"period": "2025-02"}, {"period": "2025-04"}]
    )

    assert coverage["requested_window"] is None
    assert coverage["status"] == "unknown"
    assert [period["period"] for period in coverage["periods"]] == [
        "2025-02",
        "2025-04",
    ]
    assert all(period["window_status"] == "unknown" for period in coverage["periods"])
    assert all(period["status"] == "unknown" for period in coverage["periods"])


def test_invalid_normalized_records_make_coverage_partial() -> None:
    coverage = build_coverage(
        _summary(_source(invalid_resource="issues")), [{"period": "2025-02"}]
    )

    assert coverage["status"] == "partial"
    assert coverage["resources"]["issues"]["status"] == "partial"
    assert coverage["resources"]["issues"]["processing"]["invalid"] == 1
    assert "invalid_records_excluded" in coverage["periods"][1]["reasons"]
    assert {
        "code": "invalid_records_excluded",
        "resource": "issues",
        "count": 1,
    } in coverage["limitations"]


def test_metric_outside_window_is_preserved_and_marked_missing_coverage() -> None:
    coverage = build_coverage(
        _summary(_source("2025-01-01T00:00:00Z", "2025-02-01T00:00:00Z")),
        [{"period": "2025-02"}],
    )

    assert [period["period"] for period in coverage["periods"]] == [
        "2025-01",
        "2025-02",
    ]
    assert coverage["periods"][0]["status"] == "full"
    assert coverage["periods"][0]["has_metrics"] is False
    assert coverage["periods"][1]["status"] == "missing"
    assert coverage["periods"][1]["has_metrics"] is True
    assert "outside_requested_window" in coverage["periods"][1]["reasons"]
    assert coverage["status"] == "partial"


def test_filtered_window_status_reflects_only_selected_months() -> None:
    coverage = build_coverage(
        _summary(_source("2025-02-01T00:00:00Z", "2025-04-01T00:00:00Z")),
        [{"period": "2025-01"}, {"period": "2025-02"}],
        start_period="2025-01",
        end_period="2025-01",
    )

    assert [period["period"] for period in coverage["periods"]] == ["2025-01"]
    assert coverage["status"] == "missing"


def test_filter_without_matching_months_is_missing_for_known_source() -> None:
    coverage = build_coverage(
        _summary(_source("2025-02-01T00:00:00Z", "2025-04-01T00:00:00Z")),
        [],
        start_period="2025-07",
        end_period="2025-08",
    )

    assert coverage["periods"] == []
    assert coverage["status"] == "missing"


def test_period_filters_are_applied_without_changing_requested_window() -> None:
    coverage = build_coverage(
        _summary(_source()),
        [{"period": "2025-01"}, {"period": "2025-03"}],
        start_period="2025-02",
        end_period="2025-03",
    )

    assert coverage["requested_window"] == _source()["requested_window"]
    assert [period["period"] for period in coverage["periods"]] == [
        "2025-02",
        "2025-03",
    ]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda source: source.update(extra=True),
        lambda source: source.update(schema_version=2),
        lambda source: source.update(schema_version=True),
        lambda source: source["resources"]["commits"]["collection"].update(
            page_count=0
        ),
        lambda source: source["resources"]["commits"]["processing"].update(
            invalid=1
        ),
        lambda source: source["resources"]["commits"]["processing"].update(
            invalid_reasons={"untrusted_text": 1}
        ),
    ],
)
def test_source_validator_rejects_unknown_or_inconsistent_contracts(mutate) -> None:
    source = _source()
    mutate(source)

    with pytest.raises(ValueError):
        validate_source(source)


def test_source_validator_bounds_metric_range_and_coverage_month_expansion() -> None:
    end_at_unsupported_month = _source(
        "9999-11-01T00:00:00Z", "9999-12-02T00:00:00Z"
    )
    with pytest.raises(ValueError, match="metric range"):
        validate_source(end_at_unsupported_month)

    too_many_months = _source("0001-01-01T00:00:00Z", "0101-02-01T00:00:00Z")
    with pytest.raises(ValueError, match="coverage range"):
        validate_source(too_many_months)

    with pytest.raises(ValueError, match="metric range"):
        build_coverage(_summary(None), [{"period": "9999-12"}])


def test_reverse_period_filter_is_rejected() -> None:
    with pytest.raises(ValueError, match="must not be after"):
        build_coverage(
            _summary(_source()), [], start_period="2025-03", end_period="2025-01"
        )
