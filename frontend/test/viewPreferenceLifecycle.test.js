import assert from "node:assert/strict";
import test from "node:test";

import {
  createViewPreferenceRestoreLifecycle,
  mergeChangedViewPreferences,
  matchRunIdentity,
  restorablePeriodRange
} from "../src/viewPreferenceLifecycle.js";
import { loadViewPreferences, saveViewPreferences } from "../src/viewPreferences.js";

const WORKSPACE_A = `workspace-${"a".repeat(64)}`;
const WORKSPACE_B = `workspace-${"b".repeat(64)}`;

test("workspace changes and user actions invalidate pending restoration tokens", async () => {
  const lifecycle = createViewPreferenceRestoreLifecycle();
  let releaseDelayedResponse;
  const delayedResponse = new Promise((resolve) => {
    releaseDelayedResponse = resolve;
  });
  const startup = lifecycle.begin();
  assert.equal(lifecycle.isCurrent(startup), true);

  lifecycle.noteUserAction();
  const workspaceToken = lifecycle.begin(WORKSPACE_A);
  assert.equal(lifecycle.isCurrent(startup), false);
  assert.equal(lifecycle.isCurrent(workspaceToken), true);

  const switchedWorkspace = lifecycle.begin(WORKSPACE_B);
  assert.equal(lifecycle.isCurrent(workspaceToken), false);
  assert.equal(lifecycle.isCurrent(switchedWorkspace), true);

  const delayed = delayedResponse.then(() => lifecycle.isCurrent(workspaceToken));
  releaseDelayedResponse();
  assert.equal(await delayed, false);
});

test("manual navigation blocks preference restore but still binds the current workspace", () => {
  const lifecycle = createViewPreferenceRestoreLifecycle();
  const bootstrap = lifecycle.begin();
  lifecycle.noteUserAction();

  assert.equal(lifecycle.isCurrent(bootstrap), false);
  assert.equal(lifecycle.isCurrentRequest(bootstrap), true);

  const bound = lifecycle.bindWorkspace(bootstrap, WORKSPACE_A);
  assert.equal(bound?.workspaceId, WORKSPACE_A);
  assert.equal(lifecycle.isCurrentRequest(bound), true);
  assert.equal(lifecycle.isCurrent(bound), false);

  const storedPreferences = {
    runIdentity: "[\"repository-a\",\"run-1\"]",
    periodRange: { startPeriod: "2025-01", endPeriod: "2025-04" },
    view: "workspace",
    tab: "data",
    search: "saved query"
  };
  const current = {
    ...storedPreferences,
    view: "guide"
  };
  const values = new Map();
  const storage = {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
    removeItem: (key) => values.delete(key)
  };
  assert.equal(saveViewPreferences(WORKSPACE_A, storedPreferences, storage), true);
  const merged = mergeChangedViewPreferences(
    loadViewPreferences(WORKSPACE_A, storage),
    current,
    new Set(["view"])
  );
  assert.equal(saveViewPreferences(WORKSPACE_A, merged, storage), true);
  assert.deepEqual(loadViewPreferences(WORKSPACE_A, storage), {
    ...storedPreferences,
    view: "guide"
  });
  assert.equal(lifecycle.finishRequest(bound), true);
  assert.equal(lifecycle.isCurrentRequest(bound), false);
});

test("cancelled or superseded workspace requests cannot bind a late workspace ID", () => {
  const lifecycle = createViewPreferenceRestoreLifecycle();
  const cancelled = lifecycle.begin();
  lifecycle.cancel();
  assert.equal(lifecycle.bindWorkspace(cancelled, WORKSPACE_A), null);

  const superseded = lifecycle.begin();
  lifecycle.begin(WORKSPACE_B);
  assert.equal(lifecycle.bindWorkspace(superseded, WORKSPACE_A), null);
});

test("a later navigation invalidates a delayed run-open intent", () => {
  const lifecycle = createViewPreferenceRestoreLifecycle();
  lifecycle.noteUserAction();
  const openRunIntent = lifecycle.interactionToken();

  assert.equal(lifecycle.isCurrentInteraction(openRunIntent), true);

  lifecycle.noteUserAction();
  assert.equal(lifecycle.isCurrentInteraction(openRunIntent), false);
});

test("invalid workspace IDs cannot open a restore lifecycle", () => {
  const lifecycle = createViewPreferenceRestoreLifecycle();
  assert.equal(lifecycle.begin("workspace-not-trusted"), null);
  assert.equal(lifecycle.begin(`workspace-${"A".repeat(64)}`), null);
});

test("finish and unmount cancellation make restore tokens unusable", () => {
  const lifecycle = createViewPreferenceRestoreLifecycle();
  const finished = lifecycle.begin(WORKSPACE_A);
  assert.equal(lifecycle.finish(finished), true);
  assert.equal(lifecycle.isCurrent(finished), false);
  assert.equal(lifecycle.finish(finished), false);

  const cancelled = lifecycle.begin(WORKSPACE_A);
  lifecycle.cancel();
  assert.equal(lifecycle.isCurrent(cancelled), false);
});

test("run restoration requires one exact identity from the loaded list", () => {
  const runs = [
    { key: "[\"repository-a\",\"run-1\"]", repo: "group/project", instance: "https://gitlab.com" },
    { key: "[\"repository-b\",\"run-1\"]", repo: "group/project", instance: "https://gitlab.example.test/git" }
  ];
  const identityOf = (run) => run.key;
  assert.equal(matchRunIdentity(runs, runs[1].key, identityOf), runs[1]);
  assert.equal(matchRunIdentity(runs, "group/project::run-1", identityOf), null);
  assert.equal(matchRunIdentity([...runs, runs[1]], runs[1].key, identityOf), null);
});

test("stored month ranges restore only when both endpoint months remain available", () => {
  const periods = ["2025-01", "2025-02", "2025-04"];
  assert.deepEqual(restorablePeriodRange({ startPeriod: "2025-02", endPeriod: "2025-04" }, periods), {
    startPeriod: "2025-02",
    endPeriod: "2025-04"
  });
  assert.deepEqual(restorablePeriodRange({ startPeriod: "2025-01", endPeriod: "2025-04" }, periods), {
    startPeriod: "",
    endPeriod: ""
  });
  assert.deepEqual(restorablePeriodRange({ startPeriod: "", endPeriod: "" }, []), {
    startPeriod: "",
    endPeriod: ""
  });
  assert.equal(restorablePeriodRange({ startPeriod: "2025-03", endPeriod: "2025-04" }, periods), null);
  assert.equal(restorablePeriodRange({ startPeriod: "2025-04", endPeriod: "2025-02" }, periods), null);
  assert.equal(restorablePeriodRange({ startPeriod: "2025-2", endPeriod: "2025-04" }, periods), null);
});
