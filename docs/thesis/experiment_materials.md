# 论文实验章节定稿材料

本文档是论文实验章节的事实核对和图表编排材料。它只引用已经生成并通过审计的本地材料包，不替代论文正文，也不把当前候选模型结果表述为最终结论。

本文范围为早期 `baseline-v1` 和 `calibrated-v1` 的 2024–2025 年度对照。后续修订稿的五维回溯、真实在线规模及独立盲评状态已按各自的试验范围留档。[修订稿实验结果](experiment_chapter_draft.md#修订稿实验结果)

## 1. 权威材料来源

早期年度对照的结果统一来自以下目录。

    data/reports/thesis/health-v1-2024-2025-reproducible/

材料包状态为 `success`，`provisional=true`，包含：

- 5 个固定公开仓库；
- 2024 和 2025 两个完整 UTC 自然年度；
- 120 条 repository-month 月度记录；
- 2025 年 60 条人工共识标签；
- baseline-v1 和 calibrated-v1 两种候选模型；
- 44 个输入文件的 SHA-256、运行环境和代码版本信息。

材料包已经通过 46/46 项离线审计。还原该年度对照的表格和图表时，沿用目录中的 CSV 与 JSON。

## 2. 实验对象和数据边界

|仓库|2024 运行 ID|2025 运行 ID|
|---|---|---|
|django/django|20260920T132619691847Z|20260911T010926765897Z|
|fastapi/fastapi|20260920T132244454524Z|20260911T010452662845Z|
|pallets/flask|20260920T132121422761Z|20260911T010314970330Z|
|pandas-dev/pandas|20260920T133431164988Z|20260911T011741184289Z|
|psf/requests|20260920T132453589012Z|20260911T010743465950Z|

时间窗口为：

- 2024：2024-01-01T00:00:00Z 至 2025-01-01T00:00:00Z；
- 2025：2025-01-01T00:00:00Z 至 2026-01-01T00:00:00Z。

Issue 和 Pull Request 的统计对象是窗口内创建的记录队列；只有窗口内发生的关闭或合并动作进入当前年度月度指标。Contributor 是采集时快照，不应解释为年度唯一贡献者总数。上述边界必须在论文方法和局限性部分同时说明。

## 3. 可核对的年度结果

### 3.1 年度健康度分数

|模型|2024 平均分|2024 中位数|2025 平均分|2025 中位数|
|---|---:|---:|---:|---:|
|baseline-v1|79.00|75.34|73.43|71.25|
|calibrated-v1|80.30|76.83|74.73|73.32|

这组数值是 5 个仓库年度整体分数的描述性统计。年度平均分变化不能直接解释为项目健康度下降的因果证据。

### 3.2 2025 年人工参考标签评估

|指标|baseline-v1|calibrated-v1|
|---|---:|---:|
|有效样本数|60|60|
|accuracy|0.6833|0.6000|
|macro-F1|0.6816|0.5950|

标注覆盖情况：

- 预期样本：60 个 repository-month；
- 标注记录：186 条；
- 非 `unknown` 共识：60 条；
- 共识等级：healthy、stable、warning、risk 四类；
- 多标注样本：60 个；
- 完全一致样本：10 个；
- 原始完全一致率：0.1667；
- 第四位标注者只复核争议样本，不等同于对全部 60 个月独立标注。

候选模型相对 baseline-v1 的变化为：accuracy 差值 -0.0833，macro-F1 差值 -0.0866，预测发生变化 5 条，其中 baseline-v1 更好 5 条。该结果只用于当前有限样本的候选模型比较，不自动修改模型配置。

2024 年没有人工标签，因此不生成 2024 年 accuracy、F1 或混淆矩阵，也不能把 2025 年标签迁移到 2024 年。

## 4. 论文表格和图表清单

### 4.1 结构化表格

|论文用途|材料包文件|衍生文件|
|---|---|---|
|仓库年度分数、排名和排名变化|repository_comparison.csv|paper-assets/tables/repository_comparison.md|
|年度数据质量、资源覆盖和窗口外动作|data_quality.csv|paper-assets/tables/data_quality.md|
|模型指标、混淆矩阵和标注覆盖|model_evaluation.json|paper-assets/tables/model_evaluation.md|
|月度活动与健康度曲线数据|monthly_metrics.csv|直接作为绘图数据源|

### 4.2 SVG 图表

|文件|建议论文用途|关键口径|
|---|---|---|
|paper-assets/figures/annual_scores.svg|两模型年度平均分对比|0–100 分数范围，描述性比较|
|paper-assets/figures/monthly_baseline_scores.svg|五个仓库的月度 baseline-v1 曲线|每仓库独立序列，缺失值不补零|
|paper-assets/figures/annual_activity_counts.svg|2024/2025 Commit、Issue、PR、Release 汇总|Issue/PR 为窗口内创建队列|
|paper-assets/figures/annotation_model_metrics.svg|2025 accuracy 与 macro-F1|只展示 2025，纵轴 0–1|

图题和正文中应标注“数据来源：跨年度论文材料包，provisional=true”。不应把 SVG 图表解释为统计显著性检验或因果图。

## 5. 推荐正文表述

可以使用：

- “在本实验选取的五个 Python 开源项目和两个年度窗口内，baseline-v1 的仓库年度平均分由 2024 年的 79.00 变为 2025 年的 73.43。”
- “在 2025 年 60 个 repository-month 人工共识样本上，baseline-v1 的 accuracy 和 macro-F1 分别为 0.6833 和 0.6816。”
- “calibrated-v1 在当前人工参考标签下的 accuracy 和 macro-F1 低于 baseline-v1，因此本研究保留 baseline-v1 作为默认候选模型。”
- “上述结果属于有限样本上的描述性比较，仍需更多仓库、时间窗口和独立标注数据进行外部验证。”

避免使用：

- “模型显著改善了项目健康度”；
- “某项活动导致健康度下降”；
- “calibrated-v1 已经是最终模型”；
- “已完成 Spark/HDFS 集群验证”；
- “Contributor 数量等于年度全部贡献者数量”；
- “Issue 关闭率”或“PR 合并率”被解释为全历史生命周期统计。

## 6. 写作前核对清单

- [ ] 实验仓库和运行 ID 与 repository_comparison.csv 一致；
- [ ] 年度窗口使用 UTC 左闭右开语义；
- [ ] 2024 年没有写入人工 accuracy、F1 或混淆矩阵；
- [ ] 2025 年明确写出 60 个样本、186 条标注记录和 0.1667 原始完全一致率；
- [ ] 第四位标注者描述为争议样本复核者；
- [ ] baseline-v1 和 calibrated-v1 的结果没有与最终模型结论混淆；
- [ ] 图表来源指向 reproducible 材料包或 paper-assets；
- [ ] 正文明确 Spark/HDFS 已完成固定样例的单机验证，但未完成多机/生产集群验证；
- [ ] 材料包的 `provisional=true` 和数据边界限制保留。

## 7. 复现命令

生成跨年度材料包：

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.longitudinal_export_cli --longitudinal-report data/reports/experiments/health-v1-2024-2025.json --annual-reports data/reports/experiments/health-v1-2024.json data/reports/experiments/health-v1-2025-final.json --annotation-report data/reports/annotations/health-v1-2025-identities-verified.json --curated-root data/curated --output-dir data/reports/thesis/health-v1-2024-2025-reproducible

生成论文表格和 SVG：

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.thesis_artifacts_cli --package-dir data/reports/thesis/health-v1-2024-2025-reproducible --output-dir data/reports/thesis/health-v1-2024-2025-reproducible/paper-assets

以上命令面向本地已有报告，不访问外部网络。目标目录已存在时程序拒绝覆盖。
