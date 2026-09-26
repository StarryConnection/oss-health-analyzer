# 项目进度

## 2026-09-26：计划 32 完成

- 开始时仓库工作区干净，基线提交为 `3984c0a docs: reorganize project documentation`。
- 已新增 MySQL 8.4.11 独立 Compose 配置、MySQL 可选依赖、版本化 schema 初始化、显式导入器和 CLI。
- 已为 API 加入 `API_DATA_BACKEND=files|mysql` 选择层；文件模式为默认，MySQL 模式查询运行、指标、双模型健康度和聚合报告。
- 已更新根 README、API/大数据说明、架构说明与开发手册，写明文件权威源、显式导入、切换方式及 Hive 边界。
- 全量验收：`PYTHONPATH=src python -m pytest -q tests` 为 163 passed、2 条第三方弃用警告；`compileall`、MySQL CLI help、Docker Compose `config --quiet` 和 `git diff --check` 均通过。
- Docker Engine 可连接；Docker Desktop 的 WSL 数据发行版登记于 `D:\Docker\wsl\DockerDesktopWSL\main`，D 盘剩余约 174.12 GB。拉取并使用 `mysql:8.4.11`，实际 MySQL Server 为 8.4.11，Connector/Python 为 9.7.0。
- 实际导入 15 个 curated 运行和 9 份有效聚合报告；两次重复导入均为未变更。2 份不符合当前报告 schema 的历史 JSON 被逐项报告为无效源，与文件 API 的可见集合一致。
- 文件后端与 MySQL 后端 114 个响应完全一致，覆盖 15 个运行、3 份实验报告、6 份标注报告，以及摘要、指标、月度闭区间筛选和两种健康度结果。
- 停止 MySQL 后 `/health` 仍返回 200，数据接口返回不泄漏连接信息的 503。容器保持停止，`project-health-mysql_mysql_data` named volume 保留。
- 对 `data/curated` 与 `data/reports` 共 254 个源文件做 SHA-256 前后核对，全部未改变；未修改 `.env`，没有生成新的本地报告或改写真实数据。
- 集成测试发现 MySQL 查询层缺失对象分支引用未定义异常名，已按现有 API 错误类型修正，并增加回归测试。新测试首次因误传内部 helper 的参数个数失败，校正调用后定向测试 10 passed。
- 可选 Connector 首次安装遇到包站点默认读取超时，延长超时后成功安装；默认项目依赖未增加 Connector。
- 本次只读最终复核确认 Git 变更清单限于计划 32 的代码、测试、Compose/依赖配置和文档；真实数据、`.env`、容器数据卷未加入 Git。
- 已创建独立提交 `feat(storage): add optional MySQL query backend`。MySQL 容器保持停止，named volume 留存。
