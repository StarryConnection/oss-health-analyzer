import copy
import hashlib
import json

import pytest

from project_health.analytics.active_development_days import derive_reason, validate_active_days


def fixture():
    resource = {"collection": {"status": "success", "page_count": 1, "fetched": 2, "written": 2, "skipped": 0},
                "processing": {"status": "success", "input_records": 2, "written": 2, "invalid": 0, "duplicates": 0, "skipped": 0, "invalid_reasons": {}}}
    source = {"schema_version": 1, "requested_window": {"start": "2024-02-01T00:00:00Z", "end_exclusive": "2024-04-01T00:00:00Z"},
              "resources": {name: copy.deepcopy(resource) for name in ("commits", "issues", "pull_requests", "contributors", "releases")}}
    summary = {"schema_version": 1, "repo": "x/y", "source_run_id": "run", "source": source}
    rows = [{"period": "2024-02", "commit_count": 2}, {"period": "2024-03", "commit_count": 0}]
    summary_bytes = json.dumps(summary).encode()
    metrics_bytes = b"metrics"
    extension = {"schema_version": 1, "kind": "utc_active_commit_days", "repo": "x/y", "source_run_id": "run", "repository_identity": None,
                 "commit_time_basis": "authored_with_committer_fallback", "processed_commits_sha256": "a" * 64,
                 "summary_sha256": hashlib.sha256(summary_bytes).hexdigest(), "metrics_sha256": hashlib.sha256(metrics_bytes).hexdigest(),
                 "periods": [{"period": "2024-02", "status": "complete", "active_days": 2, "reason": None, "commit_count": 2},
                             {"period": "2024-03", "status": "complete", "active_days": 0, "reason": None, "commit_count": 0}]}
    seal(extension)
    return summary, rows, summary_bytes, metrics_bytes, extension


def seal(extension):
    content = {key: value for key, value in extension.items() if key != "content_sha256"}
    raw = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    extension["content_sha256"] = hashlib.sha256(raw).hexdigest()


def check(summary, rows, sb, mb, extension):
    return validate_active_days(json.dumps(extension).encode(), sb, mb, summary, rows)


def test_valid_and_digest_binding():
    summary, rows, sb, mb, ext = fixture()
    assert check(summary, rows, sb, mb, ext) == ext
    with pytest.raises(ValueError):
        check(summary, rows, sb + b" ", mb, ext)
    # A changed value fails unless the non-authenticating digest is updated too.
    ext["periods"][0]["active_days"] = 1
    with pytest.raises(ValueError, match="content digest mismatch"):
        check(summary, rows, sb, mb, ext)
    seal(ext)
    assert check(summary, rows, sb, mb, ext) == ext


@pytest.mark.parametrize("field,value", [("active_days", True), ("active_days", 0), ("active_days", 3), ("commit_count", True), ("status", "unknown")])
def test_reject_bad_period_values(field, value):
    summary, rows, sb, mb, ext = fixture()
    ext["periods"][0][field] = value
    seal(ext)
    with pytest.raises(ValueError):
        check(summary, rows, sb, mb, ext)


def test_partial_window_and_missing_source_require_unknown():
    summary, rows, sb, mb, ext = fixture()
    summary["source"]["requested_window"]["start"] = "2024-02-02T00:00:00Z"
    assert derive_reason(summary, rows, "2024-02") == "coverage_incomplete"
    ext["periods"][0].update(status="unknown", active_days=None, reason="coverage_incomplete")
    seal(ext)
    check(summary, rows, sb, mb, ext)
    summary.pop("source")
    ext["commit_time_basis"] = None
    for p in ext["periods"]:
        p.update(status="unknown", active_days=None, reason="source_metadata_unavailable")
    seal(ext)
    check(summary, rows, sb, mb, ext)


def test_skipped_commits_are_unknown():
    summary, rows, sb, mb, ext = fixture()
    commits = summary["source"]["resources"]["commits"]
    commits["collection"].update(fetched=3, skipped=1)
    assert derive_reason(summary, rows, "2024-02") == "coverage_incomplete"
    with pytest.raises(ValueError):
        check(summary, rows, sb, mb, ext)


def test_strict_json_and_period_order():
    summary, rows, sb, mb, ext = fixture()
    raw = json.dumps(ext).encode()
    for bad in (raw[:-1] + b', "schema_version": 1}', raw.replace(b'"active_days": 2', b'"active_days": NaN'), b'\xff'):
        with pytest.raises(ValueError):
            validate_active_days(bad, sb, mb, summary, rows)
    ext["periods"].reverse()
    seal(ext)
    with pytest.raises(ValueError):
        check(summary, rows, sb, mb, ext)
