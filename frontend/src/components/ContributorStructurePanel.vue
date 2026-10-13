<template>
  <section class="contributor-panel panel" aria-label="贡献结构" aria-live="polite">
    <div class="section-title-row">
      <h2>贡献结构</h2>
      <small v-if="structure">可选扩展</small>
    </div>

    <p v-if="loading">正在读取当前运行的贡献结构扩展…</p>
    <p v-else-if="notice">{{ notice }}</p>
    <template v-else>
      <p v-if="!rows.length">该运行没有可展示的月份。</p>
      <template v-else>
        <!-- 全局 table 规则带 min-width: 930px，必须像其它面板一样套一个横向滚动容器，
             否则窄屏（390px）下整页会被这张表撑出横向滚动。 -->
        <div class="contributor-table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">月份</th>
                <th scope="col">提交</th>
                <th scope="col">可辨识账号提交</th>
                <th scope="col">账号覆盖率</th>
                <th scope="col">未知作者提交</th>
                <th scope="col">Bot 提交</th>
                <th scope="col">Top-1</th>
                <th scope="col">Top-3</th>
                <th scope="col">次月留存</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in rows" :key="row.period">
                <th scope="row">{{ row.period }}</th>
                <td>{{ count(row.observed) }}</td>
                <td>{{ count(row.identifiedAccounts) }}</td>
                <td>{{ share(row.coverage) }}</td>
                <td>{{ count(row.unknownAuthors) }}</td>
                <td>{{ count(row.bots) }}</td>
                <td>{{ share(row.top1) }}</td>
                <td>{{ share(row.top3) }}</td>
                <td>{{ share(row.retention) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="contributor-note">
          集中度只统计有稳定平台账号 ID、且非已确认 bot 的提交；显示为 — 的份额表示该月没有可辨识的
          非 bot 提交或缺少可比基期，不是零集中度。本扩展不包含账号 ID、昵称、邮箱或提交内容。
        </p>
      </template>
    </template>
  </section>
</template>

<script setup>
import { computed } from "vue";

import { contributorStructureRows } from "../contributorStructure.js";

const props = defineProps({
  structure: { type: Object, default: null },
  notice: { type: String, default: "" },
  loading: Boolean
});

const rows = computed(() => contributorStructureRows(props.structure));
const count = (value) => (value === null || value === undefined ? "—" : String(value));
const share = (value) =>
  value === null || value === undefined ? "—" : `${(value * 100).toFixed(1)}%`;
</script>

<style scoped>
.contributor-panel { padding: 20px; margin: 18px 0; min-width: 0; }
.contributor-panel h2 { font-size: 18px; margin: 0; }
/* 横向滚动只留在表内：全局 table 的 min-width: 930px 不能外溢到整页。 */
.contributor-table-wrap { overflow-x: auto; margin: 12px 0; }
.contributor-panel table { width: 100%; border-collapse: collapse; margin: 0; font-size: 13px; }
.contributor-panel th, .contributor-panel td { border-bottom: 1px solid var(--line); padding: 6px 10px; text-align: right; white-space: nowrap; }
.contributor-panel thead th { color: var(--muted); font-weight: 600; }
.contributor-panel tbody th[scope="row"] { text-align: left; }
.contributor-panel p, .contributor-panel small { font-size: 13px; line-height: 1.6; }
.contributor-panel small, .contributor-note { color: var(--muted); }
.contributor-panel p, .contributor-note { overflow-wrap: anywhere; }
@media (max-width: 600px) {
  .contributor-panel { padding: 14px; }
}
</style>
