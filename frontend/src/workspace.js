export const JOB_STATUS_LABELS = Object.freeze({
  queued: "已排队",
  running: "运行中",
  success: "已完成",
  partial_failure: "部分失败",
  failed: "失败",
  interrupted: "已中断",
  cancelled: "已取消"
});

export const JOB_STAGE_LABELS = Object.freeze({
  queued: "等待执行",
  starting: "准备运行",
  collection: "采集活动数据",
  pipeline: "处理与计算指标",
  complete: "处理完成",
  cancelled: "已取消",
  interrupted: "意外中断",
  failed: "执行失败"
});

const RETRYABLE_STATUSES = new Set([
  "partial_failure",
  "failed",
  "interrupted",
  "cancelled"
]);
const ACTIVE_STATUSES = new Set(["queued", "running"]);

export function jobStatusLabel(status) {
  return JOB_STATUS_LABELS[status] || "未知状态";
}

export function jobStageLabel(stage) {
  return JOB_STAGE_LABELS[stage] || "状态更新中";
}

export function canRetryJob(job) {
  return Boolean(job && RETRYABLE_STATUSES.has(job.status));
}

export function canCancelJob(job) {
  return Boolean(
    job && ACTIVE_STATUSES.has(job.status) && !job.cancel_requested
  );
}

export function shouldPollJobs(
  jobs,
  { activeTab = "tasks", visibilityState = "visible" } = {}
) {
  return (
    activeTab === "tasks" &&
    visibilityState === "visible" &&
    Array.isArray(jobs) &&
    jobs.some((job) => ACTIVE_STATUSES.has(job?.status))
  );
}

export function sortJobsNewestFirst(jobs) {
  return [...(Array.isArray(jobs) ? jobs : [])].sort((left, right) => {
    const timeOrder = String(right?.created_at || "").localeCompare(
      String(left?.created_at || "")
    );
    return timeOrder || String(right?.job_id || "").localeCompare(String(left?.job_id || ""));
  });
}

export function summarizeRuns(runs) {
  const items = Array.isArray(runs) ? runs : [];
  return {
    repositoryCount: new Set(items.map((item) => item?.schema_version === 2
      ? `v2:${item.repository_identity?.repository_id || ""}`
      : `v1:${item?.repo || ""}`)).size,
    runCount: items.length,
    periodCount: items.reduce(
      (total, item) => total + (Number.isInteger(item?.period_count) ? item.period_count : 0),
      0
    ),
    healthCount: items.filter((item) => item?.health_available === true).length
  };
}

export function platformLimitationsFromResponse(response) {
  if (!Array.isArray(response?.platform_limitations)) {
    return [];
  }
  return [...new Set(response.platform_limitations
    .filter((item) => typeof item === "string")
    .map((item) => item.trim())
    .filter(Boolean))];
}

export function filterRuns(runs, query) {
  const normalizedQuery = String(query || "").trim().toLocaleLowerCase();
  const items = [...(Array.isArray(runs) ? runs : [])].sort((left, right) =>
    runIdentity(left).localeCompare(runIdentity(right))
  );
  if (!normalizedQuery) {
    return items;
  }
  return items.filter((item) =>
    `${item?.repo || ""} ${item?.source_run_id || ""} ${item?.repository_identity?.platform || ""} ${item?.repository_identity?.instance_url || ""} ${item?.repository_identity?.remote_id || ""} ${item?.repository_identity?.path || ""} ${item?.repository_identity?.visibility || ""}`
      .toLocaleLowerCase()
      .includes(normalizedQuery)
  );
}

const REPOSITORY_IDENTITY_FIELDS = Object.freeze([
  "platform",
  "instance_url",
  "remote_id",
  "path",
  "visibility",
  "repository_id"
]);

export function isV2RepositoryIdentity(identity) {
  return Boolean(
    identity && typeof identity === "object" && !Array.isArray(identity) &&
    REPOSITORY_IDENTITY_FIELDS.every((field) => typeof identity[field] === "string") &&
    identity.platform && identity.repository_id
  );
}

export function sameRepositoryIdentity(left, right) {
  return isV2RepositoryIdentity(left) && isV2RepositoryIdentity(right) &&
    REPOSITORY_IDENTITY_FIELDS.every((field) => left[field] === right[field]);
}

export function runFromAnalysisItem(item) {
  if (!item || typeof item.repo !== "string" || typeof item.source_run_id !== "string" ||
      !/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,239}$/.test(item.source_run_id)) {
    return null;
  }
  if (Object.hasOwn(item, "repository_identity") || item.schema_version === 2) {
    const identity = item.repository_identity;
    if (!isV2RepositoryIdentity(identity) || identity.path !== item.repo ||
        !["github", "gitee", "gitlab"].includes(identity.platform) ||
        !new RegExp(`^${identity.platform}-[a-f0-9]{64}$`).test(identity.repository_id)) {
      return null;
    }
    return {
      schema_version: 2,
      repository_identity: { ...identity },
      repo: item.repo,
      source_run_id: item.source_run_id,
      ...(item.candidate_health_available === true
        ? { candidate_health_available: true }
        : {})
    };
  }
  if ((item.schema_version !== undefined && item.schema_version !== 1) ||
      !/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(item.repo) ||
      item.repo.split("/").some(part => part === "." || part === "..")) {
    return null;
  }
  return {
    schema_version: 1,
    repo: item.repo,
    source_run_id: item.source_run_id,
    ...(item.candidate_health_available === true
      ? { candidate_health_available: true }
      : {})
  };
}

export function runIdentity(run) {
  if (run?.schema_version === 2) {
    if (!isV2RepositoryIdentity(run.repository_identity)) {
      return "";
    }
    return repositoryRunKey(
      run.repository_identity?.repository_id,
      run.source_run_id
    );
  }
  return `${run?.repo || ""}::${run?.source_run_id || ""}`;
}

export function repositoryRunKey(repositoryId, runId) {
  const repository = String(repositoryId ?? "").trim();
  const run = String(runId ?? "").trim();
  return repository && run ? JSON.stringify([repository, run]) : "";
}

export function coverageStatusLabel(status) {
  const labels = {
    full: "完整",
    partial: "部分",
    missing: "缺少覆盖",
    unknown: "未知"
  };
  return Object.prototype.hasOwnProperty.call(labels, status) ? labels[status] : "未知";
}

const coverageResourceLabels = {
  commits: "提交",
  issues: "Issue",
  pull_requests: "Pull Request",
  contributors: "Contributor",
  releases: "Release"
};

const coverageEvidenceLabels = {
  source_metadata_unavailable: "缺少来源采集元数据，无法确认请求窗口。",
  observed_months_do_not_prove_requested_window: "已观测到的指标月份无法证明来源请求窗口。",
  scope_limited_to_supported_resources: "覆盖核验仅包含系统支持的资源类型。",
  partial_month_window: "此月份仅部分落在来源请求窗口内。",
  outside_requested_window: "此指标月份位于来源请求窗口之外。",
  invalid_records_excluded: "无效记录已从结果中排除。",
  undated_records_excluded: "采集时排除了缺少可确认日期的记录。",
  no_materialized_metrics: "此月份没有可用的月度指标行。",
  collector_filtered_records: "采集阶段过滤了部分记录。",
  collection_records_excluded: "采集阶段按窗口和资源规则过滤了部分记录（例如 Issue 采集规则可能排除 PR）。",
  duplicate_records_removed: "重复记录已去除。",
  source_incomplete: "来源覆盖受限，请查看资源和身份说明。",
  resource_unavailable: "来源未提供该资源，无法进行完整性核验。",
  collection_incomplete: "来源仅返回部分数据，采集结果不完整。",
  pagination_drift_unknown: "分页可能跨时点变化，无法确认采集覆盖完整。",
  actor_identity_incomplete: "贡献者稳定身份信息不完整，可能影响贡献者去重。",
  required_input_unavailable: "评分所需输入不可用，无法完整计算该月结果。"
};

const coverageEvidenceReasonLabels = {
  stable_actor_id_unavailable: "稳定用户标识不可用。"
};

export function coverageResourceLabel(resource, pullRequestLabel = "PR") {
  if (resource === "pull_requests" && pullRequestLabel === "MR") {
    return "MR";
  }
  return Object.prototype.hasOwnProperty.call(coverageResourceLabels, resource)
    ? coverageResourceLabels[resource]
    : "相关资源";
}

export function resourceReuseReasonLabel(code) {
  const labels = {
    resource_not_complete: "旧资源未完整采集",
    current_access_denied: "当前凭据无访问权限",
    current_access_unverified: "当前访问权限尚未核验",
    repository_identity_mismatch: "仓库身份已变化",
    request_parameters_mismatch: "采集参数已变化",
    source_contract_missing: "旧运行缺少复用证明",
    source_run_unfinished: "旧运行尚未完成",
    page_resumed_not_reusable: "页级续传结果不能作为完整资源复用",
    source_run_missing: "旧运行已不可读取",
    source_evidence_invalid: "本地来源证据无法通过校验"
  };
  return Object.prototype.hasOwnProperty.call(labels, code) ? labels[code] : "旧资源不满足复用条件";
}

export function resourceProvenanceRows(provenance, pullRequestLabel = "PR") {
  if (provenance?.schema_version !== 1 || !provenance.resources ||
      typeof provenance.resources !== "object" || Array.isArray(provenance.resources)) return [];
  return Object.keys(coverageResourceLabels).map(key => {
    const entry = provenance.resources[key];
    const source = ["collected", "reused", "page_resumed"].includes(entry?.source) ? entry.source : "unknown";
    const detail = source === "reused"
      ? `复用原运行 ${entry.source_run_id}；原快照（UTC）${entry.source_snapshot_at}；本次复用（UTC）${entry.reused_at}`
      : source === "page_resumed"
        ? "分页观察时间可能不同，远端数据漂移未知；覆盖按部分处理。"
      : source === "collected"
        ? `本次采集${entry.reason_code ? "；" + resourceReuseReasonLabel(entry.reason_code) : ""}`
        : "来源未知";
    return { key, label: coverageResourceLabel(key, pullRequestLabel), source, detail };
  });
}

export function coverageEvidenceLabel(evidence, pullRequestLabel = "PR") {
  const code = typeof evidence === "string" ? evidence : evidence?.code;
  let label = Object.prototype.hasOwnProperty.call(coverageEvidenceLabels, code)
    ? coverageEvidenceLabels[code]
    : "存在未分类的覆盖说明。";
  if (typeof evidence !== "object" || evidence === null) {
    return label;
  }

  const reasonLabel = typeof evidence.reason === "string" &&
    Object.prototype.hasOwnProperty.call(coverageEvidenceReasonLabels, evidence.reason)
    ? coverageEvidenceReasonLabels[evidence.reason]
    : "";
  if (reasonLabel) {
    label = `${reasonLabel}${label}`;
  }

  const parts = [];
  if (typeof evidence.resource === "string" && evidence.resource) {
    parts.push(coverageResourceLabel(evidence.resource, pullRequestLabel));
  }
  if (Number.isFinite(evidence.count) && evidence.count >= 0) {
    parts.push(`数量 ${evidence.count}`);
  }
  return parts.length ? `${parts.join("，")}：${label}` : label;
}

export function coverageStageStatusLabel(status) {
  const labels = {
    complete: "完整",
    incomplete: "不完整",
    unavailable: "不可用",
    success: "成功",
    partial: "部分完成",
    failed: "失败",
    missing: "未提供",
    unknown: "未知",
    skipped: "已跳过",
    not_requested: "未请求",
    cancelled: "已取消",
    timeout: "超时"
  };
  return Object.prototype.hasOwnProperty.call(labels, status) ? labels[status] : "未知";
}

export function analysisItemStatusLabel(item) {
  if (item?.status === "partial_failure" || (item?.status === "success" &&
      ["raw_projection", "processed_projection", "metrics_projection", "mysql_monthly"].some((key) => item?.stages?.[key] === "failed"))) {
    return "部分完成";
  }
  return item?.status === "success" ? "分析完成" : "分析未完成";
}

export function monthlyProjectionSummary(stages) {
  const layers = [["raw_projection", "原始月度资料"], ["processed_projection", "处理后月度资料"], ["metrics_projection", "月度指标资料"]];
  if (!stages || typeof stages !== "object") return "";
  if (Object.hasOwn(stages, "mysql_monthly")) layers.push(["mysql_monthly", "MySQL 月度资料"]);
  if (!layers.some(([key]) => Object.hasOwn(stages, key))) return "";
  const labels = { success: "已生成", failed: "生成失败", skipped: "未生成（已跳过）" };
  return layers.map(([key, name]) => `${name}：${Object.hasOwn(labels, stages[key]) ? labels[stages[key]] : "状态未知"}`).join("；");
}

export function coverageWindowStatusLabel(status) {
  const labels = {
    full: "窗口完整",
    partial: "窗口部分覆盖",
    missing: "窗口缺少覆盖",
    unknown: "窗口完整性未知"
  };
  return Object.prototype.hasOwnProperty.call(labels, status) ? labels[status] : labels.unknown;
}

export function coverageResourceRows(resources, pullRequestLabel = "PR") {
  const entries = Array.isArray(resources)
    ? resources.map((value, index) => [String(value?.key || value?.name || value?.resource || index), value])
    : resources && typeof resources === "object" ? Object.entries(resources) : [];
  return entries.map(([key, value]) => {
    const stages = [
      ["collection", "采集", value?.collection],
      ["processing", "处理", value?.processing]
    ].filter(([, , stage]) => stage && typeof stage === "object");
    const detail = stages.map(([id, label, stage]) => {
      const fields = id === "collection"
        ? [["page_count", "页"], ["fetched", "获取"], ["written", "写入"], ["skipped", "跳过"]]
        : [["input_records", "输入"], ["written", "写入"], ["invalid", "无效"], ["duplicates", "重复"], ["filtered", "过滤"], ["skipped", "跳过"]];
      const counts = fields
        .filter(([field]) => stage[field] !== null && stage[field] !== undefined)
        .map(([field, fieldLabel]) => `${fieldLabel} ${stage[field]}`);
      return `${label} ${coverageStageStatusLabel(stage.status)}${counts.length ? "（" + counts.join("，") + "）" : ""}`;
    }).join("；") || "状态未知";
    return { key, label: coverageResourceLabel(key, pullRequestLabel), detail };
  });
}

const scoreExplanationReasons = {
  metrics_period_ambiguous: "该月有多条指标记录，无法唯一匹配。",
  embedded_model_unavailable: "原始健康度结果缺少可恢复的内嵌模型参数。",
  metrics_missing: "该月没有对应的指标记录。",
  metrics_invalid: "该月指标记录无效，无法按内嵌参数重算。",
  metrics_period_mismatch: "指标记录月份与健康度成果月份不一致。",
  stored_components_mismatch: "保存的分项分数与模型重算结果不一致。",
  stored_score_mismatch: "保存的总分与模型重算结果不一致。"
};

export function scoreExplanationMessage(value) {
  if (typeof value !== "string" || !value.trim()) {
    return "该月无法按保存的指标和模型参数重建评分解释。";
  }
  if (Object.prototype.hasOwnProperty.call(scoreExplanationReasons, value)) {
    return scoreExplanationReasons[value];
  }
  return /^[a-z][a-z0-9_]*$/.test(value)
    ? "该月无法按保存的指标和模型参数重建评分解释。"
    : value;
}

export function isOptionalHealthNotFound(error) {
  return error?.status === 404;
}

function isMonthInRange(period, startPeriod, endPeriod) {
  return typeof period === "string" && /^\d{4}-(0[1-9]|1[0-2])$/.test(period) &&
    (!startPeriod || period >= startPeriod) && (!endPeriod || period <= endPeriod);
}

function hasUniquePeriods(periods, { startPeriod = "", endPeriod = "" } = {}) {
  if (!Array.isArray(periods)) {
    return false;
  }
  const seen = new Set();
  for (const item of periods) {
    if (!isMonthInRange(item?.period, startPeriod, endPeriod) || seen.has(item.period)) {
      return false;
    }
    seen.add(item.period);
  }
  return true;
}

export function isHealthDocumentFor(document, {
  repo,
  runId,
  repositoryId = "",
  repositoryIdentity = null,
  modelId,
  startPeriod = "",
  endPeriod = ""
} = {}) {
  return Boolean(
    document && typeof document === "object" && !Array.isArray(document) &&
    matchesRepositoryId(document, repositoryId, repositoryIdentity) &&
    document.repo === repo && document.source_run_id === runId &&
    document.model?.name === modelId &&
    hasUniquePeriods(document.periods, { startPeriod, endPeriod })
  );
}

export function isHealthExplanationFor(explanation, {
  repo,
  runId,
  repositoryId = "",
  repositoryIdentity = null,
  modelId,
  startPeriod = "",
  endPeriod = "",
  healthPeriods
} = {}) {
  if (!explanation || typeof explanation !== "object" || Array.isArray(explanation) ||
      explanation.version !== (repositoryId ? 2 : 1) || explanation.repo !== repo ||
      !matchesRepositoryId(explanation, repositoryId, repositoryIdentity) ||
      explanation.source_run_id !== runId || explanation.model_id !== modelId ||
      explanation.configuration_source !== "embedded" ||
      !hasUniquePeriods(explanation.periods, { startPeriod, endPeriod })) {
    return false;
  }
  if (!Array.isArray(healthPeriods)) {
    return true;
  }
  const expectedPeriods = new Set(healthPeriods.map((item) => item?.period));
  return explanation.periods.length === expectedPeriods.size &&
    explanation.periods.every((item) => expectedPeriods.has(item.period));
}

export function isMetricsDocumentFor(metrics, {
  repo,
  runId,
  repositoryId = "",
  repositoryIdentity = null,
  startPeriod = "",
  endPeriod = ""
} = {}) {
  if (!metrics || typeof metrics !== "object" || Array.isArray(metrics) ||
      !matchesRepositoryId(metrics, repositoryId, repositoryIdentity) ||
      metrics.repo !== repo || metrics.source_run_id !== runId ||
      !Array.isArray(metrics.items)) {
    return false;
  }
  const seen = new Set();
  for (const item of metrics.items) {
    if (item?.repo !== repo || item?.source_run_id !== runId ||
        (repositoryId && (item?.schema_version !== 2 || item?.repository_id !== repositoryId)) ||
        !isMonthInRange(item.period, startPeriod, endPeriod) || seen.has(item.period)) {
      return false;
    }
    seen.add(item.period);
  }
  return true;
}

export function isCoverageDocumentFor(coverage, {
  repo,
  runId,
  repositoryId = "",
  repositoryIdentity = null,
  startPeriod = "",
  endPeriod = ""
} = {}) {
  if (!coverage || typeof coverage !== "object" || Array.isArray(coverage) ||
      (repositoryId
        ? coverage.version !== 2 || !matchesRepositoryId(coverage, repositoryId, repositoryIdentity)
        : coverage.version !== 1 || !matchesRepositoryId(coverage, "")) ||
      coverage.repo !== repo ||
      coverage.source_run_id !== runId ||
      !["full", "partial", "missing", "unknown"].includes(coverage.status) ||
      !Array.isArray(coverage.periods)) {
    return false;
  }
  if (coverage.requested_window !== null &&
      (!coverage.requested_window || typeof coverage.requested_window !== "object" ||
       typeof coverage.requested_window.start !== "string" ||
       typeof coverage.requested_window.end_exclusive !== "string")) {
    return false;
  }
  const seen = new Set();
  for (const item of coverage.periods) {
    if (!isMonthInRange(item?.period, startPeriod, endPeriod) || seen.has(item.period) ||
        !["full", "partial", "missing", "unknown"].includes(item.window_status) ||
        !["full", "partial", "missing", "unknown"].includes(item.status) ||
        typeof item.has_metrics !== "boolean" || !Array.isArray(item.reasons) ||
        item.reasons.some((reason) => typeof reason !== "string")) {
      return false;
    }
    seen.add(item.period);
  }
  return true;
}

function matchesRepositoryId(document, repositoryId, repositoryIdentity = null) {
  if (repositoryId) {
    return document?.schema_version === 2 && (repositoryIdentity
      ? sameRepositoryIdentity(document?.repository_identity, repositoryIdentity)
      : document?.repository_identity?.repository_id === repositoryId);
  }
  return document?.schema_version !== 2;
}

export function createRunSelectionController({
  getSelectedKey,
  setSelectedKey,
  resetDetails
}) {
  let requestSerial = 0;
  let listRequestSerial = 0;
  let detailsKey = "";

  function invalidate() {
    requestSerial += 1;
    detailsKey = "";
    resetDetails();
  }

  function failList(applyError) {
    invalidate();
    applyError();
  }

  function select(key, { force = false } = {}) {
    const nextKey = String(key || "");
    const changed = nextKey !== getSelectedKey();
    if (!changed && !force) {
      return { key: nextKey, changed: false, reset: false };
    }
    setSelectedKey(nextKey);
    invalidate();
    return { key: nextKey, changed, reset: true };
  }

  function reconcile(runs, {
    preferredKey = "",
    loadSelection = true,
    deferSelectionLoad = false
  } = {}) {
    const items = Array.isArray(runs) ? runs : [];
    const currentKey = getSelectedKey();
    const candidateKey = preferredKey || currentKey;
    const nextKey = items.some((run) => runIdentity(run) === candidateKey)
      ? candidateKey
      : items.length ? runIdentity(items[0]) : "";
    const hadCurrentDetails = Boolean(nextKey && detailsKey === nextKey);
    const selection = select(nextKey, { force: !nextKey });
    return {
      ...selection,
      hadCurrentDetails,
      shouldLoad: Boolean(nextKey) && !deferSelectionLoad && (
        selection.changed || loadSelection || !hadCurrentDetails
      )
    };
  }

  async function load(key, operation, apply) {
    const requestKey = String(key || "");
    if (!requestKey || requestKey !== getSelectedKey()) {
      return { status: "stale" };
    }
    const requestId = ++requestSerial;
    detailsKey = requestKey;
    let value;
    try {
      value = await operation();
    } catch (error) {
      if (requestId !== requestSerial || requestKey !== getSelectedKey()) {
        return { status: "stale" };
      }
      return { status: "error", error };
    }
    if (requestId !== requestSerial || requestKey !== getSelectedKey()) {
      return { status: "stale" };
    }
    try {
      apply(value);
    } catch (error) {
      return { status: "error", error };
    }
    return { status: "success", value };
  }

  return {
    beginListRequest() {
      return ++listRequestSerial;
    },
    failList,
    hasCurrentDetails(key) {
      return Boolean(key && detailsKey === key);
    },
    invalidate,
    invalidateListRequests() {
      return ++listRequestSerial;
    },
    isCurrentListRequest(requestId) {
      return requestId === listRequestSerial;
    },
    isCurrentListResult(result) {
      return result?.status === "success" && result.requestId === listRequestSerial;
    },
    load,
    reconcile,
    select
  };
}

export async function reconcileWorkspaceRefresh({
  loadRuns,
  loadWorkspace,
  isCurrent = () => true,
  onSuccess,
  onFailure
}) {
  async function read(load, source) {
    try {
      return await load();
    } catch (error) {
      return { status: "error", source, error, message: error?.message };
    }
  }

  const [runsResult, workspaceResult] = await Promise.all([
    read(loadRuns, "runs"),
    read(loadWorkspace, "workspace")
  ]);
  const results = [runsResult, workspaceResult];
  const current = () => isCurrent() && results.every((result) =>
    typeof result?.isCurrent !== "function" || result.isCurrent()
  );

  if (!current() || results.some((result) =>
    result?.status === "stale" || result?.status === "cancelled"
  )) {
    return { status: "stale", runs: runsResult, workspace: workspaceResult };
  }

  const errors = results.flatMap((result, index) => {
    if (result?.status === "success") {
      return [];
    }
    const source = index === 0 ? "runs" : "workspace";
    return [{
      source,
      message: result?.message || result?.error?.message || "未能确认读取成功。"
    }];
  });
  if (errors.length) {
    const outcome = { status: "error", errors, runs: runsResult, workspace: workspaceResult };
    onFailure?.(errors, outcome);
    return outcome;
  }

  const outcome = { status: "success", runs: runsResult, workspace: workspaceResult };
  onSuccess?.(outcome);
  return outcome;
}

export function workspaceActionGate(workspaceState, {
  loading = false,
  error = "",
  previewCanImport = false,
  workspaceSelectionPending = false
} = {}) {
  let gate;
  if (loading || !workspaceState || error) {
    const message = error
      ? `工作区状态读取失败：${error} 请重新读取后再确认。`
      : "请先读取最新工作区状态，再确认导入或切换。";
    gate = { allowed: false, kind: "unavailable", title: "需要先读取工作区状态", message };
  } else {
    const { queued, running } = workspaceState.jobs || {};
    const countsAreValid = Number.isSafeInteger(queued) && queued >= 0 &&
      Number.isSafeInteger(running) && running >= 0;
    if (countsAreValid && (queued > 0 || running > 0)) {
      gate = {
        allowed: false,
        kind: "active-jobs",
        title: "当前有任务尚未结束",
        message: `等待 ${queued} 个、运行 ${running} 个。任务结束后刷新状态再确认。`
      };
    } else if (workspaceState.jobs?.can_import === true) {
      gate = { allowed: true, kind: "ready", title: "", message: "" };
    } else {
      gate = {
        allowed: false,
        kind: "blocked",
        title: "当前无法确认工作区操作条件",
        message: "当前暂不允许导入或切换。请刷新工作区状态，并按现有恢复指引核对后重试。"
      };
    }
  }

  return {
    ...gate,
    canConfirmImport: gate.allowed && previewCanImport === true,
    canActivateWorkspace: gate.allowed && workspaceSelectionPending === true
  };
}

export function workspaceStatusRefreshEffect(gate, recovery = "") {
  if (recovery === "reconcile") {
    return { clearRecovery: false, error: null };
  }
  if (gate?.allowed) {
    return { clearRecovery: true, error: "" };
  }
  return {
    clearRecovery: false,
    error: gate?.message || "工作区状态暂不可用，请重新读取后再确认。"
  };
}

export function formatRunDateTime(runId) {
  const value = String(runId || "");
  const match = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})\d{0,6}Z$/.exec(value);
  return match
    ? `${match[1]}-${match[2]}-${match[3]} ${match[4]}:${match[5]}:${match[6]} UTC`
    : value || "运行时间未知";
}

export function formatRunPeriodRange(run) {
  const startMonth = /^(\d{4}-\d{2})/.exec(String(run?.period_start || ""))?.[1];
  const endDate = new Date(run?.period_end || "");
  if (!startMonth || Number.isNaN(endDate.getTime())) {
    return run?.period_count === 0 ? "暂无月份记录" : "时间范围未知";
  }
  endDate.setTime(endDate.getTime() - 1);
  return `${startMonth} 至 ${endDate.toISOString().slice(0, 7)}`;
}

export function runDisplayLabel(run) {
  const monthCount = Number.isInteger(run?.period_count)
    ? `${run.period_count}个月`
    : "月份未知";
  const runId = String(run?.source_run_id || "");
  const shortId = runId.length > 8 ? `…${runId.slice(-8)}` : runId || "运行 ID 未知";
  const identity = run?.schema_version === 2 ? run.repository_identity : null;
  const repositoryLabel = isV2RepositoryIdentity(identity)
    ? `${platformLabel(identity.platform)} · ${identity.instance_url}${identity.path ? "/" + identity.path : ""}`
    : run?.repo || "未知仓库";
  return `${repositoryLabel} · ${formatRunPeriodRange(run)} · ${monthCount} · ${shortId}`;
}

function platformLabel(platform) {
  return { github: "GitHub", gitee: "Gitee", gitlab: "GitLab" }[platform] || "代码托管平台";
}
