# 软件交付验收状态（2026-09-27）

本文汇总当前已知的浏览器、API、数据库和大数据验收边界。历史实验细节保留在[Hive 验证记录](hive_validation.md)和[Spark/HDFS 验证记录](spark_hdfs_validation.md)；本页不替代各组件的操作手册。

## 当前验收矩阵

| 范围 | 状态 | 证据与边界 |
|---|---|---|
| 普通 Python 看板 | 已完成真实浏览器交互验收 | 覆盖加载、筛选、空数据、失败重试、快速切换和窄屏；相关修复提交 `b598ab0`、`034b17b`。 |
| Hive Java 查询网关与 FastAPI v2 | 已完成真实查询验收 | Java 网关在容器内通过 `javac` 编译；查询路径通过 `127.0.0.1:18765` 和 FastAPI v2；`fastapi/fastapi`、`django/django` 各 12 个月 × 13 项指标与 curated 数据对照为 0 mismatch。无效选择安全返回 400，服务停止后安全返回 503。 |
| Hive Vue 活动面板成功态页面 | 尚未完成真实视觉验收 | Edge/Chrome 在真实服务窗口中的 CDP 会话退出，CUA 为 `browsers=[]`，`nodeRepl.fetch` 失败。属于当前浏览器调试环境限制；API、网关和构建成功均不能替代页面证据。 |
| MySQL 既有容器查询路径 | 已完成只读等价性验收 | 固定只读 SQL 与文件后端 FastAPI 的 summary、metrics、health 响应等价；未执行 init、import、migration、DML、DDL 或账户变更。容器已停止，卷保留。数据库级只读角色未配置，长期边界仍是应用层只读。 |
| Spark/HDFS parity | 已完成一次真实 parity | `fastapi/fastapi` run `20260920T132244454524Z`：12 个月 × 13 项指标、0 mismatch；服务已停止，卷保留。仅为固定单机样例。 |
| 最终 HEAD 全量离线复验 | 等待本轮最终复跑 | 计划 48 先前的一次离线快照为 pytest `246 passed / 2 warnings`、compileall 77、CLI help 18/18、PowerShell AST 7/7、Compose 4/4、Vite build 571 modules（有既有 >500 kB chunk warning）、敏感扫描 0。该快照发生在后续网络提交之前，不能据此称 HEAD `75576eb` 已通过最终全量复验。 |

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
