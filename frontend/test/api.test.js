import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import {
  ApiError,
  saveFixedTrendSnapshot, listFixedTrendSnapshots, getFixedTrendSnapshot, downloadFixedTrendSnapshot, importFixedTrendSnapshot,
  cancelControlJob,
  createRepositoryAnalysisJob,
  deleteControlInstance,
  fetchControlCapabilities,
  fetchControlLibrary,
  fetchControlPlatforms,
  fetchControlRuns,
  fetchRepositoryContributorStructure,
  fetchLegacyContributorStructure,
  fetchRepositoryCoverage,
  fetchRepositoryHealth,
  fetchRepositoryHealthExplanation,
  fetchRepositoryMetrics,
  fetchRepositorySummary,
  fetchRecentControlJobs,
  fetchResourceReusePreview,
  fetchControlWorkspace,
  fetchCoverage,
  fetchSummary,
  fetchRuns,
  fetchMetrics,
  fetchHealth,
  fetchHealthExplanation,
  hasControlSession,
  importCuratedResults,
  prepareCuratedArchive,
  previewCuratedArchive,
  restoreCuratedArchive,
  cancelCuratedArchive,
  isSameOriginControlBase,
  preflightRepositoryAnalysis,
  previewCuratedImport,
  retryControlJob,
  saveControlInstance,
  setControlCredential
} from "../src/api.js";


const SESSION_VALUE = "frontend-test-session-value-0123456789";
const originalDocument = globalThis.document;
const originalFetch = globalThis.fetch;
const originalSetTimeout = globalThis.setTimeout;

test("archive endpoints use session-bound opaque tickets and project only selected run fields", async () => {
  globalThis.document = documentWithSession(SESSION_VALUE);
  const calls = [];
  globalThis.fetch = async (url, options) => { calls.push({url, options}); return jsonResponse({status: "ready"}); };
  const signal = new AbortController().signal;
  const run = {repo: "example/project", source_run_id: "run-001", schema_version: 1, local_path: "private", note: "not archived"};
  await prepareCuratedArchive([run], {signal});
  await previewCuratedArchive("x".repeat(32), {signal});
  await cancelCuratedArchive("y".repeat(32), {signal});
  assert.deepEqual(JSON.parse(calls[0].options.body), {selections: [{repo: run.repo, source_run_id: run.source_run_id, schema_version: 1}]});
  assert.deepEqual(calls.map((call) => call.url), ["/api/v1/control/archives/backups", "/api/v1/control/archives/restore/preview", "/api/v1/control/archives/restore/cancel"]);
  assert.ok(calls.every((call) => call.options.headers["X-Project-Health-Session"] === SESSION_VALUE));
  assert.ok(calls.every((call) => call.options.method === "POST" && call.options.signal));
});

test("archive partial results retain each outcome and reject inconsistent success counts", async () => {
  globalThis.document = documentWithSession(SESSION_VALUE);
  const response = {status: "partial", summary: {run_count: 3, imported_run_count: 1, unchanged_run_count: 0,
    conflict_count: 1, invalid_count: 0, failed_run_count: 0, not_processed_run_count: 1},
    runs: [{state: "imported"}, {state: "conflict"}, {state: "not_processed"}]};
  globalThis.fetch = async () => jsonResponse(response);
  assert.deepEqual(await restoreCuratedArchive("x".repeat(32)), response);
  globalThis.fetch = async () => jsonResponse({...response, summary: {...response.summary, run_count: 4}});
  await assert.rejects(restoreCuratedArchive("x".repeat(32)), (error) => error.code === "invalid_restore_result");
});


afterEach(() => {
  globalThis.document = originalDocument;
  globalThis.fetch = originalFetch;
  globalThis.setTimeout = originalSetTimeout;
});


test("missing session metadata keeps control requests local and disabled", async () => {
  let fetchCalled = false;
  globalThis.document = documentWithSession("");
  globalThis.fetch = async () => {
    fetchCalled = true;
    throw new Error("must not fetch");
  };

  assert.equal(hasControlSession(), false);
  await assert.rejects(
    preflightRepositoryAnalysis(samplePayload()),
    (error) =>
      error instanceof ApiError &&
      error.code === "control_unavailable" &&
      /只读模式/.test(error.message)
  );
  assert.equal(fetchCalled, false);
});


test("control API base must remain on the page origin", () => {
  const pageUrl = "http://127.0.0.1:8765/app";

  assert.equal(isSameOriginControlBase("/api/v1", pageUrl), true);
  assert.equal(isSameOriginControlBase("http://127.0.0.1:8765/api/v1", pageUrl), true);
  assert.equal(isSameOriginControlBase("https://example.invalid/api/v1", pageUrl), false);
  assert.equal(isSameOriginControlBase("//example.invalid/api/v1", pageUrl), false);
});


test("preflight sends the session header and strict JSON body", async () => {
  let captured;
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async (url, options) => {
    captured = { url, options };
    return jsonResponse({
      status: "ready",
      network_checked: false,
      credential_configured: true,
      plan: { ...samplePayload(), repository_count: 1 }
    });
  };

  const result = await preflightRepositoryAnalysis(samplePayload());

  assert.equal(hasControlSession(), true);
  assert.equal(captured.url, "/api/v1/control/preflight");
  assert.equal(captured.options.method, "POST");
  assert.equal(captured.options.headers["X-Project-Health-Session"], SESSION_VALUE);
  assert.equal(captured.options.headers["Content-Type"], "application/json");
  assert.deepEqual(JSON.parse(captured.options.body), samplePayload());
  assert.equal(result.status, "ready");
});


test("successful task creation returns the real API job projection", async () => {
  let captured;
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async (url, options) => {
    captured = { url, options };
    return jsonResponse(
      {
        schema_version: 1,
        job_id: "job-001",
        status: "queued",
        request: samplePayload()
      },
      201
    );
  };

  const result = await createRepositoryAnalysisJob(samplePayload());

  assert.equal(captured.url, "/api/v1/control/jobs");
  assert.equal(captured.options.method, "POST");
  assert.equal(captured.options.headers["X-Project-Health-Session"], SESSION_VALUE);
  assert.equal(captured.options.headers["Content-Type"], "application/json");
  assert.deepEqual(JSON.parse(captured.options.body), samplePayload());
  assert.equal(result.job_id, "job-001");
  assert.equal(result.status, "queued");
});


test("recent task loading requests one newest-first page", async () => {
  const calls = [];
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return jsonResponse({ items: [{ job_id: "recent" }], total: 125, offset: 0, limit: 100 });
  };

  const result = await fetchRecentControlJobs();

  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "/api/v1/control/jobs?offset=0&limit=100&order=desc");
  assert.equal(calls[0].options.headers["X-Project-Health-Session"], SESSION_VALUE);
  assert.deepEqual(result.items, [{ job_id: "recent" }]);
});


test("recent task loading keeps empty and exact-size lists to one request", async () => {
  globalThis.document = documentWithSession(SESSION_VALUE);

  for (const total of [0, 100]) {
    const calls = [];
    globalThis.fetch = async (url, options) => {
      calls.push({ url, options });
      return jsonResponse({ items: [], total, offset: 0, limit: 100 });
    };

    const result = await fetchRecentControlJobs();

    assert.equal(calls.length, 1, `total ${total}`);
    assert.equal(calls[0].url, "/api/v1/control/jobs?offset=0&limit=100&order=desc");
    assert.equal(result.total, total);
  }
});


test("workspace status uses the protected same-origin control API", async () => {
  const calls = [];
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return jsonResponse({ schema_version: 1, workspace: { name: "ProjectHealth" } });
  };

  const result = await fetchControlWorkspace();

  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "/api/v1/control/workspace");
  assert.equal(calls[0].options.method, "GET");
  assert.equal(calls[0].options.headers["X-Project-Health-Session"], SESSION_VALUE);
  assert.deepEqual(result.workspace, { name: "ProjectHealth" });
});


test("platform discovery and temporary credentials stay on protected control routes", async () => {
  const calls = [];
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return jsonResponse({ credential_ready: true });
  };

  await fetchControlPlatforms();
  await setControlCredential({
    platform: "gitlab",
    instance_id: "school-lab",
    token: "temporary-pat-value"
  });

  assert.deepEqual(calls.map(({ url, options }) => [url, options.method]), [
    ["/api/v1/control/platforms", "GET"],
    ["/api/v1/control/credentials", "PUT"]
  ]);
  assert.ok(calls.every(({ options }) => options.headers["X-Project-Health-Session"] === SESSION_VALUE));
  assert.equal(calls[1].options.headers["Content-Type"], "application/json");
  assert.deepEqual(JSON.parse(calls[1].options.body), {
    platform: "gitlab",
    instance_id: "school-lab",
    token: "temporary-pat-value"
  });
  assert.equal(calls[1].url.includes("temporary-pat-value"), false);
});


test("custom instance settings use protected PUT and DELETE routes", async () => {
  const calls = [];
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return jsonResponse({ instance_id: "school-lab" });
  };

  await saveControlInstance("school-lab", {
    name: "School GitLab",
    base_url: "https://gitlab.example.edu/gitlab"
  });
  await deleteControlInstance("school-lab");

  assert.deepEqual(calls.map(({ url, options }) => [url, options.method]), [
    ["/api/v1/control/instances/school-lab", "PUT"],
    ["/api/v1/control/instances/school-lab", "DELETE"]
  ]);
  assert.deepEqual(JSON.parse(calls[0].options.body), {
    name: "School GitLab",
    base_url: "https://gitlab.example.edu/gitlab"
  });
  assert.ok(calls.every(({ options }) => options.headers["X-Project-Health-Session"] === SESSION_VALUE));
});


test("v2 run discovery and details stay protected and use repository identity paths", async () => {
  const calls = [];
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return jsonResponse({ items: [] });
  };

  await fetchControlRuns();
  await fetchRepositorySummary("repo /id", "run /one");
  await fetchRepositoryMetrics("repo /id", "run /one", {
    startPeriod: "2025-02",
    endPeriod: "2025-04"
  });
  await fetchRepositoryHealth("repo /id", "run /one", {
    startPeriod: "2025-02",
    endPeriod: "2025-04",
    model: "calibrated-v1"
  });
  await fetchRepositoryCoverage("repo /id", "run /one");
  await fetchRepositoryHealthExplanation("repo /id", "run /one", {
    model: "calibrated-v1"
  });

  assert.deepEqual(calls.map(({ url }) => url), [
    "/api/v1/control/runs",
    "/api/v1/control/repositories/repo%20%2Fid/runs/run%20%2Fone/summary",
    "/api/v1/control/repositories/repo%20%2Fid/runs/run%20%2Fone/metrics?start_period=2025-02&end_period=2025-04",
    "/api/v1/control/repositories/repo%20%2Fid/runs/run%20%2Fone/health?start_period=2025-02&end_period=2025-04&model=calibrated-v1",
    "/api/v1/control/repositories/repo%20%2Fid/runs/run%20%2Fone/coverage",
    "/api/v1/control/repositories/repo%20%2Fid/runs/run%20%2Fone/health-explanation?model=calibrated-v1"
  ]);
  assert.ok(calls.every(({ options }) => options.headers["X-Project-Health-Session"] === SESSION_VALUE));
});


test("coverage reads use the selected run and month range", async () => {
  const calls = [];
  const response = {
    version: 1,
    repo: "pallets/flask",
    source_run_id: "run /one",
    requested_window: null,
    status: "unknown",
    periods: [],
    resources: {},
    limitations: ["source_metadata_unavailable"]
  };
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return jsonResponse(response);
  };

  const result = await fetchCoverage("pallets/flask", "run /one", {
    startPeriod: "2025-02",
    endPeriod: "2025-04"
  });

  assert.deepEqual(result, response);
  assert.equal(
    calls[0].url,
    "/api/v1/projects/pallets/flask/runs/run%20%2Fone/coverage?start_period=2025-02&end_period=2025-04"
  );
  assert.equal(calls[0].options.method, "GET");
});


test("contributor structure reads the optional extension on the protected route", async () => {
  const calls = [];
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async (url, options) => {calls.push({url, options});return jsonResponse({kind: "contributor_structure", periods: []});};

  await fetchRepositoryContributorStructure("repo /id", "run /one");

  assert.equal(calls.length, 1);
  assert.equal(
    calls[0].url,
    "/api/v1/control/repositories/repo%20%2Fid/runs/run%20%2Fone/contributor-structure"
  );
  assert.equal(calls[0].options.method, "GET");
  assert.equal(calls[0].options.headers["X-Project-Health-Session"], SESSION_VALUE);
});


test("legacy v1 contributor structure uses the protected control path", async () => {
  const calls = [];
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return jsonResponse({ schema_version: 1, curated_schema_version: 1 });
  };

  await fetchLegacyContributorStructure("example/project", "run /one");

  assert.equal(calls.length, 1);
  assert.equal(calls[0].url,
    "/api/v1/control/projects/example/project/runs/run%20%2Fone/contributor-structure");
  assert.equal(calls[0].options.method, "GET");
  assert.equal(calls[0].options.headers["X-Project-Health-Session"], SESSION_VALUE);
});


test("health explanation reads preserve model identity and selected range", async () => {
  const calls = [];
  const response = {
    version: 1,
    repo: "pallets/flask",
    source_run_id: "run-001",
    model_id: "calibrated-v1",
    configuration_source: "embedded",
    provisional: false,
    periods: []
  };
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return jsonResponse(response);
  };

  const result = await fetchHealthExplanation("pallets/flask", "run-001", {
    startPeriod: "2025-02",
    endPeriod: "2025-04",
    model: "calibrated-v1"
  });

  assert.deepEqual(result, response);
  assert.equal(
    calls[0].url,
    "/api/v1/projects/pallets/flask/runs/run-001/health-explanation?start_period=2025-02&end_period=2025-04&model=calibrated-v1"
  );
  assert.equal(calls[0].options.method, "GET");
});


test("curated preview and import send only opaque IDs through protected routes", async () => {
  const calls = [];
  const timeouts = [];
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.setTimeout = (callback, delay) => {
    timeouts.push(delay);
    return originalSetTimeout(callback, delay);
  };
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return jsonResponse(url.endsWith("/imports")
      ? {
          status: "imported",
          summary: {
            imported_run_count: 1,
            unchanged_run_count: 0,
            file_count: 4,
            byte_count: 8192
          }
        }
      : { status: "ready" });
  };

  await previewCuratedImport("source-selection-id");
  await importCuratedResults("preview-id");

  assert.deepEqual(calls.map(({ url }) => url), [
    "/api/v1/control/curated/previews",
    "/api/v1/control/curated/imports"
  ]);
  assert.ok(calls.every(({ options }) => options.method === "POST"));
  assert.ok(calls.every(({ options }) => options.headers["X-Project-Health-Session"] === SESSION_VALUE));
  assert.deepEqual(JSON.parse(calls[0].options.body), { selection_id: "source-selection-id" });
  assert.deepEqual(JSON.parse(calls[1].options.body), { preview_id: "preview-id" });
  assert.deepEqual(timeouts, [60000, 60000]);
});


test("curated import does not accept malformed success payloads", async () => {
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async () => jsonResponse({
    status: "ready",
    summary: { imported_run_count: 1 }
  });

  await assert.rejects(
    importCuratedResults("preview-id"),
    (error) => error instanceof ApiError && error.code === "invalid_import_response"
  );
});


test("retry resource reuse is explicit and carries no source path or credential", async () => {
  const calls = [];
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return jsonResponse({ candidate_count: 0, items: [] });
  };
  await retryControlJob("job-001");
  await retryControlJob("job-001", { reuseCompleteResources: true });
  assert.equal(calls[0].options.body, undefined);
  assert.deepEqual(JSON.parse(calls[1].options.body), { reuse_complete_resources: true });
  assert.equal(calls[1].options.headers["X-Project-Health-Session"], SESSION_VALUE);
  await retryControlJob("job-001", { resumeCommitPages: true });
  assert.deepEqual(JSON.parse(calls[2].options.body), { resume_commit_pages: true });
  assert.throws(() => retryControlJob("job-001", { reuseCompleteResources: true, resumeCommitPages: true }), /不能同时/);
  const controller = new AbortController();
  await fetchResourceReusePreview("job-001", { signal: controller.signal });
  assert.equal(calls[3].url, "/api/v1/control/jobs/job-001/resource-reuse");
  assert.equal(calls[3].options.method, "GET");
  assert.equal(calls[3].options.body, undefined);
  assert.equal(calls[3].options.headers["X-Project-Health-Session"], SESSION_VALUE);
});

test("reuse preview aborts before any local request", async () => {
  globalThis.document = documentWithSession(SESSION_VALUE);
  let called = false;
  globalThis.fetch = async () => { called = true; throw new Error("must not fetch"); };
  const controller = new AbortController();
  controller.abort();
  await assert.rejects(fetchResourceReusePreview("job-001", { signal: controller.signal }),
                       (error) => error.code === "request_cancelled");
  assert.equal(called, false);
});

test("retry and cancel use explicit protected task actions", async () => {
  const calls = [];
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return jsonResponse({ job_id: "job-001", status: "queued" });
  };

  await retryControlJob("job-001");
  await cancelControlJob("job-001");

  assert.deepEqual(calls.map((call) => call.url), [
    "/api/v1/control/jobs/job-001/retry",
    "/api/v1/control/jobs/job-001/cancel"
  ]);
  assert.ok(calls.every((call) => call.options.method === "POST"));
  assert.ok(
    calls.every(
      (call) => call.options.headers["X-Project-Health-Session"] === SESSION_VALUE
    )
  );
});


test("structured control errors keep their user message and code", async () => {
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async () =>
    jsonResponse(
      {
        detail: {
          code: "credential_missing",
          message: "GitHub token is not configured for this app session"
        }
      },
      409
    );

  await assert.rejects(
    createRepositoryAnalysisJob(samplePayload()),
    (error) =>
      error instanceof ApiError &&
      error.status === 409 &&
      error.code === "credential_missing" &&
      /GitHub token/.test(error.message)
  );
});


test("service failures are mapped to a safe local API message", async () => {
  globalThis.document = documentWithSession(SESSION_VALUE);
  globalThis.fetch = async () => {
    throw new Error("private upstream detail");
  };

  await assert.rejects(
    preflightRepositoryAnalysis(samplePayload()),
    (error) =>
      error instanceof ApiError &&
      error.status === 0 &&
      error.message === "无法连接本地 API，请确认 FastAPI 已启动。"
  );
});


test("diagnostic control reads accept cancellation without exposing upstream detail", async () => {
  globalThis.document = documentWithSession(SESSION_VALUE);
  for (const read of [
    (signal) => fetchControlCapabilities({ signal }),
    (signal) => fetchControlWorkspace({ signal }),
    (signal) => fetchRecentControlJobs(100, { signal })
  ]) {
    const caller = new AbortController();
    let capturedSignal;
    globalThis.fetch = async (_url, options) => new Promise((_resolve, reject) => {
      capturedSignal = options.signal;
      options.signal.addEventListener("abort", () => {
        reject(new DOMException("private upstream detail", "AbortError"));
      }, { once: true });
    });
    const pending = read(caller.signal);
    caller.abort();
    await assert.rejects(pending, (error) => error instanceof ApiError &&
      error.code === "request_cancelled" && error.message === "本地读取已取消。");
    assert.equal(capturedSignal.aborted, true);
  }
});

test("an already cancelled diagnostic read makes no request", async () => {
  globalThis.document = documentWithSession(SESSION_VALUE);
  let calls = 0;
  globalThis.fetch = async () => { calls += 1; return jsonResponse({}); };
  const caller = new AbortController();
  caller.abort();
  await assert.rejects(fetchControlWorkspace({ signal: caller.signal }),
    (error) => error instanceof ApiError && error.code === "request_cancelled");
  assert.equal(calls, 0);
});

test("library bootstrap uses one protected request and allows a bounded full-library read", async () => {
  globalThis.document = documentWithSession(SESSION_VALUE);
  const timeouts = [];
  globalThis.setTimeout = (callback, milliseconds, ...args) => {
    timeouts.push(milliseconds); return originalSetTimeout(callback, milliseconds, ...args);
  };
  const calls = [];
  const payload = {schema_version:1,workspace_status:{workspace:{id:"workspace-" + "a".repeat(64)}},
    items:[],platform_results_included:true,platform_limitations:[]};
  globalThis.fetch = async (url, options) => {calls.push({url,options});return jsonResponse(payload);};
  assert.deepEqual(await fetchControlLibrary(),payload);
  assert.equal(calls.length,1);
  assert.equal(calls[0].url,"/api/v1/control/library");
  assert.equal(calls[0].options.headers["X-Project-Health-Session"],SESSION_VALUE);
  assert.equal(timeouts[0],60000);
  globalThis.document = documentWithSession("");
  await assert.rejects(fetchControlLibrary(),error=>error.code === "control_unavailable");
  assert.equal(calls.length,1);
});

test("run lists and all v1/v2 comparison detail reads propagate cancellation without upstream detail", async () => {
  globalThis.document = documentWithSession(SESSION_VALUE);
  const repositoryId = "gitlab-" + "a".repeat(64);
  const reads = [signal=>fetchControlLibrary({signal}),signal=>fetchControlRuns({signal}),
    signal=>fetchRuns({signal}),signal=>fetchSummary("acme/demo","run-1",{signal}),
    signal=>fetchMetrics("acme/demo","run-1",{signal}),signal=>fetchCoverage("acme/demo","run-1",{signal}),
    signal=>fetchHealth("acme/demo","run-1",{signal}),signal=>fetchHealthExplanation("acme/demo","run-1",{signal}),
    signal=>fetchRepositorySummary(repositoryId,"run-1",{signal}),signal=>fetchRepositoryMetrics(repositoryId,"run-1",{signal}),
    signal=>fetchRepositoryCoverage(repositoryId,"run-1",{signal}),signal=>fetchRepositoryHealth(repositoryId,"run-1",{signal}),
    signal=>fetchRepositoryHealthExplanation(repositoryId,"run-1",{signal})];
  for (const read of reads) {
    const caller = new AbortController();let captured;
    globalThis.fetch = async (_url,options) => {captured=options.signal;return new Promise((_resolve,reject)=>{
      options.signal.addEventListener("abort",()=>reject(new DOMException("secret upstream path","AbortError")),{once:true});
    });};
    const pending = read(caller.signal);caller.abort();
    await assert.rejects(pending,error=>error instanceof ApiError && error.code === "request_cancelled" && error.message === "本地读取已取消。");
    assert.equal(captured.aborted,true);
  }
});

function documentWithSession(token) {
  return {
    querySelector(selector) {
      assert.equal(selector, 'meta[name="project-health-session"]');
      return {
        getAttribute(name) {
          assert.equal(name, "content");
          return token;
        }
      };
    }
  };
}


function samplePayload() {
  return {
    repositories: ["fastapi/fastapi"],
    since: "2025-01-01",
    until: "2025-12-31",
    per_page: 100,
    max_pages: 100
  };
}


function jsonResponse(payload, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    async json() {
      return payload;
    }
  };
}


test("fixed trend snapshot endpoints use the protected session and forward abort signals", async () => {
  globalThis.document = documentWithSession(SESSION_VALUE);
  const calls = [];
  globalThis.fetch = async (url, options) => { calls.push({ url, options }); return jsonResponse({ items: [] }); };
  const signal = new AbortController().signal, workspace = "workspace-" + "a".repeat(64), id = "b".repeat(32);
  const single = { workspace_id: workspace, project: { run_id: "one" } };
  const compare = { workspace_id: workspace, projects: [{ run_id: "one" }, { run_id: "two" }] };
  await saveFixedTrendSnapshot(single, { signal });
  await saveFixedTrendSnapshot(compare, { signal });
  await listFixedTrendSnapshots(workspace, { signal });
  await getFixedTrendSnapshot(workspace, id, { signal });
  assert.deepEqual(calls.map(call => call.url), ["/api/v1/control/proposal/fixed-trend/snapshots/single", "/api/v1/control/proposal/fixed-trend/snapshots/compare", `/api/v1/control/proposal/fixed-trend/snapshots?workspace_id=${workspace}`, `/api/v1/control/proposal/fixed-trend/snapshots/${id}?workspace_id=${workspace}`]);
  assert.deepEqual(JSON.parse(calls[0].options.body), single);
  assert.deepEqual(JSON.parse(calls[1].options.body), compare);
  assert.ok(calls.every(call => call.options.headers["X-Project-Health-Session"] === SESSION_VALUE && call.options.signal));
});


test("trend snapshot transfer preserves original bytes and session", async () => {
  globalThis.document = documentWithSession(SESSION_VALUE);
  const calls = [], raw = new Blob([new Uint8Array([123, 32, 34, 120, 34, 58, 49, 125, 10])], { type: "application/json" });
  globalThis.fetch = async (url, options) => { calls.push({ url, options }); return options.method === "GET" ? { ok: true, status: 200, blob: async () => raw } : jsonResponse({ import_status: "imported" }); };
  const workspace = "workspace-" + "a".repeat(64), id = "b".repeat(32);
  const downloaded = await downloadFixedTrendSnapshot(workspace, id);
  assert.deepEqual(new Uint8Array(await downloaded.arrayBuffer()), new Uint8Array(await raw.arrayBuffer()));
  await importFixedTrendSnapshot(workspace, raw);
  assert.equal(calls[0].url, `/api/v1/control/proposal/fixed-trend/snapshots/${id}/file?workspace_id=${workspace}`);
  assert.equal(calls[0].options.cache, "no-store");
  assert.equal(calls[1].url, `/api/v1/control/proposal/fixed-trend/snapshots/import?workspace_id=${workspace}`);
  assert.equal(calls[1].options.body, raw);
  assert.equal(calls[1].options.headers["Content-Type"], "application/json");
  assert.ok(calls.every(call => call.options.headers["X-Project-Health-Session"] === SESSION_VALUE));
});
