<template>
  <section class="proposal panel" aria-labelledby="proposal-title">
    <div class="panel-header-row">
      <div>
        <p class="section-kicker">FIVE-DIMENSIONAL SCORING</p>
        <h2 id="proposal-title">单月五维评分</h2>
      </div>
    </div>
    <p class="panel-lead">按月选择仓库与五维指标，基于 AHP 权重与 IQR 标准化计算综合健康度评分；少于 5 个项目时需指定历史参考基期。</p>
    <form @submit.prevent="calculate">
      <div class="proposal-grid">
        <label>批次名称<input v-model="form.batchId" maxlength="128" required></label>
        <label>共同月份<MonthPicker v-model="form.period" mode="single" placeholder="选择共同月份" aria-label="共同月份" /></label>
        <label>补零是否参与总分<FluentSelect v-model="form.allowImputed" :options="allowImputedOptions" placeholder="请选择" aria-label="补零是否参与总分" /></label>
      </div>
      <fieldset><legend>选择资料库运行（{{ form.selected.length }} / 50）</legend>
        <p v-if="!validRuns.length">资料库暂无可选择的运行。</p>
        <div v-else class="run-list"><label v-for="run in validRuns" :key="run.key"><input v-model="form.selected" type="checkbox" :value="run.key"> {{ run.label }}</label></div>
      </fieldset>
      <fieldset v-for="dimension in dimensionList" :key="dimension.key">
        <legend>{{ dimension.key }} · {{ dimension.label }}</legend>
        <fieldset v-for="(entry, index) in form.dimensions[dimension.key]" :key="entry.id" class="metric-row">
          <legend>指标 {{ index + 1 }}</legend>
          <div class="proposal-grid">
            <label>指标<FluentSelect v-model="entry.metric" :options="metricOptions" placeholder="请选择指标" :aria-label="`${dimension.key} 指标 ${index + 1}`" /></label>
            <label>方向<FluentSelect v-model="entry.direction" :options="directionOptions" placeholder="请选择方向" :aria-label="`${dimension.key} 方向 ${index + 1}`" /></label>
            <label>历史基期名称<input v-model="entry.historyId" maxlength="128" :required="form.selected.length > 0 && form.selected.length < 5"></label>
            <label>历史值（逗号或空格分隔）<input v-model="entry.history" :required="form.selected.length > 0 && form.selected.length < 5"></label>
          </div>
          <p v-if="entry.metric === 'active_development_days'">活跃开发天数来自处理时记录的活跃提交 UTC 日期数；旧成果缺该证据为未知，启用缺失补零时会标记且可能影响评分。摘要不认证来源。</p>
          <p v-if="isCommitActivityMetric(entry.metric)">{{ COMMIT_ACTIVITY_HELP }}</p>
          <p v-if="isPrMergeMetric(entry.metric)">{{ PR_MERGE_HELP }}</p>
          <p v-if="isReleaseTimingMetric(entry.metric)">{{ RELEASE_TIMING_HELP }}</p>
          <p v-if="isIssueCohortMetric(entry.metric)">{{ ISSUE_COHORT_HELP }}</p>
          <p v-else-if="isIssueMaintenanceMetric(entry.metric)">{{ ISSUE_MAINTENANCE_HELP }}</p>
          <button type="button" class="danger-button compact" :disabled="form.dimensions[dimension.key].length === 1" :aria-label="`删除 ${dimension.key} 的指标 ${index + 1}`" @click="removeMetric(dimension.key, index)">删除指标</button>
        </fieldset>
        <button type="button" class="secondary-button compact" :disabled="form.dimensions[dimension.key].length >= METRICS.length" :aria-label="`为 ${dimension.key} 添加指标`" @click="addMetric(dimension.key)">添加指标</button>
      </fieldset>
      <div class="actions"><button type="submit" class="primary-button" :disabled="!!pending || !validRuns.length">{{ pending === 'calculate' ? "计算中…" : "计算探索批次" }}</button><button v-if="pending === 'calculate'" type="button" class="secondary-button" @click="cancel">取消</button></div>
    </form>
    <section v-if="workspaceReady" class="batch-history" aria-labelledby="proposal-batch-history">
      <h3 id="proposal-batch-history">已保存的月度评分</h3>
      <form class="actions" @submit.prevent="loadSavedBatches">
        <label>查询月份<MonthPicker v-model="historyMonth" mode="single" placeholder="选择查询月份" aria-label="查询月份" /></label>
        <button type="submit" class="secondary-button" :disabled="historyBusy || !!pending || !historyMonth">{{ historyBusy ? '查询中…' : '查询已保存批次' }}</button>
      </form>
      <p v-if="historyMessage" role="status">{{ historyMessage }}</p>
      <ul v-if="savedBatches.length">
        <li v-for="item in savedBatches" :key="item.snapshot_id">
          <span>{{ item.batch_id }} · {{ item.period }} · {{ item.created_at }}</span>
          <button type="button" class="text-button" :disabled="!!pending || historyBusy" @click="openSavedBatch(item)">打开批次</button>
        </li>
      </ul>
    </section>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="status" role="status">{{ status }}</p>
    <div v-if="result" class="results">
      <div class="actions">
        <button v-if="result.evaluationDigest" type="button" class="primary-button" :disabled="!!pending" @click="saveCurrentBatch">{{ pending === 'save' ? '正在保存…' : result.snapshotId ? '重试数据库写入' : '保存本月评分' }}</button>
        <span v-if="result.snapshotId">已保存批次 {{ result.snapshotId }}</span>
      </div>
      <p v-if="result.verification === 'source_changed_or_unavailable'" role="status">以下为保存时的评分。当前来源已变化或无法核对。</p>
      <p>{{ imputationPolicyText(result.data.imputation_policy) }} 允许补零参与总分：{{ result.allowImputed ? '是' : '否' }}。</p>
      <p v-if="result.data.batch_imputed_dimensions?.length">补零影响的维度：{{ result.data.batch_imputed_dimensions.join('、') }}</p>
      <ul v-if="result.data.limitations?.length"><li v-for="(limitation, index) in result.data.limitations" :key="index">{{ limitationText(limitation) }}</li></ul>
      <details><summary>批次归一化参数</summary><div v-for="key in DIMENSIONS" :key="key"><h4>{{ key }}</h4><div v-for="item in batchMetrics(result.data, key)" :key="item.metric"><p>{{ metricLabel(item.metric) }}（{{ item.unit || '单位不可用' }}）：四分位截断 {{ number(item.parameters?.iqr_lower) }} 至 {{ number(item.parameters?.iqr_upper) }}；参考来源：{{ item.parameters?.reference?.source === 'historical' ? '历史基期' : '本批次' }}；范围 {{ number(item.parameters?.reference?.minimum) }} 至 {{ number(item.parameters?.reference?.maximum) }}。</p></div></div></details>
      <article v-for="project in result.projects" :key="project.id" class="project-result">
        <h3>{{ project.label }}</h3><p>总分：{{ number(project.value.score) }} · {{ project.value.level || '不可用' }}<span v-if="project.value.unavailable_reason">（{{ reasonText(project.value.unavailable_reason) }}）</span></p>
        <HealthRadar :scores="radarScores(project.value)" model-label="五维评估" :period-label="result.data.period" />
        <div v-for="key in DIMENSIONS" :key="key" class="dimension-result">
          <h4>{{ key }} · 维度得分 {{ number(project.value.dimensions?.[key]?.score) }}</h4>
          <ul><li v-for="item in projectMetrics(project.value.dimensions?.[key], result.data, key)" :key="item.metric">{{ metricLabel(item.metric) }}：原值 {{ number(item.normalization?.original) }}，{{ quality(item.normalization?.quality) }}，得分 {{ number(item.normalization?.score) }}<span v-if="item.normalization?.unavailable_reason">（{{ reasonText(item.normalization.unavailable_reason) }}）</span></li></ul>
        </div>
        <CommitActivityEvidence v-if="usesCommitActivity(result.data.metric_selections)" :evidence="result.data.sources[project.id].commit_activity" />
        <PrMergeEvidence v-if="usesPrMergeHistory(result.data.metric_selections)" :evidence="result.data.sources[project.id].pr_merge_history" />
        <ReleaseTimingEvidence v-if="result.data.sources?.[project.id]?.release_timing !== undefined" :evidence="result.data.sources[project.id].release_timing" />
        <IssueMaintenanceEvidence v-if="result.data.sources?.[project.id]?.issue_maintenance !== undefined" :evidence="result.data.sources[project.id].issue_maintenance" :show-cohort="usesIssueCohort(result.data.metric_selections)" />
        <details><summary>来源校验信息</summary><p>仓库：{{ result.data.sources?.[project.id]?.repo }}；运行：{{ result.data.sources?.[project.id]?.source_run_id }}；月份覆盖：{{ result.data.sources?.[project.id]?.period_coverage?.status }}。</p><p v-if="commitTimeBasisLabel(result.data.sources?.[project.id]?.commit_time_basis)">提交时间口径：{{ commitTimeBasisLabel(result.data.sources[project.id].commit_time_basis) }}。</p><p v-if="result.data.sources?.[project.id]?.activity_days_provenance">活跃日期摘要：{{ result.data.sources[project.id].activity_days_sha256 || '不可用' }}；状态：{{ activeDaysProvenanceLabel(result.data.sources[project.id].activity_days_provenance) }}。</p><p class="mono-meta">摘要 SHA-256：{{ result.data.sources?.[project.id]?.summary_sha256 }}<br>指标 SHA-256：{{ result.data.sources?.[project.id]?.metrics_sha256 }}</p><ul><li v-for="(limitation, index) in result.data.sources?.[project.id]?.limitations || []" :key="index">{{ limitation.code }} {{ limitation.resource || '' }}</li></ul></details>
      </article>
    </div>
  </section>
</template>
<script setup>
import { imputationPolicyText } from "../proposalBatch.js";
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue";
import FluentSelect from "./FluentSelect.vue";
import MonthPicker from "./MonthPicker.vue";
import HealthRadar from "./HealthRadar.vue";
import CommitActivityEvidence from "./CommitActivityEvidence.vue";
import PrMergeEvidence from "./PrMergeEvidence.vue";
import ReleaseTimingEvidence from "./ReleaseTimingEvidence.vue";
import IssueMaintenanceEvidence from "./IssueMaintenanceEvidence.vue";
import { fetchProposalBatchSnapshots, getProposalBatchSnapshot, saveProposalBatchSnapshot } from "../api.js";
import {
  isCommitActivityMetric, usesCommitActivity, COMMIT_ACTIVITY_HELP, DIMENSIONS, METRICS, makePayload, validateResponse, commitTimeBasisLabel, activeDaysProvenanceLabel,
  isReleaseTimingMetric, RELEASE_TIMING_HELP, isIssueMaintenanceMetric, ISSUE_MAINTENANCE_HELP,
  isIssueCohortMetric, ISSUE_COHORT_HELP, usesIssueCohort,
  isPrMergeMetric, usesPrMergeHistory, PR_MERGE_HELP,
} from "../proposalBatch.js";
import { runFromAnalysisItem, runIdentity } from "../workspace.js";

const props = defineProps({ workspaceId: { type: String, default: "" }, runs: { type: Array, default: () => [] }, calculateBatch: { type: Function, required: true } });
const dimensionList = [{ key: "DA", label: "开发活跃度" }, { key: "IM", label: "Issue 维护效率" }, { key: "PR", label: "Pull Request 协作" }, { key: "CA", label: "社区活跃度" }, { key: "RM", label: "版本维护" }];
const allowImputedOptions = [{ value: "no", label: "不允许" }, { value: "yes", label: "允许" }];
const metricOptions = METRICS.map(([value, label]) => ({ value, label }));
const directionOptions = [{ value: "higher", label: "数值越高得分越高" }, { value: "lower", label: "数值越低得分越高" }];
let nextMetricId = 0;
function newMetric() { return { id: ++nextMetricId, metric: "", direction: "", history: "", historyId: "" }; }
const form = reactive({ batchId: "", period: "", allowImputed: "yes", selected: [], dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, [newMetric()]])) });
const validRuns = computed(() => props.runs.map(runFromAnalysisItem).filter(Boolean).map(run => ({ key: runIdentity(run), label: `${run.repo} · ${run.schema_version === 2 ? `${run.repository_identity.platform} · ${run.repository_identity.instance_url}` : 'GitHub'} · ${run.source_run_id}` })));
const pending = ref(""), result = ref(null), error = ref(""), status = ref("");
const workspaceReady = computed(() => /^workspace-[a-f0-9]{64}$/.test(props.workspaceId));
const historyMonth = ref(""), savedBatches = ref([]), historyBusy = ref(false), historyMessage = ref("");
let controller = null, generation = 0;
let historyController = null;
function invalidate() { generation++; controller?.abort(); controller = null; pending.value = ""; result.value = null; error.value = ""; status.value = ""; }
function clearHistory() {
  historyController?.abort();
  historyController = null;
  savedBatches.value = [];
  historyBusy.value = false;
  historyMessage.value = "";
}
watch([form, () => props.workspaceId, () => props.runs], invalidate, { deep: true, flush: "sync" });
watch([historyMonth, () => props.workspaceId], clearHistory, { flush: "sync" });
onBeforeUnmount(() => { invalidate(); clearHistory(); });
function addMetric(key) { if (form.dimensions[key].length < METRICS.length) form.dimensions[key].push(newMetric()); }
function removeMetric(key, index) { if (form.dimensions[key].length > 1) form.dimensions[key].splice(index, 1); }
function cancel() { invalidate(); status.value = "已取消。"; }

async function perform(action, execute, failureMessage) {
  if (pending.value) return;
  const ticket = ++generation, abort = new AbortController();
  controller = abort;
  pending.value = action;
  error.value = status.value = "";
  const current = () => ticket === generation && !abort.signal.aborted;
  try { await execute({ signal: abort.signal, current }); }
  catch { if (current()) error.value = failureMessage; }
  finally {
    if (current()) {
      pending.value = "";
      controller = null;
    }
  }
}

function resultFor(response, payload) {
  const data = validateResponse(response, payload);
  return {
    data, payload, allowImputed: payload.allow_imputed,
    projects: payload.projects.map(({ project_id: id }) => {
      const source = data.sources[id];
      const identity = source.repository_identity;
      const label = [source.repo, identity?.platform ?? "GitHub", identity?.instance_url, source.source_run_id].filter(Boolean).join(" · ");
      return { id, label, value: data.projects[id] };
    }),
  };
}

async function calculate() {
  if (pending.value) return;
  let payload;
  try { payload = makePayload({ workspaceId: props.workspaceId, runs: props.runs, selected: form.selected, period: form.period, batchId: form.batchId, allowImputed: form.allowImputed, dimensions: form.dimensions }); }
  catch (err) { error.value = err.message; result.value = null; return; }
  invalidate();
  await perform("calculate", async ({ signal, current }) => {
    const response = await props.calculateBatch(payload, { signal });
    if (!current()) return;
    const evaluationDigest = /^[a-f0-9]{64}$/.test(response.evaluation_sha256) ? response.evaluation_sha256 : "";
    result.value = { ...resultFor(response, payload), evaluationDigest };
  }, "计算失败，请检查所选成果、月份和历史数据后重试。");
}

function showSavedBatch(snapshot, month, expectedId = snapshot?.snapshot_id) {
  if (!/^[0-9a-f]{32}$/.test(expectedId) || snapshot?.snapshot_id !== expectedId
      || snapshot.request?.period !== month || snapshot.request.workspace_id !== props.workspaceId
      || !["verified", "source_changed_or_unavailable"].includes(snapshot.verification)) {
    throw new Error("invalid batch snapshot");
  }
  result.value = { ...resultFor(snapshot.response, snapshot.request), snapshotId: expectedId, verification: snapshot.verification };
}

function saveCurrentBatch() {
  const currentResult = result.value;
  if (!currentResult?.evaluationDigest) return;
  return perform("save", async ({ signal, current }) => {
    const snapshot = await saveProposalBatchSnapshot({
      evaluation: currentResult.payload, evaluation_sha256: currentResult.evaluationDigest,
    }, { signal });
    if (!current()) return;
    const month = currentResult.payload.period;
    showSavedBatch(snapshot, month);
    if (snapshot.mysql_status === "unavailable" || snapshot.mysql_status === "conflict") {
      status.value = "本地评分已保存。数据库副本尚未写入。";
      if (snapshot.verification === "verified") result.value.evaluationDigest = currentResult.evaluationDigest;
    } else if (snapshot.mysql_status === "saved" || snapshot.mysql_status === "unchanged") {
      status.value = "本地评分及数据库副本已保存。";
    } else if (snapshot.verification === "verified") {
      status.value = snapshot.status === "unchanged" ? "此批次已保存。" : "本月评分已保存。";
    }
    historyMonth.value = month;
    clearHistory();
    await loadSavedBatches();
  }, "保存未完成，请重新计算并核对来源后再保存。");
}

async function loadSavedBatches() {
  if (!workspaceReady.value || !historyMonth.value || historyBusy.value) return;
  const abort = new AbortController(), month = historyMonth.value, workspace = props.workspaceId;
  historyController = abort;
  historyBusy.value = true;
  historyMessage.value = "";
  try {
    const listing = await fetchProposalBatchSnapshots(workspace, month, { signal: abort.signal });
    if (historyController !== abort) return;
    savedBatches.value = listing.items.filter(item => item.period === month && item.request?.workspace_id === workspace && /^[0-9a-f]{32}$/.test(item.snapshot_id));
    if (listing.mysql_status === "reader_unconfigured") {
      historyMessage.value = "数据库查询需要只读账号。此处显示本机留存。";
    } else if (listing.mysql_status === "unavailable") {
      historyMessage.value = "数据库查询暂不可用。此处显示本机留存。";
    } else {
      historyMessage.value = listing.truncated || listing.skipped_count ? "部分记录超出查询范围或无法读取。" : savedBatches.value.length ? "" : "这个月份还没有已保存的评分。";
    }
  } catch {
    if (historyController === abort) { savedBatches.value = []; historyMessage.value = "查询失败，请稍后重试。"; }
  } finally {
    if (historyController === abort) { historyBusy.value = false; historyController = null; }
  }
}

function openSavedBatch(item) {
  return perform("open", async ({ signal, current }) => {
    const snapshot = await getProposalBatchSnapshot(props.workspaceId, item.period, item.snapshot_id, { signal });
    if (!current() || historyMonth.value !== item.period) return;
    showSavedBatch(snapshot, item.period, item.snapshot_id);
    status.value = snapshot.mysql_status === "unavailable" ? "已打开本机留存。数据库查询暂不可用。" : "已打开月度评分。";
  }, "无法打开这个批次，请重新查询。");
}
function number(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "不可用";
  const rounded = Number(value.toFixed(3));
  if ([40, 60, 80].some(limit => (value < limit) !== (rounded < limit))) return String(value);
  return rounded === value ? String(value) : `约 ${rounded}`;
}
function reasonText(reason) {
  return ({ imputed_dimensions: "存在补零维度且未允许计入总分", unavailable_dimensions: "部分维度无法评分" })[reason] || "评分条件不足";
}
function limitationText(value) {
  const translations = {
    "Metrics within each dimension have equal weights.": "每个维度内的所选指标等权计算。",
    "Dimension quality prioritizes missing over negative; individual metric qualities are retained.": "同时存在缺失和负值时，维度标记优先显示缺失，具体指标的质量标记仍单独保留。",
    "Inputs, metric choices and historical baseline are caller supplied and not independently verified.": "输入、指标选择和历史基期由使用者提供，尚未独立验证。",
    "Imputed values participate in batch IQR calculations and may affect other projects.": "补零值参与批次四分位计算，可能影响其他项目。",
    "This is an exploratory result; model accuracy has not been established.": "这是探索性结果，模型准确性尚未验证。",
    "Each dimension uses exactly one caller-selected metric; multiple metrics are not implemented.": "每个维度仅使用一个所选指标，尚未实现多指标组合。",
    "Full source coverage does not establish metric suitability or score accuracy.": "来源覆盖完整不代表指标适用或评分准确。",
    "Historical renames across legacy and platform identities cannot be verified from path alone.": "仅凭路径无法核实旧成果与平台身份之间的历史更名。",
    "Release timing describes the releases visible when collected and does not recover releases that were hidden or deleted.": "发布时间只反映采集时可见的发布，无法还原隐藏或已删除的版本。",
    "Issue maintenance metrics use reconciled GitHub lifecycle events visible when collected.": "Issue 历史指标反映采集时可见且通过状态核对的记录。",
    "Rechecks do not guarantee an atomic multi-file or multi-project snapshot.": "重新检查不保证多个文件和项目构成同一时刻的快照。"
  };
  return translations[value] || "还有未识别的限制，请查看原始评分结果。";
}
function metricLabel(key) { return METRICS.find(item => item[0] === key)?.[1] || key || "指标不可用"; }
function batchMetrics(data, key) {
  const selection = data.metric_selections?.[key];
  const parameters = data.batch_parameters?.[key];
  if (Array.isArray(selection?.metrics)) return selection.metrics.map((item, index) => ({ ...item, parameters: parameters?.metrics?.[index] }));
  return [{ metric: selection?.metric, unit: selection?.unit, parameters }];
}
function projectMetrics(dimension, data, key) {
  if (Array.isArray(dimension?.metrics)) return dimension.metrics;
  return [{ metric: data.metric_selections?.[key]?.metric, normalization: { ...dimension?.normalization, quality: dimension?.quality, score: dimension?.score } }];
}
function quality(value) { return ({ observed: "原始值", missing_filled_zero: "缺失补零", negative_filled_zero: "负值补零" })[value] || "未知"; }
function radarScores(project) { return Object.fromEntries(DIMENSIONS.map(key => [key, project.dimensions?.[key]?.score ?? null])); }
</script>
<style scoped>
.proposal { padding: 20px; min-width: 0; }
.proposal h2 { margin: 0; font-size: 18px; color: var(--navy); }
.panel-lead { margin: 6px 0 14px; color: var(--muted); font-size: 13px; line-height: 1.6; }
.proposal p { line-height: 1.6; font-size: 13px; }
.proposal-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr)); gap: 12px; }
.proposal label { display: grid; gap: 5px; min-width: 0; font-size: 12px; color: var(--muted); }
.proposal input:not([type=checkbox]) { width: 100%; min-width: 0; padding: 8px 12px; border: 1px solid var(--line); border-radius: 8px; background: var(--field-bg); color: var(--ink); min-height: 38px; }
.metric-row button:not(.fluent-select):not(.fluent-select-option):not(.month-picker-trigger):not(.month-picker-cell):not(.month-picker-year-btn):not(.month-picker-preset-btn):not(.month-picker-clear-inline):not(.month-picker-clear-btn) { margin-top: 10px; }
.run-list { display: grid; gap: 6px; max-height: 220px; overflow: auto; }
.run-list label { display: flex; align-items: baseline; gap: 8px; color: var(--ink); overflow-wrap: anywhere; }
.actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
.actions span { min-width: 0; overflow-wrap: anywhere; }
.batch-history { margin-top: 18px; padding-top: 14px; border-top: 1px solid var(--line); }
.batch-history .actions { align-items: end; }
.batch-history li { margin: 6px 0; overflow-wrap: anywhere; font-size: 13px; }
.batch-history li button { margin-inline-start: 8px; }
.project-result { margin-top: 18px; padding: 16px; border: 1px solid var(--line); border-radius: 10px; background: var(--surface); overflow-wrap: anywhere; }
.mono-meta { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 11px; color: var(--muted); word-break: break-all; }
</style>
