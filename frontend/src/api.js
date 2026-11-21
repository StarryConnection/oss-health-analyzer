const API_BASE_URL = String(import.meta.env?.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");
const REQUEST_TIMEOUT_MS = 10000;
const HIVE_QUERY_TIMEOUT_MS = 20000;
const CURATED_OPERATION_TIMEOUT_MS = 60000;
const CONTROL_SESSION_META = "project-health-session";
const CONTROL_SESSION_HEADER = "X-Project-Health-Session";

export class ApiError extends Error {
  constructor(message, status = 0, code = "") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function requestJson(
  path,
  { timeoutMs = REQUEST_TIMEOUT_MS, method = "GET", headers = {}, body, signal, cache, responseType = "json" } = {}
) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
  const abortFromCaller = () => controller.abort();
  signal?.addEventListener("abort", abortFromCaller, { once: true });
  let response;
  try {
    if (signal?.aborted) {
      throw new ApiError("本地读取已取消。", 0, "request_cancelled");
    }
    response = await fetch(API_BASE_URL + path, {
      method,
      ...(cache ? { cache } : {}),
      headers: {
        Accept: "application/json",
        ...headers
      },
      body,
      signal: controller.signal
    });

    let payload = null;
    try {
      payload = response.ok && responseType === "blob" ? await response.blob() : await response.json();
    } catch (error) {
      if (error?.name === "AbortError") {
        throw error;
      }
      if (!response.ok) {
        throw new ApiError("本地 API 返回了无法解析的错误。", response.status);
      }
      throw new ApiError("本地 API 返回了无法解析的数据。", response.status);
    }

    if (!response.ok) {
      const detail = payload?.detail;
      const message =
        typeof detail === "string"
          ? detail
          : typeof detail?.message === "string"
            ? detail.message
            : "本地 API 请求失败（HTTP " + response.status + "）。";
      const code = typeof detail?.code === "string" ? detail.code : "";
      throw new ApiError(message, response.status, code);
    }

    if (signal?.aborted) {
      throw new ApiError("本地读取已取消。", 0, "request_cancelled");
    }
    return payload;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    if (error?.name === "AbortError") {
      if (signal?.aborted) {
        throw new ApiError("本地读取已取消。", 0, "request_cancelled");
      }
      throw new ApiError("本地 API 请求超时，请确认 FastAPI 已启动（默认端口 8000）。", 0);
    }
    throw new ApiError("无法连接本地 API，请确认 FastAPI 已启动。", 0);
  } finally {
    clearTimeout(timeoutId);
    signal?.removeEventListener("abort", abortFromCaller);
  }
}

function projectPath(repo, runId, resource) {
  const parts = String(repo).split("/");
  if (parts.length !== 2) {
    throw new ApiError("运行结果中的仓库标识无效。", 0);
  }
  return (
    "/projects/" +
    encodeURIComponent(parts[0]) +
    "/" +
    encodeURIComponent(parts[1]) +
    "/runs/" +
    encodeURIComponent(runId) +
    "/" +
    resource
  );
}

function withPeriodQuery(path, startPeriod, endPeriod) {
  const params = new URLSearchParams();
  if (startPeriod) {
    params.set("start_period", startPeriod);
  }
  if (endPeriod) {
    params.set("end_period", endPeriod);
  }
  const query = params.toString();
  return query ? path + "?" + query : path;
}

export function fetchRuns({ signal } = {}) {
  return requestJson("/runs", { signal });
}

export function fetchSummary(repo, runId, { signal } = {}) {
  return requestJson(projectPath(repo, runId, "summary"), { signal });
}

export function fetchMetrics(repo, runId, { startPeriod = "", endPeriod = "", signal } = {}) {
  return requestJson(
    withPeriodQuery(projectPath(repo, runId, "metrics"), startPeriod, endPeriod), { signal }
  );
}

export function fetchHealth(
  repo,
  runId,
  { startPeriod = "", endPeriod = "", model = "baseline-v1", signal } = {}
) {
  const path = projectPath(repo, runId, "health");
  const params = new URLSearchParams();
  if (startPeriod) {
    params.set("start_period", startPeriod);
  }
  if (endPeriod) {
    params.set("end_period", endPeriod);
  }
  if (model && model !== "baseline-v1") {
    params.set("model", model);
  }
  const query = params.toString();
  return requestJson(
    query ? path + "?" + query : path, { signal }
  );
}

export function fetchHealthExplanation(
  repo,
  runId,
  { startPeriod = "", endPeriod = "", model = "baseline-v1", signal } = {}
) {
  const params = new URLSearchParams();
  if (startPeriod) {
    params.set("start_period", startPeriod);
  }
  if (endPeriod) {
    params.set("end_period", endPeriod);
  }
  if (model && model !== "baseline-v1") {
    params.set("model", model);
  }
  const query = params.toString();
  const path = projectPath(repo, runId, "health-explanation");
  return requestJson(query ? path + "?" + query : path, { signal });
}

export function fetchCoverage(repo, runId, { startPeriod = "", endPeriod = "", signal } = {}) {
  return requestJson(
    withPeriodQuery(projectPath(repo, runId, "coverage"), startPeriod, endPeriod), { signal }
  );
}

export function fetchActivityAlerts(run, { startPeriod = "", endPeriod = "", signal } = {}) {
  const params = new URLSearchParams({ rule_version: "activity-alert-v1" });
  if (startPeriod) params.set("start_period", startPeriod);
  if (endPeriod) params.set("end_period", endPeriod);
  const identity = run?.repository_identity;
  if (run?.schema_version === 2) {
    return requestControlJson(repositoryRunPath(identity?.repository_id, run.source_run_id, "activity-alerts") + "?" + params, { signal, cache: "no-store" });
  }
  return requestJson(projectPath(run?.repo, run?.source_run_id, "activity-alerts") + "?" + params, { signal, cache: "no-store" });
}

export function fetchExperimentReports() {
  return requestJson("/reports/experiments");
}

export function fetchExperimentReport(reportId) {
  return requestJson("/reports/experiments/" + encodeURIComponent(reportId));
}

export function fetchAnnotationReports() {
  return requestJson("/reports/annotations");
}

export function fetchAnnotationReport(reportId) {
  return requestJson("/reports/annotations/" + encodeURIComponent(reportId));
}

export function fetchHiveReports() {
  return requestJson("/reports/hive");
}

export function fetchHiveReport(version, reportId) {
  return requestJson(
    "/reports/hive/" + encodeURIComponent(version) + "/" + encodeURIComponent(reportId)
  );
}

export function fetchHiveMonthlyMetrics({
  reportId,
  experimentId,
  repo,
  comparisonRepo = "",
  startPeriod,
  endPeriod
}) {
  const params = new URLSearchParams({
    report_id: reportId,
    experiment_id: experimentId,
    repo,
    start_period: startPeriod,
    end_period: endPeriod
  });
  if (comparisonRepo) {
    params.set("comparison_repo", comparisonRepo);
  }
  return requestJson("/hive/monthly-metrics?" + params.toString(), {
    timeoutMs: HIVE_QUERY_TIMEOUT_MS
  });
}

export function hasControlSession() {
  return Boolean(readControlSessionToken());
}

export function fetchControlCapabilities({ signal } = {}) {
  return requestControlJson("/capabilities", { signal });
}

export function fetchControlWorkspace({ signal } = {}) {
  return requestControlJson("/workspace", { signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS });
}

export function fetchControlLibrary({ signal } = {}) {
  return requestControlJson("/library", { signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS });
}

export function fetchControlPlatforms() {
  return requestControlJson("/platforms");
}

export function setControlCredential({ platform, instance_id, token }) {
  return requestControlJson("/credentials", {
    method: "PUT",
    payload: { platform, instance_id, token }
  });
}

export function saveControlInstance(instanceId, { name, base_url }) {
  return requestControlJson(`/instances/${encodeURIComponent(instanceId)}`, {
    method: "PUT",
    payload: { name, base_url }
  });
}

export function deleteControlInstance(instanceId) {
  return requestControlJson(`/instances/${encodeURIComponent(instanceId)}`, {
    method: "DELETE"
  });
}

export function fetchControlRuns({ signal } = {}) {
  return requestControlJson("/runs", { signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS });
}

export function calculateProposalBatch(payload, { signal } = {}) {
  return requestControlJson("/proposal/batch", {
    method: "POST", payload, signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS
  });
}

export function saveProposalBatchSnapshot(payload, { signal } = {}) {
  return requestControlJson("/proposal/batch/snapshots", { method: "POST", payload, signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS });
}

export function fetchProposalBatchSnapshots(workspaceId, month, { signal } = {}) {
  const query = new URLSearchParams({ workspace_id: workspaceId });
  return requestControlJson(`/proposal/batch/snapshots/${encodeURIComponent(month)}?${query}`, { signal, cache: "no-store" });
}

export function getProposalBatchSnapshot(workspaceId, month, snapshotId, { signal } = {}) {
  const query = new URLSearchParams({ workspace_id: workspaceId });
  return requestControlJson(`/proposal/batch/snapshots/${encodeURIComponent(month)}/${encodeURIComponent(snapshotId)}?${query}`, { signal, cache: "no-store", timeoutMs: CURATED_OPERATION_TIMEOUT_MS });
}

export function previewFixedTrendHistoryBasis(payload, { signal } = {}) {
  return requestControlJson("/proposal/fixed-trend/history-basis", { method: "POST", payload, signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS });
}

export function calculateProposalFixedTrend(payload, { signal } = {}) {
  return requestControlJson("/proposal/fixed-trend", {
    method: "POST", payload, signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS
  });
}

export function calculateProposalFixedTrendCompare(payload, { signal } = {}) {
  return requestControlJson("/proposal/fixed-trend/compare", {
    method: "POST", payload, signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS
  });
}

export function saveFixedTrendSnapshot(payload, { signal } = {}) {
  return requestControlJson(`/proposal/fixed-trend/snapshots/${payload.projects ? "compare" : "single"}`, {
    method: "POST", payload, signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS
  });
}

export function listFixedTrendSnapshots(workspaceId, { signal } = {}) {
  return requestControlJson(`/proposal/fixed-trend/snapshots?${new URLSearchParams({ workspace_id: workspaceId })}`, { signal });
}

export function getFixedTrendSnapshot(workspaceId, snapshotId, { signal } = {}) {
  return requestControlJson(`/proposal/fixed-trend/snapshots/${encodeURIComponent(snapshotId)}?${new URLSearchParams({ workspace_id: workspaceId })}`, { signal, cache: "no-store", timeoutMs: CURATED_OPERATION_TIMEOUT_MS });
}

export function downloadFixedTrendSnapshot(workspaceId, snapshotId, { signal } = {}) {
  return requestControlJson(`/proposal/fixed-trend/snapshots/${encodeURIComponent(snapshotId)}/file?${new URLSearchParams({ workspace_id: workspaceId })}`, { signal, cache: "no-store", responseType: "blob" });
}

export function importFixedTrendSnapshot(workspaceId, file, { signal } = {}) {
  return requestControlJson(`/proposal/fixed-trend/snapshots/import?${new URLSearchParams({ workspace_id: workspaceId })}`, { method: "POST", rawBody: file, signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS });
}

function repositoryRunPath(repositoryId, runId, resource) {
  return (
    "/repositories/" + encodeURIComponent(repositoryId) +
    "/runs/" + encodeURIComponent(runId) +
    "/" + resource
  );
}

export function fetchRepositorySummary(repositoryId, runId, { signal } = {}) {
  return requestControlJson(repositoryRunPath(repositoryId, runId, "summary"), { signal });
}

export function fetchRepositoryMetrics(
  repositoryId,
  runId,
  { startPeriod = "", endPeriod = "", signal } = {}
) {
  return requestControlJson(
    withPeriodQuery(repositoryRunPath(repositoryId, runId, "metrics"), startPeriod, endPeriod), { signal }
  );
}

export function fetchRepositoryHealth(
  repositoryId,
  runId,
  { startPeriod = "", endPeriod = "", model = "baseline-v1", signal } = {}
) {
  const params = new URLSearchParams();
  if (startPeriod) params.set("start_period", startPeriod);
  if (endPeriod) params.set("end_period", endPeriod);
  if (model && model !== "baseline-v1") params.set("model", model);
  const query = params.toString();
  const path = repositoryRunPath(repositoryId, runId, "health");
  return requestControlJson(query ? path + "?" + query : path, { signal });
}

export function fetchRepositoryHealthExplanation(
  repositoryId,
  runId,
  { startPeriod = "", endPeriod = "", model = "baseline-v1", signal } = {}
) {
  const params = new URLSearchParams();
  if (startPeriod) params.set("start_period", startPeriod);
  if (endPeriod) params.set("end_period", endPeriod);
  if (model && model !== "baseline-v1") params.set("model", model);
  const query = params.toString();
  const path = repositoryRunPath(repositoryId, runId, "health-explanation");
  return requestControlJson(query ? path + "?" + query : path, { signal });
}

export function fetchRepositoryCoverage(
  repositoryId,
  runId,
  { startPeriod = "", endPeriod = "", signal } = {}
) {
  return requestControlJson(
    withPeriodQuery(repositoryRunPath(repositoryId, runId, "coverage"), startPeriod, endPeriod), { signal }
  );
}

export function fetchRepositoryContributorStructure(repositoryId, runId, { signal } = {}) {
  // 可选扩展：运行未生成时后端返回 404，调用方据此显示中性说明而不是零值。
  return requestControlJson(
    repositoryRunPath(repositoryId, runId, "contributor-structure"), { signal }
  );
}

export function fetchLegacyContributorStructure(repo, runId, { signal } = {}) {
  const [owner, name, ...extra] = String(repo || "").split("/");
  if (!owner || !name || extra.length) {
    return Promise.reject(new ApiError("旧版仓库身份无效。", 400));
  }
  return requestControlJson(
    "/projects/" + encodeURIComponent(owner) + "/" + encodeURIComponent(name) +
      "/runs/" + encodeURIComponent(runId) + "/contributor-structure",
    { signal }
  );
}

export function fetchControlJobs({ status = "", offset = 0, limit = 100, order = "", signal } = {}) {
  const params = new URLSearchParams({
    offset: String(offset),
    limit: String(limit)
  });
  if (status) {
    params.set("status", status);
  }
  if (order) {
    params.set("order", order);
  }
  return requestControlJson("/jobs?" + params.toString(), { signal });
}

export async function fetchRecentControlJobs(limit = 100, { signal } = {}) {
  return fetchControlJobs({ offset: 0, limit, order: "desc", signal });
}

export function preflightRepositoryAnalysis(payload) {
  return requestControlJson("/preflight", {
    method: "POST",
    payload
  });
}

export function createRepositoryAnalysisJob(payload) {
  return requestControlJson("/jobs", {
    method: "POST",
    payload
  });
}

export function retryControlJob(jobId, { reuseCompleteResources = false, resumeCommitPages = false } = {}) {
  if (reuseCompleteResources && resumeCommitPages) {
    throw new TypeError("续传与复用完整资源不能同时选择。");
  }
  return requestControlJson(`/jobs/${encodeURIComponent(jobId)}/retry`, {
    method: "POST",
    ...(reuseCompleteResources ? { payload: { reuse_complete_resources: true } }
      : resumeCommitPages ? { payload: { resume_commit_pages: true } } : {})
  });
}

export function fetchResourceReusePreview(jobId, { signal } = {}) {
  return requestControlJson(`/jobs/${encodeURIComponent(jobId)}/resource-reuse`, {
    signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS
  });
}

export function cancelControlJob(jobId) {
  return requestControlJson(`/jobs/${encodeURIComponent(jobId)}/cancel`, {
    method: "POST"
  });
}

export function previewCuratedImport(selectionId) {
  return requestControlJson("/curated/previews", {
    method: "POST",
    payload: { selection_id: selectionId },
    timeoutMs: CURATED_OPERATION_TIMEOUT_MS
  });
}

export function prepareCuratedArchive(runs, { signal } = {}) {
  const selections = runs.map((run) => ({
    schema_version: run.schema_version ?? 1, repo: run.repo, source_run_id: run.source_run_id,
    ...(run.schema_version === 2 ? { repository_identity: { ...run.repository_identity } } : {})
  }));
  return requestControlJson("/archives/backups", {
    method: "POST", payload: { selections }, signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS
  });
}

export function previewCuratedArchive(selectionId, { signal } = {}) {
  return requestControlJson("/archives/restore/preview", {
    method: "POST", payload: { selection_id: selectionId }, signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS
  });
}

export function restoreCuratedArchive(previewId, { signal } = {}) {
  return requestControlJson("/archives/restore/commit", {
    method: "POST", payload: { preview_id: previewId }, signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS
  }).then((result) => {
    const counts = ["run_count", "imported_run_count", "unchanged_run_count", "not_processed_run_count",
      "failed_run_count", "conflict_count", "invalid_count"].map((key) => result?.summary?.[key]);
    if (!["imported", "unchanged", "partial", "cancelled", "failed"].includes(result?.status)
        || counts.some((count) => !Number.isInteger(count) || count < 0)
        || counts[0] !== counts.slice(1).reduce((sum, count) => sum + count, 0)
        || !Array.isArray(result?.runs) || result.runs.length !== counts[0]) {
      throw new ApiError("恢复结果无法核对，请刷新资料库确认已完成运行。", 0, "invalid_restore_result");
    }
    return result;
  });
}

export function cancelCuratedArchive(previewId, { signal } = {}) {
  return requestControlJson("/archives/restore/cancel", {
    method: "POST", payload: { preview_id: previewId }, signal, timeoutMs: CURATED_OPERATION_TIMEOUT_MS
  });
}

export function importCuratedResults(previewId) {
  return requestControlJson("/curated/imports", {
    method: "POST",
    payload: { preview_id: previewId },
    timeoutMs: CURATED_OPERATION_TIMEOUT_MS
  }).then((result) => {
    const counts = [
      result?.summary?.imported_run_count,
      result?.summary?.unchanged_run_count,
      result?.summary?.file_count,
      result?.summary?.byte_count
    ];
    if (
      !["imported", "unchanged"].includes(result?.status) ||
      !result.summary ||
      counts.some((value) => !Number.isInteger(value) || value < 0)
    ) {
      throw new ApiError(
        "导入响应格式无效。请刷新工作区状态和运行列表，确认当前结果。",
        0,
        "invalid_import_response"
      );
    }
    return result;
  });
}

async function requestControlJson(path, { method = "GET", payload, rawBody, timeoutMs = REQUEST_TIMEOUT_MS, signal, cache, responseType } = {}) {
  if (!isSameOriginControlBase()) {
    throw new ApiError(
      "本地控制 API 必须与当前页面同源。请检查前端 API 地址配置。",
      0,
      "control_origin_mismatch"
    );
  }
  const sessionToken = readControlSessionToken();
  if (!sessionToken) {
    throw new ApiError(
      "当前服务以只读模式运行。请使用本地应用模式启动后再新增分析。",
      0,
      "control_unavailable"
    );
  }
  const headers = {
    [CONTROL_SESSION_HEADER]: sessionToken
  };
  let body;
  if (payload !== undefined || rawBody !== undefined) {
    headers["Content-Type"] = "application/json";
    body = rawBody !== undefined ? rawBody : JSON.stringify(payload);
  }
  return requestJson("/control" + path, { method, headers, body, timeoutMs, signal, cache, responseType });
}

export function isSameOriginControlBase(
  baseUrl = API_BASE_URL,
  pageUrl = typeof window !== "undefined" ? window.location?.href : ""
) {
  const candidate = String(baseUrl || "").trim();
  if (!candidate || !pageUrl) {
    return Boolean(candidate) && !/^[A-Za-z][A-Za-z0-9+.-]*:/.test(candidate) && !candidate.startsWith("//");
  }
  try {
    return new URL(candidate, pageUrl).origin === new URL(pageUrl).origin;
  } catch {
    return false;
  }
}

function readControlSessionToken() {
  if (typeof document === "undefined") {
    return "";
  }
  const element = document.querySelector(`meta[name="${CONTROL_SESSION_META}"]`);
  return String(element?.getAttribute("content") || "").trim();
}
