"""Isolated, lossless MySQL storage for verified monthly projection bundles."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from collections.abc import Mapping

from project_health.ingestion.resource_reuse import RESOURCE_FILENAMES
from project_health.platforms import validate_repository_identity
from project_health.storage import mysql_store
from project_health.storage.monthly_partitions import _check_path
from project_health.storage.mysql_store import IdentityConflict, MySQLStoreError

_VERSION = 1
_CHUNK = 256 * 1024
_MAX_FILE = 256 * 1024 * 1024
_KEY = re.compile(r'(?:github-legacy|github|gitee|gitlab)-[0-9a-f]{64}\Z')
_RUN = re.compile(r'[A-Za-z0-9_.-]{1,191}\Z')
_MONTH = re.compile(r'(raw|processed|metrics)/months/([0-9]{4})-(0[1-9]|1[0-2])/([a-z_]+\.jsonl)\Z')
_FILES = set(RESOURCE_FILENAMES.values())
_AUX = {'raw/manifest.json', 'raw/projection.json', 'processed/projection.json',
        'processed/snapshots/contributors.jsonl', 'metrics/projection.json',
        'metrics/summary.json', 'metrics/activity-days.json', 'metrics/metrics.jsonl'}
_LOCK = 'project_health_monthly_v1'
_REQUIRED = {'raw/manifest.json', 'raw/projection.json', 'processed/projection.json',
             'metrics/projection.json', 'metrics/summary.json', 'metrics/metrics.jsonl'}
_TABLES = ('monthly_raw', 'monthly_processed', 'monthly_metrics')
_INSERT_MONTHLY = {
    table: f'INSERT INTO {table} (month_start, repository_key, source_run_id, path, chunk_no, payload) VALUES (%s,%s,%s,%s,%s,%s)'
    for table in _TABLES
}


def _location(path: str) -> tuple[str, str | None]:
    if not isinstance(path, str) or len(path) > 191:
        raise MySQLStoreError('invalid bundle path')
    match = _MONTH.fullmatch(path)
    if match:
        layer, year, month, name = match.groups()
        if int(year) < 1000 or (name not in (_FILES - {'contributors.jsonl'} if layer in ('raw', 'processed') else {'metrics.jsonl'})):
            raise MySQLStoreError('invalid monthly path')
        return 'monthly_' + layer, f'{year}-{month}-01'
    if path in _AUX or path == 'raw/snapshot/contributors.jsonl' or any(path == f'raw/unassigned/{name}' for name in _FILES):
        return 'monthly_aux', None
    raise MySQLStoreError('invalid bundle path')


def _catalog(catalog: object) -> tuple[dict, str, str]:
    if not isinstance(catalog, dict) or set(catalog) != {'schema_version', 'repository_key', 'repo', 'source_run_id', 'repository_identity', 'coverage', 'files'} or type(catalog['schema_version']) is not int or catalog['schema_version'] != 1:
        raise MySQLStoreError('invalid monthly catalog')
    key, run = catalog['repository_key'], catalog['source_run_id']
    if not isinstance(key, str) or not _KEY.fullmatch(key) or not isinstance(run, str) or not _RUN.fullmatch(run) or run in {'.', '..'} or not isinstance(catalog['repo'], str) or not catalog['repo'] or not isinstance(catalog['coverage'], dict):
        raise MySQLStoreError('invalid monthly catalog identity')
    identity = catalog['repository_identity']
    if identity is not None:
        try:
            identity = validate_repository_identity(identity)
        except (ValueError, TypeError, KeyError):
            raise MySQLStoreError('invalid monthly catalog identity') from None
        if identity['repository_id'] != key or identity['path'] != catalog['repo']:
            raise MySQLStoreError('invalid monthly catalog identity')
    elif not key.startswith('github-legacy-'):
        raise MySQLStoreError('invalid monthly catalog identity')
    files = catalog['files']
    if not isinstance(files, dict) or not _REQUIRED <= files.keys():
        raise MySQLStoreError('invalid monthly catalog files')
    coverage = catalog['coverage']
    periods, resources = coverage.get('periods'), coverage.get('resources')
    statuses = {'full', 'partial', 'missing', 'unknown'}
    if not isinstance(periods, list) or not isinstance(resources, dict) or set(resources) != set(RESOURCE_FILENAMES):
        raise MySQLStoreError('invalid monthly catalog coverage')
    seen = set()
    for period in periods:
        if not isinstance(period, dict) or not isinstance(period.get('period'), str) or not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', period['period']) or period['period'] in seen or not isinstance(period.get('status'), str) or period['status'] not in statuses or not isinstance(period.get('window_status'), str) or period['window_status'] not in statuses:
            raise MySQLStoreError('invalid monthly catalog coverage')
        seen.add(period['period'])
    if any(not isinstance(value, dict) or not isinstance(value.get('status'), str) or value['status'] not in statuses for value in resources.values()):
        raise MySQLStoreError('invalid monthly catalog coverage')
    for path, info in files.items():
        _location(path)
        if not isinstance(info, dict) or set(info) != {'size', 'sha256'} or type(info['size']) is not int or not 0 <= info['size'] <= _MAX_FILE or not isinstance(info['sha256'], str) or not re.fullmatch(r'[0-9a-f]{64}', info['sha256']):
            raise MySQLStoreError('invalid monthly catalog files')
    try:
        encoded = mysql_store._json_text(catalog)
    except (ValueError, TypeError):
        raise MySQLStoreError('invalid monthly catalog') from None
    return catalog, encoded, hashlib.sha256(encoded.encode('utf-8')).hexdigest()


def initialize_schema() -> int:
    try:
        with mysql_store._connection('writer') as conn:
            cursor = conn.cursor()
            _acquire(cursor)
            try:
                _initialize(cursor, conn)
            finally:
                _release(cursor)
                cursor.close()
        return _VERSION
    except MySQLStoreError:
        raise
    except Exception:
        raise MySQLStoreError('unable to initialize monthly MySQL schema') from None


def _acquire(cursor):
    cursor.execute('SELECT GET_LOCK(%s, 30)', (_LOCK,))
    if cursor.fetchone()[0] != 1:
        raise MySQLStoreError('unable to acquire monthly import lock')


def _release(cursor):
    cursor.execute('SELECT RELEASE_LOCK(%s)', (_LOCK,))
    cursor.fetchone()


def _initialize(cursor, conn):
    cursor.execute('CREATE TABLE IF NOT EXISTS monthly_schema_versions (version INT PRIMARY KEY) ENGINE=InnoDB')
    cursor.execute('SELECT MAX(version) FROM monthly_schema_versions')
    row = cursor.fetchone()
    if row and row[0] is not None and row[0] > _VERSION:
        raise MySQLStoreError('monthly schema is newer than this application')
    cursor.execute('''CREATE TABLE IF NOT EXISTS monthly_runs (
        repository_key VARCHAR(80) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        source_run_id VARCHAR(191) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        catalog_json LONGTEXT NOT NULL, fingerprint CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        PRIMARY KEY (repository_key, source_run_id)) ENGINE=InnoDB''')
    columns = '''repository_key VARCHAR(80) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        source_run_id VARCHAR(191) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        path VARCHAR(191) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        chunk_no INT UNSIGNED NOT NULL, payload MEDIUMBLOB NOT NULL'''
    cursor.execute(f'''CREATE TABLE IF NOT EXISTS monthly_aux ({columns},
        PRIMARY KEY (repository_key, source_run_id, path, chunk_no)) ENGINE=InnoDB''')
    for table in _TABLES:
        cursor.execute(f'''CREATE TABLE IF NOT EXISTS {table} (month_start DATE NOT NULL, {columns},
            PRIMARY KEY (month_start, repository_key, source_run_id, path, chunk_no)) ENGINE=InnoDB
            PARTITION BY LIST COLUMNS(month_start) (PARTITION p100001 VALUES IN ('1000-01-01'))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS monthly_proposal_batches (
        month_start DATE NOT NULL,
        workspace_id VARCHAR(74) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        snapshot_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        created_at VARCHAR(40) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        payload LONGBLOB NOT NULL,
        payload_sha256 CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        PRIMARY KEY (month_start, workspace_id, snapshot_id),
        KEY batch_listing (month_start, workspace_id, created_at, snapshot_id)) ENGINE=InnoDB
        PARTITION BY LIST COLUMNS(month_start) (PARTITION p100001 VALUES IN ('1000-01-01'))''')
    _partitions(cursor, (*_TABLES, 'monthly_proposal_batches'))
    if not row or row[0] is None:
        cursor.execute('INSERT INTO monthly_schema_versions (version) VALUES (%s)', (_VERSION,))
    conn.commit()

def _partitions(cursor, tables=_TABLES):
    result = {}
    for table in tables:
        cursor.execute('''SELECT PARTITION_NAME, PARTITION_METHOD, PARTITION_EXPRESSION, PARTITION_DESCRIPTION
            FROM information_schema.PARTITIONS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s''', (table,))
        found = set()
        for name, method, expression, description in cursor:
            if (not isinstance(name, str) or not re.fullmatch(r'p[0-9]{6}', name)
                    or method != 'LIST COLUMNS' or str(expression).strip(' `').lower() != 'month_start'):
                raise MySQLStoreError('monthly partition definition is invalid')
            month = str(description).strip("' ")
            if not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])-01', month) or int(month[:4]) < 1000 or name != 'p' + month[:7].replace('-', ''):
                raise MySQLStoreError('monthly partition definition is invalid')
            found.add(month)
        if '1000-01-01' not in found:
            raise MySQLStoreError('monthly partition definition is invalid')
        result[table] = found
    return result


def _ensure_partitions(cursor, catalog: dict) -> None:
    partitions = _partitions(cursor)
    for table, month in sorted({_location(path) for path in catalog['files']}):
        if month is None:
            continue
        name = 'p' + month[:7].replace('-', '')
        if month not in partitions[table]:
            cursor.execute(f"ALTER TABLE {table} ADD PARTITION (PARTITION {name} VALUES IN ('{month}'))")


def _source(staging: Path, path: str):
    current = staging.absolute().joinpath(*path.split('/'))
    _check_path(current)
    if not current.is_file():
        raise MySQLStoreError('invalid staged file')
    return current.open('rb')


def _rows(cursor, key: str, run: str, path: str):
    table, month = _location(path)
    if month:
        cursor.execute(f'SELECT chunk_no, IF(OCTET_LENGTH(payload)<=262144,payload,NULL) FROM {table} WHERE month_start=%s AND repository_key=%s AND source_run_id=%s AND path=%s ORDER BY chunk_no', (month, key, run, path))
    else:
        cursor.execute('SELECT chunk_no, IF(OCTET_LENGTH(payload)<=262144,payload,NULL) FROM monthly_aux WHERE repository_key=%s AND source_run_id=%s AND path=%s ORDER BY chunk_no', (key, run, path))
    return iter(cursor)


def _checked_bytes(rows, info: dict, *, collect: bool = True) -> bytes | None:
    chunks = [] if collect else None
    digest, size, count = hashlib.sha256(), 0, 0
    for index, (number, data) in enumerate(rows):
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise MySQLStoreError('stored monthly file is corrupt')
        data = bytes(data)
        expected = min(_CHUNK, info['size'] - size)
        if number != index or expected < 0 or len(data) != expected or (index and not data):
            raise MySQLStoreError('stored monthly file is corrupt')
        digest.update(data)
        size += len(data)
        count += 1
        if chunks is not None:
            chunks.append(data)
    if not count or size != info['size'] or digest.hexdigest() != info['sha256']:
        raise MySQLStoreError('stored monthly file is corrupt')
    return b''.join(chunks) if chunks is not None else None


def _stored_catalog(cursor, key: str, run: str):
    cursor.execute('SELECT catalog_json, fingerprint FROM monthly_runs WHERE repository_key=%s AND source_run_id=%s', (key, run))
    row = cursor.fetchone()
    if row is None:
        return None
    try:
        value = json.loads(row[0])
        catalog, _, fingerprint = _catalog(value)
        if fingerprint != row[1] or catalog['repository_key'] != key or catalog['source_run_id'] != run:
            raise ValueError()
        return catalog
    except (ValueError, TypeError, MySQLStoreError):
        raise MySQLStoreError('stored monthly catalog is corrupt') from None


def import_bundle(staging: Path, catalog: dict, *, settings: Mapping[str, str] | None = None) -> str:
    catalog, encoded, fingerprint = _catalog(catalog)
    key, run = catalog['repository_key'], catalog['source_run_id']
    try:
        options = {"settings": settings} if settings is not None else {}
        with mysql_store._connection('writer', **options) as conn:
            cursor = conn.cursor()
            _acquire(cursor)
            release = True
            try:
                cursor.execute('SELECT MAX(version) FROM monthly_schema_versions')
                row = cursor.fetchone()
                if not row or row[0] != _VERSION:
                    raise MySQLStoreError('monthly schema is not initialized')
                _ensure_partitions(cursor, catalog)
                conn.commit()
                conn.start_transaction()
                existing = _stored_catalog(cursor, key, run)
                if existing is not None and existing != catalog:
                    raise IdentityConflict('monthly run identity has different content')
                # Keep repository text and file bytes out of the driver's SQL script parser.
                with conn.cursor(prepared=True) as writer:
                    if existing is None:
                        writer.execute('INSERT INTO monthly_runs (repository_key, source_run_id, catalog_json, fingerprint) VALUES (%s,%s,%s,%s)', (key, run, encoded, fingerprint))
                    for path, info in sorted(catalog['files'].items()):
                        table, month = _location(path)
                        digest, size, index = hashlib.sha256(), 0, 0
                        with _source(Path(staging), path) as source:
                            while True:
                                chunk = source.read(_CHUNK)
                                if not chunk and index:
                                    break
                                digest.update(chunk)
                                size += len(chunk)
                                if size > info['size']:
                                    raise MySQLStoreError('staged monthly file does not match catalog')
                                if existing is None:
                                    if month:
                                        writer.execute(_INSERT_MONTHLY[table], (month, key, run, path, index, chunk))
                                    else:
                                        writer.execute('INSERT INTO monthly_aux (repository_key, source_run_id, path, chunk_no, payload) VALUES (%s,%s,%s,%s,%s)', (key, run, path, index, chunk))
                                index += 1
                                if not chunk:
                                    break
                        if size != info['size'] or digest.hexdigest() != info['sha256']:
                            raise MySQLStoreError('staged monthly file does not match catalog')
                        if existing is not None:
                            _checked_bytes(_rows(cursor, key, run, path), info, collect=False)
                conn.commit()
                return 'unchanged' if existing is not None else 'imported'
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    release = False
                    conn.close()
                raise
            finally:
                if release:
                    _release(cursor)
                    cursor.close()
    except MySQLStoreError:
        raise
    except Exception:
        raise MySQLStoreError('unable to import monthly bundle') from None


def get_catalog(repository_key: str, source_run_id: str) -> dict | None:
    if not isinstance(repository_key, str) or not _KEY.fullmatch(repository_key) or not isinstance(source_run_id, str) or not _RUN.fullmatch(source_run_id):
        raise MySQLStoreError('invalid monthly run identity')
    try:
        with mysql_store._connection('reader') as conn:
            cursor = conn.cursor()
            value = _stored_catalog(cursor, repository_key, source_run_id)
            cursor.close()
            return value
    except MySQLStoreError:
        raise
    except Exception:
        raise MySQLStoreError('unable to read monthly catalog') from None


def get_file(repository_key: str, source_run_id: str, relative_path: str, *, max_bytes: int | None = None) -> bytes | None:
    _location(relative_path)
    if max_bytes is not None and (type(max_bytes) is not int or max_bytes < 0):
        raise MySQLStoreError('invalid monthly file size limit')
    if not isinstance(repository_key, str) or not _KEY.fullmatch(repository_key) or not isinstance(source_run_id, str) or not _RUN.fullmatch(source_run_id):
        raise MySQLStoreError('invalid monthly run identity')
    try:
        with mysql_store._connection('reader') as conn:
            cursor = conn.cursor()
            catalog = _stored_catalog(cursor, repository_key, source_run_id)
            if catalog is None or relative_path not in catalog['files']:
                return None
            if max_bytes is not None and catalog['files'][relative_path]['size'] > max_bytes:
                raise MySQLStoreError('monthly file exceeds size limit')
            data = _checked_bytes(_rows(cursor, repository_key, source_run_id, relative_path), catalog['files'][relative_path])
            cursor.close()
            return data
    except MySQLStoreError:
        raise
    except Exception:
        raise MySQLStoreError('unable to read monthly file') from None
