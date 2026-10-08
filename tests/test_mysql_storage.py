from __future__ import annotations

import json
from pathlib import Path
import sys
from types import ModuleType
from typing import Any

import pytest

from project_health.api import curated, reports
from project_health.storage import importer, mysql_store


def _install_connector(
    monkeypatch: pytest.MonkeyPatch,
    connect: Any,
) -> None:
    mysql_module = ModuleType("mysql")
    connector_module = ModuleType("mysql.connector")
    connector_module.connect = connect  # type: ignore[attr-defined]
    mysql_module.connector = connector_module  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "mysql", mysql_module)
    monkeypatch.setitem(sys.modules, "mysql.connector", connector_module)


def _summary(repo: str = "example/project", run_id: str = "run-001") -> dict[str, Any]:
    return {
        "schema_version": 1,
        "repo": repo,
        "source_run_id": run_id,
        "generated_at": "2026-09-26T00:00:00Z",
        "granularity": "month",
        "period_start": "2025-01-01T00:00:00Z",
        "period_end": "2025-02-01T00:00:00Z",
        "period_count": 1,
        "totals": {
            "pr_closed_count": 0,
            "pr_merged_count": 0,
            "pr_merge_rate": None,
        },
        "snapshot": {"contributor_count": 1, "contribution_total": 2},
    }


def _metric() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "repo": "example/project",
        "source_run_id": "run-001",
        "period": "2025-01",
        "period_start": "2025-01-01T00:00:00Z",
        "period_end": "2025-02-01T00:00:00Z",
        "commit_count": 2,
        "issue_opened_count": 0,
        "issue_closed_count": 0,
        "pr_opened_count": 0,
        "pr_closed_count": 0,
        "pr_merged_count": 0,
        "pr_merge_rate": None,
        "active_contributor_count": 1,
        "release_count": 0,
        "issue_closed_duration_sample_count": 0,
        "issue_closed_median_days": None,
        "pr_merged_duration_sample_count": 0,
        "pr_merged_median_days": None,
    }


def _source_metadata() -> dict[str, Any]:
    resources: dict[str, Any] = {}
    for name in (
        "commits",
        "issues",
        "pull_requests",
        "contributors",
        "releases",
    ):
        resources[name] = {
            "collection": {
                "status": "success",
                "page_count": 1,
                "fetched": 0,
                "written": 0,
                "skipped": 0,
            },
            "processing": {
                "status": "success",
                "input_records": 0,
                "written": 0,
                "invalid": 0,
                "duplicates": 0,
                "skipped": 0,
                "invalid_reasons": {},
            },
        }
    return {
        "schema_version": 1,
        "requested_window": {
            "start": "2025-01-01T00:00:00Z",
            "end_exclusive": "2025-04-01T00:00:00Z",
        },
        "resources": resources,
    }


def _empty_summary(run_id: str, *, with_source: bool) -> dict[str, Any]:
    summary = _summary(run_id=run_id)
    summary["period_start"] = None
    summary["period_end"] = None
    summary["period_count"] = 0
    if with_source:
        summary["source"] = _source_metadata()
    return summary


def _experiment_report() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "experiment_id": "sample-v1",
        "batch_id": "batch-001",
        "generated_at": "2026-09-26T00:00:00Z",
        "provisional": True,
        "status": "success",
        "window": {
            "since": "2025-01-01",
            "until": "2025-12-31",
            "start": "2025-01-01T00:00:00Z",
            "end_exclusive": "2026-01-01T00:00:00Z",
        },
        "repository_count": 1,
        "eligible_repository_count": 1,
        "excluded_repository_count": 0,
        "items": [],
        "comparison": {},
    }


def _annotation_report() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "experiment_id": "sample-v1",
        "batch_id": "batch-001",
        "generated_at": "2026-09-26T00:00:00Z",
        "provisional": True,
        "status": "success",
        "usable_for_calibration": True,
        "cohort": {"repository_count": 1, "period_count": 1},
        "readiness": {},
        "coverage": {"annotated_sample_count": 1},
        "agreement": {},
        "models": {},
        "comparison": {},
        "items": [
            {
                "repo": "example/project",
                "period": "2025-01",
                "consensus_level": "stable",
                "annotator": "private person",
                "reason": "private reason",
            }
        ],
    }


def _write_run(root: Path, run_id: str = "run-001") -> Path:
    run_dir = root / "example__project" / run_id
    run_dir.mkdir(parents=True)
    (run_dir / "summary.json").write_text(
        json.dumps(_summary(run_id=run_id)), encoding="utf-8"
    )
    (run_dir / "metrics.jsonl").write_text(
        json.dumps(_metric()) + "\n", encoding="utf-8"
    )
    return run_dir


class _MemoryImportStore:
    def __init__(self) -> None:
        self.runs: dict[tuple[str, str], str] = {}
        self.reports: dict[tuple[str, str], str] = {}

    def save_run(self, **item: Any) -> str:
        key = item["repo"], item["run_id"]
        return self._save(self.runs, key, item["fingerprint"])

    def save_report(self, **item: Any) -> str:
        key = item["report_type"], item["report_id"]
        return self._save(self.reports, key, item["fingerprint"])

    @staticmethod
    def _save(target: dict[Any, str], key: Any, fingerprint: str) -> str:
        if key in target:
            if target[key] != fingerprint:
                raise mysql_store.IdentityConflict("identity conflict")
            return "unchanged"
        target[key] = fingerprint
        return "imported"


def test_import_is_idempotent_and_only_stores_public_report_projection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    curated_root = tmp_path / "curated"
    run_dir = _write_run(curated_root)
    reports_root = tmp_path / "reports"
    experiment_path = reports_root / "experiments" / "sample.json"
    annotation_path = reports_root / "annotations" / "labels.json"
    experiment_path.parent.mkdir(parents=True)
    annotation_path.parent.mkdir(parents=True)
    experiment_path.write_text(json.dumps(_experiment_report()), encoding="utf-8")
    annotation_path.write_text(json.dumps(_annotation_report()), encoding="utf-8")
    original = {
        path: path.read_bytes()
        for path in (run_dir / "summary.json", run_dir / "metrics.jsonl", experiment_path, annotation_path)
    }
    store = _MemoryImportStore()
    monkeypatch.setattr(mysql_store, "check_schema", lambda: None)
    monkeypatch.setattr(mysql_store, "save_run", store.save_run)
    monkeypatch.setattr(mysql_store, "save_report", store.save_report)

    first = importer.import_sources(curated_root, reports_root)
    second = importer.import_sources(curated_root, reports_root)

    assert first["curated"] == {"imported": 1, "unchanged": 0, "skipped": 0, "failed": 0}
    assert first["reports"] == {"imported": 2, "unchanged": 0, "skipped": 0, "failed": 0}
    assert second["curated"]["unchanged"] == 1
    assert second["reports"]["unchanged"] == 2
    stored_report = reports._public_annotation_report(
        "labels.json", _annotation_report()
    )
    assert "annotator" not in json.dumps(stored_report)
    assert "private reason" not in json.dumps(stored_report)
    assert {path: path.read_bytes() for path in original} == original


def test_import_isolates_invalid_objects_and_rejects_identity_changes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    curated_root = tmp_path / "curated"
    good = _write_run(curated_root)
    bad = curated_root / "other__repo" / "bad-run"
    bad.mkdir(parents=True)
    (bad / "summary.json").write_text("not-json", encoding="utf-8")
    (bad / "metrics.jsonl").write_text("", encoding="utf-8")
    reports_root = tmp_path / "reports"
    valid_report = reports_root / "experiments" / "valid.json"
    invalid_report = reports_root / "experiments" / "invalid.json"
    valid_report.parent.mkdir(parents=True)
    valid_report.write_text(json.dumps(_experiment_report()), encoding="utf-8")
    invalid_report.write_text("broken", encoding="utf-8")
    store = _MemoryImportStore()
    monkeypatch.setattr(mysql_store, "check_schema", lambda: None)
    monkeypatch.setattr(mysql_store, "save_run", store.save_run)
    monkeypatch.setattr(mysql_store, "save_report", store.save_report)

    result = importer.import_sources(curated_root, reports_root)
    assert result["curated"]["imported"] == 1
    assert result["curated"]["failed"] == 1
    assert result["reports"]["imported"] == 1
    assert result["reports"]["failed"] == 1
    assert {item["code"] for item in result["failures"]} == {"invalid_source"}

    changed = _summary()
    changed["snapshot"]["contribution_total"] = 99
    (good / "summary.json").write_text(json.dumps(changed), encoding="utf-8")
    conflict = importer.import_sources(curated_root, reports_root)
    assert any(item["code"] == "identity_conflict" for item in conflict["failures"])


def test_missing_required_files_are_skipped_and_bad_roots_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    curated_root = tmp_path / "curated"
    incomplete = curated_root / "example__project" / "incomplete"
    incomplete.mkdir(parents=True)
    (incomplete / "summary.json").write_text("{}", encoding="utf-8")
    reports_root = tmp_path / "reports"
    reports_root.mkdir()
    monkeypatch.setattr(mysql_store, "check_schema", lambda: None)

    result = importer.import_sources(curated_root, reports_root)
    assert result["curated"]["skipped"] == 1
    assert result["curated"]["failed"] == 0
    with pytest.raises(ValueError, match="source root"):
        importer.import_sources(tmp_path / "missing", reports_root)


def test_schema_migration_is_versioned_and_idempotent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeCursor:
        def __init__(self, database: dict[str, Any]) -> None:
            self.database = database
            self.result: tuple[Any, ...] | None = None

        def execute(self, statement: str, params: Any = None) -> None:
            if statement.startswith("SELECT MAX(version)"):
                self.result = (self.database["version"],)
            elif statement.startswith("INSERT INTO schema_migrations"):
                self.database["version"] = params[0]
            elif statement.startswith("CREATE TABLE"):
                self.database["tables"].append(statement.split("(")[0].strip())

        def fetchone(self) -> tuple[Any, ...] | None:
            return self.result

        def close(self) -> None:
            pass

    class FakeConnection:
        def __init__(self, database: dict[str, Any]) -> None:
            self.database = database

        def cursor(self) -> FakeCursor:
            return FakeCursor(self.database)

        def commit(self) -> None:
            pass

        def close(self) -> None:
            pass

    database: dict[str, Any] = {"version": None, "tables": []}
    monkeypatch.setattr(mysql_store, "_connect", lambda access: FakeConnection(database))

    assert mysql_store.initialize_schema() == 1
    assert mysql_store.initialize_schema() == 1
    assert database["version"] == 1
    assert len(database["tables"]) == 10


def test_schema_and_import_use_writer_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for key, value in {
        "MYSQL_HOST": "db.example.test",
        "MYSQL_PORT": "3307",
        "MYSQL_DATABASE": "health",
        "MYSQL_USER": "writer-account",
        "MYSQL_PASSWORD": "writer-secret",
        "MYSQL_API_USER": "reader-account",
        "MYSQL_API_PASSWORD": "reader-secret",
    }.items():
        monkeypatch.setenv(key, value)

    connections: list[dict[str, Any]] = []
    database: dict[str, Any] = {"version": None, "runs": {}}

    class FakeCursor:
        def __init__(self) -> None:
            self.result: tuple[Any, ...] | None = None

        def execute(self, statement: str, params: Any = None) -> None:
            if statement.startswith("SELECT MAX(version)"):
                version = database["version"]
                self.result = (version,) if version is not None else None
            elif statement.startswith("INSERT INTO schema_migrations"):
                database["version"] = params[0]
            elif statement.startswith("SELECT fingerprint FROM curated_runs"):
                self.result = None
            elif statement.startswith("INSERT INTO curated_runs"):
                database["runs"][(params[0], params[1])] = params[3]

        def fetchone(self) -> tuple[Any, ...] | None:
            return self.result

        def close(self) -> None:
            pass

    class FakeConnection:
        def cursor(self) -> FakeCursor:
            return FakeCursor()

        def commit(self) -> None:
            pass

        def rollback(self) -> None:
            pass

        def close(self) -> None:
            pass

    def connect(**kwargs: Any) -> FakeConnection:
        connections.append(kwargs)
        return FakeConnection()

    _install_connector(monkeypatch, connect)

    assert mysql_store.initialize_schema() == 1
    assert mysql_store.save_run(
        repo="example/project",
        run_id="run-001",
        summary=_summary(),
        metrics=[_metric()],
        health={},
        fingerprint="a" * 64,
    ) == "imported"

    assert len(connections) == 2
    assert all(call["user"] == "writer-account" for call in connections)
    assert all(call["password"] == "writer-secret" for call in connections)
    assert database["runs"] == {("example/project", "run-001"): "a" * 64}


def test_run_import_commit_is_atomic_and_conflicts_never_replace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database: dict[str, Any] = {"runs": {}, "metrics": [], "health": []}
    fail_metrics_for: set[str] = set()

    class FakeCursor:
        def __init__(self, connection: Any) -> None:
            self.connection = connection
            self.result: tuple[Any, ...] | None = None

        def execute(self, statement: str, params: Any = None) -> None:
            if statement.startswith("SELECT fingerprint FROM curated_runs"):
                fingerprint = self.connection.working["runs"].get((params[0], params[1]))
                self.result = (fingerprint,) if fingerprint is not None else None
            elif statement.startswith("INSERT INTO curated_runs"):
                repo, run_id, _, fingerprint, _ = params
                self.connection.working["runs"][(repo, run_id)] = fingerprint
            elif statement.startswith("INSERT INTO curated_metrics"):
                if params[1] in fail_metrics_for:
                    raise RuntimeError("simulated insert failure")
                self.connection.working["metrics"].append(params)
            elif statement.startswith("INSERT INTO curated_health"):
                self.connection.working["health"].append(params)

        def fetchone(self) -> tuple[Any, ...] | None:
            return self.result

        def close(self) -> None:
            pass

    class FakeConnection:
        def __init__(self) -> None:
            import copy

            self.working = copy.deepcopy(database)

        def cursor(self) -> FakeCursor:
            return FakeCursor(self)

        def commit(self) -> None:
            database.clear()
            database.update(self.working)

        def rollback(self) -> None:
            self.working = {"runs": {}, "metrics": [], "health": []}

        def close(self) -> None:
            pass

    monkeypatch.setattr(mysql_store, "_connect", lambda access: FakeConnection())
    values = {
        "repo": "example/project",
        "run_id": "run-001",
        "summary": _summary(),
        "metrics": [_metric()],
        "health": {},
        "fingerprint": "a" * 64,
    }
    assert mysql_store.save_run(**values) == "imported"
    assert mysql_store.save_run(**values) == "unchanged"
    with pytest.raises(mysql_store.IdentityConflict):
        mysql_store.save_run(**{**values, "fingerprint": "b" * 64})

    fail_metrics_for.add("run-fails")
    failed_values = {
        **values,
        "run_id": "run-fails",
        "summary": _summary(run_id="run-fails"),
        "metrics": [_metric() | {"source_run_id": "run-fails"}],
    }
    with pytest.raises(mysql_store.MySQLStoreError):
        mysql_store.save_run(**failed_values)

    assert database["runs"] == {("example/project", "run-001"): "a" * 64}
    assert len(database["metrics"]) == 1


def test_missing_database_objects_raise_existing_api_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class EmptyCursor:
        def execute(self, statement: str, params: Any = None) -> None:
            pass

        def fetchone(self) -> None:
            return None

        def fetchall(self) -> list[Any]:
            return []

        def close(self) -> None:
            pass

    class EmptyConnection:
        def cursor(self) -> EmptyCursor:
            return EmptyCursor()

        def close(self) -> None:
            pass

    monkeypatch.setattr(mysql_store, "_connect", lambda access: EmptyConnection())
    with pytest.raises(curated.CuratedDataError) as missing_run:
        mysql_store._fetch_run("example", "project", "run-001")
    assert missing_run.value.status_code == 404

    monkeypatch.setattr(
        mysql_store,
        "_fetch_run",
        lambda *args: (_summary(), [_metric()]),
    )
    with pytest.raises(curated.CuratedDataError) as missing_health:
        mysql_store.get_health(
            "example", "project", "run-001", model_name="calibrated-v1"
        )
    assert missing_health.value.status_code == 404

    with pytest.raises(reports.ReportDataError) as missing_report:
        mysql_store.get_report("experiments", "report.json")
    assert missing_report.value.status_code == 404


def test_mysql_run_list_coverage_matches_file_backend_even_without_metrics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    curated_root = tmp_path / "curated"
    summaries = [
        _empty_summary("run-001", with_source=True),
        _empty_summary("run-002", with_source=False),
    ]
    entries = []
    for summary in summaries:
        run_dir = curated_root / "example__project" / summary["source_run_id"]
        run_dir.mkdir(parents=True)
        (run_dir / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
        (run_dir / "metrics.jsonl").write_text("", encoding="utf-8")
        entries.append(
            (
                summary["repo"],
                summary["source_run_id"],
                json.dumps(summary),
                False,
                None,
            )
        )

    class ListCursor:
        def execute(self, statement: str, params: Any = None) -> None:
            assert "FROM curated_runs" in statement

        def fetchall(self) -> list[tuple[Any, ...]]:
            return entries

        def close(self) -> None:
            pass

    class ListConnection:
        def cursor(self) -> ListCursor:
            return ListCursor()

        def close(self) -> None:
            pass

    monkeypatch.setattr(curated, "_curated_root", lambda: curated_root)
    monkeypatch.setattr(mysql_store, "_connect", lambda access: ListConnection())

    file_items = curated.list_runs()
    mysql_items = mysql_store.list_runs()

    assert file_items == mysql_items
    assert [item["coverage_status"] for item in mysql_items] == ["full", "unknown"]


def test_corrupt_mysql_json_is_mapped_to_existing_api_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class CorruptCursor:
        def execute(self, statement: str, params: Any = None) -> None:
            pass

        def fetchall(self) -> list[tuple[str]]:
            return [("not-json",)]

        def close(self) -> None:
            pass

    class CorruptConnection:
        def cursor(self) -> CorruptCursor:
            return CorruptCursor()

        def close(self) -> None:
            pass

    monkeypatch.setattr(mysql_store, "_connect", lambda access: CorruptConnection())
    with pytest.raises(reports.ReportDataError) as invalid_list:
        mysql_store.list_reports("experiments")
    assert invalid_list.value.status_code == 500

    with pytest.raises(curated.CuratedDataError) as invalid_run:
        mysql_store._validate_run_documents("example/project", "run-001", {}, [])
    assert invalid_run.value.status_code == 500
