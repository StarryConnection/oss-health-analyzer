import json
from datetime import date
from pathlib import Path
import pytest
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.ingestion.github_client import GitHubApiError, GitHubClient


def commit(n, *, author="2024-01-02T00:00:00Z", committer="2024-01-02T00:00:00Z"):
    return {"sha": f"{n:040x}", "commit": {"author": {"date": author}, "committer": {"date": committer}}}


class Client(GitHubClient):
    def __init__(self, pages, repo_id=42, private=False, token=None):
        super().__init__(token=token)
        self.pages, self.repo_id, self.private, self.calls = pages, repo_id, private, []
    def get_json(self, path):
        return {"id": self.repo_id, "full_name": "owner/repo", "private": self.private}
    def _request_json(self, url, *, opener=None):
        self.calls.append(url)
        value = self.pages.pop(0)
        if isinstance(value, Exception):
            raise value
        records, nxt = value
        return records, ({"Link": f'<{url}&page=2>; rel="next"'} if nxt else {})
    def paginate(self, *args, **kwargs):
        if kwargs.get("on_page") is not None:
            kwargs["on_page"](1)
        return iter([])


def req(tmp):
    return CollectionRequest("owner/repo", date(2024, 1, 1), date(2024, 1, 31), tmp, per_page=2)


def test_interruption_and_resumption_preserve_page_provenance(tmp_path):
    first = RepositoryCollector(Client([([commit(1), commit(2)], True), GitHubApiError("offline")]))
    with pytest.raises(GitHubApiError):
        first.collect(req(tmp_path), public_commit_pages=True)
    run_a = first.last_run_dir
    old = json.loads((run_a / "commits.pages.index.json").read_text())
    second_client = Client([([commit(2), commit(3)], False)])
    run_b = RepositoryCollector(second_client).collect(req(tmp_path), public_commit_pages=True, resume_commit_run=run_a)
    output = [json.loads(x) for x in (run_b / "commits.jsonl").read_text().splitlines()]
    assert [row["sha"] for row in output] == [commit(n)["sha"] for n in (1, 2, 3)]
    assert len(second_client.calls) == 1 and "page=2" in second_client.calls[0]
    manifest = json.loads((run_b / "manifest.json").read_text())
    assert manifest["status"] == "page_resume_pending_provenance"
    proof = manifest["resource_provenance"]["resources"]["commits"]
    assert proof["source"] == "page_resumed" and proof["page_count"] == 2
    assert proof["source_run_id"] == run_a.name
    old_page = json.loads((run_a / old["state"]["pages"][0]["name"]).read_text())
    new = json.loads((run_b / "commits.pages.index.json").read_text())
    new_page = json.loads((run_b / new["state"]["pages"][0]["name"]).read_text())
    assert new_page == old_page
    run_c = RepositoryCollector(Client([])).collect(req(tmp_path), public_commit_pages=True, resume_commit_run=run_b)
    assert (run_c / "commits.jsonl").read_bytes() == (run_b / "commits.jsonl").read_bytes()


@pytest.mark.parametrize("kwargs", [{"private": True}, {"private": None}, {"token": "secret"}])
def test_rejects_nonanonymous_or_unverified_public(tmp_path, kwargs):
    with pytest.raises((ValueError, GitHubApiError)):
        RepositoryCollector(Client([], **kwargs)).collect(req(tmp_path), public_commit_pages=True)


def test_changed_identity_fails_closed(tmp_path):
    first = RepositoryCollector(Client([([commit(1)], True), GitHubApiError("offline")]))
    with pytest.raises(GitHubApiError):
        first.collect(req(tmp_path), public_commit_pages=True)
    with pytest.raises(ValueError):
        RepositoryCollector(Client([], repo_id=43)).collect(req(tmp_path), public_commit_pages=True, resume_commit_run=first.last_run_dir)


def test_conflicting_duplicate_sha_fails_closed(tmp_path):
    changed = commit(1)
    changed['message'] = 'different'
    worker = RepositoryCollector(Client([([commit(1), changed], False)]))
    with pytest.raises(ValueError, match='conflicting'):
        worker.collect(req(tmp_path), public_commit_pages=True)
    assert json.loads((worker.last_run_dir / 'manifest.json').read_text())['status'] == 'failed'
    assert not (worker.last_run_dir / 'commits.jsonl').exists()


def test_page_limit_and_old_default(tmp_path):
    from dataclasses import replace
    request = replace(req(tmp_path), max_pages=1)
    worker = RepositoryCollector(Client([([commit(1)], True)]))
    with pytest.raises(GitHubApiError, match='limit'):
        worker.collect(request, public_commit_pages=True)
    assert json.loads((worker.last_run_dir / 'manifest.json').read_text())['status'] == 'failed'
    normal = RepositoryCollector(Client([])).collect(req(tmp_path))
    assert json.loads((normal / 'manifest.json').read_text())['status'] == 'success'
    assert not list(normal.glob('commits.page*'))


def test_changed_window_and_tampered_page_rejected(tmp_path):
    from dataclasses import replace
    worker = RepositoryCollector(Client([([commit(1)], True), GitHubApiError('offline')]))
    with pytest.raises(GitHubApiError):
        worker.collect(req(tmp_path), public_commit_pages=True)
    source = worker.last_run_dir
    changed = replace(req(tmp_path), until=date(2024, 1, 30))
    with pytest.raises(ValueError):
        RepositoryCollector(Client([])).collect(changed, public_commit_pages=True, resume_commit_run=source)
    page = next(source.glob('commits.page-*.json'))
    page.write_text('{}', encoding='utf-8')
    with pytest.raises(ValueError, match='digest'):
        RepositoryCollector(Client([])).collect(req(tmp_path), public_commit_pages=True, resume_commit_run=source)


def test_multigeneration_interrupted_resume_retains_origins(tmp_path):
    class MultiClient(Client):
        def _request_json(self, url, *, opener=None):
            self.calls.append(url)
            value = self.pages.pop(0)
            if isinstance(value, Exception):
                raise value
            records, nxt = value
            next_url = url.replace('&page=2', '&page=3') if '&page=2' in url else url + '&page=2'
            return records, ({'Link': f'<{next_url}>; rel="next"'} if nxt else {})
    a = RepositoryCollector(MultiClient([([commit(1)], True), GitHubApiError('A interrupted')]))
    with pytest.raises(GitHubApiError):
        a.collect(req(tmp_path), public_commit_pages=True)
    b = RepositoryCollector(MultiClient([([commit(2)], True), GitHubApiError('B interrupted')]))
    with pytest.raises(GitHubApiError):
        b.collect(req(tmp_path), public_commit_pages=True, resume_commit_run=a.last_run_dir)
    client = MultiClient([([commit(3)], False)])
    c = RepositoryCollector(client).collect(req(tmp_path), public_commit_pages=True, resume_commit_run=b.last_run_dir)
    assert len(client.calls) == 1 and 'page=3' in client.calls[0]
    proof = json.loads((c / 'manifest.json').read_text())['resource_provenance']['resources']['commits']
    assert proof['page_count'] == 3 and len(proof['origin_run_ids']) == 3
    assert len((c / 'commits.jsonl').read_text().splitlines()) == 3



def test_real_resume_stays_blocked_from_normalization(tmp_path):
    from project_health.processing.normalizer import process_run, ProcessingError
    worker = RepositoryCollector(Client([([commit(1)], True), GitHubApiError("offline")]))
    with pytest.raises(GitHubApiError):
        worker.collect(req(tmp_path), public_commit_pages=True)
    raw = RepositoryCollector(Client([([commit(2)], False)])).collect(
        req(tmp_path), public_commit_pages=True, resume_commit_run=worker.last_run_dir)
    assert json.loads((raw / "manifest.json").read_text())["status"] == "page_resume_pending_provenance"
    with pytest.raises(ProcessingError, match="status"):
        process_run(raw, tmp_path / "processed")
    # Even an altered success marker cannot turn partial pagination into v1 metrics.
    path = raw / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["status"] = "success"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ProcessingError, match="pending partial-metrics"):
        process_run(raw, tmp_path / "processed")
    assert not (tmp_path / "processed").exists()


def test_page_resumed_source_cannot_be_laundered_by_reuse_proof():
    from test_resource_reuse import _request, _manifest, _evaluate
    request = _request(platform='github', path='owner/repo', branch=None)
    source = _manifest(request, resource='commits')
    source['resource_provenance'] = {'schema_version': 1, 'resources': {'commits': {'source': 'page_resumed'}}}
    decision = _evaluate(source, target=request, resource='commits')
    assert decision['eligible'] is False
    assert decision['reason_code'] == 'page_resumed_not_reusable'


def test_pending_real_raw_provenance_rejects_tamper_and_collected_spoof(tmp_path):
    from project_health.analytics.resource_provenance import validate_raw_resource_provenance_with_pages, ResourceProvenanceError
    raw = RepositoryCollector(Client([([commit(1)], False)])).collect(req(tmp_path), public_commit_pages=True)
    manifest = json.loads((raw / 'manifest.json').read_text())
    _, verified = validate_raw_resource_provenance_with_pages(manifest, raw, source_run_id=raw.name)
    assert verified == (raw / 'commits.jsonl').read_bytes()
    manifest['resource_provenance']['resources']['commits'] = {'source': 'collected'}
    with pytest.raises(ResourceProvenanceError):
        validate_raw_resource_provenance_with_pages(manifest, raw, source_run_id=raw.name)
    manifest = json.loads((raw / 'manifest.json').read_text())
    page = next(raw.glob('commits.page-*.json'))
    page.write_text('{}', encoding='utf-8')
    with pytest.raises(ResourceProvenanceError):
        validate_raw_resource_provenance_with_pages(manifest, raw, source_run_id=raw.name)


def test_ordinary_retry_after_page_source_remains_normalizable(tmp_path):
    from project_health.processing.normalizer import process_run
    source = RepositoryCollector(Client([([commit(1)], False)])).collect(req(tmp_path), public_commit_pages=True)
    target = RepositoryCollector(Client([])).collect(req(tmp_path), reuse_source_run=source)
    manifest = json.loads((target / 'manifest.json').read_text())
    assert manifest['status'] == 'success'
    assert manifest['resource_provenance']['resources']['commits'] == {
        'source': 'collected', 'reason_code': 'page_resumed_not_reusable'}
    processed = process_run(target, tmp_path / 'processed-retry')
    assert json.loads((processed / 'manifest.json').read_text())['status'] == 'success'
