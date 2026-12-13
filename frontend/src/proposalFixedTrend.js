import { imputationPolicyText } from "./proposalBatch.js";
import {
  isCommitActivityMetric, usesCommitActivity, validateCommitActivity, commitActivityValue, describeCommitActivity,
  DIMENSIONS, METRICS, commitTimeBasisLabel, usesCommitMetrics, usesActiveDays, validateActiveDaysSource,
  activeDaysProvenanceLabel, isReleaseTimingMetric, usesReleaseTiming, validateReleaseTiming,
  releaseTimingBasisLabel, releaseTimingReasonLabel, describeIssueMonth, isIssueMaintenanceMetric,
  usesIssueMaintenance, validateIssueMaintenance, ISSUE_HISTORY_UNKNOWN,
  describeIssueCohort, isIssueCohortMetric, usesIssueCohort, ISSUE_COHORT_HELP, ISSUE_COHORT_UNKNOWN,
  describePrMergeMonth, isPrMergeMetric, usesPrMergeHistory, validatePrMergeHistory, PR_MERGE_UNKNOWN,
} from "./proposalBatch.js";
import { runFromAnalysisItem, runIdentity } from "./workspace.js";

const MONTH = /^(?!0000)[0-9]{4}-(0[1-9]|1[0-2])$/;
const numeric = (value, label) => {
  if (!(typeof value === "number" || typeof value === "string" && value.trim()) || !Number.isFinite(Number(value))) throw new Error(`${label}需要有限数值。`);
  return Number(value);
};
const monthIndex = value => Number(value.slice(0, 4)) * 12 + Number(value.slice(5));

export function trendMonths(start, end) {
  if (!MONTH.test(start || "") || !MONTH.test(end || "")) return [];
  const first = monthIndex(start), last = monthIndex(end);
  if (last < first || last - first >= 24) return [];
  return Array.from({ length: last - first + 1 }, (_, offset) => {
    const index = first + offset - 1;
    const year = String(Math.floor(index / 12)).padStart(4, "0");
    const month = String(index % 12 + 1).padStart(2, "0");
    return `${year}-${month}`;
  });
}

function projectFor(run, index) {
  const project = { project_id: `project-${index + 1}`, schema_version: run.schema_version, run_id: run.source_run_id };
  if (run.schema_version === 2) project.repository_id = run.repository_identity.repository_id;
  else [project.owner, project.repo] = run.repo.split("/");
  return project;
}

export function makeHistoryBasisPayload({ workspaceId, runs, form }) {
  if (!/^workspace-[a-f0-9]{64}$/.test(workspaceId || "") || !form.baselineId?.trim() || form.baselineId.trim().length > 256 || !MONTH.test(form.baselineEnd || "")) throw new Error("请填写有效的工作区、基期名称和截止月。");
  if (!Array.isArray(form.historyRuns) || form.historyRuns.length < 1 || form.historyRuns.length > 20) throw new Error("请选择 1 至 20 份历史运行。");
  const available = (runs || []).map(runFromAnalysisItem).filter(Boolean);
  const selected = new Set();
  const history = form.historyRuns.map((entry, index) => {
    const matches = available.filter(run => runIdentity(run) === entry.selected);
    if (matches.length !== 1 || selected.has(entry.selected)) throw new Error("请选择不同的有效历史运行。");
    selected.add(entry.selected);
    if (![entry.start, entry.end].every(value => MONTH.test(value || ""))) throw new Error("请选择每份历史运行的起止月。");
    const start = monthIndex(entry.start), end = monthIndex(entry.end);
    if (end < start || end - start >= 24 || end > monthIndex(form.baselineEnd)) throw new Error("历史月份须为截止月内的 1 至 24 个连续月。");
    const periods = Array.from({ length: end - start + 1 }, (_, offset) => {
      const index = start + offset - 1;
      const year = String(Math.floor(index / 12)).padStart(4, "0");
      const month = String(index % 12 + 1).padStart(2, "0");
      return `${year}-${month}`;
    });
    return { project: projectFor(matches[0], index), periods };
  });
  const dimensions = {};
  for (const key of DIMENSIONS) {
    const entries = form.dimensions?.[key];
    if (!Array.isArray(entries) || !entries.length || entries.length > METRICS.length || new Set(entries.map(item => item.metric)).size !== entries.length) throw new Error(`${key} 的指标无效或重复。`);
    dimensions[key] = entries.map(entry => {
      if (!METRICS.some(([metric]) => metric === entry.metric) || !["higher", "lower"].includes(entry.direction)) throw new Error(`${key} 请选择指标和方向。`);
      return { metric: entry.metric, reverse: entry.direction === "lower" };
    });
  }
  return { workspace_id: workspaceId, baseline_id: form.baselineId.trim(), baseline_end: form.baselineEnd, runs: history, dimensions };
}

export function validateHistoryBasis(response, payload) {
  const basis = response?.basis, evidence = basis?.historical_basis;
  if (response?.workspace_id !== payload.workspace_id || basis?.baseline_id !== payload.baseline_id ||
      basis?.baseline_end !== payload.baseline_end || typeof evidence?.sha256 !== "string" ||
      !/^[a-f0-9]{64}$/.test(evidence.sha256) || basis.baseline_source !== `Reproduced local history SHA-256 ${evidence.sha256}`) {
    throw new Error("历史基期响应无效。");
  }
  const count = value => Number.isSafeInteger(value) && value >= 0;
  const sampleCount = payload.runs.reduce((n, run) => n + run.periods.length, 0);
  if (evidence.source_count !== payload.runs.length || evidence.sample_count !== sampleCount ||
      sampleCount < 2 || !count(evidence.recorded_by_cutoff_count) || evidence.recorded_by_cutoff_count > evidence.source_count ||
      (usesCommitMetrics(payload.dimensions) ? !commitTimeBasisLabel(evidence.commit_time_basis) : evidence.commit_time_basis !== null) ||
      (evidence.release_time_basis !== null && typeof evidence.release_time_basis !== "string")) {
    throw new Error("历史基期样本证据无效。");
  }
  const metrics = new Set();
  for (const key of DIMENSIONS) {
    const expected = payload.dimensions[key], actual = basis.dimensions?.[key];
    if (!Array.isArray(actual) || actual.length !== expected.length) throw new Error("历史基期指标不匹配。");
    actual.forEach((item, index) => {
      if (item?.metric !== expected[index].metric || item.reverse !== expected[index].reverse ||
          ![item.iqr_lower, item.iqr_upper, item.reference_min, item.reference_max].every(finite) ||
          item.iqr_lower > item.iqr_upper || item.iqr_upper < 0 || item.reference_min < 0 || item.reference_min > item.reference_max) {
        throw new Error("历史基期指标参数无效。");
      }
      const metricEvidence = evidence.metric_evidence?.[item.metric];
      const countMetric = !nonCount.has(item.metric);
      if (!metricEvidence || typeof metricEvidence.unit !== "string" || metricEvidence.count_metric !== countMetric ||
          (item.count_metric !== undefined && item.count_metric !== countMetric) || metricEvidence.sample_count !== sampleCount ||
          ![metricEvidence.missing_filled_zero_count, metricEvidence.negative_filled_zero_count, metricEvidence.clipped_count].every(count) ||
          metricEvidence.missing_filled_zero_count + metricEvidence.negative_filled_zero_count > sampleCount ||
          metricEvidence.clipped_count > sampleCount || !finite(metricEvidence.clipped_fraction) ||
          !close(metricEvidence.clipped_fraction, metricEvidence.clipped_count / sampleCount) ||
          metricEvidence.equal_reference_bounds !== (item.reference_min === item.reference_max)) {
        throw new Error("历史基期指标证据无效。");
      }
      metrics.add(item.metric);
    });
  }
  if (!evidence.metric_evidence || Object.keys(evidence.metric_evidence).length !== metrics.size) throw new Error("历史基期指标证据不完整。");
  return basis;
}

export function makeTrendPayload({ workspaceId, runs, form }) {
  if (!/^workspace-[a-f0-9]{64}$/.test(workspaceId || "")) throw new Error("工作区身份不可用，请刷新资料库。");
  const available = (runs || []).map(runFromAnalysisItem).filter(Boolean);
  if (![form.start, form.end, form.baselineEnd].every(value => MONTH.test(value || ""))) throw new Error("请选择有效的开始、结束和基期截止月份。");
  const start = monthIndex(form.start), end = monthIndex(form.end);
  if (end < start || end - start >= 24) throw new Error("月份范围须为 1 至 24 个连续月。");
  if (monthIndex(form.baselineEnd) >= start) throw new Error("基期截止月须早于开始月。");
  let project;
  if (form.mode === "monthly") {
    const grouped = new Map();
    const repositories = new Set();
    for (const period of trendMonths(form.start, form.end)) {
      const key = form.monthlyRuns?.[period];
      const selected = available.filter(run => runIdentity(run) === key);
      if (selected.length !== 1) throw new Error(`请为 ${period} 选择一份有效运行。`);
      const run = selected[0];
      repositories.add(run.schema_version === 2 ? `2:${run.repository_identity.repository_id}` : `1:${run.repo}`);
      if (!grouped.has(key)) grouped.set(key, { project: projectFor(run, 0), periods: [] });
      grouped.get(key).periods.push(period);
    }
    if (repositories.size !== 1) throw new Error("按月指定的运行必须来自同一个仓库。");
    if (grouped.size < 2) throw new Error("请为至少两个月选择不同的运行。");
    project = { project_id: "project-1", monthly_sources: [...grouped.values()] };
  } else {
    const selected = available.filter(run => runIdentity(run) === form.selected);
    if (selected.length !== 1) throw new Error("请选择一个有效运行。");
    project = projectFor(selected[0], 0);
  }
  const historical = form.basisMode === "history";
  if (historical && (!form.historyBasis || !form.historyPayload)) throw new Error("请先预览当前历史基期。");
  const baselineId = (form.baselineId || "").trim(), baselineSource = historical ? form.historyBasis.baseline_source : (form.baselineSource || "").trim();
  if (!baselineId || !baselineSource || baselineId.length > 256 || baselineSource.length > 256) throw new Error("请填写基期名称和来源（各不超过 256 字）。");
  const stable = numeric(form.stable, "稳定阈值"), fast = numeric(form.fast, "快速下降阈值");
  if (!(0 <= stable && stable < fast && fast <= 100)) throw new Error("阈值须满足 0 ≤ 稳定阈值 < 快速下降阈值 ≤ 100。");
  if (!["yes", "no"].includes(form.allowImputed)) throw new Error("请选择补零策略。");
  const dimensions = {};
  for (const key of DIMENSIONS) {
    const entries = form.dimensions?.[key];
    if (!Array.isArray(entries) || entries.length < 1 || entries.length > METRICS.length) throw new Error(`${key} 需要 1 至 ${METRICS.length} 个指标。`);
    const used = new Set();
    dimensions[key] = entries.map((entry, index) => {
      const label = `${key} 第 ${index + 1} 项`;
      if (!METRICS.some(([metric]) => metric === entry.metric) || !["higher", "lower"].includes(entry.direction)) throw new Error(`${label}请选择指标和方向。`);
      if (used.has(entry.metric)) throw new Error(`${key} 的指标不能重复。`);
      used.add(entry.metric);
      if (historical) {
        const frozen = form.historyBasis.dimensions?.[key]?.[index];
        if (!frozen || frozen.metric !== entry.metric || frozen.reverse !== (entry.direction === "lower")) throw new Error("请先预览当前历史基期。");
        const { metric, reverse, iqr_lower, iqr_upper, reference_min, reference_max } = frozen;
        return { metric, reverse, iqr_lower, iqr_upper, reference_min, reference_max };
      }
      const iqr_lower = numeric(entry.lower, `${label}裁剪下界`), iqr_upper = numeric(entry.upper, `${label}裁剪上界`);
      const reference_min = numeric(entry.min, `${label}参考下界`), reference_max = numeric(entry.max, `${label}参考上界`);
      if (iqr_lower > iqr_upper || iqr_upper < 0 || reference_min < 0 || reference_min > reference_max) throw new Error(`${label}的裁剪或参考上下界无效。`);
      return { metric: entry.metric, reverse: entry.direction === "lower", iqr_lower, iqr_upper, reference_min, reference_max };
    });
  }
  return { workspace_id: workspaceId, project, start_period: form.start, end_period: form.end,
    baseline_id: baselineId, baseline_end: form.baselineEnd, baseline_source: baselineSource,
    dimensions, allow_imputed: form.allowImputed === "yes", stable_threshold: stable, fast_decline_threshold: fast,
    ...(historical ? { baseline_history: { runs: form.historyPayload.runs, sha256: form.historyBasis.historical_basis.sha256 } } : {}) };
}

// Prefix the selected run's platform/instance label with a unique ordinal.
export function compareTrendLabel(index, runLabel) {
  return `项目 ${index + 1} · ${runLabel}`;
}

export function makeCompareTrendPayload({ workspaceId, runs, form }) {
  const selected = form.selectedProjects;
  if (!Array.isArray(selected) || selected.length < 2 || selected.length > 20 || new Set(selected).size !== selected.length) throw new Error("请选择 2 至 20 个不同的运行。");
  const payloads = selected.map(key => makeTrendPayload({ workspaceId, runs, form: { ...form, selected: key } }));
  const projects = payloads.map((payload, index) => ({ ...payload.project, project_id: `project-${index + 1}` }));
  const { project, ...common } = payloads[0];
  return { ...common, projects };
}

export function validateCompareTrendResponse(response, payload) {
  if (response?.experimental !== true || response.workspace_id !== payload.workspace_id || !Array.isArray(response.projects) || response.projects.length !== payload.projects.length) throw new Error("对比结果结构或工作区不匹配。");
  const results = response.projects.map((entry, index) => {
    const project = payload.projects[index];
    if (!entry || entry.project_id !== project.project_id) throw new Error("对比结果项目身份不匹配。");
    return validateTrendResponse({ experimental: response.experimental, workspace_id: response.workspace_id, project_id: entry.project_id, result: entry.result }, { ...payload, project });
  });
  if (results.some(result => JSON.stringify(result.historical_basis ?? null) !== JSON.stringify(results[0].historical_basis ?? null))) throw new Error("对比结果的历史基期证据不一致。");
  if (results.some(result => result.basis_sha256 !== results[0].basis_sha256 || (usesCommitMetrics(payload.dimensions) && result.source.commit_time_basis !== results[0].source.commit_time_basis))) throw new Error("对比结果的基期摘要或提交时间口径不一致。");
  const releaseBases = new Set(results.map(result => result.source.release_timing?.basis).filter(Boolean));
  if (usesReleaseTiming(payload.dimensions) && releaseBases.size > 1) throw new Error("对比结果的发布时间口径不一致。");
  return results;
}

// These checks reject inconsistent response fields; they do not authenticate the
// service or independently certify floating-point calculations or provenance.
const finite = value => typeof value === "number" && Number.isFinite(value);
const scoreValue = value => value === null || finite(value) && value >= 0 && value <= 100;
const close = (left, right) => Math.abs(left - right) <= 1e-9 * Math.max(1, Math.abs(left), Math.abs(right));
const qualities = ["observed", "missing_filled_zero", "negative_filled_zero"];
const nonCount = new Set([
  "commit_mean_interval_days", "commit_author_retention_rate", "commit_frequency_per_day", "pr_merge_rate", "issue_closed_median_days", "pr_merged_median_days",
  "pr_repository_merge_mean_days",
  ...METRICS.map(([metric]) => metric).filter(metric => isReleaseTimingMetric(metric) || isIssueCohortMetric(metric)),
]);
const sameList = (actual, expected) => Array.isArray(actual) && actual.length === expected.length && actual.every((value, index) => value === expected[index]);
function reject() { throw new Error("趋势结果字段不一致或无效。"); }
function validateRow(row, payload, earlier, policy) {
  if (!scoreValue(row.score) || ![true, false, null].includes(row.high_risk) || row.allow_imputed !== payload.allow_imputed) reject();
  const imputed = [], unavailable = [], signature = [];
  for (const key of DIMENSIONS) {
    const items = row.metrics?.[key], expected = payload.dimensions[key], dimension = row.dimensions?.[key];
    if (!dimension || !scoreValue(dimension.score) || !qualities.includes(dimension.quality) || !finite(dimension.weight) || dimension.weight <= 0 || dimension.weight > 1 || !Array.isArray(items) || items.length !== expected.length) reject();
    const scores = [], qualityList = [];
    items.forEach((item, index) => {
      const norm = item?.normalization, spec = expected[index];
      if (!item || item.metric !== spec.metric || !norm || Array.isArray(norm) || typeof norm !== "object" || !(norm.original === null || finite(norm.original)) || !qualities.includes(norm.quality) || !scoreValue(norm.score)) reject();
      const expectedQuality = norm.original === null ? "missing_filled_zero" : norm.original < 0 ? "negative_filled_zero" : "observed";
      if (norm.quality !== expectedQuality || !finite(norm.filled) || !finite(norm.clipped) || !finite(norm.transformed) || norm.filled < 0 || norm.clipped < 0 || norm.transformed < 0 || norm.filled !== Math.max(0, norm.original ?? 0)) reject();
      const clipped = Math.min(Math.max(norm.filled, spec.iqr_lower), spec.iqr_upper);
      const transformed = nonCount.has(spec.metric) ? clipped : Math.log1p(clipped);
      if (!finite(clipped) || !finite(transformed) || !close(norm.clipped, clipped) || !close(norm.transformed, transformed)) reject();
      const isUnavailable = spec.reference_min === spec.reference_max;
      if (isUnavailable !== (norm.score === null) || norm.unavailable_reason !== (isUnavailable ? "equal_reference_bounds" : null)) reject();
      if (!isUnavailable) {
        const fraction = Math.max(0, Math.min(1, (transformed - spec.reference_min) / (spec.reference_max - spec.reference_min)));
        const calculated = policy === "zero_credit_v2" && norm.quality !== "observed" ? 0 : 100 * (spec.reverse ? 1 - fraction : fraction);
        if (!finite(calculated) || !close(norm.score, calculated)) reject();
      }
      qualityList.push(norm.quality); scores.push(norm.score); signature.push(`${key}:${item.metric}:${norm.quality}`);
    });
    const quality = qualityList.includes("missing_filled_zero") ? "missing_filled_zero" : qualityList.includes("negative_filled_zero") ? "negative_filled_zero" : "observed";
    const noScore = scores.some(value => value === null);
    if (dimension.quality !== quality || noScore !== (dimension.score === null) || dimension.unavailable_reason !== (noScore ? "unavailable_metrics" : null)) reject();
    if (!noScore && !close(dimension.score, scores.reduce((sum, value) => sum + value, 0) / scores.length)) reject();
    if (quality !== "observed") imputed.push(key);
    if (noScore) unavailable.push(key);
  }
  if (!sameList(row.imputed_dimensions, imputed) || !sameList(row.unavailable_dimensions, unavailable)) reject();
  const unavailableReason = unavailable.length ? "unavailable_dimensions" : imputed.length && !payload.allow_imputed ? "imputed_dimensions" : null;
  if (row.unavailable_reason !== unavailableReason || (row.score === null) !== (unavailableReason !== null)) reject();
  if (row.score === null ? row.level !== null : row.level !== (row.score >= 80 ? "非常健康" : row.score >= 60 ? "健康" : row.score >= 40 ? "一般" : "存在维护风险")) reject();
  if (!close(DIMENSIONS.reduce((sum, key) => sum + row.dimensions[key].weight, 0), 1)) reject();
  if (row.score !== null && !close(row.score, DIMENSIONS.reduce((sum, key) => sum + row.dimensions[key].score * row.dimensions[key].weight, 0))) reject();
  const prior = earlier.at(-1), trend = row.trend;
  const sameQuality = prior && JSON.stringify(prior.signature) === JSON.stringify(signature);
  if (!trend || typeof trend !== "object" || !["unknown", "up", "stable", "slow_decline", "fast_decline"].includes(trend.trend) || trend.previous_score !== (prior?.score ?? null) || trend.current_score !== row.score || trend.stable_threshold !== payload.stable_threshold || trend.fast_decline_threshold !== payload.fast_decline_threshold || trend.comparison_basis !== "caller_declared" || trend.comparable !== Boolean(prior && sameQuality)) reject();
  const unknownReason = !prior || prior.score === null || row.score === null ? "missing_score" : !sameQuality ? "quality_changed" : null;
  if (unknownReason !== null) {
    if (trend.trend !== "unknown" || trend.reason !== unknownReason || trend.change !== null || trend.change_decimal !== null) reject();
  } else {
    if (trend.trend === "unknown" || trend.reason !== null || !finite(trend.change) || typeof trend.change_decimal !== "string" || !trend.change_decimal.trim() || !Number.isFinite(Number(trend.change_decimal)) || !close(Number(trend.change_decimal), trend.change) || !close(trend.change, row.score - prior.score)) reject();
    // Python classifies Decimal values; allow a small margin around thresholds.
    const margin = 1e-9;
    if ((trend.trend === "up" && trend.change < payload.stable_threshold - margin) ||
        (trend.trend === "stable" && Math.abs(trend.change) > payload.stable_threshold + margin) ||
        (trend.trend === "slow_decline" && (trend.change > -payload.stable_threshold + margin || trend.change < -payload.fast_decline_threshold - margin)) ||
        (trend.trend === "fast_decline" && trend.change > -payload.fast_decline_threshold + margin)) reject();
  }
  let risk = null;
  if (row.score !== null && row.score >= 40) risk = false;
  else if (row.score !== null && earlier.length >= 2) {
    const last = [...earlier.slice(-2), { score: row.score, signature }];
    if (last.every(item => item.score !== null) && last.every(item => JSON.stringify(item.signature) === JSON.stringify(signature))) risk = last[0].score > last[1].score && last[1].score > last[2].score;
  }
  if (row.high_risk !== risk) reject();
  return { score: row.score, signature };
}

// These are contemporaneous raw observations, not explanations of causation.
export function describeObservedChanges(months, basis) {
  return months.map((row, index) => {
    const prior = months[index - 1];
    if (!prior) return { period: row.period, status: "first", items: [] };
    if (!MONTH.test(row.period || "") || !MONTH.test(prior.period || "") || monthIndex(row.period) !== monthIndex(prior.period) + 1 || row.trend?.comparable !== true) return { period: row.period, status: "not_comparable", items: [] };
    const items = [];
    for (const key of DIMENSIONS) {
      const before = prior.metrics?.[key] || [];
      for (const item of row.metrics?.[key] || []) {
        const previous = before.find(value => value.metric === item.metric);
        const currentNorm = item.normalization, previousNorm = previous?.normalization;
        const spec = basis?.dimensions?.[key]?.find(value => value.metric === item.metric);
        const text = METRICS.find(value => value[0] === item.metric)?.[1] || item.metric;
        const unitMatch = text.match(/（([^）]+)）$/);
        const unit = item.metric === "active_development_days" ? "天" : unitMatch?.[1] || (nonCount.has(item.metric) ? item.metric === "pr_merge_rate" ? "比例" : "天" : "个");
        const base = { dimension: key, metric: item.metric, label: text.replace(/（[^）]+）$/, ""), unit, reverse: spec?.reverse === true };
        if (!currentNorm || !previousNorm || currentNorm.quality !== "observed" || previousNorm.quality !== "observed" || !finite(currentNorm.original) || !finite(previousNorm.original) || currentNorm.original < 0 || previousNorm.original < 0) {
          items.push({ ...base, status: "unavailable" });
          continue;
        }
        const beforeValue = previousNorm.original, afterValue = currentNorm.original;
        if (!nonCount.has(item.metric) && (!Number.isSafeInteger(beforeValue) || !Number.isSafeInteger(afterValue))) {
          items.push({ ...base, status: "precision_unavailable" });
          continue;
        }
        const direction = afterValue > beforeValue ? "上升" : afterValue < beforeValue ? "下降" : "无变化";
        const amount = Math.abs(afterValue - beforeValue);
        items.push({ ...base, status: "observed", before: beforeValue, after: afterValue, direction, amount: Number.isFinite(amount) ? amount : null });
      }
    }
    return { period: row.period, status: items.length ? "compared" : "empty", items };
  });
}

// Keep every score as a point while never connecting incomparable months.
export function buildTrendSeries(months) {
  const segments = [];
  let segment = null;
  for (const [index, row] of months.entries()) {
    if (row.score === null) { segment = null; continue; }
    if (!segment || (index > 0 && row.trend?.comparable === false)) {
      segment = Array(months.length).fill(null);
      segments.push(segment);
    }
    segment[index] = row.score;
  }
  return segments;
}

function validateTrendRunSource(source, project, periods, dimensions, intervalGaps = null) {
  if (!source || source.source_run_id !== project.run_id ||
      (project.schema_version === 1 ? source.repo !== `${project.owner}/${project.repo}` : source.repository_identity?.repository_id !== project.repository_id)) {
    throw new Error("趋势结果的运行身份不匹配。");
  }
  if (![source.summary_sha256, source.metrics_sha256].every(value => typeof value === "string" && /^[0-9a-f]{64}$/.test(value)) ||
      !Array.isArray(source.period_coverage) || source.period_coverage.length !== periods.length || !source.resource_coverage ||
      typeof source.resource_coverage !== "object" || Array.isArray(source.resource_coverage)) {
    throw new Error("趋势结果缺少来源证据。");
  }
  if (usesActiveDays(dimensions)) validateActiveDaysSource(source);
  for (const key of ["commits", "issues", "pull_requests", "contributors", "releases"]) {
    const entry = source.resource_coverage[key];
    if (!entry || !["full", "partial", "unknown", "missing"].includes(entry.status) || !Array.isArray(entry.reasons)) reject();
  }
  const release = usesReleaseTiming(dimensions) ? validateReleaseTiming(source.release_timing, periods, true) : null;
  const activity = usesCommitActivity(dimensions) ? validateCommitActivity(source.commit_activity, periods, source.commit_time_basis) : null;
  const issues = usesIssueMaintenance(dimensions) ? validateIssueMaintenance(source.issue_maintenance, periods) : null;
  const prs = usesPrMergeHistory(dimensions) ? validatePrMergeHistory(source.pr_merge_history, periods) : null;
  const checksInterval = DIMENSIONS.some(key => dimensions[key].some(item => item.metric === "commit_mean_interval_days"));
  const gapPeriods = [];
  const evidence = periods.map((period, index) => {
    const coverage = source.period_coverage[index];
    if (coverage?.period !== period || coverage.status !== "full" || coverage.window_status !== "full" || coverage.has_metrics !== true) reject();
    const hidesInterval = intervalGaps !== null && checksInterval && activity?.[index]?.interval?.cross_month_count !== 1;
    if (hidesInterval) {
      if (intervalGaps[period]?.commit_mean_interval_days !== "cross_month_interval_unavailable" || Object.keys(intervalGaps[period]).length !== 1) reject();
      gapPeriods.push(period);
    }
    return [period, { release: release?.[index], activity: activity?.[index], issues: issues?.[index], prs: prs?.[index], hidesInterval }];
  });
  if (intervalGaps !== null && !sameList(Object.keys(intervalGaps).sort(), gapPeriods)) reject();
  return evidence;
}

function checkedTrendSources(source, project, periods, dimensions) {
  if (!project.monthly_sources) {
    if (source.mode === "monthly_runs") reject();
    return new Map(validateTrendRunSource(source, project, periods, dimensions));
  }
  if (source.mode !== "monthly_runs" || !Array.isArray(source.runs) || source.runs.length !== project.monthly_sources.length || source.runs.length < 2) reject();
  const expectedIdentity = source.repository_identity ? "platform_identity" : "legacy_path";
  if (source.identity_evidence !== expectedIdentity) reject();
  if (DIMENSIONS.some(key => dimensions[key].some(item => item.metric === "active_contributor_count")) &&
      (!commitTimeBasisLabel(source.contributor_commit_time_basis) || (source.commit_time_basis && source.commit_time_basis !== source.contributor_commit_time_basis))) reject();
  const verified = new Map(), releaseBases = new Set();
  for (const expected of project.monthly_sources) {
    const run = source.runs.find(item => item?.source?.source_run_id === expected.project.run_id), evidence = run?.source;
    const selectedPeriods = [...expected.periods].sort();
    if (!run || !sameList(run.periods, selectedPeriods) || !evidence || evidence.repo !== source.repo ||
        evidence.repository_identity?.repository_id !== source.repository_identity?.repository_id ||
        source.commit_time_basis !== evidence.commit_time_basis ||
        !run.metric_unavailable || typeof run.metric_unavailable !== "object" || Array.isArray(run.metric_unavailable)) reject();
    const begin = Date.parse(run.requested_window?.start), end = Date.parse(run.requested_window?.end_exclusive);
    if (!Number.isFinite(begin) || !Number.isFinite(end) || end <= begin) reject();
    if (evidence.release_timing?.basis) releaseBases.add(evidence.release_timing.basis);
    for (const [period, data] of validateTrendRunSource(evidence, expected.project, selectedPeriods, dimensions, run.metric_unavailable)) {
      const startOfMonth = new Date(`${period}-01T00:00:00Z`);
      const nextMonth = new Date(startOfMonth);
      nextMonth.setUTCMonth(nextMonth.getUTCMonth() + 1);
      if (verified.has(period) || begin > startOfMonth || end < nextMonth) reject();
      verified.set(period, data);
    }
  }
  if (usesReleaseTiming(dimensions) && (releaseBases.size > 1 || source.release_time_basis !== ([...releaseBases][0] ?? null))) reject();
  if (verified.size !== periods.length || periods.some(period => !verified.has(period))) reject();
  return verified;
}

export function validateTrendResponse(response, payload) {
  const result = response?.result, source = result?.source, basis = result?.basis;
  if (result?.imputation_policy !== undefined && result.imputation_policy !== "zero_credit_v2") throw new Error("不支持的补零策略。");
  if (response?.experimental !== true || response.project_id !== payload.project.project_id || response.workspace_id !== payload.workspace_id || result?.model !== "proposal-fixed-history-trend-v1" || !source || !basis || !Array.isArray(result.months) || !result.thresholds || result.thresholds.status !== "exploratory") throw new Error("趋势结果结构或工作区不匹配。");
  if (basis?.imputation_policy !== result?.imputation_policy) throw new Error("基期与结果补零策略不一致。");
  if (payload.baseline_history) {
    validateHistoryBasis({ workspace_id: payload.workspace_id, basis: { ...basis, historical_basis: result.historical_basis } }, { workspace_id: payload.workspace_id, baseline_id: payload.baseline_id, baseline_end: payload.baseline_end, runs: payload.baseline_history.runs, dimensions: payload.dimensions });
    if (result.historical_basis.sha256 !== payload.baseline_history.sha256) throw new Error("历史基期摘要不匹配。");
    if (result.historical_basis.commit_time_basis !== (source.commit_time_basis ?? null)) throw new Error("历史基期提交时间口径不匹配。");
    if (source.release_time_basis && result.historical_basis.release_time_basis && source.release_time_basis !== result.historical_basis.release_time_basis) throw new Error("历史基期发布时间口径不匹配。");
    if (source.contributor_commit_time_basis && source.contributor_commit_time_basis !== source.historical_contributor_commit_time_basis) throw new Error("历史基期贡献者提交时间口径不匹配。");
  } else if (result.historical_basis != null) throw new Error("历史基期证据与请求不匹配。");
  if (usesCommitMetrics(payload.dimensions) && !commitTimeBasisLabel(source.commit_time_basis)) throw new Error("提交时间口径缺失或无效。");
  if (basis.baseline_id !== payload.baseline_id || basis.baseline_end !== payload.baseline_end || basis.baseline_source !== payload.baseline_source || basis.allow_imputed !== payload.allow_imputed || result.thresholds.stable !== payload.stable_threshold || result.thresholds.fast_decline !== payload.fast_decline_threshold || result.thresholds.unit !== "score_points_per_month") throw new Error("趋势结果的基期或参数不匹配。");
  if (typeof result.basis_sha256 !== "string" || !/^[0-9a-f]{64}$/.test(result.basis_sha256)) throw new Error("趋势结果缺少来源证据。");
  for (const key of DIMENSIONS) {
    const expected = payload.dimensions[key], actual = basis.dimensions?.[key];
    if (!Array.isArray(actual) || actual.length !== expected.length || actual.some((item, index) => !item || ["metric", "reverse", "iqr_lower", "iqr_upper", "reference_min", "reference_max"].some(field => item[field] !== expected[index][field]) || item.count_metric !== !nonCount.has(item.metric))) throw new Error("趋势结果的指标基期不匹配。");
  }
  const periods = trendMonths(payload.start_period, payload.end_period);
  if (!periods.length || !sameList(result.months.map(row => row?.period), periods)) throw new Error("趋势月份不完整。");
  const sources = checkedTrendSources(source, payload.project, periods, payload.dimensions);
  const earlier = [];
  for (const row of result.months) {
    const { release, activity, issues, prs, hidesInterval } = sources.get(row.period);
    earlier.push(validateRow(row, payload, earlier, result.imputation_policy));
    if (DIMENSIONS.some(key => row.metrics[key].some(({ metric, normalization }) =>
      isReleaseTimingMetric(metric) && normalization.original !== (release?.[metric] ?? null)))) {
      throw new Error("指标原值与发布时间证据不符，请重新计算。");
    }
    if (DIMENSIONS.some(key => row.metrics[key].some(({ metric, normalization }) =>
      isCommitActivityMetric(metric) && normalization.original !== (hidesInterval && metric === "commit_mean_interval_days" ? null : commitActivityValue(activity, metric))))) throw new Error("指标原值与提交活动证据不符，请重新计算。");
    if (DIMENSIONS.some(key => row.metrics[key].some(({ metric, normalization }) =>
      isIssueMaintenanceMetric(metric) && normalization.original !== (issues?.[metric] ?? null)))) {
      throw new Error("指标原值与 Issue 历史证据不符，请重新计算。");
    }
    if (DIMENSIONS.some(key => row.metrics[key].some(({ metric, normalization }) =>
      isPrMergeMetric(metric) && normalization.original !== (prs?.[metric] ?? null)))) {
      throw new Error("指标原值与 PR 合并月证据不符，请重新计算。");
    }
  }
  return result;
}

// The caller supplies only a result already checked by validateTrendResponse.
// JSON is presented as escaped text, never embedded as executable JavaScript.
export function createFixedTrendHtml(result) {
  if (!result || !Array.isArray(result.months) || !result.source || !result.basis || !result.thresholds) throw new Error("没有可导出的趋势结果。");
  const escape = value => String(value ?? "不可用").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
  const identity = result.source.repository_identity;
  const platformLabel = identity ? `${identity.platform} · ${identity.instance_url}` : "GitHub";
  const detail = value => escape(JSON.stringify(value, null, 2));
  const monthlySources = result.source.mode === "monthly_runs";
  const sourceLabel = monthlySources ? "来源按月指定" : `运行 ${escape(result.source.source_run_id)}`;
  const digestLabel = monthlySources ? "各月摘要请见来源明细。" : `来源摘要 ${escape(result.source.summary_sha256)}；指标摘要 ${escape(result.source.metrics_sha256)}。`;
  const trendLabel = value => ({ unknown: "未知", up: "上升", stable: "稳定", slow_decline: "缓慢下降", fast_decline: "快速下降" })[value] || "未知";
  const qualityLabel = value => ({ observed: "原始值", missing_filled_zero: "缺失补零", negative_filled_zero: "负值补零" })[value] || "未知";
  const rows = result.months.map(row => `<tr><th>${escape(row.period)}</th><td>${escape(row.score)}</td><td>${escape(row.level)}</td><td>${escape(trendLabel(row.trend?.trend))}</td><td>${escape(row.trend?.change)}</td><td>${row.high_risk === null ? "未知" : row.high_risk ? "是" : "否"}</td><td>${escape((row.imputed_dimensions || []).join("、") || "无")}</td></tr>`).join("");
  const monthly = result.months.map(row => `<section><h3>${escape(row.period)}</h3>${DIMENSIONS.map(key => `<h4>${key} · 得分 ${escape(row.dimensions?.[key]?.score)} · 质量 ${escape(qualityLabel(row.dimensions?.[key]?.quality))}</h4><table><thead><tr><th>指标</th><th>原值</th><th>质量</th><th>补零后</th><th>裁剪后</th><th>变换后</th><th>得分</th><th>不可用原因</th></tr></thead><tbody>${(row.metrics?.[key] || []).map(item => `<tr><td>${escape(METRICS.find(([id]) => id === item.metric)?.[1] || item.metric)}</td><td>${escape(item.normalization?.original)}</td><td>${escape(qualityLabel(item.normalization?.quality))}</td><td>${escape(item.normalization?.filled)}</td><td>${escape(item.normalization?.clipped)}</td><td>${escape(item.normalization?.transformed)}</td><td>${escape(item.normalization?.score)}</td><td>${escape(item.normalization?.unavailable_reason)}</td></tr>`).join("")}</tbody></table>`).join("")}<p>不可用原因：${escape(row.unavailable_reason)}；趋势不可用原因：${escape(row.trend?.reason)}</p></section>`).join("");
  const html = `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><meta name="viewport" content="width=device-width,initial-scale=1"><title>固定历史基期趋势探索</title><style>body{font:15px/1.6 sans-serif;margin:2rem;max-width:1100px;color:#1d2d42;overflow-wrap:anywhere}table{display:block;overflow-x:auto;border-collapse:collapse;width:100%;margin:1rem 0}th,td{border:1px solid #cbd5e1;padding:.4rem;text-align:left;white-space:nowrap}pre{white-space:pre-wrap;overflow-wrap:anywhere}section{margin:2rem 0}@media print{body{margin:0}section{break-inside:avoid}}</style></head><body><h1>固定历史基期趋势探索</h1><p>单项目逐月探索，基期名称、来源与截止月由使用者声明，尚未认证。阈值仅供探索，未经实测校准；评分准确性和原因未验证。${escape(imputationPolicyText(result.imputation_policy))}</p><p>平台 ${escape(platformLabel)}；仓库 ${escape(result.source.repo)}；${sourceLabel}；提交时间口径 ${escape(commitTimeBasisLabel(result.source.commit_time_basis))}；基期 ${escape(result.basis.baseline_id)}；来源 ${escape(result.basis.baseline_source)}；截止月 ${escape(result.basis.baseline_end)}。</p><p>稳定阈值 ${escape(result.thresholds.stable)}；快速下降阈值 ${escape(result.thresholds.fast_decline)} 分/月；允许补零参与总分：${result.basis.allow_imputed ? "是" : "否"}。</p><p>基期摘要 ${escape(result.basis_sha256)}。${digestLabel}覆盖不证明指标适用或评分准确。</p>${!monthlySources && usesActiveDays(result.basis.dimensions) ? `<p>活跃开发天数来自处理时记录的活跃提交 UTC 日期数；旧成果缺该证据为未知，启用缺失补零时会标记且可能影响评分。活跃日期摘要 ${escape(result.source.activity_days_sha256)}；来源状态 ${escape(activeDaysProvenanceLabel(result.source.activity_days_provenance))}；摘要不认证来源。</p>` : ""}<h2>逐月汇总</h2><table><thead><tr><th>月份</th><th>综合分</th><th>等级</th><th>趋势</th><th>变化</th><th>高风险</th><th>补零维度</th></tr></thead><tbody>${rows}</tbody></table><h2>逐月维度及指标质量</h2>${monthly}<h2>基期参数与来源证据</h2><pre>${detail({ basis: result.basis, source: result.source, thresholds: result.thresholds, limitations: result.limitations ?? [] })}</pre><p>缺失值不等于零；不可比月份不能推断变化原因。历史基期提交时间口径未知，尚未核验，不能认定与当前成果一致。来源证据与基期声明不构成认证。</p></body></html>`;
  const timing = result.source.release_timing;
  let content = html;
  if (result.historical_basis) {
    const history = result.historical_basis;
    const section = `<section><h2>历史样本与复算证据</h2><p>${escape(history.source_count)} 份历史运行，${escape(history.sample_count)} 个月份样本。截止前已记录 ${escape(history.recorded_by_cutoff_count)} 份。复算 SHA-256 ${escape(history.sha256)}。历史记录受采集时点限制，缺失和负值补零可能影响基期。</p><pre>${detail(history)}</pre></section>`;
    content = content
      .replace("单项目逐月探索，基期名称、来源与截止月由使用者声明，尚未认证。", "单项目逐月探索，历史基期来源证据不构成认证。")
      .replace("历史基期提交时间口径未知，尚未核验，不能认定与当前成果一致。", "历史基期时间口径及采集限制请参见证据。")
      .replace("</body>", `${section}</body>`);
  }
  if (monthlySources) {
    const groups = result.source.runs.map(run => {
      const source = run.source, window = run.requested_window;
      const gaps = Object.keys(run.metric_unavailable);
      const prHistory = source.pr_merge_history;
      const pr = usesPrMergeHistory(result.basis.dimensions) ? `<h4>PR 合并月证据（UTC）</h4>${prHistory ?
        `<p>公开搜索索引的观察时点 ${escape(prHistory.observed_at)}。</p><ul>${prHistory.periods.map(row => `<li>${escape(describePrMergeMonth(row))}</li>`).join("")}</ul>` : `<p>${PR_MERGE_UNKNOWN}</p>`}` : "";
      return `<section><h3>${escape(run.periods.join("、"))}</h3><p>运行 ${escape(source.source_run_id)}。采集窗口从 ${escape(window.start)} 到 ${escape(window.end_exclusive)}，结束时点不计入。</p><p>来源摘要 ${escape(source.summary_sha256)}，指标摘要 ${escape(source.metrics_sha256)}。</p>${gaps.length ? `<p>${escape(gaps.join("、"))} 的提交间隔缺少跨月观测，原值为未知。</p>` : ""}${pr}</section>`;
    }).join("");
    return { format: "html", filename: "fixed-history-trend.html", mimeType: "text/html;charset=utf-8", content: content.replace("<h2>基期参数与来源证据</h2>", `<h2>逐月运行来源</h2>${groups}<h2>基期参数与来源证据</h2>`) };
  }
  if (usesReleaseTiming(result.basis.dimensions)) {
    const rows = timing?.periods?.map(row => `<li>${escape(row.period)}：最近发布 ${escape(row.latest_published_at)}；前一次发布 ${escape(row.previous_published_at)}。${escape(releaseTimingReasonLabel(row.reason))}</li>`).join("");
    const summary = timing
      ? `<p>${escape(releaseTimingBasisLabel(timing.basis))}；观察截至 ${escape(timing.observed_at)}，只反映采集时可见记录。摘要不认证来源。</p><ul>${rows}</ul>`
      : "<p>这次运行没有可用的发布时间证据，原值为未知。</p>";
    content = content.replace("</body>", `<section><h2>发布时间证据（UTC）</h2>${summary}</section></body>`);
  }
  if (usesIssueMaintenance(result.basis.dimensions)) {
    const history = result.source.issue_maintenance;
    const showCohort = usesIssueCohort(result.basis.dimensions);
    const cohortInfo = showCohort ? `<p>${history?.cohort_basis ? ISSUE_COHORT_HELP : ISSUE_COHORT_UNKNOWN}</p>` : "";
    const months = history?.periods.map(row => {
      const cohort = showCohort && row.cohort ? `<div>${escape(describeIssueCohort(row))}</div>` : "";
      return `<li>${escape(describeIssueMonth(row))}${cohort}</li>`;
    }).join("");
    const summary = history
      ? `<p>公开 GitHub 仓库可见的 Issue 历史。观察截至 ${escape(history.observed_at)}。</p>${cohortInfo}<ul>${months}</ul>`
      : `<p>${ISSUE_HISTORY_UNKNOWN}</p>`;
    content = content.replace("</body>", `<section><h2>Issue 历史证据（UTC）</h2>${summary}</section></body>`);
  }
  if (usesCommitActivity(result.basis.dimensions)) {
    const activity = result.source.commit_activity;
    const summary = activity ? `<p>提交时间口径 ${escape(commitTimeBasisLabel(activity.commit_time_basis))}；处理后提交摘要 ${escape(activity.processed_commits_sha256)}。</p><ul>${activity.periods.map(row => `<li>${escape(describeCommitActivity(row))}</li>`).join("")}</ul>` : "<p>这次运行没有提交活动证据，原值为未知。</p>";
    content = content.replace("</body>", `<section><h2>提交活动证据（UTC）</h2>${summary}</section></body>`);
  }
  if (usesPrMergeHistory(result.basis.dimensions)) {
    const history = result.source.pr_merge_history;
    const summary = history
      ? `<p>统计范围为公开搜索索引。观察时点 ${escape(history.observed_at)}。</p><ul>${history.periods.map(row => `<li>${escape(describePrMergeMonth(row))}</li>`).join("")}</ul>`
      : `<p>${PR_MERGE_UNKNOWN}</p>`;
    content = content.replace("</body>", `<section><h2>PR 合并月证据（UTC）</h2>${summary}</section></body>`);
  }
  return { format: "html", filename: "fixed-history-trend.html", mimeType: "text/html;charset=utf-8", content };
}

// Only validated results from the same compare request may be passed here.
export function createCompareFixedTrendHtml(results) {
  if (!Array.isArray(results) || results.length < 2 || results.length > 20) throw new Error("没有可导出的多项目趋势结果。");
  const reports = results.map(createFixedTrendHtml);
  const first = reports[0].content;
  const head = first.slice(0, first.indexOf("<body>") + 6).replace("<title>固定历史基期趋势探索</title>", "<title>多项目固定历史基期趋势对比</title>");
  const sections = reports.map((report, index) => {
    const body = report.content.slice(report.content.indexOf("<body>") + 6, report.content.lastIndexOf("</body>"));
    return `<article><h1>项目 ${index + 1}</h1>${body}</article>`;
  }).join("");
  const basisNote = results[0].historical_basis ? "历史基期源自所选资料库记录。" : "基期参数由使用者填写。";
  return { format: "html", filename: "fixed-history-trend-comparison.html", mimeType: "text/html;charset=utf-8", content: `${head}<h1>多项目固定历史基期趋势对比</h1><p>各项目使用相同的基期和参数。${basisNote}阈值仅供探索。</p>${sections}</body></html>` };
}
