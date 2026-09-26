# 计划 32：可选 MySQL 查询后端与本地数据导入

## 目标

为现有 FastAPI 增加可选 MySQL 只读查询后端和显式导入工具。文件后端保持默认，JSON/JSONL 仍是权威源；导入不覆盖身份冲突、不删除数据库记录，也不由 API 或分析流水线自动触发。

## 阶段清单

### 阶段 1：存储和配置
- [x] 核对现有 API、文件验证器、报告公开投影和仓库状态。
- [x] 新增独立 `mysql:8.4.11` Compose，端口限定本机并使用持久 named volume。
- [x] 新增独立 `requirements-mysql.txt`，默认依赖不包含 MySQL Connector/Python。
- [x] 新增版本化 schema 初始化和四类数据表：运行摘要、月度指标、健康度、聚合报告。

### 阶段 2：显式导入与 API 后端切换
- [x] 扫描显式指定的 curated 和 reports 根目录，逐运行/报告处理。
- [x] 复用现有 schema 校验与报告脱敏投影；只导入 API 可见数据。
- [x] 实现幂等识别、内容冲突拒绝、逐对象事务和隔离统计。
- [x] 保持 `files` 默认行为；MySQL 模式覆盖现有只读查询，连接失败统一返回安全的 503。
- [x] 确认 `/health` 不依赖数据库。

- [x] 完成新增离线测试和全量回归测试（163 passed）。
- [x] 执行编译、CLI help、Compose 配置、敏感信息与 diff 检查。
- [x] Docker 实际验收前确认 Engine 可连接、WSL 数据发行版位于 `D:\Docker\wsl\DockerDesktopWSL\main`，D 盘剩余约 174 GB；拉取固定 `mysql:8.4.11` 镜像。
- [x] 使用 MySQL Server 8.4.11 和 Connector/Python 9.7.0 初始化 schema 并导入 15 个 curated 运行、9 份有效聚合报告；再次导入均识别为未变更。
- [x] 比较 114 个文件/MySQL API 响应，覆盖 15 个运行、3 份实验报告和 6 份标注报告；源 curated/reports 的 254 个文件哈希前后不变。
- [x] 验证停库后 `/health` 为 200、数据查询返回安全 503；MySQL 容器已停止，named volume 保留。
- [x] 识别并修复 MySQL 缺失资源错误分支的未定义异常名，新增对应回归测试。
- [x] 更新 README、API/大数据说明、开发记录。

### 阶段 4：提交
- [x] 最终复核后仅提交计划 32 的代码、测试、配置和文档。
- [x] 创建 `feat(storage): add optional MySQL query backend`；本地单机集成验收通过，不表述为生产验证。

## 已锁定约束

- Hive 留到后续独立计划。
- 不导入 raw、processed、标注明细、标注者姓名或理由。
- 不修改现有 Python 指标、健康度算法、报告与真实文件。
- 不删除容器数据卷；禁止 `down -v`、`prune` 或清理已有服务数据。
- 可选 MySQL 连接器只在 MySQL 模式/CLI 调用时需要；数据库凭据只存在于本地 `.env`。
