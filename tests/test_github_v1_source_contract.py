from __future__ import annotations

import json

import pytest

from project_health.analytics.coverage import validate_source
from project_health.analytics.metrics import calculate_metrics, MetricsError
from test_coverage import _source
from test_metrics import add_complete_source_evidence, make_processed_run


def test_v1_source_requires_paired_commit_marker_and_field():
    source = _source()
    assert validate_source(source) == source
    source['commit_time_basis'] = 'committed_at'
    source['resources']['commits']['collection']['time_field'] = 'commit.committer.date'
    assert validate_source(source) == source
    del source['commit_time_basis']
    with pytest.raises(ValueError):
        validate_source(source)
    source['resources']['commits']['collection']['time_field'] = 'unrecognized'
    with pytest.raises(ValueError):
        validate_source(source)
    source['commit_time_basis'] = 'committed_at'
    source['resources']['commits']['collection']['time_field'] = 'commit.author.date'
    with pytest.raises(ValueError):
        validate_source(source)


def test_v1_processed_time_contract_reaches_summary(tmp_path):
    processed, _ = make_processed_run(tmp_path, window=('2026-01-01T00:00:00Z', '2026-02-01T00:00:00Z'))
    add_complete_source_evidence(processed)
    path = processed / 'manifest.json'
    manifest = json.loads(path.read_text(encoding='utf-8'))
    manifest['commit_time_basis'] = 'committed_at'
    manifest['source_collection']['commits']['time_field'] = 'commit.committer.date'
    path.write_text(json.dumps(manifest), encoding='utf-8')
    curated = calculate_metrics(processed, tmp_path / 'curated')
    source = json.loads((curated / 'summary.json').read_text(encoding='utf-8'))['source']
    assert source['commit_time_basis'] == 'committed_at'
    assert source['resources']['commits']['collection']['time_field'] == 'commit.committer.date'
    del manifest['commit_time_basis']
    path.write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(MetricsError):
        calculate_metrics(processed, tmp_path / 'curated-invalid')
