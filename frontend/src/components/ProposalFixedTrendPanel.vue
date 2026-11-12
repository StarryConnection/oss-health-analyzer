<template>
  <section class="fixed-trend panel" aria-labelledby="fixed-trend-title">
    <h2 id="fixed-trend-title">固定历史基期趋势探索</h2>
    <p>同一项目逐月使用相同基期参数。基期名称、来源和截止月由使用者声明，尚未认证；结果与阈值仅供探索，评分准确性和原因均未验证。</p>
    <p>每个维度的指标等权。指标不可评分会使该维度不可用；缺失不等同于健康，补零可能影响结果，逆向指标补零可能得到高分。</p>
    <p>日均提交次数由当月提交数除以该 UTC 自然月天数得到；同时选择提交数与日均提交次数会重复计权。</p>
    <form @submit.prevent="calculate">
      <div class="grid">
        <label>资料库运行<select v-model="form.selected" required><option value="" disabled>请选择</option><option v-for="run in validRuns" :key="run.key" :value="run.key">{{ run.label }}</option></select></label>
        <label>开始月份<input v-model="form.start" type="month" required></label>
        <label>结束月份<input v-model="form.end" type="month" required></label>
        <label>基期名称<input v-model="form.baselineId" maxlength="256" required></label>
        <label>基期来源（声明，未认证）<input v-model="form.baselineSource" maxlength="256" required></label>
        <label>基期截止月<input v-model="form.baselineEnd" type="month" required></label>
        <label>补零是否参与总分<select v-model="form.allowImputed"><option value="yes">允许</option><option value="no">不允许</option></select></label>
        <label>稳定阈值（分/月）<input v-model="form.stable" type="number" min="0" max="100" step="any" required></label>
        <label>快速下降阈值（分/月）<input v-model="form.fast" type="number" min="0" max="100" step="any" required></label>
      </div>
      <p>阈值 2 和 5 是可调整的探索示例，没有实测依据，不代表已验证的预警标准。基期截止月必须早于开始月；范围最多 24 个月。</p>
      <p>各指标裁剪界限使用原值；计数类指标的参考上下界使用裁剪后 ln(1+x) 的量纲，其余指标使用裁剪后的原单位。参考上下界相等时不能计算分数。</p>
      <fieldset v-for="dimension in dimensionList" :key="dimension.key"><legend>{{ dimension.key }} · {{ dimension.label }}</legend>
        <fieldset v-for="(entry, index) in form.dimensions[dimension.key]" :key="entry.id"><legend>指标 {{ index + 1 }}</legend>
          <div class="grid">
            <label>指标<select v-model="entry.metric" required><option value="" disabled>请选择</option><option v-for="metric in METRICS" :key="metric[0]" :value="metric[0]">{{ metric[1] }}</option></select></label>
            <label>方向<select v-model="entry.direction" required><option value="" disabled>请选择</option><option value="higher">数值越高得分越高</option><option value="lower">数值越低得分越高</option></select></label>
            <label>裁剪下界<input v-model="entry.lower" type="number" step="any" required></label>
            <label>裁剪上界<input v-model="entry.upper" type="number" step="any" required></label>
            <label>参考下界<input v-model="entry.min" type="number" min="0" step="any" required></label>
            <label>参考上界<input v-model="entry.max" type="number" min="0" step="any" required></label>
          </div>
          <button type="button" :disabled="form.dimensions[dimension.key].length === 1" :aria-label="`删除 ${dimension.key} 的指标 ${index + 1}`" @click="removeMetric(dimension.key, index)">删除指标</button>
        </fieldset>
        <button type="button" :disabled="form.dimensions[dimension.key].length >= METRICS.length" :aria-label="`为 ${dimension.key} 添加指标`" @click="addMetric(dimension.key)">添加指标</button>
      </fieldset>
      <div class="actions"><button type="submit" :disabled="loading || !validRuns.length">{{ loading ? '计算中…' : '计算固定基期趋势' }}</button><button v-if="loading" type="button" @click="cancel">取消</button></div>
    </form>
    <p v-if="!validRuns.length" role="status">资料库暂无可选择的运行。</p>
    <p v-if="status" role="status">{{ status }}</p><p v-if="error" role="alert">{{ error }}</p>
    <div v-if="result" class="results">
      <button type="button" :disabled="saving" @click="saveTrend">{{ saving ? '正在保存…' : '保存离线 HTML' }}</button>
      <p v-if="saveMessage" role="status">{{ saveMessage }}</p>
      <p>探索性趋势；阈值稳定 {{ result.thresholds.stable }}、快速下降 {{ result.thresholds.fast_decline }} 分/月，未经实测校准。基期“{{ result.basis.baseline_id }}”，来源“{{ result.basis.baseline_source }}”，截止 {{ result.basis.baseline_end }}：均为使用者声明，尚未认证。</p>
      <p>缺失值或月份之间不可比较时折线断开；断点两侧的可用月份仍保留数据点，详细状态见下表。</p>
      <div v-if="result.months.some(row => row.score !== null)" ref="chartRoot" class="chart" role="img" aria-label="固定基期逐月综合分趋势图；缺失值及不可比较月份之间断线，数据点和详细数值见下表"></div>
      <p v-else role="status">没有可绘制的综合分；不可用值不按零显示。</p>
      <div class="table-wrap" tabindex="0" aria-label="固定基期逐月结果，可横向滚动"><table><thead><tr><th>月份</th><th>综合分</th><th>变化与可比性说明</th><th>高风险标记</th><th>缺失与补零</th></tr></thead>
        <tbody><tr v-for="row in result.months" :key="row.period"><th scope="row">{{ row.period }}</th><td>{{ number(row.score) }}</td><td>{{ trendLabel(row.trend?.trend) }}；变化 {{ number(row.trend?.change) }}<small v-if="row.trend?.reason">{{ reason(row.trend.reason) }}</small></td><td>{{ row.high_risk === null ? '未知' : row.high_risk ? '是' : '否' }}</td><td>{{ row.imputed_dimensions?.length ? row.imputed_dimensions.join('、') + ' 补零' : '未标记补零' }}<small v-if="row.unavailable_reason">{{ reason(row.unavailable_reason) }}</small></td></tr></tbody>
      </table></div>
      <section aria-labelledby="observed-changes-title"><h3 id="observed-changes-title">同期可观察指标变化</h3>
        <p>只比较连续且可比较月份中前后均为原始观测的指标。这里展示原始数值变化，不表示评分变化的原因，也不推断因果；逆向指标的数值方向与得分方向可能相反。</p>
        <div v-for="month in observedChanges" :key="month.period"><h4>{{ month.period }}</h4>
          <p v-if="month.status === 'first'">首月没有前一月可比较。</p>
          <p v-else-if="month.status === 'not_comparable'">与前一月不可比较，不展示指标变化。</p>
          <p v-else-if="month.status === 'empty'">没有可展示的指标。</p>
          <ul v-else><li v-for="item in month.items" :key="item.dimension + ':' + item.metric">{{ item.dimension }} · {{ item.label }}<template v-if="item.reverse">（逆向指标）</template>：<template v-if="item.status === 'unavailable'">原始观测缺失或包含补零，无法比较。</template><template v-else-if="item.status === 'precision_unavailable'">数值超出可比较精度，无法判断变化。</template><template v-else>{{ item.direction }}<template v-if="item.direction !== '无变化'">，幅度 <template v-if="item.amount === null">超出数值显示范围</template><template v-else>约 {{ item.amount }} {{ item.unit }}</template></template>；{{ item.before }} → {{ item.after }} {{ item.unit }}。</template></li></ul>
        </div>
      </section>
      <details><summary>逐月维度及指标明细</summary><div v-for="row in result.months" :key="row.period"><h3>{{ row.period }}</h3><div v-for="key in DIMENSIONS" :key="key"><strong>{{ key }} · 等权得分 {{ number(row.dimensions?.[key]?.score) }}</strong><ul><li v-for="item in row.metrics?.[key] || []" :key="item.metric">{{ metricLabel(item.metric) }}：原值 {{ number(item.normalization?.original) }}，{{ quality(item.normalization?.quality) }}，得分 {{ number(item.normalization?.score) }}</li></ul></div></div></details>
      <details><summary>来源与基期证据（声明不等于认证）</summary><p>仓库 {{ result.source.repo }}；运行 {{ result.source.source_run_id }}；基期摘要 {{ result.basis_sha256 }}。</p><p v-if="commitTimeBasisLabel(result.source.commit_time_basis)">提交时间口径：{{ commitTimeBasisLabel(result.source.commit_time_basis) }}。历史基期提交时间口径未知，尚未核验，不能认定与当前成果一致。</p><p>摘要 SHA-256：{{ result.source.summary_sha256 }}；指标 SHA-256：{{ result.source.metrics_sha256 }}。</p><p>API 要求所选月份的来源覆盖满足条件；覆盖不证明指标适用或评分准确。</p><pre>{{ JSON.stringify(result.source.period_coverage, null, 2) }}</pre></details>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from "vue";
import * as echarts from "echarts";
import { DIMENSIONS, METRICS, commitTimeBasisLabel } from "../proposalBatch.js";
import { runFromAnalysisItem, runIdentity } from "../workspace.js";
import { saveDiagnosticHtmlArtifact } from "../diagnosticReportAction.js";
import { buildTrendSeries, createFixedTrendHtml, describeObservedChanges, makeTrendPayload, validateTrendResponse } from "../proposalFixedTrend.js";

const props = defineProps({ workspaceId: { type: String, default: "" }, runs: { type: Array, default: () => [] }, calculateTrend: { type: Function, required: true } });
const dimensionList = [{ key: "DA", label: "开发活跃度" }, { key: "IM", label: "Issue 维护效率" }, { key: "PR", label: "Pull Request 协作" }, { key: "CA", label: "社区活跃度" }, { key: "RM", label: "版本维护" }];
let id = 0;
function newMetric() { return { id: ++id, metric: "", direction: "", lower: "", upper: "", min: "", max: "" }; }
const form = reactive({ selected: "", start: "", end: "", baselineId: "", baselineSource: "", baselineEnd: "", allowImputed: "yes", stable: "2", fast: "5", dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, [newMetric()]])) });
const validRuns = computed(() => props.runs.map(runFromAnalysisItem).filter(Boolean).map(run => ({ key: runIdentity(run), label: `${run.repo} · ${run.schema_version === 2 ? `${run.repository_identity.platform} · ${run.repository_identity.instance_url}` : 'GitHub（旧成果）'} · ${run.source_run_id}` })));
const result = ref(null), loading = ref(false), error = ref(""), status = ref(""), chartRoot = ref(null);
const saving = ref(false), saveMessage = ref("");
const observedChanges = computed(() => result.value ? describeObservedChanges(result.value.months, result.value.basis) : []);
let generation = 0, controller = null, chart = null, disposed = false;
function invalidate() { generation++; controller?.abort(); controller = null; loading.value = false; result.value = null; error.value = ""; status.value = ""; saveMessage.value = ""; if (chart) { chart.dispose(); chart = null; } }
watch([form, () => props.workspaceId, () => props.runs], invalidate, { deep: true, flush: "sync" });
onBeforeUnmount(() => { disposed = true; invalidate(); window.removeEventListener("resize", resizeChart); });
window.addEventListener("resize", resizeChart);
function resizeChart() { chart?.resize(); }
function addMetric(key) { if (form.dimensions[key].length < METRICS.length) form.dimensions[key].push(newMetric()); }
function removeMetric(key, index) { if (form.dimensions[key].length > 1) form.dimensions[key].splice(index, 1); }
function cancel() { invalidate(); status.value = "已取消。"; }
async function saveTrend() {
  if (!result.value || saving.value) return;
  const ticket = generation;
  saving.value = true;
  try {
    const outcome = await saveDiagnosticHtmlArtifact(createFixedTrendHtml(result.value));
    if (ticket === generation) saveMessage.value = outcome.message || ({ saved: "已保存。", downloaded: "已交给浏览器下载，请检查下载结果。", cancelled: "已取消保存。" }[outcome.status] || "保存失败。");
  } catch { if (ticket === generation) saveMessage.value = "保存失败，请重试。"; }
  finally { saving.value = false; }
}
async function calculate() {
  let payload;
  try { payload = makeTrendPayload({ workspaceId: props.workspaceId, runs: props.runs, form }); }
  catch (failure) { result.value = null; error.value = failure.message; return; }
  invalidate();
  const ticket = generation, abort = new AbortController(); controller = abort; loading.value = true;
  try {
    const response = await props.calculateTrend(payload, { signal: abort.signal });
    if (ticket !== generation || abort.signal.aborted) return;
    result.value = validateTrendResponse(response, payload);
    await nextTick();
    if (ticket !== generation || disposed || !chartRoot.value) return;
    chart = echarts.init(chartRoot.value);
    chart.setOption({ tooltip: { trigger: "axis" }, grid: { left: 45, right: 20, bottom: 55, top: 20 }, xAxis: { type: "category", data: result.value.months.map(row => row.period), axisLabel: { rotate: 35 } }, yAxis: { type: "value", min: 0, max: 100 }, series: buildTrendSeries(result.value.months).map(data => ({ type: "line", connectNulls: false, showSymbol: true, itemStyle: { color: "#4169b1" }, lineStyle: { color: "#4169b1" }, data })) });
  } catch (failure) { if (ticket === generation && !abort.signal.aborted) error.value = "趋势计算失败，请检查所选运行、月份覆盖和基期参数后重试。"; }
  finally { if (ticket === generation) { loading.value = false; controller = null; } }
}
function number(value) { if (typeof value !== "number" || !Number.isFinite(value)) return "不可用"; const rounded = Number(value.toFixed(3)); if ([40, 60, 80].some(limit => (value < limit) !== (rounded < limit))) return String(value); return rounded === value ? String(value) : `约 ${rounded}`; }
function metricLabel(key) { return METRICS.find(item => item[0] === key)?.[1] || key || "指标不可用"; }
function trendLabel(value) { return ({ up: "上升", stable: "稳定", slow_decline: "缓慢下降", fast_decline: "快速下降", unknown: "未知" })[value] || "未知"; }
function reason(value) { return ({ missing_score: "前月或本月得分不可用", not_comparable: "月份不连续或不可比较", quality_changed: "指标质量发生变化，无法比较", imputed_dimensions: "存在补零维度且未允许计入总分", unavailable_dimensions: "部分维度不可评分", unavailable_metrics: "部分指标不可评分", equal_reference_bounds: "参考上下界相等" })[value] || "原因不可用"; }
function quality(value) { return ({ observed: "原始值", missing_filled_zero: "缺失补零", negative_filled_zero: "负值补零" })[value] || "未知"; }
</script>

<style scoped>
.fixed-trend { padding: 20px; min-width: 0; }
p { line-height: 1.6; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr)); gap: 12px; }
label { display: grid; gap: 5px; min-width: 0; }
input, select { width: 100%; min-width: 0; padding: 7px; }
fieldset { margin: 16px 0; min-width: 0; }
.actions { display: flex; flex-wrap: wrap; gap: 10px; }
.chart { width: 100%; height: 320px; }
.table-wrap { overflow: auto; max-width: 100%; }
table { border-collapse: collapse; width: 100%; min-width: 720px; text-align: left; }
th, td { padding: 8px; border-bottom: 1px solid var(--line, #dbe1e8); vertical-align: top; }
small { display: block; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
