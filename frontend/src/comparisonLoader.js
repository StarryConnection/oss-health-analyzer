import { validateCandidateSnapshot } from "./candidateHealth.js";
import {
  isCoverageDocumentFor,
  isHealthDocumentFor,
  isHealthExplanationFor,
  isMetricsDocumentFor,
  runIdentity,
  sameRepositoryIdentity
} from "./workspace.js";

export const COMPARISON_ITEM_LIMIT = 4;
export const COMPARISON_LOAD_CONCURRENCY = 2;

const MONTH_PATTERN = /^\d{4}-(0[1-9]|1[0-2])$/;
const SNAPSHOT_FIELDS = Object.freeze([
  "schemaVersion",
  "repositoryIdentity",
  "repo",
  "runId",
  "startPeriod",
  "endPeriod",
  "summary",
  "metrics",
  "coverage",
  "health",
  "healthExplanation",
  "calibratedHealth",
  "calibratedExplanation"
]);

function isRecord(value) {
  return Boolean(value && typeof value === "object" && !Array.isArray(value));
}

function validRange(startPeriod, endPeriod) {
  return (startPeriod === "" || MONTH_PATTERN.test(startPeriod)) &&
    (endPeriod === "" || MONTH_PATTERN.test(endPeriod)) &&
    (!startPeriod || !endPeriod || startPeriod <= endPeriod);
}

function immutableRun(run) {
  const copy = { ...run };
  if (isRecord(run.repository_identity)) {
    copy.repository_identity = Object.freeze({ ...run.repository_identity });
  }
  return Object.freeze(copy);
}

function validRun(run) {
  return isRecord(run) && typeof run.repo === "string" && run.repo.length > 0 &&
    typeof run.source_run_id === "string" && run.source_run_id.length > 0 &&
    typeof runIdentity(run) === "string" && runIdentity(run).length > 0;
}

function snapshotMatchesRun(snapshot, run, startPeriod, endPeriod) {
  if (!isRecord(snapshot) || SNAPSHOT_FIELDS.some((field) => !Object.hasOwn(snapshot, field))) {
    return false;
  }

  const isV2 = run.schema_version === 2;
  const expectedSchemaVersion = isV2 ? 2 : 1;
  if (snapshot.schemaVersion !== expectedSchemaVersion ||
      snapshot.repo !== run.repo || snapshot.runId !== run.source_run_id ||
      snapshot.startPeriod !== startPeriod || snapshot.endPeriod !== endPeriod ||
      !isRecord(snapshot.summary) || !isRecord(snapshot.metrics) ||
      !Array.isArray(snapshot.metrics.items) || !isRecord(snapshot.coverage)) {
    return false;
  }

  if (isV2) {
    if (!sameRepositoryIdentity(snapshot.repositoryIdentity, run.repository_identity)) {
      return false;
    }
  } else if (snapshot.repositoryIdentity !== null) {
    return false;
  }

  const repositoryId = isV2 ? run.repository_identity.repository_id : "";
  const identityOptions = {
    repo: run.repo,
    runId: run.source_run_id,
    repositoryId,
    repositoryIdentity: isV2 ? run.repository_identity : null,
    startPeriod,
    endPeriod
  };
  if (snapshot.summary.repo !== run.repo ||
      snapshot.summary.source_run_id !== run.source_run_id ||
      (isV2
        ? snapshot.summary.schema_version !== 2 ||
          !sameRepositoryIdentity(snapshot.summary.repository_identity, run.repository_identity)
        : snapshot.summary.schema_version === 2) ||
      !isMetricsDocumentFor(snapshot.metrics, identityOptions) ||
      !isCoverageDocumentFor(snapshot.coverage, identityOptions)) {
    return false;
  }

  for (const [document, modelId] of [
    [snapshot.health, "baseline-v1"],
    [snapshot.calibratedHealth, "calibrated-v1"]
  ]) {
    if (document !== null && !isHealthDocumentFor(document, { ...identityOptions, modelId })) {
      return false;
    }
  }
  for (const [explanation, modelId, health] of [
    [snapshot.healthExplanation, "baseline-v1", snapshot.health],
    [snapshot.calibratedExplanation, "calibrated-v1", snapshot.calibratedHealth]
  ]) {
    if (explanation !== null && !isHealthExplanationFor(explanation, {
      ...identityOptions,
      modelId,
      ...(health ? { healthPeriods: health.periods } : {})
    })) {
      return false;
    }
  }
  const hasCandidateHealth = Object.hasOwn(snapshot, "candidateHealth");
  const hasCandidateExplanation = Object.hasOwn(snapshot, "candidateExplanation");
  if (hasCandidateHealth !== hasCandidateExplanation) return false;
  const candidatePresent = snapshot.candidateHealth != null || snapshot.candidateExplanation != null;
  if ((run.candidate_health_available === true) !== candidatePresent) return false;
  try {
    validateCandidateSnapshot(snapshot);
  } catch {
    return false;
  }
  return true;
}

function safeError(error, run) {
  const status = Number.isInteger(error?.status) && error.status >= 100 && error.status <= 599
    ? error.status
    : 0;
  const code = typeof error?.code === "string" && /^[A-Za-z0-9_-]{1,80}$/.test(error.code)
    ? error.code
    : "";
  let message = "该运行成果读取失败，可只重试此项。";
  if (code === "candidate_protocol_unavailable") {
    message = "candidate-v1 签名核验协议缺失或版本不支持；请重新读取配套服务或使用本轮新包。";
  } else if (status === 401) {
    message = "本机读取会话已失效，请重新打开工作区。";
  } else if (status === 403) {
    message = "本机会话无权读取该运行成果（403）。";
  } else if (status === 404) {
    message = run?.candidate_health_available === true
      ? "运行列表标记候选已生成，但候选健康结果或解释缺失（404）；可只重试此项。"
      : "该运行缺少所需成果文件或健康结果（404）。";
  }
  return Object.freeze({ status, code, message });
}

function entryState(run, key, status = "idle", snapshot = null, error = null) {
  return Object.freeze({ run, runIdentity: key, status, snapshot, error });
}

function makeState(generation, scope, items) {
  return Object.freeze({
    generation,
    workspaceId: scope.workspaceId,
    startPeriod: scope.startPeriod,
    endPeriod: scope.endPeriod,
    items: Object.freeze(items)
  });
}

/** Manages up to four independent comparison reads without retaining a cache. */
export function createComparisonLoader({ loadSnapshot, onState } = {}) {
  if (typeof loadSnapshot !== "function") {
    throw new TypeError("loadSnapshot must be a function");
  }

  let generation = 0;
  let disposed = false;
  let activePool = null;
  let state = makeState(0, { workspaceId: "", startPeriod: "", endPeriod: "" }, []);

  function publish(next) {
    if (disposed) return;
    state = next;
    if (typeof onState === "function") {
      try {
        onState(state);
      } catch {
        // UI observers must not break request cleanup or other comparison items.
      }
    }
  }

  function isCurrent(pool) {
    return !disposed && !pool.stopped && activePool === pool &&
      generation === pool.generation;
  }

  function stopPool(pool) {
    if (!pool || pool.stopped) return;
    pool.stopped = true;
    pool.controllers.forEach((controller) => controller.abort());
    for (const task of pool.queue.splice(0)) {
      task.resolve({ status: "stale", runIdentity: task.runIdentity });
    }
  }

  function updateItem(pool, key, patch) {
    if (!isCurrent(pool)) return false;
    const index = state.items.findIndex((item) => item.runIdentity === key);
    if (index < 0) return false;
    const items = [...state.items];
    items[index] = entryState(
      items[index].run,
      key,
      patch.status ?? items[index].status,
      Object.hasOwn(patch, "snapshot") ? patch.snapshot : items[index].snapshot,
      Object.hasOwn(patch, "error") ? patch.error : items[index].error
    );
    publish(makeState(pool.generation, pool.scope, items));
    return isCurrent(pool);
  }

  async function readOne(pool, task) {
    const controller = new AbortController();
    pool.controllers.add(controller);
    const item = state.items.find((candidate) => candidate.runIdentity === task.runIdentity);
    if (!item || !isCurrent(pool)) {
      pool.controllers.delete(controller);
      return { status: "stale", runIdentity: task.runIdentity };
    }

    if (item.status !== "loading" &&
        !updateItem(pool, task.runIdentity, { status: "loading", snapshot: null, error: null })) {
      controller.abort();
      pool.controllers.delete(controller);
      return { status: "stale", runIdentity: task.runIdentity };
    }

    if (!isCurrent(pool) || controller.signal.aborted) {
      pool.controllers.delete(controller);
      return { status: "stale", runIdentity: task.runIdentity };
    }

    try {
      const snapshot = await loadSnapshot(item.run, {
        signal: controller.signal,
        startPeriod: pool.scope.startPeriod,
        endPeriod: pool.scope.endPeriod
      });
      if (!isCurrent(pool) || controller.signal.aborted) {
        return { status: "stale", runIdentity: task.runIdentity };
      }
      if (!snapshotMatchesRun(
        snapshot,
        item.run,
        pool.scope.startPeriod,
        pool.scope.endPeriod
      )) {
        updateItem(pool, task.runIdentity, {
          status: "error",
          snapshot: null,
          error: Object.freeze({
            status: 0,
            code: "snapshot_identity_mismatch",
            message: "读取到的快照与所选运行或月份窗口不一致。"
          })
        });
        return { status: "error", runIdentity: task.runIdentity };
      }
      if (!updateItem(pool, task.runIdentity, {
        status: "success",
        snapshot,
        error: null
      })) {
        return { status: "stale", runIdentity: task.runIdentity };
      }
      return { status: "success", runIdentity: task.runIdentity, snapshot };
    } catch (error) {
      if (!isCurrent(pool) || controller.signal.aborted) {
        return { status: "stale", runIdentity: task.runIdentity };
      }
      updateItem(pool, task.runIdentity, {
        status: "error",
        snapshot: null,
        error: safeError(error, item.run)
      });
      return { status: "error", runIdentity: task.runIdentity };
    } finally {
      pool.controllers.delete(controller);
    }
  }

  function pump(pool) {
    if (!isCurrent(pool)) return;
    while (pool.active < COMPARISON_LOAD_CONCURRENCY && pool.queue.length > 0) {
      const task = pool.queue.shift();
      if (!isCurrent(pool)) {
        task.resolve({ status: "stale", runIdentity: task.runIdentity });
        continue;
      }
      pool.active += 1;
      readOne(pool, task)
        .then(task.resolve)
        .finally(() => {
          pool.active -= 1;
          pump(pool);
        });
    }
  }

  function enqueue(pool, runIdentityValue) {
    return new Promise((resolve) => {
      if (!isCurrent(pool)) {
        resolve({ status: "stale", runIdentity: runIdentityValue });
        return;
      }
      pool.queue.push({ runIdentity: runIdentityValue, resolve });
      pump(pool);
    });
  }

  function load(runs, options = {}) {
    if (disposed) return Promise.resolve({ status: "blocked" });

    stopPool(activePool);
    const nextGeneration = ++generation;
    const scopeInput = isRecord(options) ? options : {};
    const scope = {
      workspaceId: typeof scopeInput.workspaceId === "string" ? scopeInput.workspaceId : "",
      startPeriod: scopeInput.startPeriod ?? "",
      endPeriod: scopeInput.endPeriod ?? ""
    };
    activePool = null;

    if (typeof scope.startPeriod !== "string" || typeof scope.endPeriod !== "string" ||
        !validRange(scope.startPeriod, scope.endPeriod) || !Array.isArray(runs) ||
        runs.length > COMPARISON_ITEM_LIMIT || runs.some((run) => !validRun(run))) {
      publish(makeState(nextGeneration, {
        workspaceId: scope.workspaceId,
        startPeriod: typeof scope.startPeriod === "string" ? scope.startPeriod : "",
        endPeriod: typeof scope.endPeriod === "string" ? scope.endPeriod : ""
      }, []));
      return Promise.resolve({ status: "invalid" });
    }

    const keyedRuns = runs.map((run) => ({ run: immutableRun(run), key: runIdentity(run) }));
    if (new Set(keyedRuns.map(({ key }) => key)).size !== keyedRuns.length) {
      publish(makeState(nextGeneration, scope, []));
      return Promise.resolve({ status: "invalid" });
    }

    const pool = {
      generation: nextGeneration,
      scope,
      active: 0,
      queue: [],
      controllers: new Set(),
      stopped: false
    };
    activePool = pool;
    publish(makeState(nextGeneration, scope, keyedRuns.map(({ run, key }) => entryState(run, key))));
    if (!isCurrent(pool)) return Promise.resolve({ status: "stale" });

    return Promise.all(keyedRuns.map(({ key }) => enqueue(pool, key)))
      .then((results) => ({
        status: isCurrent(pool) ? "completed" : "stale",
        results
      }));
  }

  function retry(runIdentityValue) {
    if (disposed || !activePool || !isCurrent(activePool)) {
      return Promise.resolve({ status: "blocked" });
    }
    const pool = activePool;
    const item = state.items.find((candidate) => candidate.runIdentity === runIdentityValue);
    if (!item || item.status !== "error") {
      return Promise.resolve({ status: "blocked" });
    }
    if (!updateItem(pool, runIdentityValue, { status: "loading", snapshot: null, error: null })) {
      return Promise.resolve({ status: "stale" });
    }
    return enqueue(pool, runIdentityValue).then((result) =>
      isCurrent(pool) ? result : { status: "stale", runIdentity: runIdentityValue }
    );
  }

  function invalidate() {
    if (disposed) return;
    stopPool(activePool);
    const currentScope = {
      workspaceId: state.workspaceId,
      startPeriod: state.startPeriod,
      endPeriod: state.endPeriod
    };
    const nextGeneration = ++generation;
    activePool = null;
    publish(makeState(nextGeneration, currentScope,
      state.items.map((item) => entryState(item.run, item.runIdentity))));
  }

  function dispose() {
    if (disposed) return;
    stopPool(activePool);
    generation += 1;
    activePool = null;
    state = makeState(generation, {
      workspaceId: state.workspaceId,
      startPeriod: state.startPeriod,
      endPeriod: state.endPeriod
    }, []);
    disposed = true;
  }

  return {
    load,
    retry,
    invalidate,
    dispose,
    get state() { return state; }
  };
}
