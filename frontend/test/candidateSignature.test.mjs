import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { createHash } from "node:crypto";
import test from "node:test";
import { candidateModelParameters, validateCandidateSnapshot } from "../src/candidateHealth.js";
const parameterOracle = JSON.parse(gunzipSync(readFileSync(new URL("./fixtures/candidate-parameter-oracle.json.gz", import.meta.url))));
assert.equal(parameterOracle.synthetic_fixture, true);
for (const item of parameterOracle.cases) {
  test(`embedded parameter oracle: ${item.case}`, () => {
    const snapshot = structuredClone(item.snapshot);
    const result = validateCandidateSnapshot(snapshot);
    assert.equal(result.parameterSignature, snapshot.candidateHealth.candidate.parameter_signature);
    assert.equal(result.parameterSignature, sha(snapshot.candidateHealth.signature_material.model));
    const min = result.parameters.candidate_scoring.min_samples;
    assert.ok(BigInt(min) >= 3n);
    if (item.case.startsWith("large-min-")) {
      assert.equal(typeof min, "string");
      assert.ok(snapshot.candidateExplanation.periods[0].inputs.some(input => input.rule.includes(min)));
      snapshot.candidateHealth.model.candidate_scoring.min_samples = min;
      assert.throws(() => validateCandidateSnapshot(snapshot), error => error.code === "candidate_parameters_invalid");
    }
  });
}
const corpus = JSON.parse(gunzipSync(readFileSync(new URL("./fixtures/candidate-p1-oracle.json.gz", import.meta.url))));
const fixture = () => structuredClone(corpus.cases.find(item => item.case === "float_duration").snapshot);
const rejects = (snapshot, code) => assert.throws(() => validateCandidateSnapshot(snapshot), error => error.code === code);
function sha(text) { return createHash("sha256").update(text).digest("hex"); }

test("candidate transport preserves original Python lexical numbers and default model SHA", () => {
  const snapshot = fixture();
  const material = snapshot.candidateHealth.signature_material;
  assert.equal(material.version, 1);
  assert.equal(sha(material.model), "76ece312ddbbe687b0703e31e6170f9f6b75af895d4dd718681d1f28464745b9");
  assert.ok(material.periods["2026-01"].includes(".0"));
  assert.ok(validateCandidateSnapshot(snapshot));
});

test("candidate transport is mandatory, versioned and bounded", () => {
  let snapshot = fixture(); delete snapshot.candidateHealth.signature_material;
  rejects(snapshot, "candidate_signature_material_missing");
  snapshot = fixture(); snapshot.candidateHealth.signature_material.version = 2;
  rejects(snapshot, "candidate_signature_material_unsupported");
  snapshot = fixture(); snapshot.candidateHealth.signature_material.extra = true;
  rejects(snapshot, "candidate_signature_material_invalid");
  snapshot = fixture(); snapshot.candidateHealth.signature_material.periods["2026-02"] = "{}";
  rejects(snapshot, "candidate_signature_material_invalid");
  snapshot = fixture(); delete snapshot.candidateHealth.signature_material.periods["2026-01"];
  rejects(snapshot, "candidate_signature_material_invalid");
  snapshot = fixture(); snapshot.candidateHealth.signature_material.model = "x".repeat(16 * 1024 * 1024 + 1);
  rejects(snapshot, "candidate_signature_material_invalid");
  snapshot = fixture(); snapshot.candidateHealth.signature_material.model = "界".repeat(Math.ceil(16 * 1024 * 1024 / 3) + 1);
  rejects(snapshot, "candidate_signature_material_invalid");
});

test("candidate transport checks both digest and parsed payload instead of accepting an assertion", () => {
  let snapshot = fixture(); snapshot.candidateHealth.signature_material.model += " ";
  rejects(snapshot, "candidate_parameters_invalid");
  snapshot = fixture(); snapshot.candidateHealth.signature_material.periods["2026-01"] += " ";
  rejects(snapshot, "candidate_period_signature_mismatch");
  snapshot = fixture();
  // A well-formed digest of a different payload still cannot describe this month.
  const text = "{}";
  snapshot.candidateHealth.signature_material.periods["2026-01"] = text;
  snapshot.candidateHealth.periods[0].evidence.period_signature = sha(text);
  rejects(snapshot, "candidate_period_signature_mismatch");
  snapshot = fixture();
  // Even a matching forged payload+SHA cannot bypass the retained score reconstruction.
  const period = snapshot.candidateHealth.periods[0]; period.score += 1;
  const payload = structuredClone(period); delete payload.evidence.period_signature;
  const forged = JSON.stringify(payload);
  snapshot.candidateHealth.signature_material.periods[period.period] = forged;
  period.evidence.period_signature = sha(forged);
  rejects(snapshot, "candidate_score_mismatch");
  snapshot = fixture();
  const material = snapshot.candidateHealth.signature_material;
  material.model = material.model.replace('"min_samples":3', '"min_samples":3,"min_samples":3');
  snapshot.candidateHealth.candidate.parameter_signature = sha(material.model);
  rejects(snapshot, "candidate_parameters_invalid");
  snapshot = fixture(); snapshot.candidateHealth.periods[0].extra = true;
  rejects(snapshot, "candidate_metrics_period_mismatch");
});

test("only backend-supported scoring parameters vary; their actual values are projected", () => {
  const snapshot = fixture();
  for (const [key, values] of Object.entries({
    min_samples: [true, "4", 2, 3.5], minimum_weight: [true, "0.75", 0.59, 1.01, NaN, Infinity],
    version: [2, true], history_months: [4, true], curve: ["unknown"]
  })) {
    for (const value of values) {
      const model = structuredClone(snapshot.candidateHealth.model); model.candidate_scoring[key] = value;
      assert.equal(candidateModelParameters(model), null, `${key}=${value}`);
    }
  }
  const model = structuredClone(snapshot.candidateHealth.model);
  model.candidate_scoring.min_samples = 4; model.candidate_scoring.minimum_weight = 0.75;
  assert.equal(candidateModelParameters(model).candidate_scoring.min_samples, 4);
  assert.equal(candidateModelParameters(model).candidate_scoring.minimum_weight, 0.75);
  model.activity_caps.commit_count = 11;
  assert.equal(candidateModelParameters(model), null);
});
