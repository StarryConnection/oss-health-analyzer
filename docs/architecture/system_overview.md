# 系统架构说明

## 当前数据流

```text
GitHub REST API
      │
      ▼
data/raw/                 原始 JSONL 与采集 manifest
      │ Python normalizer
      ▼
data/processed/           标准化 JSONL 与窗口 manifest
      │ Python metrics（默认权威）
      ▼
data/curated/             summary.json + metrics.jsonl
      │ Python health scorer
      ▼
health.json / health-calibrated.json
      │
      ├── FastAPI 只读查询 API
      └── Vue + ECharts 本地看板

frontend/dist + FastAPI 应用工厂
      │ python -m project_health app（仅 127.0.0.1:8765）
      ▼
单端口 Vue 页面 + 查询 API + 受保护控制 API

ProjectHealthStudio.exe
      │ pywebview 或 --browser（仅 127.0.0.1:8766）
      ▼
同一应用服务；用户数据根默认 %LOCALAPPDATA%/ProjectHealth
打包模型配置从 EXE 资源读取，和可写 data/ 分离

data/curated + 脱敏 data/reports
      │ 显式导入（可选）
      ▼
MySQL 查询副本 ──────── FastAPI（API_DATA_BACKEND=mysql）

Hive v2 monthly_metrics
      │ 固定只读 SQL（可选，本机 Hive 查询栈显式启动）
      ▼
Java 查询网关（127.0.0.1:18765） → FastAPI → Vue Hive 活动面板
```

源码 `python -m project_health app` 以当前工作目录为项目根，从该目录加载 `.env`，并将运行数据写入其 `data/`；它没有 `--project-root` 或 `PROJECT_HEALTH_HOME` 覆盖项。桌面 EXE 的数据根优先级为 `--project-root`、`PROJECT_HEALTH_HOME`、`%LOCALAPPDATA%/ProjectHealth`。冻结程序从打包资源读取前端和 `config/health_models.json`，输出仍写入选定数据根的 `data/`，不会把可写用户数据放进 PyInstaller 解包目录。源码模式沿用仓库配置。桌面 WebView2 缺失时可显式用 `--browser`；浏览器模式的原生提示需保持打开，确认后才会收尾服务。

MySQL 分支是可选查询副本；本地 JSON/JSONL 文件仍为权威源。schema 初始化和导入使用 writer `MYSQL_USER`/`MYSQL_PASSWORD`；API 会话只使用 `MYSQL_API_USER`/`MYSQL_API_PASSWORD`，reader 凭据缺失时不回退到 writer。计划 44 已通过本地真实 MySQL 授权和 10 个固定 API 请求对照：最终 grants 仅含 `USAGE` 与四张 API 表的 `SELECT`，五项越权探针均被拒绝，数据/结构哈希前后不变。授权脚本只对已健康运行且 loopback-only 的本地服务收敛权限；不启动/停止服务、不初始化/导入/migrate、不授权 `schema_migrations` 或整库。既有 named volume 不会因 Compose 环境变量自动取得 reader 授权。脚本会创建/修改账号、重设密码、撤销其直接权限并重新授权，因此真实执行需明确授权与单管理员维护窗口；远程 endpoint、`log_raw`、mandatory roles 或角色污染均 fail closed。授权脚本自身对 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD` 四项优先读进程环境，缺失时回退到根 `.env`；无盘 provisioning shell 仍须从安全来源提供这四项及 `MYSQL_PASSWORD`、`MYSQL_ROOT_PASSWORD` 共六项供 Compose 解析。未来每次启用 API 前都要提供新的临时 reader 密码并重跑脚本重设账号密码；不要复用已清除的验收密码。默认 `API_DATA_BACKEND=files` 保持原行为；计划 32/41/43 的 MySQL 结果仍是旧共享账户查询历史快照。

可选 Hive SQL 分支以成功实验报告作为唯一运行清单，从对应 `processed` 和 `curated` 目录生成不含 `raw` 的暂存副本，再写入 Hadoop 3.4.1 HDFS 和 Hive 4.2.1 外部表。v1 保留固定年度 cohort 和 `attempt_id + experiment_year` 分区；v2 使用独立的 `project_health_v2` 数据库、`/project-health/hive-v2` 路径和 `attempt_id + experiment_id` 分区，支持多报告、动态仓库集合和部分月份窗口。两版本使用 Postgres Metastore、内部网络和 Hive 专属命名卷，与 Spark/HDFS、MySQL 隔离。Hive 校验报告继续由本地 JSON 只读呈现；另外，只有成功且 13 项校验无差异的 v2 报告可授权一条可选固定月度查询。FastAPI 将查询参数绑定到报告中的 attempt、experiment、仓库和 source run，再调用仅发布在 loopback 的 Java 网关；网关只允许固定 `monthly_metrics` SELECT，不接受任意 SQL。查询功能默认关闭，服务需要用户显式启动/停止；HiveServer2 仍不发布宿主机端口。该路径只返回月度活动指标，不触发写入或健康度重算，也不替代 Python 指标结果。实际校验范围见[Hive 验证记录](../experiments/hive_validation.md)。

可选的大数据分支读取标准化数据，在 Docker Standalone Spark + 单节点 HDFS 上校验全部 13 项月度指标。单运行物化通过与 Python curated 结果一致性检查后，写到隔离的 `data/spark-curated/`；健康度依旧由 Python 评分器计算。API 默认读取 `data/curated/`，仅显式设置 `CURATED_DATA_ROOT` 才读取 Spark 输出。

## 模块职责

| 模块 | 职责 | 当前边界 |
|---|---|---|
| `application` | 规范化仓库输入，组合现有批量采集与 raw-to-health 流水线，并提供持久任务状态与单执行器 | 公开状态不含 Token、原始响应和绝对路径；不负责 HTTP 或桌面窗口 |
| 统一 CLI | 通过 `python -m project_health` 提供诊断、分析、纯本地入队、任务查看/取消/重试、显式队首执行和单端口应用启动 | dry-run、入队、查看与重试不加载凭据或访问网络；`app` 只绑定 loopback；旧模块 CLI 保持兼容 |
| `ingestion` | GitHub REST API 采集 Commit、Issue、Pull Request、Contributor、Release，保存原始 JSONL 和 manifest | 当前指标不需要 GH Archive；数据源范围见[决策记录](../experiments/data_sources.md) |
| `processing` | 校验成功采集运行，标准化时间与字段，在单次运行内去重并记录异常 | 使用本地 Python，不依赖集群 |
| `analytics` | 月度指标、健康度、场景评估、实验/标注评估和论文材料导出 | baseline-v1 为默认，calibrated-v1 为候选 |
| `pipeline` | 按批次 manifest 串行处理仓库并隔离单仓库阶段失败 | 本地文件流水线 |
| `api` | 默认安全读取 curated 运行、实验/标注/Hive 报告，并可选代理固定 Hive v2 月度查询；应用工厂可显式加入任务控制 router 和 Vue 构建 | 模块级 app 只读；单端口入口要求进程内随机令牌和精确 loopback Host/Origin |
| `frontend` | 通过 API 展示运行、月份指标、模型比较、实验/标注摘要、Hive 验证状态和 Hive 活动数据 | 开发态使用 Vue/Vite；应用态由 FastAPI 提供构建；不直连数据库 |
| `bigdata` | Spark 指标一致性验证、批次验证和可选独立物化 | 单机验证，不是生产集群 |
| `storage` | 以 writer 显式导入 API 可见数据；API 以独立 reader 提供 MySQL 查询 | 可选 Connector；reader 数据库权限需由显式授权脚本收敛；不写 raw/processed |
| Hive 外部表 | 从成功实验报告建立标准化活动与月度指标 SQL 表；v1 固定年度、v2 动态 experiment_id | 单独本地教学拓扑；v2 月度表可经本机固定只读网关查询；不作为权威源 |

## 数据契约

- `raw`：每资源一个 JSONL，保留 GitHub 原始对象，manifest 描述窗口和采集状态。
- `processed`：每条记录包含统一标识、资源、仓库、运行 ID、UTC 事件时间、采集时间及完整 `raw` 对象。
- `curated`：`summary.json` 保存期间与 contributor 快照汇总；`metrics.jsonl` 每行一个月份，包含 13 项活跃度指标。
- 健康度结果：`health.json` 为默认 baseline-v1；`health-calibrated.json` 保存候选 calibrated-v1。两者均由 Python 评分器生成。
- `spark-curated`：通过 Python reference 校验后生成的可选副本，和默认 curated 路径隔离。
- `MySQL`：保存导入时校验通过的运行摘要、月度指标、health 文件与报告公开投影；不保存标注明细、理由或标注者标识，不替代文件权威源。
- `Hive`：外部表读取报告指定运行的五类标准化投影、运行摘要和月度指标；嵌套 `raw` 被排除。v1 按 attempt/year 分区，v2 按 attempt/experiment_id 分区并支持 UTC 日期窗口；两者均不写回 curated，不存人工标注或健康度结果。
- `Hive 验证报告`：v1/v2 的聚合 JSON 由只读 API 按白名单公开 attempt、实验窗口、计数与一致性摘要；不公开本地路径、完整 HDFS URI、凭据、源哈希明细或原始 mismatch 对象。
- 批次、实验、标注和论文报告均为 JSON/CSV/Markdown 聚合材料，不替代 raw 或 processed 数据。
- `runtime/jobs`：每个应用任务一个 schema v1 JSON，保存规范化 `AnalysisPlan`、状态、阶段、重试来源、公开 `AnalysisResult` 或脱敏顶层错误；通过同目录 partial 文件原子替换。该目录被 Git 忽略，不是分析数据源。

## 指标与时间边界

- Commit、Issue/PR 创建和 Release 按各自事件时间归月。
- Issue/PR 的关闭与 PR 合并动作只有落在采集窗口 UTC 左闭右开区间内才计入；窗口外动作保留在原始和标准化记录中。
- Issue 关闭时长与 PR 合并时长只统计非负样本，按月份输出中位数和样本数。
- 活跃贡献者是月度事件作者登录名去重结果；Contributor 资源是采集时快照，不摊入每月。
- 当前没有实现 Star/Fork、Issue 关闭率、Issue 积压、首次响应时间或 contributor churn 等指标。

详细统计口径见 [实验数据字典](../experiments/data_dictionary.md)。

## 运行与安全边界

- GitHub Token 只从环境变量读取；查询 API 与前端不读取 Token。控制 API 只判断应用进程是否已配置，不接收或返回 Token。
- 应用编排预检不读取 Token、不访问 GitHub 且不创建输出；正式在线分析继续只从进程环境读取 `GITHUB_TOKEN`。本地批次分析按安全 batch ID 限制在 raw 根目录内。
- CLI 的任务创建、列表、详情、取消和重试均为本地状态操作，只有显式 `jobs run-next` 才可能加载 `.env` 并访问 GitHub。应用控制模式的预检、列表、详情和 `/health` 同样无执行副作用；认证后的创建或重试 POST 是明确联网操作，会在凭据和输入校验通过后惰性启动串行 runner。系统文件锁保证共享任一分析输出根时只有一个任务执行器；遗留 `running` 状态在执行器下次启动时收敛为 `interrupted`，不会自动重试。
- 普通 `project_health.api.main:app` 不注册控制路由，环境变量不能开启。显式控制运行时要求至少 32 字符的随机会话令牌、精确 loopback Host/Origin 白名单、POST Origin 和严格无路径请求 schema；不启用宽泛 CORS，422 响应不回显输入。
- `python -m project_health app` 固定绑定 `127.0.0.1`，单 worker 提供 `frontend/dist`、SPA 页面回退和 API。会话令牌只注入 `Cache-Control: no-store` 的内存 HTML，不写构建文件、URL、localStorage、任务文件或日志；静态路径不能逃出构建目录，API 404/405 语义不被 SPA 回退吞掉。
- 排队任务可立即取消；运行中取消在采集前、采集完成后或进入本地流水线前的安全边界生效。正在进行的单个 HTTP 请求和本地流水线阶段不被强制终止，继续受既有超时和错误隔离控制。
- GitHub REST 分页只跟随配置 API 同源的 `Link: rel=next` 和重定向；非同源目标会被拒绝，避免 Authorization 头被带出当前 API 主机；采集错误字段和 CLI 错误输出会脱敏 Token、URL 和本机路径。
- API 对数据根目录和文件名做校验，文件缺失或损坏以 HTTP 状态返回；读取不触发隐式重算。
- 输出模块拒绝覆盖已存在的运行/报告，实验数据路径由 `.gitignore` 排除。
- MySQL 映射端口和 Hive 查询网关只绑定 `127.0.0.1`；HiveServer2、Metastore、HDFS、Spark/HDFS 服务不发布宿主机端口，Hive 和 Spark/HDFS 使用各自的内部网络/专用卷。在线查询开关默认关闭。
- MySQL API 会话仅采用 `MYSQL_API_*` reader 凭据且不回退；reader 授权脚本会修改账号与直接权限，必须由获授权管理员在单管理员窗口显式运行。本次验收通过受控进程让 API child 只接收 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DATABASE`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`，不继承 writer/root；共享根 `.env` 仍可能被 Python dotenv 加载，数据库会话权限隔离不自动等于进程秘密隔离。每次再次启用 API 前需生成新的临时 reader 密码并重跑授权脚本，已清除的验收密码不可复用。
- HDFS/Spark 验证、样本和限制见 [Spark/HDFS 验证记录](../experiments/spark_hdfs_validation.md)；不应将单机结果表述为多机或生产部署。
- Hive 需要显式运行独立编排脚本，Docker 数据盘和空间预检未通过时不得拉镜像或创建卷；当前固定样例已通过单机 SQL/一致性验收。停止服务保留其专用 named volumes，严禁 `down -v`、prune 或格式化既有卷。单用户演示拓扑的 `hive.server2.enable.doAs=false` 不是生产安全配置。
- Hive 查询开关默认关闭；API 只向 `127.0.0.1:18765` 发固定参数请求，网关不接受原始 SQL。启动与停止由使用者显式操作，API 不具备 Docker 控制职责。
- 当前验收状态：计划 40 的普通 Python 看板真实浏览器交互已通过；Hive v2 Java 网关、FastAPI 代理、真实月度查询及 Vue 成功态页面也已通过。计划 32/41/43 的 MySQL 记录是旧共享账户 API 查询历史快照。计划 44 通过实际 grants 检查、五项负向权限探针和 10 项 API 等价对照，代码提交 `1191f31`、`a918e3f`、`a1ecffd`，完整证据见[最终交付验收状态](../experiments/delivery_acceptance_2026-09-27.md)。
