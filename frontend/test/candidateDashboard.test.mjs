import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import test from "node:test";

const source = (relativePath) => readFileSync(
  fileURLToPath(new URL(relativePath, import.meta.url)),
  "utf8"
).replace(/\r\n?/g, "\n");

const APP = source("../src/App.vue");
const SCORE = source("../src/components/ScoreExplanation.vue");
const COMPARISON = source("../src/components/ComparisonPanel.vue");
const GUIDE = source("../src/components/UsageGuide.vue");

function sourceBlock(text, startMarker, endMarker) {
  const start = text.indexOf(startMarker);
  assert.notEqual(start, -1, `缺少源码标记：${startMarker}`);
  const end = text.indexOf(endMarker, start + startMarker.length);
  assert.notEqual(end, -1, `缺少源码结束标记：${endMarker}`);
  return text.slice(start, end);
}

function sourceFunction(text, name) {
  const match = text.match(new RegExp(`function ${name}\\([^)]*\\) \\{[\\s\\S]*?\\n\\}`));
  assert.ok(match, `缺少纯函数：${name}`);
  return new Function(`return (${match[0]})`)();
}

test("看板只在可信 candidate_health_available 标记下成对请求候选，且请求共享 AbortSignal", () => {
  const read = sourceBlock(APP, "function beginCandidateHealthRead", "function applyCandidateHealthRead");
  assert.match(read, /run\?\.candidate_health_available === true/);
  assert.match(read, /if \(!candidateHealthRequested\.value\)/);
  assert.match(read, /model: "candidate-v1", signal: controller\.signal/);
  assert.match(read, /fetchRepositoryHealth\(repositoryId, run\.source_run_id, options\)/);
  assert.match(read, /fetchRepositoryHealthExplanation\(repositoryId, run\.source_run_id, options\)/);
  assert.match(read, /fetchHealth\(run\.repo, run\.source_run_id, options\)/);
  assert.match(read, /fetchHealthExplanation\(run\.repo, run\.source_run_id, options\)/);
  assert.match(read, /Promise\.allSettled\(requests\.map/);
});

test("候选读取有独立代次、切换重读与卸载取消保护", () => {
  assert.match(APP, /candidateRead\.generation !== candidateHealthGeneration/);
  assert.match(APP, /candidateHealthAbortController\?\.abort\(\)/);
  assert.match(APP, /candidateHealthGeneration \+= 1/);
  assert.match(APP, /onBeforeUnmount\(\(\) => \{\s*candidateHealthAbortController\?\.abort\(\)/);
  assert.match(APP, /validateCandidateSnapshot\(\{/);
  assert.match(APP, /candidateHealthError\.value = \["candidate_signature_material_missing", "candidate_signature_material_unsupported"\]\.includes\(error\?\.code\)/);
  assert.match(APP, /请重新读取配套服务或使用本轮新包，已阻止导出/);
  assert.match(APP, /: "candidate-v1 冻结证据未通过完整性校验/);
});

test("候选读取失败、404错配和无候选分别呈现；冻结快照总含固定候选键", () => {
  assert.match(APP, /candidateHealth: candidateHealth\.value/);
  assert.match(APP, /candidateExplanation: candidateHealthExplanation\.value/);
  assert.match(APP, /candidateRequested: candidateHealthRequested\.value/);
  assert.match(APP, /candidateHealthReadFailed: candidateHealthReadFailed\.value/);
  assert.match(APP, /candidateExplanationReadFailed: candidateExplanationReadFailed\.value/);
  assert.match(APP, /candidateExplanationNotFound: candidateExplanationNotFound\.value/);
  assert.match(APP, /当前运行未生成 candidate-v1。旧运行不会自动重算/);
  assert.match(APP, /这不是“未生成”状态，已阻止导出/);
  assert.match(APP, /均返回 404；候选成果状态不一致，已阻止导出/);
  assert.match(APP, /candidateHealth: candidateHealth\.value,[\s\S]*?candidateExplanation: candidateHealthExplanation\.value/);
});

test("旧双模型图表和变量槽保持独立，候选在可选独立区且不会随隐藏丢出快照", () => {
  const chart = sourceBlock(APP, "const healthChartOption = computed", "const activityChartOption = computed");
  assert.match(chart, /baseline-v1 总分/);
  assert.match(chart, /calibrated-v1 总分/);
  assert.doesNotMatch(chart, /candidate-v1/);
  assert.match(APP, /:aria-pressed="candidateAreaVisible"/);
  assert.match(APP, /v-if="candidateAreaVisible" id="candidate-health-area"/);
  assert.match(APP, /modelId === "candidate-v1"\) candidateAreaVisible\.value = true/);
  assert.match(APP, /: "candidate-score-explanation"/);
  assert.match(APP, /:model-label="candidate-v1"|model-label="candidate-v1"/);
  assert.match(APP, /candidate-v1 · 候选／未完成真实校准/);
});

test("候选解释将参考量与耗时封顶区分，并展示保存的历史基期、0 与 null", () => {
  assert.match(SCORE, /input\.reference[^\n]*参考量/);
  assert.match(SCORE, /input\.cap[^\n]*封顶/);
  assert.match(SCORE, /historyBasis: healthByPeriod\.get\(row\?\.period\)\?\.evidence\?\.history_basis/);
  assert.match(SCORE, /row\.historyBasis\.periods/);
  assert.match(SCORE, /activity_scores\[index\]/);
  assert.match(SCORE, /formatNumber\(row\.historyBasis\.median\)/);
  assert.match(SCORE, /formatSigned\(row\.historyBasis\.difference\)/);
  assert.match(SCORE, /historyBasisReason\(row\.historyBasis\.reason\)/);
  assert.match(SCORE, /input\.available === false && !isCandidateModel \? "不可用" : formatNumber\(input\.value/);

  const formatNumber = sourceFunction(SCORE, "formatNumber");
  assert.equal(formatNumber(0), "0");
  assert.equal(formatNumber(null), "无可用值");
  assert.equal(formatNumber(0, "次/月"), "0 次/月");
  const historyReason = sourceFunction(SCORE, "historyBasisReason");
  assert.match(historyReason("insufficient_history"), /不足 3 个/);
  assert.match(historyReason("history_gap"), /不连续/);
});

test("比较区将 models.candidate 独立渲染，不加入旧模型槽或混合榜", () => {
  const legacyDefinitions = sourceBlock(COMPARISON, "const modelDefinitions = Object.freeze([", "]);\nconst metricDefinitions");
  assert.doesNotMatch(legacyDefinitions, /candidate-v1|key: "candidate"/);
  assert.match(COMPARISON, /modelDefinition\('candidate'\)/);
  assert.match(COMPARISON, /scoreCell\('candidate', period\.period, entry\.runIdentity\)/);
  assert.match(COMPARISON, /openEvidence\(entry\.run, period\.period, 'candidate-v1'\)/);
  assert.match(COMPARISON, /candidate-v1 内嵌完整参数/);
  assert.match(COMPARISON, /不与旧双模型混榜/);
  assert.match(COMPARISON, /run\.candidate_health_available === true/);
  assert.match(COMPARISON, /snapshot\?\.candidateHealth[\s\S]*?未生成；不按零处理/);
});

test("使用指南明确未校准、参考量、旧运行不补算与候选读取错误", () => {
  assert.match(GUIDE, /candidate-v1 可选区/);
  assert.match(GUIDE, /未完成真实校准/);
  assert.match(GUIDE, /参考量/);
  assert.match(GUIDE, /耗时项 cap 仍表示封顶/);
  assert.match(GUIDE, /此前连续且输入口径一致的三个月/);
  assert.match(GUIDE, /会显示为成果异常而非“未生成”/);
});
