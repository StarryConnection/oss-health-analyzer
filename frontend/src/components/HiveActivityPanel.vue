<template>
  <section class="hive-activity-section section-block" aria-labelledby="hive-activity-title">
    <div class="section-title-row">
      <div>
        <p class="section-kicker">HIVE V2 MONTHLY ACTIVITY</p>
        <h2 id="hive-activity-title">Hive v2 月度活动</h2>
        <p class="hive-activity-intro">按实验和仓库查询 Hive v2 月度指标，可选一个仓库进行对比。</p>
      </div>
      <span class="provisional-tag">只读查询 · 不计算健康度</span>
    </div>

    <div v-if="!isQueryableV2" class="state-card panel empty-state hive-activity-unavailable" role="status">
      <span class="state-icon">i</span>
      <div>
        <strong>{{ unavailableTitle }}</strong>
        <p>{{ unavailableMessage }}</p>
      </div>
    </div>

    <template v-else>
      <form class="hive-activity-controls panel" @submit.prevent="loadMonthlyMetrics">
        <div class="hive-activity-control-grid">
          <label class="field">
            <span>实验</span>
            <FluentSelect
              :model-value="selectedExperimentId"
              :options="experimentOptions"
              :disabled="!experimentOptions.length"
              placeholder="暂无实验"
              aria-label="Hive v2 实验"
              @update:model-value="selectExperiment"
            />
          </label>

          <label class="field">
            <span>主仓库</span>
            <FluentSelect
              v-model="selectedRepo"
              :options="repoOptions"
              :disabled="!repoOptions.length"
              placeholder="暂无仓库"
              aria-label="主仓库"
            />
          </label>

          <label class="field">
            <span>对比仓库（可选）</span>
            <FluentSelect
              v-model="comparisonRepo"
              :options="comparisonOptions"
              :disabled="!repoOptions.length"
              placeholder="不比较"
              aria-label="对比仓库，可选"
            />
          </label>

          <fieldset class="hive-activity-range">
            <legend>月份范围</legend>
            <MonthPicker
              v-model:start="startPeriod"
              v-model:end="endPeriod"
              mode="range"
              clearable
              :min="monthBounds.start"
              :max="monthBounds.end"
              :disabled="!selectedExperimentId"
              placeholder="选择月份范围"
              aria-label="月份范围"
            />
          </fieldset>

          <button class="primary-button hive-activity-query" type="submit" :disabled="!canQuery || loading">
            {{ loading ? "查询中…" : "查询月度活动" }}
          </button>
        </div>
        <p v-if="rangeError" class="hive-activity-range-error" role="alert">{{ rangeError }}</p>
        <p class="hive-source-note">月份按闭区间查询；数据仅来自本地 Hive v2 查询接口。</p>
      </form>

      <div v-if="loading" class="state-card panel" role="status" aria-live="polite">
        <span class="spinner"></span>
        正在读取 Hive v2 月度指标…
      </div>

      <div v-else-if="error" class="state-card panel error-state" role="alert">
        <span class="state-icon">!</span>
        <div>
          <strong>月度活动查询失败</strong>
          <p>{{ error }}</p>
        </div>
        <button class="secondary-button" type="button" @click="loadMonthlyMetrics">重试</button>
      </div>

      <template v-else-if="monthlyResult">
        <div class="hive-activity-result-meta" aria-live="polite">
          <span>实验 <strong>{{ monthlyResult.experiment_id || selectedExperimentId }}</strong></span>
          <span>运行批次 <strong>{{ monthlyResult.attempt_id || report.attempt_id }}</strong></span>
          <span>{{ startPeriod }} 至 {{ endPeriod }}</span>
          <span>{{ monthlyRows.length }} 条月度记录</span>
        </div>

        <section class="hive-activity-summary" aria-label="所选范围活动指标汇总">
          <article v-for="metric in summaryMetrics" :key="metric.key" class="hive-activity-metric panel">
            <span>{{ metric.label }}</span>
            <div class="hive-activity-metric-values">
              <div>
                <small>{{ selectedRepo }}</small>
                <strong>{{ formatCount(metric.primary) }}</strong>
              </div>
              <div v-if="comparisonRepo">
                <small>{{ comparisonRepo }}</small>
                <strong>{{ formatCount(metric.comparison) }}</strong>
              </div>
            </div>
          </article>
        </section>

        <div class="hive-activity-charts">
          <ChartPanel
            title="活动趋势"
            :subtitle="'Commit、Issue/PR 新增与 Release；' + repoLineHint"
            :option="activityChartOption"
            :empty="activityChartEmpty"
            height="300px"
          />
          <ChartPanel
            title="协作与 PR 合并率"
            :subtitle="'贡献者、PR 关闭/合并数与合并率；' + repoLineHint"
            :option="collaborationChartOption"
            :empty="collaborationChartEmpty"
            height="300px"
          />
          <ChartPanel
            title="响应时长趋势"
            :subtitle="'Issue 关闭与 PR 合并中位天数；' + repoLineHint"
            :option="responseChartOption"
            :empty="responseChartEmpty"
            height="300px"
          />
        </div>

        <section class="table-panel panel hive-activity-table-panel" aria-labelledby="hive-activity-table-title">
          <div class="table-heading">
            <div>
              <p class="section-kicker">MONTHLY DETAILS</p>
              <h3 id="hive-activity-table-title">月度指标明细</h3>
              <p class="hive-activity-table-note">包含月度指标的全部 13 个字段；数值缺失显示为“—”。</p>
            </div>
            <span class="table-count">{{ monthlyRows.length }} 行</span>
          </div>
          <div class="table-wrap hive-activity-table-wrap">
            <table class="hive-activity-table">
              <caption class="hive-activity-visually-hidden">Hive v2 月度指标及其 13 个指标字段</caption>
              <thead>
                <tr>
                  <th>仓库</th>
                  <th>源运行 ID</th>
                  <th>月份</th>
                  <th>周期开始</th>
                  <th>周期结束</th>
                  <th v-for="metric in metricFields" :key="metric.key">{{ metric.label }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in monthlyRows" :key="row.repo + row.source_run_id + row.period">
                  <td>{{ row.repo }}</td>
                  <td>{{ row.source_run_id }}</td>
                  <td class="period-cell">{{ row.period }}</td>
                  <td>{{ formatDate(row.period_start) }}</td>
                  <td>{{ formatDate(row.period_end) }}</td>
                  <td v-for="metric in metricFields" :key="metric.key">{{ formatMetric(row[metric.key], metric.type) }}</td>
                </tr>
                <tr v-if="!monthlyRows.length">
                  <td :colspan="5 + metricFields.length" class="table-empty">所选月份范围没有月度记录。</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </template>
    </template>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { fetchHiveMonthlyMetrics } from "../api.js";
import ChartPanel from "./ChartPanel.vue";
import FluentSelect from "./FluentSelect.vue";
import MonthPicker from "./MonthPicker.vue";

const props = defineProps({
  report: { type: Object, default: null },
  theme: { type: String, default: "light" }
});

const selectedExperimentId = ref("");
const selectedRepo = ref("");
const comparisonRepo = ref("");
const startPeriod = ref("");
const endPeriod = ref("");
const monthlyResult = ref(null);
const loading = ref(false);
const error = ref("");
let requestSerial = 0;

const isSuccessfulV2 = computed(() =>
  props.report?.version === "v2" && props.report?.schema_version === 2 && props.report?.status === "success"
);
const isQueryableV2 = computed(() =>
  isSuccessfulV2.value &&
  props.report?.comparison?.mismatch_count === 0 &&
  props.report?.comparison?.source_hashes_unchanged === true
);
const unavailableTitle = computed(() => {
  if (!isSuccessfulV2.value) {
    return "需要成功的 Hive v2 报告";
  }
  return "该 Hive v2 报告不可用于在线查询";
});
const unavailableMessage = computed(() => {
  if (!isSuccessfulV2.value) {
    return "请在上方选择一份成功的 Hive v2 报告后查询月度活动。";
  }
  if (props.report?.comparison?.mismatch_count !== 0) {
    return "报告存在指标差异，在线查询已禁用。请选择差异数为 0 的成功报告。";
  }
  return "报告未确认源文件哈希保持不变，在线查询已禁用。请选择通过源文件完整性校验的报告。";
});
const reportIdentity = computed(() => [
  props.report?.version,
  props.report?.schema_version,
  props.report?.status,
  props.report?.report_id,
  props.report?.attempt_id
].join("/"));
const chartPalette = computed(() => props.theme === "dark" ? {
  primary: "#6ea3f0",
  teal: "#45c4b4",
  blue: "#4ea8f5",
  slate: "#8d9bb0",
  amber: "#df9f46",
  axis: "#8d9bb0",
  line: "#36445d",
  split: "#283347",
  tooltip: "rgba(26, 34, 48, 0.97)",
  tooltipText: "#dce3ee",
  tooltipShadow: "0 10px 28px rgba(0, 0, 0, 0.42)",
  legend: "#b7c3d6",
  colors: ["#6ea3f0", "#45c4b4", "#8d9bb0", "#df9f46"]
} : {
  primary: "#2b57a7",
  teal: "#177b72",
  blue: "#3468c4",
  slate: "#5e6d82",
  amber: "#a86416",
  axis: "#5e6d82",
  line: "#c7d0de",
  split: "#e3e8f0",
  tooltip: "rgba(247, 248, 250, 0.97)",
  tooltipText: "#243144",
  tooltipShadow: "0 8px 24px rgba(24, 33, 52, 0.12)",
  legend: "#435166",
  colors: ["#2b57a7", "#177b72", "#5e6d82", "#a86416"]
});
const experimentOptions = computed(() =>
  (props.report?.experiment_ids || []).map((experimentId) => ({
    value: experimentId,
    label: experimentId
  }))
);
const selectedExperimentSummary = computed(() =>
  (props.report?.experiment_summaries || []).find(
    (item) => item.experiment_id === selectedExperimentId.value
  ) || null
);
const repoOptions = computed(() => {
  const repos = (props.report?.repository_summaries || [])
    .filter((item) => item.experiment_id === selectedExperimentId.value)
    .map((item) => item.repo);
  return [...new Set(repos)].map((repo) => ({ value: repo, label: repo }));
});
const comparisonOptions = computed(() => [
  { value: "", label: "不比较" },
  ...repoOptions.value.filter((item) => item.value !== selectedRepo.value)
]);
const monthBounds = computed(() => {
  const window = selectedExperimentSummary.value?.window || {};
  return {
    start: dateToMonth(window.since),
    end: dateToMonth(window.until)
  };
});
const rangeError = computed(() => {
  if (!startPeriod.value || !endPeriod.value) {
    return "请选择开始和结束月份。";
  }
  if (startPeriod.value > endPeriod.value) {
    return "开始月份不能晚于结束月份。";
  }
  if (
    monthBounds.value.start && monthBounds.value.end &&
    (startPeriod.value < monthBounds.value.start || endPeriod.value > monthBounds.value.end)
  ) {
    return "月份范围必须位于当前实验窗口内。";
  }
  return "";
});
const canQuery = computed(() =>
  isQueryableV2.value &&
  Boolean(props.report?.report_id && selectedExperimentId.value && selectedRepo.value) &&
  repoOptions.value.some((item) => item.value === selectedRepo.value) &&
  (!comparisonRepo.value || (
    comparisonRepo.value !== selectedRepo.value &&
    repoOptions.value.some((item) => item.value === comparisonRepo.value)
  )) &&
  /^\d{4}-(0[1-9]|1[0-2])$/.test(startPeriod.value) &&
  /^\d{4}-(0[1-9]|1[0-2])$/.test(endPeriod.value) &&
  !rangeError.value
);
const monthlyRows = computed(() => {
  const rows = [];
  for (const series of monthlyResult.value?.series || []) {
    for (const item of series.items || []) {
      const repo = item.repo || series.repo;
      if (repo !== selectedRepo.value && repo !== comparisonRepo.value) {
        continue;
      }
      if (item.period < startPeriod.value || item.period > endPeriod.value) {
        continue;
      }
      rows.push({
        ...item,
        repo,
        source_run_id: item.source_run_id || series.source_run_id
      });
    }
  }
  return rows.sort((left, right) => left.period.localeCompare(right.period) || left.repo.localeCompare(right.repo));
});
const chartPeriods = computed(() => periodsBetween(startPeriod.value, endPeriod.value));
const chartRunGroups = computed(() => {
  const groups = new Map();
  for (const row of monthlyRows.value) {
    const key = JSON.stringify([row.repo, row.source_run_id || ""]);
    if (!groups.has(key)) {
      groups.set(key, {
        repo: row.repo,
        sourceRunId: row.source_run_id || "",
        items: new Map()
      });
    }
    groups.get(key).items.set(row.period, row);
  }
  const values = [...groups.values()];
  const runCountByRepo = new Map();
  for (const group of values) {
    runCountByRepo.set(group.repo, (runCountByRepo.get(group.repo) || 0) + 1);
  }
  return values.map((group) => ({
    ...group,
    label: runCountByRepo.get(group.repo) > 1 && group.sourceRunId
      ? group.repo + " · " + group.sourceRunId
      : group.repo
  }));
});
const metricFields = [
  { key: "commit_count", label: "Commit", type: "count" },
  { key: "issue_opened_count", label: "Issue 新增", type: "count" },
  { key: "issue_closed_count", label: "Issue 关闭", type: "count" },
  { key: "pr_opened_count", label: "PR 新增", type: "count" },
  { key: "pr_closed_count", label: "PR 关闭", type: "count" },
  { key: "pr_merged_count", label: "PR 合并", type: "count" },
  { key: "pr_merge_rate", label: "PR 合并率", type: "rate" },
  { key: "active_contributor_count", label: "活跃贡献者", type: "count" },
  { key: "release_count", label: "Release", type: "count" },
  { key: "issue_closed_duration_sample_count", label: "Issue 关闭时长样本", type: "count" },
  { key: "issue_closed_median_days", label: "Issue 关闭中位天数", type: "days" },
  { key: "pr_merged_duration_sample_count", label: "PR 合并时长样本", type: "count" },
  { key: "pr_merged_median_days", label: "PR 合并中位天数", type: "days" }
];
const activityChartFields = [
  { key: "commit_count", label: "Commit", color: "primary" },
  { key: "issue_opened_count", label: "Issue 新增", color: "teal" },
  { key: "pr_opened_count", label: "PR 新增", color: "slate" },
  { key: "release_count", label: "Release", color: "amber" }
];
const collaborationChartFields = [
  { key: "active_contributor_count", label: "活跃贡献者", color: "primary", axis: 0 },
  { key: "pr_closed_count", label: "PR 关闭", color: "slate", axis: 0 },
  { key: "pr_merged_count", label: "PR 合并", color: "teal", axis: 0 },
  { key: "pr_merge_rate", label: "PR 合并率", color: "amber", axis: 1, scale: 100, type: "rate" }
];
const responseChartFields = [
  { key: "issue_closed_median_days", label: "Issue 关闭中位天数", color: "blue", type: "days" },
  { key: "pr_merged_median_days", label: "PR 合并中位天数", color: "amber", type: "days" }
];
const repoLineHint = computed(() => comparisonRepo.value
  ? "实线为主仓库，虚线为对比仓库"
  : "当前主仓库"
);
const activityChartOption = computed(() => monthlyChartOption(activityChartFields));
const collaborationChartOption = computed(() => monthlyChartOption(collaborationChartFields, [
  {
    type: "value",
    name: "数量",
    min: 0,
    nameTextStyle: { color: chartPalette.value.axis },
    axisLabel: { color: chartPalette.value.axis },
    splitLine: { lineStyle: { color: chartPalette.value.split } }
  },
  {
    type: "value",
    name: "合并率",
    min: 0,
    max: 100,
    nameTextStyle: { color: chartPalette.value.axis },
    axisLabel: { color: chartPalette.value.axis, formatter: "{value}%" },
    splitLine: { show: false }
  }
]));
const responseChartOption = computed(() => monthlyChartOption(responseChartFields));
const activityChartEmpty = computed(() => !hasChartValue(activityChartFields));
const collaborationChartEmpty = computed(() => !hasChartValue(collaborationChartFields));
const responseChartEmpty = computed(() => !hasChartValue(responseChartFields));
const summaryMetrics = computed(() => [
  { key: "commit_count", label: "Commit 总数" },
  { key: "issue_opened_count", label: "Issue 新增" },
  { key: "pr_opened_count", label: "PR 新增" },
  { key: "pr_merged_count", label: "PR 合并" },
  { key: "release_count", label: "Release 总数" }
].map((metric) => ({
  ...metric,
  primary: totalForRepo(selectedRepo.value, metric.key),
  comparison: comparisonRepo.value ? totalForRepo(comparisonRepo.value, metric.key) : null
})));

watch(
  () => [reportIdentity.value, selectedExperimentId.value, selectedRepo.value, comparisonRepo.value, startPeriod.value, endPeriod.value],
  () => {
    requestSerial += 1;
    monthlyResult.value = null;
    error.value = "";
    loading.value = false;
  },
  { flush: "sync" }
);

watch(selectedRepo, (repo) => {
  if (comparisonRepo.value === repo) {
    comparisonRepo.value = "";
  }
}, { flush: "sync" });

watch(() => props.report, (report) => {
  requestSerial += 1;
  monthlyResult.value = null;
  error.value = "";
  loading.value = false;
  selectedExperimentId.value = isSuccessfulV2.value ? experimentOptions.value[0]?.value || "" : "";
  resetExperimentFilters();
}, { immediate: true, flush: "sync" });

function dateToMonth(value) {
  const match = String(value || "").match(/^(\d{4}-\d{2})-\d{2}$/);
  return match?.[1] || "";
}

function periodsBetween(start, end) {
  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(start) || !/^\d{4}-(0[1-9]|1[0-2])$/.test(end) || start > end) {
    return [];
  }
  const [startYear, startMonth] = start.split("-").map(Number);
  const [endYear, endMonth] = end.split("-").map(Number);
  const first = startYear * 12 + startMonth - 1;
  const last = endYear * 12 + endMonth - 1;
  return Array.from({ length: last - first + 1 }, (_, offset) => {
    const index = first + offset;
    return String(Math.floor(index / 12)).padStart(4, "0") + "-" + String(index % 12 + 1).padStart(2, "0");
  });
}

function hasChartValue(fields) {
  return monthlyRows.value.some((row) => fields.some(({ key }) => {
    const value = row[key];
    return value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value));
  }));
}

function monthlyChartOption(fields, yAxis = {}) {
  const palette = chartPalette.value;
  const tooltipTypes = new Map();
  const series = chartRunGroups.value.flatMap((group) => fields.map((field) => {
    const name = group.label + " · " + field.label;
    const isComparison = Boolean(comparisonRepo.value) && group.repo === comparisonRepo.value;
    tooltipTypes.set(name, field.type || "count");
    const color = palette[field.color];
    return {
      name,
      type: "line",
      yAxisIndex: field.axis || 0,
      smooth: true,
      connectNulls: false,
      showSymbol: chartPeriods.value.length <= 18,
      symbol: "circle",
      symbolSize: 6,
      itemStyle: { color },
      lineStyle: { color, width: 2, type: isComparison ? "dashed" : "solid" },
      data: chartPeriods.value.map((period) => {
        const value = group.items.get(period)?.[field.key];
        if (value === null || value === undefined || value === "") {
          return null;
        }
        const number = Number(value);
        return Number.isFinite(number) ? number * (field.scale || 1) : null;
      })
    };
  }));
  return {
    animation: true,
    animationDuration: 420,
    animationDurationUpdate: 360,
    color: palette.colors,
    grid: { left: 46, right: 30, top: 34, bottom: 62, containLabel: true },
    tooltip: {
      trigger: "axis",
      backgroundColor: palette.tooltip,
      borderWidth: 1,
      borderColor: palette.line,
      padding: [10, 14],
      textStyle: { color: palette.tooltipText, fontSize: 12 },
      extraCssText: `border-radius: 10px; box-shadow: ${palette.tooltipShadow};`,
      formatter: (params) => {
        const points = Array.isArray(params) ? params : [params];
        const title = points[0]?.axisValueLabel || "";
        const values = points.map((point) => {
          const type = tooltipTypes.get(point.seriesName);
          const value = point.value === null || point.value === undefined
            ? "暂无数据"
            : type === "rate"
              ? Number(point.value).toFixed(1) + "%"
              : type === "days"
                ? Number(point.value).toFixed(2) + " 天"
                : Number(point.value).toLocaleString("zh-CN");
          return point.marker + point.seriesName + "：" + value;
        });
        return [title, ...values].join("<br>");
      }
    },
    legend: {
      type: "scroll",
      bottom: 0,
      icon: "roundRect",
      itemWidth: 12,
      itemHeight: 8,
      textStyle: { color: palette.legend, fontSize: 10 }
    },
    xAxis: {
      type: "category",
      boundaryGap: false,
      data: chartPeriods.value,
      axisLine: { lineStyle: { color: palette.line } },
      axisTick: { show: false },
      axisLabel: {
        color: palette.axis,
        interval: "auto",
        rotate: chartPeriods.value.length > 12 ? 35 : 0
      }
    },
    yAxis: yAxis && Object.keys(yAxis).length ? yAxis : {
      type: "value",
      min: 0,
      axisLabel: { color: palette.axis },
      splitLine: { lineStyle: { color: palette.split } }
    },
    series
  };
}

function resetExperimentFilters() {
  selectedRepo.value = repoOptions.value[0]?.value || "";
  comparisonRepo.value = "";
  startPeriod.value = monthBounds.value.start;
  endPeriod.value = monthBounds.value.end;
}

function selectExperiment(experimentId) {
  selectedExperimentId.value = experimentId;
  resetExperimentFilters();
}

function totalForRepo(repo, key) {
  const values = monthlyRows.value
    .filter((row) => row.repo === repo)
    .map((row) => row[key])
    .filter((value) => value !== null && value !== undefined && Number.isFinite(Number(value)))
    .map(Number);
  return values.length ? values.reduce((total, value) => total + value, 0) : null;
}

function formatCount(value) {
  return value === null || value === undefined || !Number.isFinite(Number(value))
    ? "—"
    : Number(value).toLocaleString("zh-CN");
}

function formatDate(value) {
  return value ? String(value).slice(0, 10) : "—";
}

function formatMetric(value, type) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) {
    return "—";
  }
  if (type === "rate") {
    return (Number(value) * 100).toFixed(1) + "%";
  }
  if (type === "days") {
    return Number(value).toFixed(2);
  }
  return formatCount(value);
}

async function loadMonthlyMetrics() {
  if (!canQuery.value || loading.value) {
    return;
  }
  const requestId = ++requestSerial;
  loading.value = true;
  error.value = "";
  monthlyResult.value = null;
  try {
    const result = await fetchHiveMonthlyMetrics({
      reportId: props.report.report_id,
      experimentId: selectedExperimentId.value,
      repo: selectedRepo.value,
      comparisonRepo: comparisonRepo.value,
      startPeriod: startPeriod.value,
      endPeriod: endPeriod.value
    });
    if (requestId === requestSerial) {
      monthlyResult.value = result;
    }
  } catch (cause) {
    if (requestId === requestSerial) {
      error.value = cause instanceof Error ? cause.message : "Hive v2 月度指标读取失败。";
    }
  } finally {
    if (requestId === requestSerial) {
      loading.value = false;
    }
  }
}

onBeforeUnmount(() => {
  requestSerial += 1;
});
</script>
