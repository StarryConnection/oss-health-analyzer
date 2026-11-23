const OLD_COMMIT_TIME_FIELDS = new Set([
  "commit.author.date|authored_date|commit.committer.date|committed_date",
  "author_time",
  "authored_date",
  "commit.author.date"
]);

const LABELS = Object.freeze({
  committed_at: "提交时间（按提交者提交时间归月）",
  authored_with_committer_fallback: "作者时间优先，缺失时回退提交时间（旧口径）",
  unknown: "未知（无法确认 Commit 时间字段）",
  mismatch: "口径不一致（来源成果声明相互矛盾）"
});

const DECLARATION_SOURCES = new Set([
  "summary", "health", "calibrated_health", "candidate_health",
  "health_explanation", "calibrated_explanation", "candidate_explanation", "coverage"
]);

function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function result(status, basis = null) {
  const key = status === "known" ? basis : status;
  return { status, basis, label: LABELS[key] ?? LABELS.unknown };
}

export function commitTimeBasisLabel(value) {
  if (!isRecord(value)) return LABELS.unknown;
  return value.status === "known" && LABELS[value.basis]
    ? LABELS[value.basis]
    : LABELS[value.status] ?? LABELS.unknown;
}

export function resolveCommitTimeBasis({
  schemaVersion,
  platform = "github",
  timeField,
  hasTimeField = timeField !== undefined,
  nativeField = true
} = {}) {
  if (![1, 2].includes(schemaVersion)) return result("unknown");
  if (!hasTimeField) {
    return schemaVersion === 1
      ? result("known", "authored_with_committer_fallback")
      : result("unknown");
  }
  if (typeof timeField !== "string" || !timeField.trim()) return result("unknown");
  if (OLD_COMMIT_TIME_FIELDS.has(timeField)) {
    return result("known", "authored_with_committer_fallback");
  }
  if (!nativeField) return result("unknown");
  if (schemaVersion === 1 && platform === "github" && timeField === "commit.committer.date") {
    return result("known", "committed_at");
  }
  if (schemaVersion === 2 && platform === "gitlab" && timeField === "committed_date") {
    return result("known", "committed_at");
  }
  if (schemaVersion === 2 && platform === "gitee" && timeField === "commit.committer.date") {
    return result("known", "committed_at");
  }
  return result("unknown");
}

function resourcesFrom(value) {
  if (!isRecord(value)) return null;
  if (isRecord(value.resources)) return value.resources;
  if (Array.isArray(value.resources)) {
    const commits = value.resources.find(item => item?.resource === "commits" || item?.name === "commits");
    return commits ? { commits } : null;
  }
  return null;
}

function sourceFrom(document) {
  if (!isRecord(document)) return null;
  return document.source ?? document.source_metadata ?? null;
}

function isGithubPageCommittedSource(source, normalized) {
  const provenance = source?.resource_provenance;
  const commits = provenance?.resources?.commits;
  return normalized.schemaVersion === 2 && normalized.platform === "github" &&
    provenance?.schema_version === 2 && commits?.source === "page_resumed" &&
    commits?.request?.commit_time_basis === "committed_at" &&
    source?.commit_time_basis === "committed_at" &&
    resourcesFrom(source)?.commits?.collection?.time_field === "commit.committer.date";
}

function resolveDeclaredCommitTimeBasis({
  schemaVersion, platform, timeField, hasTimeField, nativeField = true, marker, hasMarker,
  requireMarkerForCommitted = true, githubPageCommitted = false
}) {
  const fieldBasis = githubPageCommitted && nativeField && timeField === "commit.committer.date"
    ? result("known", "committed_at")
    : resolveCommitTimeBasis({ schemaVersion, platform, timeField, hasTimeField, nativeField });
  if (!hasMarker) {
    if (requireMarkerForCommitted &&
        fieldBasis.status === "known" && fieldBasis.basis === "committed_at") {
      return result("unknown");
    }
    return fieldBasis;
  }
  if (!["committed_at", "authored_with_committer_fallback"].includes(marker)) {
    return result("unknown");
  }
  if (schemaVersion === 1 && !hasTimeField) return result("unknown");
  const markerBasis = marker === "committed_at" ? "committed_at" : "authored_with_committer_fallback";
  if (fieldBasis.status !== "known") return fieldBasis;
  if (fieldBasis.basis !== markerBasis) return result(schemaVersion === 1 ? "unknown" : "mismatch");
  return fieldBasis;
}

function sourceCommitTimeFieldDeclarations(document, sourceName, normalized, destination) {
  if (document == null) {
    if (sourceName === "summary") destination.push({ source: sourceName, ...result("unknown") });
    return;
  }
  const source = sourceFrom(document);
  if (source == null) {
    if (normalized.schemaVersion === 2) {
      destination.push({ source: sourceName, ...result("unknown") });
    }
    return;
  }
  if (!isRecord(source)) {
    destination.push({ source: sourceName, ...result("unknown") });
    return;
  }
  const sourceCommits = resourcesFrom(source)?.commits;
  const pageRequest = source.resource_provenance?.resources?.commits?.request;
  const legacyV2SourceWithoutTimeField = normalized.schemaVersion === 2 &&
    !Object.hasOwn(source, "commit_time_basis") && isRecord(sourceCommits) &&
    isRecord(sourceCommits.collection) && !Object.hasOwn(sourceCommits.collection, "time_field") &&
    !Object.hasOwn(sourceCommits, "time_field") &&
    !(normalized.platform === "github" && isRecord(pageRequest) && Object.hasOwn(pageRequest, "commit_time_basis"));
  commitTimeFieldDeclarations({ ...source, ...normalized }, sourceName, destination, {
    legacyV2SourceWithoutTimeField,
    githubPageCommitted: isGithubPageCommittedSource(source, normalized)
  });
}

function commitTimeFieldDeclarations(value, sourceName, destination, {
  checkMarker = true,
  missingFieldIsLegacy = true,
  legacyV2SourceWithoutTimeField = false,
  githubPageCommitted = false
} = {}) {
  const resources = resourcesFrom(value);
  const commits = resources?.commits;
  const hasMarker = checkMarker && Object.hasOwn(value, "commit_time_basis");
  if (!isRecord(commits)) {
    if (checkMarker && (hasMarker || Object.hasOwn(value, "resources") || value.schemaVersion === 2)) {
      destination.push({ source: sourceName, ...result("unknown") });
    } else if (checkMarker && missingFieldIsLegacy && value.schemaVersion === 1) {
      destination.push({
        source: sourceName,
        ...resolveDeclaredCommitTimeBasis({
          schemaVersion: value.schemaVersion,
          platform: value.platform,
          hasTimeField: false,
          marker: value.commit_time_basis,
          hasMarker
        })
      });
    }
    return;
  }
  const fields = [];
  if (isRecord(commits.collection) && Object.hasOwn(commits.collection, "time_field")) {
    fields.push({ timeField: commits.collection.time_field, nativeField: true });
  }
  // Old artifacts sometimes placed the alias beside collection; never infer a new basis there.
  if (Object.hasOwn(commits, "time_field")) {
    fields.push({ timeField: commits.time_field, nativeField: false });
  }
  if (!fields.length) {
    if (!checkMarker) return;
    if (legacyV2SourceWithoutTimeField && !hasMarker) {
      destination.push({
        source: sourceName,
        ...result("known", "authored_with_committer_fallback")
      });
      return;
    }
    if (missingFieldIsLegacy && value.schemaVersion === 1) {
      fields.push({ timeField: undefined, nativeField: true });
    } else {
      destination.push({ source: sourceName, ...result("unknown") });
      return;
    }
  }
  for (const { timeField, nativeField } of fields) {
    destination.push({
      source: sourceName,
      ...resolveDeclaredCommitTimeBasis({
        schemaVersion: value.schemaVersion,
        platform: value.platform,
        timeField,
        hasTimeField: timeField !== undefined,
        nativeField,
        marker: value.commit_time_basis,
        hasMarker,
        requireMarkerForCommitted: checkMarker,
        githubPageCommitted
      })
    });
  }
}

function explanationMarkerDeclaration(document, sourceName, destination) {
  if (!isRecord(document) || !Object.hasOwn(document, "commit_time_basis")) return;
  const marker = document.commit_time_basis;
  if (marker === "committed_at") {
    destination.push({ source: sourceName, ...result("known", "committed_at") });
  } else if (marker === "authored_with_committer_fallback") {
    destination.push({ source: sourceName, ...result("known", "authored_with_committer_fallback") });
  } else {
    destination.push({ source: sourceName, ...result("unknown") });
  }
}

export function commitTimeBasisEvidence(snapshot = {}) {
  const schemaVersion = snapshot.schemaVersion ?? 1;
  const platform = snapshot.platform ?? snapshot.repositoryIdentity?.platform ?? snapshot.identity?.platform ?? "github";
  const normalized = { schemaVersion, platform };
  const declarations = [];
  sourceCommitTimeFieldDeclarations(snapshot.summary, "summary", normalized, declarations);
  for (const [key, sourceName] of [
    ["health", "health"],
    ["calibratedHealth", "calibrated_health"],
    ["candidateHealth", "candidate_health"]
  ]) {
    sourceCommitTimeFieldDeclarations(snapshot[key], sourceName, normalized, declarations);
  }
  explanationMarkerDeclaration(snapshot.healthExplanation, "health_explanation", declarations);
  explanationMarkerDeclaration(snapshot.calibratedExplanation, "calibrated_explanation", declarations);
  explanationMarkerDeclaration(snapshot.candidateExplanation, "candidate_explanation", declarations);
  if (isRecord(snapshot.coverage)) {
    commitTimeFieldDeclarations({ ...snapshot.coverage, ...normalized }, "coverage", declarations, {
      checkMarker: false,
      missingFieldIsLegacy: false,
      githubPageCommitted: isGithubPageCommittedSource(sourceFrom(snapshot.summary), normalized)
    });
  }
  return declarations;
}

function projectCommits(value) {
  if (!isRecord(value)) return value;
  const projected = {};
  if (Object.hasOwn(value, "collection")) {
    const collection = value.collection;
    if (isRecord(collection)) {
      projected.collection = Object.hasOwn(collection, "time_field")
        ? { time_field: collection.time_field }
        : {};
    } else {
      projected.collection = collection;
    }
  }
  if (Object.hasOwn(value, "time_field")) projected.time_field = value.time_field;
  return projected;
}

function projectResources(resources) {
  if (isRecord(resources)) {
    return Object.hasOwn(resources, "commits")
      ? { commits: projectCommits(resources.commits) }
      : {};
  }
  if (Array.isArray(resources)) {
    const commits = resources.find(item => item?.resource === "commits" || item?.name === "commits");
    if (!commits) return [];
    return [{
      ...(Object.hasOwn(commits, "resource") ? { resource: commits.resource } : {}),
      ...(Object.hasOwn(commits, "name") ? { name: commits.name } : {}),
      ...projectCommits(commits)
    }];
  }
  return resources;
}

function projectSourceDeclaration(document) {
  if (document == null) return null;
  if (!isRecord(document)) return document;
  const sourceKey = document.source != null ? "source"
    : document.source_metadata != null ? "source_metadata" : null;
  if (!sourceKey) return {};
  const source = document[sourceKey];
  if (!isRecord(source)) return { [sourceKey]: source };
  const projected = {};
  if (Object.hasOwn(source, "commit_time_basis")) {
    projected.commit_time_basis = source.commit_time_basis;
  }
  if (Object.hasOwn(source, "resources")) {
    projected.resources = projectResources(source.resources);
  }
  const pageRequest = source.resource_provenance?.resources?.commits?.request;
  if (source.resource_provenance?.schema_version === 2 ||
      (isRecord(pageRequest) && Object.hasOwn(pageRequest, "commit_time_basis"))) {
    const provenance = source.resource_provenance;
    const commits = provenance?.resources?.commits;
    projected.resource_provenance = {
      schema_version: provenance?.schema_version,
      resources: { commits: {
        source: commits?.source,
        request: isRecord(pageRequest) && Object.hasOwn(pageRequest, "commit_time_basis")
          ? { commit_time_basis: pageRequest.commit_time_basis } : {}
      } }
    };
  }
  return { [sourceKey]: projected };
}

function projectExplanationMarker(document) {
  if (document == null) return null;
  if (!isRecord(document)) return document;
  return Object.hasOwn(document, "commit_time_basis")
    ? { commit_time_basis: document.commit_time_basis }
    : {};
}

function projectCoverageDeclaration(coverage) {
  if (coverage == null) return null;
  if (!isRecord(coverage)) return coverage;
  return Object.hasOwn(coverage, "resources")
    ? { resources: projectResources(coverage.resources) }
    : {};
}

/** Keep only original Commit marker/native fields needed to re-derive an exported basis. */
export function commitTimeBasisSourceEvidence(snapshot = {}) {
  return {
    summary: projectSourceDeclaration(snapshot.summary),
    health: projectSourceDeclaration(snapshot.health),
    calibratedHealth: projectSourceDeclaration(snapshot.calibratedHealth),
    healthExplanation: projectExplanationMarker(snapshot.healthExplanation),
    calibratedExplanation: projectExplanationMarker(snapshot.calibratedExplanation),
    coverage: projectCoverageDeclaration(snapshot.coverage),
    ...(snapshot.candidateHealth != null
      ? { candidateHealth: projectSourceDeclaration(snapshot.candidateHealth) }
      : {}),
    ...(snapshot.candidateExplanation != null
      ? { candidateExplanation: projectExplanationMarker(snapshot.candidateExplanation) }
      : {})
  };
}

export function resolveCommitTimeBasisFromEvidence({
  schemaVersion,
  platform = "github",
  evidence = []
} = {}) {
  if (!Array.isArray(evidence)) return result("unknown");
  if (!evidence.length) return resolveCommitTimeBasis({ schemaVersion, platform, hasTimeField: false });
  if (evidence.some(item => !isRecord(item) || !DECLARATION_SOURCES.has(item.source))) {
    return result("unknown");
  }
  if (evidence.some(item => item.status === "mismatch")) return result("mismatch");
  if (evidence.some(item => item.status !== "known" ||
      !["committed_at", "authored_with_committer_fallback"].includes(item.basis))) {
    return result("unknown");
  }
  const bases = new Set(evidence.map(item => item.basis));
  if (bases.size > 1) return result("mismatch");
  return result("known", evidence[0].basis);
}

export function resolveSnapshotCommitTimeBasis(snapshot = {}) {
  const platform = snapshot.platform ?? snapshot.repositoryIdentity?.platform ?? snapshot.identity?.platform ?? "github";
  const evidence = commitTimeBasisEvidence(snapshot);
  return resolveCommitTimeBasisFromEvidence({
    schemaVersion: snapshot.schemaVersion ?? 1,
    platform,
    evidence
  });
}
