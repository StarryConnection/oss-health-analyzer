import assert from "node:assert/strict";
import test from "node:test";

import {
  commitTimeBasisEvidence,
  commitTimeBasisLabel,
  commitTimeBasisSourceEvidence,
  resolveCommitTimeBasis,
  resolveSnapshotCommitTimeBasis
} from "../src/commitTimeBasis.js";

const OLD_FIELDS = [
  "commit.author.date|authored_date|commit.committer.date|committed_date",
  "author_time",
  "authored_date",
  "commit.author.date"
];

function committedSnapshot(platform = "gitlab") {
  const field = platform === "gitlab" ? "committed_date" : "commit.committer.date";
  const source = {
    commit_time_basis: "committed_at",
    resources: { commits: { collection: { time_field: field } } }
  };
  return {
    schemaVersion: 2,
    repositoryIdentity: { platform },
    summary: { source: structuredClone(source) },
    health: { source: structuredClone(source) },
    healthExplanation: { commit_time_basis: "committed_at" },
    coverage: { resources: { commits: { collection: { time_field: field } } } }
  };
}

test("legacy defaults and known author-first aliases retain the old fallback basis", () => {
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 1, hasTimeField: false }).basis,
    "authored_with_committer_fallback");
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, hasTimeField: false }).status, "unknown");
  for (const schemaVersion of [1, 2]) {
    for (const timeField of OLD_FIELDS) {
      assert.equal(resolveCommitTimeBasis({ schemaVersion, platform: "gitlab", timeField }).basis,
        "authored_with_committer_fallback");
    }
  }
  const oldV2 = {
    schemaVersion: 2,
    repositoryIdentity: { platform: "gitlab" },
    summary: { source: { schema_version: 2, resources: { commits: { collection: {} } } } }
  };
  assert.equal(resolveSnapshotCommitTimeBasis(oldV2).basis, "authored_with_committer_fallback");
  const oldV2ArrayResources = {
    schemaVersion: 2,
    summary: { source: { resources: [{ resource: "commits", collection: {} }] } }
  };
  assert.equal(resolveSnapshotCommitTimeBasis(oldV2ArrayResources).basis,
    "authored_with_committer_fallback");
  assert.equal(resolveSnapshotCommitTimeBasis({ schemaVersion: 1, summary: null }).status, "unknown");
  assert.equal(resolveSnapshotCommitTimeBasis({ schemaVersion: 1, summary: {} }).basis,
    "authored_with_committer_fallback");
  assert.equal(resolveSnapshotCommitTimeBasis({ schemaVersion: 2, summary: null }).status, "unknown");
});

test("only native platform-specific committed fields are accepted; committed_at is not a field alias", () => {
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform: "gitlab", timeField: "committed_date" }).basis,
    "committed_at");
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform: "gitee", timeField: "commit.committer.date" }).basis,
    "committed_at");
  for (const platform of ["gitlab", "gitee"]) {
    assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform, timeField: "committed_at" }).status,
      "unknown");
  }
  assert.equal(commitTimeBasisLabel({ status: "known", basis: "committed_at" }),
    "提交时间（按提交者提交时间归月）");
});

test("GitHub v1 requires matching marker and native committer field, including candidate and coverage evidence", () => {
  const snapshot = committedSnapshot("github");
  snapshot.schemaVersion = 1;
  snapshot.candidateHealth = structuredClone(snapshot.health);
  snapshot.candidateExplanation = structuredClone(snapshot.healthExplanation);
  assert.equal(resolveSnapshotCommitTimeBasis(snapshot).basis, "committed_at");
  const frozen = commitTimeBasisSourceEvidence(snapshot);
  assert.equal(resolveSnapshotCommitTimeBasis({ ...frozen, schemaVersion: 1, platform: "github" }).basis, "committed_at");
  for (const mutate of [
    s => delete s.summary.source.commit_time_basis,
    s => delete s.summary.source.resources.commits.collection.time_field,
    s => { s.summary.source.resources.commits.collection.time_field = "authored_date"; },
    s => { s.summary.source.commit_time_basis = "authored_with_committer_fallback"; },
    s => { s.candidateHealth.source.resources.commits.collection.time_field = "future"; }
  ]) {
    const changed = structuredClone(snapshot);
    mutate(changed);
    assert.equal(resolveSnapshotCommitTimeBasis(changed).status, "unknown");
  }
  const legacy = { schemaVersion: 1, summary: { source: { resources: { commits: { collection: {} } } } } };
  assert.equal(resolveSnapshotCommitTimeBasis(legacy).basis, "authored_with_committer_fallback");
  const contradictoryCoverage = structuredClone(snapshot);
  contradictoryCoverage.coverage.resources.commits.collection.time_field = "authored_date";
  assert.equal(resolveSnapshotCommitTimeBasis(contradictoryCoverage).status, "mismatch");
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform: "github", timeField: "commit.committer.date" }).status, "unknown");
});

test("GitHub v2 resumed pages require complete provenance and preserve it for frozen evidence", () => {
  const snapshot = committedSnapshot("github");
  const provenance = { schema_version: 2, resources: { commits: {
    source: "page_resumed", request: { commit_time_basis: "committed_at", extra: "omit" }, extra: "omit"
  } } };
  snapshot.summary.source.resource_provenance = structuredClone(provenance);
  snapshot.health.source.resource_provenance = structuredClone(provenance);
  assert.equal(resolveSnapshotCommitTimeBasis(snapshot).basis, "committed_at");
  const frozen = commitTimeBasisSourceEvidence(snapshot);
  assert.deepEqual(frozen.summary.source.resource_provenance, { schema_version: 2, resources: { commits: {
    source: "page_resumed", request: { commit_time_basis: "committed_at" }
  } } });
  assert.equal(resolveSnapshotCommitTimeBasis({ ...frozen, schemaVersion: 2, platform: "github" }).basis, "committed_at");
  for (const mutate of [
    s => delete s.summary.source.resource_provenance,
    s => { s.summary.source.resource_provenance.schema_version = 1; },
    s => { s.summary.source.resource_provenance.resources.commits.source = "fresh"; },
    s => delete s.summary.source.resource_provenance.resources.commits.request.commit_time_basis,
    s => { s.summary.source.resource_provenance.resources.commits.request.commit_time_basis = "authored_with_committer_fallback"; },
    s => delete s.summary.source.commit_time_basis,
    s => delete s.summary.source.resources.commits.collection.time_field,
    s => { s.summary.source.resources.commits.collection.time_field = "authored_date"; },
    s => delete s.health.source.resource_provenance
  ]) {
    const changed = structuredClone(snapshot);
    mutate(changed);
    assert.notEqual(resolveSnapshotCommitTimeBasis(changed).status, "known");
  }
  const conflict = structuredClone(snapshot);
  conflict.coverage.resources.commits.collection.time_field = "authored_date";
  assert.equal(resolveSnapshotCommitTimeBasis(conflict).status, "mismatch");
  assert.equal(resolveSnapshotCommitTimeBasis(committedSnapshot("github")).status, "unknown");
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform: "github", timeField: "commit.committer.date" }).status, "unknown");
});

test("a v2 GitHub page descriptor cannot be downgraded to legacy when source fields are missing", () => {
  const source = { resources: { commits: { collection: {} } }, resource_provenance: {
    schema_version: 2, resources: { commits: { source: "page_resumed", request: { commit_time_basis: "committed_at" } } }
  } };
  const snapshot = { schemaVersion: 2, platform: "github", summary: { source } };
  assert.equal(resolveSnapshotCommitTimeBasis(snapshot).status, "unknown");
  const frozen = commitTimeBasisSourceEvidence(snapshot);
  assert.equal(resolveSnapshotCommitTimeBasis({ ...frozen, schemaVersion: 2, platform: "github" }).status, "unknown");
  delete source.resource_provenance.resources.commits.request.commit_time_basis;
  assert.equal(resolveSnapshotCommitTimeBasis(snapshot).basis, "authored_with_committer_fallback");
  const oldFrozen = commitTimeBasisSourceEvidence(snapshot);
  assert.equal(Object.hasOwn(oldFrozen.summary.source.resource_provenance.resources.commits.request, "commit_time_basis"), false);
  assert.equal(resolveSnapshotCommitTimeBasis({ ...oldFrozen, schemaVersion: 2, platform: "github" }).basis, "authored_with_committer_fallback");
});

test("unknown explicit fields, unsupported pairs and v2 missing fields stay unknown", () => {
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform: "gitlab", timeField: "future_time" }).status,
    "unknown");
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform: "gitee", timeField: "committed_date" }).status,
    "unknown");
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform: "gitlab", timeField: null }).status,
    "unknown");
  const missingField = {
    schemaVersion: 2,
    repositoryIdentity: { platform: "gitlab" },
    summary: { source: { commit_time_basis: "committed_at", resources: { commits: { collection: {} } } } }
  };
  assert.equal(resolveSnapshotCommitTimeBasis(missingField).status, "unknown");
  const missingCommitResource = {
    schemaVersion: 2,
    repositoryIdentity: { platform: "gitlab" },
    summary: { source: { commit_time_basis: "committed_at", resources: {} } }
  };
  assert.equal(resolveSnapshotCommitTimeBasis(missingCommitResource).status, "unknown");
  const malformedSource = {
    schemaVersion: 2,
    repositoryIdentity: { platform: "gitlab" },
    summary: { source: "unrecognized source payload" }
  };
  assert.equal(resolveSnapshotCommitTimeBasis(malformedSource).status, "unknown");
  const missingSource = { schemaVersion: 2, summary: {} };
  assert.equal(resolveSnapshotCommitTimeBasis(missingSource).status, "unknown");
  const sourceCannotDowngradeItsSchema = {
    schemaVersion: 2,
    repositoryIdentity: { platform: "gitlab" },
    summary: { source: {
      schemaVersion: 1,
      platform: "github",
      resources: { commits: { collection: { time_field: "committed_date" } } }
    } }
  };
  assert.equal(resolveSnapshotCommitTimeBasis(sourceCannotDowngradeItsSchema).status, "unknown");
  const failedV2Evidence = {
    schemaVersion: 2,
    summary: null,
    health: null,
    calibratedHealth: null,
    coverage: null
  };
  assert.equal(resolveSnapshotCommitTimeBasis(failedV2Evidence).status, "unknown");
});

test("v2 summary and present health require their marker while null health remains partial evidence", () => {
  const consistent = committedSnapshot();
  assert.equal(resolveSnapshotCommitTimeBasis(consistent).basis, "committed_at");
  assert.deepEqual(commitTimeBasisEvidence(consistent).map(item => item.source),
    ["summary", "health", "health_explanation", "coverage"]);

  const missingSummaryMarker = structuredClone(consistent);
  delete missingSummaryMarker.summary.source.commit_time_basis;
  assert.equal(resolveSnapshotCommitTimeBasis(missingSummaryMarker).status, "unknown");

  const missingHealthMarker = structuredClone(consistent);
  delete missingHealthMarker.health.source.commit_time_basis;
  assert.equal(resolveSnapshotCommitTimeBasis(missingHealthMarker).status, "unknown");

  const sourceMissingFromPresentHealth = structuredClone(consistent);
  delete sourceMissingFromPresentHealth.health.source;
  assert.equal(resolveSnapshotCommitTimeBasis(sourceMissingFromPresentHealth).status, "unknown");

  const missingHealthDocument = structuredClone(consistent);
  missingHealthDocument.health = null;
  missingHealthDocument.healthExplanation = null;
  assert.equal(resolveSnapshotCommitTimeBasis(missingHealthDocument).basis, "committed_at");
});

test("coverage can infer native fields without a marker and explanation root markers must agree", () => {
  const consistent = committedSnapshot("gitee");
  delete consistent.coverage.resources.commits.commit_time_basis;
  assert.equal(resolveSnapshotCommitTimeBasis(consistent).basis, "committed_at");

  const conflictingExplanation = structuredClone(consistent);
  conflictingExplanation.healthExplanation.commit_time_basis = "authored_with_committer_fallback";
  assert.equal(resolveSnapshotCommitTimeBasis(conflictingExplanation).status, "mismatch");

  const unknownExplanation = structuredClone(consistent);
  unknownExplanation.calibratedExplanation = { commit_time_basis: "future_basis" };
  assert.equal(resolveSnapshotCommitTimeBasis(unknownExplanation).status, "unknown");

  const conflictingMarker = structuredClone(consistent);
  conflictingMarker.health.source.commit_time_basis = "authored_with_committer_fallback";
  assert.equal(resolveSnapshotCommitTimeBasis(conflictingMarker).status, "mismatch");

  const unknownMarker = structuredClone(consistent);
  unknownMarker.summary.source.commit_time_basis = "future_basis";
  assert.equal(resolveSnapshotCommitTimeBasis(unknownMarker).status, "unknown");
});

test("frozen basis source evidence retains native fields and raw markers", () => {
  const snapshot = committedSnapshot();
  const frozen = commitTimeBasisSourceEvidence(snapshot);
  assert.equal(frozen.summary.source.commit_time_basis, "committed_at");
  assert.equal(frozen.summary.source.resources.commits.collection.time_field, "committed_date");
  assert.equal(frozen.healthExplanation.commit_time_basis, "committed_at");
  assert.equal(frozen.coverage.resources.commits.collection.time_field, "committed_date");
  assert.equal(Object.hasOwn(frozen.summary.source.resources.commits, "time_field"), false);
});
