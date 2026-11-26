<template>
  <section class="health-radar panel" aria-label="综合健康度雷达图">
    <h2>综合健康度雷达图</h2>
    <p>{{ modelLabel }} · {{ periodLabel }}</p>
    <div v-if="complete" ref="chartRoot" class="radar-canvas" role="img" :aria-label="chartLabel"></div>
    <p v-else class="radar-empty">五维评分不完整，暂不绘制雷达图。</p>
    <dl class="radar-values">
      <div v-for="item in values" :key="item.key">
        <dt>{{ item.key }} · {{ item.label }}</dt><dd>{{ displayScore(item.value) }}</dd>
      </div>
    </dl>
  </section>
</template>

<script setup>
import * as echarts from "echarts";
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

// 仅接收同一模型、同一时段的五维 0–100 分值，不从旧三分项推导。
const props = defineProps({
  scores: { type: Object, default: null },
  modelLabel: { type: String, required: true },
  periodLabel: { type: String, required: true }
});
const dimensions = [
  { key: "DA", label: "开发活跃度" },
  { key: "IM", label: "Issue 维护效率" },
  { key: "PR", label: "Pull Request 协作" },
  { key: "CA", label: "社区活跃度" },
  { key: "RM", label: "版本维护" }
];
const values = computed(() => dimensions.map((dimension) => {
  const value = props.scores?.[dimension.key];
  return { ...dimension, value: typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 100 ? value : null };
}));
const complete = computed(() => values.value.every((item) => item.value !== null));
const chartLabel = computed(() => values.value.map((item) => `${item.label} ${item.value} 分`).join("，"));
function displayScore(value) {
  if (value === null) return "不可用";
  const rounded = Number(value.toFixed(3));
  return rounded === value ? String(value) : `约 ${rounded}`;
}
const chartRoot = ref(null);
let chart = null;
let disposed = false;

function renderChart() {
  nextTick(() => {
    if (disposed) return;
    if (!complete.value || !chartRoot.value) {
      if (chart) chart.dispose();
      chart = null;
      return;
    }
    if (!chart) chart = echarts.init(chartRoot.value);
    const isDark = typeof document !== "undefined" && document.documentElement.dataset.theme === "dark";
    const style = typeof document !== "undefined" ? getComputedStyle(document.documentElement) : null;
    const ink = style?.getPropertyValue("--ink").trim() || (isDark ? "#cfd8e6" : "#243144");
    const muted = style?.getPropertyValue("--muted").trim() || (isDark ? "#8d9bb0" : "#5e6d82");
    const line = style?.getPropertyValue("--line").trim() || (isDark ? "#323e54" : "#c7d0de");
    const panel = style?.getPropertyValue("--panel").trim() || (isDark ? "#1e2636" : "#f7f8fa");
    chart.setOption({
      tooltip: {
        trigger: "item",
        backgroundColor: panel,
        borderColor: line,
        borderWidth: 1,
        padding: [10, 14],
        textStyle: { color: ink, fontSize: 12 }
      },
      radar: { indicator: dimensions.map((item) => ({ name: item.key, max: 100 })), radius: "60%", axisName: { color: muted } },
      series: [{ type: "radar", data: [{ value: values.value.map((item) => item.value), name: props.modelLabel }] }]
    }, true);
    chart.resize();
  });
}
function resizeChart() {
  if (chart) chart.resize();
}
watch(() => [values.value, props.modelLabel], renderChart, { deep: true });
onMounted(() => {
  renderChart();
  window.addEventListener("resize", resizeChart);
});
onBeforeUnmount(() => {
  disposed = true;
  window.removeEventListener("resize", resizeChart);
  if (chart) chart.dispose();
});
</script>

<style scoped>
.health-radar { padding: 20px; }
.health-radar h2 { margin: 0; }
.health-radar p { color: var(--text-muted, #64748b); }
.radar-canvas { width: 100%; height: 320px; }
.radar-empty { padding: 24px 0; }
.radar-values { display: flex; flex-wrap: wrap; gap: 12px 24px; margin: 0; }
.radar-values div { display: flex; gap: 8px; }
.radar-values dd { margin: 0; font-weight: 600; }
</style>
