# 真实样本实验

本目录保存计划 9 的实验说明和人工标注准备材料。真实采集数据、标准化数据、指标结果、健康度文件和实验报告都放在 `data/` 下，并由 Git 忽略。

## 固定实验设计

- 仓库：`pallets/flask`、`fastapi/fastapi`、`psf/requests`、`django/django`、`pandas-dev/pandas`。
- 时间窗口：2025-01-01 至 2025-12-31，实际 UTC 区间为 `[2025-01-01T00:00:00Z, 2026-01-01T00:00:00Z)`。
- 分页：每页 100 条，最多 500 页。高活跃仓库可能超过原先的 100 页上限；提高上限只为避免完整年度数据被提前截断，不改变记录过滤规则。
- 模型：同时读取 `baseline-v1` 和 `calibrated-v1` 的既有输出。
- 结论状态：报告固定为 `provisional: true`，当前只用于真实样本验证和候选模型筛选。

## 运行顺序

```powershell
cd D:\作业\毕设\项目
$env:PYTHONPATH = "src"

python -m project_health.ingestion.batch_cli `
  --config config/repositories.experiment.json `
  --output-dir data/raw

python -m project_health.pipeline_cli `
  --input-manifest data/raw/batches/<batch-id>/manifest.json `
  --report-file data/reports/batch_pipeline/<batch-id>.json

python -m project_health.analytics.experiment_cli `
  --pipeline-report data/reports/batch_pipeline/<batch-id>.json `
  --experiment-id health-v1-2025 `
  --output-file data/reports/experiments/health-v1-2025.json
```

评估器不会重新采集、重新计算或修改输入。它检查四个流水线阶段、raw/processed manifest、实验窗口、窗口外动作、处理异常、指标月份数量、指标结构和两种模型身份，然后生成跨仓库排名、模型分数差和数据覆盖摘要。任意仓库不满足门槛时仍生成报告，但整体 `status` 为 `failed`，报告不得用于最终论文结论。

## 时间边界说明

Issue 或 Pull Request 可以在实验窗口内创建，却在实验窗口结束后关闭或合并。原始时间和标准化记录完整保留；指标层只统计窗口内的关闭、合并和生命周期样本，并在实验报告中记录窗口外动作数量。没有窗口字段的旧 processed manifest 会被标记为 `legacy_window_unavailable`，不能进入论文实验比较。

## 计划 10 人工标注工作流

首轮人工标注固定覆盖计划 9 的 5 个仓库和 2025 年 12 个月，共 60 个 repository-month。生成待填写模板：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.annotation_cli prepare `
  --experiment-report data/reports/experiments/health-v1-2025-final.json `
  --output-file data/annotations/模板/health-v1-2025.csv
```

模板表头为 `repo,period,expert_level,confidence,reason,annotator`，只预填仓库和月份；其他字段为空表示待标注。只有显式填写 `unknown` 才表示人工判断为未知。已完成标注的等级必须为 `healthy`、`stable`、`warning`、`risk` 或 `unknown`，置信度为 0 到 1，且必须填写标注者。重复键、非法值、未知仓库或未知月份会导致整批拒绝。

流程兼容多个标注者。同一 repository-month 采用多数投票，最高票并列时共识为 `unknown`；置信度只记录，不参与加权。基础报告会统计待标注数、冲突数、并列数、共识覆盖率和原始一致率，不引入 Kappa。

填写 CSV 后运行离线评估：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.annotation_cli evaluate `
  --experiment-report data/reports/experiments/health-v1-2025-final.json `
  --annotations data/annotations/人工标注/health-v1-2025.csv `
  --curated-root data/curated `
  --output-file data/reports/annotations/health-v1-2025.json
```

评估器只读取已有实验报告和两个 health 文件，比较 baseline-v1 与 calibrated-v1 的准确率、宏平均 F1、各等级 precision/recall/F1 和混淆矩阵。部分标注生成 `draft` 报告并返回 0；60 条样本全部有非 `unknown` 共识且至少覆盖 3 个等级后，才标记为可用于正式模型比较。当前仍不自动拟合权重，`provisional: true` 仍然有效。

## 本地验证记录

已使用固定配置完成一次完整真实实验：批次 `20260911T010314970330Z` 的 5 个仓库均成功采集、标准化、计算指标并生成两种健康度结果；实验评估报告 `data/reports/experiments/health-v1-2025-final.json` 状态为 `success`，5 个仓库全部 eligible，均有 12 个月数据。报告仍标记 `provisional: true`，只表示真实样本验证完成，不表示已经得到最终论文模型。

## 计划 14：2024/2025 多年度实验

计划 14 固定继续使用上述 5 个仓库，新增 2024-01-01 至 2024-12-31 的完整年度窗口，实际区间为 [2024-01-01T00:00:00Z, 2025-01-01T00:00:00Z)。2025 年报告作为只读基准，不覆盖、不重算。

2024 年批量采集完成后，先运行本地流水线和 experiment_cli，再使用 longitudinal_cli 生成跨年度报告。2024 年暂不进行人工标注，也不将 2025 年标签迁移到 2024 年；跨年度报告只比较指标、健康度分数、等级、趋势和数据质量，并保持 provisional=true。

本地真实验证已完成：批次 20260920T132121422761Z 的 5 个仓库全部成功，2024 年实验报告为 success，5 个仓库各有 12 个月有效数据；跨年度报告为 success。2024 年 baseline-v1 仓库平均分为 79.00，2025 年为 73.43；calibrated-v1 分别为 80.30 和 74.73。两种模型均未发生年度整体健康等级变化，趋势方向变化分别为 3 个和 4 个仓库。以上结果只用于 provisional 候选模型比较。

## 计划 15：跨年度论文材料包

计划 15 将 2024/2025 两年度的真实样本结果整理为论文使用的可复现材料，不重新采集或重算：

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.longitudinal_export_cli --longitudinal-report data/reports/experiments/health-v1-2024-2025.json --annual-reports data/reports/experiments/health-v1-2025-final.json data/reports/experiments/health-v1-2024.json --annotation-report data/reports/annotations/health-v1-2025-identities-verified.json --curated-root data/curated --output-dir data/reports/thesis/health-v1-2024-2025-reproducible

材料包包含 repository_comparison.csv、monthly_metrics.csv、data_quality.csv、model_evaluation.json、manifest.json 和 report.md。monthly_metrics.csv 包含 120 条仓库年度月份记录，作为图表数据；data_quality.csv 包含 10 条仓库年度质量和窗口审计记录。

2024 年没有人工标签，不能使用 2025 年标签推断 2024 年模型 accuracy 或 F1。当前输出始终为 provisional=true，不构成最终论文模型或因果结论。图表衍生文件应继续只读取该材料包中的 CSV/JSON。

## 计划 16：论文材料包审计

计划 15 的材料包生成后，可使用以下命令做交付前复现验收：

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.thesis_audit_cli --package-dir data/reports/thesis/health-v1-2024-2025-reproducible --output-file data/reports/thesis/health-v1-2024-2025-reproducible-audit.json

论文图表衍生文件只读取上述材料包中的 CSV/JSON：

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.thesis_artifacts_cli --package-dir data/reports/thesis/health-v1-2024-2025-reproducible --output-dir data/reports/thesis/health-v1-2024-2025-reproducible/paper-assets

审计只读材料包中的 manifest、CSV、JSON 和 Markdown。它检查 5 个仓库、2024/2025 年度覆盖、120 条月度数据、10 条质量记录、候选模型范围、2024 年未进行人工标注以及隐私边界。报告状态为 success 才表示材料包通过当前结构验收；provisional=true 始终保留。
