# 项目文档整理发现

## 基线

- 当前 Git 根目录为 `D:\作业\毕设\项目`，起始提交为 `1cf502b`，工作区干净。
- 用户确认本次允许整理文档分区并归档根目录管理历史；源码、配置、脚本和数据目录不搬动。
- 历史管理文件存放在 `docs/history/`，当前计划仍保留在仓库根目录，满足后续规划工作流。

## 已发现的问题

- 根 `README.md` 约 42 KB，混合入门、架构、各计划操作说明和历史验收记录；计划 12/13 出现在文档末尾，目录树遗漏 `bigdata/`、`scripts/`、Docker 配置等实际结构。
- README 将 Star/Fork、Issue 关闭率/积压量、活跃开发天数等规划项与已有指标混排；需明确区分当前实现与后续方向。
- `docs/DEVELOPMENT.md` 仍按项目早期阶段排列开发顺序；`docs/experiments/README.md`、分析和大数据模块文档含多处按计划编号堆叠的说明。
- `docs/experiments/thesis_chapter_draft.md` 将 Spark/HDFS 实跑描述为尚未执行，与计划 27–30 的记录不符；计划 30 已完成单机 HDFS→Spark 物化和 API 下游读取验证。
- Python 模块现有边界清晰，CLI 路径与 Docker 脚本直接引用稳定路径；本次不重排 `src/`、`scripts/`、`config/` 或 `data/`。

## 统一口径

- Python `data/curated` 仍是默认权威数据路径；Spark 输出隔离在 `data/spark-curated`。
- 已完成 Docker Standalone Spark/HDFS 的单机验证，包括 13 指标 parity、跨 10 个年度运行的批量 parity 和一个运行的独立物化/API 读取。
- 这些结果不代表多机扩展、生产部署或健康度评分迁移；评分逻辑仍由 Python 执行。

## 计划 31 整理结果

- 根 README 作为当前用户入口，按项目状态、真实数据流、快速启动、指标口径和文档导航组织；计划编号历史不再重复堆放在入口页。
- 原根目录管理文件按字节内容原样保存在 `docs/history/`；历史实验改进计划也归档，论文实验辅助文档集中于 `docs/thesis/`。
- `docs/architecture/system_overview.md` 是当前模块职责和数据契约说明；实验设计/时间口径位于 `docs/experiments/`；计划 27–30 的有限运行证据集中于 `spark_hdfs_validation.md`。
- `src/project_health/*/README.md` 和 `frontend/README.md` 保持就近维护；项目源码、配置、脚本和数据目录未移动。
- 归档前后 SHA-256 对照：task_plan `4279A4FD3FB9AFE916CCC1A1738620ACBD26567143D5A846D49CF7D0A4784392`；progress `A57048990CA845C5C5B3B1DB999632D15801C75D5860BC0B79755E3B9D4BA0E6`；findings `406E209C3CBC6C552F7868DC02039079862737C67283529D6D0ACCE67CBCB157`。
- 全量测试为 153 passed；编译检查、相对链接检查、敏感信息模式扫描和 diff whitespace 检查通过。Spark/HDFS 现状仍限定为单机验证，不作生产或多机表述。
