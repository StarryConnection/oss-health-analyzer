<template>
  <section class="fixed-trend panel" aria-labelledby="fixed-trend-title">
    <p class="section-kicker">FIXED-BASIS TREND</p>
    <h2 id="fixed-trend-title">固定基期趋势分析</h2>
    <p class="panel-lead">冻结历史样本作为统一归一化标尺，按自然月追踪单项目或多项目的健康度走势，并关联同期核心指标变化。</p>
    <form @submit.prevent="calculate">
      <div class="grid">
        <label>模式<FluentSelect v-model="form.mode" :options="modeSelectOptions" aria-label="趋势模式" /></label>
        <label v-if="form.mode === 'single'">资料库运行<FluentSelect v-model="form.selected" :options="runSelectOptions" :disabled="!validRuns.length" placeholder="请选择资料库运行" aria-label="资料库运行" /></label>
        <label class="grid-span-wide">分析月份范围<MonthPicker v-model:start="form.start" v-model:end="form.end" mode="range" placeholder="选择开始至结束月份" aria-label="分析月份范围" /></label>
        <label>基期名称<input v-model="form.baselineId" maxlength="256" required></label>
        <label>基期方式<FluentSelect v-model="form.basisMode" :options="basisModeSelectOptions" aria-label="基期方式" /></label>
        <label v-if="form.basisMode === 'manual'">基期来源说明<input v-model="form.baselineSource" maxlength="256" required></label>
        <label>基期截止月<MonthPicker v-model="form.baselineEnd" mode="single" placeholder="选择基期截止月" aria-label="基期截止月" /></label>
        <label>补零是否参与总分<FluentSelect v-model="form.allowImputed" :options="allowImputedSelectOptions" aria-label="补零是否参与总分" /></label>
        <label>稳定阈值（分/月）<input v-model="form.stable" type="number" min="0" max="100" step="any" required></label>
        <label>快速下降阈值（分/月）<input v-model="form.fast" type="number" min="0" max="100" step="any" required></label>
      </div>
      <fieldset v-if="form.mode === 'compare'"><legend>选择对比项目（{{ form.selectedProjects.length }} / 20，至少选 2 个）</legend>
        <p v-if="!validRuns.length">资料库暂无可选择的运行。</p>
        <div v-else class="run-list"><label v-for="run in validRuns" :key="run.key"><input v-model="form.selectedProjects" type="checkbox" :value="run.key"> {{ run.label }}</label></div>
      </fieldset>
      <fieldset v-if="form.mode === 'monthly'" class="monthly-source-picker"><legend>每月资料库运行</legend>
        <p>选择 2 至 24 个连续月，为每月选择同一仓库的一份运行。至少使用两次独立采集。窗口起点不同的运行，只能使用统计口径一致的指标。</p>
        <div class="grid"><label v-for="period in monthlyPeriods" :key="period">{{ period }} 来源运行<FluentSelect v-model="form.monthlyRuns[period]" :options="runSelectOptions" :disabled="!validRuns.length" placeholder="请选择来源运行" :aria-label="`${period} 来源运行`" /></label></div>
      </fieldset>
      <fieldset v-if="form.basisMode === 'history'"><legend>历史基期资料（1 至 20 份运行）</legend>
        <p>为每份运行选择连续月份，最多 24 个月，且不晚于基期截止月。历史只反映采集时可见记录；缺失和负值会补零。</p>
        <div v-for="(entry, index) in form.historyRuns" :key="entry.id" class="grid history-run-row">
          <label>历史运行 {{ index + 1 }}<FluentSelect v-model="entry.selected" :options="runSelectOptions" :disabled="!validRuns.length" placeholder="请选择历史运行" :aria-label="`历史运行 ${index + 1}`" /></label>
          <label>历史月份范围<MonthPicker v-model:start="entry.start" v-model:end="entry.end" mode="range" clearable placeholder="选择历史起止月" :aria-label="`历史运行 ${index + 1} 月份范围`" /></label>
          <button type="button" class="danger-button compact" :disabled="form.historyRuns.length === 1" @click="form.historyRuns.splice(index, 1)">删除历史运行</button>
        </div>
        <div class="actions">
          <button type="button" class="secondary-button compact" :disabled="form.historyRuns.length >= 20" @click="form.historyRuns.push(newHistoryRun())">添加历史运行</button>
          <button type="button" class="secondary-button compact" :disabled="previewLoading" @click="previewHistory">{{ previewLoading ? '预览中…' : '预览历史基期' }}</button>
        </div>
        <p v-if="previewError" role="alert">{{ previewError }}</p>
        <template v-if="historyBasis">
          <p role="status">已预览 {{ historyBasis.historical_basis.source_count }} 份运行、{{ historyBasis.historical_basis.sample_count }} 个月份样本。截止前已记录 {{ historyBasis.historical_basis.recorded_by_cutoff_count }} 份。</p>
          <details>
            <summary>查看基期参数和补零记录</summary>
            <p>复算 SHA-256 {{ historyBasis.historical_basis.sha256 }}</p>
            <div class="table-wrap" tabindex="0" aria-label="基期指标参数，可横向滚动">
              <table>
                <thead><tr><th>维度与指标</th><th>原值裁剪范围</th><th>参考范围</th><th>缺失补零</th><th>负值补零</th><th>裁剪数</th></tr></thead>
                <tbody v-for="dimension in dimensionList" :key="dimension.key">
                  <tr v-for="item in historyBasis.dimensions[dimension.key]" :key="item.metric">
                    <th scope="row">{{ dimension.key }} · {{ metricLabel(item.metric) }}</th>
                    <td>{{ number(item.iqr_lower) }} 至 {{ number(item.iqr_upper) }}</td>
                    <td>{{ number(item.reference_min) }} 至 {{ number(item.reference_max) }}</td>
                    <td>{{ historyBasis.historical_basis.metric_evidence[item.metric].missing_filled_zero_count }}</td>
                    <td>{{ historyBasis.historical_basis.metric_evidence[item.metric].negative_filled_zero_count }}</td>
                    <td>{{ historyBasis.historical_basis.metric_evidence[item.metric].clipped_count }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </details>
        </template>
      </fieldset>
      <p class="panel-hint">趋势阈值（默认稳定 2 分/月、快速下降 5 分/月）可根据分析需要调整；基期截止月需早于分析开始月，单次最多分析 24 个月。</p>
      <fieldset v-for="dimension in dimensionList" :key="dimension.key"><legend>{{ dimension.key }} · {{ dimension.label }}</legend>
        <fieldset v-for="(entry, index) in form.dimensions[dimension.key]" :key="entry.id"><legend>指标 {{ index + 1 }}</legend>
          <div class="grid">
            <label>指标<FluentSelect v-model="entry.metric" :options="metricSelectOptions" placeholder="请选择指标" :aria-label="`${dimension.key} 指标 ${index + 1}`" /></label>
            <label>方向<FluentSelect v-model="entry.direction" :options="directionSelectOptions" placeholder="请选择方向" :aria-label="`${dimension.key} 方向 ${index + 1}`" /></label>
            <label v-if="form.basisMode === 'manual'">裁剪下界<input v-model="entry.lower" type="number" step="any" required></label>
            <label v-if="form.basisMode === 'manual'">裁剪上界<input v-model="entry.upper" type="number" step="any" required></label>
            <label v-if="form.basisMode === 'manual'">参考下界<input v-model="entry.min" type="number" min="0" step="any" required></label>
            <label v-if="form.basisMode === 'manual'">参考上界<input v-model="entry.max" type="number" min="0" step="any" required></label>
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
      <p v-if="form.basisMode === 'history' && !historyBasis">预览当前历史基期后即可计算趋势。</p>
      <div class="actions"><button type="submit" class="primary-button" :disabled="loading || !validRuns.length || (form.basisMode === 'history' && !historyBasis)">{{ loading ? '计算中…' : '计算固定基期趋势' }}</button><button v-if="loading" type="button" class="secondary-button" @click="cancel">取消</button></div>
    </form>
    <p v-if="!validRuns.length" role="status">资料库暂无可选择的运行。</p>
    <p v-if="status" role="status">{{ status }}</p><p v-if="error" role="alert">{{ error }}</p>
    <section aria-labelledby="trend-history-title">
      <h3 id="trend-history-title">已保存的趋势结果</h3>
      <div class="actions">
        <button type="button" class="secondary-button compact" :disabled="!workspaceValid || historyLoading" @click="loadHistory">{{ historyLoading ? '读取中…' : '刷新历史结果' }}</button>
      </div>
      <label>按快照编号打开<input v-model.trim="snapshotIdInput" maxlength="32" placeholder="32 位小写十六进制编号"></label>
      <div class="actions">
        <button type="button" class="secondary-button compact" :disabled="!workspaceValid || !/^[a-f0-9]{32}$/.test(snapshotIdInput)" @click="openSnapshot(snapshotIdInput)">按编号打开</button>
      </div>
      <p>迁移前请先在目标工作区恢复对应的来源资料。</p>
      <label>选择趋势快照 JSON 文件<input ref="transferInput" type="file" accept=".json,application/json" :disabled="!workspaceValid || transferBusy" @change="selectTransferFile"></label>
      <div class="actions">
        <button type="button" class="secondary-button compact" :disabled="!workspaceValid || !transferFile || transferBusy" @click="importSnapshot">{{ transferBusy ? '处理中…' : '导入趋势快照' }}</button>
      </div>
      <p v-if="transferMessage" role="status">{{ transferMessage }}</p>
      <p v-if="historyMessage" role="status">{{ historyMessage }}</p>
      <ul v-if="history.length"><li v-for="item in history" :key="item.snapshot_id">{{ item.created_at }} · {{ item.mode === 'single' ? '单项目' : '多项目' }} · {{ item.snapshot_id }} <button type="button" class="text-button" @click="openSnapshot(item.snapshot_id)">打开</button></li></ul>
    </section>
    <div v-if="results.length" class="results">
      <p v-if="snapshot" role="status">历史快照 {{ snapshot.snapshot_id }} · {{ snapshot.created_at }}。{{ snapshot.verification === 'verified' ? '本次检查时，当前来源摘要及该请求的重算结果与保存结果一致；基期声明未认证。' : '来源或计算规则已变化，或来源不可用；显示的是原保存结果，不能核验当前来源。' }}</p>
      <p v-else>当前表单计算结果，尚未保存为历史快照。</p>
      <div class="actions">
        <button v-if="!snapshot" type="button" class="primary-button" :disabled="snapshotBusy || !workspaceValid" @click="saveSnapshot">{{ snapshotBusy ? '保存中…' : '保存结果到当前工作区' }}</button>
        <button v-if="snapshot" type="button" class="secondary-button" :disabled="!workspaceValid || transferBusy" @click="downloadSnapshot">备份快照 JSON</button>
      </div>
      <p v-if="snapshotMessage" role="status">{{ snapshotMessage }}</p>
      <p v-if="results.length > 1">各项目使用同一组基期与参数。</p>
      <p>缺失值或月份之间不可比较时折线断开；断点两侧保留数据点。</p>
      <div v-if="results.some(item => item.months.some(row => row.score !== null))" ref="chartRoot" class="chart" role="img" aria-label="各项目固定基期逐月综合分趋势图，缺失及不可比较处断线"></div>
      <p v-else role="status">没有可绘制的综合分；不可用值不按零显示。</p>
      <div class="actions">
        <button type="button" class="secondary-button" :disabled="saving || snapshot?.verification === 'source_changed_or_unavailable'" @click="saveTrend">{{ saving ? '正在保存…' : '保存离线 HTML' }}</button>
      </div>
      <p v-if="snapshot?.verification === 'source_changed_or_unavailable'">当前来源或重算结果无法核验，暂不能导出离线 HTML，以免报告遗漏这一状态。</p>
      <p v-if="saveMessage" role="status">{{ saveMessage }}</p>
      <div v-for="(result, resultIndex) in results" :key="resultIndex">
      <h3 v-if="results.length > 1">{{ projectLabel(resultIndex) }}</h3>
      <p>{{ imputationPolicyText(result.imputation_policy) }}</p>
      <p>基期“{{ result.basis.baseline_id }}”（{{ result.basis.baseline_source }}，截止 {{ result.basis.baseline_end }}），趋势阈值：稳定 ±{{ result.thresholds.stable }}、快速下降 {{ result.thresholds.fast_decline }} 分/月。</p>
      <p v-if="result.historical_basis">历史基期样本：{{ result.historical_basis.source_count }} 份运行、{{ result.historical_basis.sample_count }} 个月份（截止前记录 {{ result.historical_basis.recorded_by_cutoff_count }} 份）。</p>
      <div class="table-wrap" tabindex="0" aria-label="固定基期逐月结果，可横向滚动"><table><thead><tr><th>月份</th><th>综合分</th><th>趋势与变化</th><th>高风险标记</th><th>补零与说明</th></tr></thead>
        <tbody><tr v-for="row in result.months" :key="row.period"><th scope="row">{{ row.period }}</th><td>{{ number(row.score) }}</td><td>{{ trendLabel(row.trend?.trend) }}；变化 {{ number(row.trend?.change) }}<small v-if="row.trend?.reason">{{ reason(row.trend.reason) }}</small></td><td>{{ row.high_risk === null ? '未知' : row.high_risk ? '是' : '否' }}</td><td>{{ row.imputed_dimensions?.length ? row.imputed_dimensions.join('、') + ' 补零' : '正常' }}<small v-if="row.unavailable_reason">{{ reason(row.unavailable_reason) }}</small></td></tr></tbody>
      </table></div>
      <section :aria-labelledby="`observed-changes-title-${resultIndex}`"><h3 :id="`observed-changes-title-${resultIndex}`">同期指标变化</h3>
        <p class="panel-hint">展示连续可比月份间各子指标的实测变动。</p>
        <div v-for="month in describeObservedChanges(result.months, result.basis)" :key="month.period"><h4>{{ month.period }}</h4>
          <p v-if="month.status === 'first'">首月没有前一月可比较。</p>
          <p v-else-if="month.status === 'not_comparable'">与前一月不可比较，不展示指标变化。</p>
          <p v-else-if="month.status === 'empty'">没有可展示的指标。</p>
          <ul v-else><li v-for="item in month.items" :key="item.dimension + ':' + item.metric">{{ item.dimension }} · {{ item.label }}<template v-if="item.reverse">（逆向指标）</template>：<template v-if="item.status === 'unavailable'">原始观测缺失或包含补零，无法比较。</template><template v-else-if="item.status === 'precision_unavailable'">数值超出可比较精度，无法判断变化。</template><template v-else>{{ item.direction }}<template v-if="item.direction !== '无变化'">，幅度 <template v-if="item.amount === null">超出数值显示范围</template><template v-else>约 {{ item.amount }} {{ item.unit }}</template></template>；{{ item.before }} → {{ item.after }} {{ item.unit }}。</template></li></ul>
        </div>
      </section>
      <details><summary>逐月维度及指标明细</summary><div v-for="row in result.months" :key="row.period"><h3>{{ row.period }}</h3><div v-for="key in DIMENSIONS" :key="key"><strong>{{ key }} · 等权得分 {{ number(row.dimensions?.[key]?.score) }}</strong><ul><li v-for="item in row.metrics?.[key] || []" :key="item.metric">{{ metricLabel(item.metric) }}：原值 {{ number(item.normalization?.original) }}，{{ quality(item.normalization?.quality) }}，得分 {{ number(item.normalization?.score) }}</li></ul></div></div></details>
      <h3 v-if="result.source.mode === 'monthly_runs'">逐月运行来源</h3>
      <p v-if="result.source.identity_evidence === 'legacy_path'">这些旧版 GitHub 资料按仓库路径关联。路径相同的资料可能缺少可核对的稳定仓库编号。</p>
      <section class="trend-run-source" v-for="group in result.source.mode === 'monthly_runs' ? result.source.runs : [{ source: result.source }]" :key="group.source.source_run_id">
        <template v-if="group.periods">
          <h4>{{ group.periods.join('、') }} · {{ group.source.source_run_id }}</h4>
          <p>采集窗口从 {{ group.requested_window.start }} 到 {{ group.requested_window.end_exclusive }}，结束时点不计入。</p>
          <p v-if="Object.keys(group.metric_unavailable).length">{{ Object.keys(group.metric_unavailable).join('、') }} 的提交间隔缺少跨月观测，原值为未知。</p>
        </template>
        <CommitActivityEvidence v-if="usesCommitActivity(result.basis.dimensions)" :evidence="group.source.commit_activity" />
        <PrMergeEvidence v-if="usesPrMergeHistory(result.basis.dimensions)" :evidence="group.source.pr_merge_history" />
        <ReleaseTimingEvidence v-if="group.source.release_timing !== undefined" :evidence="group.source.release_timing" />
        <IssueMaintenanceEvidence v-if="group.source.issue_maintenance !== undefined" :evidence="group.source.issue_maintenance" :show-cohort="usesIssueCohort(result.basis.dimensions)" />
        <details><summary>来源与基期校验详情</summary><p>仓库 {{ group.source.repo }}；运行 {{ group.source.source_run_id }}；基期摘要 {{ result.basis_sha256 }}。</p><p v-if="commitTimeBasisLabel(group.source.commit_time_basis)">提交时间口径：{{ commitTimeBasisLabel(group.source.commit_time_basis) }}。</p><p class="mono-meta">摘要 SHA-256：{{ group.source.summary_sha256 }}<br>指标 SHA-256：{{ group.source.metrics_sha256 }}</p><p v-if="group.source.activity_days_provenance">活跃日期摘要：{{ group.source.activity_days_sha256 || '不可用' }}（{{ activeDaysProvenanceLabel(group.source.activity_days_provenance) }}）。</p><pre>{{ JSON.stringify(group.source.period_coverage, null, 2) }}</pre></details>
      </section>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from "vue";
import * as echarts from "echarts";
import { previewFixedTrendHistoryBasis, saveFixedTrendSnapshot, listFixedTrendSnapshots, getFixedTrendSnapshot, downloadFixedTrendSnapshot, importFixedTrendSnapshot } from "../api.js";
import {
  imputationPolicyText, isCommitActivityMetric, usesCommitActivity, COMMIT_ACTIVITY_HELP, DIMENSIONS, METRICS, commitTimeBasisLabel, activeDaysProvenanceLabel, isReleaseTimingMetric,
  RELEASE_TIMING_HELP, isIssueMaintenanceMetric, ISSUE_MAINTENANCE_HELP,
  isIssueCohortMetric, ISSUE_COHORT_HELP, usesIssueCohort,
  isPrMergeMetric, usesPrMergeHistory, PR_MERGE_HELP,
} from "../proposalBatch.js";
import FluentSelect from "./FluentSelect.vue";
import MonthPicker from "./MonthPicker.vue";
import CommitActivityEvidence from "./CommitActivityEvidence.vue";
import PrMergeEvidence from "./PrMergeEvidence.vue";
import ReleaseTimingEvidence from "./ReleaseTimingEvidence.vue";
import IssueMaintenanceEvidence from "./IssueMaintenanceEvidence.vue";
import { runFromAnalysisItem, runIdentity } from "../workspace.js";
import { saveDiagnosticHtmlArtifact } from "../diagnosticReportAction.js";
import { saveDashboardExport } from "../export.js";
import { buildTrendSeries, createFixedTrendHtml, createCompareFixedTrendHtml, compareTrendLabel, describeObservedChanges, makeTrendPayload, validateTrendResponse, makeCompareTrendPayload, validateCompareTrendResponse, makeHistoryBasisPayload, validateHistoryBasis, trendMonths } from "../proposalFixedTrend.js";

const props = defineProps({ theme: { type: String, default: "light" }, workspaceId: { type: String, default: "" }, runs: { type: Array, default: () => [] }, calculateTrend: { type: Function, required: true }, calculateCompare: { type: Function, required: true } });
const dimensionList = [{ key: "DA", label: "开发活跃度" }, { key: "IM", label: "Issue 维护效率" }, { key: "PR", label: "Pull Request 协作" }, { key: "CA", label: "社区活跃度" }, { key: "RM", label: "版本维护" }];
const modeSelectOptions = [{ value: "single", label: "单项目" }, { value: "monthly", label: "单项目按月指定来源" }, { value: "compare", label: "多项目对比" }];
const basisModeSelectOptions = [{ value: "manual", label: "手动填写" }, { value: "history", label: "从资料库历史运行生成" }];
const allowImputedSelectOptions = [{ value: "yes", label: "允许" }, { value: "no", label: "不允许" }];
const metricSelectOptions = METRICS.map(([value, label]) => ({ value, label }));
const directionSelectOptions = [{ value: "higher", label: "数值越高得分越高" }, { value: "lower", label: "数值越低得分越高" }];
let id = 0;
function newMetric() { return { id: ++id, metric: "", direction: "", lower: "", upper: "", min: "", max: "" }; }
function newHistoryRun() { return { id: ++id, selected: "", start: "", end: "" }; }
const form = reactive({ basisMode: "manual", historyRuns: [newHistoryRun()], mode: "single", selected: "", selectedProjects: [], monthlyRuns: {}, start: "", end: "", baselineId: "", baselineSource: "", baselineEnd: "", allowImputed: "yes", stable: "2", fast: "5", dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, [newMetric()]])) });
const monthlyPeriods = computed(() => trendMonths(form.start, form.end));
const validRuns = computed(() => props.runs.map(runFromAnalysisItem).filter(Boolean).map(run => ({ key: runIdentity(run), label: `${run.repo} · ${run.schema_version === 2 ? `${run.repository_identity.platform} · ${run.repository_identity.instance_url}` : 'GitHub'} · ${run.source_run_id}` })));
const runSelectOptions = computed(() => validRuns.value.map(run => ({ value: run.key, label: run.label })));
const historyBasis = ref(null), historyPayload = ref(null), previewLoading = ref(false), previewError = ref("");
let previewGeneration = 0, previewController = null;
function invalidatePreview() { previewGeneration++; previewController?.abort(); previewController = null; previewLoading.value = false; historyBasis.value = null; historyPayload.value = null; previewError.value = ""; }
watch(() => [props.workspaceId, props.runs, form.basisMode, form.baselineId, form.baselineEnd, form.historyRuns, DIMENSIONS.map(key => form.dimensions[key].map(entry => [entry.metric, entry.direction]))], invalidatePreview, { deep: true, flush: "sync" });
async function previewHistory() {
  invalidatePreview();
  let payload;
  try { payload = makeHistoryBasisPayload({ workspaceId: props.workspaceId, runs: props.runs, form }); } catch (failure) { previewError.value = failure.message; return; }
  const ticket = previewGeneration, abort = new AbortController(); previewController = abort; previewLoading.value = true;
  try { const response = await previewFixedTrendHistoryBasis(payload, { signal: abort.signal }); if (ticket !== previewGeneration || abort.signal.aborted) return; historyBasis.value = validateHistoryBasis(response, payload); historyPayload.value = payload; }
  catch { if (ticket === previewGeneration && !abort.signal.aborted) previewError.value = "历史基期预览失败或资料不可用，请检查月份覆盖和指标后重试。"; }
  finally { if (ticket === previewGeneration) { previewLoading.value = false; previewController = null; } }
}
const results = ref([]), loading = ref(false), error = ref(""), status = ref(""), chartRoot = ref(null);
const saving = ref(false), saveMessage = ref("");
const snapshotIdInput = ref("");
const snapshot = ref(null), snapshotBusy = ref(false), snapshotMessage = ref(""), history = ref([]), historyLoading = ref(false), historyMessage = ref("");
const transferFile = ref(null), transferInput = ref(null), transferBusy = ref(false), transferMessage = ref("");
const workspaceValid = computed(() => /^workspace-[a-f0-9]{64}$/.test(props.workspaceId || ""));
let currentPayload = null, historyGeneration = 0, historyController = null;
let generation = 0, controller = null, saveController = null, chart = null, disposed = false;
function invalidate() { saveController?.abort(); saveController = null; saving.value = false; transferBusy.value = false; generation++; controller?.abort(); controller = null; loading.value = false; results.value = []; currentPayload = null; snapshot.value = null; snapshotBusy.value = false; snapshotMessage.value = ""; error.value = ""; status.value = ""; saveMessage.value = ""; if (chart) { chart.dispose(); chart = null; } }
watch([form, () => props.workspaceId, () => props.runs], invalidate, { deep: true, flush: "sync" });
watch(() => props.workspaceId, () => { transferFile.value = null; transferBusy.value = false; transferMessage.value = ""; if (transferInput.value) transferInput.value.value = ""; historyGeneration++; historyController?.abort(); history.value = []; historyMessage.value = ""; historyLoading.value = false; if (workspaceValid.value) void loadHistory(); }, { immediate: true, flush: "sync" });
onBeforeUnmount(() => { invalidatePreview(); disposed = true; historyGeneration++; historyController?.abort(); invalidate(); window.removeEventListener("resize", resizeChart); });
window.addEventListener("resize", resizeChart);
function resizeChart() { chart?.resize(); }
function applyChartTheme() {
  if (!chart) return;
  const isDark = props.theme === "dark";
  const style = getComputedStyle(document.documentElement);
  const ink = style.getPropertyValue("--ink").trim() || (isDark ? "#cfd8e6" : "#243144");
  const muted = style.getPropertyValue("--muted").trim() || (isDark ? "#8d9bb0" : "#5e6d82");
  const line = style.getPropertyValue("--line").trim() || (isDark ? "#323e54" : "#c7d0de");
  const panel = style.getPropertyValue("--panel").trim() || (isDark ? "#1e2636" : "#f7f8fa");
  const shadow = isDark ? "0 10px 28px rgba(0, 0, 0, 0.42)" : "0 8px 24px rgba(24, 33, 52, 0.12)";
  chart.setOption({
    tooltip: {
      backgroundColor: panel,
      borderColor: line,
      borderWidth: 1,
      padding: [10, 14],
      textStyle: { color: ink, fontSize: 12 },
      extraCssText: `border-radius: 10px; box-shadow: ${shadow};`
    },
    legend: { textStyle: { color: ink }, pageTextStyle: { color: ink }, pageIconColor: ink, pageIconInactiveColor: muted },
    xAxis: { axisLabel: { color: muted }, axisLine: { lineStyle: { color: line } } },
    yAxis: { nameTextStyle: { color: ink }, axisLabel: { color: muted }, splitLine: { lineStyle: { color: line } } }
  });
}
watch(() => props.theme, async () => { await nextTick(); if (!disposed) applyChartTheme(); });
function addMetric(key) { if (form.dimensions[key].length < METRICS.length) form.dimensions[key].push(newMetric()); }
function removeMetric(key, index) { if (form.dimensions[key].length > 1) form.dimensions[key].splice(index, 1); }
function cancel() { invalidate(); status.value = "已取消。"; }
async function saveTrend() {
  if (!results.value.length || !workspaceValid.value || saving.value || snapshot.value?.verification === "source_changed_or_unavailable") return;
  const ticket = generation, workspace = props.workspaceId, originalSnapshot = snapshot.value;
  const payload = originalSnapshot ? originalSnapshot.request : currentPayload;
  const originalResults = results.value, abort = new AbortController();
  if (!payload || payload.workspace_id !== workspace) return;
  saveController = abort; saving.value = true; saveMessage.value = "";
  const current = () => !disposed && ticket === generation && workspace === props.workspaceId && !abort.signal.aborted && snapshot.value === originalSnapshot && currentPayload === (originalSnapshot ? null : payload) && results.value === originalResults;
  let savingArtifact = false;
  try {
    let checked;
    if (originalSnapshot) {
      const value = await getFixedTrendSnapshot(workspace, originalSnapshot.snapshot_id, { signal: abort.signal });
      if (!current()) return;
      checked = validatedSnapshot(value, workspace, originalSnapshot.snapshot_id);
      if (value.verification !== "verified" || value.created_at !== originalSnapshot.created_at || !sameRequest(value.request, payload) || !sameRequest(payload, value.request) || !sameRequest(value.response, originalSnapshot.response) || !sameRequest(originalSnapshot.response, value.response)) throw new Error();
    } else {
      const response = await (payload.projects ? props.calculateCompare : props.calculateTrend)(payload, { signal: abort.signal });
      if (!current()) return;
      checked = payload.projects ? validateCompareTrendResponse(response, payload) : [validateTrendResponse(response, payload)];
    }
    if (!sameRequest(checked, originalResults) || !sameRequest(originalResults, checked)) throw new Error();
    if (!current()) return;
    savingArtifact = true;
    const outcome = await saveDiagnosticHtmlArtifact((checked.length === 1 ? createFixedTrendHtml(checked[0]) : createCompareFixedTrendHtml(checked)));
    if (current()) saveMessage.value = outcome.message || ({ saved: "已保存。", downloaded: "已交给浏览器下载，请检查下载结果。", cancelled: "已取消保存。" }[outcome.status] || "保存失败。");
  } catch { if (current()) saveMessage.value = savingArtifact ? "保存失败，请重试。" : "来源资料已变化或无法核对，请重新计算或打开历史结果后重试。"; }
  finally { if (saveController === abort) { saveController = null; saving.value = false; } }
}
async function calculate() {
  invalidate();
  let payload;
  try { payload = (form.mode === "compare" ? makeCompareTrendPayload : makeTrendPayload)({ workspaceId: props.workspaceId, runs: props.runs, form: { ...form, historyBasis: historyBasis.value, historyPayload: historyPayload.value } }); }
  catch (failure) { results.value = []; error.value = failure.message; return; }
  const ticket = generation, abort = new AbortController(); controller = abort; loading.value = true;
  try {
    const response = await (payload.projects ? props.calculateCompare : props.calculateTrend)(payload, { signal: abort.signal });
    if (ticket !== generation || abort.signal.aborted) return;
    results.value = payload.projects ? validateCompareTrendResponse(response, payload) : [validateTrendResponse(response, payload)];
    currentPayload = payload;
    await drawChart(ticket);
  } catch (failure) {
    if (ticket === generation && !abort.signal.aborted) {
      invalidate();
      if (["fixed historical basis changed", "invalid or unavailable fixed historical basis"].includes(failure.message)) {
        invalidatePreview();
        error.value = "历史基期资料已变化或不可用，请重新预览后再计算。";
      } else {
        error.value = form.mode === "monthly"
          ? "趋势计算失败，请检查每月运行、月份覆盖和基期参数。窗口内创建的 Issue 或 PR 的关闭、合并指标要求采集起点一致。"
          : "趋势计算失败，请检查所选运行、月份覆盖和基期参数后重试。";
      }
    }
  }
  finally { if (ticket === generation) { loading.value = false; controller = null; } }
}
async function drawChart(ticket) {
    await nextTick();
    if (ticket !== generation || disposed || !chartRoot.value) return;
    chart = echarts.init(chartRoot.value);
    const colors = ["#4169b1", "#d05b45", "#21865b", "#a35ba2", "#b38217", "#367e90", "#9c5545", "#6860ac", "#7d8e35", "#b94e7c", "#4f83c2", "#d87b29", "#4b9879", "#8f61c5", "#ad9d32", "#439ca6", "#b57667", "#7876bc", "#879d55", "#c5759d"];
    chart.setOption({ tooltip: { trigger: "axis" }, legend: { type: "scroll", bottom: 0 }, grid: { left: 45, right: 20, bottom: 85, top: 35 }, xAxis: { type: "category", data: results.value[0].months.map(row => row.period), axisLabel: { rotate: 35 } }, yAxis: { type: "value", min: 0, max: 100, name: "分" }, series: results.value.flatMap((item, index) => buildTrendSeries(item.months).map(data => ({ name: projectLabel(index), type: "line", connectNulls: false, showSymbol: true, itemStyle: { color: colors[index] }, lineStyle: { color: colors[index] }, data }))) });
    applyChartTheme();
}
async function loadHistory() {
  if (!workspaceValid.value) return;
  const ticket = ++historyGeneration, workspace = props.workspaceId, abort = new AbortController();
  historyController?.abort(); historyController = abort; historyLoading.value = true; historyMessage.value = "";
  try {
    const response = await listFixedTrendSnapshots(workspace, { signal: abort.signal });
    if (ticket !== historyGeneration || abort.signal.aborted) return;
    if (typeof response?.truncated !== "boolean" || !Number.isSafeInteger(response.skipped_count) || response.skipped_count < 0 || !Array.isArray(response?.items) || response.items.some(item => !item || !/^[a-f0-9]{32}$/.test(item.snapshot_id || "") || typeof item.created_at !== "string" || !["single", "compare"].includes(item.mode))) throw new Error();
    history.value = response.items;
    historyMessage.value = response.truncated || response.skipped_count ? `历史列表不完整${response.truncated ? "：记录过多或内容较大，列表已截断" : ""}${response.skipped_count ? `；${response.skipped_count} 条损坏或无效记录已跳过` : ""}。` : history.value.length ? "" : "当前工作区暂无历史结果。";
  } catch { if (ticket === historyGeneration && !abort.signal.aborted) { history.value = []; historyMessage.value = "历史结果读取失败，请重试。"; } }
  finally { if (ticket === historyGeneration) { historyLoading.value = false; historyController = null; } }
}
function validatedSnapshot(value, expectedWorkspace, expectedId = null) {
  if (!value || !/^[a-f0-9]{32}$/.test(value.snapshot_id || "") || (expectedId && value.snapshot_id !== expectedId) || typeof value.created_at !== "string" || !["verified", "source_changed_or_unavailable"].includes(value.verification) || value.request?.workspace_id !== expectedWorkspace) throw new Error();
  const payload = value.request;
  const checked = payload.projects ? validateCompareTrendResponse(value.response, payload) : [validateTrendResponse(value.response, payload)];
  return checked;
}
async function showSnapshot(value, ticket, expectedId = null) {
  const checked = validatedSnapshot(value, props.workspaceId, expectedId);
  if (ticket !== generation) return;
  results.value = checked; currentPayload = null; snapshot.value = value;
  if (chart) { chart.dispose(); chart = null; }
  await drawChart(ticket);
}
function sameRequest(actual, expected) {
  if (actual === expected) return true;
  if (!actual || !expected || typeof actual !== "object" || typeof expected !== "object" || Array.isArray(actual) !== Array.isArray(expected)) return false;
  if (Array.isArray(expected)) return actual.length === expected.length && expected.every((item, index) => sameRequest(actual[index], item));
  return Object.keys(expected).every(key => Object.hasOwn(actual, key) && sameRequest(actual[key], expected[key])) && Object.keys(actual).every(key => Object.hasOwn(expected, key) || actual[key] === null);
}
async function saveSnapshot() {
  if (!currentPayload || !workspaceValid.value || snapshotBusy.value) return;
  const payload = currentPayload, ticket = generation, abort = new AbortController();
  controller = abort; snapshotBusy.value = true; snapshotMessage.value = "";
  try {
    const value = await saveFixedTrendSnapshot(payload, { signal: abort.signal });
    if (ticket !== generation || abort.signal.aborted) return;
    if (!sameRequest(value.request, payload)) throw new Error();
    await showSnapshot(value, ticket);
    if (ticket === generation) { snapshotMessage.value = "已保存并显示服务端重新计算的结果，可能与保存前的结果不同。"; void loadHistory(); }
  } catch { if (ticket === generation && !abort.signal.aborted) snapshotMessage.value = "保存结果失败或响应无法核对，请刷新历史列表确认。"; }
  finally { if (ticket === generation) { snapshotBusy.value = false; controller = null; } }
}
async function openSnapshot(id) {
  if (!workspaceValid.value) return;
  invalidate();
  const ticket = generation, workspace = props.workspaceId, abort = new AbortController(); controller = abort; loading.value = true;
  try {
    const value = await getFixedTrendSnapshot(workspace, id, { signal: abort.signal });
    if (ticket !== generation || abort.signal.aborted) return;
    await showSnapshot(value, ticket, id);
  } catch { if (ticket === generation && !abort.signal.aborted) error.value = "历史结果读取失败或内容无法核对。"; }
  finally { if (ticket === generation) { loading.value = false; controller = null; } }
}
function selectTransferFile(event) {
  transferFile.value = event.target.files?.[0] || null;
  transferMessage.value = "";
}
async function importSnapshot() {
  const file = transferFile.value;
  if (!file || !workspaceValid.value || transferBusy.value) return;
  if (file.size > 16 * 1024 * 1024) { transferMessage.value = "文件超过 16 MiB，请选择较小的快照文件。"; return; }
  invalidate();
  const ticket = generation, workspace = props.workspaceId, abort = new AbortController();
  controller = abort; transferBusy.value = true; transferMessage.value = "";
  try {
    const value = await importFixedTrendSnapshot(workspace, file, { signal: abort.signal });
    if (ticket !== generation || abort.signal.aborted) return;
    if (!["imported", "unchanged"].includes(value?.import_status)) throw new Error();
    await showSnapshot(value, ticket);
    if (ticket === generation) {
      transferMessage.value = value.import_status === "imported" ? "快照已导入并打开。" : "该快照已存在，已打开原结果。";
      transferFile.value = null; if (transferInput.value) transferInput.value.value = "";
      void loadHistory();
    }
  } catch (failure) {
    if (ticket === generation && !abort.signal.aborted) transferMessage.value = ({
      "invalid trend snapshot file": "快照文件无效，请检查文件后重试。",
      "snapshot source is missing or different": "来源资料缺失或不一致，请先恢复对应的来源资料。",
      "snapshot ID already exists with different content": "快照编号已存在，但内容不同，无法导入。"
    })[failure.message] || "导入失败或结果无法核对，请检查工作区及权限后刷新历史列表。";
  } finally { if (ticket === generation) { transferBusy.value = false; controller = null; } }
}
async function downloadSnapshot() {
  if (!snapshot.value || !workspaceValid.value || transferBusy.value) return;
  const ticket = generation, workspace = props.workspaceId, id = snapshot.value.snapshot_id, abort = new AbortController();
  controller = abort; transferBusy.value = true; snapshotMessage.value = "";
  try {
    const blob = await downloadFixedTrendSnapshot(workspace, id, { signal: abort.signal });
    const bridge = window.pywebview ? window.pywebview.api || {} : undefined;
    const content = bridge ? await blob.text() : blob;
    if (ticket !== generation || abort.signal.aborted) return;
    const result = await saveDashboardExport({
      format: "json", filename: `project-health-trend-${id}.json`, mimeType: "application/json", content,
    }, { bridge });
    if (ticket === generation) snapshotMessage.value = result.message;
  } catch { if (ticket === generation && !abort.signal.aborted) snapshotMessage.value = "备份失败，请检查工作区及权限后重试。"; }
  finally { if (ticket === generation) { transferBusy.value = false; controller = null; } }
}
function projectLabel(index) {
  if (results.value[index]?.source?.mode === "monthly_runs") return results.value[index].source.repo;
  if (snapshot.value) return compareTrendLabel(index, `${results.value[index]?.source?.repo || "运行身份不可用"} · ${results.value[index]?.source?.source_run_id || ""}`);
  const key = form.mode === "compare" ? form.selectedProjects[index] : form.selected;
  return compareTrendLabel(index, validRuns.value.find(run => run.key === key)?.label || "运行身份不可用");
}
function number(value) { if (typeof value !== "number" || !Number.isFinite(value)) return "不可用"; const rounded = Number(value.toFixed(3)); if ([40, 60, 80].some(limit => (value < limit) !== (rounded < limit))) return String(value); return rounded === value ? String(value) : `约 ${rounded}`; }
function metricLabel(key) { return METRICS.find(item => item[0] === key)?.[1] || key || "指标不可用"; }
function trendLabel(value) { return ({ up: "上升", stable: "稳定", slow_decline: "缓慢下降", fast_decline: "快速下降", unknown: "未知" })[value] || "未知"; }
function reason(value) { return ({ missing_score: "前月或本月得分不可用", not_comparable: "月份不连续或不可比较", quality_changed: "指标质量发生变化，无法比较", imputed_dimensions: "存在补零维度且未允许计入总分", unavailable_dimensions: "部分维度不可评分", unavailable_metrics: "部分指标不可评分", equal_reference_bounds: "参考上下界相等" })[value] || "原因不可用"; }
function quality(value) { return ({ observed: "原始值", missing_filled_zero: "缺失补零", negative_filled_zero: "负值补零" })[value] || "未知"; }
</script>

<style scoped>
.fixed-trend { padding: 20px; min-width: 0; }
.fixed-trend h2 { margin: 0; font-size: 18px; color: var(--navy); }
.panel-lead { margin: 6px 0 14px; color: var(--muted); font-size: 13px; line-height: 1.6; }
.panel-hint { color: var(--muted); font-size: 12px; line-height: 1.55; margin: 8px 0; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 11px; }
p { line-height: 1.6; overflow-wrap: anywhere; font-size: 13px; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr)); gap: 12px; }
.grid-span-wide { grid-column: span 2; }
@media (max-width: 720px) { .grid-span-wide { grid-column: span 1; } }
.history-run-row { align-items: end; margin-bottom: 10px; }
label { display: grid; gap: 5px; min-width: 0; font-size: 12px; color: var(--muted); }
input:not([type=checkbox]) { width: 100%; min-width: 0; padding: 8px 12px; border: 1px solid var(--line); border-radius: 8px; background: var(--field-bg); color: var(--ink); min-height: 38px; }
.run-list { display: grid; gap: 6px; max-height: 220px; overflow: auto; }
.run-list label { display: flex; align-items: baseline; gap: 8px; color: var(--ink); overflow-wrap: anywhere; }
.actions { display: flex; flex-wrap: wrap; gap: 10px; margin: 12px 0; }
.chart { width: 100%; height: 320px; }
.table-wrap { overflow: auto; max-width: 100%; margin: 12px 0; }
table { border-collapse: collapse; width: 100%; min-width: 720px; text-align: left; font-size: 13px; }
th, td { padding: 9px 10px; border-bottom: 1px solid var(--line); vertical-align: top; }
small { display: block; color: var(--muted); }
.mono-meta { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 11px; color: var(--muted); word-break: break-all; }
</style>
