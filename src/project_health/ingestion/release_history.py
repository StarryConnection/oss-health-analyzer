"""Bounded, conservative evidence of visible published release times."""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from datetime import datetime, timezone

from project_health.platforms import validate_repository_identity

_LIMIT = 50_000
_FIELDS = {'schema_version', 'platform', 'repo', 'source_run_id', 'repository_id', 'observed_at', 'pages', 'fetched', 'published_at', 'releases_sha256', 'content_sha256'}
_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})\Z")


def _time(value):
    if not isinstance(value, str) or not _TIMESTAMP.fullmatch(value):
        raise ValueError('release time missing')
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.utcoffset() is None:
            raise ValueError('timezone missing')
        parsed = parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ValueError('invalid release time') from exc
    return parsed


def _format(value):
    return value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def validate_release_history(value, *, repo: str, run_id: str, repository_identity: Mapping | None) -> dict:
    if not isinstance(value, dict) or set(value) != _FIELDS or type(value['schema_version']) is not int or value['schema_version'] != 1:
        raise ValueError('invalid release history')
    identity = validate_repository_identity(repository_identity) if repository_identity is not None else None
    platform = identity['platform'] if identity else 'github'
    if value['repo'] != repo or value['source_run_id'] != run_id or value['platform'] != platform or value['repository_id'] != (identity['repository_id'] if identity else None):
        raise ValueError('release history identity mismatch')
    if identity and identity['path'] != repo:
        raise ValueError('release history repository mismatch')
    if type(value['pages']) is not int or value['pages'] < 1 or type(value['fetched']) is not int or not 0 <= value['fetched'] <= _LIMIT:
        raise ValueError('invalid release history counts')
    observed = _time(value['observed_at'])
    if _format(observed) != value['observed_at']:
        raise ValueError('noncanonical release history observation time')
    times = value['published_at']
    if not isinstance(times, list) or len(times) > value['fetched']:
        raise ValueError('invalid release history times')
    parsed = [_time(item) for item in times]
    if any(_format(t) != item or t > observed for t, item in zip(parsed, times)) or parsed != sorted(parsed):
        raise ValueError('invalid release history time order')
    if not isinstance(value['releases_sha256'], str) or not re.fullmatch(r'[0-9a-f]{64}', value['releases_sha256']):
        raise ValueError('invalid release history resource digest')
    if value['content_sha256'] != _digest({k: v for k, v in value.items() if k != 'content_sha256'}):
        raise ValueError('invalid release history digest')
    return dict(value)


class ReleaseHistoryCollector:
    def __init__(self, platform, observed_at):
        self.platform, self.observed = platform, _time(observed_at)
        self.times, self.ids, self.count, self.valid = [], set(), 0, True

    def add(self, record):
        self.count += 1
        if self.count > _LIMIT or not isinstance(record, dict):
            self.valid = False
            return
        key = record.get('id')
        if key is None:
            key = record.get('tag_name')
        if isinstance(key, bool) or not isinstance(key, (str, int)) or not str(key).strip() or str(key) in self.ids:
            self.valid = False
            return
        self.ids.add(str(key))
        draft = record.get('draft', False)
        if not isinstance(draft, bool):
            self.valid = False
            return
        if draft:
            return
        try:
            timestamp = _time(record.get('released_at' if self.platform == 'gitlab' else 'published_at'))
        except ValueError:
            self.valid = False
            return
        if timestamp <= self.observed:
            self.times.append(timestamp)

    def finish(self, *, repo, run_id, identity, pages, releases_sha256):
        if not self.valid or pages < 1:
            return None
        value = {'schema_version': 1, 'platform': self.platform, 'repo': repo, 'source_run_id': run_id,
                 'repository_id': identity['repository_id'] if identity else None,
                 'observed_at': _format(self.observed), 'pages': pages, 'fetched': self.count,
                 'published_at': [_format(t) for t in sorted(self.times)], 'releases_sha256': releases_sha256}
        value['content_sha256'] = _digest(value)
        return validate_release_history(value, repo=repo, run_id=run_id, repository_identity=identity)
