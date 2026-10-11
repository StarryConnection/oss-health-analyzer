import assert from "node:assert/strict";
import test from "node:test";
import {
  COMPARISON_ITEM_LIMIT,
  COMPARISON_LOAD_CONCURRENCY,
  createComparisonLoader
} from "../src/comparisonLoader.js";
import { runIdentity } from "../src/workspace.js";

function makeRun(index, { v2 = false, repositoryId = `repository-${index}` } = {}) {
  return v2
    ? {
        schema_version: 2,
        repository_identity: {
          platform: "gitlab",
          instance_url: "https://gitlab.example.invalid/team",
          remote_id: String(index),
          path: `group/project-${index}`,
          visibility: "private",
          repository_id: repositoryId
        },
        repo: `group/project-${index}`,
        source_run_id: `run-${index}`
      }
    : {
        schema_version: 1,
        repo: `owner/project-${index}`,
        source_run_id: `run-${index}`
      };
}

function makeSnapshot(run, { startPeriod = "", endPeriod = "" } = {}) {
  const isV2 = run.schema_version === 2;
  const identity = isV2 ? { ...run.repository_identity } : null;
  const documentIdentity = isV2
    ? { schema_version: 2, repository_identity: { ...run.repository_identity } }
    : { schema_version: 1 };
  return {
    schemaVersion: isV2 ? 2 : 1,
    repositoryIdentity: identity,
    repo: run.repo,
    runId: run.source_run_id,
    startPeriod,
    endPeriod,
    summary: {
      ...documentIdentity,
      repo: run.repo,
      source_run_id: run.source_run_id
    },
    metrics: {
      ...documentIdentity,
      repo: run.repo,
      source_run_id: run.source_run_id,
      items: []
    },
    coverage: {
      ...documentIdentity,
      version: isV2 ? 2 : 1,
      repo: run.repo,
      source_run_id: run.source_run_id,
      status: "unknown",
      requested_window: null,
      periods: []
    },
    health: null,
    healthExplanation: null,
    calibratedHealth: null,
    calibratedExplanation: null
  };
}

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((resolvePromise, rejectPromise) => {
    resolve = resolvePromise;
    reject = rejectPromise;
  });
  return { promise, resolve, reject };
}

async function flush() {
  await new Promise((resolve) => setImmediate(resolve));
}

test("loads items out of order with a bounded pool and the frozen window", async () => {
  const runs = [makeRun(1), makeRun(2, { v2: true }), makeRun(3), makeRun(4, { v2: true })];
  const requests = new Map();
  let active = 0;
  let peak = 0;
  const loader = createComparisonLoader({
    loadSnapshot(run, options) {
      active += 1;
      peak = Math.max(peak, active);
      const gate = deferred();
      requests.set(runIdentity(run), { ...gate, run, options });
      return gate.promise.finally(() => { active -= 1; });
    }
  });

  const completion = loader.load(runs, {
    workspaceId: "workspace-a",
    startPeriod: "2025-01",
    endPeriod: "2025-03"
  });
  assert.equal(requests.size, COMPARISON_LOAD_CONCURRENCY);
  assert.deepEqual(loader.state.items.map((item) => item.status), ["loading", "loading", "idle", "idle"]);
  for (const request of requests.values()) {
    assert.equal(request.options.startPeriod, "2025-01");
    assert.equal(request.options.endPeriod, "2025-03");
    assert.equal(request.options.signal.aborted, false);
  }

  const firstIdentity = runIdentity(runs[0]);
  requests.get(firstIdentity).resolve(makeSnapshot(runs[0], {
    startPeriod: "2025-01",
    endPeriod: "2025-03"
  }));
  await flush();
  assert.equal(requests.size, 3);
  requests.get(runIdentity(runs[2])).resolve(makeSnapshot(runs[2], {
    startPeriod: "2025-01",
    endPeriod: "2025-03"
  }));
  requests.get(runIdentity(runs[1])).resolve(makeSnapshot(runs[1], {
    startPeriod: "2025-01",
    endPeriod: "2025-03"
  }));
  await flush();
  assert.equal(requests.size, 4);
  requests.get(runIdentity(runs[3])).resolve(makeSnapshot(runs[3], {
    startPeriod: "2025-01",
    endPeriod: "2025-03"
  }));

  assert.equal((await completion).status, "completed");
  assert.equal(peak, COMPARISON_LOAD_CONCURRENCY);
  assert.deepEqual(loader.state.items.map((item) => item.status), ["success", "success", "success", "success"]);
  assert.equal(loader.state.items[1].snapshot.schemaVersion, 2);
  assert.equal(loader.state.items[1].snapshot.health, null);
});

test("isolates 403 and missing-file failures and retries only the selected item", async () => {
  const runs = [makeRun(1), makeRun(2), makeRun(3), makeRun(4)];
  const attempts = new Map();
  const loader = createComparisonLoader({
    async loadSnapshot(run, options) {
      const key = runIdentity(run);
      const attempt = (attempts.get(key) || 0) + 1;
      attempts.set(key, attempt);
      if (key === runIdentity(runs[0]) && attempt === 1) {
        const error = new Error("do not expose synthetic-session-token");
        error.status = 403;
        error.code = "session_forbidden";
        throw error;
      }
      if (key === runIdentity(runs[2])) {
        const error = new Error("missing local result file");
        error.status = 404;
        throw error;
      }
      return makeSnapshot(run, options);
    }
  });

  assert.equal((await loader.load(runs, { workspaceId: "workspace-a" })).status, "completed");
  const [forbidden, success, missing, otherSuccess] = loader.state.items;
  assert.equal(forbidden.status, "error");
  assert.equal(forbidden.error.status, 403);
  assert.match(forbidden.error.message, /403/);
  assert.doesNotMatch(forbidden.error.message, /synthetic-session-token/);
  assert.equal(success.status, "success");
  assert.equal(missing.status, "error");
  assert.equal(missing.error.status, 404);
  assert.match(missing.error.message, /缺少/);
  assert.equal(otherSuccess.status, "success");

  const retryResult = await loader.retry(forbidden.runIdentity);
  assert.equal(retryResult.status, "success");
  assert.deepEqual([...attempts.values()], [2, 1, 1, 1]);
  assert.deepEqual(loader.state.items.map((item) => item.status), ["success", "success", "error", "success"]);
  assert.equal((await loader.retry(success.runIdentity)).status, "blocked");
});

test("scope replacement aborts old reads and ignores their late results", async () => {
  const oldRun = makeRun(1, { v2: true });
  const newRun = makeRun(2, { v2: true });
  const requests = [];
  const loader = createComparisonLoader({
    loadSnapshot(run, options) {
      const gate = deferred();
      requests.push({ gate, run, options });
      return gate.promise;
    }
  });

  const oldLoad = loader.load([oldRun], {
    workspaceId: "workspace-old",
    startPeriod: "2025-01",
    endPeriod: "2025-02"
  });
  const oldRequest = requests[0];
  const newLoad = loader.load([newRun], {
    workspaceId: "workspace-new",
    startPeriod: "2025-03",
    endPeriod: "2025-04"
  });
  const newRequest = requests[1];

  assert.equal(oldRequest.options.signal.aborted, true);
  assert.equal(newRequest.options.signal.aborted, false);
  assert.equal(newRequest.options.startPeriod, "2025-03");
  newRequest.gate.resolve(makeSnapshot(newRun, {
    startPeriod: "2025-03",
    endPeriod: "2025-04"
  }));
  assert.equal((await newLoad).status, "completed");
  assert.equal(loader.state.workspaceId, "workspace-new");
  assert.equal(loader.state.items[0].runIdentity, runIdentity(newRun));
  assert.equal(loader.state.items[0].status, "success");

  oldRequest.gate.resolve(makeSnapshot(oldRun, {
    startPeriod: "2025-01",
    endPeriod: "2025-02"
  }));
  assert.equal((await oldLoad).status, "stale");
  assert.equal(loader.state.items[0].runIdentity, runIdentity(newRun));
  assert.equal(loader.state.items[0].snapshot.repo, newRun.repo);
});

test("invalidate cancels active reads and clears prior successful snapshots", async () => {
  const run = makeRun(1);
  let pending;
  let reads = 0;
  const loader = createComparisonLoader({
    loadSnapshot(value, options) {
      reads += 1;
      if (reads === 1) {
        pending = { gate: deferred(), options, value };
        return pending.gate.promise;
      }
      return makeSnapshot(value, options);
    }
  });
  const completion = loader.load([run], { workspaceId: "workspace-a" });
  loader.invalidate();
  assert.equal(pending.options.signal.aborted, true);
  assert.deepEqual(loader.state.items.map((item) => item.status), ["idle"]);
  assert.equal(loader.state.items[0].snapshot, null);
  pending.gate.resolve(makeSnapshot(run));
  assert.equal((await completion).status, "stale");
  assert.equal(loader.state.items[0].status, "idle");

  assert.equal((await loader.load([run], { workspaceId: "workspace-a" })).status, "completed");
  assert.equal(loader.state.items[0].status, "success");
  loader.invalidate();
  assert.equal(loader.state.items[0].snapshot, null);
});

test("dispose aborts active reads and releases all snapshots", async () => {
  const run = makeRun(1);
  let request;
  const loader = createComparisonLoader({
    loadSnapshot(value, options) {
      request = { gate: deferred(), options, value };
      return request.gate.promise;
    }
  });
  const completion = loader.load([run], { workspaceId: "workspace-a" });
  loader.dispose();
  assert.equal(request.options.signal.aborted, true);
  assert.equal(loader.state.items.length, 0);
  request.gate.resolve(makeSnapshot(run));
  assert.equal((await completion).status, "stale");
  assert.equal(loader.state.items.length, 0);
});

test("rejects invalid selections and snapshots from a different run or window", async () => {
  const first = makeRun(1, { v2: true });
  const sameRunIdOtherRepository = makeRun(1, { v2: true, repositoryId: "repository-other" });
  const overLimit = Array.from({ length: COMPARISON_ITEM_LIMIT + 1 }, (_, index) => makeRun(index));
  const loader = createComparisonLoader({
    async loadSnapshot(run, options) {
      return makeSnapshot(run, { ...options, endPeriod: "2025-12" });
    }
  });

  assert.equal((await loader.load(overLimit)).status, "invalid");
  assert.equal(loader.state.items.length, 0);
  assert.equal((await loader.load([first, first])).status, "invalid");
  assert.equal(loader.state.items.length, 0);
  assert.equal((await loader.load([first], {
    workspaceId: "workspace-a",
    startPeriod: "2025-01",
    endPeriod: "2025-06"
  })).status, "completed");
  assert.equal(loader.state.items[0].status, "error");
  assert.equal(loader.state.items[0].error.code, "snapshot_identity_mismatch");
  assert.equal(loader.state.items[0].snapshot, null);

  const invalidIdentityLoader = createComparisonLoader({
    async loadSnapshot(_run, options) {
      return makeSnapshot(first, options);
    }
  });
  assert.equal((await invalidIdentityLoader.load([sameRunIdOtherRepository], {
    workspaceId: "workspace-a"
  })).status, "completed");
  assert.equal(invalidIdentityLoader.state.items[0].status, "error");
  assert.equal(invalidIdentityLoader.state.items[0].error.code, "snapshot_identity_mismatch");
});

test("changing only the month window starts a clean read with no prior snapshot", async () => {
  const run = makeRun(1);
  const windows = [];
  const loader = createComparisonLoader({
    async loadSnapshot(value, options) {
      windows.push([options.startPeriod, options.endPeriod]);
      return makeSnapshot(value, options);
    }
  });
  await loader.load([run], { workspaceId: "workspace-a", startPeriod: "2025-01", endPeriod: "2025-02" });
  const previousSnapshot = loader.state.items[0].snapshot;
  await loader.load([run], { workspaceId: "workspace-a", startPeriod: "2025-02", endPeriod: "2025-03" });
  assert.deepEqual(windows, [["2025-01", "2025-02"], ["2025-02", "2025-03"]]);
  assert.notEqual(loader.state.items[0].snapshot, previousSnapshot);
  assert.equal(loader.state.items[0].snapshot.startPeriod, "2025-02");
});
