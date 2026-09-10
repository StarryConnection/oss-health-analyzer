# Task Plan: 项目基础初始化

## Goal

为 GitHub 开源软件项目活跃度与健康度分析系统建立一个可直接开始本地 Python 开发、后续可平滑扩展到大数据处理和 Web 展示的最小项目骨架。

## Current Phase

Phase 4: 验证与交付（已完成）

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

## Decisions Made

| Decision | Rationale |
|----------|-----------|
| 仓库根目录使用当前 `项目` 文件夹 | 与用户已初始化的 Git 仓库范围一致 |
| 先以普通本地 Python 环境为默认开发方式 | 不让 Hadoop、HDFS、Spark 集群阻塞第一阶段开发 |
| 采用 `src` 下的 `api`、`ingestion`、`processing`、`analytics` 边界 | 让采集、处理、分析和服务解耦，同时避免过度抽象 |
| 依赖文件先保持轻量 | 当前只需要 FastAPI 服务骨架和测试能力，不提前引入 Spark/Hadoop/MySQL 客户端 |

## Errors Encountered

| Error | Attempt | Resolution |
|-------|---------|------------|
| 计划文件首次写入到仓库上级目录 | 1 | 确认实际路径后移除上级文件，并改为写入 `项目` 仓库根目录 |
| 测试命令从仓库上级目录执行，导致 `PYTHONPATH` 指向错误 | 1 | 改用 `D:\作业\毕设\项目` 作为工作目录重新执行 |
