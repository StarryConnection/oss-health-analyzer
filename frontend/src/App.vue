<template>
  <div class="app-shell" :data-theme="activeTheme">
    <header class="topbar">
      <div class="brand-block">
        <p class="eyebrow">OPEN SOURCE PROJECT INTELLIGENCE</p>
        <h1>开源软件项目活跃度与健康度趋势分析</h1>
        <p class="brand-description">
          基于月度开发行为数据的本地分析看板，帮助快速理解项目活跃度、协作度与响应度变化。
        </p>
      </div>
      <div class="topbar-actions">
        <nav class="view-switcher" aria-label="页面导航">
          <button
            type="button"
            :class="{ active: activeView === 'dashboard' }"
            :aria-current="activeView === 'dashboard' ? 'page' : undefined"
            @click="setActiveView('dashboard')"
          >
            数据看板
          </button>
          <button
            type="button"
            :class="{ active: activeView === 'analysis' }"
            :aria-current="activeView === 'analysis' ? 'page' : undefined"
            @click="setActiveView('analysis')"
          >
            新增分析
          </button>
          <button
            type="button"
            :class="{ active: activeView === 'workspace' }"
            :aria-current="activeView === 'workspace' ? 'page' : undefined"
            @click="setActiveView('workspace')"
          >
            本地工作台
          </button>
          <button
            type="button"
            :class="{ active: activeView === 'comparison' }"
            :aria-current="activeView === 'comparison' ? 'page' : undefined"
            @click="setActiveView('comparison')"
          >运行比较</button>
          <button
            type="button"
            :class="{ active: activeView === 'guide' }"
            :aria-current="activeView === 'guide' ? 'page' : undefined"
            @click="setActiveView('guide')"
          >
            使用说明
          </button>
        </nav>
        <div class="read-only-badge">
          <span class="lock-mark">▣</span>
          <div>
            <strong>{{ activeViewInfo.title }}</strong>
            <small>{{ activeViewInfo.detail }}</small>
          </div>
        </div>
        <label class="theme-control">
          <span>界面主题</span>
          <FluentSelect
            v-model="themePreference"
            :options="themeOptions"
            aria-label="界面主题"
          />
        </label>
      </div>
    </header>

    <main class="page-content">
      <template v-if="activeView === 'dashboard'">
      <section class="control-panel panel">
        <div class="control-heading">
          <div>
            <p class="section-kicker">EXPERIMENT RUN</p>
            <h2>选择分析运行</h2>
          </div>
          <button class="secondary-button" type="button" :disabled="loading || loadingRuns" @click="resetFilters">
            <span>↻</span>
            重置筛选
          </button>
        </div>

        <div class="controls-grid">
          <label class="field field-wide">
            <span>运行结果</span>
            <FluentSelect
              :model-value="selectedKey"
              :options="runOptions"
              :disabled="loadingRuns || !runs.length"
              :placeholder="loadingRuns ? '正在读取运行列表…' : runs.length ? '请选择运行结果' : '暂无可选运行结果'"
              aria-label="运行结果"
              @update:model-value="selectRun"
            />
          </label>
          <div class="field field-wide period-field">
            <div class="field-label-row">
              <span>时间范围</span>
              <span class="period-granularity">按月统计</span>
            </div>
            <button
              class="period-picker-trigger"
              :class="{ open: periodPickerOpen }"
              type="button"
              :disabled="periodPickerDisabled"
              aria-haspopup="dialog"
              :aria-expanded="periodPickerOpen"
              @click.stop="togglePeriodPicker"
            >
              <span class="period-trigger-icon">▣</span>
              <span class="period-trigger-value">{{ periodRangeLabel }}</span>
              <span class="period-trigger-chevron" :class="{ rotated: periodPickerOpen }">⌄</span>
            </button>
            <div v-if="periodPickerOpen" class="period-picker-popover" role="dialog" aria-label="时间范围选择" @click.stop>
              <aside class="period-presets">
                <p class="period-presets-title">时间维度</p>
                <button
                  type="button"
                  :class="{ active: pickerPreset === 'all' }"
                  @click="applyPeriodPreset('all')"
                >
                  全部时间
                  <span v-if="pickerPreset === 'all'" class="preset-check">✓</span>
                </button>
                <button
                  type="button"
                  :class="{ active: pickerPreset === 'recent-3' }"
                  @click="applyPeriodPreset('recent-3')"
                >最近 3 个月</button>
                <button
                  type="button"
                  :class="{ active: pickerPreset === 'recent-6' }"
                  @click="applyPeriodPreset('recent-6')"
                >最近 6 个月</button>
                <button
                  type="button"
                  :class="{ active: pickerPreset === 'recent-12' }"
                  @click="applyPeriodPreset('recent-12')"
                >最近 12 个月</button>
                <button
                  type="button"
                  :class="{ active: pickerPreset === 'custom' }"
                  @click="activateCustomPreset"
                >
                  自定义
                  <span v-if="pickerPreset === 'custom'" class="preset-check">✓</span>
                </button>
              </aside>
              <section class="period-calendar-panel">
                <div class="period-calendar-toolbar">
                  <button
                    class="calendar-nav-button"
                    type="button"
                    :disabled="!canPreviousCalendar"
                    aria-label="查看更早月份"
                    @click="moveCalendar(-1)"
                  >‹</button>
                  <div class="period-calendar-title">
                    <strong>{{ periodMonthPageLabel }}</strong>
                  </div>
                  <button
                    class="calendar-nav-button"
                    type="button"
                    :disabled="!canNextCalendar"
                    aria-label="查看更晚月份"
                    @click="moveCalendar(1)"
                  >›</button>
                </div>
                <div v-if="calendarMonths.length" class="period-month-view">
                  <div class="period-month-view-header">
                    <span>选择月份</span>
                    <small>当前数据 {{ availablePeriods.length }} 个月</small>
                  </div>
                  <div class="month-chip-grid">
                    <button
                      v-for="month in calendarMonths"
                      :key="month.period"
                      class="month-chip"
                      :class="{
                        'in-range': isPeriodInPickerRange(month.period),
                        'range-start': isPickerRangeStart(month.period),
                        'range-end': isPickerRangeEnd(month.period)
                      }"
                      type="button"
                      :aria-label="month.label + '，按月统计'"
                      @click="selectMonth(month.period)"
                    >
                      <span class="month-chip-name">{{ month.shortLabel }}</span>
                      <small>{{ month.yearLabel }}</small>
                    </button>
                  </div>
                </div>
                <p class="period-picker-hint">选择两个月份后会自动应用筛选，也可以使用下方按钮操作。</p>
                <div class="period-picker-footer">
                  <div class="period-picker-selection">
                    <span>已选范围</span>
                    <strong>{{ pendingPeriodRangeLabel }}</strong>
                  </div>
                  <div class="period-picker-actions">
                    <button class="text-button" type="button" @click="clearPickerRange">清除</button>
                    <button class="secondary-button" type="button" @click="closePeriodPicker">取消</button>
                    <button class="primary-button" type="button" :disabled="pickerApplyDisabled" @click="applyPickerRange">应用</button>
                  </div>
                </div>
              </section>
            </div>
            <div v-if="!availablePeriods.length" class="period-picker-placeholder">
              {{ periodRangeEmptyLabel }}
            </div>
          </div>
        </div>

        <div v-if="selectedRun" class="run-meta">
          <span class="meta-label">当前运行</span>
          <strong>{{ runRepositoryLabel(selectedRun) }}</strong>
          <span>{{ selectedRun.source_run_id }}</span>
          <span class="dot-separator">·</span>
          <span>{{ formatRunPeriodRange(selectedRun) }}</span>
          <span class="dot-separator">·</span>
          <span>{{ selectedRun.period_count }} 个月</span>
          <span class="commit-time-basis-label">Commit 时间口径：{{ commitTimeBasis.label }}</span>
          <span class="health-availability" :class="{ available: selectedRun.health_available }">
            <i></i>{{ selectedRun.health_available ? "健康度结果可用" : "暂无健康度结果" }}
          </span>
          <span class="health-availability" :class="{ available: selectedRun.candidate_health_available === true }">
            <i></i>{{ selectedRun.candidate_health_available === true ? "candidate-v1 已生成 · 未完成真实校准" : "candidate-v1 未生成" }}
          </span>
        </div>
        <p v-if="filterError" class="inline-error">{{ filterError }}</p>
      </section>

      <aside v-if="platformLimitations.length" class="health-notice platform-limitations" role="note" aria-label="平台结果存储限制">
        <span class="notice-icon" aria-hidden="true">i</span>
        <div>
          <strong>平台结果存储限制</strong>
          <span v-for="limitation in platformLimitations" :key="limitation">{{ limitation }}</span>
        </div>
      </aside>

      <div v-if="loadingRuns" class="state-card panel">
        <span class="spinner"></span>
        正在读取本地运行列表…
      </div>

      <div v-else-if="runs.length === 0 && !globalError" class="state-card panel empty-state dashboard-empty-state" role="status" aria-live="polite">
        <span class="state-icon" aria-hidden="true">◌</span>
        <div class="empty-state-content">
          <strong>当前没有可供查看的分析运行</strong>
          <p>运行结果和时间范围筛选暂不可用。这表示当前没有可显示的本地运行，不是加载失败。</p>
          <p>可前往“新增分析”查看创建流程，或打开“使用说明”了解本地数据看板。</p>
          <div class="empty-state-actions">
            <button class="primary-button" type="button" @click="setActiveView('analysis')">查看新增分析</button>
            <button class="secondary-button" type="button" @click="setActiveView('guide')">查看使用说明</button>
          </div>
        </div>
      </div>

      <div v-if="globalError" class="state-card panel error-state">
        <span class="state-icon">!</span>
        <div>
          <strong>数据加载失败</strong>
          <p>{{ globalError }}</p>
        </div>
        <button class="secondary-button" type="button" @click="runsListError ? loadRuns() : retryDetails()">
          {{ runsListError ? "重新读取运行列表" : "重试" }}
        </button>
      </div>

      <template v-if="selectedRun && !globalError">
        <section class="section-block">
          <div class="section-title-row">
            <div>
              <p class="section-kicker">AT A GLANCE</p>
              <h2>当前范围概览</h2>
            </div>
            <span v-if="loading" class="loading-caption"><span class="spinner small"></span>更新中</span>
            <span v-else class="range-caption">{{ rangeCaption }}</span>
          </div>

          <aside class="health-notice" role="note" aria-label="评分证据与质量限制">
            <span class="notice-icon" aria-hidden="true">!</span>
            <div><strong>评分质量未验证</strong><span>来源完整、有效权重达标只表示具备算法证据，不代表评分准确。独立真人参考仍不足；不把缺失补零，不启用 candidate-v2，默认模型保持不变。</span></div>
          </aside>
          <CoveragePanel
            :coverage="coverage"
            :resource-provenance="summary?.source?.resource_provenance"
            :message="coverageMessage"
            :pull-request-label="pullRequestLabel"
            :loading="loading"
            :error="coverageError"
          />
          <aside v-if="dashboardCommitTimeBasisNotice" class="health-notice" role="note">
            <span class="notice-icon" aria-hidden="true">!</span>
            <div>
              <strong>指标与健康数据已暂时隐藏</strong>
              <span>{{ dashboardCommitTimeBasisNotice }}</span>
            </div>
          </aside>

          <div class="summary-grid">
            <article class="summary-card primary-card">
              <div class="card-label">健康度总分 <span class="info-dot">i</span></div>
              <div class="card-value score-value">{{ formatScore(currentHealth?.overall_score) }}<small v-if="currentHealth?.overall_score !== null && currentHealth?.overall_score !== undefined"> / 100</small></div>
              <div class="card-footnote">当前筛选范围重新计算</div>
            </article>
            <article class="summary-card">
              <div class="card-label">健康等级 <span class="info-dot">i</span></div>
              <div class="card-value level-value">
                <span v-if="currentHealth" class="level-badge" :class="'level-' + healthLevel(currentHealth.overall_level)">
                  {{ levelLabel(currentHealth.overall_level) }}
                </span>
                <span v-else class="muted-value">暂无数据</span>
              </div>
              <div class="card-footnote">{{ currentHealth ? "baseline-v1 · 本地结果" : "暂无健康度结果" }}</div>
            </article>
            <article class="summary-card">
              <div class="card-label">最新月份分数 <span class="info-dot">i</span></div>
              <div class="card-value">{{ formatScore(currentHealth?.latest_score) }}</div>
              <div class="card-footnote">{{ currentHealth?.latest_period || "暂无数据" }}</div>
            </article>
            <article class="summary-card">
              <div class="card-label">整体趋势 <span class="info-dot">i</span></div>
              <div class="card-value trend-value" :class="'trend-' + trendDirection(currentHealth)">
                {{ trendLabel(currentHealth) }}
              </div>
              <div class="card-footnote">按当前范围首尾月份比较</div>
            </article>
            <article class="summary-card">
              <div class="card-label">Commit 总数</div>
              <div class="card-value">{{ formatCount(rangeTotals.commit_count) }}</div>
              <div class="card-footnote">{{ rangeTotalsFootnote }}</div>
            </article>
            <article class="summary-card">
              <div class="card-label">{{ pullRequestLabel }} 合并数</div>
              <div class="card-value">{{ formatCount(rangeTotals.pr_merged_count) }}</div>
              <div class="card-footnote">{{ rangeTotalsFootnote }}</div>
            </article>
            <article class="summary-card">
              <div class="card-label">活跃贡献者峰值</div>
              <div class="card-value">{{ formatCount(rangeTotals.active_contributor_peak) }}</div>
              <div class="card-footnote">{{ rangeTotalsFootnote }}</div>
            </article>
            <article class="summary-card">
              <div class="card-label">Contributor 快照 <span class="info-dot">i</span></div>
              <div class="card-value">{{ formatCount(snapshotContributorCount) }}</div>
              <div class="card-footnote">采集时快照数据</div>
            </article>
          </div>
        </section>

        <div v-if="healthError" class="health-notice">
          <span class="notice-icon">i</span>
          <div>
            <strong>健康度结果暂不可用</strong>
            <span>{{ healthError }}</span>
          </div>
          <button type="button" class="text-button" @click="retryHealth">重试</button>
        </div>

        <section class="model-comparison-panel panel">
          <p v-if="calibrationNotice" class="platform-calibration-note" role="note">{{ calibrationNotice }}</p>
          <div class="model-comparison-heading">
            <div>
              <p class="section-kicker">MODEL COMPARISON</p>
              <h2>健康度模型对比</h2>
            </div>
            <span class="range-caption">同一运行 · 当前筛选范围</span>
            <button
              class="secondary-button compact"
              type="button"
              :aria-pressed="candidateAreaVisible"
              aria-controls="candidate-health-area"
              @click="candidateAreaVisible = !candidateAreaVisible"
            >
              {{ candidateAreaVisible ? "隐藏 candidate-v1 区" : "显示 candidate-v1 区" }}
            </button>
          </div>
          <div class="model-comparison-grid">
            <article class="model-card model-card-baseline">
              <div class="model-card-heading">
                <span class="model-dot model-baseline"></span>
                <strong>baseline-v1</strong>
                <span class="model-role">默认模型</span>
              </div>
              <div class="model-card-score">{{ formatScore(currentHealth?.overall_score) }}</div>
              <div class="model-card-meta">
                <span>{{ levelLabel(currentHealth?.overall_level) }}</span>
                <span>最新 {{ formatScore(currentHealth?.latest_score) }}</span>
                <span>{{ trendLabel(currentHealth) }}</span>
              </div>
            </article>
            <article class="model-card model-card-candidate">
              <div class="model-card-heading">
                <span class="model-dot model-candidate"></span>
                <strong>calibrated-v1</strong>
                <span class="model-role">候选模型</span>
              </div>
              <div class="model-card-score">{{ formatScore(currentCalibratedHealth?.overall_score) }}</div>
              <div class="model-card-meta">
                <span>{{ levelLabel(currentCalibratedHealth?.overall_level) }}</span>
                <span>最新 {{ formatScore(currentCalibratedHealth?.latest_score) }}</span>
                <span>{{ trendLabel(currentCalibratedHealth) }}</span>
              </div>
            </article>
            <div class="model-delta-card">
              <span>整体分数差</span>
              <strong :class="deltaClass(modelScoreDelta)">{{ signedScore(modelScoreDelta) }}</strong>
              <small>calibrated-v1 − baseline-v1</small>
              <span v-if="calibratedHealthError" class="model-error">{{ calibratedHealthError }}</span>
            </div>
          </div>
          <div class="component-comparison">
            <div class="component-comparison-heading">
              <span>最新月份组件分数</span>
              <span>baseline-v1</span>
              <span>calibrated-v1</span>
            </div>
            <div v-for="row in modelComponentRows" :key="row.key" class="component-comparison-row">
              <span>{{ row.label }}</span>
              <strong>{{ formatScore(row.baseline) }}</strong>
              <strong class="candidate-score">{{ formatScore(row.calibrated) }}</strong>
            </div>
            <small>按各模型结果中的最新月份展示；暂无模型或组件数据时保留缺失状态。</small>
          </div>
        </section>

        <section v-if="candidateAreaVisible" id="candidate-health-area" class="model-comparison-panel panel" aria-labelledby="candidate-health-title">
          <div class="model-comparison-heading">
            <div>
              <p class="section-kicker">OPTIONAL CANDIDATE MODEL</p>
              <h2 id="candidate-health-title">candidate-v1 · 候选／未完成真实校准</h2>
              <p>独立于旧双模型展示；不替代 baseline-v1 或 calibrated-v1，也不参与旧默认图表。</p>
            </div>
            <span class="range-caption">{{ rangeCaption }}</span>
          </div>
          <p v-if="!candidateHealthRequested" class="comparison-hint" role="status">
            当前运行未生成 candidate-v1。旧运行不会自动重算，也不会联网补算。
          </p>
          <p v-else-if="candidateHealthLoading" class="comparison-hint" role="status" aria-live="polite">
            正在成对读取候选健康结果与评分解释…
          </p>
          <div v-else-if="candidateHealthError" class="health-notice" role="alert">
            <span class="notice-icon" aria-hidden="true">!</span>
            <div>
              <strong>候选成果读取或校验失败</strong>
              <span>{{ candidateHealthError }}</span>
            </div>
            <button type="button" class="text-button" @click="retryDetails">重新读取</button>
          </div>
          <template v-else-if="currentCandidateHealth">
            <article class="model-card model-card-candidate">
              <div class="model-card-heading">
                <span class="model-dot model-candidate"></span>
                <strong>candidate-v1</strong>
                <span class="model-role">候选 · 未完成真实校准</span>
              </div>
              <div class="model-card-score">{{ formatScore(currentCandidateHealth.overall_score) }}</div>
              <div class="model-card-meta">
                <span>{{ levelLabel(currentCandidateHealth.overall_level) }}</span>
                <span>最新 {{ formatScore(currentCandidateHealth.latest_score) }}</span>
                <span>{{ currentCandidateHealth.latest_period || "暂无可用月份" }}</span>
                <span>有效月份 {{ currentCandidateHealth.scored_period_count ?? "无可用值" }} / {{ currentCandidateHealth.period_count ?? "无可用值" }}</span>
              </div>
            </article>
            <ScoreExplanation
              id="candidate-score-explanation"
              tabindex="-1"
              model-label="candidate-v1"
              :pull-request-label="pullRequestLabel"
              :explanation="dashboardDataAllowed ? candidateHealthExplanation : null"
              :health-document="dashboardDataAllowed ? candidateHealth : null"
              :loading="candidateHealthLoading"
              :error="candidateHealthError"
            />
          </template>
          <p v-else class="comparison-hint" role="status">
            运行清单标记候选成果已生成，但当前没有可展示的有效配对结果；旧模型结果保持独立。
          </p>
        </section>

        <ActivityAlertsPanel
          :key="viewPreferenceWorkspaceId + selectedKey"
          :run="selectedRun"
          :allowed="dashboardDataAllowed"
          :scope-key="viewPreferenceWorkspaceId"
          :start-period="startPeriod"
          :end-period="endPeriod"
        />
        <InsightPanel :summary="dashboardInsights" :loading="loading" @evidence="openInsightEvidence" />
        <ContributorStructurePanel
          :structure="dashboardDataAllowed ? contributorStructure : null"
          :notice="contributorStructureMessage"
          :loading="loading"
        />

        <section class="score-explanations-grid" aria-label="逐月评分解释">
          <ScoreExplanation
            id="baseline-score-explanation"
            tabindex="-1"
            model-label="baseline-v1"
            :pull-request-label="pullRequestLabel"
            :explanation="dashboardDataAllowed ? healthExplanation : null"
            :loading="loading"
            :error="healthExplanationError"
          />
          <ScoreExplanation
            id="calibrated-score-explanation"
            tabindex="-1"
            model-label="calibrated-v1"
            :pull-request-label="pullRequestLabel"
            :explanation="dashboardDataAllowed ? calibratedHealthExplanation : null"
            :loading="loading"
            :error="calibratedExplanationError"
          />
        </section>

        <section class="charts-grid health-chart-grid">
          <ChartPanel
            title="健康度趋势"
            subtitle="总分与活跃度、协作度、响应度组件变化"
            :option="healthChartOption"
            :empty="!currentHealth || !periodRows.length"
            height="360px"
          />
          <ChartPanel
            title="社区活跃度"
            :subtitle="`Commit、Issue、${pullRequestLabel} 创建和 Release 数量`"
            :option="activityChartOption"
            :empty="!periodRows.length"
            height="360px"
          />
        </section>

        <section class="charts-grid lower-chart-grid">
          <ChartPanel
            title="协作度分析"
            :subtitle="`活跃贡献者、${pullRequestLabel} 合并率与处理数量`"
            :option="collaborationChartOption"
            :empty="!periodRows.length"
            height="320px"
          />
          <ChartPanel
            title="响应度分析"
            :subtitle="`Issue 关闭与 ${pullRequestLabel} 合并的中位时长（天）`"
            :option="responsivenessChartOption"
            :empty="!periodRows.length"
            height="320px"
          />
        </section>

        <section class="table-panel panel">
          <div class="table-heading">
            <div>
              <p class="section-kicker">MONTHLY DETAILS</p>
              <h2>月度明细数据</h2>
            </div>
            <div class="dashboard-export-tools">
              <span class="table-count">{{ periodRows.length }} 个月</span>
              <button
                class="secondary-button compact"
                type="button"
                :disabled="!canExport || exportBusy"
                @click="exportDashboard('csv')"
              >{{ exportBusy ? "正在保存" : "导出 CSV" }}</button>
              <button
                class="secondary-button compact"
                type="button"
                :disabled="!canExport || exportBusy"
                @click="exportDashboard('html')"
              >{{ exportBusy ? "正在保存" : "导出 HTML" }}</button>
            </div>
          </div>
          <p
            v-if="exportNotice"
            id="dashboard-export-status"
            class="dashboard-export-status"
            :class="`status-${exportNoticeKind}`"
            role="status"
            aria-live="polite"
          >{{ exportNotice }}</p>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>月份</th>
                  <th>健康度</th>
                  <th>候选分数</th>
                  <th>等级</th>
                  <th>候选等级</th>
                  <th>Commit</th>
                  <th>Issue</th>
                  <th>{{ pullRequestLabel }}</th>
                  <th>活跃贡献者</th>
                  <th>{{ pullRequestLabel }} 合并率</th>
                  <th>Issue 关闭时长</th>
                  <th>{{ pullRequestLabel }} 合并时长</th>
                  <th>Release</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in periodRows" :key="row.period" :id="`metrics-period-${row.period}`" tabindex="-1">
                  <td class="period-cell">{{ row.period }}</td>
                  <td class="score-cell">{{ formatScore(row.health?.score) }}</td>
                  <td class="score-cell candidate-score">{{ formatScore(row.calibratedHealth?.score) }}</td>
                  <td>
                    <span class="level-badge compact" :class="'level-' + healthLevel(row.health?.level)">
                      {{ levelLabel(row.health?.level) }}
                    </span>
                  </td>
                  <td>
                    <span class="level-badge compact" :class="'level-' + healthLevel(row.calibratedHealth?.level)">
                      {{ levelLabel(row.calibratedHealth?.level) }}
                    </span>
                  </td>
                  <td>{{ formatCount(row.commit_count) }}</td>
                  <td>{{ formatCount(row.issue_opened_count) }}</td>
                  <td>{{ formatCount(row.pr_opened_count) }}</td>
                  <td>{{ formatCount(row.active_contributor_count) }}</td>
                  <td>{{ formatRate(row.pr_merge_rate) }}</td>
                  <td>{{ formatDays(row.issue_closed_median_days, row.issue_closed_duration_sample_count) }}</td>
                  <td>{{ formatDays(row.pr_merged_median_days, row.pr_merged_duration_sample_count) }}</td>
                  <td>{{ formatCount(row.release_count) }}</td>
                </tr>
                <tr v-if="!periodRows.length">
                  <td colspan="13" class="table-empty">当前筛选范围没有月度记录。</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </template>

      <ExperimentPanel
        :experiment-reports="experimentReports"
        :annotation-reports="annotationReports"
        :selected-experiment-report-id="selectedExperimentReportId"
        :selected-annotation-report-id="selectedAnnotationReportId"
        :experiment-report="experimentReport"
        :annotation-report="annotationReport"
        :loading="reportsLoading"
        :error="reportsError"
        @select-experiment="handleExperimentReportChange"
        @select-annotation="handleAnnotationReportChange"
        @retry="retryReports"
      />

      <HiveWarehousePanel
        :reports="hiveReports"
        :selected-report-key="selectedHiveReportKey"
        :report="hiveReport"
        :loading="hiveReportsLoading || hiveReportLoading"
        :error="hiveReportsError"
        @select-report="handleHiveReportChange"
        @retry="retryHiveReports"
      />

      <HiveActivityPanel :report="hiveReport" :theme="activeTheme" />
      </template>

      <AnalysisWizard
        v-else-if="activeView === 'analysis'"
        @show-dashboard="setActiveView('dashboard')"
        @job-created="rememberCreatedJob"
        @show-workspace="showJobInWorkspace"
      />
      <WorkspacePanel
        v-else-if="activeView === 'workspace'"
        :runs="runs"
        :runs-loading="loadingRuns"
        :runs-error="runsListError"
        :focus-job-id="focusJobId"
        :reload-runs="loadRuns"
        :view-preference-tab="workspacePreferenceTab"
        :view-preference-search="workspacePreferenceSearch"
        :view-preference-reset-available="viewPreferenceWorkspaceReady && viewPreferencesReady"
        :workspace-id="viewPreferenceWorkspaceId || ''"
        :library-metadata="libraryMetadata"
        :library-metadata-ready="libraryMetadataReady"
        :library-metadata-busy="libraryMetadataBusy"
        :library-metadata-message="libraryMetadataMessage"
        :diagnostic-coverage="diagnosticCoverage"
        @show-analysis="setActiveView('analysis')"
        @open-run="openRunFromWorkspace"
        @retry-runs="loadRuns"
        @update:view-preference-tab="updateWorkspacePreferenceTab"
        @update:view-preference-search="updateWorkspacePreferenceSearch"
        @reset-view-preferences="resetWorkspaceViewPreferences"
        @retry-library-metadata="loadWorkspaceLibraryMetadata"
        @change-repository-metadata="changeRepositoryMetadata"
        @save-library-metadata-edit="saveLibraryMetadataEdit"
        @clean-library-metadata="cleanLibraryMetadata"
      />
      <UsageGuide v-else-if="activeView === 'guide'" @show-dashboard="setActiveView('dashboard')" />
      <KeepAlive :max="1">
        <ComparisonPanel v-if="activeView === 'comparison'" :runs="runs" :workspace-id="viewPreferenceWorkspaceId || ''"
          :library-metadata="libraryMetadata" :read-snapshot="readRunSnapshot"
          :export-available="!pywebviewPresent || pywebviewSaveAvailable"
          @open-evidence="openComparisonEvidence" @export-snapshot="prepareComparisonExport" />
      </KeepAlive>
      <ProposalBatchPanel v-if="activeView === 'comparison'" :runs="runs"
        :workspace-id="viewPreferenceWorkspaceId || ''" :calculate-batch="calculateProposalBatch" />
      <ProposalFixedTrendPanel v-if="activeView === 'comparison'" :runs="runs" :theme="activeTheme"
        :workspace-id="viewPreferenceWorkspaceId || ''" :calculate-trend="calculateProposalFixedTrend" :calculate-compare="calculateProposalFixedTrendCompare" />
      <section v-if="pendingComparisonExport" class="panel comparison-export-actions" aria-label="保存冻结的比较快照">
        <div><strong>当前比较快照已冻结</strong><p>后续选择或月份变更不会修改本次待保存的内容。选择 {{ pendingComparisonExport.comparison.selectedCount }} 项，成功 {{ pendingComparisonExport.comparison.successfulCount }} 项。</p></div>
        <button type="button" class="primary-button" :disabled="comparisonExportBusy" @click="saveComparisonExport('csv')">保存比较 CSV</button>
        <button type="button" class="primary-button" :disabled="comparisonExportBusy" @click="saveComparisonExport('html')">保存比较 HTML</button>
        <button type="button" class="secondary-button" :disabled="comparisonExportBusy" @click="pendingComparisonExport = null">关闭待保存快照</button>
      </section>
      <p v-if="comparisonExportMessage" class="panel comparison-export-actions" role="status">{{ comparisonExportMessage }}</p>
      <aside
        v-if="viewPreferenceMessage"
        class="view-preference-message"
        :class="viewPreferenceMessageKind === 'success' ? 'workspace-inline-success' : 'health-notice'"
        role="status"
      >
        <span v-if="viewPreferenceMessageKind !== 'success'" class="notice-icon" aria-hidden="true">!</span>
        <div>
          <strong v-if="viewPreferenceMessageKind === 'error'">视图偏好未能完整应用</strong>
          <strong v-else-if="viewPreferenceMessageKind === 'info'">视图偏好已回退</strong>
          <span>{{ viewPreferenceMessage }}</span>
        </div>
      </aside>
    </main>

    <footer class="footer">
      <span>看板与资料库保持只读；新增或重试任务仅在明确操作后访问所选平台 API。</span>
      <span>毕业设计 · 开源软件项目活跃度与健康度趋势评估</span>
    </footer>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import AnalysisWizard from "./components/AnalysisWizard.vue";
import ChartPanel from "./components/ChartPanel.vue";
import CoveragePanel from "./components/CoveragePanel.vue";
import ExperimentPanel from "./components/ExperimentPanel.vue";
import FluentSelect from "./components/FluentSelect.vue";
import HiveActivityPanel from "./components/HiveActivityPanel.vue";
import HiveWarehousePanel from "./components/HiveWarehousePanel.vue";
import ScoreExplanation from "./components/ScoreExplanation.vue";
import ContributorStructurePanel from "./components/ContributorStructurePanel.vue";
import InsightPanel from "./components/InsightPanel.vue";
import ActivityAlertsPanel from "./components/ActivityAlertsPanel.vue";
import {
  contributorStructureMatchesRun,
  contributorStructureNotice
} from "./contributorStructure.js";
import { buildInsightSummary } from "./insights.js";
import { insightEvidenceTarget } from "./insightPresentation.js";
import UsageGuide from "./components/UsageGuide.vue";
import WorkspacePanel from "./components/WorkspacePanel.vue";
import ComparisonPanel from "./components/ComparisonPanel.vue";
import ProposalBatchPanel from "./components/ProposalBatchPanel.vue";
import ProposalFixedTrendPanel from "./components/ProposalFixedTrendPanel.vue";
import { readRunSnapshot } from "./comparisonApi.js";
import { validateCandidateSnapshot } from "./candidateHealth.js";
import { buildComparisonExportSnapshot, comparisonRowsAsCsv, comparisonHtmlReport,
  comparisonExportFilename } from "./comparisonExport.js";
import { generateDashboardExport, saveDashboardExport } from "./export.js";
import { resolveCommitTimeBasis, resolveSnapshotCommitTimeBasis } from "./commitTimeBasis.js";
import { defaultViewPreferences } from "./viewPreferences.js";
import { createNativeViewPreferences } from "./nativeViewPreferences.js";
import { createNativeLibraryMetadata } from "./nativeLibraryMetadata.js";
import { repositoryMetadataKey, runMetadataKey, updateRepositoryMetadata,
  updateRunMetadata, removeOrphanedLibraryMetadata } from "./libraryMetadata.js";
import {
  createViewPreferenceRestoreLifecycle,
  mergeChangedViewPreferences,
  matchRunIdentity,
  restorablePeriodRange
} from "./viewPreferenceLifecycle.js";
import {
  canExportDashboard,
  createDashboardExportAction,
  healthExplanationLoadMessage
} from "./dashboardExport.js";
import {
  createRunSelectionController,
  formatRunPeriodRange,
  isCoverageDocumentFor,
  isHealthDocumentFor,
  isHealthExplanationFor,
  isV2RepositoryIdentity,
  isMetricsDocumentFor,
  isOptionalHealthNotFound,
  platformLimitationsFromResponse,
  sameRepositoryIdentity,
  runIdentity,
  runDisplayLabel
} from "./workspace.js";
import {
  ApiError,
  calculateProposalBatch,
  calculateProposalFixedTrend,
  calculateProposalFixedTrendCompare,
  fetchControlRuns,
  fetchControlLibrary,
  fetchAnnotationReport,
  fetchAnnotationReports,
  fetchExperimentReport,
  fetchExperimentReports,
  fetchCoverage,
  fetchHealth,
  fetchHealthExplanation,
  fetchHiveReport,
  fetchHiveReports,
  fetchMetrics,
  fetchRuns,
  fetchSummary,
  fetchRepositoryContributorStructure,
  fetchLegacyContributorStructure,
  fetchRepositoryCoverage,
  fetchRepositoryHealth,
  fetchRepositoryHealthExplanation,
  fetchRepositoryMetrics,
  fetchRepositorySummary,
  hasControlSession
} from "./api.js";

const VIEW_IDS = new Set(["dashboard", "analysis", "workspace", "comparison", "guide"]);
const WORKSPACE_TABS = new Set(["tasks", "data", "diagnostics"]);
const VIEW_PREFERENCE_FIELDS = new Set(["runIdentity", "periodRange", "view", "tab", "search"]);
const runs = ref([]);
const selectedKey = ref("");
const startPeriod = ref("");
const endPeriod = ref("");
const availablePeriods = ref([]);
const periodPickerOpen = ref(false);
const pickerPreset = ref("all");
const pickerStartPeriod = ref("");
const pickerEndPeriod = ref("");
const calendarStartIndex = ref(0);
const themePreference = ref("system");
const activeView = ref(readViewFromHash());
const workspacePreferenceTab = ref("tasks");
const workspacePreferenceSearch = ref("");
const viewPreferenceWorkspaceId = ref("");
const viewPreferenceWorkspaceReady = ref(false);
const viewPreferencesReady = ref(false);
const viewPreferencesRestorationCompleted = ref(false);
const viewPreferencesCleared = ref(false);
const viewPreferenceMessage = ref("");
const viewPreferenceMessageKind = ref("info");
const viewPreferenceRestore = createViewPreferenceRestoreLifecycle();
const manuallyChangedViewPreferenceFields = new Set();
const viewPreferenceStorage = createNativeViewPreferences();
const libraryMetadataStorage = createNativeLibraryMetadata();
const libraryMetadata = ref(null);
const libraryMetadataReady = ref(false);
const libraryMetadataBusy = ref(false);
const libraryMetadataMessage = ref("");
const pendingComparisonExport = ref(null);
const comparisonExportBusy = ref(false);
const comparisonExportMessage = ref("");
let libraryMetadataLoadController = null;
let libraryMetadataGeneration = 0;
let libraryMetadataWriteQueue = Promise.resolve();
let libraryMetadataPendingWrites = 0;
let viewPreferenceSavedBaseline = defaultViewPreferences();
let viewPreferenceScopeGeneration = 0;
let viewPreferenceOperationGeneration = 0;
let viewPreferenceLoadAbortController = null;
let viewPreferenceDisposed = false;
const focusJobId = ref("");
const systemPrefersDark = ref(false);
const summary = ref(null);
const metrics = ref(null);
const health = ref(null);
const calibratedHealth = ref(null);
const candidateHealth = ref(null);
const candidateHealthExplanation = ref(null);
const candidateHealthRequested = ref(false);
const candidateHealthLoading = ref(false);
const candidateHealthReadFailed = ref(false);
const candidateExplanationReadFailed = ref(false);
const candidateExplanationNotFound = ref(false);
const candidateHealthError = ref("");
const candidateAreaVisible = ref(false);
let candidateHealthAbortController = null;
let candidateHealthGeneration = 0;
const coverage = ref(null);
const contributorStructure = ref(null);
const contributorStructureMessage = ref("");
const healthExplanation = ref(null);
const calibratedHealthExplanation = ref(null);
const experimentReports = ref([]);
const annotationReports = ref([]);
const selectedExperimentReportId = ref("");
const selectedAnnotationReportId = ref("");
const experimentReport = ref(null);
const annotationReport = ref(null);
const hiveReports = ref([]);
const selectedHiveReportKey = ref("");
const hiveReport = ref(null);
const loadingRuns = ref(false);
const platformLimitations = ref([]);
const loading = ref(false);
const reportsListLoading = ref(false);
const reportsDetailLoading = ref(false);
const hiveReportsLoading = ref(false);
const hiveReportLoading = ref(false);
const reportsLoading = computed(() => reportsListLoading.value || reportsDetailLoading.value);
const globalError = ref("");
const runsListError = ref("");
const healthError = ref("");
const calibratedHealthError = ref("");
const coverageError = ref("");
const healthExplanationError = ref("");
const calibratedExplanationError = ref("");
const healthReadFailed = ref(false);
const calibratedHealthReadFailed = ref(false);
const coverageReadFailed = ref(false);
const healthExplanationReadFailed = ref(false);
const calibratedExplanationReadFailed = ref(false);
const healthExplanationNotFound = ref(false);
const calibratedExplanationNotFound = ref(false);
const loadedDashboardIdentity = ref("");
const exportBusy = ref(false);
const exportNotice = ref("");
const exportNoticeKind = ref("");
const pywebviewPresent = ref(typeof window !== "undefined" && Boolean(window.pywebview));
const pywebviewSaveAvailable = ref(
  typeof window !== "undefined" && typeof window.pywebview?.api?.save_report === "function"
);
const reportsError = ref("");
const hiveReportsError = ref("");
const filterError = ref("");
let reportListRequestSerial = 0;
let reportDetailRequestSerial = 0;
let hiveListRequestSerial = 0;
let hiveDetailRequestSerial = 0;
let systemMediaQuery = null;

const selectedRun = computed(() => runs.value.find((run) => runKey(run) === selectedKey.value) || null);
const pullRequestLabel = computed(() =>
  selectedRun.value?.repository_identity?.platform === "gitlab" ? "MR" : "PR"
);
const calibrationNotice = computed(() => {
  const platform = selectedRun.value?.repository_identity?.platform;
  return ["gitee", "gitlab"].includes(platform)
    ? "健康度模型为迁移应用，尚未针对该平台校准；分数只说明现有模型如何处理当前可用数据。"
    : "";
});
const dashboardIdentity = computed(() =>
  [selectedKey.value, startPeriod.value, endPeriod.value].join("\u0000")
);
const commitTimeBasis = computed(() => {
  const schemaVersion = selectedRun.value?.schema_version === 2 ? 2 : 1;
  const platform = selectedRun.value?.repository_identity?.platform ?? "github";
  if (!selectedRun.value || loadedDashboardIdentity.value !== dashboardIdentity.value) {
    return resolveCommitTimeBasis({ schemaVersion, platform, timeField: null, hasTimeField: true });
  }
  return resolveSnapshotCommitTimeBasis({
    schemaVersion,
    repositoryIdentity: selectedRun.value.repository_identity,
    summary: summary.value,
    health: health.value,
    healthExplanation: healthExplanation.value,
    calibratedHealth: calibratedHealth.value,
    calibratedExplanation: calibratedHealthExplanation.value,
    candidateHealth: candidateHealth.value,
    candidateExplanation: candidateHealthExplanation.value,
    coverage: coverage.value
  });
});
const dashboardDataAllowed = computed(() => Boolean(
  selectedRun.value && !loading.value && !globalError.value &&
  loadedDashboardIdentity.value === dashboardIdentity.value &&
  commitTimeBasis.value.status === "known"
));
const dashboardCommitTimeBasisNotice = computed(() => {
  if (!dashboardDataAllowed.value && !loading.value && !globalError.value &&
      loadedDashboardIdentity.value === dashboardIdentity.value && selectedRun.value) {
    const mismatch = commitTimeBasis.value.status === "mismatch";
    return `Commit 时间口径${commitTimeBasis.value.label}。${mismatch
      ? "摘要、健康度、评分解释或覆盖成果的声明相互冲突。"
      : "摘要或现存健康成果缺少可确认的来源标记/原生时间字段。"}请核对来源成果后重试；缺失且读取失败的模型文档不会被当作旧口径证据。`;
  }
  return "";
});
const diagnosticCoverage = computed(() =>
  !loading.value && !coverageReadFailed.value &&
  loadedDashboardIdentity.value === dashboardIdentity.value ? coverage.value : null
);
const coverageMessage = computed(() => {
  const messages = {
    full: "已记录资源满足请求窗口的完整性条件；这不表示覆盖所选平台的所有事件。",
    partial: "部分请求窗口或资源的采集、处理证据不完整。请结合逐月状态和统计限制阅读。",
    missing: "所选窗口缺少可用的来源采集证据。当前指标行仍按已保存结果显示。",
    unknown: "当前成果没有足够来源信息确认覆盖范围；完整性未知不表示真实零值。"
  };
  const status = coverage.value?.status;
  return Object.prototype.hasOwnProperty.call(messages, status) ? messages[status] : messages.unknown;
});
const rangeTotalsFootnote = computed(() => {
  const missing = (coverage.value?.periods || []).filter((item) =>
    item?.has_metrics === false &&
    (!startPeriod.value || item.period >= startPeriod.value) &&
    (!endPeriod.value || item.period <= endPeriod.value)
  ).length;
  return missing
    ? `${missing} 个月份缺少指标行；数值仅汇总已有行`
    : "当前范围";
});
const canExport = computed(() =>
  canExportDashboard({
    commitTimeBasisKnown: dashboardDataAllowed.value,
    selectedRun: selectedRun.value,
    loadingRuns: loadingRuns.value,
    loading: loading.value,
    globalError: globalError.value,
    filterError: filterError.value,
    identity: dashboardIdentity.value,
    loadedIdentity: loadedDashboardIdentity.value,
    summary: summary.value,
    metrics: metrics.value,
    health: health.value,
    healthReadFailed: healthReadFailed.value,
    calibratedHealth: calibratedHealth.value,
    calibratedHealthReadFailed: calibratedHealthReadFailed.value,
    coverage: coverage.value,
    coverageReadFailed: coverageReadFailed.value,
    healthExplanation: healthExplanation.value,
    healthExplanationReadFailed: healthExplanationReadFailed.value,
    healthExplanationNotFound: healthExplanationNotFound.value,
    calibratedExplanation: calibratedHealthExplanation.value,
    calibratedExplanationReadFailed: calibratedExplanationReadFailed.value,
    calibratedExplanationNotFound: calibratedExplanationNotFound.value,
    candidateRequested: candidateHealthRequested.value,
    candidateHealth: candidateHealth.value,
    candidateHealthReadFailed: candidateHealthReadFailed.value,
    candidateExplanation: candidateHealthExplanation.value,
    candidateExplanationReadFailed: candidateExplanationReadFailed.value,
    candidateExplanationNotFound: candidateExplanationNotFound.value,
    pywebviewPresent: pywebviewPresent.value,
    pywebviewSaveAvailable: pywebviewSaveAvailable.value
  })
);
function currentDashboardSnapshot() {
  return {
    repo: selectedRun.value?.repo,
    runId: selectedRun.value?.source_run_id,
    schemaVersion: selectedRun.value?.schema_version === 2 ? 2 : 1,
    repositoryIdentity: selectedRun.value?.schema_version === 2
      ? selectedRun.value.repository_identity
      : null,
    startPeriod: startPeriod.value,
    endPeriod: endPeriod.value,
    summary: summary.value,
    metrics: metrics.value,
    health: health.value,
    calibratedHealth: calibratedHealth.value,
    coverage: coverage.value,
    healthExplanation: healthExplanation.value,
    calibratedExplanation: calibratedHealthExplanation.value,
    candidateHealth: candidateHealth.value,
    candidateExplanation: candidateHealthExplanation.value,
    // 可选扩展：未生成时为 null，导出侧按空单元格处理，不写成零值。
    contributorStructure: contributorStructure.value
  };
}
const dashboardInsights = computed(() => {
  if (!dashboardDataAllowed.value || loadingRuns.value || !summary.value || !metrics.value) return null;
  try { return buildInsightSummary(currentDashboardSnapshot()); } catch { return null; }
});
const dashboardExportAction = createDashboardExportAction({
  canExport: () => canExport.value,
  getIdentity: () => dashboardIdentity.value,
  getSnapshot: () => ({ ...currentDashboardSnapshot(), insightSummary: dashboardInsights.value }),
  generate: generateDashboardExport,
  save: saveDashboardArtifact,
  onState: ({ busy, notice, kind }) => {
    exportBusy.value = busy;
    exportNotice.value = notice;
    exportNoticeKind.value = kind;
  }
});
const runSelection = createRunSelectionController({
  getSelectedKey: () => selectedKey.value,
  setSelectedKey: (key) => { selectedKey.value = key; },
  resetDetails: resetSelectedRunDetails
});
const themeOptions = [
  { value: "system", label: "跟随系统" },
  { value: "light", label: "浅色模式" },
  { value: "dark", label: "黑夜模式" }
];
const runOptions = computed(() =>
  runs.value.map((run) => ({
    value: runKey(run),
    label: runDisplayLabel(run),
    title: run.source_run_id
  }))
);
const activeTheme = computed(() => {
  if (themePreference.value === "dark") {
    return "dark";
  }
  if (themePreference.value === "light") {
    return "light";
  }
  return systemPrefersDark.value ? "dark" : "light";
});
const activeViewInfo = computed(() => ({
  dashboard: { title: "本地只读数据", detail: "数据来自本地文件 · 不写入源数据" },
  analysis: { title: "显式本地任务", detail: "最终确认后才访问所选平台" },
  workspace: { title: "本地应用状态", detail: "任务、数据与诊断集中查看" },
  comparison: { title: "本地运行比较", detail: "同平台实例 · 来源与模型证据" },
  guide: { title: "内置使用说明", detail: "查看操作方法与数据边界" }
}[activeView.value] || { title: "本地只读数据", detail: "不写入源数据" }));

const PERIOD_MONTH_PAGE_SIZE = 12;
const periodPickerDisabled = computed(
  () => loadingRuns.value || loading.value || !selectedRun.value || !availablePeriods.value.length
);
const activePeriodPreset = computed(() => {
  if (!startPeriod.value && !endPeriod.value) {
    return "all";
  }
  const lastPeriod = availablePeriods.value[availablePeriods.value.length - 1];
  for (const count of [3, 6, 12]) {
    const firstIndex = Math.max(availablePeriods.value.length - count, 0);
    if (startPeriod.value === availablePeriods.value[firstIndex] && endPeriod.value === lastPeriod) {
      return `recent-${count}`;
    }
  }
  return "custom";
});
const pickerApplyDisabled = computed(
  () => Boolean(pickerStartPeriod.value && !pickerEndPeriod.value)
);
const pendingPeriodRangeLabel = computed(() => {
  if (!availablePeriods.value.length) {
    return "暂无可选月份";
  }
  if (!pickerStartPeriod.value && !pickerEndPeriod.value) {
    return `全部 ${availablePeriods.value[0]} — ${availablePeriods.value[availablePeriods.value.length - 1]}`;
  }
  if (pickerStartPeriod.value && !pickerEndPeriod.value) {
    return `${pickerStartPeriod.value} — 请选择结束月份`;
  }
  return `${pickerStartPeriod.value} — ${pickerEndPeriod.value}`;
});
const calendarMonths = computed(() => {
  const periods = availablePeriods.value;
  if (!periods.length) {
    return [];
  }
  const maxStart = Math.max(periods.length - PERIOD_MONTH_PAGE_SIZE, 0);
  const start = Math.min(Math.max(calendarStartIndex.value, 0), maxStart);
  return periods.slice(start, start + PERIOD_MONTH_PAGE_SIZE).map(toMonthOption);
});
const canPreviousCalendar = computed(() => calendarStartIndex.value > 0);
const canNextCalendar = computed(
  () => calendarStartIndex.value < Math.max(availablePeriods.value.length - PERIOD_MONTH_PAGE_SIZE, 0)
);
const periodMonthPageLabel = computed(() => {
  const years = [...new Set(calendarMonths.value.map((month) => month.yearLabel))];
  if (!years.length) {
    return "选择月份";
  }
  return years.length === 1 ? years[0] : years[0] + " — " + years[years.length - 1];
});
const periodRangeEmptyLabel = computed(() => {
  if (!selectedRun.value) {
    return "暂无可选月份";
  }
  return loading.value ? "正在准备月份范围…" : "暂无月份成果";
});
const periodRangeLabel = computed(() => {
  if (!availablePeriods.value.length) {
    return periodRangeEmptyLabel.value;
  }
  const start = startPeriod.value || availablePeriods.value[0];
  const end = endPeriod.value || availablePeriods.value[availablePeriods.value.length - 1];
  return !startPeriod.value && !endPeriod.value ? `全部 ${start} — ${end}` : `${start} — ${end}`;
});

const chartPalette = computed(() => {
  if (activeTheme.value === "dark") {
    return {
      primary: "#4aa7ff",
      navy: "#82c7ff",
      teal: "#5bd2c9",
      blue: "#74b9ff",
      slate: "#91a9c5",
      amber: "#f6c453",
      violet: "#b39bff",
      axis: "#9fb1c8",
      line: "#3b506a",
      split: "#2a3b52",
      tooltip: "#0d1d32",
      legend: "#b4c3d5",
      colors: ["#4aa7ff", "#5bd2c9", "#91a9c5", "#f6c453"]
    };
  }
  return {
    primary: "#176fc1",
    navy: "#163d73",
    teal: "#159b9b",
    blue: "#45a8dc",
    slate: "#8aa6d8",
    amber: "#e5a52b",
    violet: "#7965c5",
    axis: "#738198",
    line: "#dbe3ed",
    split: "#edf1f5",
    tooltip: "#102744",
    legend: "#68758b",
    colors: ["#176fc1", "#54b9b3", "#8aa6d8", "#e5a52b"]
  };
});

const THEME_STORAGE_KEY = "project-health-dashboard-theme";

watch(
  activeTheme,
  (theme) => {
    if (typeof document !== "undefined") {
      document.documentElement.dataset.theme = theme;
    }
  },
  { immediate: true }
);

watch(themePreference, (preference) => {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, preference);
  } catch {
    // Local storage may be unavailable in private browsing; the theme still works for this session.
  }
});

watch(dashboardIdentity, () => dashboardExportAction.invalidate(), { flush: "sync" });

const currentHealth = computed(() =>
  (!dashboardDataAllowed.value || filterError.value ? null : health.value));
const currentCalibratedHealth = computed(() =>
  (!dashboardDataAllowed.value || filterError.value ? null : calibratedHealth.value));
const currentCandidateHealth = computed(() =>
  (!dashboardDataAllowed.value || filterError.value ? null : candidateHealth.value));
const displayedMetrics = computed(() => {
  if (!dashboardDataAllowed.value || filterError.value) {
    return { items: [] };
  }
  return metrics.value;
});

const periodRows = computed(() => {
  const items = displayedMetrics.value?.items || [];
  const healthByPeriod = new Map((currentHealth.value?.periods || []).map((item) => [item.period, item]));
  const calibratedHealthByPeriod = new Map(
    (currentCalibratedHealth.value?.periods || []).map((item) => [item.period, item])
  );
  return items.map((item) => ({
    ...item,
    health: healthByPeriod.get(item.period) || null,
    calibratedHealth: calibratedHealthByPeriod.get(item.period) || null
  }));
});

const modelScoreDelta = computed(() => {
  const baseline = currentHealth.value?.overall_score;
  const candidate = currentCalibratedHealth.value?.overall_score;
  if (baseline === null || baseline === undefined || candidate === null || candidate === undefined) {
    return null;
  }
  return Number((Number(candidate) - Number(baseline)).toFixed(2));
});

const modelComponentRows = computed(() => [
  {
    key: "activity",
    label: "活跃度",
    baseline: latestComponentScore(currentHealth.value, "activity"),
    calibrated: latestComponentScore(currentCalibratedHealth.value, "activity")
  },
  {
    key: "collaboration",
    label: "协作度",
    baseline: latestComponentScore(currentHealth.value, "collaboration"),
    calibrated: latestComponentScore(currentCalibratedHealth.value, "collaboration")
  },
  {
    key: "responsiveness",
    label: "响应度",
    baseline: latestComponentScore(currentHealth.value, "responsiveness"),
    calibrated: latestComponentScore(currentCalibratedHealth.value, "responsiveness")
  }
]);

const rangeTotals = computed(() => {
  const rows = displayedMetrics.value?.items || [];
  if (!rows.length) {
    return {
      commit_count: null,
      pr_merged_count: null,
      active_contributor_peak: null
    };
  }
  return {
    commit_count: sumField(rows, "commit_count"),
    pr_merged_count: sumField(rows, "pr_merged_count"),
    active_contributor_peak: maxField(rows, "active_contributor_count")
  };
});

const snapshotContributorCount = computed(() => dashboardDataAllowed.value
  ? summary.value?.snapshot?.contributor_count ?? null
  : null);

const rangeCaption = computed(() => {
  if (filterError.value) {
    return "筛选条件有误";
  }
  const count = displayedMetrics.value?.period_count;
  return count === null || count === undefined ? "等待数据" : "当前范围 · " + count + " 个月";
});

const chartPeriods = computed(() => periodRows.value.map((row) => row.period));

const healthChartOption = computed(() => {
  const rows = periodRows.value;
  const palette = chartPalette.value;
  const series = [
    lineSeries("baseline-v1 总分", rows.map((row) => row.health?.score ?? null), palette.navy, 3),
    lineSeries("活跃度", rows.map((row) => row.health?.components?.activity ?? null), palette.teal),
    lineSeries("协作度", rows.map((row) => row.health?.components?.collaboration ?? null), palette.blue),
    lineSeries("响应度", rows.map((row) => row.health?.components?.responsiveness ?? null), palette.amber)
  ];
  if (currentCalibratedHealth.value) {
    series.splice(
      1,
      0,
      lineSeries("calibrated-v1 总分", rows.map((row) => row.calibratedHealth?.score ?? null), palette.violet, 2)
    );
  }
  return baseChartOption({
    yAxis: {
      min: 0,
      max: 100,
      interval: 20,
      axisLabel: { color: palette.axis }
    },
    series
  });
});

const activityChartOption = computed(() => {
  const rows = periodRows.value;
  const palette = chartPalette.value;
  const pullRequest = pullRequestLabel.value;
  return baseChartOption({
    series: [
      barSeries("Commit", rows.map((row) => row.commit_count), palette.primary),
      barSeries("新建 Issue", rows.map((row) => row.issue_opened_count), palette.teal),
      barSeries(`新建 ${pullRequest}`, rows.map((row) => row.pr_opened_count), palette.slate),
      barSeries("Release", rows.map((row) => row.release_count), palette.amber)
    ]
  });
});

const collaborationChartOption = computed(() => {
  const rows = periodRows.value;
  const palette = chartPalette.value;
  const pullRequest = pullRequestLabel.value;
  return baseChartOption({
    yAxis: [
      {
        type: "value",
        name: "数量",
        nameTextStyle: { color: palette.axis },
        axisLabel: { color: palette.axis },
        splitLine: { lineStyle: { color: palette.split } }
      },
      {
        type: "value",
        name: "合并率",
        min: 0,
        max: 100,
        axisLabel: { color: palette.axis, formatter: "{value}%" },
        splitLine: { show: false }
      }
    ],
    series: [
      barSeries("活跃贡献者", rows.map((row) => row.active_contributor_count), palette.primary),
      barSeries(`${pullRequest} 关闭数`, rows.map((row) => row.pr_closed_count), palette.slate),
      barSeries(`${pullRequest} 合并数`, rows.map((row) => row.pr_merged_count), palette.teal),
      {
        name: `${pullRequest} 合并率`,
        type: "line",
        yAxisIndex: 1,
        smooth: true,
        connectNulls: false,
        symbol: "circle",
        symbolSize: 7,
        itemStyle: { color: palette.amber },
        lineStyle: { width: 2, color: palette.amber },
        data: rows.map((row) => (row.pr_merge_rate === null || row.pr_merge_rate === undefined ? null : row.pr_merge_rate * 100))
      }
    ]
  });
});

const responsivenessChartOption = computed(() => {
  const rows = periodRows.value;
  const palette = chartPalette.value;
  const pullRequest = pullRequestLabel.value;
  return baseChartOption({
    yAxis: {
      min: 0,
      axisLabel: { color: palette.axis, formatter: "{value}" }
    },
    series: [
      lineSeries("Issue 关闭中位数（天）", rows.map((row) => row.issue_closed_median_days ?? null), palette.primary),
      lineSeries(`${pullRequest} 合并中位数（天）`, rows.map((row) => row.pr_merged_median_days ?? null), palette.amber)
    ]
  });
});

function runKey(run) {
  return runIdentity(run);
}

function runRepositoryLabel(run) {
  const identity = run?.repository_identity;
  if (!isV2RepositoryIdentity(identity)) {
    return run?.repo || "未知仓库";
  }
  const platform = { github: "GitHub", gitee: "Gitee", gitlab: "GitLab" }[identity.platform] || identity.platform;
  return `${platform} · ${identity.path || run.repo} · ${identity.instance_url}`;
}

function detailMatchesRun(document, run) {
  if (!document || document.repo !== run?.repo ||
      document.source_run_id !== run?.source_run_id) {
    return false;
  }
  if (run.schema_version === 2) {
    return document.schema_version === 2 &&
      sameRepositoryIdentity(document.repository_identity, run.repository_identity);
  }
  return document.schema_version !== 2;
}

function beginCandidateHealthRead(run, query, repositoryId) {
  candidateHealthAbortController?.abort();
  candidateHealthAbortController = null;
  const generation = ++candidateHealthGeneration;
  candidateHealthRequested.value = run?.candidate_health_available === true;
  candidateHealthLoading.value = candidateHealthRequested.value;
  candidateHealthReadFailed.value = false;
  candidateExplanationReadFailed.value = false;
  candidateExplanationNotFound.value = false;
  candidateHealthError.value = "";
  candidateHealth.value = null;
  candidateHealthExplanation.value = null;
  if (!candidateHealthRequested.value) {
    return Promise.resolve({ generation, requested: false, results: null });
  }

  const controller = new AbortController();
  candidateHealthAbortController = controller;
  const options = { ...query, model: "candidate-v1", signal: controller.signal };
  const requests = repositoryId
    ? [
        () => fetchRepositoryHealth(repositoryId, run.source_run_id, options),
        () => fetchRepositoryHealthExplanation(repositoryId, run.source_run_id, options)
      ]
    : [
        () => fetchHealth(run.repo, run.source_run_id, options),
        () => fetchHealthExplanation(run.repo, run.source_run_id, options)
      ];
  return Promise.allSettled(requests.map(request => Promise.resolve().then(request)))
    .then(results => ({ generation, requested: true, results }));
}

function applyCandidateHealthRead(candidateRead, run, query, repositoryId) {
  if (!candidateRead || candidateRead.generation !== candidateHealthGeneration ||
      candidateHealthAbortController?.signal.aborted) return;
  if (candidateHealthAbortController) candidateHealthAbortController = null;
  candidateHealthLoading.value = false;
  if (!candidateRead.requested) return;

  const [healthResult, explanationResult] = candidateRead.results || [];
  const healthMissing = healthResult?.status === "rejected" && isOptionalHealthNotFound(healthResult.reason);
  const explanationMissing = explanationResult?.status === "rejected" &&
    isOptionalHealthNotFound(explanationResult.reason);
  candidateExplanationNotFound.value = explanationMissing;
  candidateHealthReadFailed.value = healthResult?.status !== "fulfilled" && !healthMissing;
  candidateExplanationReadFailed.value = explanationResult?.status !== "fulfilled" && !explanationMissing;

  if (healthMissing || explanationMissing || healthResult?.status !== "fulfilled" ||
      explanationResult?.status !== "fulfilled") {
    if (healthMissing && explanationMissing) {
      candidateHealthReadFailed.value = true;
      candidateHealthError.value = "运行清单已确认候选成果存在，但健康结果和解释接口均返回 404；候选成果状态不一致，已阻止导出。";
    } else if (healthMissing || explanationMissing) {
      candidateHealthReadFailed.value = candidateHealthReadFailed.value || healthMissing;
      candidateExplanationReadFailed.value = candidateExplanationReadFailed.value ||
        (explanationMissing && Boolean(healthResult?.status === "fulfilled"));
      candidateHealthError.value = "候选健康结果与评分解释未成对（其中一项返回 404）；这不是“未生成”状态，已阻止导出。";
    } else {
      const failed = [healthResult, explanationResult].find(result => result?.status === "rejected");
      candidateHealthError.value = `candidate-v1 读取失败：${failed?.reason?.message || "本地服务未能读取候选成果"}。请重试；该状态与未生成不同。`;
    }
    return;
  }

  const options = {
    repo: run.repo,
    runId: run.source_run_id,
    repositoryId,
    repositoryIdentity: repositoryId ? run.repository_identity : null,
    modelId: "candidate-v1",
    startPeriod: query.startPeriod,
    endPeriod: query.endPeriod
  };
  const healthDocument = healthResult.value;
  const explanationDocument = explanationResult.value;
  if (!isHealthDocumentFor(healthDocument, options) || !isHealthExplanationFor(
    explanationDocument,
    { ...options, healthPeriods: healthDocument?.periods }
  )) {
    candidateHealthReadFailed.value = true;
    candidateExplanationReadFailed.value = true;
    candidateHealthError.value = "candidate-v1 健康结果或解释的运行身份、范围、模型或月份不一致；已拒绝显示并阻止导出。";
    return;
  }

  try {
    validateCandidateSnapshot({
      repo: run.repo,
      runId: run.source_run_id,
      schemaVersion: run.schema_version === 2 ? 2 : 1,
      repositoryIdentity: repositoryId ? run.repository_identity : null,
      startPeriod: query.startPeriod,
      endPeriod: query.endPeriod,
      summary: summary.value,
      metrics: metrics.value,
      coverage: coverage.value,
      candidateHealth: healthDocument,
      candidateExplanation: explanationDocument
    });
  } catch (error) {
    candidateHealthReadFailed.value = true;
    candidateExplanationReadFailed.value = true;
    candidateHealthError.value = ["candidate_signature_material_missing", "candidate_signature_material_unsupported"].includes(error?.code)
      ? "candidate-v1 签名核验协议缺失或版本不支持；请重新读取配套服务或使用本轮新包，已阻止导出。"
      : "candidate-v1 冻结证据未通过完整性校验；已拒绝显示并阻止导出。";
    return;
  }
  candidateHealth.value = healthDocument;
  candidateHealthExplanation.value = explanationDocument;
}

function saveDashboardArtifact(artifact) {
  const hasPywebview = typeof window !== "undefined" && Boolean(window.pywebview);
  const bridge = hasPywebview ? window.pywebview?.api || {} : undefined;
  return saveDashboardExport(artifact, { bridge });
}

function refreshPywebviewAvailability() {
  pywebviewPresent.value = typeof window !== "undefined" && Boolean(window.pywebview);
  pywebviewSaveAvailable.value =
    typeof window !== "undefined" && typeof window.pywebview?.api?.save_report === "function";
}

function exportDashboard(format) {
  return dashboardExportAction.run(format);
}

function resetSelectedRunDetails() {
  candidateHealthAbortController?.abort();
  candidateHealthAbortController = null;
  candidateHealthGeneration += 1;
  candidateHealthRequested.value = false;
  candidateHealthLoading.value = false;
  candidateHealthReadFailed.value = false;
  candidateExplanationReadFailed.value = false;
  candidateExplanationNotFound.value = false;
  candidateHealthError.value = "";
  candidateHealth.value = null;
  candidateHealthExplanation.value = null;
  loading.value = false;
  globalError.value = "";
  healthError.value = "";
  calibratedHealthError.value = "";
  coverageError.value = "";
  healthExplanationError.value = "";
  calibratedExplanationError.value = "";
  healthReadFailed.value = false;
  calibratedHealthReadFailed.value = false;
  coverageReadFailed.value = false;
  healthExplanationReadFailed.value = false;
  calibratedExplanationReadFailed.value = false;
  healthExplanationNotFound.value = false;
  calibratedExplanationNotFound.value = false;
  loadedDashboardIdentity.value = "";
  exportNotice.value = "";
  exportNoticeKind.value = "";
  filterError.value = "";
  summary.value = null;
  metrics.value = null;
  health.value = null;
  calibratedHealth.value = null;
  coverage.value = null;
  healthExplanation.value = null;
  calibratedHealthExplanation.value = null;
  startPeriod.value = "";
  endPeriod.value = "";
  availablePeriods.value = [];
  pickerStartPeriod.value = "";
  pickerEndPeriod.value = "";
  pickerPreset.value = "all";
  calendarStartIndex.value = 0;
  closePeriodPicker();
}

function periodIndex(period, fallback) {
  const index = availablePeriods.value.indexOf(period);
  return index >= 0 ? index : fallback;
}

function toMonthOption(period) {
  const [year, month] = period.split("-").map(Number);
  return {
    period,
    label: `${year}年${month}月`,
    shortLabel: `${month}月`,
    yearLabel: `${year}年`
  };
}

function isPeriodInPickerRange(period) {
  if (!pickerStartPeriod.value) {
    return false;
  }
  if (!pickerEndPeriod.value) {
    return period === pickerStartPeriod.value;
  }
  return period >= pickerStartPeriod.value && period <= pickerEndPeriod.value;
}

function isPickerRangeStart(period) {
  return Boolean(pickerStartPeriod.value) && period === pickerStartPeriod.value;
}

function isPickerRangeEnd(period) {
  return Boolean(pickerEndPeriod.value) && period === pickerEndPeriod.value;
}

function selectMonth(period) {
  markViewPreferenceInteraction();
  pickerPreset.value = "custom";
  if (!pickerStartPeriod.value || pickerEndPeriod.value) {
    pickerStartPeriod.value = period;
    pickerEndPeriod.value = "";
    return;
  }
  if (period < pickerStartPeriod.value) {
    pickerEndPeriod.value = pickerStartPeriod.value;
    pickerStartPeriod.value = period;
  } else {
    pickerEndPeriod.value = period;
  }
  if (pickerStartPeriod.value && pickerEndPeriod.value) {
    applyPickerRange();
  }
}

function togglePeriodPicker() {
  if (periodPickerDisabled.value) {
    return;
  }
  if (periodPickerOpen.value) {
    closePeriodPicker();
  } else {
    openPeriodPicker();
  }
}

function openPeriodPicker() {
  const firstPeriod = availablePeriods.value[0];
  const currentStart = startPeriod.value || firstPeriod;
  const maxStart = Math.max(availablePeriods.value.length - PERIOD_MONTH_PAGE_SIZE, 0);
  pickerStartPeriod.value = startPeriod.value;
  pickerEndPeriod.value = endPeriod.value;
  pickerPreset.value = activePeriodPreset.value;
  const defaultCalendarIndex = startPeriod.value ? periodIndex(currentStart, maxStart) : maxStart;
  const pageStart = startPeriod.value
    ? Math.floor(defaultCalendarIndex / PERIOD_MONTH_PAGE_SIZE) * PERIOD_MONTH_PAGE_SIZE
    : maxStart;
  calendarStartIndex.value = Math.min(Math.max(pageStart, 0), maxStart);
  periodPickerOpen.value = true;
}

function closePeriodPicker() {
  periodPickerOpen.value = false;
}

function clearPickerRange() {
  pickerStartPeriod.value = "";
  pickerEndPeriod.value = "";
  pickerPreset.value = "all";
}

function activateCustomPreset() {
  pickerPreset.value = "custom";
}

function applyPeriodPreset(preset) {
  const periods = availablePeriods.value;
  if (!periods.length) {
    return;
  }
  pickerPreset.value = preset;
  if (preset === "all") {
    pickerStartPeriod.value = "";
    pickerEndPeriod.value = "";
  } else if (preset === "custom") {
    return;
  } else {
    const count = Number(preset.replace("recent-", ""));
    pickerStartPeriod.value = periods[Math.max(periods.length - count, 0)];
    pickerEndPeriod.value = periods[periods.length - 1];
  }
  void applyPickerRange();
}

function applyPickerRange() {
  if (pickerApplyDisabled.value) {
    return;
  }
  markViewPreferenceInteraction("periodRange");
  const firstPeriod = availablePeriods.value[0];
  const lastPeriod = availablePeriods.value[availablePeriods.value.length - 1];
  const isAll =
    !pickerStartPeriod.value ||
    !pickerEndPeriod.value ||
    (pickerStartPeriod.value === firstPeriod && pickerEndPeriod.value === lastPeriod);
  startPeriod.value = isAll ? "" : pickerStartPeriod.value;
  endPeriod.value = isAll ? "" : pickerEndPeriod.value;
  filterError.value = "";
  closePeriodPicker();
  if (selectedRun.value) {
    void loadDetails();
  }
  persistCurrentViewPreferences();
}

function moveCalendar(offset) {
  const maxStart = Math.max(availablePeriods.value.length - PERIOD_MONTH_PAGE_SIZE, 0);
  calendarStartIndex.value = Math.min(
    Math.max(calendarStartIndex.value + offset * PERIOD_MONTH_PAGE_SIZE, 0),
    maxStart
  );
}

function handleDocumentClick(event) {
  if (
    periodPickerOpen.value &&
    (!event.target || typeof event.target.closest !== "function" || !event.target.closest(".period-field"))
  ) {
    closePeriodPicker();
  }
}

function handleDocumentKeydown(event) {
  if (event.key === "Escape" && periodPickerOpen.value) {
    closePeriodPicker();
  }
}

function setViewPreferenceMessage(message, kind = "info") {
  viewPreferenceMessage.value = message;
  viewPreferenceMessageKind.value = kind;
}

function markViewPreferenceInteraction(...fields) {
  viewPreferenceRestore.noteUserAction();
  for (const field of fields) {
    if (VIEW_PREFERENCE_FIELDS.has(field)) {
      manuallyChangedViewPreferenceFields.add(field);
    }
  }
  viewPreferencesCleared.value = false;
  return viewPreferenceRestore.interactionToken();
}

function isCurrentViewPreferenceScope(workspaceId, scopeGeneration) {
  return !viewPreferenceDisposed && workspaceId === viewPreferenceWorkspaceId.value &&
    scopeGeneration === viewPreferenceScopeGeneration;
}

function currentViewPreferenceValues() {
  return {
    runIdentity: selectedRun.value ? runKey(selectedRun.value) : "",
    periodRange: {
      startPeriod: startPeriod.value,
      endPeriod: endPeriod.value
    },
    view: activeView.value,
    tab: workspacePreferenceTab.value,
    search: workspacePreferenceSearch.value
  };
}

async function persistCurrentViewPreferences() {
  if (!viewPreferencesReady.value || !viewPreferenceWorkspaceId.value ||
      viewPreferencesCleared.value) {
    return false;
  }
  const workspaceId = viewPreferenceWorkspaceId.value;
  const scopeGeneration = viewPreferenceScopeGeneration;
  if (!viewPreferencesRestorationCompleted.value && !manuallyChangedViewPreferenceFields.size) {
    return false;
  }
  const current = currentViewPreferenceValues();
  const preferences = viewPreferencesRestorationCompleted.value
    ? current
    : mergeChangedViewPreferences(
      viewPreferenceSavedBaseline,
      current,
      manuallyChangedViewPreferenceFields
    );
  const operation = ++viewPreferenceOperationGeneration;
  const result = await viewPreferenceStorage.save(workspaceId, preferences);
  if (!isCurrentViewPreferenceScope(workspaceId, scopeGeneration) ||
      operation !== viewPreferenceOperationGeneration) {
    return false;
  }
  if (result.status === "saved") {
    viewPreferenceSavedBaseline = preferences;
    if (viewPreferenceMessage.value) {
      viewPreferenceMessage.value = "";
    }
    return true;
  }
  setViewPreferenceMessage(
    result.message || "视图偏好保存失败；当前页面仍可使用，但关闭后可能不会保留。",
    "error"
  );
  return false;
}

async function resetWorkspaceViewPreferences() {
  if (!viewPreferenceWorkspaceReady.value || !viewPreferenceWorkspaceId.value) {
    setViewPreferenceMessage("未读取到可信的工作区身份，无法重置视图偏好。", "error");
    return false;
  }
  if (!viewPreferencesReady.value) {
    setViewPreferenceMessage("工作区视图偏好尚未读取，暂时无法重置。", "error");
    return false;
  }
  const workspaceId = viewPreferenceWorkspaceId.value;
  const scopeGeneration = viewPreferenceScopeGeneration;
  const previousBaseline = viewPreferenceSavedBaseline;
  viewPreferenceRestore.noteUserAction();
  manuallyChangedViewPreferenceFields.clear();
  viewPreferencesCleared.value = true;
  viewPreferenceSavedBaseline = defaultViewPreferences();
  const operation = ++viewPreferenceOperationGeneration;
  const result = await viewPreferenceStorage.clear(workspaceId);
  if (!isCurrentViewPreferenceScope(workspaceId, scopeGeneration) ||
      operation !== viewPreferenceOperationGeneration) {
    return false;
  }
  if (result.status === "cleared") {
    setViewPreferenceMessage(
      "已清除此工作区的视图偏好；当前页面、数据与分析结果未改动。下次启动将使用默认视图。",
      "success"
    );
    return true;
  }
  viewPreferencesCleared.value = false;
  viewPreferenceSavedBaseline = previousBaseline;
  setViewPreferenceMessage(
    result.message || "未能清除此工作区的视图偏好；当前页面、数据与分析结果未改动。",
    "error"
  );
  return false;
}

function updateWorkspacePreferenceTab(tab) {
  if (!WORKSPACE_TABS.has(tab)) return;
  markViewPreferenceInteraction("tab");
  workspacePreferenceTab.value = tab;
  void persistCurrentViewPreferences();
}

function updateWorkspacePreferenceSearch(search) {
  if (typeof search !== "string") return;
  markViewPreferenceInteraction("search");
  workspacePreferenceSearch.value = search;
  void persistCurrentViewPreferences();
}

async function restoreCurrentWorkspaceViewPreferences() {
  if (!hasControlSession()) {
    return;
  }
  viewPreferenceLoadAbortController?.abort();
  const loadAbortController = new AbortController();
  viewPreferenceLoadAbortController = loadAbortController;
  const bootstrap = viewPreferenceRestore.begin();
  const libraryPromise = fetchControlLibrary({ signal: loadAbortController.signal }).then(response => {
    if (response?.schema_version !== 1 || response.platform_results_included !== true ||
        !response.workspace_status || !Array.isArray(response.items)) {
      throw new ApiError("工作区和运行清单响应结构无效。", 0);
    }
    return response;
  });
  const [workspaceResult, listResult] = await Promise.allSettled([
    libraryPromise,
    loadRuns({ responsePromise: libraryPromise })
  ]);
  if (!viewPreferenceRestore.isCurrentRequest(bootstrap)) {
    return;
  }
  if (workspaceResult.status !== "fulfilled") {
    setViewPreferenceMessage(
      "未能读取受保护的工作区身份，本次不会恢复或保存视图偏好。",
      "error"
    );
    viewPreferenceRestore.finishRequest(bootstrap);
    return;
  }

  const workspaceId = workspaceResult.value?.workspace_status?.workspace?.id;
  const token = viewPreferenceRestore.bindWorkspace(bootstrap, workspaceId);
  if (!token) {
    setViewPreferenceMessage(
      "工作区身份格式无效，本次不会恢复或保存视图偏好。",
      "error"
    );
    viewPreferenceRestore.finishRequest(bootstrap);
    return;
  }
  const scopeGeneration = ++viewPreferenceScopeGeneration;
  viewPreferenceWorkspaceId.value = workspaceId;
  viewPreferenceWorkspaceReady.value = true;
  viewPreferencesReady.value = false;
  viewPreferencesRestorationCompleted.value = false;
  viewPreferencesCleared.value = false;
  void loadWorkspaceLibraryMetadata();

  const loaded = await viewPreferenceStorage.load(workspaceId, {
    signal: loadAbortController.signal
  });
  if (viewPreferenceLoadAbortController === loadAbortController) {
    viewPreferenceLoadAbortController = null;
  }
  if (!viewPreferenceRestore.isCurrentRequest(bootstrap) ||
      !isCurrentViewPreferenceScope(workspaceId, scopeGeneration)) {
    return;
  }
  if (loaded.status === "cancelled") {
    viewPreferenceRestore.finishRequest(token);
    return;
  }
  if (loaded.status !== "loaded") {
    setViewPreferenceMessage(
      loaded.message || "视图偏好读取失败；本次未恢复或保存偏好。",
      "error"
    );
    viewPreferenceRestore.finishRequest(token);
    return;
  }
  viewPreferenceSavedBaseline = loaded.preferences;
  viewPreferencesReady.value = true;

  if (!viewPreferenceRestore.isCurrent(token)) {
    if (manuallyChangedViewPreferenceFields.size) {
      await persistCurrentViewPreferences();
    }
    viewPreferenceRestore.finishRequest(token);
    return;
  }

  if (listResult.status !== "fulfilled" || listResult.value?.status !== "success" ||
      !listResult.value.isCurrent?.()) {
    setViewPreferenceMessage(
      "运行清单未能成功读取，本次未应用已保存的视图偏好；可在数据资料库重新读取。",
      "error"
    );
    viewPreferenceRestore.finishRequest(token);
    return;
  }

  const preferences = loaded.preferences;
  const matchedRun = matchRunIdentity(runs.value, preferences.runIdentity, runIdentity);
  if (preferences.runIdentity && !matchedRun) {
    setViewPreferenceMessage("已保存的运行已不在当前清单中；保留当前运行并继续使用。", "info");
  } else if (matchedRun) {
    const restoredDetails = await selectRun(runKey(matchedRun), {
      userInitiated: false,
      force: true
    });
    if (!viewPreferenceRestore.isCurrent(token) ||
        !isCurrentViewPreferenceScope(workspaceId, scopeGeneration)) {
      viewPreferenceRestore.finishRequest(token);
      return;
    }
    const savedRange = preferences.periodRange;
    if (savedRange.startPeriod || savedRange.endPeriod) {
      if (restoredDetails?.status === "success" &&
          loadedDashboardIdentity.value === [runKey(matchedRun), "", ""].join("\u0000")) {
        const periodRange = restorablePeriodRange(savedRange, availablePeriods.value);
        if (periodRange) {
          startPeriod.value = periodRange.startPeriod;
          endPeriod.value = periodRange.endPeriod;
          if (periodRange.startPeriod || periodRange.endPeriod) {
            await loadDetails();
            if (!viewPreferenceRestore.isCurrent(token) ||
                !isCurrentViewPreferenceScope(workspaceId, scopeGeneration)) {
              viewPreferenceRestore.finishRequest(token);
              return;
            }
          }
        } else {
          setViewPreferenceMessage(
            "已保存的月份范围不在当前运行的可用月份中，已改为显示全部月份。",
            "info"
          );
        }
      } else {
        setViewPreferenceMessage(
          "当前运行的月份清单未能读取，已忽略已保存的月份范围。",
          "info"
        );
      }
    }
  } else if (preferences.periodRange.startPeriod || preferences.periodRange.endPeriod) {
    setViewPreferenceMessage("已保存的月份范围没有对应的运行，已保留全部月份。", "info");
  }

  if (!viewPreferenceRestore.isCurrent(token) ||
      !isCurrentViewPreferenceScope(workspaceId, scopeGeneration)) {
    viewPreferenceRestore.finishRequest(token);
    return;
  }
  workspacePreferenceTab.value = preferences.tab;
  workspacePreferenceSearch.value = preferences.search;
  setActiveView(preferences.view, { userInitiated: false });
  viewPreferencesRestorationCompleted.value = true;
  manuallyChangedViewPreferenceFields.clear();
  viewPreferenceRestore.finish(token);
}

async function loadWorkspaceLibraryMetadata() {
  const workspaceId = viewPreferenceWorkspaceId.value;
  const scope = viewPreferenceScopeGeneration;
  if (!viewPreferenceWorkspaceReady.value || !/^workspace-[a-f0-9]{64}$/.test(workspaceId)) return;
  const generation = ++libraryMetadataGeneration;
  libraryMetadataLoadController?.abort();
  const controller = new AbortController();
  libraryMetadataLoadController = controller;
  libraryMetadataReady.value = false;
  libraryMetadataBusy.value = true;
  libraryMetadata.value = null;
  libraryMetadataMessage.value = "";
  const result = await libraryMetadataStorage.load(workspaceId, {signal:controller.signal});
  if (!isCurrentViewPreferenceScope(workspaceId,scope) || generation !== libraryMetadataGeneration) return;
  libraryMetadataLoadController = null;
  libraryMetadataBusy.value = false;
  if (result.status === "loaded") {
    libraryMetadata.value = result.metadata;
    libraryMetadataReady.value = true;
  } else if (result.status !== "cancelled") {
    libraryMetadataMessage.value = result.message || "收藏和备注读取失败，请重新读取后再修改。";
  }
}

function updateLibraryMetadata(makeNext) {
  const workspaceId = viewPreferenceWorkspaceId.value;
  const scope = viewPreferenceScopeGeneration;
  const generation = libraryMetadataGeneration;
  if (!libraryMetadataReady.value || !isCurrentViewPreferenceScope(workspaceId,scope)) return;
  libraryMetadataBusy.value = true;
  libraryMetadataMessage.value = "";
  libraryMetadataPendingWrites += 1;
  const current = () => isCurrentViewPreferenceScope(workspaceId,scope) && generation === libraryMetadataGeneration;
  const perform = async () => {
    if (!current() || !libraryMetadataReady.value) return;
    const next = makeNext(libraryMetadata.value,workspaceId);
    if (!next) {
      libraryMetadataMessage.value = "记录未通过验证。别名最多80字符、备注最多1000字符，请勿包含凭据、URL、本机路径或非法控制字符。";
      return;
    }
    const result = await libraryMetadataStorage.save(workspaceId,next);
    if (!current()) return;
    if (result.status === "saved") libraryMetadata.value = next;
    else libraryMetadataMessage.value = result.message || "收藏和备注保存失败，原有记录仍保留。";
  };
  const result = libraryMetadataWriteQueue.then(perform,perform);
  libraryMetadataWriteQueue = result.then(()=>undefined,()=>undefined);
  return result.finally(() => {
    libraryMetadataPendingWrites -= 1;
    if (current()) libraryMetadataBusy.value = libraryMetadataPendingWrites > 0;
  });
}

function libraryRunIsCurrent(run) {
  const identity = runIdentity(run);
  return !!identity && runs.value.some(item => runIdentity(item) === identity);
}
function changeRepositoryMetadata({run,changes}) {
  if (!libraryRunIsCurrent(run)) return;
  return updateLibraryMetadata((value,scope) => updateRepositoryMetadata(value,scope,repositoryMetadataKey(run),changes));
}
function saveLibraryMetadataEdit({run,alias,note}) {
  if (!libraryRunIsCurrent(run)) return;
  return updateLibraryMetadata((value,scope) => {
    const next = updateRepositoryMetadata(value,scope,repositoryMetadataKey(run),{alias});
    return next ? updateRunMetadata(next,scope,runMetadataKey(run),note) : null;
  });
}
function cleanLibraryMetadata() {
  if (loadingRuns.value || runsListError.value) return;
  return updateLibraryMetadata((value,scope) => removeOrphanedLibraryMetadata(value,scope,{
    repositoryKeys:runs.value.map(repositoryMetadataKey),runIdentities:runs.value.map(runMetadataKey)}));
}

function setActiveView(view, { userInitiated = true } = {}) {
  if (!VIEW_IDS.has(view)) {
    return;
  }
  const changed = activeView.value !== view;
  if (userInitiated) {
    markViewPreferenceInteraction("view");
  }
  activeView.value = view;
  if (view === "comparison") void nextTick(() => window.dispatchEvent(new Event("resize")));
  closePeriodPicker();
  if (typeof window !== "undefined") {
    window.history.replaceState(null, "", `#${view}`);
    if (userInitiated || changed) {
      window.scrollTo({ top: 0, behavior: "auto" });
    }
  }
  if (userInitiated) {
    void persistCurrentViewPreferences();
  }
}

function readViewFromHash() {
  if (typeof window === "undefined") {
    return "dashboard";
  }
  const view = window.location.hash.replace(/^#/, "");
  return VIEW_IDS.has(view) ? view : "dashboard";
}

function handleHashChange() {
  markViewPreferenceInteraction("view");
  activeView.value = readViewFromHash();
  closePeriodPicker();
  void persistCurrentViewPreferences();
}

function rememberCreatedJob(job) {
  focusJobId.value = String(job?.job_id || "");
}

function showJobInWorkspace(job) {
  rememberCreatedJob(job);
  markViewPreferenceInteraction("view", "tab", "search");
  workspacePreferenceTab.value = "tasks";
  workspacePreferenceSearch.value = "";
  setActiveView("workspace", { userInitiated: false });
  void persistCurrentViewPreferences();
}

function prepareComparisonExport(selection) {
  if (comparisonExportBusy.value) return;
  try {
    pendingComparisonExport.value = buildComparisonExportSnapshot({...selection,
      workspaceId:viewPreferenceWorkspaceId.value,metadata:libraryMetadata.value,
      generatedAt:new Date().toISOString()});
    comparisonExportMessage.value = "";
  } catch {
    comparisonExportMessage.value = "比较快照未通过身份或成果校验，请重新读取后导出。";
  }
}
async function saveComparisonExport(format) {
  if (comparisonExportBusy.value || !pendingComparisonExport.value) return;
  comparisonExportBusy.value = true;
  comparisonExportMessage.value = "";
  try {
    const snapshot = pendingComparisonExport.value;
    const artifact = {format,filename:comparisonExportFilename(snapshot,format),
      mimeType:format === "csv" ? "text/csv;charset=utf-8" : "text/html;charset=utf-8",
      content:format === "csv" ? comparisonRowsAsCsv(snapshot) : comparisonHtmlReport(snapshot)};
    const result = await saveDashboardArtifact(artifact);
    comparisonExportMessage.value = result.status === "saved" ? "比较快照已保存。"
      : result.status === "cancelled" ? "已取消保存，目标文件未修改。"
      : result.message || "比较快照保存失败，请重试。";
  } catch {
    comparisonExportMessage.value = "比较快照保存失败，原有目标仍保留，请重试。";
  } finally {comparisonExportBusy.value = false;}
}
async function openInsightEvidence({summary: insight, fact, period}) {
  if (insight !== dashboardInsights.value || !selectedRun.value) return;
  const target = insightEvidenceTarget(insight, fact, period);
  if (!target || target.runId !== selectedRun.value.source_run_id || target.repo !== selectedRun.value.repo) return;
  await openComparisonEvidence({ ...target, run: selectedRun.value });
}
async function openComparisonEvidence({run,startPeriod:requestedStart,endPeriod:requestedEnd,modelId,metric}) {
  if (!libraryRunIsCurrent(run) || !/^\d{4}-(0[1-9]|1[0-2])$/.test(requestedStart) ||
      requestedStart !== requestedEnd || !(["baseline-v1","calibrated-v1","candidate-v1"].includes(modelId) ||
      ["commit_count", "active_contributor_count"].includes(metric))) return;
  const intent = markViewPreferenceInteraction("runIdentity","periodRange","view");
  const key = runKey(run);
  runSelection.invalidateListRequests(); loadingRuns.value = false;
  setActiveView("dashboard",{userInitiated:false});
  if (modelId === "candidate-v1") candidateAreaVisible.value = true;
  const initial = await selectRun(key,{userInitiated:false,force:true});
  if (!viewPreferenceRestore.isCurrentInteraction(intent) || selectedKey.value !== key || initial.status !== "success" || globalError.value) return;
  startPeriod.value = requestedStart; endPeriod.value = requestedEnd; filterError.value = "";
  const result = await loadDetails({preserveCurrent:true});
  if (!viewPreferenceRestore.isCurrentInteraction(intent) || selectedKey.value !== key || result.status !== "success" || globalError.value) return;
  await nextTick();
  if (modelId) {
    const panelId = modelId === "baseline-v1" ? "baseline-score-explanation"
      : modelId === "calibrated-v1" ? "calibrated-score-explanation"
        : "candidate-score-explanation";
    const panel = document.getElementById(panelId);
    if (panel) panel.open = true;
  }
  const target = document.getElementById(modelId ? `${modelId}-period-${requestedStart}` : `metrics-period-${requestedStart}`);
  if (target) { target.focus(); target.scrollIntoView({ block: "start", behavior: "auto" }); }
  void persistCurrentViewPreferences();
}

async function openRunFromWorkspace(run) {
  const intent = markViewPreferenceInteraction();
  const key = runKey(run);
  if (!runs.value.some((item) => runKey(item) === key)) {
    const listResult = await loadRuns({
      preferredKey: key,
      loadSelection: false,
      deferSelectionLoad: true
    });
    if (!viewPreferenceRestore.isCurrentInteraction(intent)) {
      return;
    }
    if (!runSelection.isCurrentListResult(listResult) || runsListError.value) {
      return;
    }
  } else {
    runSelection.invalidateListRequests();
    loadingRuns.value = false;
  }
  if (!runs.value.some((item) => runKey(item) === key)) {
    runsListError.value = "选中的运行尚未出现在数据资料库中，请稍后刷新。";
    if (selectedRun.value && !runSelection.hasCurrentDetails(selectedKey.value)) {
      void loadDetails();
    }
    return;
  }
  markViewPreferenceInteraction("runIdentity", "periodRange", "view");
  void selectRun(key, { userInitiated: false, force: true });
  setActiveView("dashboard", { userInitiated: false });
  void persistCurrentViewPreferences();
}

function readThemePreference() {
  if (typeof window === "undefined") {
    return "system";
  }
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    return ["system", "light", "dark"].includes(stored) ? stored : "system";
  } catch {
    return "system";
  }
}

function updateSystemTheme(event) {
  systemPrefersDark.value = Boolean(event.matches);
}

function sumField(rows, field) {
  if (rows.some((row) => typeof row[field] !== "number" || !Number.isFinite(row[field]))) {
    return null;
  }
  return rows.reduce((total, row) => total + row[field], 0);
}

function maxField(rows, field) {
  if (!rows.length || rows.some((row) => typeof row[field] !== "number" || !Number.isFinite(row[field]))) {
    return null;
  }
  return Math.max(...rows.map((row) => row[field]));
}

function baseChartOption({ yAxis = {}, series = [] }) {
  const palette = chartPalette.value;
  return {
    animation: true,
    animationDuration: 420,
    animationDurationUpdate: 360,
    animationEasing: "cubicOut",
    animationEasingUpdate: "cubicOut",
    color: palette.colors,
    grid: { left: 45, right: 24, top: 36, bottom: 42, containLabel: true },
    tooltip: {
      trigger: "axis",
      backgroundColor: palette.tooltip,
      borderWidth: 0,
      textStyle: { color: "#fff" },
      valueFormatter: (value) => (value === null || value === undefined ? "暂无数据" : value)
    },
    legend: {
      bottom: 0,
      icon: "roundRect",
      itemWidth: 12,
      itemHeight: 8,
      textStyle: { color: palette.legend, fontSize: 12 }
    },
    xAxis: {
      type: "category",
      boundaryGap: Array.isArray(series) && series.some((item) => item.type === "bar"),
      data: chartPeriods.value,
      axisLine: { lineStyle: { color: palette.line } },
      axisTick: { show: false },
      axisLabel: { color: palette.axis, interval: "auto" }
    },
    yAxis,
    series
  };
}

function lineSeries(name, data, color, width = 2) {
  return {
    name,
    type: "line",
    smooth: true,
    connectNulls: false,
    symbol: "circle",
    symbolSize: 6,
    itemStyle: { color },
    lineStyle: { color, width },
    data
  };
}

function barSeries(name, data, color) {
  return {
    name,
    type: "bar",
    barMaxWidth: 16,
    itemStyle: { color, borderRadius: [4, 4, 0, 0] },
    data
  };
}

function formatScore(value) {
  return value === null || value === undefined || Number.isNaN(Number(value)) ? "未知 / 不可用" : Number(value).toFixed(1);
}

function latestComponentScore(result, component) {
  const periods = result?.periods || [];
  const latest =
    periods.find((period) => period.period === result?.latest_period) ||
    periods[periods.length - 1];
  return latest?.components?.[component] ?? null;
}

function formatCount(value) {
  return value === null || value === undefined ? "未知 / 不可用" : Number(value).toLocaleString("zh-CN");
}

function formatRate(value) {
  return value === null || value === undefined ? "未知 / 不可用" : (Number(value) * 100).toFixed(1) + "%";
}

function formatDays(value, sampleCount) {
  if (value === null || value === undefined) {
    return sampleCount === 0 ? "无样本" : "未知 / 不可用";
  }
  return Number(value).toFixed(2) + " 天";
}

function deltaClass(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "delta-neutral";
  }
  return Number(value) > 0 ? "delta-positive" : Number(value) < 0 ? "delta-negative" : "delta-neutral";
}

function signedScore(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "暂无";
  }
  const number = Number(value);
  return (number > 0 ? "+" : "") + number.toFixed(2);
}

function healthLevel(value) {
  return ["healthy", "stable", "warning", "risk", "unknown"].includes(value) ? value : "unknown";
}

function levelLabel(value) {
  return {
    healthy: "健康",
    stable: "稳定",
    warning: "预警",
    risk: "风险",
    unknown: "未知"
  }[healthLevel(value)];
}

function trendDirection(value) {
  const direction = value?.trend?.direction;
  return ["up", "down", "stable"].includes(direction) ? direction : "unknown";
}

function trendLabel(value) {
  return {
    up: "上升",
    down: "下降",
    stable: "稳定",
    unknown: "暂无数据"
  }[trendDirection(value)];
}

function healthErrorMessage(error) {
  if (error instanceof ApiError && error.status === 404) {
    return "当前运行没有 health.json，指标和明细仍可正常查看。";
  }
  return error?.message || "健康度文件读取失败，指标和明细仍可正常查看。";
}

function calibratedHealthErrorMessage(error) {
  if (error instanceof ApiError && error.status === 404) {
    return "当前运行没有 health-calibrated.json。";
  }
  return error?.message || "候选模型结果读取失败。";
}

function resolveHealthRead(result, run, modelId, query, formatError) {
  if (result.status === "rejected") {
    return {
      document: null,
      failed: !isOptionalHealthNotFound(result.reason),
      message: formatError(result.reason)
    };
  }
  if (!isHealthDocumentFor(result.value, {
    repo: run.repo,
    runId: run.source_run_id,
    repositoryId: run.schema_version === 2 ? run.repository_identity.repository_id : "",
    repositoryIdentity: run.schema_version === 2 ? run.repository_identity : null,
    modelId,
    startPeriod: query.startPeriod,
    endPeriod: query.endPeriod
  })) {
    return {
      document: null,
      failed: true,
      message: "健康度响应与当前运行、范围或模型不一致，请重新读取。"
    };
  }
  return { document: result.value, failed: false, message: "" };
}

async function loadRuns({
  preferredKey = "",
  loadSelection = true,
  deferSelectionLoad = false,
  responsePromise = null
} = {}) {
  const requestId = runSelection.beginListRequest();
  loadingRuns.value = true;
  platformLimitations.value = [];
  runsListError.value = "";
  globalError.value = "";
  try {
    const response = responsePromise ? await responsePromise
      : hasControlSession() ? await fetchControlRuns() : await fetchRuns();
    if (!runSelection.isCurrentListRequest(requestId)) {
      return { status: "stale", requestId };
    }
    if (!response || !Array.isArray(response.items)) {
      throw new ApiError("运行列表响应结构无效。", 0);
    }
    if (response.items.some((run) => run?.schema_version === 2 &&
        (!isV2RepositoryIdentity(run.repository_identity) || !run.source_run_id || !run.repo))) {
      throw new ApiError("v2 运行缺少完整的平台身份，已拒绝显示以避免混用结果。", 0);
    }
    platformLimitations.value = platformLimitationsFromResponse(response);
    runs.value = response.items;
    const selection = runSelection.reconcile(runs.value, {
      preferredKey,
      loadSelection,
      deferSelectionLoad
    });
    if (selection.shouldLoad) {
      void loadDetails({ preserveCurrent: selection.hadCurrentDetails });
    }
    return {
      status: "success",
      requestId,
      selectedKey: selection.key,
      isCurrent: () => runSelection.isCurrentListRequest(requestId)
    };
  } catch (error) {
    if (runSelection.isCurrentListRequest(requestId)) {
      const message = error?.message || "运行列表读取失败。";
      platformLimitations.value = [];
      runs.value = [];
      runSelection.failList(() => {
        runsListError.value = message;
        globalError.value = message;
      });
      return {
        status: "error",
        requestId,
        error,
        message,
        isCurrent: () => runSelection.isCurrentListRequest(requestId)
      };
    }
    return { status: "stale", requestId };
  } finally {
    if (runSelection.isCurrentListRequest(requestId)) {
      loadingRuns.value = false;
    }
  }
}

async function loadDetails({ preserveCurrent = false } = {}) {
  const run = selectedRun.value;
  if (!run) {
    return { status: "skipped" };
  }
  const key = runKey(run);
  loading.value = true;
  globalError.value = "";
  healthError.value = "";
  calibratedHealthError.value = "";
  coverageError.value = "";
  coverageReadFailed.value = false;
  healthExplanationError.value = "";
  calibratedExplanationError.value = "";
  healthReadFailed.value = false;
  calibratedHealthReadFailed.value = false;
  healthExplanationReadFailed.value = false;
  calibratedExplanationReadFailed.value = false;
  healthExplanationNotFound.value = false;
  calibratedExplanationNotFound.value = false;
  loadedDashboardIdentity.value = "";
  healthExplanation.value = null;
  calibratedHealthExplanation.value = null;
  if (!preserveCurrent) {
    summary.value = null;
    metrics.value = null;
    health.value = null;
    calibratedHealth.value = null;
    coverage.value = null;
    if (!startPeriod.value && !endPeriod.value) {
      availablePeriods.value = [];
    }
  }

  const query = {
    startPeriod: startPeriod.value,
    endPeriod: endPeriod.value
  };
  const repositoryId = run.schema_version === 2 ? run.repository_identity.repository_id : "";
  const requestIdentity = [key, query.startPeriod, query.endPeriod].join("\u0000");
  const candidateReadPromise = beginCandidateHealthRead(run, query, repositoryId);
  const result = await runSelection.load(
    key,
    () => Promise.all([
      Promise.allSettled([
      repositoryId
        ? fetchRepositorySummary(repositoryId, run.source_run_id)
        : fetchSummary(run.repo, run.source_run_id),
      repositoryId
        ? fetchRepositoryMetrics(repositoryId, run.source_run_id, query)
        : fetchMetrics(run.repo, run.source_run_id, query),
      repositoryId
        ? fetchRepositoryHealth(repositoryId, run.source_run_id, { ...query, model: "baseline-v1" })
        : fetchHealth(run.repo, run.source_run_id, { ...query, model: "baseline-v1" }),
      repositoryId
        ? fetchRepositoryHealth(repositoryId, run.source_run_id, { ...query, model: "calibrated-v1" })
        : fetchHealth(run.repo, run.source_run_id, { ...query, model: "calibrated-v1" }),
      repositoryId
        ? fetchRepositoryCoverage(repositoryId, run.source_run_id, query)
        : fetchCoverage(run.repo, run.source_run_id, query),
      repositoryId
        ? fetchRepositoryContributorStructure(repositoryId, run.source_run_id)
        : fetchLegacyContributorStructure(run.repo, run.source_run_id),
      repositoryId
        ? fetchRepositoryHealthExplanation(repositoryId, run.source_run_id, { ...query, model: "baseline-v1" })
        : fetchHealthExplanation(run.repo, run.source_run_id, { ...query, model: "baseline-v1" }),
      repositoryId
        ? fetchRepositoryHealthExplanation(repositoryId, run.source_run_id, { ...query, model: "calibrated-v1" })
        : fetchHealthExplanation(run.repo, run.source_run_id, { ...query, model: "calibrated-v1" })
      ]),
      candidateReadPromise
    ]),
    (resultBundle) => {
      const results = resultBundle[0];
      const candidateRead = resultBundle[1];
      // 依次对应上面 8 个请求（摘要、指标、两套健康度、覆盖、贡献结构、两套评分解释）。
      // 这里多一个变量就会整体错位：贡献结构会读到评分解释，面板和导出同时出错。
      const [
        summaryResult,
        metricsResult,
        healthResult,
        calibratedHealthResult,
        coverageResult,
        contributorStructureResult,
        healthExplanationResult,
        calibratedExplanationResult
      ] = results;
      if (contributorStructureResult.status === "fulfilled" &&
          contributorStructureMatchesRun(contributorStructureResult.value, run)) {
        contributorStructure.value = contributorStructureResult.value;
        contributorStructureMessage.value = "";
      } else {
        // 可选扩展：保持缺失、受保护读取和身份/版本错配的状态彼此不同。
        contributorStructure.value = null;
        contributorStructureMessage.value = contributorStructureNotice(
          contributorStructureResult.status === "fulfilled"
            ? { status: 500 }
            : contributorStructureResult.reason
        );
      }
      const fatalErrors = [];
      if (summaryResult.status === "fulfilled" && detailMatchesRun(summaryResult.value, run)) {
        summary.value = summaryResult.value;
      } else if (summaryResult.status === "fulfilled") {
        fatalErrors.push("摘要响应与当前运行不一致，请重新读取。");
      } else {
        fatalErrors.push("摘要读取失败：" + (summaryResult.reason?.message || "未知错误"));
      }
      if (metricsResult.status === "fulfilled" && isMetricsDocumentFor(metricsResult.value, {
        repo: run.repo,
        runId: run.source_run_id,
        repositoryId,
        repositoryIdentity: repositoryId ? run.repository_identity : null,
        startPeriod: query.startPeriod,
        endPeriod: query.endPeriod
      })) {
        metrics.value = metricsResult.value;
        if (!startPeriod.value && !endPeriod.value) {
          availablePeriods.value = (metricsResult.value.items || []).map((item) => item.period);
        }
      } else if (metricsResult.status === "fulfilled") {
        fatalErrors.push("指标响应与当前运行或月份范围不一致，请重新读取。");
      } else {
        fatalErrors.push("指标读取失败：" + (metricsResult.reason?.message || "未知错误"));
      }
      const baselineHealth = resolveHealthRead(
        healthResult, run, "baseline-v1", query, healthErrorMessage
      );
      health.value = baselineHealth.document;
      healthReadFailed.value = baselineHealth.failed;
      healthError.value = baselineHealth.message;

      const calibratedHealthRead = resolveHealthRead(
        calibratedHealthResult, run, "calibrated-v1", query, calibratedHealthErrorMessage
      );
      calibratedHealth.value = calibratedHealthRead.document;
      calibratedHealthReadFailed.value = calibratedHealthRead.failed;
      calibratedHealthError.value = calibratedHealthRead.message;
      if (coverageResult.status === "fulfilled") {
        const resultCoverage = coverageResult.value;
        const validCoverage = isCoverageDocumentFor(resultCoverage, {
          repo: run.repo,
          runId: run.source_run_id,
          repositoryId,
          repositoryIdentity: repositoryId ? run.repository_identity : null,
          startPeriod: query.startPeriod,
          endPeriod: query.endPeriod
        });
        if (!validCoverage) {
          coverageError.value = "覆盖响应与当前运行或月份范围不一致，请重新读取。";
          coverageReadFailed.value = true;
        } else {
          coverage.value = resultCoverage;
        }
      } else {
        coverageError.value = "来源覆盖读取失败：" + (coverageResult.reason?.message || "未知错误");
        coverageReadFailed.value = true;
      }

      const explanationResults = [
        {
          result: healthExplanationResult,
          modelId: "baseline-v1",
          healthDocument: baselineHealth.document,
          healthFailed: baselineHealth.failed,
          explanationRef: healthExplanation,
          errorRef: healthExplanationError,
          notFoundRef: healthExplanationNotFound,
          failedRef: healthExplanationReadFailed
        },
        {
          result: calibratedExplanationResult,
          modelId: "calibrated-v1",
          healthDocument: calibratedHealthRead.document,
          healthFailed: calibratedHealthRead.failed,
          explanationRef: calibratedHealthExplanation,
          errorRef: calibratedExplanationError,
          notFoundRef: calibratedExplanationNotFound,
          failedRef: calibratedExplanationReadFailed
        }
      ];
      for (const {
        result,
        modelId,
        healthDocument,
        healthFailed,
        explanationRef,
        errorRef,
        notFoundRef,
        failedRef
      } of explanationResults) {
        if (result.status !== "fulfilled") {
          explanationRef.value = null;
          const notFound = isOptionalHealthNotFound(result.reason);
          notFoundRef.value = notFound;
          failedRef.value = !notFound || Boolean(healthDocument) || healthFailed;
          if (!healthDocument && !healthFailed && notFound) {
            errorRef.value = healthExplanationLoadMessage(result.reason, modelId, {
              healthMissing: true
            });
          } else if (healthDocument && notFound) {
            errorRef.value = healthExplanationLoadMessage(result.reason, modelId);
          } else if (notFound) {
            errorRef.value = "健康度成果读取失败，评分解释无法与当前运行核对，已禁用导出。";
          } else {
            errorRef.value = healthExplanationLoadMessage(result.reason, modelId);
          }
          continue;
        }

        notFoundRef.value = false;
        if (!healthDocument || healthFailed) {
          explanationRef.value = null;
          failedRef.value = true;
          errorRef.value = "当前运行缺少可核对的健康度成果，但评分解释接口返回了数据，已禁用导出。";
          continue;
        }

        const validExplanation = isHealthExplanationFor(result.value, {
          repo: run.repo,
          runId: run.source_run_id,
          repositoryId,
          repositoryIdentity: repositoryId ? run.repository_identity : null,
          modelId,
          startPeriod: query.startPeriod,
          endPeriod: query.endPeriod,
          healthPeriods: healthDocument?.periods
        });
        if (!validExplanation) {
          explanationRef.value = null;
          failedRef.value = true;
          errorRef.value = "评分解释响应与当前运行、范围或模型不一致，请重新读取。";
          continue;
        }
        failedRef.value = false;
        explanationRef.value = result.value;
      }

      if (fatalErrors.length) {
        globalError.value = fatalErrors.join("；");
      }
      loadedDashboardIdentity.value = requestIdentity;
      applyCandidateHealthRead(candidateRead, run, query, repositoryId);
    }
  );
  if (result.status === "stale") {
    return result;
  }
  if (result.status === "error") {
    globalError.value = result.error?.message || "运行详情读取失败。";
  }
  loading.value = false;
  return result;
}

function selectRun(key, { userInitiated = true, force = false } = {}) {
  if (userInitiated) {
    markViewPreferenceInteraction("runIdentity", "periodRange");
  }
  runSelection.invalidateListRequests();
  loadingRuns.value = false;
  const selection = runSelection.select(key, { force });
  if (selection.reset && selectedRun.value) {
    const result = loadDetails();
    if (userInitiated) {
      persistCurrentViewPreferences();
    }
    return result;
  }
  if (userInitiated) {
    persistCurrentViewPreferences();
  }
  return Promise.resolve({ status: "unchanged" });
}

function resetFilters() {
  markViewPreferenceInteraction("periodRange");
  closePeriodPicker();
  startPeriod.value = "";
  endPeriod.value = "";
  filterError.value = "";
  if (selectedRun.value) {
    void loadDetails();
  }
  persistCurrentViewPreferences();
}

function retryDetails() {
  loadDetails();
}

function retryHealth() {
  loadDetails();
}

async function loadReports() {
  const requestId = ++reportListRequestSerial;
  reportsListLoading.value = true;
  reportsError.value = "";
  experimentReport.value = null;
  annotationReport.value = null;
  const results = await Promise.allSettled([
    fetchExperimentReports(),
    fetchAnnotationReports()
  ]);
  if (requestId !== reportListRequestSerial) {
    return;
  }

  const [experimentResult, annotationResult] = results;
  const errors = [];
  if (experimentResult.status === "fulfilled" && Array.isArray(experimentResult.value?.items)) {
    experimentReports.value = experimentResult.value.items;
    selectedExperimentReportId.value = defaultReportId(experimentReports.value);
  } else {
    experimentReports.value = [];
    selectedExperimentReportId.value = "";
    errors.push("实验报告列表读取失败。");
  }
  if (annotationResult.status === "fulfilled" && Array.isArray(annotationResult.value?.items)) {
    annotationReports.value = annotationResult.value.items;
    selectedAnnotationReportId.value = defaultReportId(annotationReports.value);
  } else {
    annotationReports.value = [];
    selectedAnnotationReportId.value = "";
    errors.push("标注评估报告列表读取失败。");
  }

  reportsListLoading.value = false;
  if (errors.length === 2) {
    reportsError.value = errors.join("；");
    return;
  }
  void loadReportDetails();
}

function defaultReportId(reports) {
  return reports.find((report) => report.status === "success")?.report_id || reports[0]?.report_id || "";
}

async function loadReportDetails() {
  const requestId = ++reportDetailRequestSerial;
  reportsDetailLoading.value = true;
  experimentReport.value = null;
  annotationReport.value = null;
  const requests = [
    selectedExperimentReportId.value
      ? fetchExperimentReport(selectedExperimentReportId.value)
      : Promise.resolve(null),
    selectedAnnotationReportId.value
      ? fetchAnnotationReport(selectedAnnotationReportId.value)
      : Promise.resolve(null)
  ];
  const results = await Promise.allSettled(requests);
  if (requestId !== reportDetailRequestSerial) {
    return;
  }
  const errors = [];
  if (results[0].status === "fulfilled") {
    experimentReport.value = results[0].value;
  } else if (selectedExperimentReportId.value) {
    errors.push("实验报告读取失败。");
  }
  if (results[1].status === "fulfilled") {
    annotationReport.value = results[1].value;
  } else if (selectedAnnotationReportId.value) {
    errors.push("标注评估报告读取失败。");
  }
  reportsError.value = errors.length === 2 ? errors.join("；") : "";
  reportsDetailLoading.value = false;
}

function handleExperimentReportChange(reportId) {
  selectedExperimentReportId.value = reportId;
  loadReportDetails();
}

function handleAnnotationReportChange(reportId) {
  selectedAnnotationReportId.value = reportId;
  loadReportDetails();
}

function retryReports() {
  loadReports();
}

async function loadHiveReports() {
  const requestId = ++hiveListRequestSerial;
  hiveDetailRequestSerial += 1;
  hiveReportsLoading.value = true;
  hiveReportLoading.value = false;
  hiveReportsError.value = "";
  hiveReport.value = null;
  try {
    const result = await fetchHiveReports();
    if (requestId !== hiveListRequestSerial) {
      return;
    }
    hiveReports.value = Array.isArray(result?.items) ? result.items : [];
    selectedHiveReportKey.value = defaultHiveReportKey(hiveReports.value);
    hiveReportsLoading.value = false;
    if (selectedHiveReportKey.value) {
      await loadHiveReportDetails();
    }
  } catch (error) {
    if (requestId !== hiveListRequestSerial) {
      return;
    }
    hiveReports.value = [];
    selectedHiveReportKey.value = "";
    hiveReportsError.value = error instanceof ApiError
      ? error.message
      : "Hive 报告列表读取失败，请确认本地 API 已启动。";
    hiveReportsLoading.value = false;
  }
}

function defaultHiveReportKey(reports) {
  const selected = reports.find((item) => item.status === "success") || reports[0];
  return selected ? selected.version + "/" + selected.report_id : "";
}

async function loadHiveReportDetails() {
  const requestId = ++hiveDetailRequestSerial;
  const [version, ...reportIdParts] = selectedHiveReportKey.value.split("/");
  const reportId = reportIdParts.join("/");
  hiveReportLoading.value = true;
  hiveReport.value = null;
  hiveReportsError.value = "";
  if (!version || !reportId) {
    hiveReportLoading.value = false;
    return;
  }
  try {
    const result = await fetchHiveReport(version, reportId);
    if (requestId !== hiveDetailRequestSerial) {
      return;
    }
    hiveReport.value = result;
  } catch (error) {
    if (requestId !== hiveDetailRequestSerial) {
      return;
    }
    hiveReportsError.value = error instanceof ApiError
      ? error.message
      : "选中的 Hive 报告读取失败。";
  } finally {
    if (requestId === hiveDetailRequestSerial) {
      hiveReportLoading.value = false;
    }
  }
}

function handleHiveReportChange(reportKey) {
  selectedHiveReportKey.value = reportKey;
  void loadHiveReportDetails();
}

function retryHiveReports() {
  void loadHiveReports();
}

onMounted(() => {
  themePreference.value = readThemePreference();
  refreshPywebviewAvailability();
  window.addEventListener("pywebviewready", refreshPywebviewAvailability);
  if (typeof window !== "undefined" && window.matchMedia) {
    systemMediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
    systemPrefersDark.value = systemMediaQuery.matches;
    if (systemMediaQuery.addEventListener) {
      systemMediaQuery.addEventListener("change", updateSystemTheme);
    } else if (systemMediaQuery.addListener) {
      systemMediaQuery.addListener(updateSystemTheme);
    }
  }
  document.addEventListener("click", handleDocumentClick);
  document.addEventListener("keydown", handleDocumentKeydown);
  window.addEventListener("hashchange", handleHashChange);
  if (hasControlSession()) {
    void restoreCurrentWorkspaceViewPreferences();
  } else {
    void loadRuns();
  }
  loadReports();
  void loadHiveReports();
});

onBeforeUnmount(() => {
  candidateHealthAbortController?.abort();
  candidateHealthAbortController = null;
  candidateHealthGeneration += 1;
  dashboardExportAction.invalidate();
  viewPreferenceRestore.cancel();
  viewPreferenceDisposed = true;
  viewPreferenceScopeGeneration += 1;
  viewPreferenceOperationGeneration += 1;
  viewPreferenceLoadAbortController?.abort();
  viewPreferenceLoadAbortController = null;
  libraryMetadataGeneration += 1;
  libraryMetadataLoadController?.abort();
  libraryMetadataLoadController = null;
  if (typeof window !== "undefined") {
    window.removeEventListener("pywebviewready", refreshPywebviewAvailability);
  }
  hiveListRequestSerial += 1;
  hiveDetailRequestSerial += 1;
  if (typeof document !== "undefined") {
    document.removeEventListener("click", handleDocumentClick);
    document.removeEventListener("keydown", handleDocumentKeydown);
    window.removeEventListener("hashchange", handleHashChange);
  }
  if (!systemMediaQuery) {
    return;
  }
  if (systemMediaQuery.removeEventListener) {
    systemMediaQuery.removeEventListener("change", updateSystemTheme);
  } else if (systemMediaQuery.removeListener) {
    systemMediaQuery.removeListener(updateSystemTheme);
  }
});
</script>

<style scoped>
.comparison-export-actions { display:flex; align-items:center; flex-wrap:wrap; gap:12px; margin-top:18px; padding:20px; }
.comparison-export-actions > div { flex:1 1 320px; min-width:0; }
.comparison-export-actions p { margin:8px 0 0; color:var(--muted); overflow-wrap:anywhere; }
</style>
