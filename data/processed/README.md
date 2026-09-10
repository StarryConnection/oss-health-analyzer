# 处理数据

存放完成格式统一、去重和基础清洗后的中间数据。真实数据默认不提交到 Git，处理结果沿用原始采集的仓库标识和运行 ID。

## 目录结构

```text
data/processed/
└── owner__repo/
    └── <source-run-id>/
        ├── commits.jsonl
        ├── issues.jsonl
        ├── pull_requests.jsonl
        ├── contributors.jsonl
        ├── releases.jsonl
        └── manifest.json
```

## 运行标准化

```powershell
$env:PYTHONPATH = "src"
python -m project_health.processing.cli `
  --input-dir data/raw/<owner>__<repo>/<run-id> `
  --output-dir data/processed
```

输入必须是采集成功的运行目录。处理层不会访问网络，也不会修改原始 JSONL。

## 记录格式

每行是一个 JSON 对象，包含 `schema_version`、`resource`、`repo`、`source_run_id`、`record_id`、`event_time`、`collected_at`、`actor_login` 和完整的 `raw` 字段。资源专属字段直接放在记录顶层，未映射字段保留在 `raw` 中。

处理 manifest 的每类资源统计 `input_records`、`written`、`invalid`、`duplicates`、`skipped` 和 `invalid_reasons`，并记录整体 `success` 或 `failed` 状态。
