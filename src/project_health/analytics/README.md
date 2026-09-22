# 业务分析

本目录负责从标准化数据计算月度活跃度指标、健康度评分和趋势，并提供本地模型对比与敏感性评估。当前实现只使用本地 Python，不访问网络，不依赖数据库、Spark 或 HDFS。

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

如果 processed manifest 包含 `window.start` 和 `window.end_exclusive`，Issue 的关闭以及 PR 的关闭、合并动作只在左闭右开窗口 `[start, end_exclusive)` 内参与统计。窗口外动作不会从标准化记录中删除，因此仍可用于后续审计，但不会制造窗口外月份。旧的、没有窗口字段的 processed manifest 继续按历史行为计算，以保持本地旧样例兼容；这类运行不应直接作为计划 9 的论文实验样本。

首版不计算 Issue 关闭率和 Issue 月末积压量；健康度分数和趋势等级见下节，当前模型仍属于需要真实样本和论文依据验证的候选版本。

## 健康度评分与趋势

健康度 CLI 读取同一指标运行目录中的 `summary.json` 和 `metrics.jsonl`，输出 `health.json`。默认不覆盖已经存在的输出文件：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.health_cli `
  --input-dir data/curated/<owner>__<repo>/<run-id>
```

也可以用 `--output-file` 指定其他 JSON 路径。`health.json` 保存模型版本、整体分数、月度分数、等级、趋势和组件变化驱动因素。

当前 `baseline-v1` 用于保持已有结果兼容，规则如下：

- 活动度（40%）：Commit、Issue、PR 和 Release 数量分别按 10、10、10、1 的月度上限归一化后取平均。
- 协作度（35%）：活跃贡献者按 5 人上限归一化，与可用的 PR 合并率取平均；没有关闭 PR 时不强行补 0。
- 响应度（25%）：Issue 关闭和 PR 合并生命周期按 30 天上限反向归一化后取平均；没有有效样本时为 `null`。
- 缺少响应度时只按可用组件重新归一化权重，不把“没有观测数据”当成低分。
- 评分范围为 0–100：`healthy`（80 分及以上）、`stable`（60–79.99）、`warning`（40–59.99）、`risk`（40 分以下）。没有可评分数据时为 `unknown`。
- 月度趋势比较相邻月份的评分，变化达到 5 分才标记为 `up` 或 `down`，首个月份标记为 `baseline`。
- 变化驱动因素列出变化达到 5 分的组件，便于后续 Web 页面解释趋势。

整体分数是所有可评分月份的平均值，整体趋势比较第一个和最后一个可评分月份。模型参数集中在仓库根目录的 `config/health_models.json`，生成的 `health.json` 会嵌入实际使用的参数，便于追溯。

## 模型配置和候选版本

模型配置文件使用 `schema_version: 1`，每个模型包含组件权重、活动指标上限、活跃贡献者上限、生命周期上限、等级阈值和趋势阈值。当前提供：

- `baseline-v1`：活动度、协作度和响应度权重为 0.40、0.35、0.25，保持现有默认行为。
- `calibrated-v1`：权重为 0.35、0.35、0.30，适度提高响应度影响；其他参数暂时与 baseline-v1 相同。

显式生成候选模型结果时，默认输出为 `health-calibrated.json`，不会覆盖 `health.json`：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.health_cli `
  --input-dir data/curated/<owner>__<repo>/<run-id> `
  --model calibrated-v1
```

也可以使用 `--model-config` 指定一份用于本地实验的配置文件。配置不合法、模型不存在或输出文件已存在时命令失败。

## 初步校准评估

评估命令对同一指标运行同时计算两个模型，并输出整体分数、等级、月度分数变化、固定场景约束检查和单因素敏感性结果：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.calibration_cli `
  --input-dir data/curated/<owner>__<repo>/<run-id> `
  --output-file data/reports/health_calibration.json
```

评估使用本地固定场景验证指标变化方向、分数范围、等级边界、趋势阈值和缺少响应度数据时的处理方式。报告的 `provisional` 为 `true`；当前有限专家参考标签、真实仓库数量和实验窗口仍不足以把 `calibrated-v1` 作为最终论文模型。

## 真实样本实验评估

计划 9 使用 `config/repositories.experiment.json` 固定的 5 个公开仓库和 2025 年全年窗口。实验配置每页请求 100 条、最多 500 页；页数上限是针对高活跃仓库的完整性保护，不改变时间窗口或指标定义。批量采集、批量分析完成后，实验评估器只读取已有结果，不重新访问 GitHub 或执行评分：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.experiment_cli `
  --pipeline-report data/reports/batch_pipeline/<batch-id>.json `
  --experiment-id health-v1-2025 `
  --raw-root data/raw `
  --processed-root data/processed `
  --curated-root data/curated `
  --output-file data/reports/experiments/health-v1-2025.json
```

评估器检查批量流水线阶段、raw/processed manifest 状态、固定窗口一致性、窗口外关闭/合并动作、处理异常数量、指标 schema、至少 6 个月有效数据以及两种 health 文件的身份和模型名称。只有全部门槛通过的仓库才进入模型排名；部分失败仍会写出 `status: failed` 的报告，CLI 返回非零退出码。

报告包括每个仓库的指标摘要、Contributor 快照、资源覆盖、响应度样本、baseline-v1 与 calibrated-v1 模型摘要、分数差、稳定排名和等级/趋势变化统计。`provisional: true` 表示报告是候选模型的真实样本验证，不是最终论文结论；没有人工标注时不得据此宣称模型已经完成最终校准。人工标注字段和允许值见 `docs/experiments/health_annotations.example.csv`。

## 人工健康度标注工作流

计划 10 固定使用计划 9 的 5 个仓库和 2025 年 12 个月，共 60 个 repository-month 样本。先生成待填写 CSV：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.annotation_cli prepare `
  --experiment-report data/reports/experiments/health-v1-2025-final.json `
  --output-file data/annotations/模板/health-v1-2025.csv
```

CSV 表头为 `repo,period,expert_level,confidence,reason,annotator`。模板只填 `repo` 和 `period`，其余空字段表示待标注，不等于 `unknown`。完成标注时，等级必须是 `healthy`、`stable`、`warning`、`risk` 或 `unknown`，`confidence` 使用 0 到 1 的小数，`annotator` 必须非空；同一个 `repo + period + annotator` 不得重复。CSV 结构错误会整批拒绝。

同一个 repository-month 有多个标注者时采用多数投票，最高票并列时共识为 `unknown`；`confidence` 只用于记录和后续统计，不参与投票。标注数据和生成报告放在 `data/` 下并被 Git 忽略。

填写 CSV 后运行标签评估：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.annotation_cli evaluate `
  --experiment-report data/reports/experiments/health-v1-2025-final.json `
  --annotations data/annotations/人工标注/health-v1-2025.csv `
  --curated-root data/curated `
  --output-file data/reports/annotations/health-v1-2025.json
```

评估器只读取已有实验报告和两个 health 文件，不重新采集、不重新评分，也不修改 `config/health_models.json`。报告使用共识等级比较 baseline-v1 和 calibrated-v1 的 accuracy、宏平均 F1、各等级 precision/recall/F1 和混淆矩阵。空值表示待标注，显式 `unknown` 不参与模型指标。输入结构正确但标注未完成时报告状态为 `draft`，CLI 返回 0；60 条样本全部有非 `unknown` 共识且至少覆盖 3 个等级后才标记为可用于正式模型比较。没有人工标注时，结果仍不能作为最终论文模型结论。

## 论文实验材料导出

计划 13 的导出器将计划 9 实验报告、计划 10 标注评估报告和已有 curated 月度结果整理为论文材料包。它只在本地读取 JSON/JSONL，不访问 GitHub、不读取 .env 或 Token，也不重新采集、标准化、计算指标或评分。

执行命令：

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.thesis_export_cli --experiment-report data/reports/experiments/health-v1-2025-final.json --annotation-report data/reports/annotations/health-v1-2025-identities-verified.json --curated-root data/curated --output-dir data/reports/thesis/health-v1-2025-reproducible

导出器要求实验报告和标注评估报告均为 schema_version 1、status success，标注报告 usable_for_calibration 为 true，并覆盖 5 个仓库和 60 条非 unknown repository-month 样本。还会校验 curated 的 summary、metrics.jsonl、health.json 和 health-calibrated.json 身份与月份。

输出包括 manifest.json、repository_comparison.csv、monthly_metrics.csv、data_quality.csv、model_evaluation.json 和 report.md。前两类 CSV 分别提供仓库排名与 60 条月度指标；数据质量表提供处理异常、窗口外动作和资源覆盖；模型评估 JSON 只保留标注覆盖、一致性、accuracy、宏平均 F1、各等级指标和混淆矩阵等聚合字段。

由于计划 9 实验报告只保存仓库级指标汇总，monthly_metrics.csv 使用对应 curated 运行目录中的已生成结果补齐。curated 只读且不会被修改。输出目录已存在时拒绝覆盖，所有生成结果继续由 data/reports/ 的忽略规则排除。

材料包始终保留 provisional=true。它表示有限仓库、单年度窗口和现有人工标注下的候选模型实验材料，不代表最终论文模型结论，也不会自动修改 config/health_models.json。

## 计划 14：多年度真实实验与跨年度比较

实验评估器现在支持通过 experiment-config 传入年度配置。未传配置时保持 2025 年配置兼容；2024 年实验使用独立的 config/repositories.experiment.2024.json，并校验窗口、仓库集合、分页参数和批量 manifest 一致。

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.experiment_cli --pipeline-report data/reports/batch_pipeline/<2024-batch-id>.json --experiment-id health-v1-2024 --experiment-config config/repositories.experiment.2024.json --raw-root data/raw --processed-root data/processed --curated-root data/curated --output-file data/reports/experiments/health-v1-2024.json

跨年度比较使用 longitudinal_cli，将 2024 和 2025 两份成功实验报告按固定仓库配对，输出年度分数、等级、趋势、排名变化、分数差和数据质量摘要：

    python -m project_health.analytics.longitudinal_cli --reports data/reports/experiments/health-v1-2024.json data/reports/experiments/health-v1-2025-final.json --output-file data/reports/experiments/health-v1-2024-2025.json

比较器只读取报告中的聚合结果，不访问 raw、processed、GitHub 或 .env，也不把 2025 年人工标签迁移到 2024 年。2024 年没有 accuracy、F1 或混淆矩阵，所有跨年度结果保持 provisional=true。

真实验证批次为 20260920T132121422761Z：5 个仓库均完成处理、指标和双模型评分，实验评估报告状态为 success，跨年度报告输出到 data/reports/experiments/health-v1-2024-2025.json。2024 年不进行人工标注。

## 计划 15：跨年度论文材料导出

计划 15 使用现有的 2024/2025 年度实验报告、跨年度比较报告、2025 四位标注者评估报告和 curated 月度结果生成论文材料包：

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.longitudinal_export_cli --longitudinal-report data/reports/experiments/health-v1-2024-2025.json --annual-reports data/reports/experiments/health-v1-2024.json data/reports/experiments/health-v1-2025-final.json --annotation-report data/reports/annotations/health-v1-2025-identities-verified.json --curated-root data/curated --output-dir data/reports/thesis/health-v1-2024-2025-reproducible

导出器只读取本地结果，不访问 GitHub、不读取 .env、Token、raw 或 processed，也不重新计算指标和健康度。输出目录包含仓库比较、120 条月度指标、10 条质量摘要、模型评估 JSON 和 Markdown 总结。

月度 CSV 同时包含 Commit、Issue、PR、Contributor、Release、生命周期、PR 合并率，以及两个模型的月度总分、等级和 activity/collaboration/responsiveness 组件分数，可直接用于后续论文图表制作。排名使用非空分数优先、分数降序、仓库升序和运行 ID 升序；rank_change 为 2025 排名减去 2024 排名。

2024 年不进行人工标注，2025 年只保留人工评估聚合字段；因此导出结果不包含 2024 年 accuracy、F1 或混淆矩阵，也不复制标注理由、标注者姓名和完整 CSV。所有材料保持 provisional=true，只能作为当前实验整理和候选模型比较依据。

## 计划 16：论文材料包质量审计

跨年度导出的 manifest 现附 provenance：44 个输入文件的 SHA-256、生成代码版本、Python 版本和代码文件哈希。导出前后校验输入哈希，变化则中止。参考配置哈希只代表导出时文件；实际评分参数以 health 输入内嵌模型为准。历史材料包保持不变，新导出须选新目录。

统计语义见 docs/experiments/data_dictionary.md；实验写作及图表字段说明见 docs/experiments/thesis_chapter_draft.md。

thesis_audit.py 和 thesis_audit_cli.py 对计划 15 生成的跨年度材料包做离线验收。审计消费材料包自身，不重新读取原始数据、标准化数据或 curated 运行目录。

运行命令：

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.thesis_audit_cli --package-dir data/reports/thesis/health-v1-2024-2025-reproducible --output-file data/reports/thesis/health-v1-2024-2025-reproducible-audit.json

生成论文表格和 SVG 图表衍生包：

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.thesis_artifacts_cli --package-dir data/reports/thesis/health-v1-2024-2025-reproducible --output-dir data/reports/thesis/health-v1-2024-2025-reproducible/paper-assets

衍生包只消费材料包中的 CSV/JSON，包含可重建的 Markdown 表格和 SVG 图表；它不读取 raw、processed、curated 或人工标注 CSV。材料包和衍生包均保留 provisional=true。

审计内容包括六个必需文件、manifest 状态、仓库和年度覆盖、120 条月度记录、10 条质量记录、排名和分数差、双模型摘要、2024 年无人工标注以及敏感字段检查。内容错误会写入 status=failed 的脱敏审计报告并返回 1；缺少目录、输出已存在或无法写入时直接失败。审计结果保持 provisional=true，不代表最终论文模型结论。
