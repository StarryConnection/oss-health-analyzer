# 项目进度

# 2026-09-27：计划 33 实跑验收完成

- 已核对 2024、2025 两份实验报告各含 5 个合格仓库；10 个 processed 运行均成功且匹配年度窗口，10 个 curated 运行均含 12 个月数据。
- 已新增 Hive 暂存与校验模块/CLI、独立 Compose、HDFS/Hive 配置、七张外部 JSON SerDe 表、只读示例 SQL 和 PowerShell 编排脚本。
- 暂存范围固定为两份年度报告指定的 10 个运行。标准化表仅输出白名单字段并排除嵌套 `raw`；summary 和 120 个月指标通过单独暂存表导入。报告记录输入哈希和逐月 13 字段比较，不保存本地绝对路径或凭据。
- 已修复编排脚本失败路径：即使 Compose 部分启动失败也进入 stop 清理；停止异常会显式报告，不删除命名卷。PowerShell 语法解析通过，CLI help 可运行；Hive 专项测试现为 13 项通过。
- 全量回归 `python -m pytest -q tests` 最终为 176 passed、2 条第三方弃用警告；`compileall`、Hive CLI help、Compose 配置解析、PowerShell 语法、无宿主机端口/无卷复用检查、Windows 临时路径只读挂载检查通过。
- 使用两份权威真实年度报告进行离线暂存验证：10 个运行、120 行月度指标、80 个输入文件哈希；所有 staged JSONL 均未包含 `raw`。临时暂存位于系统临时目录并已删除。
- 默认沙箱拒绝访问 Docker named pipe；经只读授权检查确认 Linux Engine 29.6.1 可响应。用户提供的 Docker Desktop 截图确认活动数据镜像路径为 `D:\Docker\wsl\DockerDesktopWSL`；当前复查 D 盘剩余 168.74 GiB，满足计划的 12 GiB 门槛。
- Hive Compose 网络不发布宿主机端口，服务只在内部网络通信；查询配置为 Hadoop local MapReduce，避免引入 YARN/Tez。
- 计划 33 的首次 HDFS 查询失败后，执行了两次不上传数据的 HiveServer2 配置探测；容器均在 finally 流程停止，独立 named volumes 保留。
- 首次探测未使用项目 Beeline 调用所需的 dumb-terminal 参数，不能作为 Hive SQL 结果；第二次探测确认即使设置 `HADOOP_CONF_DIR=/opt/hive/conf`，会话 `fs.defaultFS` 仍为 `file:///`。
- 依据 Hive 4.2.1 官方 Docker 入口脚本修正配置挂载方式：镜像先从模板生成 `/opt/hive/conf`，然后才链接 `HIVE_CUSTOM_CONF_DIR`。当前 Compose 将配置目录只读挂载到 `/hive_custom_conf`，运行时确认 `core-site.xml` 的 `fs.defaultFS` 为 `hdfs://namenode:8020`。
- DDL 逐条诊断定位到 HiveServer2 默认 doAs 尝试让 `hive` 代理 `hive`，被 Hadoop 拒绝。已在单用户内部网络拓扑设置 `hive.server2.enable.doAs=false`，未授予通配 proxyuser 权限；新增配置回归测试。
- 真实成功 attempt 为 `20260926T155524877Z-0d5c7915`。报告状态 `success`，覆盖 5 个仓库、10 个年度运行、10 行 summary、120 行月度指标；5 类处理资源和全部 13 项指标均与源文件一致，count/summary/monthly/grouped/source-hash mismatch 均为 0，80 个源文件哈希未变化。
- 本次实跑报告位于被忽略的 `data/reports/hive/20260926T155524877Z-0d5c7915.json`。六个 Hive Compose 容器已停止，Hive 专属三个 named volumes 保留；此前失败 attempts 未删除。初期诊断和失败尝试均未修改本地 raw/processed/curated 源数据。
- Docker Desktop 截图确认数据盘路径 `D:\Docker\wsl\DockerDesktopWSL`；执行前 Docker Linux Engine 29.6.1 可用、D 盘剩余 168.74 GiB。最终全量回归为 176 passed；敏感信息、忽略规则、差异格式和提交范围复核后，已创建计划 33 的唯一功能提交。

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
