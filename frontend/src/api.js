const API_BASE_URL = String(import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");
const REQUEST_TIMEOUT_MS = 10000;
const HIVE_QUERY_TIMEOUT_MS = 20000;

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function requestJson(path, timeoutMs = REQUEST_TIMEOUT_MS) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
  let response;
  try {
    response = await fetch(API_BASE_URL + path, {
      headers: {
        Accept: "application/json"
      },
      signal: controller.signal
    });

    let payload = null;
    try {
      payload = await response.json();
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
      const detail =
        payload && typeof payload.detail === "string"
          ? payload.detail
          : "本地 API 请求失败（HTTP " + response.status + "）。";
      throw new ApiError(detail, response.status);
    }

    return payload;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    if (error?.name === "AbortError") {
      throw new ApiError("本地 API 请求超时，请确认 FastAPI 已启动（默认端口 8000）。", 0);
    }
    throw new ApiError("无法连接本地 API，请确认 FastAPI 已启动。", 0);
  } finally {
    clearTimeout(timeoutId);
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

export function fetchRuns() {
  return requestJson("/runs");
}

export function fetchSummary(repo, runId) {
  return requestJson(projectPath(repo, runId, "summary"));
}

export function fetchMetrics(repo, runId, { startPeriod = "", endPeriod = "" } = {}) {
  return requestJson(
    withPeriodQuery(projectPath(repo, runId, "metrics"), startPeriod, endPeriod)
  );
}

export function fetchHealth(
  repo,
  runId,
  { startPeriod = "", endPeriod = "", model = "baseline-v1" } = {}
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
    query ? path + "?" + query : path
  );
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
  return requestJson("/hive/monthly-metrics?" + params.toString(), HIVE_QUERY_TIMEOUT_MS);
}
