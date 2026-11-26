<template>
  <section class="insight-panel panel" aria-label="洞察摘要" aria-live="polite">
    <div class="section-title-row"><h2>洞察摘要</h2><small v-if="summary">{{ summary.ruleVersion }}</small></div>
    <p v-if="loading">正在生成当前区间的指标洞察…</p>
    <template v-else>
      <p>{{ insightStateMessage(summary) }}</p>
      <article v-for="fact in summary?.facts || []" :key="fact.ruleId + (fact.subject.metric || fact.subject.modelId)">
        <h3>{{ insightFactText(fact) }}</h3>
        <p class="insight-basis">规则 {{ fact.ruleId }} · 点击月份可跳转至对应明细或评分解释。</p>
        <div class="insight-months" aria-label="逐月证据跳转">
          <button v-for="(period, index) in fact.periods" :key="period" type="button" class="secondary-button compact"
            :aria-label="`查看 ${period} 的${insightSubjectLabel(fact.subject)}依据`"
            @click="emit('evidence', { summary, fact, period })">{{ period }}：{{ fact.values[index] }}</button>
        </div>
        <p v-for="code in fact.limitationCodes" :key="code" class="insight-basis">{{ insightLimitationLabel(code) }}。</p>
        <details><summary>查看逐月证据与历史参数</summary><pre>{{ JSON.stringify(fact.evidence, null, 2) }}</pre></details>
      </article>
      <details v-if="summary?.limitations?.length" :open="!summary.facts.length">
        <summary>未满足的条件与限制（{{ summary.limitations.length }} 项）</summary>
        <ul><li v-for="(item, index) in summary.limitations" :key="index">{{ insightSubjectLabel(item.subject) }}{{ item.period ? ` · ${item.period}` : '' }}：{{ insightLimitationLabel(item.code) }}。</li></ul>
      </details>
    </template>
  </section>
</template>

<script setup>
import { insightFactText, insightStateMessage, insightSubjectLabel, insightLimitationLabel } from "../insightPresentation.js";
defineProps({ summary: { type: Object, default: null }, loading: Boolean });
const emit = defineEmits(["evidence"]);
</script>

<style scoped>
.insight-panel { padding: 20px; margin: 18px 0; min-width: 0; }
.insight-panel h2 { font-size: 18px; margin: 0; }
.insight-panel h3 { font-size: 14px; margin: 0 0 8px; }
.insight-panel p, .insight-panel li, .insight-panel summary { font-size: 13px; line-height: 1.6; }
.insight-panel article { border-top: 1px solid var(--line); padding: 15px 0; }
.insight-panel small, .insight-basis { color: var(--muted); }
.insight-months { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0; }
.insight-panel pre { max-height: 300px; overflow: auto; font-size: 11px; white-space: pre-wrap; }
.insight-panel h3, .insight-panel p, .insight-panel li { overflow-wrap: anywhere; }
.insight-panel summary { cursor: pointer; }
.insight-panel summary:focus-visible { outline: 3px solid rgba(0, 120, 212, 0.45); }
@media (max-width: 600px) { .insight-panel { padding: 14px; } }
</style>
