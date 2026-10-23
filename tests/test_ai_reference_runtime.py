"""Synthetic runtime projections: no real model calls, hash and envelope guards."""
from __future__ import annotations
from copy import deepcopy
import json

import pytest

from project_health.analytics import ai_reference as ai
from scripts import run_ai_reference_evaluation as runner
from test_ai_reference import cards, documents


@pytest.fixture
def packet(tmp_path):
    task = '仅供软件测试的匿名固定任务正文'
    payload = ai.canonical_bytes(documents(cards(1))['ai-a'])
    record = {'run_id': 'synthetic-run-a', 'status': 'complete', 'context': 'fresh', 'tools_used_count': 0,
              'requested_model': 'openai-codex/gpt-6-luna:max', 'resolved_model': 'openai-codex/gpt-6-luna',
              'thinking': 'max', 'input_task_present_unchanged': True, 'disable_ambient_extensions': True,
              'user_message_count': 1, 'assistant_message_count': 1, 'turn_count': 1, 'exit_code': 0,
              'input_task_sha256': ai.digest(task.encode()), 'raw_sha256': ai.digest(payload)}
    runtime = {**record, 'source': 'native_subagent_status_and_session_projection', 'judge': 'ai-a',
               'state': 'complete', 'step_state': 'complete', 'skills': [],
               'native_status_sha256': 'a' * 64, 'native_session_sha256': 'b' * 64,
               'raw_output_sha256': record['raw_sha256'], 'original_output_path': 'D:/synthetic/votes/ai-a.json'}
    message = runner._expected_user_message(task, runtime['original_output_path']).encode()
    runtime_bytes = runner._bytes(runtime)
    record['runtime_sha256'] = ai.digest(runtime_bytes)
    record['actual_user_message_sha256'] = ai.digest(message)
    (tmp_path / 'ai-a.json').write_bytes(payload)
    (tmp_path / 'ai-a.runtime.json').write_bytes(runtime_bytes)
    (tmp_path / 'ai-a.user-message.txt').write_bytes(message)
    return tmp_path, record, task


def records(base):
    return {judge: {**base, 'run_id': judge} for judge in ai.JUDGES}


def test_matching_native_projection_and_exact_output_wrapper_accepted(packet):
    root, record, task = packet
    assert runner._run_records(records(record), {'task_sha256': record['input_task_sha256']})
    parsed, proof = runner._read_vote_packet(root, 'ai-a', record, task)
    assert parsed['schema_version'] == 1
    assert proof['runtime_input_boundary'] == 'exact_frozen_task_plus_known_output_routing_wrapper'


def test_changed_vote_bytes_refused_before_parse_or_majority(packet, monkeypatch):
    root, record, task = packet
    p = root / 'ai-a.json'; p.write_bytes(p.read_bytes() + b' ')
    monkeypatch.setattr(runner, '_parse_vote', lambda *_: pytest.fail('must reject before parsing'))
    with pytest.raises(ai.AIReferenceError, match='vote_raw_hash_mismatch'):
        runner._read_vote_packet(root, 'ai-a', record, task)


@pytest.mark.parametrize('key,value', [
    ('raw_sha256', None), ('raw_sha256', 'not-a-sha'), ('resolved_model', 'another/model'),
    ('thinking', 'low'), ('user_message_count', 2), ('assistant_message_count', 2),
    ('user_message_count', True), ('turn_count', 2), ('exit_code', 1),
    ('input_task_present_unchanged', False), ('disable_ambient_extensions', False),
    ('runtime_sha256', None), ('actual_user_message_sha256', '')])
def test_actual_model_single_turn_exit_and_hash_fields_required(packet, key, value):
    _, record, _ = packet
    r = records(record); r['ai-b'][key] = value
    with pytest.raises(ai.AIReferenceError, match='actual_properties_unverified'):
        runner._run_records(r, {'task_sha256': record['input_task_sha256']})


@pytest.mark.parametrize('name', ['ai-a.runtime.json', 'ai-a.user-message.txt'])
def test_runtime_evidence_byte_mutation_rejected(packet, name):
    root, record, task = packet
    p = root / name; p.write_bytes(p.read_bytes() + b' ')
    with pytest.raises(ai.AIReferenceError, match='runtime_evidence_hash_mismatch'):
        runner._read_vote_packet(root, 'ai-a', record, task)


@pytest.mark.parametrize('key,value', [('run_id', 'another-run'), ('resolved_model', 'another/model'),
                                     ('tools_used_count', 1), ('state', 'failed'), ('skills', ['unblinding-skill'])])
def test_rehashed_runtime_projection_still_must_match_captured_run_fields(packet, key, value):
    root, record, task = packet
    p = root / 'ai-a.runtime.json'; runtime = json.loads(p.read_bytes()); runtime[key] = value
    payload = runner._bytes(runtime); p.write_bytes(payload); record['runtime_sha256'] = ai.digest(payload)
    with pytest.raises(ai.AIReferenceError, match='runtime_properties_mismatch'):
        runner._read_vote_packet(root, 'ai-a', record, task)


@pytest.mark.parametrize('change', ['extra_context', 'changed_task', 'extra_answer'])
def test_rehashed_message_does_not_allow_extra_material_or_other_votes(packet, change):
    root, record, task = packet
    p = root / 'ai-a.user-message.txt'; message = p.read_text(encoding='utf-8')
    if change == 'changed_task': message = message.replace(task, '不同的卡片正文')
    elif change == 'extra_answer': message += '\n其他评审的答案是healthy。'
    else: message = '项目历史及模型分数如下\n' + message
    payload = message.encode(); p.write_bytes(payload); record['actual_user_message_sha256'] = ai.digest(payload)
    with pytest.raises(ai.AIReferenceError, match='runtime_input_boundary_unverified'):
        runner._read_vote_packet(root, 'ai-a', record, task)


def test_complete_payload_cannot_be_swapped_and_rehashed_only_in_run_record(packet):
    root, record, task = packet
    p = root / 'ai-a.json'; d = json.loads(p.read_bytes()); d['votes'][0]['level'] = 'risk'
    payload = ai.canonical_bytes(d); p.write_bytes(payload); record['raw_sha256'] = ai.digest(payload)
    with pytest.raises(ai.AIReferenceError, match='runtime_properties_mismatch'):
        runner._read_vote_packet(root, 'ai-a', record, task)
