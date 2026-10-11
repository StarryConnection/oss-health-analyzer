import { filterRuns, isV2RepositoryIdentity, runIdentity } from "./workspace.js";

export const RUN_LIBRARY_UNKNOWN = "unknown";

const MONTH_PATTERN = /^(\d{4})-(0[1-9]|1[0-2])$/;
const RUN_TIMESTAMP_PATTERN = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})(\d{0,6})Z$/;
const DEFAULT_GITHUB_INSTANCE = "https://github.com";
const COVERAGE_STATUSES = new Set(["full", "partial", "missing"]);

function isLegacyRun(run) {
  return run?.schema_version === undefined || run?.schema_version === 1;
}

function instanceUrl(value) {
  if (typeof value !== "string" || !value || value !== value.trim() ||
      /[\\\s\u0000-\u001f]/.test(value)) {
    return RUN_LIBRARY_UNKNOWN;
  }
  const match = /^https:\/\/([^/?#]+)(\/[^?#]*)?$/i.exec(value);
  if (!match) {
    return RUN_LIBRARY_UNKNOWN;
  }
  const rawPath = match[2] || "";
  if (rawPath.includes("%") || rawPath.includes("//") ||
      rawPath.split("/").some((part) => part === "." || part === "..")) {
    return RUN_LIBRARY_UNKNOWN;
  }
  try {
    const parsed = new URL(value);
    if (parsed.protocol !== "https:" || parsed.username || parsed.password ||
        parsed.search || parsed.hash || !parsed.hostname || parsed.hostname.endsWith(".")) {
      return RUN_LIBRARY_UNKNOWN;
    }
    return `https://${parsed.host}${rawPath.replace(/\/+$/, "")}`;
  } catch {
    return RUN_LIBRARY_UNKNOWN;
  }
}

function repositoryIdentity(run) {
  return run?.schema_version === 2 && isV2RepositoryIdentity(run.repository_identity)
    ? run.repository_identity
    : null;
}

function platformValue(run) {
  if (isLegacyRun(run)) {
    return "github";
  }
  return repositoryIdentity(run)?.platform || RUN_LIBRARY_UNKNOWN;
}

function instanceValue(run) {
  if (isLegacyRun(run)) {
    return DEFAULT_GITHUB_INSTANCE;
  }
  const identity = repositoryIdentity(run);
  return identity ? instanceUrl(identity.instance_url) : RUN_LIBRARY_UNKNOWN;
}

function visibilityValue(run) {
  const visibility = repositoryIdentity(run)?.visibility;
  return typeof visibility === "string" && visibility.trim()
    ? visibility
    : RUN_LIBRARY_UNKNOWN;
}

function coverageValue(run) {
  return COVERAGE_STATUSES.has(run?.coverage_status)
    ? run.coverage_status
    : RUN_LIBRARY_UNKNOWN;
}

function healthValue(run) {
  return typeof run?.health_available === "boolean"
    ? run.health_available
    : RUN_LIBRARY_UNKNOWN;
}

function monthIndexFromDate(value) {
  if (typeof value !== "string") {
    return null;
  }
  const milliseconds = Date.parse(value);
  if (!Number.isFinite(milliseconds)) {
    return null;
  }
  const date = new Date(milliseconds);
  return date.getUTCFullYear() * 12 + date.getUTCMonth();
}

function runWindow(run) {
  if (run?.period_count === 0) {
    return null;
  }
  const startMilliseconds = typeof run?.period_start === "string"
    ? Date.parse(run.period_start)
    : NaN;
  const start = Number.isFinite(startMilliseconds)
    ? monthIndexFromDate(run.period_start)
    : null;
  const endMilliseconds = typeof run?.period_end === "string"
    ? Date.parse(run.period_end)
    : NaN;
  if (start === null || !Number.isFinite(endMilliseconds) ||
      endMilliseconds <= startMilliseconds) {
    return null;
  }
  const lastIncludedDate = new Date(endMilliseconds - 1);
  const lastIncludedMonth = Number.isFinite(lastIncludedDate.getTime())
    ? lastIncludedDate.getUTCFullYear() * 12 + lastIncludedDate.getUTCMonth()
    : null;
  return lastIncludedMonth === null || lastIncludedMonth < start
    ? null
    : { start, end: lastIncludedMonth };
}

function monthIndex(value) {
  const match = typeof value === "string" ? MONTH_PATTERN.exec(value) : null;
  return match ? Number(match[1]) * 12 + Number(match[2]) - 1 : null;
}

function selectedWindow(value) {
  if (value === null || value === undefined || value === "") {
    return { kind: "none" };
  }
  if (value === RUN_LIBRARY_UNKNOWN) {
    return { kind: "unknown" };
  }
  const start = typeof value === "string"
    ? monthIndex(value)
    : monthIndex(value?.startPeriod);
  const end = typeof value === "string"
    ? start
    : monthIndex(value?.endPeriod);
  return start !== null && end !== null && start <= end
    ? { kind: "range", start, end }
    : { kind: "invalid" };
}

function matchesSelection(actual, selected) {
  if (selected === null || selected === undefined || selected === "") {
    return true;
  }
  return selected === RUN_LIBRARY_UNKNOWN
    ? actual === RUN_LIBRARY_UNKNOWN
    : actual !== RUN_LIBRARY_UNKNOWN && actual === selected;
}

function matchesInstance(run, selected) {
  if (selected === null || selected === undefined || selected === "") {
    return true;
  }
  if (selected === RUN_LIBRARY_UNKNOWN) {
    return instanceValue(run) === RUN_LIBRARY_UNKNOWN;
  }
  const normalizedSelected = instanceUrl(selected);
  return normalizedSelected !== RUN_LIBRARY_UNKNOWN &&
    normalizedSelected === instanceValue(run);
}

function matchesHealth(run, selected) {
  if (selected === null || selected === undefined || selected === "") {
    return true;
  }
  const actual = healthValue(run);
  return selected === RUN_LIBRARY_UNKNOWN
    ? actual === RUN_LIBRARY_UNKNOWN
    : (typeof selected === "boolean" && actual === selected);
}

function matchesWindow(run, selected) {
  if (selected.kind === "none") {
    return true;
  }
  const actual = runWindow(run);
  if (selected.kind === "unknown") {
    return actual === null;
  }
  return selected.kind === "range" && actual !== null &&
    actual.start <= selected.end && selected.start <= actual.end;
}

function runTimestamp(run) {
  const value = typeof run?.source_run_id === "string" ? run.source_run_id : "";
  const match = RUN_TIMESTAMP_PATTERN.exec(value);
  if (!match) {
    return null;
  }
  const [, yearText, monthText, dayText, hourText, minuteText, secondText, fraction] = match;
  const year = Number(yearText);
  const month = Number(monthText);
  const day = Number(dayText);
  const hour = Number(hourText);
  const minute = Number(minuteText);
  const second = Number(secondText);
  const milliseconds = Number((fraction + "000").slice(0, 3));
  const date = new Date(0);
  date.setUTCFullYear(year, month - 1, day);
  date.setUTCHours(hour, minute, second, milliseconds);
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 ||
      date.getUTCDate() !== day || hour > 23 || minute > 59 || second > 59) {
    return null;
  }
  const microseconds = Number((fraction + "000000").slice(0, 6));
  return date.getTime() * 1000 + microseconds % 1000;
}

function compareStrings(left, right) {
  return left < right ? -1 : left > right ? 1 : 0;
}

function compareNewestFirst(left, right) {
  const leftTime = runTimestamp(left);
  const rightTime = runTimestamp(right);
  if (leftTime !== null && rightTime !== null && leftTime !== rightTime) {
    return rightTime - leftTime;
  }
  if (leftTime === null && rightTime !== null) {
    return 1;
  }
  if (leftTime !== null && rightTime === null) {
    return -1;
  }
  return compareStrings(runIdentity(left), runIdentity(right));
}

export function filterAndSortRuns(runs, {
  query = "",
  platform = "",
  instanceUrl: selectedInstance = "",
  visibility = "",
  window: selectedWindowValue = "",
  coverageStatus = "",
  healthAvailable = null
} = {}) {
  const window = selectedWindow(selectedWindowValue);
  return filterRuns(runs, query)
    .filter((run) => matchesSelection(platformValue(run), platform))
    .filter((run) => matchesInstance(run, selectedInstance))
    .filter((run) => matchesSelection(visibilityValue(run), visibility))
    .filter((run) => matchesWindow(run, window))
    .filter((run) => matchesSelection(coverageValue(run), coverageStatus))
    .filter((run) => matchesHealth(run, healthAvailable))
    .sort(compareNewestFirst);
}
