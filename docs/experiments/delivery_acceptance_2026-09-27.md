# 软件交付验收状态（2026-09-27）

本文汇总当前已知的浏览器、API、数据库和大数据验收边界。历史实验细节保留在[Hive 验证记录](hive_validation.md)和[Spark/HDFS 验证记录](spark_hdfs_validation.md)；本页不替代各组件的操作手册。

## 更新（2026-09-28）

计划 36 的 Hive v2 在线只读查询和 Hive Vue 成功态页面验收现已完成。项目全量离线复验基线仍是提交 `62f53922` 的 `246 passed`；起始提交 `b97a214` 之后，本次只新增文档与截图证据，没有重新运行测试或声明新的测试结果。

桌面截图：[1440 × 1100](../assets/acceptance/hive-vue-live-desktop-2026-09-28.png)；窄屏截图：[390 × 844](../assets/acceptance/hive-vue-live-narrow-2026-09-28.png)。截图支持核对可见选择条件、24 行结果、5 张汇总卡、3 个图表及窄屏布局；HTTP 200、console/runtime/network 记录来自受控 CDP 运行，不由像素独立证明，其中 console 错误、runtime 异常、本地网络请求失败和外部 URL 计数均为 0。详细记录与图片见[Hive 验证记录](hive_validation.md)。

## 当前验收矩阵

| 范围 | 状态 | 证据与边界 |
|---|---|---|
| 普通 Python 看板 | 已完成真实浏览器交互验收 | 覆盖加载、筛选、空数据、失败重试、快速切换和窄屏；相关修复提交 `b598ab0`、`034b17b`。 |
| Hive Java 查询网关与 FastAPI v2 | 已完成真实查询验收 | Java 网关在容器内通过 `javac` 编译；查询路径通过 `127.0.0.1:18765` 和 FastAPI v2；`fastapi/fastapi`、`django/django` 各 12 个月 × 13 项指标与 curated 数据对照为 0 mismatch。无效选择在接口契约/运行验证中安全返回 400；真实停止 gateway 后，对同一 FastAPI 请求取得 HTTP 503，耗时 2.242 秒且 detail 仅为 `Hive query service is unavailable`。 |
| Hive Vue 活动面板成功态页面 | 已完成真实视觉/交互验收 | 在真实 Hive、FastAPI 和 Vite 运行时通过隔离的 Chrome 153 CDP 选择 v2 报告、`health-v1-2024`、`fastapi/fastapi` 与 `django/django`、`2024-01` 至 `2024-12`；页面请求 HTTP 200，显示 24 行、18 个表头（含 13 项指标）、5 张汇总卡和 3 个图表。桌面[截图](../assets/acceptance/hive-vue-live-desktop-2026-09-28.png)与 390 × 844 窄屏[截图](../assets/acceptance/hive-vue-live-narrow-2026-09-28.png)保留在文档资产中；窄屏页面无整体横向溢出，表格可局部滚动。HTTP 状态及 console 错误、runtime 异常、本地网络请求失败和外部 URL 计数均来自受控 CDP 运行记录，计数均为 0；截图仅支持核对可见选择条件与页面布局。 |
| MySQL 既有容器查询路径 | 已完成只读等价性验收 | 固定只读 SQL 与文件后端 FastAPI 的 summary、metrics、health 响应等价；未执行 init、import、migration、DML、DDL 或账户变更。容器已停止，卷保留。数据库级只读角色未配置，长期边界仍是应用层只读。 |
| Spark/HDFS parity | 已完成一次真实 parity | `fastapi/fastapi` run `20260920T132244454524Z`：12 个月 × 13 项指标、0 mismatch；服务已停止，卷保留。仅为固定单机样例。 |
| 全量离线复验 | 已完成（验收基线提交 `62f53922`） | 2026-09-27 对该代码快照 pytest `246 passed`；compileall、CLI、PowerShell、Compose、前端构建及敏感扫描通过。完整计数、警告和边界见下方复验记录。 |

## 计划 37–42 证据入口

- 计划 37 指标定义与 13 项契约：[`数据字典`](data_dictionary.md)。
- 计划 38 GH Archive 范围决策：[`数据源与 GH Archive 决策`](data_sources.md)。
- 计划 39 批量采集与重复运行边界：[`采集模块说明`](../../src/project_health/ingestion/README.md)。
- 计划 40 浏览器验收：普通 Python 看板与 Hive Vue 成功态页面均已通过，具体运行证据见[Hive 验证记录](hive_validation.md)。
- 计划 41 MySQL、Spark/HDFS 与 Hive 的验证入口：见上方验收矩阵及[Hive](hive_validation.md)、[Spark/HDFS](spark_hdfs_validation.md)记录。
- 计划 42 安全、运维和文档收口：见[开发手册](../DEVELOPMENT.md)、[系统架构说明](../architecture/system_overview.md)、[大数据运行说明](../../src/project_health/bigdata/README.md)及本页。

### 2026-09-27 全量离线复验细节

验收基线为提交 `62f53922`；本次文档提交是其后的 docs-only 更新。全量 pytest 在该基线上完成，`246 passed`，存在 2 条既有 deprecation warnings，耗时 16.81 秒。`compileall` 覆盖 81 个 Python 文件；18 个 CLI help 检查全部通过；当前实际存在的 7 个 `.ps1` 脚本 AST 检查为 7/7。Hive、MySQL、Spark/HDFS 三组 Compose 配置校验均使用 `config --quiet` 并以退出码 0 完成；Docker `config.json` 访问警告共 6 条，本轮没有启动 Docker Engine。

Vite 构建处理 571 个 modules 并成功完成，JavaScript chunk 为 1,181.57 kB，出现既有超过 500 kB 的提示。对 90 个 tracked source/docs 文件的敏感信息扫描为 0 命中；tracked `.env` 文件为 0。pytest 覆盖 Hive 拓扑、API 与 v2 路径。复验完成时 `git status`、`git diff` 和 `git diff --cached` 均为空，运行产生的 `__pycache__` 与 `dist` 均被忽略。

## 安全与运行边界

- Python `data/curated/` 和文件报告仍是权威来源；MySQL、Spark/HDFS、Hive 是显式启用的本地查询或校验副本，各副本结果保留 attempt、experiment、仓库和源运行身份。
- Hive v2 查询默认关闭。启用后只接受由成功、零差异、源哈希未变化报告授权的 attempt、experiment、仓库和闭区间月份；API 只访问 `http://127.0.0.1:18765`，Java 网关只执行固定查询，HiveServer2 不向宿主机发布端口。
- Hive 查询栈由使用者显式运行 `scripts/start_hive_query.ps1` / `scripts/stop_hive_query.ps1`。启动复用既有镜像、凭据、驱动、内部网络和卷，使用 `--pull never`，缺少前置状态时拒绝启动，不创建缺失卷、不格式化 HDFS；停止保留 named volumes。
- MySQL 查询代码只读，但 API 与导入器共用配置账户，因此不能将其描述为数据库授权层面的只读隔离。此次等价性检查没有执行任何写入或账户调整。
- 实验数据状态保持 `provisional`；GH Archive 对现有 13 项指标不是必需项，目前未接入。定时采集、生产多机、HA、公网部署和生产级容错不属于本轮验收门槛。

## 当前运行状态

本轮服务已停止。Hive 7 个容器为 `exited`，3 个专用 named volumes 保留；端口 `18765`、`8000`、`5173`、`9233` 空闲。无关 Ollama、AstrBot、NapCat 服务未修改。单机本地查询和 parity 验收不表示服务仍在运行，也不证明 Docker Engine 后续持续可用。

## 相关记录

- [Hive 本地验证与查询链路](hive_validation.md)
- [Spark/HDFS 实际验证](spark_hdfs_validation.md)
- [系统架构说明](../architecture/system_overview.md)
- [开发手册与服务启停](../DEVELOPMENT.md)
