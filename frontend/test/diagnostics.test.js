import assert from "node:assert/strict";
import test from "node:test";
import {
  createDiagnosticSnapshot,
  generateDiagnosticReport,
  renderDiagnosticHtml
} from "../src/diagnostics.js";

const VALID_TIME = "2026-10-12T09:30:00Z";

function fullInput() {
  return {
    generatedAt: VALID_TIME,
    capabilities: {
      app_version: "0.5.0",
      build_identity: {
        source_commit: "a".repeat(40),
        source_dirty: false,
        build_id: "release-2026.10",
        artifact_sha256: "b".repeat(64),
        metadata_valid: true,
        private_note: "must not pass through"
      },
      control_enabled: true,
      credential_configured: false,
      network_checked: false,
      runner_active: true,
      execution: "serial",
      actions: ["list_jobs", "create_job", "other-action"],
      limits: { repository_count: 50, per_page: 100, max_pages: 20 },
      directories: { job_state: true, raw: false, processed: true, curated: true, reports: false },
      session: "session-canary"
    },
    workspace: {
      schema_version: 1,
      workspace: { name: "private-repository-name", root_kind: "local", path: "D:\\secret\\workspace" },
      query: { backend: "files", source_label: "private source", imports_visible: true, message: "do not copy" },
      runs: { state: "available", count: 2, monthly_rows: 0, start_month: "2026-01", end_month: "2026-02" },
      import: {
        provenance: "known", imported_run_count: 1,
        source_marker: "https://example.test/private?auth=glpat-secret&encoded=%67%68%70%5Fencoded%2Dtoken"
      },
      jobs: { queued: 0, running: 1, runner_worker_active: true, can_import: false }
    },
    jobs: {
      items: [
        {
          status: "failed", current_stage: "collection",
          error: {
            type: "PlatformApiError",
            message: "https://example.test/?auth=ghp-secret&encoded=%67%68%70%5Fencoded%2Dtoken"
          },
          job_id: "private-job-id",
          request: { repositories: ["private-owner/private-repo"], token: "pat-secret" }
        },
        {
          status: "success", current_stage: "complete",
          result: { items: [{ errors: [{ type: "Untrusted<svg>", message: "session-secret" }] }] }
        }
      ],
      total: 27,
      private_data: "must not copy"
    },
    coverage: {
      version: 2,
      schema_version: 2,
      repo: "private-owner/private-repo",
      repository_identity: { platform: "gitlab", instance_url: "https://gitlab.example/private?token=secret", remote_id: "42" },
      status: "partial",
      requested_window: { start: "2026-09-01T00:00:00Z", end_exclusive: "2026-10-01T00:00:00Z" },
      periods: [{ period: "2026-09", status: "partial", window_status: "full", has_metrics: true, reasons: ["source_incomplete"] }],
      resources: {
        commits: { status: "partial", collection: { status: "incomplete" }, processing: { invalid: 0 } },
        issues: { status: "full", collection: { status: "complete" }, processing: { invalid: 0 } }
      },
      limitations: [
        { code: "collection_incomplete", resource: "commits", reason: "arbitrary secret text glpat-secret" },
        { code: "invalid_records_excluded", resource: "issues", count: 0 },
        { code: "private-code", message: "do not include this arbitrary message" }
      ]
    }
  };
}

test("creates an immutable allowlist snapshot without mutating inputs or exposing secrets", () => {
  const input = fullInput();
  const before = structuredClone(input);
  const snapshot = createDiagnosticSnapshot(input);
  const encoded = JSON.stringify(snapshot);

  assert.deepEqual(input, before);
  assert.equal(snapshot.schema_version, 1);
  assert.equal(snapshot.product.name, "Project Health Studio");
  assert.equal(snapshot.product.version, "0.5.0");
  assert.equal(snapshot.product.build.source_commit, "a".repeat(40));
  assert.equal(snapshot.backend.directories.raw, false);
  assert.equal(snapshot.workspace.run_count, 2);
  assert.equal(snapshot.workspace.monthly_rows, 0);
  assert.equal(snapshot.tasks.listed_count, 2);
  assert.equal(snapshot.tasks.error_category_counts.remote_api, 1);
  assert.equal(snapshot.tasks.error_category_counts.unknown, 1);
  assert.equal(snapshot.coverage.status, "partial");
  assert.equal(snapshot.coverage.resources.commits.collection_status, "incomplete");
  assert.equal(snapshot.coverage.limitations_state, "known");

  for (const forbidden of [
    "glpat-secret", "ghp-secret", "pat-secret", "session-secret", "session-canary",
    "%67%68%70%5Fencoded%2Dtoken", "private-repository-name", "private-owner/private-repo",
    "gitlab.example", "https://example.test", "private source", "D:\\secret", "source_marker",
    "private-job-id", "Untrusted<svg>",
    "arbitrary secret text", "do not include this arbitrary message"
  ]) {
    assert.equal(encoded.includes(forbidden), false, `snapshot leaked ${forbidden}`);
  }
  assert.ok(Object.isFrozen(snapshot));
  assert.ok(Object.isFrozen(snapshot.backend.directories));
  assert.throws(() => { snapshot.backend.directories.raw = true; }, TypeError);
});

test("unknown fields stay unknown while explicit zero and empty results remain zero", () => {
  const missing = createDiagnosticSnapshot({ generatedAt: "not-a-time" });
  assert.equal(missing.generated_at, "unknown");
  assert.equal(missing.product.version, "unknown");
  assert.equal(missing.backend.control_enabled, "unknown");
  assert.equal(missing.backend.directories.raw, "unknown");
  assert.equal(missing.workspace, "unknown");
  assert.equal(missing.tasks, "unknown");
  assert.equal(missing.coverage, "unknown");

  const empty = createDiagnosticSnapshot({
    generatedAt: VALID_TIME,
    jobs: [],
    workspace: {
      workspace: { root_kind: "local" },
      query: { backend: "files", imports_visible: false },
      runs: { state: "empty", count: 0, monthly_rows: 0 },
      import: { provenance: "not_recorded", imported_run_count: 0 },
      jobs: { queued: 0, running: 0, can_import: true }
    },
    coverage: {
      status: "full",
      requested_window: { start: "2026-09-01T00:00:00Z", end_exclusive: "2026-10-01T00:00:00Z" },
      periods: [],
      resources: Object.fromEntries(["commits", "issues", "pull_requests", "contributors", "releases"].map((key) => [key, {
        status: "full", collection: { status: "complete" }, processing: { invalid: 0 }
      }])),
      limitations: []
    }
  });
  assert.equal(empty.tasks.listed_count, 0);
  assert.equal(empty.tasks.status_counts.unknown, 0);
  assert.equal(empty.workspace.run_count, 0);
  assert.equal(empty.workspace.monthly_rows, 0);
  assert.equal(empty.coverage.status, "full");
  assert.equal(empty.coverage.resources.releases.invalid_count, 0);
  assert.equal(empty.coverage.limitations_state, "known");
  assert.deepEqual(empty.coverage.limitations, []);
});

test("HTML escapes untrusted values and includes no executable or remote content", () => {
  const snapshot = createDiagnosticSnapshot({ generatedAt: VALID_TIME });
  const hostile = {
    ...snapshot,
    product: { ...snapshot.product, version: `</td><script>alert("x")</script>&'` },
    coverage: {
      status: "unknown",
      requested_window: {},
      period_count: 1,
      periods: [{
        period: `<img src=x onerror=alert(1)>`, status: "full", window_status: "full",
        has_metrics: true, reasons: [`<svg onload=alert(2)>`]
      }],
      resources: {},
      limitations_state: "known",
      limitations: [`<script src="https://attacker.invalid/x"></script>&'`]
    }
  };
  const html = renderDiagnosticHtml(hostile);
  assert.match(html, /&lt;\/td&gt;&lt;script&gt;alert\(&quot;x&quot;\)&lt;\/script&gt;&amp;&#39;/);
  assert.match(html, /&lt;img src=x onerror=alert\(1\)&gt;/);
  assert.match(html, /&lt;svg onload=alert\(2\)&gt;/);
  assert.match(html, /&lt;script src=&quot;https:\/\/attacker\.invalid\/x&quot;&gt;&lt;\/script&gt;&amp;&#39;/);
  assert.doesNotMatch(html, /<script\b|<img\b|src="https:\/\/attacker\.invalid/);
  assert.match(html, /default-src 'none'; style-src 'unsafe-inline'; img-src 'none'/);
});

test("report exposes one frozen snapshot and preview HTML exactly matches generated HTML", () => {
  const input = fullInput();
  const report = generateDiagnosticReport(input);
  assert.equal(report.html, renderDiagnosticHtml(report.snapshot));
  assert.equal(report.filename, "project-health-diagnostics.html");
  assert.ok(Object.isFrozen(report));
  assert.ok(Object.isFrozen(report.snapshot));
  assert.equal(report.snapshot.generated_at, VALID_TIME);
  assert.doesNotMatch(report.html, /private-owner\/private-repo|glpat-secret|ghp-secret|pat-secret/);
});
