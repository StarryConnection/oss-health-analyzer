import assert from "node:assert/strict";
import test from "node:test";

import {
  canCancelJob,
  canRetryJob,
  filterRuns,
  formatRunDateTime,
  formatRunPeriodRange,
  jobStageLabel,
  jobStatusLabel,
  runIdentity,
  runDisplayLabel,
  shouldPollJobs,
  sortJobsNewestFirst,
  summarizeRuns
} from "../src/workspace.js";


test("all persisted job statuses and stages have stable labels", () => {
  const statuses = {
    queued: "已排队",
    running: "运行中",
    success: "已完成",
    partial_failure: "部分失败",
    failed: "失败",
    interrupted: "已中断",
    cancelled: "已取消"
  };
  for (const [status, label] of Object.entries(statuses)) {
    assert.equal(jobStatusLabel(status), label);
  }
  assert.equal(jobStageLabel("collection"), "采集活动数据");
  assert.equal(jobStageLabel("pipeline"), "处理与计算指标");
  assert.equal(jobStatusLabel("future-status"), "未知状态");
});


test("job actions follow the backend retry and cancellation contract", () => {
  for (const status of ["partial_failure", "failed", "interrupted", "cancelled"]) {
    assert.equal(canRetryJob({ status }), true, status);
  }
  for (const status of ["queued", "running", "success"]) {
    assert.equal(canRetryJob({ status }), false, status);
  }
  assert.equal(canCancelJob({ status: "queued", cancel_requested: false }), true);
  assert.equal(canCancelJob({ status: "running", cancel_requested: false }), true);
  assert.equal(canCancelJob({ status: "running", cancel_requested: true }), false);
  assert.equal(canCancelJob({ status: "failed", cancel_requested: false }), false);
});


test("active jobs trigger polling and newest tasks are shown first", () => {
  const jobs = [
    { job_id: "job-1", status: "success", created_at: "2026-09-29T01:00:00Z" },
    { job_id: "job-2", status: "running", created_at: "2026-09-29T02:00:00Z" }
  ];

  assert.equal(shouldPollJobs(jobs), true);
  assert.deepEqual(sortJobsNewestFirst(jobs).map((job) => job.job_id), ["job-2", "job-1"]);
  assert.equal(shouldPollJobs([{ status: "success" }]), false);
  assert.equal(shouldPollJobs(jobs, { activeTab: "data" }), false);
  assert.equal(shouldPollJobs(jobs, { visibilityState: "hidden" }), false);
});


test("data library summaries and filtering use the runs contract", () => {
  const runs = [
    {
      repo: "fastapi/fastapi",
      source_run_id: "run-b",
      period_count: 12,
      health_available: true
    },
    {
      repo: "django/django",
      source_run_id: "run-a",
      period_count: 6,
      health_available: false
    },
    {
      repo: "fastapi/fastapi",
      source_run_id: "run-a",
      period_count: 3,
      health_available: true
    }
  ];

  assert.deepEqual(summarizeRuns(runs), {
    repositoryCount: 2,
    runCount: 3,
    periodCount: 21,
    healthCount: 2
  });
  assert.deepEqual(filterRuns(runs, "FASTAPI").map(runIdentity), [
    "fastapi/fastapi::run-a",
    "fastapi/fastapi::run-b"
  ]);
  assert.deepEqual(filterRuns(runs, "run-a").map(runIdentity), [
    "django/django::run-a",
    "fastapi/fastapi::run-a"
  ]);
});


test("run labels expose a readable UTC timestamp while keeping search identity intact", () => {
  assert.equal(formatRunDateTime("20260920T132244454524Z"), "2026-09-20 13:22:44 UTC");
  assert.equal(formatRunDateTime("legacy-run"), "legacy-run");
  const run = {
    repo: "fastapi/fastapi",
    source_run_id: "20260920T132244454524Z",
    period_start: "2024-01-01T00:00:00Z",
    period_end: "2025-01-01T00:00:00Z",
    period_count: 12
  };
  assert.equal(formatRunPeriodRange(run), "2024-01 至 2024-12");
  assert.equal(
    runDisplayLabel(run),
    "fastapi/fastapi · 2024-01 至 2024-12 · 12个月 · …4454524Z"
  );
});


test("run period range converts exclusive end timestamps to inclusive calendar months", () => {
  assert.equal(
    formatRunPeriodRange({
      period_start: "2024-01-01T00:00:00Z",
      period_end: "2024-07-16T00:00:00Z"
    }),
    "2024-01 至 2024-07"
  );
  assert.equal(formatRunPeriodRange({ period_count: 4 }), "时间范围未知");
});
