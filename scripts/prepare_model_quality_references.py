"""Prepare new blind human-reference worksheets from an M1 freeze and M3 pilot.

This offline helper binds the identity design, pilot report and M3 input freeze.
Worksheets use only summary/metrics; model files are opaque bytes in the frozen
run digest, never parsed as scores or labels. No raw, annotations or env files.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import stat
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from project_health.analytics.coverage import build_coverage, coverage_summary_status
from project_health.analytics.platform_validation import REFERENCE_FIELDS, _MODEL_FILES, _CANDIDATE_FILE
from project_health.application.curated_import import (
    _contained_without_reparse,
    _is_link_or_junction,
    _read_source_file,
    _validate_metrics_run,
)
from project_health.api.curated import _COUNT_FIELDS, _NUMBER_FIELDS
from project_health.platforms import validate_repository_identity


DEVELOPMENT_REPOSITORIES = (
    "pallets/flask", "fastapi/fastapi", "psf/requests", "django/django",
    "pandas-dev/pandas", "pytest-dev/pytest",
)
VALIDATION_REPOSITORIES = (
    "encode/httpx", "Textualize/rich", "python-poetry/poetry", "pypa/hatch",
    "python-attrs/attrs", "agronholm/anyio",
)
ALL_REPOSITORIES = DEVELOPMENT_REPOSITORIES + VALIDATION_REPOSITORIES
PILOT_REPOSITORIES = DEVELOPMENT_REPOSITORIES[:2]
METRIC_FIELDS = (*_COUNT_FIELDS, *_NUMBER_FIELDS)
_SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
_MAX_JSON_BYTES = 8 * 1024 * 1024
_MAX_METRICS_BYTES = 16 * 1024 * 1024
_MATERIAL_SOURCE = "AI整理的公开聚合指标；非人工参考"


class ReferencePreparationError(ValueError):
    """Invalid frozen scope, pilot input, or unsafe source/output path."""


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical_sha256(value: Mapping[str, Any]) -> str:
    canonical = json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return _sha256(canonical)


def _read_plain_file(path: Path, root: Path, maximum: int) -> bytes:
    if not _contained_without_reparse(path, root):
        raise ReferencePreparationError("input path is outside the fixed evidence root")
    try:
        before = path.lstat()
        if (
            _is_link_or_junction(path)
            or not stat.S_ISREG(before.st_mode)
            or int(getattr(before, "st_nlink", 1)) != 1
            or before.st_size > maximum
        ):
            raise ReferencePreparationError("input is not a bounded, unlinked regular file")
        payload, fingerprint = _read_source_file(path)
        after = path.lstat()
    except (OSError, RuntimeError) as exc:
        raise ReferencePreparationError("input file is unsafe or unreadable") from exc
    if (
        _is_link_or_junction(path)
        or not stat.S_ISREG(after.st_mode)
        or int(getattr(after, "st_nlink", 1)) != 1
        or (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) != fingerprint
    ):
        raise ReferencePreparationError("input file changed while being read")
    if len(payload) > maximum:
        raise ReferencePreparationError("input file exceeds its size limit")
    return payload


def _parse_object(payload: bytes, label: str) -> dict[str, Any]:
    try:
        from project_health.application.curated_import import _parse_object as parse_object
        return parse_object(payload, label)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ReferencePreparationError(f"{label} is invalid") from exc


def _month_offset(value: str, offset: int) -> str:
    match = _MONTH.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise ReferencePreparationError("frozen month is invalid")
    year, month = map(int, match.groups())
    index = year * 12 + month - 1 + offset
    if index < 12:
        raise ReferencePreparationError("frozen month is out of range")
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _month_range(start: str, end: str) -> list[str]:
    if not isinstance(start, str) or not isinstance(end, str):
        raise ReferencePreparationError("frozen month range is invalid")
    values: list[str] = []
    current = start
    for _ in range(13):
        values.append(current)
        if current == end:
            return values
        current = _month_offset(current, 1)
    raise ReferencePreparationError("frozen evaluation range must contain 12 months")


def _validate_design(value: dict[str, Any]) -> dict[str, Any]:
    unsigned = dict(value)
    signature = unsigned.pop("design_signature", None)
    if (
        value.get("protocol_version") != "model-quality-v1"
        or not isinstance(signature, str)
        or not re.fullmatch(r"[a-f0-9]{64}", signature)
        or _canonical_sha256(unsigned) != signature
    ):
        raise ReferencePreparationError("identity freeze signature or protocol is invalid")

    development = value.get("development")
    validation = value.get("validation")
    if not isinstance(development, Mapping) or not isinstance(validation, Mapping):
        raise ReferencePreparationError("identity freeze repository groups are invalid")
    dev_repos = development.get("repositories")
    val_repos = validation.get("repositories")
    if (
        dev_repos != list(DEVELOPMENT_REPOSITORIES)
        or val_repos != list(VALIDATION_REPOSITORIES)
        or len(set(dev_repos)) != 6
        or len(set(val_repos)) != 6
        or set(dev_repos) & set(val_repos)
        or value.get("history_months") != 3
        or value.get("split_unit") != "repository_family"
    ):
        raise ReferencePreparationError("identity freeze differs from the approved 12-repository split")

    latest = value.get("latest_complete_period")
    if not isinstance(latest, str) or _MONTH.fullmatch(latest) is None:
        raise ReferencePreparationError("identity freeze latest period is invalid")
    expected = {
        "development": {
            "start": _month_offset(latest, -23),
            "end": _month_offset(latest, -12),
            "history_start": _month_offset(latest, -26),
        },
        "validation": {
            "start": _month_offset(latest, -11),
            "end": latest,
            "history_start": _month_offset(latest, -14),
        },
    }
    for name, block in (("development", development), ("validation", validation)):
        if not isinstance(block.get("start"), str) or any(
            block.get(field) != expected[name][field]
            for field in ("start", "end", "history_start")
        ):
            raise ReferencePreparationError("identity freeze evaluation/history window is invalid")
        if len(_month_range(block["start"], block["end"])) != 12:
            raise ReferencePreparationError("identity freeze evaluation window is invalid")
        if block["history_start"] != _month_offset(block["start"], -3):
            raise ReferencePreparationError("identity freeze history window is invalid")

    registry = value.get("identity_registry")
    if not isinstance(registry, Mapping) or set(registry) != set(ALL_REPOSITORIES):
        raise ReferencePreparationError("identity freeze repository identities are incomplete")
    identities: list[dict[str, str]] = []
    for repo in ALL_REPOSITORIES:
        try:
            identity = validate_repository_identity(registry[repo])
        except (TypeError, ValueError) as exc:
            raise ReferencePreparationError("identity freeze contains an invalid repository identity") from exc
        if (
            identity["platform"] != "github"
            or identity["instance_url"] != "https://github.com"
            or identity["visibility"] != "public"
            or identity["path"] != repo
        ):
            raise ReferencePreparationError("identity freeze identity does not match its approved GitHub repository")
        identities.append(identity)
    if len({identity["repository_id"] for identity in identities}) != len(ALL_REPOSITORIES):
        raise ReferencePreparationError("identity freeze repository identities are not unique")
    return value


def _sample_id(repo: str, period: str) -> str:
    return "sample-" + _sha256(f"{repo}\n{period}".encode("utf-8"))[:16]


def _repo_dir(repo: str) -> str:
    owner, name = repo.split("/", 1)
    return f"{owner}__{name}"


def _safe_report(value: dict[str, Any], design_sha256: str) -> dict[str, Any]:
    if (type(value.get("schema_version")) is not int or value["schema_version"] != 1
            or value.get("kind") != "model-quality-public-pilot"
            or value.get("scope_design_sha256") != design_sha256
            or value.get("repositories") != list(PILOT_REPOSITORIES)
            or value.get("status") not in {"success", "partial_failure", "skipped"}
            or not isinstance(value.get("items"), list)):
        raise ReferencePreparationError("pilot report structure or frozen scope is invalid")
    indexed: dict[str, Mapping[str, Any]] = {}
    for item in value["items"]:
        if not isinstance(item, Mapping):
            raise ReferencePreparationError("pilot report item is invalid")
        repo, status = item.get("repo"), item.get("status")
        if not isinstance(repo, str) or repo not in PILOT_REPOSITORIES or repo in indexed:
            raise ReferencePreparationError("pilot report repository is unknown or duplicated")
        if not isinstance(status, str) or status not in {"success", "failed", "skipped", "not_started", "cancelled"}:
            raise ReferencePreparationError("pilot report item status is invalid")
        indexed[repo] = item
    if ((value["status"] == "success" and (list(indexed) != list(PILOT_REPOSITORIES)
            or any(item["status"] != "success" for item in indexed.values())))
            or (value["status"] == "skipped" and indexed)):
        raise ReferencePreparationError("pilot report status disagrees with its items")
    return indexed


def _bound_inputs(root: Path, design: dict[str, Any], design_sha256: str,
                  report: dict[str, Any], pilot: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    successful = {repo: item for repo, item in pilot.items() if item["status"] == "success"}
    if not successful:
        if "bound_scope" in report:
            raise ReferencePreparationError("empty pilot unexpectedly declares bound inputs")
        return {}, None
    relative = "research/design-pilot-inputs-freeze.json"
    if report.get("bound_scope") != relative:
        raise ReferencePreparationError("successful pilot requires the fixed M3 input freeze")
    payload = _read_plain_file(root / relative, root, _MAX_JSON_BYTES)
    frozen = _validate_design(_parse_object(payload, "design-pilot-inputs-freeze.json"))
    bindings = frozen.get("legacy_run_bindings")
    unsigned = dict(frozen)
    for key in ("design_signature", "legacy_run_bindings", "parent_identity_scope_sha256"):
        unsigned.pop(key, None)
    parent = dict(design)
    for key in ("design_signature", "legacy_run_bindings"):
        parent.pop(key, None)
    expected_keys = {_canonical_sha256({"repo": repo, "source_run_id": item.get("source_run_id")})
                     for repo, item in successful.items()}
    if (unsigned != parent or frozen.get("parent_identity_scope_sha256") != design_sha256
            or not isinstance(bindings, dict) or set(bindings) != expected_keys):
        raise ReferencePreparationError("M3 input freeze differs from the identity design or selected runs")
    return bindings, _sha256(payload)


def _safe_metric_value(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ReferencePreparationError("validated metric contains an unsupported value")
    return str(value)


def _csv_cell(value: Any) -> str:
    """Escape spreadsheet formula prefixes without changing numeric evidence."""
    if value is None:
        return ""
    text = str(value)
    if text.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _csv_bytes(fieldnames: Sequence[str], rows: Sequence[Mapping[str, Any]]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="raise", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({field: _csv_cell(row.get(field, "")) for field in fieldnames})
    return output.getvalue().encode("utf-8-sig")


def _metric_values(row: Mapping[str, Any] | None) -> dict[str, str]:
    if row is None:
        return {field: "" for field in METRIC_FIELDS}
    return {field: _safe_metric_value(row[field]) for field in METRIC_FIELDS}


def _sample_status(
    *, metric_row: Mapping[str, Any] | None,
    source_status: str,
    period_status: str,
) -> tuple[str, str]:
    if metric_row is None:
        return "metric_missing", "curated_metrics_row_absent"
    if source_status == "unknown" or period_status in {"unknown", "missing"}:
        return "source_unknown", "source_coverage_unknown"
    if source_status == "partial" or period_status == "partial":
        return "source_partial", "source_coverage_partial"
    return "source_full_metrics_present", "metrics_row_present_source_full"


def _period_statuses(summary: Mapping[str, Any], rows: list[dict[str, Any]]) -> tuple[str, dict[str, str]]:
    try:
        source_status = coverage_summary_status(summary, rows)
        coverage = build_coverage(summary, rows)
    except (TypeError, ValueError) as exc:
        raise ReferencePreparationError("curated source coverage metadata is invalid") from exc
    period_status = {
        item["period"]: item["status"]
        for item in coverage.get("periods", [])
        if isinstance(item, Mapping) and isinstance(item.get("period"), str)
    }
    return source_status, period_status


def _read_success_run(
    evidence_root: Path,
    curated_root: Path,
    item: Mapping[str, Any],
    repo: str,
    bindings: Mapping[str, Any],
    expected_identity: Mapping[str, Any],
) -> dict[str, Any]:
    run_id = item.get("source_run_id")
    if not isinstance(run_id, str) or _SAFE_RUN_ID.fullmatch(run_id) is None:
        raise ReferencePreparationError("successful pilot run ID is invalid")
    relative = f"research/pilot/curated/{_repo_dir(repo)}/{run_id}"
    if item.get("curated_directory") != relative:
        raise ReferencePreparationError("pilot curated directory is not the fixed repo/run path")
    binding = bindings.get(_canonical_sha256({"repo": repo, "source_run_id": run_id}))
    if (not isinstance(binding, Mapping) or set(binding) != {"repository_identity", "source_evidence_sha256"}
            or binding["repository_identity"] != expected_identity
            or not isinstance(item.get("source_evidence_sha256"), str)
            or re.fullmatch(r"[a-f0-9]{64}", item["source_evidence_sha256"]) is None
            or binding["source_evidence_sha256"] != item["source_evidence_sha256"]):
        raise ReferencePreparationError("pilot run lacks its frozen identity and byte binding")
    run_dir = evidence_root / relative
    if (
        not _contained_without_reparse(run_dir, curated_root)
        or _is_link_or_junction(run_dir)
        or not run_dir.is_dir()
    ):
        raise ReferencePreparationError("pilot curated run directory is unsafe or missing")
    summary_path, metrics_path = run_dir / "summary.json", run_dir / "metrics.jsonl"
    summary_bytes = _read_plain_file(summary_path, curated_root, _MAX_JSON_BYTES)
    metrics_bytes = _read_plain_file(metrics_path, curated_root, _MAX_METRICS_BYTES)
    try:
        summary, rows = _validate_metrics_run(
            summary_bytes,
            metrics_bytes,
            expected_repo=repo,
            expected_run_id=run_id,
            expected_repository_dir=_repo_dir(repo),
        )
    except Exception as exc:
        raise ReferencePreparationError("pilot summary/metrics identity or schema is invalid") from exc
    period_count = item.get("period_count")
    if isinstance(period_count, bool) or not isinstance(period_count, int) or period_count != len(rows):
        raise ReferencePreparationError("pilot period count differs from validated metrics")
    if not isinstance(item.get("source_status"), str):
        raise ReferencePreparationError("pilot source status is missing")
    source_status, period_statuses = _period_statuses(summary, rows)
    metric_by_period = {row["period"]: row for row in rows}
    if summary.get("schema_version") != 1:
        raise ReferencePreparationError("pilot requires the collected GitHub v1 schema")
    # Match the M3 evaluator's exact five-file digest, using these same metric bytes.
    # Health bytes are never parsed or exposed to either reviewer worksheet.
    material = [summary_bytes, metrics_bytes]
    for filename in (*_MODEL_FILES.values(), _CANDIDATE_FILE):
        material.append(_read_plain_file(run_dir / filename, curated_root, _MAX_JSON_BYTES))
    source_digest = _sha256(b"\0".join(material))
    if source_digest != binding["source_evidence_sha256"] or source_status != item["source_status"]:
        raise ReferencePreparationError("pilot snapshot differs from its frozen bytes or source status")
    return {
        "repo": repo,
        "source_run_id": run_id,
        "relative_curated_directory": relative,
        "schema_version": summary["schema_version"],
        "source_evidence_sha256": source_digest,
        "summary_sha256": _sha256(summary_bytes),
        "metrics_sha256": _sha256(metrics_bytes),
        "period_count": len(rows),
        "source_status": source_status,
        "period_statuses": period_statuses,
        "metric_by_period": metric_by_period,
    }


def _history_columns() -> list[str]:
    columns: list[str] = []
    for offset in range(1, 4):
        prefix = f"history_{offset}"
        columns.extend((f"{prefix}_period", f"{prefix}_coverage_status", f"{prefix}_metric_status"))
        columns.extend(f"{prefix}_{field}" for field in METRIC_FIELDS)
    return columns


def _worksheet_fields() -> list[str]:
    return [
        "reviewer_slot", "sample_id", "repo", "period", "assignment_status", "assignment_reason",
        "run_coverage_status", "period_coverage_status", "metric_row_present", "metric_null_fields",
        "material_preparation_source", *METRIC_FIELDS, *_history_columns(),
        "expert_level", "confidence", "reason", "annotator_token",
    ]


def _assignment_fields() -> list[str]:
    return [
        "sample_id", "repo", "split", "period", "assignment_status", "assignment_reason",
        "source_run_id", "curated_schema_version", "relative_curated_directory",
        "run_coverage_status", "period_coverage_status", "metric_row_present", "metric_null_fields",
    ]


def _build_rows(
    design: Mapping[str, Any],
    selected_runs: Mapping[str, Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    planned: list[dict[str, Any]] = []
    worksheet_rows: list[dict[str, Any]] = []
    official_rows: list[dict[str, Any]] = []
    index_samples: list[dict[str, Any]] = []
    for split in ("development", "validation"):
        block = design[split]
        evaluation_periods = _month_range(block["start"], block["end"])
        for repo in block["repositories"]:
            run = selected_runs.get(repo)
            for period in evaluation_periods:
                history_periods = [_month_offset(period, delta) for delta in (-3, -2, -1)]
                sample_id = _sample_id(repo, period)
                metric_row = run["metric_by_period"].get(period) if run else None
                period_status = (
                    run["period_statuses"].get(period, "unknown") if run else "not_collected"
                )
                run_status = run["source_status"] if run else "not_collected"
                assignment_status, assignment_reason = (
                    _sample_status(
                        metric_row=metric_row,
                        source_status=run_status,
                        period_status=period_status,
                    )
                    if run
                    else ("not_collected", "pilot_item_not_success")
                )
                null_fields = ";".join(
                    field for field in METRIC_FIELDS
                    if metric_row is not None and metric_row[field] is None
                )
                base: dict[str, Any] = {
                    "sample_id": sample_id,
                    "repo": repo,
                    "split": split,
                    "period": period,
                    "assignment_status": assignment_status,
                    "assignment_reason": assignment_reason,
                    "source_run_id": run["source_run_id"] if run else "",
                    "curated_schema_version": run["schema_version"] if run else "",
                    "relative_curated_directory": run["relative_curated_directory"] if run else "",
                    "run_coverage_status": run_status,
                    "period_coverage_status": period_status,
                    "metric_row_present": "true" if metric_row is not None else "false",
                    "metric_null_fields": null_fields,
                    "material_preparation_source": _MATERIAL_SOURCE,
                    **_metric_values(metric_row),
                }
                for index, history_period in enumerate(history_periods, start=1):
                    prefix = f"history_{index}"
                    history_row = run["metric_by_period"].get(history_period) if run else None
                    history_coverage = (
                        run["period_statuses"].get(history_period, "unknown") if run else "not_collected"
                    )
                    base[f"{prefix}_period"] = history_period
                    base[f"{prefix}_coverage_status"] = history_coverage
                    base[f"{prefix}_metric_status"] = "present" if history_row is not None else "metric_missing"
                    base.update({f"{prefix}_{key}": value for key, value in _metric_values(history_row).items()})
                # The four annotation fields are deliberately empty in both blind copies.
                base.update(
                    reviewer_slot="reviewer-1",
                    expert_level="", confidence="", reason="", annotator_token="",
                )
                planned.append({key: base[key] for key in _assignment_fields()})
                worksheet_rows.append(base)

                if run:
                    official_rows.append({
                        "sample_id": sample_id,
                        "reference_status": "pending",
                        "reference_origin": "",
                        "expert_level": "",
                        "confidence": "",
                        "annotator_token": "",
                    })
                    index_samples.append({
                        "sample_id": sample_id,
                        "repo": repo,
                        "split": split,
                        "period": period,
                        "source_run_id": run["source_run_id"],
                        "curated_schema_version": run["schema_version"],
                        "relative_curated_directory": run["relative_curated_directory"],
                        "run_coverage_status": run_status,
                        "period_coverage_status": period_status,
                        "metric_row_present": metric_row is not None,
                        "source_evidence_sha256": run["source_evidence_sha256"],
                        "summary_sha256": run["summary_sha256"],
                        "metrics_sha256": run["metrics_sha256"],
                        "identity_and_exposure_audit": "not_asserted_by_reference_preparation",
                    })
    return planned, worksheet_rows, official_rows, index_samples


def _write_new(path: Path, payload: bytes) -> None:
    try:
        with path.open("xb") as handle:
            handle.write(payload)
    except OSError as exc:
        raise ReferencePreparationError("new references output could not be created") from exc


def prepare_references(evidence_root: Path) -> Path:
    root = Path(evidence_root).absolute()
    if _is_link_or_junction(root) or not root.is_dir():
        raise ReferencePreparationError("evidence root must be an existing ordinary directory")
    design_path = root / "research" / "design-identity-freeze.json"
    pilot_path = root / "outputs" / "m3-pilot.json"
    target = root / "research" / "references"
    for path in (design_path, pilot_path):
        if not _contained_without_reparse(path, root):
            raise ReferencePreparationError("fixed input path is unsafe")
    if not _contained_without_reparse(target, root) or _is_link_or_junction(target.parent):
        raise ReferencePreparationError("references output path is unsafe")
    if target.exists() or _is_link_or_junction(target):
        raise ReferencePreparationError("references output already exists")

    design_bytes = _read_plain_file(design_path, root, _MAX_JSON_BYTES)
    pilot_bytes = _read_plain_file(pilot_path, root, _MAX_JSON_BYTES)
    design = _validate_design(_parse_object(design_bytes, "design-identity-freeze.json"))
    report = _parse_object(pilot_bytes, "m3-pilot.json")
    pilot = _safe_report(report, _sha256(design_bytes))
    bindings, inputs_sha256 = _bound_inputs(root, design, _sha256(design_bytes), report, pilot)
    curated_root = root / "research" / "pilot" / "curated"
    if _is_link_or_junction(curated_root) or not _contained_without_reparse(curated_root, root):
        raise ReferencePreparationError("fixed curated root is unsafe")
    selected_runs: dict[str, dict[str, Any]] = {}
    for repo, item in pilot.items():
        if item.get("status") == "success":
            selected_runs[repo] = _read_success_run(root, curated_root, item, repo,
                                                  bindings, design["identity_registry"][repo])

    planned, worksheets, official, sample_index = _build_rows(design, selected_runs)
    if len(planned) != 144 or len(worksheets) != 144:
        raise ReferencePreparationError("frozen plan did not produce 144 review assignments")
    if len(official) != 12 * len(selected_runs):
        raise ReferencePreparationError("official references do not match successful selected runs")

    # Keep reviewer materials byte-identical except for an explicit non-answer slot.
    reviewer_two = [{**row, "reviewer_slot": "reviewer-2"} for row in worksheets]
    output_files = {
        "planned-assignment.csv": _csv_bytes(_assignment_fields(), planned),
        "reviewer-1.csv": _csv_bytes(_worksheet_fields(), worksheets),
        "reviewer-2.csv": _csv_bytes(_worksheet_fields(), reviewer_two),
        "references.csv": _csv_bytes(REFERENCE_FIELDS, official),
    }
    index = {
        "schema_version": 1,
        "kind": "model-quality-reference-sample-index",
        "design_signature": design["design_signature"],
        "pilot_report_sha256": _sha256(pilot_bytes),
        "pilot_inputs_freeze_sha256": inputs_sha256,
        "successful_run_count": len(selected_runs),
        "selected_evaluation_sample_count": len(sample_index),
        "samples": sample_index,
        "identity_and_exposure_audit": "not_asserted_by_reference_preparation",
    }
    output_files["selected-samples.json"] = (
        json.dumps(index, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode("utf-8")
    readme = """# 盲评材料说明\n\n本目录按冻结名单和时间窗生成：development、validation各6个仓库，每仓12个评价月，共144个计划样本。每个样本另列此前连续3个月的公开指标作为背景；背景月份不进入人工评价样本，也只取同一已选run，不拼接不同run。\n\n`reviewer-1.csv` 与 `reviewer-2.csv` 提供相同证据；只有 `reviewer_slot` 不同。材料仅展示13项公开月度原始指标、覆盖状态与历史上下文，不显示任何模型标识、模型分数、权重、等级阈值或他人答案。`null` 表示该指标明确不可用，`0` 是采集到的真实零值，空的当前指标表示该月缺少metrics行；`assignment_status`、覆盖状态和逐字段 `null` 清单分别保留这些差异。`not_collected`、`metric_missing`、`source_unknown`、`source_partial` 不可改写为0或健康判断；`source_full_metrics_present` 仅表示指标行与窗口来源完整，不是健康结论。\n\n`material_preparation_source` 标记AI整理的公开聚合数据；它不是AI标签或真人参考。人工栏 `expert_level`、`confidence`、`reason`、`annotator_token` 预留为空；未收到自愿独立评审前不填标签、身份、置信度或理由。评审理由应留在受控原始标注，不写入聚合报告。同票、unknown和分歧样本后续可按协议排除/处理。\n\n`planned-assignment.csv` 始终列出全部144个计划样本。`references.csv` 严格使用平台六列格式，只为M3报告中实际成功选定run的12个评价月生成 `pending` 行；缺metrics行仍显式pending，未采集样本不进入官方参考文件；没有成功run时只有表头。该文件留给后续真实盲评记录，不能把pending当标签。\n\n`selected-samples.json` 供M4核对运行、schema、样本月份和相对curated目录，并附摘要/metrics字节哈希。它只作本地完整性索引；本脚本仅将health文件作为不解析的字节纳入M3冻结整运行摘要，不把模型/分数带入盲表；不证明仓库家族独立或调参暴露情况，也不自动断言身份/独立性审计通过。\n\n指标是既有curated公开聚合口径：月度commit、issue/PR活动、release、活跃贡献者、PR合并率及已关闭/合并项目的耗时样本与中位数。持续时间是完成项的生命周期，不是首次响应；缺失、采集窗口、身份质量和公开API限制可能影响解释。它们不能单独证明项目健康、维护质量或因果关系。\n""".encode("utf-8")
    output_files["README.md"] = readme
    target.mkdir(mode=0o700, exist_ok=False)
    for name, payload in output_files.items():
        _write_new(target / name, payload)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-root", type=Path, required=True)
    args = parser.parse_args()
    output = prepare_references(args.evidence_root)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
