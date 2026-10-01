# Plan54 Windows 桌面回退验收记录（2026-10-01）

## 结论

本轮验收使用候选包 `dist/windows-stage2-20261001/ProjectHealthStudio.exe`，SHA-256 为 `DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5`，大小 18,119,852 字节。它对应 Python 桌面初始化安全收尾提交 `d3f0980` 和使用说明修订提交 `e988849`。未覆盖原 `dist/windows/ProjectHealthStudio.exe`。

原生桌面离线完整链和 `--browser` 回退已通过实机验收。WebView2 故障路径已有真实 SDK 初始化异常、30 秒安全提示画面和提示前停服的实机证据；本次人工桌面重试捕获了完整超时提示，候选 EXE 的 Process 句柄自然返回 `ExitCode=1`，watchdog 未介入。用户随后在本对话明确确认点击了提示中的“确定”；准确点击 UTC 未记录。结合用户确认、完整提示截图、候选自然退出及 watchdog 未介入，本轮 SDK 故障确认门通过。此前 watchdog 或操作员清理的轮次仍不算用户确认或正常退出。

## 包与源码对应

| 项目 | 路径 | 大小 | SHA-256 | 说明 |
| --- | --- | ---: | --- | --- |
| 验收候选 | `dist/windows-stage2-20261001/ProjectHealthStudio.exe` | 18,119,852 B | `DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5` | 版本 0.1.0；对应 `d3f0980` + `e988849` |
| 原运行包 | `dist/windows/ProjectHealthStudio.exe` | 18,118,557 B | `803F2B38CEB853652B2F21B86DD8F879EE0243DBA3063D9A60DB2667846AD0CD` | 9 月 30 日旧包；本轮未覆盖，原运行实例保持不动 |
| 前端 bundle | `frontend/dist/assets/index-D0CVVN8Q.js` | 1,238,797 B | `58BBC6808CD8BA6C80C56BA3010084181C8E4BC14158D76C682EC38A5B6159BE` | 候选包内使用；包含显式重试时联网的说明修订 |

两个 EXE 都是 0.1.0 版本，文件名相同但路径和哈希不同。两者默认数据根均为 `%LOCALAPPDATA%\ProjectHealth`。切换到候选包前，应先正常关闭正在运行的旧包，再启动 `dist/windows-stage2-20261001/ProjectHealthStudio.exe`；现有默认数据会在同一数据根中保留。

## 代码测试与构建

提交 `d3f0980` 的桌面定向测试为 31 项通过；独立代码复核未发现 Timer、`before_show` 初始化线程、关闭清理或停服后提示顺序的阻断问题。提交 `e988849` 后，前端 `npm test` 为 21/21 通过，`npm run build` 成功生成上表所列 bundle。候选 EXE 使用该 `frontend/dist` 及桌面 spec 独立打包。测试与构建只证明代码和产物检查，不替代以下实机交互结果。

## 原生模式：离线分析完整链

**结果：通过。** 使用全新隔离 QA 数据根和端口 8774；没有读取仓库或用户数据根的 `.env`，也没有读取真实 Token。离线 fixture `scripts/serve_offline_github.py` 只绑定 `127.0.0.1:18773`，进程环境仅含合成验收值。验收前检查通过，尚未创建任务时 fixture 请求计数为 0。

在界面明确创建 `fixture/studio-demo` 分析任务，并选择完整的 `2026-03` 至 `2026-08` 六个月后，任务 `job-20260930t190914413127z-eacd7cec` 成功完成，批次 `20260930T190914453121Z`。fixture 实际收到 commits、issues、pull requests、contributors、releases 各 1 次请求。界面显示成功 1、排队/运行 0、失败 0；“在看板查看”按钮实际跳至 `/#dashboard`。

指标文件包含 13 项：`commit_count`、`issue_opened_count`、`issue_closed_count`、`pr_opened_count`、`pr_closed_count`、`pr_merged_count`、`pr_merge_rate`、`active_contributor_count`、`release_count`、`issue_closed_duration_sample_count`、`issue_closed_median_days`、`pr_merged_duration_sample_count`、`pr_merged_median_days`。健康度面板同时显示 `baseline-v1` 与 `calibrated-v1` 两种模型：2026-08 分数分别为 57.33（UI 显示 57.3，预警）和 60.37（UI 显示 60.4，稳定）。六个月明细表、结果卡片和模型状态均来自本轮合成 fixture 数据。

完成后通过窗口 X 正常关闭候选应用；候选进程退出，8774 释放。只停止本轮 fixture 进程，18773 释放；QA 生成文件保留在 Git 忽略目录。以下为运行后文件哈希，仅记录当时产物，没有做“运行前后相同”的断言：

| QA 输出 | SHA-256 |
| --- | --- |
| `data/curated/fixture__studio-demo/20260930T190914453121Z/metrics.jsonl` | `93A217FD2F0E168A02D71F6CC3621E533F030AB8D84112A2316038BC8949FA2A` |
| `data/curated/fixture__studio-demo/20260930T190914453121Z/health.json` | `C8680995292DD5F80547B12365C2B571B5279E7A664ACCC276A7901A12BDE8A6` |
| `data/curated/fixture__studio-demo/20260930T190914453121Z/health-calibrated.json` | `18C9BB89F2B00B522EDA0D37DBAC321130FC6C56E5198AB41F424E2B831EE8B6` |
| `data/processed/fixture__studio-demo/20260930T190914453121Z/manifest.json` | `144758FBC0C9CF0F8943F8A42B4F334954B2A784935BA0C90CA3A3F6CF4638F4` |

## `--browser` 回退

**结果：通过。** 候选以 `--browser` 启动本地服务并通过受控的隔离 Chrome 打开 `http://127.0.0.1:8774/`。临时 `BROWSER` 配置由 Python 标准库识别为 `BackgroundBrowser`；在启动前核对了解析后的参数、隔离 profile 路径与 `127.0.0.1` 目标。页面加载完成，实际点击“使用说明”进入 `/#guide`；该页面显示更新后的“运行前检查不会联网或写任务；明确创建分析任务，或在任务中心明确重试失败任务后，任务才会访问 GitHub”的提示。浏览器采集的 7 个请求均发往本地目标，Console、Log 和失败请求事件均为 0。

候选显示原生提示“浏览器应用运行中”，并说明本地服务在确认前保持运行。受控第二次尝试保留了 launcher 的进程句柄：Sky 在 2026-09-30 19:55:18.985Z 点击“确定”，19:55:20.185Z 观察到候选自然退出，ExitCode 为 0；候选 watchdog 未介入。点击后本地 HTTP 请求被拒绝，netstat 中没有候选监听/进程，8774 和 CDP 端口 9235 的独占绑定均成功。隔离 Chrome PID 24216 由本轮精确身份的 finally 清理；原用户进程 29376/40380 保持运行，未被触碰。

首次页面与提示截图来自同一候选哈希的探索性浏览器尝试；该次 watchdog 清理了候选，所以它们仅作为画面证据，不作为自然退出证据。自然退出结论使用上述第二次受控尝试的日志、进程句柄和端口检查。

## WebView2 SDK 初始化失败

**历史首轮结果：真实 SDK 初始化异常、30 秒安全提示与提示前停服已验证；当时提示确认和自然退出未验证。** 在候选进程环境中将 `WEBVIEW2_BROWSER_EXECUTABLE_FOLDER` 指向本轮 QA 下一个不存在且未创建的目录，并将 `WEBVIEW2_USER_DATA_FOLDER` 指向隔离目录。Microsoft 文档说明该环境变量可覆盖 WebView2 固定版本 Runtime 目录选择，空/缺省配置则按安装 Runtime 搜索；本测试没有检查或声称系统是否安装 Evergreen Runtime。[Microsoft `CoreWebView2Environment.CreateAsync` 文档](https://learn.microsoft.com/en-us/dotnet/api/microsoft.web.webview2.core.corewebview2environment.createasync?view=webview2-dotnet-1.0.3595.46)

候选 stderr 出现实际 SDK 初始化异常：`System.IO.FileNotFoundException`、HRESULT `0x80070002`，发生于 `CoreWebView2Environment.CreateAsync` 并经 WinForms `WebView2.InitCoreWebView2Async` 路径传播；这不是人为抛错或一般应用数据 I/O 错误。应用真实显示了 30 秒安全提示：

> WebView2 桌面视图未能在 30 秒内完成初始化，应用已停止。请稍后重试，或运行 ProjectHealthStudio.exe --browser 使用浏览器应用模式；本程序不会自动下载组件。

提示显示期间，`http://127.0.0.1:8774` 连接被拒绝、netstat 无候选监听，8774 独占绑定成功，证明应用先停了自有服务再显示提示。原 6 分钟观察器在 2026-09-30 20:11:47Z 对本轮 PID 2556/23876 做了超时清理；所以那次不算用户确认退出。

随后先以原候选路径做了隔离确认重试，Sky `list_apps`/`list_windows` 没有返回该候选唯一窗口；进程元信息虽显示候选进程仍在运行，但没有把这当作画面证据，也没有尝试按 HWND/PID 操作。该次候选 PID 29672/38564 经路径和启动时间复核后于 20:29:45Z 精确清理，ExitCode -1 来自强制清理，不是应用自然退出。

最后一次唯一名尝试使用 Git 忽略目录 `build/acceptance/plan54-sdk-sky-target-20261001/ProjectHealthStudio-SDK-QA.exe`。复制前源文件和复制后文件 SHA-256 都核对为 `DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5`。进程级启动器于 `2026-09-30T20:52:48.537Z` 启动候选 PID 39580，参数指向隔离数据根和 8774，并只为该子进程设置缺失 Runtime 路径。当时内联 PowerShell 的 `ProcessStartInfo` 配置为 `UseShellExecute=false`、`CreateNoWindow=true`、默认 `WindowStyle`，没有配置自定义 STARTUPINFO/SW_HIDE；启动器代码没有作为单独的 `.ps1`/`.py` 文件留存，因此这些启动设置无法从 QA 文件独立重放核验，`CreateNoWindow` 本身也不能证明 GUI 窗口隐藏。watchdog 于 `20:52:48.654Z` 开始记录，12 分钟截止时间为 `21:04:48.557Z`。启动后约 1 秒及显式等待 15 秒后各检查一次 Sky inventory，这两次都早于 30 秒期限；最后一次 `list_windows` 在 `20:53:37Z` 之后，晚于期限。三次检查均未返回唯一名候选窗口；只读进程元信息显示子 PID 40072 仍在同一桌面会话且响应中，但这不是视觉或可操作性证据。该目录没有逐次 inventory 时间戳日志。

按要求停止尝试后，候选 PID 39580/40072 于 `2026-09-30T20:55:16.390Z` 按精确路径和启动时间人工清理；`20:55:17.197Z` 的最终核对为候选进程数 0，8774 独占绑定成功。watchdog 没有介入；launcher ExitCode `-1` 来自显式清理，不是原生提示确认后的自然退出。Sky 未返回目标前没有操作任何窗口。故这次仍不能作为提示确认/正常退出证据，Runtime 故障门保持未完成。

旧版关闭后，2026-10-01 又做了两轮隔离补验，均未获得提示确认：

- `build/acceptance/plan54-sdk-final-confirm-20261001-2133z/` 中的 DB5 候选于 `04:15:03.243Z` 启动（PID 11792，子进程 28204）。Sky inventory 在 `04:16:59.137–04:16:59.478Z` 返回 0 个本轮候选 app/window，也没有残留的旧 Project Health Studio 条目。`04:22:30.351Z` 两个同路径候选进程仍在，但 8774 TCP 连接失败；操作员于 `04:23:26.918Z` 精确停止这两个进程，候选句柄 ExitCode `-1`，随后 8774 独占绑定成功。无窗口、截图或确认操作证据。
- 应用户要求再次打开提示后，使用 `build/acceptance/plan54-sdk-assisted-20261001-0425z/launcher.ps1` 启动同一 DB5 包（PID 20424，子进程 28280；`04:27:22.059Z`）。启动器使用正常窗口样式，并仅向候选进程设置缺失 Runtime 路径和隔离数据目录。初始化期限后 `04:29:28.310Z` 检查时两个进程仍在，8774 TCP 连接失败、独占绑定成功。本轮安排等待用户查看并点击提示，至 `04:39:22.059Z` watchdog 截止时未收到截图或确认回报，因此没有 Sky 窗口观察或点击时间记录。验收启动器的 watchdog 于 `04:39:22.770Z` 结束候选父进程，句柄 ExitCode 为 `-1`。`04:40:43Z` 同路径子进程 28280 仍存活，故操作员于 `04:42:57.583Z` 按候选镜像路径和启动时间清理。最终候选进程数为 0，8774 独占绑定成功；这是验收启动器 watchdog 与操作员清理，不代表提示已确认或应用自然退出。

随后进行的第六轮（QA 根标签 `build/acceptance/plan54-sdk-userassist-20261001-0616z`）仍使用同一 DB5 候选。候选父 PID 37960 于 `06:24:09.0057Z` 启动，onefile 子 PID 31804 于 `06:24:09.2915Z` 启动，launcher PID 为 28072，deadline 为 `06:32:09.001Z`。`06:29:04.545Z` 采样时父子进程均存活；8774 TCP 连接失败且独占绑定成功。Sky 快照返回 `apps=[]` 并报浏览器扩展 `nodeRepl.fetch request failed`，没有匹配窗口；用户报告没有看到提示，随后确认 Alt+Tab 中也没有。该 Sky 结果只记录工具状态，不能证明窗口实际不存在。该轮 stderr 确认了 `System.IO.FileNotFoundException`、HRESULT `0x80070002` 和 `CoreWebView2Environment.CreateAsync`；未发现 timeout、30 秒、MessageBox 或 `webview_init_timeout` 文本，因此不能把先前轮次的 30 秒安全提示归到第六轮。

第六轮 watchdog 于 `06:32:09.263Z` 查询进程树时遇到 `Microsoft.Management.Infrastructure.CimException`，随后于 `06:32:09.270Z` 结束父 PID 37960，Process 句柄 ExitCode 为 `-1`、`watchdogIntervened=true`。`06:36:03.111Z` 按子 PID 31804 的候选镜像路径和精确启动时间执行操作员清理；`06:36:03.171Z` launcher 写入终态：本轮候选进程数为 0、8774 独占绑定成功。`07:20:40Z` 的独立复核再次确认父、子和 launcher 均不存在，8774 可独占绑定。用户未看到提示，未发生截图或点击；本轮不是自然 ExitCode 1。

之后首次双击人工入口 `build/acceptance/plan54-sdk-manual-20261001-0636z/START-ON-DESKTOP.cmd`，用户报告命令窗口闪退且等待一分钟仍未出现提示。复核发现 `project-root`、`webview2-user-data`、`tmp`、`localappdata`、`appdata` 五个隔离目录均不存在；旧 launcher 在候选启动和写入 `candidate-run.json`、`timeline.jsonl`、single-use lock 之前于目录检查处退出。该次没有启动 EXE，也没有 SDK UI 证据。随后只在固定忽略 QA 根内创建这五个目录，`PreflightOnly` 以 exit 0 完成；预检未启动 EXE，且没有生成运行 metadata、timeline 或 reservation lock。修订后的双击入口经独立复核通过，要求用已验证的 PowerShell 7/.NET `Process.Kill(bool)` 能力，保留准确进程身份、为输出捕获设有界等待，并只操作本轮候选。随后用户从交互桌面再次启动该入口，本轮运行结果见下文。

用户随后从交互桌面再次启动同一入口，运行的仍是 DB5 候选。候选 Process 身份核对到 `dist/windows-stage2-20261001/ProjectHealthStudio.exe`（SHA-256 `DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5`），候选主进程 PID 38316，launcher PID 40540；候选进程开始时间 `2026-10-01T08:12:40.7401034Z`。本次窗口显示完整 WebView2 30 秒初始化超时提示：标题 `Project Health Studio`，正文说明应用已停止，可使用 `--browser` 重试且不会自动下载组件，并显示“确定”按钮（见[完整提示截图](../assets/acceptance/plan54-candidate-sdk-timeout-prompt-2026-10-01.png)）。本次 stderr 中 `FileNotFoundException`、`0x80070002` 和 `CoreWebView2Environment.CreateAsync` 各出现一次；没有 timeout 字样。截图证明本次提示实际出现，不据此推断特定 SDK 初始化回调。当前记录没有 onefile 子 PID，也没有提示显示时的端口探针，因此不声称逐 PID 核验完整父子树或本次提示期间停服。

候选 Process 句柄于 `2026-10-01T08:13:20.323Z` 自然结束，记录应用 `ExitCode=1`；`watchdogIntervened=false`、没有调用 `Kill(true)`，标准输出和错误捕获均完成。结束后的同路径候选进程计数为 0，8774 独占绑定成功。launcher wrapper 的退出记录为 0；该值属于 wrapper，不是候选 EXE 退出码。用户后来在本对话明确确认点击了截图所示提示中的“确定”，但 timeline 未记录按钮点击时间，因此不写精确点击时刻。结合用户确认及候选自然退出、watchdog 未介入，本轮 SDK 故障确认门通过。当前记录没有 onefile 子 PID，不能声称逐 PID 核验完整父子树；stderr 证明 SDK `CreateAsync` 异常，截图则证明实际显示的是 30 秒 readiness timeout 提示，不能据此推断特定 SDK callback，也不代表系统物理上未安装 Evergreen Runtime。

此前各轮未获得提示确认的结论按各自证据保留。本次人工重试已证明完整超时提示出现，并记录用户确认点击“确定”、候选自然 `ExitCode=1`、watchdog 未介入及 8774 在退出后释放；最终 SDK 故障确认门通过。准确点击 UTC 和 onefile 子 PID 未记录。人工入口仅存在于本机忽略目录，不是干净克隆可直接使用的交付文件。

## 截图证据

以下 7 张图片均对应 DB5 候选（EXE 构建文件时间为 2026-10-01 02:52 +08:00；截图均在此后产生），画面仅含候选界面或本轮隔离合成数据，不含用户项目材料或凭据。Native 使用说明图显示 `e988849` 修订后的文案。旧 SDK 提示截图有裁切；新增完整提示图显示标题、正文和“确定”按钮，但截图本身不能证明按钮已点击。

| 文件 | 内容 | SHA-256 |
| --- | --- | --- |
| [离线任务后的候选看板](../assets/acceptance/plan54-candidate-dashboard-2026-10-01.jpg) | 六个月、两种健康模型与指标卡片 | `29F5BDA70EDE9404546BFA5169AC46BE011AA9D4DC028A202CD492B14B9F11F3` |
| [六个月明细表](../assets/acceptance/plan54-candidate-monthly-table-2026-10-01.jpg) | 2026-03 至 2026-08 的合成指标 | `52C9EFAFBE014033093AF1B759F4D8F12317D5126E83F83769372D4D04AD6693` |
| [候选使用说明页](../assets/acceptance/plan54-candidate-guide-2026-10-01.jpg) | Native WebView 中的更新说明 | `5F335E60806306538CF8D03140B7CDAE7036CFD654DB4467A704B5676F52B5DD` |
| [浏览器回退说明页](../assets/acceptance/plan54-candidate-browser-guide-2026-10-01.png) | 实际浏览器中的帮助页和修订文案；来自探索性尝试 | `BE6CEFE0F7F95039A3515F795051EC5835CD51D1C1CF13EC86EB83B67D4674F8` |
| [浏览器模式原生提示](../assets/acceptance/plan54-candidate-browser-prompt-2026-10-01.jpg) | 候选浏览器模式原生退出提示；生命周期依据见上一节日志 | `86634F1CC60C169310B46F64BFF3401D05A7213695795BEE58BBB287CB9F1528` |
| [SDK 初始化失败提示捕获](../assets/acceptance/plan54-candidate-sdk-init-failure-2026-10-01.jpg) | Native 超时安全提示，画面裁切；不证明确认退出 | `82D160563D997610DD6C21AECCDF4281B240AFB993BF643E603941345EF9C953` |
| [SDK 超时提示完整画面](../assets/acceptance/plan54-candidate-sdk-timeout-prompt-2026-10-01.png) | 本次人工重试捕获的完整标题、正文和“确定”按钮；不单独证明点击 | `BE769D111CA4DAFC289349812A5F69C1B1DE199CFB66E61CE9E17A598C9333C9` |

本地忽略目录 `build/acceptance/plan54-final-*` 留有候选运行日志、进程时间线、受控 fixture 输出和可访问性文本；其中包含仅用于本机复核的信息，不作为公开材料。原 `dist/windows` 和用户 8766 实例均未替换或终止。

未用于本报告 DB5 验收结论的 5 张早期截图已从 `docs/assets/acceptance` 移至忽略目录 `build/acceptance/plan54-legacy-20261001/assets` 留存；其中包括一张 02:25 +08:00 捕获、早于 DB5 构建的空状态图，其他早期图也没有作为当前候选证据。没有删除或覆盖文件。
