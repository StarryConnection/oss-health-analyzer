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
