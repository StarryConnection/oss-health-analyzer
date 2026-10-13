/**
 * 可选贡献结构扩展的展示层转换。
 *
 * 该扩展只存在于新采集的 v2 运行上。运行未生成扩展时后端返回 404，必须显示
 * 中性说明；把它渲染成零值或空结构，会被误读成“该运行确实没有可辨识作者”。
 * 同理，完整空月的集中度是 null（没有可辨识的非 bot 提交），也不能显示为 0。
 */

const MISSING_MESSAGE = "该运行没有生成贡献结构扩展";
const FAILED_MESSAGE = "贡献结构读取失败";

export function contributorStructureMissing(error) {
  return error?.status === 404;
}

export function contributorStructureNotice(error) {
  if (contributorStructureMissing(error)) return MISSING_MESSAGE;
  return FAILED_MESSAGE;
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
export function contributorStructureExportRows(structure, { periods, repositoryId } = {}) {
  if (!structure || !Array.isArray(structure.periods)) return null;
  // 没有平台身份的导出（v1 快照）不接受扩展：否则先看 v2 运行、再切到 v1 运行时，
  // 上一个运行的扩展会被误带进 v1 导出。
  if (!repositoryId) return null;
  if (structure.repository_identity?.repository_id !== repositoryId) {
    return null;
  }
  const rows = contributorStructureRows(structure);
  const allowed = periods instanceof Set ? periods : new Set(periods ?? []);
  if (allowed.size === 0) return rows;
  if (rows.some((row) => !allowed.has(row.period))) return null;
  return rows;
}
