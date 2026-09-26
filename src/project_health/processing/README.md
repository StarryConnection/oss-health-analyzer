# 数据处理

本目录负责把一次成功的 GitHub 原始采集运行转换为可供指标计算使用的标准化 JSONL。处理流程使用普通 Python，不访问 GitHub，也不依赖 Spark、HDFS、Hive 或数据库。

## 运行方式

从仓库根目录执行：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.processing.cli `
  --input-dir data/raw/<owner>__<repo>/<run-id> `
  --output-dir data/processed
```

`--input-dir` 必须指向采集成功且包含 `manifest.json` 和五个资源 JSONL 的运行目录。处理结果沿用源仓库和运行 ID，写入 `data/processed/<owner>__<repo>/<run-id>/`。处理 manifest 会复制源采集窗口的 `window.start` 和 `window.end_exclusive`，供后续指标层审计动作是否发生在同一窗口内。

## 标准化记录

每条记录包含以下公共字段：

```json
{
  "schema_version": 1,
  "resource": "commit",
  "repo": "owner/name",
  "source_run_id": "run-id",
  "record_id": "stable-id",
  "event_time": "2026-01-01T12:00:00Z",
  "collected_at": "2026-01-02T00:00:00Z",
  "actor_login": "user",
  "raw": {}
}
```

Commit、Issue、Pull Request、Contributor 和 Release 在公共字段之外保留各自的分析字段；未映射的 GitHub 字段完整保存在 `raw` 中。所有时间转换为带 `Z` 的 UTC ISO 8601 格式，Contributor 的 `event_time` 为 `null`，使用 `collected_at` 表示快照时间。

## 清洗规则

- 每个资源独立处理并保持输入顺序。
- 仅在单次运行内去重，重复记录保留第一次出现的记录。
- Commit 使用 `sha`，Issue/PR 使用 GitHub `id` 回退到 `number`，Contributor 使用用户 ID 回退到 `login`，Release 使用 Release ID 回退到 `tag_name`。
- 缺少稳定 ID、关键时间无法解析、超出源时间窗口、字段类型错误或 Issue 中出现 Pull Request 标记时，跳过该条记录并在处理 manifest 中统计原因。
- 输入源 manifest 失败、资源文件缺失或输出失败时，整批处理失败。
- 原始 `closed_at` 和 `merged_at` 保留在标准化记录中；是否参与当前采集窗口的指标统计由指标层依据 processed manifest 的窗口判断。

真实处理结果默认被 Git 忽略；源 `data/raw` 文件不会被修改。

## 失败后的重跑

处理会拒绝覆盖已有的 `<owner>__<repo>/<run-id>` 输出目录。若一次处理留下失败目录，原始采集运行仍保留；可指定新的处理根目录重新处理同一源运行：

```powershell
python -m project_health.processing.cli `
  --input-dir data/raw/<owner>__<repo>/<run-id> `
  --output-dir data/processed/retry-<retry-id>
```

批量流水线若需要从同一批原始数据重新执行，应同时使用新的 `--processed-root`、`--curated-root` 和 `--report-file`，否则已有身份目录或报告会触发冲突并保留原结果。流水线会从头处理批次，不会续跑失败阶段或只处理失败仓库；完整命令见[实验复现指南](../../../docs/experiments/README.md#复现入口)。

需要进行分布式链路验证时，使用
[bigdata/README.md](../bigdata/README.md) 中的可选 Spark parity 命令。该适配层只读取
标准化 JSONL 并与现有 metrics.jsonl 对照，不让 Web 层直接依赖 Spark 细节。
