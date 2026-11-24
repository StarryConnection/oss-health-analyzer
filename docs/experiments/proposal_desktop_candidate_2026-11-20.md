# 修订版 Windows 候选包 · 2026-11-20

## 763da05 完整空月候选

2026-11-23 从干净源码 `763da05a5c03ed32e0daa7ce4f85dbe0f6fd49e0` 构建，构建编号 `plan61-20261123T073602Z-34f6faa7`。EXE SHA-256 为 `639ff9acfda8a8cf68883bdfc2cd6acfa5febca1b1fa1a905969872a0b06167f`。前端构建和打包均退出 0，并核对实际内嵌的采集、清洗、复用、聚合与覆盖函数及网页字节。[Windows 候选程序](../../dist/windows-proposal-20261123-763da05/ProjectHealthStudio.exe) · [构建身份](../../build/acceptance/ws23/pack-verified2.json)

包内网页在后台 Chrome 同时读取旧版 `sufograph` 和新空月成果。2024-11 的提交数分别显示「缺少指标行」与 0，新结果的零样本 PR 合并率显示空值。宽屏和 390 像素宽度通过，旧运行未生成的可选健康度文件按预期返回 404，其余页面与接口检查通过。服务关闭并释放回环端口。原生实际保存、重启重开及首轮中断续传待验。[浏览器回执](../../build/acceptance/ws23/ui-final/result.json) · [新旧月度截图](../../build/acceptance/ws23/ui-final/wide.png) · [窄屏截图](../../build/acceptance/ws23/ui-final/narrow.png)

最终后端 2,176 项通过，12 项按环境跳过。前端 574 项通过。两轮代码回归定位到复用接口没带上日期证明，修复后定向、整套及真实复采均通过。[后端回归](../../build/acceptance/ws23/full2.txt) · [前端回归](../../build/acceptance/ws23/frontend-763da05.txt) · [五仓在线与实库记录](proposal_monthly_increment_2026-11-23.md#低活动仓库与完整空月复验)

## 5121ef9 提交时间口径候选

2026-11-23 从干净源码 `5121ef99b47aa12223fa41b51ca6ab1d3c4e3418` 构建，构建编号 `plan61-20261123T000936Z-cc1e7cec`。EXE SHA-256 为 `b8754e0feec7253c569a5f6f0508eaca4a2002bb0db7bcb3ea0c277390043aa5`。前端构建和打包均退出 0。对照同一源码核对包内提交时间字段、采集、清洗和固定基期函数及三个网页资源。[Windows 候选程序](../../dist/windows-proposal-20261123-5121ef9/ProjectHealthStudio.exe) · [构建身份](../../build/acceptance/ct23/package-verified.json)

以包内网页和同源后端在后台 Chrome 检查真实响应重放成果。两种口径同时选择时提示差异、比较表隐藏、导出禁用。改为同口径后月度表出现、导出可用，并通过 390 像素宽度检查。旧成果未生成的可选贡献者结构按预期返回 404，其余本次流程无页面或接口错误。浏览器退出 0，测试服务退出并释放端口。Windows 原生实际保存、重启重开、中断续传待验。[浏览器回执](../../build/acceptance/ct23/browser-pack/result.json) · [混选截图](../../build/acceptance/ct23/browser-pack/mixed.png) · [窄屏截图](../../build/acceptance/ct23/browser-pack/matched-narrow.png)

最终回归在干净 `fa25821` 执行。该提交更新两份回归测试，与构建提交的生产源码一致。后端 2,172 项通过、12 项因 Windows 权限或平台条件跳过，前端 574 项通过，均退出 0。两份已有计划、一份未提交测试及两个旧程序的摘要前后相同。[后端结果](../../build/acceptance/ct23/full5.txt) · [前端结果](../../build/acceptance/ct23/frontend-pack.txt) · [保护核对](../../build/acceptance/ct23/protection.json)

## 571bcc3 Issue 关闭时间核对候选

2026-11-22 从干净源码 `571bcc396657cdf6e54a3b4a22a5a98f7f610c4d` 构建。产品版本 `0.10.1`，构建编号 `plan61-20261122T145955Z-c5fee3a3`，EXE SHA-256 为 `ee9eabb027166565f8d800027d85d3fecbed3bfc4dfa715527a469817402ec75`。前端与打包各退出 `0`。包内的关闭时间校验函数与同一提交编译结果一致，评论分页路径得到核对，三个前端资源逐字节比对。构建保留既有 `pycparser.lextab` 和 `pycparser.yacctab` 隐藏导入提示。[候选程序](../../dist/windows-proposal-20261122-571bcc3/ProjectHealthStudio.exe) · [构建回执](../../build/acceptance/it22/package2-verified.json) · [完整日志](../../build/acceptance/it22/package2.log)

干净源码完整后端 2,159 项通过、12 项按平台条件跳过，退出 `0`，保留两条依赖弃用提示。早期运行分别遇到测试脚本搜索路径和子进程编码问题。最终复验显式传入源码根、源码和辅助测试路径，在独立短路径目录启用 UTF-8 模式后通过。后端定向 58 项、前端 573 项通过。[完整后端](../../build/acceptance/it22/f2/results.log) · [前序运行](../../build/acceptance/it22/full2-final/results.log) · [后端定向](../../build/acceptance/it22/target2-final/results.log) · [前端回归](../../build/acceptance/it22/ui2-test.log)

后台 Chrome 使用同一包内前端和对应源码，验证实际 Issue 原值、宽窄显示及 HTML 导出。此包的原生实体窗口、保存及重开待验。[浏览器回执](../../build/acceptance/it22/browser/retry-5/result.json) · [公开 GitHub 复验](proposal_issue_cohorts_2026-11-20.md#公开-github-仓库实测)

## 58dbeee Issue 评论分页修复候选

2026-11-22 从干净源码 `58dbeeed8fe566c7b6d3661a9cb18b2cb45d86ec` 构建。产品版本为 `0.10.1`，构建编号为 `plan61-20261122T095626Z-d4824d01`，EXE SHA-256 为 `bcb84957bb2b62cd77a5b36f0b32254d3045d714970e925714e9d561f92c1fd5`。核对了包内实际编译的评论分页路径及同次构建的三个网页资源。当前按用户选择进行后台核验，原生结果仍按下方实际执行过的版本记录。[修复候选](../../dist/windows-proposal-20261122-58dbeee/ProjectHealthStudio.exe) · [构建回执](../../build/acceptance/it22/package-verified.json)

修复提交的后端完整回归 2,153 项通过，12 项因平台或符号链接权限跳过，两项既有依赖弃用提示已记录。前端 573 项通过。新版候选的实体窗口与文件对话框待验。[全量后端](../../build/acceptance/it22/full/results.log) · [前端结果](../../build/acceptance/it22/ui-test.log)

## 9dfc97c 逐月趋势候选

2026-11-22，从独立干净源码 `9dfc97c2fae5b547c7cc12128bb8b716dc1e1fad` 构建 Windows 候选 `0.10.1`。构建编号为 `plan61-20261121T193549Z-8bd8c77e`，文件为 19,188,192 字节，SHA-256 为 `2fa443f470a296117e97243f6f47fa118563b7677af4ca62afbc4d28427c86a5`。构建器均退出 `0`。包内核对了 PR 合并月、逐月指定来源及评分指标上限模块，三个前端文件与同一次生产构建逐字节一致。构建日志保留两个 `pycparser` 隐藏导入提示。[候选程序](../../dist/windows-proposal-20261122-9dfc97c/ProjectHealthStudio.exe) · [构建身份](../../dist/windows-proposal-20261122-9dfc97c/ProjectHealthStudio.build-info.json) · [包内容核对](../../build/acceptance/pm22/package-final-verified.json)

使用包内前端资源和同一来源提交的本机服务，在 Edge 打开真实资料副本。逐月选择、窗口证据、宽窄页面、快照保存与重开、实际 HTML 下载均通过。来源缺失期间快照核验失败并停用导出，恢复同一来源后可通过核验。浏览器退出 `0`，服务关闭，端口释放，13 个原文件摘要一致。候选 EXE 的实际原生窗口与保存对话框待验。[包内页面回执](../../build/acceptance/pm22/pack-ui-final/result.json) · [窄屏截图](../../build/acceptance/pm22/pack-ui-final/02-october-source-narrow.png)

同一提交的完整后端回归 2,152 项通过，12 项按系统平台或符号链接权限跳过，退出 `0`。前端 573 项通过。前序全量回归曾发现新增指标的数量上限未统一，三个相关失败在 `ee667ba` 修复后通过。最终构建包含该提交。[最终后端回执](../../build/acceptance/pm22/full2/results.log) · [前端回执](../../build/acceptance/pm22/tu2/test.log)

### 原生窗口与逐月快照导入

2026-11-22 使用同哈希的独立 EXE 副本、隔离配置和专用回环端口。原生窗口进入运行比较，经 Windows 文件对话框打开上一轮导出的快照，点击导入后显示三个月的趋势图、月份来源及核验通过。程序保留了原快照编号与创建时间，并为新工作区重新绑定。后台读回验证 15 个来源文件，按实际已保存请求复算后结果逐项相同，8–10 月合并原值为 `null`、`null`、77，原生进程的本机只读接口返回同一 10 月证据。[原生图表](../../build/acceptance/n221/logs/first/01-imported-chart.jpg) · [落盘读回](../../build/acceptance/n221/logs/first/transfer-verified.json)

第一次启动的外部记录脚本在写回执时报参数错误，独立程序已成功启动。随后按实际可执行文件、运行参数、父子进程和端口归属重新取得回执。保存验证期间窗口失去前台，按用户选择转为后台核验。之后观察到测试程序的父、子进程均退出 `0`，本轮端口通过独占绑定检查。原生保存及重启后重开仍待验，本轮未产生导出文件。[进程回执](../../build/acceptance/n221/logs/first/start-recovered.json) · [退出和端口释放](../../build/acceptance/n221/logs/first/exit.json)

## 前序候选

### 2b9a401 候选

从干净源码 `2b9a4017128e380de298f419c66bc79ceeb36f67` 独立构建，产品版本 `0.10.1`，构建编号 `plan61-20261121T062053Z-0061f269`。EXE 为 19,144,857 字节，SHA-256 为 `92b4742917935c72c160f1188771f203ccf3d7b4c9c08d3839461f9956531b5c`。前端和 PyInstaller 均退出 0，核对三个包内前端文件和历史基期、趋势快照、页续传模块。构建日志含既有前端体积和 `pycparser.lextab`、`pycparser.yacctab`、`tzdata` 缺失导入提示。[当前 EXE](../../dist/windows-proposal-20261121-2b9a401/ProjectHealthStudio.exe) · [构建身份](../../dist/windows-proposal-20261121-2b9a401/ProjectHealthStudio.build-info.json) · [包内核对](../../build/acceptance/al22/artifact-verification.json) · [构建日志](../../build/acceptance/al22/desktop-build.log)

使用与包内字节一致的前端在实际 Edge 重跑五个来源复核场景。合成资料的 Windows 实机通过来源变化后拒绝、精确恢复后保存。两个真实公开仓库的成果另走实机 ZIP 保存、工作区切换、恢复、快照导入、HTML 保存及重启按编号复算。在线 Release 续传的实机证据对应下节的 `d30026d`。[包内页面浏览器复验](../../build/acceptance/al22/trend-browser-packaged/results.json) · [原生导出保护](proposal_trend_transfer_2026-11-20.md#新版原生导出复核) · [真实资料原生迁移](proposal_trend_transfer_2026-11-20.md#2026-11-22-公开仓库资料原生迁移)

## d30026d 候选

以干净源码 `d30026d3a79b628b589433b9ba2e3a0ba3cae684` 独立构建。产品版本 `0.10.1`，构建编号 `plan61-20261120T180030Z-5f79b794`，文件 19,143,759 字节，SHA-256 为 `e5ac43ce2c5a26e2d5c923a5d0d637f4ff7e79a1cd8ccc401f99b69d1bc7643e`。前端与 PyInstaller 均退出 0，六个模块入口和三个包内前端资源与产物核对。构建器列出体积提示，以及 `pycparser.lextab`、`pycparser.yacctab`、`tzdata` 缺失导入提示。[新版 EXE](../../dist/windows-proposal-20261121-d30026d/ProjectHealthStudio.exe) · [构建身份](../../dist/windows-proposal-20261121-d30026d/ProjectHealthStudio.build-info.json) · [包内核对](../../build/acceptance/rp21/artifact-verification.json)

在独立工作区导入真实 `sharkdp/hexyl` 的 Release 页中断任务副本。实际原生窗口打开任务中心，勾选续传并重试，得到 22 个月的部分覆盖结果。原 23 页的字节摘要全部匹配，Release 新增的第 2 页对应原有前向地址。看板正常显示，任务的标准化、指标、三个已有模型和三层文件均生成。读取源任务、检查点和成果的核对回执已保存。[勾选续传](../../build/acceptance/rp21/native/03-resume-selected.png) · [任务结果](../../build/acceptance/rp21/native/04-task-result.png) · [实际看板](../../build/acceptance/rp21/native/05-dashboard.png) · [页回执](../../build/acceptance/rp21/native/page-result.json)

原生主界面和启动进程均退出 0，端口 62760 可独占绑定，隔离副本的 34 份输入文件摘要相同。旧 Windows 候选包摘要匹配历史记录。该包实机验收的在线恢复场景为 Release 第 2 页，观察范围包括 22 个部分覆盖的月份。[退出记录](../../build/acceptance/rp21/native/lifecycle.json) · [源文件及端口复核](../../build/acceptance/rp21/native/exit.json)

## 0101452 候选

2026-11-21 从干净源码 `0101452d939974d953136b9e6693101693d9cdf3` 构建，加入与已核对仓库 ID 绑定的 GitHub 提交分页修复。产品版本 `0.10.1`，构建 ID `plan61-20261120T172432Z-dcf4b48e`，文件 19,136,717 字节，SHA-256 为 `9a15523273caef4339a860a0a173a620f9d8161a21561db982e801aca4b2d933`。内嵌分页、采集和来源校验模块已核对。内嵌前端资源与 `540f428` 实际浏览器复验的资源逐字节一致。构建器仍给出 `pycparser.lextab`、`pycparser.yacctab` 的缺失导入提示。[新版 EXE](../../dist/windows-proposal-20261121-0101452/ProjectHealthStudio.exe) · [构建身份](../../dist/windows-proposal-20261121-0101452/ProjectHealthStudio.build-info.json) · [包内资源核对](../../build/acceptance/align21/artifact-verification-010.json)

新版 EXE 在只有评分资料的隔离工作区成功启动，缺少基期来源时拒绝快照导入。实际保存、迁移与重开正向流程由 `540f428` 实机验证。真实 GitHub 复验使用源码运行的应用任务入口。[原生迁移](proposal_trend_transfer_2026-11-20.md#2026-11-21-windows-原生迁移复验) · [真实采集回执](github_page_resume_tasks_2026-11-17.md#2026-11-21-真实小仓库的下游复验)

## 540f428 候选

源码 `540f4287922ea90e2397c314aa529964275df8b0` 的独立干净工作树构建通过。产品版本 `0.10.1`，构建编号 `plan61-20261120T124610Z-2ddd295d`，文件 19,135,671 字节，SHA-256 为 `bb84d13c5e6e5d3e7bfcdab2894ed4cb318336fd639829eb8a1f7ae2db7796c4`。前端和 PyInstaller 各退出 `0`。已核对交付副本、包内前端字节、历史基期模块及快照模块。构建记录仍有 `pycparser.lextab` 和 `pycparser.yacctab` 的缺失导入提示。[ProjectHealthStudio.exe](../../dist/windows-proposal-20261120-540f428/ProjectHealthStudio.exe) · [构建身份](../../dist/windows-proposal-20261120-540f428/ProjectHealthStudio.build-info.json) · [包内核对](../../build/acceptance/hui20/artifact-verification.json) · [构建日志](../../build/acceptance/hui20/desktop-build.log)

实际浏览器加载了与包内逐字节一致的前端，历经预览、修改输入后清除、单仓和双仓评分、快照重开、HTML 导出及缺来源拒绝。宽屏与 390 像素的画面已核对。浏览器和本地服务均退出 `0`，两端口已释放。[预览截图](../../build/acceptance/hui20/browser/pack1/preview-wide.png) · [窄屏重开](../../build/acceptance/hui20/browser/pack1/reopened-mobile.png) · [浏览器日志](../../build/acceptance/hui20/browser/pack1/browser-log.json) · [退出证据](../../build/acceptance/hui20/browser/pack1/exit.json)

同一 EXE 的两个原生进程均正常关闭。使用同一隔离资料验证了实际窗口、重启后快照重开、系统对话框取消保存，以及保存 JSON 和 HTML。已用程序读回文件并核对原始内容。真实来源和在线恢复待验。[原生复验](proposal_native_window_2026-11-20.md#当前候选的原生保存与重开) · [保护核对](../../build/acceptance/hui20/protection-after-package.json)

## 上一候选

源码 `8e980f9a1ebd189deaeeb120c7da21825a0754ec` 修正了桌面保存接口尚未就绪时的快照备份判断。独立干净源码构建完成，仍为版本 `0.10.1`，构建编号 `plan61-20261120T080620Z-7cf0a91b`。EXE 大小 19,117,673 字节，SHA-256 为 `9ebd955090424e26a0eec50774d3cb5413775b7cde8fbe6459fc49113d4d2cd3`。前端构建与 PyInstaller 都退出 `0`，前端复验 565 项通过。已核对交付副本、内嵌前端的全部字节及提交活动、快照、桌面模块。[当前 ProjectHealthStudio.exe](../../dist/windows-proposal-20261120-8e980f9/ProjectHealthStudio.exe) · [构建身份](../../dist/windows-proposal-20261120-8e980f9/ProjectHealthStudio.build-info.json) · [资源核对](../../build/acceptance/nd20b/artifact-verification.json) · [前端复验](../../build/acceptance/tt20/core/frontend-final.log)

实际浏览器使用与当前包内一致的前端资源，模拟桌面保存接口尚未就绪时显示保存不可用提示。清除模拟后，三工作区的下载、导入、重复导入、重开、HTML 导出和缺资料提示均通过。390 像素页面无横向溢出，服务和浏览器均退出 `0`，三个端口已释放。原生窗口及保存对话框待验，源码层的桌面保存入口已通过模拟系统对话框的自动测试。[模拟桌面提示](../../build/acceptance/nd20b/browser1/bridge-unavailable-wide.png) · [窄屏重开](../../build/acceptance/nd20b/browser1/target-reopened-mobile.png) · [最终交互结果](../../build/acceptance/nd20b/browser1/results.json) · [退出复核](../../build/acceptance/nd20b/browser1/exit.json) · [既有文件摘要核对](../../build/acceptance/nd20b/protection-after.json)

随后进行了两次独立 EXE 原生启动复验。已取得启动、无障碍内容和退出证据，实际画面与原生保存待验。[原生启动复验](proposal_native_window_2026-11-20.md)

## 首个候选的构建与复验证据

候选程序包含平均提交间隔、贡献者变化和趋势快照跨工作区恢复。包从独立的干净源码 `a533689719b69d9c34e19bdb860c52203cc1a4d0` 构建。产品版本为 `0.10.1`，构建编号为 `plan61-20261120T075940Z-5c9d3b55`。[ProjectHealthStudio.exe](../../dist/windows-proposal-20261120-a533689/ProjectHealthStudio.exe) · [构建身份](../../dist/windows-proposal-20261120-a533689/ProjectHealthStudio.build-info.json)

EXE 为 19,118,134 字节，SHA-256 为 `85fd3c3180764ca8ab5d412ee30ad53c2b586efe4367299ec305fa8291adebf4`。前端构建和 PyInstaller 均退出 `0`。交付文件与构建输出逐文件核对，包内前端文件比对同一构建产物的字节，包内模块包含提交活动、趋势快照和桌面入口。构建脚本记录了两个缺失的隐藏导入 `pycparser.lextab` 和 `pycparser.yacctab`，运行影响待原生复验确认。[构建日志](../../build/acceptance/nd20/build-console.log) · [包内资源核对](../../build/acceptance/nd20/artifact-verification.json)

用与 EXE 内嵌内容一致的前端资源和同一源码本地服务，实际浏览器复跑三工作区迁移流程。含下载原始快照、恢复资料后导入、重复导入、按原编号重开、HTML 下载和缺来源拒绝。390 像素页面无横向溢出，本地服务和浏览器退出均为 `0`，三个本地端口均已释放。主代理复核了窄屏截图和两组构建资源的摘要。[包内资源浏览器复验](../../build/acceptance/nd20/browser1/results.json) · [窄屏截图](../../build/acceptance/nd20/browser1/target-reopened-mobile.png) · [服务退出](../../build/acceptance/nd20/browser1/exit.json)

候选包已完成构建、完整性核对与包内页面浏览器复验。实际原生进程、原生保存对话框与真实资料使用待验。构建前后核对了两份既有计划、一份既有测试文件和上一候选 EXE 的摘要。[保护基线](../../build/acceptance/nd20/protection-before.json) · [保护复核](../../build/acceptance/nd20/protection-after.json)

## 087d69d 月度评分留存候选

2026-11-22，Windows 候选 `0.10.1` 从独立干净源码 `087d69dea9529cc1483f9a987289a67b091e2c29` 构建，编号为 `plan61-20261121T181835Z-dc70b5e8`。文件共 19,160,599 字节，SHA-256 为 `841fbb147fc6efb117f73c0ede6a1be6cc2ca176e9d9cbfcf11eaf54c99dd9a6`。交付文件与构建文件逐字节一致，包内核对了数据库批次、月度存储、评分接口和 MySQL 连接器模块。三个前端资源与独立构建输出逐字节一致。[ProjectHealthStudio.exe](../../dist/windows-proposal-20261122-087d69d/ProjectHealthStudio.exe) · [构建身份](../../dist/windows-proposal-20261122-087d69d/ProjectHealthStudio.build-info.json) · [包内容核对](../../build/acceptance/pb22/artifact-verification.json)

生产前端与打包程序均退出 0。构建记录保留既有两个 `pycparser` 隐藏导入提示。使用包内一致的前端文件及同一提交的本地服务再次运行 Edge 和临时 MySQL。五仓评分保存、故障回退、重试、仅数据库重开、两个月查询及工作区隔离均通过。已审阅评分和 390 像素查询截图。测试结束时数据库和应用端口均释放。当前候选的 Windows 实际窗口及数据库配置操作待验。[构建日志](../../build/acceptance/pb22/desktop-build.log) · [包内页面实库复验](../../build/acceptance/pb22/mysql-package/result.json) · [评分截图](../../build/acceptance/pb22/mysql-package/03-mysql-reopened-score.png) · [窄屏截图](../../build/acceptance/pb22/mysql-package/04-mysql-history-mobile.png)

从该候选的干净源码再次跑完整后端回归，显式向子进程传入包括测试辅助模块在内的路径及 UTF-8 设置。单次全量运行 2117 项通过、12 项因系统权限或平台跳过，退出 0，两个依赖弃用警告仍有记录。[本轮完整回归](../../build/acceptance/mi22/core/results.log)

## 903f5e5 匿名页续传候选

版本 `0.10.1`，编号 `plan61-20261123T152641Z-32515c8a`。从干净源码 `903f5e51764830364c7d6978b18bb7f4d930d7a1` 构建，前端和 PyInstaller 均退出 0。交付文件与构建文件的 SHA-256 均为 `938a73cf583b9164f36b86a5f5cab7ba0a17d95c1421226355f11567c9107d1f`。已核对包内的提交时间校验、页重放、处理和统计模块及全部三个前端资源。[应用程序](../../dist/windows-proposal-20261123-903f5e5/ProjectHealthStudio.exe) · [构建信息](../../dist/windows-proposal-20261123-903f5e5/ProjectHealthStudio.build-info.json) · [包内核对](../../build/acceptance/pr24-2304/package-verified.json)

使用同一源码和包内提取的资源启动后台测试服务。旧、新两种匿名页成果与一个 24 月大样本均实际读取接口并通过后台 CSV 生成检查。相关端口释放，已有候选和共享改动按记录核对。当前候选的浏览器页面、Windows 交互、原生保存和重启后重开待验。[导出回执](../../build/acceptance/pr24-2304/dashboard-package/result.json) · [保护核对](../../build/acceptance/pr24-2304/protection-after.json)

## 8c67849 合并输出校验候选

版本 `0.10.1`，构建编号 `plan61-20261123T153953Z-42871494`。前端及 PyInstaller 均退出 0，EXE 和交付副本的 SHA-256 均为 `b0980d480fe4149831d8d3ef1b0c30591cda5712f3aecf854d31608044c317a6`。对照干净源码 `8c6784943e89dbad594e9d5c7e143170b1d9b94c` 复核合并输出校验函数及三个前端资源。使用同源服务和包内资源重跑三份 CSV，测试服务正常关闭并释放端口。后端完整回归 2,184 项通过、12 项因环境条件跳过；该次源码的前端树与 576 项已通过的前端树一致。当前候选原生保存、重开以及浏览器操作待验。[应用程序](../../dist/windows-proposal-20261123-8c67849/ProjectHealthStudio.exe) · [构建信息](../../dist/windows-proposal-20261123-8c67849/ProjectHealthStudio.build-info.json) · [包内核对](../../build/acceptance/pr24-2304/bounded-package-verified.json) · [后台导出](../../build/acceptance/pr24-2304/dashboard-bounded-package/result.json)

## baa207d 逐页处理候选

版本 `0.10.1`，构建编号 `plan61-20261123T233716Z-427e9544`。源自干净提交 `baa207d8d5398a16828fe6aecbf569d4a5c5d6de`，前端及 PyInstaller 均退出 0。发布副本 SHA-256 为 `27988c442505a9a84f517d3c09fdf1f21b48e2df0a1ccfe01e1281b7a8b7d693`。逐页读取、Windows 文件共享保护、续传、快照和清洗函数及三个前端资源均已和构建源核对。[应用程序](../../dist/windows-proposal-20261124-baa207d/ProjectHealthStudio.exe) · [构建信息](../../dist/windows-proposal-20261124-baa207d/ProjectHealthStudio.build-info.json) · [包内核对](../../build/acceptance/pc24-0000/package-verified.json)

用同源后台应用和包内提取的前端资源，实读四份看板结果并调用正式 CSV 生成函数。两份 22 个月的旧、新续传结果分别显示各自口径和空的部分覆盖计数。24 个月的大样本和真实 FastAPI 的逐月 CSV 与服务结果一致。原始输入摘要一致，后台服务关闭并释放端口。前端测试 576 项通过，最新版的浏览器交互及 Windows 原生保存和重开继续验收。[后台导出](../../build/acceptance/pc24-0000/dashboard-package/result.json) · [前端回归](../../build/acceptance/pc24-0000/frontend-full.log) · [保护核对](../../build/acceptance/pc24-0000/protection-after.json)

## 3ba0915 分页窗口候选

后台从干净源码 `3ba09150998adb0c52ef5f249ba3d86e02793687` 构建，产品版本 `0.10.1`，构建编号 `plan61-20261124T004642Z-8366f323`，EXE 大小 19,210,353 字节，SHA-256 为 `644aa0094423272d6dd590506ada8b786c36c4d52a156021e12c23fa08063cfb`。前端生产构建及打包均退出 0。核对包内六个采集函数和三个前端文件，与干净源码及对应构建副本一致。交付目录的 EXE 和构建清单逐文件核对摘要。[当前 EXE](../../dist/windows-proposal-20261124-3ba0915/ProjectHealthStudio.exe) · [构建日志](../../build/acceptance/cr24-0840/desktop-build.log) · [包内核对](../../build/acceptance/cr24-0840/package-verified.json)

采集定向 131 项通过。完整回归为后端 2,198 项通过、12 项按符号链接权限和系统条件跳过，前端 576 项通过。首轮定向有一条测试构造的下一页链接带两个页码参数，修正测试输入后重跑通过。当前按后台验收范围执行，桌面窗口及交互待实机复验。[定向记录](../../build/acceptance/cr24-0840/focused-r2.log) · [完整后端](../../build/acceptance/cr24-0840/backend-full.log) · [前端自动测试](../../build/acceptance/cr24-0840/frontend-full.log)

### 2026-11-24 实际看板和离线报告

以交付 EXE 提取的三个前端资源和同提交的后台应用，使用本机无界面 Chrome 及隔离的 Django、FastAPI 数据副本。浏览器实际加载的 JS、CSS 摘要与包内一致。1440 像素看板及 390 像素看板无整页横向溢出。窄屏月表可向右滚动查看末列，截图已查阅。[宽屏](../../build/acceptance/cp24-1515/dashboard-browser-6/dashboard-wide.png) · [窄屏](../../build/acceptance/cp24-1515/dashboard-browser-6/dashboard-narrow.png) · [窄屏月表末列](../../build/acceptance/cp24-1515/dashboard-browser-6/monthly-narrow-last-columns.png)

两仓分别在看板点击下载 CSV 和 HTML，逐仓核对 24 个月、仓库、运行编号、提交时间口径和五项统计值。断开页面网络后，用本地文件打开两份 HTML 并逐项核对月份。仅两个可选贡献者结构接口返回预期 404，其余受检请求无错误，页面无外部请求、无控制台异常。Chrome 和测试脚本退出 0，服务关闭及回环端口释放，数据源摘要一致。[实际下载与离线回执](../../build/acceptance/cp24-1515/dashboard-browser-6/result.json) · [浏览器关闭记录](../../build/acceptance/cp24-1515/dashboard-browser-6/browser.log)

首次浏览器启动超时，核对其专用进程和端口已释放后，改用独立临时浏览器配置。后续按页面实际运行标签、数据行加载完成及报告不同章节复用月份标题的行为修订验收脚本。Windows 实机保存、关闭重启及重开结果继续待验。[首次超时](../../build/acceptance/cp24-1515/dashboard-browser-1.log) · [脚本复验](../../build/acceptance/cp24-1515/dashboard-browser-6.exit)
