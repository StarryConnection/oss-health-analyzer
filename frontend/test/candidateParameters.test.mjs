import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import test from "node:test";
import { validateCandidateSnapshot } from "../src/candidateHealth.js";
import { buildComparisonSnapshot } from "../src/comparison.js";
import { buildComparisonExportSnapshot, comparisonRowsAsCsv, comparisonHtmlReport } from "../src/comparisonExport.js";
const oracle = JSON.parse(gunzipSync(readFileSync(new URL("./fixtures/candidate-parameter-oracle.json.gz", import.meta.url))));
const find = (weight, min) => structuredClone(oracle.cases.find(item => item.case === `weight${weight}-min${min}-samples3-active5`).snapshot);
function renamed(snapshot) {
  snapshot.repo = "synthetic/other"; snapshot.runId = "other-run";
  for (const key of ["summary", "metrics", "coverage", "candidateHealth", "candidateExplanation"]) {
    snapshot[key].repo = snapshot.repo; snapshot[key].source_run_id = snapshot.runId;
  }
  for (const row of snapshot.metrics.items) { row.repo = snapshot.repo; row.source_run_id = snapshot.runId; }
  return snapshot;
}
const run = snapshot => ({ schema_version: 1, repo: snapshot.repo, source_run_id: snapshot.runId, candidate_health_available: true });

test("different supported candidate parameters stay separately readable but never rank together", () => {
  const first = find(0.6, 3); const second = renamed(find(0.75, 4));
  assert.ok(validateCandidateSnapshot(first)); assert.ok(validateCandidateSnapshot(second));
  const comparison = buildComparisonSnapshot({ mode: "repositories", snapshots: [first, second] });
  assert.ok(comparison.models.candidate.reasons.includes("candidate_parameters_mismatch"));
  assert.equal(comparison.models.candidate.comparable, false);
  assert.deepEqual(comparison.models.candidate.rankablePeriods, []);
  const frozen = buildComparisonExportSnapshot({ mode: "repositories", items: [
    { status: "success", run: run(first), snapshot: first },
    { status: "success", run: run(second), snapshot: second }
  ], comparison, generatedAt: "2026-10-19T00:00:00.000Z" });
  assert.equal(frozen.comparison.models.candidate.comparable, false);
  assert.ok(comparisonRowsAsCsv(frozen).includes("candidate_signature_material_json"));
  assert.equal(frozen.selections[1].models.candidate.parameters.candidate_scoring.min_samples, 4);
  assert.equal(frozen.selections[1].models.candidate.signatureMaterial.model, second.candidateHealth.signature_material.model);
});

test("candidate comparison details preserve same-run explanation weights, nulls and frozen outputs", () => {
  const snapshots = [find(0.6, 3), renamed(find(0.75, 4))];
  const comparison = buildComparisonSnapshot({ mode: "repositories", snapshots });
  const frozen = buildComparisonExportSnapshot({ mode: "repositories", items: snapshots.map(snapshot => ({
    status: "success", run: run(snapshot), snapshot
  })), comparison, generatedAt: "2026-10-19T00:00:00.000Z" });
  for (const [index, snapshot] of snapshots.entries()) {
    for (const period of snapshot.candidateExplanation.periods) {
      const cell = comparison.models.candidate.periods.find(row => row.period === period.period).items[index];
      const exported = frozen.comparison.models.candidate.periods.find(row => row.period === period.period).items[index];
      assert.equal(exported.score, period.score);
      for (const detail of period.components) {
        const live = cell.componentDetails.find(row => row.key === detail.key);
        const projected = exported.components.find(row => row.key === detail.key);
        for (const component of [live, projected]) {
          assert.equal(component.effectiveWeight, detail.effective_weight);
          assert.equal(component.contribution, detail.contribution);
          assert.equal(component.score, detail.score);
        }
      }
    }
  }
  const components = frozen.comparison.models.candidate.periods[0].items[1].components;
  assert.deepEqual(components.map(row => [row.key, row.effectiveWeight, row.contribution]), [
    ["activity", 0.533333, 40], ["collaboration", 0.466667, 35], ["responsiveness", null, null]
  ]);
  assert.equal(frozen.comparison.models.candidate.comparable, false);
  assert.deepEqual(frozen.comparison.models.candidate.rankablePeriods, []);
  const csv = comparisonRowsAsCsv(frozen), html = comparisonHtmlReport(frozen);
  assert.ok(csv.includes("0.533333"));
  assert.ok(html.includes("<td>0.533333</td><td>40</td>"));
  snapshots[1].candidateExplanation.periods[0].components[0].effective_weight = 0;
  comparison.models.candidate.periods[0].items[1].componentDetails[0].contribution = 0;
  assert.equal(comparisonRowsAsCsv(frozen), csv);
  assert.equal(comparisonHtmlReport(frozen), html);
});

test("large integer thresholds remain lossless in frozen parameter and material projections", () => {
  const snapshot = structuredClone(oracle.cases.find(item => item.case === "large-min-310digits").snapshot);
  const expected = validateCandidateSnapshot(snapshot).parameters.candidate_scoring.min_samples;
  const frozen = buildComparisonExportSnapshot({ mode: "repositories", items: [
    { status: "success", run: run(snapshot), snapshot }
  ], generatedAt: "2026-10-19T00:00:00.000Z" });
  assert.equal(frozen.selections[0].models.candidate.parameters.candidate_scoring.min_samples, expected);
  assert.equal(frozen.selections[0].models.candidate.signatureMaterial.model, snapshot.candidateHealth.signature_material.model);
  assert.ok(comparisonRowsAsCsv(frozen).includes(expected));
});

test("minimum_weight controls eligibility, min_samples controls each sample gate", () => {
  const subset = (weight, min, samples) => oracle.cases.find(item => item.case === `weight${weight}-min${min}-samples${samples}-activeNone`).snapshot;
  assert.notEqual(validateCandidateSnapshot(subset(0.6, 3, 3)).periods[0].score, null);
  assert.equal(validateCandidateSnapshot(subset(0.75, 3, 3)).periods[0].score, null);
  assert.equal(validateCandidateSnapshot(subset(1, 3, 3)).periods[0].score, null);
  assert.equal(validateCandidateSnapshot(subset(0.6, 4, 3)).periods[0].components.responsiveness, null);
  assert.notEqual(validateCandidateSnapshot(subset(0.6, 4, 4)).periods[0].components.responsiveness, null);
});
