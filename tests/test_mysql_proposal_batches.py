import copy
import hashlib
from contextlib import contextmanager

import pytest

from project_health.storage import mysql_proposal_batches as store


def test_roundtrip_conflict_and_corrupt(monkeypatch):
    doc = {'snapshot_id': 'a' * 32, 'created_at': '2026-11-01T00:00:00+00:00',
           'request': {'workspace_id': 'workspace-' + 'b' * 64, 'period': '2026-11'},
           'response': {'value': 1}}
    import json
    encode = lambda value: json.dumps(value, sort_keys=True, separators=(',', ':')).encode()
    monkeypatch.setattr(store.snapshots, 'encode_batch_snapshot', encode, raising=False)
    monkeypatch.setattr(store.snapshots, 'decode_batch_snapshot', lambda raw, period, snapshot_id, workspace_id=None: json.loads(raw), raising=False)

    class DB:
        row = None
        def cursor(self, *, prepared=False):
            self.prepared = prepared
            return self
        def __enter__(self): return self
        def __exit__(self, *_): self.prepared = False
        def execute(self, sql, args=()):
            if sql.startswith('SELECT MAX'): self.result = (1,)
            elif sql.startswith('SELECT created_at'): self.result = self.row
            elif sql.lstrip().startswith('INSERT INTO'):
                assert self.prepared
                self.row = (args[3], args[4], args[5])
            elif sql.startswith('SELECT GET_LOCK') or sql.startswith('SELECT RELEASE_LOCK'): self.result = (1,)
            else: raise AssertionError(sql)
        def fetchone(self): return self.result
        def commit(self): pass
        def start_transaction(self): pass
        def rollback(self): pass
        def close(self): pass
    db = DB()
    roles = []
    @contextmanager
    def connection(role, *, settings):
        roles.append((role, settings))
        yield db
    monkeypatch.setattr(store.mysql_store, '_connection', connection)
    monkeypatch.setattr(store.monthly, '_partitions', lambda *_: {store._TABLE: {'2026-11-01'}})
    settings = {'MYSQL_HOST': 'isolated'}
    assert store.save_snapshot(doc, settings=settings) == (doc, 'saved')
    regenerated = {**doc, 'created_at': '2026-11-02T00:00:00+00:00'}
    assert store.save_snapshot(regenerated, settings=settings) == (doc, 'unchanged')
    changed = copy.deepcopy(doc)
    changed['response']['value'] = 2
    with pytest.raises(store.IdentityConflict): store.save_snapshot(changed, settings=settings)
    assert store.get_snapshot(doc['request']['workspace_id'], '2026-11', doc['snapshot_id'], settings=settings) == doc
    db.row = (db.row[0], db.row[1] + b' ', db.row[2])
    with pytest.raises(store.IdentityConflict): store.save_snapshot(doc, settings=settings)
    with pytest.raises(store.MySQLStoreError): store.get_snapshot(doc['request']['workspace_id'], '2026-11', doc['snapshot_id'], settings=settings)
    with pytest.raises(store.MySQLStoreError): store.get_snapshot(doc['request']['workspace_id'], '0999-01', doc['snapshot_id'], settings=settings)
    with pytest.raises(store.MySQLStoreError): store.save_snapshot(doc, settings=None)
    assert all(config is settings for _, config in roles)
    assert ('reader', settings) in roles and ('writer', settings) in roles


def test_list_marks_corrupt_or_over_budget_as_incomplete(monkeypatch):
    workspace = 'workspace-' + 'b' * 64
    ids = ['a' * 32, 'b' * 32]
    class DB:
        def cursor(self): return self
        def execute(self, sql, args=()):
            if 'OCTET_LENGTH(payload)' in sql and sql.lstrip().startswith('SELECT snapshot_id'):
                self.rows = [(ids[0], '2026-11-01T00:00:00+00:00', 1),
                             (ids[1], '2026-11-01T00:00:00+00:00', store._MAX_BYTES + 1)]
            elif sql.lstrip().startswith('SELECT created_at'):
                self.row = ('2026-11-01T00:00:00+00:00', b'x', '0' * 64)
            else: raise AssertionError(sql)
        def fetchall(self): return self.rows
        def fetchone(self): return self.row
        def close(self): pass
    @contextmanager
    def connection(role, *, settings):
        assert role == 'reader' and settings == {}
        yield DB()
    monkeypatch.setattr(store.mysql_store, '_connection', connection)
    assert store.list_snapshots(workspace, '2026-11', settings={}) == ([], True, 2)
