# 开源软件项目活跃度与健康度分析系统

《基于大数据的开源软件项目活跃度分析与健康度趋势评估系统设计与实现》是一个面向 GitHub 开源项目的软件工程数据分析系统。项目计划采集 Commit、Issue、Pull Request、Contributor、Release 以及 Star、Fork 等公开数据，经过清洗、聚合和指标计算，形成项目健康度评分、趋势变化和风险原因分析，并通过 Web 页面进行可视化展示。

当前仓库已具备本地 Python 数据链路、FastAPI 只读查询接口、Vue + ECharts 看板、跨年度实验与论文材料导出；可选 Spark/HDFS Docker Standalone 链路也已在单机环境验证。计划 27/28 完成 5 字段与 13 字段单样例验证，计划 29 对 2024/2025 年固定 5 个仓库共 10 个运行完成 120 月 × 13 字段 HDFS parity，计划 30 又对单个 FastAPI 2024 样例完成独立 Spark 指标物化及 API 下游读取验证。以上均不等于多机或生产集群部署，健康度评分仍由 Python 实现。

## 项目背景

Star 和 Fork 等静态指标能够反映项目的关注度，但不能单独说明项目是否仍在维护。一个历史上很受欢迎的项目，可能已经出现提交减少、Issue 积压、贡献者流失或版本发布停滞等情况。

本项目希望从长期开发行为数据出发，综合评价开源项目的开发活跃度、问题维护效率、社区协作情况和版本维护情况，并通过时间序列观察项目健康度的变化，而不是只给出一个孤立的当前分数。

## 项目目标

- 建立 GitHub 开源项目历史开发数据的采集和存储流程。
- 清洗并统计 Commit、Issue、Pull Request、Contributor 和 Release 等数据。
- 建立可解释的多维度项目健康度评价模型，输出 0 到 100 的综合评分。
- 按月或季度计算健康度趋势，识别上升、稳定、缓慢下降和快速下降等变化。
- 对健康度变化进行指标层面的原因分析，并提供基础风险提示。
- 使用 Web 图表展示项目趋势和多个项目之间的对比结果。

## 主要功能规划

### 数据采集

- GitHub 项目添加和管理。
- 通过 GitHub API 获取项目基础信息和近期数据。
- 通过 GitHub API 或 GH Archive 补充历史事件数据。
- 对采集任务、时间范围和失败记录进行管理。

### 数据处理与统计

- 保存原始数据、处理数据和分析结果。
- 清洗重复、缺失和格式异常的数据。
- 按项目和时间窗口统计开发、Issue、PR、贡献者和版本指标。
- 先支持本地 Python 处理，再逐步接入 PySpark、HDFS 和 Hive。

### 健康度分析

- 开发活跃度：Commit 数量、频率、间隔和活跃开发天数。
- Issue 维护效率：新增量、关闭量、关闭率、响应时间、解决时间和积压量。
- Pull Request 情况：创建量、合并量、合并率和处理时间。
- 社区活跃度：活跃贡献者、新增贡献者、贡献者变化和集中度。
- 版本维护情况：Release 数量、发布频率、最近发布时间和发布间隔。
- 健康度综合评分、趋势分析、变化原因和风险提示。

### Web 展示

- 项目概览和指标摘要。
- Commit、Issue、PR、Contributor 和 Release 趋势图。
- 健康度折线图和多维度雷达图。
- 多项目横向比较。
- 健康度下降原因和风险提示展示。

## 技术栈

| 层次 | 计划技术 | 当前状态 |
|------|----------|----------|
| 数据源 | GitHub API、GH Archive | 尚未接入 |
| 本地开发 | Python 3.10+、虚拟环境、python-dotenv | 当前可用 |
| 后端 | FastAPI、Uvicorn | 已建立最小入口 |
| 数据采集 | Python 标准库 HTTP、GitHub REST API | 已实现第一版本地 CLI |
| 数据处理 | Python、PySpark、Spark SQL | 本地 Python 已实现；Docker Standalone Spark/HDFS 已完成单机样例 parity 验证 |
| 业务分析 | Python 标准库 | 已实现月度活跃度指标和 baseline-v1 健康度评分 |
| 大数据存储 | Hadoop、HDFS、Hive | 后续接入 |
| 结果存储 | MySQL、Hive | 后续接入 |
| 前端 | Vue、ECharts、Vite | 已实现本地只读分析看板 |
| 测试 | Pytest、FastAPI TestClient | 已建立最小健康检查测试 |

初始化阶段不强制依赖 Hadoop、HDFS、Spark 集群或 MySQL 服务，以便在普通本地 Python 环境中先完成数据模型和处理逻辑验证。

## 整体数据处理流程

```text
GitHub API / GH Archive
          |
          v
Python 数据采集
          |
          v
data/raw 或 HDFS 原始数据层
          |
          v
本地 Python 标准化
          |
          v
data/processed 标准化数据层
          |
          v
本地 Python 指标计算 / PySpark 清洗与聚合
          |
          v
项目指标计算
          |
          v
本地健康度评分与趋势分析
          |
          v
MySQL / Hive 结果存储
          |
          v
FastAPI 接口
          |
          v
Vue + ECharts 可视化
```

## 当前开发阶段

当前为“本地数据链路与可视化看板阶段”，已完成：

- Git 仓库基础结构。
- 本地 Python 依赖清单。
- 环境变量示例和敏感文件忽略规则。
- FastAPI 应用入口。
- `/health` 健康检查接口和对应测试。
- GitHub REST API 五类资源采集 CLI、本地 JSONL 存储和 manifest。
- 本地数据标准化 CLI、五类处理后 JSONL、UTC 时间统一、单次运行去重和异常统计。
- 月度活跃度指标 CLI、summary.json、metrics.jsonl、PR 合并率和生命周期时长统计。
- 健康度 baseline-v1 评分 CLI、月度组件分数、等级、趋势和简单变化驱动因素。
- 健康度模型 JSON 配置、calibrated-v1 候选模型和本地场景敏感性评估。
- FastAPI 本地只读查询接口，可读取运行列表、summary、月度指标和 health 结果，并按月份筛选。
- 多仓库批量采集配置、串行执行、批量 manifest 和单仓库失败隔离。
- 基于批量 manifest 的本地串行流水线，可完成标准化、指标计算、baseline-v1 与 calibrated-v1 双模型评分，并生成跨仓库 JSON 对比报告。
- 计划 9 的 2025 年固定实验配置、采集窗口边界审计、数据质量门槛、双模型真实样本对比和人工标注准备模板。
- 数据采集、处理、分析、数据分层、文档和前端目录边界说明。

当前未实现：

- GH Archive 下载与解析。
- 多机 Spark/HDFS 部署、性能/规模验证，以及 Hive/MySQL 等存储接入。
- 基于论文依据、专家标注和完整历史样本完成最终健康度模型校准。
- 公网部署、登录鉴权和移动端专用适配。

已实现的采集、标准化、指标、健康度、批量采集、批量分析和查询接口当前仍属于本地第一版，主要用于有限时间窗口和小规模样例验证；`calibrated-v1` 是有限人工参考标签下的候选权重模型，不能表述为最终校准模型，系统尚未接入定时任务和大规模存储。

## GitHub 数据采集

采集 CLI 覆盖 Commit、Issue、Pull Request、Contributor 和 Release 五类资源。Issue 接口返回的 Pull Request 会被排除；Issue 和 PR 使用 `created_at`，Release 优先使用 `published_at`，Contributor 保存为采集时快照。

为避免高活跃仓库从最早历史页逐页翻到实验窗口，Issues API 会使用窗口起点作为 `since` 下限；本地仍以 `created_at` 作为最终窗口判断，保证 Issue 的时间口径不变。

时间窗口按 UTC 左闭右开区间处理：`since` 当天 00:00:00 起，到 `until` 次日 00:00:00 前。每次运行会在 `data/raw/<owner>__<repo>/<UTC-run-id>/` 下写入五个 JSONL 文件和一个 `manifest.json`。

在仓库根目录创建本地配置后运行：

```powershell
Copy-Item .env.example .env
$env:PYTHONPATH = "src"
python -m project_health.ingestion.cli `
  --repo octocat/Hello-World `
  --since 2026-01-01 `
  --until 2026-01-31
```

`GITHUB_TOKEN` 只从 `.env` 或系统环境变量读取，不接受命令行 Token。公开仓库可以不填 Token，但可用速率限制更低；真实采集结果默认被 Git 忽略，不要提交到仓库。

采集失败会停止后续资源、保留失败 manifest，并以非零退出码结束。`--per-page` 默认 100，`--max-pages` 默认 100；达到分页上限仍有下一页时会直接失败，避免产生未标记的不完整结果。

运行采集模块测试：

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q tests/test_ingestion.py
```

### 多仓库批量采集

批量入口复用同一套单仓库采集器，从 JSON 配置读取统一时间窗口和仓库列表，按配置顺序串行执行：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.ingestion.batch_cli `
  --config config/repositories.example.json `
  --output-dir data/raw
```

配置检查不会加载 Token、访问 GitHub 或创建数据文件：

```powershell
python -m project_health.ingestion.batch_cli `
  --config config/repositories.example.json `
  --dry-run
```

每个仓库仍写入 `data/raw/<owner>__<repo>/<run-id>/`，批量汇总写入 `data/raw/batches/<batch-id>/manifest.json`。单仓库失败不会阻塞后续仓库，但只要有失败项，批量任务最终状态为 `failed` 并返回非零退出码。原始数据和批量 manifest 已被 Git 忽略。

## 本地批量分析流水线

计划 7 生成的批量 manifest 是本阶段唯一入口。流水线不会扫描整个 `data/raw`，只按 manifest 中的顺序处理 `status=success` 的仓库，并复用已有的标准化、指标和健康度函数：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.pipeline_cli `
  --input-manifest data/raw/batches/<batch-id>/manifest.json `
  --raw-root data/raw `
  --processed-root data/processed `
  --curated-root data/curated `
  --report-file data/reports/batch_pipeline/<batch-id>.json
```

每个成功仓库依次生成 `data/processed/<owner>__<repo>/<run-id>/`、`data/curated/<owner>__<repo>/<run-id>/`、`health.json` 和 `health-calibrated.json`。最终报告只保存相对目录、指标摘要、两种模型的摘要排名和分数差值，不复制完整月度数据，也不包含 Token 或绝对路径。

处理阶段失败时不会回滚或覆盖已有结果；流水线会记录失败阶段和脱敏错误，继续处理后续仓库。只要存在输入采集失败或流水线失败，报告状态就是 `failed`，但仍会写出完整报告，CLI 返回非零退出码。报告和中间数据均由 Git 忽略。

## 计划 9：真实多仓库实验

论文主实验配置位于 `config/repositories.experiment.json`，固定使用 `pallets/flask`、`fastapi/fastapi`、`psf/requests`、`django/django` 和 `pandas-dev/pandas`，采集窗口为 2025 年全年，即 UTC 左闭右开区间 `[2025-01-01T00:00:00Z, 2026-01-01T00:00:00Z)`。实验配置仍按每页 100 条请求，但考虑到高活跃仓库实际分页量，页数上限设为 500；这只扩大完整采集的安全边界，不改变数据字段或时间过滤语义。`config/repositories.example.json` 仍只用于小规模冒烟测试。

执行真实实验时按以下顺序运行：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.ingestion.batch_cli `
  --config config/repositories.experiment.json `
  --output-dir data/raw

python -m project_health.pipeline_cli `
  --input-manifest data/raw/batches/<batch-id>/manifest.json `
  --raw-root data/raw `
  --processed-root data/processed `
  --curated-root data/curated `
  --report-file data/reports/batch_pipeline/<batch-id>.json

python -m project_health.analytics.experiment_cli `
  --pipeline-report data/reports/batch_pipeline/<batch-id>.json `
  --experiment-id health-v1-2025 `
  --raw-root data/raw `
  --processed-root data/processed `
  --curated-root data/curated `
  --output-file data/reports/experiments/health-v1-2025.json
```

实验评估器只读取已有 manifest、summary、metrics 和两种 health 文件，不重新采集或评分。它会检查窗口是否一致、处理异常数量、窗口外关闭/合并动作、至少 6 个月指标、模型身份和跨仓库排名，并输出 baseline-v1 与 calibrated-v1 的分数差异、等级/趋势变化和覆盖情况。实验报告固定标记 `provisional: true`：即使已有人工参考标签，也只能作为有限真实样本验证和候选模型比较依据，不能直接作为最终论文模型结论。

窗口内创建但窗口外关闭或合并的 Issue/PR 会保留在 raw 和 processed 记录中，但不计入当前实验窗口的关闭、合并和生命周期指标。真实实验记录和报告继续由 `.gitignore` 排除。

当前固定实验批次 `20260911T010314970330Z` 已完成 5/5 仓库采集、批量分析和双模型评估；2025 年人工参考标签评估也已生成成功报告，但仍保留 `provisional: true`，因为样本规模、标注一致性和模型独立验证仍有限。

## 计划 10：人工健康度标注准备

计划 10 使用计划 9 的 5 个真实仓库和 2025 年全年 12 个月，固定生成 60 条 repository-month 人工标注样本。标注数据不写入 Git，模板和后续报告分别放在 `data/annotations/`、`data/reports/annotations/`。

生成待填写模板：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.annotation_cli prepare `
  --experiment-report data/reports/experiments/health-v1-2025-final.json `
  --output-file data/annotations/模板/health-v1-2025.csv
```

模板只预填 `repo` 和 `period`。`expert_level`、`confidence`、`reason`、`annotator` 留空表示尚未标注；只有显式填写 `unknown` 才表示人工判断为未知。允许的健康等级为 `healthy`、`stable`、`warning`、`risk`、`unknown`。评估支持多个标注者，对同一个仓库月份采用多数投票，最高票并列时共识为 `unknown`。

模板填写后可以离线比较两个候选模型：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.annotation_cli evaluate `
  --experiment-report data/reports/experiments/health-v1-2025-final.json `
  --annotations data/annotations/人工标注/health-v1-2025.csv `
  --curated-root data/curated `
  --output-file data/reports/annotations/health-v1-2025.json
```

评估报告包含标注覆盖率、基础一致性、共识标签、accuracy、宏平均 F1、各等级 precision/recall/F1 和混淆矩阵。部分标注会生成 `draft` 报告并返回 0；只有 60 条样本全部有非 `unknown` 共识且至少覆盖 3 个等级时，才标记为可用于正式模型比较。整个计划仍保持 `provisional: true`，不会自动修改健康度配置或声称得到最终论文模型。

## 本地数据标准化

处理 CLI 读取一次采集成功的原始运行，将五个 JSONL 文件转换为带统一字段和完整 `raw` 对象的标准化数据。处理层只使用本地 Python，不访问 GitHub。

```powershell
$env:PYTHONPATH = "src"
python -m project_health.processing.cli `
  --input-dir data/raw/<owner>__<repo>/<run-id> `
  --output-dir data/processed
```

结果写入 `data/processed/<owner>__<repo>/<run-id>/`，包含五个资源 JSONL 和一个处理 `manifest.json`。处理过程会在单次运行内去重，跳过异常记录并统计原因，不修改 `data/raw`。

## 本地活跃度指标

指标 CLI 从一次处理成功的标准化运行读取五类 JSONL，按月生成 `summary.json` 和 `metrics.jsonl`，用于后续健康度模型和 Web 接口。

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.cli `
  --input-dir data/processed/<owner>__<repo>/<run-id> `
  --output-dir data/curated
```

首版统计 Commit、Issue、Pull Request、Contributor 和 Release 的基础活跃度；PR 合并率使用 0 到 1 的小数，Issue 和 PR 生命周期使用天数中位数。Issue 关闭率和积压量留到后续阶段，健康度 baseline-v1 见下一节。

## 本地健康度评分

健康度 CLI 读取已经生成的 `data/curated` 指标结果，输出同一运行目录下的 `health.json`：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.health_cli `
  --input-dir data/curated/<owner>__<repo>/<run-id>
```

当前版本提供可解释的 baseline-v1：活动度、协作度和响应度分别按 40%、35% 和 25% 加权，输出 0–100 分、健康等级、月度趋势和组件变化驱动因素。缺少响应度数据时按可用组件重新归一化；该规则仅作为开发基线，后续需要结合论文依据和完整样本校准。

模型参数位于 `config/health_models.json`。`baseline-v1` 保持现有结果兼容，`calibrated-v1` 只调整为更均衡的响应度权重（35%、35%、30%），用于本地实验，不代表最终论文模型。

## 健康度模型评估

可以显式生成 `calibrated-v1` 结果；默认不会覆盖已有的 `health.json`：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.health_cli `
  --input-dir data/curated/<owner>__<repo>/<run-id> `
  --model calibrated-v1
```

未指定 `--output-file` 时，候选结果写入同一运行目录下的 `health-calibrated.json`。校准评估会对两个模型执行固定场景约束检查和单因素敏感性分析：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.calibration_cli `
  --input-dir data/curated/<owner>__<repo>/<run-id> `
  --output-file data/reports/health_calibration.json
```

评估报告中的 `provisional` 固定为 `true`，表示当前结果用于本地流程和模型假设验证，不替代后续基于论文、专家标注和多仓库样本的最终校准。

## FastAPI 本地查询接口

API 只读访问 `data/curated`，默认数据根目录为 `data/curated`，也可以在 `.env` 中通过 `CURATED_DATA_ROOT` 修改。启动方式：

```powershell
$env:PYTHONPATH = "src"
python -m uvicorn project_health.api.main:app --host 127.0.0.1 --port 8000
```

主要接口：

```text
GET /api/v1/runs
GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/summary
GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/metrics
GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/health
```

`metrics` 和 `health` 支持 `start_period=YYYY-MM`、`end_period=YYYY-MM` 闭区间筛选。健康度筛选会重新计算当前范围的整体评分和趋势；没有 `health.json` 时返回 404。API 不执行采集、标准化或评分，也不会修改结果文件。启动后可访问 <http://127.0.0.1:8000/docs> 查看 OpenAPI 文档。

## 计划 11：Vue + ECharts 本地健康度分析看板

计划 11 已完成一个面向本地演示的单页看板。页面通过 FastAPI 的只读接口读取运行列表、summary、metrics 和 baseline-v1 health 数据，不直接读取 `data/` 文件，也不访问 GitHub。

启动方式：

```powershell
cd D:\作业\毕设\项目
$env:PYTHONPATH = "src"
python -m uvicorn project_health.api.main:app --host 127.0.0.1 --port 8000

cd frontend
npm install
npm run dev -- --host 127.0.0.1
```

浏览器访问 <http://127.0.0.1:5173>。看板提供运行选择、月份闭区间筛选、健康度趋势、活跃度、协作度、响应度图表和月度明细表。健康度结果缺失时，指标和摘要仍可查看，页面会显示可重试的提示；没有可用运行时显示空状态。Vite 只在本地开发时将 `/api` 代理到 FastAPI，不新增后端 CORS 或写接口。

前端构建检查：

```powershell
cd D:\作业\毕设\项目\frontend
npm run build
```

`node_modules`、`frontend/dist`、前端本地环境文件以及真实数据均被 Git 忽略。

## 计划 14：多年度真实实验与跨年度健康度比较

计划 14 在保留 2025 年真实实验结果的基础上，使用同一批 5 个公开仓库补充 2024 年完整年度实验。两个年度均使用 UTC 左闭右开窗口，比较月度指标、baseline-v1 与 calibrated-v1 的分数、等级、趋势和数据质量。2024 年暂不迁移 2025 年人工标注，因此跨年度报告只用于候选模型的纵向比较，始终保留 provisional=true。

2024 年实验配置位于 config/repositories.experiment.2024.json，仓库集合和分页参数与 2025 年配置保持一致。真实数据、批量流水线结果和报告均写入被 Git 忽略的 data 目录，不覆盖已有 2025 年结果。

执行 2024 年采集和跨年度比较：

    $env:PYTHONPATH = "src"
    python -m project_health.ingestion.batch_cli --config config/repositories.experiment.2024.json --output-dir data/raw
    python -m project_health.pipeline_cli --input-manifest data/raw/batches/<2024-batch-id>/manifest.json --raw-root data/raw --processed-root data/processed --curated-root data/curated --report-file data/reports/batch_pipeline/<2024-batch-id>.json
    python -m project_health.analytics.experiment_cli --pipeline-report data/reports/batch_pipeline/<2024-batch-id>.json --experiment-id health-v1-2024 --experiment-config config/repositories.experiment.2024.json --raw-root data/raw --processed-root data/processed --curated-root data/curated --output-file data/reports/experiments/health-v1-2024.json
    python -m project_health.analytics.longitudinal_cli --reports data/reports/experiments/health-v1-2024.json data/reports/experiments/health-v1-2025-final.json --output-file data/reports/experiments/health-v1-2024-2025.json

跨年度比较器只读取已经生成的实验报告，不重新采集、不重新评分，也不生成 2024 年 accuracy、F1 或混淆矩阵。任一年度实验失败或样本不完整时，报告不得被解释为完整论文结论。

真实验证已完成：2024 批次 20260920T132121422761Z 的 5 个仓库全部采集成功，流水线四个阶段全部成功，2024 实验报告和 2024/2025 跨年度报告均为 success，结果仍标记 provisional=true。2024 年没有迁移 2025 年人工标签。

## 计划 15：跨年度论文实验材料与结果可复现包

计划 15 将计划 14 的 2024/2025 跨年度实验报告、2025 年四位标注者评估报告和 10 个 curated 运行结果整理为可复现的论文材料包。导出只读取本地 JSON/JSONL，不访问 GitHub、不读取 .env、Token、data/raw 或 data/processed，也不重新计算指标或健康度。

运行命令：

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.longitudinal_export_cli --longitudinal-report data/reports/experiments/health-v1-2024-2025.json --annual-reports data/reports/experiments/health-v1-2024.json data/reports/experiments/health-v1-2025-final.json --annotation-report data/reports/annotations/health-v1-2025-identities-verified.json --curated-root data/curated --output-dir data/reports/thesis/health-v1-2024-2025-reproducible

输出包含 repository_comparison.csv、monthly_metrics.csv、data_quality.csv、model_evaluation.json、manifest.json 和 report.md。其中 monthly_metrics.csv 包含 5 个仓库 × 2 个年度 × 12 个月，共 120 条图表数据。

2024 年不进行人工标注，不能借用 2025 年标签生成 2024 年 accuracy、F1 或混淆矩阵。材料包始终标记 provisional=true，表示可用于当前毕业设计实验整理和候选模型比较，不代表最终论文模型或因果结论。输出目录已存在时拒绝覆盖，生成结果继续被 data/reports/ 忽略。

计划 15 已完成实现、真实材料包验证、全量测试、敏感信息扫描、Git 检查和独立 Commit：6399254 feat(experiment): export longitudinal thesis materials。

实验解释以 [数据字典](docs/experiments/data_dictionary.md) 为准：Issue/PR 属于窗口内创建队列；Contributor 为采集时快照。标注流程是三位完整标注加第四位争议样本复核。baseline-v1 继续默认；Spark/HDFS 单机样例验证已完成，多机、规模和生产部署仍属后续工程任务。

可选的 Spark/HDFS 最小适配说明见
[src/project_health/bigdata/README.md](src/project_health/bigdata/README.md)。计划 28 已在 Docker
Standalone Spark + HDFS 中对照全部 13 项月度活动指标，不替换 Python 健康度评分，也不表示
完成了多机或生产级集群验证。


## 计划 16：论文材料包质量审计与复现验收

计划 16 对计划 15 的跨年度论文材料包执行离线一致性和隐私边界审计。审计只读取 data/reports/thesis/health-v1-2024-2025-reproducible 内的六个交付文件，不访问 raw、processed、curated、.env、Token 或网络，也不修改材料包。

运行命令：

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.thesis_audit_cli --package-dir data/reports/thesis/health-v1-2024-2025-reproducible --output-file data/reports/thesis/health-v1-2024-2025-reproducible-audit.json

审计会检查 manifest、5 个仓库、2024/2025 各 12 个月、120 条月度记录、10 条年度质量记录、排名和分数差、双模型摘要、2024 年无人工评估以及敏感字段边界。审计报告失败时会记录失败检查并返回非零退出码，但不会覆盖材料包。

真实材料包审计已通过 46 项检查，结果为 success、provisional=true。审计报告继续位于被 Git 忽略的 data/reports，只用于论文材料交付前的可复现验收。

计划 18 生成论文表格和 SVG 图表衍生包：

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.thesis_artifacts_cli --package-dir data/reports/thesis/health-v1-2024-2025-reproducible --output-dir data/reports/thesis/health-v1-2024-2025-reproducible/paper-assets

计划 18 已完成：唯一权威材料包为 data/reports/thesis/health-v1-2024-2025-reproducible，审计 46/46 通过，paper-assets 包含 3 个 Markdown 表格和 4 个 SVG 图表。材料 provenance 记录生成当时的 44 个输入文件 SHA-256、代码版本、Python 3.12.10、Windows 11 和关键依赖版本；当时 PySpark 未安装，记录为 null。该材料包仍为 provisional=true；Spark/HDFS 的独立容器实跑结果见计划 27，不代表最终论文模型结论。

## 计划 27：Docker Standalone Spark + HDFS parity 验证

计划 27 已完成本地 Docker Standalone Spark + 单节点 HDFS 实际验证。使用固定 Spark 3.5.9、Hadoop 3.5.0 镜像，对既有 `django/django` processed run 执行 HDFS 读取和 Python 月度指标契约对照：12 个月均一致，`mismatch_count=0`。本次只覆盖 Commit、Issue、PR、Release 月度数量和活跃贡献者数，不代表全部月度字段或健康度模型已迁移到 Spark。该样例的 Issue 与 Release JSONL 为空，因此这两类非空记录的 Spark 聚合场景尚未验证。容器不发布宿主机端口，HDFS 数据保存在持久命名卷。

本次运行时确认 Docker Desktop WSL 数据位于 D 盘，余量约 174 GB；NameNode、一个 DataNode、Spark Master 和一个 Worker 均就绪。报告写入被 Git 忽略的 `data/reports/spark_hdfs/django-2025-20260923T032702109Z.json`，源数据 SHA-256 前后保持一致。复现命令（每次自动分配新的 attempt ID）：

~~~
.\scripts\run_spark_hdfs_parity.ps1
~~~

Compose 服务和 named volumes 当前保留运行状态。只停止服务而保留 HDFS 数据可执行：

~~~powershell
docker compose --env-file docker/spark-hdfs/compose.env --file docker-compose.spark-hdfs.yml stop
~~~

不要使用 `down -v`、`prune` 或其他卷清理命令。此验证是单机链路与指定字段的一致性检查，不是生产集群验证或全量指标迁移证明。

完整拓扑、持久化与安全边界见 Spark/HDFS 本地验证说明（src/project_health/bigdata/README.md）。Compose 使用单独的空配置文件，不读取根目录 .env；不运行 docker compose down -v 或 Docker 清理操作。计划 27 的 5 字段验证及计划 28 的 13 字段验证均已完成，报告与 HDFS 输入目录均保留在独立路径。

## 计划 28：完整 Spark 月度指标一致性验证

计划 28 扩展 parity 到 `metrics.jsonl` 的全部 13 项月度字段，并从 processed manifest 校验仓库、运行 ID 和 UTC 采集窗口。Docker 脚本可通过参数选择安全的仓库与运行 ID，默认值仍为计划 27 的 Django 样例；完整 2024 年样例命令为：

~~~powershell
.\scripts\run_spark_hdfs_parity.ps1 -Repository fastapi/fastapi -RunId 20260920T132244454524Z
~~~

实际结果：FastAPI 2024 年 12 个月、13 个字段全部一致，`mismatch_count=0`。样例含 Issue 关闭、PR 关闭与合并、Release 和生命周期记录；关闭/合并动作按 manifest 的 UTC 左闭右开窗口归月，生命周期按 Python 语义逐条舍入后计算中位数。最终代码版本的复跑报告为 `data/reports/spark_hdfs/fastapi-20260920T132244454524Z-20260923T043248964Z.json`，源 processed 六个文件及 curated 指标 SHA-256 前后未变化。一次 HDFS 安全模式等待失败和一次 Spark worker UDF 序列化失败的独立 attempt 均保留，未复用或删除；后续新 attempt 成功。以上只证明指定单机样例的 13 项指标 parity，不是多机性能验证或健康度模型迁移。

## 计划 29：多仓库跨年度 Spark/HDFS 批量一致性验证

计划 29 固定使用 2024、2025 两份成功实验报告中的五个仓库，按年度、仓库稳定顺序串行验证共 10 个已有 processed 运行。新增的批量入口会先校验报告、窗口、运行身份、12 个月完整性及全部 13 个 parity 字段，然后逐项上传六个 processed 文件到全新的 HDFS attempt 目录，并读取 curated `metrics.jsonl` 作对照；所有 processed 与 curated 输入以只读挂载方式提供。

复现命令（使用默认 2024/2025 实验报告）：

~~~powershell
.\scripts\run_spark_hdfs_batch_parity.ps1
~~~

批次报告记录每个运行的状态、报告位置、月度/字段差异数和输入 SHA-256；单仓库失败会继续其他运行，Spark/HDFS 基础设施不可用时将余项标记为 skipped。输出写入 Git 忽略目录 `data/reports/spark_hdfs/batches/<batch-id>/`。如任一源文件哈希变化、存在 parity 差异或并非 10/10 成功，批次整体为 failed。服务更新使用 `--pull never`，保留 HDFS named volumes；不执行 `down -v`、prune 或数据清理。

实际批次 `reconciled-20260923T054452182Z` 状态为 success：10/10 个运行成功、120/120 月、1560 个指标值、0 个差异，实验报告与 processed/curated 输入哈希未变。合成 temporal 与 sparse 场景也均以 13 字段零差异通过，malformed 场景被按预期拒绝。首轮协调器曾因容器内输出路径未跟随子目录而把成功生成的报告留在挂载根目录；路径已修正，并将十份有效成功报告归档为独立批次汇总，没有重复运行 Spark 作业。该结果仍只代表当前单机 Docker Standalone Spark + 单节点 HDFS 的一致性检查，不代表多机、生产性能或健康度评分迁移。

详细拓扑、输入契约、报告字段、错误处理和运行限制见 [Spark/HDFS 本地验证说明](src/project_health/bigdata/README.md)。

## 计划 30：Spark 指标物化与下游复用

计划 30 将可选 Spark/HDFS 链路从 parity 检查扩展为单运行物化：只有当 13 项月度指标、summary totals 和 Contributor snapshot 与 Python reference 完全一致时，才会生成独立 Spark 结果。输出位置为 `data/spark-curated/<owner>__<repo>/<run-id>/`，包含 Python schema 兼容的指标与摘要，以及由既有 Python 评分器产生的两个健康度模型文件。该目录与默认 `data/curated` 隔离，不覆盖或自动合并；FastAPI 只有在显式设置 `CURATED_DATA_ROOT=data/spark-curated` 后才会读取它。

本地 CLI 和 Docker/HDFS 示例、容器挂载及安全边界见 [Spark/HDFS 模块说明](src/project_health/bigdata/README.md)。Docker 实跑需要重新确认 Engine、D 盘存储位置和至少 8 GB 空余空间；固定镜像使用 `--pull never`，既有 named volumes 保留，禁止清理或重格式化。

计划 30 已在 Docker Standalone Spark 3.5.9 / HDFS 3.5.0 上验证 `fastapi/fastapi` 的 2024 样例：12 个月 × 13 项指标零差异，summary/snapshot 一致；baseline-v1、calibrated-v1 健康度及现有 API 的 runs、summary、metrics、health 查询均通过。该结果只证明一个单机样例的输出兼容，不代表多机或生产环境验证；Python `data/curated` 仍是默认权威数据路径。

## 后续开发计划

1. 补充更多真实仓库、更多时间窗口和专家标注，复核候选模型的泛化性。
2. 在人工标注与论文依据充分后，单独制定模型参数校准和统计验证方案。
3. 扩展 GH Archive 历史事件处理，并评估 PySpark、HDFS、Hive 的接入边界。
4. 将稳定结果写入 MySQL/Hive，继续保持 FastAPI 查询契约。
5. 使用计划 18 生成并审计的 reproducible 跨年度论文材料包及其 paper-assets 衍生文件撰写实验章节、结果分析和论文图表；计划 19 的事实核对清单见 docs/experiments/thesis_experiment_materials.md。
6. 补充定时采集、断点续采、权限与本地部署能力。
## 基本运行方式

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
$env:PYTHONPATH = "src"
python -m uvicorn project_health.api.main:app --reload
```

启动后访问 <http://127.0.0.1:8000/health>，预期返回：

```json
{"status": "ok"}
```

运行测试：

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q --basetemp ..\_pytest-temp -p no:cacheprovider
python -m compileall -q src tests
```

### macOS 或 Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
PYTHONPATH=src python -m uvicorn project_health.api.main:app --reload
```

运行测试：

```bash
PYTHONPATH=src python -m pytest
```

`.env` 只用于本机配置，已被 Git 忽略。不要把 Token、数据库密码或其他敏感信息写入代码、README、测试或提交记录。

## 项目目录说明

```text
.
├── .env.example                 # 环境变量模板，不含真实敏感信息
├── .gitignore                   # Python、IDE、日志、数据和大数据临时文件忽略规则
├── README.md                    # 项目说明和开发入口
├── requirements.txt             # 当前本地开发依赖
├── config/
│   ├── health_models.json        # baseline-v1 和 calibrated-v1 模型参数
│   ├── repositories.example.json # 多仓库采集配置示例
│   ├── repositories.experiment.json # 计划 9 固定 2025 年真实实验配置
│   └── repositories.experiment.2024.json # 计划 14 2024 年真实实验配置
├── docs/                        # 需求、设计、数据字典和实验记录
│   ├── DEVELOPMENT.md           # 本地开发和 Git 提交流程
│   ├── README.md                # 文档目录说明
│   └── experiments/              # 真实样本实验说明和人工标注模板
├── data/
│   ├── raw/                     # 原始采集数据，不提交真实大文件
│   ├── processed/               # 清洗和标准化数据
│   ├── curated/                 # 面向分析和展示的结果数据
│   ├── spark-curated/            # parity 后的可选 Spark 指标与健康度产物
│   └── reports/                 # 批量对比和实验报告，不提交生成结果
├── frontend/                    # Vue + ECharts 本地只读分析看板
│   ├── package.json             # 前端依赖和 npm 脚本
│   ├── vite.config.js           # Vite 配置和 FastAPI 代理
│   └── src/                     # 页面、API 封装、图表组件和样式
├── src/project_health/
│   ├── api/                     # FastAPI 应用入口和接口路由
│   │   ├── main.py              # FastAPI 应用和版本化查询路由
│   │   └── curated.py           # curated 文件读取、校验和筛选
│   ├── ingestion/               # GitHub API、GH Archive 等数据采集
│   │   ├── github_client.py      # REST 请求、分页、重试和限流处理
│   │   ├── collector.py         # 五类资源采集和时间过滤
│   │   ├── storage.py           # JSONL 和 manifest 写入
│   │   ├── cli.py               # 单仓库采集命令行入口
│   │   ├── batch.py             # 批量配置校验和串行采集
│   │   └── batch_cli.py         # 多仓库采集命令行入口
│   ├── processing/              # 数据清洗、转换、聚合和 Spark 适配
│   │   ├── normalizer.py        # 五类资源标准化、去重和异常统计
│   │   └── cli.py               # 本地标准化命令行入口
│   └── analytics/               # 指标、健康度评分和趋势分析
│       ├── metrics.py           # 月度活跃度指标计算
│       ├── cli.py               # 本地指标计算命令行入口
│       ├── health.py             # 可配置健康度评分和趋势分析
│       ├── health_cli.py         # 本地健康度评分命令行入口
│       ├── calibration.py        # 模型对比、场景检查和敏感性分析
│       ├── calibration_cli.py    # 本地模型评估命令行入口
│       ├── experiment.py         # 真实样本窗口审计和候选模型比较
│       ├── experiment_cli.py     # 真实样本实验评估命令行入口
│       ├── annotations.py         # 人工标注校验、共识和评估准备
│       ├── annotation_cli.py      # 人工标注模板和评估命令行入口
│       ├── thesis_export.py       # 论文实验材料导出和隐私字段裁剪
│       ├── thesis_export_cli.py   # 论文实验材料导出命令行入口
│       ├── longitudinal_export.py # 跨年度论文材料导出
│       ├── longitudinal_export_cli.py # 跨年度材料导出命令行入口
│       ├── thesis_audit.py        # 论文材料包质量审计
│       └── thesis_audit_cli.py    # 论文材料包审计命令行入口
│   ├── pipeline.py              # 批量本地分析流水线和跨仓库报告
│   └── pipeline_cli.py          # 批量分析流水线命令行入口
├── tests/                       # 自动化测试
├── task_plan.md                 # 本次初始化的工作计划
├── findings.md                  # 初始化阶段发现和技术决策
└── progress.md                  # 初始化阶段进度记录
```

## 开发约定

- 先在本地 Python 环境验证，再引入大数据运行环境。
- 模块之间通过清晰的数据结构和边界协作，避免跨层直接依赖。
- 配置和敏感信息通过环境变量提供，代码中只保留默认的非敏感行为。
- 每次只完成一个小功能，并在本地测试通过后提交。
- 不为了预留而创建没有实际用途的抽象；当需求真实出现时再扩展对应模块。

## 计划 12：实验报告整合与看板增强

计划 12 在现有 Vue 看板和 FastAPI 只读接口上增加了实验结果浏览能力。页面可以明确选择计划 9 实验报告和计划 10 标注评估报告，展示报告状态、生成时间、时间窗口、跨仓库排名、数据覆盖、模型分数差异以及人工标注评估摘要。

当前运行看板同时支持 baseline-v1 和 calibrated-v1 健康度查询。月份筛选仍使用闭区间语义，并同时作用于两个模型；缺少候选模型时保留 baseline-v1 展示。报告内容只通过 API 读取聚合 JSON，不展示标注理由、标注者姓名、原始数据或敏感配置。

新增 API 路径包括 /api/v1/reports/experiments、/api/v1/reports/experiments/{report_id}、/api/v1/reports/annotations 和 /api/v1/reports/annotations/{report_id}。报告根目录由 REPORTS_ROOT 配置，默认值为 data/reports。所有报告和实验数据仍由 Git 忽略。

计划 12 已完成 API 报告查询和前端实验对比看板两个独立功能。报告中的 provisional: true 仍然有效，当前结果用于本地候选模型比较和毕业设计展示，不等同于最终论文结论。

## 计划 13：论文实验材料导出

计划 13 将计划 9 的真实样本实验报告、计划 10 的四位标注者评估报告和已有 curated 月度结果整理为可复现的论文材料包。导出过程只在本地读取 JSON/JSONL，不访问 GitHub，不读取 Token，不修改原始、标准化、指标、健康度或标注输入文件。

使用四位标注者评估报告导出：

    $env:PYTHONPATH = "src"
    python -m project_health.analytics.thesis_export_cli --experiment-report data/reports/experiments/health-v1-2025-final.json --annotation-report data/reports/annotations/health-v1-2025-4-annotators.json --curated-root data/curated --output-dir data/reports/thesis/health-v1-2025

输出目录包含 manifest.json、report.md、repository_comparison.csv、monthly_metrics.csv、data_quality.csv 和 model_evaluation.json，分别用于实验说明、仓库排名、60 条 repository-month 指标、数据质量和候选模型标注评估。输出目录已存在时命令拒绝覆盖，生成结果继续由 Git 忽略。

材料包始终标记 provisional: true。当前 baseline-v1 与 calibrated-v1 的比较属于有限仓库、单年度窗口和现有人工标注下的候选模型验证，不能直接表述为论文最终模型结论；后续仍需更多仓库、时间窗口和专家标注。
