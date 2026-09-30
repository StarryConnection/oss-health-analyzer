<template>
  <section class="analysis-workspace" aria-labelledby="analysis-wizard-title">
    <div class="analysis-hero panel">
      <div>
        <p class="section-kicker">LOCAL ANALYSIS WORKSPACE</p>
        <h2 id="analysis-wizard-title">新增仓库分析</h2>
        <p>
          从 GitHub REST API 采集公开活动元数据，再由本地流水线生成指标与健康度结果。
          此流程不会执行 <code>git clone</code>，也不会下载仓库源代码。
        </p>
      </div>
      <button class="secondary-button" type="button" @click="emit('show-dashboard')">
        返回数据看板
      </button>
    </div>

    <div
      class="analysis-mode-banner"
      :class="controlAvailable ? 'analysis-mode-ready' : 'analysis-mode-readonly'"
      role="status"
    >
      <span class="analysis-mode-dot"></span>
      <div>
        <strong>{{ controlAvailable ? "本地应用控制已连接" : "当前为只读看板模式" }}</strong>
        <p v-if="controlAvailable">
          页面只会在你完成运行前检查并点击“创建分析任务”后请求本地后端执行。
        </p>
        <p v-else>
          可以查看和填写向导，但无法提交任务。请启动 Windows 桌面程序或运行 <code>python -m project_health app</code>；普通 Uvicorn + Vite 仍保持只读。
        </p>
      </div>
    </div>

    <nav class="analysis-stepper panel" aria-label="新增分析步骤">
      <button
        v-for="step in steps"
        :key="step.number"
        type="button"
        :class="{
          active: currentStep === step.number,
          complete: currentStep > step.number || furthestStep > step.number
        }"
        :disabled="step.number > furthestStep || busy"
        :aria-current="currentStep === step.number ? 'step' : undefined"
        @click="goToStep(step.number)"
      >
        <span>{{ step.number }}</span>
        <div>
          <small>STEP {{ step.number }}</small>
          <strong>{{ step.label }}</strong>
        </div>
      </button>
    </nav>

    <section v-if="currentStep === 1" class="analysis-step-panel panel">
      <div class="analysis-step-heading" tabindex="-1" ref="stepHeading">
        <p class="section-kicker">DATA SOURCE</p>
        <h2>选择数据来源</h2>
        <p>第二阶段只接入项目已经验证的 GitHub REST API，保持指标语义与现有流水线一致。</p>
      </div>

      <article class="analysis-source-card selected" aria-label="GitHub REST API，已选择">
        <div class="analysis-source-icon">GH</div>
        <div>
          <div class="analysis-source-title">
            <strong>GitHub REST API</strong>
            <span>已选择</span>
          </div>
          <p>采集 Commit、Issue、Pull Request、Contributor 和 Release 活动元数据。</p>
          <ul>
            <li>需要本地应用进程已安全配置 <code>GITHUB_TOKEN</code></li>
            <li>每次运行创建新的 raw、processed、curated 与报告记录</li>
            <li>不克隆代码、不修改 GitHub 仓库、不覆盖历史结果</li>
          </ul>
        </div>
      </article>

      <div class="analysis-actions end">
        <button class="primary-button" type="button" @click="advanceToInputs">
          填写仓库与窗口
        </button>
      </div>
    </section>

    <section v-else-if="currentStep === 2" class="analysis-step-panel panel">
      <div class="analysis-step-heading" tabindex="-1" ref="stepHeading">
        <p class="section-kicker">REPOSITORIES & WINDOW</p>
        <h2>仓库与采集窗口</h2>
        <p>每行填写一个 <code>owner/repo</code> 或标准 GitHub HTTPS URL；最多 50 个仓库。</p>
      </div>

      <div class="analysis-form-grid">
        <label class="field analysis-repositories-field">
          <span>GitHub 仓库</span>
          <textarea
            ref="repositoryInput"
            v-model="draft.repositoriesText"
            rows="6"
            placeholder="fastapi/fastapi&#10;https://github.com/django/django"
            :aria-invalid="Boolean(formErrors.repositories)"
            :aria-describedby="formErrors.repositories ? 'repositories-error' : 'repositories-help'"
            @input="clearFieldError('repositories')"
          ></textarea>
          <small id="repositories-help">一行一个仓库；名称仅用于 GitHub API 请求和本地运行身份。</small>
          <span v-if="formErrors.repositories" id="repositories-error" class="analysis-field-error">
            {{ formErrors.repositories }}
          </span>
        </label>

        <div class="analysis-window-block">
          <div class="analysis-field-title">
            <span>时间窗口</span>
            <small>预设使用当前月份之前的完整自然月</small>
          </div>
          <div class="analysis-preset-row" role="group" aria-label="完整月份预设">
            <button
              v-for="months in windowPresets"
              :key="months"
              type="button"
              :class="{ active: activePreset === months }"
              @click="applyWindowPreset(months)"
            >
              最近 {{ months }} 个完整月
            </button>
            <button
              type="button"
              :class="{ active: activePreset === 'custom' }"
              @click="activePreset = 'custom'"
            >
              自定义
            </button>
          </div>
          <div class="analysis-date-grid">
            <label class="field">
              <span>开始日期</span>
              <input
                ref="sinceInput"
                v-model="draft.since"
                type="date"
                :aria-invalid="Boolean(formErrors.since)"
                :aria-describedby="formErrors.since ? 'since-error' : undefined"
                @input="handleDateInput('since')"
              />
              <span v-if="formErrors.since" id="since-error" class="analysis-field-error">
                {{ formErrors.since }}
              </span>
            </label>
            <label class="field">
              <span>结束日期</span>
              <input
                ref="untilInput"
                v-model="draft.until"
                type="date"
                :aria-invalid="Boolean(formErrors.until)"
                :aria-describedby="formErrors.until ? 'until-error' : undefined"
                @input="handleDateInput('until')"
              />
              <span v-if="formErrors.until" id="until-error" class="analysis-field-error">
                {{ formErrors.until }}
              </span>
            </label>
          </div>
        </div>
      </div>

      <details class="analysis-advanced">
        <summary>高级分页设置</summary>
        <p>普通使用保持默认值即可。数值越大，单仓库可能产生的 GitHub 请求和本地数据越多。</p>
        <div class="analysis-advanced-grid">
          <label class="field">
            <span>每页数量</span>
            <input
              ref="perPageInput"
              v-model="draft.perPage"
              type="number"
              min="1"
              max="100"
              step="1"
              :aria-invalid="Boolean(formErrors.perPage)"
              @input="clearFieldError('perPage')"
            />
            <small>1–100，默认 100</small>
            <span v-if="formErrors.perPage" class="analysis-field-error">{{ formErrors.perPage }}</span>
          </label>
          <label class="field">
            <span>每类资源最大页数</span>
            <input
              ref="maxPagesInput"
              v-model="draft.maxPages"
              type="number"
              min="1"
              max="1000"
              step="1"
              :aria-invalid="Boolean(formErrors.maxPages)"
              @input="clearFieldError('maxPages')"
            />
            <small>1–1000，默认 100</small>
            <span v-if="formErrors.maxPages" class="analysis-field-error">{{ formErrors.maxPages }}</span>
          </label>
        </div>
      </details>

      <div v-if="Object.keys(formErrors).length" class="analysis-error-summary" role="alert">
        请先修正表单中标出的内容，再执行运行前检查。
      </div>

      <div class="analysis-actions">
        <button class="secondary-button" type="button" @click="goToStep(1)">上一步</button>
        <button class="primary-button" type="button" :disabled="preflightLoading" @click="runPreflight">
          <span v-if="preflightLoading" class="spinner small"></span>
          {{ preflightLoading ? "正在检查" : "运行前检查" }}
        </button>
      </div>
    </section>

    <section v-else-if="currentStep === 3" class="analysis-step-panel panel">
      <div class="analysis-step-heading" tabindex="-1" ref="stepHeading">
        <p class="section-kicker">PREFLIGHT</p>
        <h2>运行前检查</h2>
        <p>这一步只验证输入和本地应用凭据状态，不访问 GitHub、不创建任务、不写数据。</p>
      </div>

      <div v-if="preflightLoading" class="analysis-check-state" aria-live="polite">
        <span class="spinner"></span>
        <div>
          <strong>正在检查本地运行条件</strong>
          <p>正在规范化仓库、日期与分页参数。</p>
        </div>
      </div>

      <div v-else-if="preflightError" class="analysis-check-state error" role="alert">
        <span class="state-icon">!</span>
        <div>
          <strong>运行前检查未完成</strong>
          <p>{{ preflightError }}</p>
        </div>
      </div>

      <template v-else-if="preflightResult">
        <div
          class="analysis-check-state"
          :class="preflightResult.status === 'ready' ? 'success' : 'warning'"
          role="status"
        >
          <span class="state-icon">{{ preflightResult.status === "ready" ? "✓" : "i" }}</span>
          <div>
            <strong>
              {{ preflightResult.status === "ready" ? "可以创建本地分析任务" : "缺少 GitHub 采集凭据" }}
            </strong>
            <p v-if="preflightResult.status === 'ready'">
              输入已通过本地验证。下一步仍不会执行，直到你点击最终确认按钮。
            </p>
            <p v-else>
              本地应用进程没有可用的 GITHUB_TOKEN。请配置后重新启动应用，再次执行检查。
            </p>
          </div>
        </div>

        <dl class="analysis-plan-summary">
          <div>
            <dt>仓库</dt>
            <dd>{{ preflightResult.plan.repository_count }} 个</dd>
          </div>
          <div>
            <dt>日期窗口</dt>
            <dd>{{ preflightResult.plan.since }} 至 {{ preflightResult.plan.until }}</dd>
          </div>
          <div>
            <dt>每页数量</dt>
            <dd>{{ preflightResult.plan.per_page }}</dd>
          </div>
          <div>
            <dt>最大页数</dt>
            <dd>{{ preflightResult.plan.max_pages }}</dd>
          </div>
        </dl>
        <div class="analysis-repository-review">
          <span v-for="repository in preflightResult.plan.repositories" :key="repository">
            {{ repository }}
          </span>
        </div>
      </template>

      <div class="analysis-actions">
        <button class="secondary-button" type="button" :disabled="preflightLoading" @click="goToStep(2)">
          返回修改
        </button>
        <button
          v-if="preflightError || preflightResult?.status === 'blocked'"
          class="secondary-button"
          type="button"
          :disabled="preflightLoading"
          @click="runPreflight"
        >
          重新检查
        </button>
        <button
          v-if="preflightResult?.status === 'ready'"
          class="primary-button"
          type="button"
          @click="advanceToConfirmation"
        >
          继续确认
        </button>
      </div>
    </section>

    <section v-else class="analysis-step-panel panel">
      <div class="analysis-step-heading" tabindex="-1" ref="stepHeading">
        <p class="section-kicker">CONFIRM & RUN</p>
        <h2>确认创建任务</h2>
        <p>确认后，本地后端才会开始访问 GitHub API。任务串行执行并保留历史数据。</p>
      </div>

      <template v-if="createdJob">
        <div class="analysis-created-card" role="status">
          <span class="state-icon">✓</span>
          <div>
            <strong>分析任务已创建</strong>
            <p>任务 ID：<code>{{ createdJob.job_id }}</code></p>
            <p>当前状态：{{ jobStatusLabel(createdJob.status) }}。任务中心会从本地状态文件持续恢复进度。</p>
          </div>
        </div>
        <div class="analysis-actions">
          <button class="secondary-button" type="button" @click="resetWizard">继续新增</button>
          <button class="primary-button" type="button" @click="emit('show-workspace', createdJob)">
            查看任务中心
          </button>
        </div>
      </template>

      <template v-else>
        <div class="analysis-confirm-grid">
          <article>
            <span>数据来源</span>
            <strong>GitHub REST API 活动元数据</strong>
            <small>不会执行 git clone</small>
          </article>
          <article>
            <span>仓库数量</span>
            <strong>{{ preflightResult?.plan.repository_count || 0 }} 个</strong>
            <small>{{ preflightResult?.plan.repositories.join("、") }}</small>
          </article>
          <article>
            <span>时间窗口</span>
            <strong>{{ preflightResult?.plan.since }} 至 {{ preflightResult?.plan.until }}</strong>
            <small>UTC 左闭右开采集边界由后端统一处理</small>
          </article>
          <article>
            <span>运行方式</span>
            <strong>本地串行任务</strong>
            <small>创建新运行，不覆盖已有数据</small>
          </article>
        </div>

        <div class="analysis-explicit-warning">
          <strong>即将访问 GitHub</strong>
          <p>
            点击下方按钮表示你明确要求本地应用开始采集。页面刷新、返回看板或切换标签都不会自动创建任务。
          </p>
        </div>

        <div v-if="createError" class="analysis-error-summary" role="alert">
          <strong>任务创建失败</strong>
          <span>{{ createError }}</span>
        </div>

        <div class="analysis-actions">
          <button class="secondary-button" type="button" :disabled="createLoading" @click="goToStep(3)">
            返回检查
          </button>
          <button class="primary-button" type="button" :disabled="createLoading" @click="createJob">
            <span v-if="createLoading" class="spinner small"></span>
            {{ createLoading ? "正在创建" : "创建分析任务" }}
          </button>
        </div>
      </template>
    </section>
  </section>
</template>

<script setup>
import { nextTick, reactive, ref, watch } from "vue";
import {
  ApiError,
  createRepositoryAnalysisJob,
  hasControlSession,
  preflightRepositoryAnalysis
} from "../api.js";
import {
  WINDOW_PRESETS,
  completeMonthRange,
  validateAnalysisDraft
} from "../analysisWizard.js";

const emit = defineEmits(["show-dashboard", "show-workspace", "job-created"]);
const steps = [
  { number: 1, label: "数据来源" },
  { number: 2, label: "仓库与窗口" },
  { number: 3, label: "运行前检查" },
  { number: 4, label: "确认执行" }
];
const windowPresets = WINDOW_PRESETS;
const initialRange = completeMonthRange(12);
const draft = reactive({
  repositoriesText: "",
  since: initialRange.since,
  until: initialRange.until,
  perPage: "100",
  maxPages: "100"
});
const controlAvailable = hasControlSession();
const currentStep = ref(1);
const furthestStep = ref(1);
const activePreset = ref(12);
const formErrors = reactive({});
const preflightLoading = ref(false);
const preflightError = ref("");
const preflightResult = ref(null);
const confirmedPayload = ref(null);
const createLoading = ref(false);
const createError = ref("");
const createdJob = ref(null);
const stepHeading = ref(null);
const repositoryInput = ref(null);
const sinceInput = ref(null);
const untilInput = ref(null);
const perPageInput = ref(null);
const maxPagesInput = ref(null);
const busy = ref(false);

watch([preflightLoading, createLoading], ([checking, creating]) => {
  busy.value = checking || creating;
});

watch(currentStep, () => {
  void nextTick(() => stepHeading.value?.focus());
});

function advanceToInputs() {
  currentStep.value = 2;
  furthestStep.value = Math.max(furthestStep.value, 2);
}

function goToStep(step) {
  if (step <= furthestStep.value && !busy.value) {
    currentStep.value = step;
  }
}

function applyWindowPreset(months) {
  const range = completeMonthRange(months);
  activePreset.value = months;
  draft.since = range.since;
  draft.until = range.until;
  clearFieldError("since");
  clearFieldError("until");
  invalidatePreflight();
}

function handleDateInput(field) {
  activePreset.value = "custom";
  clearFieldError(field);
  invalidatePreflight();
}

function clearFieldError(field) {
  delete formErrors[field];
  invalidatePreflight();
}

function invalidatePreflight() {
  preflightResult.value = null;
  confirmedPayload.value = null;
  createError.value = "";
  createdJob.value = null;
  if (furthestStep.value > 2) {
    furthestStep.value = 2;
  }
}

async function runPreflight() {
  const validation = validateAnalysisDraft(draft);
  replaceErrors(validation.errors);
  if (!validation.valid) {
    currentStep.value = 2;
    furthestStep.value = Math.max(furthestStep.value, 2);
    await focusFirstError();
    return;
  }

  confirmedPayload.value = validation.payload;
  preflightResult.value = null;
  preflightError.value = "";
  preflightLoading.value = true;
  currentStep.value = 3;
  furthestStep.value = Math.max(furthestStep.value, 3);
  try {
    preflightResult.value = await preflightRepositoryAnalysis(validation.payload);
  } catch (error) {
    preflightError.value = userMessage(error, "运行前检查失败，请稍后重试。");
  } finally {
    preflightLoading.value = false;
  }
}

function advanceToConfirmation() {
  if (preflightResult.value?.status !== "ready" || !confirmedPayload.value) {
    return;
  }
  currentStep.value = 4;
  furthestStep.value = 4;
  createError.value = "";
}

async function createJob() {
  if (!confirmedPayload.value || preflightResult.value?.status !== "ready") {
    createError.value = "请先重新完成运行前检查。";
    return;
  }
  createLoading.value = true;
  createError.value = "";
  try {
    createdJob.value = await createRepositoryAnalysisJob(confirmedPayload.value);
    emit("job-created", createdJob.value);
  } catch (error) {
    createError.value = userMessage(error, "任务创建失败，请稍后重试。");
  } finally {
    createLoading.value = false;
  }
}

function resetWizard() {
  const range = completeMonthRange(12);
  draft.repositoriesText = "";
  draft.since = range.since;
  draft.until = range.until;
  draft.perPage = "100";
  draft.maxPages = "100";
  activePreset.value = 12;
  replaceErrors({});
  preflightError.value = "";
  preflightResult.value = null;
  confirmedPayload.value = null;
  createError.value = "";
  createdJob.value = null;
  currentStep.value = 1;
  furthestStep.value = 1;
}

function replaceErrors(errors) {
  for (const key of Object.keys(formErrors)) {
    delete formErrors[key];
  }
  Object.assign(formErrors, errors);
}

async function focusFirstError() {
  await nextTick();
  const targets = {
    repositories: repositoryInput,
    since: sinceInput,
    until: untilInput,
    perPage: perPageInput,
    maxPages: maxPagesInput
  };
  const first = Object.keys(formErrors)[0];
  targets[first]?.value?.focus();
}

function userMessage(error, fallback) {
  return error instanceof ApiError && error.message ? error.message : fallback;
}

function jobStatusLabel(status) {
  return {
    queued: "已排队",
    running: "运行中",
    success: "已完成",
    partial_failure: "部分失败",
    failed: "失败",
    interrupted: "已中断",
    cancelled: "已取消"
  }[status] || status;
}
</script>
