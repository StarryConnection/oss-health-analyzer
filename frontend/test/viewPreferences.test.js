import assert from "node:assert/strict";
import test from "node:test";

import {
  clearViewPreferences,
  defaultViewPreferences,
  loadViewPreferences,
  normalizeViewPreferences,
  saveViewPreferences,
  VIEW_PREFERENCES_VERSION
} from "../src/viewPreferences.js";
import { repositoryRunKey, runIdentity } from "../src/workspace.js";

const WORKSPACE_A = `workspace-${"a".repeat(64)}`;
const WORKSPACE_B = `workspace-${"b".repeat(64)}`;

function createMemoryStorage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem(key) {
      return values.has(key) ? values.get(key) : null;
    },
    setItem(key, value) {
      values.set(key, String(value));
    },
    removeItem(key) {
      values.delete(key);
    },
    values
  };
}

function keyFor(workspaceId) {
  return `project-health-dashboard-view-preferences:${workspaceId}`;
}

test("comparison navigation persists only in the trusted workspace scope", () => {
  const storage = createMemoryStorage();
  assert.equal(saveViewPreferences(WORKSPACE_A,{view:"comparison"},storage),true);
  assert.equal(loadViewPreferences(WORKSPACE_A,storage).view,"comparison");
  assert.equal(saveViewPreferences(WORKSPACE_A,{view:"proposal"},storage),true);
  assert.equal(loadViewPreferences(WORKSPACE_A,storage).view,"proposal");
  assert.equal(loadViewPreferences(WORKSPACE_B,storage).view,"dashboard");
  assert.equal(normalizeViewPreferences({view:"untrusted-page"}).view,"dashboard");
});

test("versioned preferences isolate workspaces and preserve v1/v2 run identity", () => {
  const storage = createMemoryStorage();
  const v1Run = { repo: "owner/project", source_run_id: "run-001" };
  const v2Run = {
    schema_version: 2,
    repo: "group/project",
    source_run_id: "run-002",
    repository_identity: {
      platform: "gitlab",
      instance_url: "https://gitlab.example.edu/git",
      remote_id: "301",
      path: "group/project",
      visibility: "private",
      repository_id: "gitlab-0123456789abcdef"
    }
  };
  const sameNameOtherInstance = {
    ...v2Run,
    repository_identity: {
      ...v2Run.repository_identity,
      instance_url: "https://gitlab.example.net/git",
      repository_id: "gitlab-fedcba9876543210"
    }
  };

  assert.equal(saveViewPreferences(WORKSPACE_A, {
    runIdentity: runIdentity(v1Run),
    periodRange: { startPeriod: "2025-01", endPeriod: "2025-03" },
    view: "dashboard",
    tab: "data",
    search: "owner/project"
  }, storage), true);
  assert.deepEqual(loadViewPreferences(WORKSPACE_A, storage), {
    runIdentity: "owner/project::run-001",
    periodRange: { startPeriod: "2025-01", endPeriod: "2025-03" },
    view: "dashboard",
    tab: "data",
    search: "owner/project"
  });
  assert.deepEqual(loadViewPreferences(WORKSPACE_B, storage), defaultViewPreferences());

  const v2Identity = runIdentity(v2Run);
  const otherInstanceIdentity = runIdentity(sameNameOtherInstance);
  assert.equal(v2Identity, repositoryRunKey("gitlab-0123456789abcdef", "run-002"));
  assert.notEqual(v2Identity, otherInstanceIdentity);
  assert.equal(saveViewPreferences(WORKSPACE_A, {
    runIdentity: v2Identity,
    periodRange: { startPeriod: "2025-02", endPeriod: "2025-02" }
  }, storage), true);
  assert.equal(loadViewPreferences(WORKSPACE_A, storage).runIdentity, v2Identity);
  assert.equal(saveViewPreferences(WORKSPACE_B, {
    runIdentity: otherInstanceIdentity,
    periodRange: { startPeriod: "2025-02", endPeriod: "2025-02" }
  }, storage), true);
  assert.equal(loadViewPreferences(WORKSPACE_B, storage).runIdentity, otherInstanceIdentity);

  const saved = JSON.parse(storage.values.get(keyFor(WORKSPACE_A)));
  assert.deepEqual(Object.keys(saved).sort(), [
    "periodRange", "runIdentity", "search", "tab", "version", "view", "workspaceId"
  ]);
  assert.equal(saved.version, VIEW_PREFERENCES_VERSION);
});

test("default preferences are fresh values and workspace reset removes only its entry", () => {
  const firstDefault = defaultViewPreferences();
  firstDefault.periodRange.startPeriod = "2024-01";
  assert.deepEqual(defaultViewPreferences(), {
    runIdentity: "",
    periodRange: { startPeriod: "", endPeriod: "" },
    view: "dashboard",
    tab: "tasks",
    search: ""
  });

  const storage = createMemoryStorage();
  assert.equal(saveViewPreferences(WORKSPACE_A, { search: "first" }, storage), true);
  assert.equal(saveViewPreferences(WORKSPACE_B, { search: "second" }, storage), true);
  assert.equal(clearViewPreferences(WORKSPACE_A, storage), true);
  assert.deepEqual(loadViewPreferences(WORKSPACE_A, storage), defaultViewPreferences());
  assert.equal(loadViewPreferences(WORKSPACE_B, storage).search, "second");
});

test("only bounded known fields are persisted; invalid fields fall back independently", () => {
  const storage = createMemoryStorage();
  const oversizedSearch = "repo ".repeat(30);
  const value = {
    runIdentity: "C:\\Users\\secret\\data::run-1",
    month: "2025-13",
    view: "diagnostics",
    tab: "not-a-tab",
    search: oversizedSearch,
    workspacePath: "C:\\private\\project",
    token: "ghp_example_secret_value",
    session: "session-secret",
    request: { url: "https://example.invalid", headers: { Authorization: "secret" } }
  };

  assert.equal(saveViewPreferences(WORKSPACE_A, value, storage), true);
  assert.deepEqual(loadViewPreferences(WORKSPACE_A, storage), {
    ...defaultViewPreferences(),
    view: "dashboard"
  });
  const serialized = storage.values.get(keyFor(WORKSPACE_A));
  assert.doesNotMatch(serialized, /workspacePath|private\\project|ghp_example|session-secret|Authorization|example\.invalid/);
});

test("local paths are excluded from saved search while repository slugs remain usable", () => {
  const storage = createMemoryStorage();
  for (const search of ["D:\\private\\repo", "\\\\host\\share", "/private/repo", "./private", "../private", "~/private", "file:///D:/private", "look in D:/private"]) {
    assert.equal(saveViewPreferences(WORKSPACE_A, { search }, storage), true);
    assert.equal(loadViewPreferences(WORKSPACE_A, storage).search, "");
    assert.doesNotMatch(storage.values.get(keyFor(WORKSPACE_A)), /private|host|share/);
  }
  assert.equal(saveViewPreferences(WORKSPACE_A, { search: "acme/demo" }, storage), true);
  assert.equal(loadViewPreferences(WORKSPACE_A, storage).search, "acme/demo");
});

test("invalid workspace IDs are rejected without deriving identity from names or paths", () => {
  const storage = createMemoryStorage();
  for (const workspaceId of ["", " workspace-a", "workspace-abc", `workspace-${"A".repeat(64)}`, "C:\\private", "https://host/workspace"]) {
    assert.equal(saveViewPreferences(workspaceId, { search: "repo" }, storage), false);
    assert.deepEqual(loadViewPreferences(workspaceId, storage), defaultViewPreferences());
  }
  assert.equal(storage.values.size, 0);
});

test("unsupported versions, mismatched workspace IDs, corrupt and oversized JSON fall back", () => {
  const cases = [
    JSON.stringify({ version: 0, workspaceId: WORKSPACE_A, search: "old" }),
    JSON.stringify({ version: 1, workspaceId: WORKSPACE_B, search: "other" }),
    "{not-json",
    "x".repeat(4097)
  ];
  for (const serialized of cases) {
    const storage = createMemoryStorage({ [keyFor(WORKSPACE_A)]: serialized });
    assert.deepEqual(loadViewPreferences(WORKSPACE_A, storage), defaultViewPreferences());
  }
});

test("credential-looking searches and malformed identities are never retained", () => {
  const normalized = normalizeViewPreferences({
    runIdentity: "https://user:secret@example.invalid/path::run",
    periodRange: { startPeriod: "2025-05", endPeriod: "2025-06" },
    view: "workspace",
    tab: "diagnostics",
    search: "glpat-abcdefghijklmnopqr1234"
  });
  assert.deepEqual(normalized, {
    runIdentity: "",
    periodRange: { startPeriod: "2025-05", endPeriod: "2025-06" },
    view: "workspace",
    tab: "diagnostics",
    search: ""
  });

  assert.equal(normalizeViewPreferences({
    search: "a".repeat(40)
  }).search, "");
  assert.equal(normalizeViewPreferences({
    search: "gitlab-" + "a".repeat(64)
  }).search, "gitlab-" + "a".repeat(64));
  assert.equal(normalizeViewPreferences({
    runIdentity: `owner/project::${"r".repeat(241)}`
  }).runIdentity, "");
});

test("month range must be empty or a complete ordered YYYY-MM interval", () => {
  assert.deepEqual(normalizeViewPreferences({
    periodRange: { startPeriod: "2025-01", endPeriod: "2025-12" }
  }).periodRange, { startPeriod: "2025-01", endPeriod: "2025-12" });
  for (const periodRange of [
    { startPeriod: "", endPeriod: "2025-01" },
    { startPeriod: "2025-02", endPeriod: "2025-01" },
    { startPeriod: "2025-00", endPeriod: "2025-01" },
    { startPeriod: "2025-01", endPeriod: null }
  ]) {
    assert.deepEqual(normalizeViewPreferences({ periodRange }).periodRange, {
      startPeriod: "",
      endPeriod: ""
    });
  }
});

test("disabled storage and read/write/clear failures are caught with stable fallback", () => {
  assert.deepEqual(loadViewPreferences(WORKSPACE_A, null), defaultViewPreferences());
  assert.equal(saveViewPreferences(WORKSPACE_A, { search: "new" }, null), false);
  assert.equal(clearViewPreferences(WORKSPACE_A, null), false);

  const readFailure = {
    getItem() { throw new Error("blocked"); },
    setItem() { throw new Error("blocked"); },
    removeItem() { throw new Error("blocked"); }
  };
  assert.deepEqual(loadViewPreferences(WORKSPACE_A, readFailure), defaultViewPreferences());
  assert.equal(saveViewPreferences(WORKSPACE_A, { search: "new" }, readFailure), false);
  assert.equal(clearViewPreferences(WORKSPACE_A, readFailure), false);

  const storage = createMemoryStorage();
  assert.equal(saveViewPreferences(WORKSPACE_A, { search: "previous" }, storage), true);
  const writeFailure = {
    getItem: storage.getItem,
    setItem() { throw new Error("quota"); },
    removeItem() { throw new Error("blocked"); }
  };
  assert.equal(saveViewPreferences(WORKSPACE_A, { search: "new" }, writeFailure), false);
  assert.equal(loadViewPreferences(WORKSPACE_A, storage).search, "previous");
  assert.equal(clearViewPreferences(WORKSPACE_A, writeFailure), false);
});
