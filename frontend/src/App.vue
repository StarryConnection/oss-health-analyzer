<template>
  <div class="app-shell" :data-theme="activeTheme">
    <header class="topbar">
      <div class="brand-block">
        <p class="eyebrow">OPEN SOURCE PROJECT INTELLIGENCE</p>
        <h1>开源软件项目活跃度与健康度趋势分析</h1>
        <p class="brand-description">
          基于月度开发行为数据的本地分析看板，帮助快速理解项目活跃度、协作度与响应度变化。
        </p>
      </div>
      <div class="topbar-actions">
        <div class="read-only-badge">
          <span class="lock-mark">▣</span>
          <div>
            <strong>本地只读数据</strong>
            <small>数据来自本地文件 · 不写入源数据</small>
          </div>
        </div>
        <label class="theme-control">
          <span>界面主题</span>
          <select v-model="themePreference" aria-label="界面主题">
            <option value="system">跟随系统</option>
            <option value="light">浅色模式</option>
            <option value="dark">黑夜模式</option>
          </select>
        </label>
      </div>
    </header>

    <main class="page-content">
      <section class="control-panel panel">
        <div class="control-heading">
          <div>
            <p class="section-kicker">EXPERIMENT RUN</p>
            <h2>选择分析运行</h2>
          </div>
          <button class="secondary-button" type="button" :disabled="loading || loadingRuns" @click="resetFilters">
            <span>↻</span>
            重置筛选
          </button>
        </div>

        <div class="controls-grid">
          <label class="field field-wide">
            <span>运行结果</span>
            <select v-model="selectedKey" :disabled="loadingRuns || !runs.length" @change="handleRunChange">
              <option value="" disabled>
                {{ loadingRuns ? "正在读取运行列表…" : "请选择运行结果" }}
              </option>
              <option v-for="run in runs" :key="runKey(run)" :value="runKey(run)">
                {{ run.repo }} · {{ run.source_run_id }}
              </option>
            </select>
          </label>
          <div class="field field-wide period-field">
            <div class="field-label-row">
              <span>时间范围</span>
              <output>{{ periodRangeLabel }}</output>
            </div>
            <div v-if="availablePeriods.length" class="period-slider" :class="{ disabled: periodSliderDisabled }">
              <div class="period-slider-track" aria-hidden="true">
                <span
                  class="period-slider-fill"
                  :style="{ left: sliderStartPercent + '%', right: 100 - sliderEndPercent + '%' }"
                ></span>
              </div>
              <input
                class="period-range-input period-range-start"
                type="range"
                min="0"
                :max="sliderMax"
                :value="selectedStartIndex"
                :disabled="periodSliderDisabled"
                :aria-valuetext="sliderStartLabel"
                aria-label="开始月份"
                @input="updateStartSlider($event, false)"
                @change="updateStartSlider($event, true)"
              />
              <input
                class="period-range-input period-range-end"
                type="range"
                min="0"
                :max="sliderMax"
                :value="selectedEndIndex"
                :disabled="periodSliderDisabled"
                :aria-valuetext="sliderEndLabel"
                aria-label="结束月份"
                @input="updateEndSlider($event, false)"
                @change="updateEndSlider($event, true)"
              />
              <div class="period-slider-scale" aria-hidden="true">
                <span>{{ availablePeriods[0] }}</span>
                <span v-if="availablePeriods.length > 2">{{ availablePeriods[Math.floor(availablePeriods.length / 2)] }}</span>
                <span>{{ availablePeriods[availablePeriods.length - 1] }}</span>
              </div>
            </div>
            <div v-else class="period-slider-placeholder">
              {{ selectedRun ? "正在准备月份范围…" : "暂无可选月份" }}
            </div>
          </div>
        </div>

        <div v-if="selectedRun" class="run-meta">
          <span class="meta-label">当前运行</span>
          <strong>{{ selectedRun.repo }}</strong>
          <span>{{ selectedRun.source_run_id }}</span>
          <span class="dot-separator">·</span>
          <span>{{ formatDate(selectedRun.period_start) }} 至 {{ formatDate(selectedRun.period_end) }}</span>
          <span class="dot-separator">·</span>
          <span>{{ selectedRun.period_count }} 个月</span>
          <span class="health-availability" :class="{ available: selectedRun.health_available }">
            <i></i>{{ selectedRun.health_available ? "健康度结果可用" : "暂无健康度结果" }}
          </span>
        </div>
        <p v-if="filterError" class="inline-error">{{ filterError }}</p>
      </section>

      <div v-if="loadingRuns" class="state-card panel">
        <span class="spinner"></span>
        正在读取本地运行列表…
      </div>

      <div v-else-if="runs.length === 0 && !globalError" class="state-card panel empty-state">
        <span class="state-icon">◌</span>
        <strong>还没有可用的分析运行</strong>
        <span>请先完成本地采集、标准化、指标计算和健康度评分。</span>
      </div>

      <div v-if="globalError" class="state-card panel error-state">
        <span class="state-icon">!</span>
        <div>
          <strong>数据加载失败</strong>
          <p>{{ globalError }}</p>
        </div>
        <button class="secondary-button" type="button" @click="retryDetails">重试</button>
      </div>

      <template v-if="selectedRun && !globalError">
        <section class="section-block">
          <div class="section-title-row">
            <div>
              <p class="section-kicker">AT A GLANCE</p>
              <h2>当前范围概览</h2>
            </div>
            <span v-if="loading" class="loading-caption"><span class="spinner small"></span>更新中</span>
            <span v-else class="range-caption">{{ rangeCaption }}</span>
          </div>

          <div class="summary-grid">
            <article class="summary-card primary-card">
              <div class="card-label">健康度总分 <span class="info-dot">i</span></div>
              <div class="card-value score-value">{{ formatScore(currentHealth?.overall_score) }}<small v-if="currentHealth?.overall_score !== null && currentHealth?.overall_score !== undefined"> / 100</small></div>
              <div class="card-footnote">当前筛选范围重新计算</div>
            </article>
            <article class="summary-card">
              <div class="card-label">健康等级 <span class="info-dot">i</span></div>
              <div class="card-value level-value">
                <span v-if="currentHealth" class="level-badge" :class="'level-' + healthLevel(currentHealth.overall_level)">
                  {{ levelLabel(currentHealth.overall_level) }}
                </span>
                <span v-else class="muted-value">暂无数据</span>
              </div>
              <div class="card-footnote">{{ currentHealth ? "baseline-v1 · 本地结果" : "暂无健康度结果" }}</div>
            </article>
            <article class="summary-card">
              <div class="card-label">最新月份分数 <span class="info-dot">i</span></div>
              <div class="card-value">{{ formatScore(currentHealth?.latest_score) }}</div>
              <div class="card-footnote">{{ currentHealth?.latest_period || "暂无数据" }}</div>
            </article>
            <article class="summary-card">
              <div class="card-label">整体趋势 <span class="info-dot">i</span></div>
              <div class="card-value trend-value" :class="'trend-' + trendDirection(currentHealth)">
                {{ trendLabel(currentHealth) }}
              </div>
              <div class="card-footnote">按当前范围首尾月份比较</div>
            </article>
            <article class="summary-card">
              <div class="card-label">Commit 总数</div>
              <div class="card-value">{{ formatCount(rangeTotals.commit_count) }}</div>
              <div class="card-footnote">当前范围</div>
            </article>
            <article class="summary-card">
              <div class="card-label">PR 合并数</div>
              <div class="card-value">{{ formatCount(rangeTotals.pr_merged_count) }}</div>
              <div class="card-footnote">当前范围</div>
            </article>
            <article class="summary-card">
              <div class="card-label">活跃贡献者峰值</div>
              <div class="card-value">{{ formatCount(rangeTotals.active_contributor_peak) }}</div>
              <div class="card-footnote">按月峰值</div>
            </article>
            <article class="summary-card">
              <div class="card-label">Contributor 快照 <span class="info-dot">i</span></div>
              <div class="card-value">{{ formatCount(snapshotContributorCount) }}</div>
              <div class="card-footnote">采集时快照数据</div>
            </article>
          </div>
        </section>

        <div v-if="healthError" class="health-notice">
          <span class="notice-icon">i</span>
          <div>
            <strong>健康度结果暂不可用</strong>
            <span>{{ healthError }}</span>
          </div>
          <button type="button" class="text-button" @click="retryHealth">重试</button>
        </div>

        <section class="model-comparison-panel panel">
          <div class="model-comparison-heading">
            <div>
              <p class="section-kicker">MODEL COMPARISON</p>
              <h2>健康度模型对比</h2>
            </div>
            <span class="range-caption">同一运行 · 当前筛选范围</span>
          </div>
          <div class="model-comparison-grid">
            <article class="model-card model-card-baseline">
              <div class="model-card-heading">
                <span class="model-dot model-baseline"></span>
                <strong>baseline-v1</strong>
                <span class="model-role">默认模型</span>
              </div>
              <div class="model-card-score">{{ formatScore(currentHealth?.overall_score) }}</div>
              <div class="model-card-meta">
                <span>{{ levelLabel(currentHealth?.overall_level) }}</span>
                <span>最新 {{ formatScore(currentHealth?.latest_score) }}</span>
                <span>{{ trendLabel(currentHealth) }}</span>
              </div>
            </article>
            <article class="model-card model-card-candidate">
              <div class="model-card-heading">
                <span class="model-dot model-candidate"></span>
                <strong>calibrated-v1</strong>
                <span class="model-role">候选模型</span>
              </div>
              <div class="model-card-score">{{ formatScore(currentCalibratedHealth?.overall_score) }}</div>
              <div class="model-card-meta">
                <span>{{ levelLabel(currentCalibratedHealth?.overall_level) }}</span>
                <span>最新 {{ formatScore(currentCalibratedHealth?.latest_score) }}</span>
                <span>{{ trendLabel(currentCalibratedHealth) }}</span>
              </div>
            </article>
            <div class="model-delta-card">
              <span>整体分数差</span>
              <strong :class="deltaClass(modelScoreDelta)">{{ signedScore(modelScoreDelta) }}</strong>
              <small>calibrated-v1 − baseline-v1</small>
              <span v-if="calibratedHealthError" class="model-error">{{ calibratedHealthError }}</span>
            </div>
          </div>
          <div class="component-comparison">
            <div class="component-comparison-heading">
              <span>最新月份组件分数</span>
              <span>baseline-v1</span>
              <span>calibrated-v1</span>
            </div>
            <div v-for="row in modelComponentRows" :key="row.key" class="component-comparison-row">
              <span>{{ row.label }}</span>
              <strong>{{ formatScore(row.baseline) }}</strong>
              <strong class="candidate-score">{{ formatScore(row.calibrated) }}</strong>
            </div>
            <small>按各模型结果中的最新月份展示；暂无模型或组件数据时保留缺失状态。</small>
          </div>
        </section>

        <section class="charts-grid health-chart-grid">
          <ChartPanel
            title="健康度趋势"
            subtitle="总分与活跃度、协作度、响应度组件变化"
            :option="healthChartOption"
            :empty="!currentHealth || !periodRows.length"
            height="360px"
          />
          <ChartPanel
            title="社区活跃度"
            subtitle="Commit、Issue、PR 创建和 Release 数量"
            :option="activityChartOption"
            :empty="!periodRows.length"
            height="360px"
          />
        </section>

        <section class="charts-grid lower-chart-grid">
          <ChartPanel
            title="协作度分析"
            subtitle="活跃贡献者、PR 合并率与处理数量"
            :option="collaborationChartOption"
            :empty="!periodRows.length"
            height="320px"
          />
          <ChartPanel
            title="响应度分析"
            subtitle="Issue 关闭与 PR 合并的中位时长（天）"
            :option="responsivenessChartOption"
            :empty="!periodRows.length"
            height="320px"
          />
        </section>

        <section class="table-panel panel">
          <div class="table-heading">
            <div>
              <p class="section-kicker">MONTHLY DETAILS</p>
              <h2>月度明细数据</h2>
            </div>
            <span class="table-count">{{ periodRows.length }} 个月</span>
          </div>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>月份</th>
                  <th>健康度</th>
                  <th>候选分数</th>
                  <th>等级</th>
                  <th>候选等级</th>
                  <th>Commit</th>
                  <th>Issue</th>
                  <th>PR</th>
                  <th>活跃贡献者</th>
                  <th>PR 合并率</th>
                  <th>Issue 关闭时长</th>
                  <th>PR 合并时长</th>
                  <th>Release</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in periodRows" :key="row.period">
                  <td class="period-cell">{{ row.period }}</td>
                  <td class="score-cell">{{ formatScore(row.health?.score) }}</td>
                  <td class="score-cell candidate-score">{{ formatScore(row.calibratedHealth?.score) }}</td>
                  <td>
                    <span class="level-badge compact" :class="'level-' + healthLevel(row.health?.level)">
                      {{ levelLabel(row.health?.level) }}
                    </span>
                  </td>
                  <td>
                    <span class="level-badge compact" :class="'level-' + healthLevel(row.calibratedHealth?.level)">
                      {{ levelLabel(row.calibratedHealth?.level) }}
                    </span>
                  </td>
                  <td>{{ formatCount(row.commit_count) }}</td>
                  <td>{{ formatCount(row.issue_opened_count) }}</td>
                  <td>{{ formatCount(row.pr_opened_count) }}</td>
                  <td>{{ formatCount(row.active_contributor_count) }}</td>
                  <td>{{ formatRate(row.pr_merge_rate) }}</td>
                  <td>{{ formatDays(row.issue_closed_median_days) }}</td>
                  <td>{{ formatDays(row.pr_merged_median_days) }}</td>
                  <td>{{ formatCount(row.release_count) }}</td>
                </tr>
                <tr v-if="!periodRows.length">
                  <td colspan="13" class="table-empty">当前筛选范围没有月度记录。</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </template>

      <ExperimentPanel
        :experiment-reports="experimentReports"
        :annotation-reports="annotationReports"
        :selected-experiment-report-id="selectedExperimentReportId"
        :selected-annotation-report-id="selectedAnnotationReportId"
        :experiment-report="experimentReport"
        :annotation-report="annotationReport"
        :loading="reportsLoading"
        :error="reportsError"
        @select-experiment="handleExperimentReportChange"
        @select-annotation="handleAnnotationReportChange"
        @retry="retryReports"
      />
    </main>

    <footer class="footer">
      <span>本页面为本地只读数据分析演示，不访问 GitHub 或其他外部服务。</span>
      <span>毕业设计 · 开源软件项目活跃度与健康度趋势评估</span>
    </footer>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import ChartPanel from "./components/ChartPanel.vue";
import ExperimentPanel from "./components/ExperimentPanel.vue";
import {
  ApiError,
  fetchAnnotationReport,
  fetchAnnotationReports,
  fetchExperimentReport,
  fetchExperimentReports,
  fetchHealth,
  fetchMetrics,
  fetchRuns,
  fetchSummary
} from "./api.js";

const runs = ref([]);
const selectedKey = ref("");
const startPeriod = ref("");
const endPeriod = ref("");
const availablePeriods = ref([]);
const themePreference = ref("system");
const systemPrefersDark = ref(false);
const summary = ref(null);
const metrics = ref(null);
const health = ref(null);
const calibratedHealth = ref(null);
const experimentReports = ref([]);
const annotationReports = ref([]);
const selectedExperimentReportId = ref("");
const selectedAnnotationReportId = ref("");
const experimentReport = ref(null);
const annotationReport = ref(null);
const loadingRuns = ref(false);
const loading = ref(false);
const reportsListLoading = ref(false);
const reportsDetailLoading = ref(false);
const reportsLoading = computed(() => reportsListLoading.value || reportsDetailLoading.value);
const globalError = ref("");
const healthError = ref("");
const calibratedHealthError = ref("");
const reportsError = ref("");
const filterError = ref("");
let detailRequestSerial = 0;
let runRequestSerial = 0;
let reportListRequestSerial = 0;
let reportDetailRequestSerial = 0;
let systemMediaQuery = null;

const selectedRun = computed(() => runs.value.find((run) => runKey(run) === selectedKey.value) || null);
const activeTheme = computed(() => {
  if (themePreference.value === "dark") {
    return "dark";
  }
  if (themePreference.value === "light") {
    return "light";
  }
  return systemPrefersDark.value ? "dark" : "light";
});

const sliderMax = computed(() => Math.max(availablePeriods.value.length - 1, 0));
const periodSliderDisabled = computed(
  () => loadingRuns.value || loading.value || !selectedRun.value || !availablePeriods.value.length
);
const selectedStartIndex = computed(() => periodIndex(startPeriod.value, 0));
const selectedEndIndex = computed(() => periodIndex(endPeriod.value, sliderMax.value));
const sliderStartPercent = computed(() => sliderPercent(selectedStartIndex.value));
const sliderEndPercent = computed(() => sliderPercent(selectedEndIndex.value));
const sliderStartLabel = computed(() => availablePeriods.value[selectedStartIndex.value] || "开始月份");
const sliderEndLabel = computed(() => availablePeriods.value[selectedEndIndex.value] || "结束月份");
const periodRangeLabel = computed(() => {
  if (!availablePeriods.value.length) {
    return selectedRun.value ? "正在准备月份范围…" : "暂无可选月份";
  }
  const start = sliderStartLabel.value;
  const end = sliderEndLabel.value;
  return !startPeriod.value && !endPeriod.value ? `全部 ${start} — ${end}` : `${start} — ${end}`;
});

const chartPalette = computed(() => {
  if (activeTheme.value === "dark") {
    return {
      primary: "#4aa7ff",
      navy: "#82c7ff",
      teal: "#5bd2c9",
      blue: "#74b9ff",
      slate: "#91a9c5",
      amber: "#f6c453",
      violet: "#b39bff",
      axis: "#9fb1c8",
      line: "#3b506a",
      split: "#2a3b52",
      tooltip: "#0d1d32",
      legend: "#b4c3d5",
      colors: ["#4aa7ff", "#5bd2c9", "#91a9c5", "#f6c453"]
    };
  }
  return {
    primary: "#176fc1",
    navy: "#163d73",
    teal: "#159b9b",
    blue: "#45a8dc",
    slate: "#8aa6d8",
    amber: "#e5a52b",
    violet: "#7965c5",
    axis: "#738198",
    line: "#dbe3ed",
    split: "#edf1f5",
    tooltip: "#102744",
    legend: "#68758b",
    colors: ["#176fc1", "#54b9b3", "#8aa6d8", "#e5a52b"]
  };
});

const THEME_STORAGE_KEY = "project-health-dashboard-theme";

watch(
  activeTheme,
  (theme) => {
    if (typeof document !== "undefined") {
      document.documentElement.dataset.theme = theme;
    }
  },
  { immediate: true }
);

watch(themePreference, (preference) => {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, preference);
  } catch {
    // Local storage may be unavailable in private browsing; the theme still works for this session.
  }
});

const currentHealth = computed(() => (filterError.value ? null : health.value));
const currentCalibratedHealth = computed(() => (filterError.value ? null : calibratedHealth.value));
const displayedMetrics = computed(() => {
  if (filterError.value) {
    return { items: [] };
  }
  return metrics.value;
});

const periodRows = computed(() => {
  const items = displayedMetrics.value?.items || [];
  const healthByPeriod = new Map((currentHealth.value?.periods || []).map((item) => [item.period, item]));
  const calibratedHealthByPeriod = new Map(
    (currentCalibratedHealth.value?.periods || []).map((item) => [item.period, item])
  );
  return items.map((item) => ({
    ...item,
    health: healthByPeriod.get(item.period) || null,
    calibratedHealth: calibratedHealthByPeriod.get(item.period) || null
  }));
});

const modelScoreDelta = computed(() => {
  const baseline = currentHealth.value?.overall_score;
  const candidate = currentCalibratedHealth.value?.overall_score;
  if (baseline === null || baseline === undefined || candidate === null || candidate === undefined) {
    return null;
  }
  return Number((Number(candidate) - Number(baseline)).toFixed(2));
});

const modelComponentRows = computed(() => [
  {
    key: "activity",
    label: "活跃度",
    baseline: latestComponentScore(currentHealth.value, "activity"),
    calibrated: latestComponentScore(currentCalibratedHealth.value, "activity")
  },
  {
    key: "collaboration",
    label: "协作度",
    baseline: latestComponentScore(currentHealth.value, "collaboration"),
    calibrated: latestComponentScore(currentCalibratedHealth.value, "collaboration")
  },
  {
    key: "responsiveness",
    label: "响应度",
    baseline: latestComponentScore(currentHealth.value, "responsiveness"),
    calibrated: latestComponentScore(currentCalibratedHealth.value, "responsiveness")
  }
]);

const rangeTotals = computed(() => {
  const rows = displayedMetrics.value?.items || [];
  if (!rows.length) {
    return {
      commit_count: null,
      pr_merged_count: null,
      active_contributor_peak: null
    };
  }
  return {
    commit_count: sumField(rows, "commit_count"),
    pr_merged_count: sumField(rows, "pr_merged_count"),
    active_contributor_peak: Math.max(...rows.map((row) => row.active_contributor_count))
  };
});

const snapshotContributorCount = computed(() => summary.value?.snapshot?.contributor_count ?? null);

const rangeCaption = computed(() => {
  if (filterError.value) {
    return "筛选条件有误";
  }
  const count = displayedMetrics.value?.period_count;
  return count === null || count === undefined ? "等待数据" : "当前范围 · " + count + " 个月";
});

const chartPeriods = computed(() => periodRows.value.map((row) => row.period));

const healthChartOption = computed(() => {
  const rows = periodRows.value;
  const palette = chartPalette.value;
  const series = [
    lineSeries("baseline-v1 总分", rows.map((row) => row.health?.score ?? null), palette.navy, 3),
    lineSeries("活跃度", rows.map((row) => row.health?.components?.activity ?? null), palette.teal),
    lineSeries("协作度", rows.map((row) => row.health?.components?.collaboration ?? null), palette.blue),
    lineSeries("响应度", rows.map((row) => row.health?.components?.responsiveness ?? null), palette.amber)
  ];
  if (currentCalibratedHealth.value) {
    series.splice(
      1,
      0,
      lineSeries("calibrated-v1 总分", rows.map((row) => row.calibratedHealth?.score ?? null), palette.violet, 2)
    );
  }
  return baseChartOption({
    yAxis: {
      min: 0,
      max: 100,
      interval: 20,
      axisLabel: { color: palette.axis }
    },
    series
  });
});

const activityChartOption = computed(() => {
  const rows = periodRows.value;
  const palette = chartPalette.value;
  return baseChartOption({
    series: [
      barSeries("Commit", rows.map((row) => row.commit_count), palette.primary),
      barSeries("新建 Issue", rows.map((row) => row.issue_opened_count), palette.teal),
      barSeries("新建 PR", rows.map((row) => row.pr_opened_count), palette.slate),
      barSeries("Release", rows.map((row) => row.release_count), palette.amber)
    ]
  });
});

const collaborationChartOption = computed(() => {
  const rows = periodRows.value;
  const palette = chartPalette.value;
  return baseChartOption({
    yAxis: [
      {
        type: "value",
        name: "数量",
        nameTextStyle: { color: palette.axis },
        axisLabel: { color: palette.axis },
        splitLine: { lineStyle: { color: palette.split } }
      },
      {
        type: "value",
        name: "合并率",
        min: 0,
        max: 100,
        axisLabel: { color: palette.axis, formatter: "{value}%" },
        splitLine: { show: false }
      }
    ],
    series: [
      barSeries("活跃贡献者", rows.map((row) => row.active_contributor_count), palette.primary),
      barSeries("PR 关闭数", rows.map((row) => row.pr_closed_count), palette.slate),
      barSeries("PR 合并数", rows.map((row) => row.pr_merged_count), palette.teal),
      {
        name: "PR 合并率",
        type: "line",
        yAxisIndex: 1,
        smooth: true,
        connectNulls: false,
        symbol: "circle",
        symbolSize: 7,
        itemStyle: { color: palette.amber },
        lineStyle: { width: 2, color: palette.amber },
        data: rows.map((row) => (row.pr_merge_rate === null || row.pr_merge_rate === undefined ? null : row.pr_merge_rate * 100))
      }
    ]
  });
});

const responsivenessChartOption = computed(() => {
  const rows = periodRows.value;
  const palette = chartPalette.value;
  return baseChartOption({
    yAxis: {
      min: 0,
      axisLabel: { color: palette.axis, formatter: "{value}" }
    },
    series: [
      lineSeries("Issue 关闭中位数（天）", rows.map((row) => row.issue_closed_median_days ?? null), palette.primary),
      lineSeries("PR 合并中位数（天）", rows.map((row) => row.pr_merged_median_days ?? null), palette.amber)
    ]
  });
});

function runKey(run) {
  return run.repo + "::" + run.source_run_id;
}

function periodIndex(period, fallback) {
  const index = availablePeriods.value.indexOf(period);
  return index >= 0 ? index : fallback;
}

function sliderPercent(index) {
  if (sliderMax.value <= 0) {
    return 0;
  }
  return (index / sliderMax.value) * 100;
}

function sliderValue(rawValue) {
  const value = Number.parseInt(rawValue, 10);
  if (!Number.isFinite(value)) {
    return 0;
  }
  return Math.min(Math.max(value, 0), sliderMax.value);
}

function updateStartSlider(event, apply) {
  if (!availablePeriods.value.length) {
    return;
  }
  const index = Math.min(sliderValue(event.target.value), selectedEndIndex.value);
  startPeriod.value = availablePeriods.value[index] || "";
  filterError.value = "";
  if (apply) {
    void loadDetails();
  }
}

function updateEndSlider(event, apply) {
  if (!availablePeriods.value.length) {
    return;
  }
  const index = Math.max(sliderValue(event.target.value), selectedStartIndex.value);
  endPeriod.value = availablePeriods.value[index] || "";
  filterError.value = "";
  if (apply) {
    void loadDetails();
  }
}

function readThemePreference() {
  if (typeof window === "undefined") {
    return "system";
  }
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    return ["system", "light", "dark"].includes(stored) ? stored : "system";
  } catch {
    return "system";
  }
}

function updateSystemTheme(event) {
  systemPrefersDark.value = Boolean(event.matches);
}

function sumField(rows, field) {
  return rows.reduce((total, row) => total + (Number(row[field]) || 0), 0);
}

function baseChartOption({ yAxis = {}, series = [] }) {
  const palette = chartPalette.value;
  return {
    animation: false,
    color: palette.colors,
    grid: { left: 45, right: 24, top: 36, bottom: 42, containLabel: true },
    tooltip: {
      trigger: "axis",
      backgroundColor: palette.tooltip,
      borderWidth: 0,
      textStyle: { color: "#fff" },
      valueFormatter: (value) => (value === null || value === undefined ? "暂无数据" : value)
    },
    legend: {
      bottom: 0,
      icon: "roundRect",
      itemWidth: 12,
      itemHeight: 8,
      textStyle: { color: palette.legend, fontSize: 12 }
    },
    xAxis: {
      type: "category",
      boundaryGap: Array.isArray(series) && series.some((item) => item.type === "bar"),
      data: chartPeriods.value,
      axisLine: { lineStyle: { color: palette.line } },
      axisTick: { show: false },
      axisLabel: { color: palette.axis, interval: "auto" }
    },
    yAxis,
    series
  };
}

function lineSeries(name, data, color, width = 2) {
  return {
    name,
    type: "line",
    smooth: true,
    connectNulls: false,
    symbol: "circle",
    symbolSize: 6,
    itemStyle: { color },
    lineStyle: { color, width },
    data
  };
}

function barSeries(name, data, color) {
  return {
    name,
    type: "bar",
    barMaxWidth: 16,
    itemStyle: { color, borderRadius: [4, 4, 0, 0] },
    data
  };
}

function formatDate(value) {
  if (!value) {
    return "暂无";
  }
  return String(value).slice(0, 10);
}

function formatScore(value) {
  return value === null || value === undefined || Number.isNaN(Number(value)) ? "暂无数据" : Number(value).toFixed(1);
}

function latestComponentScore(result, component) {
  const periods = result?.periods || [];
  const latest =
    periods.find((period) => period.period === result?.latest_period) ||
    periods[periods.length - 1];
  return latest?.components?.[component] ?? null;
}

function formatCount(value) {
  return value === null || value === undefined ? "暂无数据" : Number(value).toLocaleString("zh-CN");
}

function formatRate(value) {
  return value === null || value === undefined ? "暂无数据" : (Number(value) * 100).toFixed(1) + "%";
}

function formatDays(value) {
  return value === null || value === undefined ? "暂无数据" : Number(value).toFixed(2) + " 天";
}

function deltaClass(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "delta-neutral";
  }
  return Number(value) > 0 ? "delta-positive" : Number(value) < 0 ? "delta-negative" : "delta-neutral";
}

function signedScore(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "暂无";
  }
  const number = Number(value);
  return (number > 0 ? "+" : "") + number.toFixed(2);
}

function healthLevel(value) {
  return ["healthy", "stable", "warning", "risk", "unknown"].includes(value) ? value : "unknown";
}

function levelLabel(value) {
  return {
    healthy: "健康",
    stable: "稳定",
    warning: "预警",
    risk: "风险",
    unknown: "未知"
  }[healthLevel(value)];
}

function trendDirection(value) {
  const direction = value?.trend?.direction;
  return ["up", "down", "stable"].includes(direction) ? direction : "unknown";
}

function trendLabel(value) {
  return {
    up: "上升",
    down: "下降",
    stable: "稳定",
    unknown: "暂无数据"
  }[trendDirection(value)];
}

function healthErrorMessage(error) {
  if (error instanceof ApiError && error.status === 404) {
    return "当前运行没有 health.json，指标和明细仍可正常查看。";
  }
  return error?.message || "健康度文件读取失败，指标和明细仍可正常查看。";
}

function calibratedHealthErrorMessage(error) {
  if (error instanceof ApiError && error.status === 404) {
    return "当前运行没有 health-calibrated.json。";
  }
  return error?.message || "候选模型结果读取失败。";
}

async function loadRuns() {
  const requestId = ++runRequestSerial;
  loadingRuns.value = true;
  globalError.value = "";
  try {
    const response = await fetchRuns();
    if (requestId !== runRequestSerial) {
      return;
    }
    if (!response || !Array.isArray(response.items)) {
      throw new ApiError("运行列表响应结构无效。", 0);
    }
    runs.value = response.items;
    if (runs.value.length) {
      selectedKey.value = runKey(runs.value[0]);
      void loadDetails();
    } else {
      selectedKey.value = "";
    }
  } catch (error) {
    if (requestId === runRequestSerial) {
      globalError.value = error?.message || "运行列表读取失败。";
      runs.value = [];
      selectedKey.value = "";
    }
  } finally {
    if (requestId === runRequestSerial) {
      loadingRuns.value = false;
    }
  }
}

async function loadDetails() {
  const run = selectedRun.value;
  if (!run) {
    return;
  }
  const requestId = ++detailRequestSerial;
  loading.value = true;
  globalError.value = "";
  healthError.value = "";
  calibratedHealthError.value = "";
  summary.value = null;
  metrics.value = null;
  health.value = null;
  calibratedHealth.value = null;
  if (!startPeriod.value && !endPeriod.value) {
    availablePeriods.value = [];
  }

  const query = {
    startPeriod: startPeriod.value,
    endPeriod: endPeriod.value
  };
  const results = await Promise.allSettled([
    fetchSummary(run.repo, run.source_run_id),
    fetchMetrics(run.repo, run.source_run_id, query),
    fetchHealth(run.repo, run.source_run_id, { ...query, model: "baseline-v1" }),
    fetchHealth(run.repo, run.source_run_id, { ...query, model: "calibrated-v1" })
  ]);

  if (requestId !== detailRequestSerial) {
    return;
  }

  const [summaryResult, metricsResult, healthResult, calibratedHealthResult] = results;
  const fatalErrors = [];
  if (summaryResult.status === "fulfilled") {
    summary.value = summaryResult.value;
  } else {
    fatalErrors.push("摘要读取失败：" + (summaryResult.reason?.message || "未知错误"));
  }
  if (metricsResult.status === "fulfilled") {
    metrics.value = metricsResult.value;
    if (!startPeriod.value && !endPeriod.value) {
      availablePeriods.value = (metricsResult.value.items || []).map((item) => item.period);
    }
  } else {
    fatalErrors.push("指标读取失败：" + (metricsResult.reason?.message || "未知错误"));
  }
  if (healthResult.status === "fulfilled") {
    health.value = healthResult.value;
  } else {
    healthError.value = healthErrorMessage(healthResult.reason);
  }
  if (calibratedHealthResult.status === "fulfilled") {
    calibratedHealth.value = calibratedHealthResult.value;
  } else {
    calibratedHealthError.value = calibratedHealthErrorMessage(calibratedHealthResult.reason);
  }

  if (fatalErrors.length) {
    globalError.value = fatalErrors.join("；");
  }
  loading.value = false;
}

function handleRunChange() {
  startPeriod.value = "";
  endPeriod.value = "";
  filterError.value = "";
  availablePeriods.value = [];
  loadDetails();
}

function handleFilterChange() {
  if (startPeriod.value && endPeriod.value && startPeriod.value > endPeriod.value) {
    filterError.value = "开始月份不能晚于结束月份。";
    return;
  }
  filterError.value = "";
  loadDetails();
}

function resetFilters() {
  startPeriod.value = "";
  endPeriod.value = "";
  filterError.value = "";
  if (selectedRun.value) {
    loadDetails();
  }
}

function retryDetails() {
  loadDetails();
}

function retryHealth() {
  loadDetails();
}

async function loadReports() {
  const requestId = ++reportListRequestSerial;
  reportsListLoading.value = true;
  reportsError.value = "";
  experimentReport.value = null;
  annotationReport.value = null;
  const results = await Promise.allSettled([
    fetchExperimentReports(),
    fetchAnnotationReports()
  ]);
  if (requestId !== reportListRequestSerial) {
    return;
  }

  const [experimentResult, annotationResult] = results;
  const errors = [];
  if (experimentResult.status === "fulfilled" && Array.isArray(experimentResult.value?.items)) {
    experimentReports.value = experimentResult.value.items;
    selectedExperimentReportId.value = defaultReportId(experimentReports.value);
  } else {
    experimentReports.value = [];
    selectedExperimentReportId.value = "";
    errors.push("实验报告列表读取失败。");
  }
  if (annotationResult.status === "fulfilled" && Array.isArray(annotationResult.value?.items)) {
    annotationReports.value = annotationResult.value.items;
    selectedAnnotationReportId.value = defaultReportId(annotationReports.value);
  } else {
    annotationReports.value = [];
    selectedAnnotationReportId.value = "";
    errors.push("标注评估报告列表读取失败。");
  }

  reportsListLoading.value = false;
  if (errors.length === 2) {
    reportsError.value = errors.join("；");
    return;
  }
  void loadReportDetails();
}

function defaultReportId(reports) {
  return reports.find((report) => report.status === "success")?.report_id || reports[0]?.report_id || "";
}

async function loadReportDetails() {
  const requestId = ++reportDetailRequestSerial;
  reportsDetailLoading.value = true;
  experimentReport.value = null;
  annotationReport.value = null;
  const requests = [
    selectedExperimentReportId.value
      ? fetchExperimentReport(selectedExperimentReportId.value)
      : Promise.resolve(null),
    selectedAnnotationReportId.value
      ? fetchAnnotationReport(selectedAnnotationReportId.value)
      : Promise.resolve(null)
  ];
  const results = await Promise.allSettled(requests);
  if (requestId !== reportDetailRequestSerial) {
    return;
  }
  const errors = [];
  if (results[0].status === "fulfilled") {
    experimentReport.value = results[0].value;
  } else if (selectedExperimentReportId.value) {
    errors.push("实验报告读取失败。");
  }
  if (results[1].status === "fulfilled") {
    annotationReport.value = results[1].value;
  } else if (selectedAnnotationReportId.value) {
    errors.push("标注评估报告读取失败。");
  }
  reportsError.value = errors.length === 2 ? errors.join("；") : "";
  reportsDetailLoading.value = false;
}

function handleExperimentReportChange(reportId) {
  selectedExperimentReportId.value = reportId;
  loadReportDetails();
}

function handleAnnotationReportChange(reportId) {
  selectedAnnotationReportId.value = reportId;
  loadReportDetails();
}

function retryReports() {
  loadReports();
}

onMounted(() => {
  themePreference.value = readThemePreference();
  if (typeof window !== "undefined" && window.matchMedia) {
    systemMediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
    systemPrefersDark.value = systemMediaQuery.matches;
    if (systemMediaQuery.addEventListener) {
      systemMediaQuery.addEventListener("change", updateSystemTheme);
    } else if (systemMediaQuery.addListener) {
      systemMediaQuery.addListener(updateSystemTheme);
    }
  }
  loadRuns();
  loadReports();
});

onBeforeUnmount(() => {
  if (!systemMediaQuery) {
    return;
  }
  if (systemMediaQuery.removeEventListener) {
    systemMediaQuery.removeEventListener("change", updateSystemTheme);
  } else if (systemMediaQuery.removeListener) {
    systemMediaQuery.removeListener(updateSystemTheme);
  }
});
</script>
