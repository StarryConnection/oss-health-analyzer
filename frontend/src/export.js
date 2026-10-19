// Export only the successful dashboard snapshot. No requests or score calculation.
import { validateCandidateSnapshot, candidateModelParameters, candidatePeriodSignatureMaterial } from "./candidateHealth.js";
import {
  coverageEvidenceLabel,
  isV2RepositoryIdentity,
  sameRepositoryIdentity,
  resourceProvenanceRows,
  scoreExplanationMessage
} from "./workspace.js";
import { buildInsightSummary } from "./insights.js";
import { insightSummaryHtml } from "./insightPresentation.js";
import { contributorStructureExportRows } from "./contributorStructure.js";
import { resolveSnapshotCommitTimeBasis } from "./commitTimeBasis.js";
export const METRIC_COLUMNS = [
  ["commit_count", "count"], ["issue_opened_count", "count"],
  ["issue_closed_count", "count"], ["pr_opened_count", "count"],
  ["pr_closed_count", "count"], ["pr_merged_count", "count"],
  ["pr_merge_rate", "ratio"], ["active_contributor_count", "count"],
  ["release_count", "count"], ["issue_closed_duration_sample_count", "count"],
  ["issue_closed_median_days", "days"], ["pr_merged_duration_sample_count", "count"],
  ["pr_merged_median_days", "days"]
];
const COMPONENTS = ["activity", "collaboration", "responsiveness"];
const CANDIDATE_EXPORT_SCHEMA_VERSION = 3;
const MODEL_FIELDS = [
  "name", "score_range", "component_weights", "activity_caps",
  "active_contributor_cap", "duration_cap_days", "level_thresholds", "trend_threshold"
];
const STATUS_LABELS = { full: "完整", partial: "部分", missing: "缺少覆盖", unknown: "未知" };
const LIMITATIONS = [
  "0 是原始指标值；null 表示没有可计算值；缺少月份成果不会补写为 0。",
  "完整只指既定资源和请求窗口的证据满足条件，不表示覆盖所选平台的所有事件。",
  "贡献者与发布包含快照口径；时长按创建月份队列统计，受采集截止时间影响。",
  "时长样本数为 0 表示无样本；缺少月份行和 null 不等于真实零值。",
  "评分解释采用成果内嵌参数；解释可重建不代表模型已经校准可信。"
];

function v2Identity(snapshot) {
  return snapshot?.schemaVersion === 2 ? snapshot.repositoryIdentity : null;
}

function matchesSnapshotIdentity(document, identity) {
  return Boolean(
    document?.schema_version === 2 &&
    sameRepositoryIdentity(document.repository_identity, identity)
  );
}

function snapshotLimitations(snapshot, coverage) {
  const warnings = [...LIMITATIONS, ...(coverage.limitations ?? [])];
  if (snapshot.candidateHealth) {
    warnings.push("candidate-v1 是候选模型，尚未完成真实准确性与平台校准；不得视为 calibrated-v1。");
  }
  if (snapshot.schemaVersion !== 2) {
    warnings.push("v1 导出保持原 CSV 列顺序；Commit 时间口径按旧版作者时间优先、缺失时回退提交时间解释。");
  }
  const platform = v2Identity(snapshot)?.platform;
  if (platform === "gitee" || platform === "gitlab") {
    warnings.push("健康度模型为迁移应用，尚未针对该平台校准。");
  }
  if (resourceProvenanceRows(snapshot.summary?.source?.resource_provenance)
    .some(row => row.source === "reused")) {
    warnings.push("复用保留原快照时间；本次复用时间不表示重新采集，也不保证数据已更新。");
  }
  return warnings;
}

function safeModel(document) {
  if (!document?.model) return null;
  return Object.fromEntries(MODEL_FIELDS.filter(key => key in document.model)
    .map(key => [key, document.model[key]]));
}

function csvCell(value) {
  if (value == null) return "";
  if (typeof value === "number") {
    if (!Number.isFinite(value)) throw new Error("导出中含有无效数值。");
    return String(value);
  }
  let text = typeof value === "object" ? JSON.stringify(value) : String(value);
  // Text that spreadsheet software could execute is quoted as literal text.
  // Numeric negative values take the number branch above.
  if (/^[\s\u0000-\u001f]*[=+\-@]/.test(text) || /^[\t\r\n]/.test(text)) text = "'" + text;
  return /[",\r\n]/.test(text) ? '"' + text.replaceAll('"', '""') + '"' : text;
}

function escapeHtml(value) {
  if (value == null) return "—";
  return String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

function periodExplanation(document, period) {
  return document?.periods?.find(item => item.period === period) ?? null;
}

function exportRows(snapshot) {
  const { repo, runId, startPeriod = "", endPeriod = "", metrics } = snapshot;
  const identity = v2Identity(snapshot);
  const isV2 = snapshot?.schemaVersion === 2;
  const commitTimeBasis = resolveSnapshotCommitTimeBasis(snapshot);
  if (commitTimeBasis.status === "mismatch") {
    throw new Error("Commit 时间口径声明不一致，请重新读取成果后再导出。");
  }
  if (commitTimeBasis.status !== "known") {
    throw new Error("Commit 时间口径未知，指标与健康度成果已阻止导出；请核对来源字段和口径标记。");
  }
  if (!repo || !runId || !Array.isArray(metrics?.items) || !metrics.items.length) {
    throw new Error("当前没有可导出的月度成果。");
  }
  if (isV2 && !isV2RepositoryIdentity(identity)) {
    throw new Error("导出缺少完整的平台仓库身份。");
  }
  if (metrics.repo !== repo || metrics.source_run_id !== runId ||
      snapshot.summary?.repo !== repo || snapshot.summary?.source_run_id !== runId) {
    throw new Error("导出选择与已加载成果不一致，请重新读取。");
  }
  const identityDocuments = [snapshot.summary, metrics, snapshot.health,
    snapshot.calibratedHealth, snapshot.coverage, snapshot.healthExplanation,
    snapshot.calibratedExplanation, snapshot.candidateHealth, snapshot.candidateExplanation];
  if (isV2 && (identityDocuments.slice(0, 2).some((document) =>
      !matchesSnapshotIdentity(document, identity)) ||
      identityDocuments.slice(2).some((document) =>
        document && !matchesSnapshotIdentity(document, identity)))) {
    throw new Error("导出成果的平台身份与当前运行不一致。");
  }
  if (!isV2 && [snapshot.summary, metrics, snapshot.health, snapshot.calibratedHealth,
    snapshot.coverage, snapshot.healthExplanation, snapshot.calibratedExplanation,
    snapshot.candidateHealth, snapshot.candidateExplanation]
    .some((document) => document?.schema_version === 2)) {
    throw new Error("旧版导出不能混入 v2 平台成果。");
  }
  const periods = new Set();
  for (const row of metrics.items) {
    if (row.repo !== repo || row.source_run_id !== runId || periods.has(row.period) ||
        (isV2 && (row.schema_version !== 2 || row.repository_id !== identity.repository_id)) ||
        (startPeriod && row.period < startPeriod) || (endPeriod && row.period > endPeriod)) {
      throw new Error("导出范围与已加载月份不一致，请重新读取。");
    }
    periods.add(row.period);
  }
  for (const [document, expectedModel] of [
    [snapshot.health, "baseline-v1"], [snapshot.calibratedHealth, "calibrated-v1"]
  ]) {
    if (document && (document.repo !== repo || document.source_run_id !== runId ||
        document.model?.name !== expectedModel ||
        document.periods?.some(item => !periods.has(item.period)))) {
      throw new Error("模型成果与当前导出范围不一致。");
    }
  }
  const candidate = validateCandidateSnapshot(snapshot);
  const candidateHealth = snapshot.candidateHealth;
  const candidateExplanation = snapshot.candidateExplanation;
  if (candidateHealth && (candidateHealth.repo !== repo || candidateHealth.source_run_id !== runId ||
      candidateHealth.model?.name !== "candidate-v1" ||
      candidateHealth.periods?.some(item => !periods.has(item.period)))) {
    throw new Error("候选模型成果与当前导出范围不一致。");
  }
  if (candidateExplanation && (!candidateHealth || candidateExplanation.repo !== repo ||
      candidateExplanation.source_run_id !== runId || candidateExplanation.model_id !== "candidate-v1" ||
      candidateExplanation.periods?.some(item => !candidateHealth.periods?.some(row => row.period === item.period)))) {
    throw new Error("候选模型解释与当前成果不一致。");
  }
  if ((candidateHealth || candidateExplanation) && !candidate) {
    throw new Error("候选模型成果未通过验证，已阻止导出。");
  }
  const coverage = snapshot.coverage;
  if (!coverage || coverage.repo !== repo || coverage.source_run_id !== runId ||
      (isV2 ? coverage.version !== 2 : coverage.version === 2) ||
      coverage.periods?.some(item => (startPeriod && item.period < startPeriod) ||
        (endPeriod && item.period > endPeriod))) {
    throw new Error("覆盖依据与当前运行或范围不一致。");
  }
  for (const [document, explanation] of [
    [snapshot.health, snapshot.healthExplanation],
    [snapshot.calibratedHealth, snapshot.calibratedExplanation]
  ]) {
    if (explanation && (!document || explanation.repo !== repo ||
        explanation.source_run_id !== runId || explanation.model_id !== document.model?.name ||
        explanation.periods?.some(item => !document.periods?.some(row => row.period === item.period)))) {
      throw new Error("评分解释与当前模型成果不一致。");
    }
  }
  return [...metrics.items].sort((a, b) => a.period.localeCompare(b.period));
}

function modelCells(document, explanation, period) {
  const health = periodExplanation(document, period);
  const details = periodExplanation(explanation, period);
  const components = Array.isArray(details?.components) ? details.components : [];
  return [
    document?.model?.name ?? "", safeModel(document), explanation?.provisional,
    health?.score, ...COMPONENTS.map(key => health?.components?.[key]),
    details?.available ?? false, details?.reason, details?.inputs ?? null, details?.change ?? null,
    explanation?.limitations ?? null, explanation?.non_scoring_metrics ?? null,
    ...COMPONENTS.flatMap(key => {
      const item = components.find(component => (component.key ?? component.name) === key);
      return [item?.effective_weight, item?.contribution];
    }),
    details?.rounding_difference
  ];
}

function modelHeaders(prefix) {
  return [
    prefix + "_model_id", prefix + "_model_parameters_json", prefix + "_provisional",
    prefix + "_score", ...COMPONENTS.map(key => prefix + "_" + key + "_score"),
    prefix + "_explanation_available", prefix + "_explanation_reason", prefix + "_input_evidence_json",
    prefix + "_contribution_change_json", prefix + "_model_limitations_json", prefix + "_non_scoring_metrics_json",
    ...COMPONENTS.flatMap(key => [prefix + "_" + key + "_effective_weight",
      prefix + "_" + key + "_contribution"]),
    prefix + "_rounding_difference"
  ];
}

const CONTRIBUTOR_STRUCTURE_COLUMNS = [
  "status", "observed_commit_count", "identified_account_commit_count",
  "identified_account_author_count", "account_id_coverage_share",
  "unknown_author_commit_count", "known_bot_commit_count",
  "top1_share", "top3_share", "retention_share"
];

function contributorStructureHeaders() {
  return CONTRIBUTOR_STRUCTURE_COLUMNS.map((column) => "contributor_structure_" + column);
}

function contributorStructureCells(structureRows, period) {
  const row = Array.isArray(structureRows)
    ? structureRows.find((item) => item.period === period)
    : null;
  // 运行未生成扩展或该月不在扩展内时整组留空：null 是空单元格，0 才是真实零值。
  if (!row) return CONTRIBUTOR_STRUCTURE_COLUMNS.map(() => null);
  return [
    row.status ?? null, row.observed ?? null, row.identifiedAccounts ?? null,
    row.identifiedAuthors ?? null, row.coverage ?? null, row.unknownAuthors ?? null,
    row.bots ?? null, row.top1 ?? null, row.top3 ?? null, row.retention ?? null
  ];
}

function structureCell(value) {
  if (value === null || value === undefined) return "—";
  return escapeHtml(String(value));
}

function structureShare(value) {
  if (value === null || value === undefined) return "—";
  return escapeHtml((value * 100).toFixed(1) + "%");
}

const CANDIDATE_CSV_HEADERS = [
  "candidate_model_id", "candidate_model_parameters_json", "candidate_status",
  "candidate_calibration_status", "candidate_provisional", "candidate_score",
  "candidate_activity_score", "candidate_collaboration_score", "candidate_responsiveness_score",
  "candidate_explanation_available", "candidate_explanation_reason", "candidate_evidence_json",
  "candidate_sample_counts_json", "candidate_available_weight", "candidate_history_basis_json",
  "candidate_limitations_json", "candidate_signature_material_json"
];

function candidatePeriodData(snapshot, period) {
  const document = snapshot.candidateHealth;
  if (!document) return null;
  const parameters = candidateModelParameters(document.model, document.signature_material?.model);
  if (!parameters) throw new Error("候选模型参数未通过验证，已阻止导出。");
  const health = periodExplanation(document, period);
  const explanation = periodExplanation(snapshot.candidateExplanation, period);
  const evidence = health?.evidence ?? null;
  const sampleCounts = evidence?.subitems
    ? Object.fromEntries(Object.entries(evidence.subitems).map(([key, item]) => [key, item.sample_count ?? null]))
    : null;
  return {
    modelId: "candidate-v1",
    parameters,
    status: document.candidate?.status ?? "candidate",
    calibrationStatus: document.candidate?.calibration_status ?? "unvalidated",
    provisional: document.provisional ?? snapshot.candidateExplanation?.provisional ?? true,
    health,
    explanation,
    evidence,
    sampleCounts,
    availableWeight: evidence?.available_weight ?? null,
    historyBasis: evidence?.history_basis ?? null,
    limitations: snapshot.candidateExplanation?.limitations ?? [],
    signatureMaterial: candidatePeriodSignatureMaterial(document, period)
  };
}

function candidateCsvCells(snapshot, period) {
  const candidate = candidatePeriodData(snapshot, period);
  if (!candidate) return [];
  return [
    candidate.modelId, candidate.parameters, candidate.status, candidate.calibrationStatus,
    candidate.provisional, candidate.health?.score,
    ...COMPONENTS.map(key => candidate.health?.components?.[key]),
    candidate.explanation?.available ?? false, candidate.explanation?.reason ?? null,
    candidate.evidence, candidate.sampleCounts, candidate.availableWeight,
    candidate.historyBasis, candidate.limitations, candidate.signatureMaterial
  ];
}

function renderCsv(snapshot, rows) {
  const coverage = snapshot.coverage ?? {};
  const identity = v2Identity(snapshot);
  const isV2 = snapshot.schemaVersion === 2;
  const commitTimeBasis = resolveSnapshotCommitTimeBasis(snapshot);
  const hasLegacyProvenance = !isV2 && snapshot.summary?.source?.resource_provenance != null;
  const prefixHeaders = isV2 ? [
    "export_schema_version", "schema_version", "platform", "instance_url", "remote_id",
    "repository_path", "visibility", "repository_id", "repo", "source_run_id",
    "generated_at_utc", "selected_start_period", "selected_end_period", "source_evidence_json",
    "commit_time_basis"
  ] : [
    "export_schema_version", "repo", "source_run_id", "generated_at_utc", "selected_start_period", "selected_end_period",
    ...(hasLegacyProvenance ? ["source_evidence_json"] : [])
  ];
  const structureRows = contributorStructureExportRows(snapshot.contributorStructure, {
    periods: new Set(rows.map((row) => row.period)),
    schemaVersion: snapshot.schemaVersion ?? 1,
    repo: snapshot.repo,
    runId: snapshot.runId,
    repositoryIdentity: identity
  });
  const hasCandidate = Boolean(snapshot.candidateHealth);
  const headers = [
    ...prefixHeaders,
    "period", "period_start_utc", "period_end_utc",
    ...METRIC_COLUMNS.map(([key]) => key), "coverage_status", "coverage_reasons_json",
    "requested_start_utc", "requested_end_utc", "resource_evidence_json",
    "statistical_limitations_json", ...modelHeaders("baseline_v1"), ...modelHeaders("calibrated_v1"),
    ...contributorStructureHeaders(), ...(hasCandidate ? CANDIDATE_CSV_HEADERS : [])
  ];
  const lines = [headers];
  for (const row of rows) {
    const month = periodExplanation(coverage, row.period);
    const evidence = {
      source: snapshot.summary.source ?? snapshot.summary.source_metadata ?? null,
      resources: coverage.resources ?? null,
      periods: coverage.periods ?? []
    };
    const prefixCells = isV2 ? [
      hasCandidate ? CANDIDATE_EXPORT_SCHEMA_VERSION : 2, 2, identity.platform, identity.instance_url, identity.remote_id, identity.path,
      identity.visibility, identity.repository_id, snapshot.repo, snapshot.runId,
      snapshot.summary.generated_at, snapshot.startPeriod || rows[0].period,
      snapshot.endPeriod || rows.at(-1).period, evidence,
      commitTimeBasis.basis ?? commitTimeBasis.status
    ] : [
      hasCandidate ? CANDIDATE_EXPORT_SCHEMA_VERSION : 1, snapshot.repo, snapshot.runId, snapshot.summary.generated_at,
      snapshot.startPeriod || rows[0].period, snapshot.endPeriod || rows.at(-1).period,
      ...(hasLegacyProvenance ? [evidence] : [])
    ];
    lines.push([
      ...prefixCells, row.period, row.period_start, row.period_end,
      ...METRIC_COLUMNS.map(([key]) => row[key]), month?.status ?? "unknown",
      month?.reasons ?? [], coverage.requested_window?.start, coverage.requested_window?.end_exclusive,
      coverage.resources ?? null, snapshotLimitations(snapshot, coverage),
      ...modelCells(snapshot.health, snapshot.healthExplanation, row.period),
      ...modelCells(snapshot.calibratedHealth, snapshot.calibratedExplanation, row.period),
      ...contributorStructureCells(structureRows, row.period),
      ...(hasCandidate ? candidateCsvCells(snapshot, row.period) : [])
    ]);
  }
  // BOM helps common Windows spreadsheet programs detect UTF-8; null is an empty cell.
  return "\ufeff" + lines.map(line => line.map(csvCell).join(",")).join("\r\n") + "\r\n";
}

function renderExplanation(document, explanation, period) {
  const health = periodExplanation(document, period);
  if (!health) return "<p>此模型没有对应月度健康度成果。</p>";
  const details = periodExplanation(explanation, period);
  if (!details?.available) return "<p>分数：" + escapeHtml(health.score) +
    "；解释不可重建：" + escapeHtml(scoreExplanationMessage(details?.reason)) + "。</p>";
  const components = (details.components ?? []).map(item => "<tr><td>" +
    escapeHtml(item.label ?? item.key ?? item.name) + "</td><td>" + escapeHtml(item.score) +
    "</td><td>" + escapeHtml(item.configured_weight) + "</td><td>" +
    escapeHtml(item.effective_weight) + "</td><td>" + escapeHtml(item.contribution) + "</td></tr>").join("");
  const inputs = (details.inputs ?? []).map(item => "<tr><td>" +
    escapeHtml(item.label ?? item.field ?? item.key) + "</td><td>" + escapeHtml(item.value) +
    "</td><td>" + escapeHtml(item.unit) + "</td><td>" + escapeHtml(item.rule) +
    "</td><td>" + escapeHtml(item.cap) + "</td></tr>").join("");
  return "<p>总分 " + escapeHtml(health.score) + "；贡献合计 " +
    escapeHtml(details.contribution_sum) + "；舍入差额 " +
    escapeHtml(details.rounding_difference) + "。</p>" +
    "<table><thead><tr><th>分项</th><th>分项得分</th><th>配置权重</th><th>有效权重</th><th>贡献</th></tr></thead><tbody>" +
    components + "</tbody></table><table><thead><tr><th>输入</th><th>值</th><th>单位</th><th>规则</th><th>上限</th></tr></thead><tbody>" +
    inputs + "</tbody></table>" +
    (details.change ? "<p>月间贡献变化：" + escapeHtml(JSON.stringify(details.change)) + "</p>" : "");
}

function renderHtml(snapshot, rows) {
  const coverage = snapshot.coverage ?? {};
  const identity = v2Identity(snapshot);
  const isV2 = snapshot.schemaVersion === 2;
  const isGitLab = identity?.platform === "gitlab";
  const commitTimeBasis = resolveSnapshotCommitTimeBasis(snapshot);
  let insightSummary = null;
  try {
    insightSummary = buildInsightSummary({ ...snapshot, schemaVersion: isV2 ? 2 : 1 });
  } catch {
    if (snapshot.insightSummary != null) throw new Error("摘要依据与当前导出成果不一致，请重新读取。");
  }
  if (snapshot.insightSummary != null && JSON.stringify(snapshot.insightSummary) !== JSON.stringify(insightSummary)) {
    throw new Error("摘要与当前运行或窗口不一致，请重新读取。");
  }
  const limitations = snapshotLimitations(snapshot, coverage);
  const structureRows = contributorStructureExportRows(snapshot.contributorStructure, {
    periods: new Set(rows.map((row) => row.period)),
    schemaVersion: snapshot.schemaVersion ?? 1,
    repo: snapshot.repo,
    runId: snapshot.runId,
    repositoryIdentity: identity
  });
  const provenanceDetails = resourceProvenanceRows(snapshot.summary?.source?.resource_provenance,
    isGitLab ? "MR" : "PR").map(row => "<li>" + escapeHtml(row.label) + "：" + escapeHtml(row.detail) + "</li>").join("");
  const sourceEvidence = {
    source: snapshot.summary?.source ?? snapshot.summary?.source_metadata ?? null,
    resources: coverage.resources ?? null,
    periods: coverage.periods ?? []
  };
  const coverageDetails = (coverage.periods ?? []).map((month) =>
    "<article><h3>" + escapeHtml(month.period) + "</h3><p>窗口状态：" +
    escapeHtml(STATUS_LABELS[month.window_status] ?? "未知") + "；" +
    (month.has_metrics ? "已有月度指标行" : "没有月度指标行") +
    (month.status && month.status !== month.window_status
      ? "；月份状态：" + escapeHtml(STATUS_LABELS[month.status] ?? "未知") : "") +
    "</p><ul>" + (month.reasons ?? []).map((reason) =>
      "<li>" + escapeHtml(coverageEvidenceLabel(reason, isGitLab ? "MR" : "PR")) + "</li>"
    ).join("") + "</ul></article>"
  ).join("");
  const hasCandidate = Boolean(snapshot.candidateHealth);
  const headings = ["月份", ...METRIC_COLUMNS.map(([key, unit]) => key + " (" + unit + ")"),
    "覆盖状态", "baseline-v1 总分", "calibrated-v1 总分",
    ...(hasCandidate ? ["candidate-v1 候选总分"] : [])];
  const table = rows.map(row => {
    const month = periodExplanation(coverage, row.period);
    const cells = [row.period, ...METRIC_COLUMNS.map(([key]) => row[key]),
      STATUS_LABELS[month?.status] ?? "未知",
      periodExplanation(snapshot.health, row.period)?.score,
      periodExplanation(snapshot.calibratedHealth, row.period)?.score,
      ...(hasCandidate ? [periodExplanation(snapshot.candidateHealth, row.period)?.score] : [])];
    return "<tr>" + cells.map(value => "<td>" + escapeHtml(value) + "</td>").join("") + "</tr>";
  }).join("");
  const models = [
    ["baseline-v1", snapshot.health, snapshot.healthExplanation],
    ["calibrated-v1", snapshot.calibratedHealth, snapshot.calibratedExplanation]
  ].map(([name, document, explanation]) => "<section><h2>" + name + " 评分解释</h2><p>内嵌模型参数：</p><pre>" +
    escapeHtml(JSON.stringify(safeModel(document), null, 2)) + "</pre><p>provisional：" +
    escapeHtml(explanation?.provisional ?? "未声明") + "</p><ul>" +
    (explanation?.limitations ?? []).map(value => "<li>" + escapeHtml(value) + "</li>").join("") +
    "</ul><p>不直接计分的指标：" + escapeHtml((explanation?.non_scoring_metrics ?? [])
      .map(item => typeof item === "string" ? item : (item.label || item.key) + "（" + item.role + "）")
      .join("、")) + "。</p>" +
    rows.map(row => "<article><h3>" + escapeHtml(row.period) + "</h3>" +
      renderExplanation(document, explanation, row.period)).join("") + "</section>").join("");
  const candidateModel = hasCandidate ? renderCandidateHtml(snapshot, rows) : "";
  return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">' +
    "<title>项目健康度报告</title><style>body{font:14px/1.6 system-ui,sans-serif;margin:24px;color:#17233b}" +
    "h1,h2,h3,p,pre,td,th{overflow-wrap:anywhere}table{border-collapse:collapse;width:100%;margin:16px 0}" +
    "dl dd{overflow-wrap:anywhere;word-break:break-word}.table-scroll table{min-width:1200px}" +
    ".table-scroll th,.table-scroll td{white-space:nowrap}" +
    "th,td{border:1px solid #bbb;padding:6px;text-align:left}thead{display:table-header-group}" +
    "pre{white-space:pre-wrap}section{margin-top:24px}.table-scroll{overflow:auto}" +
    "@page{size:A4 landscape;margin:14mm}@media print{body{margin:0;font-size:9pt}" +
    ".table-scroll table{min-width:0}.table-scroll th,.table-scroll td{white-space:normal}" +
    ".table-scroll{overflow:visible}table{font-size:7pt}tr{break-inside:avoid}h2,h3{break-after:avoid}" +
    "section{break-before:page}article{break-inside:auto}}</style></head><body><h1>项目健康度报告</h1>" +
    "<p>仓库：" + escapeHtml(snapshot.repo) + "；运行：" + escapeHtml(snapshot.runId) + "</p>" +
    (isV2 ? "<h2>仓库身份</h2><dl>" + [
      ["schema_version", 2], ["platform", identity.platform], ["instance_url", identity.instance_url],
      ["remote_id", identity.remote_id], ["path", identity.path], ["visibility", identity.visibility],
      ["repository_id", identity.repository_id]
    ].map(([key, value]) => "<dt>" + escapeHtml(key) + "</dt><dd>" + escapeHtml(value) + "</dd>").join("") +
      "</dl>" : "") +
    (isGitLab ? "<p>合并请求指标沿用 PR 字段名，在 GitLab 中对应 MR。</p>" : "") +
    "<p>Commit 时间口径：" + escapeHtml(commitTimeBasis.label) + "。</p>" +
    "<p>选择范围：" + escapeHtml(snapshot.startPeriod || rows[0].period) + " 至 " +
    escapeHtml(snapshot.endPeriod || rows.at(-1).period) + "；实际成果 " + rows.length + " 月。</p>" +
    (snapshot.summary?.generated_at
      ? "<p>成果生成时间（UTC）：" + escapeHtml(snapshot.summary.generated_at) + "。</p>"
      : "") +
    "<p>请求窗口（UTC，左闭右开）：" + escapeHtml(coverage.requested_window?.start) +
    " 至 " + escapeHtml(coverage.requested_window?.end_exclusive) + "。</p>" +
    "<p>图表替代说明：以下表格逐月列出 13 项原始指标和" +
    (hasCandidate ? "三套模型（候选单独标识）的总分" : "两套模型的总分") +
    "；空值显示为 —，保留 0。</p>" +
    "<div class=\"table-scroll\"><table><thead><tr>" + headings.map(value => "<th>" +
    escapeHtml(value) + "</th>").join("") + "</tr></thead><tbody>" + table + "</tbody></table></div>" +
    (structureRows && structureRows.length
      ? "<h2>贡献结构（可选扩展）</h2><div class=\"table-scroll\"><table><thead><tr>" +
        ["月份", "提交", "可辨识账号提交", "账号覆盖率", "未知作者提交", "Bot 提交", "Top-1", "Top-3", "次月留存"]
          .map(value => "<th>" + value + "</th>").join("") + "</tr></thead><tbody>" +
        structureRows.map(row => "<tr><td>" + structureCell(row.period) + "</td><td>" +
          structureCell(row.observed) + "</td><td>" + structureCell(row.identifiedAccounts) + "</td><td>" +
          structureShare(row.coverage) + "</td><td>" + structureCell(row.unknownAuthors) + "</td><td>" +
          structureCell(row.bots) + "</td><td>" + structureShare(row.top1) + "</td><td>" +
          structureShare(row.top3) + "</td><td>" + structureShare(row.retention) + "</td></tr>").join("") +
        "</tbody></table></div><p>集中度只统计有稳定平台账号 ID 且非已确认 bot 的提交；显示为 — 表示该月没有可辨识的非 bot 提交或缺少可比基期，不是零集中度。本扩展不含账号 ID、昵称、邮箱或提交内容。</p>"
      : "") +
    "<h2>覆盖依据与统计限制</h2><pre>" + escapeHtml(JSON.stringify({
      status: coverage.status ?? "unknown", requested_window: coverage.requested_window ?? null,
      periods: coverage.periods ?? [], resources: coverage.resources ?? null,
      source_evidence: sourceEvidence
    }, null, 2)) + "</pre>" + (provenanceDetails ? "<h3>资源快照来源</h3><ul>" + provenanceDetails + "</ul>" : "") +
    "<h3>逐月覆盖原因</h3>" + coverageDetails + "<ul>" + limitations
      .map(value => "<li>" + escapeHtml(typeof value === "string" && value.includes("。")
        ? value : coverageEvidenceLabel(value, isGitLab ? "MR" : "PR")) + "</li>").join("") + "</ul>" +
    insightSummaryHtml(insightSummary) + models + candidateModel +
    "<p>打印：保存此 HTML，使用系统浏览器打开后按 Ctrl+P，选择横向或另存为 PDF。</p></body></html>";
}

function renderCandidateHtml(snapshot, rows) {
  const candidate = snapshot.candidateHealth;
  const parameters = candidateModelParameters(candidate.model, candidate.signature_material?.model);
  if (!parameters) throw new Error("候选模型参数未通过验证，已阻止导出。");
  const explanation = snapshot.candidateExplanation;
  const periods = rows.map(row => {
    const data = candidatePeriodData(snapshot, row.period);
    if (!data) return "";
    const inputs = (data.explanation?.inputs ?? []).map(input => `<tr><td>${escapeHtml(input.label ?? input.key)}</td>` +
      `<td>${escapeHtml(input.value)}</td><td>${escapeHtml(input.sample_count)}</td>` +
      `<td>${escapeHtml(input.reference)}</td><td>${escapeHtml(input.score)}</td><td>${escapeHtml(input.reason)}</td></tr>`).join("");
    return `<article><h3>${escapeHtml(row.period)} · 候选得分 ${escapeHtml(data.health?.score)}</h3>` +
      `<p>可用权重：${escapeHtml(data.availableWeight)}；历史基期：${escapeHtml(JSON.stringify(data.historyBasis))}</p>` +
      `<p>样本数：${escapeHtml(JSON.stringify(data.sampleCounts))}</p>` +
      `<p>候选证据：</p><pre>${escapeHtml(JSON.stringify(data.evidence, null, 2))}</pre>` +
      `<details><summary>签名核验材料</summary><pre>${escapeHtml(JSON.stringify(data.signatureMaterial, null, 2))}</pre></details>` +
      `<table><thead><tr><th>输入</th><th>值</th><th>样本数</th><th>参考量</th><th>输入分</th><th>限制／原因</th></tr></thead>` +
      `<tbody>${inputs}</tbody></table></article>`;
  }).join("");
  return `<section><h2>candidate-v1 · 候选／未完成真实校准</h2>` +
    `<p>calibration_status：${escapeHtml(candidate.candidate?.calibration_status ?? "unvalidated")}；未替代 calibrated-v1。</p>` +
    `<p>冻结的内嵌完整模型参数（含 candidate_scoring）：</p><pre>${escapeHtml(JSON.stringify(parameters, null, 2))}</pre>` +
    `<ul>${(explanation?.limitations ?? []).map(item => `<li>${escapeHtml(item)}</li>`).join("")}</ul>` + periods + `</section>`;
}

export function generateDashboardExport(format, snapshot) {
  if (!["csv", "html"].includes(format)) throw new Error("不支持的导出格式。");
  const rows = exportRows(snapshot);
  const identity = v2Identity(snapshot);
  const repositoryStem = identity ? [identity.platform, identity.repository_id, snapshot.repo].join("-") : snapshot.repo;
  const basename = (repositoryStem + "-" + snapshot.runId + "-" +
    (snapshot.startPeriod || rows[0].period) + "_" + (snapshot.endPeriod || rows.at(-1).period))
    .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "_").slice(0, 150);
  return {
    format, filename: basename + "." + format,
    mimeType: format === "csv" ? "text/csv;charset=utf-8" : "text/html;charset=utf-8",
    content: format === "csv" ? renderCsv(snapshot, rows) : renderHtml(snapshot, rows)
  };
}

export async function saveDashboardExport(artifact, { bridge = globalThis.window?.pywebview?.api } = {}) {
  try {
    if (bridge) {
      if (typeof bridge.save_report !== "function") {
        return { status: "failed", message: "当前桌面版本不支持报告保存，请使用本轮新包。" };
      }
      const result = await bridge.save_report(artifact.format, artifact.filename, artifact.content);
      return ["saved", "cancelled", "failed"].includes(result?.status)
        ? result : { status: "failed", message: "无法确认报告保存结果，请重试。" };
    }
    const url = URL.createObjectURL(new Blob([artifact.content], { type: artifact.mimeType }));
    const link = document.createElement("a");
    link.href = url;
    link.download = artifact.filename;
    document.body.append(link);
    try { link.click(); } finally {
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
    return { status: "downloaded", message: "已交给浏览器下载，请检查下载结果。" };
  } catch {
    return { status: "failed", message: "报告保存失败，请检查目标目录权限后重试。" };
  }
}
