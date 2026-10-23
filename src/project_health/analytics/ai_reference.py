"""AI weak-reference appendix only; never a human consensus or quality gate."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
import hashlib
import json
import math
import re
from typing import Any

from project_health.analytics.model_quality import _quality_classification_metrics
from project_health.analytics.platform_validation import REFERENCE_FIELDS
from project_health.api.curated import _COUNT_FIELDS, _NUMBER_FIELDS

LEVELS = ("healthy", "stable", "warning", "risk")
JUDGES = ("ai-a", "ai-b", "ai-c")
MODELS = ("baseline-v1", "calibrated-v1", "candidate-v1")
METRICS = (*_COUNT_FIELDS, *_NUMBER_FIELDS)
TOKENS = {name: "a-" + hashlib.sha256(name.encode()).hexdigest()[:16] for name in JUDGES}
POLICY = {
    "schema_version": 1, "source": "ai_generated", "status": "ai_reference_only",
    "judges": list(JUDGES), "majority_minimum": 2,
    "unknown_is_not_a_known_vote": True, "confidence_weighted": False,
    "missing_or_invalid_votes_retained": True, "parameter_search": False,
    "macro_f1_requires_four_actual_classes": True, "statistical_independence_claimed": False,
    "human_reference_count": 0,
}
VOTE_SCHEMA = {
    "schema_version": 1,
    "top_fields": ["schema_version", "votes"],
    "vote_fields": ["sample_id", "level", "confidence", "evidence", "reason"],
    "level_values": [*LEVELS, "unknown"],
    "confidence": "finite number in [0,1], not probability, not weighted",
    "evidence": "1..8 distinct {field,value}; field=m0.commit_count or m-1.pr_merge_rate etc; exact card value including null",
    "reason": "1..300 characters, qualitative Chinese; no Arabic digits or model/score/weight claims; all numeric claims belong in evidence",
}
NOTES = {
    "scope": "Public monthly activity evidence, current and three preceding UTC months; not project value, code quality, security or causal truth.",
    "time": "Relative months -3,-2,-1,0; 0 is the month to judge. No future observations. Commit event time follows legacy GitHub author timestamp with committer timestamp fallback.",
    "missing": "0 is an observed zero. null is unavailable, not zero. metric_status and coverage_status are separate. Duration null with zero completed samples means no duration observation.",
    "snapshot": "Historical event counts reconstructed from a later collected snapshot, not live historical as-of observations. Closed/merged duration is completed-item lifecycle, NOT first response time; open unfinished items are not duration samples.",
    "pr_merge_rate": "Merged PR count / closed PR count in that month; not fraction of newly opened PRs later merged. Null when denominator is zero or source unavailable.",
    "active_contributor_count": "Distinct identified actors in public monthly events; not total lifetime contributors or a contributor snapshot.",
    "counts": "commit/issue_opened/issue_closed/pr_opened/pr_closed/pr_merged/release are monthly counts. Issue/PR duration_sample_count is completed usable duration observations; median_days is days.",
    "interpretation": "Use the same five textual categories, consider continuity and context; do not invent numerical grading thresholds or infer health from popularity/size alone. Subjective weak reference only.",
}
PROMPT = """你是AI活动证据评审，不是真人评审。只使用本任务给出的匿名公开证据，不推测项目身份，不引用外部知识或任何评分公式。思考与理由用中文。
任务：分别评价每张卡的m0维护状态，历史m-3..m-1只供背景，不是其它待评分样本。五档文字量表是判断依据，unknown是合法答案；confidence只是主观记录，不投票加权。
你不能查看其它评审的答案。每张卡恰好一票；不得补造缺失指标、预测未来或复述任何系统模型结果。
仅返回一个严格JSON对象：{"schema_version":1,"votes":[...]}，不要Markdown代码围栏或前后说明。
每票严格五字段：sample_id、level、confidence、evidence、reason。level只能healthy/stable/warning/risk/unknown；confidence为0..1有限数。
evidence必须是1到8个不重复的{"field":"m0.commit_count","value":原始数值或null}，可用m-3/m-2/m-1/m0及卡中13项指标。字段和值必须逐字义对应本卡，不能引用其它卡。
reason只写简短定性中文解释，不超过300字，不写任何阿拉伯数字；所有数值依据仅写在evidence，不提模型、分数、权重或不存在的指标。不为增加已知档覆盖而回避unknown。
以下文字量表与卡片即全部材料：
"""


class AIReferenceError(ValueError):
    """Invalid or unbound AI appendix material; never silently repair a vote."""


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def validate_cards(document: Any) -> dict[str, dict]:
    if (not isinstance(document, dict) or set(document) != {"schema_version", "notes", "cards"}
            or type(document["schema_version"]) is not int or document["schema_version"] != 1
            or document["notes"] != NOTES or not isinstance(document["cards"], list)
            or not 1 <= len(document["cards"]) <= 24):
        raise AIReferenceError("cards_document_invalid")
    result = {}
    for card in document["cards"]:
        if (not isinstance(card, dict) or set(card) != {"sample_id", "months"}
                or not isinstance(card["sample_id"], str)
                or re.fullmatch(r"s-[a-f0-9]{24}", card["sample_id"]) is None
                or card["sample_id"] in result or not isinstance(card["months"], list)
                or len(card["months"]) != 4):
            raise AIReferenceError("card_identity_or_shape_invalid")
        for offset, month in zip((-3, -2, -1, 0), card["months"]):
            if (not isinstance(month, dict) or set(month) != {"relative_month", "metric_status", "coverage_status", "metrics"}
                    or type(month["relative_month"]) is not int or month["relative_month"] != offset
                    or month["metric_status"] not in {"present", "missing"}
                    or month["coverage_status"] not in {"full", "partial", "unknown", "missing"}
                    or not isinstance(month["metrics"], dict) or set(month["metrics"]) != set(METRICS)):
                raise AIReferenceError("card_month_invalid")
            for field, value in month["metrics"].items():
                if value is None:
                    continue
                if type(value) not in (int, float) or value < 0 or (isinstance(value, float) and not math.isfinite(value)):
                    raise AIReferenceError("card_metric_invalid")
                if field in _COUNT_FIELDS and type(value) is not int:
                    raise AIReferenceError("card_count_invalid")
                if field == "pr_merge_rate" and value > 1:
                    raise AIReferenceError("card_rate_invalid")
            if month["metric_status"] == "missing" and any(v is not None for v in month["metrics"].values()):
                raise AIReferenceError("missing_row_has_values")
        result[card["sample_id"]] = card
    return result


def _validate_vote(vote: Any, card: dict) -> dict:
    if not isinstance(vote, dict) or set(vote) != {"sample_id", "level", "confidence", "evidence", "reason"}:
        raise AIReferenceError("vote_fields_invalid")
    if not isinstance(vote["level"], str) or vote["level"] not in (*LEVELS, "unknown"):
        raise AIReferenceError("vote_level_invalid")
    confidence = vote["confidence"]
    if type(confidence) not in (int, float) or not 0 <= confidence <= 1:
        raise AIReferenceError("vote_confidence_invalid")
    reason = vote["reason"]
    if (not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 300
            or re.search(r"[0-9]|baseline|calibrated|candidate|模型|分数|权重", reason, re.I)):
        raise AIReferenceError("vote_reason_invalid")
    evidence = vote["evidence"]
    if not isinstance(evidence, list) or not 1 <= len(evidence) <= 8:
        raise AIReferenceError("vote_evidence_invalid")
    seen = set()
    for item in evidence:
        if not isinstance(item, dict) or set(item) != {"field", "value"} or not isinstance(item["field"], str):
            raise AIReferenceError("vote_evidence_invalid")
        match = re.fullmatch(r"m(-3|-2|-1|0)\.([a-z_]+)", item["field"])
        if match is None or match[2] not in METRICS or item["field"] in seen:
            raise AIReferenceError("vote_evidence_field_invalid")
        seen.add(item["field"])
        actual = card["months"][int(match[1]) + 3]["metrics"][match[2]]
        value = item["value"]
        if actual is None:
            matches = value is None
        else:
            matches = type(value) in (int, float) and value == actual
        if not matches:
            raise AIReferenceError("vote_evidence_value_mismatch")
    return dict(vote)


def audit_judge(document: Any, cards: dict[str, dict]) -> dict[str, dict]:
    """Preserve every slot, including missing/failed/invalid, without re-voting."""
    if document is None:
        return {key: {"status": "failed", "reason_code": "run_failed_or_no_artifact"} for key in cards}
    if (not isinstance(document, dict) or set(document) != {"schema_version", "votes"}
            or type(document["schema_version"]) is not int or document["schema_version"] != 1
            or not isinstance(document["votes"], list) or len(document["votes"]) > len(cards)):
        return {key: {"status": "invalid", "reason_code": "vote_document_invalid"} for key in cards}
    by_id = {}
    for vote in document["votes"]:
        sample = vote.get("sample_id") if isinstance(vote, dict) else None
        if not isinstance(sample, str) or sample not in cards or sample in by_id:
            return {key: {"status": "invalid", "reason_code": "vote_identity_unknown_or_duplicate"} for key in cards}
        by_id[sample] = vote
    result = {}
    for key, card in cards.items():
        if key not in by_id:
            result[key] = {"status": "missing", "reason_code": "vote_missing"}
            continue
        try:
            vote = _validate_vote(by_id[key], card)
            result[key] = {"status": "valid", "vote": vote}
        except AIReferenceError as exc:
            result[key] = {"status": "invalid", "reason_code": str(exc)}
    return result


def aggregate_votes(card_document: dict, documents: Mapping[str, Any]) -> dict:
    cards = validate_cards(card_document)
    if set(documents) != set(JUDGES):
        raise AIReferenceError("judge_set_invalid")
    audit = {judge: audit_judge(documents[judge], cards) for judge in JUDGES}
    consensus, statuses = [], Counter()
    for key in cards:
        slots = {judge: audit[judge][key] for judge in JUDGES}
        statuses.update(slot["status"] for slot in slots.values())
        valid = [slot["vote"]["level"] for slot in slots.values() if slot["status"] == "valid"]
        known = Counter(level for level in valid if level in LEVELS)
        majority = next((level for level, count in known.items() if count >= 2), "unknown")
        kind = ("unanimous_known" if len(valid) == 3 and valid.count(majority) == 3 and majority != "unknown"
                else "majority_known" if majority != "unknown" else "unknown")
        consensus.append({"sample_id": key, "level": majority, "kind": kind,
                          "all_three_unknown": len(valid) == 3 and valid.count("unknown") == 3,
                          "known_disagreement": len(known) > 1,
                          "votes": {j: {"status": s["status"], "level": s.get("vote", {}).get("level")}
                                    for j, s in slots.items()}})
    return {"schema_version": 1, "status": "ai_reference_only", "source": "ai_generated",
            "human_reference_count": 0, "audit": audit, "consensus": consensus,
            "counts": {"planned_samples": len(cards), "planned_judgments": len(cards) * 3,
                       **{f"{status}_judgments": statuses[status] for status in ("valid", "invalid", "missing", "failed")},
                       "unanimous_known_samples": sum(x["kind"] == "unanimous_known" for x in consensus),
                       "majority_known_samples": sum(x["kind"] == "majority_known" for x in consensus),
                       "all_three_unknown_samples": sum(x["all_three_unknown"] for x in consensus),
                       "unknown_samples": sum(x["level"] == "unknown" for x in consensus),
                       "known_disagreement_samples": sum(x["known_disagreement"] for x in consensus),
                       "reference_class_counts": {level: sum(x["level"] == level for x in consensus) for level in LEVELS}}}


def reference_rows(aggregate: dict, source_ids: Mapping[str, str]) -> list[dict]:
    if set(source_ids) != {row["sample_id"] for row in aggregate["consensus"]} or len(set(source_ids.values())) != len(source_ids):
        raise AIReferenceError("reference_mapping_invalid")
    rows = []
    for key, original in source_ids.items():
        provided = 0
        for judge in JUDGES:
            slot = aggregate["audit"][judge][key]
            if slot["status"] != "valid":
                continue
            vote = slot["vote"]
            rows.append(dict(zip(REFERENCE_FIELDS, (original, "provided", "ai_generated", vote["level"], vote["confidence"], TOKENS[judge]))))
            provided += 1
        if not provided:
            rows.append(dict(zip(REFERENCE_FIELDS, (original, "pending", "", "", "", ""))))
    return rows


def _metrics(rows: Sequence[dict], field: str) -> dict:
    result = _quality_classification_metrics(rows, field)
    result["ai_reference_agreement"] = result.pop("accuracy")
    if any(result["per_class"][label]["support"] == 0 for label in LEVELS):
        result["macro_f1"] = None
        result["macro_f1_unavailable_reason"] = "actual_reference_class_missing"
    return result


def _stratum(prediction: Mapping[str, Any]) -> tuple:
    return (prediction["parameter_signature"], tuple(prediction["component_availability"]),
            None if prediction["subitem_availability"] is None else tuple(prediction["subitem_availability"]))


def compare_models(samples: Sequence[dict], aggregate: dict) -> dict:
    """Descriptive only; no parameter selection, bootstrap, or formal eligibility."""
    references = {row["sample_id"]: row["level"] for row in aggregate["consensus"]}
    if len(samples) != len(references) or {s["sample_id"] for s in samples} != set(references):
        raise AIReferenceError("prediction_sample_set_invalid")
    if len({s["sample_id"] for s in samples}) != len(samples):
        raise AIReferenceError("prediction_samples_duplicate")
    models, pairs = {}, []
    for name in MODELS:
        groups, reasons, scorable_ids = defaultdict(list), Counter(), []
        for sample in samples:
            prediction = sample["predictions"].get(name)
            if not sample["eligible"]:
                reason = "source_or_period_ineligible"
            elif not isinstance(prediction, Mapping):
                reason = "prediction_missing"
            elif not prediction.get("parameter_signature"):
                reason = "parameters_unavailable"
            elif prediction.get("level") not in LEVELS:
                reason = prediction.get("abstention_reason") or "prediction_unknown"
            else:
                reason = None
            if reason:
                reasons[reason] += 1
                continue
            scorable_ids.append(sample["sample_id"])
            actual = references[sample["sample_id"]]
            if actual in LEVELS:
                groups[_stratum(prediction)].append({"sample_id": sample["sample_id"], "actual": actual, "predicted": prediction["level"]})
        strata = [{"parameters": key[0], "components": list(key[1]), "subitems": None if key[2] is None else list(key[2]),
                   "sample_ids": [r["sample_id"] for r in rows], **_metrics(rows, "predicted")}
                  for key, rows in sorted(groups.items(), key=lambda x: repr(x[0]))]
        models[name] = {"planned_samples": len(samples), "scorable_count": len(scorable_ids),
                        "scorable_sample_ids": scorable_ids, "abstention_count": len(samples) - len(scorable_ids),
                        "abstention_rate": (len(samples) - len(scorable_ids)) / len(samples) if samples else None,
                        "exclusion_reasons": dict(reasons), "strata": strata,
                        "pooled_ranking_allowed": False}
    for i, left in enumerate(MODELS):
        for right in MODELS[i + 1:]:
            groups, exclusions = defaultdict(list), Counter()
            for sample in samples:
                a, b = sample["predictions"].get(left), sample["predictions"].get(right)
                actual = references[sample["sample_id"]]
                if not sample["eligible"] or actual not in LEVELS:
                    exclusions["source_ineligible_or_ai_unknown"] += 1
                    continue
                if not isinstance(a, Mapping) or not isinstance(b, Mapping) or a.get("level") not in LEVELS or b.get("level") not in LEVELS:
                    exclusions["prediction_unavailable"] += 1
                    continue
                if not a.get("parameter_signature") or not b.get("parameter_signature"):
                    exclusions["parameters_unavailable"] += 1
                    continue
                sa, sb = _stratum(a), _stratum(b)
                if sa[1:] != sb[1:]:
                    exclusions["component_or_subitem_mismatch"] += 1
                    continue
                groups[(sa, sb)].append({"sample_id": sample["sample_id"], "actual": actual, "left": a["level"], "right": b["level"]})
            strata = []
            for key, rows in sorted(groups.items(), key=lambda x: repr(x[0])):
                lm, rm = _metrics(rows, "left"), _metrics(rows, "right")
                strata.append({"left_parameters": key[0][0], "right_parameters": key[1][0],
                               "components": list(key[0][1]), "subitems": None if key[0][2] is None else list(key[0][2]),
                               "sample_ids": [r["sample_id"] for r in rows], "left": lm, "right": rm,
                               "ai_reference_agreement_delta": rm["ai_reference_agreement"] - lm["ai_reference_agreement"],
                               "ordinal_mae_delta": rm["ordinal_mae"] - lm["ordinal_mae"]})
            pairs.append({"left_model": left, "right_model": right, "status": "descriptive_comparable_strata" if strata else "not_comparable",
                          "strata": strata, "excluded_samples": dict(exclusions), "pooled_ranking_allowed": False})
    return {"models": models, "paired_comparisons": pairs,
            "confidence_intervals": {"status": "not_computed", "reason": "two_exposed_repositories_no_proven_independent_families"},
            "formal_decision": "not_assessed", "calibration_status": "unvalidated", "human_reference_count": 0,
            "status": "ai_reference_only", "parameter_selection": None}
