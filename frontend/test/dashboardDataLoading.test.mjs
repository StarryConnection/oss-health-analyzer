/**
 * 看板数据装载的“位置绑定”回归。
 *
 * `runSelection.load` 把 8 个并发请求的结果按**位置**解构给 8 个变量。2026-10-13
 * 的 b02040b 在数组前面多留了一个变量（9 个变量对 8 个结果），整体错位一格：
 * `contributorStructureResult` 实际拿到的是 calibrated-v1 评分解释，面板于是显示
 * “贡献结构读取失败”，导出快照里的扩展也一起丢失 —— 而单元测试、生产构建和
 * 接口读取全部照常通过。这里核对请求与绑定的一一对应关系，防止再次错位。
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

const APP_SOURCE = readFileSync(
  fileURLToPath(new URL("../src/App.vue", import.meta.url)),
  "utf8"
).replace(/\r\n?/g, "\n");

// 装载顺序与三元分支：v2 运行走 repository 接口，旧运行走 repo 接口。
const EXPECTED_CALLS = [
  "fetchRepositorySummary", "fetchSummary",
  "fetchRepositoryMetrics", "fetchMetrics",
  "fetchRepositoryHealth", "fetchHealth",
  "fetchRepositoryHealth", "fetchHealth",
  "fetchRepositoryCoverage", "fetchCoverage",
  "fetchRepositoryContributorStructure", "fetchLegacyContributorStructure",
  "fetchRepositoryHealthExplanation", "fetchHealthExplanation",
  "fetchRepositoryHealthExplanation", "fetchHealthExplanation"
];

function dashboardLoadingSource() {
  // 同一文件里还有别处使用 Promise.allSettled，必须锚定看板数据装载这一处。
  const anchor = APP_SOURCE.indexOf("runSelection.load(");
  assert.notEqual(anchor, -1, "找不到看板数据装载入口");
  const start = APP_SOURCE.indexOf("Promise.allSettled([", anchor);
  assert.notEqual(start, -1, "找不到 Promise.allSettled 数据装载");
  const end = APP_SOURCE.indexOf("] = results;", start);
  assert.notEqual(end, -1, "找不到结果解构结尾");
  return { text: APP_SOURCE.slice(start, end), start, end };
}

/** 装载数组里的请求函数名，按出现顺序展开三元分支（`? fetchX(` / `: fetchX(`）。 */
function requestNames(text) {
  return [...text.matchAll(/[?:]\s*(fetch[A-Za-z]+)\(/g)].map((match) => match[1]);
}

/** `const [ ... ] = results;` 里的变量名。 */
function resultVariables(text) {
  const start = text.indexOf("const [");
  assert.notEqual(start, -1, "找不到结果解构");
  return text
    .slice(start + "const [".length)
    .split(",")
    .map((name) => name.trim())
    .filter(Boolean);
}

test("数据装载的请求与解构变量数量一致（多一个变量会整体错位）", () => {
  const { text } = dashboardLoadingSource();
  const requests = requestNames(text);
  const variables = resultVariables(text);
  // 8 个并发位置各有 v1/v2 分支，贡献结构的 v1 分支走受保护 legacy API。
  assert.equal(requests.length, 16);
  assert.equal(
    variables.length,
    requests.length / 2,
    `解构变量 ${variables.length} 个`
  );
});

test("每个解构变量对应它在该位置的请求", () => {
  const { text } = dashboardLoadingSource();
  assert.deepEqual(requestNames(text), EXPECTED_CALLS);
  // 第 6 个位置必须是贡献结构：错位时面板显示“读取失败”、导出丢失扩展。
  assert.deepEqual(resultVariables(text), [
    "summaryResult",
    "metricsResult",
    "healthResult",
    "calibratedHealthResult",
    "coverageResult",
    "contributorStructureResult",
    "healthExplanationResult",
    "calibratedExplanationResult"
  ]);
});

test("多出一个变量的错位写法会被数量断言拦下", () => {
  const { text } = dashboardLoadingSource();
  const misaligned = text.replace(
    "const [\n        summaryResult,",
    "const [\n        summaryResult,\n        extraneousResult,"
  );
  assert.notEqual(misaligned, text, "错位样本未生效");
  assert.notEqual(
    resultVariables(misaligned).length,
    requestNames(misaligned).length / 2
  );
});

test("all dashboard metric and health groups share the known-basis gate", () => {
  const basisStart = APP_SOURCE.indexOf("const commitTimeBasis = computed");
  const gateStart = APP_SOURCE.indexOf("const dashboardDataAllowed = computed");
  const gateEnd = APP_SOURCE.indexOf("const diagnosticCoverage", gateStart);
  assert.notEqual(basisStart, -1);
  assert.notEqual(gateStart, -1);
  const basis = APP_SOURCE.slice(basisStart, gateStart);
  const gate = APP_SOURCE.slice(gateStart, gateEnd);
  assert.match(basis, /summary: summary\.value/);
  assert.match(basis, /health: health\.value/);
  assert.match(basis, /healthExplanation: healthExplanation\.value/);
  assert.match(basis, /calibratedHealth: calibratedHealth\.value/);
  assert.match(basis, /calibratedExplanation: calibratedHealthExplanation\.value/);
  assert.match(basis, /coverage: coverage\.value/);
  assert.match(gate, /commitTimeBasis\.value\.status === "known"/);
  assert.match(gate, /Commit 时间口径/);
  assert.match(APP_SOURCE, /!dashboardDataAllowed\.value \|\| filterError\.value/);
  assert.match(APP_SOURCE, /!dashboardDataAllowed\.value \|\| filterError\.value \? null : health\.value/);
  assert.match(APP_SOURCE, /!dashboardDataAllowed\.value \|\| filterError\.value \? null : calibratedHealth\.value/);
  assert.match(APP_SOURCE, /:explanation="dashboardDataAllowed \? healthExplanation : null"/);
  assert.match(APP_SOURCE, /:empty="!periodRows\.length"/);
  assert.match(APP_SOURCE, /dashboardDataAllowed\.value\s*\? summary\.value\?\.snapshot\?\.contributor_count/);
});
