import test from "node:test";
import assert from "node:assert/strict";
import { generateDashboardExport, saveDashboardExport, METRIC_COLUMNS } from "../src/export.js";

function snapshot() {
  const repo = "示例/项目", runId = "run-1";
  const row = { repo, source_run_id: runId, period: "2026-01",
    period_start: "2026-01-01T00:00:00Z", period_end: "2026-02-01T00:00:00Z",
    ...Object.fromEntries(METRIC_COLUMNS.map(([key]) => [key, 0])) };
  row.pr_merge_rate = null;
  return { repo, runId, summary: { repo, source_run_id: runId, secret: "SHOULD_NOT_EXPORT" },
    metrics: { repo, source_run_id: runId, items: [row] }, health: null,
    calibratedHealth: null, coverage: { repo, source_run_id: runId, status: "unknown", periods: [{ period: row.period,
      status: "unknown", reasons: ['缺少"来源",信息\n请核对'] }] } };
}

// A parser independent of the writer proves quoting, comma/newline and null semantics.
function parseCsv(content) {
  const rows = [], row = [];
  let value = "", quoted = false;
  const text = content.replace(/^\ufeff/, "");
  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (quoted && ch === '"' && text[i + 1] === '"') { value += '"'; i += 1; }
    else if (ch === '"') quoted = !quoted;
    else if (!quoted && ch === ",") { row.push(value); value = ""; }
    else if (!quoted && ch === "\r" && text[i + 1] === "\n") {
      row.push(value); rows.push(row.splice(0)); value = ""; i += 1;
    } else value += ch;
  }
  return rows;
}

test("CSV round trip retains 13 metrics, UTF-8, zero, null and quoted reasons", () => {
  const artifact = generateDashboardExport("csv", snapshot());
  assert.ok(artifact.content.startsWith("\ufeff"));
  const [headers, values] = parseCsv(artifact.content);
  assert.equal(headers.length, values.length);
  const data = Object.fromEntries(headers.map((key, i) => [key, values[i]]));
  assert.equal(data.repo, "示例/项目");
  assert.equal(data.commit_count, "0");
  assert.equal(data.pr_merge_rate, "");
  assert.equal(data.baseline_v1_score, "");
  assert.deepEqual(headers.slice(0, 8), ["export_schema_version", "repo", "source_run_id",
    "generated_at_utc", "selected_start_period", "selected_end_period", "period", "period_start_utc"]);
  assert.equal(headers.includes("commit_time_basis"), false);
  assert.ok(JSON.parse(data.statistical_limitations_json).some(value => value.includes("v1 导出保持原 CSV 列顺序")));
  assert.deepEqual(JSON.parse(data.coverage_reasons_json), ['缺少"来源",信息\n请核对']);
  assert.ok(!artifact.content.includes("SHOULD_NOT_EXPORT"));
});

function v2Snapshot(platform = "gitee", repositoryId = "repo-identity-a") {
  const state = snapshot();
  const repositoryIdentity = {
    platform, instance_url: platform === "gitlab" ? "https://gitlab.example.edu/gitlab" : `https://${platform}.com`,
    remote_id: "1042", path: "group/team/project", visibility: "private", repository_id: repositoryId
  };
  state.schemaVersion = 2;
  state.repositoryIdentity = repositoryIdentity;
  state.summary.schema_version = 2;
  state.summary.repository_identity = repositoryIdentity;
  state.summary.generated_at = "2026-10-11T00:00:00Z";
  state.summary.source = {
    api: "v5",
    fetched_at: "2026-10-11T00:00:00Z",
    commit_time_basis: "committed_at",
    resources: { commits: { collection: { time_field: platform === "gitlab"
      ? "committed_date" : "commit.committer.date" } } }
  };
  state.metrics.schema_version = 2;
  state.metrics.repository_identity = repositoryIdentity;
  state.metrics.items[0].schema_version = 2;
  state.metrics.items[0].repository_id = repositoryId;
  state.coverage = {
    schema_version: 2, version: 2, repository_identity: repositoryIdentity,
    repo: state.repo, source_run_id: state.runId, status: "partial",
    requested_window: { start: "2026-01-01T00:00:00Z", end_exclusive: "2026-02-01T00:00:00Z" },
    periods: [{ period: "2026-01", status: "partial", reasons: ["issues_incomplete", "missing_month"] }],
    resources: [{ resource: "issues", status: "incomplete", reason: "page_limit" }],
    limitations: ["部分来源未完成"]
  };
  return state;
}

test("v2 CSV prefixes the full identity and source evidence while retaining missing reasons", () => {
  const state = v2Snapshot();
  const [headers, values] = parseCsv(generateDashboardExport("csv", state).content);
  assert.equal(headers.length, values.length);
  assert.deepEqual(headers.slice(0, 14), ["export_schema_version", "schema_version", "platform",
    "instance_url", "remote_id", "repository_path", "visibility", "repository_id", "repo",
    "source_run_id", "generated_at_utc", "selected_start_period", "selected_end_period",
    "source_evidence_json"]);
  assert.equal(headers[14], "commit_time_basis");
  const data = Object.fromEntries(headers.map((key, index) => [key, values[index]]));
  assert.equal(data.export_schema_version, "2");
  assert.equal(data.schema_version, "2");
  assert.equal(data.platform, "gitee");
  assert.equal(data.repository_id, "repo-identity-a");
  assert.equal(data.commit_time_basis, "committed_at");
  assert.deepEqual(JSON.parse(data.coverage_reasons_json), ["issues_incomplete", "missing_month"]);
  assert.deepEqual(JSON.parse(data.statistical_limitations_json).slice(-1), ["健康度模型为迁移应用，尚未针对该平台校准。"]);
  assert.ok(JSON.parse(data.source_evidence_json).resources);
  assert.match(generateDashboardExport("html", state).content, /尚未针对该平台校准/);
  assert.match(generateDashboardExport("html", state).content, /issues_incomplete/);
  assert.match(generateDashboardExport("html", state).content, /<h3>逐月覆盖原因<\/h3>/);
  assert.match(generateDashboardExport("html", state).content, /source_evidence/);
});

test("dashboard export surfaces Commit time basis and fails on contradictory source declarations", () => {
  const state = v2Snapshot("gitee");
  const [headers, values] = parseCsv(generateDashboardExport("csv", state).content);
  assert.equal(values[headers.indexOf("commit_time_basis")], "committed_at");
  assert.match(generateDashboardExport("html", state).content,
    /Commit 时间口径：提交时间（按提交者提交时间归月）/);

  state.coverage.resources.push({ resource: "commits", collection: { time_field: "authored_date" } });
  assert.throws(() => generateDashboardExport("csv", state), /Commit 时间口径声明不一致/);
});

test("dashboard exports refuse unknown v2 basis fields and the committed_at field alias", () => {
  const missingMarker = v2Snapshot("gitlab");
  delete missingMarker.summary.source.commit_time_basis;
  assert.throws(() => generateDashboardExport("csv", missingMarker), /口径未知/);

  const alias = v2Snapshot("gitlab");
  alias.summary.source.resources.commits.collection.time_field = "committed_at";
  assert.throws(() => generateDashboardExport("html", alias), /口径未知/);
});

test("dashboard CSV and HTML preserve resource origin for legacy and platform runs", () => {
  for (const state of [snapshot(), v2Snapshot("gitlab")]) {
    const provenance = { schema_version: 1, resources: { commits: {
      source: "reused", source_run_id: "origin-run", source_snapshot_at: "2025-01-01T00:00:00Z",
      reused_at: "2026-10-12T10:00:00.123456Z"
    } } };
    state.summary.source = { ...state.summary.source, resource_provenance: provenance };
    const before = JSON.stringify(state);
    const [headers, values] = parseCsv(generateDashboardExport("csv", state).content);
    assert.equal(headers.length, values.length);
    assert.deepEqual(JSON.parse(values[headers.indexOf("source_evidence_json")]).source.resource_provenance, provenance);
    const html = generateDashboardExport("html", state).content;
    assert.match(html, /资源快照来源/);
    assert.match(html, /原快照（UTC）2025-01-01T00:00:00Z/);
    assert.match(html, /本次复用（UTC）2026-10-12T10:00:00.123456Z/);
    assert.match(html, /不保证数据已更新/);
    assert.equal(JSON.stringify(state), before);
  }
});

test("合法 v1 贡献扩展进入 CSV 和离线 HTML 投影", () => {
  const state = snapshot();
  state.contributorStructure = {
    schema_version: 1, kind: "contributor_structure", curated_schema_version: 1,
    repo: state.repo, source_run_id: state.runId,
    source: { schema_version: 1, collection_status: "complete" },
    periods: [{ period: "2026-01", status: "complete", observed_commit_count: 4,
      identified_account_commit_count: 4, identified_account_author_count: 2,
      account_id_coverage_share: 1, unknown_author_commit_count: 0, known_bot_commit_count: 0,
      concentration: { top1_share: 0.5, top3_share: 1 }, retention: null }]
  };
  const csv = generateDashboardExport("csv", state).content;
  const [headers, values] = parseCsv(csv);
  assert.equal(values[headers.indexOf("contributor_structure_observed_commit_count")], "4");
  assert.equal(values[headers.indexOf("contributor_structure_top1_share")], "0.5");
  const html = generateDashboardExport("html", state).content;
  assert.match(html, /贡献结构（可选扩展）/);
  assert.match(html, /50\.0%/);
});

test("v2 GitLab exports expose MR wording and filenames distinguish identical paths per instance", () => {
  const first = generateDashboardExport("html", v2Snapshot("gitlab", "gitlab-com-1042"));
  const second = generateDashboardExport("html", v2Snapshot("gitlab", "self-hosted-1042"));
  assert.match(first.content, /对应 MR/);
  assert.match(first.content, /Commit 时间口径：提交时间（按提交者提交时间归月）/);
  assert.notEqual(first.filename, second.filename);
  assert.match(first.content, /https:\/\/gitlab\.example\.edu\/gitlab/);
});

test("v2 HTML wraps long repository ids and keeps the metrics table locally scrollable", () => {
  const repositoryId = "gitee-" + "a".repeat(64);
  assert.equal(repositoryId.length, 70);
  const html = generateDashboardExport("html", v2Snapshot("gitee", repositoryId)).content;
  assert.ok(html.includes(`<dd>${repositoryId}</dd>`));
  assert.ok(html.includes("dl dd{overflow-wrap:anywhere;word-break:break-word}"));
  assert.ok(html.includes(".table-scroll table{min-width:1200px}"));
  assert.ok(html.includes(".table-scroll th,.table-scroll td{white-space:nowrap}"));
  assert.ok(html.includes(".table-scroll{overflow:auto}"));
  assert.ok(html.includes(".table-scroll{overflow:visible}"));
});

test("v2 exports reject identities mixed across any document or metric row", () => {
  const state = v2Snapshot();
  const otherIdentity = { ...state.repositoryIdentity, repository_id: "other" };
  assert.throws(() => generateDashboardExport("csv", { ...state,
    coverage: { ...state.coverage, repository_identity: otherIdentity } }), /身份/);
  assert.throws(() => generateDashboardExport("csv", { ...state,
    metrics: { ...state.metrics, items: [{ ...state.metrics.items[0], repository_id: "other" }] } }), /范围/);
  assert.throws(() => generateDashboardExport("html", { ...state,
    healthExplanation: { schema_version: 2, repository_identity: otherIdentity,
      repo: state.repo, source_run_id: state.runId } }), /身份/);
});

test("formula text is protected while genuine negative scores remain numeric", () => {
  const state = snapshot();
  state.runId = "=HYPERLINK(1)";
  state.summary.source_run_id = state.runId;
  state.metrics.source_run_id = state.runId;
  state.metrics.items[0].source_run_id = state.runId;
  state.coverage.source_run_id = state.runId;
  state.health = { repo: state.repo, source_run_id: state.runId, model: { name: "baseline-v1" },
    periods: [{ period: "2026-01", score: -0.1, components: {} }] };
  const [headers, values] = parseCsv(generateDashboardExport("csv", state).content);
  assert.equal(values[headers.indexOf("source_run_id")], "'=HYPERLINK(1)");
  assert.equal(values[headers.indexOf("baseline_v1_score")], "-0.1");
});

test("HTML escapes text, is standalone, and contains print and score evidence", () => {
  const state = snapshot();
  state.repo = '<img src=x onerror="alert(1)">/项目';
  state.summary.repo = state.repo;
  state.metrics.repo = state.repo;
  state.metrics.items[0].repo = state.repo;
  state.coverage.repo = state.repo;
  const report = generateDashboardExport("html", state);
  assert.ok(report.content.includes("&lt;img"));
  assert.ok(!report.content.includes("<img"));
  assert.ok(!report.content.includes("<script") && !report.content.includes("http://"));
  assert.ok(report.content.includes("@page") && report.content.includes("table-header-group"));
  assert.ok(report.content.includes("没有对应月度健康度成果"));
});

test("empty, stale, out of range and mixed model snapshots are refused", () => {
  const state = snapshot();
  assert.throws(() => generateDashboardExport("csv", { ...state, metrics: { items: [] } }));
  assert.throws(() => generateDashboardExport("csv", { ...state, runId: "different" }));
  assert.throws(() => generateDashboardExport("csv", { ...state, startPeriod: "2026-02" }));
  assert.throws(() => generateDashboardExport("html", { ...state,
    health: { repo: "other/repo", source_run_id: state.runId, periods: [] } }));
});

test("multi-month exports keep both models, embedded parameters and rounding evidence distinct", () => {
  const state = snapshot();
  const february = { ...state.metrics.items[0], period: "2026-02",
    period_start: "2026-02-01T00:00:00Z", period_end: "2026-03-01T00:00:00Z",
    commit_count: 4, pr_merge_rate: 0.5 };
  state.metrics.items.push(february);
  for (const [key, name, score, cap] of [
    ["health", "baseline-v1", 65.67, 10], ["calibratedHealth", "calibrated-v1", 42.5, 20]
  ]) {
    state[key] = { repo: state.repo, source_run_id: state.runId,
      model: { name, activity_caps: { commit_count: cap } },
      periods: state.metrics.items.map(row => ({ period: row.period, score,
        components: { activity: 75, collaboration: 55, responsiveness: null } })) };
  }
  state.healthExplanation = { repo: state.repo, source_run_id: state.runId,
    model_id: "baseline-v1", provisional: true, periods: state.metrics.items.map(row => ({
    period: row.period, available: true, contribution_sum: 65.666667, rounding_difference: 0.003333,
    components: [{ key: "activity", score: 75, configured_weight: 0.4,
      effective_weight: 0.533333, contribution: 40 }],
    inputs: [{ key: "commit_count", value: row.commit_count, unit: "count", cap: 10, rule: "cap" }]
  })) };
  const [headers, ...rows] = parseCsv(generateDashboardExport("csv", state).content);
  assert.equal(rows.length, 2);
  assert.equal(rows[1][headers.indexOf("commit_count")], "4");
  assert.equal(rows[1][headers.indexOf("baseline_v1_score")], "65.67");
  assert.equal(rows[1][headers.indexOf("calibrated_v1_score")], "42.5");
  assert.equal(JSON.parse(rows[0][headers.indexOf("calibrated_v1_model_parameters_json")])
    .activity_caps.commit_count, 20);
  assert.equal(rows[0][headers.indexOf("baseline_v1_rounding_difference")], "0.003333");
  assert.ok(generateDashboardExport("html", state).content.includes("贡献合计 65.666667"));
  assert.throws(() => generateDashboardExport("csv", { ...state,
    healthExplanation: { ...state.healthExplanation, model_id: "calibrated-v1" } }));
  assert.throws(() => generateDashboardExport("csv", { ...state,
    coverage: { ...state.coverage, source_run_id: "other-run" } }));
  assert.throws(() => generateDashboardExport("csv", { ...state,
    health: state.calibratedHealth, calibratedHealth: state.health,
    healthExplanation: null, calibratedExplanation: state.healthExplanation }));
  state.healthExplanation.non_scoring_metrics = [{ key: "pr_closed_count",
    label: "已关闭 PR 数", role: "合并率分母" }];
  state.coverage.limitations = [{ code: "invalid_records_excluded", resource: "issues", count: 3 }];
  const html = generateDashboardExport("html", state).content;
  assert.ok(html.includes("合并率分母") && html.includes("3"));
  assert.ok(!html.includes("[object Object]"));
});

test("HTML 导出按扩展有无渲染或省略贡献结构小节", () => {
  const state = v2Snapshot();
  const without = generateDashboardExport("html", state).content;
  assert.equal(without.includes("贡献结构（可选扩展）"), false);

  const repo = state.repositoryIdentity.path;
  state.repo = repo;
  state.summary.repo = repo;
  state.metrics.repo = repo;
  state.metrics.items[0].repo = repo;
  state.coverage.repo = repo;
  const structure = {
    schema_version: 1,
    kind: "contributor_structure",
    curated_schema_version: 2,
    repo,
    source_run_id: state.runId,
    source: state.summary.source,
    periods: [{
      period: state.metrics.items[0].period,
      status: "complete",
      observed_commit_count: 4,
      identified_account_commit_count: 3,
      identified_account_author_count: 2,
      account_id_coverage_share: 0.75,
      unknown_author_commit_count: 1,
      known_bot_commit_count: 0,
      concentration: { top1_share: 0.6667, top3_share: 1 },
      retention: { retention_share: 0.5 }
    }],
    repository_identity: state.repositoryIdentity
  };

  const withStructure = generateDashboardExport("html", {
    ...state,
    contributorStructure: structure
  }).content;
  assert.equal(withStructure.includes("贡献结构（可选扩展）"), true);
  assert.equal(withStructure.includes("75.0%"), true);
  assert.equal(withStructure.includes("66.7%"), true);
  assert.equal(withStructure.includes("50.0%"), true);

  // 身份不符时必须整节省略，而不是把别的运行的扩展渲染进本报告
  const mismatched = generateDashboardExport("html", {
    ...state,
    contributorStructure: {
      ...structure,
      repository_identity: { ...state.repositoryIdentity, repository_id: "other-repo" }
    }
  }).content;
  assert.equal(mismatched.includes("贡献结构（可选扩展）"), false);
});


test("native save preserves success/cancel/failure and never falls back after bridge failure", async () => {
  const artifact = generateDashboardExport("csv", snapshot());
  for (const status of ["saved", "cancelled", "failed"]) {
    const calls = [];
    const result = await saveDashboardExport(artifact, { bridge: { save_report: (...args) => {
      calls.push(args); return { status };
    } } });
    assert.equal(result.status, status);
    assert.deepEqual(calls[0], ["csv", artifact.filename, artifact.content]);
  }
  assert.equal((await saveDashboardExport(artifact, { bridge: {} })).status, "failed");
  assert.equal((await saveDashboardExport(artifact, { bridge: { save_report: () => {
    throw new Error("private path must not leak");
  } } })).status, "failed");
});
