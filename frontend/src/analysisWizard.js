const REPOSITORY_PATTERN = /^[A-Za-z0-9][A-Za-z0-9_.-]*\/[A-Za-z0-9][A-Za-z0-9_.-]*$/;
const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

export const WINDOW_PRESETS = Object.freeze([6, 12, 24]);

export function completeMonthRange(monthCount, today = new Date()) {
  if (!WINDOW_PRESETS.includes(monthCount) || Number.isNaN(today.getTime())) {
    throw new TypeError("完整月份预设无效。");
  }
  const currentMonthStart = new Date(
    Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), 1)
  );
  const rangeStart = new Date(
    Date.UTC(
      currentMonthStart.getUTCFullYear(),
      currentMonthStart.getUTCMonth() - monthCount,
      1
    )
  );
  const rangeEnd = new Date(currentMonthStart.getTime() - 24 * 60 * 60 * 1000);
  return {
    since: formatUtcDate(rangeStart),
    until: formatUtcDate(rangeEnd)
  };
}

export function normalizeRepositoryInput(value) {
  if (typeof value !== "string" || !value.trim()) {
    throw new TypeError("仓库不能为空。");
  }
  let candidate = value.trim();
  if (candidate.includes("://")) {
    let parsed;
    try {
      parsed = new URL(candidate);
    } catch {
      throw new TypeError("仓库 URL 无效。");
    }
    if (
      parsed.protocol !== "https:" ||
      parsed.hostname.toLowerCase() !== "github.com" ||
      parsed.port ||
      parsed.username ||
      parsed.password ||
      parsed.search ||
      parsed.hash
    ) {
      throw new TypeError("只接受标准 https://github.com/owner/repo URL。");
    }
    const parts = parsed.pathname.replace(/^\/+|\/+$/g, "").split("/");
    if (parts.length !== 2 || parts.some((part) => !part)) {
      throw new TypeError("仓库 URL 必须指向一个 owner/repo。");
    }
    candidate = parts.join("/");
  }
  if (candidate.endsWith(".git")) {
    candidate = candidate.slice(0, -4);
  }
  if (!REPOSITORY_PATTERN.test(candidate)) {
    throw new TypeError("仓库必须使用 owner/repo 格式。");
  }
  return candidate;
}

export function parseRepositoryLines(value) {
  const lines = String(value || "")
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  if (!lines.length) {
    throw new TypeError("请至少填写一个 GitHub 仓库。");
  }
  if (lines.length > 50) {
    throw new TypeError("一次最多分析 50 个仓库。");
  }
  const repositories = lines.map(normalizeRepositoryInput);
  const seen = new Set();
  for (const repository of repositories) {
    const identity = repository.toLowerCase();
    if (seen.has(identity)) {
      throw new TypeError("仓库列表中存在重复项：" + repository);
    }
    seen.add(identity);
  }
  return repositories;
}

export function validateAnalysisDraft(draft) {
  const errors = {};
  let repositories = [];
  try {
    repositories = parseRepositoryLines(draft.repositoriesText);
  } catch (error) {
    errors.repositories = error.message;
  }

  const since = String(draft.since || "");
  const until = String(draft.until || "");
  if (!isIsoDate(since)) {
    errors.since = "开始日期必须使用有效的 YYYY-MM-DD 日期。";
  }
  if (!isIsoDate(until)) {
    errors.until = "结束日期必须使用有效的 YYYY-MM-DD 日期。";
  }
  if (!errors.since && !errors.until && since > until) {
    errors.until = "结束日期不能早于开始日期。";
  }

  const perPage = parseDecimalInteger(draft.perPage);
  const maxPages = parseDecimalInteger(draft.maxPages);
  if (perPage === null || perPage < 1 || perPage > 100) {
    errors.perPage = "每页数量必须是 1–100 的整数。";
  }
  if (maxPages === null || maxPages < 1 || maxPages > 1000) {
    errors.maxPages = "最大页数必须是 1–1000 的整数。";
  }

  return {
    valid: Object.keys(errors).length === 0,
    errors,
    payload: {
      repositories,
      since,
      until,
      per_page: perPage,
      max_pages: maxPages
    }
  };
}

function isIsoDate(value) {
  if (!DATE_PATTERN.test(value)) {
    return false;
  }
  const parsed = new Date(value + "T00:00:00Z");
  return !Number.isNaN(parsed.getTime()) && formatUtcDate(parsed) === value;
}

function parseDecimalInteger(value) {
  if (typeof value === "number") {
    return Number.isSafeInteger(value) ? value : null;
  }
  if (typeof value !== "string" || !/^\d+$/.test(value)) {
    return null;
  }
  const parsed = Number(value);
  return Number.isSafeInteger(parsed) ? parsed : null;
}

function formatUtcDate(value) {
  return value.toISOString().slice(0, 10);
}
