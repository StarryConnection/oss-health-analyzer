import assert from "node:assert/strict";
import test from "node:test";
import { createHash } from "node:crypto";

import {
  COMPARISON_EXPORT_SCHEMA_VERSION,
  buildComparisonExportSnapshot,
  comparisonExportFilename,
  comparisonHtmlReport,
  comparisonRowsAsCsv
} from "../src/comparisonExport.js";
import { buildComparisonSnapshot, COMPARISON_METRICS } from "../src/comparison.js";
import { METRIC_COLUMNS } from "../src/export.js";
import {
  emptyLibraryMetadata,
  repositoryMetadataKey,
  runMetadataKey,
  updateRepositoryMetadata,
  updateRunMetadata
} from "../src/libraryMetadata.js";
import { runIdentity } from "../src/workspace.js";

const RESOURCES = ["commits", "issues", "pull_requests", "contributors", "releases"];
const COMPONENTS = ["activity", "collaboration", "responsiveness"];

function identity({ repo, remoteId = "1", visibility = "private", instance = "https://gitlab.example.test" }) {
  return {
    platform: "gitlab",
    instance_url: instance,
    remote_id: remoteId,
    path: repo,
    visibility,
    repository_id: `gitlab-${remoteId.padStart(64, "0")}`
  };
}

function modelConfig(name, overrides = {}) {
  return {
    name,
    score_range: [0, 100],
    component_weights: { activity: 0.4, collaboration: 0.3, responsiveness: 0.3 },
    activity_caps: { commit_count: 20, issue_opened_count: 10, pr_opened_count: 10, release_count: 4 },
    active_contributor_cap: 10,
    duration_cap_days: 30,
    level_thresholds: { healthy: 80, stable: 60, warning: 40 },
    trend_threshold: 5,
    ...overrides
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

function resourceEvidence() {
  return Object.fromEntries(RESOURCES.map(name => [name, {
    collection: {
      status: "complete",
      time_field: name === "commits" ? "authored_date" : "created_at"
    },
    processing: { status: "success" },
    actor_identity: { status: "complete" }
  }]));
}

function coverageResources() {
  return Object.fromEntries(RESOURCES.map(name => [name, {
    status: "full",
    collection: { status: "complete" },
    processing: { status: "success" },
    actor_identity: { status: "complete" },
    reasons: []
  }]));
}

function makePeriod(period, config, metricOverrides = {}) {
  const components = { activity: 80, collaboration: 70, responsiveness: 60 };
  const score = Number(COMPONENTS.reduce((sum, key) =>
    sum + components[key] * config.component_weights[key], 0).toFixed(2));
  return {
    health: { period, score, level: "stable", components },
    explanation: {
      period,
      available: true,
      reason: null,
      components: COMPONENTS.map(key => ({
        key,
        score: components[key],
        configured_weight: config.component_weights[key],
        effective_weight: config.component_weights[key],
        contribution: Number((components[key] * config.component_weights[key]).toFixed(6)),
        available: true
      }))
    },
    metrics: metricValues(metricOverrides)
  };
}

function v2Snapshot({
  repo = "group/project",
  remoteId = "1",
  runId = "run-1",
  visibility = "private",
  instance = "https://gitlab.example.test",
  startPeriod = "2025-01",
  endPeriod = "2025-01",
  metricRows = ["2025-01"],
  metricOverrides = {},
  missingCoveragePeriods = [],
  baselineConfig = modelConfig("baseline-v1"),
  calibratedConfig = modelConfig("calibrated-v1")
} = {}) {
  const repositoryIdentity = identity({ repo, remoteId, visibility, instance });
  const requestedWindow = {
    start: `${startPeriod}-01T00:00:00Z`,
    end_exclusive: `${endPeriod}-01T00:00:00Z`
  };
  const periods = startPeriod ? (() => {
    const [year, month] = startPeriod.split("-").map(Number);
    return [`${year}-${String(month).padStart(2, "0")}`];
  })() : metricRows;
  const periodRows = periods.map(period => makePeriod(
    period, baselineConfig, metricOverrides[period] ?? {}
  ));
  const calibratedPeriodRows = periods.map(period => makePeriod(
    period, calibratedConfig, metricOverrides[period] ?? {}
  ));
  const source = {
    schema_version: 2,
    requested_window: requestedWindow,
    resources: resourceEvidence()
  };
  const summary = {
    schema_version: 2,
    repository_identity: repositoryIdentity,
    repo,
    source_run_id: runId,
    generated_at: "2025-02-01T00:00:00Z",
    source
  };
  const metrics = {
    schema_version: 2,
    repository_identity: repositoryIdentity,
    repo,
    source_run_id: runId,
    items: metricRows.map(period => ({
      schema_version: 2,
      repository_id: repositoryIdentity.repository_id,
      repo,
      source_run_id: runId,
      period,
      ...metricValues(metricOverrides[period] ?? {})
    }))
  };
  const coveragePeriods = periods.map(period => ({
    period,
    window_status: "full",
    status: missingCoveragePeriods.includes(period) ? "missing" : "full",
    has_metrics: !missingCoveragePeriods.includes(period),
    reasons: missingCoveragePeriods.includes(period) ? ["no_materialized_metrics"] : []
  }));
  const coverage = {
    version: 2,
    schema_version: 2,
    repository_identity: repositoryIdentity,
    repo,
    source_run_id: runId,
    requested_window: requestedWindow,
    status: missingCoveragePeriods.length ? "partial" : "full",
    periods: coveragePeriods,
    resources: coverageResources(),
    limitations: []
  };
  const health = (config, rows) => ({
    schema_version: 2,
    repository_identity: repositoryIdentity,
    repo,
    source_run_id: runId,
    source: structuredClone(source),
    model: config,
    periods: rows.map(row => row.health)
  });
  const explanation = (model, rows) => ({
    version: 2,
    schema_version: 2,
    repository_identity: repositoryIdentity,
    repo,
    source_run_id: runId,
    model_id: model.name,
    configuration_source: "embedded",
    periods: rows.map(row => ({ ...row.explanation, period: row.health.period }))
  });
  return {
    schemaVersion: 2,
    repositoryIdentity,
    repo,
    runId,
    startPeriod,
    endPeriod,
    summary,
    metrics,
    coverage,
    health: health(baselineConfig, periodRows),
    healthExplanation: explanation(baselineConfig, periodRows),
    calibratedHealth: health(calibratedConfig, calibratedPeriodRows),
    calibratedExplanation: explanation(calibratedConfig, calibratedPeriodRows)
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

function successItem(snapshot) {
  const run = {
    schema_version: 2,
    repository_identity: snapshot.repositoryIdentity,
    repo: snapshot.repo,
    source_run_id: snapshot.runId
  };
  return { run, runIdentity: runIdentity(run), status: "success", snapshot };
}

function comparisonFor(mode, items) {
  return buildComparisonSnapshot({ mode, snapshots: items
    .filter(item => item.status === "success")
    .map(item => item.snapshot) });
}

function metadataFor(run, { alias = "样本", note = "备注" } = {}) {
  const workspaceId = `workspace-${"a".repeat(64)}`;
  const repoKey = repositoryMetadataKey(run);
  const runKey = runMetadataKey(run);
  let metadata = emptyLibraryMetadata(workspaceId);
  if (repoKey) metadata = updateRepositoryMetadata(metadata, workspaceId, repoKey, { favorite: true, alias });
  if (runKey) metadata = updateRunMetadata(metadata, workspaceId, runKey, note);
  return { metadata, workspaceId };
}

function parseCsv(content) {
  const text = content.startsWith("\ufeff") ? content.slice(1) : content;
  const rows = [];
  let row = [];
  let cell = "";
  let quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (quoted) {
      if (character === '"' && text[index + 1] === '"') {
        cell += '"';
        index += 1;
      } else if (character === '"') {
        quoted = false;
      } else {
        cell += character;
      }
    } else if (character === '"') {
      quoted = true;
    } else if (character === ",") {
      row.push(cell);
      cell = "";
    } else if (character === "\r" && text[index + 1] === "\n") {
      row.push(cell);
      rows.push(row);
      row = [];
      cell = "";
      index += 1;
    } else {
      cell += character;
    }
  }
  if (cell || row.length) {
    row.push(cell);
    rows.push(row);
  }
  const headers = rows.shift();
  return rows.map(values => Object.fromEntries(headers.map((key, index) => [key, values[index] ?? ""])));
}

function build(mode, items, overrides = {}) {
  const comparison = items.filter(item => item.status === "success").length >= 2
    ? comparisonFor(mode, items)
    : null;
  return buildComparisonExportSnapshot({
    mode,
    startPeriod: "2025-01",
    endPeriod: "2025-01",
    items,
    comparison,
    generatedAt: "2026-10-12T08:00:00.000Z",
    ...overrides
  });
}

test("comparison exports retain old resource snapshots and reject cross-instance reuse", () => {
  const alpha = v2Snapshot({ repo: "group/alpha", remoteId: "11" });
  const beta = v2Snapshot({ repo: "group/beta", remoteId: "12" });
  const reused = { source: "reused", source_run_id: "origin-run",
    source_repository_identity: { ...alpha.repositoryIdentity, path: "old/alpha" },
    source_snapshot_at: "2025-02-01T00:00:00.123456Z", reused_at: "2026-10-12T00:00:00.123456Z",
    source_sha256: "a".repeat(64), parameter_fingerprint: "sha256:" + "b".repeat(64) };
  alpha.summary.source.resource_provenance = { schema_version: 1, resources: { commits: reused } };
  const before = JSON.stringify(alpha);
  const output = build("repositories", [successItem(alpha), successItem(beta)]);
  const projected = output.selections[0].sourceEvidence.resourceProvenance;
  assert.deepEqual(projected.resources.commits, reused);
  const selection = parseCsv(comparisonRowsAsCsv(output)).find(row => row.record_type === "selection");
  assert.deepEqual(JSON.parse(selection.source_evidence_json).resourceProvenance, projected);
  assert.match(comparisonHtmlReport(output), /2025-02-01T00:00:00.123456Z/);
  assert.match(comparisonHtmlReport(output), /不保证数据已更新/);
  assert.equal(JSON.stringify(alpha), before);
  alpha.summary.source.resource_provenance.resources.commits.source_repository_identity = beta.repositoryIdentity;
  assert.throws(() => build("repositories", [successItem(alpha), successItem(beta)]),
    error => error.code === "invalid_resource_provenance");
});

test("comparison export preserves the exact Release source time composite", () => {
  const releaseTimeField = "published_at|released_at|created_at";
  const first = v2Snapshot({ repo: "group/release-a", remoteId: "15" });
  const second = v2Snapshot({ repo: "group/release-b", remoteId: "16" });
  for (const snapshot of [first, second]) {
    snapshot.summary.source.resources.releases.collection.time_field = releaseTimeField;
    snapshot.summary.source.resources.commits.actor_identity.status = "unavailable";
    snapshot.coverage.resources.commits.actor_identity.status = "unavailable";
    snapshot.coverage.resources.commits.status = "partial";
    snapshot.coverage.resources.commits.reasons = ["actor_identity_incomplete"];
    snapshot.coverage.status = "partial";
    snapshot.coverage.periods[0].status = "partial";
    snapshot.coverage.periods[0].reasons = ["actor_identity_incomplete", "source_incomplete"];
    for (const key of ["health", "calibratedHealth"]) {
      snapshot[key].source = structuredClone(snapshot.summary.source);
    }
  }
  const output = build("repositories", [successItem(first), successItem(second)]);
  const projectedRelease = output.selections[0].sourceEvidence.resources
    .find(resource => resource.name === "releases");
  assert.equal(projectedRelease.timeField, releaseTimeField);
  assert.equal(output.selections[0].sourceEvidence.resources
    .find(resource => resource.name === "commits").actorIdentityStatus, "unavailable");
  assert.equal(output.comparison.models.baseline.comparable, false);
  assert.deepEqual(output.comparison.models.baseline.rankablePeriods, []);
  const selection = parseCsv(comparisonRowsAsCsv(output)).find(row => row.record_type === "selection");
  const evidence = JSON.parse(selection.source_evidence_json);
  assert.equal(evidence.resources.find(resource => resource.name === "releases").timeField, releaseTimeField);
  assert.equal(evidence.resources.find(resource => resource.name === "commits").actorIdentityStatus, "unavailable");
  assert.match(comparisonHtmlReport(output), /published_at\|released_at\|created_at/);
});

test("comparison export freezes, labels and verifies the Commit time basis", () => {
  const first = successItem(setCommitTimeBasis(v2Snapshot({ repo: "group/time-a", remoteId: "15" }),
    "committed_at", "committed_date"));
  const second = successItem(setCommitTimeBasis(v2Snapshot({ repo: "group/time-b", remoteId: "16" }),
    "committed_at", "committed_date"));
  const output = build("repositories", [first, second]);
  assert.equal(output.selections[0].commitTimeBasis.basis, "committed_at");
  assert.equal(output.selections[0].sourceEvidence.commitTimeBasis.basis, "committed_at");
  assert.equal(output.selections[0].sourceEvidence.commitTimeBasisSourceEvidence.summary.source.commit_time_basis,
    "committed_at");
  assert.equal(output.selections[0].sourceEvidence.commitTimeBasisSourceEvidence.summary.source
    .resources.commits.collection.time_field, "committed_date");
  assert.equal(output.selections[0].sourceEvidence.commitTimeBasisSourceEvidence.healthExplanation
    .commit_time_basis, "committed_at");
  const csv = comparisonRowsAsCsv(output);
  assert.equal(parseCsv(csv).find(row => row.record_type === "selection").commit_time_basis, "committed_at");
  assert.match(comparisonHtmlReport(output), /Commit 时间口径/);
  assert.match(comparisonHtmlReport(output), /提交时间（按提交者提交时间归月）/);

  const changed = structuredClone(output);
  changed.selections[0].commitTimeBasis = {
    status: "known", basis: "authored_with_committer_fallback",
    label: "作者时间优先，缺失时回退提交时间（旧口径）"
  };
  assert.throws(() => comparisonRowsAsCsv(changed),
    error => error.code === "commit_time_basis_metadata_mismatch");
  assert.throws(() => comparisonHtmlReport(changed),
    error => error.code === "commit_time_basis_metadata_mismatch");
  const changedFrozenBasis = structuredClone(output);
  changedFrozenBasis.selections[0].sourceBasis.commitTimeBasis = {
    status: "known", basis: "authored_with_committer_fallback",
    label: "作者时间优先，缺失时回退提交时间（旧口径）"
  };
  assert.throws(() => comparisonRowsAsCsv(changedFrozenBasis),
    error => error.code === "commit_time_basis_metadata_mismatch");

  const changedNativeCopy = structuredClone(output);
  changedNativeCopy.selections[0].sourceEvidence.resources.find(item => item.name === "commits").timeField = "authored_date";
  assert.throws(() => comparisonRowsAsCsv(changedNativeCopy),
    error => error.code === "commit_time_basis_metadata_mismatch");
  const changedFrozenMarker = structuredClone(output);
  changedFrozenMarker.selections[0].sourceEvidence.commitTimeBasisSourceEvidence.summary.source
    .commit_time_basis = "authored_with_committer_fallback";
  assert.throws(() => comparisonRowsAsCsv(changedFrozenMarker),
    error => error.code === "commit_time_basis_metadata_mismatch");

  const coordinatedDerivedBasis = structuredClone(output);
  const selection = coordinatedDerivedBasis.selections[0];
  const oldBasis = {
    status: "known", basis: "authored_with_committer_fallback",
    label: "作者时间优先，缺失时回退提交时间（旧口径）"
  };
  selection.commitTimeBasis = structuredClone(oldBasis);
  selection.sourceEvidence.commitTimeBasis = structuredClone(oldBasis);
  selection.sourceBasis.commitTimeBasis = structuredClone(oldBasis);
  for (const evidence of selection.commitTimeBasisEvidence) {
    evidence.status = "known";
    evidence.basis = "authored_with_committer_fallback";
    evidence.label = oldBasis.label;
  }
  selection.sourceEvidence.commitTimeBasisEvidence = structuredClone(selection.commitTimeBasisEvidence);
  assert.throws(() => comparisonRowsAsCsv(coordinatedDerivedBasis),
    error => error.code === "commit_time_basis_metadata_mismatch");
});

test("comparison export cannot bypass mixed or unknown commit time basis", () => {
  const old = successItem(v2Snapshot({ repo: "group/time-old", remoteId: "17" }));
  const current = successItem(setCommitTimeBasis(v2Snapshot({ repo: "group/time-new", remoteId: "18" }),
    "committed_at", "committed_date"));
  for (const items of [[old, current]]) {
    assert.throws(() => buildComparisonExportSnapshot({
      mode: "repositories", startPeriod: "2025-01", endPeriod: "2025-01", items
    }), error => error.code === "commit_time_basis_mismatch");
  }
  current.snapshot.summary.source.resources.commits.collection.time_field = "future_timestamp";
  current.snapshot.health.source.resources.commits.collection.time_field = "future_timestamp";
  current.snapshot.calibratedHealth.source.resources.commits.collection.time_field = "future_timestamp";
  assert.throws(() => buildComparisonExportSnapshot({
    mode: "repositories", startPeriod: "2025-01", endPeriod: "2025-01", items: [current, old]
  }), error => error.code === "commit_time_basis_unknown");
});

test("unknown single successful item cannot bypass the basis check alongside a failed item", () => {
  const valid = successItem(v2Snapshot({ repo: "group/partial-known", remoteId: "31" }));
  const failed = {
    run: {
      schema_version: 2,
      repository_identity: identity({ repo: "group/partial-failed", remoteId: "32" }),
      repo: "group/partial-failed",
      source_run_id: "failed-run"
    },
    status: "error",
    snapshot: null,
    error: { status: 503 }
  };
  failed.runIdentity = runIdentity(failed.run);
  assert.equal(build("repositories", [valid, failed]).comparison.status, "unavailable");

  const unknown = successItem(v2Snapshot({ repo: "group/partial-unknown", remoteId: "33" }));
  unknown.snapshot.summary.source.resources.commits.collection.time_field = "future_timestamp";
  assert.throws(() => build("repositories", [unknown, failed]),
    error => error.code === "commit_time_basis_unknown");
});

test("repository-mode export preserves 13 metric units, zero/null/missing rows and model evidence", () => {
  const alphaSnapshot = v2Snapshot({
    repo: "group/alpha",
    remoteId: "11",
    metricOverrides: {
      "2025-01": { commit_count: 0, issue_closed_median_days: null, issue_closed_duration_sample_count: 0 }
    }
  });
  const betaSnapshot = v2Snapshot({
    repo: "group/beta",
    remoteId: "12",
    metricRows: [],
    missingCoveragePeriods: ["2025-01"]
  });
  const items = [successItem(alphaSnapshot), successItem(betaSnapshot)];
  const output = build("repositories", items);
  assert.equal(output.schemaVersion, COMPARISON_EXPORT_SCHEMA_VERSION);
  assert.equal(Object.isFrozen(output), true);
  assert.equal(Object.isFrozen(output.selections[0].identity), true);
  assert.equal(output.comparison.status, "complete");
  assert.equal(output.comparison.rankingEnabled, true);
  assert.deepEqual(output.comparison.warnings, [{
    code: "migration_model_not_platform_calibrated",
    platform: "gitlab"
  }]);
  assert.equal(output.selections[0].months[0].metrics.commit_count, 0);
  assert.equal(output.selections[0].months[0].metricStates.issue_closed_median_days.reason, "no_duration_samples");
  assert.equal(output.selections[1].months[0].metrics, null);
  assert.equal(output.selections[1].months[0].metricStates.commit_count.status, "missing_row");
  assert.equal(output.comparison.models.baseline.configurations[0].parameters.name, "baseline-v1");
  assert.equal(output.comparison.models.baseline.periods[0].items[0].components.length, 3);
  assert.equal(output.comparison.models.baseline.periods[0].items[0].components[0].effectiveWeight, 0.4);

  const csvRows = parseCsv(comparisonRowsAsCsv(output));
  const metricRows = csvRows.filter(row => row.record_type === "metric");
  assert.deepEqual([...new Set(metricRows.filter(row => row.item_index === "1").map(row => row.metric))].sort(),
    [...COMPARISON_METRICS].sort());
  assert.deepEqual(Object.fromEntries(metricRows.filter(row => row.item_index === "1")
    .map(row => [row.metric, row.unit])), Object.fromEntries(METRIC_COLUMNS));
  assert.equal(metricRows.filter(row => row.item_index === "1").length, 13);
  assert.equal(metricRows.filter(row => row.item_index === "2").length, 13);
  const zero = metricRows.find(row => row.item_index === "1" && row.metric === "commit_count");
  const nullValue = metricRows.find(row => row.item_index === "1" && row.metric === "issue_closed_median_days");
  const absent = metricRows.find(row => row.item_index === "2" && row.metric === "commit_count");
  assert.deepEqual([zero.value, zero.value_state, zero.unit], ["0", "value", "count"]);
  assert.deepEqual([nullValue.value, nullValue.value_state, nullValue.value_reason], ["", "null", "no_duration_samples"]);
  assert.deepEqual([absent.value, absent.value_state, absent.value_reason], ["", "missing_row", "metrics_row_missing"]);
  assert.ok(absent.period_reasons_json.includes("no_materialized_metrics"));
  assert.ok(csvRows.some(row => row.record_type === "comparison_model_period" && row.components_json.includes("effectiveWeight")));
});

test("run-mode export accepts stable repository identity across path and visibility changes", () => {
  const first = successItem(v2Snapshot({ repo: "group/old-name", remoteId: "21", runId: "first", visibility: "private" }));
  const second = successItem(v2Snapshot({ repo: "group/new-name", remoteId: "21", runId: "second", visibility: "public" }));
  second.run.repository_identity.repository_id = first.run.repository_identity.repository_id;
  second.snapshot.repositoryIdentity.repository_id = first.snapshot.repositoryIdentity.repository_id;
  for (const key of ["summary", "metrics", "coverage", "health", "healthExplanation", "calibratedHealth", "calibratedExplanation"]) {
    second.snapshot[key].repository_identity.repository_id = first.run.repository_identity.repository_id;
  }
  for (const row of second.snapshot.metrics.items) row.repository_id = first.run.repository_identity.repository_id;
  second.runIdentity = runIdentity(second.run);
  const comparison = comparisonFor("runs", [first, second]);
  const output = build("runs", [first, second], { comparison });
  assert.equal(output.mode, "runs");
  assert.equal(output.selections[0].identity.path, "group/old-name");
  assert.equal(output.selections[1].identity.path, "group/new-name");
  assert.equal(output.selections[0].identity.visibility, "private");
  assert.equal(output.selections[1].identity.visibility, "public");
});

test("partial loads preserve successful metrics but never claim complete-set ranking or leak errors", () => {
  const first = successItem(v2Snapshot({ repo: "group/a", remoteId: "31" }));
  const second = successItem(v2Snapshot({ repo: "group/b", remoteId: "32" }));
  const failed = {
    run: {
      schema_version: 2,
      repository_identity: identity({ repo: "group/c", remoteId: "33" }),
      repo: "group/c",
      source_run_id: "third"
    },
    status: "error",
    snapshot: null,
    error: { status: 503, message: "glpat-fake-secret https://private.invalid C:\\user\\workspace" }
  };
  failed.runIdentity = runIdentity(failed.run);
  const items = [first, second, failed];
  const output = build("repositories", items);
  assert.equal(output.selectionIncomplete, true);
  assert.equal(output.comparison.status, "partial_success_subset");
  assert.equal(output.comparison.rankingEnabled, false);
  assert.deepEqual(output.comparison.models.baseline.rankablePeriods, []);
  assert.deepEqual(output.comparison.models.baseline.subsetRankablePeriods, ["2025-01"]);
  assert.equal(output.selections[2].failure.category, "read_failed");
  assert.equal(output.selections[0].months[0].metrics.commit_count, 3);
  const csv = comparisonRowsAsCsv(output);
  const html = comparisonHtmlReport(output);
  for (const secret of ["glpat-fake-secret", "private.invalid", "user\\workspace"]) {
    assert.equal(csv.includes(secret), false);
    assert.equal(html.includes(secret), false);
  }
  assert.equal(html.includes("仅成功读取的子集参与比较"), true);
});

test("one successful run with a failed peer exports raw evidence and an explicit no-comparison state", () => {
  const success = successItem(v2Snapshot({ repo: "group/only", remoteId: "41" }));
  const failure = {
    run: { schema_version: 2, repository_identity: identity({ repo: "group/missing", remoteId: "42" }),
      repo: "group/missing", source_run_id: "missing" },
    status: "error",
    snapshot: null,
    error: { status: 404, message: "arbitrary error should not pass through" }
  };
  failure.runIdentity = runIdentity(failure.run);
  const output = build("repositories", [success, failure]);
  assert.equal(output.comparison.status, "unavailable");
  assert.equal(output.comparison.reason, "insufficient_successful_items");
  assert.equal(output.selections[0].months[0].metrics.commit_count, 3);
  assert.equal(output.selections[1].failure.category, "artifact_missing");
  assert.equal(comparisonHtmlReport(output).includes("arbitrary error"), false);
});

test("model parameter differences remain visible and disable ranking", () => {
  const first = successItem(v2Snapshot({ repo: "group/one", remoteId: "51" }));
  const changedConfig = modelConfig("baseline-v1", {
    activity_caps: { commit_count: 21, issue_opened_count: 10, pr_opened_count: 10, release_count: 4 }
  });
  const second = successItem(v2Snapshot({ repo: "group/two", remoteId: "52", baselineConfig: changedConfig }));
  const output = build("repositories", [first, second]);
  assert.equal(output.comparison.models.baseline.subsetDefinitionComparable, false);
  assert.equal(output.comparison.models.baseline.comparable, false);
  assert.ok(output.comparison.models.baseline.reasons.includes("model_parameters_mismatch"));
  assert.equal(output.selections[0].models.baseline.parameters.activity_caps.commit_count, 20);
  assert.equal(output.selections[1].models.baseline.parameters.activity_caps.commit_count, 21);
});

test("HTML escapes special metadata and CSV treats formula-like metadata as literal text", () => {
  const item = successItem(v2Snapshot({ repo: "group/safe", remoteId: "61" }));
  const supplied = metadataFor(item.run, {
    alias: `=HYPERLINK("x")`,
    note: "<script>alert(1)</script>\n<&>"
  });
  const output = build("repositories", [item, successItem(v2Snapshot({ repo: "group/other", remoteId: "62" }))], {
    metadata: supplied.metadata,
    workspaceId: supplied.workspaceId
  });
  const html = comparisonHtmlReport(output);
  const csv = comparisonRowsAsCsv(output);
  assert.match(html, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
  assert.equal(/<script\b/i.test(html), false);
  assert.equal(/<(?:img|iframe|svg)\b/i.test(html), false);
  assert.match(html, /Content-Security-Policy/);
  assert.equal(/(?:src|href)="https?:\/\//i.test(html), false);
  assert.equal(html.includes(supplied.workspaceId), false);
  assert.equal(csv.includes(supplied.workspaceId), false);
  const row = parseCsv(csv).find(candidate => candidate.record_type === "selection" && candidate.item_index === "1");
  assert.equal(row.alias, `'=HYPERLINK("x")`);
  assert.equal(row.note, "<script>alert(1)</script>\n<&>");
  assert.equal(csv.startsWith("\ufeff"), true);
  assert.match(comparisonExportFilename(output, "html"), /^project-health-comparison_repositories_2025-01_2025-01_20261012\.html$/);
});

test("export projection and generated bytes stay detached from live loader and metadata changes", () => {
  const first = successItem(v2Snapshot({ repo: "group/frozen-a", remoteId: "71" }));
  const second = successItem(v2Snapshot({ repo: "group/frozen-b", remoteId: "72" }));
  const comparison = comparisonFor("repositories", [first, second]);
  const supplied = metadataFor(first.run, { alias: "Before", note: "Before note" });
  const items = [first, second];
  const output = build("repositories", items, { comparison, metadata: supplied.metadata });
  const csv = comparisonRowsAsCsv(output);
  const html = comparisonHtmlReport(output);
  first.snapshot.metrics.items[0].commit_count = 900;
  first.run.repository_identity.path = "group/mutated";
  supplied.metadata.repositories[first.run.repository_identity.repository_id].alias = "After";
  assert.equal(output.selections[0].repo, "group/frozen-a");
  assert.equal(output.selections[0].months[0].metrics.commit_count, 3);
  assert.equal(output.selections[0].metadata.alias, "Before");
  assert.equal(comparisonRowsAsCsv(output), csv);
  assert.equal(comparisonHtmlReport(output), html);
  assert.equal(Object.isFrozen(output.selections[0].months[0].metrics), true);
});

test("forged comparisons, cross-instance sets, duplicate selections, and invalid metadata are rejected", () => {
  const first = successItem(v2Snapshot({ repo: "group/first", remoteId: "81" }));
  const second = successItem(v2Snapshot({ repo: "group/second", remoteId: "82" }));
  const comparison = comparisonFor("repositories", [first, second]);
  const forged = structuredClone(comparison);
  forged.models.baseline.periods[0].items[0].score = 99;
  assert.throws(() => build("repositories", [first, second], { comparison: forged }),
    error => error.code === "unverified_comparison");

  const otherInstance = successItem(v2Snapshot({
    repo: "group/other", remoteId: "83", instance: "https://another.example.test"
  }));
  assert.throws(() => build("repositories", [first, otherInstance]),
    error => error.code === "mixed_platform_or_instance");
  assert.throws(() => build("repositories", [first, first]),
    error => error.code === "duplicate_run");

  const badMetadata = {
    version: 1,
    workspaceId: `workspace-${"a".repeat(64)}`,
    repositories: {},
    runs: {},
    secret: "must reject"
  };
  assert.throws(() => buildComparisonExportSnapshot({
    mode: "repositories", items: [first], metadata: badMetadata,
    startPeriod: "2025-01", endPeriod: "2025-01"
  }), error => error.code === "invalid_metadata");
  const supplied = metadataFor(first.run);
  assert.throws(() => buildComparisonExportSnapshot({
    mode: "repositories",
    items: [first],
    metadata: supplied.metadata,
    workspaceId: `workspace-${"b".repeat(64)}`,
    startPeriod: "2025-01",
    endPeriod: "2025-01"
  }), error => error.code === "invalid_metadata");
});

test("legacy v1 exports preserve raw GitHub repository identity without invented remote IDs", () => {
  const legacyItem = repo => {
    const run = { schema_version: 1, repo, source_run_id: `${repo.split("/")[1]}-run` };
    const row = {
      repo,
      source_run_id: run.source_run_id,
      period: "2025-01",
      ...metricValues({ commit_count: 0 })
    };
    const coverage = {
      version: 1,
      repo,
      source_run_id: run.source_run_id,
      requested_window: null,
      status: "unknown",
      periods: [{ period: "2025-01", window_status: "unknown", status: "unknown",
        has_metrics: true, reasons: ["source_metadata_unavailable"] }]
    };
    const snapshot = {
      schemaVersion: 1,
      repositoryIdentity: null,
      repo,
      runId: run.source_run_id,
      startPeriod: "2025-01",
      endPeriod: "2025-01",
      summary: { schema_version: 1, repo, source_run_id: run.source_run_id },
      metrics: { repo, source_run_id: run.source_run_id, items: [row] },
      coverage,
      health: null,
      healthExplanation: null,
      calibratedHealth: null,
      calibratedExplanation: null
    };
    return { run, runIdentity: runIdentity(run), status: "success", snapshot };
  };
  const first = legacyItem("owner/one");
  const second = legacyItem("owner/two");
  const output = build("repositories", [first, second]);
  assert.equal(output.selections[0].identity.identityBasis, "legacy_v1_repo");
  assert.equal(output.selections[0].identity.repo, "owner/one");
  assert.equal(Object.hasOwn(output.selections[0].identity, "remoteId"), false);
  assert.equal(output.selections[0].months[0].metrics.commit_count, 0);
  assert.equal(output.comparison.models.baseline.rankablePeriods.length, 0);
  assert.equal(comparisonRowsAsCsv(output).includes("repository_path"), true);

  const window = { start: "2025-01-01T00:00:00Z", end_exclusive: "2025-02-01T00:00:00Z" };
  const request = { version: 1, platform: "github", api_url: "https://api.github.com", auth: "anonymous",
    visibility: "public", repository_id: "1", repository_path: "owner/one", resource: "commits",
    window_start: window.start, window_end_exclusive: window.end_exclusive, per_page: 100, max_pages: 10,
    initial_url: "https://api.github.com/repos/Owner/One/commits?per_page=100&since=2025-01-01T00%3A00%3A00Z&until=2025-02-01T00%3A00%3A00Z" };
  const digest = createHash("sha256").update(JSON.stringify(Object.fromEntries(Object.keys(request).sort().map(key => [key, request[key]])))).digest("hex");
  first.snapshot.summary.source = { schema_version: 1, requested_window: window, resource_provenance: { schema_version: 1, resources: {
    commits: { source: "page_resumed", schema_version: 1, request: { version: 1, platform: "github",
      ...request },
      source_run_id: null, request_sha256: digest, checkpoint_index_sha256: "b".repeat(64),
      output_sha256: "c".repeat(64), page_count: 1, first_observed_at: "2025-01-02T00:00:00Z",
      last_observed_at: "2025-01-02T00:00:00Z", origin_run_ids: ["d".repeat(64)], limitation: "pagination_drift_unknown" }
  } } };
  first.snapshot.coverage.periods[0].status = "partial";
  first.snapshot.coverage.periods[0].reasons = ["pagination_drift_unknown"];
  const withPages = build("repositories", [first, second]);
  const projected = withPages.selections[0].sourceEvidence.resourceProvenance.resources.commits;
  assert.equal(projected.source, "page_resumed");
  assert.equal(projected.limitation, "pagination_drift_unknown");
  assert.equal(JSON.stringify(projected).includes("https://api.github.com"), false);
  assert.match(comparisonHtmlReport(withPages), /远端数据漂移未知/);
  assert.equal(withPages.selections[0].months[0].reasons.includes("pagination_drift_unknown"), true);
  first.snapshot.coverage.periods[0].status = "full";
  assert.throws(() => build("repositories", [first, second]), error => error.code === "invalid_coverage_document");
  assert.throws(() => build("repositories", [first]), error => error.code === "invalid_coverage_document");
  first.snapshot.coverage.periods[0].status = "partial";
  first.snapshot.summary.source.resource_provenance.resources.commits.request.repository_path = "other/repo";
  assert.throws(() => build("repositories", [first, second]), error => error.code === "invalid_resource_provenance");
});
