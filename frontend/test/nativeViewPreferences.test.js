import assert from "node:assert/strict";
import test from "node:test";

import { createNativeViewPreferences } from "../src/nativeViewPreferences.js";
import {
  createViewPreferenceRestoreLifecycle,
  mergeChangedViewPreferences
} from "../src/viewPreferenceLifecycle.js";
import { defaultViewPreferences } from "../src/viewPreferences.js";

const WORKSPACE_A = `workspace-${"a".repeat(64)}`;
const WORKSPACE_B = `workspace-${"b".repeat(64)}`;

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((accept, fail) => {
    resolve = accept;
    reject = fail;
  });
  return { promise, resolve, reject };
}

function memoryStorage() {
  const values = new Map();
  const calls = { get: 0, set: 0, remove: 0 };
  return {
    calls,
    values,
    getItem(key) {
      calls.get += 1;
      return values.get(key) ?? null;
    },
    setItem(key, value) {
      calls.set += 1;
      values.set(key, String(value));
    },
    removeItem(key) {
      calls.remove += 1;
      values.delete(key);
    }
  };
}

test("native preferences wait for pywebviewready and normalize only the matching v1 payload", async () => {
  const windowObject = new EventTarget();
  windowObject.pywebview = null;
  const storage = memoryStorage();
  const savedPayload = {
    version: 1,
    workspaceId: WORKSPACE_A,
    runIdentity: "[\"repository-a\",\"run-1\"]",
    periodRange: { startPeriod: "2025-01", endPeriod: "2025-03" },
    view: "workspace",
    tab: "diagnostics",
    search: "repo query",
    ignored: "must not escape normalization"
  };
  let calls = 0;
  const adapter = createNativeViewPreferences({
    windowObject,
    browserStorage: storage,
    bridgeReadyTimeoutMs: 100
  });
  const pending = adapter.load(WORKSPACE_A);
  setTimeout(() => {
    windowObject.pywebview = {
      api: {
        async load_view_preferences(workspaceId) {
          calls += 1;
          assert.equal(workspaceId, WORKSPACE_A);
          return { status: "loaded", preferences: savedPayload };
        }
      }
    };
    windowObject.dispatchEvent(new Event("pywebviewready"));
  }, 5);

  assert.deepEqual(await pending, {
    status: "loaded",
    workspaceId: WORKSPACE_A,
    preferences: {
      runIdentity: "[\"repository-a\",\"run-1\"]",
      periodRange: { startPeriod: "2025-01", endPeriod: "2025-03" },
      view: "workspace",
      tab: "diagnostics",
      search: "repo query"
    }
  });
  assert.equal(calls, 1);
  assert.deepEqual(storage.calls, { get: 0, set: 0, remove: 0 });

  const badPayloadAdapter = createNativeViewPreferences({
    windowObject: {
      pywebview: {
        api: { async load_view_preferences() {
          return {
            status: "loaded",
            preferences: { ...savedPayload, workspaceId: WORKSPACE_B, version: 0 }
          };
        } }
      }
    },
    browserStorage: storage
  });
  assert.deepEqual((await badPayloadAdapter.load(WORKSPACE_A)).preferences, defaultViewPreferences());
  assert.deepEqual(storage.calls, { get: 0, set: 0, remove: 0 });
});

test("WebView2 waits for native preferences without touching browser storage", async () => {
  const windowObject = new EventTarget();
  windowObject.chrome = { webview: {} };
  windowObject.pywebview = { api: {} };
  const storage = memoryStorage();
  const adapter = createNativeViewPreferences({ windowObject, browserStorage: storage });
  const pending = adapter.load(WORKSPACE_A);
  await Promise.resolve();
  assert.deepEqual(storage.calls, { get: 0, set: 0, remove: 0 });
  windowObject.pywebview.api = {
    load_view_preferences: async () => ({ status: "loaded", preferences: null }),
    save_view_preferences: async () => ({ status: "saved" }),
    clear_view_preferences: async () => ({ status: "cleared" })
  };
  windowObject.dispatchEvent(new Event("pywebviewready"));
  assert.equal((await pending).status, "loaded");
  assert.equal((await adapter.save(WORKSPACE_A, { view: "guide" })).status, "saved");
  assert.deepEqual(storage.calls, { get: 0, set: 0, remove: 0 });
});

test("a late native bridge replaces a previously detected browser backend", async () => {
  const windowObject = new EventTarget();
  const storage = memoryStorage();
  const adapter = createNativeViewPreferences({ windowObject, browserStorage: storage, bridgeReadyTimeoutMs: 1 });
  assert.equal((await adapter.load(WORKSPACE_A)).status, "loaded");
  let nativeWrites = 0;
  windowObject.pywebview = { api: {
    load_view_preferences: async () => ({ status: "loaded", preferences: null }),
    save_view_preferences: async () => { nativeWrites += 1; return { status: "saved" }; },
    clear_view_preferences: async () => ({ status: "cleared" })
  } };
  assert.equal((await adapter.save(WORKSPACE_A, { view: "guide" })).status, "saved");
  assert.equal(nativeWrites, 1);
  assert.equal(storage.calls.set, 0);
});

test("manual changes during asynchronous native load win and merge into the loaded baseline", async () => {
  const loadResult = deferred();
  let persisted = null;
  const api = {
    load_view_preferences: () => loadResult.promise,
    async save_view_preferences(workspaceId, payload) {
      persisted = { workspaceId, ...payload };
      return { status: "saved" };
    }
  };
  const adapter = createNativeViewPreferences({ windowObject: { pywebview: { api } } });
  const lifecycle = createViewPreferenceRestoreLifecycle();
  const bootstrap = lifecycle.begin();
  const token = lifecycle.bindWorkspace(bootstrap, WORKSPACE_A);
  const pendingLoad = adapter.load(WORKSPACE_A);
  const savedPreferences = {
    version: 1,
    workspaceId: WORKSPACE_A,
    runIdentity: "[\"repository-a\",\"run-1\"]",
    periodRange: { startPeriod: "2025-01", endPeriod: "2025-04" },
    view: "workspace",
    tab: "data",
    search: "stored search"
  };

  lifecycle.noteUserAction();
  const resultPromise = pendingLoad;
  loadResult.resolve({ status: "loaded", preferences: savedPreferences });
  const loaded = await resultPromise;
  assert.equal(lifecycle.isCurrentRequest(token), true);
  assert.equal(lifecycle.isCurrent(token), false);

  const current = { ...loaded.preferences, view: "guide" };
  const merged = mergeChangedViewPreferences(
    loaded.preferences,
    current,
    new Set(["view"])
  );
  assert.equal((await adapter.save(WORKSPACE_A, merged)).status, "saved");
  assert.deepEqual(persisted, {
    ...savedPreferences,
    view: "guide"
  });
});

test("native save and clear operations are serialized in caller order", async () => {
  const firstSave = deferred();
  const firstSaveStarted = deferred();
  const calls = [];
  let persisted = null;
  const adapter = createNativeViewPreferences({
    windowObject: {
      pywebview: {
        api: {
          async save_view_preferences(workspaceId, payload) {
            calls.push(`save-start:${payload.search}`);
            if (payload.search === "first") {
              firstSaveStarted.resolve();
              await firstSave.promise;
            }
            persisted = { workspaceId, ...payload };
            calls.push(`save-end:${payload.search}`);
            return { status: "saved" };
          },
          async clear_view_preferences(workspaceId) {
            calls.push("clear");
            persisted = null;
            assert.equal(workspaceId, WORKSPACE_A);
            return { status: "cleared" };
          }
        }
      }
    }
  });

  const earlySave = adapter.save(WORKSPACE_A, { view: "workspace", search: "first" });
  const reset = adapter.clear(WORKSPACE_A);
  const laterSave = adapter.save(WORKSPACE_A, { view: "guide", search: "after reset" });
  await firstSaveStarted.promise;
  assert.deepEqual(calls, ["save-start:first"]);
  firstSave.resolve();

  assert.deepEqual(await Promise.all([earlySave, reset, laterSave]), [
    { status: "saved", workspaceId: WORKSPACE_A },
    { status: "cleared", workspaceId: WORKSPACE_A },
    { status: "saved", workspaceId: WORKSPACE_A }
  ]);
  assert.deepEqual(calls, [
    "save-start:first",
    "save-end:first",
    "clear",
    "save-start:after reset",
    "save-end:after reset"
  ]);
  assert.equal(persisted.search, "after reset");
});

test("late workspace load success and failure remain scoped to the old request", async () => {
  for (const lateFailure of [false, true]) {
    const response = deferred();
    const adapter = createNativeViewPreferences({
      windowObject: {
        pywebview: {
          api: { load_view_preferences: () => response.promise }
        }
      }
    });
    const lifecycle = createViewPreferenceRestoreLifecycle();
    const tokenA = lifecycle.bindWorkspace(lifecycle.begin(), WORKSPACE_A);
    const pending = adapter.load(WORKSPACE_A);
    lifecycle.begin(WORKSPACE_B);
    if (lateFailure) {
      response.reject(new Error("upstream error detail must be hidden"));
    } else {
      response.resolve({
        status: "loaded",
        preferences: { version: 1, workspaceId: WORKSPACE_A, view: "guide" }
      });
    }

    const result = await pending;
    assert.equal(lifecycle.isCurrentRequest(tokenA), false);
    assert.equal(result.workspaceId, WORKSPACE_A);
    assert.equal(result.status, lateFailure ? "failed" : "loaded");
    if (lateFailure) {
      assert.doesNotMatch(result.message, /upstream|error detail/);
    }
  }
});

test("a present but failed native bridge never falls back to browser storage", async () => {
  const storage = memoryStorage();
  const adapter = createNativeViewPreferences({
    windowObject: {
      pywebview: {
        api: {
          async load_view_preferences() { throw new Error("private failure"); },
          async save_view_preferences() { throw new Error("private failure"); },
          async clear_view_preferences() { throw new Error("private failure"); }
        }
      }
    },
    browserStorage: storage
  });

  assert.equal((await adapter.load(WORKSPACE_A)).status, "failed");
  assert.equal((await adapter.save(WORKSPACE_A, { view: "guide" })).status, "failed");
  assert.equal((await adapter.clear(WORKSPACE_A)).status, "failed");
  assert.deepEqual(storage.calls, { get: 0, set: 0, remove: 0 });
});

test("an absent pywebview bridge keeps browser preferences in localStorage", async () => {
  const storage = memoryStorage();
  const adapter = createNativeViewPreferences({
    windowObject: new EventTarget(),
    browserStorage: storage,
    bridgeReadyTimeoutMs: 1
  });
  assert.equal((await adapter.save(WORKSPACE_A, { view: "guide" })).status, "saved");
  assert.equal((await adapter.load(WORKSPACE_A)).preferences.view, "guide");
  assert.equal((await adapter.clear(WORKSPACE_A)).status, "cleared");
  assert.deepEqual(storage.calls, { get: 1, set: 1, remove: 1 });
});
