import assert from "node:assert/strict";
import test from "node:test";
import { validateAnalysisDraft } from "../src/analysisWizard.js";
import { describePrMergeMonth, validatePrMergeHistory } from "../src/proposalBatch.js";

test("PR merge history is explicit, compatible with issue history, and rejects page resume or other platforms", () => {
  const draft = { repositoriesText: "owner/repo", since: "2025-01-01", until: "2025-12-31", perPage: "100", maxPages: "100" };
  assert.equal("pr_merge_history" in validateAnalysisDraft(draft).payload, false);
  const both = validateAnalysisDraft({ ...draft, prMergeHistory: true, issueHistory: true });
  assert.equal(both.valid, true);
  assert.equal(both.payload.pr_merge_history, true);
  assert.equal(both.payload.issue_history, true);
  assert.equal(validateAnalysisDraft({ ...draft, prMergeHistory: true, pageResumeV2: true }).valid, false);
  assert.equal(validateAnalysisDraft({ ...draft, platform: "gitee", prMergeHistory: true }).valid, false);
});

test("merge evidence distinguishes an observed empty month from unknown coverage", () => {
  const empty = {
    period: "2024-01", status: "observed", reason: null,
    pr_repository_merged_count: 0, pr_repository_merge_mean_days: null, duration_total_seconds: 0,
  };
  const unknown = {
    ...empty, period: "2024-02", status: "unavailable", reason: "index_changed",
    pr_repository_merged_count: null, duration_total_seconds: null,
  };
  const source = { basis: "github_public_pr_merge_search_utc_v1", repository_id: "12", observed_at: "2024-03-01T00:00:00Z",
    history_sha256: "a".repeat(64), periods: [empty, unknown] };
  const periods = ["2024-01", "2024-02"];
  assert.deepEqual(validatePrMergeHistory(source, periods), [empty, unknown]);
  assert.match(describePrMergeMonth(empty), /合并 0 个/);
  assert.match(describePrMergeMonth(unknown), /未知/);
  assert.throws(() => validatePrMergeHistory({ ...source, periods: [empty, { ...unknown, pr_repository_merged_count: 0 }] }, periods), /PR 合并月/);
});
