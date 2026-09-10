# 开源软件项目活跃度与健康度分析系统

《基于大数据的开源软件项目活跃度分析与健康度趋势评估系统设计与实现》是一个面向 GitHub 开源项目的软件工程数据分析系统。项目计划采集 Commit、Issue、Pull Request、Contributor、Release 以及 Star、Fork 等公开数据，经过清洗、聚合和指标计算，形成项目健康度评分、趋势变化和风险原因分析，并通过 Web 页面进行可视化展示。

当前仓库处于基础初始化阶段，已经具备本地 Python 开发所需的最小骨架和 FastAPI 健康检查接口；GitHub 数据采集、Spark/HDFS 处理、健康度模型、数据库和前端功能将在后续阶段逐步实现。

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
| 本地开发 | Python 3.10+、虚拟环境 | 当前可用 |
| 后端 | FastAPI、Uvicorn | 已建立最小入口 |
| 数据处理 | Python、PySpark、Spark SQL | 先本地 Python，后续接入 |
| 大数据存储 | Hadoop、HDFS、Hive | 后续接入 |
| 结果存储 | MySQL、Hive | 后续接入 |
| 前端 | Vue、ECharts | 已预留目录，尚未实现 |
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
本地 Python 处理 / PySpark 清洗与聚合
          |
          v
项目指标计算
          |
          v
健康度评分与趋势分析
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

当前为“项目骨架初始化”阶段，已完成：

- Git 仓库基础结构。
- 本地 Python 依赖清单。
- 环境变量示例和敏感文件忽略规则。
- FastAPI 应用入口。
- `/health` 健康检查接口和对应测试。
- 数据采集、处理、分析、数据分层、文档和前端目录边界说明。

当前未实现：

- GitHub API 鉴权和数据采集。
- GH Archive 下载与解析。
- HDFS、Spark、Hive 和 MySQL 接入。
- 健康度评分模型和趋势算法。
- Vue 页面与 ECharts 图表。

## 后续开发计划

1. 明确第一版 GitHub 数据范围、时间窗口和项目配置格式。
2. 开发本地 GitHub 数据采集模块，先支持少量项目和有限时间范围。
3. 定义统一的数据模型与清洗规则，补充可重复运行的本地样例数据测试。
4. 实现 Commit、Issue、PR、Contributor 和 Release 的基础指标计算。
5. 设计并验证健康度评分权重、分级标准和趋势变化原因分析。
6. 将稳定的本地处理流程迁移到 PySpark，并按需要接入 HDFS/Hive。
7. 建立 FastAPI 查询接口和 MySQL/Hive 结果存储。
8. 开发 Vue + ECharts 可视化页面，完成联调和毕业设计验证。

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
python -m pytest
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
├── docs/                        # 需求、设计、数据字典和实验记录
├── data/
│   ├── raw/                     # 原始采集数据，不提交真实大文件
│   ├── processed/               # 清洗和标准化数据
│   └── curated/                # 面向分析和展示的结果数据
├── frontend/                    # Vue + ECharts 前端预留目录
├── src/project_health/
│   ├── api/                     # FastAPI 应用入口和接口路由
│   ├── ingestion/               # GitHub API、GH Archive 等数据采集
│   ├── processing/              # 数据清洗、转换、聚合和 Spark 适配
│   └── analytics/               # 指标、健康度评分和趋势分析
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
