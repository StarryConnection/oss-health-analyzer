# 系统架构说明

## 当前数据流

```text
GitHub REST API
      │
      ▼
data/raw/                 原始 JSONL 与采集 manifest
      │ Python normalizer
      ▼
data/processed/           标准化 JSONL 与窗口 manifest
      │ Python metrics（默认权威）
      ▼
data/curated/             summary.json + metrics.jsonl
      │ Python health scorer
      ▼
health.json / health-calibrated.json
      │
      ├── FastAPI 只读查询 API
      └── Vue + ECharts 本地看板
```

可选的大数据分支读取标准化数据，在 Docker Standalone Spark + 单节点 HDFS 上校验全部 13 项月度指标。单运行物化通过与 Python curated 结果一致性检查后，写到隔离的 `data/spark-curated/`；健康度依旧由 Python 评分器计算。API 默认读取 `data/curated/`，仅显式设置 `CURATED_DATA_ROOT` 才读取 Spark 输出。

## 模块职责

| 模块 | 职责 | 当前边界 |
|---|---|---|
| `ingestion` | GitHub REST API 采集 Commit、Issue、Pull Request、Contributor、Release，保存原始 JSONL 和 manifest | GH Archive 尚未接入 |
| `processing` | 校验成功采集运行，标准化时间与字段，在单次运行内去重并记录异常 | 使用本地 Python，不依赖集群 |
| `analytics` | 月度指标、健康度、场景评估、实验/标注评估和论文材料导出 | baseline-v1 为默认，calibrated-v1 为候选 |
| `pipeline` | 按批次 manifest 串行处理仓库并隔离单仓库阶段失败 | 本地文件流水线 |
| `api` | 安全读取 curated 运行与聚合实验报告，提供只读查询 | 无写接口、无数据库依赖 |
| `frontend` | 通过 API 展示运行、月份指标、模型比较和实验报告摘要 | Vue/Vite/ECharts 本地开发 |
| `bigdata` | Spark 指标一致性验证、批次验证和可选独立物化 | 单机验证，不是生产集群 |

## 数据契约

- `raw`：每资源一个 JSONL，保留 GitHub 原始对象，manifest 描述窗口和采集状态。
- `processed`：每条记录包含统一标识、资源、仓库、运行 ID、UTC 事件时间、采集时间及完整 `raw` 对象。
- `curated`：`summary.json` 保存期间与 contributor 快照汇总；`metrics.jsonl` 每行一个月份，包含 13 项活跃度指标。
- 健康度结果：`health.json` 为默认 baseline-v1；`health-calibrated.json` 保存候选 calibrated-v1。两者均由 Python 评分器生成。
- `spark-curated`：通过 Python reference 校验后生成的可选副本，和默认 curated 路径隔离。
- 批次、实验、标注和论文报告均为 JSON/CSV/Markdown 聚合材料，不替代 raw 或 processed 数据。

## 指标与时间边界

- Commit、Issue/PR 创建和 Release 按各自事件时间归月。
- Issue/PR 的关闭与 PR 合并动作只有落在采集窗口 UTC 左闭右开区间内才计入；窗口外动作保留在原始和标准化记录中。
- Issue 关闭时长与 PR 合并时长只统计非负样本，按月份输出中位数和样本数。
- 活跃贡献者是月度事件作者登录名去重结果；Contributor 资源是采集时快照，不摊入每月。
- 当前没有实现 Star/Fork、Issue 关闭率、Issue 积压、首次响应时间或 contributor churn 等指标。

详细统计口径见 [实验数据字典](../experiments/data_dictionary.md)。

## 运行与安全边界

- GitHub Token 只从环境变量读取；API 与前端不读取 Token。
- API 对数据根目录和文件名做校验，文件缺失或损坏以 HTTP 状态返回；读取不触发隐式重算。
- 输出模块拒绝覆盖已存在的运行/报告，实验数据路径由 `.gitignore` 排除。
- HDFS/Spark 验证、样本和限制见 [Spark/HDFS 验证记录](../experiments/spark_hdfs_validation.md)；不应将单机结果表述为多机或生产部署。
