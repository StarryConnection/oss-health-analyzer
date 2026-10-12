<template>
  <section class="coverage-panel panel" aria-labelledby="coverage-title" aria-live="polite">
    <div class="coverage-heading">
      <div>
        <p class="section-kicker">DATA COVERAGE</p>
        <h2 id="coverage-title">数据覆盖与统计限制</h2>
      </div>
      <span class="coverage-status" :class="`coverage-${status}`">{{ statusLabel }}</span>
    </div>

    <p v-if="loading" class="coverage-message">正在读取来源窗口和完整性证据…</p>
    <p v-else-if="error" class="coverage-message" role="alert">{{ error }}</p>
    <template v-else>
      <p class="coverage-message">
        <template v-if="coverage?.requested_window">
          请求窗口（UTC，左闭右开）：{{ coverage.requested_window.start || "未知" }} 至 {{ coverage.requested_window.end_exclusive || "未知" }}。
        </template>
        <template v-else>{{ message }}</template>
      </p>
      <ul v-if="limitations.length" class="coverage-details">
        <li v-for="(detail, index) in limitations" :key="index">{{ detail }}</li>
      </ul>
      <div v-if="periods.length" class="coverage-periods" aria-label="逐月覆盖情况">
        <article v-for="row in periods" :key="row.period" class="coverage-period">
          <div>
            <strong>{{ row.period }}</strong>
            <span class="coverage-period-status">{{ coverageWindowStatusLabel(row.window_status) }}</span>
          </div>
          <span class="coverage-period-result">{{ row.has_metrics ? "已有月度指标行" : "没有月度指标行" }}</span>
          <span v-if="row.status && row.status !== row.window_status" class="coverage-period-result">月份状态：{{ periodStatusLabel(row.status) }}</span>
          <ul v-if="row.reasons?.length">
            <li v-for="(reason, index) in row.reasons" :key="index">{{ evidenceLabel(reason) }}</li>
          </ul>
        </article>
      </div>
      <div v-if="resourceRows.length" class="coverage-resources">
        <span v-for="row in resourceRows" :key="row.key">
          {{ row.label }}：{{ row.detail }}
        </span>
      </div>
      <div v-if="provenanceRows.length" class="coverage-provenance">
        <strong>资源快照来源</strong>
        <p>复用保留原快照时间；复用时间不表示重新采集，也不保证数据已更新。</p>
        <ul>
          <li v-for="row in provenanceRows" :key="row.key">{{ row.label }}：{{ row.detail }}</li>
        </ul>
      </div>
    </template>
  </section>
</template>

<script setup>
import { computed } from "vue";
import {
  coverageEvidenceLabel,
  coverageResourceRows,
  resourceProvenanceRows,
  coverageWindowStatusLabel
} from "../workspace.js";

const props = defineProps({
  coverage: { type: Object, default: null },
  resourceProvenance: { type: Object, default: null },
  pullRequestLabel: { type: String, default: "PR" },
  message: { type: String, default: "当前运行没有可核验的来源完整性说明。" },
  loading: { type: Boolean, default: false },
  error: { type: String, default: "" }
});

const statusLabels = { full: "覆盖完整", partial: "部分覆盖", missing: "缺少覆盖", unknown: "完整性未知" };
const knownStatuses = new Set(Object.keys(statusLabels));
const status = computed(() => !props.loading && knownStatuses.has(props.coverage?.status) ? props.coverage.status : "unknown");
const statusLabel = computed(() => props.loading ? "正在读取" : statusLabels[status.value]);
const periods = computed(() => Array.isArray(props.coverage?.periods) ? props.coverage.periods : []);
const limitations = computed(() =>
  Array.isArray(props.coverage?.limitations)
    ? props.coverage.limitations.map((value) => coverageEvidenceLabel(value, props.pullRequestLabel))
    : []
);
const resourceRows = computed(() => coverageResourceRows(props.coverage?.resources, props.pullRequestLabel));
const provenanceRows = computed(() => resourceProvenanceRows(props.resourceProvenance, props.pullRequestLabel));

function periodStatusLabel(value) {
  if (!knownStatuses.has(value)) {
    return statusLabels.unknown;
  }
  return statusLabels[value];
}

function evidenceLabel(evidence) {
  return coverageEvidenceLabel(evidence, props.pullRequestLabel);
}
</script>

<style scoped>
.coverage-panel {
  display: grid;
  gap: 10px;
  padding: 18px 20px;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--panel);
}

.coverage-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.coverage-heading h2 {
  margin: 0;
  color: var(--navy);
  font-size: 16px;
}

.section-kicker {
  margin: 0 0 5px;
  color: var(--blue);
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.14em;
}

.coverage-status {
  flex: 0 0 auto;
  padding: 6px 10px;
  border: 1px solid var(--line);
  border-radius: 999px;
  color: var(--muted);
  font-size: 11px;
  font-weight: 800;
}

.coverage-full {
  border-color: rgba(16, 124, 16, 0.24);
  background: rgba(16, 124, 16, 0.08);
  color: #107c10;
}

.coverage-partial {
  border-color: rgba(202, 112, 0, 0.25);
  background: rgba(202, 112, 0, 0.08);
  color: #9b5700;
}

.coverage-missing {
  border-color: rgba(196, 43, 28, 0.25);
  background: rgba(196, 43, 28, 0.08);
  color: #a4262c;
}

.coverage-message,
.coverage-details {
  margin: 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.65;
}

.coverage-provenance {
  min-width: 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.65;
  overflow-wrap: anywhere;
}
.coverage-provenance p { margin: 4px 0; }
.coverage-provenance ul { margin: 6px 0 0; padding-left: 19px; }

.coverage-periods {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 190px), 1fr));
  gap: 8px;
}

.coverage-period {
  min-width: 0;
  padding: 9px 11px;
  border-radius: 9px;
  background: var(--surface);
  color: var(--muted);
  font-size: 11px;
}

.coverage-period > div {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 5px 12px;
}

.coverage-period strong {
  color: var(--ink);
}

.coverage-period ul {
  display: grid;
  gap: 3px;
  margin: 6px 0 0;
  padding-left: 17px;
}

.coverage-period-status {
  font-weight: 700;
}

.coverage-period-result {
  display: block;
  margin-top: 4px;
  color: var(--muted);
}

.coverage-resources {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  color: var(--muted);
  font-size: 11px;
}

.coverage-details {
  display: grid;
  gap: 4px;
  padding-left: 19px;
}

@media (max-width: 560px) {
  .coverage-panel {
    padding: 15px;
  }

  .coverage-heading {
    align-items: flex-start;
  }
}
</style>
