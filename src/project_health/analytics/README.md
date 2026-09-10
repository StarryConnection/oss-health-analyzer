# 业务分析

本目录负责从 `data/processed` 的标准化 JSONL 计算活跃度指标，并在后续阶段完成健康度评分、趋势判断和变化原因分析。当前只实现本地 Python 月度活跃度指标，不访问网络，不依赖数据库、Spark 或 HDFS。

## 运行方式

从仓库根目录执行：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.cli `
  --input-dir data/processed/<owner>__<repo>/<run-id> `
  --output-dir data/curated
```

输入必须是处理成功的标准化运行目录，且包含 `manifest.json` 和五个资源 JSONL 文件。输出写入 `data/curated/<owner>__<repo>/<run-id>/`；已有输出目录不会被覆盖。

## 输出格式

```text
data/curated/
└── owner__repo/
    └── <source-run-id>/
        ├── summary.json
        └── metrics.jsonl
```

`metrics.jsonl` 每行对应一个连续月份，包含：

- Commit、Issue、Pull Request 和 Release 数量；
- Issue 关闭数、PR 关闭数和 PR 合并数；
- PR 合并率，范围为 0 到 1，保留 4 位小数；
- 月度活跃贡献者数量；
- Issue 关闭时长和 PR 合并时长的中位数，单位为天，保留 2 位小数；
- 每个时长指标的有效样本数。

没有可计算的比例或时长时使用 `null`。无事件数据时，`metrics.jsonl` 为空，summary 的时间范围为空。

## 指标规则

- 创建数量按 `event_time` 所在月份统计。
- Issue 关闭数按 `closed_at` 所在月份统计。
- PR 关闭数按 `closed_at` 所在月份统计。
- PR 合并数按 `merged_at` 所在月份统计。
- Release 数按 `event_time` 所在月份统计。
- PR 合并率为 `pr_merged_count / pr_closed_count`，关闭数为 0 时返回 `null`。
- 生命周期时长为关闭或合并时间减创建时间，只统计非负时长，并按动作月份归属。
- 活跃贡献者使用 Commit、Issue 和 PR 的 `actor_login` 按月去重。
- Contributor 文件只用于 summary 中的快照人数和贡献次数，不人为分配到月份。

首版不计算 Issue 关闭率、Issue 月末积压量、健康度分数和趋势等级；这些规则需要完整历史数据和后续业务模型确认。
