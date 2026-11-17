import { runFromAnalysisItem, runIdentity } from "./workspace.js";

export const DIMENSIONS = Object.freeze(["DA", "IM", "PR", "CA", "RM"]);
export const METRICS = Object.freeze([
  ["commit_count", "提交数（次）"], ["active_development_days", "活跃开发天数（UTC 日）"], ["commit_frequency_per_day", "日均提交次数（次/天）"], ["issue_opened_count", "新建 Issue（个）"],
  ["issue_closed_count", "关闭 Issue（个）"], ["pr_opened_count", "新建 PR（个）"],
  ["pr_closed_count", "关闭 PR（个）"], ["pr_merged_count", "合并 PR（个）"],
  ["pr_merge_rate", "PR 合并率（比例）"], ["active_contributor_count", "活跃贡献者（人）"],
  ["release_count", "发布数（次）"], ["issue_closed_duration_sample_count", "Issue 时长样本数"],
  ["issue_closed_median_days", "Issue 关闭时长中位数（天）"],
  ["pr_merged_duration_sample_count", "PR 时长样本数"], ["pr_merged_median_days", "PR 合并时长中位数（天）"]
]);

export function makePayload({ workspaceId, runs, selected, period, batchId, allowImputed, dimensions }) {
  if (!/^workspace-[a-f0-9]{64}$/.test(workspaceId || "")) throw new Error("工作区身份不可用，请刷新资料库。");
  if (!/^[1-9]\d{3}-(0[1-9]|1[0-2])$/.test(period || "")) throw new Error("请选择有效月份。");
  if (!batchId?.trim() || batchId.length > 128) throw new Error("请输入批次名称（最多 128 字）。");
  if (!["yes", "no"].includes(allowImputed)) throw new Error("请选择是否允许补零参与总分。");
  if (!Array.isArray(selected) || selected.length < 1 || selected.length > 50 || new Set(selected).size !== selected.length) throw new Error("请选择 1 至 50 个运行。");
  const available = new Map();
  for (const item of runs || []) {
    const run = runFromAnalysisItem(item);
    if (!run) continue;
    const key = runIdentity(run);
    if (available.has(key)) throw new Error("资料库包含重复运行，请刷新后重试。");
    available.set(key, run);
  }
  const projects = selected.map((key, index) => {
    const run = available.get(key);
    if (!run || run.source_run_id.length > 128) throw new Error("所选运行已不可用，请重新选择。");
    const base = { project_id: `project-${index + 1}`, schema_version: run.schema_version, run_id: run.source_run_id };
    if (run.schema_version === 2) return { ...base, repository_id: run.repository_identity.repository_id };
    const [owner, repo] = run.repo.split("/");
    return { ...base, owner, repo };
  });
  const specs = {};
  for (const key of DIMENSIONS) {
    const rows = Array.isArray(dimensions[key]) ? dimensions[key] : [dimensions[key]];
    if (!rows.length || rows.length > METRICS.length) throw new Error(`${key} 需要选择 1 至 ${METRICS.length} 个指标。`);
    const used = new Set();
    const metrics = rows.map((entry, index) => {
      if (!entry || !METRICS.some(([id]) => id === entry.metric) || !["higher", "lower"].includes(entry.direction)) throw new Error(`请选择 ${key} 第 ${index + 1} 项的指标和方向。`);
      if (used.has(entry.metric)) throw new Error(`${key} 的指标不能重复。`);
      used.add(entry.metric);
      const spec = { metric: entry.metric, reverse: entry.direction === "lower" };
      const history = (entry.history || "").trim();
      const id = (entry.historyId || "").trim();
      if (selected.length < 5 || history || id) {
        if (!history || !id || id.length > 128) throw new Error(`${key} 第 ${index + 1} 项需要同时提供历史基期名称和数据。`);
        const parts = history.split(/[\s,，]+/);
        if (parts.length < 2 || parts.length > 10000 || parts.some(v => !/^(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(v) || !Number.isFinite(Number(v)))) throw new Error(`${key} 第 ${index + 1} 项历史数据需要至少两个有限非负数。`);
        spec.historical_values = parts.map(Number);
        spec.historical_baseline_id = id;
      }
      return spec;
    });
    specs[key] = { metrics };
  }
  return { workspace_id: workspaceId, batch_id: batchId.trim(), period, allow_imputed: allowImputed === "yes", projects, dimensions: specs };
}

export function commitTimeBasisLabel(value) {
  if (value === "authored_with_committer_fallback") return "作者时间（缺失时使用提交者时间）";
  if (value === "committed_at") return "提交者时间";
  return null;
}
export function usesCommitMetrics(dimensions) {
  return DIMENSIONS.some(key => {
    const entry = dimensions?.[key];
    const metrics = Array.isArray(entry) ? entry : Array.isArray(entry?.metrics) ? entry.metrics : entry ? [entry] : [];
    return Array.isArray(metrics) && metrics.some(item => ["commit_count", "commit_frequency_per_day", "active_development_days"].includes(item?.metric));
  });
}
export function usesActiveDays(dimensions) {
  return DIMENSIONS.some(key => {
    const entry = dimensions?.[key];
    const metrics = Array.isArray(entry) ? entry : Array.isArray(entry?.metrics) ? entry.metrics : entry ? [entry] : [];
    return Array.isArray(metrics) && metrics.some(item => item?.metric === "active_development_days");
  });
}
export function activeDaysProvenanceLabel(value) {
  if (value === "producer_recorded_unverified") return "生产记录、来源未认证";
  if (value === "unavailable") return "无活跃日期证据";
  return "来源状态不可用";
}
export function validateActiveDaysSource(source) {
  const hash = source?.activity_days_sha256, provenance = source?.activity_days_provenance;
  if (!((hash === null && provenance === "unavailable") || (typeof hash === "string" && /^[0-9a-f]{64}$/.test(hash) && provenance === "producer_recorded_unverified"))) throw new Error("活跃开发天数来源证据缺失或无效。");
}
export function validateResponse(response, payload) {
  const result = response?.result;
  const expected = payload.projects.map(p => p.project_id).sort();
  if (response?.experimental !== true || response.workspace_id !== payload.workspace_id || result?.period !== payload.period || result?.batch_id !== payload.batch_id || !result.projects || !result.sources || JSON.stringify(Object.keys(result.projects).sort()) !== JSON.stringify(expected) || JSON.stringify(Object.keys(result.sources).sort()) !== JSON.stringify(expected)) throw new Error("结果身份不匹配，请重新计算。");
  if (expected.some(id => !result.projects[id] || typeof result.projects[id] !== "object" || !result.projects[id].dimensions || DIMENSIONS.some(key => !result.projects[id].dimensions[key] || typeof result.projects[id].dimensions[key] !== "object") || !result.sources[id] || typeof result.sources[id] !== "object")) throw new Error("结果结构无效，请重新计算。");
  if (usesCommitMetrics(payload.dimensions) && new Set(expected.map(id => result.sources[id].commit_time_basis)).size !== 1) throw new Error("提交时间口径不一致，请重新计算。");
  for (const id of expected) {
    if (usesActiveDays(payload.dimensions)) validateActiveDaysSource(result.sources[id]);
    if (usesCommitMetrics(payload.dimensions) && !commitTimeBasisLabel(result.sources[id].commit_time_basis)) throw new Error("提交时间口径缺失或无效，请重新计算。");
    for (const key of DIMENSIONS) {
      const dimension = result.projects[id].dimensions[key];
      const entry = payload.dimensions[key];
      const requested = Array.isArray(entry) ? entry : Array.isArray(entry?.metrics) ? entry.metrics : [entry];
      if (Array.isArray(dimension.metrics)) {
        const selections = result.metric_selections?.[key]?.metrics;
        const parameters = result.batch_parameters?.[key]?.metrics;
        if (!Array.isArray(selections) || !Array.isArray(parameters) || selections.length !== requested.length || parameters.length !== requested.length || dimension.metrics.length !== requested.length || dimension.metrics.some((item, index) => !item || item.metric !== requested[index].metric || item.reverse !== requested[index].reverse || !item.normalization || typeof item.normalization !== "object" || Array.isArray(item.normalization) || selections[index]?.metric !== item.metric || selections[index]?.reverse !== item.reverse || parameters[index]?.metric !== item.metric)) throw new Error("结果指标不匹配，请重新计算。");
      } else if (requested.length !== 1) throw new Error("结果缺少多指标明细，请重新计算。");
    }
  }
  return result;
}
