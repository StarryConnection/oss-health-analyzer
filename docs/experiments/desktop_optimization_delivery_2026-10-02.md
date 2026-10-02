# 桌面优化计划 57–60 交付与验收

日期：2026-10-02。开工源码：`6add30b`。

状态：计划57–60的实施、回归与最终EXE原生验收完成。本报告记录实际通过的门槛，也保留首轮工具失败、观察器误报、未取得的历史码和环境限制。Plan56历史结果按原包身份保留。

## 范围与基线

本轮依据[桌面优化路线图](../plans/desktop_optimization_roadmap_2026-10-01.md)，完成已有curated成果的选择、预览、安全导入与查看，补齐工作区状态、版本/构建身份与可重复打包交付。CLI和桌面复用应用服务；保留原始数据、标注、旧包和可选MySQL配置。

开工工作树和暂存区均为空。实际盘点为7个仓库、15个分析运行、59个聚合文件、365,332 bytes，三个旧EXE存在且与Plan56哈希一致。完整保护清单存于`build/acceptance/plan57-60/baseline.json`，中途复核全部不变。本轮未授权联网采集、数据库/集群启停、凭据变更或报告通用导入。

## 验收台账

| 计划 | 当前状态 | 所需证据 |
|---|---|---|
| 57 共享导入服务 | 通过 | 单元/API/CLI测试覆盖四文件白名单、必需文件/身份/月份/模型、整批预检、重复/冲突、复制中源变化/目标变化/取消、提交/manifest失败回滚与清理失败标记；Windows junction及真实跨进程锁已测 |
| 57 桌面与CLI链路 | 通过 | CLI与真实原生均预览7仓库/15运行/59文件/365,332 bytes；确认后导入15，API及Vue刷新；源/两份副本59文件哈希均一致，source marker相同 |
| 58 状态和选择体验 | 通过 | 真实API为15运行/230条运行月度记录，2013-06至2026-07；原生导入刷新及五个月筛选通过；缺可选calibrated、空根、注入失败重试、4个旧响应延迟的快速切换均通过 |
| 58 视觉与响应式 | 通过 | 源码9场景/11图；正式EXE原生宽屏和同源浏览器导入前2图/后3图逐张核看，390px文档/body宽均390，宽表局部滚动；非预期错误0 |
| 59 构建与启动身份 | 通过 | 正式页面0.2.0/92c0115/clean/buildID/SHA均匹配；原生切换、无root重开恢复、显式参数优先、COM回读与真实.lnk启动均通过 |
| 59 生命周期 | 通过 | 显式18766及默认8766冲突清楚提示且安全失败；固定OS句柄验证默认冲突父子1、最后正常关闭父子0；独占绑定确认两个端口释放 |
| 60 自动回归 | Python/前端/脚本与正式构建通过 | 隔离cwd收尾526passed/1skipped/2warnings；前端26测试与生产build；PowerShell5.1/7日志exit0/7和新目录边界fixture通过 |
| 60 最终交付 | 通过 | 最终EXE完整原生链路、快捷方式与关闭；24张原生图/26份日志哈希核对；源59/副本59/旧包3保持不变；文档检查与限定提交收尾 |

## 子代理职责和工具

用户本次确认`gpt-6-luna / max`。后端、前端、桌面/打包子代理各自拥有明确文件范围；主代理协调契约、审查、复核证据并提交。视觉/交互验收由子代理执行。

本会话未列出Browser技能，浏览器验收使用现有Playwright并记录这一原因。原生验收使用已提供的Computer Use运行时；构建、HTTP 200和AX文本均不能单独证明视觉通过。

## 构建、测试和提交记录

后端冻结前定向138 passed，最后原生根junction修正的受影响定向115 passed。桌面/构建身份定向44 passed。最终全量在`build/acceptance/plan57-60/regression-cwd`运行，无环境文件，测试子进程清除项目凭据/查询配置并显式files；`PYTHONPATH`含仓库根与src。命令为`python -m pytest -c <repo>/pytest.ini <repo>/tests -q -rs`，结果**519 passed、1 skipped、2 warnings，59.27秒，exit 0**，日志`build/acceptance/plan57-60/pytest-final.log`。唯一skip为`tests/test_local_app.py:235`：主机不可创建directory symlink；Windows junction测试已实际执行。警告是Starlette TestClient/httpx及anyio BlockingPortal别名弃用。初次收集因只放src而找不到`scripts.serve_offline_github`，仅纠正测试PYTHONPATH后通过，原日志保留。

前端**26/26测试**与同源Vite build通过，JS `index-DwbH9j9z.js` SHA-256 `0fddfaec453bf3578032bc09a73313cbace182dfd99a0c8c7f09543f8acc8389`。Vite提示主chunk为1,262.73 kB，大于500 kB建议值；本轮未加入拆包优化。

脚本实际fixture通过新dist/build父目录创建、越界输出拒绝、已有输出sentinel保护，以及PowerShell 5.1.26100.9444 / 7.6.5 下native stdout/stderr与exit 0/7捕获。

正式构建从干净提交 `92c0115decff1f88c94f6823c7ff647105e413d4` 运行，命令为 `scripts/build_desktop.ps1 -OutputDirectory dist/windows-plan60-20261002 -WorkDirectory build/pyinstaller-plan60-20261002`，包装脚本、npm及PyInstaller均退出0。此提交包含下述三个功能提交和构建前的文档检查点；后续验收文档提交不改变包内源码身份。

| 构建字段 | 本轮实际值 |
|---|---|
| EXE | `dist/windows-plan60-20261002/ProjectHealthStudio.exe` |
| 产品/File version | `0.2.0` |
| 源码 commit / dirty | `92c0115decff1f88c94f6823c7ff647105e413d4` / `false` |
| build id | `plan60-20261001T174345Z-56b87891`（UTC；本地构建日期为10月2日） |
| 文件大小 | 18,176,717 bytes |
| EXE SHA-256 | `bcf937153b68ae1984957f12f64af5385582931a1ddc96bea69f6ed2fedbc2fd` |
| 正式前端 JS | `index-B6iJSgH1.js`，SHA-256 `b35527481976ab28f559bf53d84f0510bb1bff92af718a7a2528c66d3c0163b6` |
| 构建记录 | 同目录 `ProjectHealthStudio.build-info.json`；完整日志与summary在 `build/pyinstaller-plan60-20261002/` |

生产构建清除继承的 `VITE_*` 并显式设置空同源API base，合成外部地址标记未进入包。正式 JS 与先前浏览器验收的源码构建不同，最终 EXE 同源页面另由子代理小范围复验。Vite主chunk 1,262.67 kB的提示仍保留。PyInstaller原始构建日志有 `pycparser.lextab`、`pycparser.yacctab`、`tzdata` 三条hidden-import警告；sidecar的 `missing_hidden_imports` 来自warning文件，只列前两项。`pyinstaller_warning_count=203` 表示该文件非空文本行数，包含说明和跨平台/可选模块信息，不是203个独立运行错误。日志与warning文件均保留，原生运行结果另列，不把构建成功当作无警告。

最终`compileall`覆盖src/tests/scripts，退出0；统一CLI的12条help（含curated-import）及desktop help，共13条全部退出0，记录在`build/acceptance/plan57-60/compile-cli.json`及`desktop-help.log`。两份本轮产品PS1 AST解析错误均0，记录在`scripts-static.json`；ignored原生监视脚本修正后也经AST及真实exit1/0复验。构建前的12份Markdown/124本地链接与限定文本检查是历史检查点，最终检查见下方收尾记录。

已创建三个限定功能提交：`3a6b8a4`（共享导入/控制/CLI与版本身份基础，14文件）、`11594e6`（Vue工作区/状态/标签与生产环境行为，11文件）、`5a700fd`（native chooser/恢复/重开与独立打包，7文件）。测试覆盖的是三者合并后的冻结源码。EXE生成目录与真实数据没有纳入Git。

交付前独立审查另发现测试覆盖需要补强，子代理只新增 `tests/test_desktop_delivery_contract.py`：同批有效成果与三类必需文件缺失、身份冲突时不部分发布；真实ControlRuntime/TestClient的preview→confirm→复制→API清单、权限与票据重放；真实JobStore的queued/running切换门禁及任务终结后恢复。新增7场景独立通过，邻近定向85passed/2warnings；只读审查确认三个缺口关闭。最后一次隔离cwd全量为 **526 passed、1 skipped、2 warnings，66.52秒，exit0**，日志为 `build/acceptance/plan57-60/pytest-closeout.log`，完整执行参数和时间为 `pytest-closeout-summary.json`；skip与两项第三方弃用警告同前。再次compileall(src/tests/scripts)退出0。测试单独提交 `572b892`；产品源码、打包脚本、前端资源与正式EXE均未改变，没有为测试或文档重新构建包。

主代理另在隔离cwd以files后端清除项目/数据库/查询凭据，用同一原始curated源实际运行共享 `curated-import` CLI，目标仅 `build/acceptance/plan57-60/root-review-cli-workspace`。首次preview为ready/can_import=true、7仓库/15运行/59文件/365,332 bytes、copy15/unchanged0/conflict0/invalid0；确认后的CLI envelope为 `status=complete`，其中 `import.status=imported`、imported15/unchanged0/59文件/365,332 bytes。再次preview为copy0/unchanged15。三条命令均exit0；原始59文件与CLI副本59文件逐项比开工baseline均无差异。完整结果为 `root-cli-preview.json`、`root-cli-import.json`、`root-cli-repeat-preview.json`、`root-cli-audit.json`。CLI的preview/import外层与桌面直接服务返回层级不同，比较计数/身份/文件哈希时按同一内部服务结果核对。

## 浏览器子代理验收

复验脚本与结果在`build/acceptance/plan58-ui-20261002/plan58_ui_qa.mjs`、`acceptance.json`。11张截图位于其`screenshots/`，各图SHA及逐图视觉标记保存在JSON。真实数据是源聚合文件的隔离副本；没有模拟native picker/import/switch。

覆盖真实看板、可选calibrated缺失、快速切换、工作区状态/浏览器说明、390px资料库和运行菜单、一次注入503恢复、设置源码模式及空工作区。缺可选模型的真实404与注入503各有一条预期网络/console提示，非预期HTTP/console/pageerror/requestfailed均0。源码身份接口显示null commit/dirty的原因是QA子进程PATH刻意只有Python和Windows目录，没有Git；仅证明未知来源如实显示“源码运行”。主代理在正常Git可达PATH下已核对源码产品0.2.0、开工commit6add30b、dirty=true，最终EXE身份另验。

浏览器harness用SIGTERM结束自身两个服务，PID40020:8778、PID14844:8779，exit_confirmed=true、两端口释放；exit_code=null、signal=SIGTERM。此项是受控测试清理，不能算自然退出0。最终原生正常关闭另列。

## 最终 EXE 原生验收过程

首轮从隔离wrapper启动，onefile父PID42588、子PID38040均为本轮精确EXE路径和启动时间。Sky经刷新与重新初始化均没有返回可选目标窗口（0匹配），没有进行UI交互。中途 `Get-NetTCPConnection` 返回空集，但没有交叉证据足以确认服务自行停止：第二轮同方法的空集与netstat实际监听PID40000不一致，故原始空集只作为查询观察保留。执行子代理保存发现记录，再按路径、PID和启动时间精确清理首轮两进程。wrapper最终exit_code=-1，属于外部测试清理。证据为 `build/acceptance/plan60-native-20261002/logs/window-discovery-attempt.json` 与首轮launch记录；wrapper的false终止标志只描述wrapper自身未发送终止，不能排除外部清理，且首轮未记录子进程独立退出码。

同一包及隔离配置以 `require_escalated` 沙盒外执行方式独立启动后，Sky返回唯一真实窗口并完成空态截图目视核对；netstat确认18766由本轮EXE子PID40000监听，onefile父PID8904。这是验收工具的执行模式，不是软件要求管理员运行或安装。这证明复验可以执行原生流程，但不用于推断工具内部隔离机制。后续就绪用listener PID/进程身份与HTTP交叉核对，收尾用netstat无监听及独占绑定验证，不能以单一端口枚举空集或PID消失代替正常退出证据。

导入前的正式同源Edge页面由前端子代理完成只读验收：真实0-run、空态和设置页身份通过；实际served `index-B6iJSgH1.js` 为1,262,670 bytes且SHA与上述正式bundle一致。capabilities的完整构建字段匹配EXE，`metadata_valid=true`；预期/非预期API、console、page与request错误均0。两张截图已逐张查看并记录SHA，结果在 `build/acceptance/plan60-final-ui-20261002/acceptance-pre-import.json`，浏览器context关闭后服务仍200。子代理额度中断后，于本地12:57重新确认父8904/子40000、实际netstat监听和Sky唯一窗口；未因soft timeout重启。wrapper到达60分钟观察上限后保留句柄继续等待（exit_code=null），不算程序退出。

随后真实Windows folder chooser取消通过；选择原始curated后，预览为7仓库/15运行/59文件、copy15/unchanged0/conflict0/invalid0，缺一个可选calibrated文件明确说明且可继续。实际确认复制15运行后，工作区刷新为230条运行月度记录并显示来源（跨运行月份可能重叠），真实 `/api/v1/runs` 为15；无会话访问控制路由仍被拒绝。原生截图与逐图SHA在 `build/acceptance/plan60-native-20261002/`。主代理独立核59个原始文件、59个原生副本及实际目标curated文件数59，缺失/哈希差异均0；manifest为一个真实导入事件、15 identities/59files，source marker与CLI事件相同，记录于 `root-native-copy-audit.json`。原生子代理修正ignored核对脚本：只排除来源根README（它不在聚合导入白名单，目标仍拒绝README），按dictionary数值正确求和；其独立核对也为15/59/365,332且0差异，不改变包与源码。

最终EXE导入后同源Edge只读复验另通过15运行、13列月度表、2025-01至2025-05五行筛选。390px页面/document/body均为390；宽表内容930px、容器364px、实际scrollLeft566，横向滚动局限在表内。构建字段及实际served JS再次相符；API/console/page/request预期和非预期错误均0。三张截图已实际查看并记录SHA，结果在 `build/acceptance/plan60-final-ui-20261002/acceptance-post-import.json`，关闭的仅是自身headless Edge，服务仍响应。两轮browser没有调用或模拟native bridge，也未写应用数据。原生工作区重开、忙碌锁、快捷方式与正常关闭的独立实测记录如下。

原生窗口另完成 FastAPI 的2024-01至2024-05闭区间筛选，实际显示5行；它与最终同源浏览器使用2025年运行的记录分别保存。随后从真实目录选择器切换到 `workspace-switched` 空工作区，API与资料库均为0运行。新父37168/服务子33460接管18766；旧父8904最终自然exit0。旧子40000的独立退出码未被监视器捕获，保留null，不回填；旧onefile解包清理与新父启动有短暂重叠，不宣称全部旧PID退出后才创建新PID。新服务继续响应，证明它使用自身资源完成重开。切换偏好只含schema与root。

无 `--project-root` 且清除 `PROJECT_HEALTH_HOME` 的下一轮启动，父42924/子9244实际恢复 `workspace-switched`，API与原生资料库均为0。点击标题栏X后，启动wrapper的原始Process.Start句柄记录父exit0，没有signal/force kill；netstat无18766监听，独占绑定并释放通过。旧GetProcessById观察器虽另报告父/子0，但后来发现它只保留Process对象，没有固定操作系统句柄，该双码降为未独立验证，不能替代后文的新监视结果。证据为 `logs/process-exit-no-root-remembered-20261002T054352885Z.json` 与对应launch、截图13，原JSON不回填。此前切换后第一次Alt+F4确认进程退出及端口释放，但ignored monitor的dictionary赋值错误使退出码为null，也保留历史。重开观察器先前的180秒等待超时、数组Count和换行解析错误属于验收辅助脚本，未终止应用，也没有修改冻结产品源码。

显式 `--project-root` 再次打开原15运行工作区，父6128/服务子36244监听18766；已记住的空工作区没有覆盖显式参数。子代理只在该隔离根创建一个本地queued夹具：切换准备卡显示等待1/运行0并禁用“切换并重新打开”；在真实任务中心取消后等待/运行均0、执行器仍未启动，再选择空根时按钮恢复启用，随后取消准备卡保留当前数据根。对应截图14–17与API快照记录这一流程，没有触发GitHub采集。

第二个最终包实例在已有18766监听时显示“本地端口18766已被占用”的原生提示；确认后onefile父12720自然退出1，wrapper未signal或force kill。已有服务子36244继续监听，真实运行API仍为15。证据时间均按原JSON的UTC记录：启动 `2026-10-02T05:56:56.2321188Z`，退出 `05:57:57.4854041Z`，截图18。冲突安全失败不计为正常关闭0，也没有接管或停止已有监听者。

最终快捷方式通过 `Start-Process <实际.lnk>` 启动，父35292/服务子4752使用默认8766，无 `--port` 参数，实际API与原生资料库为15运行；COM回读target、显式root参数、working directory、icon均匹配本轮EXE/工作区。截图19–21核对实际页面及构建身份。私有核验脚本曾误按18766检查而退出1，应用仍在8766正常运行，这不算应用退出或快捷方式失败。

默认8766冲突的首轮ShellExecute启动句柄报父42968退出1，旧GetProcessById对象观察器却报父42968/子6344退出0。原始矛盾保留，不取有利值。主代理审查该脚本，并查核[Microsoft Process参考源码](https://github.com/Microsoft/referencesource/blob/main/System/services/monitoring/system/diagnosticts/Process.cs)与[官方进程句柄说明](https://learn.microsoft.com/en-US/dotnet/api/System.Diagnostics.Process)：对象引用不等同于持有OS句柄，PID消失后的无效查询可能留下默认退出码。这是对脚本和源码的判断，随后实际交叉复验支持该判断。子代理修正ignored监视器，在进程活着时读取Handle，核StartTime与CIM创建时间，等待退出后读码再Dispose；记录 `native_handle_opened=true`，不改旧JSON。

再次用直接ProcessStartInfo/Process.Start且不传port，实际原生提示为“本地端口8766已被占用”（截图23）。固定OS句柄的观察器记录父29172/子28440均自然exit1，父启动句柄独立记录也为1；现有4752监听及15-run API仍正常。该轮作为默认端口冲突的可靠关闭依据。此前no-root、RootA及首轮shortcut-conflict的旧对象观察码均降级；直接启动句柄的父退出码及独立端口释放证据仍按原记录有效。

最终由快捷方式启动的主实例经Alt+F4正常关闭，固定OS句柄并核对创建时间的监视器记录服务子4752于 `2026-10-02T06:20:51.4001658Z`、父35292于 `06:20:51.9050568Z` 观察到exit0，没有signal/force kill。已跟踪进程树身份在退出后消失；最后一次新CIM枚举被拒绝访问，不宣称据此完成整机进程普查。子代理在 `06:30:04Z` 独占绑定8766/18766并释放，主代理另在 `06:36:31Z` 分别独立绑定并立即释放成功，记录为 `build/acceptance/plan57-60/ports-root-final.json`。正常关闭与端口释放分别成立。

取消后的唯一queued夹具按canonical containment、精确job ID和cancelled状态校验后，以LiteralPath非递归删除。清理日志的完整before/after快照比较因PowerShell标量/数组序列化形状检查而未验证，保留这一限制，没有宣称其通过。主代理独立盘点确认目标任务JSON数0，仅保留框架锁；59个curated副本逐项与baseline相同。原始59文件、源根的tracked README及三个旧包仍无差异；源文件总数60，副本总数59，没有导入源README。目标无环境文件或raw/processed/annotations/报告成果副本。`data/reports/runtime/.analysis-0e17bfbcd0ce1f83.lock` 为首轮启动生成的1字节稳定执行租约，单独计数；初次保护脚本将它误算为报告文件的失败记录保留在 `protection-final-first-attempt.json`，核对jobs.py租约实现后仅排除此精确框架锁，最终 `protection-final.json` 通过。

完整原生结果为 [native-acceptance.json](../../build/acceptance/plan60-native-20261002/native-acceptance.json)，SHA-256 `b56cbfea1410bae4164d00c1e9dace8db0cf4e54e79e3a364a98bb819308ccac`。子代理实际查看24张原生截图；主代理独立核对这24图和26日志的大小/SHA均一致，并复核固定句柄exit0/1记录，结果为 `native-evidence-root-review.json`。代表性截图：[原生预览](../../build/acceptance/plan60-native-20261002/screenshots/05-preview-summary.jpg)、[2024年五个月表格](../../build/acceptance/plan60-native-20261002/screenshots/09-fastapi-2024-jan-may-table.jpg)、[快捷方式的15运行工作区](../../build/acceptance/plan60-native-20261002/screenshots/20-shortcut-workspace-identity.jpg)、[默认端口冲突](../../build/acceptance/plan60-native-20261002/screenshots/23-direct-default-port-conflict-8766.jpg)。这些材料保存在本机被Git忽略的验收目录，图像视觉结论由子代理作出。

## 文档与Git收尾

当前源码产品版本及CLI版本为0.2.0；正式EXE/API/页面元数据匹配92c0115的干净构建，随后仅新增7项测试和验收文档，产品代码/脚本/前端资源相对该提交无差异。最终快捷方式四字段由主代理另独立回读，记录为 `shortcut-root-readback.json`。源码模式的Git身份随当前checkout提交变化，正式EXE的来源身份固定为sidecar记录，二者不混用。

功能分三份提交，构建前文档检查点为92c0115，补充测试为572b892，最后交付状态/入口/计划清单集中在本报告所在的文档收尾提交。暂存仅限本轮文件；EXE、workspace和验收材料保持Git忽略。最后文本检查、暂存清单与提交后工作树复核结果存于 `build/acceptance/plan57-60/`。

最后限定12份Markdown的135个本地链接/锚点全部通过；45份本轮变更文本的GitHub凭据形状、私钥头和指定敏感赋值特征扫描只出现两个候选，人工分类均为安全输入变量示例与合成、明确排除的.env夹具，没有发现真实秘密。记录为 `text-check-final.json`，检查不读取真实环境、数据、标注或浏览器profile。两名子代理分别只读复核新用户文档和逐项证据，未发现阻断项；`git diff --check`与最后暂存范围检查通过，Git的LF/CRLF提示仅为行尾转换提示。

## 本轮限制与历史证据

Plan54/55/56的历史验证仍按原日期和包身份保留；本轮只重新验证受影响范围。报告没有纳入第一版导入契约，相应为空时须说明原因。MySQL/Hive是既有可选链路，本轮不启动或迁移它们。
