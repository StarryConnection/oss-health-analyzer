import { isV2RepositoryIdentity, runIdentity } from "./workspace.js";

export const LIBRARY_METADATA_VERSION = 1;

const STORAGE_KEY_PREFIX = "project-health-dashboard-library-metadata";
const WORKSPACE_ID_PATTERN = /^workspace-[a-f0-9]{64}$/;
const REPOSITORY_ID_PATTERN = /^(?:github|gitee|gitlab)-[a-f0-9]{64}$/;
const LEGACY_REPOSITORY_KEY_PATTERN = /^legacy:github:[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
const V1_REPOSITORY_PATTERN = /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
const RUN_PART_PATTERN = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,239}$/;
export const LIBRARY_METADATA_LIMITS = Object.freeze({
  aliasCharacters: 80,
  noteCharacters: 1000,
  repositoryEntries: 256,
  runEntries: 512,
  serializedCharacters: 64 * 1024,
  serializedBytes: 64 * 1024
});
const {
  aliasCharacters: MAX_ALIAS_CHARACTERS,
  noteCharacters: MAX_NOTE_CHARACTERS,
  repositoryEntries: MAX_REPOSITORIES,
  runEntries: MAX_RUNS,
  serializedCharacters: MAX_JSON_CHARACTERS,
  serializedBytes: MAX_FILE_BYTES
} = LIBRARY_METADATA_LIMITS;

const TOP_LEVEL_FIELDS = ["version", "workspaceId", "repositories", "runs"];
const SENSITIVE_PATTERNS = [
  /\b(?:gh[pousr]_[a-z0-9_]{12,}|github_pat_[a-z0-9_]{12,}|glpat-[a-z0-9_-]{12,})\b/i,
  /\bpat[-_][a-z0-9_-]{12,}\b/i,
  /\b(?:access[_-]?token|private[_-]?token|oauth[_-]?token|refresh[_-]?token|token|pat|api[_-]?key|authorization|session(?:[_-]?(?:id|token))?|password|secret)\s*[:=]\s*\S+/i,
  /\bbearer\s+\S+/i,
  /\bhttps?:\/\/\S+/i
];
const LOCAL_PATH_PATTERNS = [
  /(?:^|[\s"'(])(?:[a-z]:[\\/]|\\\\)[^\s<>"']+/i,
  /(?:^|[\s"'(])\/(?!\/)[^\s<>"']+/,
  /(?:^|[\s"'(])(?:\.\.?[\\/]|~[\\/]|file:[\\/])/i
];
function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value) &&
    (Object.getPrototypeOf(value) === Object.prototype || Object.getPrototypeOf(value) === null);
}

function isWorkspaceId(value) {
  return typeof value === "string" && WORKSPACE_ID_PATTERN.test(value);
}

function defaultStorage() {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

function storageKey(workspaceId) {
  return isWorkspaceId(workspaceId) ? `${STORAGE_KEY_PREFIX}:${workspaceId}` : "";
}

function hasControlCharacter(value, { allowNewlines = false } = {}) {
  return [...value].some((character) => {
    const code = character.codePointAt(0);
    return code <= 0x1f && !(allowNewlines && [0x09, 0x0a, 0x0d].includes(code)) || code === 0x7f;
  });
}

function hasLoneSurrogate(value) {
  for (let index = 0; index < value.length; index += 1) {
    const code = value.charCodeAt(index);
    if (code >= 0xd800 && code <= 0xdbff) {
      const next = value.charCodeAt(index + 1);
      if (!(next >= 0xdc00 && next <= 0xdfff)) {
        return true;
      }
      index += 1;
    } else if (code >= 0xdc00 && code <= 0xdfff) {
      return true;
    }
  }
  return false;
}

function containsSecretOrPath(value) {
  return SENSITIVE_PATTERNS.some((pattern) => pattern.test(value)) ||
    LOCAL_PATH_PATTERNS.some((pattern) => pattern.test(value)) || value.includes("\\");
}

function validAlias(value) {
  return typeof value === "string" && value.length <= MAX_ALIAS_CHARACTERS &&
    !hasLoneSurrogate(value) && !hasControlCharacter(value) && !containsSecretOrPath(value);
}

function validNote(value) {
  return typeof value === "string" && value.length <= MAX_NOTE_CHARACTERS &&
    !hasLoneSurrogate(value) && !hasControlCharacter(value, { allowNewlines: true }) &&
    !containsSecretOrPath(value);
}

function validV2RepositoryId(value) {
  return typeof value === "string" && REPOSITORY_ID_PATTERN.test(value);
}

function validRepositoryKey(value) {
  if (validV2RepositoryId(value)) {
    return true;
  }
  if (typeof value !== "string" || !LEGACY_REPOSITORY_KEY_PATTERN.test(value)) {
    return false;
  }
  const repository = value.slice("legacy:github:".length);
  return repository.split("/").every((part) => part !== "." && part !== "..");
}

function validRunIdentity(value) {
  if (typeof value !== "string" || !value || value.length > 512 ||
      value !== value.trim() || hasLoneSurrogate(value) || hasControlCharacter(value) ||
      containsSecretOrPath(value)) {
    return false;
  }
  if (value.startsWith("[")) {
    try {
      const parts = JSON.parse(value);
      return Array.isArray(parts) && parts.length === 2 &&
        parts.every((part) => typeof part === "string" && part.length <= 240 && RUN_PART_PATTERN.test(part)) &&
        validV2RepositoryId(parts[0]) && JSON.stringify(parts) === value;
    } catch {
      return false;
    }
  }
  const separator = value.indexOf("::");
  if (separator <= 0) {
    return false;
  }
  const repository = value.slice(0, separator);
  const runId = value.slice(separator + 2);
  return V1_REPOSITORY_PATTERN.test(repository) && RUN_PART_PATTERN.test(runId) &&
    repository.split("/").every((part) => part !== "." && part !== "..");
}

function hasExactFields(value, fields) {
  return isRecord(value) && Object.keys(value).length === fields.length &&
    fields.every((field) => Object.prototype.hasOwnProperty.call(value, field));
}

function serializedLimitsPass(value) {
  let serialized;
  try {
    serialized = JSON.stringify(value);
  } catch {
    return false;
  }
  if (typeof serialized !== "string" || serialized.length > MAX_JSON_CHARACTERS) {
    return false;
  }
  return new TextEncoder().encode(serialized).length <= MAX_FILE_BYTES;
}

function validateLibraryMetadata(value, workspaceId) {
  if (!isWorkspaceId(workspaceId) || !hasExactFields(value, TOP_LEVEL_FIELDS) ||
      value.version !== LIBRARY_METADATA_VERSION || value.workspaceId !== workspaceId ||
      !isRecord(value.repositories) || !isRecord(value.runs)) {
    return null;
  }

  const repositoryKeys = Object.keys(value.repositories).sort();
  const runKeys = Object.keys(value.runs).sort();
  if (repositoryKeys.length > MAX_REPOSITORIES || runKeys.length > MAX_RUNS) {
    return null;
  }

  const repositories = {};
  for (const key of repositoryKeys) {
    const entry = value.repositories[key];
    if (!validRepositoryKey(key) || !hasExactFields(entry, ["favorite", "alias"]) ||
        typeof entry.favorite !== "boolean" || !validAlias(entry.alias)) {
      return null;
    }
    if (entry.favorite || entry.alias) {
      repositories[key] = { favorite: entry.favorite, alias: entry.alias };
    }
  }

  const runs = {};
  for (const key of runKeys) {
    const entry = value.runs[key];
    if (!validRunIdentity(key) || !hasExactFields(entry, ["note"]) || !validNote(entry.note)) {
      return null;
    }
    if (entry.note) {
      runs[key] = { note: entry.note };
    }
  }

  const normalized = { version: LIBRARY_METADATA_VERSION, workspaceId, repositories, runs };
  return serializedLimitsPass(normalized) ? normalized : null;
}

export function emptyLibraryMetadata(workspaceId) {
  return isWorkspaceId(workspaceId)
    ? { version: LIBRARY_METADATA_VERSION, workspaceId, repositories: {}, runs: {} }
    : null;
}

export function isValidLibraryMetadata(value, workspaceId) {
  return validateLibraryMetadata(value, workspaceId) !== null;
}

export function normalizeLibraryMetadata(value, workspaceId) {
  const empty = emptyLibraryMetadata(workspaceId);
  if (!empty) {
    return null;
  }
  return validateLibraryMetadata(value, workspaceId) || empty;
}

export function repositoryMetadataKey(run) {
  if (run?.schema_version === 2) {
    const identity = run.repository_identity;
    if (!isV2RepositoryIdentity(identity) ||
        !["github", "gitee", "gitlab"].includes(identity.platform) ||
        !identity.repository_id.startsWith(`${identity.platform}-`) ||
        !validV2RepositoryId(identity.repository_id)) {
      return "";
    }
    return identity.repository_id;
  }
  if (run?.schema_version !== undefined && run.schema_version !== 1) {
    return "";
  }
  const identity = runIdentity(run);
  if (!validRunIdentity(identity) || identity.startsWith("[")) {
    return "";
  }
  const repository = identity.slice(0, identity.indexOf("::"));
  const key = `legacy:github:${repository}`;
  return validRepositoryKey(key) ? key : "";
}

export function runMetadataKey(run) {
  if (!repositoryMetadataKey(run)) {
    return "";
  }
  const identity = runIdentity(run);
  return validRunIdentity(identity) ? identity : "";
}

export function updateRepositoryMetadata(value, workspaceId, repositoryKey, changes) {
  const metadata = validateLibraryMetadata(value, workspaceId);
  if (!metadata || !validRepositoryKey(repositoryKey) || !isRecord(changes) ||
      !Object.keys(changes).length || Object.keys(changes).some((key) => !["favorite", "alias"].includes(key))) {
    return null;
  }
  const previous = metadata.repositories[repositoryKey] || { favorite: false, alias: "" };
  const updated = { ...previous };
  if (Object.prototype.hasOwnProperty.call(changes, "favorite")) {
    if (typeof changes.favorite !== "boolean") {
      return null;
    }
    updated.favorite = changes.favorite;
  }
  if (Object.prototype.hasOwnProperty.call(changes, "alias")) {
    if (!validAlias(changes.alias)) {
      return null;
    }
    updated.alias = changes.alias;
  }
  const repositories = { ...metadata.repositories };
  if (updated.favorite || updated.alias) {
    repositories[repositoryKey] = updated;
  } else {
    delete repositories[repositoryKey];
  }
  return validateLibraryMetadata({ ...metadata, repositories }, workspaceId);
}

export function updateRunMetadata(value, workspaceId, runIdentityValue, note) {
  const metadata = validateLibraryMetadata(value, workspaceId);
  if (!metadata || !validRunIdentity(runIdentityValue) || !validNote(note)) {
    return null;
  }
  const runs = { ...metadata.runs };
  if (note) {
    runs[runIdentityValue] = { note };
  } else {
    delete runs[runIdentityValue];
  }
  return validateLibraryMetadata({ ...metadata, runs }, workspaceId);
}

export function removeRepositoryMetadata(value, workspaceId, repositoryKey) {
  const metadata = validateLibraryMetadata(value, workspaceId);
  if (!metadata || !validRepositoryKey(repositoryKey)) {
    return null;
  }
  const repositories = { ...metadata.repositories };
  delete repositories[repositoryKey];
  return validateLibraryMetadata({ ...metadata, repositories }, workspaceId);
}

export function removeRunMetadata(value, workspaceId, runIdentityValue) {
  const metadata = validateLibraryMetadata(value, workspaceId);
  if (!metadata || !validRunIdentity(runIdentityValue)) {
    return null;
  }
  const runs = { ...metadata.runs };
  delete runs[runIdentityValue];
  return validateLibraryMetadata({ ...metadata, runs }, workspaceId);
}

export function removeOrphanedLibraryMetadata(value, workspaceId, options = {}) {
  const metadata = validateLibraryMetadata(value, workspaceId);
  if (!isRecord(options) || Object.keys(options).some((key) => !["repositoryKeys", "runIdentities"].includes(key))) {
    return null;
  }
  const repositoryKeys = options.repositoryKeys ?? [];
  const runIdentities = options.runIdentities ?? [];
  if (!metadata || !Array.isArray(repositoryKeys) || !Array.isArray(runIdentities) ||
      !repositoryKeys.every(validRepositoryKey) || !runIdentities.every(validRunIdentity)) {
    return null;
  }
  const liveRepositories = new Set(repositoryKeys);
  const liveRuns = new Set(runIdentities);
  const repositories = Object.fromEntries(
    Object.entries(metadata.repositories).filter(([key]) => liveRepositories.has(key))
  );
  const runs = Object.fromEntries(
    Object.entries(metadata.runs).filter(([key]) => liveRuns.has(key))
  );
  return validateLibraryMetadata({ ...metadata, repositories, runs }, workspaceId);
}

export function readLibraryMetadata(workspaceId, storage = defaultStorage()) {
  const empty = emptyLibraryMetadata(workspaceId);
  const key = storageKey(workspaceId);
  if (!empty || !storage || typeof storage.getItem !== "function") {
    return { status: "failed", metadata: null };
  }
  try {
    const serialized = storage.getItem(key);
    if (serialized === null) return { status: "loaded", metadata: empty };
    if (typeof serialized !== "string" || !serialized || serialized.length > MAX_JSON_CHARACTERS ||
        new TextEncoder().encode(serialized).length > MAX_FILE_BYTES) {
      return { status: "failed", metadata: null };
    }
    const metadata = validateLibraryMetadata(JSON.parse(serialized), workspaceId);
    return metadata ? { status: "loaded", metadata } : { status: "failed", metadata: null };
  } catch {
    return { status: "failed", metadata: null };
  }
}

export function loadLibraryMetadata(workspaceId, storage = defaultStorage()) {
  return readLibraryMetadata(workspaceId, storage).metadata ?? emptyLibraryMetadata(workspaceId);
}

export function saveLibraryMetadata(workspaceId, value, storage = defaultStorage()) {
  const key = storageKey(workspaceId);
  const metadata = validateLibraryMetadata(value, workspaceId);
  if (!key || !metadata || !storage || typeof storage.setItem !== "function") {
    return false;
  }
  try {
    storage.setItem(key, JSON.stringify(metadata));
    return true;
  } catch {
    return false;
  }
}

export function clearLibraryMetadata(workspaceId, storage = defaultStorage()) {
  const key = storageKey(workspaceId);
  if (!key || !storage || typeof storage.removeItem !== "function") {
    return false;
  }
  try {
    storage.removeItem(key);
    return true;
  } catch {
    return false;
  }
}
