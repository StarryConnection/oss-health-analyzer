# 真实样本实验指南

Hive v1/v2 的本地一致性验证报告可通过 FastAPI 只读端点查看，并在 Vue 看板的“Hive 数仓一致性验证”区域选择历史 attempt。此功能只展示已生成的聚合报告，不连接 Hive、不查询 HDFS，也不影响实验数据资格或健康度计算；字段和隐私边界见 [API 说明](../../src/project_health/api/README.md) 与 [Hive 验证记录](hive_validation.md)。

本目录说明固定样本的实验设计、时间口径和复现方式。真实 JSONL、Curated 数据与生成报告保存在本地 `data/`，由 Git 忽略。

## 实验设计

- 仓库：`pallets/flask`、`fastapi/fastapi`、`psf/requests`、`django/django`、`pandas-dev/pandas`。
- 时间：2024 与 2025 两个完整 UTC 自然年，均按左闭右开区间处理。
- 规模：5 个仓库 × 2 年 × 12 月，共 120 个 repository-month。
- 模型：固定比较 `baseline-v1` 和候选 `calibrated-v1`；评估不会自动改写 `config/health_models.json`。
- 状态：报告保持 `provisional: true`，只支持当前样本上的描述性比较。

## 当前软件修复验收

[三项来源／覆盖P2交付](source_coverage_p2_acceptance_2026-10-17.md)：覆盖原因／文案、合法身份状态及Release复合时间字段已修；1195／5skip、frontend238，四公开仓库既有成果离线与定向浏览器／原生、新EXE完成。本轮不重采、不扩模型研究，partial与排名限制保留；私有／自建仍未具备条件，未验证。

## 统计边界

2026-10-17起新采集的Gitee/GitLab v2显式采用提交时间`committed_at`；旧成果、旧raw重放和GitHub v1仍为作者时间优先/提交时间回退，不改固定2024/2025研究集。相同月份不能忽略口径直接比较或合并实验。四公开样本的窗口、快照与非视觉验收见[本轮报告](commit_time_window_acceptance_2026-10-17.md)，不是新增模型校准研究。

Issue 与 Pull Request 使用窗口内创建的队列；关闭和合并只统计发生在对应 UTC 窗口内的动作。Contributor 数据是采集时快照，不等于当年唯一贡献者总数。当前没有 Issue 关闭率、积压量、Star/Fork、首次响应时间等指标。

完整定义见[实验数据字典](data_dictionary.md)；Spark/HDFS 的实际样例、结果和限制见[验证记录](spark_hdfs_validation.md)，Hive SQL 拓扑和验收状态见[Hive 验证记录](hive_validation.md)。

Hive v2 可读取一份或多份成功实验报告，窗口使用 UTC 日期左闭右开语义。每个自然月只要与窗口相交就会保留；首尾部分月份按窗口内实际观测数据解释，不做天数外推，并在质量摘要中列出。每个仓库至少需要 6 个月指标。Hive v1 的固定 2024/2025 表和数据保留不变。

计划 36 增加独立 Hive v2 月度活动查询面板：只有报告状态成功、13 项比较零差异且源文件哈希复核未变的 attempt 可查询；API 再把实验、仓库、source run 和月份绑定到报告清单，网关只执行固定 `SELECT`。活动面板最多并排查询两个仓库，不展示健康度结果。功能开关默认关闭，必须由操作者显式启动 Hive 服务和本机网关；部署与实际验收状态见[Hive 验证记录](hive_validation.md)。

## 复现入口

每年的批量采集配置分别为 `config/repositories.experiment.2024.json` 和 `config/repositories.experiment.json`。以下为 2024 年完整本地流程示例；正式采集需要本机配置 `GITHUB_TOKEN`，可先用批量 `--dry-run` 校验配置。每次采集使用新批次 ID；若重跑现有流水线批次，应更换处理根目录、指标根目录和报告路径：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.ingestion.batch_cli --config config/repositories.experiment.2024.json --output-dir data/raw
python -m project_health.pipeline_cli --input-manifest data/raw/batches/<batch-id>/manifest.json --report-file data/reports/batch_pipeline/<batch-id>.json
python -m project_health.analytics.experiment_cli --pipeline-report data/reports/batch_pipeline/<batch-id>.json --experiment-id health-v1-2024 --experiment-config config/repositories.experiment.2024.json --output-file data/reports/experiments/health-v1-2024.json
```

例如，从同一批次 manifest 安全重跑本地流水线时，可为三个输出使用新的唯一后缀：

```powershell
python -m project_health.pipeline_cli `
  --input-manifest data/raw/batches/<batch-id>/manifest.json `
  --processed-root data/processed/retry-<retry-id> `
  --curated-root data/curated/retry-<retry-id> `
  --report-file data/reports/batch_pipeline/retry-<retry-id>.json
```

流水线从头处理该批次，不会续跑失败阶段或只重试失败仓库。采集失败时可从 `data/raw/batches/<batch-id>/manifest.json` 的仓库 `run_directory` 定位已创建的单仓运行；重新执行批量采集会重新请求配置中的全部仓库并生成新批次，不覆盖既有结果。

已有 2024/2025 报告的跨年度比较与论文材料导出命令见 [论文实验材料说明](../thesis/experiment_materials.md)。这些导出步骤读取已有本地报告，不会重新采集数据。

## 人工参考标签

2025 年共 60 个 repository-month 参考样本，合并工作文件中有 186 条标注记录；前三位标注者对全部样本独立标注，第四位只复核争议样本。原始完全一致率为 0.1667。它不是“两两一致率”，定向复核也不等同于四位标注者对全部样本独立评分。

计划 9/10 的结果曾用于 baseline-v1 与 calibrated-v1 的候选比较。具体权威数值以带 provenance 的实验材料包及身份校验后的标注评估报告为准；不要把部分标注者身份或历史中间报告当作当前权威来源。2024 年没有人工标签，不生成该年度的 accuracy、F1 或混淆矩阵，也不把 2025 标签迁移到 2024 年。

## 已有实验结果与限制

已完成 5 个仓库 2024/2025 样本的本地处理、健康度比较、标注评估和材料包审计。报告保存于本机 `data/reports/`，不随 Git 提交；目前没有通过本文档重新运行或刷新报告。

五个仓库属于同一 Python 生态，窗口只有两个年度，且健康度权重是固定规则。人工一致性和外部泛化仍有限，因此结果只用于工程验证和候选模型分析，不支持因果或最终模型结论。

## 软件平台接入验收

[Gitee计划71–75验收](gitee_repository_analysis_acceptance_2026-10-11.md)与[GitLab计划76–80验收](gitlab_repository_analysis_acceptance_2026-10-11.md)记录2026-10-11的软件功能、自动/浏览器/原生结果、独立0.4.0/0.5.0包及保护证据。六场景使用明确的合成API数据，不属于上文真实2024/2025样本，也没有新增人工标签或平台校准结论。真实公开、授权私有及自建实例联网分项待验收。
