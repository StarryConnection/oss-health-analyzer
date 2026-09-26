-- Replace <attempt-id> with the attempt recorded by run_hive_warehouse.ps1.

-- Per-year and per-repository event volumes.
SELECT experiment_year, repo,
       SUM(commit_count) AS commits,
       SUM(issue_opened_count) AS issues_opened,
       SUM(pr_opened_count) AS pull_requests_opened,
       SUM(pr_merged_count) AS pull_requests_merged,
       SUM(release_count) AS releases
FROM project_health.monthly_metrics
WHERE attempt_id = '<attempt-id>'
GROUP BY experiment_year, repo
ORDER BY experiment_year, repo;

-- Contributor snapshot sizes are not monthly active-contributor counts.
SELECT experiment_year, repo, snapshot.contributor_count AS contributor_snapshot
FROM project_health.run_summaries
WHERE attempt_id = '<attempt-id>'
ORDER BY experiment_year, repo;
