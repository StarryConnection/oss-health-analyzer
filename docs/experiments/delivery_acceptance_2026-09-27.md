# 软件交付验收状态（2026-09-27）

本文汇总当前已知的浏览器、API、数据库和大数据验收边界。历史实验细节保留在[Hive 验证记录](hive_validation.md)和[Spark/HDFS 验证记录](spark_hdfs_validation.md)；本页不替代各组件的操作手册。

## 更新（2026-09-28）

计划 43 集成验收与最终交付已完成。计划 35 的 Hive v1/v2 验证报告面板，以及计划 36 的 Hive v2 在线只读查询和月度活动面板，均已完成真实浏览器验收。提交 `62f53922` 上的 `246 passed` 等全量复验记录保留为历史基线；计划 43 又在验收时 HEAD `0fee0a5` 对当时工作树重跑全套离线检查，并新增 CSS build 与真实浏览器验收。浏览器运行单独记录，不计作新的 pytest 结果；详细计数见下方复验记录。

计划 44 已完成真实 MySQL reader 授权与 API 对照验收。凭据分离、授权脚本、脚本临时进程凭据支持分别在提交 `1191f31`、`a918e3f`、`a1ecffd`；脚本专项 30 passed、MySQL 定向 46 passed + 2 条既有弃用警告，当前全量 pytest 282 passed + 2 条既有 Starlette/TestClient 弃用警告（41.21 秒）。计划 32/41/43 的 MySQL 验收仍保留为旧共享账户查询历史快照。

计划 45 已把常用 Markdown 说明整理为前端内置分类使用说明。页面包含快速开始、页面操作、指标与数据、进阶功能和常见问题，不执行采集、计算、数据库授权或服务编排。生产构建通过；Codex in-app browser 在 1440 × 1000 与 390 × 844 下完成五类切换、键盘导航、FAQ、返回看板及浅色/深色主题验收，console warning/error 为 0，页面无整体横向溢出。

桌面截图：[1440 × 1100](../assets/acceptance/hive-vue-live-desktop-2026-09-28.png)；窄屏截图：[390 × 844](../assets/acceptance/hive-vue-live-narrow-2026-09-28.png)。截图支持核对可见选择条件、24 行结果、5 张汇总卡、3 个图表及窄屏布局；HTTP 200、console/runtime/network 记录来自受控 CDP 运行，不由像素独立证明，其中 console 错误、runtime 异常、本地网络请求失败和外部 URL 计数均为 0。详细记录与图片见[Hive 验证记录](hive_validation.md)。

计划 35 最终浏览器 runId 为 `6bdce54e-66d4-49f8-9a35-0f0d17a5081c`。窄屏修复前页面右侧越界 `40.796875px`；应用窄屏 CSS 修复后 selector 与打开菜单水平越界均为 `0px`，页面整体溢出为 `0px`，两张宽表保留局部滚动。该修复随后独立提交为 `0fee0a5`。Plan 35 桌面截图 SHA-256 为 `EB23758244DF4EF95A85E1C65B0DE73426B50801DB4A20834476689F3B6B12A4`，窄屏截图 SHA-256 为 `84D8F9702D4AFEFED145E1A0C7FE812DB89A7168B04A3EE2A215F5AB4ED20694`；详见[Hive 验证记录](hive_validation.md)。

## 当前验收矩阵

| 范围 | 状态 | 证据与边界 |
|---|---|---|
| 普通 Python 看板 | 已完成真实浏览器交互验收 | 覆盖加载、筛选、空数据、失败重试、快速切换和窄屏；相关修复提交 `b598ab0`、`034b17b`。 |
| 前端内置使用说明 | 已完成真实浏览器交互验收 | 顶部可在数据看板和使用说明间切换；五类说明、方向键/Home/End、FAQ、返回看板、浅色/深色主题均通过。1440 × 1000 与 390 × 844 页面无整体横向溢出，分类栏和命令块保留局部滚动；页面只展示说明内容。 |
| Hive v1/v2 验证报告面板 | 已完成真实视觉/交互验收 | 最终 runId `6bdce54e-66d4-49f8-9a35-0f0d17a5081c` 使用本地 FastAPI、Vite 和隔离 Chrome CDP 验证真实 v1/v2 HTTP 200、快速切换、空列表、注入 503 后重试恢复，以及 390 × 844 窄屏。两版均为 5 个仓库、10 个运行、120 行、13 字段、0 差异；桌面[截图](../assets/acceptance/hive-report-live-desktop-2026-09-28.png)与窄屏[截图](../assets/acceptance/hive-report-live-narrow-2026-09-28.png)已保留。应用窄屏 CSS 修复后 selector、打开菜单和整页溢出均为 `0px`，两表局部滚动；该修复随后独立提交为 `0fee0a5`。截图 SHA-256 及 CDP 细节见[Hive 验证记录](hive_validation.md)。没有外部请求或 Hive 月度查询；主动注入 503 对应 1 条预期 Chrome 网络日志，非预期 console/runtime/log 错误为 0。该面板读取本地聚合报告，不证明在线 Hive 可用。 |
| Hive Java 查询网关与 FastAPI v2 | 已完成真实查询验收 | Java 网关在容器内通过 `javac` 编译；查询路径通过 `127.0.0.1:18765` 和 FastAPI v2；`fastapi/fastapi`、`django/django` 各 12 个月 × 13 项指标与 curated 数据对照为 0 mismatch。无效选择在接口契约/运行验证中安全返回 400；真实停止 gateway 后，对同一 FastAPI 请求取得 HTTP 503，耗时 2.242 秒且 detail 仅为 `Hive query service is unavailable`。 |
| Hive Vue 活动面板成功态页面 | 已完成真实视觉/交互验收 | 在真实 Hive、FastAPI 和 Vite 运行时通过隔离的 Chrome 153 CDP 选择 v2 报告、`health-v1-2024`、`fastapi/fastapi` 与 `django/django`、`2024-01` 至 `2024-12`；页面请求 HTTP 200，显示 24 行、18 个表头（含 13 项指标）、5 张汇总卡和 3 个图表。桌面[截图](../assets/acceptance/hive-vue-live-desktop-2026-09-28.png)与 390 × 844 窄屏[截图](../assets/acceptance/hive-vue-live-narrow-2026-09-28.png)保留在文档资产中；窄屏页面无整体横向溢出，表格可局部滚动。HTTP 状态及 console 错误、runtime 异常、本地网络请求失败和外部 URL 计数均来自受控 CDP 运行记录，计数均为 0；截图仅支持核对可见选择条件与页面布局。 |
| MySQL 既有容器查询路径（计划 32/41/43） | 历史验收快照 | 当时固定查询路径与文件后端 FastAPI 的 summary、metrics、health 响应等价；当时检查未执行 init、import、migration、DML、DDL 或账户变更，容器停止、卷保留。该旧共享账户 API 查询快照不证明计划 44 的 `MYSQL_API_*` 账号已在真实数据库获授权。 |
| 计划 44 MySQL API reader 授权 | 已完成本地真实验收 | 提交 `1191f31`、`a918e3f`、`a1ecffd`；脚本专项 30 passed、MySQL 定向 46 passed、全量 pytest 282 passed。实际 reader grants、五项负向探针、10 个 API 对照请求及授权前后数据不变性见下方 Plan44 验收记录。 |
| Spark/HDFS parity | 已完成一次真实 parity | `fastapi/fastapi` run `20260920T132244454524Z`：12 个月 × 13 项指标、0 mismatch；服务已停止，卷保留。仅为固定单机样例。 |
| 全量离线复验（历史基线） | 已完成（验收基线提交 `62f53922`） | 2026-09-27 对该代码快照 pytest `246 passed`；compileall、CLI、PowerShell、Compose、前端构建及敏感扫描通过。历史计数与警告见下方复验记录。 |
| 计划 43 集成验收与最终交付 | 已完成（历史快照，HEAD `0fee0a5`） | 当时重跑 pytest、compileall、CLI、前端构建、Compose 配置和敏感扫描，并通过 `git diff --check`；另完成 CSS build 与真实浏览器验收。计划 35 最终 runId、窄屏修复数据与截图哈希见本页更新及[Hive 验证记录](hive_validation.md)。 |

### 2026-09-28 计划 44 MySQL reader 真实验收

真实验收使用本地 `desktop-linux` named-pipe Docker endpoint、唯一既有容器 `dbbec946dc0c`（`mysql:8.4.11`）、`127.0.0.1:3307` loopback 端口、既有卷 `project-health-mysql_mysql_data`；schema version 为 1。未执行 schema init、数据 import 或 migration。最终授权恰为 5 条 grants：`USAGE ON *.*` 及 `curated_runs`、`curated_metrics`、`curated_health`、`aggregate_reports` 四表的 `SELECT`；`CURRENT_ROLE=NONE`。四表 SELECT 成功；`schema_migrations SELECT`、零行 `UPDATE`、`DELETE`、`INSERT ... SELECT` 和 `CREATE TEMPORARY TABLE` 五项负向探针全部被权限拒绝。

文件后端与 MySQL reader 的 10 个固定 API 请求完全相等，metrics 对照包含 6 行；响应集合 SHA-256 为 `2fed3a409bafa7efb8722e38a2a2f851e72352d64cd0f656cfa597b10cd1acd6`。Hive 报告不属于 MySQL 副本，未混入对照。授权前后各表计数、数据哈希与结构哈希均未变化：

| 表 | 行数 | 数据 SHA-256 | 结构 SHA-256 |
|---|---:|---|---|
| `curated_runs` | 15 | `6e73e44facd2c7d3a9a278108f0f327d49636b0a2a764f69b7d4310f00225aec` | `6d12518262292179dee4d56a2825c422a7e9e62a038a75812479875af5e8dc7e` |
| `curated_metrics` | 230 | `8a0051ff084116f30c3332d972b3a982a81ece507a734fc856381417bc56091a` | `5e0af38bcb1c790091c9b9fddc3035c8a5ef9a39d676036224ca3938e1339f0a` |
| `curated_health` | 29 | `19dc1b0cb1a1fbe3e1e880592961f687284ffc03390f7c199f6b4d3cfd4ab7fa` | `fe05800d7f7795a0a6352d88e37c030a19b1ffef674dcf597f553d7332cea3ac` |
| `aggregate_reports` | 9 | `24334255ec3584aa5006d7de825d00410ec8a1f8b5ab74d1318ed231724ce895` | `86e9ab45d575c1fef34988a114d6eb0ee8f63d6f1c9fdbdd82d33dc7717bf355` |

### 临时进程凭据与隔离边界

提交 `a1ecffd` 让授权脚本对 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD` 优先读当前进程环境，缺项时才从根 `.env` 后备读取。无盘 provisioning PowerShell 会话还必须从安全来源提供 `MYSQL_PASSWORD` 和 `MYSQL_ROOT_PASSWORD`，以满足 `docker-compose.mysql.yml` 解析要求；完整会话共需安全注入六项 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`、`MYSQL_ROOT_PASSWORD`。未来每次启用 MySQL API 前，都要在同一受控会话提供新的临时 `MYSQL_API_PASSWORD` 并重跑授权脚本重设账号密码；本次随机 reader 密码已在进程结束时清除，不能复用。不要把随机密码打印、提交或落盘。API child 只接收 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DATABASE`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`（以及必要应用配置），不继承 `MYSQL_USER`、`MYSQL_PASSWORD` 或 `MYSQL_ROOT_PASSWORD`。

本次随机密码只存在于临时 provisioning 进程，没有显示或写入磁盘；受控 API child 未继承 writer/root，验收结束后已清除变量与临时文件。共享根 `.env` 如果仍存有 writer/root 秘密，Python dotenv 仍可能在 API 进程内加载它们；本次通过受控 child 环境实现了进程继承边界，不代表数据库会话权限隔离可以自动隔离进程秘密。验收完成后 MySQL 服务已停止、named volume 保留、`3307` 无监听。

## 计划 37–42 证据入口

- 计划 37 指标定义与 13 项契约：[`数据字典`](data_dictionary.md)。
- 计划 38 GH Archive 范围决策：[`数据源与 GH Archive 决策`](data_sources.md)。
- 计划 39 批量采集与重复运行边界：[`采集模块说明`](../../src/project_health/ingestion/README.md)。
- 计划 40 浏览器验收：普通 Python 看板、Hive v1/v2 验证报告面板和 Hive v2 月度活动面板均已通过，具体运行证据见[Hive 验证记录](hive_validation.md)。
- 计划 41 MySQL、Spark/HDFS 与 Hive 的验证入口：见上方验收矩阵及[Hive](hive_validation.md)、[Spark/HDFS](spark_hdfs_validation.md)记录。
- 计划 41 的 MySQL 结果属于旧共享账户 API 查询历史快照；计划 44 的新 reader 已通过真实本地 MySQL 与 API 对照验收。
- 计划 42 安全、运维和文档收口：见[开发手册](../DEVELOPMENT.md)、[系统架构说明](../architecture/system_overview.md)、[大数据运行说明](../../src/project_health/bigdata/README.md)及本页。

### 2026-09-27 全量离线复验细节

验收基线为提交 `62f53922`；本次文档提交是其后的 docs-only 更新。全量 pytest 在该基线上完成，`246 passed`，存在 2 条既有 deprecation warnings，耗时 16.81 秒。`compileall` 覆盖 81 个 Python 文件；18 个 CLI help 检查全部通过；当前实际存在的 7 个 `.ps1` 脚本 AST 检查为 7/7。Hive、MySQL、Spark/HDFS 三组 Compose 配置校验均使用 `config --quiet` 并以退出码 0 完成；Docker `config.json` 访问警告共 6 条，本轮没有启动 Docker Engine。

Vite 构建处理 571 个 modules 并成功完成，JavaScript chunk 为 1,181.57 kB，出现既有超过 500 kB 的提示。对 90 个 tracked source/docs 文件的敏感信息扫描为 0 命中；tracked `.env` 文件为 0。pytest 覆盖 Hive 拓扑、API 与 v2 路径。复验完成时 `git status`、`git diff` 和 `git diff --cached` 均为空，运行产生的 `__pycache__` 与 `dist` 均被忽略。

### 2026-09-28 计划 43 验收时工作树复验

计划 43 在验收时 HEAD `0fee0a5` 对当时工作树执行 `python -m pytest -q tests`，结果为 `246 passed`、2 条 deprecation warnings，耗时 20.47 秒；`compileall` 通过；核心 CLI help 检查 16/16 通过。`npm run build` 用时约 6.96 秒，571 modules 构建成功，JavaScript chunk 约 1.18 MB，沿用既有大 chunk 提示。4/4 Compose `config --quiet` 校验通过，使用隔离空 `DOCKER_CONFIG`、无环境变量插值，未启动服务。

敏感信息扫描覆盖 150 个 tracked 文本文件，没有读取 3 个 `.env*` 文件；高置信 token、private-key、JWT 命中为 0。启发式候选只出现在 `tests/test_batch_ingestion.py` 和 `tests/test_ingestion.py` 的测试内容中，未输出候选值。`git diff --check` 通过。上述结果属于计划 43 验收时的工作树复验；2026-09-27 的 `62f53922` 记录继续作为历史基线保留。

## 安全与运行边界

- Python `data/curated/` 和文件报告仍是权威来源；MySQL、Spark/HDFS、Hive 是显式启用的本地查询或校验副本，各副本结果保留 attempt、experiment、仓库和源运行身份。
- Hive v2 查询默认关闭。启用后只接受由成功、零差异、源哈希未变化报告授权的 attempt、experiment、仓库和闭区间月份；API 只访问 `http://127.0.0.1:18765`，Java 网关只执行固定查询，HiveServer2 不向宿主机发布端口。
- Hive 查询栈由使用者显式运行 `scripts/start_hive_query.ps1` / `scripts/stop_hive_query.ps1`。启动复用既有镜像、凭据、驱动、内部网络和卷，使用 `--pull never`，缺少前置状态时拒绝启动，不创建缺失卷、不格式化 HDFS；停止保留 named volumes。
- 计划 44 的 API 使用单独 reader 配置且缺失时不回退；实际授权、五项越权拒绝探针和 API 对照均已通过。授权脚本仍会更改账号/直接权限，今后重跑须获明确授权并安排单管理员维护窗口。
- 本次受控 API child 未继承 writer/root；共享根 `.env` 若保存这些秘密，Python dotenv 仍可能在进程内加载它们。数据库会话权限隔离不自动等于进程秘密隔离。
- 实验数据状态保持 `provisional`；GH Archive 对现有 13 项指标不是必需项，目前未接入。定时采集、生产多机、HA、公网部署和生产级容错不属于本轮验收门槛。
- 计划 43 历史验收没有执行真实 GitHub live 采集；该能力未由本地集成验收覆盖，不代表本地验收失败。计划 32/41/43 的 MySQL 查询记录仍是旧共享账户历史快照，计划 44 的新 reader 实际授权和 API 对照另有本页证据。
- GH Archive 未接入是既定数据源范围决策；生产多机、HA 与公网部署未交付，是本地教学/演示范围之外的能力边界，不作为本轮失败项。

## 当前运行状态

本轮服务已停止。Hive 7 个容器为 `exited`，3 个专用 named volumes 保留；MySQL 容器已停止、`project-health-mysql_mysql_data` 卷保留，端口 `3307` 无监听；端口 `18765`、`8000`、`5173`、`9233` 空闲。临时凭据与文件已清理。无关 Ollama、AstrBot、NapCat 服务未修改。单机本地查询和 parity 验收不表示服务仍在运行，也不证明 Docker Engine 后续持续可用。

## 相关记录

- [Hive 本地验证与查询链路](hive_validation.md)
- [Spark/HDFS 实际验证](spark_hdfs_validation.md)
- [系统架构说明](../architecture/system_overview.md)
- [开发手册与服务启停](../DEVELOPMENT.md)
