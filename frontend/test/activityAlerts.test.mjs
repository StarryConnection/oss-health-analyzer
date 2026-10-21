import test from "node:test";
import assert from "node:assert/strict";
import { ACTIVITY_RULE, activityStatus, freezeActivitySnapshot, generateActivityExport } from "../src/activityAlerts.js";
// Synthetic transport fixture; no efficacy claim and no genuine reference labels.
const run = { repo: "example/project", source_run_id: "synthetic-run" };
function fixture() {
  const values = { commit_count: 100, active_contributor_count: 20 };
  const basis = { periods: ["2026-01", "2026-02", "2026-03"], values: [values, values, values], medians: values };
  return { schema_version: 1, transport_schema_version: 1, count_encoding: "decimal-string-if-unsafe-v1",
    rule_version: ACTIVITY_RULE, repo: run.repo, source_run_id: run.source_run_id, repository_identity: null,
    parameters: { history_months: 3, watch_ratio: .7, severe_ratio: .5, recovery_ratio: .8, streak_months: 2,
      minimum_commit_baseline: 5, minimum_contributor_baseline: 3 },
    provisional: true, calibration_status: "unvalidated", input_signature: "a".repeat(64),
    limitation_codes: ["rule_diagnostic_not_validated_early_warning", "retrospective_snapshot_not_live_forecast"],
    selection: { start_period: null, end_period: null }, periods: [{ period: "2026-04", status: "watch", reason: null,
      values: { commit_count: 20, active_contributor_count: 4 }, ratios: { commit_count: .2, active_contributor_count: .2 },
      ratio_status: "finite", history_basis: basis, event_anchor: basis, event_start: "2026-04", severe_streak: 1,
      recovery_streak: 0, basis_signature: "b".repeat(64), period_signature: "c".repeat(64) }] };
}
test("server evidence is deeply frozen; exports are deterministic and do not recompute", () => {
  const original = fixture(), snapshot = freezeActivitySnapshot(original, run);
  original.periods[0].values.commit_count = 999;
  assert.equal(snapshot.periods[0].values.commit_count, 20);
  assert.throws(() => { snapshot.periods[0].values.commit_count = 30; });
  const csv = generateActivityExport("csv", snapshot), html = generateActivityExport("html", snapshot);
  assert.equal(generateActivityExport("csv", snapshot).content, csv.content);
  assert.match(csv.content, /unvalidated/);
  assert.match(html.content, /未验证/);
  assert.match(html.content, /不是健康等级/);
  assert.match(html.content, /period_signature/);
  assert.throws(() => generateActivityExport("csv", Object.freeze(fixture())));
  assert.throws(() => generateActivityExport("json", snapshot));
});
for (const [name, mutate] of [
  ["wrong rule", x => { x.rule_version = "activity-alert-v2"; }],
  ["wrong parameters", x => { x.parameters.watch_ratio = .8; }],
  ["wrong run", x => { x.source_run_id = "other-run"; }],
  ["wrong repo", x => { x.repo = "other/project"; }],
  ["calibrated claim", x => { x.calibration_status = "validated"; }],
  ["wrong range", x => { x.selection.start_period = "2026-04"; }],
  ["unsupported status", x => { x.periods[0].status = "healthy"; }],
  ["boolean count", x => { x.periods[0].values.commit_count = true; }],
  ["unsafe number", x => { x.periods[0].values.commit_count = 9007199254740992; }],
  ["nonfinite ratio", x => { x.periods[0].ratios.commit_count = Infinity; }],
  ["inconsistent finite ratio", x => { x.periods[0].ratios.commit_count = null; }],
  ["unknown with event", x => { x.periods[0].status = "unknown"; x.periods[0].reason = "insufficient_history"; }],
  ["missing signature", x => { delete x.periods[0].period_signature; }],
  ["unsorted months", x => { x.periods.push(structuredClone(x.periods[0])); }]
]) test("rejects " + name, () => {
  const value = fixture(); mutate(value);
  assert.throws(() => freezeActivitySnapshot(value, run));
});
test("unknown is not healthy and null is not zero; large counts remain literal text", () => {
  const value = fixture(), row = value.periods[0];
  row.values.commit_count = "1152921504606846977";
  row.values.active_contributor_count = null;
  Object.assign(row, { status: "unknown", reason: "actor_identity_incomplete", ratios: null,
    ratio_status: "unavailable", history_basis: null, event_anchor: null, event_start: null });
  const snapshot = freezeActivitySnapshot(value, run), csv = generateActivityExport("csv", snapshot);
  assert.equal(snapshot.periods[0].values.active_contributor_count, null);
  assert.match(activityStatus("no_signal"), /未触发/);
  assert.doesNotMatch(activityStatus("no_signal"), /健康/);
  assert.match(csv.content, /'1152921504606846977/);
  assert.match(csv.content, /null/);
});
test("HTML escapes evidence; CSV blocks formula injection without changing saved evidence", () => {
  const value = fixture(), evilRun = { ...run, repo: '=HYPERLINK("https://example.invalid")<script>alert(1)</script>' };
  value.repo = evilRun.repo;
  const snapshot = freezeActivitySnapshot(value, evilRun), artifact = generateActivityExport("html", snapshot);
  assert.doesNotMatch(artifact.content, /<script>/);
  assert.match(artifact.content, /&lt;script&gt;/);
  const csv = generateActivityExport("csv", snapshot);
  assert.doesNotMatch(csv.filename, /[<>:"/\\|?*]/);
  assert.equal(snapshot.repo, evilRun.repo);
});
test("empty selection cannot be exported and requested boundaries are checked", () => {
  const value = fixture(); value.periods = [];
  assert.throws(() => generateActivityExport("csv", freezeActivitySnapshot(value, run)));
  const selected = fixture(); selected.selection = { start_period: "2026-05", end_period: null };
  assert.throws(() => freezeActivitySnapshot(selected, run, { startPeriod: "2026-05" }));
});
test("v2 requires every identity field, not only a matching repository path", () => {
  const identity = { platform: "gitee", instance_url: "https://gitee.com", remote_id: "27",
    path: run.repo, visibility: "public", repository_id: "gitee-" + "d".repeat(64) };
  const selectedRun = { ...run, schema_version: 2, repository_identity: identity };
  const value = fixture(); value.repository_identity = identity;
  assert.equal(freezeActivitySnapshot(value, selectedRun).repository_identity.remote_id, "27");
  for (const key of Object.keys(identity)) {
    const other = structuredClone(value); other.repository_identity[key] += "-different";
    assert.throws(() => freezeActivitySnapshot(other, selectedRun));
  }
});
test("API pins rule, range and no-store; platform reads retain session guard", async () => {
  const { fetchActivityAlerts } = await import("../src/api.js");
  const oldFetch = globalThis.fetch, oldDocument = globalThis.document;
  const calls = [];
  globalThis.fetch = async (url, options) => { calls.push({ url, options }); return new Response("{}", { status: 200 }); };
  globalThis.document = { querySelector: () => ({ getAttribute: () => "synthetic-session-not-a-real-secret" }) };
  try {
    await fetchActivityAlerts(run, { startPeriod: "2026-04", endPeriod: "2026-04" });
    assert.match(calls[0].url, /\/projects\/example\/project\/runs\/synthetic-run\/activity-alerts\?/);
    assert.match(calls[0].url, /rule_version=activity-alert-v1/);
    assert.match(calls[0].url, /start_period=2026-04/);
    assert.equal(calls[0].options.cache, "no-store");
    await fetchActivityAlerts({ ...run, schema_version: 2, repository_identity: { repository_id: "gitee-test" } });
    assert.match(calls[1].url, /\/control\/repositories\/gitee-test\/runs\/synthetic-run\/activity-alerts\?/);
    assert.equal(calls[1].options.cache, "no-store");
    assert.equal(calls[1].options.headers["X-Project-Health-Session"], "synthetic-session-not-a-real-secret");
    globalThis.document = { querySelector: () => null };
    await assert.rejects(fetchActivityAlerts({ ...run, schema_version: 2 }), /只读模式/);
    assert.equal(calls.length, 2);
    const controller = new AbortController(); controller.abort();
    await assert.rejects(fetchActivityAlerts(run, { signal: controller.signal }), /取消/);
    assert.equal(calls.length, 2);
  } finally { globalThis.fetch = oldFetch; if (oldDocument === undefined) delete globalThis.document; else globalThis.document = oldDocument; }
});
