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
| 健康度首版拆为活动度、协作度、响应度三个组件 | 覆盖现有月度指标，同时保持评分规则简单、可解释和易测试 |
| 评分采用固定上限归一化、0–100 分和四级等级 | 当前没有足够样本校准复杂模型，先提供可运行的基线，避免伪造精确结论 |
| 响应度只使用有效生命周期样本，缺失时按可用组件重算 | 缺少 Issue/PR 关闭或合并样本不等于健康度为零 |
| 趋势用相邻月评分差值，绝对变化达到 5 分才标记上升或下降 | 使用标准库即可实现，后续可在历史样本充足后替换为更稳健的趋势模型 |
| 健康度结果写入同一指标运行目录的 `health.json` | 复用现有数据分层和运行标识，不创建额外结果目录 |
| API 读取根目录由 `CURATED_DATA_ROOT` 控制，默认值为 `data/curated` | 本地无需额外配置，部署时可以安全替换数据位置 |
| API 通过 owner、repo、run_id 构造并校验根目录内路径 | 避免把任意本地路径暴露给 HTTP 请求 |
| 月度筛选是包含起止月份的 `YYYY-MM` 区间 | 与现有 `metrics.jsonl` 的自然月记录保持直观一致 |
| 健康度筛选重新生成 periods 的 baseline、相邻变化和整体摘要 | 让 API 响应严格对应用户请求的时间范围 |
| 健康度参数集中放在 `config/health_models.json` | 让模型版本、权重、上限和阈值可审查、可复现，不新增运行时依赖 |
| 使用冻结的 `HealthModelConfig` 和只读映射承载参数 | 防止评分过程意外修改模型配置，并保持调用方接口简单 |
| 保留 baseline-v1，calibrated-v1 使用独立的 `health-calibrated.json` | 避免覆盖已有 `health.json`，保持 FastAPI 当前查询契约不变 |
| 没有人工标注数据时采用固定场景约束与单因素敏感性分析 | 能验证评分方向、边界和缺失数据处理，但不会伪装成最终论文校准 |
| calibrated-v1 只将组件权重调整为 0.35/0.35/0.30 | 适度提高响应度影响，控制候选模型相对 baseline 的变化范围 |

## Issues Encountered

| Issue | Resolution |
|-------|------------|
| 计划文件首次误写到仓库上级目录 | 已删除上级误写文件，并将规划记录放入当前仓库 |

## Resources

- 项目需求依据：上级目录 `项目文档\选题初始总结.md`
- Git 仓库：当前目录 `D:\作业\毕设\项目`
