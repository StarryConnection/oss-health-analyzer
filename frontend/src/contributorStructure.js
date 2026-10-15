/**
 * 可选贡献结构扩展的展示层转换。
 *
 * 扩展只存在于带 source 证据的 v1/v2 运行上。运行未生成扩展时后端返回 404，必须
 * 显示中性说明；把它渲染成零值或空结构，会被误读成“该运行确实没有可辨识作者”。
 * 同理，完整空月的集中度是 null（没有可辨识的非 bot 提交），也不能显示为 0。
 */

import { isV2RepositoryIdentity, sameRepositoryIdentity } from "./workspace.js";

const MISSING_MESSAGE = "该运行没有生成贡献结构扩展";
const FAILED_MESSAGE = "贡献结构读取失败";
const PROTECTED_MESSAGE = "贡献结构需要有效的本地应用会话；当前会话不可用或未授权";
const LEGACY_FIELDS = [
  "schema_version", "kind", "curated_schema_version", "repo", "source_run_id", "source", "periods"
];
const V2_FIELDS = [...LEGACY_FIELDS, "repository_identity"];

export function contributorStructureMissing(error) {
  return error?.status === 404;
}

export function contributorStructureNotice(error) {
  if (contributorStructureMissing(error)) return MISSING_MESSAGE;
  if (error?.status === 401 || error?.status === 403) return PROTECTED_MESSAGE;
  return FAILED_MESSAGE;
}

export function contributorStructureMatchesRun(structure, run) {
  const schemaVersion = run?.schema_version === 2 ? 2
    : run?.schema_version === undefined || run?.schema_version === 1 ? 1 : null;
  if (!structure || !run || structure.schema_version !== 1 ||
      structure.kind !== "contributor_structure" ||
      !schemaVersion || structure.curated_schema_version !== schemaVersion ||
      structure.repo !== run.repo || structure.source_run_id !== run.source_run_id ||
      !Array.isArray(structure.periods)) {
    return false;
  }
  const fields = schemaVersion === 1 ? LEGACY_FIELDS
    : schemaVersion === 2 ? V2_FIELDS : null;
  if (!fields || Object.keys(structure).length !== fields.length ||
      fields.some((field) => !Object.hasOwn(structure, field))) {
    return false;
  }
  if (schemaVersion === 1) {
    return !Object.hasOwn(structure, "repository_identity");
  }
  return isV2RepositoryIdentity(run.repository_identity) &&
    sameRepositoryIdentity(structure.repository_identity, run.repository_identity);
}

export function contributorStructureRows(structure) {
  const periods = Array.isArray(structure?.periods) ? structure.periods : [];
  return periods.map((period) => ({
    period: period.period,
    status: period.status,
    observed: period.observed_commit_count,
    identifiedAccounts: period.identified_account_commit_count,
    identifiedAuthors: period.identified_account_author_count,
    coverage: period.account_id_coverage_share ?? null,
    unknownAuthors: period.unknown_author_commit_count,
    bots: period.known_bot_commit_count,
    top1: period.concentration?.top1_share ?? null,
    top3: period.concentration?.top3_share ?? null,
    retention: period.retention?.retention_share ?? null,
    note: period.reason ?? period.concentration?.reason ?? null
  }));
}

/**
 * 把扩展投影成导出用的逐月行。
 *
 * 与展示层不同，导出必须与快照的严格校验同等严格：身份不符、结构缺失或月份
 * 超出导出范围时返回 null，由调用方决定拒绝导出还是省略扩展，而不是静默导出
 * 越界或来源不符的数据。
 */
export function contributorStructureExportRows(structure, {
  periods, schemaVersion = 1, repo, runId, repositoryIdentity = null
} = {}) {
  if (!contributorStructureMatchesRun(structure, {
    schema_version: schemaVersion, repo, source_run_id: runId,
    repository_identity: repositoryIdentity
  })) return null;
  const rows = contributorStructureRows(structure);
  const allowed = periods instanceof Set ? periods : new Set(periods ?? []);
  if (allowed.size === 0) return rows;
  if (rows.some((row) => !allowed.has(row.period))) return null;
  return rows;
}
