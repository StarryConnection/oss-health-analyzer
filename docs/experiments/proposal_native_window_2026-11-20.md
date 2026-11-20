# Windows 候选程序原生启动复验 · 2026-11-20

## 当前候选的原生保存与重开

实际运行 `540f428` 的 EXE，使用新目录、合成资料和隔离应用配置。进程从同一工作区启动两次。运行比较页成功打开同一基期快照。关闭后启动新进程，按原编号再次打开，应用显示来源摘要和重算结果均一致。[本轮构建](proposal_desktop_candidate_2026-11-20.md) · [启动身份](../../build/acceptance/hui20/native1/launch.json) · [第二次启动](../../build/acceptance/hui20/native1/launch-reopen.json) · [实际趋势图](../../build/acceptance/hui20/native1/trend-reopened.jpg)

| 核对项 | 实际结果 |
| --- | --- |
| 系统窗口与取消 | Windows「另存为」显示 JSON 文件名和格式。取消后应用显示已取消保存，默认目标文件没有写出。[对话框](../../build/acceptance/hui20/native1/json-dialog.jpg) · [取消核对](../../build/acceptance/hui20/native1/cancel-verification.json) |
| 快照保存 | 同一对话框实际保存 10,164 字节 JSON。文件通过快照解码及完整性校验，与该工作区保存的原始文件逐字节一致。[原生保存](../../build/acceptance/hui20/native1/json-saved.jpg) · [内容验证](../../build/acceptance/hui20/native1/content-verification.json) |
| 离线报告 | 使用原生「另存为」保存 15,274 字节 HTML，含 3、4 月结果及复算摘要，与同一合成结果的浏览器导出逐字节一致。[对话框](../../build/acceptance/hui20/native1/html-dialog.jpg) · [原生报告](../../build/acceptance/hui20/native1/profile/fixed-history-trend.html) |
| 进程与端口 | 两次测试进程分别正常关闭，实际退出码均为 `0`。回环端口 `61245` 和 `55087` 均可重新独占绑定。[首次退出](../../build/acceptance/hui20/native1/exit.json) · [重开后退出](../../build/acceptance/hui20/native1/exit-reopen.json) |

首次隔离启动缺少 Windows 保存接口所需的 `HOMEPATH`，程序提示无法打开。第二次启动为测试进程提供隔离的个人目录，补建其 Desktop 和 Documents 子目录，随后取消和保存均通过。实际深色界面中的趋势图例对比度偏低。真实仓库、外部联网及原生跨工作区成功迁移仍待验证。[首次提示](../../build/acceptance/hui20/native1/dialog-first-attempt.jpg)

## 上一候选的启动复验

使用构建 `8e980f9a1ebd189deaeeb120c7da21825a0754ec`，EXE SHA-256 为 `9ebd955090424e26a0eec50774d3cb5413775b7cde8fbe6459fc49113d4d2cd3`。在两份独立目录启动相同摘要的副本。每轮使用隔离的项目根、配置目录和回环端口，并从上一轮的合成资料 ZIP 导入成果及重放快照。未使用真实工作区或凭据。[候选包身份](proposal_desktop_candidate_2026-11-20.md) · [启动脚本](../../build/acceptance/nat20a/run2/run.py)

| 核对项 | 实际结果 |
| --- | --- |
| 启动和窗口 | 两轮枚举到实际候选程序 `Project Health Studio` 的窗口。首次窗口状态采集超时，重新观察时该轮窗口已结束。[首轮启动](../../build/acceptance/nat20a/run1/launch.json) |
| 合成成果读回 | 第二轮窗口的无障碍信息可读到合成工作区看板及一月至四月的数据。窗口图像采集持续返回白色，实际渲染状态仍未知。[第二轮启动](../../build/acceptance/nat20a/run2/launch.json) |
| 页面操作 | 定位「运行比较」时，窗口控制工具返回坐标 `(22734,16281)` 超出 `1268×757` 的窗口尺寸。趋势历史、原生取消及 JSON 和 HTML 保存、重开结果待验。 |
| 退出及端口 | 两轮启动进程的实际退出码均为 `0`。第二轮以 `Alt+F4` 正常关窗。主代理重新核对两个副本的摘要，确认无同一路径的本轮进程，并独占绑定原端口 `62093`、`60181` 后立即释放。[退出记录一](../../build/acceptance/nat20a/run1/exit.json) · [退出记录二](../../build/acceptance/nat20a/run2/exit.json) · [端口与摘要复核](../../build/acceptance/nat20a/main-process-review.json) |

本轮原生证据覆盖了候选程序启动、数据的无障碍可读性和实际退出。窗口显示、原生保存与重开仍保留各自的验收条件。包内资源的浏览器结果见独立记录。[此前浏览器复验](../../build/acceptance/nd20b/browser1/results.json)
