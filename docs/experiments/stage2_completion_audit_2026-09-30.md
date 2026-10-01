# 第二阶段计划 46–55 完成审计

审计基线：当前分支 `master`，HEAD `2627cf4`（`docs: record stage two delivery acceptance`）。清单依据 [docs/stage2_local_studio.md](../stage2_local_studio.md) 中计划 46–55 的范围、验收条目和跨计划约束。证据由当前源码、测试定义、已提交历史以及 [stage2_acceptance_2026-09-30.md](stage2_acceptance_2026-09-30.md) 中已记录的运行结果组成。

本次是只读核验加本报告：**没有重跑测试、编译、前端构建或 GUI 验收**。下述 `465 passed`、前端 `21 passed`、构建、浏览器与 EXE 结果均是已有验收记录，不是本次新执行。没有连接 GitHub、Docker 或数据库，也没有读取 `.env`、用户数据或标注材料。Computer Use helper 已要求停止目标不明的 Edge 操作，本次没有操作 GUI、重启进程或换工具绕过。

## 审计结论

| 计划 | 判定 | 当前证据结论 |
| --- | --- | --- |
| 46 范围与验收契约 | 已证实；一项历史过程证据不足 | 计划、入口和验收边界均已落文档并提交；无法从当前树还原最初检查工作树、运行服务和计划 45 边界的过程。 |
| 47 共享应用编排 | 已证实 | 参数校验、本地预检、Token 缺失安全失败、批次复用、重复运行和离线真实采集后处理均有代码/测试/集成记录。 |
| 48 统一 CLI | 已证实 | 统一入口、子命令测试、12 个真实帮助命令、Token 使用边界和脱敏均有记录。 |
| 49 持久化任务运行器 | 已证实 | 原子状态、schema、串行/跨进程锁、恢复、失败仓库重试及安全取消有专项测试和真实工作流记录。 |
| 50 本地控制 API | 已证实 | 默认只读、会话/Host/Origin/schema 边界、任务操作、安全错误与生命周期均有专项测试。 |
| 51 Vue 新增分析向导 | 已证实 | 表单/API 自动测试和桌面、窄屏真实浏览器交互有证据；后续实际 fixture 与 EXE 还完成了明确创建任务。 |
| 52 任务/资料库/诊断 | 主要功能已证实；所有状态真实页面呈现证据不足 | 资料库与 `/api/v1/runs` 复用、刷新、搜索、重试、诊断和窄屏有证据；真实页面未证明 `running`、`interrupted`、`cancelled` 三态。 |
| 53 单端口应用 | 实现与大部分验收已证实；字面 Ctrl+C 检查证据不足 | 同端口、loopback、浏览器、`--no-open`、端口冲突和释放均有测试/运行记录；实际退出用 Windows Ctrl+Break，不是计划明确要求的 Ctrl+C 输入。 |
| 54 Windows 桌面程序 | 未完成 | 最终 EXE 默认 native 主流程已通过；`--browser` 页面及提示确认退出、真实 WebView2 缺失场景仍未验收。 |
| 55 集成验收与交付收口 | 未完成 | 自动检查、离线采集至 Vue、窄屏、失败重试、文档、资源清理及提交边界有证据；计划 54 的两个实机门槛尚未通过。真实 GitHub 验收未授权，按计划属于外部限制。 |

## 逐计划范围与验收证据

### 计划 46：第二阶段范围与验收契约

- **范围：已证实。** 目标、架构、用户路径和安全边界在 `docs/stage2_local_studio.md:1`、`:3`、`:27`、`:261`；计划 46 自身范围在 `:42` 起。计划被根 README 和文档索引收录（`README.md:7`、`docs/README.md:10`），并由 `394393e docs: plan stage two local studio` 提交。
- **后续计划及提交边界：已证实。** 同一计划文件逐项列出 47–55 的范围、测试及验收（`:58`、`:80`、`:100`、`:121`、`:154`、`:175`、`:197`、`:220`、`:242`）；对应功能有独立提交序列（见文末）。当前阶段文件将 54/55 标为进行中（`:222`、`:244`），没有把其余未验能力写成通过。
- **计划开始时保护既有工作树/服务/计划 45 边界：证据不足。** 当前工作树干净且能看到计划提交顺序，但最终状态不能证明该历史检查当时如何执行。没有发现当前未提交冲突或被覆盖修改的证据。

### 计划 47：共享应用编排服务

- **范围：已证实。** `src/project_health/application/analysis.py:35` 定义结构化计划；`:182` 提供输入预检，`:217` 调用现有批量采集，`:236` 调用既有流水线，`:249` 处理已采集本地批次。`run_batch_config` 只从进程环境取 `GITHUB_TOKEN`（`src/project_health/ingestion/batch.py:127`、`:133`）。
- **URL/仓库、日期和分页参数：已证实。** 正反向规范化与计划校验由 `tests/test_application_analysis.py:114`、`:134`、`:139`、`:160` 覆盖；共享入口不另行替代既有 `BatchConfig` 校验（`analysis.py:182`）。
- **纯本地预检和缺凭据安全失败：已证实。** `analysis.py:182` 的契约为无凭据、网络或文件副作用；`tests/test_application_analysis.py:139` 验证本地预检，`:169` 验证缺 Token 时不构造客户端且不产生输出。
- **新运行不覆盖历史、输出身份脱敏：已证实。** `tests/test_application_analysis.py:195` 验证结构化结果和批次流水线，`:231` 验证重复调用生成两份 manifest 和报告；无 Token 的已有批次入口在 `:255` 覆盖。
- **离线采集后处理、指标和健康度：已证实。** `tests/test_offline_github_sample.py:62` 调真实 `run_analysis` 两次；`:123` 起断言 5 种资源、6 个期间、13 个指标、两种健康度模型、来源 ID、既有文件哈希不变及来源计数。真实 Vue/API 用户流程另见验收记录 `:80`、`:82`、`:92`。
- **旧 CLI 兼容：已证实到回归套件级。** 本次未看到阶段提交改动旧指标或采集业务实现；旧模块已有测试包含在此前记录的全量测试中（验收记录 `:15`）。审计没有重新运行这些测试。

### 计划 48：统一 CLI

- **范围：已证实。** 统一子命令定义于 `src/project_health/cli.py:43`、`:51`、`:58`、`:82`、`:100`、`:125`、`:133`；`analyze`/`batch` 复用共享编排（`:202`、`:248`），显式运行任务时才加载环境（`:240`、`:274`、`:309`）。
- **帮助命令与退出码：已证实。** `tests/test_unified_cli.py:66` 参数化帮助测试；之前对 12 个源码入口的实际 `--help` 均记录为退出 0（验收记录 `:21`、`:31`）。
- **参数、退出码、脱敏和输出身份：已证实。** 离线/dry-run、Token 缺失、重复/既有批次和运行错误有专项测试（`test_unified_cli.py:109`、`:148`、`:184`、`:223`、`:271`、`:300`）；排队、jobs、retry 测试位于 `:335`、`:420`、`:463`、`:490`。测试模拟输入只用于自动化断言；端到端离线结果另有 fixture 记录。
- **Token 不进入参数或任务文件：已证实。** CLI 无 Token 参数，环境加载发生在显式执行路径；错误脱敏测试见 `test_unified_cli.py:300`，队列不加载环境见 `:335`、`:374`；端到端静态归档无真实凭据或 `.env` 条目的结果记于验收记录 `:129`。

### 计划 49：本地任务状态与串行运行器

- **范围：已证实。** `src/project_health/application/jobs.py:126` 定义持久状态存储；`:180` 恢复遗留 running 状态，`:203` 顺序 claim，`:319` 创建重试；`:418` 为串行 runner，`:501` 为停止/取消处理。跨进程运行锁集合见 `:942`。
- **原子写入、schema 与身份路径：已证实。** 自动测试覆盖原子有效状态 `tests/test_application_jobs.py:119`、非法身份/schema `:136`、替换失败保留旧状态 `:161`。
- **重启、FIFO、无重叠、部分失败重试和安全取消：已证实。** 分别有 `test_application_jobs.py:184`、`:216`、`:236`、`:358`、`:407`、`:441`、`:661`；跨进程 lease 测试在 `:633`。浏览器成功、混合 404 与仅重试失败仓库的真实操作见验收记录 `:82`、`:94`。
- **状态/错误脱敏：已证实。** persisted error 脱敏测试在 `test_application_jobs.py:549`，fatal/retry 错误测试在 `:487`；任务状态验证由 `jobs.py:700` 后的 schema 校验实现。记录未显示 Token、绝对路径或原始 GitHub 响应被写入任务文件。

### 计划 50：默认关闭的本地控制 API

- **只读默认与按需控制路由：已证实。** `src/project_health/api/main.py:304` 以可选 runtime 建 app，`:321` 总是注册只读 router，仅在 runtime 存在时 `:323` 注册 control router。测试 `tests/test_control_api.py:125`、`:137` 验证默认路由和 `/health` 不触碰控制运行时。
- **控制能力：已证实。** 接口实现从 `src/project_health/api/control.py:165` 起；session、Host、Origin 校验在 `:168`，预检在 `:252`，创建/列表/重试/取消在 `:266`、`:280`、`:316`、`:335`。请求体严格模式在 `:46`、`:49`。
- **会话/authority/方法/schema 正反向：已证实。** `test_control_api.py:153`、`:244`、`:260`、`:274`、`:655` 覆盖错误 session、重复 session、host/origin 拒绝、缺 Origin、跨域及方法拒绝；`:362` 覆盖结构化请求限制。
- **非法身份、路径逃逸和错误脱敏：已证实。** `test_control_api.py:383`、`:590`、`:623`、`:639` 分别覆盖验证回显、坏 job ID、编码路径逃逸和存储错误。真实串行 runner 对接测试在 `:840`；退出等待活动任务的测试在 `:747`。

### 计划 51：Vue 工作台导航与新增分析向导

- **导航/四步流程/月份范围/分页约束：已证实。** 组件 `frontend/src/components/AnalysisWizard.vue:396` 定义步骤，`:482` 运行预检、`:516` 显式创建；纯函数 `frontend/src/analysisWizard.js:4`、`:6`、`:88` 定义月窗和表单校验。测试 `frontend/test/analysisWizard.test.js:12`、`:28`、`:41`、`:57`、`:68`、`:89`、`:114`、`:129` 覆盖月份、仓库、重复/上限、日期及分页。
- **无 Token、失败和请求边界：已证实。** `frontend/src/api.js:213`、`:220` 封装预检和创建；`frontend/test/api.test.js:27`、`:47`、`:57`、`:82`、`:170`、`:194` 覆盖缺 session 不请求、同源、请求头、创建响应及服务错误。
- **真实视觉交互、键盘/错误/加载和窄屏：已证实。** 先前浏览器记录覆盖 1440×1000 与 390×844、错误字段聚焦、空态/预检、无整页横溢和 0 console warn/error（`docs/stage2_local_studio.md:173`；阶段运行记录 `docs/experiments/stage2_acceptance_2026-09-30.md:74`、`:104`、`:112`）。本次没有亲自操作浏览器。
- **明确创建且不读取本地目录/直接访问 GitHub：已证实。** 预检前源请求增量为 0、仅明确点击创建后才采集合成 fixture，记录在验收文件 `:82`；fixture 结果未通过 mock 指标流水线（`:54`、`:56`）。浏览器资源来自同源 API 封装（`frontend/src/api.js:24`）。

### 计划 52：任务中心、数据仓库与设置诊断

- **任务、仓库级结果、重试/取消和轮询：实现与自动化契约已证实。** `frontend/src/components/WorkspacePanel.vue:421` 加载任务、`:467` 重试、`:483` 取消、`:504` 调度轮询；`frontend/src/workspace.js:1` 定义全部持久状态标签，`:38`、`:42` 定义重试/取消条件。`frontend/test/workspace.test.js:17`、`:36`、`:50` 验证七种状态标签、操作资格、轮询和顺序。
- **七种任务状态在真实 UI 均可复现：证据不足。** 真实浏览器记录证明空态、成功、部分失败、失败/重试（阶段记录 `:82`、`:94`、`:96`、`:111`）；EXE 证明成功状态（`:137`）。自动测试证明状态映射和后端任务机制，但现存运行记录没有展示真实页面在 `running`、`interrupted`、`cancelled` 三种状态下的最终渲染。因此计划 `docs/stage2_local_studio.md:189` 的“均可复现”不能仅用状态标签单测视作视觉验收。
- **资料库 `/api/v1/runs`、搜索、月份选择和看板跳转：已证实。** 工作台明确以 `/api/v1/runs` 为来源（`WorkspacePanel.vue:216`）；数据汇总/过滤单测在 `frontend/test/workspace.test.js:64`；真实运行列表刷新保留、月份选择变两行再复位、桌面/窄屏表格滚动见阶段记录 `:92`、`:96`、`:106`、`:107`、`:109`、`:110`。
- **诊断不返回秘密，刷新恢复：已证实。** 后端能力响应字段及脱敏在 `tests/test_control_api.py:180`、`:219`，真实页面 hash 刷新和运行重载证据见 `docs/stage2_local_studio.md:193`、阶段记录 `:92`、`:96`。页面只把主题偏好放在 localStorage；任务由控制 API 重读（`frontend/src/App.vue:732`、`WorkspacePanel.vue:431`）。
- **第一版无任意命令、删除或数据库控制：已证实。** API schema 只接受结构化参数（`control.py:46`、`:49`），不接受任意路径/命令的测试在 `tests/test_control_api.py:362`；诊断仅展示受限事实的测试在 `:180`。

### 计划 53：单端口本地应用启动器

- **生产资源、SPA 回退、查询 API/控制 API 共用一端口：已证实。** `src/project_health/local_app.py:53`、`:70` 构造 app，`:133` 挂载静态资源，`:139` 注入 session 的首页响应，`:155` 实现 SPA route；`:168` 启动服务。真实 loopback 8765 的首页/API/预检记录于 `docs/stage2_local_studio.md:218`。
- **固定 loopback、端口和资源失败保护：已证实。** 绑定/校验实现在 `local_app.py:245`、`:262`；对应端口、坏 host、静态路径和资源失败测试在 `tests/test_local_app.py:188`、`:209`、`:242`，重复实例及 CLI 测试在 `tests/test_unified_cli.py:577`、`:594`、`:613`。
- **自动打开、`--no-open`、静态资源、控制 session、安全错误：已证实。** `tests/test_local_app.py:66`、`:114`、`:260`、`:329` 和 `tests/test_unified_cli.py:559`、`:577` 覆盖服务与启动选项。真实浏览器服务记录说明 8765 仅 loopback，并在结束后释放（阶段记录 `:80`、`:119`）。
- **退出只影响本启动器、端口释放：已证实但输入信号不完全相同。** 记录证明本轮 Uvicorn lifespan 收尾后 8765 无监听、其他已有服务保持可用（`docs/stage2_local_studio.md:218`）。但该记录明确说 PTY 无法传 Ctrl+C 字节，改用 Windows Ctrl+Break 验证收尾。它支持 graceful shutdown 逻辑，但不能严格证明验收条目 `docs/stage2_local_studio.md:213` 指定的 Ctrl+C 键路径。

### 计划 54：Windows 桌面程序

- **EXE 壳、可选依赖、数据根/资源隔离：实现已证实。** `src/project_health/desktop_app.py:34` 为入口、`:160` 选择项目数据根、`:201` 选择前端资源、`:234` 限定导航源、`:269` 惰性加载 webview、`:372` 启动本地服务；`tests/test_desktop_app.py:32`、`:54`、`:76` 覆盖路径与冻结资源隔离。可选依赖和实际构建配置为 `requirements-desktop.txt`、`packaging/project_health_desktop.spec`、`scripts/build_desktop.ps1`；归档静态检查及最终哈希见阶段记录 `:121`、`:127`。
- **真实默认 native EXE 的预检、明确离线任务、指标/健康度、看板跳转和 X 关闭：已证实。** 最终 EXE 版本/哈希、运行 ID、6 个月 × 13 项结果、两种 health、页面跳转和进程/端口收尾逐项记录在 `docs/experiments/stage2_acceptance_2026-09-30.md:137`、`:139`。输出保留且在忽略目录；不是构建成功替代 GUI。
- **Token、绝对路径、未忽略构建数据：静态/专项证据已证实；没有真实 Token 使用。** 桌面入口安全错误测试见 `tests/test_desktop_app.py:471`；打包文件路径/合成凭据/数据条目扫描结果见阶段记录 `:129`。真实 EXE 任务使用临时合成 fixture，不读取真实 `.env`。
- **`--browser` 页面和提示确认退出：未完成。** 原生提示出现，但 Edge 目标无法由 Computer Use 确认，随后 helper 明确要求停止；页面浏览和提示框正常确认退出均未观察到（阶段记录 `:139`、`:143`）。进程消失和端口释放只证明资源清理，不证明确认路径通过。
- **缺失 WebView2 Runtime 的实际故障路径：未完成。** fake WebView 初始化错误与清理测试在 `tests/test_desktop_app.py:304`、`:321`，但最终记录明确未运行真实缺失 Runtime 场景（阶段记录 `:139`）。
- **原生提示/生命周期实现：源级证据已证实，不替代上述实机门槛。** 惰性导入、安全提示和回退保持服务的代码/测试见 `desktop_app.py:269`、`:291`、`:345` 与 `tests/test_desktop_app.py:199`、`:304`、`:361`。

### 计划 55：集成验收与交付收口

- **全量 Python、编译、CLI、前端测试/构建、扫描与 Git：已证实为先前执行结果。** 阶段记录 `:15` 至 `:27` 逐项记录 `465 passed, 1 skipped, 2 warnings`、编译退出 0、12 条 CLI help、前端 21 项、生产 build、敏感模式扫描、忽略规则和 `git diff --check`。当前审计没有重跑这些命令。
- **离线“采集 → 标准化 → 指标 → 健康度”：已证实。** `tests/test_offline_github_sample.py:62` 对真实 collector/shared pipeline 做离线测试，精确数据和哈希断言在 `:123`、`:151`、`:177`、`:194`；浏览器端与最终 EXE 端实际显示 API/Vue 结果见阶段记录 `:82`、`:137`。
- **全链路范围与来源边界：已证实。** API 预检不会触发 fixture 资源请求、明确点击才执行（`stage2_acceptance_2026-09-30.md:82`）；浏览器混合失败和只重试失败仓库有真实 API/UI 记录（`:94`）。fixture 固定 loopback、合成凭据和响应形状说明在 `:54`、`:56`。
- **浏览器端窄屏、筛选、刷新、局部表滚动和错误重试：已证实。** 390×844 无整页溢出、选择器/月份过滤、table 自身滚动、1280×720 和 0 console 错误在阶段记录 `:104`–`:113`；刷新保留成功运行、失败仓库重试保留历史见 `:92`、`:94`、`:96`。该证据来自先前子代理实际 UI，不是本次视觉校验。
- **桌面交互与关闭：部分已证实。** EXE 默认 native 全流程与清理通过；回退及故障门槛仍待验收，见计划 54。本项不能据浏览器桌面尺寸或包结构静态扫描整体判定通过。
- **真实 GitHub：外部限制（按原计划处理）。** 计划明确规定只有取得明确授权后才做受控公开仓库采集（`docs/stage2_local_studio.md:250`）。当前验收没有这项授权，因此未发出 GitHub 请求，并已如实记录（阶段验收 `:145`）；它不是可用合成 fixture 伪装的通过项。
- **文档、忽略文件和提交边界：大部分已证实，最终阶段关闭待阻塞门槛。** README、架构、开发、API、采集、前端、桌面和计划状态都已更新；入口见 `README.md:7`、`docs/README.md:10`、`:12`。忽略规则实查覆盖 `build/`、`dist/`、`frontend/dist/`、`node_modules/`（`.gitignore:70`、`:71`、`:74`、`:78`）；当前状态无改动（审计开始前 `git status` 为 `## master`）。`2627cf4` 为现存文档收口提交，但第二阶段最终完成报告仍不能宣称所有门槛通过。

## 跨计划约束审计

| 约束 | 判定 | 证据与边界 |
| --- | --- | --- |
| 保持既有 13 指标及语义 | 已证实（阶段改动范围）；未重算跨后端 parity | 离线测试/API/EXE 均有 13 字段输出证据（`tests/test_offline_github_sample.py:177`；阶段验收 `:82`、`:137`）。本阶段提交没有改指标计算模块；此项证明没有发现本阶段改写公式，不表示本轮重新验证 Python/Spark/Hive 全部 parity。 |
| 保留用户数据、运行、标注、Docker 卷与并行修改 | 已证实为本轮执行边界，无法从最终 Git 单独证明历史上的所有读取/写入 | 验收记录说明仅使用隔离 synthetic root、保留数据、没有读 `.env`/标注/用户数据或执行 Docker/数据库（`stage2_acceptance_2026-09-30.md:5`、`:9`、`:119`、`:145`）；当前 Git 干净。 |
| 只有显式用户操作才采集 | 已证实 | 本地预检纯本地，fixture 请求计数为零；实测只有确认创建后请求资源（`tests/test_offline_github_sample.py:96`、`:123`；阶段验收 `:82`、`:137`）。普通只读 API/`/health` 不启动任务（`tests/test_control_api.py:125`、`:137`）。 |
| Token 不进入 argv、任务文件、响应、日志、截图或提交 | 已证实（自动化和合成运行边界）；没有真实 Token 扫描/运行 | CLI/runner/API 错误脱敏测试见 `tests/test_unified_cli.py:300`、`tests/test_application_jobs.py:549`、`tests/test_control_api.py:383`；归档扫描见验收 `:129`。本轮审计没有读取凭据。 |
| 控制仅限本机单用户，不宣称公网/生产 HA | 已证实 | loopback Host/Origin/session 约束在 `src/project_health/api/control.py:168` 与 `tests/test_control_api.py:682`；app loopback bind 在 `src/project_health/local_app.py:245`；架构声明见 `docs/stage2_local_studio.md:267`。 |
| MySQL、Spark/HDFS、Hive 保持隔离可选；工作台不做启停/授权/导入/迁移 | 已证实为桌面/工作台当前设计；本阶段没有启动这些服务 | 跨计划边界在 `docs/stage2_local_studio.md:268`，桌面文档明确文件分析仍是默认数据路径，不自动导入 MySQL（`docs/windows_desktop.md:63`）。Plan 55 明确没有运行数据库、Hive 或 Docker（阶段验收 `:5`、`:145`）；其服务级运行能力不是本阶段新验收目标。 |
| 每计划开工查 Git、收尾测试并单独提交 | 已证实最终提交序列；开始时检查的历史证据不足 | 当前 HEAD 无未提交改动，计划功能各有独立提交；不能只凭干净状态证明每一次开工前检查的操作过程。 |

## 提交映射

| 小计划 | 已存在的主要提交 |
| --- | --- |
| 46 | `394393e docs: plan stage two local studio` |
| 47 | `b27e622 feat(app): add shared analysis orchestration` |
| 48 | `36043fc feat(cli): add unified project health commands` |
| 49 | `3558ced feat(app): add persistent local job runner` |
| 50 | `831b6c5 feat(api): add protected local control endpoints` |
| 51 | `b3420a2 feat(frontend): add repository analysis wizard` |
| 52 | `34ad942 feat(api): expose local workspace diagnostics`；`2f4cb29 feat(frontend): add task and data workspace` |
| 53 | `db6ae53 feat(app): add single-port local launcher` |
| 跨计划运行根与停机边界修复 | `010fb33 fix(app): isolate instance data and drain active jobs` |
| 离线可复现验收、窄屏修复 | `fb620eb test(app): add reproducible offline source acceptance`；`8b34b49 fix(frontend): keep dashboard filters within narrow screens` |
| 54 | `0669128 feat(desktop): add Windows application shell` |
| 55 当前验收/文档记录 | `2627cf4 docs: record stage two delivery acceptance` |

## 尚未通过的门槛与完成判定

1. **计划 52 页面状态实测补证据：** 用受控 UI fixture 让页面逐一实际呈现 `running`、`interrupted`、`cancelled`，确认状态文案、操作可用性与无 console error。现有逻辑/后端测试仍有效，但不代替这项真实页面证据。
2. **计划 53 Ctrl+C 收尾：** 通过受控终端向本任务启动的应用发送真正的 Ctrl+C，确认 Uvicorn lifespan 完成且端口释放；目前只有 Ctrl+Break 记录。
3. **计划 54/55 `--browser` 页面与提示退出：** 需恢复允许使用的 Computer Use 目标识别后，由子代理检查本地页面并确认原生提示按用户确认正常退出。不得重启/改用其他工具绕过已停止的 helper。
4. **计划 54/55 WebView2 缺失故障：** 在隔离 Windows 环境中真实触发 Runtime 缺失/初始化失败，确认用户看到的说明与浏览器入口及服务收尾。fake 单测不足以通过本门槛。
5. **计划 55 真实 GitHub live：外部授权限制。** 仅当取得原计划要求的明确授权后运行；未获授权时维持当前清楚标注的未做状态，不把离线 fixture 当 live 验收。

**整体完成未被证明。** 核心主路径和绝大多数计划范围已有真实或自动化证据，但 52、53 各有验收证据缺口，54/55 有两项明确未通过的桌面门槛。因此当前 `docs/stage2_local_studio.md` 将 54/55 标为进行中是准确的；不能把当前交付称为第二阶段全部完成。没有发现可从现有代码证据断定的新实现级缺陷，建议先补齐上述可验证门槛，再决定是否更新计划状态。真实 GitHub 采集按原计划属于授权前置条件。

## 本次 Git 核对

- 写报告前：HEAD `2627cf4`，分支 `master`，工作树干净；`docs/stage2_local_studio.md` SHA-256 为 `101073469B17DD171344CA642767508B350B23E8D95542C1B7576F89FBCC70F7`。
- 本报告是唯一新增文件；未修改、暂存或提交其他文件。
- 写入后需运行 `git diff --check` 并检查状态；本报告不把这些检查表述为全项目测试。

## 后续补充审计（2026-09-30）

本节记录原审计之后收到的补验和回归证据。前文 `465 passed`、计划 52 三态缺证据、计划 53 尚无实际 Ctrl+C 路径，以及“没有发现可断定的新实现级缺陷”，均保留为原审计时点的判断，不回写成后续结果。

### 更新后的计划状态

| 计划 | 当前判定 | 更新后的证据结论 |
| --- | --- | --- |
| 52 任务/资料库/诊断 | 实现及自动契约已证实；四种状态的真实页面证据不足 | 后续正确调用 in-app browser 仍因 `Browser is not available: iab` 无法进入页面；`getState()` 返回 `nodeRepl.fetch request failed`。`queued`、`running`、`interrupted`、`cancelled` 均未获得本轮真实页面呈现证据，未创建任务或采集数据。 |
| 53 单端口应用 | C3 真实 Ctrl+C 收尾已通过 | C1 API 返回成功但未 shutdown，不证明信号已送达；C2 有完整 Uvicorn shutdown/端口释放，但暴露 traceback 和 `3221225786` 退出码。修复后 C3 仅向隔离 console 的本轮 helper/app 发送一次真实 Ctrl+C，确认退出 `130`、lifespan 完成、无 traceback/取消异常/绝对 Windows 路径，两个进程退出且端口释放。CLI 修复与测试单独提交 `a13f670`。 |
| 54 Windows 桌面程序 | 默认 native 流程已通过；未完成 | `--browser` 页面/确认退出和 WebView2 Runtime 缺失故障场景仍未验收。归档 EXE 的单个 PYZ 未包含 `project_health.cli`，CLI 源码改动不影响现有 EXE；SHA-256 仍是 `803f2b38ceb853652b2f21b86dd8f879ee0243dba3063d9a60db2667846ad0cd`，无需因本次 CLI 改动重建。 |
| 55 集成验收与交付收口 | 自动回归与本轮文档已同步；待 52/54 真实门槛 | 最新 Python/编译/CLI help 结果见下节。计划 52、54 真实验收通过后再更新最终完成结论；真实 GitHub 采集仍以明确授权为前置条件。 |

### 后续补验与自动回归

- Plan52 的正确 IAB 调用返回 `Browser is not available: iab`，`getState()` 为 `nodeRepl.fetch request failed`；没有截图、任务、采集或用户数据。四个状态仍缺真实页面证据，专项记录为[Plan52 状态补验记录](plan52_task_states_2026-09-30.md)。
- Plan53 的 C1 根因没有足够证据确认。C2 的完整 Uvicorn shutdown 与端口释放证明服务层完成收尾，但旧 CLI 仍打印 traceback 且以 `3221225786` 退出。CLI 修复在 stderr 加入提示行 `Local application stopped by Ctrl+C.` 并返回 `130`；Uvicorn 正常 shutdown 日志也写入 stderr，目标测试 `48 passed`。修复和测试单独提交为 `a13f670 fix(cli): handle local app interruption cleanly`。
- C3 在 Python `3.12.10` / Uvicorn `0.52.4` 上运行 `python -m project_health app --no-open --port 18866`，只做本机只读 HTTP 检查，没有创建任务、采集或改数据。身份/启动时刻门禁通过后，唯一一次 `GenerateConsoleCtrlEvent(CTRL_C_EVENT=0, process_group_id=0)` 返回 true，目标 console 只含本轮 helper/app；应用以 `130` 退出。`Shutting down`、`Application shutdown complete`、`Finished server process` 和 CLI 提示均各出现一次；`Traceback`、`KeyboardInterrupt`、`CancelledError`、绝对 Windows 路径命中均为 0。helper/app 均退出，`18866` 无监听，隔离数据文件数前后为 0 且摘要未变，隔离根无 `.env`。C3 通过，完整轮次与门禁证据见[Plan53 Ctrl+C 验收报告](plan53_ctrlc_2026-09-30.md)。
- 根目录 `python -m pytest -q`：`466 passed`、`1 skipped`、`2 warnings`，`51.03s`。
- `python -m compileall -q src scripts tests`：退出码 `0`。
- 原记录的 12 条 CLI `--help` 命令在临时 `PYTHONPATH=src` 下 `12/12` 通过。当前环境没有安装 src-layout 包；不设置 `PYTHONPATH` 时裸 `python -m project_health --help` 得到 `No module named project_health`。没有安装软件包或修改环境，裸命令不列为通过证据。
- 最终 EXE 只读静态扫描确认单个 PYZ 中无 `project_health.cli` 模块。CLI 源码修复不进入当前 EXE，原默认 native 实测仍引用原归档版本和哈希；静态扫描也不替代待验收的真实 `--browser` 和 WebView2 缺失场景。

### 当前完成门槛

第二阶段整体仍未完成。计划 52 需真实展示 `queued`、`running`、`interrupted`、`cancelled`；计划 53 的 C3 Ctrl+C 门槛已通过。计划 54/55 仍需 `--browser` 页面及确认退出和 WebView2 缺失的真实故障路径。真实 GitHub live 按原授权边界未执行。自动测试、源代码修复和 EXE 默认 native 通过均不替代这些剩余门槛。

## 当前状态补充（2026-10-01）

本节更新 9 月 30 日审计之后的验收状态；上文表格及“尚未通过门槛”保留为审计当日的历史判断，不回写当时事实。

| 计划 | 当前判定 | 最新证据 |
| --- | --- | --- |
| 52 任务中心、数据资料库与诊断 | 已完成验收 | 新增真实页面四态、UI 取消、重启恢复、刷新和 390×844 窄屏记录；错误计数为 0，凭据未配置且 queued worker 未启动，专项证据见[Plan52 报告](plan52_task_states_2026-10-01.md)。 |
| 53 单端口应用 | 已完成验收 | C3 真实 Ctrl+C 关闭、退出码 130 和端口释放的既有专项证据保持有效。 |
| 54 Windows 桌面程序 | 已完成实机验收 | d3f0980 的 WebView2 初始化失败修复、31 项定向测试与独立复核通过。DB5 候选（18,119,852 bytes，SHA-256 `DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5`）native、browser 和 SDK 故障提示路径均通过；SDK `CreateAsync` 返回 FileNotFoundException / HRESULT `0x80070002`，30 秒 readiness timeout 后显示完整提示。用户确认点击“确定”，候选自然以 ExitCode 1 退出；watchdog/tree kill 均未介入。C 于 08:18:46Z 确认已知 candidate PID 38316 和 launcher PID 40540 均已退出、同候选路径进程数为 0、8774 独占绑定成功并释放。点击时间、onefile 子 PID 与父子关系未记录；故障注入不证明系统物理上缺少 Runtime。失败轮次和候选区分见[Plan54 专项报告](plan54_desktop_fallback_2026-10-01.md)及[阶段验收更新](stage2_acceptance_2026-09-30.md#plan54-sdk-confirmed-exit)。 |
| 55 集成验收与交付收口 | 已完成实施与验收 | 源码回归 pytest 474 passed、1 skipped、2 warnings（49.42 秒）；compileall、12 条 CLI help、前端 21 项测试/构建、9 个 PowerShell AST 检查和敏感特征扫描均通过。本轮最终提交记录包含更新后文档集的链接核对结果、Git 差异检查和工作树收尾证据。 |

最终全量 Python 测试在 source commit d3f0980 对应源码执行；后续 b395e4e 是 Plan52 报告/截图提交，没有源代码差异。pytest 使用空隔离 cwd、仓库 pytest.ini、进程级 PYTHONPATH=<repo>;<repo>\src，dotenv 未全局禁用、根 .env 未打开。详细命令和两条依赖弃用 warning 见[Plan55 回归报告](stage2_regression_2026-10-01.md)。

最终补充：Plan54 用户已确认点击完整 SDK timeout 提示中的“确定”。DB5 候选自然以 ExitCode 1 退出，watchdog/tree kill 未介入；C 独立确认 candidate PID 38316、launcher PID 40540 均已退出、候选路径进程数为 0，8774 独占绑定成功并释放。该提示由实际 WebView2 SDK `CreateAsync` 异常触发，readiness timeout 为 30 秒；这不证明系统物理上缺少 Runtime。候选与提示证据记录在 `c186cc0`，用户点击确认补记在 `11332b2`；没有记录点击时刻或 onefile 子 PID/父子关系。此前 watchdog/操作员清理轮次仍作为历史保留，不计作产品自然退出。Plan54 与 Plan55 的实施、验收门槛现均已通过；真实 GitHub 采集仍依明确授权边界未执行。本轮最终提交记录包含更新后文档集的链接核对结果和 Git 收尾证据。详情见[Plan54 阶段验收更新](stage2_acceptance_2026-09-30.md#plan54-sdk-confirmed-exit)和[Plan54 专项报告](plan54_desktop_fallback_2026-10-01.md)。
