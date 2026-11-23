import base64
import hashlib
import json

import pytest

from project_health.ingestion.resource_reuse import build_request_descriptor, build_resource_proof
from project_health.platforms import DEFAULT_URLS, repository_identity
from project_health.storage.monthly_partitions import PartitionError
from project_health.storage.raw_monthly_partitions import create_raw_monthly_projection, read_raw_partition, reconstruct_raw_file


def make_source(tmp_path, body, platform='github', resource='issues'):
    source = tmp_path / 'source'
    source.mkdir()
    instance = DEFAULT_URLS[platform]
    identity = repository_identity(platform, instance, 41, 'group/project', 'public')
    api = 'https://api.github.com' if platform == 'github' else instance + ('/api/v5' if platform == 'gitee' else '/api/v4')
    desc = build_request_descriptor(platform=platform, instance_url=instance, repository_identity=identity, since='2026-01-01', until='2026-02-28', branch=None, api_url=api, per_page=50, max_pages=20, format_version=1 if platform == 'github' else 2)
    manifest = {'repo': 'group/project', 'api_url': api, 'since': desc['since'], 'until': desc['until'], 'resources': {resource: {'written': sum(bool(line.strip()) for line in body.splitlines())}}, 'resource_reuse': {'schema_version': 1, 'request': desc}}
    manifest['resource_reuse']['resources'] = {resource: build_resource_proof(desc, resource, sha256=hashlib.sha256(body).hexdigest(), byte_count=len(body), record_count=body.count(b'\n'), snapshot_at='2026-03-01T00:00:00Z')}
    if platform != 'github':
        if resource == 'commits':
            manifest['resources'][resource]['time_field'] = 'committed_date' if platform == 'gitlab' else 'commit.committer.date'
        manifest.update(repository_identity=identity, commit_time_basis='committed_at')
    raw_manifest = json.dumps(manifest).encode() + b'\n'
    (source / 'manifest.json').write_bytes(raw_manifest)
    (source / (resource + '.jsonl')).write_bytes(body)
    return source, raw_manifest


def test_lossless_months_and_tamper(tmp_path):
    body = b'{"created_at":"2026-02-01T01:00:00+02:00"}\r\n\n{"created_at":"2026-02-01T00:00:00"}\n{"created_at":"2026-02-01T00:00:00Z"}\n'
    source, manifest = make_source(tmp_path, body)
    target = create_raw_monthly_projection(source, tmp_path / 'projection')
    assert reconstruct_raw_file(target, 'issues') == body
    assert reconstruct_raw_file(target, 'manifest') == manifest
    rows = read_raw_partition(target, 'issues', month='2026-01')
    assert rows[0]['line'] == 1 and base64.b64decode(rows[0]['base64']).endswith(b'\r\n')
    assert [r['line'] for r in read_raw_partition(target, 'issues', group='unassigned')] == [2, 3]
    path = target / 'months/2026-01/issues.jsonl'
    path.write_bytes(b'altered\n')
    with pytest.raises(PartitionError):
        reconstruct_raw_file(target, 'issues')


def test_expected_run_identity_checked_before_raw_projection(tmp_path):
    source, _ = make_source(tmp_path, b'{"created_at":"2026-01-01T00:00:00Z"}\n')
    for name, expected in [
        ('wrong-repo', {'expected_repo': 'other/project', 'expected_run_id': 'source'}),
        ('wrong-run', {'expected_repo': 'group/project', 'expected_run_id': 'another-run'}),
        ('unbound-run', {'expected_repo': 'group/project'}),
    ]:
        with pytest.raises(PartitionError):
            create_raw_monthly_projection(source, tmp_path / name, **expected)
        assert not (tmp_path / name).exists()
    target = create_raw_monthly_projection(source, tmp_path / 'correct',
                                           expected_repo='group/project', expected_run_id='source')
    assert reconstruct_raw_file(target, 'issues') == (source / 'issues.jsonl').read_bytes()


def test_expected_platform_identity_checked_from_raw_manifest(tmp_path):
    source, _ = make_source(tmp_path, b'{"created_at":"2026-01-01T00:00:00Z"}\n', platform='gitee')
    manifest_path = source / 'manifest.json'
    manifest = json.loads(manifest_path.read_bytes())
    manifest['schema_version'] = 2
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    identity = manifest['repository_identity']
    other = repository_identity('gitee', DEFAULT_URLS['gitee'], 42, 'group/project', 'public')
    with pytest.raises(PartitionError):
        create_raw_monthly_projection(source, tmp_path / 'wrong', expected_repo='group/project',
                                      expected_run_id='source', expected_repository_identity=other)
    assert not (tmp_path / 'wrong').exists()
    target = create_raw_monthly_projection(source, tmp_path / 'correct', expected_repo='group/project',
                                            expected_run_id='source', expected_repository_identity=identity)
    assert reconstruct_raw_file(target, 'issues') == (source / 'issues.jsonl').read_bytes()


def test_unknown_and_snapshot(tmp_path):
    body = b'{"login":"one"}\n\n'
    source, _ = make_source(tmp_path, body, resource='contributors')
    target = create_raw_monthly_projection(source, tmp_path / 'known')
    assert len(read_raw_partition(target, 'contributors', group='snapshot')) == 2
    manifest = json.loads((source / 'manifest.json').read_bytes())
    del manifest['resource_reuse']
    (source / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    unknown = create_raw_monthly_projection(source, tmp_path / 'unknown')
    assert len(read_raw_partition(unknown, 'contributors', group='unassigned')) == 2
    assert json.loads((unknown / 'projection.json').read_bytes())['origin_authenticated'] is False


def test_truncation_and_destination_collision(tmp_path):
    source, _ = make_source(tmp_path, b'{"created_at":"2026-01-01T00:00:00Z"}')
    with pytest.raises(PartitionError):
        create_raw_monthly_projection(source, tmp_path / 'bad')
    (tmp_path / 'exists').mkdir()
    with pytest.raises(PartitionError):
        create_raw_monthly_projection(source, tmp_path / 'exists')


@pytest.mark.parametrize(("platform", "expected"), [("github", "2026-01"), ("gitee", "2026-02"), ("gitlab", None)])
def test_platform_commit_basis(tmp_path, platform, expected):
    body = b'{"commit":{"author":{"date":"2026-01-01T00:00:00Z"},"committer":{"date":"2026-02-01T00:00:00Z"}},"committed_date":"2026-03-01T00:00:00Z"}\n'
    source, _ = make_source(tmp_path, body, platform=platform, resource='commits')
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    if expected is None:
        assert len(read_raw_partition(target, 'commits', group='unassigned')) == 1
    else:
        assert len(read_raw_partition(target, 'commits', month=expected)) == 1
    for month in {'2026-01', '2026-02', '2026-03'} - {expected}:
        assert read_raw_partition(target, 'commits', month=month) == []


def test_invalid_first_timestamp_does_not_fall_back(tmp_path):
    body = b'{"commit":{"author":{"date":"invalid"},"committer":{"date":"2026-02-01T00:00:00Z"}}}\n'
    source, _ = make_source(tmp_path, body, resource='commits')
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    assert len(read_raw_partition(target, 'commits', group='unassigned')) == 1
    assert not read_raw_partition(target, 'commits', month='2026-02')


def test_manifest_collision_never_truncates(tmp_path, monkeypatch):
    source, _ = make_source(tmp_path, b'{"id":1}\n')
    target = tmp_path / 'result'
    original_open = type(target).open
    def race(path, mode='r', *args, **kwargs):
        if path.name == 'manifest.json' and path.parent.name.startswith('.raw-projection-') and mode == 'xb':
            with original_open(path, 'xb') as existing:
                existing.write(b'pre-existing')
        return original_open(path, mode, *args, **kwargs)
    monkeypatch.setattr(type(target), 'open', race)
    with pytest.raises(FileExistsError):
        create_raw_monthly_projection(source, target)
    stages = list(tmp_path.glob('.raw-projection-*'))
    assert len(stages) == 1
    assert (stages[0] / 'manifest.json').read_bytes() == b'pre-existing'
    assert not target.exists()


def test_proof_tamper_and_missing_proof(tmp_path):
    body = b'{"created_at":"2026-01-01T00:00:00Z"}\n'
    source, _ = make_source(tmp_path, body)
    (source / 'issues.jsonl').write_bytes(body.replace(b'2026-01', b'2026-02'))
    with pytest.raises(PartitionError, match='proof mismatch'):
        create_raw_monthly_projection(source, tmp_path / 'tampered')
    manifest_path = source / 'manifest.json'
    manifest = json.loads(manifest_path.read_bytes())
    manifest['resource_reuse']['resources'] = {}
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    target = create_raw_monthly_projection(source, tmp_path / 'unproven')
    assert len(read_raw_partition(target, 'issues', group='unassigned')) == 1


def test_gitlab_declared_time_without_nested_conflict(tmp_path):
    source, _ = make_source(tmp_path, b'{"committed_date":"2026-03-01T00:00:00Z"}\n', platform='gitlab', resource='commits')
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    assert len(read_raw_partition(target, 'commits', month='2026-03')) == 1


@pytest.mark.parametrize('mutation', ['repo', 'api_url', 'schema_version'])
def test_conflicting_contract_is_rejected(tmp_path, mutation):
    body = b'{"created_at":"2026-01-01T00:00:00Z"}\n'
    source, _ = make_source(tmp_path, body)
    path = source / 'manifest.json'
    manifest = json.loads(path.read_bytes())
    if mutation == 'schema_version':
        manifest['resource_reuse']['schema_version'] = 999
    else:
        manifest[mutation] = 'contradiction'
        (source / 'issues.jsonl').write_bytes(body.replace(b'2026-01', b'2026-02'))
    path.write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(PartitionError):
        create_raw_monthly_projection(source, tmp_path / 'result')
    assert not (tmp_path / 'result' / 'projection.json').exists()


def test_conflicting_commit_time_field_is_unassigned(tmp_path):
    source, _ = make_source(tmp_path, b'{"committed_date":"2026-03-01T00:00:00Z"}\n', platform='gitlab', resource='commits')
    manifest_path = source / 'manifest.json'
    manifest = json.loads(manifest_path.read_bytes())
    manifest['resources']['commits']['time_field'] = 'commit.committer.date'
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    assert len(read_raw_partition(target, 'commits', group='unassigned')) == 1
    assert not read_raw_partition(target, 'commits', month='2026-03')


def test_write_failure_leaves_stage_and_allows_retry(tmp_path, monkeypatch):
    source, _ = make_source(tmp_path, b'{"id":1}\n')
    target = tmp_path / 'result'
    original_open = type(target).open
    def fail_once(path, mode='r', *args, **kwargs):
        if path.name == 'projection.json' and mode == 'xb':
            raise OSError('injected write failure')
        return original_open(path, mode, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(type(target), 'open', fail_once)
        with pytest.raises(OSError):
            create_raw_monthly_projection(source, target)
    stages = list(tmp_path.glob('.raw-projection-*'))
    assert len(stages) == 1 and not target.exists()
    assert create_raw_monthly_projection(source, target) == target
    assert reconstruct_raw_file(target, 'issues') == b'{"id":1}\n'
    assert stages[0].is_dir()


def test_publish_race_does_not_replace_empty_directory(tmp_path, monkeypatch):
    from project_health.storage import raw_monthly_partitions as raw
    source, _ = make_source(tmp_path, b'{"id":1}\n')
    target = tmp_path / 'result'
    publish = raw._publish_directory_without_replace
    def race(stage, destination):
        destination.mkdir()
        return publish(stage, destination)
    monkeypatch.setattr(raw, '_publish_directory_without_replace', race)
    with pytest.raises(PartitionError, match='already exists'):
        create_raw_monthly_projection(source, target)
    assert target.is_dir() and list(target.iterdir()) == []
    assert len(list(tmp_path.glob('.raw-projection-*'))) == 1


@pytest.mark.parametrize('written', [0, None, 1])
def test_proven_missing_resource_fails(tmp_path, written):
    source, _ = make_source(tmp_path, b'')
    (source / 'issues.jsonl').unlink()
    path = source / 'manifest.json'
    manifest = json.loads(path.read_bytes())
    if written is None:
        del manifest['resources']['issues']['written']
    else:
        manifest['resources']['issues']['written'] = written
    path.write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(PartitionError):
        create_raw_monthly_projection(source, tmp_path / 'result')


def test_undeclared_selected_partition_fails(tmp_path):
    source, _ = make_source(tmp_path, b'{"created_at":"2026-01-01T00:00:00Z"}\n')
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    path = target / 'months/2026-02/issues.jsonl'
    path.parent.mkdir(parents=True)
    path.write_bytes(b'{"id":1}\n')
    with pytest.raises(PartitionError, match='undeclared'):
        read_raw_partition(target, 'issues', month='2026-02')


def test_altered_partition_and_index_conflict_with_manifest_proof(tmp_path):
    body = b'{"created_at":"2026-01-01T00:00:00Z"}\n'
    source, _ = make_source(tmp_path, body)
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    altered = body.replace(b'01T00', b'02T00')
    (target / 'months/2026-01/issues.jsonl').write_bytes(altered)
    index_path = target / 'projection.json'
    index = json.loads(index_path.read_bytes())
    digest = hashlib.sha256(altered).hexdigest()
    index['resources']['issues']['sha256'] = digest
    index['resources']['issues']['files']['months/2026-01']['sha256'] = digest
    index_path.write_text(json.dumps(index), encoding='utf-8')
    with pytest.raises(PartitionError):
        reconstruct_raw_file(target, 'issues')


def test_real_github_collector_fixture_projection(tmp_path):
    from test_ingestion import FakeClient
    from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
    payloads = {
        'commits': [{'sha': 'a', 'commit': {'author': {'date': '2026-01-31T22:00:00Z'},
                                          'committer': {'date': '2026-01-31T23:30:00-02:00'}}}],
        'issues': [{'number': 1, 'created_at': '2026-01-05T12:00:00Z'}],
        'pulls': [], 'contributors': [{'login': 'octocat', 'contributions': 1}], 'releases': [],
    }
    request = CollectionRequest.from_strings(repo='octocat/Hello-World', since='2026-01-01', until='2026-02-28', output_dir=tmp_path / 'runs')
    source = RepositoryCollector(FakeClient(payloads)).collect(request)
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    assert len(read_raw_partition(target, 'commits', month='2026-02')) == 1
    assert len(read_raw_partition(target, 'issues', month='2026-01')) == 1
    assert len(read_raw_partition(target, 'contributors', group='snapshot')) == 1
    for name in ('commits', 'issues', 'pull_requests', 'contributors', 'releases'):
        assert reconstruct_raw_file(target, name) == (source / (name + '.jsonl')).read_bytes()
    assert reconstruct_raw_file(target, 'manifest') == (source / 'manifest.json').read_bytes()


@pytest.mark.parametrize('limit', ['rows', 'index'])
def test_limits_fail_before_publication(tmp_path, monkeypatch, limit):
    from project_health.storage import raw_monthly_partitions as raw
    source, _ = make_source(tmp_path, b'{"id":1}\n{"id":2}\n')
    monkeypatch.setattr(raw, '_MAX_ROWS' if limit == 'rows' else '_INDEX_LIMIT', 1)
    target = tmp_path / 'result'
    with pytest.raises(PartitionError, match='limit exceeded'):
        create_raw_monthly_projection(source, target)
    assert not target.exists()
    assert len(list(tmp_path.glob('.raw-projection-*'))) == 1


def test_moved_line_with_intact_source_hash_is_rejected(tmp_path):
    body = b'{"created_at":"2026-01-01T00:00:00Z"}\n'
    source, _ = make_source(tmp_path, body)
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    old_path = target / 'months/2026-01/issues.jsonl'
    new_path = target / 'months/2026-02/issues.jsonl'
    new_path.parent.mkdir(parents=True)
    old_path.rename(new_path)
    index_path = target / 'projection.json'
    index = json.loads(index_path.read_bytes())
    entry = index['resources']['issues']
    entry['files']['months/2026-02'] = entry['files'].pop('months/2026-01')
    entry['order'][0][0] = 'months/2026-02'
    index_path.write_text(json.dumps(index), encoding='utf-8')
    with pytest.raises(PartitionError):
        reconstruct_raw_file(target, 'issues')


@pytest.mark.parametrize('case', ['rows', 'total_limit', 'part_limit', 'sum_mismatch', 'bool_entry', 'bool_part', 'negative_part'])
def test_read_rejects_limits_before_partition_io(tmp_path, monkeypatch, case):
    from project_health.storage import raw_monthly_partitions as raw
    body = b'{"created_at":"2026-01-01T00:00:00Z"}\n'
    source, _ = make_source(tmp_path, body)
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    index_path = target / 'projection.json'
    index = json.loads(index_path.read_bytes())
    entry = index['resources']['issues']
    part = entry['files']['months/2026-01']
    if case == 'rows':
        monkeypatch.setattr(raw, '_MAX_ROWS', 0)
    elif case == 'total_limit':
        monkeypatch.setattr(raw, '_RESOURCE_LIMIT', len(body) - 1)
    elif case == 'part_limit':
        monkeypatch.setattr(raw, '_LIMIT', len(body) - 1)
    elif case == 'sum_mismatch':
        entry['bytes'] += 1
    elif case == 'bool_entry':
        entry['bytes'] = True
    elif case == 'bool_part':
        part['bytes'] = True
    else:
        part['bytes'] = -1
    index_path.write_text(json.dumps(index), encoding='utf-8')
    real_read = raw._read
    def checked_read(path, max_bytes=raw._LIMIT):
        if path.name == 'issues.jsonl':
            pytest.fail('partition was read before index limits were checked')
        return real_read(path, max_bytes)
    monkeypatch.setattr(raw, '_read', checked_read)
    with pytest.raises(PartitionError):
        reconstruct_raw_file(target, 'issues')


def test_read_exact_limit_and_oversized_partition(tmp_path, monkeypatch):
    from project_health.storage import raw_monthly_partitions as raw
    body = b'{"created_at":"2026-01-01T00:00:00Z"}\n'
    source, _ = make_source(tmp_path, body)
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    monkeypatch.setattr(raw, '_LIMIT', len(body))
    assert reconstruct_raw_file(target, 'issues') == body
    path = target / 'months/2026-01/issues.jsonl'
    path.write_bytes(body + b'extra')
    with pytest.raises(PartitionError):
        reconstruct_raw_file(target, 'issues')


def test_project_resource_larger_than_its_individual_months(tmp_path, monkeypatch):
    from project_health.storage import raw_monthly_partitions as raw

    jan = b'{"created_at":"2026-01-01T00:00:00Z"}\n'
    feb = b'{"created_at":"2026-02-01T00:00:00Z"}\n'
    body = jan + feb + jan
    source, _ = make_source(tmp_path, body)
    monkeypatch.setattr(raw, '_LIMIT', 2 * len(jan))
    monkeypatch.setattr(raw, '_RESOURCE_LIMIT', len(body))
    target = create_raw_monthly_projection(source, tmp_path / 'valid')

    assert reconstruct_raw_file(target, 'issues') == body
    january = read_raw_partition(target, 'issues', month='2026-01')
    assert [row['line'] for row in january] == [1, 3]
    assert [base64.b64decode(row['base64']) for row in january] == [jan, jan]
    assert (target / 'months/2026-01/issues.jsonl').read_bytes() == jan + jan

    monkeypatch.setattr(raw, '_LIMIT', 2 * len(jan) - 1)
    with pytest.raises(PartitionError, match='partition byte limit exceeded'):
        create_raw_monthly_projection(source, tmp_path / 'oversized-month')
    assert not (tmp_path / 'oversized-month').exists()

    monkeypatch.setattr(raw, '_RESOURCE_LIMIT', len(body) - 1)
    with pytest.raises(PartitionError, match='resource byte limit exceeded'):
        create_raw_monthly_projection(source, tmp_path / 'oversized-resource')
    assert not (tmp_path / 'oversized-resource').exists()


def test_new_projection_rejects_source_change_while_streaming(tmp_path, monkeypatch):
    from project_health.storage import raw_monthly_partitions as raw

    original_bucket = raw._bucket
    source, _ = make_source(tmp_path, b'{"created_at":"2026-01-01T00:00:00Z"}\n')

    def change_source(*args):
        with (source / 'issues.jsonl').open('ab') as changed:
            changed.write(b'\n')
        return original_bucket(*args)

    monkeypatch.setattr(raw, '_bucket', change_source)
    with pytest.raises(PartitionError, match='source changed'):
        create_raw_monthly_projection(source, tmp_path / 'changed')
    assert not (tmp_path / 'changed').exists()


@pytest.mark.parametrize('field,value', [('version', True), ('origin_authenticated', True), ('coverage', 'complete'), ('platform', 'gitlab'), ('commit_time_basis', 'committed_at')])
def test_index_source_assertions_must_match(tmp_path, field, value):
    source, _ = make_source(tmp_path, b'{"id":1}\n')
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    path = target / 'projection.json'
    index = json.loads(path.read_bytes())
    index[field] = value
    path.write_text(json.dumps(index), encoding='utf-8')
    with pytest.raises(PartitionError):
        reconstruct_raw_file(target, 'issues')


@pytest.mark.parametrize('value', [False, 1, None])
def test_proof_flag_must_match_manifest(tmp_path, value):
    source, _ = make_source(tmp_path, b'{"id":1}\n')
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    path = target / 'projection.json'
    index = json.loads(path.read_bytes())
    index['resources']['issues']['proof_validated'] = value
    path.write_text(json.dumps(index), encoding='utf-8')
    with pytest.raises(PartitionError):
        reconstruct_raw_file(target, 'issues')


def test_empty_partition_or_excess_file_count_rejected(tmp_path):
    source, _ = make_source(tmp_path, b'')
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    assert reconstruct_raw_file(target, 'issues') == b''
    path = target / 'projection.json'
    index = json.loads(path.read_bytes())
    index['resources']['issues']['files']['unassigned'] = {'bytes': 0, 'sha256': hashlib.sha256(b'').hexdigest()}
    path.write_text(json.dumps(index), encoding='utf-8')
    with pytest.raises(PartitionError):
        reconstruct_raw_file(target, 'issues')


def test_index_size_enforced_before_parse(tmp_path, monkeypatch):
    from project_health.storage import raw_monthly_partitions as raw
    source, _ = make_source(tmp_path, b'{"id":1}\n')
    target = create_raw_monthly_projection(source, tmp_path / 'result')
    monkeypatch.setattr(raw, '_INDEX_LIMIT', 1)
    with pytest.raises(PartitionError):
        reconstruct_raw_file(target, 'issues')
