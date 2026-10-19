import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { canExportDashboard } from "../src/dashboardExport.js";
import * as exportModule from "../src/export.js";
import * as comparisonExportModule from "../src/comparisonExport.js";
import { buildComparisonSnapshot } from "../src/comparison.js";

function readyState(overrides = {}) {
  return {
    commitTimeBasisKnown: true,
    selectedRun: { repo: "synthetic/repo", source_run_id: "synthetic-run" },
    loadingRuns: false,
    loading: false,
    globalError: "",
    filterError: "",
    identity: "synthetic/repo::synthetic-run\u00002026-01\u00002026-01",
    loadedIdentity: "synthetic/repo::synthetic-run\u00002026-01\u00002026-01",
    summary: { repo: "synthetic/repo", source_run_id: "synthetic-run" },
    metrics: { items: [{ period: "2026-01" }] },
    health: { model: { name: "baseline-v1" } },
    calibratedHealth: { model: { name: "calibrated-v1" } },
    coverage: {},
    healthExplanation: {},
    calibratedExplanation: {},
    pywebviewPresent: false,
    pywebviewSaveAvailable: false,
    ...overrides
  };
}

function generatedSnapshot() {
  const fixture = JSON.parse(readFileSync(new URL("./fixtures/candidate-export-single-month.json", import.meta.url), "utf8"));
  assert.equal(fixture.synthetic_fixture, true);
  return fixture.snapshot;
}

test("未请求且无候选状态时保留旧导出门禁", () => {
  assert.equal(canExportDashboard(readyState()), true);
  assert.equal(canExportDashboard(readyState({ candidateRequested: false })), true);
});

test("已请求候选时只接受合法配对或明确的成对缺失", () => {
  const pair = readyState({
    candidateRequested: true,
    candidateHealth: { schema_version: 1, repo: "synthetic/repo", source_run_id: "synthetic-run",
      model: { name: "candidate-v1" }, periods: [{ period: "2026-01" }] },
    candidateExplanation: { version: 1, repo: "synthetic/repo", source_run_id: "synthetic-run",
      model_id: "candidate-v1", periods: [{ period: "2026-01" }] },
    candidateExplanationNotFound: false
  });
  assert.equal(canExportDashboard(pair), true);
  assert.equal(canExportDashboard(readyState({
    candidateRequested: true,
    candidateHealth: null,
    candidateExplanation: null,
    candidateExplanationNotFound: true
  })), true);
});

test("候选读取错误、单边配对和未请求的残留候选都会阻止导出", () => {
  assert.equal(canExportDashboard(readyState({
    candidateRequested: true,
    candidateHealthReadFailed: true,
    candidateExplanationNotFound: true
  })), false);
  assert.equal(canExportDashboard(readyState({
    candidateRequested: true,
    candidateHealth: { model: { name: "candidate-v1" } },
    candidateExplanation: null,
    candidateExplanationNotFound: true
  })), false);
  assert.equal(canExportDashboard(readyState({
    candidateRequested: true,
    candidateHealth: null,
    candidateExplanation: { model_id: "candidate-v1" },
    candidateExplanationNotFound: false
  })), false);
  assert.equal(canExportDashboard(readyState({
    candidateRequested: false,
    candidateHealth: { model: { name: "candidate-v1" } }
  })), false);
  assert.equal(canExportDashboard(readyState({
    candidateRequested: true,
    candidateHealth: { schema_version: 1, repo: "synthetic/repo", source_run_id: "synthetic-run",
      model: { name: "candidate-v1" }, periods: [{ period: "2026-01" }] },
    candidateExplanation: { version: 1, repo: "other/repo", source_run_id: "synthetic-run",
      model_id: "candidate-v1", periods: [{ period: "2026-01" }] },
    candidateExplanationNotFound: false
  })), false);
});

test("candidate CSV/HTML export refuses a one-sided candidate instead of omitting it", () => {
  const repo = "synthetic/repo", runId = "synthetic-run";
  const metrics = {
    repo, source_run_id: runId,
    items: [{ repo, source_run_id: runId, period: "2026-01",
      period_start: "2026-01-01T00:00:00Z", period_end: "2026-02-01T00:00:00Z" }]
  };
  const snapshot = {
    repo, runId, summary: { repo, source_run_id: runId }, metrics,
    health: null, calibratedHealth: null,
    coverage: { repo, source_run_id: runId, status: "unknown", periods: [] },
    candidateHealth: { repo, source_run_id: runId, model: { name: "candidate-v1" } },
    candidateExplanation: null
  };
  for (const format of ["csv", "html"]) {
    assert.throws(() => exportModule.generateDashboardExport(format, snapshot));
  }
});

test("candidate comparison schema reserves a new version without changing the legacy default", () => {
  assert.equal(comparisonExportModule.CANDIDATE_COMPARISON_EXPORT_SCHEMA_VERSION, 2);
  assert.equal(comparisonExportModule.COMPARISON_EXPORT_SCHEMA_VERSION, 1);
});

test("production-shaped synthetic candidate exports preserve old column prefix and full candidate evidence", () => {
  const snapshot = generatedSnapshot();
  const csv = exportModule.generateDashboardExport("csv", snapshot).content;
  const html = exportModule.generateDashboardExport("html", snapshot).content;
  const legacy = structuredClone(snapshot);
  delete legacy.candidateHealth;
  delete legacy.candidateExplanation;
  const oldHeader = exportModule.generateDashboardExport("csv", legacy).content.split("\r\n")[0];
  assert.ok(csv.split("\r\n")[0].startsWith(oldHeader + ","));
  for (const field of ["candidate_model_parameters_json", "candidate_evidence_json", "candidate_sample_counts_json", "candidate_history_basis_json", "candidate_signature_material_json"]) {
    assert.ok(csv.includes(field), field);
  }
  assert.ok(csv.includes("candidate-v1"));
  assert.ok(html.includes("candidate-v1"));
  assert.ok(html.includes("未完成真实校准"));
  assert.ok(html.includes("2026-01"));
  assert.ok(html.includes("rational-anchor75-v1"));
  const month = snapshot.candidateHealth.periods[0].period;
  const material = { ...snapshot.candidateHealth.signature_material, periods: { [month]: snapshot.candidateHealth.signature_material.periods[month] } };
  assert.ok(csv.includes(`"${JSON.stringify(material).replaceAll('"', '""')}"`));
  assert.ok(html.includes("签名核验材料"));
});

test("frozen candidate comparison retains actual evidence and is detached from later input changes", () => {
  const snapshot = generatedSnapshot();
  const frozen = comparisonExportModule.buildComparisonExportSnapshot({
    mode: "repositories", startPeriod: snapshot.startPeriod, endPeriod: snapshot.endPeriod,
    items: [{ status: "success", run: { schema_version: 1, repo: snapshot.repo,
      source_run_id: snapshot.runId, candidate_health_available: true }, snapshot }],
    generatedAt: "2026-10-18T00:00:00.000Z"
  });
  assert.equal(frozen.schemaVersion, 2);
  assert.equal(frozen.selections[0].models.candidate.modelId, "candidate-v1");
  const csv = comparisonExportModule.comparisonRowsAsCsv(frozen);
  const html = comparisonExportModule.comparisonHtmlReport(frozen);
  const month = snapshot.candidateHealth.periods[0].period;
  assert.deepEqual(frozen.selections[0].models.candidate.periods[0].signatureMaterial,
    { ...snapshot.candidateHealth.signature_material, periods: { [month]: snapshot.candidateHealth.signature_material.periods[month] } });
  assert.ok(csv.includes("candidate_signature_material_json"));
  assert.ok(html.includes("签名核验材料"));
  assert.ok(csv.includes("candidate-v1"));
  assert.ok(html.includes("未完成真实校准"));
  assert.ok(html.includes("2026-01"));
  snapshot.candidateHealth.periods[0].score = 0;
  snapshot.candidateExplanation.periods[0].score = 0;
  snapshot.candidateHealth.signature_material.model = "tampered later";
  snapshot.candidateHealth.signature_material.periods[month] = "{}";
  assert.equal(comparisonExportModule.comparisonRowsAsCsv(frozen), csv);
  assert.equal(comparisonExportModule.comparisonHtmlReport(frozen), html);
});

test("empty candidate window retains model canonical material in offline HTML and CSV", () => {
  const fixture = JSON.parse(readFileSync(new URL("./fixtures/candidate-export-empty-window.json", import.meta.url), "utf8"));
  assert.equal(fixture.synthetic_fixture, true);
  const snapshot = fixture.snapshot;
  assert.deepEqual(snapshot.candidateHealth.periods, []);
  const frozen = comparisonExportModule.buildComparisonExportSnapshot({
    mode: "repositories", startPeriod: snapshot.startPeriod, endPeriod: snapshot.endPeriod,
    items: [{ status: "success", run: { schema_version: 1, repo: snapshot.repo,
      source_run_id: snapshot.runId, candidate_health_available: true }, snapshot }],
    generatedAt: "2026-10-19T00:00:00.000Z"
  });
  const material = snapshot.candidateHealth.signature_material;
  assert.deepEqual(frozen.selections[0].models.candidate.signatureMaterial, material);
  const html = comparisonExportModule.comparisonHtmlReport(frozen);
  const csv = comparisonExportModule.comparisonRowsAsCsv(frozen);
  const escaped = JSON.stringify(material, null, 2).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
  assert.ok(html.includes("模型签名核验材料"));
  assert.ok(html.includes(escaped));
  const csvMaterial = { model: material.model, periods: material.periods, version: material.version };
  assert.ok(csv.includes(`"${JSON.stringify(csvMaterial).replaceAll('"', '""')}"`));
  snapshot.candidateHealth.signature_material.model = "later mutation";
  assert.equal(comparisonExportModule.comparisonHtmlReport(frozen), html);
  assert.equal(comparisonExportModule.comparisonRowsAsCsv(frozen), csv);
});

test("a candidate-flagged read failure is never frozen as a legacy export", () => {
  const run = (repo, runId) => ({
    schema_version: 1,
    repo,
    source_run_id: runId,
    candidate_health_available: true
  });
  const failure = {
    status: 404,
    code: "candidate_missing",
    message: "运行列表标记候选已生成，但候选健康结果或解释缺失（404）。"
  };
  assert.throws(() => comparisonExportModule.buildComparisonExportSnapshot({
    mode: "repositories",
    items: [
      { status: "error", run: run("synthetic/repo", "synthetic-run"), error: failure },
      { status: "error", run: run("synthetic/other", "other-run"), error: failure }
    ],
    generatedAt: "2026-10-18T00:00:00.000Z"
  }), error => error?.code === "candidate_presence_unreadable");

  const snapshot = generatedSnapshot();
  const frozen = comparisonExportModule.buildComparisonExportSnapshot({
    mode: "repositories",
    startPeriod: snapshot.startPeriod,
    endPeriod: snapshot.endPeriod,
    items: [
      { status: "success", run: { schema_version: 1, repo: snapshot.repo,
        source_run_id: snapshot.runId, candidate_health_available: true }, snapshot },
      { status: "error", run: run("synthetic/other", "other-run"), error: failure }
    ],
    generatedAt: "2026-10-18T00:00:00.000Z"
  });
  assert.equal(frozen.schemaVersion, comparisonExportModule.CANDIDATE_COMPARISON_EXPORT_SCHEMA_VERSION);
  assert.equal(frozen.selections[0].candidatePresence, "present");
  assert.equal(frozen.selections[1].status, "error");
  assert.equal(frozen.selections[1].candidatePresence, "not_read");
  assert.deepEqual(Object.keys(frozen.selections[1].models).sort(), ["baseline", "calibrated", "candidate"]);
  assert.equal(frozen.selections[1].models.candidate, null);
  assert.equal(frozen.selections[1].failure.httpStatus, 404);
  assert.ok(comparisonExportModule.comparisonRowsAsCsv(frozen).includes("not_read"));
  assert.ok(comparisonExportModule.comparisonHtmlReport(frozen).includes("not_read"));
});

test("successful export items require the same candidate flag agreement as the loader", () => {
  for (const flag of [undefined, false, true]) {
    for (const present of [false, true]) {
      const snapshot = generatedSnapshot();
      if (!present) { delete snapshot.candidateHealth; delete snapshot.candidateExplanation; }
      const build = () => comparisonExportModule.buildComparisonExportSnapshot({
        mode: "repositories", startPeriod: snapshot.startPeriod, endPeriod: snapshot.endPeriod,
        items: [{ status: "success", snapshot,
          run: { schema_version: 1, repo: snapshot.repo, source_run_id: snapshot.runId,
            ...(flag === undefined ? {} : { candidate_health_available: flag }) } }],
        generatedAt: "2026-10-19T00:00:00.000Z"
      });
      if ((flag === true) !== present) {
        assert.throws(build, error => error?.code === "candidate_presence_mismatch");
      } else {
        const frozen = build();
        assert.doesNotThrow(() => comparisonExportModule.comparisonRowsAsCsv(frozen));
        assert.doesNotThrow(() => comparisonExportModule.comparisonHtmlReport(frozen));
        if (present) {
          const forged = structuredClone(frozen);
          forged.selections[0].candidateHealthAvailable = false;
          for (const render of [comparisonExportModule.comparisonRowsAsCsv, comparisonExportModule.comparisonHtmlReport]) {
            assert.throws(() => render(forged), error => error?.code === "candidate_export_missing_frozen_model");
          }
        }
      }
    }
  }
});

for (const flag of [undefined, false, true]) {
  for (const status of [404, 503]) {
    test(`failed candidate presence follows its own trusted flag (${flag}, HTTP ${status})`, () => {
      const snapshot = generatedSnapshot();
      const failedRun = { schema_version: 1, repo: "synthetic/other", source_run_id: "other-run",
        ...(flag === undefined ? {} : { candidate_health_available: flag }) };
      const frozen = comparisonExportModule.buildComparisonExportSnapshot({
        mode: "repositories", startPeriod: snapshot.startPeriod, endPeriod: snapshot.endPeriod,
        items: [
          { status: "success", run: { schema_version: 1, repo: snapshot.repo,
            source_run_id: snapshot.runId, candidate_health_available: true }, snapshot },
          { status: "error", run: failedRun, error: { status } }
        ], generatedAt: "2026-10-19T00:00:00.000Z"
      });
      const expected = flag === true ? "not_read" : "not_generated";
      assert.equal(frozen.schemaVersion, 2);
      assert.equal(frozen.selections.length, 2);
      assert.equal(frozen.selections[1].candidateHealthAvailable, flag === true);
      assert.equal(frozen.selections[1].candidatePresence, expected);
      assert.equal(frozen.selections[1].failure.httpStatus, status);
      assert.equal(frozen.selections[1].models.candidate, null);
      assert.equal(frozen.comparison.rankingEnabled, false);
      const csv = comparisonExportModule.comparisonRowsAsCsv(frozen);
      const html = comparisonExportModule.comparisonHtmlReport(frozen);
      assert.ok(csv.includes(expected));
      assert.ok(html.includes(expected));
      assert.ok(!csv.includes(flag === true ? "not_generated" : "not_read"));
      assert.ok(!html.includes(flag === true ? "not_generated" : "not_read"));
      failedRun.candidate_health_available = flag !== true;
      assert.equal(comparisonExportModule.comparisonRowsAsCsv(frozen), csv);
      assert.equal(comparisonExportModule.comparisonHtmlReport(frozen), html);
      for (const mutate of [
        selection => { selection.candidatePresence = flag === true ? "not_generated" : "not_read"; },
        selection => { selection.candidateHealthAvailable = flag !== true; },
        selection => { delete selection.candidateHealthAvailable; }
      ]) {
        const forged = structuredClone(frozen);
        mutate(forged.selections[1]);
        for (const render of [comparisonExportModule.comparisonRowsAsCsv, comparisonExportModule.comparisonHtmlReport]) {
          assert.throws(() => render(forged), error => error?.code === "candidate_export_missing_frozen_model");
        }
      }
    });
  }
}

test("comparing two candidate runs freezes the candidate model instead of crashing", () => {
  const snapshot = generatedSnapshot();
  const second = structuredClone(snapshot);
  second.repo = "synthetic/other";
  second.runId = "other-run";
  for (const document of [second.summary, second.metrics, second.coverage, second.health,
    second.healthExplanation, second.calibratedHealth, second.calibratedExplanation,
    second.candidateHealth, second.candidateExplanation]) {
    document.repo = "synthetic/other";
    document.source_run_id = "other-run";
  }
  for (const row of second.metrics.items) {
    row.repo = "synthetic/other";
    row.source_run_id = "other-run";
  }
  const items = [
    { status: "success", run: { schema_version: 1, repo: snapshot.repo,
      source_run_id: snapshot.runId, candidate_health_available: true }, snapshot },
    { status: "success", run: { schema_version: 1, repo: second.repo,
      source_run_id: second.runId, candidate_health_available: true }, snapshot: second }
  ];
  const frozen = comparisonExportModule.buildComparisonExportSnapshot({
    mode: "repositories",
    startPeriod: snapshot.startPeriod,
    endPeriod: snapshot.endPeriod,
    items,
    comparison: buildComparisonSnapshot({ mode: "repositories", snapshots: [snapshot, second] }),
    generatedAt: "2026-10-18T00:00:00.000Z"
  });
  assert.equal(frozen.schemaVersion, comparisonExportModule.CANDIDATE_COMPARISON_EXPORT_SCHEMA_VERSION);
  assert.deepEqual(frozen.selections.map(item => item.candidatePresence), ["present", "present"]);
  const candidateModel = frozen.comparison.models.candidate;
  assert.equal(candidateModel.modelId, "candidate-v1");
  const cell = candidateModel.periods[0].items[0];
  assert.deepEqual(cell.componentKeys, ["activity", "collaboration", "responsiveness"]);
  assert.deepEqual(cell.availableComponentKeys, ["activity", "collaboration", "responsiveness"]);
  assert.equal(cell.components.length, 3);
  for (const component of cell.components) {
    const detail = snapshot.candidateExplanation.periods[0].components.find(row => row.key === component.key);
    assert.equal(component.effectiveWeight, detail.effective_weight);
    assert.equal(component.contribution, detail.contribution);
  }
  const csv = comparisonExportModule.comparisonRowsAsCsv(frozen);
  assert.ok(csv.includes("candidate-v1"));
});
