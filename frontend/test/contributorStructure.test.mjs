import assert from "node:assert/strict";
import { test } from "node:test";

import {
  contributorStructureExportRows,
  contributorStructureMatchesRun,
  contributorStructureMissing,
  contributorStructureNotice,
  contributorStructureRows
} from "../src/contributorStructure.js";


test("缺失扩展显示中性说明而不是零值", () => {
  const error = { status: 404 };
  assert.equal(contributorStructureMissing(error), true);
  assert.equal(contributorStructureNotice(error), "该运行没有生成贡献结构扩展");
});


test("读取失败与缺失必须区分", () => {
  assert.equal(contributorStructureMissing({ status: 500 }), false);
  assert.equal(contributorStructureNotice({ status: 500 }), "贡献结构读取失败");
  assert.equal(contributorStructureNotice(undefined), "贡献结构读取失败");
  assert.match(contributorStructureNotice({ status: 401 }), /本地应用会话/);
  assert.match(contributorStructureNotice({ status: 403 }), /未授权/);
});


test("行转换保留 null 语义，不把缺失当作 0", () => {
  const rows = contributorStructureRows({
    periods: [
      {
        period: "2026-01",
        status: "complete",
        observed_commit_count: 4,
        identified_account_commit_count: 3,
        identified_account_author_count: 2,
        account_id_coverage_share: 0.75,
        unknown_author_commit_count: 1,
        known_bot_commit_count: 0,
        concentration: { top1_share: 0.6667, top3_share: 1.0 },
        retention: { retention_share: 0.5 },
        reason: null
      },
      {
        period: "2026-02",
        status: "complete",
        observed_commit_count: 0,
        identified_account_commit_count: 0,
        identified_account_author_count: 0,
        account_id_coverage_share: null,
        unknown_author_commit_count: 0,
        known_bot_commit_count: 0,
        concentration: { top1_share: null, top3_share: null },
        retention: null,
        reason: null
      }
    ]
  });

  assert.equal(rows.length, 2);
  assert.equal(rows[0].period, "2026-01");
  assert.equal(rows[0].observed, 4);
  assert.equal(rows[0].coverage, 0.75);
  assert.equal(rows[0].top1, 0.6667);
  assert.equal(rows[0].top3, 1);
  assert.equal(rows[0].retention, 0.5);

  // 完整空月：集中度与留存是 null，不是 0；覆盖率缺失同样是 null
  assert.equal(rows[1].top1, null);
  assert.equal(rows[1].top3, null);
  assert.equal(rows[1].retention, null);
  assert.equal(rows[1].coverage, null);
  assert.equal(rows[1].observed, 0);
});


test("没有留存字段时按 null 处理而不是零留存", () => {
  const rows = contributorStructureRows({
    periods: [
      {
        period: "2026-01",
        observed_commit_count: 2,
        concentration: { top1_share: 0.5, top3_share: 1.0 },
        retention_reason: "previous_month_not_in_metrics"
      }
    ]
  });
  assert.equal(rows[0].retention, null);
});


test("空或非法结构不抛错", () => {
  assert.deepEqual(contributorStructureRows(null), []);
  assert.deepEqual(contributorStructureRows({}), []);
  assert.deepEqual(contributorStructureRows({ periods: "bad" }), []);
});


function v1Structure(overrides = {}) {
  return {
    schema_version: 1,
    kind: "contributor_structure",
    curated_schema_version: 1,
    repo: "example/project",
    source_run_id: "run-1",
    source: { schema_version: 1, collection_status: "complete" },
    periods: [{ period: "2026-01", concentration: {} }],
    ...overrides
  };
}

test("v1 扩展按 repo、run 和独立 schema 投影到导出", () => {
  const run = { schema_version: 1, repo: "example/project", source_run_id: "run-1" };
  const structure = v1Structure();
  assert.equal(contributorStructureMatchesRun(structure, run), true);
  assert.equal(contributorStructureExportRows(structure, {
    periods: new Set(["2026-01"]), schemaVersion: 1, repo: run.repo, runId: run.source_run_id
  }).length, 1);
  assert.equal(contributorStructureMatchesRun(structure, { ...run, repo: "other/project" }), false);
  assert.equal(contributorStructureMatchesRun(structure, { ...run, source_run_id: "other-run" }), false);
});

test("v1 拒绝 v2 身份、未知版本、未知字段和缺失字段", () => {
  const run = { schema_version: 1, repo: "example/project", source_run_id: "run-1" };
  const identity = {
    platform: "gitee", instance_url: "https://gitee.com", remote_id: "42",
    path: run.repo, visibility: "public", repository_id: "gitee-" + "a".repeat(64)
  };
  for (const structure of [
    v1Structure({ repository_identity: identity }),
    v1Structure({ schema_version: 2 }),
    v1Structure({ curated_schema_version: 2 }),
    v1Structure({ extra: true }),
    (() => { const value = v1Structure(); delete value.source; return value; })()
  ]) {
    assert.equal(contributorStructureMatchesRun(structure, run), false);
    assert.equal(contributorStructureExportRows(structure, {
      periods: new Set(["2026-01"]), schemaVersion: 1, repo: run.repo, runId: run.source_run_id
    }), null);
  }
});

test("v2 扩展要求完整实例身份，拒绝同名仓库的其他实例", () => {
  const repositoryIdentity = {
    platform: "gitlab", instance_url: "https://one.example/git", remote_id: "42",
    path: "group/project", visibility: "private", repository_id: "gitlab-" + "b".repeat(64)
  };
  const structure = {
    schema_version: 1,
    kind: "contributor_structure",
    curated_schema_version: 2,
    repo: repositoryIdentity.path,
    source_run_id: "run-1",
    source: { schema_version: 2, collection_status: "complete" },
    periods: [{ period: "2026-01", concentration: {} }],
    repository_identity: repositoryIdentity
  };
  const run = { schema_version: 2, repo: repositoryIdentity.path,
    source_run_id: "run-1", repository_identity: repositoryIdentity };
  const otherInstance = { ...repositoryIdentity, instance_url: "https://two.example/git",
    repository_id: "gitlab-" + "c".repeat(64) };
  assert.equal(contributorStructureMatchesRun(structure, run), true);
  assert.equal(contributorStructureMatchesRun(structure, { ...run, repository_identity: otherInstance }), false);
  assert.equal(contributorStructureExportRows(structure, {
    periods: new Set(["2026-01"]), schemaVersion: 2, repo: run.repo,
    runId: run.source_run_id, repositoryIdentity: otherInstance
  }), null);
});


test("导出投影拒绝越界月份而不是静默截断", () => {
  const structure = {
    schema_version: 1, kind: "contributor_structure", curated_schema_version: 2,
    repo: "group/project", source_run_id: "run-1", source: { schema_version: 2 },
    repository_identity: { platform: "gitee", instance_url: "https://gitee.com", remote_id: "1",
      path: "group/project", visibility: "public", repository_id: "repo-1" },
    periods: [
      { period: "2026-01", concentration: {} },
      { period: "2026-03", concentration: {} }
    ]
  };
  // 导出范围 2026-01..2026-02，扩展却含 2026-03：拒绝，而不是悄悄丢掉那一行
  assert.equal(
    contributorStructureExportRows(structure, {
      periods: new Set(["2026-01", "2026-02"]),
      schemaVersion: 2, repo: "group/project", runId: "run-1",
      repositoryIdentity: structure.repository_identity
    }),
    null
  );
  assert.equal(
    contributorStructureExportRows(structure, {
      periods: new Set(["2026-01", "2026-03"]),
      schemaVersion: 2, repo: "group/project", runId: "run-1",
      repositoryIdentity: structure.repository_identity
    }).length,
    2
  );
});


test("没有扩展时导出投影返回 null 而不是空数组", () => {
  assert.equal(contributorStructureExportRows(null, {}), null);
  assert.equal(contributorStructureExportRows({}, {}), null);
  assert.equal(contributorStructureExportRows({ periods: "bad" }, {}), null);
});


test("切到 v1 运行时拒绝带入上一个 v2 扩展", () => {
  const structure = {
    schema_version: 1, kind: "contributor_structure", curated_schema_version: 2,
    repo: "example/project", source_run_id: "run-1", source: { schema_version: 2 },
    repository_identity: { platform: "gitee", instance_url: "https://gitee.com", remote_id: "1",
      path: "example/project", visibility: "public", repository_id: "repo-1" },
    periods: [{ period: "2026-01", concentration: {} }]
  };
  assert.equal(
    contributorStructureExportRows(structure, {
      periods: new Set(["2026-01"]), schemaVersion: 1,
      repo: "example/project", runId: "run-1"
    }),
    null
  );
});
