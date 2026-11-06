<template>
  <section class="proposal panel" aria-labelledby="proposal-title">
    <h2 id="proposal-title">五维探索批次</h2>
    <p>单月探索结果，评分准确性尚未验证。每个维度选择一个已有指标；多指标尚未实现。默认允许补零参与总分，也可选择不允许。补零可能影响其他项目，逆向指标补零可能得到高分。</p>
    <p>少于 5 个项目时，须为每个维度提供明确历史基期。历史数据由您提供，系统不验证其真实性或适用性；计数指标须使用裁剪并经 log1p 转换后的值，其他指标使用裁剪后的原单位值。</p>
    <form @submit.prevent="calculate">
      <div class="proposal-grid">
        <label>批次名称<input v-model="form.batchId" maxlength="128" required></label>
        <label>共同月份<input v-model="form.period" type="month" required></label>
        <label>补零是否参与总分<select v-model="form.allowImputed" required><option value="" disabled>请选择</option><option value="no">不允许</option><option value="yes">允许</option></select></label>
      </div>
      <fieldset><legend>选择资料库运行（{{ form.selected.length }} / 50）</legend>
        <p v-if="!validRuns.length">资料库暂无可选择的运行。</p>
        <div v-else class="run-list"><label v-for="run in validRuns" :key="run.key"><input v-model="form.selected" type="checkbox" :value="run.key"> {{ run.label }}</label></div>
      </fieldset>
      <fieldset v-for="dimension in dimensionList" :key="dimension.key">
        <legend>{{ dimension.key }} · {{ dimension.label }}</legend>
        <div class="proposal-grid">
          <label>指标<select v-model="form.dimensions[dimension.key].metric" required><option value="" disabled>请选择</option><option v-for="metric in METRICS" :key="metric[0]" :value="metric[0]">{{ metric[1] }}</option></select></label>
          <label>方向<select v-model="form.dimensions[dimension.key].direction" required><option value="" disabled>请选择</option><option value="higher">数值越高得分越高</option><option value="lower">数值越低得分越高</option></select></label>
          <label>历史基期名称<input v-model="form.dimensions[dimension.key].historyId" maxlength="128" :required="form.selected.length > 0 && form.selected.length < 5"></label>
          <label>历史值（逗号或空格分隔）<input v-model="form.dimensions[dimension.key].history" :required="form.selected.length > 0 && form.selected.length < 5"></label>
        </div>
      </fieldset>
      <div class="actions"><button type="submit" :disabled="loading || !validRuns.length">{{ loading ? "计算中…" : "计算探索批次" }}</button><button v-if="loading" type="button" @click="cancel">取消</button></div>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="status" role="status">{{ status }}</p>
    <div v-if="result" class="results">
      <p>补零影响批次四分位数及其他项目的归一化；逆向指标补零可能得到高分。允许补零参与总分：{{ result.allowImputed ? '是' : '否' }}。</p>
      <p v-if="result.data.batch_imputed_dimensions?.length">补零影响的维度：{{ result.data.batch_imputed_dimensions.join('、') }}</p>
      <ul v-if="result.data.limitations?.length"><li v-for="(limitation, index) in result.data.limitations" :key="index">{{ limitationText(limitation) }}</li></ul>
      <details><summary>批次归一化和基期</summary><div v-for="key in DIMENSIONS" :key="key"><h4>{{ key }} · {{ result.data.metric_selections?.[key]?.metric }}（{{ result.data.metric_selections?.[key]?.unit }}）</h4><p>四分位截断：{{ number(result.data.batch_parameters?.[key]?.iqr_lower) }} 至 {{ number(result.data.batch_parameters?.[key]?.iqr_upper) }}；参考来源：{{ result.data.batch_parameters?.[key]?.reference?.source === 'historical' ? '调用者历史基期（未验证）' : '本批次' }}；范围 {{ number(result.data.batch_parameters?.[key]?.reference?.minimum) }} 至 {{ number(result.data.batch_parameters?.[key]?.reference?.maximum) }}。</p></div></details>
      <article v-for="project in result.projects" :key="project.id" class="project-result">
        <h3>{{ project.label }}</h3><p>总分：{{ number(project.value.score) }} · {{ project.value.level || '不可用' }}<span v-if="project.value.unavailable_reason">（{{ reasonText(project.value.unavailable_reason) }}）</span></p>
        <HealthRadar :scores="radarScores(project.value)" model-label="探索模型" :period-label="result.data.period" />
        <ul><li v-for="key in DIMENSIONS" :key="key">{{ key }}：原值 {{ number(project.value.dimensions?.[key]?.normalization?.original) }}，质量 {{ quality(project.value.dimensions?.[key]?.quality) }}，得分 {{ number(project.value.dimensions?.[key]?.score) }}</li></ul>
        <details><summary>来源证据</summary><p>仓库：{{ result.data.sources?.[project.id]?.repo }}；运行：{{ result.data.sources?.[project.id]?.source_run_id }}；月份覆盖：{{ result.data.sources?.[project.id]?.period_coverage?.status }}。</p><p>完整覆盖仅表示所选来源证据满足检查，不代表评分准确。</p><p>摘要 SHA-256：{{ result.data.sources?.[project.id]?.summary_sha256 }}；指标 SHA-256：{{ result.data.sources?.[project.id]?.metrics_sha256 }}</p><ul><li v-for="(limitation, index) in result.data.sources?.[project.id]?.limitations || []" :key="index">{{ limitation.code }} {{ limitation.resource || '' }}</li></ul></details>
      </article>
    </div>
  </section>
</template>
<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue";
import HealthRadar from "./HealthRadar.vue";
import { DIMENSIONS, METRICS, makePayload, validateResponse } from "../proposalBatch.js";
import { runFromAnalysisItem, runIdentity } from "../workspace.js";

const props = defineProps({ workspaceId: { type: String, default: "" }, runs: { type: Array, default: () => [] }, calculateBatch: { type: Function, required: true } });
const dimensionList = [{ key: "DA", label: "开发活跃度" }, { key: "IM", label: "Issue 维护效率" }, { key: "PR", label: "Pull Request 协作" }, { key: "CA", label: "社区活跃度" }, { key: "RM", label: "版本维护" }];
const form = reactive({ batchId: "", period: "", allowImputed: "yes", selected: [], dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, { metric: "", direction: "", history: "", historyId: "" }])) });
const validRuns = computed(() => props.runs.map(runFromAnalysisItem).filter(Boolean).map(run => ({ key: runIdentity(run), label: `${run.repo} · ${run.schema_version === 2 ? `${run.repository_identity.platform} · ${run.repository_identity.instance_url}` : 'GitHub（旧成果）'} · ${run.source_run_id}` })));
const loading = ref(false), result = ref(null), error = ref(""), status = ref("");
let controller = null, generation = 0;
function invalidate() { generation++; controller?.abort(); controller = null; loading.value = false; result.value = null; error.value = ""; status.value = ""; }
watch([form, () => props.workspaceId, () => props.runs], invalidate, { deep: true, flush: "sync" });
onBeforeUnmount(invalidate);
function cancel() { invalidate(); status.value = "已取消。"; }
async function calculate() {
  let payload;
  try { payload = makePayload({ workspaceId: props.workspaceId, runs: props.runs, selected: form.selected, period: form.period, batchId: form.batchId, allowImputed: form.allowImputed, dimensions: form.dimensions }); }
  catch (err) { error.value = err.message; result.value = null; return; }
  invalidate();
  const ticket = generation, abort = new AbortController(); controller = abort; loading.value = true;
  try {
    const response = await props.calculateBatch(payload, { signal: abort.signal });
    if (ticket !== generation || abort.signal.aborted) return;
    const data = validateResponse(response, payload);
    result.value = { data, allowImputed: payload.allow_imputed, projects: payload.projects.map((project, index) => ({ id: project.project_id, label: validRuns.value.find(run => run.key === form.selected[index])?.label || project.project_id, value: data.projects[project.project_id] })) };
  } catch (err) { if (ticket === generation && !abort.signal.aborted) error.value = "计算失败，请检查所选成果、月份和历史数据后重试。"; }
  finally { if (ticket === generation) { loading.value = false; controller = null; } }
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
    "Inputs, metric choices and historical baseline are caller supplied and not independently verified.": "输入、指标选择和历史基期由使用者提供，尚未独立验证。",
    "Imputed values participate in batch IQR calculations and may affect other projects.": "补零值参与批次四分位计算，可能影响其他项目。",
    "This is an exploratory result; model accuracy has not been established.": "这是探索性结果，模型准确性尚未验证。",
    "Each dimension uses exactly one caller-selected metric; multiple metrics are not implemented.": "每个维度仅使用一个所选指标，尚未实现多指标组合。",
    "Full source coverage does not establish metric suitability or score accuracy.": "来源覆盖完整不代表指标适用或评分准确。",
    "Historical renames across legacy and platform identities cannot be verified from path alone.": "仅凭路径无法核实旧成果与平台身份之间的历史更名。",
    "Rechecks do not guarantee an atomic multi-file or multi-project snapshot.": "重新检查不保证多个文件和项目构成同一时刻的快照。"
  };
  return translations[value] || "还有未识别的限制，请查看原始评分结果。";
}
function quality(value) { return ({ observed: "原始值", missing_filled_zero: "缺失补零", negative_filled_zero: "负值补零" })[value] || "未知"; }
function radarScores(project) { return Object.fromEntries(DIMENSIONS.map(key => [key, project.dimensions?.[key]?.score ?? null])); }
</script>
<style scoped>
.proposal { padding: 20px; min-width: 0; }
.proposal p { line-height: 1.6; }
.proposal-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr)); gap: 12px; }
.proposal label { display: grid; gap: 5px; min-width: 0; }
.proposal input:not([type=checkbox]), .proposal select { width: 100%; min-width: 0; padding: 7px; }
.proposal fieldset { margin: 16px 0; min-width: 0; }
.run-list { display: grid; gap: 8px; max-height: 240px; overflow: auto; }
.run-list label { display: flex; align-items: baseline; overflow-wrap: anywhere; }
.actions { display: flex; flex-wrap: wrap; gap: 10px; }
.project-result { margin-top: 20px; padding: 16px; border: 1px solid #d7e1ec; border-radius: 12px; overflow-wrap: anywhere; }
</style>
