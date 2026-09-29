<template>
  <section class="workspace-panel" aria-labelledby="workspace-title">
    <div class="workspace-hero panel">
      <div>
        <p class="section-kicker">LOCAL APPLICATION WORKSPACE</p>
        <h2 id="workspace-title">本地应用工作台</h2>
        <p>集中查看分析任务、已有数据和本机运行条件。读取页面不会访问 GitHub，也不会修改历史结果。</p>
      </div>
      <button class="primary-button" type="button" @click="emit('show-analysis')">
        新增仓库分析
      </button>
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
                    <small>{{ item.status === "success" ? "分析完成" : "分析未完成" }}</small>
                  </div>
                  <p v-if="item.errors?.length">
                    {{ item.errors.map((error) => error.message).join("；") }}
                  </p>
                  <button
                    v-if="item.source_run_id"
                    class="secondary-button compact"
                    type="button"
                    @click="emit('open-run', { repo: item.repo, source_run_id: item.source_run_id })"
                  >
                    在看板查看
                  </button>
                </article>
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
                  :disabled="busyJobId === job.job_id"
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
          <p>内容直接来自 <code>/api/v1/runs</code>，文件数据仍是默认权威来源。</p>
        </div>
        <button class="secondary-button" type="button" :disabled="runsLoading" @click="emit('retry-runs')">
          {{ runsLoading ? "正在读取" : "刷新数据" }}
        </button>
      </div>

      <div class="workspace-run-summary" aria-label="数据概览">
        <article><span>仓库</span><strong>{{ runSummary.repositoryCount }}</strong></article>
        <article><span>运行</span><strong>{{ runSummary.runCount }}</strong></article>
        <article><span>累计月份</span><strong>{{ runSummary.periodCount }}</strong></article>
        <article><span>健康度可用</span><strong>{{ runSummary.healthCount }}</strong></article>
      </div>

      <label class="workspace-search field">
        <span>搜索仓库或运行 ID</span>
        <input v-model="runQuery" type="search" placeholder="例如 fastapi 或运行 ID" />
      </label>

      <div v-if="runsLoading && !runs.length" class="workspace-state-card" aria-live="polite">
        <span class="spinner"></span><div><strong>正在读取数据资料库</strong></div>
      </div>
      <div v-else-if="runsError" class="workspace-state-card error" role="alert">
        <span class="state-icon">!</span><div><strong>数据列表读取失败</strong><p>{{ runsError }}</p></div>
      </div>
      <div v-else-if="!visibleRuns.length" class="workspace-state-card empty" role="status">
        <span class="state-icon">○</span>
        <div><strong>{{ runs.length ? "没有匹配的数据" : "还没有可用分析运行" }}</strong></div>
      </div>
      <div v-else class="workspace-run-grid">
        <article v-for="run in visibleRuns" :key="runIdentity(run)" class="workspace-run-card">
          <div class="workspace-run-heading">
            <div><strong>{{ run.repo }}</strong><code>{{ run.source_run_id }}</code></div>
            <span :class="run.health_available ? 'available' : 'missing'">
              {{ run.health_available ? "健康度可用" : "仅指标" }}
            </span>
          </div>
          <dl>
            <div><dt>数据时间边界</dt><dd>{{ formatRunRange(run) }}</dd></div>
            <div><dt>月份数</dt><dd>{{ run.period_count }}</dd></div>
          </dl>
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
          <small>打开诊断页不会访问 GitHub</small>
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
          <article><span>应用版本</span><strong>{{ capabilities.app_version }}</strong></article>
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
    </section>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import {
  ApiError,
  cancelControlJob,
  fetchControlCapabilities,
  fetchRecentControlJobs,
  hasControlSession,
  retryControlJob
} from "../api.js";
import {
  canCancelJob,
  canRetryJob,
  filterRuns,
  jobStageLabel,
  jobStatusLabel,
  runIdentity,
  shouldPollJobs,
  sortJobsNewestFirst,
  summarizeRuns
} from "../workspace.js";

const props = defineProps({
  runs: { type: Array, default: () => [] },
  runsLoading: { type: Boolean, default: false },
  runsError: { type: String, default: "" },
  focusJobId: { type: String, default: "" }
});
const emit = defineEmits(["show-analysis", "open-run", "retry-runs"]);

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
const activeTab = ref("tasks");
const jobs = ref([]);
const jobTotal = ref(0);
const jobsLoading = ref(false);
const jobsError = ref("");
const expandedJobId = ref(props.focusJobId);
const busyJobId = ref("");
const actionMessage = ref("");
const actionError = ref("");
const capabilities = ref(null);
const capabilitiesLoading = ref(false);
const capabilitiesError = ref("");
const runQuery = ref("");
let jobsRequestSerial = 0;
let pollTimer = null;

const activeJobCount = computed(() =>
  jobs.value.filter((job) => ["queued", "running"].includes(job.status)).length
);
const successfulJobCount = computed(() => jobs.value.filter((job) => job.status === "success").length);
const attentionJobCount = computed(() =>
  jobs.value.filter((job) => ["partial_failure", "failed", "interrupted"].includes(job.status)).length
);
const runSummary = computed(() => summarizeRuns(props.runs));
const visibleRuns = computed(() => filterRuns(props.runs, runQuery.value));
const directoryEntries = computed(() =>
  Object.entries(capabilities.value?.directories || {}).map(([key, available]) => ({
    key,
    label: directoryLabels[key] || key,
    available: available === true
  }))
);

function setActiveTab(tab) {
  activeTab.value = tab;
  if (tab !== "tasks") {
    clearPoll();
  }
  if (tab === "tasks" && controlAvailable) {
    void loadJobs({ silent: jobs.value.length > 0 });
  }
  if (tab === "diagnostics" && controlAvailable && !capabilities.value) {
    void loadCapabilities();
  }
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
  capabilitiesLoading.value = true;
  capabilitiesError.value = "";
  try {
    capabilities.value = await fetchControlCapabilities();
  } catch (error) {
    capabilitiesError.value = userMessage(error, "本机诊断读取失败，请稍后重试。");
  } finally {
    capabilitiesLoading.value = false;
  }
}

async function retryJob(job) {
  busyJobId.value = job.job_id;
  actionError.value = "";
  actionMessage.value = "";
  try {
    const created = await retryControlJob(job.job_id);
    expandedJobId.value = created.job_id;
    actionMessage.value = `已创建重试任务 ${created.job_id}，原任务保持不变。`;
    await loadJobs({ silent: true });
  } catch (error) {
    actionError.value = userMessage(error, "重试任务创建失败。");
  } finally {
    busyJobId.value = "";
  }
}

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

function formatRunRange(run) {
  return run.period_start && run.period_end
    ? `${String(run.period_start).slice(0, 10)} ≤ 数据 < ${String(run.period_end).slice(0, 10)}`
    : "暂无月份记录";
}

function userMessage(error, fallback) {
  return error instanceof ApiError && error.message ? error.message : fallback;
}

watch(
  () => props.focusJobId,
  (jobId) => {
    if (jobId) {
      activeTab.value = "tasks";
      expandedJobId.value = jobId;
    }
  }
);

onMounted(() => {
  document.addEventListener("visibilitychange", handleVisibilityChange);
  if (controlAvailable) {
    void loadJobs();
    void loadCapabilities();
  }
});

onBeforeUnmount(() => {
  jobsRequestSerial += 1;
  document.removeEventListener("visibilitychange", handleVisibilityChange);
  clearPoll();
});
</script>
