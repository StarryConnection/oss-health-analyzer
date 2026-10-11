import assert from "node:assert/strict";
import test from "node:test";

import { filterAndSortRuns, RUN_LIBRARY_UNKNOWN } from "../src/runLibrary.js";

const instanceA = "https://gitlab.example.edu/gitlab";
const instanceB = "https://gitlab.example.net/git";

function v2Run({
  repositoryId = "gitlab-" + "a".repeat(64),
  instance = instanceA,
  path = "acme/demo",
  platform = "gitlab",
  visibility = "private",
  runId = "20261011T100000Z",
  periodStart = "2025-01-01T00:00:00Z",
  periodEnd = "2025-04-01T00:00:00Z",
  periodCount = 3,
  coverage = "full",
  health = true
} = {}) {
  return {
    schema_version: 2,
    repository_identity: {
      platform,
      instance_url: instance,
      remote_id: "27",
      path,
      visibility,
      repository_id: repositoryId
    },
    repo: path,
    source_run_id: runId,
    period_start: periodStart,
    period_end: periodEnd,
    period_count: periodCount,
    coverage_status: coverage,
    health_available: health
  };
}

function v1Run(overrides = {}) {
  return {
    repo: "acme/demo",
    source_run_id: "20261010T100000Z",
    period_start: "2025-01-01T00:00:00Z",
    period_end: "2025-04-01T00:00:00Z",
    period_count: 3,
    health_available: false,
    coverage_status: "partial",
    ...overrides
  };
}

test("structured filters compose with existing search and canonical instance URLs", () => {
  const matching = v2Run({
    repositoryId: "gitlab-" + "a".repeat(64),
    instance: instanceA,
    visibility: "public"
  });
  const sameNameOnOtherInstance = v2Run({
    repositoryId: "gitlab-" + "b".repeat(64),
    instance: instanceB,
    visibility: "public"
  });
  const legacy = v1Run();

  assert.deepEqual(filterAndSortRuns(
    [legacy, sameNameOnOtherInstance, matching],
    {
      query: "ACME",
      platform: "gitlab",
      instanceUrl: "https://gitlab.example.edu:443/gitlab/",
      visibility: "public",
      window: { startPeriod: "2025-02", endPeriod: "2025-03" },
      coverageStatus: "full",
      healthAvailable: true
    }
  ), [matching]);
  assert.deepEqual(filterAndSortRuns([matching], { instanceUrl: "http://gitlab.example.edu" }), []);
});

test("v1 GitHub defaults and unknown platform, visibility, coverage, and health remain distinct", () => {
  const legacy = v1Run({ coverage_status: undefined });
  const v2Unknowns = v2Run({
    repositoryId: "gitlab-" + "c".repeat(64),
    visibility: "",
    coverage: "future-status",
    health: null
  });
  const malformedV2 = { schema_version: 2, repo: "acme/invalid", source_run_id: "opaque" };

  assert.deepEqual(filterAndSortRuns([legacy, v2Unknowns, malformedV2], { platform: "github" }), [legacy]);
  assert.deepEqual(filterAndSortRuns([legacy, v2Unknowns], {
    instanceUrl: "https://github.com:443/"
  }), [legacy]);
  assert.deepEqual(filterAndSortRuns([legacy, v2Unknowns], { healthAvailable: false }), [legacy]);
  assert.deepEqual(filterAndSortRuns([legacy, v2Unknowns, malformedV2], {
    visibility: RUN_LIBRARY_UNKNOWN,
    coverageStatus: RUN_LIBRARY_UNKNOWN,
    healthAvailable: RUN_LIBRARY_UNKNOWN
  }), [v2Unknowns, malformedV2]);
  assert.deepEqual(filterAndSortRuns([legacy, v2Unknowns, malformedV2], { visibility: "public" }), []);
  assert.deepEqual(filterAndSortRuns([legacy, v2Unknowns, malformedV2], {
    platform: "unknown"
  }), [malformedV2]);
  assert.deepEqual(filterAndSortRuns([legacy, v2Unknowns, malformedV2], {
    instanceUrl: RUN_LIBRARY_UNKNOWN
  }), [malformedV2]);
});

test("month windows match overlapping runs while unknown windows are selectable", () => {
  const known = v2Run({
    repositoryId: "gitlab-" + "a".repeat(64),
    periodStart: "2025-01-15T00:00:00Z",
    periodEnd: "2025-03-01T00:00:00Z",
    periodCount: 2
  });
  const outside = v2Run({
    repositoryId: "gitlab-" + "b".repeat(64),
    periodStart: "2025-04-01T00:00:00Z",
    periodEnd: "2025-05-01T00:00:00Z",
    periodCount: 1
  });
  const unknown = v2Run({
    repositoryId: "gitlab-" + "c".repeat(64),
    periodStart: null,
    periodEnd: null,
    periodCount: 0
  });

  assert.deepEqual(filterAndSortRuns([known, outside, unknown], { window: "2025-02" }), [known]);
  assert.deepEqual(filterAndSortRuns([known, outside, unknown], {
    window: RUN_LIBRARY_UNKNOWN
  }), [unknown]);
  assert.deepEqual(filterAndSortRuns([known, outside, unknown], {
    window: { startPeriod: "2025-05", endPeriod: "2025-02" }
  }), []);
  assert.deepEqual(filterAndSortRuns([known, outside, unknown]), [known, outside, unknown]);
});

test("newest standard UTC run IDs sort first, then stable identity; opaque IDs stay last", () => {
  const later = v2Run({
    repositoryId: "gitlab-" + "c".repeat(64),
    runId: "20261012T090000Z"
  });
  const sameTimeB = v2Run({
    repositoryId: "gitlab-" + "b".repeat(64),
    runId: "20261011T100000000001Z"
  });
  const sameTimeA = v2Run({
    repositoryId: "gitlab-" + "a".repeat(64),
    runId: "20261011T100000000001Z"
  });
  const laterFraction = v2Run({
    repositoryId: "gitlab-" + "d".repeat(64),
    runId: "20261011T100000000002Z"
  });
  const opaqueB = v2Run({ repositoryId: "gitlab-" + "e".repeat(64), runId: "synthetic-202501" });
  const opaqueA = v2Run({ repositoryId: "gitlab-" + "d".repeat(64), runId: "synthetic-202501" });
  const invalidTimestamp = v2Run({
    repositoryId: "gitlab-" + "f".repeat(64),
    runId: "20261399T990000Z"
  });

  assert.deepEqual(filterAndSortRuns([
    opaqueB, sameTimeA, invalidTimestamp, later, opaqueA, sameTimeB, laterFraction
  ]), [later, laterFraction, sameTimeA, sameTimeB, opaqueA, opaqueB, invalidTimestamp]);
});

test("empty filters preserve all entries and no-match filters produce an empty list", () => {
  const runs = [v1Run(), v2Run({ repositoryId: "gitlab-" + "b".repeat(64) })];
  assert.equal(filterAndSortRuns(runs).length, 2);
  assert.deepEqual(filterAndSortRuns(runs, { platform: "gitee", query: "no-match" }), []);
  assert.deepEqual(filterAndSortRuns(null), []);
});
