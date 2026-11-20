import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse, compileScript, compileTemplate } from "@vue/compiler-sfc";
import { DIMENSIONS, makePayload, validateResponse, validateReleaseTiming, validateIssueMaintenance, describeIssueCohort } from "../src/proposalBatch.js";
const workspaceId = "workspace-" + "a".repeat(64);
const run = { repo: "owner/repo", source_run_id: "run-1", schema_version: 1 };
const dimensions = Object.fromEntries(DIMENSIONS.map(key => [key, { metric: "commit_count", direction: "lower", historyId: "synthetic", history: "0, 1.25" }]));
const args = { workspaceId, runs: [run], selected: ["owner/repo::run-1"], period: "2025-01", batchId: "sample", allowImputed: "no", dimensions };
test("release timing keeps an actual gap separate from absence of evidence", () => {
  const evidence = { basis: "published_at", observed_at: "2026-02-02T00:00:00Z", history_sha256: "a".repeat(64),
    period: "2026-01", latest_published_at: "2026-01-20T12:00:00Z", previous_published_at: "2025-12-25T00:00:00Z",
    days_since_latest_release: 11.5, latest_release_interval_days: 26.5, reason: null };
  assert.equal(validateReleaseTiming(evidence, ["2026-01"])[0].latest_release_interval_days, 26.5);
  assert.deepEqual(validateReleaseTiming(null, ["2026-01"]), [null]);
  assert.throws(() => validateReleaseTiming(undefined, ["2026-01"]), /发布时间证据/);
  assert.throws(() => validateReleaseTiming({ ...evidence, latest_published_at: "2026-02-01T00:00:00Z" }, ["2026-01"]), /发布时间证据/);
});
test("Issue history distinguishes observed zero, incomplete history and an absent record", () => {
  const period = "2025-01";
  const row = { period, issue_repository_closed_count: 0, issue_backlog_at_month_end: 0, reason: null };
  const evidence = { basis: "github_visible_issue_lifecycle_v1", repository_id: "42", observed_at: "2025-02-01T00:00:00Z",
    history_sha256: "b".repeat(64), status: "complete", reason: null, periods: [row] };
  assert.deepEqual(validateIssueMaintenance(evidence, [period]), [row]);
  const unknown = { period, issue_repository_closed_count: null, issue_backlog_at_month_end: null, reason: "capture_limit" };
  const incomplete = { ...evidence, status: "unavailable", reason: "capture_limit", periods: [unknown] };
  assert.deepEqual(validateIssueMaintenance(incomplete, [period]), [unknown]);
  assert.deepEqual(validateIssueMaintenance(null, [period]), [null]);
  assert.throws(() => validateIssueMaintenance({ ...incomplete, periods: [row] }, [period]), /Issue 历史证据/);
  assert.throws(() => validateIssueMaintenance(evidence, ["2025-02"]), /Issue 历史证据/);
});
test("Issue cohort preserves an observed zero response and verifies the rate denominator", () => {
  const period = "2026-03";
  const row = {
    period, issue_repository_closed_count: 1, issue_backlog_at_month_end: 0, reason: null,
    issue_cohort_close_rate: 0.5, issue_first_response_mean_days: 0,
    cohort: { opened: 2, pending: 0, closed: 1, responded: 1, unanswered: 1, unknown: 0,
      confirmed_mean_days: 0, reason: null, response_reason: null },
  };
  const evidence = {
    basis: "github_visible_issue_lifecycle_v1", repository_id: "42", observed_at: "2026-05-01T00:00:00Z",
    history_sha256: "b".repeat(64), status: "complete", reason: null,
    cohort_basis: { observation_days: 30, response_basis: "other_github_user_v1", comment_status: "complete", comment_reason: null },
    periods: [row],
  };
  assert.deepEqual(validateIssueMaintenance(evidence, [period]), [row]);
  assert.match(describeIssueCohort(row), /关闭 1 \/ 2 个（50%）.*平均 0 天/);
  assert.throws(() => validateIssueMaintenance({ ...evidence, periods: [{ ...row, issue_cohort_close_rate: 0.75 }] }, [period]), /Issue 历史证据/);
  assert.throws(() => validateIssueMaintenance({ ...evidence, periods: [{ ...row, issue_first_response_mean_days: null }] }, [period]), /Issue 历史证据/);
});
test("builds explicit selection and history without implicit policy", () => {
  const payload = makePayload(args);
  assert.deepEqual(payload.projects, [{ project_id: "project-1", schema_version: 1, run_id: "run-1", owner: "owner", repo: "repo" }]);
  assert.deepEqual(payload.dimensions.DA, { metrics: [{ metric: "commit_count", reverse: true, historical_values: [0, 1.25], historical_baseline_id: "synthetic" }] });
  assert.equal(payload.allow_imputed, false);
  assert.throws(() => makePayload({ ...args, allowImputed: "" }), /补零/);
  assert.throws(() => makePayload({ ...args, dimensions: { ...dimensions, DA: { metric: "commit_count", direction: "higher" } } }), /历史/);
  assert.throws(() => makePayload({ ...args, selected: ["missing"] }), /不可用/);
});
test("rejects stale workspace, wrong project and malformed responses", () => {
  const payload = makePayload(args);
  const project = { dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, { score: 1 }])) };
  const result = { period: payload.period, batch_id: payload.batch_id, projects: { "project-1": project }, sources: { "project-1": { commit_time_basis: "authored_with_committer_fallback" } } };
  assert.equal(validateResponse({ experimental: true, workspace_id: workspaceId, result }, payload), result);
  assert.throws(() => validateResponse({ experimental: true, workspace_id: "other", result }, payload));
  assert.throws(() => validateResponse({ experimental: true, workspace_id: workspaceId, result: { ...result, projects: {} } }, payload));
  assert.throws(() => validateResponse({ experimental: true, workspace_id: workspaceId, result: { ...result, projects: { "project-1": {} } } }, payload));
});
test("Vue panel compiles", () => {
  const source = readFileSync(new URL("../src/components/ProposalBatchPanel.vue", import.meta.url), "utf8");
  const parsed = parse(source, { filename: "ProposalBatchPanel.vue" });
  assert.deepEqual(parsed.errors, []);
  compileScript(parsed.descriptor, { id: "proposal" });
  assert.deepEqual(compileTemplate({ source: parsed.descriptor.template.content, filename: "ProposalBatchPanel.vue", id: "proposal" }).errors, []);
});

test("platform run identity is sent without a local path", async () => {
  const { runIdentity } = await import("../src/workspace.js");
  const platform = { repo: "team/repo", source_run_id: "run-2", schema_version: 2, repository_identity: { platform: "gitee", instance_url: "https://gitee.com", remote_id: "3", path: "team/repo", visibility: "public", repository_id: "gitee-" + "b".repeat(64) } };
  const payload = makePayload({ ...args, runs: [platform], selected: [runIdentity(platform)] });
  assert.deepEqual(payload.projects[0], { project_id: "project-1", schema_version: 2, run_id: "run-2", repository_id: platform.repository_identity.repository_id });
});


test("multiple indicators keep individual direction and baseline and reject duplicates", () => {
  const second = { metric: "issue_closed_median_days", direction: "higher", historyId: "days", history: "2,5" };
  const multi = { ...dimensions, DA: [dimensions.DA, second] };
  const payload = makePayload({ ...args, dimensions: multi });
  assert.deepEqual(payload.dimensions.DA.metrics[1], { metric: "issue_closed_median_days", reverse: false, historical_values: [2,5], historical_baseline_id: "days" });
  assert.throws(() => makePayload({ ...args, dimensions: { ...multi, DA: [dimensions.DA, dimensions.DA] } }), /不能重复/);
  assert.throws(() => makePayload({ ...args, dimensions: { ...multi, DA: [dimensions.DA, { ...second, history: "" }] } }), /第 2 项需要/);
  assert.throws(() => makePayload({ ...args, dimensions: { ...multi, DA: [] } }), /1 至/);
});

test("response accepts a matching multi-indicator structure and legacy single indicator", () => {
  const second = { metric: "issue_closed_median_days", direction: "higher", historyId: "days", history: "2,5" };
  const payload = makePayload({ ...args, dimensions: { ...dimensions, DA: [dimensions.DA, second] } });
  const projects = { "project-1": { dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, { metrics: payload.dimensions[key].metrics.map(item => ({ metric: item.metric, reverse: item.reverse, normalization: { original: null, quality: "missing_filled_zero", score: 0 } })) }])) } };
  const result = { period: payload.period, batch_id: payload.batch_id, projects, sources: { "project-1": { commit_time_basis: "authored_with_committer_fallback" } }, metric_selections: Object.fromEntries(DIMENSIONS.map(key => [key, { metrics: payload.dimensions[key].metrics }])), batch_parameters: Object.fromEntries(DIMENSIONS.map(key => [key, { metrics: payload.dimensions[key].metrics }])) };
  const response = { experimental: true, workspace_id: workspaceId, result };
  assert.equal(validateResponse(response, payload), result);
  projects['project-1'].dimensions.DA.metrics.pop();
  assert.throws(() => validateResponse(response, payload), /指标不匹配/);
  delete projects['project-1'].dimensions.DA.metrics;
  assert.throws(() => validateResponse(response, payload), /缺少多指标/);
});

test("daily commit frequency is selectable in a multi-metric batch", () => {
  const daily = { metric: "commit_frequency_per_day", direction: "higher", historyId: "daily", history: "0.1,0.5" };
  const payload = makePayload({ ...args, dimensions: { ...dimensions, DA: [dimensions.DA, daily] } });
  assert.equal(payload.dimensions.DA.metrics[1].metric, "commit_frequency_per_day");
  assert.deepEqual(payload.dimensions.DA.metrics[1].historical_values, [0.1, 0.5]);
});


test("commit time basis is mandatory only for selected commit metrics", () => {
  const payload = makePayload(args);
  const project = { dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, { score: 1 }])) };
  const result = { period: payload.period, batch_id: payload.batch_id, projects: {"project-1": project}, sources: {"project-1": {}} };
  const response = {experimental: true, workspace_id: workspaceId, result};
  assert.throws(() => validateResponse(response, payload), /口径/);
  result.sources["project-1"].commit_time_basis = "wrong";
  assert.throws(() => validateResponse(response, payload), /口径/);
  result.sources["project-1"].commit_time_basis = "committed_at";
  assert.equal(validateResponse(response, payload), result);
  const nonCommit = structuredClone(payload);
  for (const key of DIMENSIONS) nonCommit.dimensions[key].metrics[0].metric = "release_count";
  delete result.sources["project-1"].commit_time_basis;
  assert.equal(validateResponse(response, nonCommit), result);
});


test("rejects inherited-property pseudo bases and mixed project bases", async () => {
  const { commitTimeBasisLabel } = await import("../src/proposalBatch.js");
  assert.equal(commitTimeBasisLabel("__proto__"), null);
  assert.equal(commitTimeBasisLabel("constructor"), null);
  const payload = makePayload(args);
  payload.projects.push({ ...payload.projects[0], project_id: "project-2" });
  const dimensions = Object.fromEntries(DIMENSIONS.map(key => [key, { score: 1 }]));
  const result = { period: payload.period, batch_id: payload.batch_id, projects: { "project-1": { dimensions }, "project-2": { dimensions } }, sources: { "project-1": { commit_time_basis: "committed_at" }, "project-2": { commit_time_basis: "authored_with_committer_fallback" } } };
  assert.throws(() => validateResponse({ experimental: true, workspace_id: workspaceId, result }, payload), /不一致/);
  result.sources["project-2"].commit_time_basis = "__proto__";
  result.sources["project-1"].commit_time_basis = "__proto__";
  assert.throws(() => validateResponse({ experimental: true, workspace_id: workspaceId, result }, payload), /无效/);
});

test("active days requires consistent source evidence and commit time basis", () => {
  const payload = makePayload({ ...args, dimensions: { ...dimensions, DA: { ...dimensions.DA, metric: "active_development_days" } } });
  const project = { dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, { score: 1 }])) };
  const source = { commit_time_basis: "committed_at" };
  const result = { period: payload.period, batch_id: payload.batch_id, projects: { "project-1": project }, sources: { "project-1": source } };
  const response = { experimental: true, workspace_id: workspaceId, result };
  assert.throws(() => validateResponse(response, payload), /证据/);
  for (const [hash, provenance] of [[null, "producer_recorded_unverified"], ["A".repeat(64), "producer_recorded_unverified"], ["a".repeat(64), "unavailable"], [undefined, "unavailable"]]) {
    source.activity_days_sha256 = hash; source.activity_days_provenance = provenance;
    assert.throws(() => validateResponse(response, payload), /证据/);
  }
  source.activity_days_sha256 = null; source.activity_days_provenance = "unavailable";
  assert.equal(validateResponse(response, payload), result);
  source.activity_days_sha256 = "a".repeat(64); source.activity_days_provenance = "producer_recorded_unverified";
  assert.equal(validateResponse(response, payload), result);
  delete source.commit_time_basis;
  assert.throws(() => validateResponse(response, payload), /口径/);
});


test("single indicator shapes enforce active days evidence and commit basis", async () => {
  const { usesActiveDays, usesCommitMetrics } = await import("../src/proposalBatch.js");
  const days = { metric: "active_development_days", reverse: false };
  for (const entry of [days, { metrics: [days] }, [days]]) {
    assert.equal(usesActiveDays({ DA: entry }), true);
    assert.equal(usesCommitMetrics({ DA: entry }), true);
  }
  const payload = makePayload(args);
  payload.dimensions.DA = days;
  const project = { dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, { score: 1 }])) };
  const source = { commit_time_basis: "committed_at" };
  const result = { period: payload.period, batch_id: payload.batch_id, projects: { "project-1": project }, sources: { "project-1": source } };
  const response = { experimental: true, workspace_id: workspaceId, result };
  assert.throws(() => validateResponse(response, payload), /证据/);
  source.activity_days_sha256 = "x".repeat(64); source.activity_days_provenance = "producer_recorded_unverified";
  assert.throws(() => validateResponse(response, payload), /证据/);
  source.activity_days_sha256 = null; source.activity_days_provenance = "producer_recorded_unverified";
  assert.throws(() => validateResponse(response, payload), /证据/);
  source.activity_days_provenance = "unavailable";
  assert.equal(validateResponse(response, payload), result);
  delete source.commit_time_basis;
  assert.throws(() => validateResponse(response, payload), /口径/);
});


test("active day provenance labels are understandable", async () => {
  const { activeDaysProvenanceLabel } = await import("../src/proposalBatch.js");
  assert.equal(activeDaysProvenanceLabel("producer_recorded_unverified"), "生产记录、来源未认证");
  assert.equal(activeDaysProvenanceLabel("unavailable"), "无活跃日期证据");
  assert.equal(activeDaysProvenanceLabel("invalid"), "来源状态不可用");
});

import { validateCommitActivity, describeCommitActivity, commitActivityValue, usesCommitActivity } from "../src/proposalBatch.js";
test("commit activity preserves zero, unknown and rejects inconsistent evidence", () => {
  const row = { period: "2025-02", commit_count: 0, interval: { reason: "no_adjacent_commits", sample_count: 0, cross_month_count: 0, mean_days: null }, authors: { reason: "no_previous_authors", previous_period: "2025-01", previous_count: 0, current_count: 0, retained_count: 0, joined_count: 0, inactive_count: 0, retention_rate: null } };
  const evidence = { commit_time_basis: "committed_at", processed_commits_sha256: "a".repeat(64), periods: [row] };
  assert.equal(validateCommitActivity(evidence, [row.period], "committed_at")[0], row);
  assert.match(describeCommitActivity(row), /样本 0，跨月 0/);
  assert.equal(commitActivityValue(row, "commit_author_retention_rate"), null);
  assert.deepEqual(validateCommitActivity(null, [row.period], "committed_at"), [null]);
  assert.equal(usesCommitActivity({ DA: [{ metric: "commit_mean_interval_days" }] }), true);
  const bad = structuredClone(evidence); bad.periods[0].authors.retention_rate = 0;
  assert.throws(() => validateCommitActivity(bad, [row.period], "committed_at"));
  const unknown = structuredClone(evidence); unknown.periods[0].interval = { reason: "coverage_incomplete", sample_count: null, cross_month_count: null, mean_days: null }; unknown.periods[0].authors = { reason: "coverage_incomplete", previous_period: "2025-01", previous_count: null, current_count: null, retained_count: null, joined_count: null, inactive_count: null, retention_rate: null };
  assert.doesNotThrow(() => validateCommitActivity(unknown, [row.period], "committed_at"));
});
