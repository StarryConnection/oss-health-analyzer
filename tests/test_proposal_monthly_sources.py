import json
import pytest
from project_health.analytics.proposal_curated_trend import evaluate_curated_trend
from test_proposal_curated_trend import request
from test_proposal_history_basis import _legacy_run


def config(metric='commit_count'):
    value = request('unused')
    del value['workspace_id'], value['project']
    for items in value['dimensions'].values():
        items[0]['metric'] = metric
    return value


def test_monthly_sources_order_quality_and_validation(tmp_path):
    a = _legacy_run(tmp_path, 'example/a', run_id='first')
    b = _legacy_run(tmp_path, 'example/a', run_id='second')
    mapping = {'2025-02': b, '2025-01': a}
    result = evaluate_curated_trend(mapping, config())
    source = result['source']
    assert source['mode'] == 'monthly_runs' and source['identity_evidence'] == 'legacy_path'
    assert [entry['periods'] for entry in source['runs']] == [['2025-01'], ['2025-02']]
    assert [entry['source']['source_run_id'] for entry in source['runs']] == ['first', 'second']
    assert [month['period'] for month in result['months']] == ['2025-01', '2025-02']
    with pytest.raises(ValueError, match='cover'):
        evaluate_curated_trend({'2025-01': a}, config())
    with pytest.raises(ValueError, match='independent'):
        evaluate_curated_trend({'2025-01': a, '2025-02': a}, config())
    gap = evaluate_curated_trend(mapping, config('commit_mean_interval_days'))
    assert all(row['metrics']['DA'][0]['normalization']['original'] is None for row in gap['months'])
    assert source['runs'][0]['repository_id_evidence'] == []
    assert gap['source']['runs'][0]['metric_unavailable']['2025-01']['commit_mean_interval_days'] == 'cross_month_interval_unavailable'
    other = _legacy_run(tmp_path, 'example/b', run_id='other')
    with pytest.raises(ValueError, match='identity'):
        evaluate_curated_trend({'2025-01': a, '2025-02': other}, config())
    path = b / 'summary.json'
    summary = json.loads(path.read_bytes())
    summary['source']['requested_window']['start'] = '2025-02-01T00:00:00Z'
    path.write_text(json.dumps(summary), encoding='utf-8')
    with pytest.raises(ValueError, match='window starts'):
        evaluate_curated_trend(mapping, config('pr_merged_count'))
    evaluate_curated_trend(mapping, config('commit_count'))


def test_monthly_rechecks_all_sources(tmp_path, monkeypatch):
    from project_health.analytics import proposal_monthly_sources as module
    a = _legacy_run(tmp_path, 'example/a', run_id='first')
    b = _legacy_run(tmp_path, 'example/a', run_id='second')
    original = module.read_curated_observations
    def changed(path, *args, **kwargs):
        snapshot = original(path, *args, **kwargs)
        if path == b:
            with (a / 'summary.json').open('a', encoding='utf-8') as handle:
                handle.write(' ')
        return snapshot
    monkeypatch.setattr(module, 'read_curated_observations', changed)
    with pytest.raises(ValueError, match='changed'):
        evaluate_curated_trend({'2025-01': a, '2025-02': b}, config())


def test_cross_month_interval_uses_only_checked_source_evidence(tmp_path):
    from test_proposal_commit_activity import commit_activity_run
    _, _, first = commit_activity_run(tmp_path / 'first')
    _, _, second = commit_activity_run(tmp_path / 'second')
    data = config('commit_mean_interval_days')
    data.update(start_period='2026-01', end_period='2026-02', baseline_end='2025-12')
    result = evaluate_curated_trend({'2026-01': first, '2026-02': second}, data)
    assert result['months'][0]['metrics']['DA'][0]['normalization']['original'] is None
    assert result['months'][1]['metrics']['DA'][0]['normalization']['original'] == pytest.approx(1 / 18)
    assert result['source']['runs'][0]['metric_unavailable']['2026-01']
    assert result['source']['runs'][1]['metric_unavailable'] == {}


def test_monthly_history_basis_and_single_path_compatibility(tmp_path):
    from test_proposal_commit_activity import commit_activity_run
    from test_proposal_history_basis import _history, _selection, _trend
    from project_health.analytics.proposal_history_basis import build_history_basis, evaluate_trend_with_history
    _, _, first = commit_activity_run(tmp_path / 'first')
    _, _, second = commit_activity_run(tmp_path / 'second')
    history = _history([_selection(first, '2026-01', '2026-02')], cutoff='2026-02')
    basis = build_history_basis(history)
    trend = _trend('2026-03', '2026-04')
    single = evaluate_trend_with_history(first, trend, history, basis['sha256'])
    combined = evaluate_trend_with_history({'2026-03': first, '2026-04': second}, trend, history, basis['sha256'])
    assert combined['source']['mode'] == 'monthly_runs'
    assert combined['months'] == single['months']
    assert 'mode' not in single['source']


def test_monthly_contributor_count_requires_matching_historical_commit_basis(tmp_path, monkeypatch):
    from dataclasses import replace
    from project_health.analytics import proposal_history_basis as module
    from test_proposal_commit_activity import commit_activity_run
    from test_proposal_history_basis import _history, _selection, _trend

    _, _, first = commit_activity_run(tmp_path / 'first')
    _, _, second = commit_activity_run(tmp_path / 'second')
    history = _history([_selection(first, '2026-01', '2026-02')], cutoff='2026-02')
    history['dimensions'] = {name: [{'metric': 'active_contributor_count', 'reverse': False}]
                             for name in history['dimensions']}
    basis, snapshots = module.read_history_basis(history)
    trend = _trend('2026-03', '2026-04')
    mapping = {'2026-03': first, '2026-04': second}
    result = module.evaluate_trend_with_history(mapping, trend, history, basis['sha256'])
    assert result['source']['historical_contributor_commit_time_basis'] == 'authored_with_committer_fallback'
    assert result['source']['contributor_commit_time_basis'] == 'authored_with_committer_fallback'
    assert basis['commit_time_basis'] is None
    monkeypatch.setattr(module, 'read_history_basis', lambda _config: (
        basis, [replace(snapshot, contributor_commit_time_basis='committed_at') for snapshot in snapshots],
    ))
    with pytest.raises(ValueError, match='contributor commit time basis mismatch'):
        module.evaluate_trend_with_history(mapping, trend, history, basis['sha256'])
