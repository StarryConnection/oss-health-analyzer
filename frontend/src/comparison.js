import { validateCandidateSnapshot } from "./candidateHealth.js";
import {
  isCoverageDocumentFor,
  isHealthDocumentFor,
  isHealthExplanationFor,
  isMetricsDocumentFor,
  isV2RepositoryIdentity,
  runIdentity,
  sameRepositoryIdentity
} from "./workspace.js";
import { commitTimeBasisEvidence, resolveSnapshotCommitTimeBasis } from "./commitTimeBasis.js";
import { isValidResourceTimeField } from "./sourceEvidence.js";

export const COMPARISON_METRICS = Object.freeze([
  "commit_count",
  "issue_opened_count",
  "issue_closed_count",
  "pr_opened_count",
  "pr_closed_count",
  "pr_merged_count",
  "pr_merge_rate",
  "active_contributor_count",
  "release_count",
  "issue_closed_duration_sample_count",
  "issue_closed_median_days",
  "pr_merged_duration_sample_count",
  "pr_merged_median_days"
]);

const MODEL_FIELDS = Object.freeze([
  "name",
  "score_range",
  "component_weights",
  "activity_caps",
  "active_contributor_cap",
  "duration_cap_days",
  "level_thresholds",
  "trend_threshold"
]);
const MODEL_COMPONENTS = Object.freeze(["activity", "collaboration", "responsiveness"]);
const ACTIVITY_METRICS = Object.freeze([
  "commit_count", "issue_opened_count", "pr_opened_count", "release_count"
]);
const RESOURCE_NAMES = Object.freeze([
  "commits", "issues", "pull_requests", "contributors", "releases"
]);
const MODEL_DEFINITIONS = Object.freeze([
  { key: "baseline", health: "health", explanation: "healthExplanation" },
  {
    key: "calibrated",
    health: "calibratedHealth",
    explanation: "calibratedExplanation"
  }
]);
const COVERAGE_REASON_CODES = new Set([
  "source_metadata_unavailable",
  "observed_months_do_not_prove_requested_window",
  "scope_limited_to_supported_resources",
  "partial_month_window",
  "outside_requested_window",
  "invalid_records_excluded",
  "undated_records_excluded",
  "no_materialized_metrics",
  "collector_filtered_records",
  "collection_records_excluded",
  "duplicate_records_removed",
  "source_incomplete",
  "resource_unavailable",
  "collection_incomplete",
  "pagination_drift_unknown",
  "actor_identity_incomplete",
  "required_input_unavailable"
]);
const SOURCE_STATUSES = new Set([
  "complete", "incomplete", "unavailable", "success", "partial", "unknown"
]);

function fail(code) {
  const error = new TypeError("Invalid comparison snapshot.");
  error.code = code;
  throw error;
}

export function assertPageCoverage(summary, coverage) {
  const source = summary?.source ?? summary?.source_metadata;
  const resumedResources = RESOURCE_NAMES.filter(name =>
    source?.resource_provenance?.resources?.[name]?.source === "page_resumed");
  if (resumedResources.length && coverage && (coverage.status === "full" ||
      resumedResources.some(name => coverage.resources?.[name]?.status === "full") ||
      coverage.periods?.some(period => period.status === "full"))) {
    fail("invalid_coverage_document");
  }
}

function isObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function isMonth(value) {
  return typeof value === "string" && /^\d{4}-(0[1-9]|1[0-2])$/.test(value);
}

function monthRange(start, end) {
  if (!isMonth(start) || !isMonth(end) || start > end) {
    fail("invalid_period_range");
  }
  const result = [];
  let [year, month] = start.split("-").map(Number);
  const [lastYear, lastMonth] = end.split("-").map(Number);
  while (year < lastYear || (year === lastYear && month <= lastMonth)) {
    result.push(`${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}`);
    month += 1;
    if (month === 13) {
      year += 1;
      month = 1;
    }
  }
  return result;
}

function stableJson(value) {
  function normalize(item, ancestors) {
    if (item === null || typeof item === "string" || typeof item === "boolean") return item;
    if (typeof item === "number") {
      if (!Number.isFinite(item)) throw new TypeError("non-finite");
      return item;
    }
    if (Array.isArray(item)) return item.map(child => normalize(child, ancestors));
    if (!isObject(item) || ancestors.has(item)) throw new TypeError("non-json");
    const nested = new Set(ancestors);
    nested.add(item);
    const result = {};
    for (const key of Object.keys(item).sort()) {
      if (item[key] === undefined) throw new TypeError("undefined");
      result[key] = normalize(item[key], nested);
    }
    return result;
  }
  try {
    return JSON.stringify(normalize(value, new Set()));
  } catch {
    return null;
  }
}

function finiteNumber(value) {
  return typeof value === "number" && Number.isFinite(value);
}

function safeCode(value, fallback = "unclassified_reason") {
  return typeof value === "string" && /^[a-z][a-z0-9_]{0,63}$/.test(value)
    ? value
    : fallback;
}

function checkedV2Identity(value, repo) {
  if (!isV2RepositoryIdentity(value)) fail("invalid_repository_identity");
  const fields = ["instance_url", "path", "platform", "remote_id", "repository_id", "visibility"];
  if (Object.keys(value).sort().join("\0") !== fields.join("\0") ||
      fields.some(field => typeof value[field] !== "string" || !value[field].trim()) ||
      value.path !== repo ||
      !["github", "gitee", "gitlab"].includes(value.platform) ||
      !new RegExp(`^${value.platform}-[a-f0-9]{64}$`).test(value.repository_id) ||
      !/^(0|[1-9]\d*)$/.test(value.remote_id) ||
      !["public", "private", "internal", "unknown"].includes(value.visibility)) {
    fail("invalid_repository_identity");
  }
  let parsed;
  try {
    parsed = new URL(value.instance_url);
  } catch {
    fail("invalid_repository_identity");
  }
  const normalizedUrl = `${parsed.protocol}//${parsed.host}${parsed.pathname.replace(/\/$/, "")}`;
  if (parsed.protocol !== "https:" || parsed.username || parsed.password || parsed.search ||
      parsed.hash || parsed.hostname !== parsed.hostname.toLowerCase() ||
      parsed.pathname.includes("//") || parsed.pathname.includes("%") ||
      normalizedUrl !== value.instance_url) {
    fail("invalid_repository_identity");
  }
  return Object.fromEntries(fields.map(field => [field, value[field]]));
}

function matchesDocument(document, { repositoryIdentity, repo, runId }) {
  if (!isObject(document) || document.repo !== repo || document.source_run_id !== runId) return false;
  const schemaVersion = repositoryIdentity ? 2 : 1;
  if (schemaVersion === 2) {
    return document.schema_version === 2 && sameRepositoryIdentity(document.repository_identity, repositoryIdentity);
  }
  return document.schema_version !== 2 && document.repository_identity == null;
}

function sameStableRepository(left, right) {
  return ["platform", "instance_url", "remote_id", "repository_id"]
    .every(field => left?.[field] === right?.[field]);
}

function validModelParameters(document) {
  const model = document?.model;
  if (!isObject(model) || typeof model.name !== "string" || !model.name.trim() ||
      MODEL_FIELDS.some(field => !Object.prototype.hasOwnProperty.call(model, field))) {
    return null;
  }
  const componentWeights = model.component_weights;
  const activityCaps = model.activity_caps;
  const thresholds = model.level_thresholds;
  if (!Array.isArray(model.score_range) || model.score_range.length !== 2 ||
      !model.score_range.every(finiteNumber) ||
      model.score_range[0] !== 0 || model.score_range[1] !== 100 ||
      !isObject(componentWeights) ||
      Object.keys(componentWeights).sort().join("\0") !== [...MODEL_COMPONENTS].sort().join("\0") ||
      !Object.values(componentWeights).every(value => finiteNumber(value) && value >= 0 && value <= 1) ||
      Math.abs(Object.values(componentWeights).reduce((sum, value) => sum + value, 0) - 1) > 1e-6 ||
      !isObject(activityCaps) ||
      Object.keys(activityCaps).sort().join("\0") !== [...ACTIVITY_METRICS].sort().join("\0") ||
      !Object.values(activityCaps).every(value => Number.isInteger(value) && value > 0) ||
      !Number.isInteger(model.active_contributor_cap) || model.active_contributor_cap <= 0 ||
      !finiteNumber(model.duration_cap_days) || model.duration_cap_days <= 0 ||
      !isObject(thresholds) ||
      Object.keys(thresholds).sort().join("\0") !== ["healthy", "stable", "warning"].sort().join("\0") ||
      !Object.values(thresholds).every(value => finiteNumber(value) && value >= 0 && value <= 100) ||
      !(thresholds.healthy > thresholds.stable && thresholds.stable > thresholds.warning) ||
      !finiteNumber(model.trend_threshold) || model.trend_threshold <= 0) {
    return null;
  }
  const parameters = Object.fromEntries(MODEL_FIELDS.map(field => [field, model[field]]));
  const serialized = stableJson(parameters);
  return serialized === null ? null : JSON.parse(serialized);
}

function indexPeriods(document) {
  const result = new Map();
  for (const item of document?.periods ?? []) result.set(item.period, item);
  return result;
}

function sourceBasis(snapshot) {
  const coverage = snapshot.coverage;
  const source = snapshot.summary?.source ?? snapshot.summary?.source_metadata;
  const resources = coverage?.resources;
  if (!coverage || !isObject(resources) || !isObject(source) ||
      source.schema_version !== coverage.version || !isObject(source.resources) ||
      ![1, 2].includes(coverage.version) || coverage.status === "unknown") {
    return { status: "unknown", reason: "source_basis_unknown", signature: null, resources: [] };
  }

  const rows = [];
  for (const name of RESOURCE_NAMES) {
    const evidence = resources[name];
    const declared = source.resources[name];
    if (!isObject(evidence) || !isObject(declared) ||
        !["full", "partial"].includes(evidence.status) ||
        !isObject(evidence.collection) || !isObject(evidence.processing)) {
      return { status: "unknown", reason: "source_basis_unknown", signature: null, resources: [] };
    }
    const actorStatus = evidence.actor_identity?.status ?? "not_applicable";
    const timeField = declared.collection?.time_field ?? declared.time_field ?? null;
    if ((typeof timeField !== "string" && timeField !== null) ||
        (timeField !== null && !isValidResourceTimeField(name, timeField)) ||
        (actorStatus !== "not_applicable" &&
          !["complete", "incomplete", "unavailable", "unknown"].includes(actorStatus))) {
      return { status: "unknown", reason: "source_basis_unknown", signature: null, resources: [] };
    }
    rows.push({
      name,
      status: evidence.status,
      collectionStatus: SOURCE_STATUSES.has(evidence.collection.status)
        ? evidence.collection.status
        : "unknown",
      processingStatus: SOURCE_STATUSES.has(evidence.processing.status)
        ? evidence.processing.status
        : "unknown",
      actorIdentityStatus: actorStatus,
      timeField
    });
  }
  const basis = {
    schemaVersion: coverage.version,
    platform: snapshot.identity?.platform ?? "github",
    instanceUrl: snapshot.identity?.instance_url ?? "https://github.com",
    identityBasis: snapshot.schemaVersion === 2 ? "repository_identity" : "legacy_v1_repo",
    resources: rows
  };
  return {
    status: "known",
    reason: null,
    signature: stableJson(basis),
    ...basis
  };
}

function periodsFor(snapshot) {
  if (snapshot.startPeriod && snapshot.endPeriod) {
    return monthRange(snapshot.startPeriod, snapshot.endPeriod);
  }
  const months = new Set([
    ...snapshot.metricRows.keys(),
    ...snapshot.coveragePeriods.keys(),
    ...snapshot.models.baseline.healthPeriods.keys(),
    ...snapshot.models.calibrated.healthPeriods.keys()
  ]);
  return [...months].sort();
}

function prepareSnapshot(input) {
  if (!isObject(input) || typeof input.repo !== "string" || !input.repo.trim() ||
      input.repo !== input.repo.trim() || typeof input.runId !== "string" ||
      !input.runId.trim() || input.runId !== input.runId.trim() ||
      ![1, 2].includes(input.schemaVersion)) {
    fail("invalid_snapshot_identity");
  }
  const identity = input.schemaVersion === 2
    ? checkedV2Identity(input.repositoryIdentity, input.repo)
    : null;
  if (input.schemaVersion === 1 && input.repositoryIdentity != null) {
    fail("invalid_repository_identity");
  }
  if (input.schemaVersion === 1 && input.platform != null && input.platform !== "github") {
    fail("unsupported_legacy_platform");
  }
  if (input.schemaVersion === 1 && input.instance_url != null &&
      input.instance_url !== "https://github.com") {
    fail("unsupported_legacy_instance");
  }
  const run = {
    schema_version: input.schemaVersion,
    repository_identity: identity,
    repo: input.repo,
    source_run_id: input.runId
  };
  const key = runIdentity(run);
  if (!key) fail("invalid_snapshot_identity");
  const rangeFields = [input.startPeriod, input.endPeriod].filter(value => value != null && value !== "");
  if (rangeFields.length === 1 || rangeFields.some(value => !isMonth(value)) ||
      (rangeFields.length === 2 && input.startPeriod > input.endPeriod)) {
    fail("invalid_period_range");
  }
  const options = {
    repo: input.repo,
    runId: input.runId,
    repositoryId: identity?.repository_id ?? "",
    repositoryIdentity: identity,
    startPeriod: input.startPeriod ?? "",
    endPeriod: input.endPeriod ?? ""
  };
  if (input.summary != null && !matchesDocument(input.summary, options)) {
    fail("artifact_identity_mismatch");
  }
  if (input.metrics != null && (!isMetricsDocumentFor(input.metrics, options) ||
      input.metrics.items.some(row => COMPARISON_METRICS.some(field =>
        !Object.prototype.hasOwnProperty.call(row, field) ||
        (row[field] !== null && !finiteNumber(row[field])))))) {
    fail("invalid_metrics_document");
  }
  if (input.coverage != null && !isCoverageDocumentFor(input.coverage, options)) {
    fail("invalid_coverage_document");
  }
  assertPageCoverage(input.summary, input.coverage);

  const models = {};
  for (const definition of MODEL_DEFINITIONS) {
    const health = input[definition.health] ?? null;
    const explanation = input[definition.explanation] ?? null;
    const modelId = health?.model?.name;
    if (health && (typeof modelId !== "string" ||
        !isHealthDocumentFor(health, { ...options, modelId }))) {
      fail("invalid_health_document");
    }
    if (explanation && (!health || !isHealthExplanationFor(explanation, {
      ...options,
      modelId,
      healthPeriods: health.periods
    }))) {
      fail("invalid_health_explanation");
    }
    models[definition.key] = {
      health,
      explanation,
      parameters: validModelParameters(health),
      healthPeriods: indexPeriods(health),
      explanationPeriods: indexPeriods(explanation)
    };
  }

  const metricRows = new Map((input.metrics?.items ?? []).map(row => [row.period, row]));
  const coveragePeriods = indexPeriods(input.coverage);
  const candidate = validateCandidateSnapshot(input);
  const prepared = {
    schemaVersion: input.schemaVersion,
    identity,
    repo: input.repo,
    runId: input.runId,
    key,
    startPeriod: input.startPeriod || "",
    endPeriod: input.endPeriod || "",
    summary: input.summary ?? null,
    metricsAvailable: input.metrics != null,
    coverage: input.coverage ?? null,
    health: input.health ?? null,
    healthExplanation: input.healthExplanation ?? null,
    calibratedHealth: input.calibratedHealth ?? null,
    calibratedExplanation: input.calibratedExplanation ?? null,
    candidateHealth: input.candidateHealth ?? null,
    candidateExplanation: input.candidateExplanation ?? null,
    candidate,
    metricRows,
    coveragePeriods,
    models
  };
  prepared.periods = periodsFor(prepared);
  prepared.sourceBasis = sourceBasis(prepared);
  prepared.commitTimeBasis = resolveSnapshotCommitTimeBasis(prepared);
  prepared.commitTimeBasisEvidence = commitTimeBasisEvidence(prepared);
  return prepared;
}

function validateSelections(mode, inputs) {
  if (mode !== "repositories" && mode !== "runs") fail("invalid_comparison_mode");
  if (!Array.isArray(inputs) || (mode === "repositories"
      ? inputs.length < 2 || inputs.length > 4
      : inputs.length !== 2)) {
    fail("invalid_selection_count");
  }
  const snapshots = inputs.map(prepareSnapshot);
  const versions = new Set(snapshots.map(item => item.schemaVersion));
  if (versions.size !== 1) fail("mixed_identity_schema");
  const runKeys = snapshots.map(item => item.key);
  if (new Set(runKeys).size !== runKeys.length) fail("duplicate_run");

  if (mode === "repositories") {
    const repos = snapshots.map(item => item.schemaVersion === 2
      ? item.identity.repository_id
      : item.repo);
    if (new Set(repos).size !== repos.length) fail("duplicate_repository");
    if (snapshots[0].schemaVersion === 2) {
      const { platform, instance_url: instanceUrl } = snapshots[0].identity;
      if (snapshots.some(item => item.identity.platform !== platform ||
          item.identity.instance_url !== instanceUrl)) {
        fail("mixed_platform_or_instance");
      }
    }
  } else {
    const [first, second] = snapshots;
    const sameRepository = first.schemaVersion === 2
      ? sameStableRepository(first.identity, second.identity)
      : first.repo === second.repo;
    if (!sameRepository) fail("different_repositories");
    if (first.runId === second.runId) fail("duplicate_run");
  }
  if (snapshots.some(item => item.commitTimeBasis.status === "mismatch")) {
    fail("commit_time_basis_mismatch");
  }
  if (snapshots.some(item => item.commitTimeBasis.status !== "known")) {
    fail("commit_time_basis_unknown");
  }
  if (new Set(snapshots.map(item => item.commitTimeBasis.basis)).size > 1) {
    fail("commit_time_basis_mismatch");
  }
  return snapshots;
}

function metricState(row, field) {
  if (!row) return { status: "missing_row", reason: "metrics_row_missing" };
  if (row[field] !== null) return { status: "value", reason: null };
  const sampleField = field === "issue_closed_median_days"
    ? "issue_closed_duration_sample_count"
    : field === "pr_merged_median_days" ? "pr_merged_duration_sample_count" : null;
  return {
    status: "null",
    reason: sampleField && row[sampleField] === 0
      ? "no_duration_samples"
      : "metric_value_unavailable"
  };
}

function monthCell(snapshot, period) {
  const withinRange = snapshot.periods.includes(period);
  const row = snapshot.metricRows.get(period) ?? null;
  const evidence = snapshot.coveragePeriods.get(period) ?? null;
  const reasons = [];
  let status;
  if (!withinRange) {
    status = "outside_window";
    reasons.push("outside_selected_window");
  } else if (!snapshot.metricsAvailable) {
    status = "artifact_unavailable";
    reasons.push("metrics_artifact_unavailable");
  } else if (!row) {
    status = "missing_row";
    reasons.push(evidence?.reasons?.includes("no_materialized_metrics")
      ? "no_materialized_metrics"
      : "metrics_row_missing");
  } else if (!evidence) {
    status = "unknown";
    reasons.push(snapshot.coverage ? "coverage_period_missing" : "coverage_artifact_unavailable");
  } else if (evidence.has_metrics === false) {
    status = "inconsistent";
    reasons.push("coverage_metrics_mismatch");
  } else if (evidence.status === "full" && evidence.window_status === "full") {
    status = "complete";
  } else if (evidence.status === "partial" || evidence.window_status === "partial") {
    status = "partial";
  } else if (evidence.status === "missing" || evidence.window_status === "missing") {
    status = "missing_coverage";
  } else {
    status = "unknown";
    reasons.push("coverage_status_unknown");
  }
  for (const reason of evidence?.reasons ?? []) {
    reasons.push(COVERAGE_REASON_CODES.has(reason) ? reason : "unknown_coverage_reason");
  }
  const metrics = row
    ? Object.fromEntries(COMPARISON_METRICS.map(field => [field, row[field]]))
    : null;
  const metricStates = Object.fromEntries(COMPARISON_METRICS.map(field => [field, metricState(row, field)]));
  return {
    runKey: snapshot.key,
    status,
    coverageStatus: evidence?.status ?? (snapshot.coverage ? "unknown" : "unavailable"),
    windowStatus: evidence?.window_status ?? "unknown",
    metricsRowPresent: Boolean(row),
    metrics,
    metricStates,
    reasons: [...new Set(reasons)]
  };
}

function scoreCell(snapshot, modelKey, period) {
  const model = snapshot.models[modelKey];
  const healthPeriod = model.healthPeriods.get(period) ?? null;
  const explanation = model.explanationPeriods.get(period) ?? null;
  const components = isObject(healthPeriod?.components) ? healthPeriod.components : null;
  const explanationComponents = Array.isArray(explanation?.components) ? explanation.components : [];
  const explanationByKey = new Map(explanationComponents
    .filter(item => isObject(item) && typeof item.key === "string")
    .map(item => [item.key, item]));
  const componentKeys = components ? Object.keys(components).sort() : [];
  const detailKeys = [...explanationByKey.keys()].sort();
  const parameters = model.parameters;
  const configuredWeights = parameters?.component_weights;
  const componentKeysKnown = Boolean(
    componentKeys.join("\0") === [...MODEL_COMPONENTS].sort().join("\0") &&
    componentKeys.length === detailKeys.length && componentKeys.join("\0") === detailKeys.join("\0")
  );
  const availableWeight = componentKeysKnown && configuredWeights
    ? componentKeys.reduce((sum, key) => sum + (components[key] === null ? 0 : configuredWeights[key]), 0)
    : null;
  const detailsKnown = componentKeysKnown && availableWeight !== null && componentKeys.every(key => {
    const value = components[key];
    const detail = explanationByKey.get(key);
    const configuredWeight = configuredWeights[key];
    const expectedAvailable = value !== null;
    if (!MODEL_COMPONENTS.includes(key) ||
        (value !== null && (!finiteNumber(value) || value < 0 || value > 100)) ||
        !isObject(detail) || typeof detail.available !== "boolean" ||
        detail.available !== expectedAvailable || detail.score !== value ||
        !finiteNumber(detail.configured_weight) ||
        Math.abs(detail.configured_weight - configuredWeight) > 1e-9) {
      return false;
    }
    if (!expectedAvailable || availableWeight === 0) {
      return detail.effective_weight === null && detail.contribution === null;
    }
    const expectedWeight = configuredWeight / availableWeight;
    return finiteNumber(detail.effective_weight) &&
      Math.abs(detail.effective_weight - expectedWeight) <= 0.000002 &&
      finiteNumber(detail.contribution) &&
      // Python computes contributions before rounding the displayed weight.
      Math.abs(detail.contribution - value * expectedWeight) <= 0.000001;
  });
  const componentSetKnown = Boolean(detailsKnown);
  const availableComponents = componentSetKnown
    ? componentKeys.filter(key => explanationByKey.get(key).available).sort()
    : [];
  const score = finiteNumber(healthPeriod?.score) ? healthPeriod.score : null;
  const available = Boolean(healthPeriod && explanation?.available === true && score !== null);
  let reason = null;
  if (!healthPeriod) reason = "model_period_missing";
  else if (!explanation) reason = "model_explanation_period_missing";
  else if (explanation.available !== true) reason = safeCode(explanation.reason, "model_explanation_unavailable");
  else if (score === null) reason = "score_unavailable";
  else if (!componentSetKnown) reason = "component_set_unknown";
  const componentRows = componentKeys.map(key => {
    const detail = explanationByKey.get(key) ?? {};
    return {
      key,
      score: finiteNumber(components?.[key]) ? components[key] : null,
      available: detail.available === true,
      effectiveWeight: finiteNumber(detail.effective_weight) ? detail.effective_weight : null,
      contribution: finiteNumber(detail.contribution) ? detail.contribution : null,
      reason: detail.unavailable_reason == null
        ? null
        : safeCode(detail.unavailable_reason)
    };
  });
  return {
    available,
    score,
    level: typeof healthPeriod?.level === "string" ? healthPeriod.level : null,
    reason,
    componentSetKnown,
    componentKeys,
    availableComponentKeys: availableComponents,
    components: componentRows
  };
}

function compareModel(modelKey, snapshots, monthData) {
  const configurationBySelection = snapshots.map(snapshot => {
    const model = snapshot.models[modelKey];
    const source = snapshot.sourceBasis;
    return {
      runKey: snapshot.key,
      modelId: model.health?.model?.name ?? null,
      parameters: model.parameters,
      configuredComponents: model.parameters
        ? Object.keys(model.parameters.component_weights).sort()
        : null,
      sourceBasis: {
        status: source.status,
        schemaVersion: source.schemaVersion ?? null,
        platform: source.platform ?? null,
        instanceUrl: source.instanceUrl ?? null,
        identityBasis: source.identityBasis ?? "unknown",
        resources: source.resources ?? [],
        commitTimeBasis: snapshot.commitTimeBasis
      }
    };
  });
  const reasons = [];
  if (configurationBySelection.some(item => item.modelId === null)) reasons.push("model_result_unavailable");
  if (configurationBySelection.some(item => !item.parameters)) reasons.push("model_parameters_unknown");
  if (new Set(configurationBySelection.map(item => item.modelId)).size > 1) reasons.push("model_id_mismatch");
  const parameterSignatures = configurationBySelection.map(item => stableJson(item.parameters));
  if (parameterSignatures.some(value => value === null)) reasons.push("model_parameters_unknown");
  else if (new Set(parameterSignatures).size > 1) reasons.push("model_parameters_mismatch");
  if (snapshots.some(snapshot => !snapshot.models[modelKey].explanation ||
      snapshot.models[modelKey].explanation.configuration_source !== "embedded")) {
    reasons.push("embedded_model_explanation_unknown");
  }
  if (snapshots.some(snapshot => snapshot.sourceBasis.status !== "known")) reasons.push("source_basis_unknown");
  const sourceSignatures = snapshots.map(snapshot => snapshot.sourceBasis.signature);
  if (sourceSignatures.every(value => value !== null) && new Set(sourceSignatures).size > 1) {
    reasons.push("source_basis_mismatch");
  }
  const globalReasons = [...new Set(reasons)];
  const globalCompatible = globalReasons.length === 0;
  const modelIds = [...new Set(configurationBySelection.map(item => item.modelId))];
  const periods = monthData.items.map(month => {
    const cells = month.items;
    const scoreItems = cells.map(cell => ({
      runKey: cell.runKey,
      ...scoreCell(snapshots.find(item => item.key === cell.runKey), modelKey, month.period)
    }));
    const periodReasons = [];
    if (!monthData.intersectionSet.has(month.period)) periodReasons.push("month_not_in_intersection");
    if (!globalCompatible) periodReasons.push(...globalReasons);
    if (cells.some(cell => cell.status !== "complete")) {
      periodReasons.push("month_coverage_incomplete");
    }
    if (scoreItems.some(item => !item.available)) {
      periodReasons.push("model_score_unavailable");
    }
    if (scoreItems.some(item => !item.componentSetKnown)) {
      periodReasons.push("component_set_unknown");
    } else if (new Set(scoreItems.map(item => item.availableComponentKeys.join("\0"))).size > 1) {
      periodReasons.push("component_set_mismatch");
    }
    const uniqueReasons = [...new Set(periodReasons)];
    return {
      period: month.period,
      comparable: uniqueReasons.length === 0,
      reasons: uniqueReasons,
      componentSets: scoreItems.map(item => ({ runKey: item.runKey, keys: item.availableComponentKeys })),
      items: scoreItems
    };
  });
  const rankablePeriods = periods.filter(item => item.comparable).map(item => item.period);
  return {
    modelId: modelIds.length === 1 ? modelIds[0] : null,
    comparable: rankablePeriods.length > 0,
    definitionComparable: globalCompatible,
    reasons: globalReasons.length ? globalReasons : rankablePeriods.length ? [] : [
      monthData.intersectionSet.size ? "no_rankable_months" : "no_common_months"
    ],
    rankablePeriods,
    configurations: configurationBySelection,
    periods
  };
}

function candidateCell(snapshot, period) {
  const model = snapshot.candidate;
  const item = model?.periods.find(value => value.period === period) ?? null;
  const components = item?.components ?? {};
  const componentKeys = Object.keys(components).filter(key => components[key] !== null).sort();
  return {
    runKey: snapshot.key,
    candidatePresent: Boolean(model),
    available: Boolean(item && item.score !== null),
    score: item?.score ?? null,
    level: item?.level ?? null,
    reason: !model ? "candidate_result_unavailable"
      : !item ? "candidate_period_missing"
        : item.score === null ? item.totalScoreLimitation ?? "candidate_score_unknown" : null,
    parameterSignature: model?.parameterSignature ?? null,
    inputSignature: item?.inputSignature ?? null,
    subitemSignatures: item?.subitemSignatures ?? null,
    componentSignatures: item?.componentSignatures ?? null,
    componentKeys,
    components: Object.fromEntries(MODEL_COMPONENTS.map(name => [name, components[name] ?? null])),
    // normalizeSnapshot has already validated this run's paired candidate explanation.
    componentDetails: (snapshot.candidateExplanation?.periods.find(row => row.period === period)?.components ?? [])
      .map(detail => ({
        key: detail.key,
        score: detail.score,
        available: detail.available,
        effectiveWeight: detail.effective_weight ?? null,
        contribution: detail.contribution ?? null,
        reason: detail.unavailable_reason ?? null
      })),
    availableWeight: item?.availableWeight ?? null,
    totalScoreLimitation: item?.totalScoreLimitation ?? null,
    historyBasis: item?.historyBasis ?? null
  };
}

function compareCandidate(snapshots, monthData) {
  const configurations = snapshots.map(snapshot => ({
    runKey: snapshot.key,
    modelId: snapshot.candidate?.modelId ?? null,
    parameters: snapshot.candidate?.parameters ?? null,
    parameterSignature: snapshot.candidate?.parameterSignature ?? null,
    calibrationStatus: snapshot.candidate?.calibrationStatus ?? null,
    sourceBasis: {
      status: snapshot.sourceBasis.status,
      schemaVersion: snapshot.sourceBasis.schemaVersion ?? null,
      platform: snapshot.sourceBasis.platform ?? null,
      instanceUrl: snapshot.sourceBasis.instanceUrl ?? null,
      identityBasis: snapshot.sourceBasis.identityBasis ?? "unknown",
      resources: snapshot.sourceBasis.resources ?? [],
      commitTimeBasis: snapshot.commitTimeBasis
    }
  }));
  const reasons = [];
  if (configurations.some(item => item.modelId === null)) reasons.push("candidate_result_unavailable");
  if (configurations.some(item => !item.parameters || !item.parameterSignature)) {
    reasons.push("candidate_parameters_unknown");
  }
  const parameterSignatures = configurations.map(item => stableJson(item.parameters));
  if (parameterSignatures.some(value => value === null)) reasons.push("candidate_parameters_unknown");
  else if (new Set(parameterSignatures).size > 1) reasons.push("candidate_parameters_mismatch");
  if (configurations.some(item => item.calibrationStatus !== "unvalidated" && item.modelId !== null)) {
    reasons.push("candidate_calibration_status_unknown");
  }
  if (snapshots.some(snapshot => snapshot.sourceBasis.status !== "known")) reasons.push("source_basis_unknown");
  const sourceSignatures = snapshots.map(snapshot => snapshot.sourceBasis.signature);
  if (sourceSignatures.every(value => value !== null) && new Set(sourceSignatures).size > 1) {
    reasons.push("source_basis_mismatch");
  }
  const globalReasons = [...new Set(reasons)];
  const globalCompatible = globalReasons.length === 0;
  const periods = monthData.items.map(month => {
    const scoreItems = snapshots.map(snapshot => candidateCell(snapshot, month.period));
    const periodReasons = [];
    if (!monthData.intersectionSet.has(month.period)) periodReasons.push("month_not_in_intersection");
    if (!globalCompatible) periodReasons.push(...globalReasons);
    if (month.items.some(cell => cell.status !== "complete")) periodReasons.push("month_coverage_incomplete");
    if (scoreItems.some(item => !item.available)) periodReasons.push("candidate_score_unavailable");
    if (scoreItems.some(item => !item.inputSignature || !item.subitemSignatures)) {
      periodReasons.push("candidate_evidence_unknown");
    } else {
      if (new Set(scoreItems.map(item => item.inputSignature)).size > 1) {
        periodReasons.push("candidate_input_signature_mismatch");
      }
      const signatureSets = scoreItems.map(item => stableJson(item.subitemSignatures));
      if (new Set(signatureSets).size > 1) periodReasons.push("candidate_subitem_signature_mismatch");
    }
    if (new Set(scoreItems.map(item => item.componentKeys.join("\0"))).size > 1) {
      periodReasons.push("component_set_mismatch");
    }
    const uniqueReasons = [...new Set(periodReasons)];
    return {
      period: month.period,
      comparable: uniqueReasons.length === 0,
      reasons: uniqueReasons,
      componentSets: scoreItems.map(item => ({ runKey: item.runKey, keys: item.componentKeys })),
      items: scoreItems
    };
  });
  const rankablePeriods = periods.filter(item => item.comparable).map(item => item.period);
  return {
    modelId: "candidate-v1",
    label: "candidate-v1 · 候选／未完成真实校准",
    calibrationStatus: "unvalidated",
    comparable: rankablePeriods.length > 0,
    definitionComparable: globalCompatible,
    reasons: globalReasons.length ? globalReasons : rankablePeriods.length ? [] : [
      monthData.intersectionSet.size ? "no_rankable_months" : "no_common_months"
    ],
    rankablePeriods,
    configurations,
    periods
  };
}

function selectionProjection(snapshot) {
  return {
    key: snapshot.key,
    schemaVersion: snapshot.schemaVersion,
    repo: snapshot.repo,
    runId: snapshot.runId,
    repositoryIdentity: snapshot.identity,
    periodRange: snapshot.periods.length
      ? { start: snapshot.periods[0], end: snapshot.periods.at(-1) }
      : null,
    sourceBasis: {
      status: snapshot.sourceBasis.status,
      schemaVersion: snapshot.sourceBasis.schemaVersion ?? null,
      platform: snapshot.sourceBasis.platform ?? null,
      instanceUrl: snapshot.sourceBasis.instanceUrl ?? null,
      identityBasis: snapshot.sourceBasis.identityBasis ?? "unknown",
      resources: snapshot.sourceBasis.resources ?? [],
      commitTimeBasis: snapshot.commitTimeBasis
    },
    commitTimeBasis: snapshot.commitTimeBasis,
    commitTimeBasisEvidence: snapshot.commitTimeBasisEvidence
  };
}

// A single real run uses the same artifact, source and model evidence checks.
// Consumers must still check comparability across its different months.
export function buildRunEvidenceSnapshot(input) {
  const snapshot = prepareSnapshot(input);
  const monthRows = snapshot.periods.map(period => ({
    period,
    items: [monthCell(snapshot, period)]
  }));
  const monthData = {
    items: monthRows,
    intersectionSet: new Set(snapshot.periods)
  };
  const models = Object.fromEntries(MODEL_DEFINITIONS.map(definition => [
    definition.key,
    compareModel(definition.key, [snapshot], monthData)
  ]));
  if (snapshot.candidate) models.candidate = compareCandidate([snapshot], monthData);
  return {
    schemaVersion: 1,
    calendar: "UTC",
    selection: selectionProjection(snapshot),
    months: monthRows.map(month => ({ period: month.period, ...month.items[0] })),
    models
  };
}

export function buildComparisonSnapshot({ mode, snapshots } = {}) {
  const selected = validateSelections(mode, snapshots);
  const monthSets = selected.map(item => new Set(item.periods));
  const union = [...new Set(monthSets.flatMap(set => [...set]))].sort();
  const intersection = union.filter(period => monthSets.every(set => set.has(period)));
  const intersectionSet = new Set(intersection);
  const monthRows = union.map(period => ({
    period,
    items: selected.map(snapshot => monthCell(snapshot, period))
  }));
  const months = { union, intersection, items: monthRows, intersectionSet };
  const models = Object.fromEntries(MODEL_DEFINITIONS.map(definition => [
    definition.key,
    compareModel(definition.key, selected, months)
  ]));
  if (selected.some(snapshot => snapshot.candidate)) {
    models.candidate = compareCandidate(selected, months);
  }
  const selections = selected.map(selectionProjection);
  const warnings = [...new Set(selected
    .filter(snapshot => ["gitee", "gitlab"].includes(snapshot.identity?.platform))
    .map(snapshot => snapshot.identity.platform))]
    .map(platform => ({
      code: "migration_model_not_platform_calibrated",
      platform,
      message: "健康度模型为迁移应用，尚未针对该平台校准。"
    }));
  return {
    schemaVersion: 1,
    mode,
    calendar: "UTC",
    selections,
    months: { union, intersection, items: monthRows },
    models,
    warnings
  };
}
