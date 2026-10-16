import { buildRunEvidenceSnapshot } from "./comparison.js";

const RULE_VERSION = "fact-summary-v1";
const MONTH_PATTERN = /^\d{4}-(0[1-9]|1[0-2])$/;
const METRIC_RULES = Object.freeze([
  {
    ruleId: "metric.commit_count.monotonic_3m.v1",
    field: "commit_count",
    resources: ["commits"]
  },
  {
    ruleId: "metric.active_contributor_count.monotonic_3m.v1",
    field: "active_contributor_count",
    resources: ["commits", "issues", "pull_requests", "releases"],
    requireActorIdentity: true
  }
]);
const MODEL_RULE_ID = "health.saved_score.monotonic_3m.v1";
const MODEL_RULES = Object.freeze([
  { key: "baseline", modelId: "baseline-v1" },
  { key: "calibrated", modelId: "calibrated-v1" }
]);
const RULE_ORDER = Object.freeze([
  "metric.commit_count.monotonic_3m.v1",
  "metric.active_contributor_count.monotonic_3m.v1",
  "health.saved_score.monotonic_3m.v1"
]);
const IDENTITY_FIELDS = Object.freeze([
  "platform", "instance_url", "remote_id", "path", "visibility", "repository_id"
]);
const SOURCE_STATUS_CODES = new Set(["complete", "incomplete", "unavailable", "success", "partial", "unknown"]);
const RESOURCE_STATUS_CODES = new Set([...SOURCE_STATUS_CODES, "full"]);
const LIMITATION_CODES = new Set([
  "window_too_short",
  "calendar_month_gap",
  "coverage_period_missing",
  "month_coverage_incomplete",
  "source_basis_unknown",
  "resource_unavailable",
  "resource_incomplete",
  "metrics_row_missing",
  "metric_value_null",
  "metric_value_invalid",
  "model_result_unavailable",
  "model_parameters_unknown",
  "model_explanation_unavailable",
  "component_set_unknown",
  "component_set_mismatch",
  "migration_model_not_platform_calibrated",
  "no_qualifying_pattern"
]);

function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function monthNumber(period) {
  if (!MONTH_PATTERN.test(period)) return null;
  const [year, month] = period.split("-").map(Number);
  if (year < 1) return null;
  return year * 12 + month - 1;
}

function periodFromNumber(value) {
  const year = Math.floor(value / 12);
  const month = value % 12 + 1;
  return `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}`;
}

function lastThreePeriods(endPeriod) {
  const end = monthNumber(endPeriod);
  if (end === null || end < 2) return null;
  return [periodFromNumber(end - 2), periodFromNumber(end - 1), periodFromNumber(end)];
}

function comparePattern(values) {
  if (values[0] > values[1] && values[1] > values[2]) return "strict_decline";
  if (values[0] < values[1] && values[1] < values[2]) return "strict_increase";
  if (values[0] === values[1] && values[1] === values[2]) return "flat";
  return null;
}

function deepFreeze(value) {
  if (value && typeof value === "object" && !Object.isFrozen(value)) {
    for (const item of Object.values(value)) deepFreeze(item);
    Object.freeze(value);
  }
  return value;
}

function addLimitation(limitations, ruleId, subject, period, code) {
  if (!LIMITATION_CODES.has(code)) return;
  limitations.push({ ruleId, subject, period, code });
}

function addUniqueLimitations(limitations) {
  const unique = new Map();
  for (const item of limitations) {
    const key = JSON.stringify([item.ruleId, item.subject, item.period, item.code]);
    unique.set(key, item);
  }
  return [...unique.values()].sort((left, right) =>
    RULE_ORDER.indexOf(left.ruleId) - RULE_ORDER.indexOf(right.ruleId) ||
    (left.ruleId === MODEL_RULE_ID
      ? MODEL_RULES.findIndex(item => item.modelId === left.subject) -
        MODEL_RULES.findIndex(item => item.modelId === right.subject)
      : 0) ||
    left.subject.localeCompare(right.subject) ||
    String(left.period ?? "").localeCompare(String(right.period ?? "")) ||
    left.code.localeCompare(right.code)
  );
}

function normalizeSourceResources(selection) {
  const source = selection?.sourceBasis;
  if (!isRecord(source) || source.status !== "known" || !Array.isArray(source.resources)) {
    return null;
  }
  const resources = new Map();
  for (const row of source.resources) {
    if (!isRecord(row) || typeof row.name !== "string" || resources.has(row.name) ||
        !RESOURCE_STATUS_CODES.has(row.status) ||
        !SOURCE_STATUS_CODES.has(row.collectionStatus) ||
        !SOURCE_STATUS_CODES.has(row.processingStatus) ||
        (!SOURCE_STATUS_CODES.has(row.actorIdentityStatus) && row.actorIdentityStatus !== "not_applicable")) {
      return null;
    }
    resources.set(row.name, {
      status: row.status,
      collectionStatus: row.collectionStatus,
      processingStatus: row.processingStatus,
      actorIdentityStatus: row.actorIdentityStatus
    });
  }
  return resources;
}

function resourceLimitations(sourceResources, resourceNames, requireActorIdentity, sourceSchemaVersion) {
  if (!sourceResources) return ["source_basis_unknown"];
  const completeCollectionStatus = sourceSchemaVersion === 1 ? "success" : "complete";
  const limitations = [];
  for (const name of resourceNames) {
    const resource = sourceResources.get(name);
    if (!resource) {
      limitations.push("source_basis_unknown");
      continue;
    }
    if (resource.status === "unavailable" || resource.collectionStatus === "unavailable") {
      limitations.push("resource_unavailable");
      continue;
    }
    if (resource.status !== "full" || resource.collectionStatus !== completeCollectionStatus ||
        resource.processingStatus !== "success" ||
        (requireActorIdentity && resource.actorIdentityStatus !== "complete")) {
      limitations.push("resource_incomplete");
    }
  }
  return [...new Set(limitations)];
}

function metricEvidence(month, period, field, sourceResources, resourceNames, requireActorIdentity,
  coveragePeriods, sourceSchemaVersion) {
  const evidence = {
    period,
    coverageStatus: month?.coverageStatus ?? "unknown",
    windowStatus: month?.windowStatus ?? "unknown",
    metricsRowPresent: month?.metricsRowPresent === true,
    resources: sourceResources
      ? resourceNames.map(name => ({ name, ...(sourceResources.get(name) ?? {
        status: "unknown",
        collectionStatus: "unknown",
        processingStatus: "unknown",
        actorIdentityStatus: "unknown"
      }) }))
      : []
  };
  const codes = [];
  if (!month) {
    codes.push("coverage_period_missing", "calendar_month_gap");
    return { evidence, codes, value: null, complete: false };
  }
  if (!coveragePeriods.has(period)) {
    codes.push("coverage_period_missing");
    if (monthByConsecutivenessGap(period, coveragePeriods)) codes.push("calendar_month_gap");
  } else if (month.reasons?.includes("coverage_period_missing") || month.coverageStatus === "unavailable") {
    codes.push("coverage_period_missing");
  }
  if (month.coverageStatus !== "full" || month.windowStatus !== "full" || month.status !== "complete") {
    codes.push("month_coverage_incomplete");
  }
  const hasRow = month.metricsRowPresent === true && isRecord(month.metrics);
  if (!hasRow) {
    codes.push("metrics_row_missing");
  }
  const value = hasRow ? month.metrics[field] : undefined;
  if (hasRow) {
    if (value === null || value === undefined) {
      codes.push("metric_value_null");
    } else if (typeof value !== "number" || !Number.isFinite(value) || !Number.isInteger(value) || value < 0) {
      codes.push("metric_value_invalid");
    }
  }
  codes.push(...resourceLimitations(sourceResources, resourceNames, requireActorIdentity, sourceSchemaVersion));
  evidence.value = typeof value === "number" && Number.isFinite(value) ? value : null;
  return {
    evidence,
    codes: [...new Set(codes)],
    value,
    complete: codes.length === 0
  };
}

function monthByConsecutivenessGap(period, coveragePeriods) {
  const target = monthNumber(period);
  if (target === null) return false;
  const months = [...coveragePeriods].map(monthNumber).filter(value => value !== null);
  return months.some(value => value < target) && months.some(value => value > target);
}

function modelCodeFromReason(reason) {
  switch (reason) {
    case "model_result_unavailable":
    case "model_period_missing":
    case "model_score_unavailable":
      return "model_result_unavailable";
    case "model_parameters_unknown":
      return "model_parameters_unknown";
    case "model_explanation_period_missing":
    case "embedded_model_explanation_unknown":
      return "model_explanation_unavailable";
    case "source_basis_unknown":
    case "source_basis_mismatch":
      return "source_basis_unknown";
    case "month_coverage_incomplete":
      return "month_coverage_incomplete";
    case "component_set_unknown":
      return "component_set_unknown";
    case "component_set_mismatch":
      return "component_set_mismatch";
    case "model_parameters_mismatch":
      return "model_parameters_unknown";
    default:
      return "model_explanation_unavailable";
  }
}

function stableEffectiveWeights(item) {
  if (!Array.isArray(item?.components) || !Array.isArray(item?.availableComponentKeys)) return null;
  const weights = item.components
    .filter(component => component?.available === true)
    .map(component => {
      if (typeof component.key !== "string" || !Number.isFinite(component.effectiveWeight) ||
          component.effectiveWeight < 0 || !Number.isFinite(component.contribution)) {
        return null;
      }
      return { key: component.key, effectiveWeight: component.effectiveWeight };
    });
  if (weights.some(value => value === null)) return null;
  weights.sort((left, right) => left.key.localeCompare(right.key));
  return weights;
}

function sameWeights(left, right) {
  return Array.isArray(left) && Array.isArray(right) && left.length === right.length &&
    left.every((item, index) => item.key === right[index].key &&
      Math.abs(item.effectiveWeight - right[index].effectiveWeight) <= 0.000002);
}

function copyParameters(value) {
  if (!isRecord(value)) return null;
  const fields = [
    "name", "score_range", "component_weights", "activity_caps", "active_contributor_cap",
    "duration_cap_days", "level_thresholds", "trend_threshold"
  ];
  if (fields.some(field => !Object.hasOwn(value, field))) return null;
  return Object.fromEntries(fields.map(field => [field, structuredClone(value[field])]));
}

function copySourceBasis(value) {
  if (!isRecord(value) || ![1, 2].includes(value.schemaVersion) ||
      !["known", "unknown"].includes(value.status) || !Array.isArray(value.resources)) {
    return { status: "unknown", schemaVersion: null, platform: null, instanceUrl: null, identityBasis: "unknown", resources: [] };
  }
  return {
    status: value.status,
    schemaVersion: value.schemaVersion,
    platform: typeof value.platform === "string" ? value.platform : null,
    instanceUrl: typeof value.instanceUrl === "string" ? value.instanceUrl : null,
    identityBasis: typeof value.identityBasis === "string" ? value.identityBasis : "unknown",
    resources: value.resources.map(resource => ({
      name: resource.name,
      status: resource.status,
      collectionStatus: resource.collectionStatus,
      processingStatus: resource.processingStatus,
      actorIdentityStatus: resource.actorIdentityStatus,
      timeField: resource.timeField ?? null
    }))
  };
}

function evaluateScoreRule(modelKey, expectedModelId, model, periodList, monthByPeriod, selection,
  coveragePeriods, limitations) {
  const subject = expectedModelId;
  const config = model?.configurations?.length === 1 ? model.configurations[0] : null;
  if (!model || !config || config.modelId !== expectedModelId) {
    addLimitation(limitations, MODEL_RULE_ID, subject, null, "model_result_unavailable");
    return { fact: null, complete: false };
  }
  if (!config.parameters || !copyParameters(config.parameters)) {
    addLimitation(limitations, MODEL_RULE_ID, subject, null, "model_parameters_unknown");
    return { fact: null, complete: false };
  }
  if (!model.definitionComparable) {
    const codes = model.reasons?.length
      ? [...new Set(model.reasons.map(modelCodeFromReason))]
      : ["model_explanation_unavailable"];
    codes.forEach(code => addLimitation(limitations, MODEL_RULE_ID, subject, null, code));
    return { fact: null, complete: false };
  }

  const modelPeriods = new Map((Array.isArray(model.periods) ? model.periods : [])
    .map(item => [item?.period, item]));
  const values = [];
  const evidenceMonths = [];
  let complete = true;
  let expectedAvailableKeys = null;
  let expectedWeights = null;
  for (const period of periodList) {
    const cell = monthByPeriod.get(period);
    const month = modelPeriods.get(period);
    const codes = [];
    if (!coveragePeriods.has(period)) {
      codes.push("coverage_period_missing");
      if (monthByConsecutivenessGap(period, coveragePeriods)) codes.push("calendar_month_gap");
    }
    if (!cell) codes.push("coverage_period_missing");
    else if (cell.status !== "complete" || cell.coverageStatus !== "full" || cell.windowStatus !== "full") {
      codes.push("month_coverage_incomplete");
    }
    if (!month) {
      codes.push("model_result_unavailable");
    } else {
      codes.push(...(month.reasons ?? []).map(modelCodeFromReason));
      const item = month.items?.length === 1 ? month.items[0] : null;
      if (month.comparable !== true && !(month.reasons?.length)) {
        codes.push("model_explanation_unavailable");
      }
      if (!item || item.runKey !== selection.key || item.available !== true ||
          !Number.isFinite(item.score) || item.score < 0 || item.score > 100) {
        codes.push("model_result_unavailable");
      } else if (item.componentSetKnown !== true) {
        codes.push("component_set_unknown");
      } else if (!Array.isArray(item.availableComponentKeys)) {
        codes.push("component_set_unknown");
      } else {
        const keys = [...item.availableComponentKeys].sort();
        const weights = stableEffectiveWeights(item);
        if (keys.length === 0 || !weights || keys.length !== weights.length ||
            keys.join("\0") !== weights.map(row => row.key).join("\0")) {
          codes.push("component_set_unknown");
        } else if (expectedAvailableKeys && keys.join("\0") !== expectedAvailableKeys.join("\0")) {
          codes.push("component_set_mismatch");
        } else if (expectedWeights && !sameWeights(expectedWeights, weights)) {
          codes.push("component_set_mismatch");
        } else {
          expectedAvailableKeys ??= keys;
          expectedWeights ??= weights;
          values.push(item.score);
          evidenceMonths.push({
            period,
            score: item.score,
            availableComponentKeys: keys,
            effectiveWeights: weights,
            components: item.components.map(component => ({
              key: component.key,
              score: component.score,
              available: component.available,
              effectiveWeight: component.effectiveWeight,
              contribution: component.contribution
            }))
          });
        }
      }
    }
    if (codes.length) {
      complete = false;
      [...new Set(codes)].forEach(code => addLimitation(limitations, MODEL_RULE_ID, subject, period, code));
    }
  }

  if (!complete || values.length !== 3) return { fact: null, complete: false };
  const direction = comparePattern(values);
  if (!direction) {
    addLimitation(limitations, MODEL_RULE_ID, subject, null, "no_qualifying_pattern");
    return { fact: null, complete: true };
  }
  const limitationCodes = ["gitee", "gitlab"].includes(selection.repositoryIdentity?.platform)
    ? ["migration_model_not_platform_calibrated"]
    : [];
  limitationCodes.forEach(code => addLimitation(limitations, MODEL_RULE_ID, subject, null, code));
  return {
    complete: true,
    fact: {
      ruleId: MODEL_RULE_ID,
      subject: { modelId: subject },
      direction,
      periods: [...periodList],
      values,
      unit: "score_points",
      evidence: {
        modelId: subject,
        parameters: copyParameters(config.parameters),
        sourceBasis: copySourceBasis(config.sourceBasis),
        configurationSource: "embedded",
        months: evidenceMonths
      },
      limitationCodes
    }
  };
}

function repositoryIdentityOf(selection) {
  const identity = selection?.repositoryIdentity;
  if (!identity) return null;
  if (!isRecord(identity) || IDENTITY_FIELDS.some(field => typeof identity[field] !== "string")) return null;
  return Object.fromEntries(IDENTITY_FIELDS.map(field => [field, identity[field]]));
}

function finalizeOutput(output) {
  output.facts.sort((left, right) => {
    const leftIndex = left.ruleId === METRIC_RULES[0].ruleId ? 0
      : left.ruleId === METRIC_RULES[1].ruleId ? 1
        : left.subject.modelId === "baseline-v1" ? 2 : 3;
    const rightIndex = right.ruleId === METRIC_RULES[0].ruleId ? 0
      : right.ruleId === METRIC_RULES[1].ruleId ? 1
        : right.subject.modelId === "baseline-v1" ? 2 : 3;
    return leftIndex - rightIndex;
  });
  output.limitations = addUniqueLimitations(output.limitations);
  output.status = output.facts.length
    ? "facts_available"
    : output.hasCompleteRule ? "no_fact" : "insufficient_evidence";
  delete output.hasCompleteRule;
  return deepFreeze(output);
}

export function buildInsightSummary(validatedSnapshot) {
  const evidence = buildRunEvidenceSnapshot(validatedSnapshot);
  const selection = evidence.selection;
  const explicitStart = typeof validatedSnapshot.startPeriod === "string"
    ? validatedSnapshot.startPeriod : "";
  const explicitEnd = typeof validatedSnapshot.endPeriod === "string"
    ? validatedSnapshot.endPeriod : "";
  const coveragePeriods = new Set(Array.isArray(validatedSnapshot.coverage?.periods)
    ? validatedSnapshot.coverage.periods.map(item => item.period)
    : []);
  const latestPeriod = explicitEnd || [...coveragePeriods]
    .filter(period => MONTH_PATTERN.test(period))
    .sort()
    .at(-1) || "";
  const periods = lastThreePeriods(latestPeriod);
  const window = periods ? {
    startPeriod: periods[0],
    endPeriod: periods[2],
    calendar: "UTC"
  } : { startPeriod: null, endPeriod: null, calendar: "UTC" };
  const limitations = [];
  const facts = [];
  let hasCompleteRule = false;
  const monthByPeriod = new Map(evidence.months.map(month => [month.period, month]));
  const sourceResources = normalizeSourceResources(selection);
  const selectedStart = explicitStart || selection.periodRange?.start || "";
  const rangeTooShort = !periods || (selectedStart && periods[0] < selectedStart);

  for (const rule of METRIC_RULES) {
    const subject = rule.field;
    if (rangeTooShort) {
      addLimitation(limitations, rule.ruleId, subject, null, "window_too_short");
      continue;
    }
    let complete = true;
    const values = [];
    const evidenceMonths = [];
    for (const period of periods) {
      const month = monthByPeriod.get(period);
      const result = metricEvidence(
        month, period, rule.field, sourceResources, rule.resources,
        rule.requireActorIdentity === true, coveragePeriods, selection.sourceBasis?.schemaVersion
      );
      if (result.codes.length) {
        complete = false;
        result.codes.forEach(code => addLimitation(limitations, rule.ruleId, subject, period, code));
      } else {
        values.push(result.value);
      }
      evidenceMonths.push(result.evidence);
    }
    if (!complete || values.length !== 3) continue;
    hasCompleteRule = true;
    const direction = comparePattern(values);
    if (!direction) {
      addLimitation(limitations, rule.ruleId, subject, null, "no_qualifying_pattern");
      continue;
    }
    facts.push({
      ruleId: rule.ruleId,
      subject: { metric: rule.field },
      direction,
      periods: [...periods],
      values,
      unit: "count",
      evidence: { months: evidenceMonths },
      limitationCodes: []
    });
  }

  if (periods && !rangeTooShort) {
    for (const modelRule of MODEL_RULES) {
      const result = evaluateScoreRule(
        modelRule.key,
        modelRule.modelId,
        evidence.models?.[modelRule.key],
        periods,
        monthByPeriod,
        selection,
        coveragePeriods,
        limitations
      );
      hasCompleteRule ||= result.complete;
      if (result.fact) facts.push(result.fact);
    }
  } else {
    for (const modelRule of MODEL_RULES) {
      addLimitation(limitations, MODEL_RULE_ID, modelRule.modelId, null, "window_too_short");
    }
  }

  return finalizeOutput({
    schemaVersion: 1,
    ruleVersion: RULE_VERSION,
    repositoryIdentity: repositoryIdentityOf(selection),
    repo: selection.repo,
    runId: selection.runId,
    window,
    status: "insufficient_evidence",
    facts,
    limitations,
    hasCompleteRule
  });
}
