# 业务分析

本目录负责从标准化数据计算月度活跃度指标、健康度基线评分和趋势，并在后续阶段继续校准模型和扩展变化原因分析。当前实现只使用本地 Python，不访问网络，不依赖数据库、Spark 或 HDFS。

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
        ├── metrics.jsonl
        └── health.json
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

首版不计算 Issue 关闭率和 Issue 月末积压量；健康度分数和趋势等级见下节，当前仍属于待校准的 baseline-v1。

## 健康度评分与趋势

健康度 CLI 读取同一指标运行目录中的 `summary.json` 和 `metrics.jsonl`，输出 `health.json`。默认不覆盖已经存在的输出文件：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.health_cli `
  --input-dir data/curated/<owner>__<repo>/<run-id>
```

也可以用 `--output-file` 指定其他 JSON 路径。`health.json` 保存模型版本、整体分数、月度分数、等级、趋势和组件变化驱动因素。

当前 `baseline-v1` 仅用于本地流程验证，规则如下：

- 活动度（40%）：Commit、Issue、PR 和 Release 数量分别按 10、10、10、1 的月度上限归一化后取平均。
- 协作度（35%）：活跃贡献者按 5 人上限归一化，与可用的 PR 合并率取平均；没有关闭 PR 时不强行补 0。
- 响应度（25%）：Issue 关闭和 PR 合并生命周期按 30 天上限反向归一化后取平均；没有有效样本时为 `null`。
- 缺少响应度时只按可用组件重新归一化权重，不把“没有观测数据”当成低分。
- 评分范围为 0–100：`healthy`（80 分及以上）、`stable`（60–79.99）、`warning`（40–59.99）、`risk`（40 分以下）。没有可评分数据时为 `unknown`。
- 月度趋势比较相邻月份的评分，变化达到 5 分才标记为 `up` 或 `down`，首个月份标记为 `baseline`。
- 变化驱动因素列出变化达到 5 分的组件，便于后续 Web 页面解释趋势。

整体分数是所有可评分月份的平均值，整体趋势比较第一个和最后一个可评分月份。该模型的权重、上限和等级阈值是可替换的初始假设，不代表最终论文结论；后续应结合文献、完整历史样本和实验结果校准。
