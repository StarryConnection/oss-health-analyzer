import assert from "node:assert/strict";
import test from "node:test";

import { buildInsightSummary } from "../src/insights.js";
import { generateDashboardExport } from "../src/export.js";
import { insightEvidenceTarget, insightFactText, insightStateMessage, insightSummaryHtml } from "../src/insightPresentation.js";

const PERIODS = ["2025-01", "2025-02", "2025-03"];
const RESOURCE_NAMES = ["commits", "issues", "pull_requests", "contributors", "releases"];
const COMPONENTS = ["activity", "collaboration", "responsiveness"];

function repositoryIdentity(platform = "gitlab", repo = "group/project", remoteId = "42") {
  return {
    platform,
    instance_url: platform === "gitlab" ? "https://gitlab.example.test" : `https://${platform}.com`,
    remote_id: remoteId,
    path: repo,
    visibility: "private",
    repository_id: `${platform}-${remoteId.padStart(64, "0")}`
  };
}

function modelConfig(name) {
  return {
    name,
    score_range: [0, 100],
    component_weights: { activity: 0.4, collaboration: 0.3, responsiveness: 0.3 },
    activity_caps: { commit_count: 20, issue_opened_count: 10, pr_opened_count: 10, release_count: 4 },
    active_contributor_cap: 10,
    duration_cap_days: 30,
    level_thresholds: { healthy: 80, stable: 60, warning: 40 },
    trend_threshold: 5
  };
}

function metricRow(identity, repo, runId, period, { commitCount, activeCount } = {}) {
  const defaults = {
    commit_count: 3,
    issue_opened_count: 2,
    issue_closed_count: 1,
    pr_opened_count: 2,
    pr_closed_count: 1,
    pr_merged_count: 1,
    pr_merge_rate: 1,
    active_contributor_count: 2,
    release_count: 0,
    issue_closed_duration_sample_count: 0,
    issue_closed_median_days: null,
    pr_merged_duration_sample_count: 1,
    pr_merged_median_days: 2
  };
  return {
    schema_version: 2,
    repository_id: identity.repository_id,
    repo,
    source_run_id: runId,
    period,
    ...defaults,
    ...(commitCount === undefined ? {} : { commit_count: commitCount }),
    ...(activeCount === undefined ? {} : { active_contributor_count: activeCount })
  };
}

function monthCoverage(period, overrides = {}) {
  return {
    period,
    window_status: "full",
    status: "full",
    has_metrics: true,
    reasons: [],
    ...overrides
  };
}

function sourceResources() {
  return Object.fromEntries(RESOURCE_NAMES.map(name => [name, {
    collection: { status: "complete", time_field: name === "commits" ? "authored_date" : "created_at" },
    processing: { status: "success", invalid: 0, duplicates: 0 },
    actor_identity: { status: "complete", reason: null },
    time_field: name === "commits" ? "authored_date" : "created_at"
  }]));
}

function fullCoverageResources() {
  return Object.fromEntries(RESOURCE_NAMES.map(name => [name, {
    status: "full",
    collection: { status: "complete" },
    processing: { status: "success" },
    actor_identity: { status: "complete" },
    reasons: []
  }]));
}

function healthPeriod(period, score) {
  const components = Object.fromEntries(COMPONENTS.map(key => [key, score]));
  return { period, score, level: "stable", components };
}

function explanationPeriod(period, score, config) {
  return {
    period,
    available: true,
    reason: null,
    components: COMPONENTS.map(key => ({
      key,
      score,
      configured_weight: config.component_weights[key],
      effective_weight: config.component_weights[key],
      contribution: Number((score * config.component_weights[key]).toFixed(6)),
      available: true,
      unavailable_reason: null
    }))
  };
}

function makeSnapshot({
  platform = "gitlab",
  repo = "group/project",
  runId = "run-42",
  startPeriod = "2025-01",
  endPeriod = "2025-03",
  periods = PERIODS,
  coverageOverrides = {},
  metricValues = {},
  activeByPeriod = {},
  baselineScores = [90, 80, 70],
  calibratedScores = [60, 70, 80],
  summarySource = true
} = {}) {
  const identity = repositoryIdentity(platform, repo);
  const source = summarySource ? {
    schema_version: 2,
    requested_window: { start: "2025-01-01T00:00:00Z", end_exclusive: "2025-04-01T00:00:00Z" },
    resources: sourceResources()
  } : undefined;
  const summary = {
    schema_version: 2,
    repository_identity: identity,
    repo,
    source_run_id: runId,
    ...(source ? { source } : {})
  };
  const metrics = {
    schema_version: 2,
    repository_identity: identity,
    repo,
    source_run_id: runId,
    items: periods.map((period, index) => {
      const values = metricValues[period] ?? {};
      return metricRow(identity, repo, runId, period, {
        commitCount: Object.hasOwn(values, "commit_count") ? values.commit_count : 3 - index,
        activeCount: Object.hasOwn(values, "active_contributor_count")
          ? values.active_contributor_count : 4 - index
      });
    })
  };
  const coverage = {
    version: 2,
    schema_version: 2,
    repository_identity: identity,
    repo,
    source_run_id: runId,
    requested_window: source?.requested_window ?? null,
    status: periods.some(period => coverageOverrides[period]?.status === "partial") ? "partial" : "full",
    periods: periods.map(period => monthCoverage(period, coverageOverrides[period] ?? {})),
    resources: fullCoverageResources(),
    limitations: []
  };
  const makeModel = (name, scores) => {
    const config = modelConfig(name);
    const health = {
      schema_version: 2,
      repository_identity: identity,
      repo,
      source_run_id: runId,
      ...(source ? { source: structuredClone(source) } : {}),
      model: config,
      periods: periods.map((period, index) => healthPeriod(period, scores[index] ?? 70))
    };
    const explanation = {
      version: 2,
      schema_version: 2,
      repository_identity: identity,
      repo,
      source_run_id: runId,
      model_id: name,
      configuration_source: "embedded",
      periods: periods.map((period, index) => explanationPeriod(period, scores[index] ?? 70, config))
    };
    return { health, explanation };
  };
  const baseline = makeModel("baseline-v1", baselineScores);
  const calibrated = makeModel("calibrated-v1", calibratedScores);
  for (const [period, active] of Object.entries(activeByPeriod)) {
    for (const model of [baseline, calibrated]) {
      const health = model.health.periods.find(item => item.period === period);
      const explanation = model.explanation.periods.find(item => item.period === period);
      if (!health || !explanation) continue;
      health.components = Object.fromEntries(COMPONENTS.map(key => [key, active.includes(key) ? health.score : null]));
      explanation.components = explanation.components.map(item => {
        const available = active.includes(item.key);
        const effectiveWeight = available
          ? model.health.model.component_weights[item.key] /
            active.reduce((sum, key) => sum + model.health.model.component_weights[key], 0)
          : null;
        return {
          ...item,
          score: available ? health.score : null,
          available,
          effective_weight: effectiveWeight === null ? null : Number(effectiveWeight.toFixed(6)),
          contribution: available ? Number((health.score * effectiveWeight).toFixed(6)) : null
        };
      });
    }
  }
  return {
    schemaVersion: 2,
    repositoryIdentity: identity,
    repo,
    runId,
    startPeriod,
    endPeriod,
    summary,
    metrics,
    coverage,
    health: baseline.health,
    healthExplanation: baseline.explanation,
    calibratedHealth: calibrated.health,
    calibratedExplanation: calibrated.explanation,
    shouldNeverAppear: "unknown fields are not exported"
  };
}

function codesFor(summary, ruleId, subject) {
  return summary.limitations
    .filter(item => item.ruleId === ruleId && item.subject === subject)
    .map(item => item.code);
}

test("dashboard wording and HTML use the same frozen facts, zero and migration limitations", () => {
  const input = makeSnapshot({ metricValues: {
    "2025-01": { commit_count: 2 }, "2025-02": { commit_count: 1 }, "2025-03": { commit_count: 0 }
  } });
  const insightSummary = buildInsightSummary(input);
  const html = generateDashboardExport("html", { ...input, insightSummary }).content;
  assert.match(html, /摘要规则版本：fact-summary-v1/);
  assert.match(html, /2 → 1 → 0/);
  for (const fact of insightSummary.facts) assert.ok(html.includes(insightFactText(fact)));
  assert.ok(html.includes(insightStateMessage(insightSummary)));
  assert.match(html, /迁移应用，尚未针对本平台校准/);
  assert.match(html, /逐月证据与历史参数/);
  assert.ok(Object.isFrozen(insightSummary));
});

test("HTML rejects a stale summary after values, run or window change", () => {
  const input = makeSnapshot();
  const insightSummary = buildInsightSummary(input);
  input.metrics.items[2].commit_count = 10;
  assert.throws(() => generateDashboardExport("html", { ...input, insightSummary }), /摘要.*不一致/);
  const unchanged = makeSnapshot();
  assert.throws(() => generateDashboardExport("html", { ...unchanged,
    insightSummary: { ...insightSummary, runId: "late-run" } }), /摘要.*不一致/);
  assert.throws(() => generateDashboardExport("html", { ...unchanged,
    insightSummary: { ...insightSummary, window: { ...insightSummary.window, endPeriod: "2025-02" } } }), /摘要.*不一致/);
});

test("evidence targets remain within the exact frozen run, fact and month", () => {
  const summary = buildInsightSummary(makeSnapshot());
  const metric = summary.facts.find(fact => fact.subject.metric === "commit_count");
  const score = summary.facts.find(fact => fact.subject.modelId === "baseline-v1");
  assert.equal(insightEvidenceTarget(summary, metric, "2025-02").metric, "commit_count");
  assert.equal(insightEvidenceTarget(summary, score, "2025-03").modelId, "baseline-v1");
  assert.deepEqual(insightEvidenceTarget(summary, metric, "2025-01").repositoryIdentity, summary.repositoryIdentity);
  assert.equal(insightEvidenceTarget(summary, { ...metric }, "2025-01"), null);
  assert.equal(insightEvidenceTarget(summary, metric, "2024-12"), null);
});

test("missing evidence is explained and unknown Commit basis blocks dashboard export", () => {
  const input = makeSnapshot({ summarySource: false });
  const summary = buildInsightSummary(input);
  assert.equal(summary.status, "insufficient_evidence");
  assert.throws(() => generateDashboardExport("html", { ...input, insightSummary: summary }), /口径未知/);
  const html = insightSummaryHtml(summary);
  assert.ok(html.includes(insightStateMessage(summary)));
  assert.match(html, /资源来源依据未知/);
  const escaped = insightSummaryHtml({ ...summary, runId: '<img src=x onerror="bad">' });
  assert.match(escaped, /&lt;img/);
  assert.ok(!escaped.includes("<img"));
});

test("builds four independent strict facts, retains zero, freezes detached output, and flags migration models", () => {
  const input = makeSnapshot({
    metricValues: {
      "2025-01": { commit_count: 2, active_contributor_count: 4 },
      "2025-02": { commit_count: 1, active_contributor_count: 3 },
      "2025-03": { commit_count: 0, active_contributor_count: 2 }
    },
    baselineScores: [90, 80, 70],
    calibratedScores: [60, 70, 80]
  });
  const untouched = structuredClone(input);
  const result = buildInsightSummary(input);

  assert.equal(result.status, "facts_available");
  assert.deepEqual(result.window, { startPeriod: "2025-01", endPeriod: "2025-03", calendar: "UTC" });
  assert.equal(result.repositoryIdentity.repository_id, input.repositoryIdentity.repository_id);
  assert.deepEqual(result.facts.map(fact => fact.ruleId), [
    "metric.commit_count.monotonic_3m.v1",
    "metric.active_contributor_count.monotonic_3m.v1",
    "health.saved_score.monotonic_3m.v1",
    "health.saved_score.monotonic_3m.v1"
  ]);
  assert.deepEqual(result.facts[0].values, [2, 1, 0]);
  assert.equal(result.facts[0].direction, "strict_decline");
  assert.deepEqual(result.facts[1].values, [4, 3, 2]);
  assert.deepEqual(result.facts[2].values, [90, 80, 70]);
  assert.equal(result.facts[2].subject.modelId, "baseline-v1");
  assert.deepEqual(result.facts[3].values, [60, 70, 80]);
  assert.equal(result.facts[3].subject.modelId, "calibrated-v1");
  assert.ok(result.facts.slice(2).every(fact =>
    fact.limitationCodes.includes("migration_model_not_platform_calibrated")));
  assert.equal(result.shouldNeverAppear, undefined);
  assert.deepEqual(input, untouched);
  assert.ok(Object.isFrozen(result));
  assert.ok(Object.isFrozen(result.facts[0].evidence.months[0].resources[0]));
  assert.throws(() => { result.facts[0].values[0] = 99; }, TypeError);
  assert.deepEqual(buildInsightSummary(input), result);
  const reordered = structuredClone(input);
  reordered.metrics.items.reverse();
  reordered.coverage.periods.reverse();
  assert.deepEqual(buildInsightSummary(reordered), result);

  const github = makeSnapshot({ platform: "github" });
  const githubResult = buildInsightSummary(github);
  assert.ok(githubResult.facts.some(fact => fact.subject?.modelId === "baseline-v1"));
  assert.ok(githubResult.facts.filter(fact => fact.subject?.modelId)
    .every(fact => !fact.limitationCodes.includes("migration_model_not_platform_calibrated")));
  const giteeResult = buildInsightSummary(makeSnapshot({ platform: "gitee" }));
  assert.ok(giteeResult.facts.filter(fact => fact.subject?.modelId)
    .every(fact => fact.limitationCodes.includes("migration_model_not_platform_calibrated")));
});

test("only strict monotonic changes or a three-value tie qualify", () => {
  const input = makeSnapshot({
    metricValues: {
      "2025-01": { commit_count: 3, active_contributor_count: 2 },
      "2025-02": { commit_count: 2, active_contributor_count: 1 },
      "2025-03": { commit_count: 2, active_contributor_count: 2 }
    },
    baselineScores: [90, 80, 80],
    calibratedScores: [70, 60, 70]
  });
  const result = buildInsightSummary(input);
  assert.equal(result.status, "no_fact");
  assert.deepEqual(result.facts, []);
  assert.equal(codesFor(result, "metric.commit_count.monotonic_3m.v1", "commit_count").includes("no_qualifying_pattern"), true);
  assert.equal(codesFor(result, "metric.active_contributor_count.monotonic_3m.v1", "active_contributor_count").includes("no_qualifying_pattern"), true);
  assert.equal(codesFor(result, "health.saved_score.monotonic_3m.v1", "baseline-v1").includes("no_qualifying_pattern"), true);
  assert.equal(codesFor(result, "health.saved_score.monotonic_3m.v1", "calibrated-v1").includes("no_qualifying_pattern"), true);
});

test("three equal zeros qualify as flat values without turning unavailable values into zero", () => {
  const input = makeSnapshot({
    metricValues: {
      "2025-01": { commit_count: 0, active_contributor_count: 0 },
      "2025-02": { commit_count: 0, active_contributor_count: 0 },
      "2025-03": { commit_count: 0, active_contributor_count: 0 }
    },
    baselineScores: [0, 0, 0],
    calibratedScores: [100, 100, 100]
  });
  const result = buildInsightSummary(input);
  assert.equal(result.status, "facts_available");
  assert.equal(result.facts.length, 4);
  assert.ok(result.facts.every(fact => fact.direction === "flat"));
  assert.deepEqual(result.facts[0].values, [0, 0, 0]);
  assert.deepEqual(result.facts[2].values, [0, 0, 0]);
});

test("implicit summary window ends at the latest coverage month, not a later health row", () => {
  const input = makeSnapshot({ startPeriod: "", endPeriod: "" });
  for (const [health, explanation] of [
    [input.health, input.healthExplanation],
    [input.calibratedHealth, input.calibratedExplanation]
  ]) {
    health.periods.push(healthPeriod("2025-04", 60));
    explanation.periods.push(explanationPeriod("2025-04", 60, health.model));
  }
  const result = buildInsightSummary(input);
  assert.deepEqual(result.window, { startPeriod: "2025-01", endPeriod: "2025-03", calendar: "UTC" });
});

test("null, missing rows, partial coverage, and gaps remain distinct and never fall back to older months", () => {
  const partial = makeSnapshot({
    coverageOverrides: {
      "2025-02": { status: "partial", window_status: "partial", reasons: ["partial_month_window"] }
    }
  });
  const partialResult = buildInsightSummary(partial);
  assert.equal(partialResult.status, "insufficient_evidence");
  assert.ok(partialResult.limitations.some(item => item.code === "month_coverage_incomplete" && item.period === "2025-02"));
  assert.deepEqual(partialResult.facts, []);

  const nullValue = makeSnapshot({ metricValues: { "2025-02": { commit_count: null } } });
  const row = nullValue.metrics.items.find(item => item.period === "2025-02");
  assert.equal(row.commit_count, null);
  const nullResult = buildInsightSummary(nullValue);
  assert.ok(nullResult.limitations.some(item => item.ruleId === "metric.commit_count.monotonic_3m.v1" && item.code === "metric_value_null"));

  const missingRow = makeSnapshot();
  missingRow.metrics.items = missingRow.metrics.items.filter(item => item.period !== "2025-02");
  const missingResult = buildInsightSummary(missingRow);
  assert.ok(missingResult.limitations.some(item => item.ruleId === "metric.commit_count.monotonic_3m.v1" &&
    item.period === "2025-02" && item.code === "metrics_row_missing"));
  assert.ok(!missingResult.limitations.some(item => item.ruleId === "metric.commit_count.monotonic_3m.v1" &&
    item.period === "2025-02" && item.code === "metric_value_null"));

  const gap = makeSnapshot({
    startPeriod: "2025-01",
    endPeriod: "2025-04",
    periods: ["2025-01", "2025-02", "2025-04"],
    baselineScores: [90, 80, 70],
    calibratedScores: [60, 70, 80]
  });
  const gapResult = buildInsightSummary(gap);
  assert.deepEqual(gapResult.window, { startPeriod: "2025-02", endPeriod: "2025-04", calendar: "UTC" });
  assert.ok(gapResult.limitations.some(item => item.code === "calendar_month_gap" && item.period === "2025-03"));
  assert.ok(gapResult.limitations.some(item => item.code === "coverage_period_missing" && item.period === "2025-03"));
  assert.deepEqual(gapResult.facts, []);

  const newestPartial = makeSnapshot({
    startPeriod: "2025-01",
    endPeriod: "2025-04",
    periods: ["2025-01", "2025-02", "2025-03", "2025-04"],
    coverageOverrides: {
      "2025-04": { status: "partial", window_status: "partial", reasons: ["partial_month_window"] }
    },
    metricValues: {
      "2025-01": { commit_count: 4 }, "2025-02": { commit_count: 3 },
      "2025-03": { commit_count: 2 }, "2025-04": { commit_count: 1 }
    },
    baselineScores: [100, 90, 80, 70],
    calibratedScores: [90, 80, 70, 60]
  });
  const newestPartialResult = buildInsightSummary(newestPartial);
  assert.deepEqual(newestPartialResult.window, { startPeriod: "2025-02", endPeriod: "2025-04", calendar: "UTC" });
  assert.deepEqual(newestPartialResult.facts, []);
});

test("count facts reject fractional and negative values; short windows remain insufficient", () => {
  const invalid = makeSnapshot({ metricValues: { "2025-02": { commit_count: 1.5, active_contributor_count: -1 } } });
  const result = buildInsightSummary(invalid);
  assert.ok(result.limitations.some(item => item.ruleId === "metric.commit_count.monotonic_3m.v1" && item.code === "metric_value_invalid"));
  assert.ok(result.limitations.some(item => item.ruleId === "metric.active_contributor_count.monotonic_3m.v1" && item.code === "metric_value_invalid"));

  const nonFinite = makeSnapshot();
  nonFinite.metrics.items[1].commit_count = Number.POSITIVE_INFINITY;
  assert.throws(() => buildInsightSummary(nonFinite), error => error.code === "invalid_metrics_document");

  const short = makeSnapshot({
    startPeriod: "2025-01",
    endPeriod: "2025-02",
    periods: ["2025-01", "2025-02"]
  });
  const shortResult = buildInsightSummary(short);
  assert.equal(shortResult.status, "insufficient_evidence");
  assert.ok(shortResult.limitations.every(item => item.code === "window_too_short"));
});

test("source-v1 successful collection supports commit facts without promoting unknown actor evidence", () => {
  const legacy = makeSnapshot({ platform: "github" });
  legacy.schemaVersion = 1;
  delete legacy.repositoryIdentity;
  for (const document of [legacy.summary, legacy.metrics, legacy.coverage,
    legacy.health, legacy.healthExplanation, legacy.calibratedHealth, legacy.calibratedExplanation]) {
    delete document.schema_version;
    delete document.repository_identity;
  }
  legacy.healthExplanation.version = 1;
  legacy.calibratedExplanation.version = 1;
  legacy.coverage.version = 1;
  legacy.summary.source.schema_version = 1;
  legacy.metrics.items = legacy.metrics.items.map(({ schema_version, repository_id, ...row }) => row);
  for (const name of RESOURCE_NAMES) {
    legacy.summary.source.resources[name].collection.status = "success";
    legacy.coverage.resources[name].collection.status = "success";
    delete legacy.summary.source.resources[name].actor_identity;
    delete legacy.coverage.resources[name].actor_identity;
  }

  const result = buildInsightSummary(legacy);
  const commitFact = result.facts.find(fact => fact.subject.metric === "commit_count");
  assert.deepEqual(commitFact.values, [3, 2, 1]);
  assert.equal(commitFact.direction, "strict_decline");
  assert.equal(commitFact.evidence.months[0].resources[0].collectionStatus, "success");
  assert.equal(result.facts.some(fact => fact.subject.metric === "active_contributor_count"), false);
  assert.ok(result.limitations.some(item => item.subject === "active_contributor_count" && item.code === "resource_incomplete"));

  // Accept only the status defined by the actual source version, not either status for both.
  legacy.coverage.resources.commits.collection.status = "complete";
  assert.equal(buildInsightSummary(legacy).facts.some(fact => fact.subject.metric === "commit_count"), false);
  const v2 = makeSnapshot();
  v2.coverage.resources.commits.collection.status = "success";
  assert.equal(buildInsightSummary(v2).facts.some(fact => fact.subject.metric === "commit_count"), false);
});

test("legacy unknown source and incomplete actor identity do not become observed metric trends", () => {
  const legacy = makeSnapshot({ platform: "github" });
  legacy.schemaVersion = 1;
  delete legacy.repositoryIdentity;
  for (const document of [legacy.summary, legacy.metrics, legacy.coverage,
    legacy.health, legacy.healthExplanation, legacy.calibratedHealth, legacy.calibratedExplanation]) {
    delete document.schema_version;
    delete document.repository_identity;
  }
  legacy.healthExplanation.version = 1;
  legacy.calibratedExplanation.version = 1;
  legacy.coverage.version = 1;
  legacy.coverage.status = "unknown";
  legacy.coverage.requested_window = null;
  legacy.coverage.resources = Object.fromEntries(RESOURCE_NAMES.map(name => [name, {
    status: "unknown", collection: null, processing: null, reasons: ["source_metadata_unavailable"]
  }]));
  legacy.coverage.periods = legacy.coverage.periods.map(item => ({
    ...item, status: "unknown", window_status: "unknown", reasons: ["source_metadata_unavailable"]
  }));
  legacy.summary.source = undefined;
  legacy.metrics.items = legacy.metrics.items.map(({ schema_version, repository_id, ...row }) => row);
  const legacyResult = buildInsightSummary(legacy);
  assert.equal(legacyResult.repositoryIdentity, null);
  assert.deepEqual(legacyResult.facts, []);
  assert.ok(legacyResult.limitations.some(item => item.code === "source_basis_unknown"));
});

test("stable partial component sets preserve both saved model trends at Python precision", () => {
  const snapshot = makeSnapshot({
    activeByPeriod: Object.fromEntries(PERIODS.map(period => [period, ["activity", "collaboration"]]))
  });
  const result = buildInsightSummary(snapshot);
  const scoreFacts = result.facts.filter(fact => fact.ruleId === "health.saved_score.monotonic_3m.v1");
  assert.deepEqual(scoreFacts.map(fact => [fact.subject.modelId, fact.values]), [
    ["baseline-v1", [90, 80, 70]], ["calibrated-v1", [60, 70, 80]]
  ]);
  assert.ok(scoreFacts.every(fact => fact.evidence.months.every(month =>
    month.availableComponentKeys.join(",") === "activity,collaboration")));
  assert.equal(result.limitations.some(item => item.code === "component_set_unknown"), false);
});

test("different active component sets and invalid saved effective weights block score trends only", () => {
  const componentChanged = makeSnapshot({
    activeByPeriod: { "2025-03": ["activity", "collaboration"] }
  });
  const componentResult = buildInsightSummary(componentChanged);
  assert.ok(componentResult.facts.some(fact => fact.ruleId === "metric.commit_count.monotonic_3m.v1"));
  assert.equal(componentResult.facts.filter(fact => fact.ruleId === "health.saved_score.monotonic_3m.v1").length, 0);
  assert.ok(componentResult.limitations.some(item => item.code === "component_set_mismatch"));

  const badWeight = makeSnapshot();
  const explanation = badWeight.healthExplanation.periods.find(item => item.period === "2025-02");
  explanation.components[0].effective_weight = 0.99;
  const badWeightResult = buildInsightSummary(badWeight);
  assert.ok(badWeightResult.facts.some(fact => fact.ruleId === "metric.commit_count.monotonic_3m.v1"));
  assert.equal(badWeightResult.facts.filter(fact => fact.subject?.modelId === "baseline-v1").length, 0);
  assert.ok(badWeightResult.limitations.some(item => item.subject === "baseline-v1" && item.code === "component_set_unknown"));

  const noAvailableComponents = makeSnapshot({
    activeByPeriod: Object.fromEntries(PERIODS.map(period => [period, []]))
  });
  const noAvailableResult = buildInsightSummary(noAvailableComponents);
  assert.ok(noAvailableResult.facts.some(fact => fact.ruleId === "metric.commit_count.monotonic_3m.v1"));
  assert.equal(noAvailableResult.facts.filter(fact => fact.ruleId === "health.saved_score.monotonic_3m.v1").length, 0);
  assert.ok(noAvailableResult.limitations.some(item => item.code === "component_set_unknown"));
});

test("missing model explanations keep raw indicator facts and do not invent scores", () => {
  const input = makeSnapshot();
  input.healthExplanation = null;
  const result = buildInsightSummary(input);
  assert.ok(result.facts.some(fact => fact.ruleId === "metric.commit_count.monotonic_3m.v1"));
  assert.equal(result.facts.filter(fact => fact.ruleId === "health.saved_score.monotonic_3m.v1" && fact.subject.modelId === "baseline-v1").length, 0);
  assert.ok(result.limitations.some(item => item.subject === "baseline-v1" && item.code === "model_explanation_unavailable"));
});
