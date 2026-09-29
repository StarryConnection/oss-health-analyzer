# 第二阶段：本地应用工作台与统一 CLI

## 阶段目标

第二阶段把现有“命令行采集与分析 + 只读 Web 看板”整合为一个面向普通使用者的本地应用，同时保留完整 CLI。应用面板和 CLI 复用同一套 Python 编排服务，最终形成以下可复现链路：

```text
仓库地址或批量配置
  → GitHub REST API 采集
  → 本地标准化
  → 13 项月度指标
  → baseline-v1 / calibrated-v1 健康度
  → FastAPI 查询
  → Vue 看板
```

本阶段不改变既有指标语义，不把 MySQL、Spark/HDFS 或 Hive 变成主流程依赖，也不加入定时后台采集、公网访问或多用户权限系统。

## 当前基础

- `project_health.ingestion` 已支持单仓库与批量串行采集、独立 UTC 运行目录、原子 manifest、部分失败隔离和错误脱敏。
- `project_health.pipeline.run_batch_pipeline` 已支持批次级标准化、指标、两个健康度模型及聚合报告。
- FastAPI 当前提供只读数据与报告查询；普通启动不会采集、重算或写入数据。
- Vue 当前提供数据看板、实验/标注/Hive 报告、Hive v2 可选查询和分类使用说明。
- `data/curated/` 继续作为默认权威指标来源；所有新任务必须保留 `data/raw/`、`data/processed/` 和历史运行。

## 用户完成路径

应用模式的目标流程如下：

1. 用户运行 `python -m project_health app` 或启动 Windows 桌面程序。
2. 应用只绑定本机回环地址，自动打开本地工作台。
3. 用户进入“新增分析”，粘贴 GitHub URL 或输入 `owner/repo`。
4. 用户选择最近 6/12/24 个完整月份或自定义日期，并确认 Token 状态。
5. 应用先执行本地预检，再由用户显式启动联网采集。
6. 任务中心显示采集、标准化、指标和健康度阶段状态。
7. 成功后刷新运行列表，并提供“查看数据看板”入口。
8. 失败和中断任务保留脱敏记录；重试生成新的运行，不覆盖旧数据。

## 小计划

### 计划 46：第二阶段范围与验收契约

状态：已完成。

范围：

- 固化第二阶段目标、架构、用户路径、安全边界和小计划顺序。
- 把本文件加入根 README、文档索引和项目管理记录。
- 确认既有工作树、运行服务和计划 45 提交边界，不覆盖并行修改。

验收：

- 第二阶段计划可从项目文档索引访问。
- 每个后续计划均有明确输入、输出、测试和提交边界。
- 文档不把尚未实现的能力写成已完成。

### 计划 47：共享应用编排服务

状态：已完成。

范围：

- 新增独立的应用编排模块，以结构化参数调用现有批量采集和批量流水线。
- 单仓分析在内部视为仅含一个仓库的批次，继续产生批次 manifest 和流水线报告。
- 支持 GitHub URL 与 `owner/repo` 规范化、日期和高级分页参数校验。
- 提供纯本地预检；预检不加载 Token、不创建输出、不访问 GitHub。
- 正式运行从调用进程环境读取 `GITHUB_TOKEN`，不接受命令行 Token。
- 返回结构化阶段结果和相对运行身份，不向上层暴露秘密或不必要的绝对路径。

验收：

- 离线 fixture 能通过共享服务完成采集后续的处理、指标和健康度阶段。
- 缺少 Token 时在访问 GitHub 和创建采集输出前安全失败。
- 重复执行产生新批次和新运行，不覆盖已有目录或报告。
- 现有单仓、批量和流水线 CLI 行为保持兼容。

完成记录：新增 `project_health.application`，在线单仓/多仓分析通过经过验证的 `BatchConfig` 调用现有采集和流水线；标准 GitHub URL 会规范化为 `owner/repo`。另提供按安全 batch ID 处理既有本地批次的入口。公开结果只含相对身份、阶段状态和脱敏错误。计划 47 定向测试共 59 项通过；当前全量 Python 测试为 308 passed、2 条既有依赖弃用警告。

### 计划 48：统一 CLI

状态：已完成。

范围：

- 增加 `python -m project_health` 统一入口。
- 本计划先交付 `doctor`、`analyze` 和 `batch`；`jobs`/`retry` 随计划 49 的真实任务运行器接入，`app` 随计划 53 的真实启动器接入。
- `analyze` 与 `batch` 调用计划 47 的共享编排服务。
- `doctor` 只做本地环境与目录检查；外部连接检查必须由显式选项开启。
- 旧模块 CLI 继续保留，文档标注统一入口为普通用户推荐路径。

验收：

- 所有子命令 `--help` 可运行且退出码稳定。
- 单仓与批量离线测试验证参数、退出码、错误脱敏和输出身份。
- CLI 不打印 Token，不把 Token 放入进程参数或任务文件。

完成记录：新增 `python -m project_health` 入口与版本信息。`doctor` 只检查当前源工作区、可写数据父目录和当前进程 Token 状态；`analyze` 支持在线仓库、纯本地 dry-run 和安全 batch ID；`batch` 复用现有配置 schema。在线命令只在预检通过后加载本地 `.env`，Token 仍不接受命令行参数。CLI 定向测试与共享编排相关测试共 75 项通过；当前全量 Python 测试为 324 passed、2 条既有依赖弃用警告。

### 计划 49：本地任务状态与串行运行器

状态：已完成。

范围：

- 在 `data/runtime/jobs/` 保存被 Git 忽略的任务状态 JSON。
- 任务状态至少包含 `queued`、`running`、`success`、`partial_failure`、`failed`、`interrupted` 和 `cancelled`。
- 使用单任务执行器，避免 GitHub 限流和同一输出根的并发冲突。
- 应用重启时把遗留 `running` 状态收敛为 `interrupted`。
- 支持从失败仓库生成新任务；不复用或改写原任务目录。
- 取消只在安全阶段边界生效，无法立即取消的活动请求继续受现有超时控制。

验收：

- 状态文件原子写入、schema 校验和安全路径限制有测试。
- 重启恢复、串行顺序、部分失败、重试和安全取消有离线测试。
- 状态、错误和日志不包含 Token、绝对工作区路径或原始 GitHub 响应。

完成记录：新增 `data/runtime/jobs/` schema v1 原子任务文件、对四个分析输出根分别持有的跨进程系统文件锁和单工作线程执行器。统一 CLI 现支持 `--enqueue`、`jobs list/show/run-next/cancel` 与 `retry`；除显式 `run-next` 外均为纯本地操作。启动恢复把遗留 `running` 收敛为 `interrupted`，部分失败只重试失败仓库，顶层失败/中断按原请求生成新任务，原任务和所有历史输出保持不变。运行中取消在采集前、采集完成后和流水线开始前的原子阶段切换处检查，不强制终止活动请求或本地阶段。计划 49 相关定向测试 74 项通过；当前全量 Python 测试为 356 passed、2 条既有依赖弃用警告。

### 计划 50：默认关闭的本地控制 API

状态：已完成（2026-09-29）。

范围：

- 新增能力、预检、创建任务、任务列表/详情、重试和取消接口。
- 普通 `project_health.api.main:app` 继续保持只读，控制接口默认不存在或拒绝访问。
- 只有应用启动器能够启用控制接口并注入随机会话令牌。
- 固定 loopback Host/Origin 白名单，不启用宽泛 CORS。
- 控制接口只接受结构化仓库、日期和分页参数，不接受命令、SQL 或任意本地路径。

建议接口：

```text
GET  /api/v1/control/capabilities
POST /api/v1/control/preflight
POST /api/v1/control/jobs
GET  /api/v1/control/jobs
GET  /api/v1/control/jobs/{job_id}
POST /api/v1/control/jobs/{job_id}/retry
POST /api/v1/control/jobs/{job_id}/cancel
```

验收：

- 默认只读 API 无控制能力。
- 会话令牌、Host、Origin、方法和请求 schema 的正反向测试通过。
- 非法仓库、日期、任务 ID 和路径逃逸全部被拒绝。
- API 错误保持脱敏，`/health` 不触发任务或外部访问。

完成记录：将原只读端点收敛到 `APIRouter`，新增 `create_app(control_runtime=None)` 应用工厂；模块级 `project_health.api.main:app` 继续不注册任何控制路由。显式控制运行时提供能力、纯本地预检、任务创建、分页列表、详情、重试和取消接口，并以进程内随机会话令牌、精确 loopback Host/Origin 白名单和无宽泛 CORS 的同源策略保护。POST 缺少允许的 Origin 会被拒绝，请求体禁止额外字段，仅接受最多 50 个仓库、ISO 日期、`per_page` 1–100 和 `max_pages` 1–1000；422 响应不回显输入。无 `GITHUB_TOKEN` 时预检返回 blocked，创建/重试不会启动执行器；只有认证后的显式创建或重试才激活后台串行 runner。默认 `/health` 不构造任务存储、不启动执行器或访问外部服务。控制 API 专项 44 项通过，其中包含真实 `SerialJobRunner` 离线适配；当前全量 Python 测试为 400 passed、2 条既有依赖弃用警告。

### 计划 51：Vue 工作台导航与新增分析向导

状态：待实施。

范围：

- 将现有顶部“数据看板 / 使用说明”扩展为应用级导航。
- 新增“新增分析”四步向导：数据来源、仓库与窗口、运行前检查、确认执行。
- 接受 GitHub URL 和 `owner/repo`，提供 6/12/24 个完整月份与自定义日期。
- 高级分页参数折叠展示；普通用户使用安全默认值。
- 页面明确区分“从 GitHub 采集活动元数据”和 `git clone`。
- 启动任务是显式操作；页面不会因打开、刷新或切换标签自动联网。

验收：

- 表单校验、预检、无 Token、非法仓库、反向日期、任务创建成功和服务失败均有组件或 API 封装测试。
- 桌面和窄屏完成真实浏览器交互；键盘焦点、错误提示和加载状态可见。
- 页面不直接读取本地目录、不访问 GitHub、不包含 mock 成功结果。

### 计划 52：任务中心、数据仓库与设置诊断

状态：待实施。

范围：

- 任务中心展示队列、当前阶段、仓库级结果、失败原因和重试入口。
- 数据仓库展示已有运行、时间范围、月份数和健康度可用性，并直接进入现有看板。
- 设置与诊断仅显示能力状态、版本和目录可用性，不返回秘密值。
- 页面刷新后从控制 API 恢复任务状态。
- 第一版不提供历史数据删除、数据库账号修改、Docker 启停或任意命令执行。

验收：

- 空列表、运行中、成功、部分失败、失败、中断和重试状态均可复现。
- 快速切换、刷新恢复、窄屏表格/卡片和控制台错误检查通过。
- 数据仓库内容与现有 `/api/v1/runs` 一致。

### 计划 53：单端口应用启动器

状态：待实施。

范围：

- FastAPI 在应用模式提供已构建的 Vue 静态资源和 SPA 回退。
- `python -m project_health app` 固定绑定 `127.0.0.1`，启动控制模式并打开系统浏览器。
- 支持 `--no-open` 和显式本地端口；拒绝非 loopback host。
- 运行时不依赖 Vite 或 Node.js；开发模式继续保留现有 Vite 工作流。
- 对已有端口、重复实例、前端资源缺失和启动失败提供明确错误。
- 退出时只停止本启动器创建的服务和任务。

验收：

- 从前端生产构建启动后，首页、API、SPA 路由和控制接口均在同一端口工作。
- 自动打开、`--no-open`、端口占用和 Ctrl+C 收尾均有可复现检查。
- 应用退出后端口释放，既有数据和其他进程不受影响。

### 计划 54：Windows 桌面程序

状态：待实施。

范围：

- 使用 `pywebview` 作为 Windows WebView2 桌面壳，复用计划 53 的本地应用服务。
- 使用独立可选依赖文件和 PyInstaller 构建配置，不增加普通 API/CLI 的默认运行依赖。
- 桌面程序启动时创建自己的本地服务，关闭最后一个窗口时完成受控收尾。
- WebView2 不可用时显示明确说明，并保留浏览器应用模式作为可执行入口。
- 构建产物不提交到 Git；提交可复现构建脚本、版本信息和操作文档。

验收：

- 在真实 Windows 打包产物中完成启动、预检、离线样例任务、看板跳转和关闭收尾。
- 检查应用日志、控制台、端口、子进程和生成文件；不包含 Token、用户绝对路径或未忽略数据。
- 打包成功本身不替代真实程序页面验收。

### 计划 55：第二阶段集成验收与交付收口

状态：待实施。

范围：

- 执行全量 Python 测试、编译、统一 CLI 帮助、前端构建、敏感信息扫描和 Git 检查。
- 使用离线 GitHub 模拟服务验收“新增仓库 → 采集 → 处理 → 指标 → 健康度 → API → Vue”。
- 经明确授权后，再使用一个范围受控的公开仓库和短时间窗口进行真实 GitHub 采集验收；未授权时如实保留为外部验收限制。
- 完成浏览器应用和 Windows 桌面程序的真实交互、窄屏、错误、刷新和收尾检查。
- 更新根 README、架构、开发、API、采集、前端和使用说明。

验收：

- 各入口使用同一业务逻辑，输出身份和错误语义一致。
- 默认只读 API、安全控制模式、数据不覆盖和秘密不落盘均有证据。
- 所有生成数据和构建产物按约定忽略，工作树干净，提交边界清楚。
- 形成第二阶段完成报告，逐项记录通过、未通过和外部条件限制。

## 跨计划约束

- 不改变现有 13 项指标、时间窗口、空值、样本数和舍入语义。
- 不修改或删除既有用户数据、运行目录、标注源文件、Docker volumes 或其他会话改动。
- 采集只能由用户显式发起；打开应用、查看页面和运行本地诊断不得隐式访问 GitHub。
- `GITHUB_TOKEN` 不进入命令行参数、任务文件、响应、日志、截图或提交内容。
- 控制能力只服务本机单用户应用，不宣称公网、多用户、生产队列或高可用能力。
- MySQL、Spark/HDFS 和 Hive 继续作为隔离可选链路；应用第一版只显示能力状态，不负责启动、授权、导入或迁移。
- 每个计划开始前检查 Git 状态，结束时测试、检查暂存范围并独立提交。

## 预计提交边界

```text
docs: plan stage two local studio
feat(app): add shared analysis orchestration
feat(cli): add unified project health commands
feat(app): add persistent local job runner
feat(api): add protected local control endpoints
feat(frontend): add repository analysis wizard
feat(frontend): add task and data workspace
feat(app): add single-port local launcher
feat(desktop): add Windows application shell
docs: close stage two acceptance
```
