import copy
import hashlib
import json
from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest

from project_health.analytics.resource_provenance import (
    ResourceProvenanceError, validate_raw_resource_provenance_with_resource_pages,
    validate_resource_provenance_extension,
)
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.ingestion import github_page_checkpoint
from project_health.processing import normalizer
from test_page_resume_all_resources import OfflineClient, RESOURCES


def make_run(tmp_path):
    request = CollectionRequest('owner/repo', date(2024, 1, 1), date(2024, 1, 31), tmp_path, per_page=2)
    run = RepositoryCollector(OfflineClient()).collect(request, public_commit_pages=True, page_resume_v2=True)
    return run, json.loads((run / 'manifest.json').read_text(encoding='utf-8'))


def test_combined_resource_may_exceed_one_page_limit(tmp_path, monkeypatch):
    page_limit = 128 * 1024
    monkeypatch.setattr(github_page_checkpoint, "_MAX_BYTES", page_limit)

    class WidePulls(OfflineClient):
        def _request_json(self, url, *, opener=None):
            parsed = urlsplit(url)
            if not parsed.path.endswith("/pulls"):
                return super()._request_json(url, opener=opener)
            number = int(parse_qs(parsed.query).get("page", ["1"])[0])
            headers = {"Link": f'<{url}&page=2>; rel="next"'} if number == 1 else {}
            return [{
                "id": number, "number": number, "state": "open",
                "created_at": "2024-01-02T00:00:00Z", "body": "x" * (70 * 1024)
            }], headers

    request = CollectionRequest("owner/repo", date(2024, 1, 1), date(2024, 1, 31), tmp_path / "raw", per_page=1)
    run = RepositoryCollector(WidePulls()).collect(request, public_commit_pages=True, page_resume_v2=True)
    path = run / "pull_requests.jsonl"
    original = path.read_bytes()
    assert len(original) > page_limit
    manifest = json.loads((run / "manifest.json").read_bytes())
    _, verified = validate_raw_resource_provenance_with_resource_pages(manifest, run, source_run_id=run.name)
    assert verified["pull_requests"] == original
    processed = normalizer.process_run(run, tmp_path / "processed")
    assert (processed / "pull_requests.jsonl").read_bytes().count(b"\n") == 2

    path.write_bytes(original.replace(b"x", b"y", 1))
    assert path.stat().st_size == len(original)
    with pytest.raises(ResourceProvenanceError, match="page provenance cannot be verified"):
        validate_raw_resource_provenance_with_resource_pages(manifest, run, source_run_id=run.name)


def test_every_resource_snapshot_is_consumed_even_if_file_changes(tmp_path, monkeypatch):
    run, manifest = make_run(tmp_path)
    validate = normalizer.validate_raw_resource_provenance_with_resource_pages
    def replace_after_validation(*args, **kwargs):
        extension, data = validate(*args, **kwargs)
        assert set(data) == set(RESOURCES)
        for name in RESOURCES:
            (run / f'{name}.jsonl').write_bytes(b'not json\n')
        return extension, data
    monkeypatch.setattr(normalizer, 'validate_raw_resource_provenance_with_resource_pages', replace_after_validation)
    output = normalizer.process_run(run, tmp_path / 'processed')
    processed = json.loads((output / 'manifest.json').read_text(encoding='utf-8'))
    for name in RESOURCES:
        assert processed['resources'][name]['input_records'] == manifest['resources'][name]['written']
        assert 'invalid_json' not in processed['resources'][name]['invalid_reasons']


@pytest.mark.parametrize('resource', RESOURCES)
def test_each_resource_rejects_changed_output_or_in_progress_copy(tmp_path, resource):
    run, manifest = make_run(tmp_path)
    validate = lambda: validate_raw_resource_provenance_with_resource_pages(manifest, run, source_run_id=run.name)
    _, data = validate()
    assert data[resource] == (run / f'{resource}.jsonl').read_bytes()
    path = run / f'{resource}.jsonl'
    original = path.read_bytes()
    path.write_bytes(original + b'corrupted\n')
    with pytest.raises(ResourceProvenanceError):
        validate()
    path.write_bytes(original)
    (run / f'{resource}.pages.copy-in-progress').write_text('incomplete')
    with pytest.raises(ResourceProvenanceError):
        validate()


def test_schema2_rejects_missing_resource_or_unverified_entries(tmp_path):
    run, manifest = make_run(tmp_path)
    for mutation in ('missing', 'collected', 'scope', 'status'):
        bad = copy.deepcopy(manifest)
        if mutation == 'missing':
            del bad['resource_provenance']['resources']['issues']
        elif mutation == 'collected':
            bad['resource_provenance']['resources']['issues'] = {'source': 'collected'}
        elif mutation == 'scope':
            bad['resource_provenance']['resources']['issues']['request']['resource'] = 'releases'
        else:
            bad['resources']['issues']['reason'] = 'pagination_completion_unverified'
        with pytest.raises(ResourceProvenanceError):
            validate_raw_resource_provenance_with_resource_pages(bad, run, source_run_id=run.name)


def test_projected_provenance_checks_request_filters_even_with_a_matching_digest(tmp_path):
    _, manifest = make_run(tmp_path)
    extension = manifest['resource_provenance']
    validate_resource_provenance_extension(extension)
    issues = extension['resources']['issues']
    issues['request']['initial_url'] = issues['request']['initial_url'].replace('direction=asc', 'direction=desc')
    encoded = json.dumps(issues['request'], ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    issues['request_sha256'] = hashlib.sha256(encoded).hexdigest()
    with pytest.raises(ResourceProvenanceError, match='request filters or endpoint'):
        validate_resource_provenance_extension(extension)
