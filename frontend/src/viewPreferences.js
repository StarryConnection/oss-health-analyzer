import { repositoryRunKey } from "./workspace.js";

export const VIEW_PREFERENCES_VERSION = 1;

const STORAGE_KEY_PREFIX = "project-health-dashboard-view-preferences";
const MAX_RUN_IDENTITY_LENGTH = 512;
const MAX_RUN_ID_PART_LENGTH = 240;
const MAX_SEARCH_LENGTH = 120;
const MAX_STORED_CHARACTERS = 4096;

const WORKSPACE_ID_PATTERN = /^workspace-[a-f0-9]{64}$/;
const V1_REPOSITORY_PATTERN = /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
const V1_RUN_ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,239}$/;
const V2_ID_PART_PATTERN = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,239}$/;
const MONTH_PATTERN = /^\d{4}-(0[1-9]|1[0-2])$/;
const SAFE_REPOSITORY_ID_PATTERN = /^(?:github|gitee|gitlab)-[a-f0-9]{64}$/i;
const SEARCH_SECRET_PATTERNS = [
  /\b(?:gh[pousr]_[a-z0-9_]{12,}|github_pat_[a-z0-9_]{12,}|glpat-[a-z0-9_-]{12,})\b/i,
  /\b(?:access[_-]?token|private[_-]?token|authorization|session(?:[_-]?(?:id|token))?|password|secret)\s*[:=]\s*\S+/i,
  /\bbearer\s+\S+/i,
  /\bhttps?:\/\/\S+/i
];
const LOCAL_PATH_PATTERN = /(?:^|[\s"'(])(?:[a-z]:[\\/]|\\\\|\/\S|\.\.?[\\/]|~[\\/]|file:[\\/])/i;

const VIEWS = new Set(["dashboard", "proposal", "comparison", "analysis", "workspace", "guide"]);
const TABS = new Set(["tasks", "data", "diagnostics"]);

const EMPTY_PREFERENCES = Object.freeze({
  runIdentity: "",
  periodRange: Object.freeze({ startPeriod: "", endPeriod: "" }),
  view: "dashboard",
  tab: "tasks",
  search: ""
});

function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function defaultStorage() {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

function isWorkspaceId(value) {
  return typeof value === "string" && WORKSPACE_ID_PATTERN.test(value);
}

function storageKey(workspaceId) {
  return isWorkspaceId(workspaceId)
    ? `${STORAGE_KEY_PREFIX}:${workspaceId}`
    : "";
}

function hasSensitiveText(value) {
  return SEARCH_SECRET_PATTERNS.some((pattern) => pattern.test(value));
}

function hasLongOpaqueValue(value) {
  return (value.match(/[A-Za-z0-9_-]{32,}/g) || [])
    .some((part) => !SAFE_REPOSITORY_ID_PATTERN.test(part));
}

function isSafeV2RunIdentity(value) {
  try {
    const parts = JSON.parse(value);
    return Array.isArray(parts) && parts.length === 2 &&
      parts.every((part) => typeof part === "string" && part.length <= MAX_RUN_ID_PART_LENGTH &&
        V2_ID_PART_PATTERN.test(part)) &&
      repositoryRunKey(parts[0], parts[1]) === value;
  } catch {
    return false;
  }
}

function isSafeV1RunIdentity(value) {
  const separator = value.indexOf("::");
  if (separator <= 0) {
    return false;
  }
  const repository = value.slice(0, separator);
  const runId = value.slice(separator + 2);
  return V1_REPOSITORY_PATTERN.test(repository) && V1_RUN_ID_PATTERN.test(runId);
}

function normalizeRunIdentity(value) {
  if (typeof value !== "string" || !value || value.length > MAX_RUN_IDENTITY_LENGTH ||
      value !== value.trim() || /[\u0000-\u001f\u007f]/.test(value) || hasSensitiveText(value)) {
    return "";
  }
  return value.startsWith("[")
    ? (isSafeV2RunIdentity(value) ? value : "")
    : (isSafeV1RunIdentity(value) ? value : "");
}

function normalizeSearch(value) {
  if (typeof value !== "string") {
    return "";
  }
  const search = value.trim();
  if (!search || search.length > MAX_SEARCH_LENGTH || /[\u0000-\u001f\u007f]/.test(search) ||
      hasSensitiveText(search) || hasLongOpaqueValue(search) || LOCAL_PATH_PATTERN.test(search)) {
    return "";
  }
  return search;
}

function normalizePeriodRange(value) {
  if (!isRecord(value)) {
    return { ...EMPTY_PREFERENCES.periodRange };
  }
  const { startPeriod = "", endPeriod = "" } = value;
  if (startPeriod === "" && endPeriod === "") {
    return { startPeriod: "", endPeriod: "" };
  }
  if (typeof startPeriod === "string" && typeof endPeriod === "string" &&
      MONTH_PATTERN.test(startPeriod) && MONTH_PATTERN.test(endPeriod) && startPeriod <= endPeriod) {
    return { startPeriod, endPeriod };
  }
  return { ...EMPTY_PREFERENCES.periodRange };
}

function normalizeField(value, allowed, fallback) {
  return typeof value === "string" && allowed.has(value) ? value : fallback;
}

export function defaultViewPreferences() {
  return {
    ...EMPTY_PREFERENCES,
    periodRange: { ...EMPTY_PREFERENCES.periodRange }
  };
}

export function normalizeViewPreferences(value) {
  if (!isRecord(value)) {
    return defaultViewPreferences();
  }
  return {
    runIdentity: normalizeRunIdentity(value.runIdentity),
    periodRange: normalizePeriodRange(value.periodRange),
    view: normalizeField(value.view, VIEWS, EMPTY_PREFERENCES.view),
    tab: normalizeField(value.tab, TABS, EMPTY_PREFERENCES.tab),
    search: normalizeSearch(value.search)
  };
}

export function loadViewPreferences(validatedWorkspaceId, storage = defaultStorage()) {
  const key = storageKey(validatedWorkspaceId);
  if (!key || !storage) {
    return defaultViewPreferences();
  }
  try {
    const serialized = storage.getItem(key);
    if (typeof serialized !== "string" || !serialized || serialized.length > MAX_STORED_CHARACTERS) {
      return defaultViewPreferences();
    }
    const saved = JSON.parse(serialized);
    if (!isRecord(saved) || saved.version !== VIEW_PREFERENCES_VERSION ||
        saved.workspaceId !== validatedWorkspaceId) {
      return defaultViewPreferences();
    }
    return normalizeViewPreferences(saved);
  } catch {
    return defaultViewPreferences();
  }
}

export function saveViewPreferences(validatedWorkspaceId, value, storage = defaultStorage()) {
  const key = storageKey(validatedWorkspaceId);
  if (!key || !storage) {
    return false;
  }
  const payload = {
    version: VIEW_PREFERENCES_VERSION,
    workspaceId: validatedWorkspaceId,
    ...normalizeViewPreferences(value)
  };
  try {
    const serialized = JSON.stringify(payload);
    if (serialized.length > MAX_STORED_CHARACTERS || typeof storage.setItem !== "function") {
      return false;
    }
    storage.setItem(key, serialized);
    return true;
  } catch {
    return false;
  }
}

export function clearViewPreferences(validatedWorkspaceId, storage = defaultStorage()) {
  const key = storageKey(validatedWorkspaceId);
  if (!key || !storage) {
    return false;
  }
  try {
    if (typeof storage.removeItem !== "function") {
      return false;
    }
    storage.removeItem(key);
    return true;
  } catch {
    return false;
  }
}
