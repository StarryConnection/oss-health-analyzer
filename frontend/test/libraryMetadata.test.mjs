import test from "node:test";
import assert from "node:assert/strict";

import {
  LIBRARY_METADATA_VERSION,
  clearLibraryMetadata,
  emptyLibraryMetadata,
  isValidLibraryMetadata,
  loadLibraryMetadata,
  normalizeLibraryMetadata,
  removeOrphanedLibraryMetadata,
  repositoryMetadataKey,
  runMetadataKey,
  saveLibraryMetadata,
  updateRepositoryMetadata,
  updateRunMetadata
} from "../src/libraryMetadata.js";

const WORKSPACE_A = `workspace-${"a".repeat(64)}`;
const WORKSPACE_B = `workspace-${"b".repeat(64)}`;
const REPOSITORY_ID_A = `gitlab-${"c".repeat(64)}`;
const REPOSITORY_ID_B = `gitlab-${"d".repeat(64)}`;

function v2Run(repositoryId, sourceRunId, path = "group/demo") {
  return {
    schema_version: 2,
    repository_identity: {
      platform: "gitlab",
      instance_url: "https://gitlab.example",
      remote_id: "17",
      path,
      visibility: "private",
      repository_id: repositoryId
    },
    source_run_id: sourceRunId
  };
}

function memoryStorage() {
  const values = new Map();
  return {
    values,
    getItem(key) { return values.has(key) ? values.get(key) : null; },
    setItem(key, value) { values.set(key, String(value)); },
    removeItem(key) { values.delete(key); }
  };
}

test("metadata uses stable repository ids and run identities rather than labels or paths", () => {
  const first = v2Run(REPOSITORY_ID_A, "20261011T000000Z", "group/demo");
  const secondRun = v2Run(REPOSITORY_ID_A, "20261012T000000Z", "renamed/demo");
  const sameSlugOtherInstance = v2Run(REPOSITORY_ID_B, "20261011T000000Z", "group/demo");
  const metadata = emptyLibraryMetadata(WORKSPACE_A);

  assert.equal(repositoryMetadataKey(first), REPOSITORY_ID_A);
  assert.equal(repositoryMetadataKey(secondRun), REPOSITORY_ID_A);
  assert.notEqual(repositoryMetadataKey(first), repositoryMetadataKey(sameSlugOtherInstance));
  assert.equal(runMetadataKey(first), JSON.stringify([REPOSITORY_ID_A, "20261011T000000Z"]));

  const favorited = updateRepositoryMetadata(metadata, WORKSPACE_A, repositoryMetadataKey(first), {
    favorite: true,
    alias: "研究样本"
  });
  const withFirstNote = updateRunMetadata(favorited, WORKSPACE_A, runMetadataKey(first), {
    toString() { return "not a string"; }
  });
  assert.equal(withFirstNote, null);
  const firstNoted = updateRunMetadata(favorited, WORKSPACE_A, runMetadataKey(first), "第一轮备注");
  const secondNoted = updateRunMetadata(firstNoted, WORKSPACE_A, runMetadataKey(secondRun), "第二轮备注");

  assert.deepEqual(secondNoted.repositories[REPOSITORY_ID_A], { favorite: true, alias: "研究样本" });
  assert.deepEqual(secondNoted.runs[runMetadataKey(first)], { note: "第一轮备注" });
  assert.deepEqual(secondNoted.runs[runMetadataKey(secondRun)], { note: "第二轮备注" });
  assert.equal(secondNoted.repositories[REPOSITORY_ID_B], undefined);
});

test("legacy GitHub metadata is keyed only from a valid stable run identity", () => {
  const first = { schema_version: 1, repo: "acme/demo", source_run_id: "run-001" };
  const second = { schema_version: 1, repo: "acme/demo", source_run_id: "run-002" };

  assert.equal(repositoryMetadataKey(first), "legacy:github:acme/demo");
  assert.equal(repositoryMetadataKey(second), "legacy:github:acme/demo");
  assert.equal(runMetadataKey(first), "acme/demo::run-001");
  assert.equal(repositoryMetadataKey({ ...first, repo: "../demo" }), "");
  assert.equal(repositoryMetadataKey({ ...first, schema_version: 3 }), "");
});

test("HTML-like aliases and multiline notes remain plain data and can be cleared", () => {
  const metadata = emptyLibraryMetadata(WORKSPACE_A);
  const repositoryKey = REPOSITORY_ID_A;
  const runKey = JSON.stringify([REPOSITORY_ID_A, "20261011T000000Z"]);
  const updated = updateRepositoryMetadata(metadata, WORKSPACE_A, repositoryKey, {
    favorite: true,
    alias: "<img src=x onerror=alert(1)>"
  });
  const noted = updateRunMetadata(updated, WORKSPACE_A, runKey, "第一行\n<b>文字</b>");

  assert.equal(noted.repositories[repositoryKey].alias, "<img src=x onerror=alert(1)>");
  assert.equal(noted.runs[runKey].note, "第一行\n<b>文字</b>");
  assert.deepEqual(updateRunMetadata(noted, WORKSPACE_A, runKey, ""), {
    version: LIBRARY_METADATA_VERSION,
    workspaceId: WORKSPACE_A,
    repositories: { [repositoryKey]: { favorite: true, alias: "<img src=x onerror=alert(1)>" } },
    runs: {}
  });
});

test("unknown, corrupt, cross-workspace, or unsupported payloads fail safe", () => {
  const empty = emptyLibraryMetadata(WORKSPACE_A);
  const invalid = [
    null,
    { ...empty, version: 2 },
    { ...empty, workspaceId: WORKSPACE_B },
    { ...empty, unexpected: true },
    { ...empty, repositories: { [REPOSITORY_ID_A]: { favorite: true } } },
    { ...empty, repositories: { "legacy:github:bad path/repo": { favorite: true, alias: "" } } },
    { ...empty, runs: { "bad::run": { note: "ignored" } } }
  ];
  for (const value of invalid) {
    assert.equal(isValidLibraryMetadata(value, WORKSPACE_A), false);
    assert.deepEqual(normalizeLibraryMetadata(value, WORKSPACE_A), empty);
  }
  assert.equal(emptyLibraryMetadata("C:\\workspace"), null);
});

test("credentials, paths, controls, and oversized text are rejected", () => {
  const metadata = emptyLibraryMetadata(WORKSPACE_A);
  for (const alias of [
    `ghp_${"a".repeat(24)}`,
    `pat_${"a".repeat(24)}`,
    "session=not-a-real-session",
    "token=example-only",
    "Authorization: Bearer fake-token",
    "https://user:fake-token@example.invalid/private",
    "C:\\private\\project",
    "../private/project",
    "line\nbreak",
    "x".repeat(81)
  ]) {
    assert.equal(updateRepositoryMetadata(metadata, WORKSPACE_A, REPOSITORY_ID_A, { alias }), null);
  }
  for (const note of [
    `glpat-${"a".repeat(30)}`,
    "access_token=example-only",
    "\\\\server\\share\\project",
    "~/private/project",
    "line\u0001control",
    "x".repeat(1001)
  ]) {
    assert.equal(updateRunMetadata(metadata, WORKSPACE_A, JSON.stringify([REPOSITORY_ID_A, "run-1"]), note), null);
  }
});

test("display text accepts the documented Unicode boundary without interpreting markup", () => {
  const metadata = emptyLibraryMetadata(WORKSPACE_A);
  const alias = "界".repeat(80);
  const note = "😀".repeat(500);
  const keyed = updateRepositoryMetadata(metadata, WORKSPACE_A, REPOSITORY_ID_A, {
    favorite: true,
    alias
  });
  const saved = updateRunMetadata(keyed, WORKSPACE_A,
    JSON.stringify([REPOSITORY_ID_A, "run-boundary"]), note);

  assert.equal(saved.repositories[REPOSITORY_ID_A].alias, alias);
  assert.equal(saved.runs[JSON.stringify([REPOSITORY_ID_A, "run-boundary"])].note, note);
  assert.equal(updateRunMetadata(keyed, WORKSPACE_A,
    JSON.stringify([REPOSITORY_ID_A, "run-boundary"]), `${note}😀`), null);
});

test("bounded entries and serialized byte/character sizes are enforced", () => {
  let metadata = emptyLibraryMetadata(WORKSPACE_A);
  for (let index = 0; index < 256; index += 1) {
    const repositoryKey = `github-${index.toString(16).padStart(64, "0")}`;
    metadata = updateRepositoryMetadata(metadata, WORKSPACE_A, repositoryKey, { favorite: true });
    assert.ok(metadata);
  }
  assert.equal(updateRepositoryMetadata(metadata, WORKSPACE_A,
    `github-${"f".repeat(64)}`, { favorite: true }), null);
  const maximumRuns = Object.fromEntries(Array.from({ length: 512 }, (_, index) => [
    JSON.stringify([REPOSITORY_ID_A, `run-${index}`]), { note: "n" }
  ]));
  const runBounded = { ...emptyLibraryMetadata(WORKSPACE_A), runs: maximumRuns };
  assert.equal(isValidLibraryMetadata(runBounded, WORKSPACE_A), true);
  assert.equal(isValidLibraryMetadata({
    ...runBounded,
    runs: { ...maximumRuns, [JSON.stringify([REPOSITORY_ID_A, "run-extra"])]: { note: "n" } }
  }, WORKSPACE_A), false);
  const longNotes = Object.fromEntries(Array.from({ length: 512 }, (_, index) => [
    JSON.stringify([REPOSITORY_ID_A, `run-${index}`]), { note: "n".repeat(1000) }
  ]));
  const tooLarge = { ...emptyLibraryMetadata(WORKSPACE_A), runs: longNotes };
  assert.equal(isValidLibraryMetadata(tooLarge, WORKSPACE_A), false);
});

test("explicit orphan cleanup removes only metadata and ordinary updates preserve orphans", () => {
  const firstRun = JSON.stringify([REPOSITORY_ID_A, "run-1"]);
  const orphanRun = JSON.stringify([REPOSITORY_ID_A, "run-old"]);
  const metadata = updateRunMetadata(
    updateRepositoryMetadata(emptyLibraryMetadata(WORKSPACE_A), WORKSPACE_A, REPOSITORY_ID_A,
      { favorite: true }),
    WORKSPACE_A,
    orphanRun,
    "retained note"
  );
  const later = updateRunMetadata(metadata, WORKSPACE_A, firstRun, "new run");

  assert.deepEqual(Object.keys(later.runs).sort(), [firstRun, orphanRun].sort());
  const cleaned = removeOrphanedLibraryMetadata(later, WORKSPACE_A, {
    repositoryKeys: [REPOSITORY_ID_A],
    runIdentities: [firstRun]
  });
  assert.deepEqual(cleaned.runs, { [firstRun]: { note: "new run" } });
  assert.deepEqual(cleaned.repositories, { [REPOSITORY_ID_A]: { favorite: true, alias: "" } });
  assert.equal(removeOrphanedLibraryMetadata(later, WORKSPACE_A, null), null);
});

test("browser storage uses a workspace-specific key and rejects writes without damaging old values", () => {
  const storage = memoryStorage();
  const metadataA = updateRepositoryMetadata(emptyLibraryMetadata(WORKSPACE_A), WORKSPACE_A,
    REPOSITORY_ID_A, { favorite: true });
  const metadataB = updateRepositoryMetadata(emptyLibraryMetadata(WORKSPACE_B), WORKSPACE_B,
    REPOSITORY_ID_B, { favorite: true });

  assert.equal(saveLibraryMetadata(WORKSPACE_A, metadataA, storage), true);
  assert.equal(saveLibraryMetadata(WORKSPACE_B, metadataB, storage), true);
  assert.deepEqual(loadLibraryMetadata(WORKSPACE_A, storage), metadataA);
  assert.deepEqual(loadLibraryMetadata(WORKSPACE_B, storage), metadataB);
  assert.equal(storage.values.size, 2);
  const old = storage.values.get(`project-health-dashboard-library-metadata:${WORKSPACE_A}`);
  assert.equal(saveLibraryMetadata(WORKSPACE_A, { ...metadataA, extra: true }, storage), false);
  assert.equal(storage.values.get(`project-health-dashboard-library-metadata:${WORKSPACE_A}`), old);
  assert.equal(clearLibraryMetadata(WORKSPACE_A, storage), true);
  assert.deepEqual(loadLibraryMetadata(WORKSPACE_A, storage), emptyLibraryMetadata(WORKSPACE_A));
  assert.deepEqual(loadLibraryMetadata(WORKSPACE_B, storage), metadataB);
});

test("failed browser storage writes and damaged records default safely", () => {
  const storage = memoryStorage();
  const metadata = emptyLibraryMetadata(WORKSPACE_A);
  storage.values.set(`project-health-dashboard-library-metadata:${WORKSPACE_A}`, "{broken");
  assert.deepEqual(loadLibraryMetadata(WORKSPACE_A, storage), metadata);

  const previous = JSON.stringify(metadata);
  storage.values.set(`project-health-dashboard-library-metadata:${WORKSPACE_A}`, previous);
  storage.setItem = () => { throw new Error("private storage detail"); };
  assert.equal(saveLibraryMetadata(WORKSPACE_A, metadata, storage), false);
  assert.equal(storage.values.get(`project-health-dashboard-library-metadata:${WORKSPACE_A}`), previous);
});
