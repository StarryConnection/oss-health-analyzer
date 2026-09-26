-- Replace <attempt-id> and <experiment-id> with values from a v2 report.
SELECT experiment_id, repo, COUNT(*) AS month_count,
       SUM(commit_count) AS commits,
       SUM(issue_opened_count) AS issues_opened,
       SUM(pr_opened_count) AS pull_requests_opened,
       SUM(pr_merged_count) AS pull_requests_merged,
       SUM(release_count) AS releases
FROM project_health_v2.monthly_metrics
WHERE attempt_id = '<attempt-id>' AND experiment_id = '<experiment-id>'
GROUP BY experiment_id, repo
ORDER BY experiment_id, repo;

-- Contributor rows are collection-time snapshots, not monthly unique contributors.
SELECT experiment_id, repo, snapshot.contributor_count AS contributor_snapshot
FROM project_health_v2.run_summaries
WHERE attempt_id = '<attempt-id>' AND experiment_id = '<experiment-id>'
ORDER BY experiment_id, repo;
