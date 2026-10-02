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
    repositoryCount: new Set(items.map((item) => item.repo)).size,
    runCount: items.length,
    periodCount: items.reduce(
      (total, item) => total + (Number.isInteger(item?.period_count) ? item.period_count : 0),
      0
    ),
    healthCount: items.filter((item) => item?.health_available === true).length
  };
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
    `${item?.repo || ""} ${item?.source_run_id || ""}`
      .toLocaleLowerCase()
      .includes(normalizedQuery)
  );
}

export function runIdentity(run) {
  return `${run?.repo || ""}::${run?.source_run_id || ""}`;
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
  return `${run?.repo || "未知仓库"} · ${formatRunPeriodRange(run)} · ${monthCount} · ${shortId}`;
}
