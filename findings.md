# Findings & Decisions

## Requirements

- 初始化毕业设计项目骨架，不实现完整业务功能。
- 支持未来接入 GitHub API、GH Archive、HDFS、Spark、Hive、MySQL、FastAPI、Vue 和 ECharts。
- 当前优先保证普通本地 Python 环境可开发。
- 所有 Token、密码和本地环境信息通过环境变量管理。
- 忽略虚拟环境、IDE 文件、日志、大型原始数据和 Hadoop/Spark 临时产物。

## Research Findings

- 仓库根目录为 `D:\作业\毕设\项目`，已有 `.git`，当前没有业务文件和提交。
- 上级目录中的项目总结位于 `D:\作业\毕设\项目文档\选题初始总结.md`，主题是 GitHub 开源软件项目活跃度与健康度分析。
- 当前“项目”目录为空，因此没有已有代码、配置或接口需要兼容。
- 参考目录中的校园二手交易平台开题报告仅作为格式样张，不作为本项目需求。

## Technical Decisions

| Decision | Rationale |
|----------|-----------|
| `src/project_health` 作为 Python 包根目录 | 避免根目录模块名冲突，便于后续测试和部署 |
| `api` 只放 FastAPI 入口与路由，`ingestion` 只负责采集，`processing` 负责清洗聚合，`analytics` 负责评分与趋势 | 保持职责边界清晰，后续替换数据源或计算引擎时影响面小 |
| `data/raw`、`data/processed`、`data/curated` 只保留说明文件 | 提前约定数据分层，但不把真实数据提交到 Git |
| 第一阶段依赖 FastAPI、Uvicorn 和 Pytest | 提供本地 API 开发和最小验证能力，暂不强制 Spark/Hadoop/MySQL |
| Vue 前端仅保留目录说明 | 当前请求只做项目骨架，不生成没有实际功能的前端代码 |

## Issues Encountered

| Issue | Resolution |
|-------|------------|
| 计划文件首次误写到仓库上级目录 | 已删除上级误写文件，并将规划记录放入当前仓库 |

## Resources

- 项目需求依据：上级目录 `项目文档\选题初始总结.md`
- Git 仓库：当前目录 `D:\作业\毕设\项目`
