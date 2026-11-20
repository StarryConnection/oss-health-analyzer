import assert from "node:assert/strict";
import test from "node:test";

import {
  completeMonthRange,
  normalizeRepositoryInput,
  parseRepositoryLines,
  validateAnalysisDraft,
  validateGitLabInstanceDraft
} from "../src/analysisWizard.js";


test("complete month presets exclude the active calendar month", () => {
  assert.deepEqual(completeMonthRange(6, new Date("2026-09-29T08:00:00Z")), {
    since: "2026-03-01",
    until: "2026-08-31"
  });
  assert.deepEqual(completeMonthRange(12, new Date("2026-01-15T08:00:00Z")), {
    since: "2025-01-01",
    until: "2025-12-31"
  });
  assert.deepEqual(completeMonthRange(24, new Date("2026-09-29T08:00:00Z")), {
    since: "2024-09-01",
    until: "2026-08-31"
  });
});


test("repository inputs accept owner names and canonical GitHub URLs", () => {
  assert.equal(normalizeRepositoryInput("fastapi/fastapi"), "fastapi/fastapi");
  assert.equal(
    normalizeRepositoryInput("https://github.com/django/django.git/"),
    "django/django"
  );
  assert.deepEqual(
    parseRepositoryLines("fastapi/fastapi\nhttps://github.com/django/django"),
    ["fastapi/fastapi", "django/django"]
  );
});


test("Gitee accepts only official repository URLs while GitLab accepts registered nested paths", () => {
  assert.equal(
    normalizeRepositoryInput("https://gitee.com/open-source/project.git", { platform: "gitee" }),
    "open-source/project"
  );
  assert.throws(
    () => normalizeRepositoryInput("https://example.com/open-source/project", { platform: "gitee" }),
    /gitee.com/
  );
  assert.equal(
    normalizeRepositoryInput("group/subgroup/project", { platform: "gitlab" }),
    "group/subgroup/project"
  );
  assert.equal(
    normalizeRepositoryInput("https://gitlab.example.edu:8443/gitlab/group/subgroup/project.git", {
      platform: "gitlab",
      instance: { base_url: "https://gitlab.example.edu:8443/gitlab" }
    }),
    "group/subgroup/project"
  );
  assert.equal(
    normalizeRepositoryInput("https://gitlab.example.edu:443/gitlab/group/_project", {
      platform: "gitlab",
      instance: { base_url: "https://gitlab.example.edu/gitlab/" }
    }),
    "group/_project"
  );
  assert.throws(
    () => normalizeRepositoryInput("https://gitlab.example.edu/other/group/project", {
      platform: "gitlab",
      instance: { base_url: "https://gitlab.example.edu:8443/gitlab" }
    }),
    /当前已登记实例/
  );
  assert.throws(
    () => normalizeRepositoryInput("https://gitlab.example.edu:8443/gitlab/group%2Fsubgroup/project", {
      platform: "gitlab",
      instance: { base_url: "https://gitlab.example.edu:8443/gitlab" }
    }),
    /不明确的路径/
  );
  assert.throws(
    () => normalizeRepositoryInput("https://user:secret@gitlab.example.edu:8443/gitlab/group/project", {
      platform: "gitlab",
      instance: { base_url: "https://gitlab.example.edu:8443/gitlab" }
    }),
    /GitLab 仓库 URL/
  );
  assert.throws(
    () => normalizeRepositoryInput("https://gitlab.example.edu/gitlab/group/subgroup/../project", {
      platform: "gitlab",
      instance: { base_url: "https://gitlab.example.edu/gitlab" }
    }),
    /不明确的路径/
  );
  assert.throws(
    () => normalizeRepositoryInput("group/foo..bar", { platform: "gitlab" }),
    /GitLab 仓库必须/
  );
});


test("repository inputs reject credentials, extra paths and duplicates", () => {
  assert.throws(
    () => normalizeRepositoryInput("https://user:secret@github.com/owner/repo"),
    /必须是无账号信息/
  );
  assert.throws(
    () => normalizeRepositoryInput("https://github.com/owner/repo/issues"),
    /owner\/repo 格式/
  );
  assert.throws(
    () => parseRepositoryLines("fastapi/fastapi\nFASTAPI/FASTAPI"),
    /重复/
  );
});


test("repository list accepts 50 entries and rejects the 51st", () => {
  const fifty = Array.from({ length: 50 }, (_, index) => `owner/repo-${index + 1}`);

  assert.equal(parseRepositoryLines(fifty.join("\n")).length, 50);
  assert.throws(
    () => parseRepositoryLines([...fifty, "owner/repo-51"].join("\n")),
    /最多分析 50/
  );
});


test("valid analysis form produces the strict control API payload", () => {
  const result = validateAnalysisDraft({
    repositoriesText: "https://github.com/fastapi/fastapi",
    since: "2025-01-01",
    until: "2025-12-31",
    perPage: "50",
    maxPages: "20"
  });

  assert.equal(result.valid, true);
  assert.deepEqual(result.errors, {});
  assert.deepEqual(result.payload, {
    platform: "github",
    instance_id: "github-com",
    repositories: ["fastapi/fastapi"],
    since: "2025-01-01",
    until: "2025-12-31",
    per_page: 50,
    max_pages: 20
  });
});


test("analysis payload binds a platform and instance without including credentials", () => {
  const result = validateAnalysisDraft({
    platform: "gitlab",
    instanceId: "school-lab",
    repositoriesText: "group/subgroup/project",
    since: "2025-01-01",
    until: "2025-12-31",
    perPage: "50",
    maxPages: "20",
    token: "must-never-enter-task-payload"
  });

  assert.equal(result.valid, true);
  assert.equal(result.payload.platform, "gitlab");
  assert.equal(result.payload.instance_id, "school-lab");
  assert.equal("token" in result.payload, false);
});


test("GitLab instance settings accept HTTPS prefixes and reject ambiguous URLs", () => {
  assert.deepEqual(validateGitLabInstanceDraft({
    id: "school-lab",
    name: "School GitLab",
    baseUrl: "https://gitlab.example.edu:8443/GitLab/"
  }), {
    id: "school-lab",
    name: "School GitLab",
    baseUrl: "https://gitlab.example.edu:8443/GitLab"
  });
  assert.equal(validateGitLabInstanceDraft({
    id: "i".repeat(64), name: "GitLab", baseUrl: "https://gitlab.example.edu:443/gitlab/"
  }).baseUrl, "https://gitlab.example.edu/gitlab");
  for (const baseUrl of [
    "http://gitlab.example.edu",
    "https://user:secret@gitlab.example.edu",
    "https://gitlab.example.edu/path/../admin",
    "https://gitlab.example.edu/path%2Fother",
    "https://gitlab.example.edu/path?token=x",
    "https://gitlab.example.edu/path#fragment",
    "https://gitlab.example.edu:0/gitlab",
    "https://gitlab.example.edu./gitlab",
    "https://gitlab.example.edu//gitlab"
  ]) {
    assert.throws(
      () => validateGitLabInstanceDraft({ id: "school-lab", name: "School", baseUrl }),
      /GitLab 实例|HTTPS URL/
    );
  }
  assert.throws(() => validateGitLabInstanceDraft({
    id: "x".repeat(65), name: "GitLab", baseUrl: "https://gitlab.example.edu"
  }), /实例 ID/);
});


test("analysis form rejects missing repository, invalid dates and reverse range", () => {
  const missing = validateAnalysisDraft({
    repositoriesText: "",
    since: "2025-02-29",
    until: "bad-date",
    perPage: "100",
    maxPages: "100"
  });
  const reverse = validateAnalysisDraft({
    repositoriesText: "fastapi/fastapi",
    since: "2025-12-31",
    until: "2025-01-01",
    perPage: "100",
    maxPages: "100"
  });

  assert.equal(missing.valid, false);
  assert.match(missing.errors.repositories, /至少/);
  assert.match(missing.errors.since, /有效/);
  assert.match(missing.errors.until, /有效/);
  assert.equal(reverse.valid, false);
  assert.match(reverse.errors.until, /不能早于/);
});


test("analysis form enforces application pagination limits", () => {
  const result = validateAnalysisDraft({
    repositoriesText: "fastapi/fastapi",
    since: "2025-01-01",
    until: "2025-12-31",
    perPage: "101",
    maxPages: "1001"
  });

  assert.equal(result.valid, false);
  assert.match(result.errors.perPage, /1–100/);
  assert.match(result.errors.maxPages, /1–1000/);
});


test("analysis form rejects non-decimal pagination coercions", () => {
  for (const value of [true, "1e2", "10.5", " 10 ", "-1"]) {
    const result = validateAnalysisDraft({
      repositoriesText: "fastapi/fastapi",
      since: "2025-01-01",
      until: "2025-12-31",
      perPage: value,
      maxPages: value
    });

    assert.equal(result.valid, false);
    assert.match(result.errors.perPage, /整数/);
    assert.match(result.errors.maxPages, /整数/);
  }
});


test("anonymous page resume is opt-in and limited to GitHub", () => {
  const draft = { repositoriesText: "owner/repo", since: "2025-01-01", until: "2025-12-31", perPage: "50", maxPages: "20" };
  assert.equal("page_resume_v2" in validateAnalysisDraft(draft).payload, false);
  assert.equal(validateAnalysisDraft({ ...draft, pageResumeV2: true }).payload.page_resume_v2, true);
  assert.equal("page_resume_v2" in validateAnalysisDraft({ ...draft, pageResumeV2: false }).payload, false);
  assert.equal("page_resume_v2" in validateAnalysisDraft({ ...draft, platform: "gitee", pageResumeV2: true }).payload, false);
  assert.equal("page_resume_v2" in validateAnalysisDraft({ ...draft, pageResumeV2: "true" }).payload, false);
});


test("issue history is an explicit GitHub option incompatible with page resume", () => {
  const draft = { repositoriesText: "owner/repo", since: "2026-01-01", until: "2026-01-31", perPage: "100", maxPages: "20" };
  assert.equal(validateAnalysisDraft(draft).payload.issue_history, undefined);
  assert.equal(validateAnalysisDraft({ ...draft, issueHistory: true }).payload.issue_history, true);
  assert.equal(validateAnalysisDraft({ ...draft, issueHistory: true, pageResumeV2: true }).valid, false);
  assert.equal(validateAnalysisDraft({ ...draft, platform: "gitee", issueHistory: true }).valid, false);
});
