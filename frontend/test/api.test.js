import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import {
  ApiError,
  createRepositoryAnalysisJob,
  hasControlSession,
  isSameOriginControlBase,
  preflightRepositoryAnalysis
} from "../src/api.js";


const SESSION_VALUE = "frontend-test-session-value-0123456789";
const originalDocument = globalThis.document;
const originalFetch = globalThis.fetch;


afterEach(() => {
  globalThis.document = originalDocument;
  globalThis.fetch = originalFetch;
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
