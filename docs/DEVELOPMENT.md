# 开发手册

本项目默认使用普通本地 Python 环境。Spark/HDFS 是可选验证和单运行物化路径，不是 Python 开发和测试的前置条件。

Gitee / GitLab 的统一身份、v2 成果、CLI 批次、实例/PAT 边界与 files 后端限制见 [新平台分析指南](platform_repository_analysis.md)。开发及验收从隔离空 cwd 执行；完整测试的 PYTHONPATH 同时包含软件仓库 `src` 与仓库根，以导入既有 scripts 测试辅助模块。Windows显式设置 `$env:PYTHONUTF8 = '1'`，避免既有子进程的中文路径输出被默认GBK解码。新平台哈希目录较长，basetemp/cache_dir使用新、短且被 Git 忽略的目录，首次路径或编码失败须保留日志。

## 环境准备

建议使用 Python 3.10 或更高版本。

### Windows PowerShell

```powershell
# 从仓库根目录执行以下命令
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:PYTHONPATH = "src"
```

### macOS 或 Linux

```bash
cd /path/to/project
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export PYTHONPATH=src
```

前端另需 Node.js/npm，依赖由 `frontend/package-lock.json` 锁定。桌面 EXE 的构建依赖单独列在 `requirements-desktop.txt`，普通源码运行不需要它；构建步骤见 [Windows 桌面版说明](windows_desktop.md)。

```powershell
cd frontend
npm ci
npm test
npm run dev
```

## 常用本地命令

从仓库根目录运行，先设置 `PYTHONPATH=src`。源码本地应用使用当前目录作为项目根和数据根，读取该目录下的 `.env`，默认监听 `127.0.0.1:8765`；不会因 `PROJECT_HEALTH_HOME` 改变根目录。打包桌面程序默认监听 `127.0.0.1:8766`，数据根默认 `%LOCALAPPDATA%\ProjectHealth`，支持 `--project-root` 和 `PROJECT_HEALTH_HOME`，详见[桌面版说明](windows_desktop.md)。

```powershell
# 启动只读 API
python -m uvicorn project_health.api.main:app --host 127.0.0.1 --port 8000

# 独立构建并启动单端口应用，保留旧frontend/dist
npm --prefix frontend run build -- --outDir ../build/frontend-current
python -m project_health app --frontend-dist ./build/frontend-current --no-open

# 测试与语法检查（根目录 pytest.ini 配置 tests 与 src 导入路径）
python -m pytest -q
python -m compileall -q src tests

# 查看各命令参数
python -m project_health --help
python -m project_health doctor --help
python -m project_health analyze --help
python -m project_health batch --help
python -m project_health jobs --help
python -m project_health retry --help
python -m project_health app --help
python -m project_health.ingestion.cli --help
python -m project_health.processing.cli --help
python -m project_health.analytics.cli --help
python -m project_health.bigdata.spark_metrics_cli --help
python -m project_health.storage.mysql_cli --help
python -m project_health.bigdata.hive_warehouse_cli --help
```

常用流水线、实验、论文材料及 Spark/HDFS 命令见根 [README](../README.md)、[实验指南](experiments/README.md) 和各模块 README。

## 配置与数据安全

- 仅在需要本地配置时复制 `.env.example` 为 `.env`；再在本机填写 `GITHUB_TOKEN`、MySQL 密码或显式 Hive 查询开关。普通文件 API 不需要凭据。可选 Hive 初次装载脚本会在 Docker 预检后为 `docker/hive/.env` 生成随机本地密码；不要把该文件复制进根 `.env`、提交或粘贴到命令行。Hive 在线查询只复用既有凭据，不自动修改。
- Token、密码和私有地址不得放进命令行参数、代码、文档、日志或测试数据。
- `data/raw/`、`data/processed/`、`data/curated/`、`data/spark-curated/` 和 `data/reports/` 用于本地结果，生成内容不应提交。
- `data/runtime/jobs/` 保存应用任务状态并被 Git 忽略。每个任务使用原子 JSON，只含规范化请求、公开结果和脱敏错误；不要把 Token、原始 GitHub 响应或绝对路径加入任务 schema。任务执行器通过本地系统文件锁保持单实例，另一个执行器会明确失败。
- GitHub 分页只接受配置 API 同源的 `Link: rel=next` 和重定向；单仓与批次错误会对 Token、URL 和本机路径做脱敏。原始采集目录仍应视为本地数据。
- MySQL 是可选查询副本；默认文件后端无需安装 Connector/Python。schema 初始化/导入使用 `MYSQL_USER`/`MYSQL_PASSWORD`，API 只使用 `MYSQL_API_USER`/`MYSQL_API_PASSWORD`；reader 配置缺失时不会回退到 writer。既有 named volume 不会因 Compose 环境变量自动授权 reader。授权脚本对 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD` 优先读取当前进程环境，缺项再从根 `.env` 读取；无盘运行时，Compose 解析还要求同一 provisioning 进程提供 `MYSQL_PASSWORD` 与 `MYSQL_ROOT_PASSWORD`。
- `scripts/provision_mysql_readonly.ps1` 只对已运行健康、loopback-only 的本地 MySQL 显式创建/修改 API 账号、重设密码、撤销其直接权限，并授予四张 API 表的 `SELECT`；不启动/停止服务、不做 init/import/migration、不授予 `schema_migrations` 或整库。远程 endpoint、`log_raw`、mandatory roles、API 账号角色污染或不健康服务都会 fail closed。该脚本会变更数据库账号和权限，真实运行需明确授权与单管理员维护窗口。
- 无盘临时凭据工作流需从安全来源向同一个受控 PowerShell provisioning 会话注入六项 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`、`MYSQL_ROOT_PASSWORD` 并运行授权脚本；每次启用 API 前都生成新的临时 reader 密码并重跑脚本，不能复用已清除的验收密码。API child 只传递 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DATABASE`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`（及必要应用运行配置），不继承 writer/root。共享 `.env` 若仍保存 writer/root 秘密，Python dotenv 可能把它们重新载入 API 进程；本次受控验收避免了该情形，但数据库会话权限隔离本身不等于进程秘密隔离。不要显示或落盘临时凭据。MySQL 操作步骤见 [API 模块说明](../src/project_health/api/README.md)；结束只用 Compose `stop` 保留 named volume，不用 `down -v`、`docker volume rm` 或 `prune`。
- 前端仅经由 FastAPI 读取聚合数据，不直接访问 `data/`。
- Spark/HDFS parity、物化和批量 runner 会启动 Compose 服务并留着运行，以便重复任务复用；结束后需要时显式执行 `docker compose -f docker-compose.spark-hdfs.yml stop`。该命令保留 named volumes；不要使用 `down -v`、`prune` 或格式化已有 HDFS 数据卷。操作前先阅读 [Spark/HDFS 模块说明](../src/project_health/bigdata/README.md)。
- Hive SQL 验证使用独立的 `docker-compose.hive.yml`，入口为 `scripts/run_hive_warehouse.ps1`；默认读取两份成功年度报告，也可显式指定 `data/reports/experiments/` 内一份或多份成功报告。运行前确认 Docker Engine、Docker Desktop 数据位置在 D 盘且剩余至少 12 GB；本地凭据位于被忽略的 `docker/hive/.env`，根目录 `.env` 不参与 Hive 配置。完成后容器停止、专用卷保留；禁止 `down -v`、prune 和格式化已有卷。操作说明与状态见[大数据模块](../src/project_health/bigdata/README.md)及[Hive 验证记录](experiments/hive_validation.md)。

普通 Python 看板的计划 40 真实浏览器交互已验收，覆盖加载、筛选、空数据、失败重试、快速切换和窄屏。只读的 Hive v1/v2 验证报告面板也已使用真实本地报告验证选择、错误恢复和窄屏表格滚动；该面板不连接 Hive。Hive v2 的 Java 网关、FastAPI 代理、真实查询和月度活动页面同样已通过，覆盖双仓库、24 行、13 项指标、图表、汇总卡、控制台及窄屏局部滚动。页面验收均使用隔离的本地 Chrome CDP。Hive 启停仍由使用者显式执行 `scripts/start_hive_query.ps1` 和 `scripts/stop_hive_query.ps1`，默认查询开关关闭，停止会保留既有卷。当前证据及全量离线复验边界见 [Hive 验证记录](experiments/hive_validation.md) 和[最终交付验收状态](experiments/delivery_acceptance_2026-09-27.md)。

如需在本机保存可选配置，可从仓库根目录复制模板后编辑：

```powershell
Copy-Item .env.example .env
```

仅配置所需服务的变量。`docker/hive/.env` 是独立凭据文件，由首次 Hive 仓库脚本生成；不要从根 `.env` 复制或覆盖它。

## 本地任务调试

任务只能由显式命令或受保护的应用控制请求创建。面向用户的入口为 `python -m project_health app`；它要求先构建配套前端，可用上文独立输出目录和`--frontend-dist`保留旧资源，只绑定 `127.0.0.1`，运行时不需要 Vite。新后端会拒绝缺少文档head能力标签`project-health-commit-time-basis=1`的旧构建，避免绕过新口径门禁；该能力版本不是运行的时间口径。以下 CLI 查看操作不会自动联网：

```powershell
# 纯本地入队
python -m project_health analyze `
  --repo owner/repository `
  --since 2025-01-01 `
  --until 2025-12-31 `
  --enqueue

# 纯本地查看
python -m project_health jobs list
python -m project_health jobs show <job-id>

# 显式执行最早的 queued 任务；此命令才可能访问 GitHub
python -m project_health jobs run-next

# 排队任务立即取消；运行中任务在下一个安全阶段边界响应
python -m project_health jobs cancel <job-id>

# 为失败仓库创建新的 queued 任务，原任务和输出保持不变
python -m project_health retry <job-id>
```

进程异常退出后，下一次启动执行器会把遗留 `running` 任务标为 `interrupted`，不会自动重跑。采集中的单个 HTTP 请求和本地流水线阶段不会被强制终止；取消请求会等待安全边界。

## 控制 API 开发边界

`python -m uvicorn project_health.api.main:app ...` 始终启动只读 API。Vue “新增分析”页会在该模式显示只读提示，本地完成输入校验且不会发出控制请求。控制模式不能由环境变量打开，只能由 `python -m project_health app` 在同一进程构造 `JobStore`、`SerialJobRunner`、`ControlRuntime` 后调用 `create_app(runtime)`。当前启动器：

- 使用 `ControlRuntime.create(...)` 生成本次进程的随机会话令牌，不写入磁盘、命令行、API 响应或日志；
- 只传入实际 loopback 监听地址对应的精确 Host 与 Origin，且使用单 worker；
- 只在返回的非缓存 HTML meta 中注入会话令牌，由前端在同源控制请求的 `X-Project-Health-Session` 头携带；不改写构建文件、URL 或 localStorage；
- 在退出时让 FastAPI lifespan 停止本启动器激活的 runner，不管理其他 Uvicorn、Vite、Docker 或数据库进程。

启动器使用一次真实 socket bind 判断端口占用，不先探测后绑定，不自动换端口，也不连接或停止既有服务。静态资源只来自 `frontend/dist`，SPA 回退仅处理页面 `GET/HEAD`；未知 API 保持 404，已有 API 的错误方法保持 405。缺少构建、端口占用或启动失败时只输出安全提示且不会打开浏览器。

控制 API 的 GET 可省略 Origin，但只接受白名单 Host 和有效会话令牌；POST 还要求白名单 Origin。不要添加 `allow_origins=["*"]` 或把控制路由注册到默认模块级 app。预检不联网、不写任务；只有通过认证、输入和 GitHub 凭据检查的创建/重试请求才会启动 runner。

## 开发与提交约定

1. 先读对应模块代码、测试和文档，再作小范围修改。
2. 一个独立功能的实现、测试和必要说明一起验收，并单独创建一个 Commit。
3. 提交前检查测试、编译结果、`git diff --check`、敏感信息和暂存文件清单。
4. 不把真实数据、无关重构或其他功能混入同一 Commit；已有用户文件应先核实再动。

提交信息使用 Conventional Commit 风格，例如 `feat(analytics): ...`、`fix(api): ...`、`docs: ...`。
