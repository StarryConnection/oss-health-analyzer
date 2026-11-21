# 趋势快照的跨工作区备份与恢复 · 2026-11-20

本项以 `35ac7aa` 为实现基线。在两个隔离合成工作区复现了原先的路径绑定。把字节相同的资料和快照复制到新工作区后，新工作区能够重算出一样的结果，历史列表却为空，按原编号打开返回 404。[复现记录](../../build/acceptance/tt20/baseline1/baseline.log)

## 操作流程

1. 在原工作区备份趋势所用项目的资料 ZIP。进入「运行比较 → 固定历史基期趋势探索」，打开已保存的结果，点击「备份快照 JSON」。
2. 在目标工作区先恢复对应的资料 ZIP。进入趋势历史区，选择刚保存的快照 JSON，再点击「导入趋势快照」。
3. 导入通过后查看原快照编号、创建时间及逐月结果。目标工作区随后可按编号重开并按现有规则保存离线 HTML。

快照 JSON 保存计算请求和冻结的结果。资料 ZIP 带入重算所需的月度成果。将这两个文件一同保留，可以在恢复原资料后重新核对历史结果。

## 导入条件

- 导入先核验文件字段、大小和完整性摘要，再用目标工作区的各项目资料完整重算。只有把快照绑定改为目标标识后且请求和结果逐项匹配，才写入目标工作区。源快照的编号、创建时间与逐月结果都随备份带入，工作区标识和对应摘要按目标重新计算。
- 缺少项目、资料字节有变化或重算结果不一致时，系统提示核对来源并拒绝写入。相同快照再次导入时打开已有结果。相同编号的不同内容会报告冲突。
- 当前快照格式的合法旧文件可以直接选作导入文件。旧版结果若受计算规则变更影响，目标重算必须仍能和原结果匹配。来源不可用的历史快照仍可备份 JSON，导出离线 HTML 沿用来源复核规则。
- 两份文件采用各自的保存与恢复入口。快照导入写入时避免覆盖，重算后的状态仅反映核对时点。摘要用于检测内容变化，基期和真实来源仍需独立验证。

## 验证

定向 29 项通过、1 项因符号链接权限跳过。合成样本走实际控制 API 和资料 ZIP 构建、预览、恢复流程，核对了单项目和多项目的资料字节、原始结果、重复导入、缺少和变动来源、内容篡改、大小限制、会话作用域和编号冲突。桌面保存入口通过模拟系统对话框核对 UTF-8 字节和有效文件限制。[定向日志](../../build/acceptance/tt20/core/targeted.log)

完整后端 2076 项通过，12 项因权限或平台条件跳过。前端 565 项通过，生产构建通过。浏览器最终加载 `index-B6BSAJQo.js`（SHA-256 `9ebe0d97e3415ecca9f60160ab0ed98bb7ee034fd3b6a8a5f495a22c389962f5`）及 `index-COAL66ET.css`（SHA-256 `c51080498aeb53f09c27e3f57c2ea606a893187dbe4e328551e9fc670195eb54`）。[完整后端日志](../../build/acceptance/tt20/core/full.log) · [前端日志](../../build/acceptance/tt20/core/frontend-test.log)

在实际 Chromium 中，源工作区下载的 JSON 和磁盘快照字节一致。目标工作区先通过资料 ZIP 恢复，浏览器随后成功导入、重复导入、按编号打开并下载 HTML，原编号、创建时间、四个月的指标原值均一致。缺来源的第三个工作区提示先恢复资料，历史仍为空。主代理审阅宽屏和 390 像素截图，窄屏页面没有横向溢出。三个本地端口均已释放，浏览器与服务退出码均为 `0`。受检网络仅有预期的可选贡献者结构 404 和缺来源的导入 409，外部请求为零。[导入页面](../../build/acceptance/tt20/browser4/target-import-wide.png) · [窄屏重开](../../build/acceptance/tt20/browser4/target-reopened-mobile.png) · [缺资料提示](../../build/acceptance/tt20/browser4/missing-source-wide.png) · [交互结果](../../build/acceptance/tt20/browser4/results.json) · [退出记录](../../build/acceptance/tt20/browser4/exit.json)

首轮两次实际下载点击失败，已补齐复用保存入口的前端引用。第三轮脚本读取响应体时失败，最终改为核对所下载及落盘文件和页面状态。浏览器联调采用单项目合成输入，多项目由控制 API 自动回归覆盖。原生 EXE 的实际保存对话框与真实用户资料待验。[早期失败记录](../../build/acceptance/tt20/browser2/browser-run.log) · [最终浏览器日志](../../build/acceptance/tt20/browser4/browser-log.json)

## 2026-11-21 Windows 原生迁移复验

`540f428` 候选使用两个新的隔离工作区。源快照的基期资料与评分资料分属两个合成仓库。先通过源窗口保存 JSON，再在资料库勾选两个运行并通过系统对话框保存 ZIP。使用原生目录选择和「切换并重新打开」进入空目标。原窗口退出，新进程打开目标空看板。[源快照](../../build/acceptance/align21/native/source-snapshot.jpg) · [源 ZIP](../../build/acceptance/align21/native/source-archive-preview.jpg) · [切换确认](../../build/acceptance/align21/native/workspace-switch.jpg) · [目标空态](../../build/acceptance/align21/native/target-empty.jpg)

目标原生窗口打开 ZIP，预览为可新增 2 个运行，手动确认后成功恢复。再从同一窗口选择原生保存的快照 JSON，导入并重算通过。10 个成果文件在源、目标和准备基线之间逐字节一致。快照保留原编号、创建时间、基期摘要和逐月结果，更新了目标工作区绑定及快照摘要。关闭后用无工作区参数的同一 EXE 启动，应用记住目标工作区，按原编号重新打开并核对结果一致。[恢复](../../build/acceptance/align21/native/target-archive-restored.jpg) · [快照导入](../../build/acceptance/align21/native/target-snapshot-imported.jpg) · [重启后打开](../../build/acceptance/align21/native/target-reopened-by-id.jpg) · [文件与重算核对](../../build/acceptance/align21/native/verified-transfer.json)

`0101452` 候选另在只有评分仓库的独立工作区实测缺历史基期资料。原生界面提示先恢复来源且历史保持为空，落盘快照为 0。文件对话框中的鼠标定位曾被识别为 WebView2 独立进程；通过对话框内的键盘导航核对选中的测试路径后成功操作。记录的进程均正常退出，三个端口均重新独占绑定。真实用户资料和原生多项目迁移仍未在本轮同样复验。[缺资料提示](../../build/acceptance/align21/native-missing/missing-history-rejected.jpg) · [退出核对](../../build/acceptance/align21/native-lifecycle.json) · [保护核对](../../build/acceptance/align21/protection-after.json)

## 2026-11-21 多项目原生迁移

用 `d30026d` Windows 候选在隔离工作区打开已计算的双项目快照。两个历史基期来源和两个评分结果分属四个合成运行。源窗口通过系统对话框导出同一编号的快照 JSON 和含 20 份成果文件的 ZIP。选择空目录后点击「切换并重新打开」，目标看板显示无运行。目标资料库刚打开时恢复暂不可选，刷新工作区状态后正常。目标窗口选中 ZIP 后预览可新增 4，无冲突，手动确认后四个运行均写入。[源图表](../../build/acceptance/al22/multi02/07-source-save-location.png) · [切换界面](../../build/acceptance/al22/multi02/16-switch.png) · [恢复回执](../../build/acceptance/al22/multi02/22-restored.txt)

通过实际选择器导入快照后，两个项目各显示两个月相反方向的趋势。原编号、创建时间、基期摘要和逐月结果均保持一致，工作区标识和快照摘要绑定到目标。导出 HTML 包含两项目和原基期摘要。关闭再以无工作区参数重启，软件记住目标工作区，支持按原编号重开。源和目标的 20 份成果逐字节一致。源、切换后的目标和重启后的父子进程均退出 0，端口 57184 与 58927 可重新独占绑定。[目标双项目趋势](../../build/acceptance/al22/multi02/25-target-trend.png) · [按编号打开](../../build/acceptance/al22/multi02/28-open-original-id.txt) · [原生 HTML](../../build/acceptance/al22/multi02/multi-trend.html) · [验证摘要](../../build/acceptance/al22/multi02/verified.json)

旧构建在快照已经打开后改变隔离目标的历史基期摘要，服务端重新计算拒绝该基期，但点击 HTML 导出仍弹出系统对话框。验收取消保存，确认原 HTML 摘要相同，并恢复原测试文件字节。深色模式同时可见原图例对比度不足。[服务端拒绝证据](../../build/acceptance/al22/multi02/changed-source.json) · [旧版导出复现](../../build/acceptance/al22/multi02/31-old-stale-save-reproduced.png)

导出前会再次读取保存快照，禁止缓存该请求，并对未保存结果重新执行原计算请求。请求、当前工作区及逐月结果一致后才生成 HTML。首次浏览器脚本绕过导航后没有加载历史列表，随后修正入口和控件定位。最终 Edge 实际通过五个渲染场景，包括有效快照保存、改动基期拒绝、恢复源后再次保存、未保存计算成果的源变化拒绝及恢复后的保存。图表深浅主题跟随系统切换，轴与图例清楚可读。前端 569 项通过，构建成功。可选贡献结构缺失产生一次可解释的 404，所有其它页面检查通过，临时服务退出并释放端口。[浏览器回执](../../build/acceptance/al22/trend-browser04/results.json) · [深色](../../build/acceptance/al22/trend-browser04/01-chart-dark.png) · [浅色](../../build/acceptance/al22/trend-browser04/02-chart-light.png) · [退出核对](../../build/acceptance/al22/trend-browser04/exit.json)

## 新版原生导出复核

`2b9a401` 实机从已迁移的合成快照打开双项目趋势。只在隔离目标的历史摘要尾部追加一个空格后，点击保存显示来源变化提示，未弹出另存为且未写入 HTML。还原摘要的原有字节后点击同一控件，原生对话框保存成功。新旧 HTML 的差别限于四段内嵌 JSON 的键顺序，归一化后整份 HTML 一致。启动进程和界面进程均退出 0，端口 51143 已释放。另用与 EXE 内嵌字节一致的前端在 Edge 通过相同五种交互，端口 51276 已释放。[原生拒绝](../../build/acceptance/al22/native-fix/04-rejected.png) · [原生恢复后保存](../../build/acceptance/al22/native-fix/06-saved.png) · [文件与退出核对](../../build/acceptance/al22/native-fix/verified.json) · [包内前端浏览器复验](../../build/acceptance/al22/trend-browser-packaged/results.json) · [浏览器退出](../../build/acceptance/al22/trend-browser-packaged/exit.json)

## 2026-11-22 公开仓库资料原生迁移

将 `chmln/sd` 和 `sharkdp/hexyl` 的真实公开成果复制到隔离源工作区。用双仓试点配置复算 22 个历史仓库月，核对 2026-01 至 2026-10 的 20 条结果后保存趋势快照。实际 `2b9a401` GUI 导出快照 JSON 和包含两个运行、十个成果文件的 ZIP，使用系统文件夹选择及「切换并重新打开」进入空目标。目标初入资料库时恢复不可选，点击「刷新数据」后可选择归档。预览显示可新增 2 个运行，无冲突或无效项，确认后全部恢复。[样本与口径](proposal_real_cohort_pilot_2026-11-21.md) · [空目标](../../build/acceptance/al22/native-public/11-public-empty.png) · [恢复预览](../../build/acceptance/al22/native-public/12-public-restore-preview.png) · [恢复回执](../../build/acceptance/al22/native-public/13-public-restored.png)

目标导入原 JSON 并重算，实际保存双仓趋势 HTML。关闭后以无工作区参数启动，应用记住目标工作区，输入原编号后可重开。核对快照编号、创建时间、基期摘要及 20 条结果，目标的十个成果文件均与源逐字节一致，原试点资料摘要也一致。初次退出监测超时，切换前重新接入同一对仍存活的进程。源、目标与重启后三对进程均取得退出码 0，端口 61640 与 57449 可重新独占绑定。此验收覆盖已采集公开成果的迁移与复算。[导入后的趋势图](../../build/acceptance/al22/native-public/14-public-trend-imported.png) · [按编号重开](../../build/acceptance/al22/native-public/17-public-reopened-by-id.png) · [实际导出 HTML](../../build/acceptance/al22/native-public/profile/fixed-history-trend-comparison.html) · [文件及进程复核](../../build/acceptance/al22/native-public/verified.json)
