import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse, compileScript, compileTemplate } from "@vue/compiler-sfc";
import { DIMENSIONS } from "../src/proposalBatch.js";
import { buildTrendSeries, describeObservedChanges, makeTrendPayload, validateTrendResponse, makeCompareTrendPayload, validateCompareTrendResponse, compareTrendLabel, createFixedTrendHtml } from "../src/proposalFixedTrend.js";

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
  const source = { commit_time_basis: "authored_with_committer_fallback", repo: "example/project", source_run_id: "run-1", summary_sha256: "b".repeat(64), metrics_sha256: "c".repeat(64), resource_coverage: Object.fromEntries(["commits", "issues", "pull_requests", "contributors", "releases"].map(key => [key, { status: "full", reasons: [] }])), period_coverage: ["2025-01", "2025-02"].map(period => ({ period, status: "full", window_status: "full", has_metrics: true })) };
  const basis = { baseline_id: payload.baseline_id, baseline_end: payload.baseline_end, baseline_source: payload.baseline_source, allow_imputed: true, dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, payload.dimensions[key].map(spec => ({ ...spec, count_metric: true }))])) };
  return { experimental: true, project_id: "project-1", workspace_id: workspaceId, result: { model: "proposal-fixed-history-trend-v1", basis, basis_sha256: "a".repeat(64), thresholds: { status: "exploratory", unit: "score_points_per_month", stable: 2, fast_decline: 5 }, months: [row("2025-01", true), row("2025-02", false)], source } };
}

test("versioned imputation preserves old inverse scores and checks v2 zero credit", () => {
  const reverseForm = { ...form, dimensions: { ...form.dimensions, DA: [{ ...entry, direction: "lower" }] } };
  const payload = makeTrendPayload({ ...args, form: reverseForm });
  const legacy = validResponse(payload);
  for (const [index, row] of legacy.result.months.entries()) {
    row.metrics.DA[0].normalization = { original: null, quality: "missing_filled_zero", filled: 0, clipped: 0, transformed: 0, score: 100, unavailable_reason: null };
    row.dimensions.DA = { ...row.dimensions.DA, quality: "missing_filled_zero", score: 100 };
    row.imputed_dimensions = ["DA"]; row.score = 60; row.level = "健康";
    row.trend.current_score = 60; row.trend.previous_score = index ? 60 : null;
  }
  assert.equal(validateTrendResponse(legacy, payload), legacy.result);
  assert.match(createFixedTrendHtml(legacy.result).content, /历史补零策略/);
  const current = structuredClone(legacy); current.result.imputation_policy = "zero_credit_v2"; current.result.basis.imputation_policy = "zero_credit_v2";
  for (const [index, row] of current.result.months.entries()) {
    row.metrics.DA[0].normalization.score = 0; row.dimensions.DA.score = 0;
    row.score = 40; row.level = "一般"; row.trend.current_score = 40; row.trend.previous_score = index ? 40 : null;
  }
  assert.equal(validateTrendResponse(current, payload), current.result);
  assert.match(createFixedTrendHtml(current.result).content, /新版补零策略/);
  const wrong = structuredClone(current); wrong.result.months[0].metrics.DA[0].normalization.score = 100;
  assert.throws(() => validateTrendResponse(wrong, payload));
  current.result.basis.imputation_policy = undefined;
  assert.throws(() => validateTrendResponse(current, payload), /补零策略/);
  current.result.imputation_policy = "future";
  assert.throws(() => validateTrendResponse(current, payload), /补零策略/);
});

test("validates source, fixed basis and ordered complete monthly result", () => {
  const payload = makeTrendPayload(args), response = validResponse(payload);
  assert.equal(validateTrendResponse(response, payload), response.result);
  assert.throws(() => validateTrendResponse({ ...response, workspace_id: "other" }, payload), /工作区/);
  assert.throws(() => validateTrendResponse({ ...response, result: { ...response.result, months: [response.result.months[1]] } }, payload));
  assert.throws(() => validateTrendResponse({ ...response, result: { ...response.result, basis: { ...response.result.basis, baseline_end: "2025-01" } } }, payload), /基期/);
  assert.throws(() => validateTrendResponse({ ...response, result: { ...response.result, source: { ...response.result.source, repo: "other/project" } } }, payload), /身份/);
});

test("assigns each selected month and requires at least two runs from the same repository", () => {
  const another = { ...runs[0], source_run_id: "run-2" };
  const monthlyRuns = { "2025-01": args.form.selected, "2025-02": "example/project::run-2", "2025-03": args.form.selected };
  const selection = { ...args, runs: [...runs, another], form: { ...form, mode: "monthly", end: "2025-03", monthlyRuns } };
  const { project } = makeTrendPayload(selection);
  assert.deepEqual(project.monthly_sources.map(group => [group.project.run_id, group.periods]),
    [["run-1", ["2025-01", "2025-03"]], ["run-2", ["2025-02"]]]);
  assert.throws(() => makeTrendPayload({ ...selection, form: { ...selection.form, monthlyRuns: {} } }), /2025-01/);
  assert.throws(() => makeTrendPayload({ ...selection, form: { ...selection.form, monthlyRuns: { ...monthlyRuns, "2025-02": args.form.selected } } }), /不同的运行/);
  const wrongRepo = { ...another, repo: "example/other" };
  assert.throws(() => makeTrendPayload({ ...selection, runs: [...runs, wrongRepo], form: { ...selection.form, monthlyRuns: { ...monthlyRuns, "2025-02": "example/other::run-2" } } }), /同一个仓库/);
});

test("checks each monthly run's coverage, identity and window and exports evidence per source", () => {
  const monthlyRuns = { "2025-01": args.form.selected, "2025-02": "example/project::run-2" };
  const payload = makeTrendPayload({ ...args, runs: [...runs, { ...runs[0], source_run_id: "run-2" }], form: { ...form, mode: "monthly", monthlyRuns } });
  const response = validResponse(payload), single = response.result.source;
  response.result.source = { mode: "monthly_runs", identity_evidence: "legacy_path", repo: single.repo, repository_identity: null, commit_time_basis: single.commit_time_basis,
    runs: payload.project.monthly_sources.map(({ project, periods }, index) => ({ periods, metric_unavailable: {},
      requested_window: { start: `${periods[0]}-01T00:00:00Z`, end_exclusive: `2025-0${index + 2}-01T00:00:00Z` },
      source: { ...single, source_run_id: project.run_id, period_coverage: [single.period_coverage[index]] } })) };
  assert.equal(validateTrendResponse(response, payload), response.result);
  const report = createFixedTrendHtml(response.result).content;
  assert.match(report, /逐月运行来源/);
  assert.match(report, /运行 run-2/);
  for (const mutate of [
    group => group.source.source_run_id = "other",
    group => group.source.commit_time_basis = "committed_at",
    group => group.requested_window.start = "2025-02-02T00:00:00Z",
    group => group.source.period_coverage[0].status = "partial",
    group => group.metric_unavailable["2025-01"] = { commit_mean_interval_days: "cross_month_interval_unavailable" },
  ]) {
    const altered = structuredClone(response);
    mutate(altered.result.source.runs[1]);
    assert.throws(() => validateTrendResponse(altered, payload));
  }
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


test("contemporaneous raw observations retain units, zeros and inverse direction", () => {
  const norm = (value, quality = "observed") => ({ original: value, quality });
  const metric = (id, value, quality) => ({ metric: id, normalization: norm(value, quality) });
  const rows = [
    { period: "2025-01", trend: { comparable: false }, metrics: { DA: [metric("commit_count", 0), metric("pr_merge_rate", .5)], IM: [metric("issue_closed_median_days", 5)], PR: [metric("release_count", null, "missing_filled_zero")] } },
    { period: "2025-02", trend: { comparable: true }, metrics: { DA: [metric("commit_count", 3), metric("pr_merge_rate", .5)], IM: [metric("issue_closed_median_days", 3)], PR: [metric("release_count", 0, "observed")] } },
  ];
  const basis = { dimensions: { DA: [{ metric: "commit_count", reverse: false }, { metric: "pr_merge_rate", reverse: false }], IM: [{ metric: "issue_closed_median_days", reverse: true }], PR: [{ metric: "release_count", reverse: false }] } };
  const [first, next] = describeObservedChanges(rows, basis);
  assert.equal(first.status, "first");
  assert.equal(next.status, "compared");
  assert.deepEqual(next.items.map(({metric, direction, amount, unit, status, reverse}) => ({metric, direction, amount, unit, status, reverse})), [
    {metric:"commit_count", direction:"上升", amount:3, unit:"次", status:"observed", reverse:false},
    {metric:"pr_merge_rate", direction:"无变化", amount:0, unit:"比例", status:"observed", reverse:false},
    {metric:"issue_closed_median_days", direction:"下降", amount:2, unit:"天", status:"observed", reverse:true},
    {metric:"release_count", direction:undefined, amount:undefined, unit:"次", status:"unavailable", reverse:false},
  ]);
});

test("does not compare quality changes, gaps, missing or imputed values", () => {
  const row = (period, comparable, original, quality = "observed") => ({ period, trend: { comparable }, metrics: { DA: [{ metric: "commit_count", normalization: { original, quality } }] } });
  const basis = { dimensions: { DA: [{ metric: "commit_count", reverse: false }] } };
  const rows = [row("2025-01", false, 1), row("2025-02", false, 2), row("2025-03", true, null, "missing_filled_zero"), row("2025-05", true, 5), row("2025-06", true, 6)];
  const result = describeObservedChanges(rows, basis);
  assert.equal(result[1].status, "not_comparable");
  assert.equal(result[2].items[0].status, "unavailable");
  assert.equal(result[3].status, "not_comparable");
  assert.equal(result[4].items[0].amount, 1);
  assert.deepEqual(describeObservedChanges([], basis), []);
});

test("large and subnormal raw differences are not rounded to zero", () => {
  const row = (period, value) => ({ period, trend: { comparable: true }, metrics: { DA: [{ metric: "commit_count", normalization: { original: value, quality: "observed" } }] } });
  const basis = { dimensions: { DA: [{ metric: "commit_count", reverse: false }] } };
  const rows = [row("2025-01", 0), row("2025-02", Number.MIN_VALUE), row("2025-03", 1e308)];
  for (const item of rows) item.metrics.DA[0].metric = "pr_merge_rate";
  basis.dimensions.DA[0].metric = "pr_merge_rate";
  const result = describeObservedChanges(rows, basis);
  assert.equal(result[1].items[0].direction, "上升");
  assert.equal(result[1].items[0].amount, Number.MIN_VALUE);
  assert.equal(result[2].items[0].amount, 1e308);
});


test("count comparisons reject unsafe integers and preserve maximum safe integer", () => {
  const row = (period, original, metric = "commit_count") => ({ period, trend: { comparable: true }, metrics: { DA: [{ metric, normalization: { original, quality: "observed" } }] } });
  const basis = { dimensions: { DA: [{ metric: "commit_count", reverse: false }] } };
  const max = Number.MAX_SAFE_INTEGER;
  const data = describeObservedChanges([row("2025-01", max - 1), row("2025-02", max), row("2025-03", max + 1), row("2025-04", max + 2)], basis);
  assert.equal(data[1].items[0].status, "observed");
  assert.equal(data[1].items[0].direction, "上升");
  assert.equal(data[1].items[0].amount, 1);
  for (const month of data.slice(2)) {
    assert.equal(month.items[0].status, "precision_unavailable");
    assert.equal(month.items[0].direction, undefined);
    assert.equal(month.items[0].amount, undefined);
  }
  const fraction = describeObservedChanges([row("2025-01", 1), row("2025-02", 1.5)], basis);
  assert.equal(fraction[1].items[0].status, "precision_unavailable");
});

test("offline HTML escapes declarations and preserves zero, null and monthly evidence", async () => {
  const { createFixedTrendHtml } = await import("../src/proposalFixedTrend.js");
  const payload = makeTrendPayload(args);
  const result = validateTrendResponse(validResponse(payload), payload);
  result.basis.baseline_source = '<img src=x onerror="alert(1)">';
  result.months[0].metrics.DA[0].normalization.original = null;
  result.months[0].score = 0;
  const artifact = createFixedTrendHtml(result);
  assert.equal(artifact.format, "html");
  assert.match(artifact.content, /&lt;img src=x onerror=&quot;alert\(1\)&quot;&gt;/);
  assert.doesNotMatch(artifact.content, /<img|<script/i);
  assert.match(artifact.content, /<td>0<\/td>/);
  assert.match(artifact.content, /<td>不可用<\/td>/);
  assert.match(artifact.content, /尚未认证/);
  assert.match(artifact.content, /未经实测校准/);
  assert.match(artifact.content, /2025-02/);
  assert.match(artifact.content, /Content-Security-Policy/);
  assert.match(artifact.content, /提交数（次）/);
  assert.match(artifact.content, /原始值/);
});

test("daily commit frequency is continuous and compared in commits per day", () => {
  const daily = { ...entry, metric: "commit_frequency_per_day" };
  const dailyForm = { ...form, dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, [daily]])) };
  const payload = makeTrendPayload({ ...args, form: dailyForm });
  const response = validResponse(payload);
  for (const list of Object.values(response.result.basis.dimensions)) list[0].count_metric = false;
  for (const row of response.result.months) {
    row.score = 75; row.level = "健康";
    row.trend.current_score = 75;
    if (row.trend.previous_score !== null) row.trend.previous_score = 75;
    for (const key of DIMENSIONS) {
      row.dimensions[key].score = 75;
      row.metrics[key][0].metric = "commit_frequency_per_day";
      row.metrics[key][0].normalization = { original: 1.5, quality: "observed", filled: 1.5, clipped: 1.5, transformed: 1.5, score: 75, unavailable_reason: null };
    }
  }
  const validated = validateTrendResponse(response, payload);
  assert.equal(validated.months[0].metrics.DA[0].normalization.transformed, 1.5);
  const changes = describeObservedChanges(validated.months, validated.basis);
  assert.equal(changes[1].items[0].status, "observed");
  assert.equal(changes[1].items[0].unit, "次/天");
  response.result.months[0].metrics.DA[0].normalization.transformed = Math.log1p(1.5);
  assert.throws(() => validateTrendResponse(response, payload));
});


test("commit time basis is checked and exported as unverified historical basis", async () => {
  const { createFixedTrendHtml } = await import("../src/proposalFixedTrend.js");
  const payload = makeTrendPayload(args);
  const response = validResponse(payload);
  delete response.result.source.commit_time_basis;
  assert.throws(() => validateTrendResponse(response, payload), /口径/);
  response.result.source.commit_time_basis = "invalid";
  assert.throws(() => validateTrendResponse(response, payload), /口径/);
  response.result.source.commit_time_basis = "committed_at";
  const result = validateTrendResponse(response, payload);
  const html = createFixedTrendHtml(result).content;
  assert.match(html, /提交者时间/);
  assert.match(html, /历史基期提交时间口径未知，尚未核验/);
});


test("multi-project request and response preserve and verify project order and identity", () => {
  const twoRuns = [...runs, { repo: "example/second", source_run_id: "run-2", schema_version: 1 }];
  const multiForm = { ...form, selectedProjects: [form.selected, "example/second::run-2"] };
  const payload = makeCompareTrendPayload({ workspaceId, runs: twoRuns, form: multiForm });
  assert.equal(payload.projects.length, 2);
  assert.equal(payload.project, undefined);
  const first = validResponse({ ...payload, project: payload.projects[0] }).result;
  const second = structuredClone(first);
  second.source.repo = "example/second"; second.source.source_run_id = "run-2";
  const response = { experimental: true, workspace_id: workspaceId, projects: [{ project_id: "project-1", result: first }, { project_id: "project-2", result: second }] };
  assert.deepEqual(validateCompareTrendResponse(response, payload), [first, second]);
  assert.throws(() => validateCompareTrendResponse({ ...response, projects: [...response.projects].reverse() }, payload));
  const bad = structuredClone(response); bad.projects[1].result.source.source_run_id = "run-1";
  assert.throws(() => validateCompareTrendResponse(bad, payload));
  assert.throws(() => validateCompareTrendResponse({ ...response, workspace_id: "wrong" }, payload));
  const badBasis = structuredClone(response); badBasis.projects[1].result.basis_sha256 = "d".repeat(64);
  assert.throws(() => validateCompareTrendResponse(badBasis, payload), /不一致/);
  const badTime = structuredClone(response); badTime.projects[1].result.source.commit_time_basis = "committed_at";
  assert.throws(() => validateCompareTrendResponse(badTime, payload), /不一致/);
  assert.throws(() => makeCompareTrendPayload({ workspaceId, runs: twoRuns, form: { ...multiForm, selectedProjects: [form.selected, form.selected] } }));
  assert.throws(() => makeCompareTrendPayload({ workspaceId, runs: twoRuns, form: { ...multiForm, selectedProjects: [form.selected] } }));
  assert.throws(() => makeCompareTrendPayload({ workspaceId, runs: twoRuns, form: { ...multiForm, selectedProjects: Array.from({length: 21}, (_, i) => String(i)) } }));
});


test("multi-project offline report retains all evidence and escapes each project", async () => {
  const { createCompareFixedTrendHtml } = await import("../src/proposalFixedTrend.js");
  const payload = makeTrendPayload(args);
  const one = validateTrendResponse(validResponse(payload), payload);
  const two = structuredClone(one);
  two.source.repo = '<img src=x onerror="alert(1)">';
  two.source.repository_identity = { platform: 'gitlab', instance_url: 'https://example.test/<script>' };
  two.basis.baseline_source = '<script>alert(1)</script>';
  two.months[1].trend.reason = "quality_changed";
  two.months[1].imputed_dimensions = ["DA"];
  const report = createCompareFixedTrendHtml([one, two]);
  assert.equal(report.filename, "fixed-history-trend-comparison.html");
  assert.match(report.content, /&lt;img src=x onerror=&quot;alert\(1\)&quot;&gt;/);
  assert.match(report.content, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
  assert.match(report.content, /平台 GitHub/);
  assert.match(report.content, /平台 gitlab · https:\/\/example\.test\/&lt;script&gt;/);
  assert.doesNotMatch(report.content, /<img|<script/i);
  assert.match(report.content, /quality_changed/);
  assert.match(report.content, /DA/);
  assert.match(report.content, /example\/project/);
  assert.match(report.content, /来源摘要/);
  assert.match(report.content, /基期参数与来源证据/);
  assert.match(report.content, /Content-Security-Policy/);
  assert.throws(() => createCompareFixedTrendHtml([one]));
});


test("comparison labels distinguish identical displayed runs and preserve platform and instance", () => {
  const identical = "owner/repo · gitlab · https://example.test · run-1";
  assert.notEqual(compareTrendLabel(0, identical), compareTrendLabel(1, identical));
  assert.match(compareTrendLabel(0, identical), /gitlab · https:\/\/example\.test/);
  assert.match(compareTrendLabel(1, "owner/repo · GitHub（旧成果） · run-1"), /GitHub（旧成果）/);
  const source = readFileSync(new URL("../src/components/ProposalFixedTrendPanel.vue", import.meta.url), "utf8");
  assert.match(source, /projectLabel\(resultIndex\)/);
  assert.match(source, /name: projectLabel\(index\)/);
});


test("saved snapshots validate identity, workspace, verification and original results", () => {
  const source = readFileSync(new URL("../src/components/ProposalFixedTrendPanel.vue", import.meta.url), "utf8");
  const body = source.slice(source.indexOf("function validatedSnapshot("), source.indexOf("async function showSnapshot("));
  const validate = new Function("validateTrendResponse", "validateCompareTrendResponse", `${body}; return validatedSnapshot;`)(validateTrendResponse, validateCompareTrendResponse);
  const request = makeTrendPayload(args), response = validResponse(request), id = "d".repeat(32);
  const saved = { snapshot_id: id, created_at: "2026-01-01T00:00:00Z", request, response, verification: "verified" };
  assert.equal(validate(saved, workspaceId, id)[0], response.result);
  assert.equal(validate({ ...saved, verification: "source_changed_or_unavailable" }, workspaceId, id)[0], response.result);
  assert.throws(() => validate(saved, "workspace-" + "b".repeat(64), id));
  assert.throws(() => validate(saved, workspaceId, "e".repeat(32)));
  assert.throws(() => validate({ ...saved, verification: "unknown" }, workspaceId, id));
  assert.throws(() => validate({ ...saved, response: { ...response, project_id: "other" } }, workspaceId, id));
  assert.throws(() => validate({ ...saved, snapshot_id: "../bad" }, workspaceId));
});

test("saving compares normalized request values regardless of field order", () => {
  const source = readFileSync(new URL("../src/components/ProposalFixedTrendPanel.vue", import.meta.url), "utf8");
  const body = source.slice(source.indexOf("function sameRequest("), source.indexOf("async function saveSnapshot("));
  const same = new Function(`${body}; return sameRequest;`)();
  assert.equal(same({ b: [1, { a: 2 }], a: 3, optional: null }, { a: 3, b: [1, { a: 2 }] }), true);
  assert.equal(same({ a: 4 }, { a: 3 }), false);
  assert.equal(same({ a: 3, extra: 1 }, { a: 3 }), false);
});


test("late snapshot opens cannot overwrite a changed workspace or newer request", async () => {
  const source = readFileSync(new URL("../src/components/ProposalFixedTrendPanel.vue", import.meta.url), "utf8");
  const body = source.slice(source.indexOf("async function openSnapshot("), source.indexOf("function projectLabel("));
  const makeHarness = new Function("getFixedTrendSnapshot", `
    let generation = 0, controller = null;
    const workspaceValid = { value: true }, props = { workspaceId: "workspace-old" }, loading = { value: false }, error = { value: "" }, shown = [];
    function invalidate() { generation++; controller?.abort(); controller = null; }
    async function showSnapshot(value) { shown.push(value); }
    ${body}
    return { openSnapshot, shown, changeWorkspace() { props.workspaceId = "workspace-new"; invalidate(); } };
  `);
  let finishFirst, finishSecond;
  const pending = [new Promise(resolve => { finishFirst = resolve; }), new Promise(resolve => { finishSecond = resolve; })];
  const harness = makeHarness(() => pending.shift());
  const first = harness.openSnapshot("first"), second = harness.openSnapshot("second");
  finishFirst("old"); finishSecond("new");
  await Promise.all([first, second]);
  assert.deepEqual(harness.shown, ["new"]);
  let finishThird;
  const workspaceHarness = makeHarness(() => new Promise(resolve => { finishThird = resolve; }));
  const third = workspaceHarness.openSnapshot("third");
  workspaceHarness.changeWorkspace(); finishThird("wrong workspace"); await third;
  assert.deepEqual(workspaceHarness.shown, []);
});


test("history list reports truncation and skipped damaged records", async () => {
  const source = readFileSync(new URL("../src/components/ProposalFixedTrendPanel.vue", import.meta.url), "utf8");
  const body = source.slice(source.indexOf("async function loadHistory("), source.indexOf("function validatedSnapshot("));
  const makeHarness = new Function("listFixedTrendSnapshots", `
    let historyGeneration = 0, historyController = null;
    const workspaceValid = { value: true }, props = { workspaceId: "workspace" }, history = { value: [] }, historyLoading = { value: false }, historyMessage = { value: "" };
    ${body}
    return { loadHistory, history, historyMessage };
  `);
  const harness = makeHarness(async () => ({ items: [], truncated: true, skipped_count: 2 }));
  await harness.loadHistory();
  assert.match(harness.historyMessage.value, /截断/);
  assert.match(harness.historyMessage.value, /2 条损坏或无效记录已跳过/);
  const malformed = makeHarness(async () => ({ items: [], truncated: false, skipped_count: -1 }));
  await malformed.loadHistory();
  assert.match(malformed.historyMessage.value, /读取失败/);
});


test("unverified history blocks HTML export and supports opening a specific snapshot", () => {
  const source = readFileSync(new URL("../src/components/ProposalFixedTrendPanel.vue", import.meta.url), "utf8");
  assert.match(source, /saving \|\| snapshot\?\.verification === 'source_changed_or_unavailable'/);
  assert.match(source, /snapshot\.value\?\.verification === "source_changed_or_unavailable"/);
  assert.match(source, /@click="openSnapshot\(snapshotIdInput\)"/);
  assert.match(source, /\[a-f0-9\]\{32\}/);
  assert.match(source, /暂不能导出离线 HTML/);
});

test("active days use count transformation, day units and consistent evidence", async () => {
  const dimensions = { ...form.dimensions, DA: [{ ...entry, metric: "active_development_days" }] };
  const payload = makeTrendPayload({ ...args, form: { ...form, dimensions } });
  const response = validResponse(payload);
  for (const row of response.result.months) row.metrics.DA[0].metric = "active_development_days";
  assert.throws(() => validateTrendResponse(response, payload), /证据/);
  const source = response.result.source;
  source.activity_days_sha256 = null; source.activity_days_provenance = "unavailable";
  assert.equal(validateTrendResponse(response, payload), response.result);
  source.activity_days_sha256 = "d".repeat(64); source.activity_days_provenance = "producer_recorded_unverified";
  assert.equal(validateTrendResponse(response, payload), response.result);
  source.activity_days_provenance = "unavailable";
  assert.throws(() => validateTrendResponse(response, payload), /证据/);
  source.activity_days_provenance = "producer_recorded_unverified";
  const changes = describeObservedChanges(response.result.months, response.result.basis);
  assert.equal(changes[1].items.find(item => item.metric === "active_development_days").unit, "天");
  const { createFixedTrendHtml } = await import("../src/proposalFixedTrend.js");
  const html = createFixedTrendHtml(response.result).content;
  assert.match(html, /活跃开发天数（UTC 日）/);
  assert.match(html, /摘要不认证来源/);
  assert.match(html, /生产记录、来源未认证/);
  assert.match(html, /producer_recorded_unverified/);
  source.activity_days_sha256 = null; source.activity_days_provenance = "unavailable";
  assert.match(createFixedTrendHtml(response.result).content, /无活跃日期证据/);
});


test("late imports cannot display results in a different workspace", async () => {
  const source = readFileSync(new URL("../src/components/ProposalFixedTrendPanel.vue", import.meta.url), "utf8");
  const body = source.slice(source.indexOf("async function importSnapshot("), source.indexOf("async function downloadSnapshot("));
  const makeHarness = new Function("importFixedTrendSnapshot", `
    let generation = 0, controller = null;
    const transferFile = { value: { size: 1 } }, transferInput = { value: null }, transferBusy = { value: false }, transferMessage = { value: "" };
    const workspaceValid = { value: true }, props = { workspaceId: "old" }, shown = [];
    function invalidate() { generation++; controller?.abort(); controller = null; transferBusy.value = false; }
    async function showSnapshot(value) { shown.push(value); }
    function loadHistory() {}
    ${body}
    return { importSnapshot, shown, changeWorkspace() { props.workspaceId = "new"; invalidate(); } };
  `);
  let finish;
  const harness = makeHarness(() => new Promise(resolve => { finish = resolve; }));
  const pending = harness.importSnapshot();
  harness.changeWorkspace(); finish({ import_status: "imported" });
  await pending;
  assert.deepEqual(harness.shown, []);
});

test("history basis pins explicit months and validates evidence", async () => {
  const { makeHistoryBasisPayload, validateHistoryBasis } = await import("../src/proposalFixedTrend.js");
  const historyForm = { ...form, basisMode: "history", historyRuns: [{ selected: form.selected, start: "2024-11", end: "2024-12" }] };
  const request = makeHistoryBasisPayload({ ...args, form: historyForm });
  assert.deepEqual(request.runs[0].periods, ["2024-11", "2024-12"]);
  assert.throws(() => makeHistoryBasisPayload({ ...args, form: { ...historyForm, historyRuns: [{ ...historyForm.historyRuns[0], start: "2022-01" }] } }), /24/);
  const sha256 = "a".repeat(64), metric = { metric: "commit_count", reverse: false, iqr_lower: 0, iqr_upper: 10, reference_min: 0, reference_max: 2 };
  const historical_basis = { sha256, source_count: 1, sample_count: 2, recorded_by_cutoff_count: 0, commit_time_basis: "committed_at", release_time_basis: null, metric_evidence: { commit_count: { unit: "count", count_metric: true, sample_count: 2, missing_filled_zero_count: 1, negative_filled_zero_count: 0, clipped_count: 0, clipped_fraction: 0, equal_reference_bounds: false } } };
  const basis = { baseline_id: request.baseline_id, baseline_end: request.baseline_end, baseline_source: `Reproduced local history SHA-256 ${sha256}`, dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, [metric]])), historical_basis };
  assert.equal(validateHistoryBasis({ workspace_id: workspaceId, basis }, request), basis);
  const score = makeTrendPayload({ ...args, form: { ...historyForm, historyBasis: basis, historyPayload: request } });
  assert.deepEqual(score.baseline_history, { runs: request.runs, sha256 });
  const changed = structuredClone(basis); changed.historical_basis.metric_evidence.commit_count.sample_count = 1;
  assert.throws(() => validateHistoryBasis({ workspace_id: workspaceId, basis: changed }, request));
  changed.historical_basis.metric_evidence.commit_count.sample_count = 2; changed.baseline_source = "tampered";
  assert.throws(() => validateHistoryBasis({ workspace_id: workspaceId, basis: changed }, request));
});

test("historical trend exports retain calibration and release evidence together", async () => {
  const { createFixedTrendHtml, createCompareFixedTrendHtml } = await import("../src/proposalFixedTrend.js");
  const dimensions = { ...form.dimensions, RM: [{ ...entry, metric: "days_since_latest_release" }] };
  const payload = makeTrendPayload({ ...args, form: { ...form, dimensions } });
  const { result } = validResponse(payload);
  result.historical_basis = { sha256: "b".repeat(64), source_count: 1, sample_count: 2, recorded_by_cutoff_count: 0 };
  const report = createFixedTrendHtml(result).content;
  assert.match(report, /历史样本与复算证据/);
  assert.match(report, /发布时间证据（UTC）/);
  assert.match(report, /截止前已记录 0 份/);
  assert.doesNotMatch(report, /基期名称、来源与截止月由使用者声明/);
  const comparison = createCompareFixedTrendHtml([result, result]).content;
  assert.equal([...comparison.matchAll(/历史样本与复算证据/g)].length, 2);
  assert.equal([...comparison.matchAll(/发布时间证据（UTC）/g)].length, 2);
});


test("HTML export rechecks saved sources and rejects stale requests", async () => {
  const source = readFileSync(new URL("../src/components/ProposalFixedTrendPanel.vue", import.meta.url), "utf8");
  const saveBody = source.slice(source.indexOf("async function saveTrend()"), source.indexOf("async function calculate()"));
  const sameBody = source.slice(source.indexOf("function sameRequest("), source.indexOf("async function saveSnapshot("));
  const makeHarness = new Function("getFixedTrendSnapshot", `
    let generation = 0, disposed = false, saveController = null, saved = 0;
    const workspace = "workspace-" + "a".repeat(64), props = { workspaceId: workspace };
    const result = [{ score: 1 }], request = { workspace_id: workspace };
    const original = { snapshot_id: "a".repeat(32), request, response: { result }, created_at: "now", verification: "verified" };
    const snapshot = { value: original }, currentPayload = null, results = { value: result }, workspaceValid = { value: true }, saving = { value: false }, saveMessage = { value: "" };
    function validatedSnapshot(value) { return value.response.result; }
    function createFixedTrendHtml(value) { return value; }
    function createCompareFixedTrendHtml(value) { return value; }
    async function saveDiagnosticHtmlArtifact() { saved++; return { status: "cancelled" }; }
    ${sameBody}
    ${saveBody}
    return { saveTrend, original, saveMessage, get saved() { return saved; }, change() { generation++; } };
  `);
  let harness;
  harness = makeHarness(async () => ({ ...harness.original, verification: "source_changed_or_unavailable" }));
  await harness.saveTrend();
  assert.equal(harness.saved, 0);
  assert.match(harness.saveMessage.value, /变化或无法核对/);
  let finish;
  harness = makeHarness(() => new Promise(resolve => { finish = resolve; }));
  const pending = harness.saveTrend(); harness.change(); finish(harness.original); await pending;
  assert.equal(harness.saved, 0);
  harness = makeHarness(async () => harness.original);
  await harness.saveTrend();
  assert.equal(harness.saved, 1);
  assert.equal(harness.saveMessage.value, "已取消保存。");
});
