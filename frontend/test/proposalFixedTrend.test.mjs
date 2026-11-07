import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse, compileScript, compileTemplate } from "@vue/compiler-sfc";
import { DIMENSIONS } from "../src/proposalBatch.js";
import { buildTrendSeries, makeTrendPayload, validateTrendResponse } from "../src/proposalFixedTrend.js";

const workspaceId = "workspace-" + "a".repeat(64);
const runs = [{ repo: "example/project", source_run_id: "run-1", schema_version: 1 }];
const entry = { metric: "commit_count", direction: "higher", lower: "0", upper: "10", min: "0", max: "2" };
const form = { selected: "example/project::run-1", start: "2025-01", end: "2025-02", baselineId: "declared", baselineSource: "caller", baselineEnd: "2024-12", allowImputed: "yes", stable: "2", fast: "5", dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, [entry]])) };
const args = { workspaceId, runs, form };

test("makes explicit fixed-basis request with selected run and multiple indicators", () => {
  const dimensions = { ...form.dimensions, DA: [entry, { ...entry, metric: "release_count", direction: "lower", upper: "20" }] };
  const payload = makeTrendPayload({ ...args, form: { ...form, dimensions } });
  assert.deepEqual(payload.project, { project_id: "project-1", schema_version: 1, run_id: "run-1", owner: "example", repo: "project" });
  assert.deepEqual(payload.dimensions.DA[1], { metric: "release_count", reverse: true, iqr_lower: 0, iqr_upper: 20, reference_min: 0, reference_max: 2 });
  assert.equal(payload.allow_imputed, true);
  assert.equal(payload.stable_threshold, 2);
});

test("rejects invalid windows, unsupported numeric parameters and duplicate metrics", () => {
  assert.throws(() => makeTrendPayload({ ...args, form: { ...form, end: "2027-01" } }), /24/);
  assert.throws(() => makeTrendPayload({ ...args, form: { ...form, baselineEnd: "2025-01" } }), /早于/);
  assert.throws(() => makeTrendPayload({ ...args, form: { ...form, fast: "2" } }), /阈值/);
  assert.throws(() => makeTrendPayload({ ...args, form: { ...form, dimensions: { ...form.dimensions, DA: [entry, entry] } } }), /重复/);
  assert.throws(() => makeTrendPayload({ ...args, form: { ...form, dimensions: { ...form.dimensions, DA: [{ ...entry, min: "" }] } } }), /有限/);
  assert.throws(() => makeTrendPayload({ ...args, form: { ...form, selected: "missing" } }), /有效运行/);
});

test("accepts numeric values from Vue number inputs including zero", () => {
  const dimensions = Object.fromEntries(DIMENSIONS.map(key => [key, [{ ...entry, lower: 0, upper: 10, min: 0, max: 2 }]]));
  const payload = makeTrendPayload({ ...args, form: { ...form, stable: 2, fast: 5, dimensions } });
  assert.equal(payload.dimensions.DA[0].iqr_lower, 0);
  assert.equal(payload.stable_threshold, 2);
  assert.throws(() => makeTrendPayload({ ...args, form: { ...form, stable: null } }), /有限/);
});

function validResponse(payload) {
  const dimension = () => ({ score: 50, quality: "observed", weight: .2, unavailable_reason: null });
  const metric = () => ({ metric: "commit_count", normalization: { original: Math.expm1(1), quality: "observed", filled: Math.expm1(1), clipped: Math.expm1(1), transformed: 1, score: 50, unavailable_reason: null } });
  const row = (period, first) => ({ period, score: 50, level: "一般", high_risk: false, allow_imputed: true, imputed_dimensions: [], unavailable_dimensions: [], unavailable_reason: null,
    trend: { trend: first ? "unknown" : "stable", reason: first ? "missing_score" : null, change: first ? null : 0, change_decimal: first ? null : "0", previous_score: first ? null : 50, current_score: 50, stable_threshold: 2, fast_decline_threshold: 5, comparable: !first, comparison_basis: "caller_declared" },
    dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, dimension()])), metrics: Object.fromEntries(DIMENSIONS.map(key => [key, [metric()]])) });
  const source = { repo: "example/project", source_run_id: "run-1", summary_sha256: "b".repeat(64), metrics_sha256: "c".repeat(64), resource_coverage: Object.fromEntries(["commits", "issues", "pull_requests", "contributors", "releases"].map(key => [key, { status: "full", reasons: [] }])), period_coverage: ["2025-01", "2025-02"].map(period => ({ period, status: "full", window_status: "full", has_metrics: true })) };
  const basis = { baseline_id: payload.baseline_id, baseline_end: payload.baseline_end, baseline_source: payload.baseline_source, allow_imputed: true, dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, payload.dimensions[key].map(spec => ({ ...spec, count_metric: true }))])) };
  return { experimental: true, project_id: "project-1", workspace_id: workspaceId, result: { model: "proposal-fixed-history-trend-v1", basis, basis_sha256: "a".repeat(64), thresholds: { status: "exploratory", unit: "score_points_per_month", stable: 2, fast_decline: 5 }, months: [row("2025-01", true), row("2025-02", false)], source } };
}

test("validates source, fixed basis and ordered complete monthly result", () => {
  const payload = makeTrendPayload(args), response = validResponse(payload);
  assert.equal(validateTrendResponse(response, payload), response.result);
  assert.throws(() => validateTrendResponse({ ...response, workspace_id: "other" }, payload), /工作区/);
  assert.throws(() => validateTrendResponse({ ...response, result: { ...response.result, months: [response.result.months[1]] } }, payload));
  assert.throws(() => validateTrendResponse({ ...response, result: { ...response.result, basis: { ...response.result.basis, baseline_end: "2025-01" } } }, payload), /基期/);
  assert.throws(() => validateTrendResponse({ ...response, result: { ...response.result, source: { ...response.result.source, repo: "other/project" } } }, payload), /身份/);
});

test("rejects tampered basis, quality, null handling, trend, risk and coverage", () => {
  const payload = makeTrendPayload(args);
  const mutations = [
    r => r.result.basis.dimensions.DA[0].count_metric = false,
    r => r.result.basis.dimensions.DA[0].reference_max = 3,
    r => r.result.source.period_coverage[0].status = "partial",
    r => r.result.months[0].metrics.DA[0].normalization.original = null,
    r => r.result.months[0].metrics.DA[0].normalization.score = NaN,
    r => r.result.months[0].metrics.DA[0].normalization.transformed = 1.5,
    r => r.result.months[0].metrics.DA[0].normalization.clipped = 2,
    r => r.result.months[0].dimensions.DA.score = 0,
    r => r.result.months[0].imputed_dimensions = ["DA"],
    r => r.result.months[0].score = null,
    r => r.result.months[1].trend.reason = "unknown",
    r => r.result.months[1].trend.trend = "fast_decline",
    r => r.result.months[1].trend.comparable = false,
    r => r.result.months[1].trend.change = 8,
    r => r.result.months[0].high_risk = true,
    r => r.project_id = "other",
  ];
  for (const mutate of mutations) {
    const response = structuredClone(validResponse(payload));
    mutate(response);
    assert.throws(() => validateTrendResponse(response, payload));
  }
});

test("boundary scores and tiny decimal changes remain valid", () => {
  const payload = makeTrendPayload(args);
  for (const boundary of [40, 60, 80]) {
    const response = validResponse(payload), [first, second] = response.result.months;
    for (const [row, score] of [[first, boundary - 0.0004], [second, boundary - 0.0004 + 1e-12]]) {
      row.score = score;
      row.trend.current_score = score;
      row.level = score < 40 ? "存在维护风险" : score < 60 ? "一般" : score < 80 ? "健康" : "非常健康";
      row.high_risk = score < 40 ? null : false;
      for (const key of DIMENSIONS) {
        row.dimensions[key].score = score;
        const norm = row.metrics[key][0].normalization;
        norm.original = norm.filled = norm.clipped = Math.expm1(score / 50);
        norm.transformed = score / 50;
        norm.score = score;
      }
    }
    second.trend.previous_score = first.score;
    second.trend.current_score = second.score;
    second.trend.change = second.score - first.score;
    second.trend.change_decimal = String(second.trend.change);
    assert.equal(validateTrendResponse(response, payload), response.result);
  }
});

test("accepts inverse scores and null scores with equal reference bounds", () => {
  const revised = { ...form, dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, [{ ...entry, direction: "lower" }]])) };
  const payload = makeTrendPayload({ ...args, form: revised }), response = validResponse(payload);
  for (const key of DIMENSIONS) response.result.basis.dimensions[key][0].reverse = true;
  assert.equal(validateTrendResponse(response, payload), response.result);
  for (const key of DIMENSIONS) {
    payload.dimensions[key][0].reference_max = 0;
    response.result.basis.dimensions[key][0].reference_max = 0;
    for (const row of response.result.months) {
      row.dimensions[key].score = null;
      row.dimensions[key].unavailable_reason = "unavailable_metrics";
      row.metrics[key][0].normalization.score = null;
      row.metrics[key][0].normalization.unavailable_reason = "equal_reference_bounds";
    }
  }
  for (const row of response.result.months) {
    row.score = null; row.level = null; row.high_risk = null;
    row.unavailable_dimensions = [...DIMENSIONS]; row.unavailable_reason = "unavailable_dimensions";
    row.trend.previous_score = null; row.trend.current_score = null; row.trend.trend = "unknown";
    row.trend.reason = "missing_score"; row.trend.change = null; row.trend.change_decimal = null;
  }
  assert.equal(validateTrendResponse(response, payload), response.result);
});

test("fixed trend Vue panel compiles", () => {
  const source = readFileSync(new URL("../src/components/ProposalFixedTrendPanel.vue", import.meta.url), "utf8");
  const parsed = parse(source, { filename: "ProposalFixedTrendPanel.vue" });
  assert.deepEqual(parsed.errors, []);
  compileScript(parsed.descriptor, { id: "fixed-trend" });
  assert.deepEqual(compileTemplate({ source: parsed.descriptor.template.content, filename: "ProposalFixedTrendPanel.vue", id: "fixed-trend" }).errors, []);
});


test("trend lines preserve points and break on changed quality or missing scores", () => {
  const rows = [
    { score: 10, trend: { comparable: false, reason: "missing_score" } },
    { score: 20, trend: { comparable: false, reason: "quality_changed" } },
    { score: 30, trend: { comparable: true, reason: null } },
    { score: null, trend: { comparable: true, reason: "missing_score" } },
    { score: 40, trend: { comparable: true, reason: "missing_score" } },
    { score: 50, trend: { comparable: true, reason: null } },
  ];
  assert.deepEqual(buildTrendSeries(rows), [[10, null, null, null, null, null], [null, 20, 30, null, null, null], [null, null, null, null, 40, 50]]);
  assert.deepEqual(buildTrendSeries([]), []);
  assert.deepEqual(buildTrendSeries([{ score: null }]), []);
  assert.deepEqual(buildTrendSeries([{ score: 0, trend: { comparable: false } }]), [[0]]);
});
