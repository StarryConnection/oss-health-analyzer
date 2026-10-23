"""Synthetic bound pilot input tests; model documents stay opaque during freeze."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from project_health.analytics import ai_reference as ai
from scripts import run_ai_reference_evaluation as runner
from test_model_quality_references import _design, _create_run, _write_pilot

PROFILE = '''---
name: synthetic-blind-rater
tools: read
excludeTools: read, contact_supervisor, subagent, bg_wait
model: openai-codex/gpt-6-luna
thinking: max
systemPromptMode: replace
inheritProjectContext: false
inheritSkills: false
defaultContext: fresh
extensions:
---
Only anonymous cards, no inherited context or file tools.
'''


@pytest.fixture
def pilot(tmp_path):
    source = tmp_path / 'original'
    _design(source)
    runs = {repo: _create_run(source, repo) for repo in runner.material.PILOT_REPOSITORIES}
    _write_pilot(source, runs)
    work = tmp_path / 'new-run'; work.mkdir()
    profile = tmp_path / 'profile.md'; profile.write_text(PROFILE, encoding='utf-8')
    return source, work / 'frozen', profile


def test_freeze_verifies_M3_copies_exact_bytes_and_hides_identifiers_models_and_calendar(pilot):
    source, target, profile = pilot
    receipt = runner.freeze_inputs(source, target, profile)
    manifest, cards, mapping, runs = runner.verify_bundle(target, receipt['manifest_sha256'])
    assert len(cards['cards']) == len(mapping['samples']) == 24
    assert len(runs) == 2
    task = (target / 'grading-task.txt').read_text(encoding='utf-8')
    assert manifest['task_sha256'] == ai.digest(task.encode())
    assert '维护活动与协作持续' in task and 'unknown' in task
    for forbidden in ('pallets', 'flask', 'fastapi', 'synthetic-m3-run', '2024-', '2025-',
                      'candidate-v1', 'baseline-v1', 'calibrated-v1', 'DO_NOT_READ_MODEL_ID', 'minimum_weight', '80/60/40'):
        assert forbidden not in task
    for name in manifest['files']:
        if name.startswith('source/research/pilot/'):
            assert (target / name).read_bytes() == (source / name.removeprefix('source/')).read_bytes()
    assert len({row['source_sample_id'] for row in mapping['samples']}) == 24
    assert {month['relative_month'] for card in cards['cards'] for month in card['months']} == {-3, -2, -1, 0}
    assert all('|' in line for line in (target / 'rubric.md').read_text(encoding='utf-8').splitlines()[1:])


@pytest.mark.parametrize('relative', ['cards.json', 'sample-mapping.json', 'policy.json',
                                   'source/research/design-pilot-inputs-freeze.json'])
def test_frozen_tampering_rejected_before_votes(pilot, relative):
    _, target, profile = pilot
    receipt = runner.freeze_inputs(pilot[0], target, profile)
    path = target / relative; path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ai.AIReferenceError, match='frozen_file_hash_mismatch'):
        runner.verify_bundle(target, receipt['manifest_sha256'])


def test_rehashing_manifest_does_not_bypass_expected_anchor(pilot):
    source, target, profile = pilot
    receipt = runner.freeze_inputs(source, target, profile)
    m = json.loads((target / 'input-manifest.json').read_text(encoding='utf-8'))
    m['human_reference_count'] = 2
    (target / 'input-manifest.json').write_bytes(runner._bytes(m))
    with pytest.raises(ai.AIReferenceError, match='input_manifest_hash_mismatch'):
        runner.verify_bundle(target, receipt['manifest_sha256'])


@pytest.mark.parametrize('filename', runner.RUN_FILES)
def test_original_five_file_bytes_are_bound_even_for_opaque_model_files(pilot, filename):
    source, target, profile = pilot
    path = next((source / 'research/pilot/curated').glob('*/*/' + filename))
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises((ValueError, ai.AIReferenceError)):
        runner.freeze_inputs(source, target, profile)
    assert not target.exists()


def test_identity_swap_rejected_even_with_well_formed_signature(pilot):
    source, target, profile = pilot
    p = source / 'research/design-pilot-inputs-freeze.json'
    value = json.loads(p.read_text(encoding='utf-8'))
    first = next(iter(value['legacy_run_bindings'].values()))
    first['repository_identity'] = value['identity_registry']['django/django']
    value.pop('design_signature'); value['design_signature'] = runner.material._canonical_sha256(value)
    p.write_text(json.dumps(value), encoding='utf-8')
    with pytest.raises(ValueError): runner.freeze_inputs(source, target, profile)


@pytest.mark.parametrize('bad', [PROFILE.replace('tools: read', 'tools: read, bash', 1),
                               PROFILE.replace('inheritProjectContext: false', 'inheritProjectContext: true'),
                               PROFILE.replace('extensions:', 'extensions: ambient'),
                               PROFILE.replace('read, contact_supervisor', 'contact_supervisor'),
                               PROFILE.replace('max', 'low')])
def test_nonblind_agent_profile_rejected(pilot, bad):
    source, target, profile = pilot; profile.write_text(bad, encoding='utf-8')
    with pytest.raises(ai.AIReferenceError, match='rater_profile_not_isolated'):
        runner.freeze_inputs(source, target, profile)
    assert not target.exists()


def test_existing_output_refused_and_original_files_unchanged(pilot):
    source, target, profile = pilot
    paths = list(source.rglob('*')); before = {p: p.read_bytes() for p in paths if p.is_file()}
    runner.freeze_inputs(source, target, profile)
    with pytest.raises(ai.AIReferenceError, match='exists'):
        runner.freeze_inputs(source, target, profile)
    assert all(path.read_bytes() == payload for path, payload in before.items())


def test_existing_evaluation_output_is_not_overwritten(pilot):
    source, target, profile = pilot
    receipt = runner.freeze_inputs(source, target, profile)
    out = target.parent / 'already-output'; out.mkdir()
    sentinel = out / 'sentinel'; sentinel.write_text('unchanged', encoding='utf-8')
    votes = target.parent / 'votes'; votes.mkdir()
    with pytest.raises(ai.AIReferenceError, match='evaluation_output_exists'):
        runner.evaluate_bundle(target, receipt['manifest_sha256'], votes, out)
    assert sentinel.read_text(encoding='utf-8') == 'unchanged'


def test_rehashed_mapping_still_must_match_bound_source(pilot):
    source, target, profile = pilot
    runner.freeze_inputs(source, target, profile)
    mapping = json.loads((target / 'sample-mapping.json').read_text(encoding='utf-8'))
    mapping['samples'][0]['source_sample_id'] = 'forged'
    payload = runner._bytes(mapping); (target / 'sample-mapping.json').write_bytes(payload)
    m = json.loads((target / 'input-manifest.json').read_text(encoding='utf-8'))
    m['files']['sample-mapping.json'] = ai.digest(payload)
    payload = runner._bytes(m); (target / 'input-manifest.json').write_bytes(payload)
    with pytest.raises(ai.AIReferenceError, match='cards_or_mapping_do_not_match'):
        runner.verify_bundle(target, ai.digest(payload))


def test_parser_rejects_duplicate_json_keys():
    with pytest.raises(ValueError): runner._json(b'{"a":1,"a":2}', 'duplicate')


@pytest.mark.parametrize('relative', ['../other', '/absolute', 'D:/outside', '..\\outside'])
def test_read_does_not_escape_owned_root(tmp_path, relative):
    with pytest.raises(ai.AIReferenceError, match='relative_path_invalid'): runner._read(tmp_path, relative)


def test_path_reparse_rejected(pilot, monkeypatch):
    monkeypatch.setattr(runner, '_contained_without_reparse', lambda *_: False)
    with pytest.raises(ai.AIReferenceError, match='root_missing_or_reparse'):
        runner.freeze_inputs(*pilot)
