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
