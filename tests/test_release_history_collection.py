import json
from urllib.parse import parse_qs, urlsplit

import pytest

from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.ingestion.github_client import GitHubApiError, GitHubClient
from project_health.processing.normalizer import ProcessingError, process_run
from test_ingestion import FakeClient
from test_platform_ingestion import FakeClient as PlatformClient, _config, _payload_key
from project_health.ingestion import platform_collector


def collect(tmp_path, releases):
    client = FakeClient({'commits': [], 'issues': [], 'pulls': [], 'contributors': [], 'releases': releases})
    req = CollectionRequest.from_strings(repo='octocat/Hello-World', since='2026-01-01', until='2026-01-31', output_dir=tmp_path)
    raw = RepositoryCollector(client).collect(req)
    return raw, json.loads((raw / 'manifest.json').read_bytes())


def test_unsorted_history_and_processed_binding(tmp_path):
    raw, manifest = collect(tmp_path / 'raw', [
        {'id': 1, 'published_at': '2025-01-01T00:00:00Z'},
        {'id': 2, 'published_at': '2026-01-15T01:00:00+01:00'},
        {'id': 3, 'published_at': '2026-01-16T00:00:00.123Z'},
        {'id': 4, 'draft': True},
        {'id': 5, 'published_at': '2999-01-01T00:00:00Z'},
    ])
    block = manifest['release_history']
    assert block['published_at'] == ['2025-01-01T00:00:00Z', '2026-01-15T00:00:00Z', '2026-01-16T00:00:00.123000Z']
    assert block['fetched'] == 5
    assert [json.loads(line)['id'] for line in (raw / 'releases.jsonl').read_bytes().splitlines()] == [2, 3]
    processed = process_run(raw, tmp_path / 'processed')
    assert json.loads((processed / 'manifest.json').read_bytes())['release_history'] == block
    (raw / 'releases.jsonl').write_text('{}\n')
    with pytest.raises(ProcessingError, match='resource provenance'):
        process_run(raw, tmp_path / 'altered')
    assert not (tmp_path / 'altered').exists()


@pytest.mark.parametrize('record', [
    {'id': 1, 'published_at': None, 'created_at': '2026-01-01T00:00:00Z'},
    {'id': 1, 'published_at': '2026-01-01T00:00:00'},
    {'published_at': '2026-01-01T00:00:00Z'},
])
def test_uncertain_release_withholds_evidence(tmp_path, record):
    _, manifest = collect(tmp_path, [record])
    assert 'release_history' not in manifest


def test_empty_and_duplicate_identity(tmp_path):
    raw, manifest = collect(tmp_path / 'empty', [])
    assert manifest['release_history']['published_at'] == []
    process_run(raw, tmp_path / 'processed')
    _, duplicate = collect(tmp_path / 'duplicate', [{'id': 1, 'published_at': '2026-01-01T00:00:00Z'}, {'id': 1, 'published_at': '2026-01-02T00:00:00Z'}])
    assert 'release_history' not in duplicate


@pytest.mark.parametrize('platform,field', [('gitee', 'published_at'), ('gitlab', 'released_at')])
def test_platform_release_field(tmp_path, monkeypatch, platform, field):
    PlatformClient.payloads, PlatformClient.page_payloads, PlatformClient.details = {}, {}, {}
    PlatformClient.failures, PlatformClient.page_counts, PlatformClient.requests = set(), {}, []
    monkeypatch.setattr(platform_collector, 'PlatformRestClient', PlatformClient)
    detail = {'id': 27, 'visibility': 'public', 'default_branch': 'main', 'issues_enabled': True}
    if platform == 'gitee':
        PlatformClient.details['repos/acme/demo'] = dict(detail, full_name='acme/demo', pull_requests_enabled=True)
        endpoint = 'repos/acme/demo/releases'
    else:
        PlatformClient.details['projects/acme%2Fdemo'] = dict(detail, path_with_namespace='acme/demo', merge_requests_enabled=True)
        endpoint = 'projects/27/releases'
    PlatformClient.payloads[_payload_key(endpoint, per_page=2, page=1)] = [{'id': 1, field: '2025-01-01T00:00:00Z'}]
    raw = platform_collector.collect_platform_repository(_config(tmp_path / 'raw', since='2026-01-01', until='2026-01-31'), platform=platform, instance_url='https://' + platform + '.com', repo='acme/demo', token='synthetic')
    manifest = json.loads((raw / 'manifest.json').read_bytes())
    assert manifest['release_history']['published_at'] == ['2025-01-01T00:00:00Z']
    processed = process_run(raw, tmp_path / 'processed')
    assert json.loads((processed / 'manifest.json').read_bytes())['release_history'] == manifest['release_history']


def test_invalid_history_hash_rejected(tmp_path):
    raw, manifest = collect(tmp_path / 'raw', [])
    manifest['release_history']['content_sha256'] = '0' * 64
    (raw / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(ProcessingError, match='release history'):
        process_run(raw, tmp_path / 'processed')


@pytest.mark.parametrize("page_limit", [1, 2])
def test_paginated_github_does_not_terminate_on_a_pre_window_release(tmp_path, monkeypatch, page_limit):
    client = GitHubClient(token="synthetic")
    seen_pages = []

    def response(url, **_):
        parsed = urlsplit(url)
        if parsed.path == "/repos/octocat/Hello-World":
            return {"id": 1296269, "full_name": "octocat/Hello-World", "private": False}, {}
        if not parsed.path.endswith("/releases"):
            return [], {}
        page = int(parse_qs(parsed.query).get("page", ["1"])[0])
        seen_pages.append(page)
        if page == 1:
            return [{"id": 1, "published_at": "2025-12-31T00:00:00Z"}], {
                "Link": '<https://api.github.com/repos/octocat/Hello-World/releases?per_page=100&page=2>; rel="next"',
            }
        return [{"id": 2, "published_at": "2026-01-06T00:00:00Z"}], {}

    monkeypatch.setattr(client, "_request_json", response)
    request = CollectionRequest.from_strings(
        repo="octocat/Hello-World", since="2026-01-01", until="2026-01-31",
        output_dir=tmp_path, max_pages=page_limit,
    )
    collector = RepositoryCollector(client)
    if page_limit == 1:
        with pytest.raises(GitHubApiError, match="pagination limit"):
            collector.collect(request)
        raw = collector.last_run_dir
        assert seen_pages == [1]
        assert "release_history" not in json.loads((raw / "manifest.json").read_bytes())
    else:
        raw = collector.collect(request)
        assert seen_pages == [1, 2]
        manifest = json.loads((raw / "manifest.json").read_bytes())
        assert manifest["release_history"]["pages"] == 2
        assert manifest["release_history"]["published_at"] == ["2025-12-31T00:00:00Z", "2026-01-06T00:00:00Z"]
        assert json.loads((raw / "releases.jsonl").read_bytes())["id"] == 2
