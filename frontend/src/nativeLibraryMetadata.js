import {
  clearLibraryMetadata, emptyLibraryMetadata, isValidLibraryMetadata,
  readLibraryMetadata, saveLibraryMetadata
} from "./libraryMetadata.js";
import {detectNativeStorageBackend, expectsNativeBridge, waitWithAbort} from "./nativeViewPreferences.js";

const METHODS = ["load_library_metadata", "save_library_metadata", "clear_library_metadata"];
const MESSAGES = {
  load: "收藏和备注读取失败，当前数据仍可查看；重新读取后再修改。",
  save: "收藏和备注保存失败，原有记录仍保留；请重试。",
  clear: "收藏和备注清除失败，原有记录仍保留。"
};
const validScope = id => typeof id === "string" && /^workspace-[a-f0-9]{64}$/.test(id);

export function createNativeLibraryMetadata({windowObject = globalThis.window, browserStorage,
  bridgeReadyTimeoutMs = 500} = {}) {
  let backendPromise = null;
  let backend = null;
  let writeQueue = Promise.resolve();
  const failed = (operation, workspaceId) => ({status:"failed",workspaceId,message:MESSAGES[operation]});
  function resolveBackend(signal) {
    if (backend?.kind === "browser" && expectsNativeBridge(windowObject)) {
      backend = null; backendPromise = null;
    }
    if (!backendPromise) {
      backendPromise = detectNativeStorageBackend(windowObject, bridgeReadyTimeoutMs, METHODS)
        .then(value => {backend = value; return value;});
    }
    return waitWithAbort(backendPromise, signal);
  }
  async function load(workspaceId, {signal} = {}) {
    if (!validScope(workspaceId)) return failed("load",workspaceId);
    try {
      const target = await resolveBackend(signal);
      if (target.status === "cancelled") return {status:"cancelled",workspaceId};
      if (target.kind === "browser") {
        const result = browserStorage === undefined ? readLibraryMetadata(workspaceId)
          : readLibraryMetadata(workspaceId,browserStorage);
        return result.status === "loaded" ? {status:"loaded",workspaceId,metadata:result.metadata}
          : failed("load",workspaceId);
      }
      if (typeof target.api.load_library_metadata !== "function") return failed("load",workspaceId);
      const result = await waitWithAbort(Promise.resolve().then(() => target.api.load_library_metadata(workspaceId)),signal);
      if (result?.status === "cancelled") return {status:"cancelled",workspaceId};
      if (result?.status !== "loaded") return failed("load",workspaceId);
      const metadata = result.metadata === null ? emptyLibraryMetadata(workspaceId) : result.metadata;
      if (!isValidLibraryMetadata(metadata,workspaceId)) return failed("load",workspaceId);
      return {status:"loaded",workspaceId,metadata:structuredClone(metadata)};
    } catch {return failed("load",workspaceId);}
  }
  function write(operation,workspaceId,value) {
    if (!validScope(workspaceId) || operation === "save" && !isValidLibraryMetadata(value,workspaceId)) {
      return Promise.resolve(failed(operation,workspaceId));
    }
    const payload = operation === "save" ? structuredClone(value) : null;
    const perform = async () => {
      try {
        const target = await resolveBackend();
        const expected = operation === "save" ? "saved" : "cleared";
        if (target.kind === "browser") {
          const ok = operation === "save"
            ? browserStorage === undefined ? saveLibraryMetadata(workspaceId,payload)
              : saveLibraryMetadata(workspaceId,payload,browserStorage)
            : browserStorage === undefined ? clearLibraryMetadata(workspaceId)
              : clearLibraryMetadata(workspaceId,browserStorage);
          return ok ? {status:expected,workspaceId} : failed(operation,workspaceId);
        }
        const method = operation === "save" ? "save_library_metadata" : "clear_library_metadata";
        if (typeof target.api[method] !== "function") return failed(operation,workspaceId);
        const result = operation === "save" ? await target.api[method](workspaceId,payload)
          : await target.api[method](workspaceId);
        return result?.status === expected ? {status:expected,workspaceId} : failed(operation,workspaceId);
      } catch {return failed(operation,workspaceId);}
    };
    const result = writeQueue.then(perform,perform);
    writeQueue = result.then(()=>undefined,()=>undefined);
    return result;
  }
  return Object.freeze({load,save:(workspaceId,value)=>write("save",workspaceId,value),
    clear:workspaceId=>write("clear",workspaceId)});
}
