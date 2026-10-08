import test from "node:test";
import assert from "node:assert/strict";
import { generateDashboardExport, saveDashboardExport, METRIC_COLUMNS } from "../src/export.js";

function snapshot() {
  const repo = "示例/项目", runId = "run-1";
  const row = { repo, source_run_id: runId, period: "2026-01",
    period_start: "2026-01-01T00:00:00Z", period_end: "2026-02-01T00:00:00Z",
    ...Object.fromEntries(METRIC_COLUMNS.map(([key]) => [key, 0])) };
  row.pr_merge_rate = null;
  return { repo, runId, summary: { repo, source_run_id: runId, secret: "SHOULD_NOT_EXPORT" },
    metrics: { repo, source_run_id: runId, items: [row] }, health: null,
    calibratedHealth: null, coverage: { repo, source_run_id: runId, status: "unknown", periods: [{ period: row.period,
      status: "unknown", reasons: ['缺少"来源",信息\n请核对'] }] } };
}

// A parser independent of the writer proves quoting, comma/newline and null semantics.
function parseCsv(content) {
  const rows = [], row = [];
  let value = "", quoted = false;
  const text = content.replace(/^\ufeff/, "");
  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (quoted && ch === '"' && text[i + 1] === '"') { value += '"'; i += 1; }
    else if (ch === '"') quoted = !quoted;
    else if (!quoted && ch === ",") { row.push(value); value = ""; }
    else if (!quoted && ch === "\r" && text[i + 1] === "\n") {
      row.push(value); rows.push(row.splice(0)); value = ""; i += 1;
    } else value += ch;
  }
  return rows;
}

test("CSV round trip retains 13 metrics, UTF-8, zero, null and quoted reasons", () => {
  const artifact = generateDashboardExport("csv", snapshot());
  assert.ok(artifact.content.startsWith("\ufeff"));
  const [headers, values] = parseCsv(artifact.content);
  assert.equal(headers.length, values.length);
  const data = Object.fromEntries(headers.map((key, i) => [key, values[i]]));
  assert.equal(data.repo, "示例/项目");
  assert.equal(data.commit_count, "0");
  assert.equal(data.pr_merge_rate, "");
  assert.equal(data.baseline_v1_score, "");
  assert.deepEqual(JSON.parse(data.coverage_reasons_json), ['缺少"来源",信息\n请核对']);
  assert.ok(!artifact.content.includes("SHOULD_NOT_EXPORT"));
});

test("formula text is protected while genuine negative scores remain numeric", () => {
  const state = snapshot();
  state.runId = "=HYPERLINK(1)";
  state.summary.source_run_id = state.runId;
  state.metrics.source_run_id = state.runId;
  state.metrics.items[0].source_run_id = state.runId;
  state.coverage.source_run_id = state.runId;
  state.health = { repo: state.repo, source_run_id: state.runId, model: { name: "baseline-v1" },
    periods: [{ period: "2026-01", score: -0.1, components: {} }] };
  const [headers, values] = parseCsv(generateDashboardExport("csv", state).content);
  assert.equal(values[headers.indexOf("source_run_id")], "'=HYPERLINK(1)");
  assert.equal(values[headers.indexOf("baseline_v1_score")], "-0.1");
});

test("HTML escapes text, is standalone, and contains print and score evidence", () => {
  const state = snapshot();
  state.repo = '<img src=x onerror="alert(1)">/项目';
  state.summary.repo = state.repo;
  state.metrics.repo = state.repo;
  state.metrics.items[0].repo = state.repo;
  state.coverage.repo = state.repo;
  const report = generateDashboardExport("html", state);
  assert.ok(report.content.includes("&lt;img"));
  assert.ok(!report.content.includes("<img"));
  assert.ok(!report.content.includes("<script") && !report.content.includes("http://"));
  assert.ok(report.content.includes("@page") && report.content.includes("table-header-group"));
  assert.ok(report.content.includes("没有对应月度健康度成果"));
});

test("empty, stale, out of range and mixed model snapshots are refused", () => {
  const state = snapshot();
  assert.throws(() => generateDashboardExport("csv", { ...state, metrics: { items: [] } }));
  assert.throws(() => generateDashboardExport("csv", { ...state, runId: "different" }));
  assert.throws(() => generateDashboardExport("csv", { ...state, startPeriod: "2026-02" }));
  assert.throws(() => generateDashboardExport("html", { ...state,
    health: { repo: "other/repo", source_run_id: state.runId, periods: [] } }));
});

test("multi-month exports keep both models, embedded parameters and rounding evidence distinct", () => {
  const state = snapshot();
  const february = { ...state.metrics.items[0], period: "2026-02",
    period_start: "2026-02-01T00:00:00Z", period_end: "2026-03-01T00:00:00Z",
    commit_count: 4, pr_merge_rate: 0.5 };
  state.metrics.items.push(february);
  for (const [key, name, score, cap] of [
    ["health", "baseline-v1", 65.67, 10], ["calibratedHealth", "calibrated-v1", 42.5, 20]
  ]) {
    state[key] = { repo: state.repo, source_run_id: state.runId,
      model: { name, activity_caps: { commit_count: cap } },
      periods: state.metrics.items.map(row => ({ period: row.period, score,
        components: { activity: 75, collaboration: 55, responsiveness: null } })) };
  }
  state.healthExplanation = { repo: state.repo, source_run_id: state.runId,
    model_id: "baseline-v1", provisional: true, periods: state.metrics.items.map(row => ({
    period: row.period, available: true, contribution_sum: 65.666667, rounding_difference: 0.003333,
    components: [{ key: "activity", score: 75, configured_weight: 0.4,
      effective_weight: 0.533333, contribution: 40 }],
    inputs: [{ key: "commit_count", value: row.commit_count, unit: "count", cap: 10, rule: "cap" }]
  })) };
  const [headers, ...rows] = parseCsv(generateDashboardExport("csv", state).content);
  assert.equal(rows.length, 2);
  assert.equal(rows[1][headers.indexOf("commit_count")], "4");
  assert.equal(rows[1][headers.indexOf("baseline_v1_score")], "65.67");
  assert.equal(rows[1][headers.indexOf("calibrated_v1_score")], "42.5");
  assert.equal(JSON.parse(rows[0][headers.indexOf("calibrated_v1_model_parameters_json")])
    .activity_caps.commit_count, 20);
  assert.equal(rows[0][headers.indexOf("baseline_v1_rounding_difference")], "0.003333");
  assert.ok(generateDashboardExport("html", state).content.includes("贡献合计 65.666667"));
  assert.throws(() => generateDashboardExport("csv", { ...state,
    healthExplanation: { ...state.healthExplanation, model_id: "calibrated-v1" } }));
  assert.throws(() => generateDashboardExport("csv", { ...state,
    coverage: { ...state.coverage, source_run_id: "other-run" } }));
  assert.throws(() => generateDashboardExport("csv", { ...state,
    health: state.calibratedHealth, calibratedHealth: state.health,
    healthExplanation: null, calibratedExplanation: state.healthExplanation }));
  state.healthExplanation.non_scoring_metrics = [{ key: "pr_closed_count",
    label: "已关闭 PR 数", role: "合并率分母" }];
  state.coverage.limitations = [{ code: "invalid_records_excluded", resource: "issues", count: 3 }];
  const html = generateDashboardExport("html", state).content;
  assert.ok(html.includes("合并率分母") && html.includes("3"));
  assert.ok(!html.includes("[object Object]"));
});

test("native save preserves success/cancel/failure and never falls back after bridge failure", async () => {
  const artifact = generateDashboardExport("csv", snapshot());
  for (const status of ["saved", "cancelled", "failed"]) {
    const calls = [];
    const result = await saveDashboardExport(artifact, { bridge: { save_report: (...args) => {
      calls.push(args); return { status };
    } } });
    assert.equal(result.status, status);
    assert.deepEqual(calls[0], ["csv", artifact.filename, artifact.content]);
  }
  assert.equal((await saveDashboardExport(artifact, { bridge: {} })).status, "failed");
  assert.equal((await saveDashboardExport(artifact, { bridge: { save_report: () => {
    throw new Error("private path must not leak");
  } } })).status, "failed");
});
