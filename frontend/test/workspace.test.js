import assert from "node:assert/strict";
import test from "node:test";

import {
  analysisItemStatusLabel,
  canCancelJob,
  canRetryJob,
  coverageEvidenceLabel,
  coverageResourceRows,
  coverageResourceLabel,
  coverageStageStatusLabel,
  coverageStatusLabel,
  coverageWindowStatusLabel,
  resourceProvenanceRows,
  resourceReuseReasonLabel,
  createRunSelectionController,
  filterRuns,
  formatRunDateTime,
  formatRunPeriodRange,
  isCoverageDocumentFor,
  isHealthDocumentFor,
  isHealthExplanationFor,
  isMetricsDocumentFor,
  isOptionalHealthNotFound,
  isV2RepositoryIdentity,
  jobStageLabel,
  jobStatusLabel,
  monthlyProjectionSummary,
  platformLimitationsFromResponse,
  reconcileWorkspaceRefresh,
  repositoryRunKey,
  runFromAnalysisItem,
  runIdentity,
  runDisplayLabel,
  sameRepositoryIdentity,
  shouldPollJobs,
  scoreExplanationMessage,
  sortJobsNewestFirst,
  summarizeRuns,
  workspaceActionGate,
  workspaceStatusRefreshEffect
} from "../src/workspace.js";

test("monthly projection results distinguish generated, failed, skipped and unknown layers", () => {
  assert.equal(monthlyProjectionSummary({ processing: "success" }), "");
  assert.equal(monthlyProjectionSummary(null), "");
  assert.equal(monthlyProjectionSummary({ raw_projection: "success", processed_projection: "failed", metrics_projection: "skipped" }),
    "原始月度资料：已生成；处理后月度资料：生成失败；月度指标资料：未生成（已跳过）");
  assert.equal(monthlyProjectionSummary({ raw_projection: "future" }),
    "原始月度资料：状态未知；处理后月度资料：状态未知；月度指标资料：状态未知");
  assert.equal(analysisItemStatusLabel({ status: "partial_failure" }), "部分完成");
  assert.equal(analysisItemStatusLabel({ status: "success", stages: { raw_projection: "failed" } }), "部分完成");
  assert.equal(analysisItemStatusLabel({ status: "success" }), "分析完成");
  assert.equal(analysisItemStatusLabel({ status: "failed" }), "分析未完成");
});

test("optional MySQL monthly stage preserves local results and navigation", () => {
  const stages = { raw_projection: "success", processed_projection: "success", metrics_projection: "success" };
  const prefix = "原始月度资料：已生成；处理后月度资料：已生成；月度指标资料：已生成";
  for (const [status, label] of [["success", "已生成"], ["failed", "生成失败"], ["skipped", "未生成（已跳过）"], ["future", "状态未知"]]) {
    assert.equal(monthlyProjectionSummary({ ...stages, mysql_monthly: status }), `${prefix}；MySQL 月度资料：${label}`);
  }
  assert.equal(monthlyProjectionSummary(stages), prefix);
  const item = { status: "success", repo: "owner/repo", source_run_id: "run-1", stages: { ...stages, mysql_monthly: "failed" } };
  assert.equal(analysisItemStatusLabel(item), "部分完成");
  assert.deepEqual(runFromAnalysisItem(item), { schema_version: 1, repo: "owner/repo", source_run_id: "run-1" });
  assert.equal(analysisItemStatusLabel({ ...item, status: "partial_failure" }), "部分完成");
  assert.deepEqual(runFromAnalysisItem({ ...item, status: "partial_failure" }), runFromAnalysisItem(item));
});

test("resource provenance keeps old snapshots and missing entries unknown, with MR wording", () => {
  assert.deepEqual(resourceProvenanceRows(null), []);
  assert.deepEqual(resourceProvenanceRows({ schema_version: 2, resources: {} }), []);
  const input = { schema_version: 1, resources: {
    commits: { source: "reused", source_run_id: "old-run", source_snapshot_at: "2025-01-02T00:00:00Z",
      reused_at: "2026-10-12T00:00:00Z" },
    pull_requests: { source: "collected", reason_code: "resource_not_complete" }
  } };
  const before = JSON.stringify(input);
  const rows = resourceProvenanceRows(input, "MR");
  assert.match(rows[0].detail, /原运行 old-run；原快照（UTC）2025-01-02/);
  assert.match(rows[0].detail, /本次复用（UTC）2026-10-12/);
  assert.equal(rows[1].source, "unknown");
  assert.equal(rows[1].detail, "来源未知");
  assert.equal(rows[2].label, "MR");
  assert.match(rows[2].detail, /本次采集；旧资源未完整采集/);
  assert.equal(resourceReuseReasonLabel("token=secret"), "旧资源不满足复用条件");
  assert.equal(JSON.stringify(input), before);
});

test("task result navigation retains v2 repository identity across same-name runs", () => {
  const identity = {
    platform: "gitlab", instance_url: "https://gitlab.example/git", remote_id: "27",
    path: "group/sub/demo", visibility: "private", repository_id: `gitlab-${"a".repeat(64)}`
  };
  const item = { repo: identity.path, source_run_id: "same-run", repository_identity: identity,
    status: "partial_failure", errors: [{ message: "not navigation data" }] };
  const run = runFromAnalysisItem(item);
  assert.equal(run.schema_version, 2);
  assert.equal(runIdentity(run), JSON.stringify([identity.repository_id, "same-run"]));
  const other = runFromAnalysisItem({ ...item, repository_identity: {
    ...identity, instance_url: "https://other.example/git", repository_id: `gitlab-${"b".repeat(64)}`
  } });
  assert.notEqual(runIdentity(run), runIdentity(other));
  assert.equal(Object.hasOwn(run, "errors"), false);
  identity.path = "changed/afterwards";
  assert.equal(run.repository_identity.path, "group/sub/demo");
});

test("task result navigation keeps legacy runs and rejects broken v2 instead of downgrading", () => {
  const item = { repo: "acme/demo", source_run_id: "run-1" };
  assert.deepEqual(runFromAnalysisItem(item), { ...item, schema_version: 1 });
  for (const invalid of [null, { ...item, source_run_id: null }, { ...item, schema_version: 2 },
    { ...item, repository_identity: null }, { ...item, schema_version: 3 },
    { ...item, repo: "../demo" }, { ...item, source_run_id: "../run" }]) {
    assert.equal(runFromAnalysisItem(invalid), null);
  }
});

test("coverage and metric responses must match the selected run and month range", () => {
  const options = {
    repo: "owner/repo",
    runId: "run-001",
    startPeriod: "2025-01",
    endPeriod: "2025-02"
  };
  const coverage = {
    version: 1,
    repo: options.repo,
    source_run_id: options.runId,
    requested_window: {
      start: "2025-01-15T00:00:00Z",
      end_exclusive: "2025-03-01T00:00:00Z"
    },
    status: "partial",
    periods: [{
      period: "2025-01",
      window_status: "partial",
      status: "partial",
      has_metrics: true,
      reasons: ["partial_month_window"]
    }]
  };
  assert.equal(isCoverageDocumentFor(coverage, options), true);
  assert.equal(isCoverageDocumentFor({
    ...coverage,
    periods: [{ ...coverage.periods[0], period: "2025-03" }]
  }, options), false);
  assert.equal(isCoverageDocumentFor({ ...coverage, source_run_id: "other-run" }, options), false);

  const metrics = {
    repo: options.repo,
    source_run_id: options.runId,
    items: [{ repo: options.repo, source_run_id: options.runId, period: "2025-02" }]
  };
  assert.equal(isMetricsDocumentFor(metrics, options), true);
  assert.equal(isMetricsDocumentFor({
    ...metrics,
    items: [{ ...metrics.items[0], period: "2025-03" }]
  }, options), false);
  assert.equal(isMetricsDocumentFor({ ...metrics, source_run_id: "other-run" }, options), false);
});

test("coverage card labels preserve unknown status for legacy or malformed rows", () => {
  assert.equal(coverageStatusLabel("full"), "完整");
  assert.equal(coverageStatusLabel("partial"), "部分");
  assert.equal(coverageStatusLabel("missing"), "缺少覆盖");
  assert.equal(coverageStatusLabel("unknown"), "未知");
  assert.equal(coverageStatusLabel(undefined), "未知");
  assert.equal(coverageStatusLabel("unexpected"), "未知");
});

test("run-list platform limitations are sanitized and remain independent of run items", () => {
  assert.deepEqual(platformLimitationsFromResponse({
    items: [],
    platform_limitations: [" MySQL does not support v2 results ", "", null, 5, "MySQL does not support v2 results"]
  }), ["MySQL does not support v2 results"]);
  assert.deepEqual(platformLimitationsFromResponse({ items: [] }), []);
  assert.deepEqual(platformLimitationsFromResponse({ platform_limitations: "unavailable" }), []);
});

test("coverage evidence translates known codes and never exposes unknown implementation keys", () => {
  for (const code of [
    "source_metadata_unavailable",
    "observed_months_do_not_prove_requested_window",
    "scope_limited_to_supported_resources",
    "partial_month_window",
    "outside_requested_window",
    "invalid_records_excluded",
    "no_materialized_metrics",
    "collector_filtered_records",
    "collection_records_excluded",
    "duplicate_records_removed",
    "source_incomplete",
    "resource_unavailable",
    "collection_incomplete",
    "actor_identity_incomplete",
    "required_input_unavailable"
  ]) {
    const label = coverageEvidenceLabel(code);
    assert.ok(label.length > 0);
    assert.equal(label.includes(code), false);
  }

  assert.equal(
    coverageEvidenceLabel({ code: "invalid_records_excluded", resource: "issues", count: 7 }),
    "Issue，数量 7：无效记录已从结果中排除。"
  );
  assert.equal(
    coverageEvidenceLabel({ code: "future_internal_code", resource: "future_resource", count: 0 }),
    "相关资源，数量 0：存在未分类的覆盖说明。"
  );
  assert.equal(coverageEvidenceLabel({ code: "future_internal_code" }).includes("future_internal_code"), false);
  assert.equal(coverageEvidenceLabel({ code: "resource_unavailable", resource: "issues" }),
    "Issue：来源未提供该资源，无法进行完整性核验。");
  assert.equal(coverageEvidenceLabel("source_incomplete"),
    "来源覆盖受限，请查看资源和身份说明。");
  assert.equal(coverageEvidenceLabel({ code: "collection_incomplete", resource: "pull_requests" }, "MR"),
    "MR：来源仅返回部分数据，采集结果不完整。");
  assert.equal(coverageEvidenceLabel({ code: "actor_identity_incomplete", resource: "commits",
    reason: "stable_actor_id_unavailable" }),
  "提交：稳定用户标识不可用。贡献者稳定身份信息不完整，可能影响贡献者去重。");
  assert.equal(coverageEvidenceLabel({ code: "required_input_unavailable", resource: "metrics" }),
    "相关资源：评分所需输入不可用，无法完整计算该月结果。");
  const unsafeReason = coverageEvidenceLabel({ code: "resource_unavailable", reason: "token=do-not-display" });
  assert.match(unsafeReason, /来源未提供该资源/);
  assert.doesNotMatch(unsafeReason, /token=do-not-display/);
});

test("coverage resource and stage statuses have human-readable fallbacks", () => {
  assert.equal(coverageResourceLabel("pull_requests"), "Pull Request");
  assert.equal(coverageEvidenceLabel({ code: "invalid_records_excluded", resource: "pull_requests" }, "MR"),
    "MR：无效记录已从结果中排除。");
  assert.equal(coverageResourceLabel("future_resource"), "相关资源");
  assert.equal(coverageStageStatusLabel("success"), "成功");
  assert.equal(coverageStageStatusLabel("complete"), "完整");
  assert.equal(coverageStageStatusLabel("incomplete"), "不完整");
  assert.equal(coverageStageStatusLabel("unavailable"), "不可用");
  assert.equal(coverageStageStatusLabel("future_stage"), "未知");
});

test("coverage window status is distinct from overall coverage status", () => {
  assert.equal(coverageWindowStatusLabel("full"), "窗口完整");
  assert.equal(coverageWindowStatusLabel("partial"), "窗口部分覆盖");
  assert.equal(coverageWindowStatusLabel("missing"), "窗口缺少覆盖");
  assert.equal(coverageWindowStatusLabel("unknown"), "窗口完整性未知");
  assert.equal(coverageWindowStatusLabel("future_status"), "窗口完整性未知");
});

test("v2 coverage resources label collection outcomes and retain filtered and skipped counts", () => {
  assert.deepEqual(coverageResourceRows({
    pull_requests: {
      collection: { status: "incomplete", page_count: 2, fetched: 5, written: 3, skipped: 2 },
      processing: { status: "success", input_records: 5, written: 3, invalid: 0, duplicates: 0, filtered: 2, skipped: 0 }
    },
    commits: {
      collection: { status: "unavailable", fetched: 0, skipped: 0 },
      processing: { status: "success", input_records: 0, written: 0, filtered: 0, skipped: 0 }
    }
  }, "MR"), [
    {
      key: "pull_requests",
      label: "MR",
      detail: "采集 不完整（页 2，获取 5，写入 3，跳过 2）；处理 成功（输入 5，写入 3，无效 0，重复 0，过滤 2，跳过 0）"
    },
    {
      key: "commits",
      label: "提交",
      detail: "采集 不可用（获取 0，跳过 0）；处理 成功（输入 0，写入 0，过滤 0，跳过 0）"
    }
  ]);
  assert.deepEqual(coverageResourceRows({ issues: { collection: { status: "complete", fetched: 1 } } }), [
    { key: "issues", label: "Issue", detail: "采集 完整（获取 1）" }
  ]);
});

test("score explanation identities require matching run, model and selected months", () => {
  const options = {
    repo: "pallets/flask",
    runId: "run-001",
    modelId: "baseline-v1",
    startPeriod: "2025-02",
    endPeriod: "2025-03"
  };
  const health = {
    repo: options.repo,
    source_run_id: options.runId,
    model: { name: options.modelId },
    periods: [{ period: "2025-02" }, { period: "2025-03" }]
  };
  const explanation = {
    version: 1,
    repo: options.repo,
    source_run_id: options.runId,
    model_id: options.modelId,
    configuration_source: "embedded",
    periods: [{ period: "2025-02" }, { period: "2025-03" }]
  };

  assert.equal(isHealthDocumentFor(health, options), true);
  assert.equal(isHealthDocumentFor({ ...health, model: { name: "calibrated-v1" } }, options), false);
  assert.equal(isHealthDocumentFor({ ...health, periods: [{ period: "2025-04" }] }, options), false);
  assert.equal(isHealthExplanationFor(explanation, { ...options, healthPeriods: health.periods }), true);
  assert.equal(isHealthExplanationFor({ ...explanation, model_id: "calibrated-v1" }, options), false);
  assert.equal(isHealthExplanationFor({ ...explanation, source_run_id: "other-run" }, options), false);
  assert.equal(
    isHealthExplanationFor({ ...explanation, periods: [{ period: "2025-04" }] }, options),
    false
  );
  assert.equal(
    isHealthExplanationFor({ ...explanation, periods: [{ period: "2025-02" }] }, {
      ...options,
      healthPeriods: health.periods
    }),
    false
  );
});

test("health explanation reason codes become Chinese and optional health 404 remains distinct", () => {
  assert.equal(scoreExplanationMessage("stored_score_mismatch"), "保存的总分与模型重算结果不一致。");
  assert.equal(scoreExplanationMessage("future_internal_reason"), "该月无法按保存的指标和模型参数重建评分解释。");
  assert.equal(scoreExplanationMessage("此月没有足够数据。"), "此月没有足够数据。");
  assert.equal(isOptionalHealthNotFound({ status: 404 }), true);
  assert.equal(isOptionalHealthNotFound({ status: 500 }), false);
});

function selectionFixture(initialKey = "") {
  const state = {
    selectedKey: initialKey,
    runs: [],
    details: null,
    error: "",
    listError: "",
    monthRange: "",
    resetCount: 0
  };
  const controller = createRunSelectionController({
    getSelectedKey: () => state.selectedKey,
    setSelectedKey: (key) => { state.selectedKey = key; },
    resetDetails: () => {
      state.details = null;
      state.error = "";
      state.monthRange = "";
      state.resetCount += 1;
    }
  });
  return { controller, state };
}

function selectionRun(id) {
  return { repo: "owner/repo", source_run_id: id };
}

test("v2 run selection is scoped by repository ID and run ID", () => {
  const firstIdentity = {
    platform: "gitlab",
    instance_url: "https://gitlab.example.edu/gitlab",
    remote_id: "301",
    path: "group/subgroup/project",
    visibility: "private",
    repository_id: "repository-gitlab-a"
  };
  const first = {
    schema_version: 2,
    repo: "group/project",
    source_run_id: "run-001",
    repository_identity: firstIdentity
  };
  const samePathOtherInstance = {
    ...first,
    repository_identity: { ...firstIdentity, repository_id: "repository-gitlab-b" }
  };

  assert.notEqual(runIdentity(first), runIdentity(samePathOtherInstance));
  assert.equal(runIdentity(first), repositoryRunKey("repository-gitlab-a", "run-001"));
  assert.equal(runIdentity({ ...first, repository_identity: {} }), "");
  assert.equal(isV2RepositoryIdentity(firstIdentity), true);
  assert.equal(sameRepositoryIdentity(firstIdentity, { ...firstIdentity, path: "other/project" }), false);
  assert.match(runDisplayLabel(first), /GitLab · https:\/\/gitlab\.example\.edu\/gitlab/);
  assert.equal(repositoryRunKey(" repository-a ", " run-001 "), repositoryRunKey("repository-a", "run-001"));
  assert.notEqual(repositoryRunKey("repository::a", "run-1"), repositoryRunKey("repository", "a::run-1"));
});


test("v2 result validation preserves repository identity and nullable coverage semantics", () => {
  const repositoryIdentity = {
    platform: "gitlab",
    instance_url: "https://gitlab.example.edu/gitlab",
    remote_id: "301",
    path: "group/subgroup/project",
    visibility: "private",
    repository_id: "repository-gitlab-a"
  };
  const options = {
    repo: "group/subgroup/project",
    runId: "run-001",
    repositoryId: repositoryIdentity.repository_id,
    repositoryIdentity,
    startPeriod: "2025-01",
    endPeriod: "2025-02"
  };
  const coverage = {
    schema_version: 2,
    version: 2,
    repository_identity: repositoryIdentity,
    repo: options.repo,
    source_run_id: options.runId,
    requested_window: null,
    status: "partial",
    periods: [{
      period: "2025-01",
      window_status: "partial",
      status: "partial",
      has_metrics: false,
      reasons: ["resource_incomplete"]
    }]
  };
  const metrics = {
    schema_version: 2,
    repository_identity: repositoryIdentity,
    repo: options.repo,
    source_run_id: options.runId,
    items: [{
      schema_version: 2,
      repository_id: options.repositoryId,
      repo: options.repo,
      source_run_id: options.runId,
      period: "2025-02",
      commit_count: 0,
      pr_merged_count: null
    }]
  };
  const health = {
    schema_version: 2,
    repository_identity: repositoryIdentity,
    repo: options.repo,
    source_run_id: options.runId,
    model: { name: "baseline-v1" },
    periods: [{ period: "2025-02" }]
  };
  const explanation = {
    schema_version: 2,
    repository_identity: repositoryIdentity,
    version: 2,
    repo: options.repo,
    source_run_id: options.runId,
    model_id: "baseline-v1",
    configuration_source: "embedded",
    periods: [{ period: "2025-02" }]
  };

  assert.equal(isCoverageDocumentFor(coverage, options), true);
  assert.equal(isCoverageDocumentFor({ ...coverage, version: 1 }, options), false);
  assert.equal(isMetricsDocumentFor(metrics, options), true);
  assert.equal(isMetricsDocumentFor({
    ...metrics,
    items: [{ ...metrics.items[0], repository_id: "another-repository" }]
  }, options), false);
  assert.equal(isHealthDocumentFor(health, { ...options, modelId: "baseline-v1" }), true);
  assert.equal(isHealthExplanationFor(explanation, { ...options, modelId: "baseline-v1" }), true);
  assert.equal(isHealthExplanationFor({ ...explanation, version: 1 }, { ...options, modelId: "baseline-v1" }), false);
  assert.equal(isHealthDocumentFor({ ...health, repository_identity: { ...repositoryIdentity, path: "other/project" } }, {
    ...options,
    modelId: "baseline-v1"
  }), false);
});

function deferred() {
  let resolve;
  const promise = new Promise((done) => { resolve = done; });
  return { promise, resolve };
}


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

test("same-run list refresh keeps current details and month selection unless loading is requested", async () => {
  const { controller, state } = selectionFixture("owner/repo::A");
  await controller.load("owner/repo::A", async () => ({ identity: "A" }), (details) => {
    state.details = details;
  });
  state.monthRange = "2024-01..2024-03";
  const resetsBeforeRefresh = state.resetCount;

  const refreshOnly = controller.reconcile([selectionRun("A")], { loadSelection: false });
  assert.equal(refreshOnly.changed, false);
  assert.equal(refreshOnly.shouldLoad, false);
  assert.equal(refreshOnly.hadCurrentDetails, true);
  assert.deepEqual(state.details, { identity: "A" });
  assert.equal(state.monthRange, "2024-01..2024-03");
  assert.equal(state.resetCount, resetsBeforeRefresh);

  const refreshDetails = controller.reconcile([selectionRun("A")]);
  assert.equal(refreshDetails.shouldLoad, true);
  assert.equal(refreshDetails.hadCurrentDetails, true);
  assert.deepEqual(state.details, { identity: "A" });
  assert.equal(state.monthRange, "2024-01..2024-03");
});

test("selection reconciliation clears empty/failure state and reloads the matching run after recovery", async () => {
  const { controller, state } = selectionFixture("owner/repo::A");
  await controller.load("owner/repo::A", async () => ({ identity: "A" }), (details) => {
    state.details = details;
  });
  state.error = "A failed health detail";
  state.monthRange = "2024-02..2024-05";

  const empty = controller.reconcile([], { loadSelection: false });
  assert.equal(empty.key, "");
  assert.equal(empty.shouldLoad, false);
  assert.equal(state.selectedKey, "");
  assert.equal(state.details, null);
  assert.equal(state.error, "");
  assert.equal(state.monthRange, "");

  const restored = controller.reconcile([selectionRun("B")], { loadSelection: false });
  assert.equal(restored.key, "owner/repo::B");
  assert.equal(restored.shouldLoad, true);
  await controller.load(restored.key, async () => ({ identity: "B" }), (details) => {
    state.details = details;
  });
  assert.deepEqual(state.details, { identity: "B" });

  state.error = "transient list failure";
  controller.invalidate();
  assert.equal(state.selectedKey, "owner/repo::B");
  assert.equal(state.details, null);
  assert.equal(state.error, "");
  const retry = controller.reconcile([selectionRun("B")], { loadSelection: false });
  assert.equal(retry.changed, false);
  assert.equal(retry.shouldLoad, true);
  assert.equal(retry.hadCurrentDetails, false);
});

test("list failure resets details before preserving the visible error and retry loads the fallback run", async () => {
  const { controller, state } = selectionFixture("owner/repo::A");
  state.runs = [selectionRun("A")];
  const apply = (details) => { state.details = details; };
  await controller.load("owner/repo::A", async () => ({ identity: "A" }), apply);
  const pendingA = deferred();
  const oldARequest = controller.load("owner/repo::A", () => pendingA.promise, apply);

  state.runs = [];
  controller.failList(() => {
    state.listError = "列表读取失败";
    state.error = state.listError;
  });
  assert.deepEqual(state.runs, []);
  assert.equal(state.details, null);
  assert.equal(state.selectedKey, "owner/repo::A");
  assert.equal(state.listError, "列表读取失败");
  assert.equal(state.error, "列表读取失败");

  pendingA.resolve({ identity: "A-late" });
  assert.equal((await oldARequest).status, "stale");
  assert.equal(state.details, null);
  assert.equal(state.error, "列表读取失败");

  state.runs = [selectionRun("B")];
  state.listError = "";
  state.error = "";
  const retry = controller.reconcile(state.runs, { loadSelection: false });
  assert.equal(retry.key, "owner/repo::B");
  assert.equal(retry.shouldLoad, true);
  await controller.load(retry.key, async () => ({ identity: "B" }), apply);
  assert.equal(state.listError, "");
  assert.equal(state.error, "");
  assert.deepEqual(state.details, { identity: "B" });
});

test("a refresh that replaces displayed A with B clears A state and discards pending A details", async () => {
  const { controller, state } = selectionFixture("owner/repo::A");
  const apply = (details) => { state.details = details; };
  await controller.load("owner/repo::A", async () => ({ identity: "A" }), apply);
  state.error = "A health detail failed";
  state.monthRange = "2024-01..2024-05";
  const pendingA = deferred();
  const oldARequest = controller.load("owner/repo::A", () => pendingA.promise, apply);

  const refresh = controller.reconcile([selectionRun("B")], { loadSelection: false });
  assert.equal(refresh.key, "owner/repo::B");
  assert.equal(refresh.changed, true);
  assert.equal(refresh.shouldLoad, true);
  assert.equal(state.selectedKey, "owner/repo::B");
  assert.equal(state.details, null);
  assert.equal(state.error, "");
  assert.equal(state.monthRange, "");

  await controller.load(refresh.key, async () => ({ identity: "B" }), apply);
  pendingA.resolve({ identity: "A" });
  assert.equal((await oldARequest).status, "stale");
  assert.equal(state.selectedKey, "owner/repo::B");
  assert.deepEqual(state.details, { identity: "B" });
});

test("late coverage and score explanations from the previous month range are discarded", async () => {
  const key = "owner/repo::A";
  const { controller, state } = selectionFixture(key);
  state.runs = [selectionRun("A")];
  const apply = (details) => { state.details = details; };
  const january = deferred();
  const januaryLoad = controller.load(key, () => january.promise, apply);
  const februaryPayload = {
    range: "2025-02..2025-02",
    coverage: { periods: [{ period: "2025-02", status: "full" }] },
    explanation: { periods: [{ period: "2025-02", score: 81 }] }
  };
  const februaryLoad = controller.load(key, async () => februaryPayload, apply);

  await februaryLoad;
  january.resolve({
    range: "2025-01..2025-01",
    coverage: { periods: [{ period: "2025-01", status: "partial" }] },
    explanation: { periods: [{ period: "2025-01", score: 20 }] }
  });

  assert.equal((await januaryLoad).status, "stale");
  assert.deepEqual(state.details, februaryPayload);
});

test("late A and B detail responses cannot replace the currently selected C run", async () => {
  const { controller, state } = selectionFixture("owner/repo::A");
  const a = deferred();
  const b = deferred();
  const c = deferred();
  const apply = (details) => { state.details = details; };

  const requestA = controller.load("owner/repo::A", () => a.promise, apply);
  controller.select("owner/repo::B");
  const requestB = controller.load("owner/repo::B", () => b.promise, apply);
  controller.select("owner/repo::C");
  const requestC = controller.load("owner/repo::C", () => c.promise, apply);

  c.resolve({ identity: "C" });
  assert.equal((await requestC).status, "success");
  a.resolve({ identity: "A" });
  b.resolve({ identity: "B" });
  assert.equal((await requestA).status, "stale");
  assert.equal((await requestB).status, "stale");
  assert.equal(state.selectedKey, "owner/repo::C");
  assert.deepEqual(state.details, { identity: "C" });
});

test("stale workspace run-list lookups cannot reclaim a newer explicit selection", () => {
  const { controller, state } = selectionFixture("owner/repo::A");
  const firstOpenLookup = controller.beginListRequest();
  const newerOpenLookup = controller.beginListRequest();
  const firstResult = { status: "success", requestId: firstOpenLookup };
  const newerResult = { status: "success", requestId: newerOpenLookup };

  assert.equal(controller.isCurrentListResult(firstResult), false);
  assert.equal(controller.isCurrentListResult(newerResult), true);
  if (controller.isCurrentListResult(newerResult)) {
    controller.reconcile([selectionRun("B")], {
      preferredKey: "owner/repo::B",
      loadSelection: false,
      deferSelectionLoad: true
    });
  }
  const pendingPreferredB = controller.beginListRequest();
  controller.invalidateListRequests();
  controller.select("owner/repo::A", { force: true });
  const latePreferredB = { status: "success", requestId: pendingPreferredB };

  assert.equal(controller.isCurrentListResult(latePreferredB), false);
  if (controller.isCurrentListResult(latePreferredB)) {
    controller.reconcile([selectionRun("B")], {
      preferredKey: "owner/repo::B",
      loadSelection: false,
      deferSelectionLoad: true
    });
  }
  assert.equal(state.selectedKey, "owner/repo::A");
});

test("deferred workspace selection skips reconciliation load and explicit open loads once", async () => {
  const { controller, state } = selectionFixture("owner/repo::A");
  const selection = controller.reconcile([selectionRun("B")], {
    preferredKey: "owner/repo::B",
    loadSelection: false,
    deferSelectionLoad: true
  });
  assert.equal(selection.key, "owner/repo::B");
  assert.equal(selection.changed, true);
  assert.equal(selection.shouldLoad, false);

  controller.select(selection.key, { force: true });
  let requestCount = 0;
  await controller.load(selection.key, async () => {
    requestCount += 1;
    return { identity: "B" };
  }, (details) => { state.details = details; });
  assert.equal(requestCount, 1);
  assert.deepEqual(state.details, { identity: "B" });
});

test("workspace reconciliation reports one success only after both current reads succeed", async () => {
  let successNotices = 0;
  let failureNotices = 0;
  const outcome = await reconcileWorkspaceRefresh({
    loadRuns: async () => ({ status: "success", isCurrent: () => true }),
    loadWorkspace: async () => ({ status: "success", isCurrent: () => true }),
    isCurrent: () => true,
    onSuccess: () => { successNotices += 1; },
    onFailure: () => { failureNotices += 1; }
  });

  assert.equal(outcome.status, "success");
  assert.equal(successNotices, 1);
  assert.equal(failureNotices, 0);
});

test("workspace reconciliation keeps each concrete failure visible and never reports success", async () => {
  const cases = [
    {
      runs: { status: "error", message: "运行清单暂不可用" },
      workspace: { status: "success" },
      sources: ["runs"]
    },
    {
      runs: { status: "success" },
      workspace: { status: "error", message: "工作区状态暂不可用" },
      sources: ["workspace"]
    },
    {
      runs: { status: "error", message: "运行清单暂不可用" },
      workspace: { status: "error", message: "工作区状态暂不可用" },
      sources: ["runs", "workspace"]
    }
  ];

  for (const scenario of cases) {
    let successNotices = 0;
    let recovery = "reconcile";
    let actionError = "";
    const outcome = await reconcileWorkspaceRefresh({
      loadRuns: async () => scenario.runs,
      loadWorkspace: async () => scenario.workspace,
      onSuccess: () => { successNotices += 1; },
      onFailure: (errors) => {
        actionError = errors.map(({ source, message }) => `${source}:${message}`).join("|");
        recovery = "reconcile";
      }
    });

    assert.equal(outcome.status, "error");
    assert.deepEqual(outcome.errors.map(({ source }) => source), scenario.sources);
    assert.equal(successNotices, 0);
    assert.equal(recovery, "reconcile");
    assert.ok(actionError);
  }
});

test("cancelled and stale reconciliation results do not clear recovery or report success", async () => {
  for (const status of ["cancelled", "stale"]) {
    let successNotices = 0;
    let failureNotices = 0;
    const outcome = await reconcileWorkspaceRefresh({
      loadRuns: async () => ({ status }),
      loadWorkspace: async () => ({ status: "success" }),
      onSuccess: () => { successNotices += 1; },
      onFailure: () => { failureNotices += 1; }
    });
    assert.equal(outcome.status, "stale");
    assert.equal(successNotices, 0);
    assert.equal(failureNotices, 0);
  }
});

test("a list result becomes stale if a newer list refresh starts while workspace status is pending", async () => {
  let currentList = true;
  const workspaceResponse = deferred();
  let successNotices = 0;
  const pending = reconcileWorkspaceRefresh({
    loadRuns: async () => ({ status: "success", isCurrent: () => currentList }),
    loadWorkspace: () => workspaceResponse.promise,
    onSuccess: () => { successNotices += 1; }
  });

  currentList = false;
  workspaceResponse.resolve({ status: "success", isCurrent: () => true });
  const outcome = await pending;
  assert.equal(outcome.status, "stale");
  assert.equal(successNotices, 0);
});

test("late paired success and failure cannot overwrite the current reconciliation", async () => {
  let refreshSerial = 0;
  const beginRefresh = () => {
    const requestId = ++refreshSerial;
    return { isCurrent: () => requestId === refreshSerial };
  };
  const oldSuccessRuns = deferred();
  const oldSuccessWorkspace = deferred();
  const oldFailureRuns = deferred();
  const oldFailureWorkspace = deferred();
  let actionError = "导入结果待核对";
  let recovery = "reconcile";
  let actionMessage = "";
  let successNotices = 0;
  let failureNotices = 0;

  const oldSuccessAttempt = beginRefresh();
  const lateSuccess = reconcileWorkspaceRefresh({
    loadRuns: () => oldSuccessRuns.promise,
    loadWorkspace: () => oldSuccessWorkspace.promise,
    isCurrent: oldSuccessAttempt.isCurrent,
    onSuccess: () => {
      successNotices += 1;
      actionMessage = "旧请求成功";
      actionError = "";
      recovery = "";
    },
    onFailure: () => { failureNotices += 1; }
  });
  const oldFailureAttempt = beginRefresh();
  const lateFailure = reconcileWorkspaceRefresh({
    loadRuns: () => oldFailureRuns.promise,
    loadWorkspace: () => oldFailureWorkspace.promise,
    isCurrent: oldFailureAttempt.isCurrent,
    onSuccess: () => {
      successNotices += 1;
      actionMessage = "旧失败批次的成功";
      actionError = "";
      recovery = "";
    },
    onFailure: (errors) => {
      failureNotices += 1;
      actionError = errors.map(({ message }) => message).join("；");
      recovery = "reconcile";
    }
  });

  const currentAttempt = beginRefresh();
  const current = await reconcileWorkspaceRefresh({
    loadRuns: async () => ({ status: "success" }),
    loadWorkspace: async () => ({ status: "success" }),
    isCurrent: currentAttempt.isCurrent,
    onSuccess: () => {
      successNotices += 1;
      actionMessage = "当前请求已核对";
      actionError = "";
      recovery = "";
    },
    onFailure: () => { failureNotices += 1; }
  });
  assert.equal(current.status, "success");

  oldSuccessRuns.resolve({ status: "success" });
  oldSuccessWorkspace.resolve({ status: "success" });
  oldFailureRuns.resolve({ status: "success" });
  oldFailureWorkspace.resolve({ status: "error", message: "迟到的旧状态错误" });
  const [successResult, failureResult] = await Promise.all([lateSuccess, lateFailure]);

  assert.equal(successResult.status, "stale");
  assert.equal(failureResult.status, "stale");
  assert.equal(successNotices, 1);
  assert.equal(failureNotices, 0);
  assert.equal(actionMessage, "当前请求已核对");
  assert.equal(actionError, "");
  assert.equal(recovery, "");
});

test("manual retry after refresh failure repeats only the two reads before clearing recovery", async () => {
  const calls = [];
  let recovery = "reconcile";
  let actionError = "旧读取失败";
  let successNotices = 0;
  const runFailure = await reconcileWorkspaceRefresh({
    loadRuns: async () => {
      calls.push("runs");
      return { status: "error", message: "运行清单暂不可用" };
    },
    loadWorkspace: async () => {
      calls.push("workspace");
      return { status: "success" };
    },
    onFailure: (errors) => { actionError = errors[0].message; }
  });
  assert.equal(runFailure.status, "error");
  assert.equal(recovery, "reconcile");
  assert.equal(actionError, "运行清单暂不可用");

  const retry = await reconcileWorkspaceRefresh({
    loadRuns: async () => {
      calls.push("runs");
      return { status: "success", isCurrent: () => true };
    },
    loadWorkspace: async () => {
      calls.push("workspace");
      return { status: "success", isCurrent: () => true };
    },
    onSuccess: () => {
      actionError = "";
      recovery = "";
      successNotices += 1;
    }
  });
  assert.equal(retry.status, "success");
  assert.equal(actionError, "");
  assert.equal(recovery, "");
  assert.equal(successNotices, 1);
  assert.deepEqual(calls, ["runs", "workspace", "runs", "workspace"]);
});

test("workspace action gate shows task copy only for positive counts and blocks both actions otherwise", () => {
  const actionOptions = { previewCanImport: true, workspaceSelectionPending: true };
  const activeCases = [
    { queued: 2, running: 0, can_import: false, expected: "等待 2 个、运行 0 个。" },
    { queued: 0, running: 3, can_import: true, expected: "等待 0 个、运行 3 个。" }
  ];

  for (const jobs of activeCases) {
    const gate = workspaceActionGate({ jobs }, actionOptions);
    assert.equal(gate.kind, "active-jobs");
    assert.equal(gate.allowed, false);
    assert.equal(gate.canConfirmImport, false);
    assert.equal(gate.canActivateWorkspace, false);
    assert.ok(gate.message.includes(jobs.expected));
  }

  const locked = workspaceActionGate({ jobs: { queued: 0, running: 0, can_import: false } }, actionOptions);
  assert.equal(locked.kind, "blocked");
  assert.equal(locked.canConfirmImport, false);
  assert.equal(locked.canActivateWorkspace, false);
  assert.ok(!locked.message.includes("任务尚未结束"));
  assert.ok(locked.message.includes("刷新工作区状态"));
  assert.ok(locked.message.includes("现有恢复指引"));

  const jobReadFailure = workspaceActionGate({
    jobs: { queued: 0, running: 0, can_import: false }
  }, {
    ...actionOptions,
    error: "任务状态读取失败"
  });
  assert.equal(jobReadFailure.kind, "unavailable");
  assert.equal(jobReadFailure.canConfirmImport, false);
  assert.equal(jobReadFailure.canActivateWorkspace, false);
  assert.ok(jobReadFailure.message.includes("任务状态读取失败"));
  assert.ok(!jobReadFailure.message.includes("任务尚未结束"));
});

test("workspace refresh preserves blocked recovery and enables both actions only after a ready status", () => {
  const actionOptions = { previewCanImport: true, workspaceSelectionPending: true };
  const blocked = workspaceActionGate({ jobs: { queued: 0, running: 0, can_import: false } }, actionOptions);
  let recovery = "workspace";
  const blockedEffect = workspaceStatusRefreshEffect(blocked, recovery);
  assert.equal(blockedEffect.clearRecovery, false);
  assert.equal(blockedEffect.error, blocked.message);
  assert.equal(recovery, "workspace");
  assert.equal(blocked.canConfirmImport, false);
  assert.equal(blocked.canActivateWorkspace, false);

  const ready = workspaceActionGate({ jobs: { queued: 0, running: 0, can_import: true } }, actionOptions);
  const readyEffect = workspaceStatusRefreshEffect(ready, recovery);
  assert.equal(readyEffect.clearRecovery, true);
  recovery = "";
  assert.equal(ready.canConfirmImport, true);
  assert.equal(ready.canActivateWorkspace, true);

  const uncertainReconcile = workspaceStatusRefreshEffect(ready, "reconcile");
  assert.equal(uncertainReconcile.clearRecovery, false);
  assert.equal(uncertainReconcile.error, null);
});


test("retry options show page resume only for page-resume jobs", async () => {
  const { readFile } = await import("node:fs/promises");
  const { compile, createSSRApp } = await import("vue");
  const { renderToString } = await import("@vue/server-renderer");
  const source = await readFile(new URL("../src/components/WorkspacePanel.vue", import.meta.url), "utf8");
  const start = source.indexOf('<div v-if="canRetryJob(job)" class="workspace-reuse-options">');
  const end = source.indexOf('<div class="workspace-job-actions">', start);
  assert.ok(start >= 0 && end > start);
  const render = compile(source.slice(start, end));
  async function options(pageResume) {
    const app = createSSRApp({
      data: () => ({ job: { job_id: "job", request: { page_resume_v2: pageResume } },
        busyJobId: "", reuseChoices: {}, resumeChoices: {}, reuseLoading: {}, reuseErrors: {}, reusePreviews: {} }),
      methods: { canRetryJob: () => true, loadReusePreview: () => {} }, render
    });
    return renderToString(app);
  }
  const resumed = await options(true);
  assert.match(resumed, /从已保存的采集页面续传/);
  assert.match(resumed, /已开始采集的仓库缺少有效检查点会失败/);
  assert.match(resumed, /尚未开始的仓库从头采集/);
  assert.doesNotMatch(resumed, /复用已完整资源|保留旧快照|复用会创建新运行/);
  const regular = await options(false);
  assert.match(regular, /复用已完整资源/);
  assert.doesNotMatch(regular, /从已保存的采集页面续传/);
});
