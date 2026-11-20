<template>
  <details>
    <summary>发布时间证据（UTC）</summary>
    <p v-if="evidence === null">这次运行没有可用的发布时间证据，原值为未知。</p>
    <template v-else>
      <p>口径：{{ releaseTimingBasisLabel(evidence.basis) }}；观察截至 {{ evidence.observed_at }}。只反映采集时可见的记录。</p>
      <ul>
        <li v-for="row in rows" :key="row.period">
          {{ row.period }}：最近发布 {{ row.latest_published_at ?? '未知' }}；前一次发布 {{ row.previous_published_at ?? '未知' }}。
          <span v-if="row.reason">{{ releaseTimingReasonLabel(row.reason) }}。</span>
        </li>
      </ul>
      <p>发布历史摘要：{{ evidence.history_sha256 }}。摘要不认证来源。</p>
    </template>
  </details>
</template>

<script setup>
import { computed } from "vue";
import { releaseTimingBasisLabel, releaseTimingReasonLabel } from "../proposalBatch.js";

const props = defineProps({ evidence: { type: Object, default: null } });
const rows = computed(() => props.evidence?.periods ?? [props.evidence]);
</script>

<style scoped>
p, li { overflow-wrap: anywhere; }
</style>
