# 第二阶段交付汇总（2026-10-01）

## 当前结论

本报告汇总 Plans46–55 的当前实现和验收证据。计划 46–55 的实施与验收均已完成：计划 52 四态真实页面、计划 53 Ctrl+C 真实收尾、计划 54 新候选 native/browser 和 SDK 故障提示确认退出，以及计划 55 最终回归均通过。SDK 故障验收的候选自然以 ExitCode 1 退出，watchdog/tree kill 未介入，用户已确认点击提示中的“确定”，候选路径与 8774 端口释放由 C 独立复核。Python 源码回归基线为 `d3f0980`，前端使用说明文案修正为 `e988849`。此前 watchdog 或操作员强制清理轮次仍作为历史记录保留，不计作自然退出。真实 GitHub 采集未获授权，按既定外部边界未执行；最终文档链接计数、Git 差异检查及工作树收尾证据列于本轮最终提交记录。

## Plans46–55 结果

| 计划 | 当前结果 | 证据 |
| --- | --- | --- |
| 46 范围与验收契约 | 已完成；审计保留一项最初过程证据不足的历史说明 | [实施方案](../stage2_local_studio.md)、[完成审计](stage2_completion_audit_2026-09-30.md) |
| 47 共享应用编排 | 已证实 | 参数校验、本地预检、批次复用、离线真实采集后处理和错误脱敏见[完成审计](stage2_completion_audit_2026-09-30.md) |
| 48 统一 CLI | 已证实 | 子命令与参数、帮助入口和凭据边界见[完成审计](stage2_completion_audit_2026-09-30.md)；当前 12 条帮助命令均退出 0，见[最终回归报告](stage2_regression_2026-10-01.md) |
| 49 持久化任务运行器 | 已证实 | 状态持久化、串行执行、重启恢复、失败集重试和安全取消见[完成审计](stage2_completion_audit_2026-09-30.md) |
| 50 本地控制 API | 已证实 | 默认只读、会话与 Origin/Host 边界、任务操作和生命周期见[完成审计](stage2_completion_audit_2026-09-30.md) |
| 51 Vue 新增分析向导 | 已证实 | 桌面与窄屏页面证据见[阶段验收记录](stage2_acceptance_2026-09-30.md)；e988849 修正说明，明确只有用户创建分析任务或明确重试失败任务才会联网 |
| 52 任务中心、数据资料库与诊断 | 已完成真实页面验收 | queued、running、interrupted、cancelled、取消、重启恢复、刷新及窄屏证据见[Plan52 专项报告](plan52_task_states_2026-10-01.md) |
| 53 单端口应用启动器 | 已完成真实 Ctrl+C 收尾验收 | 实际 Ctrl+C、退出码 130、服务关闭和端口释放见[Plan53 报告](plan53_ctrlc_2026-09-30.md) |
| 54 Windows 桌面程序 | 已完成实机验收 | d3f0980 修复 WebView2 初始化失败后的提示与服务停机，31 项定向测试及独立复核通过。当前 DB5 候选 `dist/windows-stage2-20261001/ProjectHealthStudio.exe` 为 18,119,852 bytes、SHA-256 `DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5`；旧包仍为独立归档。native 六个月 job/看板/关闭、browser 页面/人工确认退出，以及 SDK `CreateAsync` 故障提示和服务停机均通过。用户确认点击完整 SDK timeout 提示中的“确定”；候选自然以 ExitCode 1 退出，watchdog/tree kill 未介入。C 于 08:18:46Z 复核已知 candidate PID 38316 和 launcher PID 40540 均已退出、同候选路径进程数为 0、8774 独占绑定成功并释放。点击时间及 onefile 子 PID/父子关系未记录；错误注入不证明系统物理上缺少 Runtime。见[最终确认验收](stage2_acceptance_2026-09-30.md#plan54-sdk-confirmed-exit)及[Plan54 专项报告](plan54_desktop_fallback_2026-10-01.md)。 |
| 55 集成验收与交付收口 | 已完成实施与验收 | Python、compileall、CLI、前端、PowerShell AST 和敏感特征扫描均通过，具体数值和边界见[最终回归报告](stage2_regression_2026-10-01.md)。本轮仅同步文档；最终提交记录列出更新后文档的链接计数、Git 差异检查与工作树收尾证据。 |

## Plan52：页面状态和结果页面证据

10 月 1 日专项报告证明 queued、running、interrupted、cancelled 的真实任务流和截图；见[Plan52 四态报告](plan52_task_states_2026-10-01.md)。成功、部分失败、失败结果和重试动作来自更早的真实浏览器链路，不能从四态报告或 API/状态映射测试推断。该链路记录于 2026-09-30 的阶段验收报告，页面使用当时源资产基线 8b34b49、CSS index-DyjAa2TW.css 与 JS index-kxklZr_I.js：

| 页面证据 | 实际交互和结果 | 链接 |
| --- | --- | --- |
| success | 创建 job job-20260930t071033370794z-56ddc57c 后，页面显示六个月分析成功并可从数据资料库查看结果 | [成功 job 页面记录](stage2_acceptance_2026-09-30.md#browser-job-success) |
| partial_failure | 页面创建 studio-demo 成功、unavailable 返回 404 的混合任务，job job-20260930t072241720316z-513db3e6 显示部分失败 | [部分失败页面记录](stage2_acceptance_2026-09-30.md#browser-job-partial-failure) |
| retry | 在部分失败任务页面点击重试失败任务后，实际创建新 job job-20260930t072615974024z-e50cc76f | [重试点击记录](stage2_acceptance_2026-09-30.md#browser-job-retry) |
| failed | 新重试 job 在页面历史中以失败 1、成功 0 结束，错误为合成 unavailable 仓库的固定 HTTP 404 | [失败结果页面记录](stage2_acceptance_2026-09-30.md#browser-job-failed) |

阶段验收报告同时记录当时冻结的 CSS/JS 资源、合成 fixture 计数、任务历史和刷新结果；上述结果均来自本地页面的实际交互，不是 API 测试推演。旧报告的逐项浏览器证据保留为 2026-09-30 历史快照；前端资源或后续源码更新不回写其资产身份。
## 自动回归结果

| 检查 | 结果 |
| --- | --- |
| 全量 Python 测试 | 474 passed、1 skipped、2 warnings，49.42 秒，退出码 0；执行于 d3f0980 的 Python 源码 |
| Python 编译 | python -m compileall -q src scripts tests，退出码 0 |
| CLI 帮助 | 统一 CLI 与 desktop 共 12 条 --help，12/12 退出码 0 |
| 前端测试 | UsageGuide 修正后 npm test 为 21 passed、0 failed，退出码 0 |
| 前端生产构建 | 同源 npm run build 退出码 0；Vite 6.4.3 转换 578 个模块；bundle 为 index-D0CVVN8Q.js，SHA-256 为 58bbc6808cd8ba6c80c56ba3010084181c8e4bc14158d76c682ec38a5b6159be；仍有超过 500 kB 的 chunk 提示 |
| PowerShell AST | scripts 与 packaging 两个并列目录共 9 个 .ps1，错误数 0；只解析，没有执行 |
| 最终敏感特征扫描 | 最终文件范围、规则计数、合成测试候选分类和真实秘密数见[最终回归报告](stage2_regression_2026-10-01.md) |
| Git 检查 | 最终工作树 diff check、暂存区 diff check 和生成目录忽略规则见[最终回归报告](stage2_regression_2026-10-01.md) |

Python 回归使用新建的空忽略 cwd、仓库 pytest.ini 和子进程 PYTHONPATH；测试没有全局禁用 dotenv，也没有打开仓库根真实 .env。编译和帮助进程使用 PYTHON_DOTENV_DISABLED=1。测试、编译和帮助命令及退出码在[最终回归报告](stage2_regression_2026-10-01.md)中完整记录。

## 桌面候选、旧包与启动顺序

旧归档包 dist/windows/ProjectHealthStudio.exe 与本轮候选 dist/windows-stage2-20261001/ProjectHealthStudio.exe 都是 0.1.0，必须按路径与 SHA-256 区分。旧包为 18,118,557 bytes、SHA-256 803F2B38CEB853652B2F21B86DD8F879EE0243DBA3063D9A60DB2667846AD0CD；当前候选为 18,119,852 bytes、SHA-256 DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5，基于 e988849 前端资源。当前候选的 native 链、browser 页面与提示人工确认退出均已通过；SDK 初始化失败提示、服务停机、用户确认与自然退出亦已完成。逐文件输出 hash 和留存证据见[Plan54 桌面回退与故障报告](plan54_desktop_fallback_2026-10-01.md)。

本轮 SDK 确认退出复验已通过，验收候选入口为：

    & '.\dist\windows-stage2-20261001\ProjectHealthStudio.exe'

启动前先退出仍运行的旧 EXE。两版均默认监听 127.0.0.1:8766，默认数据根为 %LOCALAPPDATA%\ProjectHealth，不要同时运行，也不自动迁移用户数据。更细的用户步骤见[Windows 桌面说明](../windows_desktop.md)与[阶段验收更新](stage2_acceptance_2026-09-30.md#plan54-candidate-browser-confirmed)。

### Plan54 SDK 故障提示最终验收

- 新候选 native 六个月 synthetic job、看板、输出留存与标题栏正常关闭已通过；job 为 job-20260930t190914413127z-eacd7cec，窗口 2026-03 至 2026-08，13 项指标，baseline-v1/calibrated-v1 各 6 期，五类 fixture 资源各请求一次。末月合成分数 57.33/60.37，页面显示 57.3 预警/60.4 稳定。合成分数只验证链路，不评价真实项目。
- 新候选 browser 使用说明、页面及原生提示人工确认退出已通过。人工点击后候选自然退出、ExitCode=0，watchdog 未介入；退出后精确进程数 0、8774/9235 可独占绑定，Chrome helper 仅被 finally 精确清理，旧进程受保护。
- 此前同 DB5 故障注入轮记录了 `CreateAsync` 抛出 FileNotFoundException / HRESULT `0x80070002`、30 秒 readiness timeout 的完整提示，以及提示出现前服务已停和 8774 可独占绑定。本轮人工确认补验记录完整提示截图与用户点击“确定”，随后候选自然以 ExitCode 1 退出，watchdog/tree kill 均未介入；C 复核了退出后端口释放。
- C 于 `08:18:46Z` 独立复核 candidate PID 38316、launcher PID 40540 均不存在，同候选路径进程数为 0，8774 独占绑定成功并释放，输出捕获完成，候选身份与 DB5 hash 一致。候选/launcher 的启动与结束记录、ExitCode 1 和 wrapper ExitCode 0 分开；onefile 子 PID/父子关系及用户点击具体时刻未记录。
- 本故障注入证明 SDK 初始化失败、用户看到并确认提示、候选自然结束和端口释放；它不证明系统物理上缺少 Runtime。此前 watchdog/操作员清理的尝试继续作为历史失败轮次保留，不计为通过证据。提示图与验收记录见[Plan54 最终确认验收](stage2_acceptance_2026-09-30.md#plan54-sdk-confirmed-exit)；提示/自然退出日志记录在 `c186cc0`，用户点击确认记录在 `11332b2`。

Plan54 和 Plan55 的实施与验收现已完成。真实 GitHub 采集未获授权且未执行，不冒充离线验收结果。最终提交记录收录更新后文档集的链接与锚点计数，以及 Git 差异和工作树收尾证据。

## 外部与可选链路边界

本轮没有执行真实 GitHub 采集；这仍需明确授权。离线 fixture 使用合成仓库和凭据，不能替代真实 GitHub 外部验收，也不能隐式触发真实采集。没有启动 Docker、数据库或默认 Compose。

MySQL 查询副本与 Hive 校验/只读查询属于既有可选历史链路；它们不替代 curated 文件数据、Plan54 桌面实机证据或本轮回归。[项目状态历史快照](../project_status_2026-09-30.md)概述 MySQL 已验收范围，[Hive 验证记录](hive_validation.md)记录限定本地拓扑与样例边界。GH Archive、定时采集、公网部署和多机 HA 均不作为本轮交付门槛。

## 本轮提交记录

以下列出当前已核对的独立提交。d203d0a 与 63e8561 保留此前尚未闭合 SDK 提示确认门槛的历史记录。`c186cc0` 记录了完整提示截图与候选自然 ExitCode 1，当时用户点击确认仍待回报；`11332b2` 补记用户已点击“确定”，由此闭合 Plan54 最终实机门槛。阶段更早的 Plans46–55 实现提交清单保留在[完成审计](stage2_completion_audit_2026-09-30.md)。

| 提交 | 内容 |
| --- | --- |
| 2508a5f | 修复启动时恢复遗留任务 |
| d3f0980 | 修复 WebView2 初始化失败后的安全停机 |
| b395e4e | Plan52 四态页面验收报告与七张截图 |
| e988849 | 修正使用说明的显式重试联网语义 |
| d203d0a | Plan54 实机验收记录、Windows 指南及六张截图（SDK 确认退出仍待验） |
| 63e8561 | SDK 人工协助复测记录；自然确认退出仍未验收 |
| c186cc0 | 完整 SDK timeout 提示截图与候选自然 ExitCode 1 记录；用户点击确认当时待回报 |
| 11332b2 | 补记用户已点击 SDK timeout 提示“确定”，闭合 Plan54 最终实机门槛 |

### 最终文档复核与收口范围

独立子代理已复核更新后的交付文档：21 个白名单文本未发现真实秘密，两个广义赋值候选均为合成测试夹具；14 份 Markdown 的 209 个相对链接无缺失目标或标题/显式 HTML 断锚，另计两个未联网验证的外链。六个指定构建/验收路径均被 Git 忽略，七个指定 source/test 文件相对 `e988849` 无变化，工作树及暂存区差异空白检查通过。

本轮最终提交限定 11 个 Markdown 文件，即八份交付/状态文档与根目录三份规划文档；不包含源码、用户数据、凭据或构建产物。提交后的 Git 状态和最终提交号由完成报告给出。计划 46–55 必要实施与验收已完成，停止开发。
