"""Combine explicitly selected curated months without inventing cross-run history."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

from .issue_maintenance import _time
from .proposal_curated import COMMIT_METRICS
from .proposal_curated_trend import CuratedObservations, read_curated_observations
from .release_timing import RELEASE_TIMING_METRICS
from project_health.ingestion.platform_collector import _safe_existing_path

_WINDOW_COHORT_METRICS = frozenset({
    'issue_closed_count', 'issue_closed_duration_sample_count', 'issue_closed_median_days',
    'pr_closed_count', 'pr_merged_count', 'pr_merge_rate',
    'pr_merged_duration_sample_count', 'pr_merged_median_days',
})


def read_monthly_sources(runs: Mapping[str, Path], periods: Sequence[str], metrics: set[str]) -> CuratedObservations:
    if len(periods) < 2 or len(periods) > 24 or set(runs) != set(periods):
        raise ValueError('monthly runs must cover every selected month')
    groups: dict[Path, list[str]] = {}
    for period in periods:
        run = runs[period]
        if not isinstance(run, Path) or not run.is_absolute():
            raise ValueError('monthly source paths must be absolute')
        directory = _safe_existing_path(run, directory=True)
        groups.setdefault(directory, []).append(period)
    if len(groups) < 2:
        raise ValueError('at least two independent runs are required')
    snapshots = [(months, read_curated_observations(path, months, metrics, _monthly=True))
                 for path, months in groups.items()]
    run_ids = [snap.source['source_run_id'] for _, snap in snapshots]
    if len(set(run_ids)) != len(run_ids):
        raise ValueError('monthly sources must be independent runs')
    first = snapshots[0][1].source
    repo, identity = first['repo'], first['repository_identity']
    stable_ids = set()
    bases, release_bases, starts = set(), set(), set()
    entries, observations = [], {}
    for months, snap in snapshots:
        source = snap.source
        current = source['repository_identity']
        if (source['repo'] != repo or (identity is None) != (current is None)
                or (identity is not None and any(current[key] != identity[key] for key in ('platform', 'instance_url', 'remote_id', 'path')))):
            raise ValueError('monthly repository identity or path mismatch')
        stable_ids.update(snap.stable_ids)
        commit_basis = source.get('commit_time_basis') or snap.contributor_commit_time_basis
        if commit_basis is not None:
            bases.add(commit_basis)
        if metrics & RELEASE_TIMING_METRICS and source['release_timing'] is not None:
            release_bases.add(source['release_timing']['basis'])
        starts.add(_time(snap.requested_window['start']))
        unavailable = {}
        for period in months:
            values = dict(snap.observations[period])
            if 'commit_mean_interval_days' in metrics:
                activity = source.get('commit_activity')
                entry = next((item for item in activity['periods'] if item['period'] == period), None) if activity else None
                if entry is None or entry['interval']['cross_month_count'] != 1:
                    values['commit_mean_interval_days'] = None
                    unavailable[period] = {'commit_mean_interval_days': 'cross_month_interval_unavailable'}
            observations[period] = values
        entries.append({'periods': list(months), 'requested_window': snap.requested_window, 'source': source,
                        'repository_id_evidence': sorted(snap.stable_ids), 'metric_unavailable': unavailable})
    if len(stable_ids) > 1:
        raise ValueError('monthly repository stable IDs conflict')
    if len(bases) > 1 or len(release_bases) > 1:
        raise ValueError('monthly time basis mismatch')
    if metrics & _WINDOW_COHORT_METRICS and len(starts) > 1:
        raise ValueError('window-created cohort metrics require identical window starts')
    output = {'mode': 'monthly_runs', 'repo': repo, 'repository_identity': identity,
              'identity_evidence': 'platform_identity' if identity else 'legacy_path', 'runs': entries}
    if metrics & COMMIT_METRICS:
        output['commit_time_basis'] = next(iter(bases))
    if 'active_contributor_count' in metrics:
        output['contributor_commit_time_basis'] = next(iter(bases))
    if metrics & RELEASE_TIMING_METRICS:
        output['release_time_basis'] = next(iter(release_bases), None)
    def recheck():
        for _, snapshot in snapshots:
            snapshot.recheck()
    return CuratedObservations(observations, output, snapshots[0][1].generated_at, recheck,
                               contributor_commit_time_basis=output.get('contributor_commit_time_basis'))
