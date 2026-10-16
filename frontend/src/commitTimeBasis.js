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
  if (!hasTimeField) return result("known", "authored_with_committer_fallback");
  if (typeof timeField !== "string" || !timeField.trim()) return result("unknown");
  if (OLD_COMMIT_TIME_FIELDS.has(timeField)) {
    return result("known", "authored_with_committer_fallback");
  }
  if (!nativeField) return result("unknown");
  if (schemaVersion === 2 && platform === "gitlab" &&
      ["committed_date", "committed_at"].includes(timeField)) {
    return result("known", "committed_at");
  }
  if (schemaVersion === 2 && platform === "gitee" &&
      ["commit.committer.date", "committed_at"].includes(timeField)) {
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

function resolveDeclaredCommitTimeBasis({
  schemaVersion, platform, timeField, hasTimeField, nativeField = true, marker, hasMarker
}) {
  const fieldBasis = resolveCommitTimeBasis({ schemaVersion, platform, timeField, hasTimeField, nativeField });
  if (!hasMarker) return fieldBasis;
  if (!['committed_at', 'authored_with_committer_fallback'].includes(marker)) {
    return result("unknown");
  }
  const markerBasis = marker === "committed_at" ? "committed_at" : "authored_with_committer_fallback";
  if (fieldBasis.status !== "known") return fieldBasis;
  if (fieldBasis.basis !== markerBasis) return result("mismatch");
  return fieldBasis;
}

function sourceCommitTimeFieldDeclarations(document, sourceName, normalized, destination) {
  const source = sourceFrom(document);
  if (source == null) return;
  if (!isRecord(source)) {
    destination.push({ source: sourceName, ...result("unknown") });
    return;
  }
  commitTimeFieldDeclarations({ ...normalized, ...source }, sourceName, destination);
}

function commitTimeFieldDeclarations(value, sourceName, destination, {
  checkMarker = true,
  missingFieldIsLegacy = true
} = {}) {
  const resources = resourcesFrom(value);
  const commits = resources?.commits;
  const hasMarker = checkMarker && Object.hasOwn(value, "commit_time_basis");
  if (!isRecord(commits)) {
    if (hasMarker) destination.push({ source: sourceName, ...result("mismatch") });
    else if (checkMarker && Object.hasOwn(value, "resources")) {
      destination.push({ source: sourceName, ...result("unknown") });
    }
    return;
  }
  const fields = [];
  if (isRecord(commits.collection) && Object.hasOwn(commits.collection, "time_field")) {
    fields.push({ timeField: commits.collection.time_field, nativeField: true });
  }
  // Older artifacts placed time_field beside collection; retain legacy aliases but never infer new basis there.
  if (Object.hasOwn(commits, "time_field")) {
    fields.push({ timeField: commits.time_field, nativeField: false });
  }
  if (!fields.length && !missingFieldIsLegacy) return;
  if (!fields.length) fields.push({ timeField: undefined, nativeField: true });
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
        hasMarker
      })
    });
  }
}

export function commitTimeBasisEvidence(snapshot = {}) {
  const schemaVersion = snapshot.schemaVersion ?? 1;
  const platform = snapshot.platform ?? snapshot.repositoryIdentity?.platform ?? snapshot.identity?.platform ?? "github";
  const normalized = { schemaVersion, platform };
  const declarations = [];
  sourceCommitTimeFieldDeclarations(snapshot.summary, "summary", normalized, declarations);
  for (const [key, sourceName] of [["health", "health"], ["calibratedHealth", "calibrated_health"]]) {
    sourceCommitTimeFieldDeclarations(snapshot[key], sourceName, normalized, declarations);
  }
  if (isRecord(snapshot.coverage)) {
    commitTimeFieldDeclarations({ ...normalized, ...snapshot.coverage }, "coverage", declarations, {
      checkMarker: false,
      missingFieldIsLegacy: false
    });
  }
  return declarations;
}

export function resolveCommitTimeBasisFromEvidence({
  schemaVersion,
  platform = "github",
  evidence = []
} = {}) {
  if (!Array.isArray(evidence)) return result("unknown");
  if (!evidence.length) return resolveCommitTimeBasis({ schemaVersion, platform, hasTimeField: false });
  if (evidence.some(item => !isRecord(item) || !["summary", "health", "calibrated_health", "coverage"].includes(item.source))) {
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
