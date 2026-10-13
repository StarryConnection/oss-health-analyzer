import assert from "node:assert/strict";
import { test } from "node:test";

import {
  contributorStructureExportRows,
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


test("导出投影拒绝身份不符的扩展", () => {
  const structure = {
    repository_identity: { repository_id: "repo-1" },
    periods: [{ period: "2026-01", concentration: {} }]
  };
  assert.equal(contributorStructureExportRows(structure, { repositoryId: "repo-2" }), null);
  assert.equal(
    contributorStructureExportRows(structure, { repositoryId: "repo-1" }).length,
    1
  );
});


test("导出投影拒绝越界月份而不是静默截断", () => {
  const structure = {
    repository_identity: { repository_id: "repo-1" },
    periods: [
      { period: "2026-01", concentration: {} },
      { period: "2026-03", concentration: {} }
    ]
  };
  // 导出范围 2026-01..2026-02，扩展却含 2026-03：拒绝，而不是悄悄丢掉那一行
  assert.equal(
    contributorStructureExportRows(structure, {
      periods: new Set(["2026-01", "2026-02"]),
      repositoryId: "repo-1"
    }),
    null
  );
  assert.equal(
    contributorStructureExportRows(structure, {
      periods: new Set(["2026-01", "2026-03"]),
      repositoryId: "repo-1"
    }).length,
    2
  );
});


test("没有扩展时导出投影返回 null 而不是空数组", () => {
  assert.equal(contributorStructureExportRows(null, {}), null);
  assert.equal(contributorStructureExportRows({}, {}), null);
  assert.equal(contributorStructureExportRows({ periods: "bad" }, {}), null);
});


test("没有平台身份的导出拒绝携带扩展", () => {
  const structure = {
    repository_identity: { repository_id: "repo-1" },
    periods: [{ period: "2026-01", concentration: {} }]
  };
  // v1 快照没有 repositoryId：先看 v2 运行再切到 v1 运行时，不能把上一个运行的扩展带进去
  assert.equal(
    contributorStructureExportRows(structure, { periods: new Set(["2026-01"]) }),
    null
  );
});
