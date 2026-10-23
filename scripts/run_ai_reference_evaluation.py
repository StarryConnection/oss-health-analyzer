"""Offline, separate AI-only appendix: freeze anonymous cards, then audit/compare.

Never collect, select research parameters, create reveal receipts or alter models.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import secrets
from typing import Any

from project_health.analytics import ai_reference as ai
from project_health.analytics.activity_alerts import evaluate_alert_replay
from project_health.analytics.model_quality import (
    _EVALUATOR_SOURCES, _check_study_scope, _quality_consensus, _quality_scope_verified,
    _validate_model_quality_study,
)
from project_health.analytics.platform_validation import _read_references, _read_selected_sample
from project_health.analytics.research_health import _candidate_prediction_records
from project_health.application.curated_import import _contained_without_reparse, _is_link_or_junction
from scripts import prepare_model_quality_references as material
from scripts.run_model_quality_diagnostics import development_manifest

SOURCE_FILES = ("research/design-identity-freeze.json", "research/design-pilot-inputs-freeze.json", "outputs/m3-pilot.json")
RUN_FILES = ("summary.json", "metrics.jsonl", "health.json", "health-calibrated.json", "health-candidate-v1.json")
REPO = Path(__file__).resolve().parents[1]
IMPLEMENTATION = ("scripts/run_ai_reference_evaluation.py", "scripts/prepare_model_quality_references.py",
                  "src/project_health/analytics/ai_reference.py", "src/project_health/analytics/activity_alerts.py",
                  *("src/project_health/" + name for name in _EVALUATOR_SOURCES))
MAX_BYTES = 16 * 1024 * 1024


def _json(payload: bytes, name: str) -> dict:
    return material._parse_object(payload, name)


def _bytes(value: Any) -> bytes:
    return ai.canonical_bytes(value) + b"\n"


def _ordinary_root(path: Path) -> Path:
    path = path.absolute()
    if not path.is_dir() or not _contained_without_reparse(path, Path(path.anchor)) or _is_link_or_junction(path):
        raise ai.AIReferenceError("root_missing_or_reparse")
    return path


def _read(root: Path, relative: str) -> bytes:
    p = PurePosixPath(relative)
    if p.is_absolute() or ".." in p.parts or "\\" in relative or ":" in relative:
        raise ai.AIReferenceError("relative_path_invalid")
    return material._read_plain_file(root / relative, root, MAX_BYTES)


def _new(root: Path, relative: str, payload: bytes) -> None:
    path = root / relative
    if not _contained_without_reparse(path, root):
        raise ai.AIReferenceError("output_path_unsafe")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not _contained_without_reparse(path, root):
        raise ai.AIReferenceError("output_path_unsafe")
    material._write_new(path, payload)


def _load_runs(root: Path) -> tuple[dict, dict, dict, dict]:
    design_payload = _read(root, SOURCE_FILES[0])
    design = material._validate_design(_json(design_payload, "identity design"))
    pilot = _json(_read(root, SOURCE_FILES[2]), "pilot")
    selected = material._safe_report(pilot, ai.digest(design_payload))
    bindings, scope_sha = material._bound_inputs(root, design, ai.digest(design_payload), pilot, selected)
    if set(selected) != set(material.PILOT_REPOSITORIES) or any(x["status"] != "success" for x in selected.values()):
        raise ai.AIReferenceError("exact_two_successful_pilot_repositories_required")
    runs = {repo: material._read_success_run(root, root / "research/pilot/curated", selected[repo], repo,
                                            bindings, design["identity_registry"][repo])
            for repo in material.PILOT_REPOSITORIES}
    if any(r["period_count"] != 15 for r in runs.values()):
        raise ai.AIReferenceError("fifteen_month_same_run_history_required")
    return design, pilot, runs, {"scope_sha256": scope_sha}


def _cards(design: dict, runs: dict, salt: str) -> tuple[dict, dict, dict]:
    _, _, _, index = material._build_rows(design, runs)
    if len(index) != 24 or any(x["split"] != "development" for x in index):
        raise ai.AIReferenceError("exact_twenty_four_development_months_required")
    cards, mapping = [], []
    for sample in index:
        key = "s-" + ai.digest((salt + "\n" + sample["sample_id"]).encode())[:24]
        run = runs[sample["repo"]]
        months = []
        for offset in (-3, -2, -1, 0):
            period = material._month_offset(sample["period"], offset)
            row = run["metric_by_period"].get(period)
            coverage = run["period_statuses"].get(period, "missing")
            if row is None or coverage != "full" or run["source_status"] != "full":
                raise ai.AIReferenceError("complete_same_run_current_and_history_required")
            months.append({"relative_month": offset, "metric_status": "present", "coverage_status": coverage,
                           "metrics": {name: row[name] for name in ai.METRICS}})
        cards.append({"sample_id": key, "months": months})
        mapping.append({"sample_id": key, "source_sample_id": sample["sample_id"], "source": sample})
    cards.sort(key=lambda x: x["sample_id"])
    mapping.sort(key=lambda x: x["sample_id"])
    document = {"schema_version": 1, "notes": ai.NOTES, "cards": cards}
    ai.validate_cards(document)
    return document, {"salt": salt, "samples": mapping}, {"samples": index}


def _rubric(protocol: str) -> str:
    lines = []
    for level in (*ai.LEVELS, "unknown"):
        matches = [line for line in protocol.splitlines() if line.startswith(f"| {level} |")]
        if len(matches) != 1:
            raise ai.AIReferenceError("five_textual_rubric_rows_required")
        lines.append(matches[0])
    return ("这些是对公开维护活动的主观弱参考，不是项目价值、代码质量、安全性或因果真值。\n"
            "| 等级 | 文字定义 |\n| --- | --- |\n" + "\n".join(lines) + "\n")


def implementation_hashes() -> dict:
    return {name: ai.digest((REPO / name).read_bytes()) for name in IMPLEMENTATION}


def freeze_inputs(source_root: Path, target: Path, agent_profile: Path) -> dict:
    source_root = _ordinary_root(source_root)
    target = target.absolute()
    _ordinary_root(target.parent)
    if target.exists() or _is_link_or_junction(target) or not _contained_without_reparse(target, Path(target.anchor)):
        raise ai.AIReferenceError("freeze_output_exists_or_unsafe")
    if source_root == target or source_root in target.parents:
        raise ai.AIReferenceError("freeze_cannot_be_inside_original_evidence")
    design, pilot, runs, metadata = _load_runs(source_root)
    cards, mapping, index = _cards(design, runs, secrets.token_hex(24))
    source_payloads = {name: _read(source_root, name) for name in SOURCE_FILES}
    for run in runs.values():
        buffers = [_read(source_root, run["relative_curated_directory"] + "/" + name) for name in RUN_FILES]
        if ai.digest(b"\0".join(buffers)) != run["source_evidence_sha256"]:
            raise ai.AIReferenceError("source_changed_before_copy")
        for name, payload in zip(RUN_FILES, buffers):
            source_payloads[run["relative_curated_directory"] + "/" + name] = payload
    protocol = (REPO / "docs/model_quality_protocol.md").read_text(encoding="utf-8")
    rubric = _rubric(protocol)
    prompt = ai.PROMPT
    task = prompt + rubric + "\n证据卡JSON：\n" + ai.canonical_bytes(cards).decode("utf-8")
    profile_root = _ordinary_root(agent_profile.absolute().parent)
    profile = material._read_plain_file(agent_profile.absolute(), profile_root, MAX_BYTES)
    profile_text = profile.decode("utf-8")
    header = profile_text.split("---", 2)
    if len(header) != 3:
        raise ai.AIReferenceError("rater_profile_not_isolated")
    fields = dict(line.split(":", 1) for line in header[1].splitlines() if ":" in line)
    fields = {key.strip(): value.strip() for key, value in fields.items()}
    expected = {"inheritProjectContext": "false", "inheritSkills": "false", "defaultContext": "fresh",
                "tools": "read", "extensions": "", "thinking": "max", "model": "openai-codex/gpt-6-luna",
                "systemPromptMode": "replace"}
    excluded = {part.strip() for part in fields.get("excludeTools", "").split(",")}
    if (any(fields.get(key) != value for key, value in expected.items())
            or not {"read", "contact_supervisor", "subagent", "bg_wait"} <= excluded
            or any(fields.get(key) for key in ("defaultReads", "memory", "skills", "subagentOnlyExtensions"))):
        raise ai.AIReferenceError("rater_profile_not_isolated")
    source_payloads["research/references/selected-samples.json"] = _bytes(index)
    source_payloads["source-study-manifest.json"] = _bytes(development_manifest(
        _json(source_payloads[SOURCE_FILES[1]], "bound scope"), index, metadata["scope_sha256"]))
    payloads = {"source/" + name: payload for name, payload in source_payloads.items()}
    payloads.update({"cards.json": _bytes(cards), "sample-mapping.json": _bytes(mapping),
                     "policy.json": _bytes(ai.POLICY), "vote-schema.json": _bytes(ai.VOTE_SCHEMA),
                     "prompt.md": prompt.encode(), "rubric.md": rubric.encode(), "grading-task.txt": task.encode(),
                     "agent-profile.md": profile})
    manifest = {"schema_version": 1, "kind": "ai-reference-input-freeze", "status": "ai_reference_only",
                "sample_count": 24, "planned_judgments": 72, "human_reference_count": 0,
                "files": {name: ai.digest(payload) for name, payload in sorted(payloads.items())},
                "policy_sha256": ai.digest(_bytes(ai.POLICY)), "task_sha256": ai.digest(task.encode()),
                "implementation_at_freeze": implementation_hashes(),
                "source_scope_sha256": metadata["scope_sha256"], "source": "two_known_exposed_development_repositories",
                "created_at": datetime.now(timezone.utc).isoformat()}
    manifest_payload = _bytes(manifest)
    target.mkdir(exist_ok=False)
    for name, payload in payloads.items():
        _new(target, name, payload)
    _new(target, "input-manifest.json", manifest_payload)
    receipt = {"kind": "ai-reference-local-freeze-receipt", "manifest_sha256": ai.digest(manifest_payload),
               "task_sha256": manifest["task_sha256"], "policy_sha256": manifest["policy_sha256"],
               "sample_count": 24, "planned_judgments": 72, "not_a_signature_or_formal_reveal": True}
    _new(target.parent, target.name + "-receipt.json", _bytes(receipt))
    return receipt


def verify_bundle(frozen: Path, expected_sha: str) -> tuple[dict, dict, dict, dict]:
    root = _ordinary_root(frozen)
    manifest_payload = _read(root, "input-manifest.json")
    if ai.digest(manifest_payload) != expected_sha:
        raise ai.AIReferenceError("input_manifest_hash_mismatch")
    manifest = _json(manifest_payload, "input manifest")
    if manifest.get("kind") != "ai-reference-input-freeze" or not isinstance(manifest.get("files"), dict):
        raise ai.AIReferenceError("input_manifest_invalid")
    for name, expected in manifest["files"].items():
        if ai.digest(_read(root, name)) != expected:
            raise ai.AIReferenceError("frozen_file_hash_mismatch:" + name)
    if _read(root, "policy.json") != _bytes(ai.POLICY) or _read(root, "vote-schema.json") != _bytes(ai.VOTE_SCHEMA):
        raise ai.AIReferenceError("aggregation_policy_changed")
    if _read(root, "prompt.md") != ai.PROMPT.encode():
        raise ai.AIReferenceError("prompt_changed")
    cards = _json(_read(root, "cards.json"), "cards")
    mapping = _json(_read(root, "sample-mapping.json"), "sample mapping")
    design, _, runs, metadata = _load_runs(root / "source")
    rebuilt, remapped, _ = _cards(design, runs, mapping["salt"])
    if rebuilt != cards or remapped != mapping or metadata["scope_sha256"] != manifest["source_scope_sha256"]:
        raise ai.AIReferenceError("cards_or_mapping_do_not_match_bound_source")
    if manifest["sample_count"] != 24 or manifest["planned_judgments"] != 72 or manifest["human_reference_count"] != 0:
        raise ai.AIReferenceError("manifest_counts_invalid")
    if ai.digest(_read(root, "grading-task.txt")) != manifest["task_sha256"]:
        raise ai.AIReferenceError("grading_task_hash_mismatch")
    return manifest, cards, mapping, runs


def _csv_bytes(rows: list[dict], fields: tuple | list) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def _predictions(sample: dict) -> dict:
    result = {}
    for name in ai.MODELS[:2]:
        doc = sample["models"].get(name)
        result[name] = (None if doc is None else {"level": doc["level"], "parameter_signature": doc["parameter_signature"],
                        "component_availability": list(doc["components"]), "subitem_availability": None,
                        "abstention_reason": None})
    document = sample.get("candidate_document")
    record = None if document is None else _candidate_prediction_records(document).get(sample["period"])
    result["candidate-v1"] = (None if record is None else {**record, "parameter_signature": document["candidate"]["parameter_signature"]})
    return result


def _run_records(records: dict, manifest: dict) -> dict:
    if not isinstance(records, dict) or set(records) != set(ai.JUDGES):
        raise ai.AIReferenceError("run_record_judges_invalid")
    ids = []
    for judge in ai.JUDGES:
        record = records[judge]
        if (not isinstance(record, dict) or not isinstance(record.get("run_id"), str) or not record["run_id"]
                or record.get("context") != "fresh" or type(record.get("tools_used_count")) is not int or record["tools_used_count"] != 0
                or record.get("requested_model") != "openai-codex/gpt-6-luna:max"
                or record.get("input_task_sha256") != manifest["task_sha256"]
                or record.get("status") not in {"complete", "failed"}):
            raise ai.AIReferenceError("run_record_not_isolated_or_bound")
        if record["status"] == "complete":
            required = {"resolved_model": "openai-codex/gpt-6-luna", "thinking": "max",
                        "input_task_present_unchanged": True, "disable_ambient_extensions": True}
            numbers = {"user_message_count": 1, "assistant_message_count": 1, "turn_count": 1, "exit_code": 0}
            if (any(record.get(key) != value or type(record.get(key)) is not type(value) for key, value in required.items())
                    or any(type(record.get(key)) is not int or record[key] != value for key, value in numbers.items())
                    or any(not _is_sha256(record.get(key)) for key in
                           ("raw_sha256", "runtime_sha256", "actual_user_message_sha256"))):
                raise ai.AIReferenceError("completed_run_actual_properties_unverified")
        ids.append(record["run_id"])
    if len(set(ids)) != 3 or len(set(ai.TOKENS.values())) != 3:
        raise ai.AIReferenceError("judge_run_or_token_reused")
    return records


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _expected_user_message(task: str, original_output_path: str) -> str:
    """Exact known benign runtime routing wrapper, not arbitrary extra context."""
    if (not isinstance(original_output_path, str) or not original_output_path
            or any(c in original_output_path for c in ("\n", "\r", "\0"))):
        raise ai.AIReferenceError("runtime_output_route_invalid")
    return ("Task: " + task + "\n\n---\n**Output:**\nReturn the complete artifact in your final response.\n"
            "The runtime will persist it to exactly this path: " + original_output_path + "\n"
            "Do not call contact_supervisor merely because no write-capable tool is available.\n"
            "This path is authoritative for this run.\n"
            "Ignore any other output filename or output path mentioned elsewhere, including output destinations in the system prompt or the task instructions.")


def _read_vote_packet(votes_dir: Path, judge: str, record: dict, task: str) -> tuple[dict, dict]:
    # Read once: the hash checked against the captured run is the same payload parsed below.
    payload = _read(votes_dir, judge + ".json")
    if ai.digest(payload) != record["raw_sha256"]:
        raise ai.AIReferenceError("vote_raw_hash_mismatch:" + judge)
    runtime_bytes = _read(votes_dir, judge + ".runtime.json")
    message_bytes = _read(votes_dir, judge + ".user-message.txt")
    if (ai.digest(runtime_bytes) != record["runtime_sha256"]
            or ai.digest(message_bytes) != record["actual_user_message_sha256"]):
        raise ai.AIReferenceError("runtime_evidence_hash_mismatch:" + judge)
    runtime = _json(runtime_bytes, "runtime evidence")
    bound_keys = ("run_id", "context", "requested_model", "resolved_model", "thinking", "tools_used_count",
                  "user_message_count", "assistant_message_count", "turn_count", "exit_code", "disable_ambient_extensions")
    if (runtime.get("source") != "native_subagent_status_and_session_projection"
            or runtime.get("judge") != judge or runtime.get("state") != "complete"
            or runtime.get("step_state") != "complete" or runtime.get("skills") != []
            or runtime.get("raw_output_sha256") != record["raw_sha256"]
            or not _is_sha256(runtime.get("native_status_sha256"))
            or not _is_sha256(runtime.get("native_session_sha256"))
            or any(runtime.get(key) != record[key] or type(runtime.get(key)) is not type(record[key]) for key in bound_keys)):
        raise ai.AIReferenceError("runtime_properties_mismatch:" + judge)
    message = message_bytes.decode("utf-8")
    expected = _expected_user_message(task, runtime.get("original_output_path"))
    if message != expected:
        raise ai.AIReferenceError("runtime_input_boundary_unverified:" + judge)
    document, repair = _parse_vote(payload)
    return document, {"status": "complete", "raw_sha256": ai.digest(payload), "format_repair": repair,
                      "runtime_sha256": ai.digest(runtime_bytes), "actual_user_message_sha256": ai.digest(message_bytes),
                      "runtime_input_boundary": "exact_frozen_task_plus_known_output_routing_wrapper"}


def _parse_vote(payload: bytes) -> tuple[dict, str | None]:
    stripped = payload.strip()
    repair = None
    if stripped.startswith(b"```json\n") and stripped.endswith(b"```"):
        stripped = stripped[len(b"```json\n"):-3].strip()
        repair = "removed_single_json_fence_no_vote_changes"
    try:
        return _json(stripped, "raw AI votes"), repair
    except (ValueError, UnicodeDecodeError):
        return {"invalid_raw_response": True}, repair


def render_markdown(report: dict) -> str:
    counts = report["votes"]["counts"]
    lines = ["# AI弱参考探索性对照（不是独立真人效度验证）", "",
             "两个已暴露开发仓、24评价月。三份同模型隔离AI回答，不是三个统计独立模型。",
             "AI票不计真人；不调权重、不搜索原型、不产生正式冻结/揭盲、不改默认模型。", "",
             f"合法判断 {counts['valid_judgments']}/72；invalid {counts['invalid_judgments']}，missing {counts['missing_judgments']}，failed {counts['failed_judgments']}。",
             f"三票同一已知档 {counts['unanimous_known_samples']}；两票多数 {counts['majority_known_samples']}；最终unknown {counts['unknown_samples']}。",
             "四类数量：" + json.dumps(counts["reference_class_counts"], ensure_ascii=False), "",
             "## 各模型：分母与参数/组件分层", "",
             "| 模型 | 可评分/24 | 有AI参考的比较分层n | 与AI参考一致率 | 等级MAE | AI参考macro-F1 |", "| --- | --- | --- | --- | --- | --- |"]
    for name, model in report["comparison"]["models"].items():
        if not model["strata"]:
            lines.append(f"| {name} | {model['scorable_count']} | 0 | null | null | null |")
        for group in model["strata"]:
            lines.append(f"| {name} | {model['scorable_count']} | {group['sample_count']} | {group['ai_reference_agreement']} | {group['ordinal_mae']} | {group['macro_f1']} |")
    lines += ["", "各行是自己的合法参数/组件分层；不能直接跨行排名。缺类macro-F1为null。混淆矩阵、支持数、排除原因与样本ID见JSON。", "", "## 成对可比性"]
    for pair in report["comparison"]["paired_comparisons"]:
        lines.append(f"- {pair['left_model']} vs {pair['right_model']}：{pair['status']}；分层数 {len(pair['strata'])}，排除 {json.dumps(pair['excluded_samples'], ensure_ascii=False)}。")
    lines += ["", "## 来源隔离与限制", "",
              "正式参考读入核验：" + json.dumps(report["formal_reference_exclusion_check"], ensure_ascii=False),
              "没有独立真人金标、独立家族验证或线上前瞻；不计算显著性/簇区间。同模型三会话可能共同偏误；一致不等于真实正确。",
              "预警只读确定性代理回放，不使用AI票作事件。历史快照回放不是当时真实可得快照。",
              "预警回放：" + json.dumps(report["activity_replay"], ensure_ascii=False),
              "", "原始理由只留受控票据附件；本聚合报告不复述理由。参数/源字节/输入与回答摘要见integrity。", ""]
    return "\n".join(lines)


def evaluate_bundle(frozen: Path, expected_sha: str, votes_dir: Path, output: Path) -> dict:
    manifest, cards, mapping, runs = verify_bundle(frozen, expected_sha)
    votes_dir = _ordinary_root(votes_dir)
    output = output.absolute()
    _ordinary_root(output.parent)
    if output.exists() or _is_link_or_junction(output) or not _contained_without_reparse(output, Path(output.anchor)):
        raise ai.AIReferenceError("evaluation_output_exists_or_unsafe")
    if output == frozen or frozen in output.parents:
        raise ai.AIReferenceError("output_cannot_modify_frozen_inputs")
    records_bytes = _read(votes_dir, "runs.json")
    records = _run_records(_json(records_bytes, "AI run records"), manifest)
    documents, raw_integrity = {}, {}
    for judge in ai.JUDGES:
        if records[judge]["status"] == "failed":
            documents[judge] = None
            raw_integrity[judge] = {"status": "failed", "raw_sha256": None}
        else:
            documents[judge], raw_integrity[judge] = _read_vote_packet(
                votes_dir, judge, records[judge], _read(frozen, "grading-task.txt").decode("utf-8"))
    aggregate = ai.aggregate_votes(cards, documents)
    source_ids = {row["sample_id"]: row["source_sample_id"] for row in mapping["samples"]}
    ref_rows = ai.reference_rows(aggregate, source_ids)
    references_bytes = _csv_bytes(ref_rows, material.REFERENCE_FIELDS)
    raw_study = _json(_read(frozen, "source/source-study-manifest.json"), "source study")
    raw_study["research"]["annotator_audit"] = {token: "non_independent" for token in ai.TOKENS.values()}
    study = _validate_model_quality_study(raw_study)
    study["_authorized_scope"] = _check_study_scope(study, frozen / "source" / SOURCE_FILES[1])
    samples = [_read_selected_sample(frozen / "source/research/pilot/curated", sample, include_candidate=True) for sample in study["samples"]]
    if not _quality_scope_verified(study, samples):
        raise ai.AIReferenceError("copied_source_identity_or_bytes_not_bound")
    # Payload and parsed rows are the same bytes; a real strict-name copy is emitted below.
    reference_data = _read_references(output / "strict-reference-bundle/references.csv", study, payload=references_bytes)
    _, formal_counts, formal_audit = _quality_consensus(reference_data, study, study["samples"])
    if (formal_counts["provided_independent_human_annotation_count"] != 0 or formal_counts["usable_consensus_count"] != 0
            or formal_counts["provided_ai_annotation_count"] != aggregate["counts"]["valid_judgments"]):
        raise ai.AIReferenceError("AI_origin_leaked_into_formal_human_reference")
    by_original = {sample["sample_id"]: sample for sample in samples}
    prediction_samples = []
    for item in mapping["samples"]:
        sample = by_original[item["source_sample_id"]]
        prediction_samples.append({"sample_id": item["sample_id"],
            "eligible": sample["source_status"] == sample["period_source_status"] == "full" and sample["metric_row_present"],
            "predictions": _predictions(sample)})
    replay = []
    for repo, run in runs.items():
        sample = next(s for s in samples if s["repo"] == repo)
        baseline = _json(_read(frozen, "source/" + run["relative_curated_directory"] + "/health.json"), "baseline health")
        result = evaluate_alert_replay(sample["_summary"], sample["_metric_rows"], baseline_health=baseline)
        replay.append({"repo": repo, "eligible_origins": result["eligible_origins"],
                       "proxy_events": result["deduplicated_events"], "metrics": result["metrics"],
                       "comparison": result["comparison"], "status": "unvalidated_development_proxy_replay"})
    report = {"schema_version": 1, "kind": "ai-reference-model-comparison", "status": "ai_reference_only",
              "source": "ai_generated", "human_reference_count": 0, "votes": {"counts": aggregate["counts"]},
              "comparison": ai.compare_models(prediction_samples, aggregate), "activity_replay": replay,
              "formal_reference_exclusion_check": {"ai_rows": formal_counts["provided_ai_annotation_count"],
                  "human_rows": formal_counts["provided_independent_human_annotation_count"],
                  "usable_human_consensus": formal_counts["usable_consensus_count"],
                  "independent_annotators": formal_counts["independent_annotator_count"],
                  "reference_origin_audit": formal_audit["reference_origin_audit"]},
              "integrity": {"input_manifest_sha256": expected_sha, "raw_votes": raw_integrity,
                            "run_records_sha256": ai.digest(records_bytes), "task_sha256": manifest["task_sha256"],
                            "implementation": implementation_hashes(),
                            "implementation_changed_since_input_freeze": implementation_hashes() != manifest["implementation_at_freeze"]},
              "limitations": ["known_exposed_development_data_only", "same_model_sessions_not_independent_models",
                              "no_true_health_accuracy_claim", "no_bootstrap_or_significance", "no_parameters_selected",
                              "numeric_citations_validated_not_all_natural_language_semantics",
                              "runtime_evidence_is_local_attestation_not_remote_signature"]}
    disagreement_rows = []
    for row in aggregate["consensus"]:
        if row["kind"] != "unanimous_known":
            disagreement_rows.append({"sample_id": row["sample_id"], "ai_reference": row["level"], "kind": row["kind"],
                                      **{judge: row["votes"][judge]["level"] or row["votes"][judge]["status"] for judge in ai.JUDGES}})
    output.mkdir(exist_ok=False)
    _new(output, "ai-references.csv", references_bytes)
    _new(output, "strict-reference-bundle/references.csv", references_bytes)
    _new(output, "ai-study-manifest.json", _bytes(raw_study))
    _new(output, "vote-audit.json", _bytes(aggregate["audit"]))
    _new(output, "ai-consensus.json", _bytes({"source": "ai_generated", "human_reference_count": 0,
                                            "counts": aggregate["counts"], "samples": aggregate["consensus"]}))
    _new(output, "disagreements.csv", _csv_bytes(disagreement_rows, ["sample_id", "ai_reference", "kind", *ai.JUDGES]))
    _new(output, "ai-reference-evaluation.json", _bytes(report))
    _new(output, "ai-reference-evaluation.md", render_markdown(report).encode("utf-8"))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("freeze")
    prepare.add_argument("--source-evidence", type=Path, required=True)
    prepare.add_argument("--output", type=Path, required=True)
    prepare.add_argument("--agent-profile", type=Path, required=True)
    evaluate = commands.add_parser("evaluate")
    evaluate.add_argument("--frozen", type=Path, required=True)
    evaluate.add_argument("--expected-manifest-sha256", required=True)
    evaluate.add_argument("--votes", type=Path, required=True)
    evaluate.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        print(json.dumps(freeze_inputs(args.source_evidence, args.output, args.agent_profile), ensure_ascii=False))
    else:
        report = evaluate_bundle(args.frozen, args.expected_manifest_sha256, args.votes, args.output)
        print(json.dumps({"status": report["status"], "counts": report["votes"]["counts"], "formal": report["formal_reference_exclusion_check"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
