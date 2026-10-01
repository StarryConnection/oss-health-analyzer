# 第二阶段交付汇总（2026-10-01）

## 当前结论

本报告汇总 Plans46–55 的当前实现和验收证据。Python 回归源码基线为 d3f0980，前端使用说明修正文案提交为 e988849。计划 52 四态真实页面和计划 53 Ctrl+C 真实收尾已完成。计划 54 的 native 六个月合成任务/看板/正常关闭及新候选 browser 回退确认退出已通过；WebView2 SDK 初始化失败时的安全提示和服务停机已通过，最后的 SDK 故障提示人工确认退出仍未验收：此前旧版关闭后的隔离复验中 Sky inventory 为 0 且没有点击；04:27:22Z 人工协助轮未收到截图或用户确认回报。验收启动器的 watchdog 于 04:39:22Z 结束候选父进程后，操作员按精确路径和启动时间清理残留 QA 子进程；04:42:58Z 候选进程数为 0、8774 可独占绑定。该 QA 超时清理不算自然退出，也不证明用户看到提示，因此计划 54/55 暂不收口。真实 GitHub 采集未执行。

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
| 54 Windows 桌面程序 | SDK 提示确认退出待实机补验 | d3f0980 修复 WebView2 初始化失败后的提示与服务停机，31 项定向测试及独立复核通过。当前候选入口为 dist/windows-stage2-20261001/ProjectHealthStudio.exe，18,119,852 bytes，SHA-256 DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5；旧归档包 dist/windows/ProjectHealthStudio.exe 为 18,118,557 bytes、SHA-256 803F2B38CEB853652B2F21B86DD8F879EE0243DBA3063D9A60DB2667846AD0CD。新候选 native 六个月 job/看板/关闭和 browser 页面/人工确认退出均通过；独立 8774 SDK 故障的真实异常、安全提示与服务停机通过，仍待该提示下自然确认退出。此前旧版关闭后的隔离复验中 Sky inventory 为 0；04:27:22Z 人工协助轮未收到截图或用户确认回报。验收启动器的 watchdog 结束候选父进程后，操作员按精确路径和启动时间清理残留 QA 子进程，04:42:58Z 候选进程数为 0、8774 可独占绑定。该 QA 清理不构成自然退出证据，也不证明用户看到提示；合成分数只验证 fixture 链路。见[阶段验收更新](stage2_acceptance_2026-09-30.md#plan54-candidate-browser-confirmed)及[Plan54 桌面回退与故障报告](plan54_desktop_fallback_2026-10-01.md)。 |
| 55 集成验收与交付收口 | 自动回归通过，交付结论等待 Plan54 | Python、编译、CLI、前端、PowerShell AST 和白名单扫描见[最终回归报告](stage2_regression_2026-10-01.md)；没有以自动检查替代桌面交互验收 |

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

旧归档包 dist/windows/ProjectHealthStudio.exe 与本轮候选 dist/windows-stage2-20261001/ProjectHealthStudio.exe 都是 0.1.0，必须按路径与 SHA-256 区分。旧包为 18,118,557 bytes、SHA-256 803F2B38CEB853652B2F21B86DD8F879EE0243DBA3063D9A60DB2667846AD0CD；当前候选为 18,119,852 bytes、SHA-256 DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5，基于 e988849 前端资源。当前候选的 native 链、browser 页面和提示人工确认退出已通过；SDK 初始化失败提示/服务停机已通过，只有该故障提示下的人工确认退出仍在补验。逐文件输出 hash 和留存证据见[Plan54 桌面回退与故障报告](plan54_desktop_fallback_2026-10-01.md)。

通过最终 SDK 确认退出复验后，桌面候选入口为：

    & '.\dist\windows-stage2-20261001\ProjectHealthStudio.exe'

启动前先退出仍运行的旧 EXE。两版均默认监听 127.0.0.1:8766，默认数据根为 %LOCALAPPDATA%\ProjectHealth，不要同时运行，也不自动迁移用户数据。更细的用户步骤见[Windows 桌面说明](../windows_desktop.md)与[阶段验收更新](stage2_acceptance_2026-09-30.md#plan54-candidate-browser-confirmed)。

### 当前候选唯一待验门槛

- 新候选 native 六个月 synthetic job、看板、输出留存与标题栏正常关闭已通过；job 为 job-20260930t190914413127z-eacd7cec，窗口 2026-03 至 2026-08，13 项指标，baseline-v1/calibrated-v1 各 6 期，五类 fixture 资源各请求一次。末月合成分数 57.33/60.37，页面显示 57.3 预警/60.4 稳定。合成分数只验证链路，不评价真实项目。
- 新候选 browser 使用说明、页面及原生提示人工确认退出已通过。人工点击后候选自然退出、ExitCode=0，watchdog 未介入；退出后精确进程数 0、8774/9235 可独占绑定，Chrome helper 仅被 finally 精确清理，旧进程受保护。
- 真实 WebView2 SDK 故障记录确认 CreateAsync 抛出 FileNotFoundException / HRESULT 0x80070002；30 秒 ready deadline 显示初始化超时说明，提示期间服务已停止且 8774 可独占绑定。该验收不代表系统物理缺少 Runtime。首次 attempt 由 watchdog 清理，不作为用户确认退出证据。
- **唯一未完成项：**同故障配置 SDK 提示的人工确认退出及随后精确验证候选进程退出、8774 释放；最近 SDK 人工协助轮于 04:27:22Z 启动，未收到截图或用户确认回报；验收启动器的 watchdog 结束候选父进程后，操作员按精确路径和启动时间清理残留 QA 子进程后，04:42:58Z 候选进程数为 0、8774 可独占绑定。该 QA 清理不代表产品自然退出，自然确认退出仍未通过。
- 前述通过项与候选路径、hash、运行时钟和截图见[Plan54 阶段验收更新](stage2_acceptance_2026-09-30.md#plan54-candidate-browser-confirmed)及[Plan54 桌面回退与故障报告](plan54_desktop_fallback_2026-10-01.md)；SDK 安全故障证据见[SDK 故障段](stage2_acceptance_2026-09-30.md#plan54-candidate-sdk-fault)。

上述唯一实机确认项通过前，不判定计划 54 或第二阶段整体交付完成。

## 外部与可选链路边界

本轮没有执行真实 GitHub 采集；这仍需明确授权。离线 fixture 使用合成仓库和凭据，不能替代真实 GitHub 外部验收，也不能隐式触发真实采集。没有启动 Docker、数据库或默认 Compose。

MySQL 查询副本与 Hive 校验/只读查询属于既有可选历史链路；它们不替代 curated 文件数据、Plan54 桌面实机证据或本轮回归。[项目状态历史快照](../project_status_2026-09-30.md)概述 MySQL 已验收范围，[Hive 验证记录](hive_validation.md)记录限定本地拓扑与样例边界。GH Archive、定时采集、公网部署和多机 HA 均不作为本轮交付门槛。

## 本轮提交记录

以下列出当前已核对的独立提交。Plan54 实机记录、Windows 指南和六张截图由 B 验收，并由主代理按 8 文件范围提交为 d203d0a；后续 SDK 人工协助复测记录由 B 验收，并由主代理提交为 63e8561。SDK 故障提示下的自然确认退出仍待实机补验。阶段更早的 Plans46–55 实现提交清单保留在[完成审计](stage2_completion_audit_2026-09-30.md)。

| 提交 | 内容 |
| --- | --- |
| 2508a5f | 修复启动时恢复遗留任务 |
| d3f0980 | 修复 WebView2 初始化失败后的安全停机 |
| b395e4e | Plan52 四态页面验收报告与七张截图 |
| e988849 | 修正使用说明的显式重试联网语义 |
| d203d0a | Plan54 实机验收记录、Windows 指南及六张截图（SDK 确认退出仍待验） |
| 63e8561 | SDK 人工协助复测记录；自然确认退出仍未验收 |

当前状态文档由主代理按独立范围整合提交；该提交不关闭 SDK 确认退出未验项。
