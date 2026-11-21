const REPOSITORY_SEGMENT_PATTERN = /^[A-Za-z0-9_][A-Za-z0-9_.-]*$/;
const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
const DEFAULT_INSTANCE_IDS = Object.freeze({
  github: "github-com",
  gitee: "gitee-com",
  gitlab: "gitlab-com"
});
const SUPPORTED_PLATFORMS = new Set(Object.keys(DEFAULT_INSTANCE_IDS));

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

export function normalizeRepositoryInput(value, { platform = "github", instance = null } = {}) {
  if (typeof value !== "string" || !value.trim()) {
    throw new TypeError("仓库不能为空。");
  }
  if (!SUPPORTED_PLATFORMS.has(platform)) {
    throw new TypeError("请选择受支持的数据来源。");
  }
  let candidate = value.trim();
  if (candidate.includes("://")) {
    if (hasAmbiguousUrlPath(candidate) || candidate.includes("?") || candidate.includes("#")) {
      throw new TypeError("仓库 URL 含有不明确的路径、查询参数或片段。");
    }
    let parsed;
    try {
      parsed = new URL(candidate);
    } catch {
      throw new TypeError("仓库 URL 无效。");
    }
    if (parsed.protocol !== "https:" || parsed.username || parsed.password || parsed.search || parsed.hash) {
      throw new TypeError(platform === "gitlab"
        ? "GitLab 仓库 URL 必须是无账号信息、查询参数和片段的 HTTPS 地址。"
        : "仓库 URL 必须是无账号信息、查询参数和片段的 HTTPS 地址。");
    }
    if (platform === "gitlab") {
      const base = parseGitLabInstanceBase(instance?.base_url);
      if (!base || parsed.origin !== base.origin ||
          (base.path && parsed.pathname !== base.path && !parsed.pathname.startsWith(base.path + "/"))) {
        throw new TypeError("GitLab 仓库 URL 必须匹配当前已登记实例。");
      }
      candidate = pathAfterPrefix(parsed.pathname, base.path);
    } else {
      const expectedHost = platform === "gitee" ? "gitee.com" : "github.com";
      if (parsed.hostname.toLowerCase() !== expectedHost || parsed.port) {
        throw new TypeError(`只接受标准 https://${expectedHost}/ 仓库 URL。`);
      }
      candidate = parsed.pathname.replace(/^\/+|\/+$/g, "");
    }
  }
  if (candidate.endsWith(".git")) {
    candidate = candidate.slice(0, -4);
  }
  const parts = candidate.split("/");
  const minimumParts = 2;
  if (parts.length < minimumParts || (platform !== "gitlab" && parts.length !== 2) ||
      parts.some((part) => !REPOSITORY_SEGMENT_PATTERN.test(part) || part.includes(".."))) {
    throw new TypeError(platform === "gitlab"
      ? "GitLab 仓库必须使用 group/project 或 group/subgroup/project 路径。"
      : "仓库必须使用 owner/repo 格式。");
  }
  return parts.join("/");
}

export function parseRepositoryLines(value, options = {}) {
  const lines = String(value || "")
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  if (!lines.length) {
    throw new TypeError("请至少填写一个仓库。");
  }
  if (lines.length > 50) {
    throw new TypeError("一次最多分析 50 个仓库。");
  }
  const repositories = lines.map((line) => normalizeRepositoryInput(line, options));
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

export function validateGitLabInstanceDraft({ id, name, baseUrl } = {}) {
  const instanceId = String(id || "").trim();
  const displayName = String(name || "").trim();
  const address = String(baseUrl || "").trim();
  if (!/^[a-z][a-z0-9-]{0,63}$/.test(instanceId)) {
    throw new TypeError("实例 ID 必须以小写字母开头，只能包含小写字母、数字和连字符。");
  }
  if (!displayName || displayName.length > 80) {
    throw new TypeError("实例显示名称不能为空且不能超过 80 个字符。");
  }
  let parsed;
  try {
    parsed = new URL(address);
  } catch {
    throw new TypeError("GitLab 实例基址 URL 无效。");
  }
  const rawPath = rawUrlPath(address);
  if (parsed.protocol !== "https:" || !parsed.hostname || parsed.hostname.endsWith(".") ||
      parsed.username || parsed.password || parsed.search || parsed.hash ||
      address.includes("?") || address.includes("#") ||
      (parsed.port && (Number(parsed.port) < 1 || Number(parsed.port) > 65535)) ||
      parsed.pathname.includes("%") || hasAmbiguousUrlPath(address, rawPath)) {
    throw new TypeError("实例基址必须是无凭据、查询参数、片段或编码歧义的 HTTPS URL。");
  }
  return {
    id: instanceId,
    name: displayName,
    baseUrl: parsed.href.replace(/\/+$/g, "")
  };
}

export function validateAnalysisDraft(draft, { instance = null } = {}) {
  const errors = {};
  const platform = draft.platform || "github";
  const instanceId = String(draft.instanceId || DEFAULT_INSTANCE_IDS[platform] || "").trim();
  let repositories = [];
  try {
    if (!SUPPORTED_PLATFORMS.has(platform)) {
      throw new TypeError("请选择受支持的数据来源。");
    }
    if (!instanceId) {
      throw new TypeError("请选择一个平台实例。");
    }
    repositories = parseRepositoryLines(draft.repositoriesText, { platform, instance });
  } catch (error) {
    errors.repositories = error.message;
  }

  if (draft.prMergeHistory === true && (platform !== "github" || draft.pageResumeV2 === true)) {
    errors.repositories = "PR 合并历史仅支持 GitHub 常规采集，不能与页续传同时启用。";
  }
  if (draft.issueHistory === true && (platform !== "github" || draft.pageResumeV2 === true)) {
    errors.repositories = "Issue 历史仅支持 GitHub 常规采集，不能与页续传同时启用。";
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
      platform,
      instance_id: instanceId,
      repositories,
      since,
      until,
      per_page: perPage,
      max_pages: maxPages,
      ...(platform === "github" && draft.pageResumeV2 === true ? { page_resume_v2: true } : {}),
      ...(platform === "github" && draft.issueHistory === true && draft.pageResumeV2 !== true ? { issue_history: true } : {}),
      ...(platform === "github" && draft.prMergeHistory === true && draft.pageResumeV2 !== true ? { pr_merge_history: true } : {})
    }
  };
}

function parseGitLabInstanceBase(value) {
  if (typeof value !== "string" || !value.trim()) {
    return null;
  }
  try {
    const base = new URL(value);
    if (base.protocol !== "https:" || base.username || base.password || base.search || base.hash ||
        value.includes("?") || value.includes("#") || base.hostname.endsWith(".") ||
        (base.port && (Number(base.port) < 1 || Number(base.port) > 65535)) ||
        base.pathname.includes("%") || hasAmbiguousUrlPath(value)) {
      return null;
    }
    return {
      origin: base.origin,
      path: base.pathname.replace(/\/+$/g, "")
    };
  } catch {
    return null;
  }
}

function rawUrlPath(value) {
  const schemeEnd = value.indexOf("://");
  if (schemeEnd < 0) return value;
  const authorityEnd = value.indexOf("/", schemeEnd + 3);
  return authorityEnd < 0 ? "/" : value.slice(authorityEnd).split(/[?#]/, 1)[0];
}

function hasAmbiguousUrlPath(value, path = rawUrlPath(value)) {
  return value.includes("\\") || value.includes("%") || path.includes("//") ||
    /(^|\/)\.{1,2}(?:\/|$)/.test(path);
}

function pathAfterPrefix(pathname, prefix) {
  const value = prefix ? pathname.slice(prefix.length) : pathname;
  return value.replace(/^\/+|\/+$/g, "");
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
