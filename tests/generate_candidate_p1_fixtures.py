"""Refresh explicitly synthetic frontend oracles using the production signature helper.
Run with PYTHONUTF8=1 and PYTHONDONTWRITEBYTECODE=1. Never reads curated user data.
"""
from pathlib import Path
import base64
import gzip
import hashlib
import json
import os
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
os.environ['PYTHON_DOTENV_DISABLED'] = '1'
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tests')]
from project_health.analytics.candidate_health import (  # noqa: E402
    candidate_signature_material, build_candidate_result, validate_candidate_document, explain_candidate_health,
)
from project_health.analytics.coverage import build_coverage  # noqa: E402
from test_health_candidate import _row, _summary, _v1_source, _v2_source, _v2_summary, _config  # noqa: E402
from project_health.platforms import repository_identity  # noqa: E402

FIXTURES = ROOT / 'frontend/test/fixtures'

def enrich(snapshot):
    health = dict(snapshot['candidateHealth'])
    health.pop('signature_material', None)
    original_hashes = [row['evidence']['period_signature'] for row in health['periods']]
    snapshot['candidateHealth']['signature_material'] = candidate_signature_material(health)
    assert original_hashes == [row['evidence']['period_signature'] for row in health['periods']]
    return snapshot

def write_gzip(path, value):
    path.write_bytes(gzip.compress(json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8'), mtime=0))

for filename in ['candidate-p1-oracle.json.gz', 'candidate-p1-api-oracle.json.gz']:
    path = FIXTURES / filename
    document = json.loads(gzip.decompress(path.read_bytes()))
    assert document['synthetic_fixture'] is True
    for case in document['cases']:
        assert case['synthetic_fixture'] is True
        enrich(case['snapshot'])
    write_gzip(path, document)

# The four existing compressed documents remain untouched; add production-derived material by digest.
source = (ROOT / 'frontend/test/candidateData.test.mjs').read_text(encoding='utf-8')
materials = {}
for name, compressed in re.findall(r'const (\w+_FIXTURE) = "([A-Za-z0-9+/=]+)";', source):
    snapshot = json.loads(gzip.decompress(base64.b64decode(compressed)))
    enrich(snapshot)
    materials[hashlib.sha256(compressed.encode()).hexdigest()] = snapshot['candidateHealth']['signature_material']
assert len(materials) == 4
(FIXTURES / 'candidate-data-signature-material.json').write_text(json.dumps({'synthetic_fixture': True, 'producer': 'candidate_signature_material', 'materials': materials}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')

path = FIXTURES / 'candidate-export-single-month.json'
export = json.loads(path.read_text(encoding='utf-8'))
assert export['synthetic_fixture'] is True
export['snapshot'] = enrich(export['snapshot'])
path.write_text(json.dumps(export, ensure_ascii=False, indent=2), encoding='utf-8')

cases = []
for minimum in (0.6, 0.75, 1.0):
    for samples in (3, 4):
        for active in (None, 5):
            for threshold in (3, 4):
                row = _row('2026-01', pr_closed_count=samples, pr_merged_count=samples,
                           issue_closed_count=samples, issue_closed_duration_sample_count=samples,
                           pr_merged_duration_sample_count=samples, issue_closed_median_days=5.0,
                           pr_merged_median_days=10.0, active_contributor_count=active)
                cases.append((f'weight{minimum:g}-min{threshold}-samples{samples}-active{active}', row,
                              _config(min_samples=threshold, minimum_weight=minimum)))
for threshold in (2**53 + 1, 10**309):
    row = _row('2026-01', pr_closed_count=3, pr_merged_count=3,
               issue_closed_duration_sample_count=3, pr_merged_duration_sample_count=3,
               issue_closed_median_days=5.0, pr_merged_median_days=10.0)
    cases.append((f'large-min-{len(str(threshold))}digits', row, _config(min_samples=threshold)))
cases.append(('negative-zero-rate', _row('2026-01', pr_closed_count=3, pr_merged_count=0, pr_merge_rate=-0.0, pr_merged_duration_sample_count=0, pr_merged_median_days=None), _config()))
cases.append(('negative-zero-duration', _row('2026-01', issue_closed_count=3, issue_closed_duration_sample_count=3, issue_closed_median_days=-0.0), _config()))
cases.append(('exponential-duration', _row('2026-01', pr_closed_count=3, pr_merged_count=3, pr_merged_duration_sample_count=3, pr_merged_median_days=1e-7), _config()))
extra = []
for name, row, config in cases:
    identity = None
    if row['active_contributor_count'] is None:
        identity = repository_identity('github', 'https://github.com', '42', 'example/project')
        row.update(schema_version=2, repository_id=identity['repository_id'])
        summary = _v2_summary([row], _v2_source('2026-01-01T00:00:00Z', '2026-02-01T00:00:00Z', actor_status='unavailable'), identity)
    else:
        summary = _summary([row], source=_v1_source(end='2026-02-01T00:00:00Z'))
    health = build_candidate_result(summary, [row], config)
    health['generated_at'] = '2026-06-01T00:00:00Z'
    validate_candidate_document(health, summary, [row])
    explanation = explain_candidate_health([row], health)
    explanation.update(repo=summary['repo'], source_run_id=summary['source_run_id'])
    if identity:
        explanation.update(schema_version=2, repository_identity=identity)
    snapshot = {'schemaVersion': summary['schema_version'], 'repositoryIdentity': identity, 'repo': summary['repo'],
                'runId': summary['source_run_id'], 'startPeriod': '', 'endPeriod': '',
                'summary': summary, 'metrics': {'schema_version': summary['schema_version'], 'repository_identity': identity, 'repo': summary['repo'], 'source_run_id': summary['source_run_id'], 'items': [row]},
                'coverage': build_coverage(summary, [row]), 'health': None, 'healthExplanation': None,
                'calibratedHealth': None, 'calibratedExplanation': None,
                'candidateHealth': health, 'candidateExplanation': explanation}
    extra.append({'case': name, 'synthetic_fixture': True, 'backend_valid': True, 'snapshot': enrich(snapshot)})
write_gzip(FIXTURES / 'candidate-parameter-oracle.json.gz', {'synthetic_fixture': True, 'cases': extra})
print('Production-derived materials: 168+2 regression snapshots, 4 existing fixtures, export fixture,', len(extra), 'parameter cases')
