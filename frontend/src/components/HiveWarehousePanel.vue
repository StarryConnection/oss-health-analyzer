<template>
  <section class="hive-section section-block">
    <div class="section-title-row">
      <div>
        <p class="section-kicker">HIVE VALIDATION</p>
        <h2>Hive 数仓一致性验证</h2>
      </div>
      <span class="provisional-tag">本地验证报告 · 只读</span>
    </div>

    <div class="hive-report-toolbar panel">
      <label class="field field-wide">
        <span>Hive 验证报告</span>
        <FluentSelect
          :model-value="selectedReportKey"
          :options="reportOptions"
          :disabled="loading || !reports.length"
          :placeholder="loading ? '正在读取 Hive 报告…' : '暂无 Hive 验证报告'"
          aria-label="Hive 验证报告"
          @update:model-value="emit('select-report', $event)"
        />
      </label>
      <button class="secondary-button hive-retry-button" type="button" :disabled="loading" @click="emit('retry')">
        <span>↻</span>
        重新读取
      </button>
      <p class="hive-source-note">仅读取 Hive v1/v2 生成的聚合 JSON；不连接 Hive，也不重算或写入数据。</p>
    </div>

    <div v-if="loading" class="state-card panel">
      <span class="spinner"></span>
      正在读取 Hive 验证报告…
    </div>
    <div v-else-if="error" class="state-card panel error-state">
      <span class="state-icon">!</span>
      <div>
        <strong>Hive 报告暂时不可用</strong>
        <p>{{ error }}</p>
      </div>
    </div>
    <div v-else-if="!reports.length" class="state-card panel empty-state">
      <span class="state-icon">⌕</span>
      <div>
        <strong>暂无 Hive 验证报告</strong>
        <p>运行 Hive 验证流程后，报告会出现在本地报告目录中。</p>
      </div>
    </div>
    <section v-else-if="report" class="hive-report-card panel">
      <div class="report-heading">
        <div>
          <p class="section-kicker">{{ report.version }} · schema v{{ report.schema_version }}</p>
          <h3>运行 {{ report.attempt_id }}</h3>
          <p class="report-subtitle">{{ (report.experiment_ids || []).join(" · ") }}</p>
        </div>
        <span class="report-status" :class="'status-' + statusClass(report.status)">
          {{ statusLabel(report.status) }}
        </span>
      </div>

      <div class="report-meta-line hive-meta-line">
        <span>生成于 {{ formatDateTime(report.generated_at) }}</span>
        <span>候选验证 · provisional={{ report.provisional }}</span>
        <span v-if="report.stack?.hive">Hive {{ report.stack.hive }}</span>
        <span v-if="report.stack?.hadoop">Hadoop {{ report.stack.hadoop }}</span>
      </div>

      <div class="hive-metric-grid">
        <article class="evidence-card">
          <span class="card-label">仓库</span>
          <strong>{{ formatCount(report.repository_count) }}</strong>
          <small>跨实验去重</small>
        </article>
        <article class="evidence-card">
          <span class="card-label">运行</span>
          <strong>{{ formatCount(report.run_count) }}</strong>
          <small>{{ formatCount(report.experiment_ids?.length) }} 个实验</small>
        </article>
        <article class="evidence-card">
          <span class="card-label">月度指标行</span>
          <strong>{{ formatCount(report.monthly_metric_rows) }}</strong>
          <small>{{ formatCount(report.summary_rows) }} 条 summary</small>
        </article>
        <article class="evidence-card">
          <span class="card-label">一致性字段</span>
          <strong>{{ formatCount(report.metric_fields?.length) }}</strong>
          <small>13 项月度指标</small>
        </article>
        <article class="evidence-card" :class="{ 'hive-metric-failed': report.comparison?.mismatch_count > 0 }">
          <span class="card-label">差异数量</span>
          <strong>{{ formatCount(report.comparison?.mismatch_count) }}</strong>
          <small>数值与源哈希校验</small>
        </article>
        <article class="evidence-card">
          <span class="card-label">源文件校验</span>
          <strong>{{ report.comparison?.source_hashes_unchanged ? "一致" : "有变化" }}</strong>
          <small>{{ report.comparison?.source_hash_count == null ? "报告未记录数量" : formatCount(report.comparison.source_hash_count) + " 个文件" }}</small>
        </article>
      </div>

      <div class="hive-result-banner" :class="verificationPassed ? 'hive-result-ok' : 'hive-result-warn'">
        <strong>{{ verificationPassed ? "一致性校验通过" : "存在校验差异" }}</strong>
        <span>{{ verificationPassed ? "Hive 离线计算结果与本地权威指标数值、源哈希完全一致。" : "请核对下方各实验与字段差异明细。" }}</span>
      </div>

      <div v-if="experimentSummaries.length" class="hive-table-block">
        <div class="report-section-heading">
          <div>
            <h4>实验范围与表记录</h4>
            <span>按实验显示窗口、运行数和暂存表行数</span>
          </div>
        </div>
        <div class="table-wrap compact-table-wrap">
          <table class="compact-table">
            <thead>
              <tr>
                <th>实验</th>
                <th>时间窗口</th>
                <th>仓库 / 运行</th>
                <th>月度行</th>
                <th>部分月份</th>
                <th>资源表记录合计</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in experimentSummaries" :key="item.experiment_id">
                <td>{{ item.experiment_id }}</td>
                <td>{{ windowLabel(item.window) }}</td>
                <td>{{ formatCount(item.repository_count) }} / {{ formatCount(item.run_count) }}</td>
                <td>{{ formatCount(item.monthly_metric_rows) }}</td>
                <td>{{ formatCount(item.partial_window_period_count) }}</td>
                <td>{{ formatCount(resourceRowTotal(item.table_record_counts)) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div v-if="repositoryRows.length" class="hive-table-block">
        <div class="report-section-heading">
          <div>
            <h4>仓库运行明细</h4>
            <span>仅显示聚合记录数，不包含事件原文或本地路径</span>
          </div>
        </div>
        <div class="table-wrap compact-table-wrap">
          <table class="compact-table">
            <thead>
              <tr>
                <th>实验</th>
                <th>仓库</th>
                <th>运行 ID</th>
                <th>月份</th>
                <th>部分月份</th>
                <th>Commit</th>
                <th>Issue</th>
                <th>PR</th>
                <th>Release</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in repositoryRows" :key="item.experiment_id + item.repo + item.source_run_id">
                <td>{{ item.experiment_id }}</td>
                <td>{{ item.repo }}</td>
                <td>{{ item.source_run_id }}</td>
                <td>{{ formatCount(item.period_count) }}</td>
                <td>{{ item.partial_window_periods?.join("、") || "无" }}</td>
                <td>{{ formatCount(item.table_record_counts?.commits) }}</td>
                <td>{{ formatCount(item.table_record_counts?.issues) }}</td>
                <td>{{ formatCount(item.table_record_counts?.pull_requests) }}</td>
                <td>{{ formatCount(item.table_record_counts?.releases) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div v-if="yearlyTableRows.length" class="hive-table-block">
        <div class="report-section-heading">
          <div>
            <h4>v1 按年度表记录数</h4>
            <span>旧版年度分区报告摘要</span>
          </div>
        </div>
        <div class="table-wrap compact-table-wrap">
          <table class="compact-table">
            <thead><tr><th>数据表</th><th v-for="year in reportYears" :key="year">{{ year }}</th></tr></thead>
            <tbody>
              <tr v-for="row in yearlyTableRows" :key="row.name">
                <td>{{ row.label }}</td>
                <td v-for="year in reportYears" :key="year">{{ formatCount(row.counts[year]) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  </section>
</template>

<script setup>
import { computed } from "vue";
import FluentSelect from "./FluentSelect.vue";

const props = defineProps({
  reports: { type: Array, default: () => [] },
  selectedReportKey: { type: String, default: "" },
  report: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  error: { type: String, default: "" }
});

const emit = defineEmits(["select-report", "retry"]);
const reportOptions = computed(() => props.reports.map((item) => ({
  value: item.version + "/" + item.report_id,
  label: item.version + " · " + item.report_id + " · " + statusLabel(item.status)
})));
const experimentSummaries = computed(() => props.report?.experiment_summaries || []);
const repositoryRows = computed(() => props.report?.repository_summaries || []);
const verificationPassed = computed(() =>
  props.report?.status === "success" &&
  props.report?.comparison?.mismatch_count === 0 &&
  props.report?.comparison?.source_hashes_unchanged === true
);
const reportYears = computed(() => Object.keys(props.report?.table_counts?.commits || {}).sort());
const yearlyTableRows = computed(() => {
  const tables = props.report?.table_counts || {};
  return Object.keys(tables).map((name) => ({
    name,
    label: tableLabel(name),
    counts: tables[name] || {}
  }));
});

function tableLabel(value) {
  return {
    commits: "Commit",
    issues: "Issue",
    pull_requests: "Pull Request",
    contributors: "Contributor",
    releases: "Release",
    run_summaries: "运行摘要",
    monthly_metrics: "月度指标"
  }[value] || value;
}

function resourceRowTotal(counts = {}) {
  return ["commits", "issues", "pull_requests", "contributors", "releases"].reduce(
    (total, key) => total + Number(counts[key] || 0),
    0
  );
}

function statusLabel(value) {
  return value === "success" ? "成功" : value === "failed" ? "失败" : "未知状态";
}

function statusClass(value) {
  return value === "success" || value === "failed" ? value : "unknown";
}

function formatCount(value) {
  return value === null || value === undefined || Number.isNaN(Number(value))
    ? "暂无数据"
    : Number(value).toLocaleString("zh-CN");
}

function formatDateTime(value) {
  return value ? String(value).replace("T", " ").replace("Z", " UTC") : "暂无";
}

function windowLabel(window) {
  return window ? String(window.since || "") + " 至 " + String(window.until || "") : "暂无";
}
</script>
