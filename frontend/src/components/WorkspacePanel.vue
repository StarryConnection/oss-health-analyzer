<template>
  <section class="workspace-panel" aria-labelledby="workspace-title">
    <div class="workspace-hero panel">
      <div>
        <p class="section-kicker">WORKSPACE</p>
        <h2 id="workspace-title">工作台</h2>
        <p>集中管理本地分析任务、数据资料库、ZIP 归档备份及运行诊断信息。</p>
      </div>
      <div class="workspace-data-actions">
        <button
          v-if="viewPreferenceResetAvailable"
          class="secondary-button"
          type="button"
          @click="emit('reset-view-preferences')"
        >
          重置当前工作区视图偏好
        </button>
        <button class="primary-button" type="button" @click="emit('show-analysis')">
          新增仓库分析
        </button>
      </div>
    </div>

    <nav class="workspace-tabs panel" aria-label="工作台分类">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        type="button"
        :class="{ active: activeTab === tab.id }"
        :aria-current="activeTab === tab.id ? 'page' : undefined"
        @click="setActiveTab(tab.id)"
      >
        <span>{{ tab.kicker }}</span>
        <strong>{{ tab.label }}</strong>
      </button>
    </nav>

    <section v-if="activeTab === 'tasks'" class="workspace-section panel">
      <div class="workspace-section-heading">
        <div>
          <p class="section-kicker">TASK CENTER</p>
          <h2>任务中心</h2>
          <p>任务状态来自本地持久化队列；刷新和轮询只读取本机控制 API。</p>
        </div>
        <button
          v-if="controlAvailable"
          class="secondary-button"
          type="button"
          :disabled="jobsLoading"
          @click="loadJobs()"
        >
          {{ jobsLoading ? "正在刷新" : "刷新任务" }}
        </button>
      </div>

      <div v-if="!controlAvailable" class="workspace-state-card warning" role="status">
        <span class="state-icon">i</span>
        <div>
          <strong>当前服务未启用任务控制</strong>
          <p>请从本地应用入口启动以使用任务中心；普通 Uvicorn + Vite 只提供只读页面。</p>
        </div>
      </div>

      <div v-else-if="jobsLoading && !jobs.length" class="workspace-state-card" aria-live="polite">
        <span class="spinner"></span>
        <div>
          <strong>正在读取本地任务</strong>
          <p>不会创建任务或启动执行器。</p>
        </div>
      </div>

      <div v-else-if="jobsError && !jobs.length" class="workspace-state-card error" role="alert">
        <span class="state-icon">!</span>
        <div>
          <strong>任务列表读取失败</strong>
          <p>{{ jobsError }}</p>
          <button class="secondary-button compact" type="button" @click="loadJobs()">重新读取</button>
        </div>
      </div>

      <div v-else-if="!jobs.length" class="workspace-state-card empty" role="status">
        <span class="state-icon">○</span>
        <div>
          <strong>还没有本地分析任务</strong>
          <p>通过“新增仓库分析”完成运行前检查并最终确认后，任务会保存在这里。</p>
        </div>
      </div>

      <template v-else>
        <div class="workspace-task-summary" aria-label="任务概览">
          <article>
            <span>任务总数</span>
            <strong>{{ jobTotal }}</strong>
          </article>
          <article>
            <span>等待 / 运行</span>
            <strong>{{ activeJobCount }}</strong>
          </article>
          <article>
            <span>成功</span>
            <strong>{{ successfulJobCount }}</strong>
          </article>
          <article>
            <span>需处理</span>
            <strong>{{ attentionJobCount }}</strong>
          </article>
        </div>

        <div v-if="jobsError" class="workspace-inline-alert" role="alert">{{ jobsError }}</div>
        <div v-if="actionMessage" class="workspace-inline-success" role="status">{{ actionMessage }}</div>
        <div v-if="actionError" class="workspace-inline-alert" role="alert">{{ actionError }}</div>

        <div class="workspace-job-list">
          <article
            v-for="job in jobs"
            :key="job.job_id"
            class="workspace-job-card"
            :class="{ highlighted: job.job_id === focusJobId }"
          >
            <button
              class="workspace-job-toggle"
              type="button"
              :aria-expanded="expandedJobId === job.job_id"
              @click="toggleJob(job.job_id)"
            >
              <span class="workspace-status-pill" :class="`status-${job.status}`">
                {{ jobStatusLabel(job.status) }}
              </span>
              <span class="workspace-job-main">
                <strong>{{ job.request?.repositories?.join("、") || "未记录仓库" }}</strong>
                <small>
                  {{ jobStageLabel(job.current_stage) }} · {{ formatTimestamp(job.updated_at) }}
                </small>
              </span>
              <span class="workspace-job-count">{{ job.request?.repository_count || 0 }} 个仓库</span>
              <span class="workspace-chevron" :class="{ open: expandedJobId === job.job_id }">⌄</span>
            </button>

            <div v-if="expandedJobId === job.job_id" class="workspace-job-detail">
              <dl class="workspace-detail-grid">
                <div>
                  <dt>任务 ID</dt>
                  <dd><code>{{ job.job_id }}</code></dd>
                </div>
                <div>
                  <dt>采集窗口</dt>
                  <dd>{{ job.request?.since }} 至 {{ job.request?.until }}</dd>
                </div>
                <div>
                  <dt>创建时间</dt>
                  <dd>{{ formatTimestamp(job.created_at) }}</dd>
                </div>
                <div>
                  <dt>当前阶段</dt>
                  <dd>{{ jobStageLabel(job.current_stage) }}</dd>
                </div>
              </dl>

              <p v-if="job.retry_of" class="workspace-job-note">
                此任务重试自 <code>{{ job.retry_of }}</code>，原任务记录仍保留。
              </p>
              <p v-if="job.request?.reuse_source_job_id" class="workspace-job-note">
                已选择复用原任务中的完整资源；复用内容保留原快照时间，执行时核验当前访问权限与文件。
              </p>
              <p v-if="job.cancel_requested" class="workspace-job-note warning">
                已请求取消；当前 HTTP 请求或本地处理阶段将在安全边界结束。
              </p>
              <p v-if="job.error" class="workspace-job-note error">
                {{ job.error.message || "任务执行失败。" }}
              </p>

              <div v-if="job.result" class="workspace-result-summary">
                <span>批次 <code>{{ job.result.batch_id }}</code></span>
                <span>成功 {{ job.result.success_count }}</span>
                <span>失败 {{ job.result.failure_count }}</span>
              </div>

              <div v-if="job.result?.items?.length" class="workspace-result-list">
                <article v-for="item in job.result.items" :key="`${item.repo}-${item.source_run_id || item.status}`">
                  <div>
                    <strong>{{ item.repo }}</strong>
                    <small>{{ analysisItemStatusLabel(item) }}</small>
                    <p v-if="monthlyProjectionSummary(item.stages)">{{ monthlyProjectionSummary(item.stages) }}</p>
                  </div>
                  <p v-if="item.errors?.length">
                    {{ item.errors.map((error) => error.message).join("；") }}
                  </p>
                  <button
                    v-if="runFromAnalysisItem(item)"
                    class="secondary-button compact"
                    type="button"
                    @click="emit('open-run', runFromAnalysisItem(item))"
                  >
                    在看板查看
                  </button>
                </article>
              </div>

              <div v-if="canRetryJob(job)" class="workspace-reuse-options">
                <template v-if="job.request?.page_resume_v2 !== true">
                  <label>
                    <input type="checkbox" v-model="reuseChoices[job.job_id]"
                      :disabled="busyJobId === job.job_id || reuseLoading[job.job_id] || resumeChoices[job.job_id]"
                      @change="loadReusePreview(job)" />
                    复用已完整资源（保留旧快照）
                  </label>
                  <p>默认重新采集。复用会创建新运行；不完整或校验失败的资源从第一页重新采集。</p>
                  <p v-if="reuseLoading[job.job_id]" role="status">正在检查本地资源证据…</p>
                  <p v-else-if="reuseErrors[job.job_id]" class="workspace-job-note error" role="alert">
                    {{ reuseErrors[job.job_id] }}
                  </p>
                  <template v-else-if="reuseChoices[job.job_id] && reusePreviews[job.job_id]">
                    <p>本地候选 {{ reusePreviews[job.job_id].candidate_count }} 项；尚未联网核验权限或远端参数。</p>
                    <div v-for="item in reusePreviews[job.job_id].items" :key="item.repo">
                      <strong>{{ item.repo }} · 原运行 {{ item.source_run_id || "未记录" }}</strong>
                      <ul>
                        <li v-for="resource in item.resources" :key="resource.resource">
                          {{ coverageResourceLabel(resource.resource, job.request?.platform === "gitlab" ? "MR" : "PR") }}：{{ resource.candidate ? "完整快照候选" : "将重新采集" }}
                          {{ resource.source_snapshot_at ? " · 原快照 " + formatTimestamp(resource.source_snapshot_at) : "" }}
                          {{ !resource.candidate ? " · " + resourceReuseReasonLabel(resource.reason_code) : "" }}
                        </li>
                      </ul>
                    </div>
                  </template>
                </template>
                <template v-else>
                  <label>
                    <input type="checkbox" v-model="resumeChoices[job.job_id]"
                      :disabled="busyJobId === job.job_id" />
                    从已保存的采集页面续传
                  </label>
                  <p>默认重新采集。选择续传时，已开始采集的仓库缺少有效检查点会失败；尚未开始的仓库从头采集。可取消勾选后重新采集。</p>
                </template>
              </div>

              <div class="workspace-job-actions">
                <button
                  v-if="canCancelJob(job)"
                  class="secondary-button"
                  type="button"
                  :disabled="busyJobId === job.job_id"
                  @click="cancelJob(job)"
                >
                  {{ busyJobId === job.job_id ? "正在提交" : "取消任务" }}
                </button>
                <button
                  v-if="canRetryJob(job)"
                  class="primary-button"
                  type="button"
                  :disabled="busyJobId === job.job_id || (job.request?.page_resume_v2 !== true && reuseChoices[job.job_id] && (reuseLoading[job.job_id] || !reusePreviews[job.job_id]))"
                  @click="retryJob(job)"
                >
                  {{ busyJobId === job.job_id ? "正在创建" : "重试失败任务" }}
                </button>
              </div>
            </div>
          </article>
        </div>
      </template>
    </section>

    <section v-else-if="activeTab === 'data'" class="workspace-section panel">
      <div class="workspace-section-heading">
        <div>
          <p class="section-kicker">DATA LIBRARY</p>
          <h2>数据资料库</h2>
          <p>运行清单来自当前查询数据源。此页面不会访问 GitHub，也不会重算已有结果。</p>
        </div>
        <div class="workspace-data-actions">
          <button
            class="secondary-button"
            type="button"
            :disabled="runsLoading || workspaceLoading"
            @click="refreshData"
          >
            {{ runsLoading || workspaceLoading ? "正在读取" : "刷新数据" }}
          </button>
          <button
            v-if="controlAvailable && desktopBridgeAvailable"
            class="primary-button"
            type="button"
            :disabled="workspaceOperationsBusy"
            @click="beginCuratedImport"
          >
            导入已有成果
          </button>
          <button
            v-if="controlAvailable && desktopBridgeAvailable"
            class="secondary-button"
            type="button"
            :disabled="workspaceOperationsBusy"
            @click="beginWorkspaceSelection"
          >
            选择或准备工作区
          </button>
        </div>
      </div>

      <div v-if="controlAvailable && workspaceLoading && !workspaceState" class="workspace-state-card" aria-live="polite">
        <span class="spinner"></span><div><strong>正在读取当前工作区</strong></div>
      </div>
      <div v-if="controlAvailable && workspaceError && !workspaceState" class="workspace-state-card error" role="alert">
        <span class="state-icon">!</span>
        <div>
          <strong>工作区状态读取失败</strong>
          <p>{{ workspaceError }}</p>
          <button class="secondary-button compact" type="button" @click="loadWorkspace">重新读取</button>
        </div>
      </div>
      <div v-else-if="workspaceState" class="workspace-context-grid" aria-label="当前工作区状态">
        <article>
          <span>当前工作区</span>
          <strong>{{ workspaceState.workspace.name }}</strong>
          <small>{{ rootKindLabel(workspaceState.workspace.root_kind) }}</small>
        </article>
        <article>
          <span>查询数据来源</span>
          <strong>{{ workspaceState.query.source_label }}</strong>
          <small>{{ workspaceState.query.backend === "mysql" ? "数据库查询" : "本地文件查询" }}</small>
        </article>
        <article>
          <span>数据时间覆盖</span>
          <strong>{{ workspaceMonthRange }}</strong>
          <small>{{ workspaceState.runs.count }} 个运行 · {{ workspaceState.runs.monthly_rows }} 个月次</small>
        </article>
      </div>
      <div v-if="controlAvailable && workspaceError && workspaceState" class="workspace-inline-alert" role="alert">
        {{ workspaceError }} 当前显示的是上次成功读取的状态。
      </div>

      <div v-if="controlAvailable && workspaceState?.runs?.state === 'empty'" class="workspace-state-card empty" role="status">
        <span class="state-icon">○</span>
        <div><strong>当前工作区还没有可用结果</strong><p>导入已有成果，或从“新增仓库分析”创建新的运行。</p></div>
      </div>
      <div v-if="controlAvailable && workspaceState?.import?.provenance === 'known'" class="workspace-inline-success" role="status">
        最近导入：{{ importSourceLabel(workspaceState.import.source_marker) }}，{{ formatTimestamp(workspaceState.import.last_import_at) }}；涉及 {{ workspaceState.import.imported_run_count }} 个运行。
      </div>
      <p v-else-if="controlAvailable && workspaceState?.import?.provenance === 'not_recorded'" class="workspace-boundary-note">
        既有结果没有可核对的导入来源记录；不会根据文件修改时间推测来源。
      </p>
      <p v-else-if="controlAvailable && workspaceState?.import?.provenance === 'unavailable'" class="workspace-boundary-note">
        导入来源记录当前不可用；工作区与运行状态仍按上方数据源显示。
      </p>
      <div v-if="controlAvailable && workspaceState?.query?.backend === 'mysql'" class="workspace-state-card warning" role="status">
        <span class="state-icon">i</span>
        <div><strong>当前看板从 MySQL 查询</strong><p>{{ workspaceState.query.message || "本地文件导入不会写入 MySQL。" }}；看板仍使用 MySQL 数据。</p></div>
      </div>
      <div v-if="controlAvailable && bridgeChecked && !desktopBridgeAvailable" class="workspace-state-card warning" role="status">
        <span class="state-icon">i</span>
        <div>
          <strong>当前页面无法打开本机目录</strong>
          <p>目录选择仅在 Project Health Studio 桌面窗口提供。普通浏览器请用桌面版选择工作区；命令行导入请运行 <code>python -m project_health curated-import --source &lt;目录&gt; --project-root &lt;工作区&gt;</code>，预览后加 <code>--confirm</code> 才会导入。命令行启动应用时，以当前目录作为工作区。</p>
        </div>
      </div>
      <div v-if="!controlAvailable" class="workspace-state-card warning" role="status">
        <span class="state-icon">i</span>
        <div><strong>当前服务为只读模式</strong><p>工作区状态和成果导入需要 Project Health Studio 本地应用会话。</p></div>
      </div>

      <div v-if="controlAvailable && workspaceActionMessage" class="workspace-inline-success" role="status">
        {{ workspaceActionMessage }}
      </div>
      <div v-if="controlAvailable && workspaceActionError" class="workspace-inline-alert" role="alert">
        <span>{{ workspaceActionError }}</span>
        <button
          v-if="workspaceActionRecovery === 'reconcile'"
          class="secondary-button compact"
          type="button"
          :disabled="workspaceOperationsBusy || runsLoading || workspaceLoading"
          @click="reconcileImportOutcome"
        >重新检查当前结果</button>
        <button
          v-if="workspaceActionRecovery === 'preview' && desktopBridgeAvailable"
          class="secondary-button compact"
          type="button"
          :disabled="workspaceOperationsBusy"
          @click="beginCuratedImport"
        >重新选择并预览</button>
        <button
          v-else-if="workspaceActionRecovery === 'workspace' && desktopBridgeAvailable"
          class="secondary-button compact"
          type="button"
          :disabled="workspaceOperationsBusy"
          @click="pendingWorkspaceSelection ? refreshWorkspaceStatus() : beginWorkspaceSelection()"
        >{{ pendingWorkspaceSelection ? "刷新工作区状态" : "重新选择工作区" }}</button>
        <button v-else class="secondary-button compact" type="button" :disabled="workspaceOperationsBusy" @click="refreshWorkspaceStatus">
          重新读取状态
        </button>
      </div>

      <section v-if="pendingWorkspaceSelection" class="workspace-import-preview" aria-labelledby="workspace-switch-title">
        <div class="workspace-section-heading">
          <div>
            <p class="section-kicker">WORKSPACE SWITCH</p>
            <h3 id="workspace-switch-title">准备切换工作区</h3>
            <p>目标：<strong>{{ pendingWorkspaceSelection.name }}</strong>。确认后应用将安全关闭并在新工作区重新打开。</p>
          </div>
        </div>
        <div v-if="!workspaceActions.canActivateWorkspace" class="workspace-state-card warning" role="status">
          <span class="state-icon">i</span>
          <div><strong>{{ workspaceActions.title }}</strong><p>{{ workspaceActions.message }}</p></div>
        </div>
        <div class="workspace-confirm-actions">
          <button
            class="primary-button"
            type="button"
            :disabled="workspaceOperationsBusy || !workspaceActions.canActivateWorkspace"
            @click="activateSelectedWorkspace"
          >{{ workspaceActionBusy ? "正在检查并切换" : "切换并重新打开" }}</button>
          <button class="secondary-button" type="button" :disabled="workspaceOperationsBusy" @click="clearWorkspaceSelection">
            取消
          </button>
        </div>
      </section>

      <section v-if="curatedPreview" class="workspace-import-preview" aria-labelledby="curated-preview-title">
        <div class="workspace-section-heading">
          <div>
            <p class="section-kicker">CURATED IMPORT PREVIEW</p>
            <h3 id="curated-preview-title">导入预览</h3>
            <p>目标工作区：<strong>{{ curatedPreview.target_workspace?.name || "当前工作区" }}</strong> · {{ querySourceLabel(curatedPreview.query) }}</p>
          </div>
          <span class="workspace-status-pill" :class="`status-${curatedPreview.status}`">{{ previewStatusLabel(curatedPreview.status) }}</span>
        </div>
        <div v-if="curatedPreview.query?.message" class="workspace-state-card warning" role="status">
          <span class="state-icon">i</span><div><strong>导入不会更改查询来源</strong><p>{{ curatedPreview.query.message }}</p></div>
        </div>
        <div class="workspace-import-summary" aria-label="预览统计">
          <article><span>仓库</span><strong>{{ curatedPreview.summary?.repository_count ?? 0 }}</strong></article>
          <article><span>运行</span><strong>{{ curatedPreview.summary?.run_count ?? 0 }}</strong></article>
          <article><span>文件 / 大小</span><strong>{{ curatedPreview.summary?.file_count ?? 0 }} / {{ formatBytes(curatedPreview.summary?.byte_count) }}</strong></article>
          <article><span>将复制</span><strong>{{ curatedPreview.summary?.copy_count ?? 0 }}</strong></article>
          <article><span>保持不变</span><strong>{{ curatedPreview.summary?.unchanged_count ?? 0 }}</strong></article>
          <article><span>冲突</span><strong>{{ curatedPreview.summary?.conflict_count ?? 0 }}</strong></article>
          <article><span>无效</span><strong>{{ curatedPreview.summary?.invalid_count ?? 0 }}</strong></article>
        </div>
        <p v-if="curatedPreview.status === 'empty'" class="workspace-boundary-note">所选目录中没有可导入的完整运行。</p>
        <p v-else-if="curatedPreview.status === 'blocked'" class="workspace-boundary-note">存在需要处理的问题，预览不会写入任何文件。</p>
        <div v-if="curatedPreview.items?.length" class="workspace-import-item-list" aria-label="运行预览">
          <article v-for="(item, index) in curatedPreview.items" :key="`${item.repo || 'run'}-${item.source_run_id || index}`">
            <div class="workspace-import-item-heading">
              <div><strong>{{ item.repo || "仓库身份未知" }}</strong><small>{{ item.source_run_id || "运行 ID 未知" }}</small></div>
              <span class="workspace-status-pill" :class="`status-${item.state}`">{{ importItemStateLabel(item.state) }}</span>
            </div>
            <dl class="workspace-import-item-meta">
              <div><dt>数据时间</dt><dd>{{ item.period_start && item.period_end ? `${item.period_start} 至 ${item.period_end}` : "未知" }}</dd></div>
              <div><dt>月份数</dt><dd>{{ item.period_count ?? "未知" }}</dd></div>
              <div><dt>模型</dt><dd>{{ item.models?.length ? item.models.join("、") : "未记录" }}</dd></div>
            </dl>
            <p v-if="item.missing_files?.length" class="workspace-job-note warning">缺少可选文件：{{ item.missing_files.join("、") }}</p>
          </article>
        </div>
        <div v-if="curatedPreview.errors?.length" class="workspace-import-errors" role="status">
          <strong>需要留意的问题</strong>
          <ul>
            <li v-for="(error, index) in curatedPreview.errors" :key="`${error.code}-${error.relative_path || index}`">
              <span>{{ error.message }}</span><code v-if="error.relative_path">{{ error.relative_path }}</code>
            </li>
          </ul>
        </div>
        <div v-if="curatedPreview.can_import && !workspaceActions.canConfirmImport" class="workspace-state-card warning" role="status">
          <span class="state-icon">i</span>
          <div>
            <strong>{{ workspaceActions.title }}</strong>
            <p>{{ workspaceActions.message }}</p>
            <button class="secondary-button compact" type="button" :disabled="workspaceLoading || workspaceOperationsBusy" @click="refreshWorkspaceStatus">刷新工作区状态</button>
          </div>
        </div>
        <div class="workspace-confirm-actions">
          <button
            v-if="curatedPreview.can_import"
            class="primary-button"
            type="button"
            :disabled="workspaceOperationsBusy || !workspaceActions.canConfirmImport"
            @click="confirmCuratedImport"
          >{{ workspaceActionBusy ? "正在导入" : "确认导入" }}</button>
          <button class="secondary-button" type="button" :disabled="workspaceOperationsBusy" @click="clearCuratedPreview">
            取消预览
          </button>
        </div>
      </section>

      <div class="workspace-run-summary" aria-label="数据概览">
        <article><span>仓库</span><strong>{{ runSummary.repositoryCount }}</strong></article>
        <article><span>运行</span><strong>{{ runSummary.runCount }}</strong></article>
        <article><span>累计月份</span><strong>{{ runSummary.periodCount }}</strong></article>
        <article><span>健康度可用</span><strong>{{ runSummary.healthCount }}</strong></article>
      </div>

      <label class="workspace-search field">
        <span>搜索仓库、运行、别名或备注</span>
        <input
          :value="runQuery"
          type="search"
          placeholder="例如 fastapi、运行 ID 或本地备注"
          @input="setRunQuery($event.target.value)"
        />
      </label>

      <div class="library-filters" aria-label="结果库筛选">
        <label class="field"><span>平台</span><FluentSelect v-model="libraryPlatform" :options="platformOptions" aria-label="筛选平台" /></label>
        <label class="field"><span>实例</span><FluentSelect v-model="libraryInstance" :options="instanceOptions" aria-label="筛选实例" /></label>
        <label class="field"><span>可见性</span><FluentSelect v-model="libraryVisibility" :options="visibilityOptions" aria-label="筛选可见性" /></label>
        <label class="field"><span>完整性</span><FluentSelect v-model="libraryCoverage" :options="coverageOptions" aria-label="筛选完整性" /></label>
        <label class="field"><span>健康度</span><FluentSelect v-model="libraryHealth" :options="healthOptions" aria-label="筛选健康度" /></label>
        <label class="field"><span>月份窗口</span><FluentSelect v-model="libraryWindow" :options="windowOptions" aria-label="筛选月份窗口" /></label>
        <label v-if="libraryWindow === 'range'" class="field">
          <span>起止月份</span>
          <MonthPicker
            v-model:start="libraryStart"
            v-model:end="libraryEnd"
            mode="range"
            clearable
            placeholder="选择起止月份"
            aria-label="筛选起止月份"
          />
        </label>
        <label class="library-favorite-filter"><input v-model="favoritesOnly" type="checkbox" :disabled="!libraryMetadataReady" />仅收藏</label>
        <button type="button" class="secondary-button compact" @click="clearLibraryFilters">清空所有筛选</button>
      </div>
      <p v-if="libraryWindow === 'range' && (!libraryStart || !libraryEnd || libraryStart > libraryEnd)" class="workspace-inline-alert" role="status">请选择有效的起止月份。</p>
      <p class="library-count" aria-live="polite">显示 {{ visibleRuns.length }} / {{ runs.length }} 个运行 · 按生成时间降序，未知时间保留稳定身份排序</p>
      <div v-if="libraryMetadataMessage" class="workspace-inline-alert" role="status">{{ libraryMetadataMessage }}</div>
      <div v-if="!libraryMetadataReady && workspaceId" class="library-metadata-actions">
        <span>收藏和备注尚未读取成功，当前不可修改。</span>
        <button type="button" class="secondary-button compact" :disabled="libraryMetadataBusy" @click="emit('retry-library-metadata')">重新读取收藏和备注</button>
      </div>
      <div v-if="orphanMetadataCount && libraryMetadataReady" class="library-metadata-actions">
        <span>{{ orphanMetadataCount }} 条收藏、别名或备注暂未出现在当前清单，现有记录仍保留。</span>
        <button v-if="!confirmMetadataCleanup" type="button" class="secondary-button compact" :disabled="libraryMetadataBusy || runsLoading || !!runsError" @click="confirmMetadataCleanup = true">清理孤立元数据</button>
        <template v-else>
          <span>确认后仅移除这些本地记录，分析成果仍保留。</span>
          <button type="button" class="secondary-button compact" :disabled="libraryMetadataBusy || runsLoading || !!runsError" @click="emit('clean-library-metadata'); confirmMetadataCleanup = false">确认清理 {{ orphanMetadataCount }} 条</button>
          <button type="button" class="secondary-button compact" @click="confirmMetadataCleanup = false">保留记录</button>
        </template>
      </div>

      <ArchivePanel
        v-if="controlAvailable && workspaceId"
        :selected-runs="archiveSelectedRuns"
        :workspace-id="workspaceId"
        :action-allowed="workspaceActions.allowed && !workspaceActionBusy"
        :action-message="workspaceActions.message"
        @busy="archiveBusy = $event"
        @restored="refreshData()"
      />

      <div v-if="runsLoading && !runs.length" class="workspace-state-card" aria-live="polite">
        <span class="spinner"></span><div><strong>正在读取数据资料库</strong></div>
      </div>
      <div v-else-if="runsError" class="workspace-state-card error" role="alert">
        <span class="state-icon">!</span>
        <div><strong>数据列表读取失败</strong><p>{{ runsError }}</p><button class="secondary-button compact" type="button" @click="refreshData">重新读取</button></div>
      </div>
      <div v-else-if="!visibleRuns.length" class="workspace-state-card empty" role="status">
        <span class="state-icon">○</span>
        <div><strong>{{ runs.length ? "没有匹配的数据" : "还没有可用分析运行" }}</strong></div>
      </div>
      <div v-else class="workspace-run-grid">
        <article v-for="run in visibleRuns" :key="runIdentity(run)" class="workspace-run-card">
          <label v-if="controlAvailable && workspaceId" class="library-favorite-filter">
            <input type="checkbox" :checked="archiveSelections.includes(runIdentity(run))"
              :disabled="workspaceOperationsBusy || (!archiveSelections.includes(runIdentity(run)) && archiveSelections.length >= 32)"
              @change="toggleArchiveSelection(run, $event.target.checked)" />
            选择此运行备份
          </label>
          <div class="workspace-run-heading">
            <div>
              <strong>{{ run.repo }}</strong>
              <span v-if="repositoryMetadata(run).alias" class="library-alias">本地别名：{{ repositoryMetadata(run).alias }}</span>
              <small class="workspace-run-period">{{ formatRunPeriodRange(run) }} · {{ run.period_count }} 个月</small>
              <code :title="run.source_run_id">生成于 {{ formatRunDateTime(run.source_run_id) }}</code>
            </div>
            <span :class="run.health_available ? 'available' : 'missing'">
              {{ run.health_available ? "健康度可用" : "仅指标" }}
            </span>
          </div>
          <dl>
            <div><dt>月份数</dt><dd>{{ run.period_count }}</dd></div>
            <div><dt>运行 ID</dt><dd><code :title="run.source_run_id">{{ shortRunId(run.source_run_id) }}</code></dd></div>
            <div><dt>完整性</dt><dd>{{ coverageStatusLabel(run.coverage_status) }}</dd></div>
            <div><dt>平台</dt><dd>{{ runPlatformLabel(run) }}</dd></div>
            <div class="library-identity-field"><dt>实例</dt><dd class="library-identity">{{ run.schema_version === 2 ? run.repository_identity.instance_url : 'https://github.com' }}</dd></div>
            <div class="library-identity-field"><dt>仓库身份</dt><dd class="library-identity"><code>{{ repositoryMetadataKey(run) }}</code></dd></div>
            <div><dt>可见性</dt><dd>{{ run.schema_version === 2 ? visibilityLabel(run.repository_identity.visibility) : '未知' }}</dd></div>
          </dl>
          <p v-if="runMetadata(run).note" class="library-note">{{ runMetadata(run).note }}</p>
          <div class="library-metadata-actions">
            <button type="button" class="secondary-button compact" :aria-pressed="!!repositoryMetadata(run).favorite" :disabled="!libraryMetadataReady || libraryMetadataBusy" @click="emit('change-repository-metadata', {run, changes: {favorite: !repositoryMetadata(run).favorite}})">{{ repositoryMetadata(run).favorite ? '取消收藏' : '收藏仓库' }}</button>
            <button type="button" class="secondary-button compact" :disabled="!libraryMetadataReady || libraryMetadataBusy" @click="editMetadata(run)">编辑别名和备注</button>
          </div>
          <form v-if="metadataEditing === runIdentity(run)" class="library-metadata-editor" @submit.prevent="saveMetadataEdit(run)">
            <label class="field"><span>仓库别名（最多 80 字符）</span><input v-model="metadataAlias" maxlength="80" :disabled="libraryMetadataBusy" /></label>
            <label class="field"><span>本次运行备注（最多 1000 字符）</span><textarea v-model="metadataNote" maxlength="1000" rows="3" :disabled="libraryMetadataBusy"></textarea></label>
            <small>仅保存本地纯文本。请勿填写凭据、URL 或本机路径；留空可移除别名或备注。</small>
            <div class="library-metadata-actions"><button type="submit" class="primary-button compact" :disabled="!libraryMetadataReady || libraryMetadataBusy">{{ libraryMetadataBusy ? '正在保存' : '保存本地记录' }}</button><button type="button" class="secondary-button compact" :disabled="libraryMetadataBusy" @click="metadataEditing = ''">关闭编辑</button></div>
          </form>
          <button class="primary-button" type="button" @click="emit('open-run', run)">在数据看板查看</button>
        </article>
      </div>
    </section>

    <section v-else class="workspace-section panel">
      <div class="workspace-section-heading">
        <div>
          <p class="section-kicker">SETTINGS & DIAGNOSTICS</p>
          <h2>设置与诊断</h2>
          <p>只显示固定能力与可用性状态，不返回 Token、密码或本机目录路径。</p>
        </div>
        <button
          v-if="controlAvailable"
          class="secondary-button"
          type="button"
          :disabled="capabilitiesLoading"
          @click="loadCapabilities()"
        >
          {{ capabilitiesLoading ? "正在检查" : "刷新诊断" }}
        </button>
      </div>

      <div class="workspace-diagnostic-grid">
        <article>
          <span>只读数据 API</span>
          <strong>{{ runsError ? "读取失败" : runsLoading ? "检查中" : "可用" }}</strong>
          <small>数据资料库与看板共用同一查询接口</small>
        </article>
        <article>
          <span>应用控制</span>
          <strong>{{ controlAvailable ? "本机会话已启用" : "只读模式" }}</strong>
          <small>{{ controlAvailable ? "受会话令牌与同源约束保护" : "不会创建、重试或取消任务" }}</small>
        </article>
        <article>
          <span>外部网络</span>
          <strong>未主动检查</strong>
          <small>打开诊断页不会访问 GitHub、Gitee 或 GitLab</small>
        </article>
      </div>

      <div v-if="!controlAvailable" class="workspace-state-card warning" role="status">
        <span class="state-icon">i</span>
        <div><strong>详细诊断仅在本地应用模式提供</strong><p>当前页面不会尝试读取控制能力。</p></div>
      </div>
      <div v-else-if="capabilitiesLoading && !capabilities" class="workspace-state-card" aria-live="polite">
        <span class="spinner"></span><div><strong>正在读取本机能力</strong></div>
      </div>
      <div v-else-if="capabilitiesError && !capabilities" class="workspace-state-card error" role="alert">
        <span class="state-icon">!</span><div><strong>诊断读取失败</strong><p>{{ capabilitiesError }}</p></div>
      </div>
      <template v-else-if="capabilities">
        <div v-if="capabilitiesError" class="workspace-inline-alert" role="alert">{{ capabilitiesError }}</div>
        <div class="workspace-capability-grid">
          <article><span>应用版本</span><strong>{{ capabilities.build_identity?.product_version || capabilities.app_version }}</strong></article>
          <article><span>构建身份核对</span><strong>{{ buildMetadataLabel(capabilities.build_identity) }}</strong></article>
          <article><span>构建标识</span><strong :title="capabilities.build_identity?.build_id || undefined">{{ buildField(capabilities.build_identity?.build_id, capabilities.build_identity) }}</strong></article>
          <article><span>源代码提交</span><strong :title="capabilities.build_identity?.source_commit || undefined">{{ buildField(shortCommit(capabilities.build_identity?.source_commit), capabilities.build_identity) }}</strong></article>
          <article><span>工作区改动</span><strong>{{ sourceDirtyLabel(capabilities.build_identity) }}</strong></article>
          <article class="workspace-hash-card"><span>安装包 SHA-256</span><strong>{{ artifactHashLabel(capabilities.build_identity) }}</strong></article>
          <article><span>GitHub 凭据</span><strong>{{ capabilities.credential_configured ? "已配置" : "未配置" }}</strong></article>
          <article><span>任务执行器</span><strong>{{ capabilities.runner_active ? "运行中" : "未启动" }}</strong></article>
          <article><span>执行方式</span><strong>{{ capabilities.execution === "serial" ? "本地串行" : "未知" }}</strong></article>
        </div>
        <div class="workspace-directory-list" aria-label="输出目录可用性">
          <article v-for="entry in directoryEntries" :key="entry.key">
            <span>{{ entry.label }}</span>
            <strong :class="entry.available ? 'available' : 'missing'">
              {{ entry.available ? "可用" : "不可用" }}
            </strong>
          </article>
        </div>
        <p class="workspace-boundary-note">
          此页面不显示目录名称或秘密值，也不提供删除数据、修改数据库账号、启停 Docker 或执行任意命令的入口。
        </p>
      </template>
      <DiagnosticReportPanel
        :workspace-id="workspaceId"
        :control-available="controlAvailable"
        :read-snapshot="readDiagnosticSnapshot"
      />
    </section>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import DiagnosticReportPanel from "./DiagnosticReportPanel.vue";
import ArchivePanel from "./ArchivePanel.vue";
import FluentSelect from "./FluentSelect.vue";
import MonthPicker from "./MonthPicker.vue";
import { filterAndSortRuns } from "../runLibrary.js";
import { repositoryMetadataKey, runMetadataKey } from "../libraryMetadata.js";
import {
  ApiError,
  cancelControlJob,
  fetchControlCapabilities,
  fetchRecentControlJobs,
  fetchControlWorkspace,
  fetchResourceReusePreview,
  hasControlSession,
  importCuratedResults,
  previewCuratedImport,
  retryControlJob
} from "../api.js";
import {
  canCancelJob,
  canRetryJob,
  analysisItemStatusLabel,
  filterRuns,
  formatRunDateTime,
  formatRunPeriodRange,
  coverageStatusLabel,
  coverageResourceLabel,
  jobStageLabel,
  jobStatusLabel,
  monthlyProjectionSummary,
  reconcileWorkspaceRefresh,
  resourceReuseReasonLabel,
  runFromAnalysisItem,
  runIdentity,
  shouldPollJobs,
  sortJobsNewestFirst,
  summarizeRuns,
  workspaceActionGate,
  workspaceStatusRefreshEffect
} from "../workspace.js";

const props = defineProps({
  runs: { type: Array, default: () => [] },
  runsLoading: { type: Boolean, default: false },
  runsError: { type: String, default: "" },
  focusJobId: { type: String, default: "" },
  reloadRuns: { type: Function, default: null },
  viewPreferenceTab: { type: String, default: "tasks" },
  viewPreferenceSearch: { type: String, default: "" },
  viewPreferenceResetAvailable: { type: Boolean, default: false },
  workspaceId: { type: String, default: "" },
  libraryMetadata: { type: Object, default: null },
  libraryMetadataReady: { type: Boolean, default: false },
  libraryMetadataBusy: { type: Boolean, default: false },
  libraryMetadataMessage: { type: String, default: "" },
  diagnosticCoverage: { type: Object, default: null }
});
const emit = defineEmits([
  "show-analysis",
  "open-run",
  "retry-runs",
  "update:view-preference-tab",
  "update:view-preference-search",
  "reset-view-preferences", "retry-library-metadata", "change-repository-metadata",
  "clean-library-metadata", "save-library-metadata-edit"
]);

const tabs = [
  { id: "tasks", kicker: "TASKS", label: "任务中心" },
  { id: "data", kicker: "DATA", label: "数据资料库" },
  { id: "diagnostics", kicker: "SYSTEM", label: "设置与诊断" }
];
const directoryLabels = {
  job_state: "任务状态",
  raw: "原始采集输出",
  processed: "标准化输出",
  curated: "指标与健康度",
  reports: "批量报告"
};
const controlAvailable = hasControlSession();
const activeTab = ref(tabs.some((item) => item.id === props.viewPreferenceTab)
  ? props.viewPreferenceTab
  : "tasks");
const jobs = ref([]);
const jobTotal = ref(0);
const jobsLoading = ref(false);
const jobsError = ref("");
const expandedJobId = ref(props.focusJobId);
const busyJobId = ref("");
const reuseChoices = ref({});
const resumeChoices = ref({});
const reusePreviews = ref({});
const reuseLoading = ref({});
const reuseErrors = ref({});
const reuseControllers = new Map();
const actionMessage = ref("");
const actionError = ref("");
const capabilities = ref(null);
const capabilitiesLoading = ref(false);
const capabilitiesError = ref("");
const workspaceState = ref(null);
const workspaceLoading = ref(false);
const workspaceError = ref("");
const desktopBridgeAvailable = ref(false);
const bridgeChecked = ref(false);
const workspaceActionBusy = ref(false);
const archiveBusy = ref(false);
const archiveSelections = ref([]);
const workspaceOperationsBusy = computed(() => workspaceActionBusy.value || archiveBusy.value);
const archiveSelectedRuns = computed(() => props.runs.filter((run) => archiveSelections.value.includes(runIdentity(run))));
function toggleArchiveSelection(run, checked) {
  if (workspaceOperationsBusy.value) return;
  const key = runIdentity(run);
  if (!checked) archiveSelections.value = archiveSelections.value.filter((item) => item !== key);
  else if (!archiveSelections.value.includes(key) && archiveSelections.value.length < 32) archiveSelections.value.push(key);
}
watch(() => props.workspaceId, () => { archiveSelections.value = []; });
watch(() => props.runs, () => {
  const valid = new Set(props.runs.map(runIdentity));
  archiveSelections.value = archiveSelections.value.filter((key) => valid.has(key));
});
const workspaceActionMessage = ref("");
const workspaceActionError = ref("");
const workspaceActionRecovery = ref("");
const curatedPreview = ref(null);
const pendingWorkspaceSelection = ref(null);
const runQuery = ref(typeof props.viewPreferenceSearch === "string"
  ? props.viewPreferenceSearch
  : "");
const libraryPlatform = ref("");
const libraryInstance = ref("");
const libraryVisibility = ref("");
const libraryCoverage = ref("");
const libraryHealth = ref("");
const libraryWindow = ref("");
const libraryStart = ref("");
const libraryEnd = ref("");
const favoritesOnly = ref(false);
const metadataEditing = ref("");
const metadataAlias = ref("");
const metadataNote = ref("");
const confirmMetadataCleanup = ref(false);
const platformOptions = [{value:"",label:"全部平台"},{value:"github",label:"GitHub"},{value:"gitee",label:"Gitee"},{value:"gitlab",label:"GitLab"},{value:"unknown",label:"未知平台"}];
const visibilityOptions = [{value:"",label:"全部可见性"},{value:"public",label:"公开"},{value:"private",label:"私有"},{value:"internal",label:"内部"},{value:"unknown",label:"未知"}];
const coverageOptions = [{value:"",label:"全部完整性"},{value:"full",label:"完整"},{value:"partial",label:"部分"},{value:"missing",label:"缺失"},{value:"unknown",label:"未知"}];
const healthOptions = [{value:"",label:"全部健康度"},{value:"true",label:"健康度可用"},{value:"false",label:"健康度不可用"},{value:"unknown",label:"未知"}];
const windowOptions = [{value:"",label:"不限月份"},{value:"range",label:"指定月份交集"},{value:"unknown",label:"未知窗口"}];
const instanceOptions = computed(() => [{value:"",label:"全部实例"}, ...[...new Set(props.runs.map(run => run.schema_version === 2 ? run.repository_identity?.instance_url : "https://github.com").filter(Boolean))].sort().map(value=>({value,label:value})),{value:"unknown",label:"未知实例"}]);
function repositoryMetadata(run) {return props.libraryMetadata?.repositories?.[repositoryMetadataKey(run)] ?? {};}
function runMetadata(run) {return props.libraryMetadata?.runs?.[runMetadataKey(run)] ?? {};}
function runPlatformLabel(run) {return run.schema_version === 2 ? ({github:"GitHub",gitee:"Gitee",gitlab:"GitLab"}[run.repository_identity?.platform] ?? "未知") : "GitHub";}
function visibilityLabel(value) {return {public:"公开",private:"私有",internal:"内部"}[value] ?? "未知";}
function clearLibraryFilters() {
  libraryPlatform.value = libraryInstance.value = libraryVisibility.value = libraryCoverage.value = libraryHealth.value = libraryWindow.value = libraryStart.value = libraryEnd.value = "";
  favoritesOnly.value = false; setRunQuery("");
}
function editMetadata(run) {
  metadataEditing.value = runIdentity(run); metadataAlias.value = repositoryMetadata(run).alias ?? ""; metadataNote.value = runMetadata(run).note ?? "";
}
function saveMetadataEdit(run) {
  emit("save-library-metadata-edit", {run,alias:metadataAlias.value,note:metadataNote.value});
}
const orphanMetadataCount = computed(() => {
  const repositories = new Set(props.runs.map(repositoryMetadataKey)); const identities = new Set(props.runs.map(runMetadataKey));
  return Object.keys(props.libraryMetadata?.repositories ?? {}).filter(key=>!repositories.has(key)).length + Object.keys(props.libraryMetadata?.runs ?? {}).filter(key=>!identities.has(key)).length;
});
let jobsRequestSerial = 0;
let capabilitiesRequestSerial = 0;
let workspaceRequestSerial = 0;
let refreshDataRequestSerial = 0;
let pollTimer = null;

const activeJobCount = computed(() =>
  jobs.value.filter((job) => ["queued", "running"].includes(job.status)).length
);
const successfulJobCount = computed(() => jobs.value.filter((job) => job.status === "success").length);
const attentionJobCount = computed(() =>
  jobs.value.filter((job) => ["partial_failure", "failed", "interrupted"].includes(job.status)).length
);
const runSummary = computed(() => summarizeRuns(props.runs));
const visibleRuns = computed(() => {
  const query = runQuery.value.trim().toLocaleLowerCase();
  return filterAndSortRuns(props.runs, {platform:libraryPlatform.value,instanceUrl:libraryInstance.value,
    visibility:libraryVisibility.value,coverageStatus:libraryCoverage.value,
    healthAvailable:libraryHealth.value === "" ? null : libraryHealth.value === "unknown" ? "unknown" : libraryHealth.value === "true",
    window:libraryWindow.value === "range" ? {startPeriod:libraryStart.value,endPeriod:libraryEnd.value} : libraryWindow.value === "unknown" ? "unknown" : ""})
    .filter(run=>!favoritesOnly.value || !!repositoryMetadata(run).favorite)
    .filter(run=>!query || filterRuns([run],query).length || `${repositoryMetadata(run).alias ?? ""}\n${runMetadata(run).note ?? ""}`.toLocaleLowerCase().includes(query));
});
const workspaceMonthRange = computed(() => {
  const { start_month: startMonth, end_month: endMonth } = workspaceState.value?.runs || {};
  if (!startMonth || !endMonth) {
    return workspaceState.value?.runs?.state === "empty" ? "暂无月份覆盖" : "时间范围未知";
  }
  return startMonth === endMonth ? startMonth : `${startMonth} 至 ${endMonth}`;
});
const workspaceActions = computed(() => workspaceActionGate(workspaceState.value, {
  loading: workspaceLoading.value,
  error: workspaceError.value,
  previewCanImport: curatedPreview.value?.can_import,
  workspaceSelectionPending: Boolean(pendingWorkspaceSelection.value)
}));
const directoryEntries = computed(() =>
  Object.entries(capabilities.value?.directories || {}).map(([key, available]) => ({
    key,
    label: directoryLabels[key] || key,
    available: available === true
  }))
);

function setActiveTab(tab) {
  if (!tabs.some((item) => item.id === tab)) {
    return;
  }
  emit("update:view-preference-tab", tab);
  activateTab(tab);
}

function activateTab(tab) {
  activeTab.value = tab;
  if (tab !== "tasks") {
    clearPoll();
  }
  if (tab === "tasks" && controlAvailable) {
    void loadJobs({ silent: jobs.value.length > 0 });
  }
  if (tab === "data" && controlAvailable) {
    void loadWorkspace();
  }
  if (tab === "diagnostics" && controlAvailable && !capabilities.value) {
    void loadCapabilities();
  }
}

function setRunQuery(value) {
  runQuery.value = value;
  emit("update:view-preference-search", value);
}

async function readDiagnosticSnapshot({ signal } = {}) {
  const generatedAt = new Date().toISOString();
  const coverage = props.diagnosticCoverage
    ? JSON.parse(JSON.stringify(props.diagnosticCoverage))
    : null;
  const [capabilities, workspace, jobs] = await Promise.all([
    fetchControlCapabilities({ signal }),
    fetchControlWorkspace({ signal }),
    fetchRecentControlJobs(100, { signal })
  ]);
  return { capabilities, workspace, jobs, coverage, generatedAt };
}

async function loadJobs({ silent = false } = {}) {
  if (!controlAvailable) {
    return;
  }
  const requestId = ++jobsRequestSerial;
  if (!silent) {
    jobsLoading.value = true;
  }
  jobsError.value = "";
  try {
    const response = await fetchRecentControlJobs();
    if (requestId !== jobsRequestSerial) {
      return;
    }
    jobs.value = sortJobsNewestFirst(response?.items);
    jobTotal.value = Number(response?.total || jobs.value.length);
    if (!expandedJobId.value && jobs.value.length) {
      expandedJobId.value = props.focusJobId || jobs.value[0].job_id;
    }
  } catch (error) {
    if (requestId === jobsRequestSerial) {
      jobsError.value = userMessage(error, "任务列表读取失败，请稍后重试。");
    }
  } finally {
    if (requestId === jobsRequestSerial) {
      jobsLoading.value = false;
      schedulePoll();
    }
  }
}

async function loadCapabilities() {
  if (!controlAvailable) {
    return;
  }
  const requestId = ++capabilitiesRequestSerial;
  capabilitiesLoading.value = true;
  capabilitiesError.value = "";
  try {
    const result = await fetchControlCapabilities();
    if (requestId === capabilitiesRequestSerial) {
      capabilities.value = result;
    }
  } catch (error) {
    if (requestId === capabilitiesRequestSerial) {
      capabilitiesError.value = userMessage(error, "本机诊断读取失败，请稍后重试。");
    }
  } finally {
    if (requestId === capabilitiesRequestSerial) {
      capabilitiesLoading.value = false;
    }
  }
}

async function loadWorkspace() {
  if (!controlAvailable) {
    return { status: "error", message: "工作区状态读取需要本地应用会话。" };
  }
  const requestId = ++workspaceRequestSerial;
  const isCurrent = () => requestId === workspaceRequestSerial;
  workspaceLoading.value = true;
  workspaceError.value = "";
  try {
    const result = await fetchControlWorkspace();
    if (isCurrent()) {
      workspaceState.value = result;
      return { status: "success", requestId, isCurrent };
    }
    return { status: "stale", requestId };
  } catch (error) {
    if (isCurrent()) {
      const message = userMessage(error, "工作区状态读取失败，请稍后重试。");
      workspaceError.value = message;
      return { status: "error", requestId, message, error, isCurrent };
    }
    return { status: "stale", requestId };
  } finally {
    if (isCurrent()) {
      workspaceLoading.value = false;
    }
  }
}

async function refreshData({ reconciledAfterImport = false } = {}) {
  const requestId = ++refreshDataRequestSerial;
  workspaceActionMessage.value = "";
  return reconcileWorkspaceRefresh({
    loadRuns: async () => {
      if (props.reloadRuns) {
        return props.reloadRuns({ loadSelection: false });
      }
      emit("retry-runs");
      return { status: "error", message: "运行清单刷新没有返回读取结果。" };
    },
    loadWorkspace,
    isCurrent: () => requestId === refreshDataRequestSerial,
    onSuccess: () => {
      if (!reconciledAfterImport && workspaceActionRecovery.value !== "reconcile") {
        return;
      }
      workspaceActionError.value = "";
      workspaceActionRecovery.value = "";
      workspaceActionMessage.value = "状态和运行清单已刷新。核对当前结果后，如仍需导入，请重新选择并预览。";
    },
    onFailure: (errors) => {
      workspaceActionError.value = errors.map(({ source, message }) =>
        `${source === "runs" ? "运行清单" : "工作区状态"}：${message}`
      ).join("；");
      workspaceActionRecovery.value = "reconcile";
    }
  });
}

async function reconcileImportOutcome() {
  return refreshData({ reconciledAfterImport: true });
}

async function refreshWorkspaceStatus() {
  workspaceActionMessage.value = "";
  const result = await loadWorkspace();
  if (result.status === "success" && result.isCurrent?.()) {
    const effect = workspaceStatusRefreshEffect(workspaceActions.value, workspaceActionRecovery.value);
    if (effect.clearRecovery) {
      workspaceActionError.value = "";
      workspaceActionRecovery.value = "";
    } else if (effect.error !== null) {
      workspaceActionError.value = effect.error;
      if (pendingWorkspaceSelection.value) {
        workspaceActionRecovery.value = "workspace";
      }
    }
    return result;
  }
  if (result.status === "error" && (!result.isCurrent || result.isCurrent())) {
    workspaceActionError.value = result.message || "工作区状态读取失败，请稍后重试。";
    if (pendingWorkspaceSelection.value && workspaceActionRecovery.value !== "reconcile") {
      workspaceActionRecovery.value = "workspace";
    }
  }
  return result;
}

function nativeApi() {
  return typeof window !== "undefined" ? window.pywebview?.api : null;
}

function refreshBridgeAvailability() {
  const api = nativeApi();
  desktopBridgeAvailable.value = Boolean(
    api &&
    typeof api.select_curated_source === "function" &&
    typeof api.select_workspace === "function" &&
    typeof api.activate_workspace === "function"
  );
  bridgeChecked.value = true;
}

function handlePywebviewReady() {
  refreshBridgeAvailability();
  if (controlAvailable) {
    void loadCapabilities();
  }
}

async function beginCuratedImport() {
  if (workspaceOperationsBusy.value) return;
  const api = nativeApi();
  if (!controlAvailable || !api || typeof api.select_curated_source !== "function") {
    workspaceActionError.value = "目录选择仅在 Project Health Studio 桌面窗口提供。";
    workspaceActionRecovery.value = "preview";
    return;
  }
  workspaceActionBusy.value = true;
  workspaceActionMessage.value = "";
  workspaceActionError.value = "";
  workspaceActionRecovery.value = "";
  curatedPreview.value = null;
  pendingWorkspaceSelection.value = null;
  try {
    const selection = await api.select_curated_source();
    if (selection?.status === "cancelled") {
      return;
    }
    if (selection?.status === "failed") {
      workspaceActionError.value = safeBridgeMessage(selection.message, "无法打开系统目录选择器，请稍后重试。");
      workspaceActionRecovery.value = "preview";
      return;
    }
    if (selection?.status !== "selected" || typeof selection.selection_id !== "string" || !selection.selection_id) {
      throw new Error("未能取得目录选择凭据，请重新尝试。");
    }
    const preview = await previewCuratedImport(selection.selection_id);
    if (
      !preview ||
      !["ready", "blocked", "empty"].includes(preview.status) ||
      !preview.summary ||
      (preview.can_import === true && (!preview.preview_id || typeof preview.preview_id !== "string"))
    ) {
      throw new Error("预览响应格式无效，请重新选择目录后重试。");
    }
    curatedPreview.value = preview;
    await loadWorkspace();
  } catch (error) {
    workspaceActionError.value = userMessage(error, "预览读取失败，请重新选择目录后重试。");
    workspaceActionRecovery.value = "preview";
  } finally {
    workspaceActionBusy.value = false;
  }
}

async function confirmCuratedImport() {
  if (workspaceOperationsBusy.value) return;
  const previewId = curatedPreview.value?.preview_id;
  if (!previewId || !workspaceActions.value.canConfirmImport) {
    return;
  }
  workspaceActionBusy.value = true;
  workspaceActionMessage.value = "";
  workspaceActionError.value = "";
  workspaceActionRecovery.value = "";
  try {
    const result = await importCuratedResults(previewId);
    curatedPreview.value = null;
    const count = Number(result?.summary?.imported_run_count || 0);
    const unchanged = Number(result?.summary?.unchanged_run_count || 0);
    workspaceActionMessage.value = result?.status === "unchanged"
      ? `导入完成：${unchanged} 个运行与现有文件一致，无需复制。`
      : `导入完成：复制 ${count} 个运行，${unchanged} 个运行保持不变。`;
    if (result?.query?.backend === "mysql" || result?.query?.imports_visible === false) {
      workspaceActionMessage.value += " 当前看板使用 MySQL，文件副本不会自动写入 MySQL。";
    }
    await loadWorkspace();
    if (result?.query?.imports_visible !== false) {
      if (props.reloadRuns) {
        await props.reloadRuns({ loadSelection: false });
      } else {
        emit("retry-runs");
      }
    }
  } catch (error) {
    curatedPreview.value = null;
    const uncertain = error instanceof ApiError && (error.status === 0 || error.code === "invalid_import_response");
    workspaceActionError.value = uncertain
      ? "未能确认导入结果。先刷新工作区状态和运行清单，再决定是否重新预览。"
      : userMessage(error, "导入失败；请重新选择目录并生成新的预览。");
    workspaceActionRecovery.value = uncertain ? "reconcile" : "preview";
    await loadWorkspace();
    if (workspaceState.value?.query?.imports_visible !== false) {
      if (props.reloadRuns) {
        await props.reloadRuns({ loadSelection: false });
      } else {
        emit("retry-runs");
      }
    }
  } finally {
    workspaceActionBusy.value = false;
  }
}

async function beginWorkspaceSelection() {
  if (workspaceOperationsBusy.value) return;
  const api = nativeApi();
  if (!controlAvailable || !api || typeof api.select_workspace !== "function") {
    workspaceActionError.value = "目录选择仅在 Project Health Studio 桌面窗口提供。";
    workspaceActionRecovery.value = "workspace";
    return;
  }
  workspaceActionBusy.value = true;
  workspaceActionMessage.value = "";
  workspaceActionError.value = "";
  workspaceActionRecovery.value = "";
  curatedPreview.value = null;
  pendingWorkspaceSelection.value = null;
  try {
    const selection = await api.select_workspace();
    if (selection?.status === "cancelled") {
      return;
    }
    if (selection?.status === "failed") {
      workspaceActionError.value = safeBridgeMessage(selection.message, "无法打开系统目录选择器，请稍后重试。");
      workspaceActionRecovery.value = "workspace";
      return;
    }
    if (selection?.status !== "selected" || typeof selection.selection_id !== "string" || !selection.selection_id) {
      throw new Error("未能取得工作区选择凭据，请重新尝试。");
    }
    pendingWorkspaceSelection.value = {
      selectionId: selection.selection_id,
      name: String(selection.name || "所选工作区")
    };
  } catch (error) {
    workspaceActionError.value = userMessage(error, "工作区选择失败，请重试。");
    workspaceActionRecovery.value = "workspace";
  } finally {
    workspaceActionBusy.value = false;
  }
}

async function activateSelectedWorkspace() {
  if (workspaceOperationsBusy.value) return;
  const api = nativeApi();
  const selection = pendingWorkspaceSelection.value;
  if (!api || typeof api.activate_workspace !== "function" || !selection?.selectionId) {
    workspaceActionError.value = "工作区选择已失效，请重新选择。";
    pendingWorkspaceSelection.value = null;
    workspaceActionRecovery.value = "workspace";
    return;
  }
  if (!workspaceActions.value.canActivateWorkspace) {
    workspaceActionError.value = workspaceActions.value.message;
    workspaceActionRecovery.value = "workspace";
    return;
  }
  workspaceActionBusy.value = true;
  workspaceActionMessage.value = "";
  workspaceActionError.value = "";
  workspaceActionRecovery.value = "";
  try {
    const result = await api.activate_workspace(selection.selectionId);
    if (result?.status === "restarting") {
      workspaceActionMessage.value = result.message || "正在关闭当前窗口并在所选工作区重新打开。";
      pendingWorkspaceSelection.value = null;
      return;
    }
    if (result?.status === "blocked") {
      workspaceActionRecovery.value = "workspace";
      await loadWorkspace();
      workspaceActionError.value = workspaceActions.value.allowed
        ? safeBridgeMessage(result.message, "当前操作未完成，请刷新工作区状态后重试。")
        : workspaceActions.value.message;
      return;
    }
    workspaceActionError.value = result?.message || "工作区切换失败，请重新选择后重试。";
    workspaceActionRecovery.value = "workspace";
    pendingWorkspaceSelection.value = null;
  } catch (error) {
    workspaceActionError.value = userMessage(error, "工作区切换失败，请重新选择后重试。");
    workspaceActionRecovery.value = "workspace";
    pendingWorkspaceSelection.value = null;
  } finally {
    workspaceActionBusy.value = false;
  }
}

function clearWorkspaceSelection() {
  pendingWorkspaceSelection.value = null;
  workspaceActionError.value = "";
  workspaceActionRecovery.value = "";
}

function clearCuratedPreview() {
  curatedPreview.value = null;
  workspaceActionError.value = "";
  workspaceActionRecovery.value = "";
}

async function retryJob(job) {
  busyJobId.value = job.job_id;
  actionError.value = "";
  actionMessage.value = "";
  try {
    const created = await retryControlJob(job.job_id, {
      reuseCompleteResources: job.request?.page_resume_v2 !== true && reuseChoices.value[job.job_id] === true,
      resumeCommitPages: job.request?.page_resume_v2 === true && resumeChoices.value[job.job_id] === true
    });
    expandedJobId.value = created.job_id;
    actionMessage.value = `已创建重试任务 ${created.job_id}，原任务保持不变。`;
    await loadJobs({ silent: true });
  } catch (error) {
    actionError.value = userMessage(error, "重试任务创建失败。");
  } finally {
    busyJobId.value = "";
  }
}

async function loadReusePreview(job) {
  const id = job.job_id;
  reuseControllers.get(id)?.abort();
  if (!reuseChoices.value[id]) {
    reuseLoading.value[id] = false;
    return;
  }
  const scope = props.workspaceId;
  const controller = new AbortController();
  reuseControllers.set(id, controller);
  reuseLoading.value[id] = true;
  reusePreviews.value[id] = null;
  reuseErrors.value[id] = "";
  try {
    const preview = await fetchResourceReusePreview(id, { signal: controller.signal });
    if (!controller.signal.aborted && reuseControllers.get(id) === controller && props.workspaceId === scope) {
      reusePreviews.value[id] = preview;
    }
  } catch (error) {
    if (!controller.signal.aborted && props.workspaceId === scope) {
      reuseErrors.value[id] = userMessage(error, "资源证据检查失败，请取消复用后重新采集或再次检查。");
    }
  } finally {
    if (reuseControllers.get(id) === controller) {
      reuseLoading.value[id] = false;
      reuseControllers.delete(id);
    }
  }
}

watch(() => props.workspaceId, () => {
  for (const controller of reuseControllers.values()) controller.abort();
  reuseControllers.clear();
  reuseChoices.value = {};
  resumeChoices.value = {};
  reusePreviews.value = {};
  reuseLoading.value = {};
  reuseErrors.value = {};
});

async function cancelJob(job) {
  busyJobId.value = job.job_id;
  actionError.value = "";
  actionMessage.value = "";
  try {
    const updated = await cancelControlJob(job.job_id);
    actionMessage.value = updated.status === "cancelled"
      ? "任务已取消，历史记录已保留。"
      : "取消请求已记录，将在安全边界生效。";
    await loadJobs({ silent: true });
  } catch (error) {
    actionError.value = userMessage(error, "取消请求失败。");
  } finally {
    busyJobId.value = "";
  }
}

function toggleJob(jobId) {
  expandedJobId.value = expandedJobId.value === jobId ? "" : jobId;
}

function schedulePoll() {
  clearPoll();
  if (shouldPollJobs(jobs.value, {
    activeTab: activeTab.value,
    visibilityState: document.visibilityState
  })) {
    pollTimer = window.setTimeout(() => void loadJobs({ silent: true }), 2000);
  }
}

function clearPoll() {
  if (pollTimer !== null) {
    window.clearTimeout(pollTimer);
    pollTimer = null;
  }
}

function handleVisibilityChange() {
  if (document.visibilityState === "visible" && activeTab.value === "tasks") {
    void loadJobs({ silent: true });
  } else {
    clearPoll();
  }
}

function formatTimestamp(value) {
  if (!value) {
    return "尚未开始";
  }
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? String(value)
    : parsed.toLocaleString("zh-CN", { hour12: false });
}

function rootKindLabel(rootKind) {
  return rootKind === "local" ? "本地工作区" : "工作区类型未知";
}

function querySourceLabel(query) {
  return query?.source_label || (query?.backend === "mysql" ? "MySQL" : "本地文件");
}

function previewStatusLabel(status) {
  return ({ ready: "可预览", blocked: "需要处理", empty: "没有完整运行" })[status] || "预览状态未知";
}

function importItemStateLabel(state) {
  return ({ copy: "将复制", unchanged: "内容相同", conflict: "身份冲突", invalid: "无效" })[state] || "状态未知";
}

function importSourceLabel(sourceMarker) {
  return sourceMarker === "local-curated-directory" ? "整理好的本地成果" : "本地导入来源";
}

function formatBytes(value) {
  const bytes = Number(value);
  if (!Number.isFinite(bytes) || bytes <= 0) {
    return "0 B";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  const units = ["KB", "MB", "GB"];
  let size = bytes;
  let unitIndex = -1;
  do {
    size /= 1024;
    unitIndex += 1;
  } while (size >= 1024 && unitIndex < units.length - 1);
  return `${size.toFixed(size >= 10 ? 0 : 1)} ${units[unitIndex]}`;
}

function shortCommit(commit) {
  return typeof commit === "string" && commit ? commit.slice(0, 12) : "未提供";
}

function shortRunId(runId) {
  const value = String(runId || "");
  return value.length > 12 ? `…${value.slice(-8)}` : value || "未知";
}

function buildMetadataLabel(identity) {
  if (!identity) {
    return "未提供";
  }
  if (identity.metadata_valid === false) {
    return "无法核对";
  }
  if (identity.metadata_valid === true) {
    return "已核对";
  }
  return identity.build_id === "source" ? "源码运行" : "未提供";
}

function buildField(value, identity) {
  if (identity?.metadata_valid === false) {
    return "无法核对";
  }
  return value || "未提供";
}

function artifactHashLabel(identity) {
  if (identity?.metadata_valid === false) {
    return "无法核对";
  }
  if (identity?.artifact_sha256) {
    return identity.artifact_sha256;
  }
  return identity?.build_id === "source" ? "源代码运行；无安装包哈希" : "未提供";
}

function sourceDirtyLabel(identity) {
  if (identity?.metadata_valid === false) {
    return "无法核对";
  }
  if (identity?.source_dirty === true) {
    return "存在改动";
  }
  if (identity?.source_dirty === false) {
    return "干净";
  }
  return identity?.source_dirty === null ? "未知" : "未提供";
}

function safeBridgeMessage(value, fallback) {
  return typeof value === "string" && value.trim() ? value.trim() : fallback;
}

function userMessage(error, fallback) {
  return error instanceof ApiError && error.message ? error.message : fallback;
}

watch(
  () => props.focusJobId,
  (jobId) => {
    if (jobId) {
      setActiveTab("tasks");
      expandedJobId.value = jobId;
    }
  }
);

watch(
  () => props.viewPreferenceTab,
  (tab) => {
    if (tabs.some((item) => item.id === tab) && tab !== activeTab.value) {
      activateTab(tab);
    }
  }
);

watch(
  () => props.viewPreferenceSearch,
  (search) => {
    if (typeof search === "string" && search !== runQuery.value) {
      runQuery.value = search;
    }
  }
);

onMounted(() => {
  document.addEventListener("visibilitychange", handleVisibilityChange);
  window.addEventListener("pywebviewready", handlePywebviewReady);
  refreshBridgeAvailability();
  if (controlAvailable) {
    void loadJobs();
    void loadCapabilities();
    if (props.focusJobId && activeTab.value !== "tasks") {
      activeTab.value = "tasks";
      emit("update:view-preference-tab", "tasks");
    }
    if (activeTab.value === "data") {
      void loadWorkspace();
    }
  }
});

onBeforeUnmount(() => {
  for (const controller of reuseControllers.values()) controller.abort();
  reuseControllers.clear();
  jobsRequestSerial += 1;
  capabilitiesRequestSerial += 1;
  workspaceRequestSerial += 1;
  document.removeEventListener("visibilitychange", handleVisibilityChange);
  window.removeEventListener("pywebviewready", handlePywebviewReady);
  clearPoll();
});
</script>

<style scoped>
.workspace-reuse-options { min-width:0; padding:12px; border:1px solid var(--line); border-radius:10px; color:var(--muted); font-size:12px; line-height:1.65; overflow-wrap:anywhere; }
.workspace-reuse-options label { display:flex; align-items:flex-start; gap:8px; color:var(--ink); }
.workspace-reuse-options input { flex:0 0 auto; margin-top:4px; }
.workspace-reuse-options p { margin:6px 0; }
.workspace-reuse-options ul { padding-left:20px; }
.library-filters { display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:12px; margin:16px 0; align-items:end; }
.library-filters .field { min-width:0; }
.library-favorite-filter { display:flex; align-items:center; gap:8px; min-height:40px; }
.library-count { color:var(--muted); font-size:13px; }
.library-metadata-actions { display:flex; flex-wrap:wrap; align-items:center; gap:10px; margin:12px 0; }
.library-alias { display:block; margin-top:6px; color:var(--blue); overflow-wrap:anywhere; }
.library-note { white-space:pre-wrap; overflow-wrap:anywhere; font-size:14px; }
.library-identity { overflow-wrap:anywhere; word-break:break-word; }
.workspace-run-card dl { grid-template-columns:repeat(2,minmax(0,1fr)); }
.workspace-run-card dl > div { min-width:0; }
.workspace-run-card dt { font-size:11px; }
.workspace-run-card dd { font-size:12px; line-height:1.5; }
.library-identity-field { grid-column:1 / -1; }
.library-metadata-editor { display:grid; gap:12px; padding:12px; border:1px solid var(--line); border-radius:12px; }
.library-metadata-editor input,.library-metadata-editor textarea { width:100%; min-width:0; box-sizing:border-box; color:var(--ink); background:var(--surface); border:1px solid var(--line); border-radius:8px; padding:10px; font:inherit; }
.library-metadata-editor small { color:var(--muted); overflow-wrap:anywhere; }
@media(max-width:540px) { .library-filters,.workspace-run-card dl { grid-template-columns:minmax(0,1fr); } }
</style>
