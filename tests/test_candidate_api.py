from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from project_health.analytics.candidate_health import build_candidate_result
from project_health.analytics.health import calculate_health, load_model_config
from project_health.api.main import app
from project_health.platforms import repository_identity
from test_health_candidate import (
    _row,
    _summary,
    _v1_source,
    _v2_rows,
    _v2_source,
    _v2_summary,
)
from test_platform_application import READ, client_for


_PUBLIC_CLIENT = TestClient(app)


def _write_v1_candidate_run(root: Path, *, candidate: bool = True) -> Path:
    periods = [f"2026-{month:02d}" for month in range(1, 5)]
    rows = [_row(period, commit_count=month * 10) for month, period in enumerate(periods, 1)]
    summary = _summary(rows, source=_v1_source(end="2026-05-01T00:00:00Z"))
    summary["totals"] = {
        "commit_count": sum(row["commit_count"] for row in rows),
        "issue_opened_count": sum(row["issue_opened_count"] for row in rows),
        "issue_closed_count": sum(row["issue_closed_count"] for row in rows),
        "pr_opened_count": sum(row["pr_opened_count"] for row in rows),
        "pr_closed_count": sum(row["pr_closed_count"] for row in rows),
        "pr_merged_count": sum(row["pr_merged_count"] for row in rows),
        "release_count": sum(row["release_count"] for row in rows),
        "pr_merge_rate": None,
        "active_contributor_peak": max(row["active_contributor_count"] for row in rows),
        "issue_closed_duration_sample_count": sum(row["issue_closed_duration_sample_count"] for row in rows),
        "pr_merged_duration_sample_count": sum(row["pr_merged_duration_sample_count"] for row in rows),
    }
    summary["snapshot"] = {
        "contributor_count": 5,
        "contribution_total": 50,
        "collected_at": None,
    }
    run_dir = root / "example__project" / "run-candidate"
    run_dir.mkdir(parents=True)
    (run_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    (run_dir / "metrics.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    calculate_health(run_dir)
    if candidate:
        document = build_candidate_result(summary, rows, load_model_config("candidate-v1"))
        (run_dir / "health-candidate-v1.json").write_text(
            json.dumps(document, ensure_ascii=False, allow_nan=False), encoding="utf-8"
        )
    return run_dir


def test_v1_candidate_health_and_filtered_history_explanation_use_complete_metrics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "curated"
    run_dir = _write_v1_candidate_run(root)
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))
    monkeypatch.setenv("API_DATA_BACKEND", "files")

    listed = _PUBLIC_CLIENT.get("/api/v1/runs")
    assert listed.status_code == 200, listed.text
    assert listed.json()["items"][0]["candidate_health_available"] is True
    path = "/api/v1/projects/example/project/runs/run-candidate/health"
    health = _PUBLIC_CLIENT.get(
        path,
        params={"model": "candidate-v1", "start_period": "2026-04", "end_period": "2026-04"},
    )
    assert health.status_code == 200, health.text
    selected = health.json()
    assert selected["model"]["name"] == "candidate-v1"
    assert selected["period_count"] == 1
    assert selected["periods"][0]["evidence"]["history_basis"]["periods"] == [
        "2026-01", "2026-02", "2026-03"
    ]

    explanation = _PUBLIC_CLIENT.get(
        "/api/v1/projects/example/project/runs/run-candidate/health-explanation",
        params={"model": "candidate-v1", "start_period": "2026-04", "end_period": "2026-04"},
    )
    assert explanation.status_code == 200, explanation.text
    detail = explanation.json()
    assert detail["model_id"] == "candidate-v1"
    assert detail["periods"][0]["period"] == "2026-04"
    assert detail["periods"][0]["available"] is True
    assert detail["periods"][0]["score"] == selected["periods"][0]["score"]

    default_model = _PUBLIC_CLIENT.get(path)
    assert default_model.status_code == 200
    assert default_model.json()["model"]["name"] == "baseline-v1"
    assert (run_dir / "health.json").is_file()


def test_unknown_source_multimonth_candidate_is_readable_but_unscored(tmp_path, monkeypatch):
    root = tmp_path / "curated"
    run_dir = _write_v1_candidate_run(root)
    path = run_dir / "summary.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    del summary["source"]
    path.write_text(json.dumps(summary), encoding="utf-8")
    rows = [json.loads(line) for line in (run_dir / "metrics.jsonl").read_text(encoding="utf-8").splitlines()]
    document = build_candidate_result(summary, rows, load_model_config("candidate-v1"))
    (run_dir / "health-candidate-v1.json").write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    assert _PUBLIC_CLIENT.get("/api/v1/runs").status_code == 200
    base = "/api/v1/projects/example/project/runs/run-candidate/"
    params = {"model": "candidate-v1", "start_period": "2026-04", "end_period": "2026-04"}
    health = _PUBLIC_CLIENT.get(base + "health", params=params)
    assert health.status_code == 200, health.text
    assert health.json()["periods"][0]["score"] is None
    explanation = _PUBLIC_CLIENT.get(base + "health-explanation", params=params)
    assert explanation.status_code == 200, explanation.text
    assert explanation.json()["periods"][0]["available"] is True


def test_candidate_optional_flag_does_not_remove_legacy_null_date_boundaries(monkeypatch):
    from project_health.api import main
    legacy = {"repo": "example/empty", "source_run_id": "empty", "period_start": None,
              "period_end": None, "period_count": 0, "health_available": False}
    monkeypatch.setattr(main, "list_runs", lambda: [legacy])
    response = _PUBLIC_CLIENT.get("/api/v1/runs")
    assert response.status_code == 200
    assert response.json()["items"] == [{**legacy, "coverage_status": "unknown"}]


def test_candidate_absence_is_404_and_reported_without_changing_old_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "curated"
    _write_v1_candidate_run(root, candidate=False)
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))
    monkeypatch.setenv("API_DATA_BACKEND", "files")

    listed = _PUBLIC_CLIENT.get("/api/v1/runs")
    assert listed.status_code == 200, listed.text
    item = listed.json()["items"][0]
    assert item["health_available"] is True
    assert item.get("candidate_health_available", False) is False
    missing = _PUBLIC_CLIENT.get(
        "/api/v1/projects/example/project/runs/run-candidate/health",
        params={"model": "candidate-v1"},
    )
    assert missing.status_code == 404


@pytest.mark.parametrize("tamper", ["parameters", "score", "history", "evidence", "unknown"])
def test_candidate_api_rejects_rebuilt_evidence_tampering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tamper: str
) -> None:
    root = tmp_path / "curated"
    run_dir = _write_v1_candidate_run(root)
    path = run_dir / "health-candidate-v1.json"
    original = json.loads(path.read_text(encoding="utf-8"))
    changed = deepcopy(original)
    if tamper == "parameters":
        changed["model"]["candidate_scoring"]["minimum_weight"] = 0.8
    elif tamper == "score":
        changed["periods"][-1]["score"] = 0.0
    elif tamper == "history":
        changed["periods"][-1]["evidence"]["history_basis"]["median"] += 1
    elif tamper == "evidence":
        changed["periods"][-1]["evidence"]["subitems"]["commit_count"]["score"] = 1
    else:
        changed["unexpected"] = True
    path.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))
    monkeypatch.setenv("API_DATA_BACKEND", "files")

    response = _PUBLIC_CLIENT.get(
        "/api/v1/projects/example/project/runs/run-candidate/health",
        params={"model": "candidate-v1"},
    )
    assert response.status_code == 500
    # Listing cannot disguise a present but invalid candidate as an absent one.
    assert _PUBLIC_CLIENT.get("/api/v1/runs").status_code == 500


def test_candidate_api_rejects_duplicate_json_keys_as_bad_not_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "curated"
    run_dir = _write_v1_candidate_run(root)
    path = run_dir / "health-candidate-v1.json"
    text = path.read_text(encoding="utf-8")
    path.write_text(text[:-1] + ',"provisional":true}', encoding="utf-8")
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))
    monkeypatch.setenv("API_DATA_BACKEND", "files")

    response = _PUBLIC_CLIENT.get(
        "/api/v1/projects/example/project/runs/run-candidate/health",
        params={"model": "candidate-v1"},
    )
    assert response.status_code == 500


def test_v2_candidate_is_available_only_through_guarded_platform_route(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    identity = repository_identity("gitee", "https://gitee.com", "27", "acme/demo")
    periods = [f"2025-{month:02d}" for month in range(1, 5)]
    rows = _v2_rows(periods, identity)
    summary = _v2_summary(
        rows,
        _v2_source("2025-01-01T00:00:00Z", "2025-05-01T00:00:00Z"),
        identity,
    )
    summary["totals"] = {
        "commit_count": 40,
        "issue_opened_count": 40,
        "issue_closed_count": 0,
        "pr_opened_count": 40,
        "pr_closed_count": 0,
        "pr_merged_count": 0,
        "pr_merge_rate": None,
        "release_count": 4,
        "active_contributor_peak": 5,
        "issue_closed_duration_sample_count": 0,
        "pr_merged_duration_sample_count": 0,
    }
    summary["snapshot"] = {
        "contributor_count": 5,
        "contribution_total": 50,
        "collected_at": None,
    }
    run_dir = tmp_path / "data/curated" / identity["repository_id"] / "run-candidate"
    run_dir.mkdir(parents=True)
    (run_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    (run_dir / "metrics.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    candidate = build_candidate_result(summary, rows, load_model_config("candidate-v1"))
    (run_dir / "health-candidate-v1.json").write_text(
        json.dumps(candidate, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    repository_id = summary["repository_identity"]["repository_id"]
    client, _ = client_for(tmp_path)
    base = f"/api/v1/control/repositories/{repository_id}/runs/{run_dir.name}"

    with client:
        assert client.get("/api/v1/control/runs").status_code == 401
        listed = client.get("/api/v1/control/runs", headers=READ)
        assert listed.status_code == 200, listed.text
        item = listed.json()["items"][0]
        assert item["candidate_health_available"] is True
        unauthorized = client.get(base + "/health", params={"model": "candidate-v1"})
        assert unauthorized.status_code == 401
        health = client.get(
            base + "/health",
            params={"model": "candidate-v1", "start_period": "2025-04", "end_period": "2025-04"},
            headers=READ,
        )
        assert health.status_code == 200, health.text
        assert health.json()["model"]["name"] == "candidate-v1"
        assert health.json()["schema_version"] == 2
        assert health.json()["periods"][0]["evidence"]["history_basis"]["periods"] == [
            "2025-01", "2025-02", "2025-03"
        ]
        explanation = client.get(
            base + "/health-explanation",
            params={"model": "candidate-v1", "start_period": "2025-04", "end_period": "2025-04"},
            headers=READ,
        )
        assert explanation.status_code == 200, explanation.text
        assert explanation.json()["model_id"] == "candidate-v1"
        assert explanation.json()["periods"][0]["period"] == "2025-04"
        # Lock the independent v2 reader's present-but-invalid vs absent rule.
        candidate_path = run_dir / "health-candidate-v1.json"
        for change in ("score", "history", "duplicate"):
            changed = deepcopy(candidate)
            if change == "score":
                changed["periods"][0]["score"] = 0.0
            elif change == "history":
                changed["periods"][-1]["evidence"]["history_basis"]["median"] += 1
            text = json.dumps(changed)
            if change == "duplicate":
                text = text[:-1] + ',"provisional":true}'
            candidate_path.write_text(text, encoding="utf-8")
            assert client.get(base + "/health", params={"model": "candidate-v1"}, headers=READ).status_code == 500
            assert client.get(base + "/health-explanation", params={"model": "candidate-v1"}, headers=READ).status_code == 500
            assert client.get("/api/v1/control/runs", headers=READ).status_code == 500
