import assert from "node:assert/strict";
import test from "node:test";
import {
  createDiagnosticReportAction,
  saveDiagnosticHtmlArtifact
} from "../src/diagnosticReportAction.js";
import { generateDiagnosticReport } from "../src/diagnostics.js";

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((done, fail) => { resolve = done; reject = fail; });
  return { promise, resolve, reject };
}

function inputFor(id, { version = "0.5.0", errorMessage = "safe synthetic error" } = {}) {
  return {
    capabilities: { app_version: version, control_enabled: true },
    workspace: {
      workspace: { id, root_kind: "local", name: "private-repository" },
      query: { backend: "files" },
      runs: { state: "empty", count: 0, monthly_rows: 0 }
    },
    jobs: [{ status: "failed", current_stage: "collection", error: { type: "PlatformApiError", message: errorMessage } }],
    coverage: {
      status: "unknown",
      limitations: [{ code: "unrecognized", message: "private diagnostic data" }]
    },
    generatedAt: "2026-10-12T10:00:00Z"
  };
}

function makeAction({ workspaceId = "workspace-A", readSnapshot, save, onState } = {}) {
  let currentWorkspaceId = workspaceId;
  const action = createDiagnosticReportAction({
    getWorkspaceId: () => currentWorkspaceId,
    isControlAvailable: () => true,
    readSnapshot: readSnapshot || (() => Promise.resolve(inputFor(currentWorkspaceId))),
    save,
    onState
  });
  return {
    action,
    setWorkspaceId(value) { currentWorkspaceId = value; }
  };
}

test("late responses from an old generation and workspace cannot replace the current report", async () => {
  const oldRead = deferred();
  let calls = 0;
  let oldSignal;
  const { action, setWorkspaceId } = makeAction({
    readSnapshot: ({ signal }) => {
      calls += 1;
      if (calls === 1) {
        oldSignal = signal;
        return oldRead.promise;
      }
      return Promise.resolve(inputFor("workspace-B", { version: "2.0.0" }));
    }
  });

  const oldAttempt = action.refresh();
  setWorkspaceId("workspace-B");
  action.invalidate();
  assert.equal(oldSignal.aborted, true);
  assert.equal((await action.refresh()).status, "generated");
  oldRead.resolve(inputFor("workspace-A", { version: "1.0.0" }));

  assert.equal((await oldAttempt).status, "stale");
  assert.equal(action.state.report.snapshot.product.version, "2.0.0");
  assert.equal(action.state.notice, "诊断快照已生成。");
});

test("workspace identity mismatch is a fixed safe read failure", async () => {
  const { action } = makeAction({
    readSnapshot: () => Promise.resolve(inputFor("another-workspace", {
      errorMessage: "glpat-secret https://private.example/?token=secret"
    }))
  });
  assert.equal((await action.refresh()).status, "failed");
  assert.equal(action.state.report, null);
  assert.equal(action.state.notice, "诊断快照读取失败；原快照仍保留（如有），可重试。");
  assert.doesNotMatch(action.state.notice, /glpat-secret|private\.example|secret/);
});

test("snapshot generation failures use a fixed message and preserve any prior report", async () => {
  let failGeneration = false;
  const workspaceId = "workspace-A";
  const action = createDiagnosticReportAction({
    getWorkspaceId: () => workspaceId,
    isControlAvailable: () => true,
    readSnapshot: () => Promise.resolve(inputFor(workspaceId)),
    generate: (value) => {
      if (failGeneration) throw new Error("glpat-secret");
      return generateDiagnosticReport(value);
    }
  });
  assert.equal((await action.refresh()).status, "generated");
  const previous = action.state.report;
  failGeneration = true;

  assert.equal((await action.refresh()).status, "failed");
  assert.equal(action.state.report, previous);
  assert.equal(action.state.notice, "诊断快照生成失败；原快照仍保留（如有），可重试。");
  assert.doesNotMatch(action.state.notice, /glpat-secret/);
});

test("same-workspace refresh failure preserves the prior report and does not expose error text", async () => {
  let reads = 0;
  const { action } = makeAction({
    readSnapshot: () => {
      reads += 1;
      return reads === 1
        ? Promise.resolve(inputFor("workspace-A", { errorMessage: "ghp-never-export-this" }))
        : Promise.reject(new Error("glpat-hidden https://private.example/?token=hidden"));
    }
  });
  assert.equal((await action.refresh()).status, "generated");
  const previous = action.state.report;
  assert.equal(previous.snapshot.generated_at, "2026-10-12T10:00:00Z");
  assert.doesNotMatch(previous.html, /private-repository|ghp-never-export-this/);

  assert.equal((await action.refresh()).status, "failed");
  assert.equal(action.state.report, previous);
  assert.equal(action.state.report.snapshot.generated_at, "2026-10-12T10:00:00Z");
  assert.equal(action.state.notice, "诊断快照读取失败；原快照仍保留（如有），可重试。");
  assert.doesNotMatch(JSON.stringify(action.state), /glpat-hidden|private\.example|token=hidden/);
});

test("temporary control unavailability retains the same-workspace report for offline preview and save", async () => {
  let controlAvailable = true;
  const action = createDiagnosticReportAction({
    getWorkspaceId: () => "workspace-A",
    isControlAvailable: () => controlAvailable,
    readSnapshot: () => Promise.resolve(inputFor("workspace-A")),
    save: () => Promise.resolve({ status: "downloaded" })
  });
  assert.equal((await action.refresh()).status, "generated");
  const report = action.state.report;
  controlAvailable = false;

  assert.equal((await action.refresh()).status, "blocked");
  assert.equal(action.state.report, report);
  assert.equal((await action.save()).status, "downloaded");
  assert.equal(action.state.report, report);
  assert.equal(action.state.notice, "已交给浏览器下载；请检查下载结果。");
});

test("save receives the frozen report HTML artifact and ignores later input changes", async () => {
  const saveResult = deferred();
  const input = inputFor("workspace-A", { errorMessage: "pat-private" });
  let artifact;
  const { action } = makeAction({
    readSnapshot: () => Promise.resolve(input),
    save: (value) => { artifact = value; return saveResult.promise; }
  });
  assert.equal((await action.refresh()).status, "generated");
  const report = action.state.report;
  const pendingSave = action.save();
  input.capabilities.app_version = "9.9.9";

  assert.equal(artifact.format, "html");
  assert.equal(artifact.filename, "project-health-diagnostics.html");
  assert.equal(artifact.content, report.html);
  assert.equal(Object.isFrozen(artifact), true);
  assert.equal(Object.isFrozen(report.snapshot), true);
  assert.equal((await action.save()).status, "blocked");
  saveResult.resolve({ status: "saved", message: "glpat-secret leaked by bridge" });

  assert.equal((await pendingSave).status, "saved");
  assert.equal(action.state.notice, "报告已由桌面应用保存。");
  assert.doesNotMatch(action.state.notice + artifact.content, /glpat-secret|pat-private/);
});

test("cancelled and failed saves report safe outcomes without bridge messages", async () => {
  for (const result of [
    { status: "cancelled", message: "PAT should not appear" },
    { status: "failed", message: "https://private.example/?session=secret" }
  ]) {
    const { action } = makeAction({
      save: () => Promise.resolve(result)
    });
    await action.refresh();
    assert.equal((await action.save()).status, result.status);
    assert.doesNotMatch(action.state.notice, /PAT|private\.example|session=secret/);
    assert.equal(action.state.notice, result.status === "cancelled" ? "已取消保存。" : "报告保存失败，请重试。");
  }

  const { action } = makeAction({ save: () => { throw new Error("ghp-secret"); } });
  await action.refresh();
  assert.equal((await action.save()).status, "failed");
  assert.equal(action.state.notice, "报告保存失败，请重试。");
  assert.doesNotMatch(action.state.notice, /ghp-secret/);
});

test("an unready pywebview bridge is passed as an explicit empty object and does not browser-fallback", async () => {
  let receivedBridge;
  const artifact = { format: "html", filename: "diagnostics.html", content: "<html></html>" };
  const result = await saveDiagnosticHtmlArtifact(artifact, {
    windowObject: { pywebview: {} },
    save: async (value, options) => {
      assert.equal(value, artifact);
      receivedBridge = options.bridge;
      return { status: "failed" };
    }
  });
  assert.deepEqual(receivedBridge, {});
  assert.equal(result.status, "failed");

  const realResult = await saveDiagnosticHtmlArtifact(artifact, {
    windowObject: { pywebview: {} }
  });
  assert.equal(realResult.status, "failed");
  assert.equal(realResult.message, "当前桌面版本不支持报告保存，请使用本轮新包。");
});

test("unmount invalidates an unresolved response without publishing late state", async () => {
  const read = deferred();
  const states = [];
  const { action } = makeAction({
    readSnapshot: () => read.promise,
    onState: (state) => states.push(state)
  });
  const pending = action.refresh();
  const stateCountAtUnmount = states.length;
  action.dispose();
  read.resolve(inputFor("workspace-A", { version: "late" }));

  assert.equal((await pending).status, "stale");
  assert.equal(states.length, stateCountAtUnmount + 1);
  assert.equal(action.state.report, null);
  assert.equal(action.state.reading, false);
});
