// Fixed wording for the dashboard and its frozen offline report.
const SUBJECTS = {
  commit_count: "提交数", active_contributor_count: "活跃贡献者数",
  "baseline-v1": "baseline-v1 已保存总分", "calibrated-v1": "calibrated-v1 已保存总分"
};
const DIRECTIONS = {
  strict_decline: "连续严格下降", strict_increase: "连续严格上升", flat: "三个自然月数值相同"
};
const LIMITATIONS = {
  window_too_short: "所选范围不足连续三个自然月",
  calendar_month_gap: "自然月份不连续", coverage_period_missing: "缺少该月覆盖依据",
  month_coverage_incomplete: "该月证据未覆盖完整自然月",
  source_basis_unknown: "资源来源依据未知", resource_unavailable: "必需资源不可用",
  resource_incomplete: "必需资源或作者身份证据不完整", metrics_row_missing: "缺少该月指标行",
  metric_value_null: "该月指标没有可计算值", metric_value_invalid: "该月指标值不符合规则",
  model_result_unavailable: "缺少已保存的模型结果", model_parameters_unknown: "历史模型参数未知",
  model_explanation_unavailable: "缺少可核验的评分解释", component_set_unknown: "可用评分组件未知",
  component_set_mismatch: "三个自然月的可用评分组件不同",
  migration_model_not_platform_calibrated: "迁移应用，尚未针对本平台校准",
  no_qualifying_pattern: "数值未满足严格上升、严格下降或完全相同的规则"
};

export function insightSubjectLabel(subject) {
  return SUBJECTS[subject?.metric || subject?.modelId || subject] || "当前项目";
}
export function insightLimitationLabel(code) {
  return LIMITATIONS[code] || "摘要条件未满足";
}
export function insightFactText(fact) {
  const unit = fact.unit === "score_points" ? "分" : "个";
  return `${insightSubjectLabel(fact.subject)}：${fact.periods[0]} 至 ${fact.periods.at(-1)}${DIRECTIONS[fact.direction] || "未满足规则"}，数值为 ${fact.values.join(" → ")}（${unit}）。`;
}
export function insightStateMessage(summary) {
  if (!summary) return "当前成果缺少摘要所需的验证依据；可继续查看已保存的指标和覆盖说明。";
  if (summary.status === "facts_available") return "以下事实仅描述最近连续三个完整 UTC 自然月的已保存数值；不推断原因或未来走势。";
  if (summary.status === "no_fact") return "已有完整证据，但数值没有满足摘要规则；这不表示项目健康或异常。";
  return "没有可用摘要：最近三个自然月的窗口、资源、指标或评分依据未满足条件。";
}

export function insightEvidenceTarget(summary, fact, period) {
  if (!summary?.facts?.includes(fact) || !fact.periods?.includes(period) ||
      !/^\d{4}-(0[1-9]|1[0-2])$/.test(period)) return null;
  const metric = fact.subject?.metric;
  const modelId = fact.subject?.modelId;
  if (!(metric === "commit_count" || metric === "active_contributor_count" ||
        modelId === "baseline-v1" || modelId === "calibrated-v1")) return null;
  return { repo: summary.repo, runId: summary.runId, repositoryIdentity: summary.repositoryIdentity,
    startPeriod: period, endPeriod: period, metric, modelId };
}

function escape(value) {
  return String(value ?? "—").replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}
export function insightSummaryHtml(summary) {
  const facts = (summary?.facts || []).map(fact => "<article><h3>" + escape(insightFactText(fact)) +
    "</h3><p>规则：" + escape(fact.ruleId) + "；证据满足该规则的窗口、资源和数值条件。</p>" +
    "<ul>" + fact.limitationCodes.map(code => "<li>" + escape(insightLimitationLabel(code)) + "</li>").join("") +
    "</ul><details><summary>逐月证据与历史参数</summary><pre>" + escape(JSON.stringify(fact.evidence, null, 2)) +
    "</pre></details></article>").join("");
  const limitations = (summary?.limitations || []).map(item => "<li>" +
    escape([insightSubjectLabel(item.subject), item.period, insightLimitationLabel(item.code)].filter(Boolean).join("：")) +
    "</li>").join("");
  return "<section id=\"fact-summary\"><h2>事实摘要</h2><p>" + escape(insightStateMessage(summary)) + "</p>" +
    (summary ? "<p>摘要规则版本：" + escape(summary.ruleVersion) + "；运行：" + escape(summary.runId) +
      "；UTC 窗口：" + escape(summary.window.startPeriod) + " 至 " + escape(summary.window.endPeriod) + "。</p>" : "") +
    facts + (limitations ? "<h3>未满足的条件与限制</h3><ul>" + limitations + "</ul>" : "") + "</section>";
}
