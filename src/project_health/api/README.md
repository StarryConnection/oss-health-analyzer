# FastAPI 本地查询接口

计划62新增安全的来源覆盖读取和资料库摘要；接口、版本化source-v1契约、旧成果未知降级、0/null/缺行区别见[软件增强指南](../../../docs/software_enhancements.md)。覆盖只读取已验证的curated摘要和月行，不扫描raw，也不补造月份指标。

计划63新增同运行的health-explanation只读接口，返回与当前月份筛选一致的历史参数、有效权重、贡献及舍入/月差证据。原health接口和落盘文件保持既有契约；解释不会重新标定模型。

本目录提供本地查询 API。默认模块级入口 `project_health.api.main:app` 仍是只读服务：从 `data/curated` 读取已有的 `summary.json`、`metrics.jsonl`、健康度文件，并从 `data/reports` 读取聚合实验报告；也可显式切换到 MySQL 查询已导入的同一批 API 可见内容。只有 `python -m project_health app` 显式调用应用工厂并注入 `ControlRuntime` 时，才会注册受保护的任务控制接口。普通 Uvicorn 命令不会因环境变量自动进入控制模式。

## 数据根目录

独立启动模块级只读 API 时，默认读取当前工作目录下的 `data/curated`。可以在 `.env` 或系统环境变量中设置：

```env
CURATED_DATA_ROOT=data/curated
REPORTS_ROOT=data/reports
API_DATA_BACKEND=files
```

启动单端口应用时，文件 API 会按该应用选定的项目根目录解析请求路径：源码 `python -m project_health app` 使用当前工作目录，从该目录加载 `.env`，把数据写入其 `data/`，默认监听 `127.0.0.1:8765`；桌面 EXE 默认监听 `127.0.0.1:8766`，数据根优先级为 `--project-root`、`PROJECT_HEALTH_HOME`、程序内记住的工作区、`%LOCALAPPDATA%\ProjectHealth`，并从该根目录加载 `.env`。EXE 默认数据根下的任务状态位于 `data/runtime/jobs/`，原始、处理、指标和报告数据位于同一根下的 `data/`；冻结 EXE 的模型配置从打包资源读取，不会写入此数据目录。独立模块级 API 的 `CURATED_DATA_ROOT`、`REPORTS_ROOT` 仍按上面的环境配置工作。详见[Windows 桌面版说明](../../../docs/windows_desktop.md)。

单端口工作台同样沿用 `API_DATA_BACKEND`，普通本地使用建议保持默认 `files`。显式选择 `mysql` 时，新任务仍写入本地文件；只有完成 MySQL 所需授权并单独导入该数据根的 curated 数据，MySQL 资料库和看板才会看到新运行，应用不会自动导入。

`API_DATA_BACKEND` 只接受 `files` 或 `mysql`，默认 `files`。MySQL 模式通过本机环境配置连接：

```env
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3307
MYSQL_DATABASE=project_health
MYSQL_API_USER=project_health_api
MYSQL_API_PASSWORD=
```

API 只使用 `MYSQL_API_USER` 与 `MYSQL_API_PASSWORD`；缺少任一项时连接失败，不会回退到 `MYSQL_USER`/`MYSQL_PASSWORD`。schema 初始化和显式导入使用 writer 凭据 `MYSQL_USER`/`MYSQL_PASSWORD`。如将秘密持久保存在被忽略的本机根 `.env`，不要提交、打印或粘贴到命令行；需要进程隔离时使用临时进程变量，并确保共享 `.env` 不含 writer/root 秘密，避免 dotenv 将其加载进 API 进程。

只有启用 MySQL 模式时才需要安装可选依赖。启动服务、初始化 schema 并显式导入：

```powershell
python -m pip install -r requirements-mysql.txt
docker compose -f docker-compose.mysql.yml up -d
$env:PYTHONPATH = "src"
python -m project_health.storage.mysql_cli init
python -m project_health.storage.mysql_cli import `
  --curated-root data/curated `
  --reports-root data/reports
```

导入器只扫描运行层级的 curated 数据和 `experiments/*.json`、`annotations/*.json` 聚合报告。损坏对象单独计失败，导入继续；相同身份同内容记为未变更，不同内容则拒绝覆盖。导入不删除记录、不导入原始/标准化 GitHub 数据，也不保存标注理由或标注者身份。MySQL 模式下 API 路由只执行查询，并通过单独 reader 会话连接；该会话能否只读取决于显式配置的数据库 grants。数据库不可用返回不含连接信息的 503，`/health` 仍独立可用。

schema 初始化和导入命令以 `MYSQL_USER`/`MYSQL_PASSWORD` 建表、写入；API 每次只以 `MYSQL_API_USER`/`MYSQL_API_PASSWORD` 建立 reader 会话。reader 凭据缺失时不会回退到 writer，MySQL 后端请求返回安全错误。API 连接凭据已分离，但本地根 `.env` 仍由 Python 进程加载，API 进程环境可能含有 writer 和 root 秘密；因此这里只建立数据库会话权限隔离，不提供进程秘密隔离。

既有 named volume 不会因为之后修改 Compose 环境变量而自动创建或授权 reader。

**授权提示：** 下面的脚本会创建/更改 API 账号、重设密码并撤销其现有直接权限，再重新授予四张 API 表的 `SELECT`。执行前必须获得明确授权，并安排单管理员维护窗口。

```powershell
.\scripts\provision_mysql_readonly.ps1
```

该脚本仅访问当前本地 Docker endpoint 上的 Compose MySQL 服务；不会启动或停止服务，不执行 schema init、数据 import 或 migration，不授权 `schema_migrations` 或整库。脚本会 `CREATE`/`ALTER` API 账号、按 `.env` 重设密码、`REVOKE` 该账号已有直接权限和授权选项，再对 `curated_runs`、`curated_metrics`、`curated_health`、`aggregate_reports` 分别 `GRANT SELECT`，并核对最终 grants。它不是只读检查命令：真实执行前必须明确授权并安排单管理员维护窗口；并发管理员授权可能与预检竞态。遇到远程 Docker endpoint、启用的 `log_raw`、非空 mandatory roles、角色/默认角色污染、服务不健康或端口不是 loopback 时会 fail closed。脚本输出只报告状态，不输出凭据。

在确认授权结果后再把 `API_DATA_BACKEND` 切换为 `mysql`。MySQL 只绑定 `127.0.0.1:3307`；结束后用 Compose `stop` 保留 named volume，避免 `down -v`、`docker volume rm` 或 `prune`。

2026-09-26 计划 32 的 114 个 API 响应等价记录及计划 41/43 的 MySQL 记录均为旧共享账户查询配置的历史快照；它们不证明计划 44 的 reader 授权。

停止本地 MySQL 服务并保留 named volume：

```powershell
docker compose -f docker-compose.mysql.yml stop
```

不要使用 `down -v` 或 `docker volume rm` 清理既有数据库数据。

## 本地集成验证范围

2026-09-26 已使用 MySQL Server 8.4.11、Connector/Python 9.7.0 完成单机 Docker 验收：导入 15 个 curated 运行和 9 份有效聚合报告；重复导入均识别为未变更；文件后端与 MySQL 后端的 114 个 API 响应一致，包含运行列表、摘要、完整及月份筛选指标、两种健康度、实验和标注报告列表/详情。另有 2 份不符合当前报告 schema 的历史报告被逐项隔离，文件 API 同样不列出它们。

验收还确认停库后 `/health` 返回 200、数据接口返回不泄漏连接信息的 503，254 个 curated/reports 源文件 SHA-256 不变。该次 Docker 服务已停止，named volume 保留。计划 41 的当前审计没有连接或重启 MySQL；以上为既有的单机验证记录，不代表多机、高可用或生产部署。

## 计划 44：MySQL reader 真实授权与 API 对照

计划 44 的代码验收基线为提交 `a1ecffda`：代码提交 `1191f31` 分离 writer/reader 凭据，`a918e3f` 增加授权脚本，`a1ecffd` 让脚本对 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD` 按“当前进程环境优先、根 `.env` 后备”读取。脚本专项测试为 30 passed；MySQL 定向测试合计 46 passed、2 条既有弃用警告；当前全量 pytest 为 282 passed、2 条既有 Starlette/TestClient 弃用警告，41.21 秒。

真实授权验收使用本地 `desktop-linux` named-pipe Docker endpoint、唯一既有容器 `dbbec946dc0c`（`mysql:8.4.11`）、loopback `127.0.0.1:3307` 和既有卷 `project-health-mysql_mysql_data`；schema version 为 1。未执行 init、import 或 migration。reader 最终 grants 正好 5 条：`USAGE ON *.*` 加 `curated_runs`、`curated_metrics`、`curated_health`、`aggregate_reports` 四表的 `SELECT`；`CURRENT_ROLE=NONE`。四表 SELECT 均成功；`schema_migrations SELECT`、零行 `UPDATE`/`DELETE`/`INSERT ... SELECT` 和 `CREATE TEMPORARY TABLE` 五项负向探针均被权限拒绝。

文件后端与 MySQL reader 的 10 个固定 API 请求完全相等；metrics 范围返回 6 行，响应集合 SHA-256 为 `2fed3a409bafa7efb8722e38a2a2f851e72352d64cd0f656cfa597b10cd1acd6`。Hive 验证报告不属于 MySQL 副本，未纳入这组对照。授权前后四表的计数、数据哈希和结构哈希均未变化：

| 表 | 行数 | 数据 SHA-256 | 结构 SHA-256 |
|---|---:|---|---|
| `curated_runs` | 15 | `6e73e44facd2c7d3a9a278108f0f327d49636b0a2a764f69b7d4310f00225aec` | `6d12518262292179dee4d56a2825c422a7e9e62a038a75812479875af5e8dc7e` |
| `curated_metrics` | 230 | `8a0051ff084116f30c3332d972b3a982a81ece507a734fc856381417bc56091a` | `5e0af38bcb1c790091c9b9fddc3035c8a5ef9a39d676036224ca3938e1339f0a` |
| `curated_health` | 29 | `19dc1b0cb1a1fbe3e1e880592961f687284ffc03390f7c199f6b4d3cfd4ab7fa` | `fe05800d7f7795a0a6352d88e37c030a19b1ffef674dcf597f553d7332cea3ac` |
| `aggregate_reports` | 9 | `24334255ec3584aa5006d7de825d00410ec8a1f8b5ab74d1318ed231724ce895` | `86e9ab45d575c1fef34988a114d6eb0ee8f63d6f1c9fdbdd82d33dc7717bf355` |

验收密码随机生成，仅存在于临时 provisioning 进程，未显示或写盘；随机 reader 密码已在进程结束时清除，不能复用。无盘 provisioning 会话必须安全注入六项 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`、`MYSQL_ROOT_PASSWORD`：脚本自身的四项配置读取进程优先，缺项才回退到根 `.env`，Compose 解析也要求 writer/root 密码可用。未来每次启用 MySQL API 前，都先在同一受控会话提供新的临时 `MYSQL_API_PASSWORD` 并重跑授权脚本重设账号，再启动 API child；child 只接收 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DATABASE`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`，不继承 `MYSQL_USER`、`MYSQL_PASSWORD` 或 `MYSQL_ROOT_PASSWORD`。共享根 `.env` 若仍含 writer/root 值，Python dotenv 仍可能在 API 进程内加载它们，因此这些秘密应只存在于 provisioning 进程且不落盘。本次受控启动已让 API child 不继承 writer/root，但数据库会话权限隔离本身不自动隔离进程秘密。服务已停止，named volume 保留，`3307` 无监听，临时文件已清理。

## 启动

从仓库根目录执行：

```powershell
$env:PYTHONPATH = "src"
python -m uvicorn project_health.api.main:app --host 127.0.0.1 --port 8000
```

以上入口只注册查询路由，不访问 GitHub、不创建任务、不启动任务执行器。控制运行时不能通过环境变量开启，也不应作为公网服务或用多 worker Uvicorn 启动。

面向用户的单端口入口需要已有 Vue 生产构建：

```powershell
Set-Location frontend
npm ci
npm run build
Set-Location ..
$env:PYTHONPATH = "src"
python -m project_health app
```

默认只监听 `127.0.0.1:8765`，可用 `--no-open` 禁止打开浏览器，或用 `--port` 选择 1024–65535 内的本地端口。该入口在同一 Uvicorn worker 中提供 Vue 静态资源、SPA 页面回退、查询 API 和控制 API；运行时不需要 Vite/Node。它仍是本机单用户入口，不应绑定公网地址或放在反向代理后使用。

## 接口

```text
GET /health
GET /api/v1/runs
GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/summary
GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/metrics
GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/health
GET /api/v1/reports/experiments
GET /api/v1/reports/experiments/{report_id}
GET /api/v1/reports/annotations
GET /api/v1/reports/annotations/{report_id}
GET /api/v1/reports/hive
GET /api/v1/reports/hive/{version}/{report_id}
GET /api/v1/hive/monthly-metrics
```

### 本地应用控制模式（默认关闭）

`create_app(control_runtime)` 供本地应用启动器组合以下路由；`create_app()` 和模块级 `app` 均不包含它们：

```text
GET  /api/v1/control/capabilities
GET  /api/v1/control/workspace
POST /api/v1/control/curated/previews
POST /api/v1/control/curated/imports
POST /api/v1/control/preflight
POST /api/v1/control/jobs
GET  /api/v1/control/jobs?status=&offset=&limit=&order=
GET  /api/v1/control/jobs/{job_id}
POST /api/v1/control/jobs/{job_id}/retry
POST /api/v1/control/jobs/{job_id}/cancel
```

工作区状态返回友好名称、当前查询来源、有效运行数量/月份覆盖和导入来源状态，不返回本机绝对路径。`capabilities` 还返回产品版本、源码提交、dirty 状态、build ID、EXE SHA-256 和构建元数据是否与当前程序匹配；源码运行没有 EXE 摘要，旧包或缺失/不匹配 sidecar 不宣称已核验构建身份。

已有成果导入只接受原生目录选择器登记的 opaque ID：预览请求体为 `{"selection_id":"..."}`，确认请求体为 `{"preview_id":"..."}`，额外字段拒绝。选择票据有效期 10 分钟，预览有效期 15 分钟；过期返回 404 并要求重新选择。返回相对文件路径、哈希、运行身份/月份/模型及整批状态，绝对路径只留在原生进程。网页没有提交来源路径的接口。原生工作区激活也使用绑定窗口的选择 ID，通过任务和操作锁门控后关闭并重新启动应用。

导入仅复制白名单 curated 聚合文件，不写入 MySQL/Hive，不复制 `.env`、raw、个人标注、报告或历史任务。重复同内容跳过，同身份不同内容拒绝；源/目标变化或工作区忙返回 409，读取/复制失败返回脱敏错误。实现、16 MiB 单文件限制及 CLI 命令见[共享导入服务](../application/README.md#已有成果的预览与导入)。所有上述路由沿用当前会话令牌、loopback Host/Origin 与严格输入授权；普通模块级只读 API 不注册它们。

控制运行时只存在于当前进程内。启动器必须通过 `ControlRuntime.create(...)` 生成随机会话令牌，并注入本次监听地址对应的精确 Host 和 Origin 白名单。每个控制请求都必须在 `X-Project-Health-Session` 请求头携带令牌；POST 还必须携带允许的 `Origin`。实现不安装 CORS 中间件，外部 Origin 和 OPTIONS 预检不会得到授权。令牌不会出现在能力响应、任务文件、错误或日志中。

能力响应只返回应用版本、控制/凭据/执行器布尔状态、串行执行方式、操作与输入上限，以及 `job_state`、`raw`、`processed`、`curated`、`reports` 五个固定输出类别的可用性布尔值。目录可用性表示目标目录或其最近既有父目录可供本地读写；响应不包含目录路径、环境变量值或凭据。

预检和任务创建只接受 `repositories`、`since`、`until`、`per_page`、`max_pages`。仓库数最多 50，`per_page` 为 1–100，`max_pages` 为 1–1000；额外的命令、SQL 或路径字段会被拒绝，422 响应只返回字段位置和错误类型，不回显请求值。预检不会联网或写任务；无 `GITHUB_TOKEN` 时返回 `blocked`。创建和重试在凭据可用且请求通过校验后才惰性启动串行执行器，属于明确的联网操作；页面查询、能力、列表、详情和 `/health` 不启动执行器。

任务响应是 `data/runtime/jobs/` 中公开状态的安全投影，包含规范化请求、阶段、结果和脱敏错误，不包含输出根、Token 或原始 GitHub 响应。列表支持 `status`、`offset`、`limit` 和 `order=asc|desc`，其中 `limit` 最大 100，默认仍按 FIFO 升序。重试创建新任务，不改写原记录；取消沿用安全阶段边界语义。

`/api/v1/runs` 返回完整指标运行的仓库、运行 ID、时间范围、月份数量和 `health_available`。

`summary` 直接返回对应的 `summary.json`。`metrics` 返回 `items` 月度记录以及当前结果范围的元信息。

`metrics` 和 `health` 支持以下可选查询参数：

```text
start_period=YYYY-MM
end_period=YYYY-MM
```

起止月份均包含在筛选范围内。健康度接口会根据筛选后的月份重新计算整体分数、等级、最新月份、趋势和组件驱动因素。没有匹配月份时返回合法空结果；缺少 `health.json` 时返回 404。

健康度接口默认读取 `baseline-v1` 的 `health.json`。传入 `model=calibrated-v1` 时读取 `health-calibrated.json`，两种模型都沿用相同的月份筛选语义。

files 后端新增 `model=candidate-v1`，只读可选 `health-candidate-v1.json`。先按完整运行指标及内嵌参数严格重建校验，再筛选已保存月分；月级历史基期／比较依据不因筛选重算，解释始终获取完整指标上下文。新候选保持 `provisional=true`、`calibration_status=unvalidated`，不替代默认或旧calibrated槽位。合法缺文件404，文件存在但损坏／篡改500；列表仅在严格验证通过后返回 `candidate_health_available: true`，缺失时省略该可选字段，原有null日期字段保留。v2沿用受保护control路径和既有身份／会话门禁。MySQL查询候选明确501，含候选的MySQL导入在任何数据库操作前拒绝整批，不做迁移。见[候选契约](../../../docs/candidate_model_contract.md)。

实验报告接口只返回经过 schema 校验的聚合内容。报告列表按照生成时间倒序排列，详情接口会隐藏原始数据、绝对路径、标注理由和标注者信息。实验报告和标注评估报告可以通过 `report_id` 明确选择；`provisional=true` 只表示本地候选模型或实验结果，不能直接作为论文最终结论。

Hive 验证报告接口读取 `REPORTS_ROOT/hive/*.json`（v1）和 `REPORTS_ROOT/hive-v2/*.json`（v2），列表按生成时间倒序并标注版本；详情使用 `/reports/hive/v1/{report_id}` 或 `/reports/hive/v2/{report_id}`。损坏或结构不匹配的文件不会出现在列表中，直接查询时返回 500；文件不存在返回 404，版本或路径标识非法返回 400。响应仅包含版本、运行/行数、实验窗口、表记录数、13 项字段对比和零散的质量汇总，不暴露 mismatch 原文、哈希清单、绝对路径、HDFS URI 或凭据。

Hive 验证报告继续从本地聚合 JSON 读取，即使 `API_DATA_BACKEND=mysql` 也不改来源，因为现有 MySQL 导入器不存储 Hive 验证产物。该接口不连接 HiveServer2、不触发 SQL 查询或数据导入。Hive 是离线验证副本，`provisional=true` 不代表生产集群或权威指标结论。

### Hive v2 月度指标查询

本地 Hive v2 SQL 查询使用独立 loopback Java 网关；API 不启动 Docker，也不直接管理 HiveServer2。查询开关默认关闭；仅在明确启动 Hive 查询栈后，在本机 `.env` 设置：

```env
HIVE_QUERY_ENABLED=true
HIVE_QUERY_GATEWAY_URL=http://127.0.0.1:18765
```

接口：

```text
GET /api/v1/hive/monthly-metrics
  ?report_id=<成功的 v2 报告文件名>
  &experiment_id=<报告中的实验>
  &repo=<owner/name>
  &comparison_repo=<可选的另一个 owner/name>
  &start_period=YYYY-MM
  &end_period=YYYY-MM
```

API 先校验 `REPORTS_ROOT/hive-v2/` 中的报告状态、零差异/源哈希状态、实验窗口及报告允许的仓库和运行 ID，再向网关请求固定 `project_health_v2.monthly_metrics` 查询。查询不接受任意 SQL；仅返回仓库、运行、月份及 13 项月度活动指标。月份范围为闭区间且必须落在所选实验窗口内；同一仓库不能同时作为主仓库和对照仓库。当前端点不读取健康度文件、不计算或返回健康度分数。无效选择返回 400，报告未成功/不满足验证门槛返回 409，功能关闭或网关不可用返回不含内部错误的 503。

Hive SQL 数据仍为本地离线分析副本。由操作者显式执行 `scripts/start_hive_query.ps1` 和 `scripts/stop_hive_query.ps1` 启停现有 Hive 栈；脚本只接受已存在的命名卷、固定本地镜像和带 `current/VERSION` 元数据的 NameNode，并使用 `--pull never`。启动不成功不会格式化或清理数据，停止只执行 Compose `stop` 并保留卷。详细操作见[大数据模块说明](../bigdata/README.md)。

## 错误和安全边界

- 非法月份或反向月份返回 400；
- 不存在的运行或结果文件返回 404；
- JSON 损坏或结果结构不一致返回 500；
- 路由参数只允许安全文件名字符，路径始终限制在 `CURATED_DATA_ROOT` 内；
- 报告路径只允许安全 JSON 文件名，并限制在 `REPORTS_ROOT` 内；
- 默认模块级 API 不提供写接口或任务控制；显式应用模式仅接受进程内会话令牌请求头，不接收或返回 GitHub Token，也不把本地绝对路径返回给客户端。
- MySQL 是可选的追加式查询副本，不替代 JSON/JSONL 权威文件；Hive 的 SQL 数据仍独立于 API，只有已有的本地验证报告通过只读查询端点向看板展示。
