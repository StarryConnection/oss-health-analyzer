import { isOptionalHealthNotFound } from "./workspace.js";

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
