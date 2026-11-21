import hashlib
import copy
from contextlib import contextmanager

import pytest

from project_health.storage import mysql_monthly_store as store


def catalog_for(path, data):
    files = {name: {'size': 0, 'sha256': hashlib.sha256(b'').hexdigest()} for name in store._REQUIRED}
    files[path] = {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
    return {'schema_version': 1, 'repository_key': 'github-legacy-' + 'a' * 64,
            'repo': 'owner/repo', 'source_run_id': 'run-1', 'repository_identity': None,
            'coverage': {'periods': [], 'resources': {name: {'status': 'unknown'} for name in store.RESOURCE_FILENAMES}}, 'files': files}


def test_catalog_and_paths():
    path = 'raw/months/2026-01/commits.jsonl'
    catalog = catalog_for(path, b'')
    assert store._catalog(catalog)[0] == catalog
    for bad in ({}, {'periods': [{'period': '2026-01', 'status': [], 'window_status': 'full'}], 'resources': catalog['coverage']['resources']}):
        with pytest.raises(store.MySQLStoreError):
            store._catalog({**catalog, 'coverage': bad})
    with pytest.raises(store.MySQLStoreError):
        store._catalog({**catalog, 'files': {path: catalog['files'][path]}})
    assert store._location(path) == ('monthly_raw', '2026-01-01')
    for path in ('raw/months/2026-13/commits.jsonl', 'raw/months/2026-01/contributors.jsonl',
                 'raw/../manifest.json', 'raw/snapshot/commits.jsonl', 'metrics/months/0000-01/metrics.jsonl'):
        with pytest.raises(store.MySQLStoreError):
            store._location(path)


def test_chunks_enforce_order_and_fingerprint():
    data = b'a' * store._CHUNK + b'b'
    info = {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
    assert store._checked_bytes([(0, data[:-1]), (1, data[-1:])], info) == data
    assert store._checked_bytes(iter([(0, data[:-1]), (1, data[-1:])]), info, collect=False) is None
    for rows in ([], [(1, data)], [(0, b'a'), (1, b'b')], [(0, data[:-1]), (2, data[-1:])]):
        with pytest.raises(store.MySQLStoreError, match='corrupt'):
            store._checked_bytes(rows, info)


def test_partition_contract_rejects_wrong_method_and_boundary():
    class Cursor:
        def __init__(self, method, boundary):
            self.method, self.boundary = method, boundary

        def execute(self, _sql, _args):
            pass

        def __iter__(self):
            return iter([('p100001', self.method, '`month_start`', self.boundary)])

    assert store._partitions(Cursor('LIST COLUMNS', "'1000-01-01'"))['monthly_raw'] == {'1000-01-01'}
    for method, boundary in [('RANGE COLUMNS', "'1000-01-01'"), ('LIST COLUMNS', "'1000-02-01'")]:
        with pytest.raises(store.MySQLStoreError):
            store._partitions(Cursor(method, boundary))


def test_import_rolls_back_failed_file_and_retries(tmp_path, monkeypatch):
    class Connection:
        def __init__(self):
            self.runs, self.chunks = {}, {}
            self.partitions = {table: {'1000-01-01'} for table in store._TABLES}

        def cursor(self, *, prepared=False):
            self.prepared = prepared
            return self

        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.prepared = False

        def execute(self, sql, args=()):
            sql = ' '.join(sql.split())
            if sql.startswith('INSERT INTO'):
                assert self.prepared
            if sql.startswith(('SELECT GET_LOCK', 'SELECT RELEASE_LOCK')):
                self.result = (1,)
            elif sql.startswith('SELECT MAX(version)'):
                self.result = (1,)
            elif sql.startswith('SELECT PARTITION_NAME'):
                self.result = [('p' + month[:7].replace('-', ''), 'LIST COLUMNS', '`month_start`', "'" + month + "'") for month in self.partitions[args[0]]]
            elif sql.startswith('ALTER TABLE'):
                self.partitions[sql.split()[2]].add(sql.split("'")[1])
            elif sql.startswith('SELECT catalog_json'):
                self.result = self.runs.get(args)
            elif sql.startswith('INSERT INTO monthly_runs'):
                self.runs[args[:2]] = args[2:]
            elif sql.startswith('INSERT INTO monthly_raw'):
                self.chunks.setdefault(('monthly_raw', *args[:4]), []).append((args[4], args[5]))
            elif sql.startswith('INSERT INTO monthly_aux'):
                self.chunks.setdefault(('monthly_aux', *args[:3]), []).append((args[3], args[4]))
            elif sql.startswith('SELECT chunk_no'):
                table = 'monthly_raw' if 'FROM monthly_raw' in sql else 'monthly_aux'
                self.result = self.chunks.get((table, *args), [])
            else:
                raise AssertionError(sql)

        def fetchone(self):
            return self.result

        def fetchall(self):
            return self.result

        def __iter__(self):
            return iter(self.result)

        def start_transaction(self):
            self.snapshot = copy.deepcopy((self.runs, self.chunks))

        def commit(self):
            pass

        def rollback(self):
            self.runs, self.chunks = self.snapshot

        def close(self):
            pass

    db = Connection()

    @contextmanager
    def connection(_access):
        yield db

    monkeypatch.setattr(store.mysql_store, '_connection', connection)
    path = 'raw/months/2026-01/commits.jsonl'
    target = tmp_path / path
    target.parent.mkdir(parents=True)
    target.write_bytes(b'wrong')
    data = b'{"body":"Valid JSON containing DELIMITER as ordinary text"}\n'
    catalog = catalog_for(path, data)
    for name in store._REQUIRED:
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b'')
    with pytest.raises(store.MySQLStoreError) as error:
        store.import_bundle(tmp_path, catalog)
    if 'does not match' not in str(error.value):
        raise error.value.__context__
    assert not db.runs and not db.chunks
    target.write_bytes(data)
    assert store.import_bundle(tmp_path, catalog) == 'imported'
    assert store.import_bundle(tmp_path, catalog) == 'unchanged'
    assert store.get_file(catalog['repository_key'], catalog['source_run_id'], path) == data
    changed = copy.deepcopy(catalog)
    changed['coverage']['resources']['commits']['status'] = 'partial'
    with pytest.raises(store.IdentityConflict):
        store.import_bundle(tmp_path, changed)
