import { isOptionalHealthNotFound, sameRepositoryIdentity } from "./workspace.js";

export function healthExplanationLoadMessage(error, modelId, { healthMissing = false } = {}) {
  const modelLabel = modelId === "baseline-v1"
    ? "基线模型"
    : modelId === "calibrated-v1" ? "候选模型" : "当前模型";
  if (isOptionalHealthNotFound(error)) {
    return healthMissing
      ? `当前运行没有已保存的${modelLabel}健康度成果及评分解释；其他可用成果仍可导出。`
      : `当前运行已有${modelLabel}健康度成果，但评分解释不存在，已禁用导出。`;
  }
  return `${modelLabel}评分解释读取失败，请确认本地服务后重试。`;
}

function modelExportReady({
  health,
  healthReadFailed,
  explanation,
  explanationReadFailed,
  explanationNotFound
}) {
  if (healthReadFailed || explanationReadFailed) {
    return false;
  }
  if (!health) {
    return explanationNotFound && !explanation;
  }
  return Boolean(explanation && !explanationNotFound);
}

function candidatePairMatches(candidateHealth, candidateExplanation, selectedRun, metrics) {
  if (!candidateHealth || !candidateExplanation ||
      candidateHealth.repo !== selectedRun?.repo || candidateHealth.source_run_id !== selectedRun?.source_run_id ||
      candidateExplanation.repo !== selectedRun?.repo ||
      candidateExplanation.source_run_id !== selectedRun?.source_run_id ||
      candidateHealth.model?.name !== "candidate-v1" || candidateExplanation.model_id !== "candidate-v1" ||
      candidateHealth.schema_version !== candidateExplanation.version ||
      !Array.isArray(candidateHealth.periods) || !Array.isArray(candidateExplanation.periods) ||
      candidateHealth.periods.length !== candidateExplanation.periods.length ||
      candidateHealth.periods.some((period, index) =>
        period.period !== candidateExplanation.periods[index]?.period ||
        !metrics?.items?.some(row => row.period === period.period))) return false;
  if (selectedRun.schema_version === 2) {
    return candidateHealth.schema_version === 2 &&
      sameRepositoryIdentity(candidateHealth.repository_identity, selectedRun.repository_identity) &&
      sameRepositoryIdentity(candidateExplanation.repository_identity, selectedRun.repository_identity);
  }
  return candidateHealth.schema_version === 1 && candidateHealth.repository_identity == null &&
    candidateExplanation.repository_identity == null;
}

function candidateExportReady({
  candidateRequested,
  candidateHealth,
  candidateHealthReadFailed,
  candidateExplanation,
  candidateExplanationReadFailed,
  candidateExplanationNotFound,
  selectedRun,
  metrics
}) {
  const hasCandidateState = Boolean(candidateHealth || candidateExplanation ||
    candidateHealthReadFailed || candidateExplanationReadFailed || candidateExplanationNotFound);
  if (!candidateRequested) return !hasCandidateState;
  if (candidateHealthReadFailed || candidateExplanationReadFailed) return false;
  if (!candidateHealth) return Boolean(candidateExplanationNotFound && !candidateExplanation);
  return Boolean(candidateExplanation && !candidateExplanationNotFound &&
    candidatePairMatches(candidateHealth, candidateExplanation, selectedRun, metrics));
}

export function canExportDashboard({
  commitTimeBasisKnown = false,
  selectedRun,
  loadingRuns,
  loading,
  globalError,
  filterError,
  identity,
  loadedIdentity,
  summary,
  metrics,
  health,
  healthReadFailed,
  calibratedHealth,
  calibratedHealthReadFailed,
  coverage,
  coverageReadFailed,
  healthExplanation,
  healthExplanationReadFailed,
  healthExplanationNotFound,
  calibratedExplanation,
  calibratedExplanationReadFailed,
  calibratedExplanationNotFound,
  candidateRequested = false,
  candidateHealth,
  candidateHealthReadFailed = false,
  candidateExplanation,
  candidateExplanationReadFailed = false,
  candidateExplanationNotFound = false,
  pywebviewPresent,
  pywebviewSaveAvailable
} = {}) {
  return Boolean(
    commitTimeBasisKnown &&
    selectedRun &&
    !loadingRuns &&
    !loading &&
    !globalError &&
    !filterError &&
    identity &&
    loadedIdentity === identity &&
    summary &&
    Array.isArray(metrics?.items) &&
    metrics.items.length > 0 &&
    coverage &&
    !coverageReadFailed &&
    modelExportReady({
      health,
      healthReadFailed,
      explanation: healthExplanation,
      explanationReadFailed: healthExplanationReadFailed,
      explanationNotFound: healthExplanationNotFound
    }) &&
    modelExportReady({
      health: calibratedHealth,
      healthReadFailed: calibratedHealthReadFailed,
      explanation: calibratedExplanation,
      explanationReadFailed: calibratedExplanationReadFailed,
      explanationNotFound: calibratedExplanationNotFound
    }) &&
    candidateExportReady({
      candidateRequested,
      candidateHealth,
      candidateHealthReadFailed,
      candidateExplanation,
      candidateExplanationReadFailed,
      candidateExplanationNotFound,
      selectedRun,
      metrics
    }) &&
    (!pywebviewPresent || pywebviewSaveAvailable)
  );
}

function resultPresentation(result) {
  if (result?.status === "saved") {
    return { notice: result.message || "报告已保存。", kind: "success" };
  }
  if (result?.status === "downloaded") {
    return { notice: result.message || "已交给浏览器下载，请检查下载结果。", kind: "success" };
  }
  if (result?.status === "cancelled") {
    return { notice: result.message || "已取消保存。", kind: "unknown" };
  }
  return {
    notice: result?.status === "failed" && result.message
      ? result.message
      : "报告保存失败，请重试。",
    kind: "failed"
  };
}

export function createDashboardExportAction({
  canExport,
  getIdentity,
  getSnapshot,
  generate,
  save,
  onState
}) {
  let attempt = 0;
  let busy = false;

  function publish(state) {
    if (typeof onState === "function") {
      onState(state);
    }
  }

  async function run(format) {
    if (busy || !canExport()) {
      return { status: "blocked" };
    }
    const identity = getIdentity();
    let artifact;
    try {
      artifact = generate(format, getSnapshot());
    } catch (error) {
      const result = {
        status: "failed",
        message: error?.message || "报告生成失败，请重新读取后重试。"
      };
      if (identity === getIdentity()) {
        publish({ busy: false, ...resultPresentation(result) });
      }
      return result;
    }

    const request = ++attempt;
    busy = true;
    publish({ busy: true, notice: "", kind: "" });
    let result;
    try {
      result = await save(artifact);
    } catch {
      result = { status: "failed", message: "报告保存失败，请重试。" };
    }

    if (request !== attempt || identity !== getIdentity()) {
      return { status: "stale" };
    }
    busy = false;
    publish({ busy: false, ...resultPresentation(result) });
    return result;
  }

  function invalidate() {
    attempt += 1;
    busy = false;
    publish({ busy: false, notice: "", kind: "" });
  }

  return {
    run,
    invalidate,
    get busy() {
      return busy;
    }
  };
}
