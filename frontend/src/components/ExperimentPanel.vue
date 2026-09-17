<template>
  <section class="experiment-section section-block">
    <div class="section-title-row">
      <div>
        <p class="section-kicker">EVIDENCE & COMPARISON</p>
        <h2>实验报告与候选模型</h2>
      </div>
      <span class="provisional-tag">本地聚合 · provisional</span>
    </div>

    <div class="report-selector panel">
      <div class="report-selector-grid">
        <label class="field field-wide">
          <span>实验报告</span>
          <select
            class="fluent-select"
            :value="selectedExperimentReportId"
            :disabled="loading || !experimentReports.length"
            @change="emit('select-experiment', $event.target.value)"
          >
            <option value="">
              {{ loading ? "正在读取实验报告…" : "暂无实验报告" }}
            </option>
            <option
              v-for="report in experimentReports"
              :key="report.report_id"
              :value="report.report_id"
            >
              {{ report.report_id }} · {{ statusLabel(report.status) }}
            </option>
          </select>
        </label>
        <label class="field field-wide">
          <span>标注评估报告</span>
          <select
            class="fluent-select"
            :value="selectedAnnotationReportId"
            :disabled="loading || !annotationReports.length"
            @change="emit('select-annotation', $event.target.value)"
          >
            <option value="">
              {{ loading ? "正在读取标注报告…" : "暂无标注评估报告" }}
            </option>
            <option
              v-for="report in annotationReports"
              :key="report.report_id"
              :value="report.report_id"
            >
              {{ report.report_id }} · {{ statusLabel(report.status) }}
            </option>
          </select>
        </label>
        <button class="secondary-button report-retry-button" type="button" :disabled="loading" @click="emit('retry')">
          <span>↻</span>
          重新读取
        </button>
      </div>
      <div v-if="experimentReport || annotationReport" class="report-selection-note">
        <span>报告数据只读</span>
        <span>不会重新计算模型，也不会修改实验输入</span>
      </div>
    </div>

    <div v-if="loading" class="state-card panel">
      <span class="spinner"></span>
      正在读取本地实验报告…
    </div>

    <div v-else-if="error" class="state-card panel error-state">
      <span class="state-icon">!</span>
      <div>
        <strong>实验报告读取失败</strong>
        <p>{{ error }}</p>
      </div>
      <button class="secondary-button" type="button" @click="emit('retry')">重试</button>
    </div>

    <div v-else-if="!experimentReport && !annotationReport" class="state-card panel empty-state">
      <span class="state-icon">◌</span>
      <strong>暂无可展示的实验材料</strong>
      <span>完成批量实验或人工标注评估后，聚合结果会显示在这里。</span>
    </div>

    <div v-else class="experiment-content">
      <section v-if="experimentReport" class="report-block panel">
        <div class="report-heading">
          <div>
            <p class="section-kicker">REAL SAMPLE EXPERIMENT</p>
            <h3>跨仓库候选模型比较</h3>
            <p class="report-subtitle">
              {{ experimentReport.experiment_id }} · 批次 {{ experimentReport.batch_id }}
            </p>
          </div>
          <span class="report-status" :class="'status-' + statusClass(experimentReport.status)">
            {{ statusLabel(experimentReport.status) }}
          </span>
        </div>

        <div class="report-meta-line">
          <span>窗口：{{ reportWindow(experimentReport) }}</span>
          <span>生成于 {{ formatDateTime(experimentReport.generated_at) }}</span>
          <span>结果仍为候选实验，不代表最终论文结论</span>
        </div>

        <div class="report-summary-grid">
          <article class="evidence-card">
            <span class="card-label">实验仓库</span>
            <strong>{{ formatCount(experimentReport.repository_count) }}</strong>
            <small>{{ formatCount(experimentReport.eligible_repository_count) }} 个符合门槛</small>
          </article>
          <article class="evidence-card">
            <span class="card-label">月度样本</span>
            <strong>{{ formatCount(experimentCoverage.periodTotal) }}</strong>
            <small>覆盖所有合格仓库</small>
          </article>
          <article class="evidence-card">
            <span class="card-label">事件总量</span>
            <strong>{{ formatCount(experimentCoverage.totalEventCount) }}</strong>
            <small>五类资源聚合</small>
          </article>
          <article class="evidence-card">
            <span class="card-label">模型平均分差</span>
            <strong>{{ signedScore(experimentComparison.delta_summary?.average) }}</strong>
            <small>calibrated-v1 − baseline-v1</small>
          </article>
        </div>

        <div class="coverage-strip">
          <div>
            <span>有效资源记录</span>
            <strong>{{ resourceSummary }}</strong>
          </div>
          <div>
            <span>空资源比例</span>
            <strong>{{ formatPercent(experimentCoverage.emptyResourceRatio) }}</strong>
          </div>
          <div>
            <span>窗口外关闭动作</span>
            <strong>{{ formatCount(experimentCoverage.outOfWindowCloseEvents) }}</strong>
          </div>
          <div>
            <span>窗口外合并动作</span>
            <strong>{{ formatCount(experimentCoverage.outOfWindowMergeEvents) }}</strong>
          </div>
        </div>

        <div class="report-section-heading">
          <div>
            <h4>跨仓库排名</h4>
            <span>按整体分数降序，分数相同按仓库和运行 ID 稳定排序</span>
          </div>
        </div>
        <div class="ranking-grid">
          <article v-for="model in rankingModels" :key="model.name" class="ranking-panel">
            <div class="ranking-heading">
              <div>
                <span class="model-dot" :class="modelDotClass(model.name)"></span>
                <strong>{{ modelLabel(model.name) }}</strong>
              </div>
              <span>{{ formatCount(model.available_count) }} 个可用仓库</span>
            </div>
            <div class="table-wrap compact-table-wrap">
              <table class="compact-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>仓库</th>
                    <th>总分</th>
                    <th>等级</th>
                    <th>最新月份</th>
                    <th>趋势</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(row, index) in model.ranking || []" :key="row.repo + row.source_run_id">
                    <td class="rank-cell">{{ index + 1 }}</td>
                    <td class="repo-cell">{{ row.repo }}</td>
                    <td class="score-cell">{{ formatScore(row.overall_score) }}</td>
                    <td>
                      <span class="level-badge compact" :class="'level-' + healthLevel(row.overall_level)">
                        {{ levelLabel(row.overall_level) }}
                      </span>
                    </td>
                    <td>{{ formatScore(row.latest_score) }} · {{ row.latest_period || "暂无" }}</td>
                    <td :class="'trend-text trend-' + trendClass(row.trend)">{{ trendLabel(row.trend) }}</td>
                  </tr>
                  <tr v-if="!(model.ranking || []).length">
                    <td colspan="6" class="table-empty">暂无可用排名。</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </article>
        </div>

        <div class="delta-summary">
          <div class="report-section-heading">
            <div>
              <h4>模型分数差异</h4>
              <span>只展示已有报告中的聚合比较，不自动调整权重</span>
            </div>
          </div>
          <div class="delta-list">
            <div v-for="item in scoreDeltas" :key="item.repo + item.source_run_id" class="delta-row">
              <span>{{ item.repo }}</span>
              <span class="delta-values">
                <small>{{ formatScore(item.baseline_score) }} → {{ formatScore(item.calibrated_score) }}</small>
                <strong :class="deltaClass(item.delta)">{{ signedScore(item.delta) }}</strong>
              </span>
            </div>
            <div v-if="!scoreDeltas.length" class="table-empty">暂无模型差异数据。</div>
          </div>
        </div>
      </section>

      <section v-if="annotationReport" class="report-block panel">
        <div class="report-heading">
          <div>
            <p class="section-kicker">ANNOTATION EVALUATION</p>
            <h3>人工标注与模型评估摘要</h3>
            <p class="report-subtitle">
              {{ annotationReport.experiment_id }} · 批次 {{ annotationReport.batch_id }}
            </p>
          </div>
          <div class="report-status-group">
            <span class="report-status" :class="'status-' + statusClass(annotationReport.status)">
              {{ statusLabel(annotationReport.status) }}
            </span>
            <span v-if="annotationReport.usable_for_calibration" class="usable-label">达到当前评估门槛</span>
            <span v-else class="pending-label">仍为草稿材料</span>
          </div>
        </div>

        <div class="report-meta-line">
          <span>生成于 {{ formatDateTime(annotationReport.generated_at) }}</span>
          <span>provisional=true</span>
          <span>不展示标注理由和标注者信息</span>
        </div>

        <div class="annotation-summary-grid">
          <article class="evidence-card">
            <span class="card-label">预期样本</span>
            <strong>{{ formatCount(annotationReport.cohort?.expected_sample_count) }}</strong>
            <small>{{ formatCount(annotationReport.cohort?.repository_count) }} 个仓库 · {{ formatCount(annotationReport.cohort?.period_count) }} 个月</small>
          </article>
          <article class="evidence-card">
            <span class="card-label">共识覆盖率</span>
            <strong>{{ formatPercent(annotationReport.coverage?.consensus_coverage) }}</strong>
            <small>{{ formatCount(annotationReport.coverage?.annotated_sample_count) }} 个样本已完成</small>
          </article>
          <article class="evidence-card">
            <span class="card-label">冲突样本</span>
            <strong>{{ formatCount(annotationReport.coverage?.conflicting_sample_count) }}</strong>
            <small>{{ formatCount(annotationReport.coverage?.unresolved_tie_count) }} 条平票</small>
          </article>
          <article class="evidence-card">
            <span class="card-label">原始一致率</span>
            <strong>{{ formatPercent(annotationReport.coverage?.raw_agreement_rate) }}</strong>
            <small>{{ formatCount(annotationReport.coverage?.multi_annotated_sample_count) }} 个多标注样本</small>
          </article>
        </div>

        <div class="model-evaluation-grid">
          <article v-for="(model, name) in annotationReport.models || {}" :key="name" class="model-evaluation">
            <div class="ranking-heading">
              <div>
                <span class="model-dot" :class="modelDotClass(name)"></span>
                <strong>{{ modelLabel(name) }}</strong>
              </div>
              <span>{{ formatCount(model.sample_count) }} 条有效样本</span>
            </div>
            <div class="evaluation-values">
              <div>
                <span>Accuracy</span>
                <strong>{{ formatPercent(model.accuracy) }}</strong>
              </div>
              <div>
                <span>Macro-F1</span>
                <strong>{{ formatPercent(model.macro_f1) }}</strong>
              </div>
            </div>
          </article>
        </div>

        <div class="annotation-comparison">
          <span>模型比较</span>
          <strong>预测变化 {{ formatCount(annotationReport.comparison?.prediction_change_count) }} 条</strong>
          <span>baseline 更优 {{ formatCount(annotationReport.comparison?.baseline_better_count) }}</span>
          <span>calibrated 更优 {{ formatCount(annotationReport.comparison?.calibrated_better_count) }}</span>
          <span>Accuracy 差值 {{ signedPercent(annotationReport.comparison?.accuracy_delta) }}</span>
          <span>Macro-F1 差值 {{ signedPercent(annotationReport.comparison?.macro_f1_delta) }}</span>
        </div>
      </section>
    </div>
  </section>
</template>

<script setup>
import { computed } from "vue";

const props = defineProps({
  experimentReports: {
    type: Array,
    default: () => []
  },
  annotationReports: {
    type: Array,
    default: () => []
  },
  selectedExperimentReportId: {
    type: String,
    default: ""
  },
  selectedAnnotationReportId: {
    type: String,
    default: ""
  },
  experimentReport: {
    type: Object,
    default: null
  },
  annotationReport: {
    type: Object,
    default: null
  },
  loading: {
    type: Boolean,
    default: false
  },
  error: {
    type: String,
    default: ""
  }
});

const emit = defineEmits([
  "select-experiment",
  "select-annotation",
  "retry"
]);

const experimentComparison = computed(() => props.experimentReport?.comparison || {});
const rankingModels = computed(() => experimentComparison.value.models || []);
const scoreDeltas = computed(() => experimentComparison.value.score_deltas || []);
const experimentCoverage = computed(() => {
  const coverage = experimentComparison.value.coverage || {};
  const periods = coverage.repository_periods || [];
  const dataQuality = (props.experimentReport?.items || []).reduce(
    (result, item) => {
      const audit = item.data_quality?.window_audit || {};
      result.close += Number(audit.out_of_window_close_events || 0);
      result.merge += Number(audit.out_of_window_merge_events || 0);
      return result;
    },
    { close: 0, merge: 0 }
  );
  return {
    periodTotal: periods.reduce((total, item) => total + Number(item.period_count || 0), 0),
    totalEventCount: coverage.total_event_count,
    resourceRecordCounts: coverage.resource_record_counts || {},
    emptyResourceRatio: coverage.empty_resource_ratio,
    outOfWindowCloseEvents: dataQuality.close,
    outOfWindowMergeEvents: dataQuality.merge
  };
});

const resourceSummary = computed(() => {
  const counts = experimentCoverage.value.resourceRecordCounts;
  const ordered = ["commits", "issues", "pull_requests", "contributors", "releases"];
  return ordered
    .filter((name) => counts[name] !== undefined)
    .map((name) => resourceLabel(name) + " " + formatCount(counts[name]))
    .join(" · ") || "暂无数据";
});

function modelLabel(name) {
  return name === "baseline-v1" ? "baseline-v1" : name === "calibrated-v1" ? "calibrated-v1" : name;
}

function modelDotClass(name) {
  return name === "calibrated-v1" ? "model-candidate" : "model-baseline";
}

function resourceLabel(name) {
  return {
    commits: "Commit",
    issues: "Issue",
    pull_requests: "PR",
    contributors: "Contributor",
    releases: "Release"
  }[name] || name;
}

function statusLabel(value) {
  return {
    success: "成功",
    failed: "失败",
    draft: "草稿"
  }[value] || "未知状态";
}

function statusClass(value) {
  return ["success", "failed", "draft"].includes(value) ? value : "unknown";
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

function trendClass(value) {
  return ["up", "down", "stable"].includes(value) ? value : "unknown";
}

function trendLabel(value) {
  return {
    up: "上升",
    down: "下降",
    stable: "稳定",
    unknown: "未知"
  }[trendClass(value)];
}

function formatCount(value) {
  return value === null || value === undefined || Number.isNaN(Number(value))
    ? "暂无数据"
    : Number(value).toLocaleString("zh-CN");
}

function formatScore(value) {
  return value === null || value === undefined || Number.isNaN(Number(value))
    ? "暂无"
    : Number(value).toFixed(1);
}

function formatPercent(value) {
  return value === null || value === undefined || Number.isNaN(Number(value))
    ? "暂无"
    : (Number(value) * 100).toFixed(1) + "%";
}

function signedScore(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "暂无";
  }
  const number = Number(value);
  return (number > 0 ? "+" : "") + number.toFixed(2);
}

function signedPercent(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "暂无";
  }
  const number = Number(value) * 100;
  return (number > 0 ? "+" : "") + number.toFixed(2) + " 个百分点";
}

function deltaClass(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "delta-neutral";
  }
  return Number(value) > 0 ? "delta-positive" : Number(value) < 0 ? "delta-negative" : "delta-neutral";
}

function formatDateTime(value) {
  if (!value) {
    return "暂无";
  }
  return String(value).replace("T", " ").replace("Z", "");
}

function reportWindow(report) {
  const window = report?.window;
  if (!window) {
    return "暂无";
  }
  return String(window.since || "暂无") + " 至 " + String(window.until || "暂无");
}
</script>
