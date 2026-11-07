<template>
  <details class="score-explanation panel">
    <summary :aria-label="`${modelLabel} 评分解释，按 Enter 或空格展开或收起`">
      <span>评分解释</span>
      <span class="score-model">{{ displayedModel }}</span>
    </summary>

    <div class="score-explanation-body" aria-live="polite">
      <p v-if="loading" class="score-state">正在读取该模型的评分解释…</p>
      <p v-else-if="error" class="score-state error" role="alert">{{ error }}</p>
      <p v-else-if="!explanation" class="score-state">当前运行没有可用的评分解释。</p>
      <template v-else>
        <div class="score-explanation-meta">
          <span>模型配置来源：{{ configurationSourceLabel }}</span>
          <span v-if="explanation.version">解释版本：{{ explanation.version }}</span>
          <span v-if="isCandidateModel" class="provisional-badge">candidate-v1 · 未完成真实校准</span>
          <span v-if="explanation.provisional === true" class="provisional-badge">暂定结果</span>
          <span v-else-if="explanation.provisional === false">非暂定标记</span>
          <span v-else>暂定状态未提供</span>
        </div>
        <ul v-if="explanation.limitations?.length" class="score-limitations">
          <li v-for="(limitation, index) in explanation.limitations" :key="index">{{ scoreExplanationMessage(limitation) }}</li>
        </ul>
        <p class="score-state">下列解释按月展示。当前范围总分是月度分数的平均值，不把月度贡献直接相加作为区间总分。</p>
        <p class="score-state">证据与质量必须分开：输入、来源和有效权重只能说明分数如何形成；来源完整不代表评分准确，缺失不补零。当前仍缺独立真人参考，评分质量未验证；未启用 candidate-v2，也未更改默认模型。</p>

        <p v-if="!periods.length" class="score-state">当前范围没有可展示的月度解释。</p>
        <article v-for="row in periods" :key="row.key" :id="`${modelLabel}-period-${row.period}`" tabindex="-1" class="score-period">
          <h3>{{ row.periodLabel }}</h3>
          <p v-if="isCandidateModel && row.candidateEvidence" class="score-state">可用原始权重：{{ formatNumber(row.candidateEvidence.available_weight) }}；内嵌门槛：{{ formatNumber(healthDocument?.model?.candidate_scoring?.minimum_weight) }}。这是证据覆盖，不是准确率、概率或置信区间。</p>
          <p v-if="row.available === false" class="score-state">{{ scoreExplanationMessage(row.reason) }}</p>
          <template v-else>
            <dl class="score-totals">
              <div><dt>月度总分</dt><dd>{{ formatNumber(row.score) }}</dd></div>
              <div><dt>贡献合计</dt><dd>{{ formatNumber(row.contribution_sum) }}</dd></div>
              <div><dt>舍入差额</dt><dd>{{ formatNumber(row.rounding_difference) }}</dd></div>
            </dl>

            <div v-if="row.inputs?.length" class="score-data-group">
              <h4>输入指标</h4>
              <dl class="score-data-list">
                <div v-for="input in row.inputs" :key="input.key">
                  <dt>{{ input.label || metricLabel(input.key) }}</dt>
                  <dd>
                    <strong>{{ input.available === false && !isCandidateModel ? "不可用" : formatNumber(input.value, input.unit) }}</strong>
                    <small>
                      <span v-if="input.available === false && isCandidateModel">该输入未参与评分</span>
                      <span v-if="input.score !== null && input.score !== undefined">模型输入 {{ formatNumber(input.score) }}</span>
                      <span v-if="input.reference !== null && input.reference !== undefined"> · 参考量 {{ formatNumber(input.reference, input.unit) }}</span>
                      <span v-else-if="input.cap !== null && input.cap !== undefined"> · 封顶 {{ formatNumber(input.cap, input.unit) }}</span>
                      <span v-if="input.sample_count !== null && input.sample_count !== undefined"> · 样本数 {{ formatNumber(input.sample_count) }}</span>
                      <span v-if="input.rule"> · {{ input.rule }}</span>
                      <span v-if="input.reason && isCandidateModel"> · {{ candidateInputReason(input.reason) }}</span>
                    </small>
                  </dd>
                </div>
              </dl>
            </div>

            <div v-if="row.components?.length" class="score-data-group">
              <h4>分项与贡献</h4>
              <div class="score-table-wrap">
                <table class="score-table">
                  <thead>
                    <tr><th>分项</th><th>分项得分</th><th>配置权重</th><th>有效权重</th><th>贡献</th></tr>
                  </thead>
                  <tbody>
                    <tr v-for="component in row.components" :key="component.key">
                      <th scope="row">{{ component.label || componentLabel(component.key) }}</th>
                      <td>{{ component.available === false ? "不可用" : formatNumber(component.score) }}</td>
                      <td>{{ formatNumber(component.configured_weight) }}</td>
                      <td>{{ formatNumber(component.effective_weight) }}</td>
                      <td>{{ formatNumber(component.contribution) }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

            <div v-if="row.change" class="score-change">
              <p v-if="!row.change.previous_period" class="score-state">首期没有上月可比变化。</p>
              <template v-else>
                <p>
                  与 {{ row.change.previous_period }} 相比，月度总分变化 {{ formatSigned(row.change.score_delta) }}。
                  <span v-if="row.change.weight_redistributed">可用分项发生变化，模型已重分配有效权重。</span>
                </p>
                <div v-if="row.change.components?.length" class="score-table-wrap">
                  <table class="score-table">
                    <thead>
                      <tr><th>分项</th><th>上月贡献</th><th>本月贡献</th><th>贡献变化</th><th>上月有效权重</th><th>本月有效权重</th><th>权重变化</th></tr>
                    </thead>
                    <tbody>
                      <tr v-for="change in row.change.components" :key="change.key">
                        <th scope="row">{{ change.label || componentLabel(change.key) }}</th>
                        <td>{{ formatNumber(change.previous_contribution) }}</td>
                        <td>{{ formatNumber(change.current_contribution) }}</td>
                        <td>{{ formatSigned(change.delta) }}</td>
                        <td>{{ change.previous_available ? formatNumber(change.previous_effective_weight) : "不可用" }}</td>
                        <td>{{ change.current_available ? formatNumber(change.current_effective_weight) : "不可用" }}</td>
                        <td>{{ formatSigned(change.effective_weight_delta) }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <p class="score-state">舍入差额变化：{{ formatSigned(row.change.rounding_delta) }}</p>
              </template>
            </div>
          </template>
          <div v-if="row.historyBasis" class="score-data-group candidate-history-basis">
            <h4>保存的历史活动基期（不混入当前月分）</h4>
            <p v-if="row.historyBasis.reason" class="score-state">
              暂无可用基期：{{ historyBasisReason(row.historyBasis.reason) }}
            </p>
            <template v-else>
              <p class="score-state">历史月份：{{ row.historyBasis.periods.join("、") || "无可用月份" }}</p>
              <div class="score-table-wrap">
                <table class="score-table">
                  <thead><tr><th scope="col">历史月份</th><th scope="col">活动分</th></tr></thead>
                  <tbody>
                    <tr v-for="(period, index) in row.historyBasis.periods" :key="period">
                      <th scope="row">{{ period }}</th>
                      <td>{{ formatNumber(row.historyBasis.activity_scores[index]) }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <dl class="score-totals">
                <div><dt>历史活动分中位数</dt><dd>{{ formatNumber(row.historyBasis.median) }}</dd></div>
                <div><dt>当前活动分与基期差值</dt><dd>{{ formatSigned(row.historyBasis.difference) }}</dd></div>
              </dl>
            </template>
          </div>
        </article>
      </template>
    </div>
  </details>
</template>

<script setup>
import { computed } from "vue";
import { scoreExplanationMessage } from "../workspace.js";

const props = defineProps({
  modelLabel: { type: String, default: "健康度模型" },
  pullRequestLabel: { type: String, default: "PR" },
  explanation: { type: Object, default: null },
  healthDocument: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  error: { type: String, default: "" }
});

const metricLabels = {
  commit_count: "Commit 数",
  issue_opened_count: "Issue 创建数",
  issue_closed_count: "Issue 关闭数",
  pr_opened_count: "PR 创建数",
  pr_closed_count: "PR 关闭数",
  pr_merged_count: "PR 合并数",
  pr_merge_rate: "PR 合并率",
  active_contributor_count: "活跃贡献者数",
  release_count: "Release 数",
  issue_closed_duration_sample_count: "Issue 时长样本数",
  issue_closed_median_days: "Issue 关闭时长中位数",
  pr_merged_duration_sample_count: "PR 时长样本数",
  pr_merged_median_days: "PR 合并时长中位数"
};

const componentLabels = {
  activity: "活跃度",
  collaboration: "协作度",
  responsiveness: "响应度"
};

const isCandidateModel = computed(() =>
  props.modelLabel === "candidate-v1" || props.explanation?.model_id === "candidate-v1"
);

const periods = computed(() => {
  const healthByPeriod = new Map((Array.isArray(props.healthDocument?.periods)
    ? props.healthDocument.periods : []).map(row => [row?.period, row]));
  return (Array.isArray(props.explanation?.periods) ? props.explanation.periods : []).map((row, index) => ({
    ...row,
    key: String(row?.period || index),
    periodLabel: row?.period || `第 ${index + 1} 个月`,
    candidateEvidence: healthByPeriod.get(row?.period)?.evidence || null,
    historyBasis: healthByPeriod.get(row?.period)?.evidence?.history_basis || null
  }));
});

const displayedModel = computed(() => {
  const value = props.explanation?.model_id;
  return value === "baseline-v1" || value === "calibrated-v1" ? value : props.modelLabel;
});

const configurationSourceLabel = computed(() => {
  if (props.explanation?.configuration_source === "embedded") {
    return "该结果内嵌配置";
  }
  return "未说明";
});

function metricLabel(key) {
  const label = metricLabels[key] || "其他指标";
  return props.pullRequestLabel === "MR" ? label.replaceAll("PR", "MR") : label;
}

function componentLabel(key) {
  return componentLabels[key] || "其他分项";
}

function candidateInputReason(reason) {
  const labels = {
    source_metadata_unavailable: "来源元数据未知，不能据观测值推断完整评分。",
    source_window_invalid: "来源时间窗口无效。",
    partial_month_window: "月份仅部分位于来源窗口内。",
    outside_requested_window: "月份位于来源请求窗口之外。",
    resource_evidence_missing: "缺少所需资源证据。",
    resource_unavailable: "来源未提供所需资源。",
    collection_incomplete: "资源采集不完整。",
    pagination_drift_unknown: "分页续采期间远端数据可能变化，完整性未知。",
    processing_incomplete: "资源处理不完整。",
    invalid_records_excluded: "处理阶段存在无效记录。",
    metric_missing: "指标值缺失；不按零处理。",
    insufficient_samples: "时长或合并率样本不足。",
    duration_metric_missing: "耗时值或样本数缺失。",
    active_identity_metric_missing: "没有可用的月活身份计数。",
    evidence_unavailable: "所需证据不可用。"
  };
  return labels[reason] || "该输入证据不可用；请结合 null、样本数和来源状态阅读。";
}

function historyBasisReason(reason) {
  const labels = {
    insufficient_history: "此前不足 3 个完整且连续的历史月份。",
    history_gap: "历史月份不连续，未跨断月拼接基期。",
    history_evidence_missing: "历史月份缺少已保存的活动证据。",
    activity_unavailable: "历史活动分不可用。",
    input_signature_mismatch: "历史输入口径与当前月份不一致。"
  };
  return labels[reason] || "历史基期证据不足，未计算差值。";
}

function formatSigned(value) {
  if (value === null || value === undefined || value === "") {
    return "不可比";
  }
  const formatted = formatNumber(value);
  return Number(value) > 0 ? `+${formatted}` : formatted;
}

function formatNumber(value, unit = "") {
  if (value === null || value === undefined || value === "") {
    return "无可用值";
  }
  const formatted = String(value);
  return unit ? `${formatted} ${unit}` : formatted;
}
</script>

<style scoped>
.score-explanation {
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--panel);
}

.score-explanation summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  min-height: 48px;
  padding: 13px 18px;
  color: var(--navy);
  cursor: pointer;
  font-size: 13px;
  font-weight: 800;
}

.score-explanation summary:focus-visible {
  outline: 3px solid rgba(0, 120, 212, 0.45);
  outline-offset: 2px;
}

.score-model {
  color: var(--muted);
  font-size: 11px;
  font-weight: 600;
}

.score-explanation-body {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
  gap: 14px;
  padding: 0 18px 18px;
}

.score-explanation-meta,
.score-totals {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin: 0;
  color: var(--muted);
  font-size: 11px;
}

.score-limitations {
  display: grid;
  gap: 4px;
  margin: 0;
  padding-left: 18px;
  color: var(--muted);
  font-size: 11px;
  line-height: 1.5;
}

.provisional-badge {
  color: #9b5700;
  font-weight: 800;
}

.score-state,
.score-change {
  margin: 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.6;
}

.score-state.error {
  color: #a4262c;
}

.score-period {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
  gap: 10px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}

.score-period h3,
.score-data-group h4 {
  margin: 0;
  color: var(--ink);
  font-size: 12px;
}

.score-totals > div {
  display: flex;
  gap: 5px;
}

.score-totals dt,
.score-data-list dt {
  color: var(--muted);
}

.score-totals dd {
  margin: 0;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
  font-weight: 700;
}

.score-data-group {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
  gap: 7px;
}

.score-data-list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
  gap: 6px;
  margin: 0;
}

.score-data-list > div {
  display: grid;
  grid-template-columns: minmax(130px, 0.8fr) minmax(0, 1.2fr);
  gap: 12px;
  padding: 7px 9px;
  border-radius: 8px;
  background: var(--surface);
  font-size: 11px;
}

.score-data-list dd {
  display: grid;
  gap: 3px;
  min-width: 0;
  margin: 0;
  color: var(--ink);
}

.score-data-list strong {
  font-variant-numeric: tabular-nums;
}

.score-data-list small {
  color: var(--muted);
  line-height: 1.5;
}

.score-change strong {
  color: var(--ink);
}

.score-change p {
  margin: 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.6;
}

.score-table-wrap {
  max-width: 100%;
  overflow-x: auto;
}

.score-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 11px;
  text-align: left;
}

.score-table th,
.score-table td {
  padding: 7px 9px;
  border-bottom: 1px solid var(--line);
  white-space: nowrap;
}

.score-table thead th {
  color: var(--muted);
  font-weight: 700;
}

.score-table tbody th {
  color: var(--ink);
  font-weight: 700;
}

.score-table td {
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}

@media (max-width: 560px) {
  .score-explanation summary {
    padding: 12px 14px;
  }

  .score-explanation-body {
    padding: 0 14px 14px;
  }

  .score-data-list > div {
    grid-template-columns: 1fr;
    gap: 4px;
  }
}
</style>
