import { generateDiagnosticReport } from "./diagnostics.js";
import { saveDashboardExport } from "./export.js";

const READ_FAILURE = "诊断快照读取失败；原快照仍保留（如有），可重试。";
const GENERATE_FAILURE = "诊断快照生成失败；原快照仍保留（如有），可重试。";
const SAVE_NOTICES = Object.freeze({
  saved: "报告已由桌面应用保存。",
  downloaded: "已交给浏览器下载；请检查下载结果。",
  cancelled: "已取消保存。",
  failed: "报告保存失败，请重试。"
});

function initialState() {
  return Object.freeze({
    reading: false,
    saving: false,
    report: null,
    notice: "",
    noticeKind: ""
  });
}

function reportInputMatchesWorkspace(value, workspaceId) {
  return value?.workspace?.workspace?.id === workspaceId;
}

function saveArtifact(report) {
  return Object.freeze({
    format: "html",
    filename: report.filename,
    mimeType: "text/html;charset=utf-8",
    content: report.html
  });
}

/** Route native saves through the existing bridge and never fall back if pywebview is present but not ready. */
export function saveDiagnosticHtmlArtifact(artifact, {
  windowObject = globalThis.window,
  save = saveDashboardExport
} = {}) {
  const pywebviewPresent = Boolean(windowObject?.pywebview);
  const bridge = pywebviewPresent ? windowObject.pywebview?.api || {} : undefined;
  return save(artifact, { bridge });
}

/** Owns one workspace-scoped read and save lifecycle for the diagnostic panel. */
export function createDiagnosticReportAction({
  getWorkspaceId,
  isControlAvailable,
  readSnapshot,
  save,
  generate = generateDiagnosticReport,
  onState
} = {}) {
  let state = initialState();
  let readAttempt = 0;
  let saveAttempt = 0;
  let activeController = null;
  let reportWorkspaceId = null;
  let disposed = false;

  function publish(patch) {
    if (disposed) return;
    state = Object.freeze({ ...state, ...patch });
    if (typeof onState === "function") onState(state);
  }

  function available() {
    return typeof isControlAvailable === "function" && isControlAvailable() === true;
  }

  function currentWorkspaceId() {
    return typeof getWorkspaceId === "function" ? getWorkspaceId() : null;
  }

  function invalidate() {
    readAttempt += 1;
    saveAttempt += 1;
    activeController?.abort();
    activeController = null;
    reportWorkspaceId = null;
    publish(initialState());
  }

  function dispose() {
    invalidate();
    disposed = true;
  }

  function requestIsCurrent(attempt, workspaceId) {
    if (disposed || attempt !== readAttempt) return false;
    if (workspaceId !== currentWorkspaceId()) {
      invalidate();
      return false;
    }
    return true;
  }

  async function refresh() {
    if (disposed || state.reading || state.saving) return { status: "blocked" };
    if (!available()) return { status: "blocked" };

    const workspaceId = currentWorkspaceId();
    if (typeof workspaceId !== "string" || !workspaceId) {
      publish({ notice: "当前工作区尚不可用，无法生成诊断快照。", noticeKind: "error" });
      return { status: "blocked" };
    }

    const attempt = ++readAttempt;
    const controller = new AbortController();
    activeController = controller;
    publish({ reading: true, notice: "正在读取当前工作区诊断信息…", noticeKind: "info" });

    let phase = "read";
    try {
      if (typeof readSnapshot !== "function") throw new Error("snapshot reader unavailable");
      const input = await readSnapshot({ signal: controller.signal });
      if (!requestIsCurrent(attempt, workspaceId)) return { status: "stale" };
      if (!reportInputMatchesWorkspace(input, workspaceId)) throw new Error("workspace scope changed");
      phase = "generate";
      const report = generate(input);
      if (!requestIsCurrent(attempt, workspaceId)) return { status: "stale" };
      reportWorkspaceId = workspaceId;
      publish({ reading: false, report, notice: "诊断快照已生成。", noticeKind: "success" });
      return { status: "generated" };
    } catch {
      if (!requestIsCurrent(attempt, workspaceId)) return { status: "stale" };
      publish({ reading: false, notice: phase === "read" ? READ_FAILURE : GENERATE_FAILURE, noticeKind: "error" });
      return { status: "failed" };
    } finally {
      if (activeController === controller) activeController = null;
    }
  }

  async function saveReport() {
    if (disposed || state.reading || state.saving || !state.report) return { status: "blocked" };
    const workspaceId = currentWorkspaceId();
    if (typeof workspaceId !== "string" || workspaceId !== reportWorkspaceId) {
      invalidate();
      return { status: "stale" };
    }

    const report = state.report;
    const artifact = saveArtifact(report);
    const attempt = ++saveAttempt;
    const readGeneration = readAttempt;
    publish({ saving: true, notice: "正在打开保存操作…", noticeKind: "info" });

    let result;
    try {
      result = typeof save === "function" ? await save(artifact) : null;
    } catch {
      result = null;
    }
    if (disposed || attempt !== saveAttempt || readGeneration !== readAttempt ||
        workspaceId !== currentWorkspaceId() || state.report !== report) {
      return { status: "stale" };
    }

    const status = Object.hasOwn(SAVE_NOTICES, result?.status) ? result.status : "failed";
    publish({ saving: false, notice: SAVE_NOTICES[status], noticeKind: status === "saved" || status === "downloaded" ? "success" : status === "cancelled" ? "info" : "error" });
    return { status };
  }

  return {
    refresh,
    save: saveReport,
    invalidate,
    dispose,
    get state() { return state; }
  };
}
