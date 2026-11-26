<template>
  <section class="analysis-workspace" aria-labelledby="analysis-wizard-title">
    <div class="analysis-hero panel">
      <div>
        <p class="section-kicker">NEW ANALYSIS</p>
        <h2 id="analysis-wizard-title">新增仓库分析</h2>
        <p>配置代码托管平台、目标仓库与时间窗口，在本地执行采集、指标计算与健康度评估。</p>
      </div>
      <button class="secondary-button" type="button" @click="emit('show-dashboard')">
        返回看板
      </button>
    </div>

    <div
      class="analysis-mode-banner"
      :class="controlAvailable ? 'analysis-mode-ready' : 'analysis-mode-readonly'"
      role="status"
    >
      <span class="analysis-mode-dot"></span>
      <div>
        <strong>{{ controlAvailable ? "本地任务服务已就绪" : "当前为只读预览模式" }}</strong>
        <p v-if="controlAvailable">
          填写参数并完成本地校验后，即可提交后台采集与分析任务。
        </p>
        <p v-else>
          当前为只读前端模式，请通过桌面程序或 <code>python -m project_health app</code> 启动后提交任务。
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
        <p>选择 GitHub、Gitee 或 GitLab；平台和实例会随每项分析任务一同保存。</p>
      </div>

      <div class="analysis-platform-grid" role="group" aria-label="代码托管平台">
        <button
          v-for="platform in platformOptions"
          :key="platform.platform"
          type="button"
          class="analysis-platform-choice"
          :class="{ selected: selectedPlatform === platform.platform }"
          :aria-pressed="selectedPlatform === platform.platform"
          :disabled="busy"
          @click="selectPlatform(platform.platform)"
        >
          <span class="analysis-source-icon">{{ platformMark(platform.platform) }}</span>
          <span>
            <strong>{{ platform.label }}</strong>
            <small>{{ platformDescription(platform.platform) }}</small>
          </span>
          <span v-if="selectedPlatform === platform.platform" class="analysis-platform-selected">已选择</span>
        </button>
      </div>

      <div class="analysis-platform-settings">
        <label class="field">
          <span>平台实例</span>
          <FluentSelect
            v-model="selectedInstanceId"
            :options="instanceSelectOptions"
            :disabled="busy || platformsLoading || !platformInstances.length"
            placeholder="选择平台实例"
            aria-label="平台实例"
          />
          <small>当前任务固定使用所选实例；切换实例不会转发其他实例的凭据。</small>
        </label>

        <div class="analysis-credential-box">
          <div class="analysis-field-title">
            <span>本地会话访问令牌</span>
            <strong :class="currentCredentialReady ? 'credential-ready' : 'credential-missing'">
              {{ currentCredentialReady ? "凭据已就绪" : "未配置凭据" }}
            </strong>
          </div>
          <div class="analysis-credential-controls">
            <input
              v-model="credentialDraft"
              type="password"
              autocomplete="new-password"
              :aria-label="currentPlatformLabel + ' 当前会话访问令牌'"
              placeholder="粘贴只读 PAT（留空不更改）"
              :disabled="!controlAvailable || credentialBusy"
              @input="credentialError = ''; credentialMessage = ''"
            />
            <button class="secondary-button" type="button" :disabled="!controlAvailable || !credentialDraft || credentialBusy" @click="saveCredential">
              {{ credentialBusy ? "正在保存" : "保存到当前会话" }}
            </button>
            <button class="text-button" type="button" :disabled="!controlAvailable || !currentCredentialReady || credentialBusy" @click="clearCredential">
              清除会话 PAT
            </button>
          </div>
          <small>令牌仅保存在当前本地应用会话内，不进入任务请求、URL 或浏览器存储。普通网页模式无法保存令牌。</small>
          <p v-if="credentialMessage" class="analysis-inline-success" role="status">{{ credentialMessage }}</p>
          <p v-if="credentialError" class="analysis-field-error" role="alert">{{ credentialError }}</p>
        </div>
      </div>

      <div v-if="selectedPlatform === 'github'" class="analysis-credential-box">
        <label>
          <input v-model="draft.issueHistory" type="checkbox" :disabled="busy || draft.pageResumeV2" @change="invalidatePreflight" />
          采集 Issue 历史（公开 GitHub 仓库）
        </label>
        <p>另外分页采集 Issue、状态事件和评论。分页受每类资源的设置及系统上限限制，证据不足的指标保留未知。</p>
      </div>
      <div v-if="selectedPlatform === 'github'" class="analysis-credential-box">
        <label>
          <input v-model="draft.prMergeHistory" type="checkbox" :disabled="busy || draft.pageResumeV2" @change="invalidatePreflight" />
          按合并月补采公开 PR
        </label>
        <p>仅覆盖公开可见的 PR，采集受分页及系统上限限制。</p>
      </div>
      <div v-if="selectedPlatform === 'github'" class="analysis-credential-box">
        <label>
          <input v-model="draft.pageResumeV2" type="checkbox" :disabled="busy || draft.issueHistory || draft.prMergeHistory" @change="invalidatePreflight" />
          启用匿名公开仓库页续传模式（可选）
        </label>
        <p>此模式不使用访问令牌，只支持 GitHub 公开仓库；会保存提交、Issue、PR、贡献者和发布的采集页面。采集不保证完整覆盖，结果指标可能未知。中断后可在任务中心选择续传。</p>
      </div>

      <details v-if="selectedPlatform === 'gitlab'" class="analysis-advanced analysis-instance-settings">
        <summary>自建 GitLab 实例设置</summary>
        <p>只登记你信任的 HTTPS 实例。自建实例使用独立 ID 和会话 PAT。</p>
        <div class="analysis-instance-form">
          <label class="field">
            <span>实例 ID</span>
            <input v-model="instanceDraft.id" autocomplete="off" placeholder="例如 school-lab" />
          </label>
          <label class="field">
            <span>显示名称</span>
            <input v-model="instanceDraft.name" autocomplete="off" placeholder="例如 学校 GitLab" />
          </label>
          <label class="field analysis-instance-url">
            <span>HTTPS 基址</span>
            <input v-model="instanceDraft.baseUrl" type="url" autocomplete="url" placeholder="https://gitlab.example.edu/gitlab" />
          </label>
          <button class="secondary-button" type="button" :disabled="!controlAvailable || instanceBusy" @click="saveInstance">
            {{ instanceBusy ? "正在保存" : "登记 / 更新实例" }}
          </button>
        </div>
        <p v-if="instanceMessage" class="analysis-inline-success" role="status">{{ instanceMessage }}</p>
        <p v-if="instanceError" class="analysis-field-error" role="alert">{{ instanceError }}</p>
        <ul class="analysis-instance-list">
          <li v-for="instance in customGitLabInstances" :key="instance.instance_id">
            <span><strong>{{ instance.name }}</strong><small>{{ instance.instance_id }} · {{ instance.base_url }}</small></span>
            <button class="text-button" type="button" :disabled="!controlAvailable || instanceBusy" @click="removeInstance(instance)">移除</button>
          </li>
          <li v-if="!customGitLabInstances.length" class="analysis-instance-empty">尚未登记自建实例。</li>
        </ul>
      </details>

      <p v-if="platformError" class="analysis-field-error" role="alert">{{ platformError }}</p>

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
        <p>每行填写一个 {{ repositoryFormat }} 或当前实例 HTTPS URL；最多 50 个仓库。</p>
      </div>

      <div class="analysis-form-grid">
        <label class="field analysis-repositories-field">
          <span>{{ currentPlatformLabel }} 仓库</span>
          <textarea
            ref="repositoryInput"
            v-model="draft.repositoriesText"
            rows="6"
            :placeholder="repositoryPlaceholder"
            :aria-invalid="Boolean(formErrors.repositories)"
            :aria-describedby="formErrors.repositories ? 'repositories-error' : 'repositories-help'"
            @input="clearFieldError('repositories')"
          ></textarea>
          <small id="repositories-help">一行一个仓库；仓库路径会绑定到上一步选择的平台实例。</small>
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
        <p>这一步只验证输入和本地应用凭据状态，不访问 {{ currentPlatformLabel }}、不创建任务、不写数据。</p>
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
              {{ preflightStatusTitle }}
            </strong>
            <p v-if="preflightResult.status === 'ready'">
              输入已通过本地验证。下一步仍不会执行，直到你点击最终确认按钮。
            </p>
            <p v-else>
              {{ preflightCredentialMessage }}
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
        <p>确认后，本地后端才会开始访问所选平台 API。任务串行执行并保留历史数据。</p>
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
            <strong>{{ currentPlatformLabel }} 活动元数据</strong>
            <small>不会执行 git clone</small>
          </article>
          <article>
            <span>平台实例</span>
            <strong>{{ currentInstance?.name || selectedInstanceId }}</strong>
            <small>{{ currentInstance?.base_url }}</small>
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
            <span>采集模式</span>
            <strong>{{ confirmedPayload?.page_resume_v2 === true ? "匿名公开仓库页续传" : "常规采集" }}</strong>
            <small v-if="confirmedPayload?.page_resume_v2 === true">不使用令牌；仅公开仓库，覆盖不完整，指标可能未知</small>
            <small v-else>使用当前实例的会话凭据{{ confirmedPayload?.issue_history === true ? "。另外分页采集 Issue、状态事件和评论，受每类资源的设置及系统上限限制" : "" }}{{ confirmedPayload?.pr_merge_history === true ? "。按合并月补采公开可见 PR" : "" }}</small>
          </article>
          <article>
            <span>运行方式</span>
            <strong>本地串行任务</strong>
            <small>创建新运行，不覆盖已有数据</small>
          </article>
        </div>

        <div class="analysis-explicit-warning">
          <strong>确认开始采集（{{ currentPlatformLabel }}）</strong>
          <p>点击下方按钮将立即创建后台采集与计算任务，任务采用当前实例配置且不会覆盖历史运行。</p>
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
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import FluentSelect from "./FluentSelect.vue";
import {
  ApiError,
  createRepositoryAnalysisJob,
  deleteControlInstance,
  fetchControlPlatforms,
  hasControlSession,
  preflightRepositoryAnalysis,
  saveControlInstance,
  setControlCredential
} from "../api.js";
import {
  WINDOW_PRESETS,
  completeMonthRange,
  validateAnalysisDraft,
  validateGitLabInstanceDraft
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
  maxPages: "100",
  pageResumeV2: false,
  issueHistory: false,
  prMergeHistory: false
});
const controlAvailable = hasControlSession();
const platformCatalog = ref([
  { platform: "github", label: "GitHub", default_instance_id: "github-com", credential_ready: false },
  { platform: "gitee", label: "Gitee", default_instance_id: "gitee-com", credential_ready: false },
  { platform: "gitlab", label: "GitLab", default_instance_id: "gitlab-com", credential_ready: false }
]);
const instanceCatalog = ref([
  { platform: "github", instance_id: "github-com", name: "GitHub.com", base_url: "https://github.com", built_in: true, credential_ready: false },
  { platform: "gitee", instance_id: "gitee-com", name: "Gitee.com", base_url: "https://gitee.com", built_in: true, credential_ready: false },
  { platform: "gitlab", instance_id: "gitlab-com", name: "GitLab.com", base_url: "https://gitlab.com", built_in: true, credential_ready: false }
]);
const selectedPlatform = ref("github");
const selectedInstanceId = ref("github-com");
const credentialDraft = ref("");
const credentialBusy = ref(false);
const credentialMessage = ref("");
const credentialError = ref("");
const platformsLoading = ref(false);
const platformError = ref("");
const instanceDraft = reactive({ id: "", name: "", baseUrl: "" });
const instanceBusy = ref(false);
const instanceMessage = ref("");
const instanceError = ref("");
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

const platformOptions = computed(() => platformCatalog.value);
const platformInstances = computed(() =>
  instanceCatalog.value.filter((instance) => instance.platform === selectedPlatform.value)
);
const instanceSelectOptions = computed(() =>
  platformInstances.value.map((instance) => ({
    value: instance.instance_id,
    label: `${instance.name} · ${instance.base_url}`,
    title: `${instance.name} · ${instance.base_url}`
  }))
);
const currentPlatform = computed(() =>
  platformCatalog.value.find((item) => item.platform === selectedPlatform.value) || null
);
const currentInstance = computed(() =>
  instanceCatalog.value.find((item) =>
    item.platform === selectedPlatform.value && item.instance_id === selectedInstanceId.value
  ) || null
);
const currentPlatformLabel = computed(() => currentPlatform.value?.label || selectedPlatform.value);
const preflightStatusTitle = computed(() =>
  preflightResult.value?.status === "ready"
    ? "可以创建本地分析任务"
    : `缺少 ${currentPlatformLabel.value} 采集凭据`
);
const preflightCredentialMessage = computed(() =>
  `${currentInstance.value?.name || selectedInstanceId.value} 当前会话没有可用的访问令牌。请在第一步保存该实例的只读 PAT 后重新检查。`
);
const currentCredentialReady = computed(() =>
  currentInstance.value?.credential_ready === true
);
const customGitLabInstances = computed(() =>
  instanceCatalog.value.filter((instance) => instance.platform === "gitlab" && instance.built_in !== true)
);
const repositoryFormat = computed(() => selectedPlatform.value === "gitlab"
  ? "group/project 或 group/subgroup/project"
  : "owner/repo");
const repositoryPlaceholder = computed(() => {
  if (selectedPlatform.value === "gitee") {
    return "openharmony/kernel_linux\nhttps://gitee.com/openharmony/kernel_linux";
  }
  if (selectedPlatform.value === "gitlab") {
    const base = currentInstance.value?.base_url || "https://gitlab.com";
    return `group/subgroup/project\n${base}/group/subgroup/project`;
  }
  return "fastapi/fastapi\nhttps://github.com/django/django";
});

watch([preflightLoading, createLoading], ([checking, creating]) => {
  busy.value = checking || creating;
});

watch(currentStep, () => {
  void nextTick(() => stepHeading.value?.focus());
});

watch(selectedPlatform, (platform) => {
  if (platform !== "github") { draft.pageResumeV2 = false; draft.issueHistory = false; draft.prMergeHistory = false; }
  const defaultId = platformCatalog.value.find((item) => item.platform === platform)?.default_instance_id;
  const candidates = instanceCatalog.value.filter((item) => item.platform === platform);
  if (!candidates.some((item) => item.instance_id === selectedInstanceId.value)) {
    selectedInstanceId.value = candidates.some((item) => item.instance_id === defaultId)
      ? defaultId
      : candidates[0]?.instance_id || "";
  }
  credentialDraft.value = "";
  credentialMessage.value = "";
  credentialError.value = "";
  instanceMessage.value = "";
  instanceError.value = "";
  invalidatePreflight();
});

watch(selectedInstanceId, () => {
  credentialDraft.value = "";
  credentialMessage.value = "";
  credentialError.value = "";
  invalidatePreflight();
});

onMounted(() => {
  if (controlAvailable) {
    void loadPlatformCatalog();
  }
});

onBeforeUnmount(() => {
  credentialDraft.value = "";
});

async function loadPlatformCatalog() {
  platformsLoading.value = true;
  platformError.value = "";
  try {
    const response = await fetchControlPlatforms();
    const supported = new Set(["github", "gitee", "gitlab"]);
    if (!Array.isArray(response?.platforms) || !Array.isArray(response?.instances)) {
      throw new ApiError("平台实例列表响应格式无效。", 0);
    }
    const nextPlatforms = response.platforms
      .filter((item) => supported.has(item?.platform))
      .map((item) => ({
        ...item,
        label: String(item.label || item.platform),
        credential_ready: item.credential_ready === true
      }));
    const nextInstances = response.instances
      .filter((item) => supported.has(item?.platform) && item?.instance_id && item?.base_url)
      .map((item) => ({ ...item, credential_ready: item.credential_ready === true }));
    if (!nextPlatforms.length || !nextInstances.length) {
      throw new ApiError("平台实例列表为空。", 0);
    }
    platformCatalog.value = nextPlatforms;
    instanceCatalog.value = nextInstances;
    if (!nextPlatforms.some((item) => item.platform === selectedPlatform.value)) {
      selectedPlatform.value = nextPlatforms.some((item) => item.platform === "github")
        ? "github"
        : nextPlatforms[0].platform;
    }
    const selected = nextPlatforms.find((item) => item.platform === selectedPlatform.value);
    const selectedOptions = nextInstances.filter((item) => item.platform === selectedPlatform.value);
    if (!selectedOptions.some((item) => item.instance_id === selectedInstanceId.value)) {
      selectedInstanceId.value = selectedOptions.some((item) => item.instance_id === selected?.default_instance_id)
        ? selected.default_instance_id
        : selectedOptions[0]?.instance_id || "";
    }
  } catch (error) {
    platformError.value = userMessage(error, "无法读取本地平台和实例设置。");
  } finally {
    platformsLoading.value = false;
  }
}

function platformMark(platform) {
  return { github: "GH", gitee: "GITEE", gitlab: "GL" }[platform] || "API";
}

function platformDescription(platform) {
  return {
    github: "GitHub.com 仓库",
    gitee: "Gitee.com 仓库",
    gitlab: "GitLab.com 或自建实例"
  }[platform] || "代码托管平台";
}

function selectPlatform(platform) {
  if (!platformOptions.value.some((item) => item.platform === platform)) {
    return;
  }
  selectedPlatform.value = platform;
  const defaults = platformCatalog.value.find((item) => item.platform === platform);
  const candidates = instanceCatalog.value.filter((item) => item.platform === platform);
  if (!candidates.some((item) => item.instance_id === selectedInstanceId.value)) {
    selectedInstanceId.value = candidates.some((item) => item.instance_id === defaults?.default_instance_id)
      ? defaults.default_instance_id
      : candidates[0]?.instance_id || "";
  }
}

async function saveCredential() {
  const token = credentialDraft.value.trim();
  if (!token || !currentInstance.value) {
    return;
  }
  credentialBusy.value = true;
  credentialError.value = "";
  credentialMessage.value = "";
  try {
    await setControlCredential({
      platform: selectedPlatform.value,
      instance_id: selectedInstanceId.value,
      token
    });
    credentialDraft.value = "";
    credentialMessage.value = "令牌已保存在当前会话。";
    await loadPlatformCatalog();
  } catch (error) {
    credentialError.value = safeErrorMessage(error, "保存令牌失败，请检查本地会话。", token);
  } finally {
    credentialBusy.value = false;
  }
}

async function clearCredential() {
  if (!currentInstance.value) {
    return;
  }
  credentialBusy.value = true;
  credentialError.value = "";
  credentialMessage.value = "";
  try {
    await setControlCredential({
      platform: selectedPlatform.value,
      instance_id: selectedInstanceId.value,
      token: ""
    });
    credentialDraft.value = "";
    credentialMessage.value = "当前会话令牌已清除。";
    await loadPlatformCatalog();
  } catch (error) {
    credentialError.value = userMessage(error, "清除令牌失败，请检查本地会话。");
  } finally {
    credentialBusy.value = false;
  }
}

async function saveInstance() {
  instanceError.value = "";
  instanceMessage.value = "";
  let validated;
  try {
    validated = validateGitLabInstanceDraft(instanceDraft);
  } catch (error) {
    instanceError.value = error.message;
    return;
  }
  instanceBusy.value = true;
  try {
    await saveControlInstance(validated.id, {
      name: validated.name,
      base_url: validated.baseUrl
    });
    await loadPlatformCatalog();
    selectedPlatform.value = "gitlab";
    selectedInstanceId.value = validated.id;
    instanceDraft.id = "";
    instanceDraft.name = "";
    instanceDraft.baseUrl = "";
    instanceMessage.value = "GitLab 实例已登记。";
  } catch (error) {
    instanceError.value = userMessage(error, "保存 GitLab 实例失败。");
  } finally {
    instanceBusy.value = false;
  }
}

async function removeInstance(instance) {
  if (!instance || instance.platform !== "gitlab" || instance.built_in === true) {
    return;
  }
  instanceBusy.value = true;
  instanceError.value = "";
  instanceMessage.value = "";
  try {
    await deleteControlInstance(instance.instance_id);
    if (selectedInstanceId.value === instance.instance_id) {
      selectedInstanceId.value = "gitlab-com";
    }
    await loadPlatformCatalog();
    instanceMessage.value = "GitLab 实例已移除。";
  } catch (error) {
    instanceError.value = userMessage(error, "无法移除实例；它可能仍有运行中的任务。");
  } finally {
    instanceBusy.value = false;
  }
}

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
  const validation = validateAnalysisDraft({
    ...draft,
    platform: selectedPlatform.value,
    instanceId: selectedInstanceId.value
  }, { instance: currentInstance.value });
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
  draft.pageResumeV2 = false;
  draft.issueHistory = false;
  draft.prMergeHistory = false;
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

function safeErrorMessage(error, fallback, secret) {
  const message = userMessage(error, fallback);
  return secret && message.includes(secret) ? fallback : message;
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
