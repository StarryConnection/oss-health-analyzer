import { coverageEvidenceLabel } from "./workspace.js";

const UNKNOWN = "unknown";
const PRODUCT_NAME = "Project Health Studio";

const JOB_STATUSES = Object.freeze([
  "queued", "running", "success", "partial_failure", "failed", "interrupted", "cancelled"
]);
const JOB_STAGES = Object.freeze([
  "queued", "starting", "collection", "pipeline", "complete", "cancelled", "interrupted", "failed"
]);
const ACTIONS = Object.freeze([
  "preflight", "create_job", "list_jobs", "show_job", "retry_job", "cancel_job",
  "workspace_status", "preview_curated_import", "commit_curated_import"
]);
const DIRECTORY_KEYS = Object.freeze(["job_state", "raw", "processed", "curated", "reports"]);
const RESOURCE_KEYS = Object.freeze(["commits", "issues", "pull_requests", "contributors", "releases"]);
const WINDOW_STATUSES = Object.freeze(["full", "partial", "missing", "unknown"]);
const COVERAGE_STATUSES = Object.freeze(["full", "partial", "missing", "unknown"]);
const ERROR_CATEGORIES = Object.freeze([
  "validation", "cancelled", "not_found", "state_conflict", "storage", "workspace",
  "size_limit", "processing", "configuration", "collection", "remote_api", "timeout",
  "network", "permission", "busy", "internal", "unknown"
]);

const ERROR_TYPE_CATEGORIES = Object.freeze({
  AnalysisRequestError: "validation",
  AnalysisCancelled: "cancelled",
  JobNotFoundError: "not_found",
  JobStateError: "state_conflict",
  JobStoreError: "storage",
  RunnerBusyError: "busy",
  CuratedImportError: "workspace",
  _OversizedCuratedFile: "size_limit",
  ProcessingError: "processing",
  RecordInvalid: "validation",
  BatchConfigError: "configuration",
  BatchCollectionError: "collection",
  PartialCollectionError: "collection",
  GitHubApiError: "remote_api",
  PlatformApiError: "remote_api",
  PlatformCollectionCancelled: "cancelled",
  TimeoutError: "timeout",
  ConnectionError: "network",
  PermissionError: "permission",
  FileNotFoundError: "storage",
  OSError: "storage",
  ValueError: "validation",
  TypeError: "validation",
  RuntimeError: "internal"
});

const ERROR_LABELS = Object.freeze({
  validation: "输入或记录校验",
  cancelled: "任务取消",
  not_found: "对象不存在",
  state_conflict: "状态冲突",
  storage: "本地存储",
  workspace: "工作区导入",
  size_limit: "大小限制",
  processing: "数据处理",
  configuration: "配置",
  collection: "采集",
  remote_api: "远端 API",
  timeout: "超时",
  network: "网络连接",
  permission: "权限",
  busy: "任务繁忙",
  internal: "内部错误",
  unknown: "未分类错误"
});

const STATUS_LABELS = Object.freeze({
  queued: "已排队",
  running: "运行中",
  success: "已完成",
  partial_failure: "部分失败",
  failed: "失败",
  interrupted: "已中断",
  cancelled: "已取消",
  unknown: "未知"
});
const STAGE_LABELS = Object.freeze({
  queued: "等待执行",
  starting: "准备运行",
  collection: "采集活动数据",
  pipeline: "处理与计算指标",
  complete: "处理完成",
  cancelled: "已取消",
  interrupted: "意外中断",
  failed: "执行失败",
  unknown: "未知阶段"
});
const ACTION_LABELS = Object.freeze({
  preflight: "采集预检",
  create_job: "创建任务",
  list_jobs: "列出任务",
  show_job: "查看任务",
  retry_job: "重试任务",
  cancel_job: "取消任务",
  workspace_status: "工作区状态",
  preview_curated_import: "预览成果导入",
  commit_curated_import: "确认成果导入"
});
const RESOURCE_LABELS = Object.freeze({
  commits: "提交",
  issues: "Issue",
  pull_requests: "Pull Request",
  contributors: "Contributor",
  releases: "Release"
});
const COVERAGE_LABELS = Object.freeze({
  full: "完整",
  partial: "部分",
  missing: "缺少覆盖",
  unknown: "未知"
});

function objectValue(value) {
  return value && typeof value === "object" && !Array.isArray(value) ? value : null;
}

function known(value, choices) {
  return typeof value === "string" && choices.includes(value) ? value : UNKNOWN;
}

function booleanOrUnknown(value) {
  return typeof value === "boolean" ? value : UNKNOWN;
}

function countOrUnknown(value) {
  return Number.isSafeInteger(value) && value >= 0 ? value : UNKNOWN;
}

function safeText(value, pattern, maxLength = 128) {
  return typeof value === "string" && value.length <= maxLength && pattern.test(value)
    ? value
    : UNKNOWN;
}

function safeTimestamp(value) {
  if (typeof value !== "string" || value.length > 40 ||
      !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$/.test(value) ||
      !Number.isFinite(Date.parse(value))) {
    return UNKNOWN;
  }
  return value;
}

function safeMonth(value) {
  return typeof value === "string" && /^\d{4}-(0[1-9]|1[0-2])$/.test(value)
    ? value
    : UNKNOWN;
}

function buildIdentity(capabilities) {
  const identity = objectValue(capabilities?.build_identity) || {};
  return {
    source_commit: safeText(identity.source_commit, /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/i, 64),
    source_dirty: booleanOrUnknown(identity.source_dirty),
    build_id: safeText(identity.build_id, /^[A-Za-z0-9._-]{1,80}$/),
    artifact_sha256: safeText(identity.artifact_sha256, /^[a-f0-9]{64}$/i, 64),
    metadata_valid: booleanOrUnknown(identity.metadata_valid)
  };
}

function backendCapabilities(input) {
  const capabilities = objectValue(input) || {};
  const directories = objectValue(capabilities.directories) || {};
  const limits = objectValue(capabilities.limits) || {};
  const actions = Array.isArray(capabilities.actions)
    ? [...new Set(capabilities.actions.filter((action) => ACTIONS.includes(action)))].sort()
    : UNKNOWN;
  return {
    control_enabled: booleanOrUnknown(capabilities.control_enabled),
    credential_configured: booleanOrUnknown(capabilities.credential_configured),
    network_checked: booleanOrUnknown(capabilities.network_checked),
    runner_active: booleanOrUnknown(capabilities.runner_active),
    execution: capabilities.execution === "serial" ? "serial" : UNKNOWN,
    actions,
    limits: {
      repository_count: countOrUnknown(limits.repository_count),
      per_page: countOrUnknown(limits.per_page),
      max_pages: countOrUnknown(limits.max_pages)
    },
    directories: Object.fromEntries(DIRECTORY_KEYS.map((key) => [key, booleanOrUnknown(directories[key])]))
  };
}

function workspaceSummary(input) {
  const value = objectValue(input);
  if (!value) {
    return UNKNOWN;
  }
  const workspace = objectValue(value.workspace) || {};
  const query = objectValue(value.query) || {};
  const runs = objectValue(value.runs) || {};
  const imported = objectValue(value.import) || {};
  const jobs = objectValue(value.jobs) || {};
  return {
    root_kind: workspace.root_kind === "local" ? "local" : UNKNOWN,
    backend: query.backend === "files" || query.backend === "mysql" ? query.backend : UNKNOWN,
    imports_visible: booleanOrUnknown(query.imports_visible),
    runs_state: runs.state === "available" || runs.state === "empty" ? runs.state : UNKNOWN,
    run_count: countOrUnknown(runs.count),
    monthly_rows: countOrUnknown(runs.monthly_rows),
    start_month: safeMonth(runs.start_month),
    end_month: safeMonth(runs.end_month),
    import_provenance: ["known", "not_recorded", "unavailable"].includes(imported.provenance)
      ? imported.provenance
      : UNKNOWN,
    imported_run_count: countOrUnknown(imported.imported_run_count),
    jobs: {
      queued: countOrUnknown(jobs.queued),
      running: countOrUnknown(jobs.running),
      runner_worker_active: booleanOrUnknown(jobs.runner_worker_active),
      can_import: booleanOrUnknown(jobs.can_import)
    }
  };
}

function emptyCounts(keys) {
  return Object.fromEntries([...keys, UNKNOWN].map((key) => [key, 0]));
}

function countErrors(job, categories) {
  const type = objectValue(job?.error)?.type;
  if (type != null) {
    const category = Object.hasOwn(ERROR_TYPE_CATEGORIES, type) ? ERROR_TYPE_CATEGORIES[type] : UNKNOWN;
    categories[category] += 1;
  }
  const result = objectValue(job?.result);
  const results = Array.isArray(result?.items) ? result.items : [];
  for (const item of results) {
    if (!Array.isArray(item?.errors)) continue;
    for (const error of item.errors) {
      const errorType = objectValue(error)?.type;
      const category = Object.hasOwn(ERROR_TYPE_CATEGORIES, errorType) ? ERROR_TYPE_CATEGORIES[errorType] : UNKNOWN;
      categories[category] += 1;
    }
  }
}

function taskSummary(input) {
  const rawItems = Array.isArray(input) ? input : objectValue(input)?.items;
  if (!Array.isArray(rawItems)) {
    return UNKNOWN;
  }
  const statuses = emptyCounts(JOB_STATUSES);
  const stages = emptyCounts(JOB_STAGES);
  const errors = emptyCounts(ERROR_CATEGORIES.filter((category) => category !== UNKNOWN));
  for (const job of rawItems) {
    const record = objectValue(job) || {};
    statuses[known(record.status, JOB_STATUSES)] += 1;
    stages[known(record.current_stage, JOB_STAGES)] += 1;
    countErrors(record, errors);
  }
  return {
    listed_count: rawItems.length,
    status_counts: statuses,
    stage_counts: stages,
    error_category_counts: errors
  };
}

function coverageResourceSummary(input) {
  const source = objectValue(input);
  if (!source) return UNKNOWN;
  return Object.fromEntries(RESOURCE_KEYS.map((key) => {
    const resource = objectValue(source[key]);
    const collection = objectValue(resource?.collection);
    const processing = objectValue(resource?.processing);
    return [key, {
      status: known(resource?.status, ["full", "partial", "unknown"]),
      collection_status: known(collection?.status, ["complete", "incomplete", "unavailable"]),
      invalid_count: countOrUnknown(processing?.invalid)
    }];
  }));
}

function coverageSummary(input) {
  const value = objectValue(input);
  if (!value) return UNKNOWN;
  const requested = objectValue(value.requested_window) || {};
  const periods = Array.isArray(value.periods)
    ? value.periods.filter((item) => objectValue(item)).map((item) => ({
      period: safeMonth(item.period),
      status: known(item.status, COVERAGE_STATUSES),
      window_status: known(item.window_status, WINDOW_STATUSES),
      has_metrics: booleanOrUnknown(item.has_metrics),
      reasons: Array.isArray(item.reasons)
        ? [...new Set(item.reasons.map((reason) => coverageEvidenceLabel(reason)))].slice(0, 20)
        : UNKNOWN
    }))
    : UNKNOWN;
  const limitations = Array.isArray(value.limitations)
    ? value.limitations.slice(0, 100).map((limitation) => coverageEvidenceLabel({
      code: limitation?.code,
      reason: limitation?.reason,
      resource: RESOURCE_KEYS.includes(limitation?.resource) ? limitation.resource : undefined,
      count: countOrUnknown(limitation?.count) === UNKNOWN ? undefined : limitation.count
    }))
    : UNKNOWN;
  return {
    status: known(value.status, COVERAGE_STATUSES),
    requested_window: {
      start: safeTimestamp(requested.start),
      end_exclusive: safeTimestamp(requested.end_exclusive)
    },
    period_count: periods === UNKNOWN ? UNKNOWN : periods.length,
    periods,
    resources: coverageResourceSummary(value.resources),
    limitations_state: limitations === UNKNOWN ? UNKNOWN : "known",
    limitations
  };
}

function deepFreeze(value) {
  if (value && typeof value === "object" && !Object.isFrozen(value)) {
    Object.freeze(value);
    for (const child of Object.values(value)) deepFreeze(child);
  }
  return value;
}

/** Build a frozen, allowlisted snapshot. All absent evidence is represented as "unknown". */
export function createDiagnosticSnapshot({
  capabilities,
  workspace,
  jobs,
  coverage,
  generatedAt = new Date().toISOString()
} = {}) {
  const capabilityInput = objectValue(capabilities) || {};
  const snapshot = {
    schema_version: 1,
    generated_at: safeTimestamp(generatedAt),
    product: {
      name: PRODUCT_NAME,
      version: safeText(capabilityInput.app_version, /^[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}$/),
      build: buildIdentity(capabilityInput)
    },
    backend: backendCapabilities(capabilityInput),
    workspace: workspaceSummary(workspace),
    tasks: taskSummary(jobs),
    coverage: coverageSummary(coverage)
  };
  return deepFreeze(snapshot);
}

function escapeHtml(value) {
  return String(value ?? "未知")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function display(value) {
  if (value === UNKNOWN || value == null) return "未知";
  if (value === true) return "是";
  if (value === false) return "否";
  return String(value);
}

function mappedLabel(labels, key) {
  return typeof key === "string" && Object.hasOwn(labels, key) ? labels[key] : "未知";
}

function rows(entries) {
  return entries.map(([label, value]) => `<tr><th scope="row">${escapeHtml(label)}</th><td>${escapeHtml(display(value))}</td></tr>`).join("");
}

function countRows(counts, labels) {
  if (!counts || typeof counts !== "object" || Array.isArray(counts)) {
    return `<tr><th scope="row">状态</th><td>未知</td></tr>`;
  }
  return Object.entries(labels).map(([key, label]) =>
    `<tr><th scope="row">${escapeHtml(label)}</th><td>${escapeHtml(display(counts[key]))}</td></tr>`
  ).join("");
}

function periodRows(coverage) {
  if (!Array.isArray(coverage?.periods)) return `<tr><td colspan="5">月份覆盖未知</td></tr>`;
  if (!coverage.periods.length) return `<tr><td colspan="5">无月份覆盖记录</td></tr>`;
  return coverage.periods.map((period) => {
    const reasons = Array.isArray(period?.reasons)
      ? period.reasons.map(display).join("；") || "无"
      : "未知";
    return `<tr><td>${escapeHtml(display(period?.period))}</td><td>${escapeHtml(mappedLabel(COVERAGE_LABELS, period?.status))}</td><td>${escapeHtml(mappedLabel(COVERAGE_LABELS, period?.window_status))}</td><td>${escapeHtml(display(period?.has_metrics))}</td><td>${escapeHtml(reasons)}</td></tr>`;
  }).join("");
}

function limitationItems(coverage) {
  if (!Array.isArray(coverage?.limitations)) return "<li>限制信息未知</li>";
  if (!coverage.limitations.length) return "<li>未报告限制</li>";
  return coverage.limitations.map((limitation) => `<li>${escapeHtml(limitation)}</li>`).join("");
}

/** Render only snapshot fields; dynamic text is HTML-escaped, and the document has no scripts or remote resources. */
export function renderDiagnosticHtml(snapshot) {
  const product = objectValue(snapshot?.product) || {};
  const build = objectValue(product.build) || {};
  const backend = objectValue(snapshot?.backend) || {};
  const workspace = objectValue(snapshot?.workspace);
  const tasks = objectValue(snapshot?.tasks);
  const coverage = objectValue(snapshot?.coverage);
  const directories = objectValue(backend.directories) || {};
  const limits = objectValue(backend.limits) || {};
  const workspaceJobs = objectValue(workspace?.jobs) || {};
  const actions = Array.isArray(backend.actions)
    ? backend.actions.map((action) => Object.hasOwn(ACTION_LABELS, action) ? ACTION_LABELS[action] : "未知操作").join("、")
    : "未知";
  const resourceRows = coverage?.resources && typeof coverage.resources === "object" && !Array.isArray(coverage.resources)
    ? RESOURCE_KEYS.map((key) => {
      const resource = coverage.resources[key] || {};
      return `<tr><th scope="row">${escapeHtml(RESOURCE_LABELS[key])}</th><td>${escapeHtml(mappedLabel(COVERAGE_LABELS, resource.status))}</td><td>${escapeHtml(display(resource.collection_status))}</td><td>${escapeHtml(display(resource.invalid_count))}</td></tr>`;
    }).join("")
    : `<tr><td colspan="4">资源覆盖未知</td></tr>`;
  return `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src 'none';">
<title>脱敏诊断报告</title>
<style>body{font:15px/1.55 system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#182230}h1{font-size:1.7rem}h2{margin-top:1.8rem;border-bottom:1px solid #ccd5df;padding-bottom:.3rem}table{border-collapse:collapse;width:100%;margin:.5rem 0 1rem}th,td{border:1px solid #d7dee7;padding:.45rem .6rem;text-align:left;overflow-wrap:anywhere}th{background:#f3f6f9;width:34%}.note{color:#526173}ul{padding-left:1.4rem}</style>
</head>
<body>
<h1>脱敏诊断报告</h1>
<p class="note">本地生成；不包含令牌、会话、路径、远端仓库身份或原始事件。报告不执行网络探测。</p>
<table><tbody>${rows([
    ["生成时间", snapshot?.generated_at], ["产品", product.name], ["版本", product.version],
    ["构建提交", build.source_commit], ["构建标识", build.build_id], ["构建内容摘要", build.artifact_sha256],
    ["源码是否有改动", build.source_dirty], ["构建元数据有效", build.metadata_valid]
  ])}</tbody></table>
<h2>后端能力与目录状态</h2>
<table><tbody>${rows([
    ["控制功能", backend.control_enabled], ["已配置凭据", backend.credential_configured],
    ["能力检查是否探测网络", backend.network_checked], ["任务执行器运行中", backend.runner_active],
    ["执行模式", backend.execution], ["可用操作", actions],
    ["仓库数量限制", limits.repository_count], ["每页条目限制", limits.per_page], ["每资源页数限制", limits.max_pages],
    ...DIRECTORY_KEYS.map((key) => [`目录可用：${key}`, directories[key]])
  ])}</tbody></table>
<h2>工作区摘要</h2>
${workspace ? `<table><tbody>${rows([
    ["工作区类型", workspace.root_kind], ["数据后端", workspace.backend], ["导入可见", workspace.imports_visible],
    ["成果状态", workspace.runs_state], ["运行数", workspace.run_count], ["月度行数", workspace.monthly_rows],
    ["起始月份", workspace.start_month], ["结束月份", workspace.end_month],
    ["导入来源状态", workspace.import_provenance], ["导入运行数", workspace.imported_run_count],
    ["排队任务数", workspaceJobs.queued], ["运行任务数", workspaceJobs.running],
    ["任务执行器工作线程活动", workspaceJobs.runner_worker_active], ["当前可导入", workspaceJobs.can_import]
  ])}</tbody></table>` : "<p>工作区信息未知</p>"}
<h2>任务状态与错误分类</h2>
${tasks ? `<p>返回的任务条目数：${escapeHtml(display(tasks.listed_count))}</p>
<table><thead><tr><th>任务状态</th><th>数量</th></tr></thead><tbody>${countRows(tasks.status_counts, Object.fromEntries(JOB_STATUSES.map((key) => [key, STATUS_LABELS[key]]).concat([[UNKNOWN, STATUS_LABELS.unknown]])))}</tbody></table>
<table><thead><tr><th>当前阶段</th><th>数量</th></tr></thead><tbody>${countRows(tasks.stage_counts, Object.fromEntries(JOB_STAGES.map((key) => [key, STAGE_LABELS[key]]).concat([[UNKNOWN, STAGE_LABELS.unknown]])))}</tbody></table>
<table><thead><tr><th>错误类别</th><th>数量</th></tr></thead><tbody>${countRows(tasks.error_category_counts, Object.fromEntries(ERROR_CATEGORIES.map((key) => [key, ERROR_LABELS[key]])))}</tbody></table>` : "<p>任务状态未知</p>"}
<h2>成果覆盖</h2>
${coverage ? `<table><tbody>${rows([
    ["总体状态", mappedLabel(COVERAGE_LABELS, coverage.status)],
    ["请求窗口开始", coverage.requested_window?.start], ["请求窗口结束（不含）", coverage.requested_window?.end_exclusive],
    ["覆盖月份数", coverage.period_count], ["限制信息状态", coverage.limitations_state]
  ])}</tbody></table>
<table><thead><tr><th>月份</th><th>月份结果</th><th>窗口</th><th>有指标行</th><th>月份原因</th></tr></thead><tbody>${periodRows(coverage)}</tbody></table>
<table><thead><tr><th>资源</th><th>覆盖</th><th>采集</th><th>无效记录数</th></tr></thead><tbody>${resourceRows}</tbody></table>
<h3>覆盖限制</h3><ul>${limitationItems(coverage)}</ul>` : "<p>当前成果覆盖未知</p>"}
</body>
</html>`;
}

/** Build the one immutable payload that preview and save should both consume. */
export function generateDiagnosticReport(input = {}) {
  const snapshot = createDiagnosticSnapshot(input);
  return Object.freeze({
    snapshot,
    html: renderDiagnosticHtml(snapshot),
    filename: "project-health-diagnostics.html"
  });
}
