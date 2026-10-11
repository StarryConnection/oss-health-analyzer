const WORKSPACE_ID_PATTERN = /^workspace-[a-f0-9]{64}$/;
const MONTH_PATTERN = /^\d{4}-(0[1-9]|1[0-2])$/;
const VIEW_PREFERENCE_FIELDS = new Set(["runIdentity", "periodRange", "view", "tab", "search"]);

export function createViewPreferenceRestoreLifecycle() {
  let generation = 0;
  let interactionGeneration = 0;
  let currentWorkspaceId = null;

  function begin(workspaceId = null) {
    if (workspaceId !== null &&
        (typeof workspaceId !== "string" || !WORKSPACE_ID_PATTERN.test(workspaceId))) {
      return null;
    }
    currentWorkspaceId = workspaceId;
    const token = Object.freeze({
      generation: ++generation,
      interactionGeneration,
      workspaceId
    });
    return token;
  }

  function isCurrent(token) {
    return Boolean(token && token.generation === generation &&
      token.interactionGeneration === interactionGeneration &&
      token.workspaceId === currentWorkspaceId);
  }

  function isCurrentRequest(token) {
    return Boolean(token && token.generation === generation);
  }

  function bindWorkspace(token, workspaceId) {
    if (!isCurrentRequest(token) || typeof workspaceId !== "string" ||
        !WORKSPACE_ID_PATTERN.test(workspaceId)) {
      return null;
    }
    currentWorkspaceId = workspaceId;
    return Object.freeze({ ...token, workspaceId });
  }

  return Object.freeze({
    begin,
    bindWorkspace,
    cancel() {
      generation += 1;
      currentWorkspaceId = null;
    },
    finish(token) {
      if (!isCurrent(token)) {
        return false;
      }
      generation += 1;
      currentWorkspaceId = null;
      return true;
    },
    finishRequest(token) {
      if (!isCurrentRequest(token)) {
        return false;
      }
      generation += 1;
      currentWorkspaceId = null;
      return true;
    },
    isCurrent,
    isCurrentRequest,
    interactionToken() {
      return interactionGeneration;
    },
    isCurrentInteraction(token) {
      return token === interactionGeneration;
    },
    noteUserAction() {
      interactionGeneration += 1;
    }
  });
}

export function matchRunIdentity(runs, requestedIdentity, identityOf) {
  if (!Array.isArray(runs) || typeof requestedIdentity !== "string" ||
      !requestedIdentity || typeof identityOf !== "function") {
    return null;
  }
  let match = null;
  for (const run of runs) {
    if (identityOf(run) !== requestedIdentity) {
      continue;
    }
    if (match) {
      return null;
    }
    match = run;
  }
  return match;
}

export function restorablePeriodRange(range, availablePeriods) {
  if (!range || typeof range !== "object" || Array.isArray(range) ||
      !Array.isArray(availablePeriods)) {
    return null;
  }
  const { startPeriod, endPeriod } = range;
  if (startPeriod === "" && endPeriod === "") {
    return { startPeriod: "", endPeriod: "" };
  }
  if (typeof startPeriod !== "string" || typeof endPeriod !== "string" ||
      !MONTH_PATTERN.test(startPeriod) || !MONTH_PATTERN.test(endPeriod) ||
      startPeriod > endPeriod) {
    return null;
  }
  const months = new Set(availablePeriods.filter((period) =>
    typeof period === "string" && MONTH_PATTERN.test(period)
  ));
  if (!months.has(startPeriod) || !months.has(endPeriod)) {
    return null;
  }
  const orderedMonths = [...months].sort();
  if (startPeriod === orderedMonths[0] && endPeriod === orderedMonths[orderedMonths.length - 1]) {
    return { startPeriod: "", endPeriod: "" };
  }
  return { startPeriod, endPeriod };
}

export function mergeChangedViewPreferences(saved, current, changedFields) {
  const merged = {
    ...saved,
    periodRange: { ...saved.periodRange }
  };
  for (const field of changedFields) {
    if (!VIEW_PREFERENCE_FIELDS.has(field) || !(field in current)) {
      continue;
    }
    merged[field] = field === "periodRange" && current.periodRange &&
      typeof current.periodRange === "object"
      ? { ...current.periodRange }
      : current[field];
  }
  return merged;
}
