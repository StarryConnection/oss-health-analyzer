import assert from "node:assert/strict";
import test from "node:test";

import { isValidResourceTimeField } from "../src/sourceEvidence.js";

test("resource time-field predicate keeps scalar paths and only the exact supported composites", () => {
  const commitComposite = "commit.author.date|authored_date|commit.committer.date|committed_date";
  const releaseComposite = "published_at|released_at|created_at";

  for (const resource of ["commits", "issues", "pull_requests", "contributors", "releases"]) {
    assert.equal(isValidResourceTimeField(resource, "created_at"), true, resource);
    assert.equal(isValidResourceTimeField(resource, "commit.author.date"), true, resource);
  }
  assert.equal(isValidResourceTimeField("commits", commitComposite), true);
  assert.equal(isValidResourceTimeField("releases", releaseComposite), true);

  for (const [resource, value] of [
    ["releases", commitComposite],
    ["commits", releaseComposite],
    ["issues", releaseComposite],
    ["releases", "created_at|released_at|published_at"],
    ["releases", "published_at|created_at"],
    ["releases", "first|second"],
    ["releases", "published_at|released_at|released_at"],
    ["releases", "published_at||created_at"],
    ["releases", "|published_at|released_at|created_at"],
    ["unknown_resource", "created_at"],
    ["commits", null],
    ["commits", 123],
    ["commits", "Uppercase_field"],
    ["commits", "x".repeat(81)]
  ]) {
    assert.equal(isValidResourceTimeField(resource, value), false, `${resource}: ${String(value)}`);
  }
});
