"""Prepare and summarize a fixed Spark/HDFS parity regression batch."""

from __future__ import annotations

import argparse
from collections.abc import Mapping
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import sys
import tempfile
from typing import Any

from .spark_parity import PARITY_FIELDS, SparkParityError, _load_expected_metrics


REPOSITORIES = (
    "pallets/flask",
    "fastapi/fastapi",
    "psf/requests",
    "django/django",
    "pandas-dev/pandas",
)
EXPERIMENTS = {
    2024: {
        "experiment_id": "health-v1-2024",
        "start": "2024-01-01T00:00:00Z",
        "end_exclusive": "2025-01-01T00:00:00Z",
    },
    2025: {
        "experiment_id": "health-v1-2025",
        "start": "2025-01-01T00:00:00Z",
        "end_exclusive": "2026-01-01T00:00:00Z",
    },
}
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_REQUIRED_RUN_FILES = (
    "commits.jsonl",
    "issues.jsonl",
    "pull_requests.jsonl",
    "contributors.jsonl",
    "releases.jsonl",
    "manifest.json",
)


class BatchParityError(RuntimeError):
    """Raised for invalid batch inputs or reports."""


def prepare_batch(
    experiment_reports: list[Path],
    *,
    processed_root: Path,
    curated_root: Path,
    output_dir: Path,
    batch_id: str | None = None,
) -> Path:
    """Validate the ten fixed annual runs and create an immutable input manifest."""

    target = Path(output_dir)
    if target.exists():
        raise BatchParityError("batch output directory already exists")
    if batch_id is None:
        batch_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    if not _SAFE_ID.fullmatch(batch_id):
        raise BatchParityError("batch_id is invalid")
    if len(experiment_reports) != 2:
        raise BatchParityError("exactly two annual experiment reports are required")

    reports_by_year: dict[int, tuple[Path, Mapping[str, Any]]] = {}
    for report_path in experiment_reports:
        path = Path(report_path)
        payload = _read_object(path, "experiment report")
        year = next(
            (year for year, spec in EXPERIMENTS.items()
             if payload.get("experiment_id") == spec["experiment_id"]),
            None,
        )
        if year is None or year in reports_by_year:
            raise BatchParityError("experiment reports must contain one 2024 and one 2025 report")
        spec = EXPERIMENTS[year]
        window = payload.get("window")
        if (
            payload.get("schema_version") != 1
            or payload.get("status") != "success"
            or not isinstance(window, Mapping)
            or window.get("start") != spec["start"]
            or window.get("end_exclusive") != spec["end_exclusive"]
            or payload.get("repository_count") != len(REPOSITORIES)
            or payload.get("eligible_repository_count") != len(REPOSITORIES)
        ):
            raise BatchParityError(f"{spec['experiment_id']} report is not a complete annual experiment")
        reports_by_year[year] = (path, payload)
    if set(reports_by_year) != set(EXPERIMENTS):
        raise BatchParityError("both annual experiment reports are required")

    manifest_items: list[dict[str, Any]] = []
    report_sources: list[dict[str, Any]] = []
    for year in (2024, 2025):
        report_path, payload = reports_by_year[year]
        report_sources.append({
            "year": year,
            "experiment_id": EXPERIMENTS[year]["experiment_id"],
            "batch_id": _safe_id_value(payload.get("batch_id"), "experiment batch_id"),
            "file_name": report_path.name,
            "sha256": _sha256(report_path),
        })
        raw_items = payload.get("items")
        if not isinstance(raw_items, list) or len(raw_items) != len(REPOSITORIES):
            raise BatchParityError(f"{EXPERIMENTS[year]['experiment_id']} repository items are invalid")
        items_by_repo: dict[str, Mapping[str, Any]] = {}
        for item in raw_items:
            if not isinstance(item, Mapping):
                raise BatchParityError("experiment repository item is invalid")
            repo = item.get("repo")
            if repo not in REPOSITORIES or repo in items_by_repo or item.get("eligible") is not True:
                raise BatchParityError("experiment repository set or eligibility is invalid")
            items_by_repo[repo] = item
        if set(items_by_repo) != set(REPOSITORIES):
            raise BatchParityError("experiment report does not contain the fixed five repositories")

        for repo in REPOSITORIES:
            item = items_by_repo[repo]
            run_id = _safe_id_value(item.get("source_run_id"), "source_run_id")
            quality = item.get("data_quality")
            if not isinstance(quality, Mapping) or quality.get("period_count") != 12:
                raise BatchParityError(f"{repo} {year} experiment does not contain twelve months")
            slug = repo.replace("/", "__")
            relative_run = f"{slug}/{run_id}"
            processed_dir = _contained_path(Path(processed_root), relative_run)
            curated_dir = _contained_path(Path(curated_root), relative_run)
            source_manifest = _read_object(processed_dir / "manifest.json", "processed manifest")
            window = source_manifest.get("window")
            spec = EXPERIMENTS[year]
            if (
                source_manifest.get("schema_version") != 1
                or source_manifest.get("status") != "success"
                or source_manifest.get("repo") != repo
                or source_manifest.get("source_run_id") != run_id
                or not isinstance(window, Mapping)
                or window.get("start") != spec["start"]
                or window.get("end_exclusive") != spec["end_exclusive"]
            ):
                raise BatchParityError(f"processed manifest identity or window is invalid for {repo} {year}")

            source_hashes: dict[str, str] = {}
            for filename in _REQUIRED_RUN_FILES:
                source = processed_dir / filename
                if not source.is_file():
                    raise BatchParityError(f"processed run is missing a required file for {repo} {year}")
                source_hashes[f"processed/{filename}"] = _sha256(source)
            metrics_file = curated_dir / "metrics.jsonl"
            try:
                metrics_repo, metrics_run, metrics = _load_expected_metrics(metrics_file)
            except (OSError, SparkParityError) as exc:
                raise BatchParityError(f"curated metrics are invalid for {repo} {year}") from exc
            expected_periods = [f"{year}-{month:02d}" for month in range(1, 13)]
            if metrics_repo != repo or metrics_run != run_id or list(metrics) != expected_periods:
                raise BatchParityError(f"curated metrics identity or annual coverage is invalid for {repo} {year}")
            source_hashes["curated/metrics.jsonl"] = _sha256(metrics_file)
            manifest_items.append({
                "year": year,
                "experiment_id": spec["experiment_id"],
                "repo": repo,
                "source_run_id": run_id,
                "run_directory": relative_run,
                "processed_directory": relative_run,
                "curated_directory": relative_run,
                "expected_periods": expected_periods,
                "compared_fields": list(PARITY_FIELDS),
                "source_hashes": source_hashes,
            })

    target.mkdir(parents=True)
    (target / "runs").mkdir()
    (target / "scenarios").mkdir()
    payload = {
        "schema_version": 1,
        "batch_id": batch_id,
        "generated_at": _now(),
        "status": "prepared",
        "expected_run_count": len(manifest_items),
        "expected_period_count": len(manifest_items) * 12,
        "compared_fields": list(PARITY_FIELDS),
        "reports": report_sources,
        "items": manifest_items,
        "scope": "Local Docker Standalone Spark and single-node HDFS parity only; not production or multi-node validation.",
    }
    _write_json_atomic(target / "batch_manifest.json", payload)
    return target / "batch_manifest.json"


def finalize_batch(
    batch_manifest_file: Path,
    execution_file: Path,
    output_file: Path,
    *,
    experiment_reports: list[Path],
    processed_root: Path,
    curated_root: Path,
) -> Path:
    """Validate per-run reports and write the final batch summary without overwriting."""

    target = Path(output_file)
    if target.exists():
        raise BatchParityError("batch summary already exists")
    batch_path = Path(batch_manifest_file)
    batch = _read_object(batch_path, "batch manifest")
    execution = _read_object(Path(execution_file), "batch execution manifest")
    if (
        batch.get("schema_version") != 1
        or batch.get("status") != "prepared"
        or not _SAFE_ID.fullmatch(str(batch.get("batch_id", "")))
        or execution.get("schema_version") != 1
        or execution.get("batch_id") != batch.get("batch_id")
    ):
        raise BatchParityError("batch or execution manifest identity is invalid")
    manifest_items = batch.get("items")
    execution_items = execution.get("items")
    if not isinstance(manifest_items, list) or len(manifest_items) != 10:
        raise BatchParityError("batch manifest must contain exactly ten runs")
    if not isinstance(execution_items, list) or len(execution_items) != len(manifest_items):
        raise BatchParityError("execution manifest must contain one result for every run")

    normalized_items: list[dict[str, Any]] = []
    total_periods = total_values = mismatch_periods = mismatch_fields = 0
    hash_checks: list[bool] = []
    failures = skipped = 0
    batch_root = batch_path.parent.resolve()
    for source, result in zip(manifest_items, execution_items, strict=True):
        if not isinstance(source, Mapping) or not isinstance(result, Mapping):
            raise BatchParityError("batch run result is invalid")
        identity = (source.get("year"), source.get("repo"), source.get("source_run_id"))
        if identity != (result.get("year"), result.get("repo"), result.get("source_run_id")):
            raise BatchParityError("execution run order or identity does not match the batch manifest")
        status = result.get("status")
        if status not in {"success", "failed", "skipped"}:
            raise BatchParityError("execution run status is invalid")
        result_error = result.get("error_category")
        unchanged = _source_hashes_unchanged(source, processed_root, curated_root)
        hash_checks.append(unchanged)
        report_file = result.get("report_file")
        parity: dict[str, Any] | None = None
        if report_file is not None:
            report_path = _relative_file(batch_root, report_file)
            try:
                parity = _validate_run_report(report_path, source)
            except BatchParityError:
                status = "failed"
                result_error = "invalid_report"
            else:
                total_periods += parity["period_count"]
                total_values += parity["period_count"] * len(PARITY_FIELDS)
                mismatch_periods += parity["mismatch_period_count"]
                mismatch_fields += parity["mismatch_field_count"]
        elif status == "success":
            status = "failed"
            result_error = "missing_report"
        if status == "success" and parity is not None and parity["status"] != "success":
            status = "failed"
            result_error = "parity_mismatch"
        if status == "success" and not unchanged:
            status = "failed"
            result_error = "source_hash_changed"
        if status == "failed":
            failures += 1
        elif status == "skipped":
            skipped += 1

        normalized = {
            "year": identity[0],
            "experiment_id": source["experiment_id"],
            "repo": identity[1],
            "source_run_id": identity[2],
            "status": status,
            "run_directory": source["run_directory"],
            "processed_directory": source["processed_directory"],
            "curated_directory": source["curated_directory"],
            "source_hashes": source["source_hashes"],
            "source_hashes_unchanged": unchanged,
            "report_file": report_file,
            "period_count": parity["period_count"] if parity else 0,
            "compared_field_count": len(PARITY_FIELDS) if parity else 0,
            "mismatch_period_count": parity["mismatch_period_count"] if parity else 0,
            "mismatch_field_count": parity["mismatch_field_count"] if parity else 0,
            "error_category": _safe_error_category(result_error),
        }
        normalized_items.append(normalized)

    scenario_status, scenario_summary = _validate_scenarios(batch_root, execution)
    successful = len(normalized_items) - failures - skipped
    source_reports = batch.get("reports")
    if not isinstance(source_reports, list) or len(source_reports) != 2 or len(experiment_reports) != 2:
        raise BatchParityError("batch manifest report provenance is invalid")
    current_reports: dict[str, str] = {}
    for report_path in experiment_reports:
        report = _read_object(Path(report_path), "experiment report")
        experiment_id = report.get("experiment_id")
        if experiment_id not in {spec["experiment_id"] for spec in EXPERIMENTS.values()}:
            raise BatchParityError("experiment report identity changed during batch execution")
        current_reports[experiment_id] = _sha256(Path(report_path))
    if len(current_reports) != 2:
        raise BatchParityError("both annual experiment reports are required for hash verification")
    report_checks = {
        report["experiment_id"]: current_reports.get(report["experiment_id"]) == report.get("sha256")
        for report in source_reports
    }
    if set(report_checks) != set(current_reports):
        raise BatchParityError("experiment report provenance does not match the input reports")
    for report in source_reports:
        report["sha256_unchanged"] = report_checks[report["experiment_id"]]
    status = (
        "success"
        if successful == 10
        and failures == 0
        and skipped == 0
        and total_periods == 120
        and total_values == 120 * len(PARITY_FIELDS)
        and mismatch_periods == 0
        and mismatch_fields == 0
        and scenario_status == "success"
        and all(hash_checks)
        and all(report_checks.values())
        else "failed"
    )
    summary = {
        "schema_version": 1,
        "batch_id": batch["batch_id"],
        "generated_at": _now(),
        "status": status,
        "engine": "Docker Standalone Spark 3.5.9 with single-node HDFS 3.5.0",
        "input_reports": source_reports,
        "expected_run_count": 10,
        "success_count": successful,
        "failure_count": failures,
        "skipped_count": skipped,
        "expected_period_count": 120,
        "compared_period_count": total_periods,
        "compared_metric_value_count": total_values,
        "compared_fields": list(PARITY_FIELDS),
        "mismatch_period_count": mismatch_periods,
        "mismatch_field_count": mismatch_fields,
        "source_hashes_unchanged": bool(hash_checks) and all(hash_checks) and all(report_checks.values()),
        "items": normalized_items,
        "scenarios": scenario_summary,
        "scope": "Ten fixed 2024/2025 repository runs; each monthly row compares all 13 activity metrics. This is not production or multi-node validation.",
    }
    _write_json_atomic(target, summary)
    return target


def _validate_run_report(path: Path, source: Mapping[str, Any]) -> dict[str, Any]:
    report = _read_object(path, "Spark parity report")
    if (
        report.get("schema_version") != 1
        or report.get("repo") != source.get("repo")
        or report.get("source_run_id") != source.get("source_run_id")
        or report.get("status") not in {"success", "failed"}
        or report.get("compared_fields") != list(PARITY_FIELDS)
    ):
        raise BatchParityError("Spark parity report schema, identity or fields are invalid")
    periods = report.get("periods")
    expected_periods = source.get("expected_periods")
    if not isinstance(periods, list) or not isinstance(expected_periods, list):
        raise BatchParityError("Spark parity period list is invalid")
    if [row.get("period") if isinstance(row, Mapping) else None for row in periods] != expected_periods:
        raise BatchParityError("Spark parity report does not contain the expected twelve months")
    mismatch_period_count = mismatch_field_count = 0
    for row in periods:
        if (
            not isinstance(row, Mapping)
            or not isinstance(row.get("expected"), Mapping)
            or not isinstance(row.get("spark"), Mapping)
            or not isinstance(row.get("mismatched_fields"), list)
            or not isinstance(row.get("matches"), bool)
        ):
            raise BatchParityError("Spark parity period comparison is invalid")
        fields = row["mismatched_fields"]
        if any(field not in PARITY_FIELDS for field in fields):
            raise BatchParityError("Spark parity report contains an unknown mismatched field")
        actual_fields = [
            field for field in PARITY_FIELDS
            if field not in row["expected"]
            or field not in row["spark"]
            or row["expected"][field] != row["spark"][field]
        ]
        if fields != actual_fields or row["matches"] is bool(actual_fields):
            raise BatchParityError("Spark parity match flag conflicts with mismatched fields")
        if fields:
            mismatch_period_count += 1
            mismatch_field_count += len(fields)
    if report.get("period_count") != len(periods) or report.get("mismatch_count") != mismatch_period_count:
        raise BatchParityError("Spark parity report summary counts are inconsistent")
    if report["status"] == "success" and mismatch_period_count:
        raise BatchParityError("Spark parity report marks a mismatched run as successful")
    return {
        "status": report["status"],
        "period_count": len(periods),
        "mismatch_period_count": mismatch_period_count,
        "mismatch_field_count": mismatch_field_count,
    }


def _validate_scenarios(batch_root: Path, execution: Mapping[str, Any]) -> tuple[str, dict[str, Any]]:
    status = execution.get("scenario_status")
    summary_file = execution.get("scenario_summary_file")
    if status != "success" or summary_file is None:
        return "failed", {
            "status": "failed",
            "summary_file": summary_file,
            "error_category": _safe_error_category(execution.get("scenario_error_category")),
        }
    payload = _read_object(_relative_file(batch_root, summary_file), "scenario summary")
    if payload.get("schema_version") != 1 or payload.get("status") != "success" or payload.get("compared_fields") != list(PARITY_FIELDS):
        raise BatchParityError("synthetic scenario summary is invalid")
    cases = payload.get("cases")
    expected = {"temporal": "success", "sparse": "success", "malformed": "rejected_as_expected"}
    if not isinstance(cases, list) or {case.get("name"): case.get("status") for case in cases if isinstance(case, Mapping)} != expected:
        raise BatchParityError("synthetic scenario results are incomplete")
    for case in cases:
        if case["name"] in {"temporal", "sparse"} and (
            case.get("compared_field_count") != len(PARITY_FIELDS) or case.get("mismatch_count") != 0
        ):
            raise BatchParityError("synthetic parity scenario did not pass")
    return "success", {
        "status": "success",
        "summary_file": summary_file,
        "cases": [
            {key: case.get(key) for key in ("name", "status", "period_count", "compared_field_count", "mismatch_count", "report_file")}
            for case in cases
        ],
    }


def _source_hashes_unchanged(
    item: Mapping[str, Any], processed_root: Path, curated_root: Path
) -> bool:
    expected = item.get("source_hashes")
    if not isinstance(expected, Mapping):
        return False
    slug_run = item.get("run_directory")
    try:
        processed_dir = _contained_path(Path(processed_root), slug_run)
        curated_dir = _contained_path(Path(curated_root), slug_run)
        paths = {
            **{f"processed/{name}": processed_dir / name for name in _REQUIRED_RUN_FILES},
            "curated/metrics.jsonl": curated_dir / "metrics.jsonl",
        }
        return set(expected) == set(paths) and all(
            path.is_file() and _sha256(path) == expected[key]
            for key, path in paths.items()
        )
    except (OSError, TypeError, ValueError, BatchParityError):
        return False


def _read_object(path: Path, description: str) -> Mapping[str, Any]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise BatchParityError(f"unable to read {description} JSON") from exc
    if not isinstance(value, Mapping):
        raise BatchParityError(f"{description} must be a JSON object")
    return value


def _contained_path(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or "\\" in relative:
        raise BatchParityError("relative data directory is invalid")
    pure = PurePosixPath(relative)
    windows = PureWindowsPath(relative)
    if (
        pure.is_absolute()
        or windows.is_absolute()
        or windows.drive
        or not pure.parts
        or any(part in {".", ".."} for part in pure.parts)
    ):
        raise BatchParityError("relative data directory is unsafe")
    base = root.resolve()
    target = base.joinpath(*pure.parts).resolve()
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise BatchParityError("relative data directory escapes its root") from exc
    return target


def _relative_file(root: Path, relative: Any) -> Path:
    if not isinstance(relative, str) or "\\" in relative:
        raise BatchParityError("report path is invalid")
    pure = PurePosixPath(relative)
    windows = PureWindowsPath(relative)
    if (
        pure.is_absolute()
        or windows.is_absolute()
        or windows.drive
        or not pure.parts
        or any(part in {".", ".."} for part in pure.parts)
    ):
        raise BatchParityError("report path is unsafe")
    path = root.joinpath(*pure.parts).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError as exc:
        raise BatchParityError("report path escapes the batch directory") from exc
    if not path.is_file():
        raise BatchParityError("referenced report file does not exist")
    return path


def _safe_id_value(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise BatchParityError(f"{label} is invalid")
    return value


def _safe_error_category(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        return "runner_error"
    return value[:80]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise BatchParityError("refusing to overwrite an existing JSON file")
    handle = None
    try:
        handle = tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent,
            prefix=f".{target.name}.", suffix=".tmp", delete=False,
        )
        with handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.link(handle.name, target)
        try:
            Path(handle.name).unlink()
        except OSError:
            pass
    except OSError as exc:
        if handle is not None:
            Path(handle.name).unlink(missing_ok=True)
        raise BatchParityError("unable to write batch JSON report") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prepare and finalize fixed Spark/HDFS parity batches.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    prepare = subparsers.add_parser("prepare", help="validate annual reports and create a batch manifest")
    prepare.add_argument("--experiment-reports", nargs=2, required=True, type=Path)
    prepare.add_argument("--processed-root", type=Path, default=Path("data/processed"))
    prepare.add_argument("--curated-root", type=Path, default=Path("data/curated"))
    prepare.add_argument("--output-dir", required=True, type=Path)
    prepare.add_argument("--batch-id")
    finalize = subparsers.add_parser("finalize", help="validate per-run reports and write batch summary")
    finalize.add_argument("--batch-manifest", required=True, type=Path)
    finalize.add_argument("--execution-file", required=True, type=Path)
    finalize.add_argument("--experiment-reports", nargs=2, required=True, type=Path)
    finalize.add_argument("--processed-root", type=Path, default=Path("data/processed"))
    finalize.add_argument("--curated-root", type=Path, default=Path("data/curated"))
    finalize.add_argument("--output-file", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            result = prepare_batch(
                args.experiment_reports,
                processed_root=args.processed_root,
                curated_root=args.curated_root,
                output_dir=args.output_dir,
                batch_id=args.batch_id,
            )
        else:
            result = finalize_batch(
                args.batch_manifest,
                args.execution_file,
                args.output_file,
                experiment_reports=args.experiment_reports,
                processed_root=args.processed_root,
                curated_root=args.curated_root,
            )
    except (BatchParityError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(result.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
