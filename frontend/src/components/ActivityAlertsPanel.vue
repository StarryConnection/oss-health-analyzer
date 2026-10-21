<template>
  <section class="activity-alerts panel" aria-labelledby="activity-alerts-title">
    <header><h2 id="activity-alerts-title">活动下降诊断</h2><strong class="unvalidated">未验证 · activity-alert-v1</strong></header>
    <p>{{ ACTIVITY_LIMITATION }}</p>
    <p>只使用可靠的 Commit 与月活人数；缺失、来源不足、断月或口径变化均不能当作零值或健康。此前三月中位数至少为 5 次 Commit / 3 人才判断。</p>
    <p>两项均低于基期 70% 时关注；均低于 50% 连续两月为持续下降；均恢复到 80% 连续两月才恢复。事件开始后冻结基期，不用低位滚动基期伪造恢复。</p>
    <p v-if="loading" role="status">正在读取当前运行的规则证据…</p>
    <p v-else-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!snapshot" role="status">请先读取当前运行的有效成果；没有诊断不表示没有风险。</p>
    <template v-else>
      <p v-if="!snapshot.repository_identity">旧版 GitHub v1 仅附路径与运行身份，没有完整远程 ID / v2 作者身份审计。本诊断按冻结的旧版来源规则解释，不替代真人参考或平台校准。</p>
      <p v-if="!snapshot.periods.length" role="status">当前范围没有月份；不补零，也不推断健康。</p>
      <div class="actions">
        <button type="button" :disabled="!canSave" @click="save('csv')">导出活动诊断 CSV</button>
        <button type="button" :disabled="!canSave" @click="save('html')">导出活动诊断 HTML</button>
        <span role="status">{{ saveMessage }}</span>
      </div>
      <p v-if="snapshot.periods.length">表格可横向滚动。比值是相对冻结事件基期的显示近似值（无事件时相对滚动基期），规则采用精确比较；事件状态保留至恢复或证据失效，不表示每月新增事件。</p>
      <div v-if="snapshot.periods.length" class="table-wrap" tabindex="0" aria-label="活动诊断逐月证据，可横向滚动">
        <table><thead><tr><th>月份</th><th>规则状态（非健康等级）</th><th>观测 Commit / 人数</th><th>比值（1 = 100%）</th><th>滚动历史基期</th><th>冻结事件基期</th><th>连续严重 / 恢复月数</th></tr></thead>
          <tbody><tr v-for="row in snapshot.periods" :key="row.period">
            <th scope="row">{{ row.period }}</th>
            <td><strong :class="row.status">{{ activityStatus(row.status) }}</strong><small>{{ activityReason(row.reason) }}</small></td>
            <td>{{ raw(row.values.commit_count) }} / {{ raw(row.values.active_contributor_count) }}</td>
            <td>{{ raw(row.ratios?.commit_count) }} / {{ raw(row.ratios?.active_contributor_count) }}<small v-if="row.ratio_status === 'display_overflow_exact_comparison_used'">比例显示溢出；后端仍使用精确比较</small></td>
            <td>{{ basisText(row.history_basis) }}</td><td>{{ basisText(row.event_anchor) }}<small v-if="row.event_start">事件始于 {{ row.event_start }}</small></td>
            <td>{{ row.severe_streak }} / {{ row.recovery_streak }}</td>
          </tr></tbody>
        </table>
      </div>
      <details><summary>冻结证据、身份与参数（与导出相同，不是来源认证）</summary><pre>{{ JSON.stringify(snapshot, null, 2) }}</pre></details>
    </template>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, shallowRef, watch } from "vue";
import { fetchActivityAlerts } from "../api.js";
import { ACTIVITY_LIMITATION, activityStatus, activityReason, freezeActivitySnapshot, generateActivityExport } from "../activityAlerts.js";
import { saveDashboardExport } from "../export.js";
const props = defineProps({ run: { type: Object, default: null }, allowed: Boolean,
  scopeKey: { type: String, default: "" }, startPeriod: { type: String, default: "" }, endPeriod: { type: String, default: "" } });
const snapshot = shallowRef(null), loading = ref(false), error = ref(""), saving = ref(false), saveMessage = ref("");
let generation = 0, controller = null;
const canSave = computed(() => props.allowed && !loading.value && !saving.value && Boolean(snapshot.value?.periods.length));
watch(() => [props.run, props.scopeKey, props.startPeriod, props.endPeriod, props.allowed], async () => {
  const current = ++generation;
  controller?.abort(); snapshot.value = null; error.value = ""; saveMessage.value = ""; loading.value = false;
  if (!props.allowed || !props.run) return;
  const run = JSON.parse(JSON.stringify(props.run)), query = { startPeriod: props.startPeriod, endPeriod: props.endPeriod };
  controller = new AbortController(); loading.value = true;
  try {
    const document = await fetchActivityAlerts(run, { ...query, signal: controller.signal });
    if (current === generation) snapshot.value = freezeActivitySnapshot(document, run, query);
  } catch (failure) {
    if (current === generation) error.value = failure.status === 501
      ? "当前后端不支持活动诊断（仅 files；不会回退读取默认数据）。"
      : "活动诊断不可用：" + (failure.message || "证据读取失败；不推断健康。");
  } finally { if (current === generation) loading.value = false; }
}, { immediate: true });
onBeforeUnmount(() => { generation++; controller?.abort(); });
function raw(value) { return value === null || value === undefined ? "不可用" : String(value); }
function basisText(value) {
  return value ? value.periods.join("、") + "；中位数 " + raw(value.medians.commit_count) + " / " + raw(value.medians.active_contributor_count) : "无可用基期";
}
async function save(format) {
  if (!canSave.value) return;
  const current = generation;
  saving.value = true; saveMessage.value = "正在保存…";
  try {
    const result = await saveDashboardExport(generateActivityExport(format, snapshot.value));
    if (current === generation) saveMessage.value = result.message || ({ saved: "已保存。", cancelled: "已取消。", downloaded: "已交给浏览器下载。" }[result.status] || "保存失败。");
  } catch (failure) { if (current === generation) saveMessage.value = failure.message || "导出失败。"; }
  finally { saving.value = false; }
}
</script>

<style scoped>
.activity-alerts { padding: 18px; color: var(--muted); font-size: 12px; line-height: 1.6; min-width: 0; }
header, .actions { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
h2 { margin: 0; color: var(--navy); font-size: 16px; }
.unvalidated, .watch { color: #945000; }
.sustained_decline { color: #af2539; }
.recovered { color: var(--blue); }
:global(:root[data-theme="dark"] .activity-alerts .unvalidated), :global(:root[data-theme="dark"] .activity-alerts .watch) { color: var(--amber); }
:global(:root[data-theme="dark"] .activity-alerts .sustained_decline) { color: var(--red); }
.no_signal, .unknown { color: var(--muted); }
.table-wrap { overflow: auto; margin-top: 12px; max-height: 440px; }
table { border-collapse: collapse; width: 100%; min-width: 1040px; text-align: left; }
th, td { padding: 9px; border-bottom: 1px solid var(--line, #dbe1e8); vertical-align: top; overflow-wrap: anywhere; }
small { display: block; font-weight: normal; }
summary, button { cursor: pointer; }
button { padding: 7px 10px; }
button:disabled { cursor: not-allowed; opacity: .5; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; max-height: 360px; overflow: auto; font-size: 11px; }
</style>
