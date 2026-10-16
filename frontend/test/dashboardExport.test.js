import assert from "node:assert/strict";
import test from "node:test";

import {
  canExportDashboard,
  createDashboardExportAction,
  healthExplanationLoadMessage
} from "../src/dashboardExport.js";
import { isOptionalHealthNotFound } from "../src/workspace.js";

function readyState(overrides = {}) {
  return {
    commitTimeBasisKnown: true,
    selectedRun: { repo: "owner/repo", source_run_id: "run-001" },
    loadingRuns: false,
    loading: false,
    globalError: "",
    filterError: "",
    identity: "owner/repo::run-001\u00002025-01\u00002025-02",
    loadedIdentity: "owner/repo::run-001\u00002025-01\u00002025-02",
    summary: { repo: "owner/repo", source_run_id: "run-001" },
    metrics: { items: [{ period: "2025-01" }] },
    health: { repo: "owner/repo", source_run_id: "run-001", model: { name: "baseline-v1" } },
    healthReadFailed: false,
    calibratedHealth: {
      repo: "owner/repo", source_run_id: "run-001", model: { name: "calibrated-v1" }
    },
    calibratedHealthReadFailed: false,
    coverage: { repo: "owner/repo", source_run_id: "run-001" },
    coverageReadFailed: false,
    healthExplanation: { repo: "owner/repo", source_run_id: "run-001" },
    healthExplanationReadFailed: false,
    healthExplanationNotFound: false,
    calibratedExplanation: { repo: "owner/repo", source_run_id: "run-001" },
    calibratedExplanationReadFailed: false,
    calibratedExplanationNotFound: false,
    pywebviewPresent: false,
    pywebviewSaveAvailable: false,
    ...overrides
  };
}

function deferred() {
  let resolve;
  const promise = new Promise((done) => { resolve = done; });
  return { promise, resolve };
}

test("a matching health and explanation 404 pair is a legal missing model", () => {
  const missingHealth = { status: 404 };
  const failedHealth = { status: 503 };

  assert.equal(isOptionalHealthNotFound(missingHealth), true);
  assert.equal(canExportDashboard(readyState({
    health: null,
    healthExplanation: null,
    healthExplanationNotFound: true
  })), true);
  assert.equal(isOptionalHealthNotFound(failedHealth), false);
  assert.equal(canExportDashboard(readyState({
    healthReadFailed: !isOptionalHealthNotFound(failedHealth)
  })), false);
  assert.equal(
    healthExplanationLoadMessage(missingHealth, "baseline-v1", { healthMissing: true }),
    "当前运行没有已保存的基线模型健康度成果及评分解释；其他可用成果仍可导出。"
  );
});

test("unknown commit-time basis blocks dashboard export independently of model availability", () => {
  assert.equal(canExportDashboard(readyState({ commitTimeBasisKnown: false })), false);
  assert.equal(canExportDashboard(readyState({
    commitTimeBasisKnown: true,
    health: null,
    healthExplanation: null,
    healthExplanationNotFound: true
  })), true);
});

test("unmatched explanation 404 and health/explanation 404 disagreement block export", () => {
  assert.equal(canExportDashboard(readyState({
    healthExplanation: null,
    healthExplanationReadFailed: true,
    healthExplanationNotFound: true
  })), false);
  assert.equal(
    healthExplanationLoadMessage({ status: 404 }, "baseline-v1"),
    "当前运行已有基线模型健康度成果，但评分解释不存在，已禁用导出。"
  );
  assert.equal(canExportDashboard(readyState({
    health: null,
    healthExplanationNotFound: false,
    healthExplanationReadFailed: true
  })), false);
  assert.equal(canExportDashboard(readyState({
    calibratedExplanation: null,
    calibratedExplanationReadFailed: true,
    calibratedExplanationNotFound: false
  })), false);
  assert.equal(
    healthExplanationLoadMessage({ status: 503 }, "calibrated-v1"),
    "候选模型评分解释读取失败，请确认本地服务后重试。"
  );
});

test("desktop export stays disabled until its save bridge exists", () => {
  assert.equal(canExportDashboard(readyState({
    pywebviewPresent: true,
    pywebviewSaveAvailable: false
  })), false);
  assert.equal(canExportDashboard(readyState({
    pywebviewPresent: true,
    pywebviewSaveAvailable: true
  })), true);
});

test("the artifact is generated from a fixed snapshot before asynchronous saving", async () => {
  const saveResult = deferred();
  const data = { period: "2025-01", commit_count: 1 };
  let artifact;
  const action = createDashboardExportAction({
    canExport: () => true,
    getIdentity: () => "run-001::2025-01",
    getSnapshot: () => ({ ...data }),
    generate: (format, snapshot) => ({ format, content: JSON.stringify(snapshot) }),
    save: (created) => {
      artifact = created;
      return saveResult.promise;
    }
  });

  const pending = action.run("csv");
  data.period = "2025-02";
  data.commit_count = 9;

  assert.deepEqual(JSON.parse(artifact.content), { period: "2025-01", commit_count: 1 });
  saveResult.resolve({ status: "saved", message: "保存完成" });
  assert.equal((await pending).status, "saved");
});

test("a run change discards the old save message and keeps the new attempt visible", async () => {
  const oldSave = deferred();
  let identity = "run-A::2025-01";
  const states = [];
  const action = createDashboardExportAction({
    canExport: () => true,
    getIdentity: () => identity,
    getSnapshot: () => ({ identity }),
    generate: (_format, snapshot) => snapshot,
    save: (artifact) => artifact.identity === "run-A::2025-01"
      ? oldSave.promise
      : Promise.resolve({ status: "saved", message: "run B 已保存" }),
    onState: (state) => states.push(state)
  });

  const oldAttempt = action.run("html");
  identity = "run-B::2025-02";
  action.invalidate();
  const newAttempt = action.run("html");
  assert.equal((await newAttempt).status, "saved");
  oldSave.resolve({ status: "saved", message: "run A 已保存" });

  assert.equal((await oldAttempt).status, "stale");
  assert.equal(states.at(-1).notice, "run B 已保存");
  assert.equal(states.some((state) => state.notice === "run A 已保存"), false);
});

test("duplicate clicks do not start overlapping saves", async () => {
  const saveResult = deferred();
  let saveCalls = 0;
  const action = createDashboardExportAction({
    canExport: () => true,
    getIdentity: () => "run-001::2025-01",
    getSnapshot: () => ({}),
    generate: (format) => ({ format }),
    save: () => {
      saveCalls += 1;
      return saveResult.promise;
    }
  });

  const first = action.run("csv");
  assert.equal((await action.run("html")).status, "blocked");
  assert.equal(saveCalls, 1);
  saveResult.resolve({ status: "cancelled" });
  await first;
});
