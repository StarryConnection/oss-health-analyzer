<template>
  <details><summary>提交活动证据（UTC）</summary>
    <p v-if="!evidence">这次运行没有提交活动证据，原值为未知。</p>
    <template v-else><p>提交时间口径：{{ commitTimeBasisLabel(evidence.commit_time_basis) }}；处理后提交摘要：{{ evidence.processed_commits_sha256 }}。</p>
      <ul><li v-for="row in evidence.periods" :key="row.period">{{ describeCommitActivity(row) }}</li></ul>
    </template>
  </details>
</template>
<script setup>
import { commitTimeBasisLabel, describeCommitActivity } from "../proposalBatch.js";
defineProps({ evidence: { type: Object, default: null } });
</script>

<style scoped>
details { overflow-wrap: anywhere; }
li + li { margin-top: 0.45rem; }
</style>
