import { pythonRound as round, pythonFsum as fsum } from "./candidateNumbers.js";
import {
  isHealthDocumentFor,
  isHealthExplanationFor,
  isMetricsDocumentFor,
  isV2RepositoryIdentity,
  sameRepositoryIdentity
} from "./workspace.js";

const MODEL_ID = "candidate-v1";
const MAX_SIGNATURE_MATERIAL_BYTES = 16 * 1024 * 1024;
const COMPONENTS = Object.freeze(["activity", "collaboration", "responsiveness"]);
const COMPONENT_WEIGHTS = Object.freeze({ activity: 0.4, collaboration: 0.35, responsiveness: 0.25 });
const ACTIVITY_ITEMS = Object.freeze([
  ["commit_count", "commits", 10],
  ["issue_opened_count", "issues", 10],
  ["pr_opened_count", "pull_requests", 10],
  ["release_count", "releases", 1]
]);
const DURATION_ITEMS = Object.freeze([
  ["issue_closed_median_days", "issue_closed_duration_sample_count", "issues"],
  ["pr_merged_median_days", "pr_merged_duration_sample_count", "pull_requests"]
]);
const ACTIVITY_FIELDS = Object.freeze(ACTIVITY_ITEMS.map(([field]) => field));
const DURATION_FIELDS = Object.freeze(DURATION_ITEMS.map(([field]) => field));
const SUBITEM_KEYS = Object.freeze([
  ...ACTIVITY_FIELDS,
  "active_contributor_count",
  "pr_merge_rate",
  ...DURATION_FIELDS
]);
const RESOURCE_NAMES = Object.freeze(["commits", "issues", "pull_requests", "releases"]);
const SIGNATURE_PATTERN = /^[0-9a-f]{64}$/;
const COMPONENT_LABELS = Object.freeze({ activity: "活动", collaboration: "协作", responsiveness: "响应" });
const INPUT_LABELS = Object.freeze({
  commit_count: "提交数",
  issue_opened_count: "新建 Issue 数",
  pr_opened_count: "新建 PR 数",
  release_count: "Release 数",
  active_contributor_count: "活跃贡献者数",
  pr_merge_rate: "PR 合并率",
  issue_closed_median_days: "已关闭 Issue 中位时长",
  pr_merged_median_days: "已合并 PR 中位时长"
});
const INPUT_UNITS = Object.freeze({
  commit_count: "次/月",
  issue_opened_count: "个/月",
  pr_opened_count: "个/月",
  release_count: "次/月",
  active_contributor_count: "人/月",
  pr_merge_rate: "比例 (0–1)",
  issue_closed_median_days: "天",
  pr_merged_median_days: "天"
});
// Counting inputs use the engineering anchors that the backend embeds in each explanation.
const COUNT_ANCHORS = Object.freeze(new Map([
  ["commit_count", 10],
  ["issue_opened_count", 10],
  ["pr_opened_count", 10],
  ["release_count", 1],
  ["active_contributor_count", 5]
]));
const EXPLANATION_FIELDS = Object.freeze([
  "period", "available", "reason", "inputs", "components", "score",
  "contribution_sum", "rounding_difference", "change"
]);
const CHANGE_FIELDS = Object.freeze([
  "previous_period", "score_delta", "rounding_delta", "weight_redistributed", "components"
]);
const CHANGE_COMPONENT_FIELDS = Object.freeze([
  "key", "label", "previous_contribution", "current_contribution", "delta",
  "previous_effective_weight", "current_effective_weight", "effective_weight_delta",
  "previous_available", "current_available"
]);

const FROZEN_PARAMETERS = Object.freeze({
  name: MODEL_ID,
  score_range: Object.freeze([0, 100]),
  component_weights: Object.freeze({ activity: 0.4, collaboration: 0.35, responsiveness: 0.25 }),
  activity_caps: Object.freeze({ commit_count: 10, issue_opened_count: 10, pr_opened_count: 10, release_count: 1 }),
  active_contributor_cap: 5,
  duration_cap_days: 30,
  level_thresholds: Object.freeze({ healthy: 80, stable: 60, warning: 40 }),
  trend_threshold: 5,
  candidate_scoring: Object.freeze({
    version: 1,
    curve: "rational-anchor75-v1",
    min_samples: 3,
    minimum_weight: 0.6,
    history_months: 3
  })
});
const HISTORY_REASONS = new Set([
  "insufficient_history", "history_gap", "history_evidence_missing",
  "activity_unavailable", "input_signature_mismatch"
]);

function fail(code) {
  const error = new TypeError("Invalid candidate-v1 snapshot.");
  error.code = code;
  throw error;
}

function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function sameKeys(value, keys) {
  return isRecord(value) && Object.keys(value).sort().join("\0") === [...keys].sort().join("\0");
}

function finite(value) {
  return typeof value === "number" && Number.isFinite(value);
}

function closeNumber(actual, expected, tolerance = 0.000001) {
  return actual === expected || (finite(actual) && finite(expected) && Math.abs(actual - expected) <= tolerance);
}

function sameNumber(actual, expected, tolerance = 0.000001) {
  return actual === null || expected === null
    ? actual === expected
    : closeNumber(actual, expected, tolerance);
}

function stableJson(value) {
  function normalize(item, ancestors) {
    if (item === null || typeof item === "string" || typeof item === "boolean") return item;
    if (typeof item === "number") {
      if (!Number.isFinite(item)) throw new TypeError("non-finite JSON number");
      return item;
    }
    if (Array.isArray(item)) return item.map(child => normalize(child, ancestors));
    if (!isRecord(item) || ancestors.has(item)) throw new TypeError("non-JSON value");
    const nested = new Set(ancestors);
    nested.add(item);
    const result = Object.create(null);
    for (const key of Object.keys(item).sort()) {
      if (item[key] === undefined) throw new TypeError("undefined JSON value");
      result[key] = normalize(item[key], nested);
    }
    return result;
  }
  return JSON.stringify(normalize(value, new Set()));
}

// The backend signs canonical JSON synchronously; WebCrypto is asynchronous and
// cannot be used by the synchronous comparison builder, so keep this small SHA-256
// implementation local to the candidate evidence validator.
export function sha256(text) {
  const bytes = new TextEncoder().encode(text);
  const bitLength = bytes.length * 8;
  const paddedLength = Math.ceil((bytes.length + 9) / 64) * 64;
  const padded = new Uint8Array(paddedLength);
  padded.set(bytes);
  padded[bytes.length] = 0x80;
  const view = new DataView(padded.buffer);
  view.setUint32(paddedLength - 8, Math.floor(bitLength / 0x100000000), false);
  view.setUint32(paddedLength - 4, bitLength >>> 0, false);

  const constants = SHA256_CONSTANTS;
  const state = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
    0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
  const words = new Uint32Array(64);
  const rotate = (value, count) => (value >>> count) | (value << (32 - count));
  for (let offset = 0; offset < paddedLength; offset += 64) {
    for (let index = 0; index < 16; index += 1) {
      words[index] = view.getUint32(offset + index * 4, false);
    }
    for (let index = 16; index < 64; index += 1) {
      const left = words[index - 15];
      const right = words[index - 2];
      const sigma0 = rotate(left, 7) ^ rotate(left, 18) ^ (left >>> 3);
      const sigma1 = rotate(right, 17) ^ rotate(right, 19) ^ (right >>> 10);
      words[index] = (words[index - 16] + sigma0 + words[index - 7] + sigma1) >>> 0;
    }
    let [a, b, c, d, e, f, g, h] = state;
    for (let index = 0; index < 64; index += 1) {
      const sum1 = rotate(e, 6) ^ rotate(e, 11) ^ rotate(e, 25);
      const choice = (e & f) ^ (~e & g);
      const first = (h + sum1 + choice + constants[index] + words[index]) >>> 0;
      const sum0 = rotate(a, 2) ^ rotate(a, 13) ^ rotate(a, 22);
      const majority = (a & b) ^ (a & c) ^ (b & c);
      const second = (sum0 + majority) >>> 0;
      h = g; g = f; f = e; e = (d + first) >>> 0;
      d = c; c = b; b = a; a = (first + second) >>> 0;
    }
    state[0] = (state[0] + a) >>> 0;
    state[1] = (state[1] + b) >>> 0;
    state[2] = (state[2] + c) >>> 0;
    state[3] = (state[3] + d) >>> 0;
    state[4] = (state[4] + e) >>> 0;
    state[5] = (state[5] + f) >>> 0;
    state[6] = (state[6] + g) >>> 0;
    state[7] = (state[7] + h) >>> 0;
  }
  return state.map(value => value.toString(16).padStart(8, "0")).join("");
}

const SHA256_CONSTANTS = Uint32Array.from([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
]);

function countScore(value, anchor) {
  if (value === null) return null;
  if (value === 0) return 0;
  return round(100 / (1 + anchor / (3 * value)));
}

function durationScore(value) {
  return value === null ? null : round(Math.max(0, 1 - value / 30) * 100);
}

function average(values) {
  return values.length ? round(fsum(values) / values.length) : null;
}

function signature(value) {
  return typeof value === "string" && SIGNATURE_PATTERN.test(value);
}

// Keep an unbounded Python integer parameter lossless in the projection. Only the
// min_samples token needs this treatment; candidate metrics retain their existing safe-count gate.
function parseCanonicalModel(text) {
  if (typeof text !== "string") throw new TypeError("canonical model text is required");
  const matches = [...text.matchAll(/"min_samples":(0|[1-9]\d*)(?=[,}])/g)];
  if (matches.length !== 1) throw new TypeError("invalid canonical min_samples");
  const literal = matches[0][1];
  const integer = BigInt(literal);
  if (integer < 3n) throw new TypeError("invalid min_samples");
  const projected = integer <= BigInt(Number.MAX_SAFE_INTEGER) ? Number(literal) : literal;
  const replacement = `"min_samples":${JSON.stringify(projected)}`;
  const parsed = JSON.parse(text.replace(matches[0][0], replacement));
  return { parsed, literal, projected };
}

function candidateModelParameters(model, canonicalModel = null) {
  if (!sameKeys(model, Object.keys(FROZEN_PARAMETERS)) ||
      !sameKeys(model.component_weights, Object.keys(FROZEN_PARAMETERS.component_weights)) ||
      !sameKeys(model.activity_caps, Object.keys(FROZEN_PARAMETERS.activity_caps)) ||
      !sameKeys(model.level_thresholds, Object.keys(FROZEN_PARAMETERS.level_thresholds)) ||
      !sameKeys(model.candidate_scoring, Object.keys(FROZEN_PARAMETERS.candidate_scoring))) return null;
  try {
    const scoring = model.candidate_scoring;
    let samples = scoring.min_samples;
    let material = null;
    if (canonicalModel !== null) {
      material = parseCanonicalModel(canonicalModel);
      // Raw HTTP models must contain a JSON number, not the decimal-string output projection.
      if (typeof samples !== "number" || samples !== Number(material.literal)) return null;
      samples = material.projected;
    } else if (!Number.isSafeInteger(samples) || samples < 3) return null;
    if (scoring.version !== 1 || scoring.curve !== "rational-anchor75-v1" ||
        scoring.history_months !== 3 || !finite(scoring.minimum_weight) ||
        scoring.minimum_weight < 0.6 || scoring.minimum_weight > 1) return null;
    const projected = { ...model, candidate_scoring: { ...scoring, min_samples: samples } };
    const { candidate_scoring: ignored, ...base } = projected;
    const { candidate_scoring: defaults, ...frozenBase } = FROZEN_PARAMETERS;
    if (stableJson(base) !== stableJson(frozenBase) ||
        (material && stableJson(projected) !== stableJson(material.parsed))) return null;
    return JSON.parse(stableJson(projected));
  } catch {
    return null;
  }
}

export { candidateModelParameters };

/** Transport-only proof for one already-validated month; never written back to curated files. */
export function candidatePeriodSignatureMaterial(health, period = null) {
  const material = health.signature_material;
  return { version: material.version, model: material.model,
    periods: period === null ? {} : { [period]: material.periods[period] } };
}

function monthStart(period) {
  if (typeof period !== "string" || !/^\d{4}-(0[1-9]|1[0-2])$/.test(period)) fail("invalid_candidate_period");
  const [year, month] = period.split("-").map(Number);
  return Date.UTC(year, month - 1, 1);
}

function isPeriodInRange(period, start, end) {
  return (!start || period >= start) && (!end || period <= end);
}

function sourceDocument(summary) {
  return summary?.source ?? null;
}

function validUtcTimestamp(value) {
  return typeof value === "string" && /(?:Z|\+00:00)$/.test(value) && Number.isFinite(Date.parse(value));
}

export function resourceReason(source, period, resource) {
  if (!isRecord(source)) return "source_metadata_unavailable";
  const window = source.requested_window;
  if (!isRecord(window) || !validUtcTimestamp(window.start) || !validUtcTimestamp(window.end_exclusive)) {
    return "source_window_invalid";
  }
  const monthBegin = monthStart(period);
  const [year, month] = period.split("-").map(Number);
  const monthEnd = Date.UTC(month === 12 ? year + 1 : year, month === 12 ? 0 : month, 1);
  const start = Date.parse(window.start);
  const end = Date.parse(window.end_exclusive);
  if (monthBegin < start || monthEnd > end) {
    return monthBegin < end && monthEnd > start ? "partial_month_window" : "outside_requested_window";
  }
  const resources = source.resources;
  const item = isRecord(resources) ? resources[resource] : null;
  if (!isRecord(item) || !isRecord(item.collection) || !isRecord(item.processing)) {
    return "resource_evidence_missing";
  }
  const completeStatus = source.schema_version === 2 ? "complete" : "success";
  if (item.collection.status !== completeStatus || (item.collection.undated_skipped ?? 0) > 0) {
    return item.collection.status === "unavailable" ? "resource_unavailable" : "collection_incomplete";
  }
  if (item.processing.status !== "success") return "processing_incomplete";
  if (item.processing.invalid !== undefined && item.processing.invalid !== null &&
      (!Number.isSafeInteger(item.processing.invalid) || item.processing.invalid < 0)) {
    return "invalid_records_excluded";
  }
  if ((item.processing.invalid ?? 0) > 0) return "invalid_records_excluded";
  if (source.resource_provenance?.resources?.[resource]?.source === "page_resumed") return "pagination_drift_unknown";
  return null;
}

function validCount(value, { nullable = true } = {}) {
  return (nullable && value === null) || (Number.isSafeInteger(value) && value >= 0);
}

function validNonnegativeNumber(value, { nullable = true } = {}) {
  return (nullable && value === null) || (finite(value) && value >= 0);
}

function validateMetricRow(row) {
  if (!isRecord(row) || !/^\d{4}-(0[1-9]|1[0-2])$/.test(row.period)) fail("invalid_candidate_metrics");
  for (const [field] of ACTIVITY_ITEMS) {
    if (!validCount(row[field])) fail("invalid_candidate_metrics");
  }
  for (const field of ["active_contributor_count", "issue_closed_count", "pr_closed_count", "pr_merged_count",
    "issue_closed_duration_sample_count", "pr_merged_duration_sample_count"]) {
    if (!validCount(row[field])) fail("invalid_candidate_metrics");
  }
  for (const field of ["issue_closed_median_days", "pr_merged_median_days"]) {
    if (!validNonnegativeNumber(row[field])) fail("invalid_candidate_metrics");
  }
  const closed = row.pr_closed_count;
  const merged = row.pr_merged_count;
  const rate = row.pr_merge_rate;
  if (rate !== null && (!finite(rate) || rate < 0 || rate > 1)) fail("invalid_candidate_metrics");
  if (closed === null || merged === null) {
    if (rate !== null) fail("invalid_candidate_metrics");
  } else if (closed === 0) {
    if (merged !== 0 || rate !== null) fail("invalid_candidate_metrics");
  } else if (rate === null || Math.abs(rate - merged / closed) > 0.00011) {
    fail("invalid_candidate_metrics");
  }
  for (const [duration, samples] of DURATION_ITEMS) {
    if (row[samples] === null && row[duration] !== null) fail("invalid_candidate_metrics");
  }
}

function subitemRecord(name, resource, value, score, available, reason, formula, sampleCount = null) {
  const sampleGate = sampleCount !== null ? (available ? "passed" : "known") : null;
  const signatureValue = { name, resource, formula, available, reason, sample_gate: sampleGate };
  return { value, score, sample_count: sampleCount, available, reason, signature: sha256(stableJson(signatureValue)) };
}

function buildExpectedPeriod(snapshot, row, healthPeriod, parameters, parameterSignature) {
  const scoring = parameters.candidate_scoring;
  const minSamples = String(scoring.min_samples);
  const qualifies = count => count !== null && BigInt(count) >= BigInt(minSamples);
  const source = sourceDocument(snapshot.summary);
  const sourceVersion = isRecord(source) ? source.schema_version : null;
  const sourceKnown = sourceVersion === snapshot.schemaVersion;
  const resourceFacts = Object.fromEntries(RESOURCE_NAMES.map(name => [name, resourceReason(source, row.period, name)]));
  const subitems = {};

  for (const [field, resource, anchor] of ACTIVITY_ITEMS) {
    const value = row[field];
    const fact = resourceFacts[resource];
    const reason = fact ?? (value === null ? "metric_missing" : null);
    const score = countScore(value, anchor);
    const available = sourceKnown && reason === null && value !== null;
    subitems[field] = subitemRecord(field, resource, value, score, available,
      available ? null : reason ?? "source_metadata_unavailable", `rational-anchor75-v1:${anchor}`);
  }

  const activeValue = row.active_contributor_count;
  const identityReasons = RESOURCE_NAMES.map(name => resourceFacts[name]);
  let identityReason = null;
  if (!sourceKnown) identityReason = "source_metadata_unavailable";
  else if (identityReasons.some(reason => reason !== null)) identityReason = identityReasons.find(reason => reason !== null);
  else if (sourceVersion === 2) {
    const resources = source.resources;
    if (RESOURCE_NAMES.some(name => resources[name]?.actor_identity?.status !== "complete")) {
      identityReason = "actor_identity_incomplete";
    }
  }
  if (activeValue === null && identityReason === null) identityReason = "active_identity_metric_missing";
  const activeAvailable = identityReason === null && activeValue !== null;
  subitems.active_contributor_count = subitemRecord(
    "active_contributor_count", "active_contributors", activeValue, countScore(activeValue, 5),
    activeAvailable, activeAvailable ? null : identityReason, "rational-anchor75-v1:5;identity-required"
  );

  const closed = row.pr_closed_count;
  const merged = row.pr_merged_count;
  const mergeKnown = closed !== null && merged !== null;
  const mergeValue = mergeKnown ? (closed ? merged / closed : 0) : null;
  const mergeQualified = mergeKnown && qualifies(closed);
  const mergeScore = mergeQualified ? round(mergeValue * 100) : null;
  let mergeReason = null;
  if (!sourceKnown) mergeReason = "source_metadata_unavailable";
  else if (resourceFacts.pull_requests !== null) mergeReason = resourceFacts.pull_requests;
  else if (!mergeKnown) mergeReason = "metric_missing";
  else if (!mergeQualified) mergeReason = "insufficient_samples";
  subitems.pr_merge_rate = subitemRecord(
    "pr_merge_rate", "pull_requests", mergeValue, mergeScore, mergeReason === null,
    mergeReason, `merged/closed;min_samples:${minSamples}`, closed
  );

  for (const [field, samplesField, resource] of DURATION_ITEMS) {
    const duration = row[field];
    const samples = row[samplesField];
    let reason = resourceFacts[resource];
    if (!sourceKnown) reason = "source_metadata_unavailable";
    else if (reason === null && (samples === null || duration === null)) reason = "duration_metric_missing";
    else if (reason === null && !qualifies(samples)) reason = "insufficient_samples";
    subitems[field] = subitemRecord(
      field, resource, duration, durationScore(duration), sourceKnown && reason === null && duration !== null,
      reason, `max(0,1-days/30)*100;min_samples:${minSamples}`, samples
    );
  }

  const activityAvailable = ACTIVITY_FIELDS.every(field => subitems[field].available);
  const activityScore = activityAvailable ? average(ACTIVITY_FIELDS.map(field => subitems[field].score)) : null;
  const activityReason = activityAvailable ? null : ACTIVITY_FIELDS.map(field => subitems[field].reason).find(Boolean) ?? "evidence_unavailable";
  const activitySignature = sha256(stableJson({
    component: "activity", inputs: ACTIVITY_FIELDS.map(field => subitems[field].signature)
  }));
  const mergeAvailable = subitems.pr_merge_rate.available;
  const collaborationAvailable = subitems.active_contributor_count.available;
  const collaborationScore = collaborationAvailable
    ? average([subitems.active_contributor_count.score, ...(mergeAvailable ? [subitems.pr_merge_rate.score] : [])])
    : null;
  const collaborationReason = collaborationAvailable ? null : identityReason ?? "evidence_unavailable";
  const collaborationSignature = sha256(stableJson({
    component: "collaboration",
    inputs: [subitems.active_contributor_count.signature, subitems.pr_merge_rate.signature]
  }));
  const responseAvailable = DURATION_FIELDS.some(field => subitems[field].available);
  const responseScore = responseAvailable
    ? average(DURATION_FIELDS.filter(field => subitems[field].available).map(field => subitems[field].score))
    : null;
  const responseReason = responseAvailable ? null : DURATION_FIELDS.map(field => subitems[field].reason).find(Boolean) ?? "evidence_unavailable";
  const responseSignature = sha256(stableJson({
    component: "responsiveness", inputs: DURATION_FIELDS.map(field => subitems[field].signature)
  }));
  const components = {
    activity: { score: activityScore, available: activityAvailable, reason: activityReason, signature: activitySignature },
    collaboration: { score: collaborationScore, available: collaborationAvailable, reason: collaborationReason, signature: collaborationSignature },
    responsiveness: { score: responseScore, available: responseAvailable, reason: responseReason, signature: responseSignature }
  };
  const availableWeight = fsum(COMPONENTS.map(name => components[name].available ? COMPONENT_WEIGHTS[name] : 0));
  const limitation = !sourceKnown ? "source_metadata_unavailable"
    : !activityAvailable ? "activity_component_unavailable"
      : availableWeight < scoring.minimum_weight ? "minimum_available_weight_not_met" : null;
  const score = limitation === null
    ? round(fsum(COMPONENTS.map(name => components[name].available ? components[name].score * COMPONENT_WEIGHTS[name] : 0)) / availableWeight)
    : null;
  const subitemSignatures = Object.fromEntries(SUBITEM_KEYS.map(key => [key, subitems[key].signature]));
  const inputSignature = sha256(stableJson({
    version: 1,
    source_schema_version: sourceVersion,
    parameter_signature: parameterSignature,
    items: subitemSignatures
  }));
  const expectedEvidence = {
    version: 1,
    input_signature: inputSignature,
    components,
    subitems,
    available_weight: availableWeight,
    total_score_limitation: limitation
  };
  const level = score === null ? "unknown" : score >= 80 ? "healthy" : score >= 60 ? "stable" : score >= 40 ? "warning" : "risk";
  return { score, components: Object.fromEntries(COMPONENTS.map(name => [name, components[name].score])), level, evidence: expectedEvidence, sourceVersion };
}

function assertEvidenceMatches(actual, expected) {
  if (!sameKeys(actual, ["version", "input_signature", "components", "subitems", "available_weight", "total_score_limitation", "history_basis", "comparison_basis", "period_signature"]) ||
      actual.version !== 1 || actual.input_signature !== expected.input_signature ||
      !closeNumber(actual.available_weight, expected.available_weight) ||
      actual.total_score_limitation !== expected.total_score_limitation || !signature(actual.period_signature) ||
      !sameKeys(actual.subitems, SUBITEM_KEYS) || !sameKeys(actual.components, COMPONENTS)) {
    fail("candidate_evidence_mismatch");
  }
  for (const key of SUBITEM_KEYS) {
    const item = actual.subitems[key];
    const wanted = expected.subitems[key];
    if (!sameKeys(item, ["value", "score", "sample_count", "available", "reason", "signature"]) ||
        !sameNumber(item.value, wanted.value) || !sameNumber(item.score, wanted.score) ||
        !sameNumber(item.sample_count, wanted.sample_count) || item.available !== wanted.available ||
        item.reason !== wanted.reason || item.signature !== wanted.signature) {
      fail("candidate_subitem_mismatch");
    }
  }
  for (const name of COMPONENTS) {
    const item = actual.components[name];
    const wanted = expected.components[name];
    if (!sameKeys(item, ["score", "available", "reason", "signature"]) ||
        !sameNumber(item.score, wanted.score) || item.available !== wanted.available ||
        item.reason !== wanted.reason || item.signature !== wanted.signature) {
      fail("candidate_component_mismatch");
    }
  }
}

function previousMonth(period) {
  const stamp = monthStart(period);
  const date = new Date(stamp);
  return date.getUTCMonth() === 0
    ? `${date.getUTCFullYear() - 1}-12`
    : `${date.getUTCFullYear()}-${String(date.getUTCMonth()).padStart(2, "0")}`;
}

function validateHistoryBasis(history, period, expected) {
  if (!sameKeys(history, ["periods", "activity_scores", "activity_signatures", "median", "difference", "reason"]) ||
      !Array.isArray(history.periods) || !Array.isArray(history.activity_scores) || !Array.isArray(history.activity_signatures)) {
    fail("candidate_history_basis_invalid");
  }
  if (history.reason !== null) {
    if (!HISTORY_REASONS.has(history.reason) || history.periods.length || history.activity_scores.length ||
        history.activity_signatures.length || history.median !== null || history.difference !== null) {
      fail("candidate_history_basis_invalid");
    }
    return;
  }
  const required = 3;
  const expectedPeriods = [];
  let cursor = period;
  for (let index = 0; index < required; index += 1) {
    cursor = previousMonth(cursor);
    expectedPeriods.unshift(cursor);
  }
  if (history.periods.length !== required || history.activity_scores.length !== required ||
      history.activity_signatures.length !== required ||
      history.periods.some((value, index) => value !== expectedPeriods[index]) ||
      history.activity_scores.some(value => !finite(value) || value < 0 || value > 100) ||
      history.activity_signatures.some(value => !signature(value) || value !== expected.evidence.components.activity.signature) ||
      !expected.evidence.components.activity.available) {
    fail("candidate_history_basis_invalid");
  }
  const scores = [...history.activity_scores].sort((left, right) => left - right);
  const median = (scores[1]);
  if (!closeNumber(history.median, median) ||
      !closeNumber(history.difference, round(expected.components.activity - median))) {
    fail("candidate_history_basis_invalid");
  }
}

function validateComparisonBasis(basis, period) {
  if (basis === null) return;
  if (!sameKeys(basis, ["period", "score", "components", "input_signature", "component_signatures"]) ||
      basis.period !== previousMonth(period) || !signature(basis.input_signature) ||
      !sameKeys(basis.components, COMPONENTS) || !sameKeys(basis.component_signatures, COMPONENTS) ||
      (basis.score !== null && (!finite(basis.score) || basis.score < 0 || basis.score > 100))) {
    fail("candidate_comparison_basis_invalid");
  }
  for (const name of COMPONENTS) {
    const value = basis.components[name];
    if (value !== null && (!finite(value) || value < 0 || value > 100)) fail("candidate_comparison_basis_invalid");
    if (!signature(basis.component_signatures[name])) fail("candidate_comparison_basis_invalid");
  }
}

function trendDirection(change) {
  if (change === null) return "unknown";
  if (change >= 5) return "up";
  if (change <= -5) return "down";
  return "stable";
}

function comparableWithPrevious(period, expected) {
  const basis = period.evidence.comparison_basis;
  return basis !== null && basis.input_signature === expected.evidence.input_signature &&
    COMPONENTS.every(name => basis.component_signatures[name] === expected.evidence.components[name].signature);
}

function signatureMaterial(health) {
  const material = health.signature_material;
  if (material == null) fail("candidate_signature_material_missing");
  if (isRecord(material) && material.version !== 1) fail("candidate_signature_material_unsupported");
  if (!sameKeys(material, ["version", "model", "periods"]) || material.version !== 1 ||
      typeof material.model !== "string" ||
      !sameKeys(material.periods, health.periods.map(period => period.period)) ||
      Object.values(material.periods).some(text => typeof text !== "string")) {
    fail("candidate_signature_material_invalid");
  }
  const encoder = new TextEncoder();
  let bytes = 0;
  for (const text of [material.model, ...Object.values(material.periods)]) {
    // Early character gate avoids encoding an already obviously oversized string.
    if (text.length > MAX_SIGNATURE_MATERIAL_BYTES) fail("candidate_signature_material_invalid");
    bytes += encoder.encode(text).length;
    if (bytes > MAX_SIGNATURE_MATERIAL_BYTES) fail("candidate_signature_material_invalid");
  }
  return material;
}

function validatePeriodSignature(period, canonicalPeriod) {
  const value = { ...period, evidence: { ...period.evidence } };
  delete value.evidence.period_signature;
  try {
    if (sha256(canonicalPeriod) !== period.evidence.period_signature ||
        stableJson(JSON.parse(canonicalPeriod)) !== stableJson(value)) {
      fail("candidate_period_signature_mismatch");
    }
  } catch {
    fail("candidate_period_signature_mismatch");
  }
}

function validatePeriodTrend(period, expected) {
  const basis = period.evidence.comparison_basis;
  let change = null;
  let trend = basis === null ? "baseline" : "unknown";
  let drivers = [];
  const comparable = comparableWithPrevious(period, expected);
  if (comparable) {
    if (basis.score !== null && expected.score !== null) change = round(expected.score - basis.score);
    trend = trendDirection(change);
    drivers = COMPONENTS.flatMap(name => {
      const before = basis.components[name];
      const after = expected.components[name];
      if (before === null || after === null) return [];
      const delta = round(after - before);
      return Math.abs(delta) >= 5
        ? [{ component: name, change: delta, direction: trendDirection(delta) }]
        : [];
    }).sort((left, right) => Math.abs(right.change) - Math.abs(left.change));
  }
  if (!sameNumber(period.score_change, change) || period.trend !== trend ||
      !Array.isArray(period.drivers) || stableJson(period.drivers) !== stableJson(drivers)) {
    fail("candidate_monthly_trend_mismatch");
  }
}

function validateVisibleEvidenceLinks(health) {
  const byPeriod = new Map(health.periods.map(period => [period.period, period]));
  for (const period of health.periods) {
    const evidence = period.evidence;
    const comparisonBasis = evidence.comparison_basis;
    const visiblePrevious = byPeriod.get(previousMonth(period.period));
    if (comparisonBasis !== null && visiblePrevious) {
      if (!sameNumber(comparisonBasis.score, visiblePrevious.score) ||
          !COMPONENTS.every(name => sameNumber(comparisonBasis.components[name], visiblePrevious.components[name])) ||
          comparisonBasis.input_signature !== visiblePrevious.evidence.input_signature ||
          !COMPONENTS.every(name => comparisonBasis.component_signatures[name] ===
            visiblePrevious.evidence.components[name].signature)) {
        fail("candidate_comparison_basis_mismatch");
      }
    }
    const history = evidence.history_basis;
    if (history.reason === null) {
      history.periods.forEach((historyPeriod, index) => {
        const visibleHistory = byPeriod.get(historyPeriod);
        if (visibleHistory &&
            (!sameNumber(history.activity_scores[index], visibleHistory.components.activity) ||
             history.activity_signatures[index] !== visibleHistory.evidence.components.activity.signature)) {
          fail("candidate_history_basis_mismatch");
        }
      });
    }
  }
}

function validateCandidateAggregates(health) {
  const periods = health.periods;
  const scored = periods.filter(period => period.score !== null);
  const overall = scored.length ? average(scored.map(period => period.score)) : null;
  const latest = scored.at(-1) ?? null;
  const first = scored[0] ?? null;
  let aggregateChange = null;
  if (first && latest && first !== latest) {
    const start = periods.indexOf(first);
    const end = periods.indexOf(latest);
    const segment = periods.slice(start, end + 1);
    const signatures = segment.map(period => period.evidence.input_signature);
    const consecutive = segment.every((period, index) => index === 0 ||
      period.period === nextMonth(segment[index - 1].period));
    if (signatures.every(value => value === signatures[0]) &&
        segment.every(period => period.score !== null) && consecutive) {
      aggregateChange = round(latest.score - first.score);
    }
  }
  const expectedTrend = {
    direction: trendDirection(aggregateChange),
    score_change: aggregateChange,
    from_period: first?.period ?? null,
    to_period: latest?.period ?? null
  };
  const overallLevel = overall === null ? "unknown"
    : overall >= 80 ? "healthy" : overall >= 60 ? "stable" : overall >= 40 ? "warning" : "risk";
  if (health.period_start !== (periods[0]?.period_start ?? null) ||
      health.period_end !== (periods.at(-1)?.period_end ?? null) ||
      !sameNumber(health.overall_score, overall) || health.overall_level !== overallLevel ||
      !sameNumber(health.latest_score, latest?.score ?? null) ||
      health.latest_period !== (latest?.period ?? null) ||
      !sameKeys(health.trend, ["direction", "score_change", "from_period", "to_period"]) ||
      health.trend.direction !== expectedTrend.direction ||
      !sameNumber(health.trend.score_change, expectedTrend.score_change) ||
      health.trend.from_period !== expectedTrend.from_period ||
      health.trend.to_period !== expectedTrend.to_period) {
    fail("candidate_aggregate_mismatch");
  }
}

function nextMonth(period) {
  const stamp = monthStart(period);
  const date = new Date(stamp);
  const year = date.getUTCMonth() === 11 ? date.getUTCFullYear() + 1 : date.getUTCFullYear();
  const month = date.getUTCMonth() === 11 ? 1 : date.getUTCMonth() + 2;
  return `${year}-${String(month).padStart(2, "0")}`;
}

function validateExplanation(period, explanation, expected, parameters, weight) {
  if (!isRecord(explanation) || !sameKeys(explanation, EXPLANATION_FIELDS) ||
      explanation.period !== period.period || explanation.available !== true ||
      explanation.reason !== null || !Array.isArray(explanation.inputs) || !Array.isArray(explanation.components) ||
      !sameNumber(explanation.score, expected.score)) fail("candidate_explanation_mismatch");
  const inputByKey = new Map(explanation.inputs.filter(isRecord).map(item => [item.key, item]));
  if (explanation.inputs.length !== SUBITEM_KEYS.length || inputByKey.size !== SUBITEM_KEYS.length ||
      SUBITEM_KEYS.some(key => !inputByKey.has(key))) {
    fail("candidate_explanation_mismatch");
  }
  const minSamples = parameters.candidate_scoring.min_samples;
  for (const key of SUBITEM_KEYS) {
    const item = inputByKey.get(key);
    const expectedItem = expected.evidence.subitems[key];
    const anchor = COUNT_ANCHORS.get(key);
    const expectedCap = anchor !== undefined || key === "pr_merge_rate" ? null : 30;
    const expectedRule = anchor !== undefined
      ? "100 × 3 × value / (anchor + 3 × value)"
      : key === "pr_merge_rate"
        ? `merged / closed × 100；样本数至少 ${minSamples}`
        : `max(0, 1 - days / 30) × 100；样本数至少 ${minSamples}`;
    const fieldNames = ["key", "label", "unit", "value", "cap", "rule", "score", "available",
      "sample_count", "reason", "signature"];
    if (!sameKeys(item, anchor === undefined ? fieldNames : [...fieldNames, "reference"]) ||
        item.key !== key || item.label !== INPUT_LABELS[key] || item.unit !== INPUT_UNITS[key] ||
        !sameNumber(item.cap, expectedCap) || item.rule !== expectedRule ||
        (anchor !== undefined && !closeNumber(item.reference, anchor)) ||
        !sameNumber(item.value, expectedItem.value) || !sameNumber(item.score, expectedItem.score) ||
        item.available !== expectedItem.available || item.sample_count !== expectedItem.sample_count ||
        item.reason !== expectedItem.reason || item.signature !== expectedItem.signature) {
      fail("candidate_explanation_input_mismatch");
    }
  }
  const componentByKey = new Map(explanation.components.filter(isRecord).map(item => [item.key, item]));
  if (explanation.components.length !== COMPONENTS.length || componentByKey.size !== COMPONENTS.length ||
      COMPONENTS.some(name => !componentByKey.has(name))) {
    fail("candidate_explanation_mismatch");
  }
  const contributions = [];
  for (const name of COMPONENTS) {
    const item = componentByKey.get(name);
    const component = expected.evidence.components[name];
    const available = component.available;
    const effective = available && expected.score !== null && weight > 0 ? COMPONENT_WEIGHTS[name] / weight : null;
    const rawContribution = effective === null ? null : component.score * effective;
    const contribution = rawContribution === null ? null : round(rawContribution, 6);
    if (!sameKeys(item, available
      ? ["key", "label", "score", "configured_weight", "effective_weight", "contribution", "available"]
      : ["key", "label", "score", "configured_weight", "effective_weight", "contribution", "available", "unavailable_reason"]) ||
        item.label !== COMPONENT_LABELS[name] ||
        !sameNumber(item.score, component.score) || item.available !== available ||
        !closeNumber(item.configured_weight, COMPONENT_WEIGHTS[name]) ||
        !sameNumber(item.effective_weight, effective, 0.000002) ||
        !sameNumber(item.contribution, contribution) ||
        (available ? item.unavailable_reason != null : item.unavailable_reason !== component.reason)) {
      fail("candidate_explanation_component_mismatch");
    }
    if (rawContribution !== null) contributions.push(rawContribution);
  }
  const contributionSum = contributions.length ? round(fsum(contributions), 6) : null;
  const roundingDifference = contributionSum !== null && expected.score !== null
    ? round(expected.score - contributionSum, 6)
    : null;
  if (!sameNumber(explanation.contribution_sum, contributionSum) ||
      !sameNumber(explanation.rounding_difference, roundingDifference)) {
    fail("candidate_explanation_contribution_mismatch");
  }
  validateExplanationChange(period, explanation.change, expected, weight, roundingDifference);
}

function validateExplanationChange(period, change, expected, weight, roundingDifference) {
  if (!isRecord(change) || !sameKeys(change, CHANGE_FIELDS) || change.weight_redistributed !== false ||
      !Array.isArray(change.components)) {
    fail("candidate_explanation_change_mismatch");
  }
  // The explanation rebuild walks the full metrics history, so the previous period may sit just
  // outside the visible window; the evidence basis is the saved record of that period.
  const basis = period.evidence.comparison_basis;
  if (basis === null) {
    if (change.previous_period !== null || change.score_delta !== null ||
        change.rounding_delta !== null || change.components.length !== 0) {
      fail("candidate_explanation_change_mismatch");
    }
    return;
  }
  const comparable = comparableWithPrevious(period, expected) &&
    basis.score !== null && expected.score !== null;
  if (change.previous_period !== basis.period || change.components.length !== COMPONENTS.length) {
    fail("candidate_explanation_change_mismatch");
  }
  let previousRounding = null;
  if (comparable) {
    const previousSum = round(fsum(COMPONENTS.map(name => {
      const score = basis.components[name];
      return score === null || weight <= 0 ? 0 : score * (COMPONENT_WEIGHTS[name] / weight);
    })), 6);
    previousRounding = round(basis.score - previousSum, 6);
  }
  if (!sameNumber(change.score_delta, comparable ? period.score_change : null) ||
      !sameNumber(change.rounding_delta, comparable ? round(roundingDifference - previousRounding, 6) : null)) {
    fail("candidate_explanation_change_mismatch");
  }
  const changeByKey = new Map(change.components.filter(isRecord).map(item => [item.key, item]));
  if (changeByKey.size !== COMPONENTS.length || COMPONENTS.some(name => !changeByKey.has(name))) {
    fail("candidate_explanation_change_mismatch");
  }
  for (const name of COMPONENTS) {
    const item = changeByKey.get(name);
    const component = expected.evidence.components[name];
    const weightShare = COMPONENT_WEIGHTS[name] / weight;
    const currentEffective = comparable && component.available && weight > 0 ? weightShare : null;
    const currentContribution = currentEffective === null ? null : round(component.score * currentEffective, 6);
    const previousScore = basis.components[name];
    const previousEffective = comparable && previousScore !== null && weight > 0 ? weightShare : null;
    const previousContribution = previousEffective === null ? null : round(previousScore * previousEffective, 6);
    if (!sameKeys(item, CHANGE_COMPONENT_FIELDS) || item.label !== COMPONENT_LABELS[name] ||
        !sameNumber(item.previous_contribution, previousContribution) ||
        !sameNumber(item.current_contribution, currentContribution) ||
        !sameNumber(item.delta, comparable ? round((currentContribution ?? 0) - (previousContribution ?? 0), 6) : null) ||
        !sameNumber(item.previous_effective_weight, previousEffective) ||
        !sameNumber(item.current_effective_weight, currentEffective) ||
        !sameNumber(item.effective_weight_delta,
          comparable ? round((currentEffective ?? 0) - (previousEffective ?? 0), 6) : null) ||
        item.previous_available !== (previousScore !== null) ||
        item.current_available !== component.available) {
      fail("candidate_explanation_change_mismatch");
    }
  }
}


function deepFreeze(value) {
  if (!isRecord(value) && !Array.isArray(value)) return value;
  for (const item of Object.values(value)) deepFreeze(item);
  return Object.freeze(value);
}

/** Validate the optional candidate pair against this run's frozen metrics and embedded parameters. */
export function validateCandidateSnapshot(snapshot) {
  const health = snapshot?.candidateHealth ?? null;
  const explanation = snapshot?.candidateExplanation ?? null;
  if (health === null && explanation === null) return null;
  if (health === null || explanation === null) fail("incomplete_candidate_pair");
  if (!isRecord(snapshot) || ![1, 2].includes(snapshot.schemaVersion) ||
      typeof snapshot.repo !== "string" || typeof snapshot.runId !== "string" ||
      !isRecord(snapshot.metrics) || !Array.isArray(snapshot.metrics.items)) {
    fail("invalid_candidate_snapshot");
  }
  if ((snapshot.schemaVersion === 2 && !isV2RepositoryIdentity(snapshot.repositoryIdentity)) ||
      (snapshot.schemaVersion === 1 && snapshot.repositoryIdentity != null)) {
    fail("invalid_candidate_snapshot_identity");
  }
  const options = {
    repo: snapshot.repo,
    runId: snapshot.runId,
    repositoryId: snapshot.repositoryIdentity?.repository_id ?? "",
    repositoryIdentity: snapshot.repositoryIdentity ?? null,
    modelId: MODEL_ID,
    startPeriod: snapshot.startPeriod ?? "",
    endPeriod: snapshot.endPeriod ?? ""
  };
  const summary = snapshot.summary;
  if (!isRecord(summary) || summary.repo !== snapshot.repo || summary.source_run_id !== snapshot.runId ||
      (snapshot.schemaVersion === 2
        ? summary.schema_version !== 2 || !sameRepositoryIdentity(summary.repository_identity, snapshot.repositoryIdentity)
        : summary.schema_version === 2 || summary.repository_identity != null) ||
      !isMetricsDocumentFor(snapshot.metrics, options)) {
    fail("candidate_snapshot_artifact_identity_mismatch");
  }
  if (!isHealthDocumentFor(health, options) ||
      !isHealthExplanationFor(explanation, { ...options, healthPeriods: health.periods }) ||
      health.schema_version !== snapshot.schemaVersion || explanation.version !== snapshot.schemaVersion ||
      health.provisional !== true || explanation.provisional !== true ||
      health.model?.name !== MODEL_ID || explanation.model_id !== MODEL_ID ||
      explanation.configuration_source !== "embedded" ||
      !sameKeys(health.candidate, ["version", "status", "calibration_status", "parameter_signature"]) ||
      health.candidate.version !== 1 || health.candidate.status !== "candidate" ||
      health.candidate.calibration_status !== "unvalidated" ||
      !signature(health.candidate.parameter_signature)) {
    fail("candidate_identity_or_metadata_invalid");
  }
  const material = signatureMaterial(health);
  const parameters = candidateModelParameters(health.model, material.model);
  const parameterSignature = sha256(material.model);
  if (!parameters || health.candidate.parameter_signature !== parameterSignature) {
    fail("candidate_parameters_invalid");
  }
  const summarySource = sourceDocument(snapshot.summary);
  const healthSource = health.source ?? null;
  if (stableJson(summarySource) !== stableJson(healthSource)) fail("candidate_source_mismatch");
  if (snapshot.schemaVersion === 2 && !isRecord(health.source)) fail("candidate_source_missing");

  const rows = new Map();
  for (const row of snapshot.metrics.items) {
    validateMetricRow(row);
    if (rows.has(row.period)) fail("candidate_metrics_period_ambiguous");
    rows.set(row.period, row);
  }
  const expectedPeriods = [...rows.keys()]
    .filter(period => isPeriodInRange(period, options.startPeriod, options.endPeriod))
    .sort();
  if (health.periods.length !== expectedPeriods.length ||
      health.periods.some((item, index) => item.period !== expectedPeriods[index]) ||
      explanation.periods.length !== health.periods.length) {
    fail("candidate_month_scope_mismatch");
  }

  let scoredCount = 0;
  const validatedPeriods = [];
  const explanationsToCheck = [];
  for (let index = 0; index < health.periods.length; index += 1) {
    const period = health.periods[index];
    const row = rows.get(period.period);
    if (!row || !sameKeys(period, ["period", "period_start", "period_end", "score", "level", "components", "trend", "score_change", "drivers", "evidence"]) ||
        period.period_start !== row.period_start || period.period_end !== row.period_end ||
        !isRecord(period.components) || !sameKeys(period.components, COMPONENTS)) {
      fail("candidate_metrics_period_mismatch");
    }
    const expected = buildExpectedPeriod(snapshot, row, period, parameters, parameterSignature);
    assertEvidenceMatches(period.evidence, expected.evidence);
    if (!sameNumber(period.score, expected.score) ||
        !COMPONENTS.every(name => sameNumber(period.components[name], expected.components[name])) ||
        period.level !== expected.level) {
      fail("candidate_score_mismatch");
    }
    validateHistoryBasis(period.evidence.history_basis, period.period, expected);
    validateComparisonBasis(period.evidence.comparison_basis, period.period);
    validatePeriodTrend(period, expected);
    explanationsToCheck.push({ period, expected, explanation: explanation.periods[index] });
    if (period.score !== null) scoredCount += 1;
    validatedPeriods.push({
      period: period.period,
      score: period.score,
      level: period.level,
      components: Object.freeze({ ...period.components }),
      inputSignature: period.evidence.input_signature,
      subitemSignatures: Object.freeze(Object.fromEntries(SUBITEM_KEYS.map(key => [key, period.evidence.subitems[key].signature]))),
      componentSignatures: Object.freeze(Object.fromEntries(COMPONENTS.map(name => [name, period.evidence.components[name].signature]))),
      availableWeight: period.evidence.available_weight,
      totalScoreLimitation: period.evidence.total_score_limitation,
      historyBasis: deepFreeze(JSON.parse(stableJson(period.evidence.history_basis)))
    });
  }
  if (health.period_count !== health.periods.length || health.scored_period_count !== scoredCount) {
    fail("candidate_aggregate_mismatch");
  }
  validateVisibleEvidenceLinks(health);
  validateCandidateAggregates(health);
  // Explanations are checked after the visible-evidence links so a tampered comparison basis is
  // reported as a basis mismatch rather than as a derived monthly change mismatch.
  for (const entry of explanationsToCheck) {
    validateExplanation(entry.period, entry.explanation, entry.expected, parameters,
      entry.period.evidence.available_weight);
  }
  // The saved period hash is a catch-all: run it last so a tampered field still reports its
  // specific mismatch reason above.
  for (const period of health.periods) validatePeriodSignature(period, material.periods[period.period]);
  return deepFreeze({
    modelId: MODEL_ID,
    parameters,
    parameterSignature: health.candidate.parameter_signature,
    calibrationStatus: health.candidate.calibration_status,
    periods: validatedPeriods
  });
}
