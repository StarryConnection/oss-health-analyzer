<template>
  <details>
    <summary>PR 合并月证据（UTC）</summary>
    <p v-if="!evidence">{{ PR_MERGE_UNKNOWN }}</p>
    <template v-else>
      <p>统计范围为公开搜索索引。观察时点 {{ evidence.observed_at }}。</p>
      <ul><li v-for="row in evidence.periods" :key="row.period">{{ describePrMergeMonth(row) }}</li></ul>
    </template>
  </details>
</template>

<script setup>
import { describePrMergeMonth, PR_MERGE_UNKNOWN } from "../proposalBatch.js";

defineProps({ evidence: { type: Object, default: null } });
</script>
