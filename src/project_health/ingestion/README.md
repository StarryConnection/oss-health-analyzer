# 数据采集

本目录当前只负责从 GitHub REST API 本地同步采集开源项目数据，覆盖 Commit、Issue、Pull Request、Contributor 和 Release。GH Archive 未接入；现有指标不依赖它，数据源范围与限制见[数据源决策](../../../docs/experiments/data_sources.md)。

## 当前入口

从仓库根目录运行：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.ingestion.cli `
  --repo octocat/Hello-World `
  --since 2026-01-01 `
  --until 2026-01-31
```

Token 只从 `GITHUB_TOKEN` 环境变量读取。CLI 会加载仓库根目录的 `.env`，不支持命令行 Token 参数。

Issues 请求会把窗口起点作为 GitHub API 的 `since`（最后更新时间下限）发送，同时仍在本地按 `created_at` 严格过滤采集窗口。这样可以跳过与当前窗口无关的历史分页，而不会把旧 Issue 因为近期更新误计入窗口。

批量采集使用仓库根目录的 JSON 配置，配置中的仓库按声明顺序串行执行：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.ingestion.batch_cli `
  --config config/repositories.example.json `
  --output-dir data/raw
```

执行配置检查而不加载 Token 或访问 GitHub：

```powershell
python -m project_health.ingestion.batch_cli `
  --config config/repositories.example.json `
  --dry-run
```

批量配置使用 `schema_version: 1`，必须包含 `since`、`until`、`per_page`、`max_pages` 和非空的 `repositories` 数组。所有配置会在第一次请求前完成校验，仓库不能重复，时间范围和分页参数沿用单仓库采集规则。

## 模块边界

- `github_client.py`：只负责 GET 请求、请求头、分页、有限重试和限流处理。
- `collector.py`：负责资源端点、时间窗口、Issue/PR 区分和采集流程编排。
- `storage.py`：负责每次运行的目录、JSONL 文件和 manifest 原子写入。
- `cli.py`：负责参数解析、环境变量加载和退出码。
- `batch.py`：负责批量配置校验、串行编排和批量 manifest。
- `batch_cli.py`：负责批量采集命令行参数、`.env` 加载和部分失败退出码。

采集模块不计算健康度指标，也不直接连接 MySQL、Hive、HDFS 或 Spark。采集结果先保存为本地 JSONL，后续由 `processing` 模块清洗和转换。

## 输出约定

每次采集写入独立 UTC 运行目录：

```text
data/raw/<owner>__<repo>/<UTC-run-id>/
├── commits.jsonl
├── issues.jsonl
├── pull_requests.jsonl
├── contributors.jsonl
├── releases.jsonl
└── manifest.json
```

真实数据和临时文件由根目录 `.gitignore` 排除，不应提交到仓库。

批量采集仍然为每个仓库生成独立的单仓库运行目录，并额外写入批量汇总：

```text
data/raw/
├── <owner>__<repo>/<UTC-run-id>/     # 单仓库 JSONL 和 manifest
└── batches/<batch-id>/manifest.json  # 批量状态和各仓库结果
```

批量任务使用一个 GitHub 客户端串行采集。单个仓库失败时会记录脱敏后的错误并继续后续仓库，但只要存在失败项，批量 manifest 的最终状态就是 `failed`，CLI 返回非零退出码。批量 manifest 不包含 Token 或绝对本地路径。
