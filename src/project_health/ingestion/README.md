# 数据采集

本目录负责从 GitHub REST API 和后续的 GH Archive 获取开源项目的原始开发行为数据。当前已实现 GitHub REST API 的本地同步采集，覆盖 Commit、Issue、Pull Request、Contributor 和 Release。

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

## 模块边界

- `github_client.py`：只负责 GET 请求、请求头、分页、有限重试和限流处理。
- `collector.py`：负责资源端点、时间窗口、Issue/PR 区分和采集流程编排。
- `storage.py`：负责每次运行的目录、JSONL 文件和 manifest 原子写入。
- `cli.py`：负责参数解析、环境变量加载和退出码。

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
