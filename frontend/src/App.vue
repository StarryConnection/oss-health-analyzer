<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand-block">
        <p class="eyebrow">OPEN SOURCE PROJECT INTELLIGENCE</p>
        <h1>开源软件项目活跃度与健康度趋势分析</h1>
        <p class="brand-description">
          基于月度开发行为数据的本地分析看板，帮助快速理解项目活跃度、协作度与响应度变化。
        </p>
      </div>
      <div class="read-only-badge">
        <span class="lock-mark">▣</span>
        <div>
          <strong>本地只读数据</strong>
          <small>数据来自本地文件 · 不写入源数据</small>
        </div>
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
          <label class="field">
            <span>开始月份</span>
            <input v-model="startPeriod" type="month" :disabled="!selectedRun" @change="handleFilterChange" />
          </label>
          <label class="field">
            <span>结束月份</span>
            <input v-model="endPeriod" type="month" :disabled="!selectedRun" @change="handleFilterChange" />
          </label>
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
                  <th>等级</th>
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
                  <td>
                    <span class="level-badge compact" :class="'level-' + healthLevel(row.health?.level)">
                      {{ levelLabel(row.health?.level) }}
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
                  <td colspan="11" class="table-empty">当前筛选范围没有月度记录。</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </template>
    </main>

    <footer class="footer">
      <span>本页面为本地只读数据分析演示，不访问 GitHub 或其他外部服务。</span>
      <span>毕业设计 · 开源软件项目活跃度与健康度趋势评估</span>
    </footer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";
import ChartPanel from "./components/ChartPanel.vue";
import { ApiError, fetchHealth, fetchMetrics, fetchRuns, fetchSummary } from "./api.js";

const runs = ref([]);
const selectedKey = ref("");
const startPeriod = ref("");
const endPeriod = ref("");
const availablePeriods = ref([]);
const summary = ref(null);
const metrics = ref(null);
const health = ref(null);
const loadingRuns = ref(false);
const loading = ref(false);
const globalError = ref("");
const healthError = ref("");
const filterError = ref("");
let detailRequestSerial = 0;
let runRequestSerial = 0;

const selectedRun = computed(() => runs.value.find((run) => runKey(run) === selectedKey.value) || null);

const currentHealth = computed(() => (filterError.value ? null : health.value));
const displayedMetrics = computed(() => {
  if (filterError.value) {
    return { items: [] };
  }
  return metrics.value;
});

const periodRows = computed(() => {
  const items = displayedMetrics.value?.items || [];
  const healthByPeriod = new Map((currentHealth.value?.periods || []).map((item) => [item.period, item]));
  return items.map((item) => ({ ...item, health: healthByPeriod.get(item.period) || null }));
});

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
  return baseChartOption({
    yAxis: {
      min: 0,
      max: 100,
      interval: 20,
      axisLabel: { color: "#738198" }
    },
    series: [
      lineSeries("健康度总分", rows.map((row) => row.health?.score ?? null), "#163d73", 3),
      lineSeries("活跃度", rows.map((row) => row.health?.components?.activity ?? null), "#159b9b"),
      lineSeries("协作度", rows.map((row) => row.health?.components?.collaboration ?? null), "#45a8dc"),
      lineSeries("响应度", rows.map((row) => row.health?.components?.responsiveness ?? null), "#e5a52b")
    ]
  });
});

const activityChartOption = computed(() => {
  const rows = periodRows.value;
  return baseChartOption({
    series: [
      barSeries("Commit", rows.map((row) => row.commit_count), "#176fc1"),
      barSeries("新建 Issue", rows.map((row) => row.issue_opened_count), "#54b9b3"),
      barSeries("新建 PR", rows.map((row) => row.pr_opened_count), "#8aa6d8"),
      barSeries("Release", rows.map((row) => row.release_count), "#e5a52b")
    ]
  });
});

const collaborationChartOption = computed(() => {
  const rows = periodRows.value;
  return baseChartOption({
    yAxis: [
      {
        type: "value",
        name: "数量",
        nameTextStyle: { color: "#8490a5" },
        axisLabel: { color: "#738198" },
        splitLine: { lineStyle: { color: "#edf1f5" } }
      },
      {
        type: "value",
        name: "合并率",
        min: 0,
        max: 100,
        axisLabel: { color: "#738198", formatter: "{value}%" },
        splitLine: { show: false }
      }
    ],
    series: [
      barSeries("活跃贡献者", rows.map((row) => row.active_contributor_count), "#176fc1"),
      barSeries("PR 关闭数", rows.map((row) => row.pr_closed_count), "#8aa6d8"),
      barSeries("PR 合并数", rows.map((row) => row.pr_merged_count), "#54b9b3"),
      {
        name: "PR 合并率",
        type: "line",
        yAxisIndex: 1,
        smooth: true,
        connectNulls: false,
        symbol: "circle",
        symbolSize: 7,
        itemStyle: { color: "#e5a52b" },
        lineStyle: { width: 2, color: "#e5a52b" },
        data: rows.map((row) => (row.pr_merge_rate === null || row.pr_merge_rate === undefined ? null : row.pr_merge_rate * 100))
      }
    ]
  });
});

const responsivenessChartOption = computed(() => {
  const rows = periodRows.value;
  return baseChartOption({
    yAxis: {
      min: 0,
      axisLabel: { color: "#738198", formatter: "{value}" }
    },
    series: [
      lineSeries("Issue 关闭中位数（天）", rows.map((row) => row.issue_closed_median_days ?? null), "#176fc1"),
      lineSeries("PR 合并中位数（天）", rows.map((row) => row.pr_merged_median_days ?? null), "#e5a52b")
    ]
  });
});

function runKey(run) {
  return run.repo + "::" + run.source_run_id;
}

function sumField(rows, field) {
  return rows.reduce((total, row) => total + (Number(row[field]) || 0), 0);
}

function baseChartOption({ yAxis = {}, series = [] }) {
  return {
    animation: false,
    color: ["#176fc1", "#54b9b3", "#8aa6d8", "#e5a52b"],
    grid: { left: 45, right: 24, top: 36, bottom: 42, containLabel: true },
    tooltip: {
      trigger: "axis",
      backgroundColor: "#102744",
      borderWidth: 0,
      textStyle: { color: "#fff" },
      valueFormatter: (value) => (value === null || value === undefined ? "暂无数据" : value)
    },
    legend: {
      bottom: 0,
      icon: "roundRect",
      itemWidth: 12,
      itemHeight: 8,
      textStyle: { color: "#68758b", fontSize: 12 }
    },
    xAxis: {
      type: "category",
      boundaryGap: Array.isArray(series) && series.some((item) => item.type === "bar"),
      data: chartPeriods.value,
      axisLine: { lineStyle: { color: "#dbe3ed" } },
      axisTick: { show: false },
      axisLabel: { color: "#738198", interval: "auto" }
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

function formatCount(value) {
  return value === null || value === undefined ? "暂无数据" : Number(value).toLocaleString("zh-CN");
}

function formatRate(value) {
  return value === null || value === undefined ? "暂无数据" : (Number(value) * 100).toFixed(1) + "%";
}

function formatDays(value) {
  return value === null || value === undefined ? "暂无数据" : Number(value).toFixed(2) + " 天";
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
      await loadDetails();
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
  summary.value = null;
  metrics.value = null;
  health.value = null;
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
    fetchHealth(run.repo, run.source_run_id, query)
  ]);

  if (requestId !== detailRequestSerial) {
    return;
  }

  const [summaryResult, metricsResult, healthResult] = results;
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

onMounted(loadRuns);
</script>
