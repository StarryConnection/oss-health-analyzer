import assert from "node:assert/strict";
import test from "node:test";

import { assertPageCoverage, buildComparisonSnapshot, buildRunEvidenceSnapshot, COMPARISON_METRICS } from "../src/comparison.js";

const FULL_COMPONENTS = Object.freeze(["activity", "collaboration", "responsiveness"]);
const FULL_RESOURCES = Object.freeze(["commits", "issues", "pull_requests", "contributors", "releases"]);

test("resumed pages cannot claim full coverage for any resumed resource", () => {
  for (const name of FULL_RESOURCES) {
    const summary = { source: { resource_provenance: { resources: { [name]: { source: "page_resumed" } } } } };
    const coverage = { status: "partial", periods: [{ status: "partial" }], resources: coverageResources() };
    assert.throws(() => assertPageCoverage(summary, coverage), { code: "invalid_coverage_document" });
    coverage.resources[name].status = "partial";
    assert.doesNotThrow(() => assertPageCoverage(summary, coverage));
    coverage.status = "full";
    assert.throws(() => assertPageCoverage(summary, coverage), { code: "invalid_coverage_document" });
    coverage.status = "partial";
    coverage.periods[0].status = "full";
    assert.throws(() => assertPageCoverage(summary, coverage), { code: "invalid_coverage_document" });
  }
});

function identity({ platform = "gitlab", host = "https://gitlab.example.test", path, id = "1" }) {
  return {
    platform,
    instance_url: host,
    remote_id: id,
    path,
    visibility: "private",
    repository_id: `${platform}-${id.padStart(64, "0")}`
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

function metricValues(overrides = {}) {
  return {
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
    pr_merged_median_days: 2,
    ...overrides
  };
}

function periodCoverage(period, overrides = {}) {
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
  return Object.fromEntries(FULL_RESOURCES.map(name => [name, {
    collection: {
      status: "complete",
      time_field: name === "commits" ? "authored_date" : "created_at"
    },
    processing: { status: "success" },
    actor_identity: { status: "complete" }
  }]));
}

function coverageResources() {
  return Object.fromEntries(FULL_RESOURCES.map(name => [name, {
    status: "full",
    collection: { status: "complete" },
    processing: { status: "success" },
    actor_identity: { status: "complete" },
    reasons: []
  }]));
}

function modelPeriod(active = FULL_COMPONENTS, config = modelConfig("baseline-v1")) {
  const components = Object.fromEntries(FULL_COMPONENTS.map((key, index) => [
    key,
    active.includes(key) ? 80 - index * 5 : null
  ]));
  const totalWeight = FULL_COMPONENTS.reduce((sum, key) =>
    sum + (components[key] === null ? 0 : config.component_weights[key]), 0);
  const score = totalWeight > 0
    ? Number((FULL_COMPONENTS.reduce((sum, key) => sum +
      (components[key] === null ? 0 : components[key] * config.component_weights[key]), 0) / totalWeight).toFixed(2))
    : 0;
  const explanationComponents = FULL_COMPONENTS.map(key => {
    const configuredWeight = config.component_weights[key];
    const available = components[key] !== null;
    const effectiveWeight = available && totalWeight > 0
      ? configuredWeight / totalWeight
      : null;
    return {
      key,
      score: components[key],
      configured_weight: configuredWeight,
      effective_weight: effectiveWeight === null ? null : Number(effectiveWeight.toFixed(6)),
      contribution: available && effectiveWeight !== null
        ? Number((components[key] * effectiveWeight).toFixed(6))
        : null,
      available
    };
  });
  return {
    health: { period: "2025-01", score, level: "stable", components },
    explanation: {
      period: "2025-01",
      available: true,
      reason: null,
      components: explanationComponents
    }
  };
}

function v2Snapshot({
  repo = "group/project",
  remoteId = "1",
  runId = "run-1",
  platform = "gitlab",
  host = "https://gitlab.example.test",
  startPeriod = "2025-01",
  endPeriod = "2025-01",
  metricPeriods = ["2025-01"],
  coveragePeriods = metricPeriods.map(period => periodCoverage(period)),
  scorePeriods = metricPeriods,
  activeComponents = FULL_COMPONENTS,
  baselineConfig = modelConfig("baseline-v1"),
  calibratedConfig = modelConfig("calibrated-v1"),
  metricOverrides = {},
  sourceResourceOverrides = {}
} = {}) {
  const repositoryIdentity = identity({ platform, host, path: repo, id: remoteId });
  const metricsItems = metricPeriods.map(period => ({
    schema_version: 2,
    repository_id: repositoryIdentity.repository_id,
    repo,
    source_run_id: runId,
    period,
    ...metricValues(metricOverrides[period] ?? {})
  }));
  const source = {
    schema_version: 2,
    requested_window: { start: `${startPeriod}-01T00:00:00Z`, end_exclusive: "2025-12-01T00:00:00Z" },
    resources: { ...sourceResources(), ...sourceResourceOverrides }
  };
  const summary = {
    schema_version: 2,
    repository_identity: repositoryIdentity,
    repo,
    source_run_id: runId,
    source
  };
  const coverage = {
    version: 2,
    schema_version: 2,
    repository_identity: repositoryIdentity,
    repo,
    source_run_id: runId,
    requested_window: source.requested_window,
    status: coveragePeriods.some(item => item.status === "partial") ? "partial" : "full",
    periods: coveragePeriods,
    resources: coverageResources(),
    limitations: []
  };
  const makeModel = (config) => {
    const periods = scorePeriods.map(period => {
      const row = modelPeriod(activeComponents[period] ?? activeComponents, config);
      return { ...row.health, period };
    });
    return {
      schema_version: 2,
      repository_identity: repositoryIdentity,
      repo,
      source_run_id: runId,
      source: structuredClone(source),
      model: config,
      periods
    };
  };
  const makeExplanation = (health, modelId) => ({
    version: 2,
    schema_version: 2,
    repository_identity: repositoryIdentity,
    repo,
    source_run_id: runId,
    ...(source.commit_time_basis ? { commit_time_basis: source.commit_time_basis } : {}),
    model_id: modelId,
    configuration_source: "embedded",
    periods: health.periods.map(period => {
      const detail = modelPeriod(activeComponents[period.period] ?? activeComponents, health.model).explanation;
      return { ...detail, period: period.period };
    })
  });
  const health = makeModel(baselineConfig);
  const calibratedHealth = makeModel(calibratedConfig);
  return {
    schemaVersion: 2,
    repositoryIdentity,
    repo,
    runId,
    startPeriod,
    endPeriod,
    summary,
    metrics: {
      schema_version: 2,
      repository_identity: repositoryIdentity,
      repo,
      source_run_id: runId,
      items: metricsItems
    },
    coverage,
    health,
    healthExplanation: makeExplanation(health, health.model.name),
    calibratedHealth,
    calibratedExplanation: makeExplanation(calibratedHealth, calibratedHealth.model.name)
  };
}

function setCommitTimeBasis(snapshot, basis, timeField) {
  snapshot.summary.source.commit_time_basis = basis;
  snapshot.summary.source.resources.commits.collection.time_field = timeField;
  for (const key of ["health", "calibratedHealth"]) {
    snapshot[key].source = structuredClone(snapshot.summary.source);
  }
  for (const key of ["healthExplanation", "calibratedExplanation"]) {
    snapshot[key].commit_time_basis = basis;
  }
  return snapshot;
}

function legacySnapshot({ repo, runId, period = "2025-01" }) {
  return {
    schemaVersion: 1,
    repo,
    runId,
    startPeriod: period,
    endPeriod: period,
    summary: { repo, source_run_id: runId },
    metrics: {
    repo,
    source_run_id: runId,
    items: [{ repo, source_run_id: runId, period, ...metricValues({ commit_count: 0 }) }]
    },
    coverage: {
      version: 1,
      repo,
      source_run_id: runId,
      requested_window: null,
      status: "unknown",
      periods: [periodCoverage(period, {
        window_status: "unknown",
        status: "unknown",
        reasons: ["source_metadata_unavailable"]
      })],
      resources: Object.fromEntries(FULL_RESOURCES.map(name => [name, {
        status: "unknown", collection: null, processing: null, reasons: ["source_metadata_unavailable"]
      }])),
      limitations: [{ code: "source_metadata_unavailable" }]
    }
  };
}

function errorCode(fn) {
  try {
    fn();
  } catch (error) {
    assert.equal(typeof error?.code, "string");
    return error.code;
  }
  assert.fail("expected a coded comparison error");
}

test("repository comparison aligns UTC months and keeps zero, null, missing row, and partial distinct", () => {
  const alpha = v2Snapshot({
    repo: "group/alpha",
    remoteId: "11",
    runId: "alpha-run",
    startPeriod: "2025-01",
    endPeriod: "2025-03",
    metricPeriods: ["2025-01", "2025-02"],
    coveragePeriods: [
      periodCoverage("2025-01"),
      periodCoverage("2025-02", {
        window_status: "partial", status: "partial", reasons: ["partial_month_window"]
      }),
      periodCoverage("2025-03", { has_metrics: false, reasons: ["no_materialized_metrics"] })
    ],
    scorePeriods: ["2025-01", "2025-02"],
    metricOverrides: {
      "2025-01": { commit_count: 0, issue_closed_median_days: null, issue_closed_duration_sample_count: 0 }
    }
  });
  const beta = v2Snapshot({
    repo: "group/beta",
    remoteId: "12",
    runId: "beta-run",
    startPeriod: "2025-01",
    endPeriod: "2025-03",
    metricPeriods: ["2025-01", "2025-02", "2025-03"],
    coveragePeriods: ["2025-01", "2025-02", "2025-03"].map(period => periodCoverage(period)),
    scorePeriods: ["2025-01", "2025-02", "2025-03"]
  });

  const result = buildComparisonSnapshot({ mode: "repositories", snapshots: [alpha, beta] });
  assert.equal(result.calendar, "UTC");
  assert.deepEqual(result.months.union, ["2025-01", "2025-02", "2025-03"]);
  assert.deepEqual(result.months.intersection, ["2025-01", "2025-02", "2025-03"]);
  const january = result.months.items.find(item => item.period === "2025-01").items[0];
  assert.deepEqual(Object.keys(january.metrics), [...COMPARISON_METRICS]);
  assert.equal(january.metrics.commit_count, 0);
  assert.equal(january.metrics.issue_closed_median_days, null);
  assert.deepEqual(january.metricStates.issue_closed_median_days, {
    status: "null", reason: "no_duration_samples"
  });
  const januaryScore = result.models.baseline.periods.find(item => item.period === "2025-01").items[0];
  assert.equal(januaryScore.score, 75.5);
  const activity = januaryScore.components.find(item => item.key === "activity");
  assert.equal(activity.effectiveWeight, 0.4);
  assert.equal(activity.contribution, 32);
  assert.equal(january.status, "complete");
  assert.deepEqual(result.models.baseline.rankablePeriods, ["2025-01"]);

  const february = result.months.items.find(item => item.period === "2025-02").items[0];
  assert.equal(february.status, "partial");
  assert.equal(february.metrics.issue_opened_count, 2);
  assert.ok(result.models.baseline.periods.find(item => item.period === "2025-02")
    .reasons.includes("month_coverage_incomplete"));

  const march = result.months.items.find(item => item.period === "2025-03");
  assert.equal(march.items[0].status, "missing_row");
  assert.equal(march.items[0].metrics, null);
  assert.equal(march.items[0].metricStates.commit_count.status, "missing_row");
  assert.equal(march.items[1].status, "complete");
  assert.ok(result.models.baseline.periods.find(item => item.period === "2025-03")
    .reasons.includes("month_coverage_incomplete"));
});

test("repository mode accepts two through four distinct same-instance v2 identities only", () => {
  const two = [v2Snapshot({ repo: "group/a", remoteId: "21" }),
    v2Snapshot({ repo: "group/b", remoteId: "22" })];
  assert.equal(buildComparisonSnapshot({ mode: "repositories", snapshots: two }).selections.length, 2);
  const four = [
    ...two,
    v2Snapshot({ repo: "group/c", remoteId: "23" }),
    v2Snapshot({ repo: "group/d", remoteId: "24" })
  ];
  assert.equal(buildComparisonSnapshot({ mode: "repositories", snapshots: four }).selections.length, 4);
  assert.equal(errorCode(() => buildComparisonSnapshot({ mode: "repositories", snapshots: [two[0]] })),
    "invalid_selection_count");
  assert.equal(errorCode(() => buildComparisonSnapshot({
    mode: "repositories", snapshots: [...four, v2Snapshot({ repo: "group/e", remoteId: "25" })]
  })), "invalid_selection_count");
  assert.equal(errorCode(() => buildComparisonSnapshot({
    mode: "repositories", snapshots: [two[0], v2Snapshot({ repo: "group/a", remoteId: "21", runId: "run-2" })]
  })), "duplicate_repository");
  assert.equal(errorCode(() => buildComparisonSnapshot({
    mode: "repositories", snapshots: [two[0], v2Snapshot({ repo: "group/other", remoteId: "26", host: "https://another.example.test" })]
  })), "mixed_platform_or_instance");
  assert.equal(errorCode(() => buildComparisonSnapshot({
    mode: "repositories", snapshots: [two[0], v2Snapshot({
      repo: "owner/other", remoteId: "27", platform: "gitee", host: "https://gitee.com"
    })]
  })), "mixed_platform_or_instance");
});

test("same-repository mode keys v2 runs by stable identity and rejects repository or schema mixing", () => {
  const first = v2Snapshot({ repo: "group/repo", remoteId: "31", runId: "first" });
  const second = v2Snapshot({ repo: "group/repo", remoteId: "31", runId: "second" });
  const result = buildComparisonSnapshot({ mode: "runs", snapshots: [first, second] });
  assert.equal(result.selections.length, 2);
  const renamed = v2Snapshot({ repo: "group/renamed", remoteId: "31", runId: "renamed-run" });
  renamed.repositoryIdentity.visibility = "public";
  renamed.summary.repository_identity.visibility = "public";
  renamed.metrics.repository_identity.visibility = "public";
  renamed.coverage.repository_identity.visibility = "public";
  renamed.health.repository_identity.visibility = "public";
  renamed.healthExplanation.repository_identity.visibility = "public";
  renamed.calibratedHealth.repository_identity.visibility = "public";
  renamed.calibratedExplanation.repository_identity.visibility = "public";
  const renamedResult = buildComparisonSnapshot({ mode: "runs", snapshots: [first, renamed] });
  assert.equal(renamedResult.selections[1].repo, "group/renamed");
  assert.equal(renamedResult.selections[1].repositoryIdentity.visibility, "public");
  assert.equal(errorCode(() => buildComparisonSnapshot({ mode: "runs", snapshots: [first, first] })),
    "duplicate_run");
  assert.equal(errorCode(() => buildComparisonSnapshot({
    mode: "runs", snapshots: [first, v2Snapshot({ repo: "group/other", remoteId: "32", runId: "second" })]
  })), "different_repositories");
  assert.equal(errorCode(() => buildComparisonSnapshot({ mode: "runs", snapshots: [first, v2Snapshot({
    repo: "group/repo", remoteId: "31", runId: "different-instance", host: "https://other.example.test"
  })] })), "different_repositories");
  assert.equal(errorCode(() => buildComparisonSnapshot({
    mode: "runs", snapshots: [first, v2Snapshot({ repo: "group/repo", remoteId: "31", runId: "second" }), second]
  })), "invalid_selection_count");
  assert.equal(errorCode(() => buildComparisonSnapshot({
    mode: "runs", snapshots: [first, legacySnapshot({ repo: first.repo, runId: "legacy" })]
  })), "mixed_identity_schema");
});

test("legacy v1 GitHub repositories remain comparable as raw metrics without invented v2 identity", () => {
  const old = [
    legacySnapshot({ repo: "owner/one", runId: "old-1" }),
    legacySnapshot({ repo: "owner/two", runId: "old-2" })
  ];
  const result = buildComparisonSnapshot({ mode: "repositories", snapshots: old });
  assert.equal(result.selections[0].schemaVersion, 1);
  assert.equal(result.selections[0].repositoryIdentity, null);
  assert.equal(result.selections[0].sourceBasis.status, "unknown");
  assert.equal(result.months.items[0].items[0].metrics.commit_count, 0);
  assert.equal(result.months.items[0].items[0].status, "unknown");
  assert.equal(result.models.baseline.comparable, false);
  assert.ok(result.models.baseline.reasons.includes("source_basis_unknown"));
  assert.equal(errorCode(() => buildComparisonSnapshot({
    mode: "repositories", snapshots: [old[0], v2Snapshot({ repo: "owner/three", remoteId: "33" })]
  })), "mixed_identity_schema");
});

test("no shared UTC months yields an empty intersection and no score ranking", () => {
  const january = v2Snapshot({
    repo: "group/a", remoteId: "41", startPeriod: "2025-01", endPeriod: "2025-01"
  });
  const march = v2Snapshot({
    repo: "group/b",
    remoteId: "42",
    startPeriod: "2025-03",
    endPeriod: "2025-03",
    metricPeriods: ["2025-03"],
    coveragePeriods: [periodCoverage("2025-03")],
    scorePeriods: ["2025-03"]
  });
  const result = buildComparisonSnapshot({ mode: "repositories", snapshots: [january, march] });
  assert.deepEqual(result.months.union, ["2025-01", "2025-03"]);
  assert.deepEqual(result.months.intersection, []);
  assert.deepEqual(result.models.baseline.rankablePeriods, []);
  assert.ok(result.models.baseline.reasons.includes("no_common_months"));
});

test("same model name with different embedded parameters cannot be ranked", () => {
  const first = v2Snapshot({ repo: "group/a", remoteId: "51" });
  const changed = modelConfig("baseline-v1");
  changed.activity_caps.commit_count += 1;
  const second = v2Snapshot({ repo: "group/b", remoteId: "52", baselineConfig: changed });
  let result = buildComparisonSnapshot({ mode: "repositories", snapshots: [first, second] });
  assert.equal(result.models.baseline.definitionComparable, false);
  assert.equal(result.models.baseline.comparable, false);
  assert.ok(result.models.baseline.reasons.includes("model_parameters_mismatch"));
  assert.deepEqual(result.models.baseline.rankablePeriods, []);

  const unknown = v2Snapshot({ repo: "group/c", remoteId: "53" });
  delete unknown.health.model.duration_cap_days;
  result = buildComparisonSnapshot({ mode: "repositories", snapshots: [first, unknown] });
  assert.ok(result.models.baseline.reasons.includes("model_parameters_unknown"));
  assert.deepEqual(result.models.baseline.rankablePeriods, []);
});

test("different model IDs and different active component sets cannot be ranked", () => {
  const first = v2Snapshot({ repo: "group/a", remoteId: "61" });
  const second = v2Snapshot({ repo: "group/b", remoteId: "62" });
  second.health.model.name = "other-model";
  second.healthExplanation.model_id = "other-model";
  let result = buildComparisonSnapshot({ mode: "repositories", snapshots: [first, second] });
  assert.ok(result.models.baseline.reasons.includes("model_id_mismatch"));
  assert.equal(result.models.baseline.modelId, null);
  assert.equal(result.models.baseline.comparable, false);

  const third = v2Snapshot({ repo: "group/c", remoteId: "63", activeComponents: ["activity", "responsiveness"] });
  result = buildComparisonSnapshot({ mode: "repositories", snapshots: [first, third] });
  const period = result.models.baseline.periods[0];
  assert.equal(period.comparable, false);
  assert.ok(period.reasons.includes("component_set_mismatch"));
  const subset = period.items[1].components;
  assert.equal(subset.find(item => item.key === "activity").effectiveWeight, 0.571429);
  assert.equal(subset.find(item => item.key === "activity").contribution, 45.714286);
  assert.equal(subset.find(item => item.key === "collaboration").effectiveWeight, null);
  assert.equal(subset.find(item => item.key === "responsiveness").effectiveWeight, 0.428571);
});

test("independently rounded Python weights and contributions remain comparable without accepting tampering", () => {
  const first = v2Snapshot({ repo: "group/a", remoteId: "64", activeComponents: ["activity", "collaboration"] });
  const second = v2Snapshot({ repo: "group/b", remoteId: "65", activeComponents: ["activity", "collaboration"] });
  const before = structuredClone([first, second]);
  const result = buildComparisonSnapshot({ mode: "repositories", snapshots: [first, second] });
  const period = result.models.baseline.periods[0];
  assert.equal(period.comparable, true);
  assert.ok(period.items.every(item => item.componentSetKnown));
  assert.deepEqual([first, second], before);
  const activity = period.items[0].components.find(item => item.key === "activity");
  assert.equal(activity.effectiveWeight, 0.571429);
  assert.equal(activity.contribution, 45.714286);
  assert.ok(Math.abs(activity.contribution - activity.score * activity.effectiveWeight) > 0.00001);

  const changedContribution = structuredClone(first);
  changedContribution.healthExplanation.periods[0].components[0].contribution += 0.000002;
  assert.equal(buildRunEvidenceSnapshot(changedContribution).models.baseline.periods[0].items[0].componentSetKnown, false);
  const contributionFromRoundedWeight = structuredClone(first);
  const detail = contributionFromRoundedWeight.healthExplanation.periods[0].components[0];
  detail.contribution = Number((detail.score * detail.effective_weight).toFixed(6));
  assert.equal(buildRunEvidenceSnapshot(contributionFromRoundedWeight).models.baseline.periods[0].items[0].componentSetKnown, false);
  const changedWeight = structuredClone(first);
  changedWeight.healthExplanation.periods[0].components[0].effective_weight += 0.001;
  assert.equal(buildRunEvidenceSnapshot(changedWeight).models.baseline.periods[0].items[0].componentSetKnown, false);
});

test("source-basis differences and unknown legacy evidence block ranking", () => {
  const first = v2Snapshot({ repo: "group/a", remoteId: "71" });
  const second = setCommitTimeBasis(v2Snapshot({
    repo: "group/b",
    remoteId: "72",
    sourceResourceOverrides: { commits: { collection: { time_field: "committed_date" } } }
  }), "committed_at", "committed_date");
  assert.equal(errorCode(() => buildComparisonSnapshot({ mode: "repositories", snapshots: [first, second] })),
    "commit_time_basis_mismatch");

  const legacy = buildComparisonSnapshot({ mode: "repositories", snapshots: [
    legacySnapshot({ repo: "owner/old-a", runId: "old-a" }),
    legacySnapshot({ repo: "owner/old-b", runId: "old-b" })
  ] });
  assert.equal(legacy.models.calibrated.definitionComparable, false);
  assert.ok(legacy.models.calibrated.reasons.includes("source_basis_unknown"));

  const actorUnavailable = v2Snapshot({ repo: "group/c", remoteId: "73" });
  const actorUnavailablePartial = v2Snapshot({ repo: "group/d", remoteId: "74" });
  for (const snapshot of [actorUnavailable, actorUnavailablePartial]) {
    for (const document of [snapshot.summary, snapshot.health, snapshot.calibratedHealth]) {
      document.source.resources.commits.actor_identity.status = "unavailable";
    }
    snapshot.coverage.resources.commits.actor_identity.status = "unavailable";
    snapshot.coverage.resources.commits.status = "partial";
    snapshot.coverage.resources.commits.reasons = ["actor_identity_incomplete"];
    snapshot.coverage.status = "partial";
    snapshot.coverage.periods[0].status = "partial";
    snapshot.coverage.periods[0].reasons = ["actor_identity_incomplete", "source_incomplete"];
  }
  const unavailableResult = buildComparisonSnapshot({ mode: "repositories",
    snapshots: [actorUnavailable, actorUnavailablePartial] });
  assert.equal(unavailableResult.selections[0].sourceBasis.status, "known");
  assert.equal(unavailableResult.selections[0].sourceBasis.resources
    .find(resource => resource.name === "commits").actorIdentityStatus, "unavailable");
  assert.equal(unavailableResult.models.baseline.definitionComparable, true);
  assert.deepEqual(unavailableResult.models.baseline.rankablePeriods, []);
  assert.ok(unavailableResult.models.baseline.periods[0].reasons.includes("month_coverage_incomplete"));
});

test("release source time field accepts only the exact resource-specific composite", () => {
  const releaseTimeField = "published_at|released_at|created_at";
  const firstRelease = v2Snapshot({
    repo: "group/release-a", remoteId: "75",
    sourceResourceOverrides: { releases: { collection: { time_field: releaseTimeField } } }
  });
  const secondRelease = v2Snapshot({
    repo: "group/release-b", remoteId: "76",
    sourceResourceOverrides: { releases: { collection: { time_field: releaseTimeField } } }
  });
  const result = buildComparisonSnapshot({ mode: "repositories", snapshots: [firstRelease, secondRelease] });
  assert.equal(result.selections[0].sourceBasis.status, "known");
  assert.equal(result.selections[0].sourceBasis.resources
    .find(resource => resource.name === "releases").timeField, releaseTimeField);
  assert.deepEqual(result.models.baseline.rankablePeriods, ["2025-01"]);

  const reordered = v2Snapshot({
    repo: "group/release-reordered", remoteId: "77",
    sourceResourceOverrides: { releases: { collection: { time_field: "created_at|released_at|published_at" } } }
  });
  assert.equal(buildRunEvidenceSnapshot(reordered).selection.sourceBasis.status, "unknown");
  const crossResource = v2Snapshot({
    repo: "group/release-cross-resource", remoteId: "78",
    sourceResourceOverrides: { commits: { collection: { time_field: releaseTimeField } } }
  });
  assert.equal(buildRunEvidenceSnapshot(crossResource).selection.sourceBasis.status, "unknown");
});

test("commit time bases allow old-old and new-new, but refuse mixed, unknown and cross-month selections", () => {
  const oldOne = v2Snapshot({ repo: "group/old-one", remoteId: "74" });
  const oldTwo = v2Snapshot({ repo: "group/old-two", remoteId: "75" });
  oldOne.summary.source.resources.commits.collection.time_field =
    "commit.author.date|authored_date|commit.committer.date|committed_date";
  const oldResult = buildComparisonSnapshot({ mode: "repositories", snapshots: [oldOne, oldTwo] });
  assert.equal(oldResult.selections[0].commitTimeBasis.basis, "authored_with_committer_fallback");
  assert.equal(oldResult.selections[0].sourceBasis.status, "known");
  const oldDefault = v2Snapshot({ repo: "group/old-default", remoteId: "751" });
  delete oldDefault.summary.source.resources.commits.collection.time_field;
  assert.equal(buildComparisonSnapshot({ mode: "repositories", snapshots: [oldDefault, oldTwo] })
    .selections[0].commitTimeBasis.basis, "authored_with_committer_fallback");

  const newOne = setCommitTimeBasis(v2Snapshot({
    repo: "group/new-one", remoteId: "76",
    sourceResourceOverrides: { commits: { collection: { time_field: "committed_date" } } }
  }), "committed_at", "committed_date");
  const newTwo = setCommitTimeBasis(v2Snapshot({
    repo: "group/new-two", remoteId: "77",
    sourceResourceOverrides: { commits: { collection: { time_field: "committed_date" } } }
  }), "committed_at", "committed_date");
  const newResult = buildComparisonSnapshot({ mode: "repositories", snapshots: [newOne, newTwo] });
  assert.equal(newResult.selections[0].commitTimeBasis.basis, "committed_at");
  const giteeOne = setCommitTimeBasis(v2Snapshot({
    repo: "group/gitee-one", remoteId: "771", platform: "gitee", host: "https://gitee.com",
    sourceResourceOverrides: { commits: { collection: { time_field: "commit.committer.date" } } }
  }), "committed_at", "commit.committer.date");
  const giteeTwo = setCommitTimeBasis(v2Snapshot({
    repo: "group/gitee-two", remoteId: "772", platform: "gitee", host: "https://gitee.com",
    sourceResourceOverrides: { commits: { collection: { time_field: "commit.committer.date" } } }
  }), "committed_at", "commit.committer.date");
  assert.equal(buildComparisonSnapshot({ mode: "repositories", snapshots: [giteeOne, giteeTwo] })
    .selections[0].commitTimeBasis.basis, "committed_at");

  const mismatchedMonth = setCommitTimeBasis(v2Snapshot({
    repo: "group/new-three", remoteId: "78", startPeriod: "2025-03", endPeriod: "2025-03",
    metricPeriods: ["2025-03"], scorePeriods: ["2025-03"],
    coveragePeriods: [periodCoverage("2025-03")],
    sourceResourceOverrides: { commits: { collection: { time_field: "committed_date" } } }
  }), "committed_at", "committed_date");
  assert.equal(errorCode(() => buildComparisonSnapshot({
    mode: "repositories", snapshots: [oldOne, mismatchedMonth]
  })), "commit_time_basis_mismatch");

  const unknown = v2Snapshot({
    repo: "group/unknown", remoteId: "79",
    sourceResourceOverrides: { commits: { collection: { time_field: "future_commit_timestamp" } } }
  });
  unknown.summary.source.commit_time_basis = "committed_at";
  assert.equal(errorCode(() => buildComparisonSnapshot({ mode: "repositories", snapshots: [newOne, unknown] })),
    "commit_time_basis_unknown");
});

test("commit basis metadata conflicts across summary, health and coverage fail closed", () => {
  const first = setCommitTimeBasis(v2Snapshot({ repo: "group/a", remoteId: "80" }),
    "committed_at", "committed_date");
  first.coverage.resources.commits.collection.time_field = "authored_date";
  const second = setCommitTimeBasis(v2Snapshot({ repo: "group/b", remoteId: "81" }),
    "committed_at", "committed_date");
  assert.equal(errorCode(() => buildComparisonSnapshot({ mode: "repositories", snapshots: [first, second] })),
    "commit_time_basis_mismatch");
});

test("malformed embedded component weights remain visible but cannot be ranked", () => {
  const first = v2Snapshot({ repo: "group/a", remoteId: "74" });
  const second = v2Snapshot({ repo: "group/b", remoteId: "75" });
  second.healthExplanation.periods[0].components[0].effective_weight = 0.9;
  const result = buildComparisonSnapshot({ mode: "repositories", snapshots: [first, second] });
  assert.equal(result.models.baseline.periods[0].comparable, false);
  assert.ok(result.models.baseline.periods[0].reasons.includes("component_set_unknown"));
  assert.equal(result.models.baseline.periods[0].items[1].components[0].effectiveWeight, 0.9);
});

test("new-platform migration warning is explicit and does not rewrite model parameters", () => {
  const first = v2Snapshot({ repo: "group/a", remoteId: "81" });
  const second = v2Snapshot({ repo: "group/b", remoteId: "82" });
  const result = buildComparisonSnapshot({ mode: "repositories", snapshots: [first, second] });
  assert.deepEqual(result.warnings, [{
    code: "migration_model_not_platform_calibrated",
    platform: "gitlab",
    message: "健康度模型为迁移应用，尚未针对该平台校准。"
  }]);
  assert.deepEqual(result.models.baseline.configurations[0].parameters, first.health.model);
});

test("comparison is pure and rejects malformed ranges, metric fields, and identities", () => {
  const first = v2Snapshot({ repo: "group/a", remoteId: "91" });
  const second = v2Snapshot({ repo: "group/b", remoteId: "92" });
  const before = structuredClone([first, second]);
  buildComparisonSnapshot({ mode: "repositories", snapshots: [first, second] });
  assert.deepEqual([first, second], before);

  const badRange = { ...second, startPeriod: "2025-13", endPeriod: "2025-14" };
  assert.equal(errorCode(() => buildComparisonSnapshot({ mode: "repositories", snapshots: [first, badRange] })),
    "invalid_period_range");
  const badMetric = structuredClone(second);
  badMetric.metrics.items[0].commit_count = "0";
  assert.equal(errorCode(() => buildComparisonSnapshot({ mode: "repositories", snapshots: [first, badMetric] })),
    "invalid_metrics_document");
  const badIdentity = structuredClone(second);
  badIdentity.repositoryIdentity.repository_id = "gitlab-not-a-hash";
  assert.equal(errorCode(() => buildComparisonSnapshot({ mode: "repositories", snapshots: [first, badIdentity] })),
    "invalid_repository_identity");
  const paddedRunId = { ...second, runId: " run-2 " };
  assert.equal(errorCode(() => buildComparisonSnapshot({ mode: "repositories", snapshots: [first, paddedRunId] })),
    "invalid_snapshot_identity");
});

test("comparison result is detached from later input mutations", () => {
  const first = v2Snapshot({ repo: "group/a", remoteId: "101" });
  const second = v2Snapshot({ repo: "group/b", remoteId: "102" });
  const result = buildComparisonSnapshot({ mode: "repositories", snapshots: [first, second] });
  const january = result.months.items.find(item => item.period === "2025-01");
  const baselineJanuary = result.models.baseline.periods.find(item => item.period === "2025-01");
  const before = {
    identity: structuredClone(result.selections[0].repositoryIdentity),
    commitCount: january.items[0].metrics.commit_count,
    sourceTimeField: result.selections[0].sourceBasis.resources[0].timeField,
    model: structuredClone(result.models.baseline.configurations[0].parameters),
    effectiveWeight: baselineJanuary.items[0].components[0].effectiveWeight
  };

  first.repositoryIdentity.path = "changed/path";
  first.metrics.items[0].commit_count = 999;
  first.summary.source.resources.commits.collection.time_field = "changed.timestamp";
  first.health.model.component_weights.activity = 0.1;
  first.coverage.periods[0].status = "partial";

  assert.deepEqual(result.selections[0].repositoryIdentity, before.identity);
  assert.equal(january.items[0].metrics.commit_count, before.commitCount);
  assert.equal(result.selections[0].sourceBasis.resources[0].timeField, before.sourceTimeField);
  assert.deepEqual(result.models.baseline.configurations[0].parameters, before.model);
  assert.equal(baselineJanuary.items[0].components[0].effectiveWeight, before.effectiveWeight);
});

test("single-run evidence preserves missing months, zero and null without a second selection", () => {
  const input = v2Snapshot({
    startPeriod: "2025-01", endPeriod: "2025-03",
    metricPeriods: ["2025-01", "2025-03"],
    metricOverrides: { "2025-01": { commit_count: 0 } }
  });
  const evidence = buildRunEvidenceSnapshot(input);
  assert.equal(evidence.selection.key, JSON.stringify([input.repositoryIdentity.repository_id, input.runId]));
  assert.deepEqual(evidence.months.map(item => item.period), ["2025-01", "2025-02", "2025-03"]);
  assert.equal(evidence.months[0].metrics.commit_count, 0);
  assert.equal(evidence.months[0].metricStates.issue_closed_median_days.reason, "no_duration_samples");
  assert.equal(evidence.months[1].status, "missing_row");
  assert.equal(evidence.models.baseline.periods[1].comparable, false);
  assert.equal(evidence.models.baseline.periods[0].items.length, 1);
  assert.equal(evidence.models.baseline.periods[0].comparable, true);
  assert.equal(errorCode(() => buildComparisonSnapshot({ mode: "repositories", snapshots: [input] })),
    "invalid_selection_count");
});

test("single-run evidence retains unknown sources and rejects mixed artifact identity", () => {
  const legacy = buildRunEvidenceSnapshot(legacySnapshot({ repo: "acme/demo", runId: "old-run" }));
  assert.equal(legacy.selection.repositoryIdentity, null);
  assert.equal(legacy.selection.sourceBasis.status, "unknown");
  assert.equal(legacy.models.baseline.definitionComparable, false);
  assert.ok(legacy.models.baseline.reasons.includes("source_basis_unknown"));
  const mixed = v2Snapshot();
  mixed.coverage.repository_identity = identity({ path: mixed.repo, id: "2" });
  assert.equal(errorCode(() => buildRunEvidenceSnapshot(mixed)), "invalid_coverage_document");
});

test("single-run model evidence reuses component verification and is detached", () => {
  const input = v2Snapshot();
  input.healthExplanation.periods[0].components[0].effective_weight = 0.9;
  const before = structuredClone(input);
  const evidence = buildRunEvidenceSnapshot(input);
  assert.deepEqual(input, before);
  assert.equal(evidence.models.baseline.periods[0].comparable, false);
  assert.ok(evidence.models.baseline.periods[0].reasons.includes("component_set_unknown"));
  const frozenValues = structuredClone(evidence);
  input.health.model.component_weights.activity = 0.1;
  input.metrics.items[0].commit_count = 999;
  input.repositoryIdentity.path = "other/project";
  input.coverage.periods[0].status = "partial";
  assert.deepEqual(evidence, frozenValues);
});
