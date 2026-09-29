import assert from "node:assert/strict";
import test from "node:test";

import {
  completeMonthRange,
  normalizeRepositoryInput,
  parseRepositoryLines,
  validateAnalysisDraft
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


test("repository inputs reject credentials, extra paths and duplicates", () => {
  assert.throws(
    () => normalizeRepositoryInput("https://user:secret@github.com/owner/repo"),
    /只接受标准/
  );
  assert.throws(
    () => normalizeRepositoryInput("https://github.com/owner/repo/issues"),
    /必须指向一个/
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
    repositories: ["fastapi/fastapi"],
    since: "2025-01-01",
    until: "2025-12-31",
    per_page: 50,
    max_pages: 20
  });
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
