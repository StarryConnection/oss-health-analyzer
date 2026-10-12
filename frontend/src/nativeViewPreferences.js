import {
  clearViewPreferences,
  defaultViewPreferences,
  loadViewPreferences,
  normalizeViewPreferences,
  saveViewPreferences,
  VIEW_PREFERENCES_VERSION
} from "./viewPreferences.js";

const WORKSPACE_ID_PATTERN = /^workspace-[a-f0-9]{64}$/;
const DEFAULT_BRIDGE_WAIT_MS = 500;

const FAILURE_MESSAGES = Object.freeze({
  load: "桌面视图偏好读取失败；本次未恢复或保存偏好。",
  save: "桌面视图偏好保存失败；当前页面仍可使用，但关闭后可能不会保留。",
  clear: "桌面视图偏好清除失败；原有偏好可能仍保留。"
});

function isWorkspaceId(value) {
  return typeof value === "string" && WORKSPACE_ID_PATTERN.test(value);
}

function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function isNativePayload(workspaceId, value) {
  return isRecord(value) && value.version === VIEW_PREFERENCES_VERSION &&
    value.workspaceId === workspaceId && typeof value.runIdentity === "string" &&
    isRecord(value.periodRange) && typeof value.periodRange.startPeriod === "string" &&
    typeof value.periodRange.endPeriod === "string" && typeof value.view === "string" &&
    typeof value.tab === "string" && typeof value.search === "string";
}

function normalizeNativePreferences(workspaceId, value) {
  if (!isNativePayload(workspaceId, value)) {
    return defaultViewPreferences();
  }
  return normalizeViewPreferences(value);
}

function nativeTarget(windowObject) {
  return {
    kind: "native",
    api: windowObject?.pywebview?.api || {}
  };
}

export function expectsNativeBridge(windowObject) {
  return Boolean(windowObject?.pywebview || windowObject?.chrome?.webview);
}

function hasPreferenceBridge(windowObject, methods) {
  return methods
    .every((name) => typeof windowObject?.pywebview?.api?.[name] === "function");
}

export function detectNativeStorageBackend(windowObject, bridgeReadyTimeoutMs,
  methods = ["load_view_preferences", "save_view_preferences", "clear_view_preferences"]) {
  if (hasPreferenceBridge(windowObject, methods)) {
    return Promise.resolve(nativeTarget(windowObject));
  }
  if (!windowObject || typeof windowObject.addEventListener !== "function" ||
      typeof windowObject.removeEventListener !== "function") {
    return Promise.resolve(expectsNativeBridge(windowObject)
      ? nativeTarget(windowObject) : { kind: "browser" });
  }

  return new Promise((resolve) => {
    let settled = false;
    let timer = null;
    const finish = (target) => {
      if (settled) {
        return;
      }
      settled = true;
      windowObject.removeEventListener("pywebviewready", onReady);
      if (timer !== null) {
        clearTimeout(timer);
      }
      resolve(target);
    };
    const onReady = () => finish(nativeTarget(windowObject));

    windowObject.addEventListener("pywebviewready", onReady, { once: true });
    timer = setTimeout(() => {
      finish(expectsNativeBridge(windowObject)
        ? nativeTarget(windowObject)
        : { kind: "browser" });
    }, expectsNativeBridge(windowObject) ? Math.max(bridgeReadyTimeoutMs, 4000) : bridgeReadyTimeoutMs);
  });
}

export function waitWithAbort(promise, signal) {
  if (!signal) {
    return promise;
  }
  if (signal.aborted) {
    return Promise.resolve({ status: "cancelled" });
  }
  return new Promise((resolve, reject) => {
    const onAbort = () => {
      signal.removeEventListener("abort", onAbort);
      resolve({ status: "cancelled" });
    };
    signal.addEventListener("abort", onAbort, { once: true });
    promise.then((value) => {
      signal.removeEventListener("abort", onAbort);
      resolve(value);
    }, (error) => {
      signal.removeEventListener("abort", onAbort);
      reject(error);
    });
  });
}

function browserLoad(workspaceId, browserStorage) {
  const preferences = browserStorage === undefined
    ? loadViewPreferences(workspaceId)
    : loadViewPreferences(workspaceId, browserStorage);
  return { status: "loaded", workspaceId, preferences };
}

function browserSave(workspaceId, payload, browserStorage) {
  const saved = browserStorage === undefined
    ? saveViewPreferences(workspaceId, payload)
    : saveViewPreferences(workspaceId, payload, browserStorage);
  return saved
    ? { status: "saved", workspaceId }
    : { status: "failed", workspaceId, message: FAILURE_MESSAGES.save };
}

function browserClear(workspaceId, browserStorage) {
  const cleared = browserStorage === undefined
    ? clearViewPreferences(workspaceId)
    : clearViewPreferences(workspaceId, browserStorage);
  return cleared
    ? { status: "cleared", workspaceId }
    : { status: "failed", workspaceId, message: FAILURE_MESSAGES.clear };
}

export function createNativeViewPreferences({
  windowObject = globalThis.window,
  browserStorage,
  bridgeReadyTimeoutMs = DEFAULT_BRIDGE_WAIT_MS
} = {}) {
  let resolvedBackend = null;
  let backendPromise = null;
  let writeQueue = Promise.resolve();

  function resolveBackend(signal) {
    if (resolvedBackend?.kind === "browser" && expectsNativeBridge(windowObject)) {
      resolvedBackend = null;
      backendPromise = null;
    }
    if (!backendPromise) {
      backendPromise = detectNativeStorageBackend(
        windowObject,
        Math.max(0, Number(bridgeReadyTimeoutMs) || 0)
      ).then((backend) => {
        resolvedBackend = backend;
        return backend;
      });
    }
    if (resolvedBackend) {
      return waitWithAbort(Promise.resolve(resolvedBackend), signal);
    }
    return waitWithAbort(backendPromise, signal);
  }

  function enqueueWrite(operation) {
    const result = writeQueue.then(operation, operation);
    writeQueue = result.then(() => undefined, () => undefined);
    return result;
  }

  async function load(workspaceId, { signal } = {}) {
    if (!isWorkspaceId(workspaceId)) {
      return { status: "failed", workspaceId, message: FAILURE_MESSAGES.load };
    }
    try {
      const backend = await resolveBackend(signal);
      if (backend?.status === "cancelled") {
        return { status: "cancelled", workspaceId };
      }
      if (backend.kind === "browser") {
        return browserLoad(workspaceId, browserStorage);
      }
      if (typeof backend.api.load_view_preferences !== "function") {
        return { status: "failed", workspaceId, message: FAILURE_MESSAGES.load };
      }
      const result = await waitWithAbort(
        Promise.resolve().then(() => backend.api.load_view_preferences(workspaceId)),
        signal
      );
      if (result?.status === "cancelled") {
        return { status: "cancelled", workspaceId };
      }
      if (result?.status !== "loaded") {
        return { status: "failed", workspaceId, message: FAILURE_MESSAGES.load };
      }
      return {
        status: "loaded",
        workspaceId,
        preferences: result.preferences === null
          ? defaultViewPreferences()
          : normalizeNativePreferences(workspaceId, result.preferences)
      };
    } catch {
      return { status: "failed", workspaceId, message: FAILURE_MESSAGES.load };
    }
  }

  function save(workspaceId, value) {
    if (!isWorkspaceId(workspaceId)) {
      return Promise.resolve({ status: "failed", workspaceId, message: FAILURE_MESSAGES.save });
    }
    const payload = {
      version: VIEW_PREFERENCES_VERSION,
      workspaceId,
      ...normalizeViewPreferences(value)
    };
    return enqueueWrite(async () => {
      try {
        const backend = await resolveBackend();
        if (backend.kind === "browser") {
          return browserSave(workspaceId, payload, browserStorage);
        }
        if (typeof backend.api.save_view_preferences !== "function") {
          return { status: "failed", workspaceId, message: FAILURE_MESSAGES.save };
        }
        const result = await backend.api.save_view_preferences(workspaceId, payload);
        return result?.status === "saved"
          ? { status: "saved", workspaceId }
          : { status: "failed", workspaceId, message: FAILURE_MESSAGES.save };
      } catch {
        return { status: "failed", workspaceId, message: FAILURE_MESSAGES.save };
      }
    });
  }

  function clear(workspaceId) {
    if (!isWorkspaceId(workspaceId)) {
      return Promise.resolve({ status: "failed", workspaceId, message: FAILURE_MESSAGES.clear });
    }
    return enqueueWrite(async () => {
      try {
        const backend = await resolveBackend();
        if (backend.kind === "browser") {
          return browserClear(workspaceId, browserStorage);
        }
        if (typeof backend.api.clear_view_preferences !== "function") {
          return { status: "failed", workspaceId, message: FAILURE_MESSAGES.clear };
        }
        const result = await backend.api.clear_view_preferences(workspaceId);
        return result?.status === "cleared"
          ? { status: "cleared", workspaceId }
          : { status: "failed", workspaceId, message: FAILURE_MESSAGES.clear };
      } catch {
        return { status: "failed", workspaceId, message: FAILURE_MESSAGES.clear };
      }
    });
  }

  return Object.freeze({ load, save, clear });
}
