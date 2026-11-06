import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse, compileScript, compileTemplate } from "@vue/compiler-sfc";
import { DIMENSIONS, makePayload, validateResponse } from "../src/proposalBatch.js";
const workspaceId = "workspace-" + "a".repeat(64);
const run = { repo: "owner/repo", source_run_id: "run-1", schema_version: 1 };
const dimensions = Object.fromEntries(DIMENSIONS.map(key => [key, { metric: "commit_count", direction: "lower", historyId: "synthetic", history: "0, 1.25" }]));
const args = { workspaceId, runs: [run], selected: ["owner/repo::run-1"], period: "2025-01", batchId: "sample", allowImputed: "no", dimensions };
test("builds explicit selection and history without implicit policy", () => {
  const payload = makePayload(args);
  assert.deepEqual(payload.projects, [{ project_id: "project-1", schema_version: 1, run_id: "run-1", owner: "owner", repo: "repo" }]);
  assert.deepEqual(payload.dimensions.DA, { metric: "commit_count", reverse: true, historical_values: [0, 1.25], historical_baseline_id: "synthetic" });
  assert.equal(payload.allow_imputed, false);
  assert.throws(() => makePayload({ ...args, allowImputed: "" }), /补零/);
  assert.throws(() => makePayload({ ...args, dimensions: { ...dimensions, DA: { metric: "commit_count", direction: "higher" } } }), /历史/);
  assert.throws(() => makePayload({ ...args, selected: ["missing"] }), /不可用/);
});
test("rejects stale workspace, wrong project and malformed responses", () => {
  const payload = makePayload(args);
  const project = { dimensions: Object.fromEntries(DIMENSIONS.map(key => [key, { score: 1 }])) };
  const result = { period: payload.period, batch_id: payload.batch_id, projects: { "project-1": project }, sources: { "project-1": {} } };
  assert.equal(validateResponse({ experimental: true, workspace_id: workspaceId, result }, payload), result);
  assert.throws(() => validateResponse({ experimental: true, workspace_id: "other", result }, payload));
  assert.throws(() => validateResponse({ experimental: true, workspace_id: workspaceId, result: { ...result, projects: {} } }, payload));
  assert.throws(() => validateResponse({ experimental: true, workspace_id: workspaceId, result: { ...result, projects: { "project-1": {} } } }, payload));
});
test("Vue panel compiles", () => {
  const source = readFileSync(new URL("../src/components/ProposalBatchPanel.vue", import.meta.url), "utf8");
  const parsed = parse(source, { filename: "ProposalBatchPanel.vue" });
  assert.deepEqual(parsed.errors, []);
  compileScript(parsed.descriptor, { id: "proposal" });
  assert.deepEqual(compileTemplate({ source: parsed.descriptor.template.content, filename: "ProposalBatchPanel.vue", id: "proposal" }).errors, []);
});

test("platform run identity is sent without a local path", async () => {
  const { runIdentity } = await import("../src/workspace.js");
  const platform = { repo: "team/repo", source_run_id: "run-2", schema_version: 2, repository_identity: { platform: "gitee", instance_url: "https://gitee.com", remote_id: "3", path: "team/repo", visibility: "public", repository_id: "gitee-" + "b".repeat(64) } };
  const payload = makePayload({ ...args, runs: [platform], selected: [runIdentity(platform)] });
  assert.deepEqual(payload.projects[0], { project_id: "project-1", schema_version: 2, run_id: "run-2", repository_id: platform.repository_identity.repository_id });
});
