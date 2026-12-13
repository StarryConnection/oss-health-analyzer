# 指标、健康度与实验分析

本模块负责从标准化数据生成月度指标、计算健康度，并对已有本地实验和人工参考标签做评估。命令从仓库根目录执行，并设置 `$env:PYTHONPATH = "src"`（Linux/macOS 使用 `PYTHONPATH=src`）。

## 五维评分与趋势（2026-12-13）

批次和固定基期计算统一按原始尺度的 IQR 截断、计数取对数、方向归一化的次序执行。新规则 `zero_credit_v2` 使缺失或负值补零的子指标得 0 分。实测零值按方向计算。若禁止补零参与总分，则含补零维度的项目没有总分，边界仍可能受填充值影响。旧记录按生成时规则回放。参见[样本、命令与核验数据](../../../docs/experiments/defense_scoring_2026-12-13.md)。

## 质量研究与活动诊断（2026-10-21）

`model-quality-v1`提供冻结身份/时间拆分、真实参考审计、配对与簇区间；`activity-alert-v1`是独立的过去基期下降规则，不改月分。页面/导出明确未验证；当前仅两开发仓、24评价月、真人参考0，已停止选参/正式揭盲，不推出candidate-v2。完整性、有效权重与软件测试通过都不是准确率改善。

接口、冻结/一次揭盲边界见[研究使用说明](../../../docs/model_quality_usage.md)，状态机见[活动诊断契约](../../../docs/activity_alerts_contract.md)，实际数据/预算/交付与未验项见[实施报告](../../../docs/experiments/model_quality_2026-10-19.md)。不读取私人旧标注、不用AI标签代替自愿真人。

## AI-only弱参考附录（2026-10-24）

新增`ai_reference.py`与独立离线入口`scripts/run_ai_reference_evaluation.py`，在隔离cwd生成匿名卡、验收AI原票/实际会话、固定多数及同参数/组件/子项分层对照。不改原正式协议或默认评分；AI参考全部ai_generated，正式真人共识仍排除它们。三份实际评审72票中65合法/7引用不符invalid，20多数/4unknown；缺risk不报macro-F1。该结果不是独立真人效度或真实准确率。

实际来源、独立审查、1523/6权限skip、8输出复算、数据保护与可复制命令见[实验报告](../../../docs/experiments/ai_reference_2026-10-24.md)。复算使用保留原票，不再调用AI或联网；原始输入与票据不随Git源码分发。

## 数值边界修复（源码4e18ce6，2026-10-24）

旧模型无正可用权重时返回unknown；subnormal权重避免先乘下溢。计数先封顶/安全算比值，非法不可表示参数/时长统一HealthError；候选内部重建用有理数避免大PR数溢出，实际输出字段与公式不变。普通路径不改运算顺序，六份旧公开文档90月模型记录除生成时间外重建一致。当前EXE未重打，详见[实际测试、兼容与未验项](../../../docs/experiments/model_numerical_hardening_2026-10-24.md)。

## 核心数据流程

```powershell
# 计算月度指标
python -m project_health.analytics.cli --input-dir data/processed/<repo-slug>/<run-id> --output-dir data/curated

# 默认生成 baseline-v1 的 health.json
python -m project_health.analytics.health_cli --input-dir data/curated/<repo-slug>/<run-id>

# 可选生成 calibrated-v1
python -m project_health.analytics.health_cli --input-dir data/curated/<repo-slug>/<run-id> --model calibrated-v1
```

指标输出 `summary.json` 和 `metrics.jsonl`。每个月的 13 个指标涵盖 Commit、Issue/PR 创建与窗口内关闭/合并、PR 合并率、事件作者去重数、Release，以及 Issue 关闭与 PR 合并的生命周期样本数/中位数。

时间口径和快照边界见 [实验数据字典](../../../docs/experiments/data_dictionary.md)。指标以 processed manifest 的 UTC 窗口为准；不在采集窗口内的关闭/合并动作不计入当前分析窗口。

当前受支持范围固定为数据字典中的 13 项月度指标；Python、Spark/Hive reference、API 和 Vue 均使用该字段契约。Star/Fork 历史、Issue 积压/关闭率、首次响应时间和逐月 Contributor 变化没有可靠历史来源，当前不采集、不计算，也不出现在 API 字段中。Contributor 列表仅为采集时快照；月度 active contributor 按当月活动作者去重。

## 健康度模型

模型配置在仓库根目录 `config/health_models.json`：

- `baseline-v1` 是默认模型，权重 activity 0.40、collaboration 0.35、responsiveness 0.25。
- `calibrated-v1` 是候选版本，权重为 0.35、0.35、0.30。
- `baseline-v2` 是相对评分版本：以窗口内各字段中位数为基准（中位数对应 75 分、两倍对应 100 分），并按采集 manifest 剔除该平台不适用的资源（`fetched=0` 视为资源不存在，`fetched>0` 且 `written=0` 视为窗口内无新增）；PR/Issue 响应样本数少于 3 时不计响应度；连续 3 个月综合活跃量低于 `max(自身中位数一半, 绝对下限 5)` 时等级最高为 warning，并在该月写入 `low_activity_capped: true`。某字段中位数为 0 时回退到 v1 的绝对上限口径，不丢弃整个组件。
- 健康度 CLI 默认仍使用 baseline-v1；已有输出文件不会被覆盖。calibrated-v1 默认写入独立的 `health-calibrated.json`，baseline-v2 写入 `health-baseline-v2.json`；三个模型的配置与结果互不影响。
- **`baseline-v2` 的定位是离线方法验证模型，不接入产品链路。** 它只通过健康度 CLI 生成与复核：API（`api/curated.py` 的 `_HEALTH_FILES`）、前端比较面板与导出列、事实摘要规则（R4-01 已冻结，只覆盖 baseline-v1 与 calibrated-v1）、归档与导入白名单都不识别它，`data/curated` 下的 `health-baseline-v2.json` 会被导入器与归档器安全忽略。若要接入产品，应作为一次独立功能轮次，同步以上四处并重新做浏览器与原生验收。
- `calibrated-v1` 不等于最终校准模型，只是手工候选权重；目前不会因评估结果自动改动配置。
- `candidate-v1` 是新增的透明候选：计数曲线 `100*3x/(a+3x)`，参考量对应75分；活动完整且可用组件权重至少0.60才给总分，PR合并率／耗时至少3样本，历史趋势仅用此前3月。旧来源未知时可见观测输入但新总分null。CLI默认写 `health-candidate-v1.json`，不覆盖已有文件；用只读副本并显式 `--output-file` 指向独立输出。`calibration_cli --candidate` 仅做描述性对照，非准确性／校准结论。当前M2通过，新批次管线在旧两模型之后追加可选候选阶段，旧自定义配置未含候选时明确skipped，失败时独立记入stages／errors且保留旧结果；旧比较报告仍只排名原两模型。严格files API／导入及格式3归档已接候选并单独验证，前端已接入且始终标注未完成真实校准，见[候选契约](../../../docs/candidate_model_contract.md)与[M2门槛](../../../docs/experiments/model_candidate_m2_2026-10-18.md)。

对场景单调性与敏感性做离线检查：

```powershell
python -m project_health.analytics.calibration_cli --input-dir data/curated/<repo-slug>/<run-id> --output-file data/reports/health_calibration/<report-id>.json
```

## 实验与标注评估

实验评估器检查批量流水线报告、数据窗口与质量门槛，并比较已有双模型结果。2024/2025 跨年度比较只做描述性分析；2024 年没有人工评估标签。

标注 CLI 的子命令为 `prepare` 与 `evaluate`。示例：

```powershell
python -m project_health.analytics.annotation_cli prepare --experiment-report data/reports/experiments/health-v1-2025-final.json --output-file data/annotations/模板/health-v1-2025.csv
python -m project_health.analytics.annotation_cli evaluate --experiment-report data/reports/experiments/health-v1-2025-final.json --annotations data/annotations/工作文件/<annotation-workfile>.csv --curated-root data/curated --output-file data/reports/annotations/<report-id>.json
```

标注报告只作为候选模型评估，需检查共识覆盖和 `provisional` 状态；不完整输入会产生草稿，不应解释成最终模型验证。标注规则、样本来源和复现步骤见 [真实样本实验指南](../../../docs/experiments/README.md)。

## 跨年度论文材料

从已经成功的年度实验、跨年度比较和 2025 标注评估结果导出材料包：

```powershell
python -m project_health.analytics.longitudinal_export_cli `
  --longitudinal-report data/reports/experiments/health-v1-2024-2025.json `
  --annual-reports data/reports/experiments/health-v1-2024.json data/reports/experiments/health-v1-2025-final.json `
  --annotation-report data/reports/annotations/health-v1-2025-identities-verified.json `
  --curated-root data/curated `
  --output-dir data/reports/thesis/<new-package-id>
```

审计和生成表格/SVG：

```powershell
python -m project_health.analytics.thesis_audit_cli --package-dir data/reports/thesis/<package-id> --output-file data/reports/thesis/<new-audit-id>.json
python -m project_health.analytics.thesis_artifacts_cli --package-dir data/reports/thesis/<package-id> --output-dir data/reports/thesis/<package-id>/paper-assets
```

命令拒绝覆盖已有输出。所有实验、标注和论文材料保持 `provisional: true`；报告中的聚合分数不是因果证据或论文最终模型结论。项目内论文辅助资料见 [docs/thesis](../../../docs/thesis/README.md)。
