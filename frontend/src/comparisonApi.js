import {
  fetchCoverage,
  fetchHealth,
  fetchHealthExplanation,
  fetchMetrics,
  fetchRepositoryCoverage,
  fetchRepositoryHealth,
  fetchRepositoryHealthExplanation,
  fetchRepositoryMetrics,
  fetchRepositorySummary,
  fetchSummary
} from "./api.js";
import { buildRunEvidenceSnapshot } from "./comparison.js";
import { runFromAnalysisItem } from "./workspace.js";

const MONTH_PATTERN = /^\d{4}-(0[1-9]|1[0-2])$/;

const ERROR_MESSAGES = Object.freeze({
  invalid_run: "所选运行身份无效，无法读取比较成果。",
  invalid_period_range: "所选月份范围无效。",
  cancelled: "本次比较读取已取消。",
  session_unavailable: "本地读取会话不可用，请重新打开工作区。",
  forbidden: "本机会话无权读取该运行成果。",
  artifact_not_found: "所需运行成果不存在或无法读取。",
  incomplete_health_pair: "健康结果与对应解释未成对，无法读取该模型。",
  candidate_missing: "运行列表标记候选已生成，但候选健康结果或解释缺失；请刷新后仅重试此项。",
  candidate_protocol_unavailable: "candidate-v1 签名核验协议缺失或版本不支持；请重新读取配套服务或使用本轮新包。",
  invalid_response: "运行成果的身份、窗口或模型信息未通过校验。",
  read_failed: "本地运行成果读取失败，请只重试此项。"
});

export class ComparisonReadError extends Error {
  constructor(code, status = 0) {
    super(ERROR_MESSAGES[code] ?? ERROR_MESSAGES.read_failed);
    this.name = "ComparisonReadError";
    this.code = Object.hasOwn(ERROR_MESSAGES, code) ? code : "read_failed";
    this.status = Number.isInteger(status) && status >= 100 && status <= 599 ? status : 0;
  }
}

function isRecord(value) {
  return Boolean(value && typeof value === "object" && !Array.isArray(value));
}

function validPeriodRange(startPeriod, endPeriod) {
  return (startPeriod === "" && endPeriod === "") ||
    (MONTH_PATTERN.test(startPeriod) && MONTH_PATTERN.test(endPeriod) && startPeriod <= endPeriod);
}

function validatedRun(value) {
  const run = runFromAnalysisItem(value);
  if (!run) return null;
  if (run.schema_version === 1 &&
      ((value.platform != null && value.platform !== "github") ||
       (value.instance_url != null && value.instance_url !== "https://github.com"))) {
    return null;
  }
  return run;
}

function safeApiError(error) {
  const status = Number.isInteger(error?.status) ? error.status : 0;
  if (status === 401 || error?.code === "control_unavailable") {
    return new ComparisonReadError("session_unavailable", status);
  }
  if (status === 403) return new ComparisonReadError("forbidden", status);
  if (status === 404) return new ComparisonReadError("artifact_not_found", status);
  return new ComparisonReadError("read_failed", status);
}

function throwForSignal(signal) {
  if (signal?.aborted) throw new ComparisonReadError("cancelled");
}

function isNotFound(result) {
  return result.status === "rejected" && result.reason?.status === 404;
}

function requestFactories(run, options) {
  const { startPeriod, endPeriod, signal } = options;
  const candidateRequested = run.candidate_health_available === true;
  if (run.schema_version === 2) {
    const repositoryId = run.repository_identity.repository_id;
    const runId = run.source_run_id;
    const range = { startPeriod, endPeriod, signal };
    return {
      summary: () => fetchRepositorySummary(repositoryId, runId, { signal }),
      metrics: () => fetchRepositoryMetrics(repositoryId, runId, range),
      coverage: () => fetchRepositoryCoverage(repositoryId, runId, range),
      health: () => fetchRepositoryHealth(repositoryId, runId, { ...range, model: "baseline-v1" }),
      healthExplanation: () => fetchRepositoryHealthExplanation(
        repositoryId, runId, { ...range, model: "baseline-v1" }
      ),
      calibratedHealth: () => fetchRepositoryHealth(
        repositoryId, runId, { ...range, model: "calibrated-v1" }
      ),
      calibratedExplanation: () => fetchRepositoryHealthExplanation(
        repositoryId, runId, { ...range, model: "calibrated-v1" }
      ),
      ...(candidateRequested ? {
        candidateHealth: () => fetchRepositoryHealth(
          repositoryId, runId, { ...range, model: "candidate-v1" }
        ),
        candidateExplanation: () => fetchRepositoryHealthExplanation(
          repositoryId, runId, { ...range, model: "candidate-v1" }
        )
      } : {})
    };
  }

  const { repo, source_run_id: runId } = run;
  const range = { startPeriod, endPeriod, signal };
  return {
    summary: () => fetchSummary(repo, runId, { signal }),
    metrics: () => fetchMetrics(repo, runId, range),
    coverage: () => fetchCoverage(repo, runId, range),
    health: () => fetchHealth(repo, runId, { ...range, model: "baseline-v1" }),
    healthExplanation: () => fetchHealthExplanation(
      repo, runId, { ...range, model: "baseline-v1" }
    ),
    calibratedHealth: () => fetchHealth(
      repo, runId, { ...range, model: "calibrated-v1" }
    ),
    calibratedExplanation: () => fetchHealthExplanation(
      repo, runId, { ...range, model: "calibrated-v1" }
    ),
    ...(candidateRequested ? {
      candidateHealth: () => fetchHealth(repo, runId, { ...range, model: "candidate-v1" }),
      candidateExplanation: () => fetchHealthExplanation(
        repo, runId, { ...range, model: "candidate-v1" }
      )
    } : {})
  };
}

function pairedOptionalDocuments(healthResult, explanationResult, { required = false } = {}) {
  const failures = [healthResult, explanationResult]
    .filter(result => result.status === "rejected" && result.reason?.status !== 404);
  if (failures.length) throw safeApiError(failures[0].reason);

  const healthMissing = isNotFound(healthResult);
  const explanationMissing = isNotFound(explanationResult);
  if (healthMissing && explanationMissing) {
    if (required) throw new ComparisonReadError("candidate_missing", 404);
    return [null, null];
  }
  if (healthMissing || explanationMissing) {
    throw new ComparisonReadError(required ? "candidate_missing" : "incomplete_health_pair", 404);
  }
  if (healthResult.status !== "fulfilled" || explanationResult.status !== "fulfilled") {
    throw new ComparisonReadError("read_failed");
  }
  return [healthResult.value, explanationResult.value];
}

/** Read one identity-checked comparison input from the existing API. */
export async function readRunSnapshot(runValue, {
  startPeriod = "",
  endPeriod = "",
  signal
} = {}) {
  const run = validatedRun(runValue);
  if (!run) throw new ComparisonReadError("invalid_run");
  if (!validPeriodRange(startPeriod, endPeriod)) {
    throw new ComparisonReadError("invalid_period_range");
  }
  throwForSignal(signal);

  const factories = requestFactories(run, { startPeriod, endPeriod, signal });
  const entries = Object.entries(factories);
  const results = await Promise.all(entries.map(([, request]) =>
    Promise.resolve().then(request).then(
      value => ({ status: "fulfilled", value }),
      reason => ({ status: "rejected", reason })
    )
  ));
  const settled = Object.fromEntries(entries.map(([key], index) => [key, results[index]]));
  throwForSignal(signal);

  const requiredFailure = [settled.summary, settled.metrics, settled.coverage]
    .find(result => result.status === "rejected");
  if (requiredFailure) throw safeApiError(requiredFailure.reason);
  if ([settled.summary, settled.metrics, settled.coverage].some(result => !isRecord(result.value))) {
    throw new ComparisonReadError("invalid_response");
  }

  let health;
  let healthExplanation;
  let calibratedHealth;
  let calibratedExplanation;
  let candidateHealth = null;
  let candidateExplanation = null;
  try {
    [health, healthExplanation] = pairedOptionalDocuments(
      settled.health, settled.healthExplanation
    );
    [calibratedHealth, calibratedExplanation] = pairedOptionalDocuments(
      settled.calibratedHealth, settled.calibratedExplanation
    );
    if (run.candidate_health_available === true) {
      [candidateHealth, candidateExplanation] = pairedOptionalDocuments(
        settled.candidateHealth, settled.candidateExplanation, { required: true }
      );
    }
  } catch (error) {
    if (error instanceof ComparisonReadError) throw error;
    throw new ComparisonReadError("read_failed");
  }
  if ([health, healthExplanation, calibratedHealth, calibratedExplanation,
    candidateHealth, candidateExplanation]
    .some(document => document !== null && !isRecord(document))) {
    throw new ComparisonReadError("invalid_response");
  }
  if ((health && health.model?.name !== "baseline-v1") ||
      (healthExplanation && healthExplanation.model_id !== "baseline-v1") ||
      (calibratedHealth && calibratedHealth.model?.name !== "calibrated-v1") ||
      (calibratedExplanation && calibratedExplanation.model_id !== "calibrated-v1") ||
      (candidateHealth && candidateHealth.model?.name !== "candidate-v1") ||
      (candidateExplanation && candidateExplanation.model_id !== "candidate-v1")) {
    throw new ComparisonReadError("invalid_response");
  }

  const snapshot = {
    schemaVersion: run.schema_version,
    repositoryIdentity: run.schema_version === 2 ? run.repository_identity : null,
    repo: run.repo,
    runId: run.source_run_id,
    startPeriod,
    endPeriod,
    summary: settled.summary.value,
    metrics: settled.metrics.value,
    coverage: settled.coverage.value,
    health,
    healthExplanation,
    calibratedHealth,
    calibratedExplanation,
    ...(run.candidate_health_available === true
      ? { candidateHealth, candidateExplanation }
      : {})
  };
  try {
    buildRunEvidenceSnapshot(snapshot);
  } catch (error) {
    if (["candidate_signature_material_missing", "candidate_signature_material_unsupported"].includes(error?.code)) {
      throw new ComparisonReadError("candidate_protocol_unavailable");
    }
    throw new ComparisonReadError("invalid_response");
  }
  throwForSignal(signal);
  return snapshot;
}
