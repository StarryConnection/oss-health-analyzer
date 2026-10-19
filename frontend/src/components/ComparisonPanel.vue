<template>
  <section class="comparison-panel" aria-labelledby="comparison-title">
    <header class="comparison-heading">
      <div>
        <p class="section-kicker">RUN COMPARISON</p>
        <h2 id="comparison-title">分析运行比较</h2>
        <p>只读取已完成运行的本地成果。缺失、null 和完整的 0 分开显示；比较结果不自动给仓库排名。</p>
      </div>
      <button
        v-if="exportAvailable"
        class="secondary-button"
        type="button"
        :disabled="!canExport"
        @click="exportComparison"
      >
        导出比较快照
      </button>
    </header>

    <div class="comparison-controls">
      <fieldset class="comparison-mode">
        <legend>比较方式</legend>
        <label>
          <input
            type="radio"
            name="comparison-mode"
            value="repositories"
            :checked="mode === 'repositories'"
            @change="changeMode('repositories')"
          >
          不同仓库
        </label>
        <label>
          <input
            type="radio"
            name="comparison-mode"
            value="runs"
            :checked="mode === 'runs'"
            @change="changeMode('runs')"
          >
          同一仓库的不同运行
        </label>
      </fieldset>

      <fieldset class="comparison-window">
        <legend>UTC 月份窗口</legend>
        <label>
          <span>起始月</span>
          <input
            type="month"
            :value="startPeriod"
            aria-label="比较窗口起始月份"
            @input="startPeriod = $event.target.value"
          >
        </label>
        <span class="window-separator" aria-hidden="true">至</span>
        <label>
          <span>结束月</span>
          <input
            type="month"
            :value="endPeriod"
            aria-label="比较窗口结束月份"
            @input="endPeriod = $event.target.value"
          >
        </label>
        <button
          class="text-button"
          type="button"
          :disabled="!startPeriod && !endPeriod"
          @click="clearWindow"
        >
          清除窗口
        </button>
      </fieldset>
    </div>

    <p v-if="windowError" class="comparison-alert" role="alert">{{ windowError }}</p>

    <section class="comparison-selection" aria-labelledby="comparison-selection-title">
      <div class="comparison-subheading">
        <div>
          <h3 id="comparison-selection-title">选择运行</h3>
          <p>{{ modeDescription }}</p>
        </div>
        <button
          v-if="mode === 'repositories'"
          ref="addButton"
          class="secondary-button compact"
          type="button"
          :disabled="slots.length >= MAX_REPOSITORY_ITEMS"
          @click="addSlot"
        >
          添加仓库
        </button>
      </div>

      <div class="comparison-slots">
        <article v-for="(slot, index) in slots" :key="slot.id" class="comparison-slot">
          <label :for="slot.id">{{ mode === 'runs' ? `运行 ${index + 1}` : `仓库 ${index + 1}` }}</label>
          <select
            :id="slot.id"
            :ref="element => setSelectRef(slot.id, element)"
            :value="slot.runIdentity"
            :disabled="!trustedWorkspaceId || candidateOptions(index).length === 0"
            @change="chooseRun(index, $event.target.value)"
          >
            <option value="">选择一个已有运行…</option>
            <option
              v-for="candidate in candidateOptions(index)"
              :key="candidate.key"
              :value="candidate.key"
              :title="candidateOptionLabel(candidate.run)"
            >
              {{ candidateOptionLabel(candidate.run) }}
            </option>
          </select>
          <button
            class="text-button comparison-remove"
            type="button"
            :aria-label="mode === 'runs' ? `清空运行 ${index + 1}` : `移除仓库 ${index + 1}`"
            @click="removeSlot(index)"
          >
            {{ mode === 'runs' ? '清空' : '移除' }}
          </button>
        </article>
      </div>

      <p v-if="!candidateRows.length" class="comparison-hint" role="status">
        当前工作区没有可用于比较的已验证运行。
      </p>
      <p v-else-if="!trustedWorkspaceId" class="comparison-hint" role="status">
        当前工作区身份尚未确认，暂不读取比较成果。
      </p>
      <p v-else-if="selectionConflict" class="comparison-alert" role="alert">
        {{ selectionConflict }}
      </p>
      <p v-else class="comparison-hint" role="status">
        {{ selectionGuidance }}
      </p>
    </section>

    <section v-if="loaderState.items.length" class="comparison-loads" aria-label="逐项读取状态" aria-live="polite">
      <h3>读取状态</h3>
      <div class="comparison-load-grid">
        <article
          v-for="item in loaderState.items"
          :key="item.runIdentity"
          class="comparison-load-card"
          :class="`load-${item.status}`"
        >
          <div class="comparison-load-heading">
            <div>
              <h4>{{ runHeading(item.run) }}</h4>
              <p>{{ originalRunIdentity(item.run) }}</p>
            </div>
            <span class="comparison-state" :class="`state-${item.status}`">{{ loadStatusLabel(item.status) }}</span>
          </div>
          <p v-if="item.status === 'error'" class="comparison-error" role="alert">
            {{ item.error?.message || '该运行成果读取失败。' }}
          </p>
          <button
            v-if="item.status === 'error'"
            class="secondary-button compact"
            type="button"
            :aria-label="`重试读取 ${runHeading(item.run)}`"
            @click="retryItem(item.runIdentity)"
          >
            重试此项
          </button>
          <template v-if="item.snapshot">
            <div class="comparison-load-meta">
              <span>覆盖：{{ coverageLabel(item.snapshot.coverage?.status) }}</span>
              <span>健康结果：{{ healthAvailability(item.snapshot) }}</span>
              <span>candidate-v1：{{ candidateHealthAvailability(item.snapshot) }}</span>
              <span>Commit 时间口径：{{ commitTimeBasisFor(item.snapshot).label }}</span>
              <span>来源口径：{{ sourceBasisLabel(sourceBasisFor(item.runIdentity)) }}</span>
            </div>
            <div v-if="resourceRows(item.snapshot).length" class="comparison-resource-list">
              <span v-for="resource in resourceRows(item.snapshot)" :key="resource.key">
                {{ resource.label }}：{{ resource.detail }}
              </span>
            </div>
            <p v-if="repositoryAlias(item.run) || runNote(item.run) || repositoryFavorite(item.run)" class="comparison-user-metadata">
              <strong v-if="repositoryAlias(item.run)">{{ repositoryAlias(item.run) }}</strong>
              <span v-if="repositoryFavorite(item.run)">已收藏</span>
              <span v-if="runNote(item.run)">{{ runNote(item.run) }}</span>
            </p>
          </template>
        </article>
      </div>
    </section>

    <p v-if="comparisonResult.error" class="comparison-alert" role="alert">
      {{ comparisonResult.error }}
    </p>

    <template v-if="comparisonSnapshot">
      <p v-if="comparison.warnings.length" class="comparison-warning" role="status">
        <span v-for="warning in comparison.warnings" :key="warning.platform">
          {{ warning.message }}
        </span>
      </p>
      <p v-if="!selectionReadComplete" class="comparison-partial-notice" role="status">
        当前选择 {{ selectedRunCount }} 项，成功读取 {{ successfulItems.length }} 项。下方仅显示成功子集，完整选择尚未读齐；请重试失败项后再解释整体结果。
      </p>

      <section class="comparison-section" aria-labelledby="comparison-trend-title">
        <div class="comparison-subheading comparison-trend-heading">
          <div>
            <p class="section-kicker">MONTHLY TREND</p>
            <h3 id="comparison-trend-title">月度趋势</h3>
            <p>月份按 UTC 对齐。null、缺行和窗口外均作为断点，不会补成 0。</p>
          </div>
          <label class="comparison-field comparison-metric-picker">
            <span>趋势指标</span>
            <select v-model="selectedMetric">
              <option v-for="metric in metricDefinitions" :key="metric.key" :value="metric.key">
                {{ metricLabel(metric) }}
              </option>
            </select>
          </label>
        </div>
        <ChartPanel
          title="所选指标趋势"
          :subtitle="`${metricLabel(selectedMetricDefinition)} · ${selectedMetricDefinition.unit} · 仅绘制可用值`"
          :option="trendChartOption"
          :empty="!comparison.months.union.length"
          height="320px"
        />
      </section>

      <section class="comparison-section" aria-labelledby="comparison-metrics-title">
        <div class="comparison-subheading">
          <div>
            <p class="section-kicker">13 MONTHLY METRICS</p>
            <h3 id="comparison-metrics-title">月度指标表</h3>
            <p>表格内部可横向滚动。完整 0、null、没有指标行和不完整覆盖保持不同含义。</p>
          </div>
        </div>
        <div v-if="comparison.months.items.length" class="comparison-table-scroll" tabindex="0" aria-label="月度指标比较表，可横向滚动">
          <table class="comparison-table">
            <thead>
              <tr>
                <th scope="col">UTC 月份</th>
                <th scope="col">指标</th>
                <th v-for="entry in successfulItems" :key="entry.runIdentity" scope="col">
                  <span>{{ runColumnHeading(entry.run) }}</span>
                  <small>{{ entry.run.source_run_id }}</small>
                </th>
              </tr>
            </thead>
            <tbody>
              <template v-for="month in comparison.months.items" :key="month.period">
                <tr v-for="metric in metricDefinitions" :key="`${month.period}-${metric.key}`">
                  <th scope="row">{{ month.period }}</th>
                  <th scope="row">
                    {{ metricLabel(metric) }}
                    <small>{{ metric.unit }}</small>
                  </th>
                  <td v-for="entry in successfulItems" :key="entry.runIdentity">
                    <strong>{{ metricCellValue(month, entry.runIdentity, metric) }}</strong>
                    <span class="comparison-cell-state">
                      {{ metricCellStatus(month, entry.runIdentity) }}
                    </span>
                    <details v-if="metricCellReasons(month, entry.runIdentity, metric.key).length" class="comparison-cell-reasons">
                      <summary>原因说明</summary>
                      <ul>
                        <li
                          v-for="reason in metricCellReasons(month, entry.runIdentity, metric.key)"
                          :key="reason"
                        >
                          {{ reasonLabel(reason) }}
                        </li>
                      </ul>
                    </details>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
        <p v-else class="comparison-empty" role="status">当前成果之间没有可对齐的月份。</p>
      </section>

      <section class="comparison-section comparison-models" aria-labelledby="comparison-model-title">
        <div class="comparison-subheading">
          <div>
            <p class="section-kicker">HISTORICAL MODEL BASIS</p>
            <h3 id="comparison-model-title">健康度与可比性</h3>
            <p>评分按每个运行内嵌参数展示。来源或参数不一致的月份标为不可直接比较，不提供优劣排名。</p>
            <button
              class="secondary-button compact"
              type="button"
              :aria-pressed="showCandidateModel"
              aria-controls="comparison-candidate-model"
              @click="showCandidateModel = !showCandidateModel"
            >
              {{ showCandidateModel ? "隐藏 candidate-v1 比较" : "显示 candidate-v1 比较" }}
            </button>
          </div>
        </div>

        <article v-for="model in modelDefinitions" :key="model.key" class="comparison-model-card">
          <header class="comparison-model-heading">
            <div>
              <h4>{{ model.id }}</h4>
              <p>{{ model.description }}</p>
            </div>
            <span class="comparison-state" :class="modelDefinition(model.key)?.definitionComparable ? 'state-success' : 'state-unknown'">
              {{ modelDefinition(model.key)?.definitionComparable ? (selectionReadComplete ? '模型定义与来源一致' : '成功子集定义与来源一致') : '模型定义或来源未知/不一致' }}
            </span>
          </header>

          <ul v-if="modelDefinition(model.key)?.reasons?.length" class="comparison-reason-list">
            <li v-for="reason in modelDefinition(model.key).reasons" :key="reason">{{ reasonLabel(reason) }}</li>
          </ul>

          <div class="comparison-config-grid">
            <article
              v-for="config in modelDefinition(model.key)?.configurations || []"
              :key="config.runKey"
              class="comparison-config-card"
            >
              <h5>{{ config.modelId || '模型结果未知' }} · {{ runColumnHeading(runForKey(config.runKey)) }}</h5>
              <p>来源口径：{{ sourceBasisLabel(config.sourceBasis) }}</p>
              <details>
                <summary>查看该运行内嵌参数与来源资源状态</summary>
                <pre v-if="config.parameters">{{ formatParameters(config.parameters) }}</pre>
                <p v-else class="comparison-hint">缺少有效的内嵌参数。</p>
                <ul v-if="config.sourceBasis?.resources?.length" class="comparison-source-resources">
                  <li v-for="resource in config.sourceBasis.resources" :key="resource.name">
                    {{ resourceLabel(resource.name) }}：覆盖{{ coverageLabel(resource.status) }}；采集{{ sourceStageLabel(resource.collectionStatus) }}；处理{{ sourceStageLabel(resource.processingStatus) }}；身份{{ actorStatusLabel(resource.actorIdentityStatus) }}；时间字段{{ resource.timeField || '未知' }}
                  </li>
                </ul>
              </details>
            </article>
          </div>

          <div v-if="modelDefinition(model.key)?.periods?.length" class="comparison-table-scroll comparison-score-scroll" tabindex="0" :aria-label="`${model.id}逐月评分比较表，可横向滚动`">
            <table class="comparison-table comparison-score-table">
              <thead>
                <tr>
                  <th scope="col">UTC 月份</th>
                  <th scope="col">口径状态与原因</th>
                  <th v-for="entry in successfulItems" :key="entry.runIdentity" scope="col">
                    {{ runColumnHeading(entry.run) }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="period in modelDefinition(model.key).periods" :key="period.period">
                  <th scope="row">{{ period.period }}</th>
                  <td>
                    <span class="comparison-state" :class="period.comparable && selectionReadComplete ? 'state-success' : 'state-warning'">
                      {{ periodStatusText(period) }}
                    </span>
                    <ul v-if="period.reasons.length" class="comparison-reason-list">
                      <li v-for="reason in period.reasons" :key="reason">{{ reasonLabel(reason) }}</li>
                    </ul>
                  </td>
                  <td v-for="entry in successfulItems" :key="entry.runIdentity">
                    <template v-if="scoreCell(model.key, period.period, entry.runIdentity)">
                      <strong>{{ scoreValue(scoreCell(model.key, period.period, entry.runIdentity)) }}</strong>
                      <span class="comparison-cell-state">
                        {{ scoreCellState(scoreCell(model.key, period.period, entry.runIdentity)) }}
                      </span>
                      <details v-if="scoreCell(model.key, period.period, entry.runIdentity)?.components?.length">
                        <summary>查看分项与有效权重</summary>
                        <ul class="comparison-component-list">
                          <li v-for="component in scoreCell(model.key, period.period, entry.runIdentity).components" :key="component.key">
                            {{ componentLabel(component.key) }}：{{ component.score === null ? '不可用' : formatNumber(component.score) }}；有效权重{{ formatWeight(component.effectiveWeight) }}；贡献{{ formatNumberOrUnknown(component.contribution) }}<span v-if="component.reason">；{{ reasonLabel(component.reason) }}</span>
                          </li>
                        </ul>
                      </details>
                      <button
                        class="text-button comparison-evidence-link"
                        type="button"
                        :aria-label="`查看 ${entry.run.repo} ${period.period} ${model.id} 评分解释`"
                        @click="openEvidence(entry.run, period.period, model.id)"
                      >
                        查看逐月解释
                      </button>
                    </template>
                    <span v-else class="comparison-cell-state">未知</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="comparison-empty">没有可展示的逐月评分结果。</p>
        </article>
      </section>

      <section v-if="showCandidateModel" id="comparison-candidate-model" class="comparison-section comparison-models" aria-labelledby="comparison-candidate-title">
        <div class="comparison-subheading">
          <div>
            <p class="section-kicker">OPTIONAL CANDIDATE MODEL</p>
            <h3 id="comparison-candidate-title">candidate-v1 · 候选／未完成真实校准</h3>
            <p>仅在候选模型之间按同模型参数、证据签名、来源和时间口径门禁判断可比性；不与旧双模型混榜。</p>
          </div>
        </div>
        <p v-if="!modelDefinition('candidate')" class="comparison-empty" role="status">
          所选运行均未提供候选成果；旧双模型比较保持可用，不会自动重算或补造候选。
        </p>
        <article v-else class="comparison-model-card">
          <header class="comparison-model-heading">
            <div>
              <h4>candidate-v1 · 未完成真实校准</h4>
              <p>参数与证据仅用于同一候选版本的可比性核验，不表示准确性或平台校准已通过。</p>
            </div>
            <span class="comparison-state" :class="modelDefinition('candidate')?.definitionComparable ? 'state-success' : 'state-unknown'">
              {{ modelDefinition('candidate')?.definitionComparable ? (selectionReadComplete ? '候选模型定义与来源一致' : '成功子集定义与来源一致') : '候选模型定义或来源未知/不一致' }}
            </span>
          </header>
          <ul v-if="modelDefinition('candidate')?.reasons?.length" class="comparison-reason-list">
            <li v-for="reason in modelDefinition('candidate').reasons" :key="reason">{{ reasonLabel(reason) }}</li>
          </ul>
          <div class="comparison-config-grid">
            <article
              v-for="config in modelDefinition('candidate')?.configurations || []"
              :key="config.runKey"
              class="comparison-config-card"
            >
              <h5>{{ config.modelId || '候选模型结果未知' }} · {{ runColumnHeading(runForKey(config.runKey)) }}</h5>
              <p>来源口径：{{ sourceBasisLabel(config.sourceBasis) }}</p>
              <details>
                <summary>查看 candidate-v1 内嵌完整参数与来源资源状态</summary>
                <pre v-if="config.parameters">{{ formatParameters(config.parameters) }}</pre>
                <p v-else class="comparison-hint">缺少有效的候选内嵌参数。</p>
                <ul v-if="config.sourceBasis?.resources?.length" class="comparison-source-resources">
                  <li v-for="resource in config.sourceBasis.resources" :key="resource.name">
                    {{ resourceLabel(resource.name) }}：覆盖{{ coverageLabel(resource.status) }}；采集{{ sourceStageLabel(resource.collectionStatus) }}；处理{{ sourceStageLabel(resource.processingStatus) }}；身份{{ actorStatusLabel(resource.actorIdentityStatus) }}；时间字段{{ resource.timeField || '未知' }}
                  </li>
                </ul>
              </details>
            </article>
          </div>
          <div v-if="modelDefinition('candidate')?.periods?.length" class="comparison-table-scroll comparison-score-scroll" tabindex="0" aria-label="candidate-v1 逐月评分比较表，可横向滚动">
            <table class="comparison-table comparison-score-table">
              <thead>
                <tr>
                  <th scope="col">UTC 月份</th>
                  <th scope="col">候选模型口径状态与原因</th>
                  <th v-for="entry in successfulItems" :key="entry.runIdentity" scope="col">{{ runColumnHeading(entry.run) }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="period in modelDefinition('candidate').periods" :key="period.period">
                  <th scope="row">{{ period.period }}</th>
                  <td>
                    <span class="comparison-state" :class="period.comparable && selectionReadComplete ? 'state-success' : 'state-warning'">
                      {{ periodStatusText(period) }}
                    </span>
                    <ul v-if="period.reasons.length" class="comparison-reason-list">
                      <li v-for="reason in period.reasons" :key="reason">{{ reasonLabel(reason) }}</li>
                    </ul>
                  </td>
                  <td v-for="entry in successfulItems" :key="entry.runIdentity">
                    <template v-if="scoreCell('candidate', period.period, entry.runIdentity)">
                      <strong>{{ scoreValue(scoreCell('candidate', period.period, entry.runIdentity)) }}</strong>
                      <span class="comparison-cell-state">{{ scoreCellState(scoreCell('candidate', period.period, entry.runIdentity)) }}</span>
                      <details v-if="scoreCell('candidate', period.period, entry.runIdentity)?.componentDetails?.length">
                        <summary>查看候选分项与有效权重</summary>
                        <ul class="comparison-component-list">
                          <li v-for="component in scoreCell('candidate', period.period, entry.runIdentity).componentDetails" :key="component.key">
                            {{ componentLabel(component.key) }}：{{ component.score === null ? '不可用' : formatNumber(component.score) }}；有效权重{{ formatWeight(component.effectiveWeight) }}；贡献{{ formatNumberOrUnknown(component.contribution) }}<span v-if="component.reason">；{{ reasonLabel(component.reason) }}</span>
                          </li>
                        </ul>
                      </details>
                      <button
                        class="text-button comparison-evidence-link"
                        type="button"
                        :aria-label="`查看 ${entry.run.repo} ${period.period} candidate-v1 评分解释`"
                        @click="openEvidence(entry.run, period.period, 'candidate-v1')"
                      >查看逐月解释</button>
                    </template>
                    <span v-else class="comparison-cell-state">候选结果缺失／不可用，不按零处理</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="comparison-empty">候选成果存在，但没有可展示的逐月评分结果。</p>
        </article>
      </section>
    </template>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import ChartPanel from "./ChartPanel.vue";
import { buildComparisonSnapshot } from "../comparison.js";
import { commitTimeBasisLabel, resolveSnapshotCommitTimeBasis } from "../commitTimeBasis.js";
import { createComparisonLoader, COMPARISON_ITEM_LIMIT } from "../comparisonLoader.js";
import { filterAndSortRuns } from "../runLibrary.js";
import {
  isValidLibraryMetadata,
  repositoryMetadataKey,
  runMetadataKey
} from "../libraryMetadata.js";
import {
  coverageEvidenceLabel,
  coverageResourceRows,
  runFromAnalysisItem,
  runIdentity
} from "../workspace.js";

const props = defineProps({
  runs: { type: Array, default: () => [] },
  workspaceId: { type: String, default: "" },
  libraryMetadata: { type: Object, default: null },
  readSnapshot: { type: Function, required: true },
  exportAvailable: { type: Boolean, default: false }
});

const emit = defineEmits(["open-evidence", "export-snapshot"]);

const MAX_REPOSITORY_ITEMS = COMPARISON_ITEM_LIMIT;
const WORKSPACE_ID_PATTERN = /^workspace-[a-f0-9]{64}$/;
const MONTH_PATTERN = /^\d{4}-(0[1-9]|1[0-2])$/;
const modelDefinitions = Object.freeze([
  { key: "baseline", id: "baseline-v1", description: "原始历史模型结果及其内嵌参数。" },
  { key: "calibrated", id: "calibrated-v1", description: "候选校准模型结果及其内嵌参数。" }
]);
const metricDefinitions = Object.freeze([
  { key: "commit_count", label: "Commit 数", unit: "次", type: "count" },
  { key: "issue_opened_count", label: "Issue 创建数", unit: "项", type: "count" },
  { key: "issue_closed_count", label: "Issue 关闭数", unit: "项", type: "count" },
  { key: "pr_opened_count", label: "PR 创建数", unit: "项", type: "count" },
  { key: "pr_closed_count", label: "PR 关闭数", unit: "项", type: "count" },
  { key: "pr_merged_count", label: "PR 合并数", unit: "项", type: "count" },
  { key: "pr_merge_rate", label: "PR 合并率", unit: "%", type: "rate" },
  { key: "active_contributor_count", label: "活跃贡献者数", unit: "人", type: "count" },
  { key: "release_count", label: "Release 数", unit: "项", type: "count" },
  { key: "issue_closed_duration_sample_count", label: "Issue 时长样本数", unit: "项", type: "count" },
  { key: "issue_closed_median_days", label: "Issue 关闭时长中位数", unit: "天", type: "days" },
  { key: "pr_merged_duration_sample_count", label: "PR 合并时长样本数", unit: "项", type: "count" },
  { key: "pr_merged_median_days", label: "PR 合并时长中位数", unit: "天", type: "days" }
]);
const metricLabels = Object.fromEntries(metricDefinitions.map(({ key, label }) => [key, label]));
const componentLabels = Object.freeze({
  activity: "活跃度",
  collaboration: "协作度",
  responsiveness: "响应度"
});
const resourceLabels = Object.freeze({
  commits: "Commit",
  issues: "Issue",
  pull_requests: "Pull Request",
  contributors: "Contributor",
  releases: "Release"
});
const comparisonReasonLabels = Object.freeze({
  outside_selected_window: "此月份不在所选窗口中。",
  metrics_artifact_unavailable: "指标成果文件不可用。",
  metrics_row_missing: "此月份没有对应的指标行。",
  no_materialized_metrics: "此月份没有可用的月度指标行。",
  coverage_period_missing: "缺少此月份的来源覆盖说明。",
  coverage_artifact_unavailable: "来源覆盖成果不可用。",
  coverage_metrics_mismatch: "覆盖证据与指标行不一致。",
  coverage_status_unknown: "此月份的覆盖状态未知。",
  unknown_coverage_reason: "来源提供了尚未识别的覆盖原因。",
  metric_value_unavailable: "指标值为 null，当前不可用。",
  no_duration_samples: "没有可计算时长的样本；该值保持 null。",
  month_not_in_intersection: "此月份未出现在所有运行的共同月份中。",
  month_coverage_incomplete: "至少一个运行的此月份覆盖不完整。",
  model_period_missing: "此运行没有该月的健康度结果。",
  model_explanation_period_missing: "此运行没有该月的评分解释。",
  score_unavailable: "该月总分不可用。",
  component_set_unknown: "可用评分分项集合未知。",
  component_set_mismatch: "各运行可用的评分分项不同。",
  model_result_unavailable: "至少一个运行缺少此模型结果。",
  model_parameters_unknown: "至少一个运行缺少完整模型参数。",
  model_id_mismatch: "各运行的模型标识不同。",
  model_parameters_mismatch: "各运行内嵌模型参数不同。",
  embedded_model_explanation_unknown: "至少一个运行无法确认使用内嵌模型解释。",
  source_basis_unknown: "至少一个运行的来源口径未知。",
  source_basis_mismatch: "各运行的来源口径不同。",
  no_rankable_months: "没有满足比较条件的月份。",
  no_common_months: "所选运行没有共同月份。",
  model_score_unavailable: "至少一个运行的此月模型分数不可用。",
  migration_model_not_platform_calibrated: "该模型为迁移应用，尚未针对所选平台校准。"
});
const coverageLabels = Object.freeze({
  full: "完整",
  partial: "部分覆盖",
  missing: "缺少覆盖",
  unknown: "未知",
  unavailable: "不可用"
});
const statusLabels = Object.freeze({
  idle: "未开始",
  loading: "正在读取",
  success: "读取成功",
  error: "读取失败"
});
const periodStatusLabels = Object.freeze({
  complete: "覆盖完整",
  partial: "部分覆盖",
  missing_coverage: "缺少覆盖",
  missing_row: "缺少指标行",
  artifact_unavailable: "指标成果不可用",
  inconsistent: "覆盖与指标不一致",
  unknown: "完整性未知",
  outside_window: "窗口外"
});

let nextSlotId = 0;
const makeSlot = () => ({ id: `comparison-slot-${++nextSlotId}`, runIdentity: "" });
const mode = ref("repositories");
const slots = ref([makeSlot(), makeSlot()]);
const showCandidateModel = ref(false);
const startPeriod = ref("");
const endPeriod = ref("");
const selectedMetric = ref("commit_count");
const addButton = ref(null);
const selectRefs = new Map();
const themeRevision = ref(0);
let themeObserver = null;

const trustedWorkspaceId = computed(() => WORKSPACE_ID_PATTERN.test(props.workspaceId));
const candidateRows = computed(() => {
  const valid = [];
  const seen = new Set();
  for (const input of filterAndSortRuns(props.runs)) {
    const normalized = runFromAnalysisItem(input);
    const key = normalized ? runIdentity(normalized) : "";
    if (!normalized || !key || seen.has(key)) continue;
    seen.add(key);
    valid.push({
      run: {
        ...input,
        schema_version: normalized.schema_version,
        ...(normalized.schema_version === 2
          ? { repository_identity: { ...normalized.repository_identity } }
          : {})
      },
      key
    });
  }
  return valid;
});
const candidateMap = computed(() => new Map(candidateRows.value.map((item) => [item.key, item.run])));
const candidateSignature = computed(() => JSON.stringify(candidateRows.value
  .map(({ key, run }) => [
    key,
    run.repo,
    run.schema_version,
    run.repository_identity
      ? [
          run.repository_identity.platform,
          run.repository_identity.instance_url,
          run.repository_identity.remote_id,
          run.repository_identity.path,
          run.repository_identity.visibility,
          run.repository_identity.repository_id
        ]
      : null,
    run.period_start || "",
    run.period_end || "",
    run.period_count ?? null,
    run.candidate_health_available === true
  ])
  .sort((left, right) => left[0].localeCompare(right[0]))));
const selectionKeys = computed(() => slots.value.map((slot) => slot.runIdentity));
const selectedRuns = computed(() => slots.value
  .map((slot) => candidateMap.value.get(slot.runIdentity))
  .filter(Boolean));
const selectedRunCount = computed(() => selectedRuns.value.length);
const windowError = computed(() => {
  const startValid = startPeriod.value === "" || MONTH_PATTERN.test(startPeriod.value);
  const endValid = endPeriod.value === "" || MONTH_PATTERN.test(endPeriod.value);
  if (!startValid || !endValid) return "月份必须使用 YYYY-MM 格式。";
  if (Boolean(startPeriod.value) !== Boolean(endPeriod.value)) return "请同时填写起始月和结束月，或清除窗口以比较全部月份。";
  if (startPeriod.value && endPeriod.value && startPeriod.value > endPeriod.value) return "起始月份不能晚于结束月份。";
  return "";
});
const safeLibraryMetadata = computed(() =>
  trustedWorkspaceId.value && isValidLibraryMetadata(props.libraryMetadata, props.workspaceId)
    ? props.libraryMetadata
    : null
);
const pullRequestLabel = computed(() => selectedRuns.value.some((run) =>
  run.schema_version === 2 && run.repository_identity.platform === "gitlab"
) ? "MR" : "PR");
const modeDescription = computed(() => mode.value === "repositories"
  ? "选择同平台、同规范实例的 2–4 个不同仓库；每个仓库选一个运行。"
  : "选择同一稳定仓库的两个不同运行；历史路径或可见性变化不改变稳定身份。"
);

function schemaVersion(run) {
  return run?.schema_version === 2 ? 2 : 1;
}

function instanceGroup(run) {
  if (schemaVersion(run) === 1) return JSON.stringify([1, "github", "https://github.com"]);
  const identity = run.repository_identity;
  return JSON.stringify([2, identity.platform, identity.instance_url]);
}

function repositoryGroup(run) {
  if (schemaVersion(run) === 1) return JSON.stringify([1, run.repo]);
  const identity = run.repository_identity;
  return JSON.stringify([
    2,
    identity.platform,
    identity.instance_url,
    identity.remote_id,
    identity.repository_id
  ]);
}

function candidateAllowed(index, candidate) {
  const otherRuns = slots.value
    .filter((_, slotIndex) => slotIndex !== index)
    .map((slot) => candidateMap.value.get(slot.runIdentity))
    .filter(Boolean);
  if (otherRuns.some((run) => schemaVersion(run) !== schemaVersion(candidate))) return false;
  if (mode.value === "repositories") {
    if (otherRuns.some((run) => instanceGroup(run) !== instanceGroup(candidate))) return false;
    return !otherRuns.some((run) => repositoryGroup(run) === repositoryGroup(candidate));
  }
  return !otherRuns.some((run) => runIdentity(run) === runIdentity(candidate)) &&
    (!otherRuns.length || otherRuns.every((run) => repositoryGroup(run) === repositoryGroup(candidate)));
}

function candidateOptions(index) {
  return candidateRows.value.filter((candidate) => candidateAllowed(index, candidate.run));
}

function selectedConflict(runs) {
  if (runs.length > MAX_REPOSITORY_ITEMS) return "最多选择 4 个运行。";
  if (!runs.length) return "";
  const versions = new Set(runs.map(schemaVersion));
  if (versions.size !== 1) return "旧版与 v2 运行不能放在同一比较中。";
  if (mode.value === "repositories") {
    if (new Set(runs.map(instanceGroup)).size > 1) return "不同仓库模式要求同平台、同规范实例。";
    if (new Set(runs.map(repositoryGroup)).size !== runs.length) return "不同仓库模式中不能重复选择同一仓库。";
  } else if (runs.length === 2) {
    if (repositoryGroup(runs[0]) !== repositoryGroup(runs[1])) return "同仓库模式要求两个运行属于同一稳定仓库。";
    if (runIdentity(runs[0]) === runIdentity(runs[1])) return "同仓库模式要求选择两个不同运行。";
  }
  return "";
}

const selectionConflict = computed(() => selectedConflict(selectedRuns.value));
const selectionValid = computed(() => mode.value === "repositories"
  ? selectedRunCount.value >= 2 && selectedRunCount.value <= MAX_REPOSITORY_ITEMS && !selectionConflict.value
  : selectedRunCount.value === 2 && !selectionConflict.value
);
const selectionGuidance = computed(() => {
  if (selectionConflict.value) return selectionConflict.value;
  if (mode.value === "repositories") {
    return selectedRunCount.value < 2
      ? `还需选择至少 ${2 - selectedRunCount.value} 个不同仓库。`
      : `已选择 ${selectedRunCount.value} / ${MAX_REPOSITORY_ITEMS} 个仓库。`;
  }
  return `已选择 ${selectedRunCount.value} / 2 个运行。`;
});
const loaderState = ref(Object.freeze({
  workspaceId: "",
  startPeriod: "",
  endPeriod: "",
  items: Object.freeze([])
}));
const loader = createComparisonLoader({
  loadSnapshot: (run, options) => props.readSnapshot(run, options),
  onState: (nextState) => { loaderState.value = nextState; }
});
const successfulItems = computed(() => loaderState.value.items
  .filter((item) => item.status === "success" && item.snapshot));
const selectionReadComplete = computed(() => selectedRunCount.value > 0 &&
  loaderState.value.items.length === selectedRunCount.value &&
  loaderState.value.items.every((item) => item.status === "success" && item.snapshot));
const comparisonResult = computed(() => {
  if (!selectionValid.value || successfulItems.value.length < 2) return { snapshot: null, error: "" };
  try {
    return {
      snapshot: buildComparisonSnapshot({
        mode: mode.value,
        snapshots: successfulItems.value.map((item) => item.snapshot)
      }),
      error: ""
    };
  } catch (error) {
    return { snapshot: null, error: comparisonErrorMessage(error?.code) };
  }
});
const comparisonSnapshot = computed(() => comparisonResult.value.snapshot);
const comparison = computed(() => comparisonSnapshot.value || null);
const canExport = computed(() => props.exportAvailable && trustedWorkspaceId.value &&
  !windowError.value && !selectionConflict.value && !comparisonResult.value.error && selectionValid.value &&
  loaderState.value.items.length === selectedRunCount.value &&
  loaderState.value.items.every((item) => item.status === "success" || item.status === "error"));
const selectedMetricDefinition = computed(() =>
  metricDefinitions.find((metric) => metric.key === selectedMetric.value) || metricDefinitions[0]
);

const trendChartOption = computed(() => {
  const palette = readChartPalette(themeRevision.value);
  const months = comparison.value?.months?.items || [];
  const metric = selectedMetricDefinition.value;
  const series = successfulItems.value.map((entry, index) => ({
    name: chartSeriesName(entry.run),
    type: "line",
    smooth: false,
    connectNulls: false,
    symbol: "circle",
    symbolSize: 6,
    lineStyle: { width: 2, color: palette.colors[index % palette.colors.length] },
    itemStyle: { color: palette.colors[index % palette.colors.length] },
    data: months.map((month) => {
      const cell = month.items.find((candidate) => candidate.runKey === entry.runIdentity);
      const value = cell?.metrics?.[metric.key];
      if (typeof value !== "number" || !Number.isFinite(value)) return null;
      return metric.type === "rate" ? value * 100 : value;
    })
  }));
  return {
    animation: true,
    color: palette.colors,
    grid: { left: 48, right: 22, top: 24, bottom: 44, containLabel: true },
    tooltip: {
      trigger: "axis",
      backgroundColor: palette.tooltip,
      borderWidth: 0,
      textStyle: { color: palette.ink },
      valueFormatter: (value) => value === null || value === undefined
        ? "无可用值"
        : `${formatNumber(value)}${metric.type === "rate" ? "%" : ""}`
    },
    legend: {
      bottom: 0,
      type: "scroll",
      textStyle: { color: palette.muted, fontSize: 12 }
    },
    xAxis: {
      type: "category",
      data: comparison.value?.months?.union || [],
      axisTick: { show: false },
      axisLine: { lineStyle: { color: palette.line } },
      axisLabel: { color: palette.muted, interval: "auto" }
    },
    yAxis: {
      type: "value",
      name: metric.unit,
      nameTextStyle: { color: palette.muted },
      axisLabel: {
        color: palette.muted,
        formatter: metric.type === "rate" ? "{value}%" : "{value}"
      },
      splitLine: { lineStyle: { color: palette.line } }
    },
    series
  };
});

function readChartPalette(_revision) {
  if (typeof document === "undefined") {
    return { colors: ["#0078d4", "#159b9b", "#e5a52b", "#7965c5"], ink: "#172945", muted: "#62758d", line: "#dce7f2", tooltip: "#ffffff" };
  }
  const style = getComputedStyle(document.documentElement);
  const value = (name, fallback) => style.getPropertyValue(name).trim() || fallback;
  return {
    colors: ["--blue", "--teal", "--amber", "--violet"].map((name, index) =>
      value(name, ["#0078d4", "#159b9b", "#e5a52b", "#7965c5"][index])
    ),
    ink: value("--ink", "#172945"),
    muted: value("--muted", "#62758d"),
    line: value("--line", "#dce7f2"),
    tooltip: value("--surface-strong", "#ffffff")
  };
}

function chartSeriesName(run) {
  const alias = repositoryAlias(run);
  const base = alias ? `${alias} · ${run.repo}` : run.repo;
  return `${base} · ${run.source_run_id.slice(0, 16)}`;
}

function platformLabel(run) {
  if (schemaVersion(run) === 1) return "GitHub.com · v1";
  const labels = { github: "GitHub", gitee: "Gitee", gitlab: "GitLab" };
  return `${labels[run.repository_identity.platform] || "未知平台"} · ${run.repository_identity.instance_url}`;
}

function originalRunIdentity(run) {
  if (schemaVersion(run) === 1) return `GitHub.com · ${run.repo} · ${run.source_run_id}`;
  const identity = run.repository_identity;
  return `${identity.platform} · ${identity.instance_url} · ${identity.visibility} · 远端 ${identity.remote_id} · 仓库 ${identity.repository_id} · ${run.source_run_id}`;
}

function runHeading(run) {
  const alias = repositoryAlias(run);
  return `${platformLabel(run)} · ${alias ? `${alias} · ` : ""}${run.repo}`;
}

function runColumnHeading(run) {
  if (!run) return "未知运行";
  const alias = repositoryAlias(run);
  return alias ? `${alias} · ${run.repo}` : run.repo;
}

function candidateOptionLabel(run) {
  const alias = repositoryAlias(run);
  return `${platformLabel(run)} · ${alias ? `${alias} · ` : ""}${run.repo} · ${run.source_run_id}`;
}

function repositoryAlias(run) {
  const key = repositoryMetadataKey(run);
  return key ? safeLibraryMetadata.value?.repositories?.[key]?.alias || "" : "";
}

function runNote(run) {
  const key = runMetadataKey(run);
  return key ? safeLibraryMetadata.value?.runs?.[key]?.note || "" : "";
}

function repositoryFavorite(run) {
  const key = repositoryMetadataKey(run);
  return key ? safeLibraryMetadata.value?.repositories?.[key]?.favorite === true : false;
}

function setSelectRef(slotId, element) {
  if (element) selectRefs.set(slotId, element);
  else selectRefs.delete(slotId);
}

function changeMode(value) {
  if (mode.value === value) return;
  mode.value = value;
  slots.value = [makeSlot(), makeSlot()];
}

function chooseRun(index, key) {
  const candidate = candidateMap.value.get(key);
  if (key && (!candidate || !candidateAllowed(index, candidate))) return;
  const next = slots.value.map((slot, slotIndex) => slotIndex === index
    ? { ...slot, runIdentity: key }
    : slot);
  slots.value = next;
}

function addSlot() {
  if (mode.value !== "repositories" || slots.value.length >= MAX_REPOSITORY_ITEMS) return;
  const slot = makeSlot();
  slots.value = [...slots.value, slot];
  requestAnimationFrame(() => selectRefs.get(slot.id)?.focus());
}

function removeSlot(index) {
  if (mode.value === "runs") {
    const current = slots.value[index];
    if (!current) return;
    slots.value = slots.value.map((slot, slotIndex) => slotIndex === index
      ? { ...slot, runIdentity: "" }
      : slot);
    requestAnimationFrame(() => selectRefs.get(current.id)?.focus());
    return;
  }
  const [removed] = slots.value.splice(index, 1);
  const nextSlot = slots.value[Math.min(index, slots.value.length - 1)];
  requestAnimationFrame(() => {
    if (nextSlot) selectRefs.get(nextSlot.id)?.focus();
    else addButton.value?.focus();
  });
  if (removed) selectRefs.delete(removed.id);
}

function clearWindow() {
  startPeriod.value = "";
  endPeriod.value = "";
}

function retryItem(key) {
  void loader.retry(key);
}

function loadCurrentSelection() {
  const options = {
    workspaceId: trustedWorkspaceId.value ? props.workspaceId : "",
    startPeriod: startPeriod.value,
    endPeriod: endPeriod.value
  };
  if (!trustedWorkspaceId.value || windowError.value || selectionConflict.value) {
    void loader.load([], options);
    return;
  }
  void loader.load(selectedRuns.value, options);
}

watch(
  [mode, selectionKeys, () => props.workspaceId, startPeriod, endPeriod, candidateSignature],
  loadCurrentSelection,
  { immediate: true }
);

watch(candidateSignature, () => {
  const available = candidateMap.value;
  const next = slots.value.map((slot) => available.has(slot.runIdentity)
    ? slot
    : { ...slot, runIdentity: "" });
  if (next.some((slot, index) => slot !== slots.value[index])) slots.value = next;
}, { flush: "pre" });

function exportComparison() {
  if (!canExport.value) return;
  emit("export-snapshot", {
    mode: mode.value,
    startPeriod: startPeriod.value,
    endPeriod: endPeriod.value,
    items: loaderState.value.items,
    comparison: comparison.value
  });
}

function openEvidence(run, period, modelId) {
  emit("open-evidence", {
    run,
    startPeriod: period,
    endPeriod: period,
    modelId
  });
}

function modelDefinition(modelKey) {
  return comparison.value?.models?.[modelKey] || null;
}

function sourceBasisFor(key) {
  return comparison.value?.selections?.find((selection) => selection.key === key)?.sourceBasis || null;
}

function runForKey(key) {
  return loaderState.value.items.find((item) => item.runIdentity === key)?.run || null;
}

function resourceRows(snapshot) {
  return coverageResourceRows(snapshot?.coverage?.resources, pullRequestLabel.value);
}

function coverageLabel(value) {
  return coverageLabels[value] || coverageLabels.unknown;
}

function healthAvailability(snapshot) {
  const count = [snapshot.health, snapshot.calibratedHealth].filter(Boolean).length;
  return count === 2 ? "双模型可用" : count === 1 ? "一个模型可用" : "无健康结果";
}

function candidateHealthAvailability(snapshot) {
  return snapshot?.candidateHealth
    ? "已生成（候选／未完成真实校准）"
    : "未生成；不按零处理";
}

function loadStatusLabel(value) {
  return statusLabels[value] || "未知状态";
}

function sourceBasisLabel(source) {
  if (!source || source.status !== "known") return "未知来源口径";
  return `${source.platform || "未知平台"} · ${source.instanceUrl || "未知实例"} · ${source.identityBasis === "repository_identity" ? "稳定仓库身份" : "旧版仓库路径"} · ${commitTimeBasisLabel(source.commitTimeBasis)}`;
}

function commitTimeBasisFor(snapshot) {
  return resolveSnapshotCommitTimeBasis(snapshot);
}

function comparisonErrorMessage(code) {
  if (code === "commit_time_basis_mismatch") {
    return "所选运行的 Commit 时间口径不一致，已阻止整份直接比较；请只选择同为旧口径或同为提交时间口径的运行。";
  }
  if (code === "commit_time_basis_unknown") {
    return "至少一个运行的 Commit 时间口径未知，已阻止整份直接比较；不会默认按新提交时间解释。";
  }
  return "所选运行的比较依据无效，无法生成直接比较结果。";
}

function sourceStageLabel(status) {
  const labels = {
    complete: "完整",
    incomplete: "不完整",
    unavailable: "不可用",
    success: "成功",
    partial: "部分完成",
    failed: "失败",
    skipped: "已跳过",
    not_requested: "未请求",
    cancelled: "已取消",
    timeout: "超时",
    unknown: "未知"
  };
  return labels[status] || "未知";
}

function actorStatusLabel(status) {
  return ({
    complete: "完整",
    incomplete: "不完整",
    unknown: "未知",
    not_applicable: "不适用"
  })[status] || "未知";
}

function resourceLabel(value) {
  return resourceLabels[value] || "其他资源";
}

function metricLabel(metric) {
  const key = typeof metric === "string" ? metric : metric?.key;
  const base = metricLabels[key] || "其他指标";
  return pullRequestLabel.value === "MR" ? base.replaceAll("PR", "MR") : base;
}

function componentLabel(key) {
  return componentLabels[key] || "未知分项";
}

function formatNumber(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "未知";
  return new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 }).format(value);
}

function formatNumberOrUnknown(value) {
  return value === null || value === undefined ? "未知" : formatNumber(value);
}

function formatMetricValue(value, metric) {
  if (value === null || value === undefined) return "null";
  if (typeof value !== "number" || !Number.isFinite(value)) return "未知";
  if (metric.type === "rate") return `${formatNumber(value * 100)}%`;
  return formatNumber(value);
}

function findMonthCell(month, key) {
  return month?.items?.find((item) => item.runKey === key) || null;
}

function metricCellValue(month, key, metric) {
  const cell = findMonthCell(month, key);
  if (!cell) return "未知";
  if (!cell.metricsRowPresent) {
    if (cell.status === "outside_window") return "窗口外";
    if (cell.status === "artifact_unavailable") return "指标成果不可用";
    return "缺少指标行";
  }
  const value = cell.metrics?.[metric.key];
  if (value !== null && value !== undefined) return formatMetricValue(value, metric);
  const state = cell.metricStates?.[metric.key];
  if (state?.reason === "no_duration_samples") return "无时长样本（null）";
  return "不可用（null）";
}

function metricCellStatus(month, key) {
  const cell = findMonthCell(month, key);
  if (!cell) return "未知";
  const status = periodStatusLabels[cell.status] || "完整性未知";
  return `${status} · 来源覆盖${coverageLabel(cell.coverageStatus)}`;
}

function metricCellReasons(month, key, metricKey) {
  const cell = findMonthCell(month, key);
  if (!cell) return [];
  const metricState = cell.metricStates?.[metricKey];
  return [...new Set([
    ...(cell.reasons || []),
    ...(metricState?.reason ? [metricState.reason] : [])
  ])];
}

function reasonLabel(code) {
  if (comparisonReasonLabels[code]) return comparisonReasonLabels[code];
  const coverageLabel = coverageEvidenceLabel(code, pullRequestLabel.value);
  if (coverageLabel !== "存在未分类的覆盖说明。") return coverageLabel;
  return typeof code === "string" && /^[a-z][a-z0-9_]{0,79}$/.test(code)
    ? `未分类原因（${code}）。`
    : "原因未知。";
}

function formatParameters(parameters) {
  try {
    return JSON.stringify(parameters, null, 2);
  } catch {
    return "参数不可展示。";
  }
}

function formatWeight(value) {
  return typeof value === "number" && Number.isFinite(value)
    ? `${formatNumber(value * 100)}%`
    : "未知";
}

function scoreCell(modelKey, period, key) {
  return modelDefinition(modelKey)?.periods
    ?.find((row) => row.period === period)
    ?.items?.find((item) => item.runKey === key) || null;
}

function scoreValue(item) {
  return item?.available && typeof item.score === "number" ? formatNumber(item.score) : "不可用";
}

function scoreCellState(item) {
  if (!item) return "未知";
  if (!item.available) return reasonLabel(item.reason || "model_score_unavailable");
  return item.level ? `可用 · ${item.level}` : "可用";
}

function periodStatusText(period) {
  if (!period.comparable) return "不可直接比较";
  return selectionReadComplete.value ? "口径可比 · 不自动排名" : "成功子集口径可比 · 未读齐";
}

function initializeThemeObserver() {
  if (typeof MutationObserver !== "function" || typeof document === "undefined") return;
  themeObserver = new MutationObserver(() => { themeRevision.value += 1; });
  themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
}

onMounted(initializeThemeObserver);
onBeforeUnmount(() => {
  themeObserver?.disconnect();
  loader.dispose();
  selectRefs.clear();
});
</script>

<style scoped>
.comparison-panel {
  display: grid;
  gap: 18px;
  min-width: 0;
  color: var(--ink);
}

.comparison-heading,
.comparison-subheading,
.comparison-load-heading,
.comparison-model-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
}

.comparison-heading h2,
.comparison-subheading h3,
.comparison-loads h3,
.comparison-model-heading h4 {
  margin: 0;
  color: var(--navy);
}

.comparison-heading p:last-child,
.comparison-subheading p:last-child,
.comparison-model-heading p {
  margin: 6px 0 0;
  color: var(--muted);
  line-height: 1.6;
}

.section-kicker {
  margin: 0 0 5px;
  color: var(--blue);
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.14em;
}

.comparison-controls {
  display: grid;
  grid-template-columns: minmax(260px, 1fr) minmax(320px, 1.4fr);
  gap: 12px;
}

.comparison-mode,
.comparison-window {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 16px;
  min-width: 0;
  margin: 0;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--panel);
}

.comparison-mode legend,
.comparison-window legend {
  padding: 0 5px;
  color: var(--muted);
  font-size: 11px;
  font-weight: 700;
}

.comparison-mode label,
.comparison-window label {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--ink);
  font-size: 12px;
}

.comparison-window label span {
  color: var(--muted);
}

.comparison-window input,
.comparison-slot select,
.comparison-metric-picker select {
  min-width: 0;
  max-width: 100%;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--field-bg);
  color: var(--ink);
  font: inherit;
}

.comparison-window input:focus-visible,
.comparison-slot select:focus-visible,
.comparison-metric-picker select:focus-visible,
.comparison-table-scroll:focus-visible,
.comparison-score-scroll:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.window-separator {
  color: var(--muted);
  font-size: 12px;
}

.comparison-selection,
.comparison-section,
.comparison-loads {
  display: grid;
  gap: 12px;
  min-width: 0;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: var(--panel);
}

.comparison-subheading h3,
.comparison-loads h3 {
  font-size: 16px;
}

.comparison-subheading p,
.comparison-load-card p,
.comparison-config-card p {
  font-size: 12px;
}

.comparison-slots,
.comparison-load-grid,
.comparison-config-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr));
  gap: 10px;
  min-width: 0;
}

.comparison-slot,
.comparison-load-card,
.comparison-config-card {
  display: grid;
  align-content: start;
  gap: 8px;
  min-width: 0;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--surface);
}

.comparison-slot {
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
}

.comparison-slot label {
  grid-column: 1 / -1;
  color: var(--muted);
  font-size: 11px;
  font-weight: 700;
}

.comparison-slot select {
  width: 100%;
  text-overflow: ellipsis;
}

.comparison-slot select:disabled {
  cursor: not-allowed;
  opacity: 0.65;
}

.comparison-remove {
  white-space: nowrap;
}

.comparison-load-card h4,
.comparison-config-card h5 {
  margin: 0;
  color: var(--ink);
  font-size: 13px;
  overflow-wrap: anywhere;
}

.comparison-load-heading p {
  margin: 4px 0 0;
  color: var(--muted);
  font-size: 11px;
  overflow-wrap: anywhere;
}

.comparison-state {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  width: fit-content;
  max-width: 100%;
  padding: 4px 8px;
  border: 1px solid var(--line);
  border-radius: 999px;
  color: var(--muted);
  font-size: 10px;
  font-weight: 700;
}

.state-success {
  border-color: rgba(16, 124, 16, 0.28);
  background: rgba(16, 124, 16, 0.08);
  color: #107c10;
}

.state-loading {
  border-color: rgba(0, 120, 212, 0.28);
  background: rgba(0, 120, 212, 0.08);
  color: #005a9e;
}

.state-error,
.state-warning {
  border-color: rgba(202, 112, 0, 0.28);
  background: rgba(202, 112, 0, 0.08);
  color: #8f5000;
}

.state-unknown,
.state-idle {
  color: var(--muted);
}

.comparison-load-meta,
.comparison-resource-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  color: var(--muted);
  font-size: 11px;
  overflow-wrap: anywhere;
}

.comparison-resource-list {
  display: grid;
  gap: 4px;
}

.comparison-user-metadata {
  display: grid;
  gap: 4px;
  margin: 0;
  padding-top: 8px;
  border-top: 1px solid var(--line);
  color: var(--muted);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.comparison-user-metadata strong {
  color: var(--ink);
}

.comparison-alert,
.comparison-warning,
.comparison-partial-notice,
.comparison-hint,
.comparison-empty {
  margin: 0;
  padding: 10px 12px;
  border-radius: 9px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.comparison-alert {
  border: 1px solid rgba(196, 43, 28, 0.28);
  background: rgba(196, 43, 28, 0.08);
  color: var(--ink);
}

.comparison-warning,
.comparison-partial-notice {
  display: grid;
  gap: 5px;
  border: 1px solid rgba(202, 112, 0, 0.28);
  background: rgba(202, 112, 0, 0.08);
  color: var(--ink);
}

.comparison-hint,
.comparison-empty {
  background: var(--surface);
}

.comparison-trend-heading {
  align-items: end;
}

.comparison-metric-picker {
  display: grid;
  gap: 5px;
  min-width: min(100%, 210px);
  color: var(--muted);
  font-size: 11px;
}

.comparison-metric-picker select {
  width: 100%;
}

.comparison-section :deep(.chart-panel) {
  min-width: 0;
  margin: 0;
}

.comparison-table-scroll {
  width: 100%;
  max-width: 100%;
  overflow: auto;
  overscroll-behavior-inline: contain;
  border: 1px solid var(--line);
  border-radius: 10px;
}

.comparison-table {
  width: 100%;
  min-width: 720px;
  border-collapse: collapse;
  color: var(--ink);
  font-size: 12px;
}

.comparison-table th,
.comparison-table td {
  min-width: 150px;
  padding: 9px 10px;
  border-bottom: 1px solid var(--line);
  border-right: 1px solid var(--line);
  text-align: left;
  vertical-align: top;
  overflow-wrap: anywhere;
}

.comparison-table thead th {
  position: sticky;
  top: 0;
  z-index: 1;
  background: var(--surface-strong);
  color: var(--navy);
}

.comparison-table tbody th {
  background: var(--surface);
  font-weight: 700;
}

.comparison-table thead th:first-child,
.comparison-table tbody th:first-child {
  min-width: 88px;
}

.comparison-table thead th:nth-child(2),
.comparison-table tbody th:nth-child(2) {
  min-width: 160px;
}

.comparison-table th small {
  display: block;
  margin-top: 4px;
  color: var(--muted);
  font-size: 10px;
  font-weight: 400;
  overflow-wrap: anywhere;
}

.comparison-table td > strong {
  display: block;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}

.comparison-cell-state {
  display: block;
  margin-top: 4px;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.5;
}

.comparison-cell-reasons,
.comparison-table details,
.comparison-config-card details {
  margin-top: 6px;
  color: var(--muted);
  font-size: 11px;
}

.comparison-cell-reasons summary,
.comparison-table details summary,
.comparison-config-card details summary {
  cursor: pointer;
  color: var(--blue);
}

.comparison-cell-reasons ul,
.comparison-reason-list,
.comparison-component-list,
.comparison-source-resources {
  display: grid;
  gap: 4px;
  margin: 6px 0 0;
  padding-left: 18px;
  color: var(--muted);
  line-height: 1.5;
}

.comparison-models {
  gap: 14px;
}

.comparison-model-card {
  display: grid;
  gap: 12px;
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface);
}

.comparison-model-heading h4 {
  margin: 0;
  color: var(--navy);
  font-size: 14px;
}

.comparison-config-card h5 {
  margin-bottom: 0;
}

.comparison-config-card p {
  margin: 0;
  color: var(--muted);
  overflow-wrap: anywhere;
}

.comparison-config-card pre {
  max-height: 220px;
  margin: 8px 0;
  padding: 9px;
  overflow: auto;
  border-radius: 7px;
  background: var(--surface-strong);
  color: var(--ink);
  font-size: 10px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.comparison-source-resources {
  font-size: 10px;
}

.comparison-score-table {
  min-width: 660px;
}

.comparison-score-table th:first-child {
  min-width: 88px;
}

.comparison-evidence-link {
  margin-top: 7px;
  padding: 0;
  text-align: left;
}

.comparison-component-list {
  min-width: 190px;
  font-size: 10px;
}

.text-button:focus-visible,
.secondary-button:focus-visible,
.primary-button:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

@media (max-width: 760px) {
  .comparison-controls {
    grid-template-columns: minmax(0, 1fr);
  }

  .comparison-heading,
  .comparison-subheading,
  .comparison-load-heading,
  .comparison-model-heading {
    align-items: flex-start;
  }

  .comparison-heading {
    flex-direction: column;
  }

  .comparison-window {
    gap: 9px;
  }
}

@media (max-width: 480px) {
  .comparison-selection,
  .comparison-section,
  .comparison-loads {
    padding: 12px;
  }

  .comparison-subheading,
  .comparison-load-heading,
  .comparison-model-heading {
    flex-direction: column;
  }

  .comparison-mode {
    align-items: flex-start;
    flex-direction: column;
  }

  .comparison-window label {
    display: grid;
    gap: 4px;
  }

  .comparison-slot {
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .comparison-trend-heading {
    align-items: stretch;
  }

  .comparison-metric-picker {
    width: 100%;
  }
}
</style>
