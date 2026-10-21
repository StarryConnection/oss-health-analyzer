// Validate/freeze server evidence. Never calculate rules, scores or predictions here.
import { sameRepositoryIdentity, scoreExplanationMessage } from "./workspace.js";
export const ACTIVITY_RULE = "activity-alert-v1";
export const ACTIVITY_LIMITATION = "未验证的活动下降规则诊断，不是健康等级，也不是已经验证的提前预警；不改变任何月度分数。";
const POLICY = { history_months: 3, watch_ratio: 0.7, severe_ratio: 0.5, recovery_ratio: 0.8,
  streak_months: 2, minimum_commit_baseline: 5, minimum_contributor_baseline: 3 };
const LABELS = { unknown: "未知 / 证据不足", no_signal: "未触发下降条件", watch: "活动下降关注",
  sustained_decline: "持续活动下降", recovered: "活动恢复（规则）" };
const SNAPSHOTS = new WeakSet();
const HASH = /^[a-f0-9]{64}$/;
const MONTH = /^(?!0000)\d{4}-(0[1-9]|1[0-2])$/;
const FIELDS = ["commit_count", "active_contributor_count"];
const record = value => value !== null && typeof value === "object" && !Array.isArray(value);
const count = value => value === null || (Number.isSafeInteger(value) && value >= 0) ||
  (typeof value === "string" && value.length <= 4300 && /^[1-9]\d*$/.test(value) && BigInt(value) > 9007199254740991n);
const values = value => record(value) && FIELDS.every(field => count(value[field]));
function basis(value) {
  return value === null || (record(value) && Array.isArray(value.periods) && value.periods.length === 3 &&
    value.periods.every((month, index) => MONTH.test(month) && (!index || month > value.periods[index - 1])) && Array.isArray(value.values) && value.values.length === 3 &&
    value.values.every(item => values(item) && FIELDS.every(field => item[field] !== null)) &&
    values(value.medians) && FIELDS.every(field => value.medians[field] !== null));
}
function freeze(value) {
  if (record(value) || Array.isArray(value)) { Object.values(value).forEach(freeze); Object.freeze(value); }
  return value;
}
export function activityStatus(status) { return LABELS[status] || "未知 / 不支持的状态"; }
export function activityReason(reason) {
  return ({ insufficient_history: "不足此前三个可靠月份", baseline_too_low: "基期活动过低，不能判断",
    calendar_month_gap: "历史断月，状态已重置", input_basis_changed: "输入口径改变，状态已重置" })[reason] ||
    (reason ? scoreExplanationMessage(reason) : "—");
}
export function freezeActivitySnapshot(document, run, { startPeriod = "", endPeriod = "" } = {}) {
  const data = structuredClone(document);
  const identityMatches = run?.schema_version === 2
    ? sameRepositoryIdentity(data?.repository_identity, run.repository_identity)
    : data?.repository_identity === null;
  const valid = typeof run?.repo === "string" && Boolean(run.repo) && typeof run?.source_run_id === "string" && Boolean(run.source_run_id) &&
    record(data) && data.schema_version === 1 && data.transport_schema_version === 1 &&
    data.count_encoding === "decimal-string-if-unsafe-v1" && data.rule_version === ACTIVITY_RULE &&
    data.provisional === true && data.calibration_status === "unvalidated" && identityMatches &&
    data.repo === run?.repo && data.source_run_id === run?.source_run_id &&
    data.selection?.start_period === (startPeriod || null) && data.selection?.end_period === (endPeriod || null) &&
    record(data.parameters) && Object.keys(data.parameters).length === Object.keys(POLICY).length &&
    Object.entries(POLICY).every(([key, value]) => data.parameters[key] === value) && HASH.test(data.input_signature) &&
    Array.isArray(data.limitation_codes) && data.limitation_codes.includes("rule_diagnostic_not_validated_early_warning") &&
    data.limitation_codes.includes("retrospective_snapshot_not_live_forecast") && Array.isArray(data.periods) &&
    data.periods.every((row, index) => record(row) && MONTH.test(row.period) &&
      (!index || row.period > data.periods[index - 1].period) &&
      (!startPeriod || row.period >= startPeriod) && (!endPeriod || row.period <= endPeriod) &&
      Object.hasOwn(LABELS, row.status) && (row.reason === null || typeof row.reason === "string") &&
      (row.status === "unknown" ? Boolean(row.reason) && row.ratios === null && row.event_start === null && row.event_anchor === null
        : row.reason === null && row.ratios !== null && row.history_basis !== null && FIELDS.every(field => row.values?.[field] !== null)) &&
      (["watch", "sustained_decline", "recovered"].includes(row.status)
        ? row.event_anchor !== null && row.event_start !== null : row.event_anchor === null && row.event_start === null) &&
      values(row.values) && basis(row.history_basis) && basis(row.event_anchor) &&
      (row.ratios === null || (record(row.ratios) && FIELDS.every(field => row.ratios[field] === null ||
        (Number.isFinite(row.ratios[field]) && row.ratios[field] >= 0)))) &&
      (row.ratio_status === "unavailable" ? row.ratios === null
        : row.ratio_status === "finite" ? record(row.ratios) && FIELDS.every(field => Number.isFinite(row.ratios[field]))
        : row.ratio_status === "display_overflow_exact_comparison_used" && record(row.ratios) && FIELDS.some(field => row.ratios[field] === null)) &&
      (row.event_start === null || MONTH.test(row.event_start)) &&
      Number.isSafeInteger(row.severe_streak) && row.severe_streak >= 0 &&
      Number.isSafeInteger(row.recovery_streak) && row.recovery_streak >= 0 &&
      HASH.test(row.basis_signature) && HASH.test(row.period_signature));
  if (!valid) throw new Error("活动诊断的版本、参数、身份或证据结构不一致，已阻止展示与导出。");
  freeze(data);
  SNAPSHOTS.add(data);
  return data;
}
const html = value => String(value ?? "null").replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
function csv(value) {
  let text = value === null ? "null" : typeof value === "object" ? JSON.stringify(value) : String(value);
  // Formula prevention; >15-digit integers are literal spreadsheet text, not rounded floats.
  if (/^[\s\u0000-\u001f]*[=+\-@]/.test(text) || /^[\t\r\n]/.test(text) || /^\d{16,}$/.test(text)) text = "'" + text;
  return '"' + text.replaceAll('"', '""') + '"';
}
export function generateActivityExport(format, snapshot) {
  if (!["csv", "html"].includes(format) || !SNAPSHOTS.has(snapshot) || !snapshot.periods?.length)
    throw new Error("当前没有可导出的冻结活动诊断。");
  const { periods, ...metadata } = snapshot;
  let content;
  if (format === "csv") {
    const rows = [["record_type", "period", "status", "reason", "commit_count", "active_contributor_count", "ratios", "history_basis", "event_anchor", "evidence"],
      ["metadata", "", "unvalidated", ACTIVITY_LIMITATION, "", "", "", "", "", metadata],
      ...periods.map(row => ["period", row.period, row.status, row.reason, row.values.commit_count,
        row.values.active_contributor_count, row.ratios, row.history_basis, row.event_anchor, row])];
    content = "\ufeff" + rows.map(row => row.map(csv).join(",")).join("\r\n") + "\r\n";
  } else {
    content = '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>活动下降诊断 · 未验证</title>' +
      '<body><h1>活动下降诊断 · 未验证</h1><p>' + html(ACTIVITY_LIMITATION) + '</p><p>' +
      html(snapshot.repo) + ' / ' + html(snapshot.source_run_id) + ' / ' + ACTIVITY_RULE +
      '</p><p>0 是观测值；null、未知和缺月不等于零或健康。输入摘要不是来源认证。以下原样保存本次冻结证据，不重新计算。</p>' +
      '<pre style="white-space:pre-wrap;overflow-wrap:anywhere">' + html(JSON.stringify(snapshot, null, 2)) + '</pre></body></html>';
  }
  const stem = [ACTIVITY_RULE, snapshot.repository_identity?.repository_id || snapshot.repo,
    snapshot.source_run_id, periods[0].period, periods.at(-1).period].join("-")
    .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "_").slice(0, 150);
  return { format, filename: stem + "." + format,
    mimeType: format === "csv" ? "text/csv;charset=utf-8" : "text/html;charset=utf-8", content };
}
