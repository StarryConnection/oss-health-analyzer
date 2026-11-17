import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from project_health.application import proposal_trend_snapshots as snapshots


def test_round_trip_and_legacy_empty(tmp_path):
    assert snapshots.list_snapshots(tmp_path) == ([], False, 0)
    body = {"project": {"id": "synthetic"}, "values": [1, None, 0.5]}
    result = {"months": [{"score": 42}], "experimental": True}
    snapshot_id = snapshots.save_snapshot(tmp_path, body, result)
    doc = snapshots.load_snapshot(tmp_path, snapshot_id)
    assert doc["request"] == body and doc["response"] == result
    assert doc["snapshot_id"] == snapshot_id and doc["version"] == 1
    assert doc["created_at"].endswith("+00:00") and len(doc["sha256"]) == 64
    assert snapshots.list_snapshots(tmp_path) == ([{"snapshot_id": snapshot_id, "created_at": doc["created_at"],
                                                    "request": {"workspace_id": None}, "mode": "single"}], False, 0)


def test_tampered_unknown_and_invalid_id(tmp_path):
    snapshot_id = snapshots.save_snapshot(tmp_path, {}, {"score": 5})
    path = tmp_path / "data" / "reports" / "proposal_fixed_trend" / (snapshot_id + ".json")
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["response"]["score"] = 7
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError):
        snapshots.load_snapshot(tmp_path, snapshot_id)
    assert snapshots.list_snapshots(tmp_path) == ([], False, 1)
    doc["version"] = 2
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError):
        snapshots.load_snapshot(tmp_path, snapshot_id)
    for invalid in ("../escape", "A" * 32, "x" * 32, 12):
        with pytest.raises(ValueError):
            snapshots.load_snapshot(tmp_path, invalid)


def test_bounds_and_types(tmp_path, monkeypatch):
    for value in (float("nan"), float("inf"), {1: "wrong"}, object()):
        with pytest.raises(ValueError):
            snapshots.save_snapshot(tmp_path, {"bad": value}, {})
    nested = []
    for _ in range(snapshots.MAX_DEPTH + 2):
        nested = [nested]
    with pytest.raises(ValueError):
        snapshots.save_snapshot(tmp_path, {"deep": nested}, {})
    monkeypatch.setattr(snapshots, "MAX_SNAPSHOT_BYTES", 512)
    with pytest.raises(ValueError):
        snapshots.save_snapshot(tmp_path, {"large": "x" * 1000}, {})
    snapshot_id = snapshots.save_snapshot(tmp_path, {}, {})
    path = tmp_path / "data" / "reports" / "proposal_fixed_trend" / (snapshot_id + ".json")
    path.write_bytes(b"x" * 513)
    with pytest.raises(ValueError):
        snapshots.load_snapshot(tmp_path, snapshot_id)


def test_concurrent_collision_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.setattr(snapshots.secrets, "token_hex", lambda _: "a" * 32)
    def attempt(n):
        try:
            return snapshots.save_snapshot(tmp_path, {"n": n}, {"n": n})
        except FileExistsError:
            return None
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(8)))
    assert results.count("a" * 32) == 1
    doc = snapshots.load_snapshot(tmp_path, "a" * 32)
    assert doc["request"]["n"] == doc["response"]["n"]
    directory = tmp_path / "data" / "reports" / "proposal_fixed_trend"
    assert [path.name for path in directory.iterdir()] == ["a" * 32 + ".json"]


def test_directory_and_file_symlinks_rejected(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    data = tmp_path / "workspace"
    data.mkdir()
    try:
        (data / "data").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises((ValueError, RuntimeError)):
        snapshots.save_snapshot(data, {}, {})
    assert list(outside.iterdir()) == []
    workspace = tmp_path / "other"
    workspace.mkdir()
    snapshot_id = snapshots.save_snapshot(workspace, {}, {})
    directory = workspace / "data" / "reports" / "proposal_fixed_trend"
    target = directory / (snapshot_id + ".json")
    target.unlink()
    target.symlink_to(outside / "missing")
    with pytest.raises((ValueError, OSError, RuntimeError)):
        snapshots.load_snapshot(workspace, snapshot_id)
    assert snapshots.list_snapshots(workspace) == ([], False, 1)


def test_reparse_guard_and_bounded_listing(tmp_path, monkeypatch):
    from project_health.application import curated_import
    original = curated_import._is_link_or_junction
    monkeypatch.setattr(curated_import, "_is_link_or_junction",
                        lambda path: path.name == "reports" or original(path))
    with pytest.raises(ValueError):
        snapshots.save_snapshot(tmp_path, {}, {})
    monkeypatch.setattr(curated_import, "_is_link_or_junction", original)
    for n in range(4):
        snapshots.save_snapshot(tmp_path, {"n": n}, {})
    monkeypatch.setattr(snapshots, "MAX_SCAN", 2)
    monkeypatch.setattr(snapshots, "MAX_LIST", 1)
    items, truncated, skipped = snapshots.list_snapshots(tmp_path)
    assert len(items) == 1 and truncated and skipped == 0


def test_list_budget_and_compact_summaries(tmp_path, monkeypatch):
    first = snapshots.save_snapshot(tmp_path, {"workspace_id": "workspace-test", "projects": []}, {"large": "x" * 4000})
    snapshots.save_snapshot(tmp_path, {"workspace_id": "workspace-test"}, {"large": "x" * 4000})
    directory = tmp_path / "data" / "reports" / "proposal_fixed_trend"
    sizes = [(p.stat().st_size + 1) for p in directory.iterdir()]
    monkeypatch.setattr(snapshots, "MAX_LIST_BYTES", max(sizes))
    items, truncated, skipped = snapshots.list_snapshots(tmp_path)
    assert len(items) == 1 and truncated and skipped == 0
    assert set(items[0]) == {"snapshot_id", "created_at", "request", "mode"}
    assert items[0]["request"] == {"workspace_id": "workspace-test"}
    assert items[0]["mode"] == ("compare" if items[0]["snapshot_id"] == first else "single")


def test_twenty_project_real_trend_at_supported_scale(tmp_path):
    from project_health.analytics.proposal_ahp import DIMENSIONS
    from project_health.analytics.proposal_fixed_trend import evaluate_fixed_trend

    spec = {"count_metric": False, "reverse": False, "iqr_lower": 0, "iqr_upper": 100,
            "reference_min": 0, "reference_max": 100}
    dimensions = {name: [{"metric": f"{name}_{i}", **spec} for i in range(14)]
                  for name in DIMENSIONS}
    months = [{"period": f"{year}-{month:02d}",
               "values": {name: {item["metric"]: 50 for item in dimensions[name]}
                          for name in DIMENSIONS}}
              for year in (2024, 2025) for month in range(1, 13)]
    data = {"baseline_id": "synthetic", "baseline_end": "2023-12",
            "baseline_source": "synthetic", "dimensions": dimensions, "months": months,
            "allow_imputed": True, "stable_threshold": 2, "fast_decline_threshold": 5}
    response = {"projects": [{"project_id": f"synthetic-{i}", "result": evaluate_fixed_trend(data)}
                             for i in range(20)]}
    request = {"workspace_id": "synthetic-workspace", "projects": list(range(20)), "dimensions": dimensions}
    snapshot_id = snapshots.save_snapshot(tmp_path, request, response)
    path = tmp_path / "data" / "reports" / "proposal_fixed_trend" / (snapshot_id + ".json")
    assert 4 * 1024 * 1024 < path.stat().st_size < snapshots.MAX_SNAPSHOT_BYTES
    doc = snapshots.load_snapshot(tmp_path, snapshot_id)
    assert doc["request"] == request and doc["response"] == response
    items, truncated, skipped = snapshots.list_snapshots(tmp_path)
    assert len(items) == 1 and not truncated and skipped == 0
    assert items[0]["snapshot_id"] == snapshot_id and items[0]["mode"] == "compare"
