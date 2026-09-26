CREATE DATABASE IF NOT EXISTS project_health
COMMENT 'Local, append-only activity analytics warehouse';

CREATE EXTERNAL TABLE IF NOT EXISTS project_health.commits (
  schema_version INT,
  resource STRING,
  repo STRING,
  source_run_id STRING,
  record_id STRING,
  event_time STRING,
  collected_at STRING,
  actor_login STRING,
  sha STRING,
  message STRING,
  author_login STRING,
  committer_login STRING,
  parent_count INT,
  page_url STRING
)
PARTITIONED BY (attempt_id STRING, experiment_year INT)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.JsonSerDe'
STORED AS TEXTFILE
LOCATION 'hdfs://namenode:8020/project-health/hive/catalog/commits';

CREATE EXTERNAL TABLE IF NOT EXISTS project_health.issues (
  schema_version INT,
  resource STRING,
  repo STRING,
  source_run_id STRING,
  record_id STRING,
  event_time STRING,
  collected_at STRING,
  actor_login STRING,
  `number` BIGINT,
  title STRING,
  state STRING,
  updated_at STRING,
  closed_at STRING,
  comments BIGINT,
  author_login STRING,
  label_names ARRAY<STRING>
)
PARTITIONED BY (attempt_id STRING, experiment_year INT)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.JsonSerDe'
STORED AS TEXTFILE
LOCATION 'hdfs://namenode:8020/project-health/hive/catalog/issues';

CREATE EXTERNAL TABLE IF NOT EXISTS project_health.pull_requests (
  schema_version INT,
  resource STRING,
  repo STRING,
  source_run_id STRING,
  record_id STRING,
  event_time STRING,
  collected_at STRING,
  actor_login STRING,
  `number` BIGINT,
  title STRING,
  state STRING,
  draft BOOLEAN,
  updated_at STRING,
  closed_at STRING,
  merged_at STRING,
  author_login STRING,
  base_ref STRING,
  head_ref STRING
)
PARTITIONED BY (attempt_id STRING, experiment_year INT)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.JsonSerDe'
STORED AS TEXTFILE
LOCATION 'hdfs://namenode:8020/project-health/hive/catalog/pull_requests';

CREATE EXTERNAL TABLE IF NOT EXISTS project_health.contributors (
  schema_version INT,
  resource STRING,
  repo STRING,
  source_run_id STRING,
  record_id STRING,
  event_time STRING,
  collected_at STRING,
  actor_login STRING,
  user_id BIGINT,
  login STRING,
  contributions BIGINT,
  `type` STRING
)
PARTITIONED BY (attempt_id STRING, experiment_year INT)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.JsonSerDe'
STORED AS TEXTFILE
LOCATION 'hdfs://namenode:8020/project-health/hive/catalog/contributors';

CREATE EXTERNAL TABLE IF NOT EXISTS project_health.releases (
  schema_version INT,
  resource STRING,
  repo STRING,
  source_run_id STRING,
  record_id STRING,
  event_time STRING,
  collected_at STRING,
  actor_login STRING,
  release_id BIGINT,
  tag_name STRING,
  name STRING,
  created_at STRING,
  published_at STRING,
  draft BOOLEAN,
  prerelease BOOLEAN,
  author_login STRING
)
PARTITIONED BY (attempt_id STRING, experiment_year INT)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.JsonSerDe'
STORED AS TEXTFILE
LOCATION 'hdfs://namenode:8020/project-health/hive/catalog/releases';

CREATE EXTERNAL TABLE IF NOT EXISTS project_health.run_summaries (
  schema_version INT,
  repo STRING,
  source_run_id STRING,
  generated_at STRING,
  granularity STRING,
  period_start STRING,
  period_end STRING,
  period_count INT,
  totals STRUCT<
    commit_count:BIGINT,
    issue_opened_count:BIGINT,
    issue_closed_count:BIGINT,
    pr_opened_count:BIGINT,
    pr_closed_count:BIGINT,
    pr_merged_count:BIGINT,
    release_count:BIGINT,
    pr_merge_rate:DOUBLE,
    active_contributor_peak:BIGINT,
    issue_closed_duration_sample_count:BIGINT,
    pr_merged_duration_sample_count:BIGINT
  >,
  snapshot STRUCT<contributor_count:BIGINT, contribution_total:BIGINT, collected_at:STRING>
)
PARTITIONED BY (attempt_id STRING, experiment_year INT)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.JsonSerDe'
STORED AS TEXTFILE
LOCATION 'hdfs://namenode:8020/project-health/hive/catalog/run_summaries';

CREATE EXTERNAL TABLE IF NOT EXISTS project_health.monthly_metrics (
  schema_version INT,
  repo STRING,
  source_run_id STRING,
  period STRING,
  period_start STRING,
  period_end STRING,
  commit_count BIGINT,
  issue_opened_count BIGINT,
  issue_closed_count BIGINT,
  pr_opened_count BIGINT,
  pr_closed_count BIGINT,
  pr_merged_count BIGINT,
  pr_merge_rate DOUBLE,
  active_contributor_count BIGINT,
  release_count BIGINT,
  issue_closed_duration_sample_count BIGINT,
  issue_closed_median_days DOUBLE,
  pr_merged_duration_sample_count BIGINT,
  pr_merged_median_days DOUBLE
)
PARTITIONED BY (attempt_id STRING, experiment_year INT)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.JsonSerDe'
STORED AS TEXTFILE
LOCATION 'hdfs://namenode:8020/project-health/hive/catalog/monthly_metrics';
