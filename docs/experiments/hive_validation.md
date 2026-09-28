# Hive 本地验证记录

## 范围

计划 33 构建一套与既有 Spark/HDFS、MySQL 完全隔离的 Hive SQL 教学拓扑，预期读取两份权威年度报告指定的 10 个运行（2024、2025 各 5 个仓库）。五类标准化 JSONL 以白名单字段投影且不含嵌套 `raw`；另导入 10 条 summary 和 120 条月度指标。Hive 输出仅用于 SQL 查询和数据一致性验证，不取代 Python `data/curated/`。

## 拓扑与安全边界

- 固定镜像：Hive 4.2.1、Hadoop 3.4.1、PostgreSQL 17.11-bookworm；独立 NameNode、DataNode、Metastore、HiveServer2 和 HDFS client。
- Hive 查询使用 Hadoop local MapReduce，不部署 YARN；服务网络为 internal，不发布宿主机端口。
- NameNode RPC 就绪后等待 DataNode 健康，再由专用 client 在这个单机演示集群中显式退出 HDFS safe mode，验证 OFF 后才上传；不用于生产集群。
- 专用 named volumes 持久化 HDFS 和 Metastore 数据；失败或完成后停止容器，不删除卷。
- 本地 Metastore 密码仅在被忽略的 `docker/hive/.env`；根 `.env` 不读取或修改。
- PowerShell 入口会校验实验报告、源身份和时间窗口，再暂存源文件并检查 Docker Desktop 数据位置、Docker Engine 及 D 盘空间；预检不通过时不拉镜像、不创建服务。

## 复现命令

```powershell
.\scripts\run_hive_warehouse.ps1
```

也可显式给出未使用过的 attempt 标识：

```powershell
.\scripts\run_hive_warehouse.ps1 -AttemptId study33-demo-01
```

如果 Docker Desktop 设置界面已确认磁盘镜像目录位于 D:，但本机设置/WSL 注册信息无法被脚本自动读取，可显式传入该目录：

```powershell
$dockerDiskImageLocation = Read-Host '输入本机已确认且位于 D 盘的 Docker Desktop 数据目录'
.\scripts\run_hive_warehouse.ps1 -DockerDiskImageLocation $dockerDiskImageLocation
```

显式目录仍须位于 D: 且实际存在；脚本仍会检查 Docker Engine 和至少 12 GB 可用空间。

该脚本读取 `data/reports/experiments/health-v1-2024.json`、`health-v1-2025-final.json` 及对应 processed/curated 运行，只读挂载系统临时暂存副本至 HDFS client。新的 HDFS attempt 目录和 ignored JSON 报告均不会覆盖旧结果。不得使用 `docker compose down -v`、prune 或格式化非空 HDFS 卷。

## 验收口径

目标为：7 张外部 JSON SerDe 表；每年 5 条运行摘要、60 条月度指标；全部 120 条记录比较 13 个指标及时间边界；按 repository/year 比较五类 processed 行数；比较 summary totals 和 contributor snapshot；源文件 SHA-256 前后完全一致。每次报告只保存逻辑标识、镜像版本、记录数和比较摘要，不含绝对路径或凭据。

## 实际运行状态

本次成功运行使用 attempt `20260926T155524877Z-0d5c7915`，版本为 Hive 4.2.1、Hadoop 3.4.1、PostgreSQL 17.11-bookworm。报告位于被 Git 忽略的 `data/reports/hive/20260926T155524877Z-0d5c7915.json`，状态为 `success`、`provisional=true`。

验证覆盖 5 个仓库、2024/2025 两个年度的 10 个运行；Hive 查询得到 10 行运行摘要和 120 行月度指标。五类标准化资源按年记录数为：Commit 4867/3310、Issue 1683/1090、Pull Request 5248/4674、Contributor 2063/2062、Release 37/61（依次为 2024/2025）。全部 13 项月度指标、summary totals、Contributor snapshot、资源记录计数和分组汇总均与本地源数据一致；所有 mismatch 计数为 0，80 个源文件的 SHA-256 前后不变。处理层暂存投影不含嵌套 `raw`。

实跑期间依据 Hive 镜像的配置加载顺序，将只读配置挂载到 `HIVE_CUSTOM_CONF_DIR`；单用户隔离拓扑设置 `hive.server2.enable.doAs=false`，不授予 Hadoop 通配 proxyuser 权限。此配置只适用于本地教学/验证环境。六个 Compose 容器当前已停止，三个 Hive 专属 named volumes 保留；诊断中产生的早期失败 attempt 也未删除。

计划 33 的实际 Hive SQL 与数据一致性验收已通过。结果仅证明当前指定样例在单机教学拓扑上的读取和一致性，不代表多机扩展、生产容错、安全、高可用或性能验证。

## 计划 34：动态实验报告与 Hive v2

计划 34 在 v1 之外新增版本隔离的 v2 装载路径，不迁移或覆盖上述已验证 v1 数据、分区、报告和 named volumes。Hive v2 使用数据库 `project_health_v2`、HDFS 路径 `/project-health/hive-v2` 和 `attempt_id + experiment_id` 分区，仍包含五类标准化资源、运行摘要与月度指标七张外部表。

入口为 `scripts/run_hive_warehouse.ps1`：不传 `-ExperimentReports` 时默认使用计划 33 的两份成功年度报告；显式传入时，可传一份或多份 `data/reports/experiments/` 下的成功报告。所有仓库必须合格，报告内窗口须与 processed manifest 一致，同一 attempt 不允许重复源运行。五类 JSONL 仍只做白名单投影，嵌套 `raw` 不暂存。v2 结果写到被忽略的 `data/reports/hive-v2/<attempt-id>.json`。

窗口为 UTC 日粒度左闭右开 `[since 00:00, (until + 1 天) 00:00)`。月度指标仍对应自然月；只要月份与窗口相交就保留。首尾部分月只表示窗口内观察数据，不按月份天数外推，`partial_window_periods` 会记录受影响月份。每个运行仍需至少 6 个连续月份，summary 的期间起止必须与首末指标月份一致。

离线 fixture 已验证动态仓库、多报告、跨年窗口、首尾部分月份标记、窗口不相交拒绝、summary/metrics 一致性和至少 6 个月门槛；PowerShell AST、Compose 配置及全量 Python 测试通过。

v2 实际运行使用 attempt `20260926T164936628Z-d985cc68`，仍以两份既有 2024/2025 成功年度报告为输入。10 个运行全部通过，Hive 查询得到 10 行 summary 和 120 行月度指标；13 项月度字段、资源计数、summary totals（含由月度最大活跃贡献者数复核的 snapshot/peak 契约）及分组结果均无差异，80 个输入文件 SHA-256 未变化。报告 `data/reports/hive-v2/20260926T164936628Z-d985cc68.json` 状态为 success、`provisional=true`，且被 Git 忽略。运行结束后六个 Compose 容器已停止，Plan 33 三个 named volumes 保留。

本次真实 Docker 数据仍是完整年度窗口；自定义跨年和部分月份仅由离线 fixture 验证，不能声称已对非全年窗口进行 Hive Docker 实跑。v2 成功也只代表该本地单机教学拓扑，不证明生产或多机部署。

## 计划 36：Hive v2 固定只读查询与 Vue 活动面板

查询路径为 Vue → FastAPI `/api/v1/hive/monthly-metrics` → loopback Java 网关 → HiveServer2 → `project_health_v2.monthly_metrics`。API 默认 `HIVE_QUERY_ENABLED=false`；启用后仍要求本地 v2 报告为 success、`mismatch_count=0` 且 `source_hashes_unchanged=true`，并把 attempt、experiment、repo/source_run 和闭区间月份限制在报告授权范围内。网关仅接受五个固定查询参数，执行带占位符的 SELECT，并只返回身份/月份字段及 13 项活动指标。网关宿主机端口绑定 `127.0.0.1:18765`，HiveServer2 无宿主机端口；该面板不显示或计算健康度。

启停命令：

```powershell
.\scripts\start_hive_query.ps1
.\scripts\stop_hive_query.ps1
```

启动脚本先要求既有 Hive 镜像、PostgreSQL 凭据、JDBC 驱动、三个已存在的 Hive named volumes、internal network、D 盘数据位置及 12 GB 空间；使用只读临时容器检查 NameNode 元数据，并由 Compose 覆盖再次阻止格式化。启动使用 `--pull never`，失败时尝试对该 Compose 项目执行 `stop`；停止脚本对现有 Hive 服务执行 `stop`，不移除卷。为保持 HiveServer2 使用计划 33/34 的原配置，脚本在被忽略的 `docker/hive/query-gateway/tmp/config/` 下准备静态配置只读副本，不覆盖与源文件哈希不一致的现有副本。

### 首次沙箱检查（2026-09-27 历史快照）

首次代码检查时，FastAPI 代理、网关固定 SQL 静态测试、启停脚本 PowerShell 语法检查及 Vue 构建均通过；使用真实 v2 聚合报告的本地 FastAPI 冒烟确认报告详情为 HTTP 200、10 个运行、120 行和 13 字段，查询开关关闭时月度查询返回 503。该次冒烟不连接 HiveServer2，不能证明在线查询结果正确。

该次工作沙箱访问 Docker Engine named pipe 时返回 access denied，桌面自动化也没有可操作窗口，因此当时尚未启动 Hive 服务或执行实际 Hive 查询；浏览器视觉验收同样未执行。未拉镜像、未修改任何计划 33/34 named volumes、实验报告、curated 文件或 `.env`。**这是后续真实查询之前的历史状态**，当前验收状态以下方补记为准。

### Hive 验证报告面板真实浏览器验收（2026-09-28）

计划 35 的 `HiveWarehousePanel` 使用受控 headless Chrome CDP、任务专用 FastAPI 和 Vite 完成真实页面验收，最终成功 runId 为 `6bdce54e-66d4-49f8-9a35-0f0d17a5081c`。本轮 CSS build 与浏览器验收均通过。该面板只读取既有聚合 JSON，不连接 HiveServer2，也没有请求 `/api/v1/hive/monthly-metrics`。

- 页面默认项与列表 API 的最新成功报告一致。真实 v1 `20260926T155524877Z-0d5c7915` 和 v2 `20260926T164936628Z-d985cc68` 详情请求均为 HTTP 200，v1/v2 选择和快速切换通过。
- 两版报告均核对为 5 个仓库、10 个运行、120 行月度指标、13 个一致性字段、0 差异和源文件校验一致。v2 页面另显示 2 个实验、10 条仓库运行明细和 80 个源文件；v1 页面显示报告中的 2024/2025 年度表，并如实标注未记录源文件数量。
- 通过 CDP Fetch 注入空列表 HTTP 200 与列表 HTTP 503，页面分别显示空状态和失败状态；解除拦截后使用“重新读取”均恢复到成功 v2 报告。Chrome 为主动注入的 503 产生 1 条预期网络日志；JavaScript console 错误、运行时异常、非预期日志、真实请求失败、外部请求和 allowlist 外请求均为 0。
- 桌面视口为 1440 × 1100。窄屏初始基线右侧越界 `40.796875px`；应用窄屏 CSS 修复后，selector 与打开菜单的水平越界均为 `0px`，页面整体横向溢出为 `0px`。两张宽表均保留局部横向滚动，并实际观察到 `scrollLeft` 改变；该修复随后独立提交为 `0fee0a5`。
- 验收后任务专用 API、Vite 和 Chrome 进程均已停止；端口 `18001`、`15173`、`19234` 空闲，临时 Chrome profile 和 Vite config 已清理。没有启动 Docker/Hive，也没有修改本地报告或其他输入数据。

下面两张截图只证明可见报告身份、汇总卡、表格和响应式布局。HTTP 状态、错误恢复、控制台/网络计数和进程清理来自同一 runId 的 CDP/编排记录，不能从像素截图单独推出。

![Hive 验证报告面板桌面成功态，1440 × 1100](../assets/acceptance/hive-report-live-desktop-2026-09-28.png)

![Hive 验证报告面板窄屏成功态，390 × 844](../assets/acceptance/hive-report-live-narrow-2026-09-28.png)

截图 SHA-256：桌面 `EB23758244DF4EF95A85E1C65B0DE73426B50801DB4A20834476689F3B6B12A4`；窄屏 `84D8F9702D4AFEFED145E1A0C7FE812DB89A7168B04A3EE2A215F5AB4ED20694`。

### 后续真实查询与运行收尾（2026-09-27）

- Hive Java 查询网关已在容器内通过 `javac` 编译。真实 Hive 查询、宿主机 loopback `127.0.0.1:18765` 和 FastAPI v2 代理均已联通验收。
- 对 `fastapi/fastapi` 与 `django/django` 的授权分区，各取得 12 个月 × 13 项月度指标；与 Python `data/curated/` 对照均为 0 mismatch。
- API 对无效选择的接口契约/运行验证安全返回 HTTP 400；真实停止 gateway 后，对同一 FastAPI 请求取得 HTTP 503，耗时 2.242 秒且 detail 仅为 `Hive query service is unavailable`。查询只允许成功、零差异且源哈希未变化的 v2 报告所授权的 attempt、实验、仓库和闭区间月份，网关不接受任意 SQL。
- 普通 Python 主看板的真实浏览器验收已覆盖加载、筛选、空数据、失败重试、快速切换和窄屏。Hive Vue 成功态页面随后单独完成真实服务验收，未以普通看板、API 或构建结果替代。
- Hive Vue 验收使用隔离的 Chrome 153 headless CDP，在真实 Hive、FastAPI 和 Vite 同时运行时选择 v2 attempt `20260926T164936628Z-d985cc68`、实验 `health-v1-2024`、主仓库 `fastapi/fastapi`、对照仓库 `django/django` 及 `2024-01` 至 `2024-12`。页面查询返回 HTTP 200，展示 24 行、18 个表头（其中 13 项活动指标）、5 张汇总卡和 3 个图表；控制台错误、运行时异常、本地请求失败和外部 URL 均为 0。
- 桌面截图确认选择器、结果身份、指标卡、三组图表和明细表正常；390 × 844 窄屏截图确认页面整体横向溢出为 0，宽表保留局部横向滚动。早期失败来自验收编排中的 Chrome 参数拆分、跨命令进程生命周期和 CDP 返回值解析错误，不是 Vue 页面崩溃；修正后同一受控进程生命周期内完成验收。
- 收尾时相关服务均已停止；Hive 7 个容器状态为 `exited`，3 个专用 named volumes 保留。端口 `18765`、`8000`、`5173`、`9233` 均空闲；无关 Ollama、AstrBot、NapCat 服务未修改。

#### Hive Vue 页面截图

这两张受控运行截图用于核对可见的报告/实验/仓库/月范围选择条件、24 行结果、5 张汇总卡、3 个图表以及桌面和窄屏布局。HTTP 200、console/runtime/本地请求/外部 URL 错误计数为 0 等运行时结论来自上方受控 CDP 运行记录；像素截图本身不能独立证明这些状态或计数。

![Hive Vue 成功态桌面页面，1440 × 1100](../assets/acceptance/hive-vue-live-desktop-2026-09-28.png)

![Hive Vue 成功态窄屏页面，390 × 844](../assets/acceptance/hive-vue-live-narrow-2026-09-28.png)

启停方式仍是显式调用 `scripts/start_hive_query.ps1` 和 `scripts/stop_hive_query.ps1`。查询默认关闭；启动只复用已存在的镜像、凭据、驱动、网络和 named volumes，使用 `--pull never`，检查失败时不创建卷或格式化 HDFS；停止只执行 Compose `stop` 并保留卷。上述通过项只证明当前固定只读路径在本地教学拓扑上的行为，不代表多机、HA、公网或生产部署。完整交付状态及全量离线复验边界见[最终交付验收记录](delivery_acceptance_2026-09-27.md)。
