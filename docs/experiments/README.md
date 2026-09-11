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

## 人工标注限制

当前没有专家标注数据，因此不会自动拟合新权重，也不会把 `calibrated-v1` 升级为最终模型。后续填写 `health_annotations.example.csv` 的副本时，应记录仓库、月份、专家等级、置信度、判断理由和标注者，并另行制定标注一致性和参数优化方案。

## 本地验证记录

已使用固定配置完成一次完整真实实验：批次 `20260911T010314970330Z` 的 5 个仓库均成功采集、标准化、计算指标并生成两种健康度结果；实验评估报告 `data/reports/experiments/health-v1-2025-final.json` 状态为 `success`，5 个仓库全部 eligible，均有 12 个月数据。报告仍标记 `provisional: true`，只表示真实样本验证完成，不表示已经得到最终论文模型。
