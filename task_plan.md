# Task Plan: 项目基础初始化

## Goal

为 GitHub 开源软件项目活跃度与健康度分析系统建立一个可直接开始本地 Python 开发、后续可平滑扩展到大数据处理和 Web 展示的最小项目骨架。

## Current Phase

Phase 8: 本地活跃度指标计算（已完成）

## Phases

### Phase 1: 需求与现状确认

- [x] 确认仓库根目录和当前文件状态
- [x] 记录项目目标、约束和已有内容
- **Status:** complete

### Phase 2: 结构与基础配置设计

- [x] 选择最小且可扩展的目录边界
- [x] 确定本地开发依赖和配置约定
- **Status:** complete

### Phase 3: 项目骨架实现

- [x] 创建 README、依赖、环境变量示例和忽略规则
- [x] 创建后端、数据处理、前端预留和测试目录
- **Status:** complete

### Phase 4: 验证与交付

- [x] 检查目录和 README 一致性
- [x] 扫描敏感信息和明显配置错误
- [x] 记录验证结果并交付总结
- **Status:** complete

### Phase 5: GitHub REST 采集功能

- [x] 实现客户端、分页、重试和限流处理
- [x] 实现五类资源采集、时间过滤和 JSONL/manifest 存储
- [x] 实现本地 CLI、模拟 HTTP 测试和功能文档
- **Status:** complete

### Phase 6: GitHub 采集功能验证

- [x] 运行完整测试和 Python 编译检查
- [x] 检查 CLI 参数校验、README 一致性和敏感信息
- [x] 检查暂存文件并准备独立功能 Commit
- **Status:** complete

### Phase 7: 本地数据标准化与清洗

- [x] 实现成功采集运行的 manifest 校验和五类 JSONL 标准化
- [x] 实现 UTC 时间统一、单次运行去重和异常记录统计
- [x] 实现处理 CLI、处理 manifest 和原子 JSONL 输出
- [x] 补充处理测试、文档和真实采集样例验证
- **Status:** complete

### Phase 8: 本地活跃度指标计算

- [x] 实现标准化运行校验和按月指标聚合
- [x] 实现 Commit、Issue、Pull Request、Contributor 和 Release 指标
- [x] 实现 PR 合并率、生命周期中位数和活跃贡献者统计
- [x] 实现 `summary.json`、`metrics.jsonl`、CLI 和输入校验
- [x] 补充测试、文档和真实标准化样例验证
- **Status:** complete

## Decisions Made

| Decision | Rationale |
|----------|-----------|
| 仓库根目录使用当前 `项目` 文件夹 | 与用户已初始化的 Git 仓库范围一致 |
| 先以普通本地 Python 环境为默认开发方式 | 不让 Hadoop、HDFS、Spark 集群阻塞第一阶段开发 |
| 采用 `src` 下的 `api`、`ingestion`、`processing`、`analytics` 边界 | 让采集、处理、分析和服务解耦，同时避免过度抽象 |
| 依赖文件先保持轻量 | 当前只需要 FastAPI 服务骨架和测试能力，不提前引入 Spark/Hadoop/MySQL 客户端 |
| GitHub 客户端使用 Python 标准库 HTTP，CLI 使用 `argparse` | 减少运行时依赖；当前功能不需要异步或第三方 API SDK |
| 使用 `python-dotenv` 加载本地 `.env`，Token 仍只来自环境变量 | 保持本地启动方便，同时避免 Token 进入命令行参数 |
| 每次采集创建 UTC 时间目录，并用临时文件改名完成原子写入 | 重跑不覆盖历史结果，失败时可识别部分文件 |
| 先提交基线，再把采集实现、测试和文档作为一个功能 Commit | 与开发手册中“一功能一 Commit”规则一致 |
| 标准化结果使用五个独立 JSONL 文件 | 保持资源边界清晰，后续指标和 Spark/Hive 表容易映射 |
| 标准化记录保留统一字段和完整 `raw` 对象 | 便于指标计算，同时避免 GitHub 新字段导致信息丢失 |
| 去重只作用于单次运行，异常记录跳过并统计 | 不混淆不同采集快照，并让单条坏数据不阻断整批处理 |
| 指标按月聚合，动作按各自时间字段归属 | 让创建、关闭和合并趋势反映实际发生月份 |
| PR 合并率使用关闭 PR 作为分母，零分母返回 null | 避免把没有关闭样本误解为 0% |
| 首版不计算 Issue 关闭率和积压量 | 当前输入可能不是完整历史，避免输出不完整结论 |
| 处理结果使用 `summary.json` 和 `metrics.jsonl` | 总体摘要和月度序列分离，方便后续 API 和图表读取 |

## Errors Encountered

| Error | Attempt | Resolution |
|-------|---------|------------|
| 计划文件首次写入到仓库上级目录 | 1 | 确认实际路径后移除上级文件，并改为写入 `项目` 仓库根目录 |
| 测试命令从仓库上级目录执行，导致 `PYTHONPATH` 指向错误 | 1 | 改用 `D:\作业\毕设\项目` 作为工作目录重新执行 |
| JSONL 测试断言把单行记录当作 JSON 数组 | 1 | 改为逐行解析 JSONL 后再断言记录列表 |
