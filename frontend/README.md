# Vue + ECharts 本地分析看板

`frontend/` 是使用 Vue 3、Vite 和 ECharts 的本地单页应用。所有项目和实验数据都通过 FastAPI `/api/v1` 获取；浏览器不直接读取 `data/`，也不直接访问 GitHub。普通开发模式保持只读，单端口应用模式才启用受本机会话保护的任务操作。

2026-10-17[来源／覆盖P2修复](../docs/experiments/source_coverage_p2_acceptance_2026-10-17.md)已完成：身份不足不再误称采集缺量；合法`unavailable`和资源限定的Release复合时间字段保留为已知来源。来源已知不放开模型排名，也不放宽Commit口径／冻结门禁；当前npm入口实际执行238项测试。

## 面向使用者：Windows 桌面版

双击 `ProjectHealthStudio.exe` 即可打开工作台。默认只监听 `127.0.0.1:8766`；数据根依次取 `--project-root`、`PROJECT_HEALTH_HOME`、程序内记住的工作区和 `%LOCALAPPDATA%\ProjectHealth`。在“本地工作台 → 数据资料库”可通过原生目录选择器预览并导入已有 curated 成果，或选择新的工作区并确认关闭重开。普通浏览器没有原生目录权限，可按提示使用 CLI。WebView2 Runtime 不可用时可按[桌面版说明](../docs/windows_desktop.md)选择 `--browser`；浏览器模式的原生提示需保持打开，确认后程序才关闭服务。

普通流程是先检查 Token 状态，输入仓库并选择完整月窗口，运行纯本地预检，再明确创建任务；任务中心查看进度，完成后从数据资料库打开看板。打开页面或预检不会访问 GitHub。

## 面向使用者：源码单端口应用

从仓库根目录运行。源码变更后生成配套生产构建，建议独立目录保留旧`frontend/dist`；桌面与源码入口共用该前端源码：

```powershell
Set-Location frontend
npm ci
npm run build -- --outDir ../build/frontend-current
Set-Location ..
$env:PYTHONPATH = "src"
python -m project_health app --frontend-dist ./build/frontend-current
```

新启动器要求文档head包含真实、唯一的`project-health-commit-time-basis=1`能力meta，拒绝陈旧构建，避免新版后端漏用旧前端的比较/导出门禁。不要手工补标签代替新源码构建。`--frontend-dist`只选资源，不改变工作区；新旧Gitee/GitLab Commit口径标签及门禁见[验收记录](../docs/experiments/commit_time_window_acceptance_2026-10-17.md)，旧成果与旧EXE不改写。

默认打开 <http://127.0.0.1:8765>。可追加 `--no-open` 或 `--port 18766`。源码入口以当前目录为项目根，从该目录读取 `.env` 并将生成的 `data/` 写回该目录；它没有 `--project-root` 或 `PROJECT_HEALTH_HOME` 覆盖项。运行期由 FastAPI 同端口提供页面、查询 API 和控制 API，不需要另行启动 Node.js、Vite 或第二个后端服务。会话令牌只存在于当前进程和返回的 HTML meta 中，不写入构建文件、URL 或 localStorage。

## 前端开发：Vite + 只读 API

先在仓库根目录启动 API：

```powershell
$env:PYTHONPATH = "src"
python -m uvicorn project_health.api.main:app --host 127.0.0.1 --port 8000
```

再在另一个终端：

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

打开 <http://127.0.0.1:5173>。Vite 将 `/api` 代理到本机 8000 端口。该组合没有控制会话，只用于只读页面开发；生产构建检查使用 `npm run build`。

## 当前功能

- 普通看板展示来源覆盖与统计限制；旧成果缺少来源证据时显示未知。两套模型可逐月展开内嵌参数下的输入、有效权重、贡献、舍入差和月差。
- 月度明细提供CSV和离线可打印HTML导出，采用当前运行及范围的成功加载快照。空成果、读取失败或切换后旧响应不能导出；同模型健康度与解释均404时保留其他可用成果。浏览器提示下载已交给浏览器，桌面0.3.0使用原生另存为并明确成功/取消/失败。字段、null与0、统计口径和8MiB原生上限见[增强使用指南](../docs/software_enhancements.md)。

- 顶部提供“数据看板 / 新增分析 / 本地工作台 / 使用说明”切换；当前主视图写入 URL hash，刷新后恢复同一入口，但不把任务、会话或表单秘密写入浏览器存储。内置说明按快速开始、页面操作、指标与数据、进阶功能、常见问题分类，覆盖本地启动、主要交互、13 项指标边界和常见故障。说明页只展示文档内容，不会启动服务、采集数据或执行数据库操作。
- “新增分析”提供数据来源、仓库与窗口、运行前检查、确认执行四步向导，接受 GitHub URL 或 `owner/repo`，提供 6/12/24 个完整月份预设和高级分页参数。普通 Vite + 只读 API 没有控制会话元数据，因此只能填写和查看本地校验结果；单端口应用入口会注入当前进程会话，才允许最终创建任务。
- “本地工作台”按任务中心、数据资料库、设置与诊断分类。任务中心显示持久化队列的状态、阶段、逐仓库结果和脱敏错误，并按后端规则提供取消与创建新任务式重试；只在活动任务可见时轮询。数据资料库复用 `/api/v1/runs`，支持搜索和跳回对应看板；受保护工作区状态显示友好名称、查询来源、运行数量/月份覆盖和导入来源时间。原生入口提供来源选择、批次预览、显式确认复制和安全工作区切换，导入完成后刷新列表。诊断显示版本、源码提交、build ID、dirty/摘要及固定目录可用布尔值，不显示 Token、密码或绝对路径。
- 运行选项使用“仓库 · 数据月份范围 · 月份数 · 简短运行 ID”标签，完整 ID 可悬停查看；生成时间另列，不将生成日期当成数据窗口。已有搜索足以处理当前 15 次运行，第一版没有增加年份过滤或选择记忆。
- 选择本地运行，查看 summary、月度活跃指标和 baseline-v1 健康度。
- 按月范围筛选，查看月度健康度趋势、活动、协作、响应度和明细。
- 在模型对比区查看 calibrated-v1 候选结果；在报告面板选择实验报告和人工标注评估报告。
- 展示跨仓库排名、模型差异和标注评估聚合摘要；draft/failed/暂无报告状态明确显示。
- 选择 Hive v1/v2 本地验证报告，查看实验窗口、运行/月度行数、13 项指标校验、差异和数据表计数；Hive 报告加载单独处理，不影响主看板。
- 对成功的 Hive v2 报告，单独选择实验、主仓库、可选对比仓库和闭区间月份，查看活动、协作/PR 合并率、响应时长三类月度趋势图、范围汇总及全部 13 个指标字段；加载、错误和重试状态独立，不生成健康度得分。
- 支持浅色、深色和跟随系统主题。

健康度或报告缺失不会触发后台重算；已有摘要和指标仍可显示。报告和人工标注面板不展示标注理由、标注者姓名或原始 GitHub 数据。所有候选模型结果仍为 provisional，不代表论文最终结论。

## 数据接口

运行、summary、metrics、health 以及实验/标注/Hive 报告列表与详情接口均由 [FastAPI 模块](../src/project_health/api/README.md)提供。前端默认读取 baseline-v1；可显式请求 calibrated-v1。月份筛选使用闭区间语义。

Hive v2 月度活动面板使用 `GET /api/v1/hive/monthly-metrics`，参数为 `report_id`、`experiment_id`、`repo`、可选 `comparison_repo`、`start_period` 和 `end_period`。只有当前选中的 Hive v2 成功报告可发起查询；仓库和月份均限定在该报告实验范围内。报告摘要和月度活动分别加载，后者不访问本地文件或数据库，也不计算健康度。

Hive 面板只读取 `REPORTS_ROOT/hive/` 和 `REPORTS_ROOT/hive-v2/` 中预先生成的聚合报告，不连接 HiveServer2、不启动 Docker、不读取 Hive 数据卷。Hive 的 SQL 数据仍与 FastAPI/MySQL 查询后端隔离；显示的结果用于本地一致性验证，始终带 `provisional` 限定。

页面入口、请求封装和组件组织见 `src/`；前端依赖、主题和本地 API 地址均不包含 Token 或密码。

运行 `npm test` 可执行向导、工作台状态模型与控制 API 请求封装的离线测试。页面从 HTML `<meta name="project-health-session">` 读取仅限当前进程的控制会话值；普通开发页面保持空值，不把它写入 localStorage、文件或 URL。

生产 `npm run build` 禁止 Vite 读取环境文件，开发服务器保留原有开发环境行为。正式 Windows 打包脚本还会在构建期间清除 `VITE_*` 进程配置，只设置同源的空 `VITE_API_BASE_URL`，完成后恢复原值；前端和 PyInstaller 产物写入本次独立工作目录。构建前要求 clean Git 来源。历史工作区导入验收见[计划57–60记录](../docs/experiments/desktop_optimization_delivery_2026-10-02.md)，本轮实现与包身份见[Plan61复审补充记录](../docs/experiments/plan61_review_remediation_acceptance_2026-10-02.md)。

## Plan61 复审补充（0.2.1）

运行列表协调调用生产共享 controller：改变选择时清理旧详情并加载当前身份，有效选择刷新保留月份，失败列表清空旧数据并显示错误，过期详情不能覆盖当前选择。导入结果不确定时，“重新检查当前结果”只重新读取运行清单和工作区状态；两项当前读取都成功才清除恢复入口。导入和工作区切换共享门禁，只有正排队/运行计数使用活动任务提示，其他阻塞给出中性指引，读取失败继续阻止确认。

前端41项测试与0.2.1生产构建均exit0；窄屏月份选择器修复另经41项测试、独立源码与截图审查后提交为 `66bf1bc`。本轮交付包来自此clean提交，实际JS为 `index-BETafp47.js`，SHA-256 `ef0f5a7624a43600c76073aeac045f1231641881f43ffe6787636491d8794316`；CSS为 `index-CAPoqys2.css`，70,006 bytes，SHA-256 `12285f5647d1e04dc34f9934b4aeca07cba70c428700eee861798a3bd9f5bb44`。旧782px失败保留，完整序列诊断确认绘图在两帧后恢复390px；另一个持续的选择器越界/头部遮挡通过窄屏面板规则修复。新构建资源的隔离source API浏览器验收与新EXE原生验收分别记录，最终状态以本轮报告为准。

最新6a包已在隔离原生入口验证March偏好、A消失后B匹配详情、空态恢复、唯一导入的不确定结果及四种核对分支、running1门禁，以及0/0时两入口的中性指引、禁用与恢复。含数据最小窗口图和完整门禁图由视觉子代理审阅，最终11图记录已保存；业务EXE父子均自然退出0。只读浏览器7场景通过，Node/启动器均exit0且SDK正常关闭；390稳态页面、13列局部横滚、低高度月份应用/取消、620固定/621绝对定位及1440恢复均执行，21图逐张查看。621弹层left=-4及最小原生弹层有轻微外框截边，文字按钮可见，不称完全无裁切；前四轮失败原件保留。marker和持锁为API-only，原生坏job代表同一0/0共享门禁，不冒充三原因原生矩阵。最终125项保护差异0、验收端口释放已通过；真实7仓库/15运行/230月度记录已由API及同服务辅助浏览器资料库核对，正常用户窗口的工具截图在激活和最大化后仍为白色，实际屏幕状态待确认。当前原成果窗口的像素确认仍未通过，API或AX不能代替该项证明；原计划的隔离新EXE原生与浏览器门槛已完成。

应用内使用说明整理自根 README、开发手册、数据字典及各模块 README，面向页面使用者保留常用内容；涉及 MySQL 账号授权、Hive 服务编排、Spark/HDFS 和完整数据流水线的操作细节仍以对应模块文档为准。

## 验收状态

普通 Python 看板已完成真实浏览器交互验收，覆盖加载、筛选、空数据、失败重试、快速切换和窄屏（相关修复提交：`b598ab0`、`034b17b`）。

Hive v1/v2 验证报告面板已使用真实本地聚合报告完成 Chrome CDP 验收：v1/v2 详情、快速切换、空列表、503 重试恢复和 390 × 844 窄屏均通过；页面没有直接访问 Hive 或月度查询接口。桌面与窄屏截图已保存，非预期 console/runtime/network 错误为 0；主动注入的 503 对应 1 条预期 Chrome 网络日志并单独记录。

Hive v2 的 Java 网关、FastAPI 代理、实际查询链路和 Vue 成功态页面均已验收。真实页面选择 `health-v1-2024`、`fastapi/fastapi` 与 `django/django`、`2024-01` 至 `2024-12` 后取得 HTTP 200，展示 24 行、13 项指标、5 张汇总卡和 3 个图表；桌面与 390 × 844 窄屏截图均已核对，控制台和运行时错误为 0。CUA 仍不可用，因此页面验收使用隔离的本地 Chrome CDP 完成；当前细节见[Hive 验证记录](../docs/experiments/hive_validation.md)和[最终交付验收状态](../docs/experiments/delivery_acceptance_2026-09-27.md)。

新增分析向导已在 Codex in-app browser 中完成桌面与 390 × 844 交互验收：步骤切换、空仓库与反向日期错误、错误字段聚焦、完整月份预设及只读模式阻断均通过。计划 53 又以真实 `127.0.0.1:8765` 单端口页面验证了会话注入、同源控制能力、刷新恢复和诊断读取；页面无整体横向溢出，console warning/error 为 0。本次只执行纯本地预检，没有创建任务或访问 GitHub。

本地工作台已用真实 `/api/v1/runs` 完成浏览器验收：资料库显示 7 个仓库、15 次运行、累计 230 条运行月度记录（跨运行月份可能重叠）和 15 个健康度结果，搜索 `FASTAPI` 返回 2 个运行，并能跳到对应看板。普通 Vite 页面验证了只读边界；单端口页面验证了任务空态、应用版本、凭据状态、执行器未启动和五类目录可用性，且不显示路径或会话值。hash 刷新恢复和 390 × 844 布局均通过，无整页横向溢出或 console warning/error。任务成功、取消和重试仍由离线后端与请求封装测试覆盖；本次真实页面没有创建联网任务。

计划 55 的浏览器端到端复核使用本机 loopback 合成 GitHub fixture，通过真实应用 API 执行成功、部分失败和失败仓库重试；看板显示六个月、13 项指标及两种健康度。390 × 844 与 1280 × 720 均无整页横向溢出，宽表在自身容器内滚动，预检前后 fixture 源资源请求数为 0，刷新后任务历史和成功数据仍保留，console warning/error 为 0。该记录是源码单端口应用上的合成离线浏览器验收，不是实时 GitHub 或最终 Windows EXE 验收；详见[阶段验收记录](../docs/experiments/stage2_acceptance_2026-09-30.md)。

最终 Windows EXE 的默认 native 路径曾验收预检、离线任务、六个月看板跳转和 X 关闭收尾；`--browser` 模式当时只确认原生提示出现，页面交互和提示框确认退出未能验收。Computer Use helper 要求停止无法确认目标的 Edge 操作后，未改用其他工具；进程与 fixture 清理已单独核实。本 README 上方的浏览器记录是源码单端口或历史 Hive 页面验收，不能替代对应 EXE 证据。计划 55 的回退 UI/故障场景及文档收口状态是该阶段记录时的历史状态，详见[阶段验收记录](../docs/experiments/stage2_acceptance_2026-09-30.md)。

### 计划 57–60 历史前端验收

当前前端测试套件 26 项通过。源码单端口应用的真实浏览器复验覆盖 9 个场景并保存 11 张截图，包括真实 15-run 看板、可选 calibrated 结果缺失、快速运行切换、空工作区、资料库与运行选择器窄屏、设置页构建身份，以及注入一次性 503 后通过真实同源 API 恢复。注入错误已与真实服务错误区分；非预期 HTTP/console 错误、页面错误和失败请求均为 0，所有截图均已实际查看。源码复验没有取得可验证的 Git 提交和 dirty 状态，因此 `source_commit` 与 `source_dirty` 保持 `null`，含义是身份未知，不能解读为源码干净。

最终 Windows EXE 的独立只读浏览器验收分为导入前和导入后两次：导入前记录空看板与设置页共 2 张截图；导入后验证真实 15-run 数据、13 列月度表、从 2025 年 1 月至 5 月的 5 行筛选，以及设置页构建身份，并保存 3 张截图。390px 窄屏下页面宽度保持 390px，月度表在 364px 的本地视口中滚动 930px 内容，实际 `scrollLeft` 为 566px。两次复验截图均已逐张查看，最终 EXE 页面没有预期或非预期 API 错误、console 错误、页面错误或失败请求；浏览器复验没有调用或模拟原生桥接，也没有修改应用数据。

最终 EXE 报告的 `metadata_valid` 为 `true`，产品版本为 `0.2.0`，源码提交为 `92c0115decff1f88c94f6823c7ff647105e413d4`，dirty 为 `false`，build ID 为 `plan60-20261001T174345Z-56b87891`，EXE 的 SHA-256 为 `bcf937153b68ae1984957f12f64af5385582931a1ddc96bea69f6ed2fedbc2fd`。最终服务的正式 JavaScript 资源是 `index-B6iJSgH1.js`，JS 的 SHA-256 为 `b35527481976ab28f559bf53d84f0510bb1bff92af718a7a2528c66d3c0163b6`。此前源码浏览器复验构建使用的 `index-DwbH9j9z.js` SHA-256 为 `0fddfaec453bf3578032bc09a73313cbace182dfd99a0c8c7f09543f8acc8389`；这是不同的构建资源，且源码复验的 Git 身份未知，不应与最终 EXE 的已核对元数据混用。

逐项状态、最终包身份和交付边界见[计划 57–60 交付记录](../docs/experiments/desktop_optimization_delivery_2026-10-02.md)。可复验材料保存在本机忽略目录 `build/acceptance/plan58-ui-20261002/` 与 `build/acceptance/plan60-final-ui-20261002/`，入口分别为 `plan58_ui_qa.mjs` 和 `final_exe_ui_smoke.mjs`。本节描述源码页面和最终 EXE 页面证据，不据此宣称所有原生工作区选择、切换或应用生命周期门槛均已完成；这些项目按交付记录中的逐项状态判断。
