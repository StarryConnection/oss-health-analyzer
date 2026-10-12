import assert from "node:assert/strict";
import test from "node:test";

import { ComparisonReadError, readRunSnapshot } from "../src/comparisonApi.js";
import { buildRunEvidenceSnapshot } from "../src/comparison.js";

const SESSION = "synthetic-control-session-for-tests";
const REPO = "group/project";
const RUN_ID = "run-2025-01";
const PERIOD = "2025-01";
const IDENTITY = Object.freeze({
  platform: "gitlab",
  instance_url: "https://gitlab.example.test",
  remote_id: "42",
  path: REPO,
  visibility: "private",
  repository_id: `gitlab-${"a".repeat(64)}`
});

function controlDocument() {
  return {
    querySelector(selector) {
      assert.equal(selector, 'meta[name="project-health-session"]');
      return { getAttribute: name => name === "content" ? SESSION : "" };
    }
  };
}

function response(payload, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => payload };
}

function modelConfig(name) {
  return {
    name,
    score_range: [0, 100],
    component_weights: { activity: 0.4, collaboration: 0.3, responsiveness: 0.3 },
    activity_caps: { commit_count: 20, issue_opened_count: 10, pr_opened_count: 10, release_count: 4 },
    active_contributor_cap: 10,
    duration_cap_days: 30,
    level_thresholds: { healthy: 80, stable: 60, warning: 40 },
    trend_threshold: 5
  };
}

function metricsDocument(identity = IDENTITY) {
  return {
    schema_version: 2,
    repository_identity: identity,
    repo: REPO,
    source_run_id: RUN_ID,
    items: [{
      schema_version: 2,
      repository_id: identity.repository_id,
      repo: REPO,
      source_run_id: RUN_ID,
      period: PERIOD,
      commit_count: 0,
      issue_opened_count: 1,
      issue_closed_count: 1,
      pr_opened_count: 0,
      pr_closed_count: 0,
      pr_merged_count: 0,
      pr_merge_rate: 0,
      active_contributor_count: 1,
      release_count: 0,
      issue_closed_duration_sample_count: 0,
      issue_closed_median_days: null,
      pr_merged_duration_sample_count: 0,
      pr_merged_median_days: null
    }]
  };
}

function modelDocuments(name) {
  const model = modelConfig(name);
  const componentScores = { activity: 80, collaboration: 70, responsiveness: 60 };
  const explanationComponents = Object.entries(componentScores).map(([key, score]) => ({
    key,
    score,
    configured_weight: model.component_weights[key],
    effective_weight: model.component_weights[key],
    contribution: score * model.component_weights[key],
    available: true
  }));
  const identityFields = {
    schema_version: 2,
    repository_identity: IDENTITY,
    repo: REPO,
    source_run_id: RUN_ID
  };
  const health = {
    ...identityFields,
    model,
    periods: [{
      period: PERIOD,
      score: 71,
      level: "stable",
      components: componentScores
    }]
  };
  const explanation = {
    version: 2,
    ...identityFields,
    model_id: name,
    configuration_source: "embedded",
    periods: [{
      period: PERIOD,
      available: true,
      reason: null,
      components: explanationComponents
    }]
  };
  return { health, explanation };
}

function v2Documents({ summaryIdentity = IDENTITY, metricsIdentity = IDENTITY } = {}) {
  return {
    summary: {
      schema_version: 2,
      repository_identity: summaryIdentity,
      repo: REPO,
      source_run_id: RUN_ID,
      source: { schema_version: 2, resources: {} }
    },
    metrics: metricsDocument(metricsIdentity),
    coverage: {
      version: 2,
      schema_version: 2,
      repository_identity: IDENTITY,
      repo: REPO,
      source_run_id: RUN_ID,
      requested_window: {
        start: `${PERIOD}-01T00:00:00Z`,
        end_exclusive: "2025-02-01T00:00:00Z"
      },
      status: "full",
      periods: [{
        period: PERIOD,
        window_status: "full",
        status: "full",
        has_metrics: true,
        reasons: []
      }],
      resources: {},
      limitations: []
    },
    ...Object.fromEntries(["baseline-v1", "calibrated-v1"].map(name => {
      const documents = modelDocuments(name);
      return name === "baseline-v1"
        ? [["health", documents.health], ["healthExplanation", documents.explanation]]
        : [["calibratedHealth", documents.health], ["calibratedExplanation", documents.explanation]];
    }).flat())
  };
}

function routeKey(url) {
  const parsed = new URL(url, "http://local.test");
  const resource = parsed.pathname.split("/").at(-1);
  return resource === "health" || resource === "health-explanation"
    ? `${resource}:${parsed.searchParams.get("model") || "baseline-v1"}`
    : resource;
}

function v2Run() {
  return {
    schema_version: 2,
    repository_identity: { ...IDENTITY },
    repo: REPO,
    source_run_id: RUN_ID
  };
}

function v2Fetch(documents, calls, overrides = {}) {
  return async (url, options) => {
    calls.push({ url, options });
    const key = routeKey(url);
    if (Object.hasOwn(overrides, key)) {
      const override = overrides[key];
      return typeof override === "function" ? override(url, options) : override;
    }
    if (key === "health:baseline-v1") return response(documents.health);
    if (key === "health-explanation:baseline-v1") return response(documents.healthExplanation);
    if (key === "health:calibrated-v1") return response(documents.calibratedHealth);
    if (key === "health-explanation:calibrated-v1") return response(documents.calibratedExplanation);
    return response(documents[key]);
  };
}

function legacyDocuments() {
  return {
    summary: { repo: "acme/demo", source_run_id: RUN_ID },
    metrics: {
      repo: "acme/demo",
      source_run_id: RUN_ID,
      items: [{
        repo: "acme/demo",
        source_run_id: RUN_ID,
        period: PERIOD,
        commit_count: 0,
        issue_opened_count: 0,
        issue_closed_count: 0,
        pr_opened_count: 0,
        pr_closed_count: 0,
        pr_merged_count: 0,
        pr_merge_rate: 0,
        active_contributor_count: 0,
        release_count: 0,
        issue_closed_duration_sample_count: 0,
        issue_closed_median_days: null,
        pr_merged_duration_sample_count: 0,
        pr_merged_median_days: null
      }]
    },
    coverage: {
      version: 1,
      repo: "acme/demo",
      source_run_id: RUN_ID,
      requested_window: null,
      status: "unknown",
      periods: [{
        period: PERIOD,
        window_status: "unknown",
        status: "unknown",
        has_metrics: true,
        reasons: []
      }],
      resources: {},
      limitations: []
    }
  };
}

test("v2 snapshot uses seven protected routes and validates the returned documents", async () => {
  const oldDocument = globalThis.document;
  const oldFetch = globalThis.fetch;
  const calls = [];
  globalThis.document = controlDocument();
  globalThis.fetch = v2Fetch(v2Documents(), calls);
  try {
    const controller = new AbortController();
    const snapshot = await readRunSnapshot(v2Run(), {
      startPeriod: PERIOD,
      endPeriod: PERIOD,
      signal: controller.signal
    });

    assert.deepEqual(Object.keys(snapshot), [
      "schemaVersion", "repositoryIdentity", "repo", "runId", "startPeriod", "endPeriod",
      "summary", "metrics", "coverage", "health", "healthExplanation",
      "calibratedHealth", "calibratedExplanation"
    ]);
    assert.equal(snapshot.schemaVersion, 2);
    assert.equal(snapshot.health.model.name, "baseline-v1");
    assert.equal(snapshot.calibratedHealth.model.name, "calibrated-v1");
    assert.equal(buildRunEvidenceSnapshot(snapshot).selection.repositoryIdentity.repository_id,
      IDENTITY.repository_id);
    assert.equal(calls.length, 7);
    assert.deepEqual(calls.map(({ url }) => url).sort(), [
      `/api/v1/control/repositories/${IDENTITY.repository_id}/runs/${RUN_ID}/summary`,
      `/api/v1/control/repositories/${IDENTITY.repository_id}/runs/${RUN_ID}/metrics?start_period=${PERIOD}&end_period=${PERIOD}`,
      `/api/v1/control/repositories/${IDENTITY.repository_id}/runs/${RUN_ID}/coverage?start_period=${PERIOD}&end_period=${PERIOD}`,
      `/api/v1/control/repositories/${IDENTITY.repository_id}/runs/${RUN_ID}/health?start_period=${PERIOD}&end_period=${PERIOD}`,
      `/api/v1/control/repositories/${IDENTITY.repository_id}/runs/${RUN_ID}/health-explanation?start_period=${PERIOD}&end_period=${PERIOD}`,
      `/api/v1/control/repositories/${IDENTITY.repository_id}/runs/${RUN_ID}/health?start_period=${PERIOD}&end_period=${PERIOD}&model=calibrated-v1`,
      `/api/v1/control/repositories/${IDENTITY.repository_id}/runs/${RUN_ID}/health-explanation?start_period=${PERIOD}&end_period=${PERIOD}&model=calibrated-v1`
    ].sort());
    assert.ok(calls.every(({ options }) =>
      options.method === "GET" &&
      options.headers["X-Project-Health-Session"] === SESSION &&
      !Object.hasOwn(options.headers, "Authorization") &&
      !options.body &&
      options.signal instanceof AbortSignal
    ));
  } finally {
    globalThis.document = oldDocument;
    globalThis.fetch = oldFetch;
  }
});

test("legacy reads are limited to valid GitHub routes and need no PAT or control session", async () => {
  const oldDocument = globalThis.document;
  const oldFetch = globalThis.fetch;
  const calls = [];
  const docs = legacyDocuments();
  globalThis.document = { querySelector: () => null };
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    const key = routeKey(url);
    if (key === "health:baseline-v1" || key === "health-explanation:baseline-v1" ||
        key === "health:calibrated-v1" || key === "health-explanation:calibrated-v1") {
      return response({ detail: "missing optional legacy health result" }, 404);
    }
    return response(docs[key]);
  };
  try {
    const snapshot = await readRunSnapshot({
      schema_version: 1,
      platform: "github",
      instance_url: "https://github.com",
      repo: "acme/demo",
      source_run_id: RUN_ID
    }, { startPeriod: PERIOD, endPeriod: PERIOD });

    assert.equal(snapshot.schemaVersion, 1);
    assert.equal(snapshot.repositoryIdentity, null);
    assert.equal(snapshot.health, null);
    assert.equal(snapshot.calibratedExplanation, null);
    assert.equal(calls.length, 7);
    assert.ok(calls.every(({ url, options }) =>
      url.startsWith(`/api/v1/projects/acme/demo/runs/${RUN_ID}/`) &&
      !Object.hasOwn(options.headers, "X-Project-Health-Session") &&
      !Object.hasOwn(options.headers, "Authorization") &&
      !options.body
    ));
    assert.ok(calls.some(({ url }) => url.endsWith(`/health?start_period=${PERIOD}&end_period=${PERIOD}`)));

    const invalidCalls = [];
    globalThis.fetch = async (...args) => {
      invalidCalls.push(args);
      return response({});
    };
    await assert.rejects(
      readRunSnapshot({
        schema_version: 2,
        repository_identity: { ...IDENTITY, repository_id: "not-valid" },
        repo: REPO,
        source_run_id: RUN_ID
      }),
      error => error instanceof ComparisonReadError && error.code === "invalid_run"
    );
    await assert.rejects(
      readRunSnapshot({ schema_version: 1, platform: "gitee", repo: "acme/demo", source_run_id: RUN_ID }),
      error => error instanceof ComparisonReadError && error.code === "invalid_run"
    );
    assert.equal(invalidCalls.length, 0);
  } finally {
    globalThis.document = oldDocument;
    globalThis.fetch = oldFetch;
  }
});

test("paired missing v2 health documents are optional, but either missing half fails", async () => {
  const oldDocument = globalThis.document;
  const oldFetch = globalThis.fetch;
  const missing = () => response({ detail: "not present" }, 404);
  try {
    globalThis.document = controlDocument();
    let calls = [];
    globalThis.fetch = v2Fetch(v2Documents(), calls, {
      "health:baseline-v1": missing(),
      "health-explanation:baseline-v1": missing(),
      "health:calibrated-v1": missing(),
      "health-explanation:calibrated-v1": missing()
    });
    const snapshot = await readRunSnapshot(v2Run(), { startPeriod: PERIOD, endPeriod: PERIOD });
    assert.equal(snapshot.health, null);
    assert.equal(snapshot.healthExplanation, null);
    assert.equal(snapshot.calibratedHealth, null);
    assert.equal(snapshot.calibratedExplanation, null);
    assert.equal(calls.length, 7);

    for (const overrides of [
      { "health-explanation:baseline-v1": missing() },
      { "health:baseline-v1": missing() }
    ]) {
      calls = [];
      globalThis.fetch = v2Fetch(v2Documents(), calls, {
        "health:baseline-v1": response(v2Documents().health),
        "health-explanation:baseline-v1": response(v2Documents().healthExplanation),
        "health:calibrated-v1": missing(),
        "health-explanation:calibrated-v1": missing(),
        ...overrides
      });
      await assert.rejects(
        readRunSnapshot(v2Run(), { startPeriod: PERIOD, endPeriod: PERIOD }),
        error => error instanceof ComparisonReadError && error.code === "incomplete_health_pair"
      );
    }
  } finally {
    globalThis.document = oldDocument;
    globalThis.fetch = oldFetch;
  }
});

test("403 and mixed repository identity fail with fixed, non-sensitive errors", async () => {
  const oldDocument = globalThis.document;
  const oldFetch = globalThis.fetch;
  globalThis.document = controlDocument();
  try {
    let calls = [];
    globalThis.fetch = v2Fetch(v2Documents(), calls, {
      coverage: response({ detail: "secret-session-and-backend-trace" }, 403)
    });
    await assert.rejects(
      readRunSnapshot(v2Run(), { startPeriod: PERIOD, endPeriod: PERIOD }),
      error => error instanceof ComparisonReadError && error.code === "forbidden" &&
        error.status === 403 && !error.message.includes("secret-session") &&
        !error.message.includes("backend-trace")
    );

    calls = [];
    const otherIdentity = { ...IDENTITY, repository_id: `gitlab-${"b".repeat(64)}` };
    globalThis.fetch = v2Fetch(v2Documents({ metricsIdentity: otherIdentity }), calls);
    await assert.rejects(
      readRunSnapshot(v2Run(), { startPeriod: PERIOD, endPeriod: PERIOD }),
      error => error instanceof ComparisonReadError && error.code === "invalid_response"
    );
    assert.ok(calls.every(({ url }) => url.includes("/control/repositories/")));
  } finally {
    globalThis.document = oldDocument;
    globalThis.fetch = oldFetch;
  }
});

test("a valid health pair must still match the model requested from its endpoint", async () => {
  const oldDocument = globalThis.document;
  const oldFetch = globalThis.fetch;
  const calls = [];
  const docs = v2Documents();
  globalThis.document = controlDocument();
  globalThis.fetch = v2Fetch(docs, calls, {
    "health:baseline-v1": response(docs.calibratedHealth),
    "health-explanation:baseline-v1": response(docs.calibratedExplanation)
  });
  try {
    await assert.rejects(
      readRunSnapshot(v2Run(), { startPeriod: PERIOD, endPeriod: PERIOD }),
      error => error instanceof ComparisonReadError && error.code === "invalid_response"
    );
  } finally {
    globalThis.document = oldDocument;
    globalThis.fetch = oldFetch;
  }
});

test("caller abort reaches in-flight reads and rejects without publishing a snapshot", async () => {
  const oldDocument = globalThis.document;
  const oldFetch = globalThis.fetch;
  const calls = [];
  globalThis.document = controlDocument();
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return new Promise((resolve, reject) => {
      options.signal.addEventListener("abort", () => {
        reject(Object.assign(new Error("synthetic aborted request"), { name: "AbortError" }));
      }, { once: true });
    });
  };
  try {
    const controller = new AbortController();
    const pending = readRunSnapshot(v2Run(), {
      startPeriod: PERIOD,
      endPeriod: PERIOD,
      signal: controller.signal
    });
    while (calls.length < 7) await new Promise(resolve => setTimeout(resolve, 0));
    controller.abort();
    await assert.rejects(
      pending,
      error => error instanceof ComparisonReadError && error.code === "cancelled"
    );
    assert.equal(calls.length, 7);
    assert.equal(calls.filter(({ options }) => options.signal.aborted).length, 7);
  } finally {
    globalThis.document = oldDocument;
    globalThis.fetch = oldFetch;
  }
});
