<template>
  <details>
    <summary>Issue 历史证据（UTC）</summary>
    <p v-if="!evidence">{{ ISSUE_HISTORY_UNKNOWN }}</p>
    <template v-else>
      <p>公开 GitHub 仓库可见的 Issue 历史。观察截至 {{ evidence.observed_at }}。</p>
      <p v-if="showCohort">{{ evidence.cohort_basis ? ISSUE_COHORT_HELP : ISSUE_COHORT_UNKNOWN }}</p>
      <ul>
        <li v-for="row in evidence.periods" :key="row.period">
          {{ describeIssueMonth(row) }}
          <div v-if="showCohort && row.cohort">{{ describeIssueCohort(row) }}</div>
        </li>
      </ul>
    </template>
  </details>
</template>

<script setup>
import { describeIssueMonth, describeIssueCohort, ISSUE_COHORT_HELP, ISSUE_COHORT_UNKNOWN, ISSUE_HISTORY_UNKNOWN } from "../proposalBatch.js";

defineProps({ evidence: { type: Object, default: null }, showCohort: Boolean });
</script>
