import { runFromAnalysisItem, runIdentity } from "./workspace.js";

export const DIMENSIONS = Object.freeze(["DA", "IM", "PR", "CA", "RM"]);
export const METRICS = Object.freeze([
  ["commit_count", "提交数（次）"], ["commit_mean_interval_days", "平均提交间隔（天）"], ["commit_author_retention_rate", "贡献者留存率（比例）"], ["active_development_days", "活跃开发天数（UTC 日）"], ["commit_frequency_per_day", "日均提交次数（次/天）"], ["issue_opened_count", "新建 Issue（个）"],
  ["issue_closed_count", "关闭 Issue（窗口内创建，个）"], ["issue_repository_closed_count", "仓库月关闭 Issue（个）"],
  ["issue_backlog_at_month_end", "月末积压 Issue（个）"], ["pr_opened_count", "新建 PR（个）"],
  ["issue_cohort_close_rate", "Issue 30 天关闭率（比例）"], ["issue_first_response_mean_days", "Issue 平均首次响应时间（天）"],
  ["pr_closed_count", "窗口内创建的 PR 关闭数（个）"], ["pr_merged_count", "窗口内创建的 PR 合并数（个）"],
  ["pr_merge_rate", "窗口内创建的 PR 合并率（比例）"], ["active_contributor_count", "活跃贡献者（人）"],
  ["release_count", "发布数（次）"], ["days_since_latest_release", "月末距最近发布（天）"],
  ["latest_release_interval_days", "最近两次发布间隔（天）"], ["issue_closed_duration_sample_count", "Issue 时长样本数"],
  ["issue_closed_median_days", "Issue 关闭时长中位数（天）"],
  ["pr_merged_duration_sample_count", "窗口内创建的 PR 合并时长样本数"],
  ["pr_merged_median_days", "窗口内创建的 PR 合并时长中位数（天）"],
  ["pr_repository_merged_count", "当月可见合并 PR（个）"],
  ["pr_repository_merge_mean_days", "按合并月的 PR 平均耗时（天）"]
]);

export const RELEASE_TIMING_HELP = "按 UTC 月末计算，只用采集时可见且记有实际发布时间的发布。无证据时保留未知；发布间隔至少需要两次发布。";
export const ISSUE_MAINTENANCE_HELP = "使用公开 GitHub 仓库可核对的关闭和重开历史。包含窗口前创建的 Issue，数据不足时原值为未知。";
export const ISSUE_COHORT_HELP = "按 UTC 创建月分组，自每个 Issue 创建起观察 30 天。整月队列观察期满后可计分。";
const RELEASE_METRICS = ["days_since_latest_release", "latest_release_interval_days"];
const ISSUE_COUNT_METRICS = ["issue_repository_closed_count", "issue_backlog_at_month_end"];
const ISSUE_COHORT_METRICS = ["issue_cohort_close_rate", "issue_first_response_mean_days"];
const ISSUE_HISTORY_FAILURES = {
  unsupported_repository: "当前仓库或采集方式不支持 Issue 历史",
  capture_failed: "Issue 历史采集未完成",
  capture_limit: "Issue 历史超出采集上限",
  history_unverifiable: "Issue 生命周期无法核对",
};
const ISSUE_MONTH_REASONS = { ...ISSUE_HISTORY_FAILURES, window_partial: "未覆盖完整自然月", month_after_capture: "采集时该月尚未结束" };
export const ISSUE_HISTORY_UNKNOWN = "这次运行没有采集 Issue 历史，原值为未知。";
export const ISSUE_COHORT_UNKNOWN = "此运行缺少创建月队列证据，首次响应和关闭率原值为未知。";
const COMMENT_FAILURE_MESSAGES = {
  capture_failed: "评论采集未完成",
  capture_limit: "评论超出采集上限",
  history_unverifiable: "评论记录无法核对",
  no_responses: "没有可确认的响应样本",
  unknown_samples: "部分 Issue 的首响无法核对，评分原值为未知",
};
const RELEASE_TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{6})?Z$/;
const utcTime = value => typeof value === "string" && RELEASE_TIME.test(value) && Number.isFinite(Date.parse(value));
const exactUtc = value => value.includes(".") ? value : value.replace("Z", ".000000Z");

const PR_MERGE_METRICS = ["pr_repository_merged_count", "pr_repository_merge_mean_days"];
const PR_MERGE_REASONS = {
  window_partial: "采集窗未覆盖整月",
  month_after_capture: "采集时月份尚未结束",
  capture_failed: "合并记录补采未完成",
  search_incomplete: "搜索索引记录未能完整核对",
  capture_limit: "搜索记录超出采集上限",
  index_changed: "两次读回的合并记录不一致",
};
export const PR_MERGE_HELP = "按 UTC 合并月统计公开 GitHub 可见记录，包含当月前创建的 PR。时长从创建计算到合并。";
export const PR_MERGE_UNKNOWN = "该运行缺少合并月证据，相关原值为未知。";
export const isPrMergeMetric = metric => PR_MERGE_METRICS.includes(metric);
export const usesPrMergeHistory = dimensions => dimensionsUseMetric(dimensions, isPrMergeMetric);

export function describePrMergeMonth(row) {
  if (row.status !== "observed") return `${row.period} · 未知，${PR_MERGE_REASONS[row.reason]}`;
  const mean = row.pr_repository_merge_mean_days;
  const duration = mean === null ? "没有耗时样本" : `平均耗时 ${Number(mean.toFixed(3))} 天`;
  return `${row.period} · 可见合并 ${row.pr_repository_merged_count} 个，${duration}`;
}

export function validatePrMergeHistory(evidence, periods) {
  if (evidence === null) return periods.map(() => null);
  const invalid = () => { throw new Error("PR 合并月证据无效，请重新计算。"); };
  if (!evidence || evidence.basis !== "github_public_pr_merge_search_utc_v1"
      || typeof evidence.repository_id !== "string" || !/^[1-9][0-9]*$/.test(evidence.repository_id)
      || !utcTime(evidence.observed_at) || typeof evidence.history_sha256 !== "string" || !/^[0-9a-f]{64}$/.test(evidence.history_sha256)
      || !Array.isArray(evidence.periods) || evidence.periods.length !== periods.length) invalid();
  for (const [index, row] of evidence.periods.entries()) {
    if (!row || row.period !== periods[index]) invalid();
    const { pr_repository_merged_count: merged, pr_repository_merge_mean_days: mean, duration_total_seconds: total } = row;
    if (row.status === "observed") {
      if (!count(merged) || merged > 1000 || row.reason !== null || !Number.isFinite(total) || total < 0
          || (merged ? mean !== total / merged / 86400 : total !== 0 || mean !== null)) invalid();
    } else if (row.status !== "unavailable" || !Object.hasOwn(PR_MERGE_REASONS, row.reason)
        || [merged, mean, total].some(value => value !== null)) invalid();
  }
  return evidence.periods;
}

export const COMMIT_ACTIVITY_HELP = "按 UTC 月统计相邻提交间隔和贡献者变化；证据不足时保留未知，不同提交时间口径不可比较。";
export const isCommitActivityMetric = metric => ["commit_mean_interval_days", "commit_author_retention_rate"].includes(metric);
export const usesCommitActivity = dimensions => dimensionsUseMetric(dimensions, isCommitActivityMetric);
const commitReasons = { source_metadata_unavailable: "来源元数据不可用", commit_time_basis_unknown: "提交时间口径未知", coverage_incomplete: "覆盖不完整", invalid_commit_records: "提交记录无效", no_adjacent_commits: "没有相邻提交样本", previous_month_unavailable: "前月不可用", author_identity_incomplete: "贡献者身份不完整", no_previous_authors: "前月没有贡献者" };
const commitDays = new Intl.NumberFormat("zh-CN", { maximumSignificantDigits: 5 });
const retentionPercent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumSignificantDigits: 5 });
export function commitActivityValue(row, metric) {
  return metric === "commit_mean_interval_days" ? row?.interval?.mean_days ?? null : row?.authors?.retention_rate ?? null;
}
export function describeCommitActivity(row) {
  const { interval, authors } = row;
  const mean = interval.mean_days === null ? "未知" : `${commitDays.format(interval.mean_days)} 天`;
  const rate = authors.retention_rate === null ? "未知" : retentionPercent.format(authors.retention_rate);
  const samples = interval.sample_count === null ? "" : `，样本 ${interval.sample_count}，跨月 ${interval.cross_month_count}`;
  const authorCounts = authors.previous_count === null ? "" :
    `，前月 ${authors.previous_count}，当月 ${authors.current_count}，留存 ${authors.retained_count}，新进入 ${authors.joined_count}，本月未出现 ${authors.inactive_count}`;
  const reason = code => code === null ? "" : `（${commitReasons[code]}）`;
  return `${row.period} · 提交 ${row.commit_count ?? "未知"}；平均间隔 ${mean}${samples}${reason(interval.reason)}；留存率 ${rate}${reason(authors.reason)}${authorCounts}。`;
}
export function validateCommitActivity(evidence, periods, sourceBasis) {
  if (evidence === null) return periods.map(() => null);
  const invalid = () => { throw new Error("提交活动证据无效，请重新计算。"); };
  if (!evidence || evidence.commit_time_basis !== sourceBasis || !/^[a-f0-9]{64}$/.test(evidence.processed_commits_sha256 || "") || !Array.isArray(evidence.periods) || evidence.periods.length !== periods.length) invalid();
  const unknown = ["source_metadata_unavailable", "commit_time_basis_unknown", "coverage_incomplete", "invalid_commit_records"];
  for (const [index, row] of evidence.periods.entries()) {
    if (!row || row.period !== periods[index] || !/^(?!0000)\d{4}-(0[1-9]|1[0-2])$/.test(row.period) || !row.interval || !row.authors) invalid();
    const [year, month] = row.period.split("-").map(Number);
    const previous = year === 1 && month === 1 ? null : `${String(month === 1 ? year - 1 : year).padStart(4, "0")}-${String(month === 1 ? 12 : month - 1).padStart(2, "0")}`;
    const i = row.interval, a = row.authors, fields = ["previous_count", "current_count", "retained_count", "joined_count", "inactive_count"];
    if (a.previous_period !== previous || !(row.commit_count === null || count(row.commit_count))) invalid();
    if ((unknown.includes(i.reason) || unknown.includes(a.reason)) && a.reason !== i.reason) invalid();
    if (unknown.includes(i.reason)) { if ([i.sample_count, i.cross_month_count, i.mean_days].some(v => v !== null)) invalid(); }
    else if (i.reason === "no_adjacent_commits") { if (i.sample_count !== 0 || i.cross_month_count !== 0 || i.mean_days !== null || !count(row.commit_count) || row.commit_count > 1) invalid(); }
    else if (i.reason !== null || !count(i.sample_count) || i.sample_count === 0 || !count(i.cross_month_count) || i.cross_month_count > 1 || !count(row.commit_count) || row.commit_count === 0 || i.sample_count !== row.commit_count - 1 + i.cross_month_count || !Number.isFinite(i.mean_days) || i.mean_days < 0) invalid();
    if ([...unknown, "previous_month_unavailable", "author_identity_incomplete"].includes(a.reason)) { if ([...fields.map(k => a[k]), a.retention_rate].some(v => v !== null)) invalid(); }
    else if (!fields.every(k => count(a[k])) || a.retained_count + a.inactive_count !== a.previous_count || a.retained_count + a.joined_count !== a.current_count || (a.reason === "no_previous_authors" ? a.previous_count !== 0 || a.retention_rate !== null : a.reason !== null || a.previous_count === 0 || a.retention_rate !== a.retained_count / a.previous_count)) invalid();
  }
  return evidence.periods;
}

export const isReleaseTimingMetric = metric => RELEASE_METRICS.includes(metric);
export const isIssueCohortMetric = metric => ISSUE_COHORT_METRICS.includes(metric);
export const isIssueMaintenanceMetric = metric => ISSUE_COUNT_METRICS.includes(metric) || isIssueCohortMetric(metric);

export function usesReleaseTiming(dimensions) {
  return DIMENSIONS.some(key => {
    const entry = dimensions?.[key];
    const values = Array.isArray(entry) ? entry : Array.isArray(entry?.metrics) ? entry.metrics : [entry];
    return values.some(item => isReleaseTimingMetric(item?.metric));
  });
}

export function usesIssueMaintenance(dimensions) {
  return dimensionsUseMetric(dimensions, isIssueMaintenanceMetric);
}

export function usesIssueCohort(dimensions) {
  return dimensionsUseMetric(dimensions, isIssueCohortMetric);
}

function dimensionsUseMetric(dimensions, predicate) {
  return DIMENSIONS.some(key => {
    const entry = dimensions?.[key];
    const values = Array.isArray(entry) ? entry : Array.isArray(entry?.metrics) ? entry.metrics : [entry];
    return values.some(item => predicate(item?.metric));
  });
}

export function describeIssueMonth(row) {
  const detail = row.reason ? ISSUE_MONTH_REASONS[row.reason] : `关闭 ${row.issue_repository_closed_count} 个，月末积压 ${row.issue_backlog_at_month_end} 个`;
  return `${row.period} · ${detail}`;
}

export function describeIssueCohort(row) {
  const cohort = row.cohort;
  if (cohort.reason === "follow_up_pending") return `创建 ${cohort.opened} 个，其中 ${cohort.pending} 个观察期未满。`;
  if (cohort.reason !== null) return "该月队列无法计算。";
  const closed = cohort.opened ? `30 天内关闭 ${cohort.closed} / ${cohort.opened} 个（${Number((row.issue_cohort_close_rate * 100).toFixed(2))}%）` : "创建队列为空，关闭率未知";
  const samples = `已响应 ${cohort.responded} 个，未响应 ${cohort.unanswered} 个，未知 ${cohort.unknown} 个`;
  const average = cohort.confirmed_mean_days === null ? "" : `。已确认样本平均 ${Number(cohort.confirmed_mean_days.toFixed(2))} 天`;
  const status = cohort.response_reason ? `。${COMMENT_FAILURE_MESSAGES[cohort.response_reason]}` : "";
  return `${closed}。${samples}${average}${status}。`;
}

const cohortCounts = ["opened", "pending", "closed", "responded", "unanswered", "unknown"];
const count = value => Number.isSafeInteger(value) && value >= 0;

function validateCohortRow(row, basis, invalid) {
  const keys = ["cohort", ...ISSUE_COHORT_METRICS];
  if (!basis) {
    if (keys.some(key => Object.hasOwn(row, key))) invalid();
    return;
  }
  const { cohort, issue_cohort_close_rate: rate, issue_first_response_mean_days: mean } = row;
  if (!cohort || typeof cohort !== "object" || Array.isArray(cohort)) invalid();
  const { opened, pending, closed, responded, unanswered, unknown, confirmed_mean_days: confirmed } = cohort;
  if (cohort.reason !== null) {
    if (rate !== null || mean !== null || confirmed !== null || cohort.response_reason !== null) invalid();
    if (row.reason !== null) {
      if (cohort.reason !== row.reason || cohortCounts.some(key => cohort[key] !== null)) invalid();
    } else if (cohort.reason !== "follow_up_pending" || !count(opened) || !count(pending) || pending === 0 || pending > opened
        || [closed, responded, unanswered, unknown].some(value => value !== null)) invalid();
    return;
  }
  if (row.reason !== null || !cohortCounts.every(key => count(cohort[key])) || pending !== 0 || closed > opened
      || responded + unanswered + unknown !== opened || rate !== (opened ? closed / opened : null)
      || (responded ? !Number.isFinite(confirmed) || confirmed < 0 || confirmed >= basis.observation_days : confirmed !== null)
      || mean !== (responded && unknown === 0 ? confirmed : null)) invalid();
  const responseReason = opened && basis.comment_status === "unavailable" ? basis.comment_reason
    : unknown ? "unknown_samples" : responded ? null : "no_responses";
  if (cohort.response_reason !== responseReason
      || (basis.comment_status === "unavailable" && (responded !== 0 || unanswered !== 0 || unknown !== opened))) invalid();
}

export function validateIssueMaintenance(evidence, periods) {
  if (evidence === null) return periods.map(() => null);
  const invalid = () => { throw new Error("Issue 历史证据不匹配，请重新计算。"); };
  if (!evidence || evidence.basis !== "github_visible_issue_lifecycle_v1" || !utcTime(evidence.observed_at)
      || typeof evidence.history_sha256 !== "string" || !/^[a-f0-9]{64}$/.test(evidence.history_sha256)
      || !["complete", "unavailable"].includes(evidence.status)
      || !Array.isArray(evidence.periods) || evidence.periods.length !== periods.length) invalid();
  const complete = evidence.status === "complete";
  const idValid = typeof evidence.repository_id === "string" && /^[1-9][0-9]*$/.test(evidence.repository_id);
  if (complete ? (!idValid || evidence.reason !== null)
      : ((!idValid && evidence.repository_id !== null) || !Object.hasOwn(ISSUE_HISTORY_FAILURES, evidence.reason))) invalid();
  const basis = Object.hasOwn(evidence, "cohort_basis") ? evidence.cohort_basis : undefined;
  if (Object.hasOwn(evidence, "cohort_basis") && (!complete || !basis || basis.observation_days !== 30
      || basis.response_basis !== "other_github_user_v1" || !["complete", "unavailable"].includes(basis.comment_status)
      || (basis.comment_status === "complete" ? basis.comment_reason !== null
        : !["capture_failed", "capture_limit", "history_unverifiable"].includes(basis.comment_reason)))) invalid();
  evidence.periods.forEach((row, index) => {
    if (!row || row.period !== periods[index]) invalid();
    if (complete ? ![null, "window_partial", "month_after_capture"].includes(row.reason) : row.reason !== evidence.reason) invalid();
    if (ISSUE_COUNT_METRICS.some(metric => row.reason === null
      ? !Number.isSafeInteger(row[metric]) || row[metric] < 0
      : row[metric] !== null)) invalid();
    validateCohortRow(row, basis, invalid);
  });
  return evidence.periods;
}

export function releaseTimingBasisLabel(basis) {
  return basis === "released_at" ? "GitLab 发布时刻（UTC）" : basis === "published_at" ? "平台发布时间（UTC）" : "未知";
}

export function releaseTimingReasonLabel(reason) {
  return ({
    month_after_capture: "采集时该月尚未结束",
    no_observed_release: "月末前未看到已发布版本",
    one_observed_release: "月末前只看到一次发布，间隔未知",
  })[reason] || "";
}

export function validateReleaseTiming(evidence, periods, trend = false) {
  if (evidence === null) return periods.map(() => null);
  const invalid = () => { throw new Error("发布时间证据无效，请重新计算。"); };
  if (!evidence || !["published_at", "released_at"].includes(evidence.basis)
      || !utcTime(evidence.observed_at) || !/^[a-f0-9]{64}$/.test(evidence.history_sha256 || "")) invalid();
  const rows = trend ? evidence.periods : [evidence];
  if (!Array.isArray(rows) || rows.length !== periods.length) invalid();
  rows.forEach((row, index) => {
    const period = periods[index];
    if (!row || row.period !== period || !/^\d{4}-(0[1-9]|1[0-2])$/.test(period)) invalid();
    const [year, month] = period.split("-").map(Number);
    const end = `${String(month === 12 ? year + 1 : year).padStart(4, "0")}-${String(month % 12 + 1).padStart(2, "0")}-01T00:00:00.000000Z`;
    const { latest_published_at: latest, previous_published_at: previous } = row;
    const age = row.days_since_latest_release, gap = row.latest_release_interval_days;
    const afterCapture = end > exactUtc(evidence.observed_at);
    if ((latest !== null && (!utcTime(latest) || exactUtc(latest) >= end || afterCapture))
        || (previous !== null && (!utcTime(previous) || latest === null || exactUtc(previous) > exactUtc(latest)))
        || (latest === null ? age !== null : !Number.isFinite(age) || age <= 0)
        || (previous === null ? gap !== null : !Number.isFinite(gap) || gap < 0)
        || row.reason !== (afterCapture ? "month_after_capture" : latest === null ? "no_observed_release" : previous === null ? "one_observed_release" : null)) invalid();
  });
  return rows;
}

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
    return Array.isArray(metrics) && metrics.some(item => ["commit_count", "commit_frequency_per_day", "active_development_days", "commit_mean_interval_days", "commit_author_retention_rate"].includes(item?.metric));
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
export function imputationPolicyText(policy) {
  if (policy === "zero_credit_v2") return "新版补零策略：缺失或负值补零仍参与边界计算；允许参与总分时补零子指标计 0 分，真实观测为 0 按指标方向评分。活动仓也可能因样本不足被低估，分数不能作为真实排名。";
  return "历史补零策略：补零参与边界计算，逆向指标补零可能得到高分。含补零结果仅供探索，不能作为真实排名。";
}
export function validateImputationPolicy(policy) {
  if (policy !== undefined && policy !== "zero_credit_v2") throw new Error("不支持的补零策略。") ;
}
export function validateResponse(response, payload) {
  const result = response?.result;
  validateImputationPolicy(result?.imputation_policy);
  const expected = payload.projects.map(p => p.project_id).sort();
  if (response?.experimental !== true || response.workspace_id !== payload.workspace_id || result?.period !== payload.period || result?.batch_id !== payload.batch_id || !result.projects || !result.sources || JSON.stringify(Object.keys(result.projects).sort()) !== JSON.stringify(expected) || JSON.stringify(Object.keys(result.sources).sort()) !== JSON.stringify(expected)) throw new Error("结果身份不匹配，请重新计算。");
  if (expected.some(id => !result.projects[id] || typeof result.projects[id] !== "object" || !result.projects[id].dimensions || DIMENSIONS.some(key => !result.projects[id].dimensions[key] || typeof result.projects[id].dimensions[key] !== "object") || !result.sources[id] || typeof result.sources[id] !== "object")) throw new Error("结果结构无效，请重新计算。");
  if (usesCommitMetrics(payload.dimensions) && new Set(expected.map(id => result.sources[id].commit_time_basis)).size !== 1) throw new Error("提交时间口径不一致，请重新计算。");
  const releaseSelected = usesReleaseTiming(payload.dimensions);
  const issueSelected = usesIssueMaintenance(payload.dimensions);
  const prSelected = usesPrMergeHistory(payload.dimensions);
  const releaseBases = new Set();
  for (const id of expected) {
    if (usesActiveDays(payload.dimensions)) validateActiveDaysSource(result.sources[id]);
    if (usesCommitMetrics(payload.dimensions) && !commitTimeBasisLabel(result.sources[id].commit_time_basis)) throw new Error("提交时间口径缺失或无效，请重新计算。");
    const evidence = releaseSelected ? result.sources[id].release_timing : null;
    const releaseMonth = releaseSelected ? validateReleaseTiming(evidence, [payload.period])[0] : null;
    const commitMonth = usesCommitActivity(payload.dimensions) ? validateCommitActivity(result.sources[id].commit_activity, [payload.period], result.sources[id].commit_time_basis)[0] : null;
    const issueMonth = issueSelected ? validateIssueMaintenance(result.sources[id].issue_maintenance, [payload.period])[0] : null;
    const prMonth = prSelected ? validatePrMergeHistory(result.sources[id].pr_merge_history, [payload.period])[0] : null;
    if (evidence) releaseBases.add(evidence.basis);
    for (const key of DIMENSIONS) {
      const dimension = result.projects[id].dimensions[key];
      const entry = payload.dimensions[key];
      const requested = Array.isArray(entry) ? entry : Array.isArray(entry?.metrics) ? entry.metrics : [entry];
      if (Array.isArray(dimension.metrics)) {
        const selections = result.metric_selections?.[key]?.metrics;
        const parameters = result.batch_parameters?.[key]?.metrics;
        if (!Array.isArray(selections) || !Array.isArray(parameters) || selections.length !== requested.length || parameters.length !== requested.length || dimension.metrics.length !== requested.length || dimension.metrics.some((item, index) => !item || item.metric !== requested[index].metric || item.reverse !== requested[index].reverse || !item.normalization || typeof item.normalization !== "object" || Array.isArray(item.normalization) || selections[index]?.metric !== item.metric || selections[index]?.reverse !== item.reverse || parameters[index]?.metric !== item.metric)) throw new Error("结果指标不匹配，请重新计算。");
      } else if (requested.length !== 1) throw new Error("结果缺少多指标明细，请重新计算。");
      requested.forEach(({ metric }, index) => {
        const original = (dimension.metrics?.[index]?.normalization ?? dimension.normalization)?.original;
        if (isReleaseTimingMetric(metric)
            && original !== (releaseMonth?.[metric] ?? null)) {
          throw new Error("指标原值与发布时间证据不符，请重新计算。");
        }
        if (isCommitActivityMetric(metric) && original !== commitActivityValue(commitMonth, metric)) throw new Error("指标原值与提交活动证据不符，请重新计算。");
        if (isIssueMaintenanceMetric(metric) && original !== (issueMonth?.[metric] ?? null)) {
          throw new Error("指标原值与 Issue 历史证据不符，请重新计算。");
        }
        if (isPrMergeMetric(metric) && original !== (prMonth?.[metric] ?? null)) throw new Error("指标原值与 PR 合并月证据不符，请重新计算。");
      });
    }
  }
  if (releaseBases.size > 1) throw new Error("发布时间口径不一致，请重新计算。");
  return result;
}
