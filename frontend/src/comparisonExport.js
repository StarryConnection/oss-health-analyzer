import { assertPageCoverage, buildComparisonSnapshot, COMPARISON_METRICS } from "./comparison.js";
import { validateCandidateSnapshot, candidateModelParameters, candidatePeriodSignatureMaterial, sha256 } from "./candidateHealth.js";
import { commitTimeBasisEvidence, commitTimeBasisLabel, commitTimeBasisSourceEvidence,
  resolveSnapshotCommitTimeBasis } from "./commitTimeBasis.js";
import { METRIC_COLUMNS } from "./export.js";
import { isValidResourceTimeField } from "./sourceEvidence.js";
import {
  isCoverageDocumentFor,
  isHealthDocumentFor,
  isHealthExplanationFor,
  isMetricsDocumentFor,
  isV2RepositoryIdentity,
  runFromAnalysisItem,
  runIdentity,
  sameRepositoryIdentity
} from "./workspace.js";
import {
  isValidLibraryMetadata,
  repositoryMetadataKey,
  runMetadataKey
} from "./libraryMetadata.js";

export const COMPARISON_EXPORT_SCHEMA_VERSION = 1;
export const CANDIDATE_COMPARISON_EXPORT_SCHEMA_VERSION = 2;

const COMPONENT_KEYS = Object.freeze(["activity", "collaboration", "responsiveness"]);
const RESOURCE_KEYS = Object.freeze(["commits", "issues", "pull_requests", "contributors", "releases"]);
const MODEL_FIELDS = Object.freeze([
  "name", "score_range", "component_weights", "activity_caps",
  "active_contributor_cap", "duration_cap_days", "level_thresholds", "trend_threshold"
]);
const ITEM_STATES = new Set(["idle", "loading", "success", "error"]);
const PERIOD_PATTERN = /^\d{4}-(0[1-9]|1[0-2])$/;
const REASON_PATTERN = /^[a-z][a-z0-9_]{0,63}$/;
const SENSITIVE_REASON_PATTERNS = Object.freeze([
  /\b(?:gh[pousr]_[a-z0-9_]{12,}|github_pat_[a-z0-9_]{12,}|glpat-[a-z0-9_-]{12,})\b/i,
  /\b(?:access[_-]?token|private[_-]?token|oauth[_-]?token|refresh[_-]?token|token|pat|api[_-]?key|authorization|password|secret)\s*[:=]\s*\S+/i,
  /https?:\/\/\S+/i,
  /\\|(?:^|\s)(?:[a-z]:[\\/]|\/\/|\.\.?[\\/])/i
]);
const METRIC_UNITS = Object.freeze(Object.fromEntries(METRIC_COLUMNS));
const COMPONENT_LABELS = Object.freeze({
  activity: "活动度",
  collaboration: "协作度",
  responsiveness: "响应度"
});
const FAILURE_CATEGORIES = Object.freeze({
  401: "session_expired",
  403: "forbidden",
  404: "artifact_missing",
  default: "read_failed"
});
const LIMITATIONS = Object.freeze([
  "比较只包含本次选择的运行；失败或未完成的项目不会伪装成零值。",
  "0 为原始指标零值；null 表示无可计算值；缺少月份行保持为缺行。",
  "健康度可比性采用成果内嵌模型参数和来源口径；未知或不一致时不排名。"
]);

function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value) &&
    (Object.getPrototypeOf(value) === Object.prototype || Object.getPrototypeOf(value) === null);
}

function fail(code) {
  const error = new TypeError("无效的比较导出快照。");
  error.code = code;
  throw error;
}

function hasOwn(value, key) {
  return Object.prototype.hasOwnProperty.call(value, key);
}

function safeIdentityText(value, maximumLength = 5000) {
  if (typeof value !== "string" || !value || value.length > maximumLength ||
      /[\u0000-\u001f\u007f-\u009f]/.test(value)) return false;
  for (let index = 0; index < value.length; index += 1) {
    const code = value.charCodeAt(index);
    if (code >= 0xd800 && code <= 0xdbff) {
      const next = value.charCodeAt(index + 1);
      if (!(next >= 0xdc00 && next <= 0xdfff)) return false;
      index += 1;
    } else if (code >= 0xdc00 && code <= 0xdfff) {
      return false;
    }
  }
  return true;
}

function safeReason(value) {
  return typeof value === "string" && REASON_PATTERN.test(value) &&
    !SENSITIVE_REASON_PATTERNS.some(pattern => pattern.test(value))
    ? value
    : "unclassified_reason";
}

function canonicalJson(value, { maxNodes = 200000, maxDepth = 32 } = {}) {
  const ancestors = new Set();
  let nodes = 0;
  function visit(item, depth) {
    nodes += 1;
    if (nodes > maxNodes || depth > maxDepth) throw new TypeError("json_limit");
    if (item === null || typeof item === "string" || typeof item === "boolean") return item;
    if (typeof item === "number") {
      if (!Number.isFinite(item)) throw new TypeError("non_finite");
      return item;
    }
    if (Array.isArray(item)) {
      if (ancestors.has(item)) throw new TypeError("cycle");
      ancestors.add(item);
      const result = item.map(child => visit(child, depth + 1));
      ancestors.delete(item);
      return result;
    }
    if (!isRecord(item) || ancestors.has(item)) throw new TypeError("non_json");
    ancestors.add(item);
    const result = {};
    for (const key of Object.keys(item).sort()) {
      if (item[key] === undefined) throw new TypeError("undefined");
      result[key] = visit(item[key], depth + 1);
    }
    ancestors.delete(item);
    return result;
  }
  return JSON.stringify(visit(value, 0));
}

function jsonCopy(value) {
  return JSON.parse(canonicalJson(value));
}

function deepFreeze(value, seen = new Set()) {
  if (!value || typeof value !== "object" || seen.has(value)) return value;
  seen.add(value);
  Object.values(value).forEach(child => deepFreeze(child, seen));
  return Object.freeze(value);
}

function isMonth(value) {
  return typeof value === "string" && PERIOD_PATTERN.test(value);
}

function monthRange(start, end) {
  if (!isMonth(start) || !isMonth(end) || start > end) fail("invalid_period_range");
  const [firstYear, firstMonth] = start.split("-").map(Number);
  const [lastYear, lastMonth] = end.split("-").map(Number);
  const length = (lastYear - firstYear) * 12 + lastMonth - firstMonth + 1;
  if (length < 1 || length > 600) fail("period_range_too_large");
  const result = [];
  let year = firstYear;
  let month = firstMonth;
  for (let index = 0; index < length; index += 1) {
    result.push(`${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}`);
    month += 1;
    if (month === 13) {
      year += 1;
      month = 1;
    }
  }
  return result;
}

function validInstanceUrl(value) {
  if (typeof value !== "string" || !value) return false;
  try {
    const parsed = new URL(value);
    const normalized = `${parsed.protocol}//${parsed.host}${parsed.pathname.replace(/\/$/, "")}`;
    return parsed.protocol === "https:" && !parsed.username && !parsed.password &&
      !parsed.search && !parsed.hash && parsed.hostname === parsed.hostname.toLowerCase() &&
      !parsed.pathname.includes("//") && !parsed.pathname.includes("%") && normalized === value;
  } catch {
    return false;
  }
}

function checkedRun(run) {
  if (!isRecord(run)) fail("invalid_run_identity");
  const normalized = runFromAnalysisItem(run);
  if (!normalized) fail("invalid_run_identity");
  if (normalized.schema_version === 2) {
    const identity = normalized.repository_identity;
    const requiredFields = ["instance_url", "path", "platform", "remote_id", "repository_id", "visibility"];
    if (!isV2RepositoryIdentity(identity) ||
        Object.keys(identity).sort().join("\0") !== requiredFields.join("\0") ||
        !["github", "gitee", "gitlab"].includes(identity.platform) ||
        identity.path !== normalized.repo || !safeIdentityText(identity.path) ||
        !/^(0|[1-9]\d*)$/.test(identity.remote_id) ||
        !new RegExp(`^${identity.platform}-[a-f0-9]{64}$`).test(identity.repository_id) ||
        !["public", "private", "internal", "unknown"].includes(identity.visibility) ||
        !validInstanceUrl(identity.instance_url)) {
      fail("invalid_repository_identity");
    }
  } else if (normalized.schema_version !== 1 ||
      !/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(normalized.repo) ||
      normalized.repo.split("/").some(part => part === "." || part === "..")) {
    fail("invalid_legacy_identity");
  }
  if (!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,239}$/.test(normalized.source_run_id)) {
    fail("invalid_run_identity");
  }
  return normalized;
}

function checkedWindow(startPeriod, endPeriod) {
  const start = startPeriod ?? "";
  const end = endPeriod ?? "";
  if (typeof start !== "string" || typeof end !== "string" ||
      Boolean(start) !== Boolean(end) || (start && (!isMonth(start) || !isMonth(end) || start > end))) {
    fail("invalid_period_range");
  }
  if (start) monthRange(start, end);
  return { startPeriod: start, endPeriod: end };
}

function validateIdentityMode(mode, runs) {
  const schemaVersions = new Set(runs.map(run => run.schema_version));
  if (schemaVersions.size > 1) fail("mixed_identity_schema");
  const runKeys = runs.map(run => runIdentity(run));
  if (new Set(runKeys).size !== runKeys.length) fail("duplicate_run");

  if (mode === "repositories") {
    if (runs.length > 4) fail("invalid_selection_count");
    const keys = runs.map(run => run.schema_version === 2
      ? run.repository_identity.repository_id
      : run.repo);
    if (new Set(keys).size !== keys.length) fail("duplicate_repository");
    if (runs[0]?.schema_version === 2) {
      const first = runs[0].repository_identity;
      if (runs.some(run => run.repository_identity.platform !== first.platform ||
          run.repository_identity.instance_url !== first.instance_url)) {
        fail("mixed_platform_or_instance");
      }
    }
  } else if (mode === "runs") {
    if (runs.length > 2) fail("invalid_selection_count");
    if (runs.length === 2) {
      const [first, second] = runs;
      const sameRepository = first.schema_version === 2
        ? ["platform", "instance_url", "remote_id", "repository_id"]
          .every(field => first.repository_identity[field] === second.repository_identity[field])
        : first.repo === second.repo;
      if (!sameRepository) fail("different_repositories");
    }
  } else {
    fail("invalid_comparison_mode");
  }
}

function artifactOptions(run, window) {
  return {
    repo: run.repo,
    runId: run.source_run_id,
    repositoryId: run.schema_version === 2 ? run.repository_identity.repository_id : "",
    repositoryIdentity: run.schema_version === 2 ? run.repository_identity : null,
    startPeriod: window.startPeriod,
    endPeriod: window.endPeriod
  };
}

function validateSnapshot(snapshot, run, window) {
  if (!isRecord(snapshot) || typeof snapshot.schemaVersion !== "number" ||
      snapshot.schemaVersion !== run.schema_version || snapshot.repo !== run.repo ||
      snapshot.runId !== run.source_run_id || snapshot.startPeriod !== window.startPeriod ||
      snapshot.endPeriod !== window.endPeriod || !isRecord(snapshot.summary) ||
      !isRecord(snapshot.metrics) || !isRecord(snapshot.coverage) ||
      !["repositoryIdentity", "summary", "metrics", "coverage", "health", "healthExplanation",
        "calibratedHealth", "calibratedExplanation"].every(key => hasOwn(snapshot, key))) {
    fail("invalid_success_snapshot");
  }
  const isV2 = run.schema_version === 2;
  const identity = isV2 ? run.repository_identity : null;
  if (isV2
      ? !sameRepositoryIdentity(snapshot.repositoryIdentity, identity)
      : snapshot.repositoryIdentity !== null) {
    fail("artifact_identity_mismatch");
  }
  const options = artifactOptions(run, window);
  const summary = snapshot.summary;
  if (summary.repo !== run.repo || summary.source_run_id !== run.source_run_id ||
      (isV2
        ? summary.schema_version !== 2 || !sameRepositoryIdentity(summary.repository_identity, identity)
        : summary.schema_version === 2)) {
    fail("artifact_identity_mismatch");
  }
  if (resolveSnapshotCommitTimeBasis(snapshot).status === "mismatch") {
    fail("commit_time_basis_mismatch");
  }
  if (!isMetricsDocumentFor(snapshot.metrics, options) || !isCoverageDocumentFor(snapshot.coverage, options)) {
    fail("invalid_success_snapshot");
  }
  assertPageCoverage(snapshot.summary, snapshot.coverage);
  for (const row of snapshot.metrics.items) {
    if (!row || !isMonth(row.period) || COMPARISON_METRICS.some(key =>
      !hasOwn(row, key) || (row[key] !== null && (typeof row[key] !== "number" || !Number.isFinite(row[key]))))) {
      fail("invalid_metrics_row");
    }
  }
  for (const [health, modelId] of [
    [snapshot.health, "baseline-v1"],
    [snapshot.calibratedHealth, "calibrated-v1"]
  ]) {
    if (health !== null && !isHealthDocumentFor(health, { ...options, modelId })) {
      fail("invalid_health_document");
    }
  }
  for (const [explanation, modelId, health] of [
    [snapshot.healthExplanation, "baseline-v1", snapshot.health],
    [snapshot.calibratedExplanation, "calibrated-v1", snapshot.calibratedHealth]
  ]) {
    if (explanation !== null && (!isHealthExplanationFor(explanation, {
      ...options,
      modelId,
      ...(health ? { healthPeriods: health.periods } : {})
    }))) {
      fail("invalid_health_explanation");
    }
  }
  const candidate = validateCandidateSnapshot(snapshot);
  if ((snapshot.candidateHealth || snapshot.candidateExplanation) && !candidate) {
    fail("invalid_candidate_snapshot");
  }
  if (snapshot.candidateHealth && (snapshot.candidateHealth.repo !== run.repo ||
      snapshot.candidateHealth.source_run_id !== run.source_run_id ||
      snapshot.candidateHealth.model?.name !== "candidate-v1" ||
      snapshot.candidateHealth.periods?.some(period => !snapshot.metrics.items.some(row => row.period === period.period)))) {
    fail("invalid_candidate_snapshot");
  }
}

function checkedMetadata(metadata, workspaceId) {
  if (metadata == null) return null;
  if (!isRecord(metadata) || typeof metadata.workspaceId !== "string" ||
      (workspaceId != null && metadata.workspaceId !== workspaceId) ||
      !isValidLibraryMetadata(metadata, metadata.workspaceId)) {
    fail("invalid_metadata");
  }
  return metadata;
}

function projectIdentity(run) {
  if (run.schema_version === 2) {
    const id = run.repository_identity;
    return {
      schemaVersion: 2,
      identityBasis: "repository_identity",
      platform: id.platform,
      instanceUrl: id.instance_url,
      remoteId: id.remote_id,
      path: id.path,
      visibility: id.visibility,
      repositoryId: id.repository_id
    };
  }
  return {
    schemaVersion: 1,
    identityBasis: "legacy_v1_repo",
    platform: "github",
    repo: run.repo
  };
}

function statusValue(value, allowed, fallback = "unknown") {
  return typeof value === "string" && allowed.includes(value) ? value : fallback;
}

function safeUtcInstant(value) {
  return typeof value === "string" && value.length <= 40 &&
    /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(value) &&
    !Number.isNaN(Date.parse(value))
    ? value
    : null;
}

function projectResourceProvenance(value, snapshot) {
  if (value == null) return null;
  if (!isRecord(value) || value.schema_version !== 1 || !isRecord(value.resources) ||
      Object.keys(value.resources).some(key => !RESOURCE_KEYS.includes(key))) fail("invalid_resource_provenance");
  const resources = {};
  for (const [name, entry] of Object.entries(value.resources)) {
    if (!isRecord(entry) || !["collected", "reused", "page_resumed"].includes(entry.source)) fail("invalid_resource_provenance");
    if (entry.source === "collected") {
      resources[name] = { source: "collected", ...(entry.reason_code ? { reason_code: safeReason(entry.reason_code) } : {}) };
      continue;
    }
    if (entry.source === "page_resumed") {
      const request = entry.request;
      const sourceRun = entry.source_run_id;
      const window = snapshot.summary?.source?.requested_window;
      const fields = ["version", "platform", "api_url", "auth", "visibility", "repository_id", "repository_path",
        "resource", "window_start", "window_end_exclusive", "per_page", "max_pages", "initial_url"];
      let url;
      try { url = new URL(request?.initial_url); } catch { fail("invalid_resource_provenance"); }
      if (name !== "commits" || snapshot.repositoryIdentity || entry.schema_version !== 1 ||
          !isRecord(request) || Object.keys(request).length !== fields.length || fields.some(key => !hasOwn(request, key)) ||
          request.version !== 1 || request.platform !== "github" ||
          request.api_url !== "https://api.github.com" || request.auth !== "anonymous" ||
          request.visibility !== "public" || request.resource !== "commits" ||
          typeof request.repository_path !== "string" || !/^[a-z0-9_.-]+\/[a-z0-9_.-]+$/.test(request.repository_path) || typeof snapshot.repo !== "string" ||
          request.repository_path.toLowerCase() !== snapshot.repo.toLowerCase() ||
          typeof request.repository_id !== "string" || !/^[1-9][0-9]*$/.test(request.repository_id) ||
          !Number.isInteger(request.per_page) || request.per_page < 1 || request.per_page > 100 ||
          !safeUtcInstant(request.window_start) || !safeUtcInstant(request.window_end_exclusive) ||
          Date.parse(request.window_start) >= Date.parse(request.window_end_exclusive) ||
          !isRecord(window) || window.start !== request.window_start || window.end_exclusive !== request.window_end_exclusive ||
          url.origin !== "https://api.github.com" || url.username || url.password || url.hash ||
          url.pathname.toLowerCase() !== `/repos/${request.repository_path}/commits` ||
          [...url.searchParams.keys()].length !== 3 || url.searchParams.get("per_page") !== String(request.per_page) ||
          url.searchParams.get("since") !== request.window_start || url.searchParams.get("until") !== request.window_end_exclusive ||
          !Number.isInteger(request.max_pages) || request.max_pages < 1 || request.max_pages > 1000000 ||
          !Number.isInteger(entry.page_count) || entry.page_count < 1 || entry.page_count > request.max_pages ||
          !safeUtcInstant(entry.first_observed_at) || !safeUtcInstant(entry.last_observed_at) ||
          Date.parse(entry.first_observed_at) > Date.parse(entry.last_observed_at) ||
          ![entry.request_sha256, entry.checkpoint_index_sha256, entry.output_sha256].every(value => typeof value === "string" && /^[a-f0-9]{64}$/.test(value)) ||
          !Array.isArray(entry.origin_run_ids) || !entry.origin_run_ids.length || entry.origin_run_ids.length > entry.page_count ||
          entry.origin_run_ids.some(value => typeof value !== "string" || !/^[a-f0-9]{64}$/.test(value)) ||
          new Set(entry.origin_run_ids).size !== entry.origin_run_ids.length ||
          !(sourceRun === null || typeof sourceRun === "string" && /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(sourceRun) && ![".", "..", snapshot.runId].includes(sourceRun)) ||
          entry.limitation !== "pagination_drift_unknown") fail("invalid_resource_provenance");
      if (sha256(canonicalJson(request)) !== entry.request_sha256) fail("invalid_resource_provenance");
      resources[name] = Object.fromEntries(["source", "source_run_id", "request_sha256", "checkpoint_index_sha256",
        "output_sha256", "page_count", "first_observed_at", "last_observed_at", "limitation"].map(key => [key, entry[key]]));
      continue;
    }
    const identity = entry.source_repository_identity;
    const target = snapshot.repositoryIdentity;
    if (!isV2RepositoryIdentity(identity) ||
        (target ? ["platform", "instance_url", "remote_id", "repository_id"].some(key => identity[key] !== target[key])
          : identity.platform !== "github" || identity.instance_url !== "https://github.com" || identity.path !== snapshot.repo) ||
        !/^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(entry.source_run_id ?? "") ||
        !safeUtcInstant(entry.source_snapshot_at) || !safeUtcInstant(entry.reused_at) ||
        Date.parse(entry.reused_at) < Date.parse(entry.source_snapshot_at) ||
        !/^[a-f0-9]{64}$/.test(entry.source_sha256 ?? "") ||
        !/^sha256:[a-f0-9]{64}$/.test(entry.parameter_fingerprint ?? "")) fail("invalid_resource_provenance");
    resources[name] = Object.fromEntries(["source", "source_run_id", "source_snapshot_at", "reused_at",
      "source_sha256", "parameter_fingerprint"].map(key => [key, entry[key]]));
    resources[name].source_repository_identity = Object.fromEntries(["platform", "instance_url", "remote_id",
      "path", "visibility", "repository_id"].map(key => [key, identity[key]]));
  }
  return { schema_version: 1, resources };
}

function projectSourceEvidence(snapshot) {
  if (!snapshot) return null;
  const summarySource = snapshot.summary?.source ?? snapshot.summary?.source_metadata ?? null;
  const coverage = snapshot.coverage;
  const sourceResources = summarySource?.resources;
  const coverageResources = coverage?.resources;
  return {
    schemaVersion: [1, 2].includes(summarySource?.schema_version) ? summarySource.schema_version : null,
    ...(summarySource?.resource_provenance != null ? {
      resourceProvenance: projectResourceProvenance(summarySource.resource_provenance, snapshot)
    } : {}),
    requestedWindow: isRecord(coverage.requested_window) ? {
      start: safeUtcInstant(coverage.requested_window.start),
      endExclusive: safeUtcInstant(coverage.requested_window.end_exclusive)
    } : null,
    commitTimeBasis: resolveSnapshotCommitTimeBasis(snapshot),
    commitTimeBasisEvidence: commitTimeBasisEvidence(snapshot),
    commitTimeBasisSourceEvidence: commitTimeBasisSourceEvidence(snapshot),
    resources: RESOURCE_KEYS.map(name => {
      const source = sourceResources?.[name] ?? {};
      const evidence = coverageResources?.[name] ?? {};
      const timeField = source.collection?.time_field ?? source.time_field;
      return {
        name,
        coverageStatus: statusValue(evidence.status, ["full", "partial", "missing", "unknown", "unavailable"]),
        collectionStatus: statusValue(source.collection?.status,
          ["complete", "incomplete", "unavailable", "success", "partial", "unknown"]),
        processingStatus: statusValue(source.processing?.status,
          ["complete", "incomplete", "unavailable", "success", "partial", "unknown"]),
        actorIdentityStatus: statusValue(source.actor_identity?.status,
          ["complete", "incomplete", "unavailable", "unknown", "not_applicable"]),
        timeField: isValidResourceTimeField(name, timeField) ? timeField : null,
        reasons: [...new Set((Array.isArray(evidence.reasons) ? evidence.reasons : [])
          .map(safeReason))]
      };
    })
  };
}

function cellReasons(periodEvidence, baseReason = null) {
  const reasons = baseReason ? [baseReason] : [];
  for (const reason of periodEvidence?.reasons ?? []) reasons.push(safeReason(reason));
  return [...new Set(reasons)];
}

function rawMetricStates(row) {
  return Object.fromEntries(COMPARISON_METRICS.map(key => {
    if (!row) return [key, { status: "missing_row", reason: "metrics_row_missing" }];
    if (row[key] !== null) return [key, { status: "value", reason: null }];
    const sampleField = key === "issue_closed_median_days" ? "issue_closed_duration_sample_count"
      : key === "pr_merged_median_days" ? "pr_merged_duration_sample_count" : null;
    return [key, {
      status: "null",
      reason: sampleField && row[sampleField] === 0 ? "no_duration_samples" : "metric_value_unavailable"
    }];
  }));
}

function rawMonthPeriods(snapshot, window) {
  if (window.startPeriod) return monthRange(window.startPeriod, window.endPeriod);
  const periods = new Set([
    ...snapshot.metrics.items.map(row => row.period),
    ...(snapshot.coverage.periods ?? []).map(row => row.period),
    ...(snapshot.health?.periods ?? []).map(row => row.period),
    ...(snapshot.calibratedHealth?.periods ?? []).map(row => row.period)
  ]);
  return [...periods].filter(isMonth).sort();
}

function rawMonths(snapshot, window) {
  const metrics = new Map(snapshot.metrics.items.map(row => [row.period, row]));
  const coverage = new Map((snapshot.coverage.periods ?? []).map(row => [row.period, row]));
  return rawMonthPeriods(snapshot, window).map(period => {
    const row = metrics.get(period) ?? null;
    const evidence = coverage.get(period) ?? null;
    let status = "missing_row";
    let baseReason = "metrics_row_missing";
    if (row && !evidence) {
      status = "unknown";
      baseReason = "coverage_period_missing";
    } else if (row && evidence?.status === "full" && evidence.window_status === "full") {
      status = "complete";
      baseReason = null;
    } else if (row && (evidence?.status === "partial" || evidence?.window_status === "partial")) {
      status = "partial";
      baseReason = null;
    } else if (row && (evidence?.status === "missing" || evidence?.window_status === "missing")) {
      status = "missing_coverage";
      baseReason = null;
    } else if (row) {
      status = "unknown";
      baseReason = "coverage_status_unknown";
    } else if (evidence?.has_metrics === false) {
      baseReason = "no_materialized_metrics";
    }
    return {
      period,
      status,
      coverageStatus: evidence?.status ?? "unknown",
      windowStatus: evidence?.window_status ?? "unknown",
      metricsRowPresent: Boolean(row),
      metrics: row ? Object.fromEntries(COMPARISON_METRICS.map(key => [key, row[key]])) : null,
      metricStates: rawMetricStates(row),
      reasons: cellReasons(evidence, baseReason)
    };
  });
}

function finiteOrNull(value, { minimum = -Infinity, maximum = Infinity } = {}) {
  return typeof value === "number" && Number.isFinite(value) && value >= minimum && value <= maximum
    ? value
    : null;
}

function modelParameters(health) {
  if (!health?.model) return null;
  if (MODEL_FIELDS.some(key => !hasOwn(health.model, key))) return null;
  const model = health.model;
  const weights = model.component_weights;
  const caps = model.activity_caps;
  const thresholds = model.level_thresholds;
  const componentWeightKeys = COMPONENT_KEYS.slice().sort().join("\0");
  const activityCapKeys = ["commit_count", "issue_opened_count", "pr_opened_count", "release_count"];
  if (typeof model.name !== "string" || !["baseline-v1", "calibrated-v1"].includes(model.name) ||
      !Array.isArray(model.score_range) || model.score_range.length !== 2 ||
      model.score_range[0] !== 0 || model.score_range[1] !== 100 ||
      !isRecord(weights) || Object.keys(weights).sort().join("\0") !== componentWeightKeys ||
      !Object.values(weights).every(value => typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1) ||
      Math.abs(Object.values(weights).reduce((sum, value) => sum + value, 0) - 1) > 1e-6 ||
      !isRecord(caps) || Object.keys(caps).sort().join("\0") !== activityCapKeys.sort().join("\0") ||
      !Object.values(caps).every(value => Number.isInteger(value) && value > 0) ||
      !Number.isInteger(model.active_contributor_cap) || model.active_contributor_cap <= 0 ||
      typeof model.duration_cap_days !== "number" || !Number.isFinite(model.duration_cap_days) || model.duration_cap_days <= 0 ||
      !isRecord(thresholds) || Object.keys(thresholds).sort().join("\0") !== ["healthy", "stable", "warning"].join("\0") ||
      !Object.values(thresholds).every(value => typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 100) ||
      !(thresholds.healthy > thresholds.stable && thresholds.stable > thresholds.warning) ||
      typeof model.trend_threshold !== "number" || !Number.isFinite(model.trend_threshold) || model.trend_threshold <= 0) {
    return null;
  }
  try {
    return jsonCopy(Object.fromEntries(MODEL_FIELDS.map(key => [key, model[key]])));
  } catch {
    return null;
  }
}

function safeLevel(value, allowCandidateRisk = false) {
  return ["healthy", "stable", "warning", "unknown"].includes(value) ||
    (allowCandidateRisk && value === "risk") ? value : null;
}

function rawModelPeriods(health, explanation, allowCandidateRisk = false) {
  const healthPeriods = new Map((health?.periods ?? []).map(row => [row.period, row]));
  const explanationPeriods = new Map((explanation?.periods ?? []).map(row => [row.period, row]));
  const periods = [...new Set([...healthPeriods.keys(), ...explanationPeriods.keys()])].sort();
  return periods.map(period => {
    const healthRow = healthPeriods.get(period);
    const explanationRow = explanationPeriods.get(period);
    const explanationComponents = new Map((explanationRow?.components ?? [])
      .filter(row => COMPONENT_KEYS.includes(row?.key)).map(row => [row.key, row]));
    const components = COMPONENT_KEYS.map(key => {
      const detail = explanationComponents.get(key) ?? {};
      const score = finiteOrNull(healthRow?.components?.[key], { minimum: 0, maximum: 100 });
      const available = detail.available === true && score !== null;
      return {
        key,
        label: COMPONENT_LABELS[key],
        score,
        available,
        configuredWeight: finiteOrNull(detail.configured_weight, { minimum: 0, maximum: 1 }),
        effectiveWeight: finiteOrNull(detail.effective_weight, { minimum: 0, maximum: 1 }),
        contribution: finiteOrNull(detail.contribution),
        reason: detail.unavailable_reason == null ? null : safeReason(detail.unavailable_reason)
      };
    });
    return {
      period,
      score: finiteOrNull(healthRow?.score, { minimum: 0, maximum: 100 }),
      level: safeLevel(healthRow?.level, allowCandidateRisk),
      available: Boolean(healthRow && explanationRow?.available === true),
      reason: explanationRow?.available === true
        ? null
        : safeReason(explanationRow?.reason ?? "model_result_unavailable"),
      availableComponentKeys: components.filter(item => item.available).map(item => item.key),
      components
    };
  });
}

function candidateModelPeriods(health, explanation) {
  const healthPeriods = new Map((health?.periods ?? []).map(row => [row.period, row]));
  const explanationPeriods = new Map((explanation?.periods ?? []).map(row => [row.period, row]));
  const periods = [...new Set([...healthPeriods.keys(), ...explanationPeriods.keys()])].sort();
  return periods.map(period => {
    const healthRow = healthPeriods.get(period);
    const explanationRow = explanationPeriods.get(period);
    const evidence = healthRow?.evidence ?? null;
    return {
      ...rawModelPeriods({ periods: healthRow ? [healthRow] : [] },
        { periods: explanationRow ? [explanationRow] : [] }, true)[0],
      evidence: evidence ? jsonCopy(evidence) : null,
      explanation: explanationRow ? jsonCopy(explanationRow) : null,
      sampleCounts: evidence?.subitems
        ? Object.fromEntries(Object.entries(evidence.subitems).map(([key, item]) => [key, item.sample_count ?? null]))
        : null,
      availableWeight: evidence?.available_weight ?? null,
      historyBasis: evidence?.history_basis ? jsonCopy(evidence.history_basis) : null,
      signatureMaterial: candidatePeriodSignatureMaterial(health, period)
    };
  });
}

function projectRawModels(snapshot, includeCandidate = false) {
  const result = Object.fromEntries([
    ["baseline", snapshot.health, snapshot.healthExplanation],
    ["calibrated", snapshot.calibratedHealth, snapshot.calibratedExplanation]
  ].map(([key, health, explanation]) => {
    if (!health) return [key, null];
    const parameters = modelParameters(health);
    return [key, {
      status: parameters ? "available" : "parameters_unknown",
      modelId: health.model.name,
      parameters,
      configuredComponents: parameters ? Object.keys(parameters.component_weights).sort() : null,
      configurationSource: explanation?.configuration_source === "embedded" ? "embedded" : "unknown",
      periods: rawModelPeriods(health, explanation)
    }];
  }));
  if (includeCandidate) {
    const health = snapshot.candidateHealth;
    const explanation = snapshot.candidateExplanation;
    if (!health) {
      result.candidate = null;
    } else {
      const parameters = candidateModelParameters(health.model, health.signature_material?.model);
      if (!parameters) fail("invalid_candidate_parameters");
      result.candidate = {
        status: "available",
        modelId: "candidate-v1",
        candidateStatus: health.candidate.status,
        calibrationStatus: health.candidate.calibration_status,
        provisional: health.provisional,
        parameterSignature: health.candidate.parameter_signature,
        signatureMaterial: candidatePeriodSignatureMaterial(health),
        parameters: jsonCopy(parameters),
        configuredComponents: Object.keys(parameters.component_weights).sort(),
        configurationSource: explanation.configuration_source === "embedded" ? "embedded" : "unknown",
        limitations: jsonCopy(explanation.limitations),
        periods: candidateModelPeriods(health, explanation)
      };
    }
  }
  return result;
}

function metadataFor(metadata, run) {
  if (!metadata) return { alias: "", note: "" };
  const repositoryKey = repositoryMetadataKey(run);
  const runKey = runMetadataKey(run);
  return {
    alias: repositoryKey ? metadata.repositories[repositoryKey]?.alias ?? "" : "",
    note: runKey ? metadata.runs[runKey]?.note ?? "" : ""
  };
}

function failureDetails(item) {
  if (item.status !== "error") return null;
  const status = Number.isInteger(item.error?.status) && item.error.status >= 100 && item.error.status <= 599
    ? item.error.status
    : 0;
  return {
    category: FAILURE_CATEGORIES[status] ?? FAILURE_CATEGORIES.default,
    httpStatus: status || null
  };
}

// Keep the candidate score object intact; its validated explanation details carry
// weights and contributions for the same run and month.
function cellComponents(item) {
  if (Array.isArray(item.components)) {
    return {
      entries: item.components,
      keys: Array.isArray(item.componentKeys) ? item.componentKeys : [],
      availableKeys: Array.isArray(item.availableComponentKeys) ? item.availableComponentKeys : []
    };
  }
  const components = isRecord(item.components) ? item.components : {};
  const keys = Object.keys(components).sort();
  const details = new Map((item.componentDetails ?? []).map(detail => [detail.key, detail]));
  return {
    entries: keys.map(key => ({
      key,
      score: components[key],
      available: components[key] !== null,
      effectiveWeight: details.get(key)?.effectiveWeight ?? null,
      contribution: details.get(key)?.contribution ?? null,
      reason: details.get(key)?.reason ?? null
    })),
    keys,
    availableKeys: keys.filter(key => components[key] !== null)
  };
}

function projectComparisonModel(model, selectionIncomplete, successIndices) {
  if (!model) return null;
  const selectionIndexByRunKey = new Map(model.configurations.map((item, index) =>
    [item.runKey, successIndices[index]]));
  const reasons = [...new Set([
    ...model.reasons.map(safeReason),
    ...(selectionIncomplete ? ["selection_incomplete"] : [])
  ])];
  const periods = model.periods.map(period => {
    const periodReasons = [...new Set([
      ...period.reasons.map(safeReason),
      ...(selectionIncomplete ? ["selection_incomplete"] : [])
    ])];
    return {
      period: period.period,
      comparable: Boolean(period.comparable && !selectionIncomplete),
      subsetComparable: Boolean(period.comparable),
      reasons: periodReasons,
      items: period.items.map(item => {
        const shape = cellComponents(item);
        return {
          itemIndex: selectionIndexByRunKey.get(item.runKey) ?? null,
          available: Boolean(item.available),
          score: finiteOrNull(item.score, { minimum: 0, maximum: 100 }),
          level: safeLevel(item.level),
          reason: item.reason == null ? null : safeReason(item.reason),
          componentSetKnown: Boolean(item.componentSetKnown),
          componentKeys: shape.keys.filter(key => COMPONENT_KEYS.includes(key)),
          availableComponentKeys: shape.availableKeys.filter(key => COMPONENT_KEYS.includes(key)),
          components: shape.entries.map(component => ({
            key: COMPONENT_KEYS.includes(component.key) ? component.key : "unknown",
            label: COMPONENT_LABELS[component.key] ?? "未知分项",
            score: finiteOrNull(component.score, { minimum: 0, maximum: 100 }),
            available: Boolean(component.available),
            effectiveWeight: finiteOrNull(component.effectiveWeight, { minimum: 0, maximum: 1 }),
            contribution: finiteOrNull(component.contribution),
            reason: component.reason == null ? null : safeReason(component.reason)
          }))
        };
      })
    };
  });
  return {
    modelId: typeof model.modelId === "string" ? model.modelId : null,
    subsetDefinitionComparable: Boolean(model.definitionComparable),
    definitionComparable: Boolean(model.definitionComparable && !selectionIncomplete),
    subsetComparable: Boolean(model.comparable),
    comparable: Boolean(model.comparable && !selectionIncomplete),
    reasons,
    subsetRankablePeriods: [...model.rankablePeriods],
    rankablePeriods: selectionIncomplete ? [] : [...model.rankablePeriods],
    configurations: model.configurations.map((configuration, index) => ({
      itemIndex: successIndices[index],
      modelId: typeof configuration.modelId === "string" ? configuration.modelId : null,
      parameters: configuration.parameters ? jsonCopy(configuration.parameters) : null,
      configuredComponents: Array.isArray(configuration.configuredComponents)
        ? configuration.configuredComponents.filter(key => COMPONENT_KEYS.includes(key))
        : null,
      sourceBasis: jsonCopy(configuration.sourceBasis)
    })),
    periods
  };
}

function validateGeneratedAt(value) {
  const generatedAt = value ?? new Date().toISOString();
  if (typeof generatedAt !== "string" || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?Z$/.test(generatedAt) ||
      Number.isNaN(Date.parse(generatedAt))) {
    fail("invalid_generated_at");
  }
  return new Date(generatedAt).toISOString();
}

/** Build a detached, versioned export projection from selected comparison-loader items. */
export function buildComparisonExportSnapshot({
  mode,
  startPeriod = "",
  endPeriod = "",
  items,
  comparison = null,
  metadata = null,
  workspaceId = null,
  generatedAt
} = {}) {
  const window = checkedWindow(startPeriod, endPeriod);
  if (!Array.isArray(items) || items.length > 4) fail("invalid_selection_count");
  const validatedMetadata = checkedMetadata(metadata, workspaceId);
  const validatedItems = items.map(item => {
    if (!isRecord(item) || !ITEM_STATES.has(item.status)) fail("invalid_comparison_item");
    const run = checkedRun(item.run);
    if (item.runIdentity != null && item.runIdentity !== runIdentity(run)) fail("invalid_run_identity");
    if (item.status === "success") {
      validateSnapshot(item.snapshot, run, window);
      if ((run.candidate_health_available === true) !== (item.snapshot.candidateHealth != null)) {
        fail("candidate_presence_mismatch");
      }
    } else if (item.snapshot != null) {
      fail("unexpected_non_success_snapshot");
    }
    return { item, run, key: runIdentity(run) };
  });
  validateIdentityMode(mode, validatedItems.map(entry => entry.run));
  if (mode === "runs" && items.length > 2) fail("invalid_selection_count");

  const successfulIndices = validatedItems.flatMap((entry, index) => entry.item.status === "success" ? [index] : []);
  const successfulSnapshots = successfulIndices.map(index => validatedItems[index].item.snapshot);
  const successfulBases = successfulSnapshots.map(resolveSnapshotCommitTimeBasis);
  if (successfulBases.some(basis => basis.status === "mismatch")) fail("commit_time_basis_mismatch");
  if (successfulBases.some(basis => basis.status !== "known")) fail("commit_time_basis_unknown");
  const enoughSuccessful = mode === "runs"
    ? successfulSnapshots.length === 2
    : successfulSnapshots.length >= 2;
  const candidateEvidence = successfulSnapshots.some(snapshot =>
    snapshot.candidateHealth != null || snapshot.candidateExplanation != null);
  const hasCandidate = candidateEvidence ||
    validatedItems.some(entry => entry.item.status !== "success" &&
      entry.run.candidate_health_available === true);
  if (hasCandidate && !candidateEvidence) {
    // The run list says a candidate exists but no selected run could be read, so the frozen export
    // cannot carry the evidence it would have to vouch for. Refuse instead of downgrading to the
    // legacy schema, which is reserved for runs that never requested the candidate model.
    fail("candidate_presence_unreadable");
  }
  let verifiedComparison = null;
  if (comparison != null) {
    if (!enoughSuccessful || !isRecord(comparison)) fail("unexpected_comparison");
    let expected;
    try {
      expected = buildComparisonSnapshot({ mode, snapshots: successfulSnapshots });
      if (canonicalJson(comparison) !== canonicalJson(expected)) fail("unverified_comparison");
    } catch (error) {
      if (error?.code) throw error;
      fail("unverified_comparison");
    }
    verifiedComparison = expected;
  } else if (enoughSuccessful) {
    // A raw partial export may omit cross-run results, but cannot bypass their basis guard.
    buildComparisonSnapshot({ mode, snapshots: successfulSnapshots });
    if (validatedItems.length === successfulIndices.length) fail("comparison_required");
  }
  if (hasCandidate && verifiedComparison &&
      !hasOwn(verifiedComparison.models ?? {}, "candidate")) {
    fail("comparison_missing_candidate_model");
  }

  const minimumCount = mode === "runs" ? 2 : 2;
  const selectionIncomplete = validatedItems.length < minimumCount ||
    validatedItems.some(entry => entry.item.status !== "success") ||
    (mode === "runs" && validatedItems.length !== 2);
  const generated = validateGeneratedAt(generatedAt);
  const comparisonStatus = verifiedComparison
    ? selectionIncomplete ? "partial_success_subset" : "complete"
    : "unavailable";
  const selectionKeyToComparisonIndex = new Map(successfulIndices.map((itemIndex, successIndex) =>
    [validatedItems[itemIndex].key, successIndex]));
  const comparisonSelectionByRunKey = new Map((verifiedComparison?.selections ?? [])
    .map((selection, index) => [selection.key, { selection, index }]));

  const selections = validatedItems.map(({ item, run, key }, itemIndex) => {
    const snapshot = item.status === "success" ? item.snapshot : null;
    const successIndex = selectionKeyToComparisonIndex.get(key);
    const comparisonSelection = comparisonSelectionByRunKey.get(key);
    const months = verifiedComparison && comparisonSelection
      ? verifiedComparison.months.items.map(month => {
        const cell = month.items[comparisonSelection.index];
        return {
          period: month.period,
          status: cell.status,
          coverageStatus: cell.coverageStatus,
          windowStatus: cell.windowStatus,
          metricsRowPresent: cell.metricsRowPresent,
          metrics: cell.metrics ? Object.fromEntries(COMPARISON_METRICS.map(name => [name, cell.metrics[name]])) : null,
          metricStates: jsonCopy(cell.metricStates),
          reasons: [...cell.reasons.map(safeReason)]
        };
      })
      : snapshot ? rawMonths(snapshot, window) : [];
    const sourceBasis = comparisonSelection
      ? jsonCopy(comparisonSelection.selection.sourceBasis)
      : null;
    const basis = comparisonSelection
      ? jsonCopy(comparisonSelection.selection.commitTimeBasis)
      : snapshot ? resolveSnapshotCommitTimeBasis(snapshot) : null;
    const basisEvidence = comparisonSelection
      ? jsonCopy(comparisonSelection.selection.commitTimeBasisEvidence)
      : snapshot ? commitTimeBasisEvidence(snapshot) : null;
    return {
      itemIndex,
      status: item.status,
      failure: failureDetails(item),
      identity: projectIdentity(run),
      repo: run.repo,
      runId: run.source_run_id,
      runIdentity: key,
      periodRange: window.startPeriod
        ? { start: window.startPeriod, end: window.endPeriod }
        : snapshot ? { start: snapshot.startPeriod || null, end: snapshot.endPeriod || null }
          : null,
      metadata: metadataFor(validatedMetadata, run),
      sourceBasis,
      commitTimeBasis: basis,
      commitTimeBasisEvidence: basisEvidence,
      sourceEvidence: projectSourceEvidence(snapshot),
      models: snapshot ? projectRawModels(snapshot, hasCandidate)
        : { baseline: null, calibrated: null, ...(hasCandidate ? { candidate: null } : {}) },
      ...(hasCandidate ? {
        candidateHealthAvailable: run.candidate_health_available === true,
        candidatePresence: snapshot?.candidateHealth ? "present"
          : !snapshot && run.candidate_health_available === true ? "not_read" : "not_generated"
      } : {}),
      months,
      comparisonItemIndex: successIndex ?? null
    };
  });

  const models = verifiedComparison ? {
    baseline: projectComparisonModel(verifiedComparison.models.baseline, selectionIncomplete, successfulIndices),
    calibrated: projectComparisonModel(verifiedComparison.models.calibrated, selectionIncomplete, successfulIndices),
    ...(hasCandidate ? {
      candidate: projectComparisonModel(verifiedComparison.models.candidate, selectionIncomplete, successfulIndices)
    } : {})
  } : { baseline: null, calibrated: null, ...(hasCandidate ? { candidate: null } : {}) };
  const warningPlatforms = [...new Set([
    ...(verifiedComparison?.warnings ?? []).map(warning => warning.platform),
    ...validatedItems.map(({ run }) => run.schema_version === 2 ? run.repository_identity.platform : "github")
  ].filter(platform => ["gitee", "gitlab"].includes(platform)))];
  const warnings = warningPlatforms.map(platform => ({
    code: "migration_model_not_platform_calibrated",
    platform
  }));
  const comparisonProjection = {
    status: comparisonStatus,
    reason: verifiedComparison ? (selectionIncomplete ? "selection_incomplete" : null)
      : validatedItems.length < minimumCount || successfulSnapshots.length < 2
        ? "insufficient_successful_items"
        : "comparison_not_available",
    selectionIncomplete,
    rankingEnabled: Boolean(verifiedComparison && !selectionIncomplete),
    selectedCount: validatedItems.length,
    successfulCount: successfulIndices.length,
    comparedCount: verifiedComparison?.selections.length ?? 0,
    months: {
      union: [...(verifiedComparison?.months.union ?? [])],
      intersection: [...(verifiedComparison?.months.intersection ?? [])]
    },
    models,
    warnings
  };
  const projection = {
    schemaVersion: hasCandidate
      ? CANDIDATE_COMPARISON_EXPORT_SCHEMA_VERSION
      : COMPARISON_EXPORT_SCHEMA_VERSION,
    generatedAt: generated,
    mode,
    window: {
      calendar: "UTC",
      startPeriod: window.startPeriod || null,
      endPeriod: window.endPeriod || null
    },
    selectionIncomplete,
    comparison: comparisonProjection,
    selections,
    limitations: [...LIMITATIONS, ...(selections.some(selection =>
      Object.values(selection.sourceEvidence?.resourceProvenance?.resources ?? {}).some(row => row.source === "reused"))
      ? ["复用保留原快照时间；本次复用时间不表示重新采集，也不保证数据已更新。"] : []),
      ...(selections.some(selection => Object.values(selection.sourceEvidence?.resourceProvenance?.resources ?? {})
        .some(row => row.source === "page_resumed"))
        ? ["分页观察时间可能不同；远端数据漂移未知，不能证明采集覆盖完整。"] : [])]
  };
  try {
    canonicalJson(projection);
  } catch {
    fail("projection_not_json");
  }
  return deepFreeze(projection);
}

function projectionBasisSnapshot(selection) {
  const frozen = selection.sourceEvidence?.commitTimeBasisSourceEvidence;
  if (!isRecord(frozen)) return null;
  return {
    schemaVersion: selection.identity?.schemaVersion,
    platform: selection.identity?.platform ?? "github",
    summary: frozen.summary,
    health: frozen.health,
    calibratedHealth: frozen.calibratedHealth,
    healthExplanation: frozen.healthExplanation,
    calibratedExplanation: frozen.calibratedExplanation,
    ...(frozen.candidateHealth ? { candidateHealth: frozen.candidateHealth } : {}),
    ...(frozen.candidateExplanation ? { candidateExplanation: frozen.candidateExplanation } : {}),
    coverage: frozen.coverage
  };
}

function projectedSummaryCommitTimeField(snapshot) {
  const source = snapshot?.summary?.source ?? snapshot?.summary?.source_metadata;
  const commits = source?.resources?.commits;
  const timeField = commits?.collection?.time_field ?? commits?.time_field;
  return isValidResourceTimeField("commits", timeField) ? timeField : null;
}

function checkedProjection(value) {
  if (!isRecord(value) || ![COMPARISON_EXPORT_SCHEMA_VERSION,
      CANDIDATE_COMPARISON_EXPORT_SCHEMA_VERSION].includes(value.schemaVersion) ||
      !["repositories", "runs"].includes(value.mode) || !Array.isArray(value.selections) ||
      !isRecord(value.comparison) || !Array.isArray(value.limitations)) {
    fail("invalid_export_projection");
  }
  try {
    canonicalJson(value);
  } catch {
    fail("invalid_export_projection");
  }
  const successful = value.selections.filter(selection => selection?.status === "success");
  const candidateSelections = successful.filter(selection => selection.models?.candidate != null);
  const invalidCandidateSelection = candidateSelections.some(selection => {
    const model = selection.models.candidate;
    return !isRecord(model) || model.modelId !== "candidate-v1" || model.status !== "available" ||
      model.candidateStatus !== "candidate" || model.calibrationStatus !== "unvalidated" ||
      model.provisional !== true || !isRecord(model.parameters) ||
      model.parameters.name !== "candidate-v1" || !isRecord(model.parameters.candidate_scoring) ||
      !Array.isArray(model.periods) || !Array.isArray(model.limitations) ||
      model.periods.some(period => !isRecord(period.evidence) || !isRecord(period.explanation) ||
        !isRecord(period.sampleCounts));
  });
  if (value.schemaVersion === COMPARISON_EXPORT_SCHEMA_VERSION) {
    if (candidateSelections.length || Object.hasOwn(value.comparison.models ?? {}, "candidate") ||
        value.selections.some(selection => Object.hasOwn(selection?.models ?? {}, "candidate"))) {
      fail("candidate_requires_new_export_version");
    }
  } else if (!candidateSelections.length || invalidCandidateSelection ||
      !Object.hasOwn(value.comparison.models ?? {}, "candidate") ||
      value.selections.some(selection => !Object.hasOwn(selection?.models ?? {}, "candidate") ||
        typeof selection.candidateHealthAvailable !== "boolean") ||
      value.selections.some(selection => selection.status === "success" &&
        ((selection.candidatePresence === "present") !== (selection.models.candidate != null) ||
          selection.candidateHealthAvailable !== (selection.candidatePresence === "present") ||
          !["present", "not_generated"].includes(selection.candidatePresence))) ||
      value.selections.some(selection => selection.status !== "success" &&
        (selection.models.candidate !== null || selection.candidatePresence !==
          (selection.candidateHealthAvailable ? "not_read" : "not_generated")))) {
    fail("candidate_export_missing_frozen_model");
  }
  const hasDirectComparison = value.comparison.status !== "unavailable" ||
    value.comparison.comparedCount > 0 || value.comparison.rankingEnabled === true ||
    value.comparison.months?.union?.length > 0 || value.comparison.months?.intersection?.length > 0 ||
    value.comparison.models?.baseline != null || value.comparison.models?.calibrated != null ||
    value.comparison.models?.candidate != null;
  for (const selection of successful) {
    let metadataMatches = false;
    let expected = null;
    try {
      const basisSnapshot = projectionBasisSnapshot(selection);
      if (basisSnapshot) {
        expected = resolveSnapshotCommitTimeBasis(basisSnapshot);
        const expectedEvidence = commitTimeBasisEvidence(basisSnapshot);
        const expectedTimeField = projectedSummaryCommitTimeField(basisSnapshot);
        const projectedCommit = selection.sourceEvidence?.resources?.find(item => item?.name === "commits");
        const sourceBasisCommit = selection.sourceBasis?.resources?.find(item => item?.name === "commits");
        const comparisonCopyExpected = hasDirectComparison;
        metadataMatches = canonicalJson(expected) === canonicalJson(selection.commitTimeBasis) &&
          canonicalJson(expected) === canonicalJson(selection.sourceEvidence.commitTimeBasis) &&
          canonicalJson(expectedEvidence) === canonicalJson(selection.commitTimeBasisEvidence) &&
          canonicalJson(expectedEvidence) === canonicalJson(selection.sourceEvidence.commitTimeBasisEvidence) &&
          projectedCommit?.timeField === expectedTimeField &&
          (!comparisonCopyExpected || (isRecord(selection.sourceBasis) &&
            canonicalJson(expected) === canonicalJson(selection.sourceBasis.commitTimeBasis) &&
            (selection.sourceBasis.status !== "known" ||
              (sourceBasisCommit && sourceBasisCommit.timeField === expectedTimeField))));
      }
    } catch {
      metadataMatches = false;
    }
    if (!metadataMatches) fail("commit_time_basis_metadata_mismatch");
  }
  if (successful.some(selection => selection.commitTimeBasis.status === "mismatch")) {
    fail("commit_time_basis_mismatch");
  }
  if (successful.some(selection => selection.commitTimeBasis.status !== "known")) {
    fail("commit_time_basis_unknown");
  }
  if (hasDirectComparison && new Set(successful.map(selection => selection.commitTimeBasis.basis)).size > 1) {
    fail("commit_time_basis_mismatch");
  }
  return value;
}

function csvCell(value) {
  if (value == null) return "";
  if (typeof value === "number") {
    if (!Number.isFinite(value)) fail("invalid_csv_number");
    return String(value);
  }
  let text = typeof value === "object" ? canonicalJson(value) : String(value);
  if (/^[\s\u0000-\u001f]*[=+\-@]/.test(text) || /^[\t\r\n]/.test(text)) text = "'" + text;
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

const CSV_HEADERS = Object.freeze([
  "record_type", "export_schema_version", "mode", "generated_at_utc", "calendar",
  "window_start_period", "window_end_period", "selection_incomplete", "comparison_status",
  "comparison_reason", "ranking_enabled", "selected_count", "successful_count", "compared_count",
  "item_index", "item_status", "failure_category", "http_status", "identity_schema_version",
  "identity_basis", "platform", "instance_url", "remote_id", "repository_path", "visibility",
  "repository_id", "repo", "source_run_id", "alias", "note", "source_basis_status",
  "commit_time_basis", "source_basis_json", "source_evidence_json", "period", "period_status", "coverage_status",
  "window_status", "metrics_row_present", "metric", "unit", "value", "value_state",
  "value_reason", "period_reasons_json", "model_key", "model_id", "model_parameters_json",
  "configured_components_json", "model_status", "model_definition_comparable",
  "model_subset_definition_comparable", "model_comparable", "model_subset_comparable",
  "model_reasons_json", "model_rankable_periods_json", "model_subset_rankable_periods_json",
  "model_period_comparable", "model_period_subset_comparable",
  "model_period_reasons_json", "score", "level", "available_components_json", "components_json",
  "months_union_json", "months_intersection_json", "warnings_json", "limitations_json"
]);
const CANDIDATE_CSV_HEADERS = Object.freeze([
  "candidate_model_id", "candidate_model_parameters_json", "candidate_status",
  "candidate_calibration_status", "candidate_provisional", "candidate_evidence_json",
  "candidate_explanation_json", "candidate_sample_counts_json", "candidate_available_weight",
  "candidate_history_basis_json", "candidate_limitations_json", "candidate_presence", "candidate_signature_material_json"
]);

function csvHeaders(projection) {
  return projection.schemaVersion === CANDIDATE_COMPARISON_EXPORT_SCHEMA_VERSION
    ? [...CSV_HEADERS, ...CANDIDATE_CSV_HEADERS]
    : CSV_HEADERS;
}

function csvBaseRow(projection, recordType) {
  return {
    ...Object.fromEntries(csvHeaders(projection).map(key => [key, ""])),
    record_type: recordType,
    export_schema_version: projection.schemaVersion,
    mode: projection.mode,
    generated_at_utc: projection.generatedAt,
    calendar: projection.window.calendar,
    window_start_period: projection.window.startPeriod,
    window_end_period: projection.window.endPeriod,
    selection_incomplete: projection.selectionIncomplete,
    comparison_status: projection.comparison.status,
    comparison_reason: projection.comparison.reason,
    ranking_enabled: projection.comparison.rankingEnabled,
    selected_count: projection.comparison.selectedCount,
    successful_count: projection.comparison.successfulCount,
    compared_count: projection.comparison.comparedCount
  };
}

function csvIdentityFields(selection) {
  const identity = selection.identity;
  return {
    item_index: selection.itemIndex + 1,
    item_status: selection.status,
    failure_category: selection.failure?.category ?? "",
    http_status: selection.failure?.httpStatus ?? "",
    identity_schema_version: identity.schemaVersion,
    identity_basis: identity.identityBasis,
    platform: identity.platform,
    instance_url: identity.instanceUrl ?? "",
    remote_id: identity.remoteId ?? "",
    repository_path: identity.path ?? "",
    visibility: identity.visibility ?? "",
    repository_id: identity.repositoryId ?? "",
    repo: selection.repo,
    source_run_id: selection.runId,
    alias: selection.metadata.alias,
    note: selection.metadata.note,
    ...(selection.candidatePresence ? { candidate_presence: selection.candidatePresence } : {}),
    source_basis_status: selection.sourceBasis?.status ?? "unknown",
    commit_time_basis: selection.commitTimeBasis?.basis ?? selection.commitTimeBasis?.status ?? "unknown",
    source_basis_json: selection.sourceBasis,
    source_evidence_json: selection.sourceEvidence
  };
}

function metricRows(projection, selection) {
  return selection.months.flatMap(month => COMPARISON_METRICS.map(metric => {
    const state = month.metricStates[metric];
    const row = csvBaseRow(projection, "metric");
    Object.assign(row, csvIdentityFields(selection), {
      period: month.period,
      period_status: month.status,
      coverage_status: month.coverageStatus,
      window_status: month.windowStatus,
      metrics_row_present: month.metricsRowPresent,
      metric,
      unit: METRIC_UNITS[metric] ?? "unknown",
      value: month.metricsRowPresent ? month.metrics?.[metric] : null,
      value_state: state?.status ?? (month.metricsRowPresent ? "unknown" : "missing_row"),
      value_reason: state?.reason ?? "",
      period_reasons_json: month.reasons
    });
    return row;
  }));
}

function candidateCsvFields(model, period = null) {
  return {
    candidate_model_id: model?.modelId ?? "",
    candidate_model_parameters_json: model?.parameters ?? null,
    candidate_status: model?.candidateStatus ?? "",
    candidate_calibration_status: model?.calibrationStatus ?? "",
    candidate_provisional: model?.provisional ?? "",
    candidate_evidence_json: period?.evidence ?? null,
    candidate_explanation_json: period?.explanation ?? null,
    candidate_sample_counts_json: period?.sampleCounts ?? null,
    candidate_available_weight: period?.availableWeight ?? null,
    candidate_history_basis_json: period?.historyBasis ?? null,
    candidate_limitations_json: model?.limitations ?? null,
    candidate_signature_material_json: period?.signatureMaterial ?? model?.signatureMaterial ?? null
  };
}

function selectionRows(projection) {
  const rows = [];
  const modelKeys = projection.schemaVersion === CANDIDATE_COMPARISON_EXPORT_SCHEMA_VERSION
    ? ["baseline", "calibrated", "candidate"]
    : ["baseline", "calibrated"];
  for (const selection of projection.selections) {
    rows.push(Object.assign(csvBaseRow(projection, "selection"), csvIdentityFields(selection)));
    rows.push(...metricRows(projection, selection));
    for (const modelKey of modelKeys) {
      const model = selection.models[modelKey];
      if (!model) continue;
      const configRow = Object.assign(csvBaseRow(projection, "model_configuration"), csvIdentityFields(selection), {
        model_key: modelKey,
        model_id: model.modelId,
        model_parameters_json: model.parameters,
        configured_components_json: model.configuredComponents,
        model_status: model.status,
        ...(modelKey === "candidate" ? candidateCsvFields(model) : {})
      });
      rows.push(configRow);
      for (const period of model.periods) {
        const row = Object.assign(csvBaseRow(projection, "model_period"), csvIdentityFields(selection), {
          period: period.period,
          model_key: modelKey,
          model_id: model.modelId,
          model_parameters_json: model.parameters,
          score: period.score,
          level: period.level,
          available_components_json: period.availableComponentKeys,
          components_json: period.components,
          ...(modelKey === "candidate" ? candidateCsvFields(model, period) : {})
        });
        rows.push(row);
      }
    }
  }
  return rows;
}

function comparisonRows(projection) {
  const rows = [Object.assign(csvBaseRow(projection, "comparison"), {
    months_union_json: projection.comparison.months.union,
    months_intersection_json: projection.comparison.months.intersection,
    warnings_json: projection.comparison.warnings,
    limitations_json: projection.limitations,
    model_reasons_json: {
      baseline: projection.comparison.models.baseline?.reasons ?? [],
      calibrated: projection.comparison.models.calibrated?.reasons ?? [],
      ...(projection.schemaVersion === CANDIDATE_COMPARISON_EXPORT_SCHEMA_VERSION
        ? { candidate: projection.comparison.models.candidate?.reasons ?? [] } : {})
    }
  })];
  const modelKeys = projection.schemaVersion === CANDIDATE_COMPARISON_EXPORT_SCHEMA_VERSION
    ? ["baseline", "calibrated", "candidate"]
    : ["baseline", "calibrated"];
  for (const modelKey of modelKeys) {
    const model = projection.comparison.models[modelKey];
    if (!model) continue;
    rows.push(Object.assign(csvBaseRow(projection, "comparison_model"), {
      model_key: modelKey,
      model_id: model.modelId,
      model_definition_comparable: model.definitionComparable,
      model_subset_definition_comparable: model.subsetDefinitionComparable,
      model_comparable: model.comparable,
      model_subset_comparable: model.subsetComparable,
      model_reasons_json: model.reasons,
      model_rankable_periods_json: model.rankablePeriods,
      model_subset_rankable_periods_json: model.subsetRankablePeriods
    }));
    for (const period of model.periods) {
      for (const item of period.items) {
        const selection = projection.selections[item.itemIndex];
        const row = Object.assign(csvBaseRow(projection, "comparison_model_period"), {
          item_index: item.itemIndex == null ? "" : item.itemIndex + 1,
          period: period.period,
          model_key: modelKey,
          model_id: model.modelId,
          model_definition_comparable: model.definitionComparable,
          model_subset_definition_comparable: model.subsetDefinitionComparable,
          model_comparable: model.comparable,
          model_subset_comparable: model.subsetComparable,
          model_reasons_json: model.reasons,
          model_rankable_periods_json: model.rankablePeriods,
          model_subset_rankable_periods_json: model.subsetRankablePeriods,
          model_period_comparable: period.comparable,
          model_period_subset_comparable: period.subsetComparable,
          model_period_reasons_json: period.reasons,
          score: item.score,
          level: item.level,
          available_components_json: item.availableComponentKeys,
          components_json: item.components
        });
        if (selection) Object.assign(row, csvIdentityFields(selection));
        rows.push(row);
      }
    }
  }
  return rows;
}

export function comparisonRowsAsCsv(snapshot) {
  const projection = checkedProjection(snapshot);
  const rows = [...comparisonRows(projection), ...selectionRows(projection)];
  const headers = csvHeaders(projection);
  const header = headers.map(csvCell).join(",");
  const body = rows.map(row => headers.map(key => csvCell(row[key])).join(","));
  return "\ufeff" + [header, ...body].join("\r\n") + "\r\n";
}

function escapeHtml(value) {
  if (value == null) return "—";
  return String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

function displayMetric(month, metric) {
  if (!month.metricsRowPresent) return "缺行";
  const value = month.metrics?.[metric];
  return value === null || value === undefined ? "—" : String(value);
}

function renderMetricTable(selection) {
  const headings = ["月份", "覆盖状态", ...METRIC_COLUMNS.map(([key, unit]) => `${key} (${unit})`), "原因"];
  const rows = selection.months.map(month => `<tr><td>${escapeHtml(month.period)}</td><td>${escapeHtml(month.status)}</td>` +
    METRIC_COLUMNS.map(([metric]) => `<td title="${escapeHtml(month.metricStates[metric]?.reason ?? month.metricStates[metric]?.status)}">${escapeHtml(displayMetric(month, metric))}</td>`).join("") +
    `<td>${escapeHtml(month.reasons.join(", "))}</td></tr>`).join("");
  if (!rows) return "<p>该运行没有可导出的月份指标行。</p>";
  return `<div class="table-scroll" tabindex="0" aria-label="逐月指标表，可横向滚动"><table><thead><tr>${headings.map(value => `<th>${escapeHtml(value)}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>`;
}

function renderRawModels(selection) {
  const legacy = ["baseline", "calibrated"].map(key => {
    const model = selection.models[key];
    if (!model) return `<section><h4>${key}</h4><p>没有可用模型成果。</p></section>`;
    const periods = model.periods.map(period => `<article><h5>${escapeHtml(period.period)}</h5><p>总分：${escapeHtml(period.score)}；可用分项：${escapeHtml(period.availableComponentKeys.join(", ") || "无")}</p>` +
      `<div class="table-scroll" tabindex="0" aria-label="模型分项表，可横向滚动"><table class="model-table"><thead><tr><th>分项</th><th>得分</th><th>可用</th><th>有效权重</th><th>贡献</th></tr></thead><tbody>` +
      period.components.map(component => `<tr><td>${escapeHtml(component.label)}</td><td>${escapeHtml(component.score)}</td><td>${component.available ? "是" : "否"}</td><td>${escapeHtml(component.effectiveWeight)}</td><td>${escapeHtml(component.contribution)}</td></tr>`).join("") +
      `</tbody></table></div></article>`).join("");
    return `<section><h4>${escapeHtml(key)} · ${escapeHtml(model.modelId)}</h4><p>内嵌参数：</p><pre>${escapeHtml(JSON.stringify(model.parameters, null, 2))}</pre>${periods}</section>`;
  }).join("");
  if (!Object.hasOwn(selection.models, "candidate")) return legacy;
  const candidate = selection.models.candidate;
  if (!candidate) {
    const status = selection.candidatePresence === "not_read"
      ? "该运行的候选成果本次未能读取（not_read），不能据此判断候选是否已生成；请只重试该运行。"
      : "该运行未生成候选成果（not_generated），不按零分处理。";
    return legacy + `<section><h4>candidate-v1 · 候选／未完成真实校准</h4><p>${status}</p></section>`;
  }
  const periods = candidate.periods.map(period => `<article><h5>${escapeHtml(period.period)} · 总分 ${escapeHtml(period.score)}</h5>` +
    `<p>有效权重：${escapeHtml(period.availableWeight)}；历史基期：${escapeHtml(JSON.stringify(period.historyBasis))}</p>` +
    `<p>样本数：${escapeHtml(JSON.stringify(period.sampleCounts))}</p>` +
    `<p>候选证据：</p><pre>${escapeHtml(JSON.stringify(period.evidence, null, 2))}</pre>` +
    `<p>评分解释：</p><pre>${escapeHtml(JSON.stringify(period.explanation, null, 2))}</pre>` +
    `<details><summary>签名核验材料</summary><pre>${escapeHtml(JSON.stringify(period.signatureMaterial, null, 2))}</pre></details></article>`).join("");
  return legacy + `<section><h4>candidate-v1 · 候选／未完成真实校准</h4>` +
    `<p>状态：${escapeHtml(candidate.candidateStatus)}；calibration_status：${escapeHtml(candidate.calibrationStatus)}；` +
    `provisional：${escapeHtml(candidate.provisional)}。未替代 calibrated-v1。</p>` +
    `<p>内嵌完整模型参数（含 candidate_scoring）：</p><pre>${escapeHtml(JSON.stringify(candidate.parameters, null, 2))}</pre>` +
    `<details><summary>模型签名核验材料</summary><pre>${escapeHtml(JSON.stringify(candidate.signatureMaterial, null, 2))}</pre></details>` +
    `<ul>${candidate.limitations.map(item => `<li>${escapeHtml(item)}</li>`).join("")}</ul>${periods}</section>`;
}

function renderComparisonModels(projection) {
  const keys = projection.schemaVersion === CANDIDATE_COMPARISON_EXPORT_SCHEMA_VERSION
    ? ["baseline", "calibrated", "candidate"]
    : ["baseline", "calibrated"];
  return keys.map(key => {
    const model = projection.comparison.models[key];
    const label = key === "candidate" ? "candidate-v1 · 候选／未完成真实校准" : key;
    if (!model) return key === "candidate"
      ? `<section><h3>${label}</h3><p>候选模型未形成可比较结果；各运行的冻结候选证据仍在独立选择区列出。</p></section>`
      : "";
    const periods = model.periods.map(period => `<article><h4>${escapeHtml(period.period)} · ${period.comparable ? "可比较" : "不可排名"}</h4><p>原因：${escapeHtml(period.reasons.join(", ") || "无")}</p>` +
      `<div class="table-scroll" tabindex="0" aria-label="比较分项表，可横向滚动"><table class="model-table"><thead><tr><th>运行</th><th>总分</th><th>分项</th><th>得分</th><th>有效权重</th><th>贡献</th></tr></thead><tbody>` +
      period.items.map(item => item.components.map(component => `<tr><td>${escapeHtml(item.itemIndex == null ? "未匹配" : projection.selections[item.itemIndex]?.repo)}</td><td>${escapeHtml(item.score)}</td><td>${escapeHtml(component.label)}</td><td>${escapeHtml(component.score)}</td><td>${escapeHtml(component.effectiveWeight)}</td><td>${escapeHtml(component.contribution)}</td></tr>`).join("")).join("") +
      `</tbody></table></div></article>`).join("");
    const configs = model.configurations.map(configuration => `<article><h4>运行 ${configuration.itemIndex + 1} · ${escapeHtml(configuration.modelId)}</h4><pre>${escapeHtml(JSON.stringify(configuration.parameters, null, 2))}</pre></article>`).join("");
    return `<section><h3>${escapeHtml(label)} 可比性：${model.comparable ? "可排名" : "不可排名"}</h3><p>原因：${escapeHtml(model.reasons.join(", ") || "无")}</p>` +
      (key === "candidate" ? `<p>只在同 candidate-v1、完整参数、输入证据和子项签名及来源口径一致时比较；不与旧模型混排。</p>` : "") +
      `${configs}${periods}</section>`;
  }).join("");
}

export function comparisonHtmlReport(snapshot) {
  const projection = checkedProjection(snapshot);
  const selections = projection.selections.map(selection => {
    const identity = selection.identity;
    const fields = [
      ["仓库", selection.repo], ["运行", selection.runId],
      ["身份版本", identity.schemaVersion], ["平台", identity.platform],
      ["实例", identity.instanceUrl], ["远端编号", identity.remoteId],
      ["路径", identity.path], ["可见性", identity.visibility], ["仓库身份 ID", identity.repositoryId],
      ["Commit 时间口径", commitTimeBasisLabel(selection.commitTimeBasis)],
      ["别名", selection.metadata.alias], ["备注", selection.metadata.note],
      ["状态", selection.status], ["失败分类", selection.failure?.category]
    ].filter(([, value]) => value !== undefined && value !== null && value !== "");
    return `<section class="selection"><h2>选择 ${selection.itemIndex + 1} · ${escapeHtml(selection.status)}</h2><dl>` +
      fields.map(([label, value]) => `<dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd>`).join("") +
      `</dl><p>对比来源口径与采集覆盖证据：</p><pre>${escapeHtml(JSON.stringify({
        comparisonBasis: selection.sourceBasis,
        collectionAndCoverageEvidence: selection.sourceEvidence
      }, null, 2))}</pre>` +
      renderMetricTable(selection) + renderRawModels(selection) + `</section>`;
  }).join("");
  const modelSummary = projection.comparison.status === "unavailable"
    ? `<p>未生成比较：${escapeHtml(projection.comparison.reason)}。各成功运行的原始成果仍单独列出。</p>`
    : `<p>${projection.comparison.status === "partial_success_subset"
      ? "仅成功读取的子集参与比较；完整选择集合未完成，禁用排名。"
      : "本次选择全部成功读取。"} 排名状态：${projection.comparison.rankingEnabled ? "可按模型和来源证据判断" : "不可排名"}。</p>`;
  const comparisonModels = renderComparisonModels(projection);
  const warnings = projection.comparison.warnings.map(warning =>
    `<li>${warning.platform === "gitlab" ? "GitLab" : "Gitee"}：健康度模型为迁移应用，尚未针对该平台校准。</li>`).join("");
  const monthSection = `<p>UTC 月份并集：${escapeHtml(projection.comparison.months.union.join(", ") || "无")}</p>` +
    `<p>UTC 月份交集：${escapeHtml(projection.comparison.months.intersection.join(", ") || "无")}</p>`;
  const limitations = projection.limitations.map(value => `<li>${escapeHtml(value)}</li>`).join("");
  return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">` +
    `<meta name="viewport" content="width=device-width,initial-scale=1">` +
    `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">` +
    `<title>项目健康度比较报告</title><style>body{font:14px/1.6 system-ui,sans-serif;margin:24px;color:#17233b}h1,h2,h3,h4,h5,td,th,dd{overflow-wrap:anywhere}.selection{margin:2rem 0;border-top:1px solid #cbd5e1;padding-top:1rem}dl{display:grid;grid-template-columns:minmax(8rem,14rem) minmax(0,1fr);gap:.25rem .8rem}dd{margin:0;word-break:break-word}table{border-collapse:collapse;min-width:1100px;width:100%;margin:1rem 0}table.model-table{min-width:640px}th,td{border:1px solid #b8c2cf;padding:.4rem .55rem;text-align:left}th{background:#f1f5f9}.table-scroll{max-width:100%;overflow-x:auto}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f7f9fc;padding:.75rem;border:1px solid #d8e0e9}article{min-width:0;margin:1rem 0}@media print{body{margin:0;font-size:9pt}.table-scroll{overflow:visible}table,table.model-table{min-width:0;font-size:7pt;break-inside:auto}.selection{break-before:page}}</style></head><body>` +
    `<h1>项目健康度比较报告</h1><p>报告生成时间（UTC）：${escapeHtml(projection.generatedAt)}</p><p>比较模式：${projection.mode === "runs" ? "同仓库不同运行" : "同平台、同实例仓库"}；窗口：${escapeHtml(projection.window.startPeriod ?? "未限定")} 至 ${escapeHtml(projection.window.endPeriod ?? "未限定")}（UTC）。</p>` +
    `<p>选择完整性：${projection.selectionIncomplete ? "不完整" : "完整"}；成功读取 ${projection.comparison.successfulCount}/${projection.comparison.selectedCount} 项；比较状态：${escapeHtml(projection.comparison.status)}。</p>` +
    (projection.schemaVersion === CANDIDATE_COMPARISON_EXPORT_SCHEMA_VERSION
      ? `<p>冻结比较导出契约版本：${projection.schemaVersion}；候选为 candidate-v1，未完成真实校准。</p>` : "") +
    `<h2>比较与排名约定</h2>${modelSummary}${monthSection}<ul>${warnings}</ul>${comparisonModels}` +
    `<h2>各项指标、身份与读取状态</h2>${selections}` +
    `<h2>解释限制</h2><ul>${limitations}</ul></body></html>`;
}

export function comparisonExportFilename(snapshot, format) {
  const projection = checkedProjection(snapshot);
  if (!["csv", "html"].includes(format)) fail("invalid_export_format");
  const date = projection.generatedAt.slice(0, 10).replaceAll("-", "");
  const start = projection.window.startPeriod ?? "all";
  const end = projection.window.endPeriod ?? "all";
  const stem = `project-health-comparison_${projection.mode}_${start}_${end}_${date}`
    .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "_").slice(0, 170);
  return `${stem}.${format}`;
}
