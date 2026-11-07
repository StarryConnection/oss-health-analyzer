import hashlib, json
from datetime import datetime, timezone
from copy import deepcopy
import pytest
from project_health.analytics.resource_provenance import ResourceProvenanceError, validate_raw_resource_provenance_with_pages
from project_health.analytics.coverage import build_coverage
from project_health.ingestion.github_commit_page_rebuild import build_public_commit_request, rebuild_commit_pages
from project_health.ingestion.github_page_checkpoint import GitHubPageCheckpointV4
from test_curated_import import _source_metadata


def test_page_evidence_and_coverage(tmp_path):
    start=datetime(2025,1,1,tzinfo=timezone.utc); end=datetime(2025,3,1,tzinfo=timezone.utc)
    req=build_public_commit_request(repo_id=42,repo="example/a",window_start=start,window_end=end,per_page=100,max_pages=5)
    digest=hashlib.sha256(json.dumps(req,ensure_ascii=False,sort_keys=True,separators=(",", ":"),allow_nan=False).encode()).hexdigest()
    origin=hashlib.sha256(("github-page-origin-v1\n"+digest+"\n"+tmp_path.name).encode()).hexdigest()
    cp=GitHubPageCheckpointV4(tmp_path,resource="commits",identity=digest,initial_url=req["initial_url"])
    cp.commit_page(url=req["initial_url"],records=[{"sha":"a"*40,"commit":{"author":{"date":"2025-01-10T00:00:00Z"}}}],next_url=None,stats={"requests":1,"fetched":1,"consumed":1,"written":1,"skipped":0},first_observed_at="2025-03-01T00:00:00Z",origin_run_id=origin)
    raw=rebuild_commit_pages(cp.load(),window_start=start,window_end=end); (tmp_path/"commits.jsonl").write_bytes(raw)
    entry={"source":"page_resumed","schema_version":1,"request":req,"request_sha256":digest,"checkpoint_index_sha256":hashlib.sha256((tmp_path/cp.filename).read_bytes()).hexdigest(),"output_sha256":hashlib.sha256(raw).hexdigest(),"page_count":1,"first_observed_at":"2025-03-01T00:00:00Z","last_observed_at":"2025-03-01T00:00:00Z","origin_run_ids":[origin],"source_run_id":None,"limitation":"pagination_drift_unknown"}
    manifest={"schema_version":1,"repo":"example/a","api_url":"https://api.github.com","window":{"start":req["window_start"],"end_exclusive":req["window_end_exclusive"]},"repository_detail":{"id":42,"full_name":"example/a","private":False},"collection_parameters":{"per_page":100,"max_pages":5},"completed_at":"2026-01-01T00:00:00Z","resources":{"commits":{"path":"commits.jsonl","status":"success","written":1,"requests":1,"fetched":1,"skipped":0}},"resource_provenance":{"schema_version":1,"resources":{"commits":entry}}}
    ext, data=validate_raw_resource_provenance_with_pages(manifest,tmp_path,source_run_id=tmp_path.name)
    assert data == raw
    mixed=deepcopy(manifest); mixed["repo"]="EXAMPLE/A"
    assert validate_raw_resource_provenance_with_pages(mixed,tmp_path,source_run_id=tmp_path.name)[1] == raw
    source=_source_metadata(); source["resource_provenance"]=ext
    coverage=build_coverage({"repo":"example/a","source_run_id":"x","source":source},[],start_period="2025-01",end_period="2025-02")
    assert all(p["status"] == "partial" for p in coverage["periods"])
    assert coverage["resources"]["commits"]["status"] == "partial"
    for key,value in (("output_sha256","0"*64),("checkpoint_index_sha256","0"*64),("page_count",2)):
        bad=deepcopy(manifest); bad["resource_provenance"]["resources"]["commits"][key]=value
        with pytest.raises(ResourceProvenanceError): validate_raw_resource_provenance_with_pages(bad,tmp_path,source_run_id=tmp_path.name)
    bad=deepcopy(manifest); bad["resource_provenance"]["resources"]["commits"]={"source":"collected"}
    with pytest.raises(ResourceProvenanceError): validate_raw_resource_provenance_with_pages(bad,tmp_path,source_run_id=tmp_path.name)
    (tmp_path/"commits.jsonl").write_bytes(b"{}\n")
    with pytest.raises(ResourceProvenanceError): validate_raw_resource_provenance_with_pages(manifest,tmp_path,source_run_id=tmp_path.name)


def test_recollect_reason_is_accepted():
    from project_health.analytics.resource_provenance import validate_resource_provenance_extension
    entry = {"schema_version": 1, "resources": {"commits": {"source": "collected", "reason_code": "page_resumed_not_reusable"}}}
    assert validate_resource_provenance_extension(entry) == entry
