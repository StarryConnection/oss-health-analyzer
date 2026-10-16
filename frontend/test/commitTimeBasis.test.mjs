import assert from "node:assert/strict";
import test from "node:test";

import {
  commitTimeBasisEvidence,
  commitTimeBasisLabel,
  resolveCommitTimeBasis,
  resolveSnapshotCommitTimeBasis
} from "../src/commitTimeBasis.js";

const OLD_FIELDS = [
  "commit.author.date|authored_date|commit.committer.date|committed_date",
  "author_time",
  "authored_date",
  "commit.author.date"
];

test("legacy defaults and known author-first aliases retain the old fallback basis", () => {
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 1, hasTimeField: false }).basis,
    "authored_with_committer_fallback");
  for (const schemaVersion of [1, 2]) {
    for (const timeField of OLD_FIELDS) {
      assert.equal(resolveCommitTimeBasis({ schemaVersion, platform: "gitlab", timeField }).basis,
        "authored_with_committer_fallback");
    }
  }
});

test("new GitLab and Gitee native fields and committed_at map to submitted-time basis", () => {
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform: "gitlab", timeField: "committed_date" }).basis,
    "committed_at");
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform: "gitee", timeField: "commit.committer.date" }).basis,
    "committed_at");
  for (const platform of ["gitlab", "gitee"]) {
    assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform, timeField: "committed_at" }).basis,
      "committed_at");
  }
  assert.equal(commitTimeBasisLabel({ status: "known", basis: "committed_at" }),
    "提交时间（按提交者提交时间归月）");
});

test("unknown explicit fields and unsupported platform-field pairs stay unknown", () => {
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform: "gitlab", timeField: "future_time" }).status,
    "unknown");
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform: "gitee", timeField: "committed_date" }).status,
    "unknown");
  assert.equal(resolveCommitTimeBasis({ schemaVersion: 2, platform: "gitlab", timeField: null }).status,
    "unknown");
  const legacyRoot = {
    schemaVersion: 2,
    repositoryIdentity: { platform: "gitlab" },
    summary: { source: { resources: { commits: { time_field: "committed_date" } } } }
  };
  assert.equal(resolveSnapshotCommitTimeBasis(legacyRoot).status, "unknown");
  const missingCommitResource = {
    schemaVersion: 2,
    repositoryIdentity: { platform: "gitlab" },
    summary: { source: { resources: {} } }
  };
  assert.equal(resolveSnapshotCommitTimeBasis(missingCommitResource).status, "unknown");
  const malformedSource = {
    schemaVersion: 2,
    repositoryIdentity: { platform: "gitlab" },
    summary: { source: "unrecognized source payload" }
  };
  assert.equal(resolveSnapshotCommitTimeBasis(malformedSource).status, "unknown");
});

test("optional marker must agree with the source time field and explicit marker errors fail closed", () => {
  const consistent = {
    schemaVersion: 2,
    repositoryIdentity: { platform: "gitlab" },
    summary: { source: {
      commit_time_basis: "committed_at",
      resources: { commits: { collection: { time_field: "committed_date" } } }
    } }
  };
  assert.equal(resolveSnapshotCommitTimeBasis(consistent).basis, "committed_at");
  const optionalMarker = structuredClone(consistent);
  delete optionalMarker.summary.source.commit_time_basis;
  assert.equal(resolveSnapshotCommitTimeBasis(optionalMarker).basis, "committed_at");

  const conflictingMarker = structuredClone(consistent);
  conflictingMarker.summary.source.commit_time_basis = "authored_with_committer_fallback";
  assert.equal(resolveSnapshotCommitTimeBasis(conflictingMarker).status, "mismatch");

  const unknownMarker = structuredClone(consistent);
  unknownMarker.summary.source.commit_time_basis = "future_basis";
  assert.equal(resolveSnapshotCommitTimeBasis(unknownMarker).status, "unknown");
});

test("summary, health source marker and coverage native field must agree", () => {
  const snapshot = {
    schemaVersion: 2,
    repositoryIdentity: { platform: "gitee" },
    summary: { source: {
      commit_time_basis: "committed_at",
      resources: { commits: { collection: { time_field: "commit.committer.date" } } }
    } },
    health: { source: {
      commit_time_basis: "committed_at",
      resources: { commits: { collection: { time_field: "commit.committer.date" } } }
    } },
    coverage: { resources: { commits: { collection: { time_field: "commit.committer.date" } } } }
  };
  assert.equal(resolveSnapshotCommitTimeBasis(snapshot).basis, "committed_at");
  assert.deepEqual(commitTimeBasisEvidence(snapshot).map(item => item.source), ["summary", "health", "coverage"]);

  snapshot.coverage.resources.commits.collection.time_field = "authored_date";
  assert.equal(resolveSnapshotCommitTimeBasis(snapshot).status, "mismatch");
});
