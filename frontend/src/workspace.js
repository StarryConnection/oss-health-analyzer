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
