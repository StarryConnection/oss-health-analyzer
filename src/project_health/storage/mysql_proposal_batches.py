"""Verified, workspace-scoped MySQL copies of monthly batch snapshots."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
import hashlib
import hmac
import re

from project_health.application import proposal_trend_snapshots as snapshots
from project_health.storage import mysql_monthly_store as monthly, mysql_store
from project_health.storage.mysql_store import IdentityConflict, MySQLStoreError

_TABLE = 'monthly_proposal_batches'
_MAX_BYTES = snapshots.MAX_SNAPSHOT_BYTES
_LIST_BYTES = snapshots.MAX_LIST_BYTES


def _scope(workspace_id, period, snapshot_id=None):
    if (not isinstance(workspace_id, str) or not re.fullmatch(r'workspace-[0-9a-f]{64}', workspace_id)
            or not isinstance(period, str) or not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', period)
            or int(period[:4]) < 1000
            or (snapshot_id is not None and (not isinstance(snapshot_id, str)
                or not re.fullmatch(r'[0-9a-f]{32}', snapshot_id)))):
        raise MySQLStoreError('invalid batch snapshot identity')
    return period + '-01'


def _settings(settings):
    if not isinstance(settings, Mapping):
        raise MySQLStoreError('explicit MySQL settings required')


def _decode(row, workspace_id, period, snapshot_id):
    try:
        created_at, payload, digest = row
        if (not isinstance(payload, (bytes, bytearray, memoryview)) or len(payload) > _MAX_BYTES
                or not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)):
            raise ValueError()
        raw = bytes(payload)
        if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), digest):
            raise ValueError()
        doc = snapshots.decode_batch_snapshot(raw, period, snapshot_id, workspace_id=workspace_id)
        if snapshots.encode_batch_snapshot(doc) != raw or doc['created_at'] != created_at:
            raise ValueError()
        return doc
    except (TypeError, ValueError, KeyError, OverflowError):
        raise MySQLStoreError('stored batch snapshot is corrupt') from None


def _fetch(cursor, workspace_id, period, snapshot_id, limit=_MAX_BYTES):
    cursor.execute('''SELECT created_at, IF(OCTET_LENGTH(payload)<=%s,payload,NULL), payload_sha256
        FROM monthly_proposal_batches WHERE month_start=%s AND workspace_id=%s AND snapshot_id=%s''',
        (limit, period + '-01', workspace_id, snapshot_id))
    return cursor.fetchone()


def save_snapshot(doc, *, settings):
    _settings(settings)
    try:
        raw = snapshots.encode_batch_snapshot(doc)
        workspace_id, period, snapshot_id = doc['request']['workspace_id'], doc['request']['period'], doc['snapshot_id']
        month = _scope(workspace_id, period, snapshot_id)
        checked = snapshots.decode_batch_snapshot(raw, period, snapshot_id, workspace_id=workspace_id)
        if len(raw) > _MAX_BYTES or len(checked['created_at']) > 40:
            raise ValueError()
    except MySQLStoreError:
        raise
    except (ValueError, TypeError, KeyError, OverflowError):
        raise MySQLStoreError('invalid batch snapshot') from None
    try:
        with mysql_store._connection('writer', settings=settings) as conn:
            cursor = conn.cursor()
            monthly._acquire(cursor)
            release = True
            try:
                cursor.execute('SELECT MAX(version) FROM monthly_schema_versions')
                row = cursor.fetchone()
                if not row or row[0] != monthly._VERSION:
                    raise MySQLStoreError('monthly schema is not initialized')
                partitions = monthly._partitions(cursor, (_TABLE,))[_TABLE]
                if month not in partitions:
                    name = 'p' + period.replace('-', '')
                    cursor.execute(f"ALTER TABLE monthly_proposal_batches ADD PARTITION (PARTITION {name} VALUES IN ('{month}'))")
                conn.commit()
                conn.start_transaction()
                existing = _fetch(cursor, workspace_id, period, snapshot_id)
                if existing is not None:
                    try:
                        original = _decode(existing, workspace_id, period, snapshot_id)
                    except MySQLStoreError:
                        raise IdentityConflict('existing batch snapshot is corrupt') from None
                    if snapshots._encode({'request': original['request'], 'response': original['response']}) != snapshots._encode({'request': checked['request'], 'response': checked['response']}):
                        raise IdentityConflict('batch snapshot identity has different content')
                    conn.commit()
                    return original, 'unchanged'
                with conn.cursor(prepared=True) as writer:
                    writer.execute('''INSERT INTO monthly_proposal_batches
                        (month_start, workspace_id, snapshot_id, created_at, payload, payload_sha256)
                        VALUES (%s,%s,%s,%s,%s,%s)''',
                        (month, workspace_id, snapshot_id, checked['created_at'], raw, hashlib.sha256(raw).hexdigest()))
                conn.commit()
                return checked, 'saved'
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    release = False
                    conn.close()
                raise
            finally:
                if release:
                    monthly._release(cursor)
                    cursor.close()
    except MySQLStoreError:
        raise
    except Exception:
        raise MySQLStoreError('unable to save batch snapshot') from None


def get_snapshot(workspace_id, period, snapshot_id, *, settings):
    _settings(settings)
    if snapshot_id is None:
        raise MySQLStoreError('invalid batch snapshot identity')
    _scope(workspace_id, period, snapshot_id)
    try:
        with mysql_store._connection('reader', settings=settings) as conn:
            cursor = conn.cursor()
            try:
                row = _fetch(cursor, workspace_id, period, snapshot_id)
                return None if row is None else _decode(row, workspace_id, period, snapshot_id)
            finally:
                cursor.close()
    except MySQLStoreError:
        raise
    except Exception:
        raise MySQLStoreError('unable to read batch snapshot') from None


def list_snapshots(workspace_id, period, *, settings):
    _settings(settings)
    month = _scope(workspace_id, period)
    try:
        with mysql_store._connection('reader', settings=settings) as conn:
            cursor = conn.cursor()
            try:
                cursor.execute('''SELECT snapshot_id, created_at, OCTET_LENGTH(payload)
                    FROM monthly_proposal_batches WHERE month_start=%s AND workspace_id=%s
                    ORDER BY created_at DESC, snapshot_id DESC LIMIT 101''', (month, workspace_id))
                rows = cursor.fetchall()
                truncated, skipped, remaining, items = len(rows) > 100, 0, _LIST_BYTES, []
                for snapshot_id, created_at, size in rows[:100]:
                    try:
                        _scope(workspace_id, period, snapshot_id)
                        if type(size) is not int or size < 0 or size > _MAX_BYTES:
                            raise ValueError()
                        if size > remaining:
                            truncated = True
                            break
                        remaining -= size
                        row = _fetch(cursor, workspace_id, period, snapshot_id, size)
                        if row is None or not isinstance(row[1], (bytes, bytearray, memoryview)) or len(row[1]) != size:
                            raise ValueError()
                        doc = _decode(row, workspace_id, period, snapshot_id)
                        if doc['created_at'] != created_at:
                            raise ValueError()
                        items.append(snapshots.batch_snapshot_summary(doc))
                    except (MySQLStoreError, ValueError, TypeError, KeyError):
                        skipped += 1
                        truncated = True
                items.sort(key=lambda item: (datetime.fromisoformat(item['created_at']), item['snapshot_id']), reverse=True)
                return items, truncated, skipped
            finally:
                cursor.close()
    except MySQLStoreError:
        raise
    except Exception:
        raise MySQLStoreError('unable to list batch snapshots') from None
