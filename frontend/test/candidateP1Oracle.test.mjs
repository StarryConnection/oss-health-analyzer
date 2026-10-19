import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import test from "node:test";
import { validateCandidateSnapshot } from "../src/candidateHealth.js";

// Frozen Python-generated results, never expected values calculated by the JS under test.
const oracle = JSON.parse(gunzipSync(readFileSync(new URL("./fixtures/candidate-p1-oracle.json.gz", import.meta.url))));
assert.equal(oracle.synthetic_fixture, true);
assert.equal(oracle.cases.length, 168);
const apiOracle = JSON.parse(gunzipSync(readFileSync(new URL("./fixtures/candidate-p1-api-oracle.json.gz", import.meta.url))));
assert.equal(apiOracle.synthetic_fixture, true);
for (const item of [...oracle.cases, ...apiOracle.cases]) {
  test(`P1 backend-valid snapshot: ${item.case}`, () => {
    assert.equal(item.synthetic_fixture, true);
    assert.equal(item.backend_valid, true);
    if (item.api_statuses) assert.ok(Object.values(item.api_statuses).every(status => status === 200));
    assert.ok(validateCandidateSnapshot(structuredClone(item.snapshot)));
  });
}
