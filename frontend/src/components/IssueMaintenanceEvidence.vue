<template>
  <details>
    <summary>Issue 历史证据（UTC）</summary>
    <p v-if="!evidence">{{ ISSUE_HISTORY_UNKNOWN }}</p>
    <template v-else>
      <p>公开 GitHub 仓库可见的 Issue 历史。观察截至 {{ evidence.observed_at }}。</p>
      <ul><li v-for="row in evidence.periods" :key="row.period">{{ describeIssueMonth(row) }}</li></ul>
    </template>
  </details>
</template>

<script setup>
import { describeIssueMonth, ISSUE_HISTORY_UNKNOWN } from "../proposalBatch.js";

defineProps({ evidence: { type: Object, default: null } });
</script>
