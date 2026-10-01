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

状态：已完成（2026-09-29）。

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

完成记录：顶部导航扩展为“数据看板 / 新增分析 / 使用说明”，新增四步向导、严格仓库与日期校验、6/12/24 个完整月份预设和折叠分页设置。普通 Uvicorn + Vite 没有控制会话元数据时明确保持只读，预检在浏览器本地失败且不发出控制请求；单端口应用入口注入随机会话后，页面才会调用受保护的预检和任务创建接口。控制会话请求额外要求 API 地址与当前页面同源，避免构建配置误将会话值发往外部地址。前端封装测试覆盖会话缺失、同源约束、严格请求头与 JSON、任务创建、结构化服务错误和网络失败；表单测试覆盖 URL 规范化、重复仓库、50/51 仓库边界、非法日期、反向窗口、三种月份预设及分页上限。`npm test` 14 项通过，`npm run build` 通过（沿用既有大 chunk 提示）。Codex in-app browser 完成 1440 × 1000 与 390 × 844 真实交互，空仓库与反向日期会聚焦错误字段，只读预检显示安全失败；两种尺寸均无页面整体横向溢出，窄屏步骤栏只在自身区域滚动，console warning/error 为 0。计划 53 已补充真实同源会话、纯本地预检和诊断页面验收；没有创建联网任务。

### 计划 52：任务中心、数据仓库与设置诊断

状态：已完成真实页面验收。2026-10-01 的本地四态、重启恢复和窄屏证据见[Plan52 专项报告](experiments/plan52_task_states_2026-10-01.md)。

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

完成记录：顶部导航新增“本地工作台”，内部按“任务中心 / 数据资料库 / 设置与诊断”分类。任务中心直接读取持久化任务投影，覆盖全部七种状态、阶段、逐仓库结果、脱敏错误、安全取消和创建新任务式重试；仅在存在活动任务、当前标签可见且页面未进入后台时轮询。控制 API 保留默认 FIFO 顺序，并为任务中心提供显式倒序分页，任务超过 100 时仍可用单次请求取得最近一页。数据资料库直接复用 `/api/v1/runs`，支持搜索、真实汇总和看板跳转；新任务的运行尚未进入旧列表时会先重读列表再定位。诊断接口只返回版本、凭据是否配置、runner 状态、执行方式及五类固定目录可用布尔值，不返回秘密或路径。主视图使用 URL hash 恢复，任务数据仍从控制 API 重读，不写入浏览器存储。

2026-09-30 历史快照：前端离线测试 21 项通过，生产构建通过；当时全量 Python 测试 401 项通过并保留 2 条既有依赖弃用警告。真实 Codex in-app browser 已验证只读任务提示、7 仓库/15 运行的资料库汇总、搜索和看板跳转、诊断边界、hash 刷新恢复及 390 × 844 窄屏；页面无整体横向溢出，console warning/error 为 0。普通 Vite 页面没有控制会话，因此七种任务状态与操作由纯函数、请求封装和后端契约测试覆盖；计划 53 已进一步验证真实同源任务空态、能力诊断和刷新恢复，实际任务创建/取消/重试仍保持离线测试边界。

此前审计和 2026-09-30 的 IAB 不可用记录只描述当时的工具会话，当时没有进入页面，不能作为四态通过证据。随后在 2026-10-01 的独立 QA 根真实复验了四态、取消和重启恢复；七张截图、任务记录、请求计数及资源清理证据见[Plan52 专项报告](experiments/plan52_task_states_2026-10-01.md)。
本轮页面 console/runtime/network 错误均为 0；390×844 视口没有横向溢出。恢复启动未配置凭据且没有启动 worker；本轮 app、fixture、Chrome 和三个专用监听均已清理。


### 计划 53：单端口应用启动器

状态：实现与真实 Ctrl+C 收尾已完成验收（C3）。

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

完成记录：新增 `project_health.local_app` 和统一 CLI 的 `app` 子命令。启动器先对 `127.0.0.1` 指定端口执行一次真实 bind，再把该 socket 交给单 worker Uvicorn；同一进程提供 Vue 生产资源、SPA `GET/HEAD` 回退、既有查询 API 和显式控制运行时。非 loopback 地址、1024 以下端口、缺失构建和端口占用均安全失败，不自动换端口或接管既有服务。随机会话令牌只注入 `Cache-Control: no-store` 的内存 HTML meta，构建文件保持不变；严格 Host、Origin 与 session 约束、静态路径边界、API 404/405、浏览器就绪后打开和 `--no-open` 均有回归测试。

定向测试为 104 passed、1 个 Windows 符号链接能力跳过；最终全量 `tests/` 为 429 passed、1 skipped，前端 21 passed，compileall 与生产构建通过。真实 `127.0.0.1:8765` 验证了首页、静态资源、健康检查、15 个已有运行、控制能力和纯本地预检均为 200；缺少会话为 401，错误 Host/Origin 为 403，未知 API 为 404，读取与预检后 runner 仍未启动。真实浏览器验证任务空态、诊断、hash 刷新恢复、桌面与 390 × 844 无整页横向溢出，console warning/error 为 0；未创建任务或访问 GitHub。重复实例明确失败。自动 Windows control-break 验证 Uvicorn 完成 lifespan 关闭并释放端口；本轮 PTY 无法传递 Ctrl+C 字节，因此在复核进程身份、参数、父子关系和监听后只停止本轮 Python 进程。`8765` 最终无监听，既有 `8000/5173` 服务保持 200。

原逐项审计时，实际 Ctrl+C 路径尚未验证，只有 Ctrl+Break 收尾记录；Ctrl+Break 不能替代该输入条件。其后 C3 已完成真实 Ctrl+C 复验，见[Plan53 Ctrl+C 验收记录](experiments/plan53_ctrlc_2026-09-30.md)。

后续 C1 事件 API 返回成功但未执行 shutdown，不足以证明信号已送达；C2 的 `GenerateConsoleCtrlEvent(0, 0)` 触发 Uvicorn 完整 shutdown 并释放端口，却暴露原始 `KeyboardInterrupt` traceback 和退出码 `3221225786`。C1 的具体成因未被证明。提交 `a13f670 fix(cli): handle local app interruption cleanly` 在 `cli._app_command` 捕获 `KeyboardInterrupt`，在 stderr 输出 CLI 提示行 `Local application stopped by Ctrl+C.` 并返回 130；Uvicorn 正常 shutdown 日志也写入 stderr，定向测试 `48 passed`。

C3 在 Python `3.12.10` / Uvicorn `0.52.4` 上运行 `python -m project_health app --no-open --port 18866`，对真实应用只做本机只读 HTTP 检查，没有创建任务或采集。门禁确认 console 中仅有本轮 helper/app 后发送一次 `GenerateConsoleCtrlEvent(CTRL_C_EVENT=0, process_group_id=0)`；API 返回 true，应用以 `130` 退出。Uvicorn `Shutting down`、`Application shutdown complete`、`Finished server process` 各一次，CLI 提示一次；合并 stdout/stderr 中 `Traceback`、`KeyboardInterrupt`、`CancelledError` 和绝对 Windows 路径命中均为 0。helper/app 均已退出，`127.0.0.1:18866` 无监听，隔离 `data/` 仍为 0 个文件、事件前后摘要一致，隔离根无 `.env`。详细过程和早先两轮边界见[Plan53 Ctrl+C 验收记录](experiments/plan53_ctrlc_2026-09-30.md)。

### 计划 54：Windows 桌面程序

状态：已完成验收。当前候选为 `dist/windows-stage2-20261001/ProjectHealthStudio.exe`（18,119,852 bytes，SHA-256 `DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5`，前端基线 `e988849`）；旧归档包仍为 `dist/windows/ProjectHealthStudio.exe`（18,118,557 bytes，SHA-256 `803F2B38CEB853652B2F21B86DD8F879EE0243DBA3063D9A60DB2667846AD0CD`）。新候选 native 六个月 job/看板/标题栏关闭、browser 页面/原生确认退出，以及 SDK `CreateAsync` 失败提示和服务安全停机均已通过。最终隔离故障轮使用 30 秒 readiness timeout；提示截图完整，用户确认已点击“确定”。候选自然以 ExitCode 1 退出，watchdog 与 tree kill 均未介入。C 于 08:18:46Z 确认已知 candidate PID 38316、launcher PID 40540 均已退出、同候选路径进程数为 0，8774 独占绑定成功并释放且输出捕获完成；点击时刻和 onefile 子 PID/父子关系未记录。SDK 实际异常与画面证据不代表系统物理上缺少 WebView2 Runtime。最终确认记录见[阶段验收补充](experiments/stage2_acceptance_2026-09-30.md#plan54-sdk-confirmed-exit)及[Plan54 专项报告](experiments/plan54_desktop_fallback_2026-10-01.md)。提示与自然退出证据由 `c186cc0` 记录，用户点击确认由 `11332b2` 补记；此前 watchdog 及操作员清理的失败轮次保留在下文和专项报告，均不计作产品自然退出。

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

当前源码桌面 CLI python -m project_health app 默认监听 127.0.0.1:8765；本轮桌面验收候选路径为 dist/windows-stage2-20261001/ProjectHealthStudio.exe，旧归档包为 dist/windows/ProjectHealthStudio.exe。两者默认监听 127.0.0.1:8766 并使用 %LOCALAPPDATA%\ProjectHealth 数据根。新版通过 SDK 故障提示确认退出复验并正式启用后，先关闭仍运行的旧 EXE 再运行新版；不要同时启动，数据不自动迁移。browser 模式步骤见[Windows 桌面版文档](windows_desktop.md)，实机结果见[Plan54 桌面回退与故障报告](experiments/plan54_desktop_fallback_2026-10-01.md)、[阶段验收更新](experiments/stage2_acceptance_2026-09-30.md#plan54-candidate-browser-confirmed)。

2026-09-30 历史快照（仅对应旧归档 EXE，SHA-256 803f2b38ceb853652b2f21b86dd8f879ee0243dba3063d9a60db2667846ad0cd）：旧归档 EXE 当时通过默认 native 的纯本地预检、明确创建合成离线任务、查看六个月指标/健康度与 X 关闭收尾；fixture 预检请求数为零，生成输出保留。该版本只确认 browser 原生提示出现，页面/确认退出未验；WebView2 故障模拟未验。其目标进程、fixture 与端口清理已完成。

2026-09-30 历史快照补充：旧归档 EXE SHA-256 为 803f2b38ceb853652b2f21b86dd8f879ee0243dba3063d9a60db2667846ad0cd。此前 CLI 源码修复不改变旧包：静态 PYZ 检查未发现 project_health.cli 模块，因此无需因该 CLI 改动重建。该 EXE 的 native 实测只适用于旧包；browser 页面/确认退出和 WebView2 故障场景在当时仍未验收。
2026-10-01 中间验收快照（保留历史，最新状态见上文）：真实 SDK 故障注入日志确认 WebView2 SDK CreateAsync 抛出 System.IO.FileNotFoundException（HRESULT 0x80070002）；30 秒 ready deadline 显示初始化超时说明，提示期间本地服务已停，HTTP 请求被拒绝且 8774 可独占绑定。该结果不表示系统物理缺少 Runtime。SDK 首轮退出由 watchdog 清理，不能作为用户确认退出证据；2026-09-30 20:52:48.537Z 启动同 SHA-256 的唯一名候选副本后，49 秒时窗口清单仍未返回唯一目标；20:55:16Z B 精确清理自有 PID 39580/40072，ExitCode=-1，8774 已释放，旧用户程序继续保护。没有候选窗口，ExitCode=-1 不代表自然确认退出，因此 SDK 故障提示的确认关闭仍未验收。新候选 browser 人工确认退出另已通过：19:55:18.985Z 点击后候选于 19:55:20.185Z 自然退出，ExitCode=0、watchdog 未介入，8774/9235 可独占绑定。旧候选 CF670B63239EEBB413F0F6A7467A1D6429EBAFF916E3B8FCB41AB91A9238D2FE 使用旧 UsageGuide bundle，不能作为新包证据；新版候选入口 dist/windows-stage2-20261001/ProjectHealthStudio.exe，旧包 dist/windows/ProjectHealthStudio.exe，具体哈希与区分见[Plan54 桌面回退与故障报告](experiments/plan54_desktop_fallback_2026-10-01.md)、[阶段验收更新](experiments/stage2_acceptance_2026-09-30.md#plan54-candidate-browser-confirmed)。本轮两个 0.1.0 包都使用默认 8766 和 %LOCALAPPDATA%\ProjectHealth 数据根；启用新版前先关旧程序，不要同时启动，也不自动迁移数据。合成分数仅验证本地 fixture 链路。`63e8561` 记录后续 SDK 人工协助轮：04:27:22.059Z 启动后未收到截图或用户确认回报；04:39:22.770Z 验收启动器的 watchdog 结束候选父进程 PID 20424（ExitCode=-1），操作员于 04:42:57.584Z 按精确路径和启动时间清理残留 QA 子进程 PID 28280。04:42:58.122Z 候选进程数为 0、8774 可独占绑定；这属于 QA 超时后的清理，不是产品自然退出，也不证明用户看到提示。详情见[Plan54 桌面回退与故障报告](experiments/plan54_desktop_fallback_2026-10-01.md)。

### 计划 55：第二阶段集成验收与交付收口

状态：已完成实施与验收。Plan52 四态真实页面、Plan53 C3 Ctrl+C 收尾、Plan54 当前候选所有实机门槛及 Plan55 自动回归和交付检查均有证据；Plan54 最后一次 SDK 故障提示中，用户确认点击“确定”，候选自然 ExitCode 1 退出且 watchdog/tree kill 未介入，C 复核候选/launcher 退出和 8774 释放。真实 GitHub 采集未获授权，按原边界未执行；不将其列作本阶段通过项，也不以合成 fixture 代替。阶段验收已完成；最终提交记录列出文档检查与 Git 工作树收尾证据。

2026-09-30 历史回归快照（以下结果仅对应当时源码）：根目录 `python -m pytest -q` 为 466 passed、1 skipped、2 warnings，51.03 秒；`python -m compileall -q src scripts tests` 退出码 0；原验收中的 12 条 CLI `--help` 命令在临时设置 `PYTHONPATH=src` 后 12/12 通过。此开发环境没有安装 src-layout 包，未设置 `PYTHONPATH` 的裸 `python -m project_health --help` 返回 `No module named project_health`；没有安装包或改动环境，因此不把裸命令写作已通过验证。源码使用方式见根 README 的 `PYTHONPATH=src` 前置设置。全量回归不代替 Plan52 页面或 Plan54 桌面交互门槛；Plan53 的真实 C3 证据见其专项报告。

2026-10-01 最终源码回归：source commit d3f0980（其后 b395e4e 只提交 Plan52 文档/截图，未改源码）。从忽略的空 QA cwd 使用仓库 pytest.ini 与进程级 PYTHONPATH=<repo>;<repo>\src 运行全量测试：474 passed、1 skipped、2 warnings，49.42 秒；测试没有全局禁用 dotenv，仓库根 .env 未打开。compileall 退出 0，12 条 CLI help 12/12 退出 0。完整命令、初次隔离导入路径失败及修正记录见[计划 55 回归报告](experiments/stage2_regression_2026-10-01.md)。随后 UsageGuide.vue 已明确说明显式重试失败任务也会联网；npm test 为 21 passed，重新执行的同源生产构建通过，当前 bundle SHA-256 与计划 54 候选后续页面复验见回归报告。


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
