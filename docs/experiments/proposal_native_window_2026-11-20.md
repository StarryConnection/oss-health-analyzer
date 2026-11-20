# Windows 候选程序原生启动复验 · 2026-11-20

使用构建 `8e980f9a1ebd189deaeeb120c7da21825a0754ec`，EXE SHA-256 为 `9ebd955090424e26a0eec50774d3cb5413775b7cde8fbe6459fc49113d4d2cd3`。在两份独立目录启动相同摘要的副本。每轮使用隔离的项目根、配置目录和回环端口，并从上一轮的合成资料 ZIP 导入成果及重放快照。未使用真实工作区或凭据。[候选包身份](proposal_desktop_candidate_2026-11-20.md) · [启动脚本](../../build/acceptance/nat20a/run2/run.py)

| 核对项 | 实际结果 |
| --- | --- |
| 启动和窗口 | 两轮枚举到实际候选程序 `Project Health Studio` 的窗口。首次窗口状态采集超时，重新观察时该轮窗口已结束。[首轮启动](../../build/acceptance/nat20a/run1/launch.json) |
| 合成成果读回 | 第二轮窗口的无障碍信息可读到合成工作区看板及一月至四月的数据。窗口图像采集持续返回白色，实际渲染状态仍未知。[第二轮启动](../../build/acceptance/nat20a/run2/launch.json) |
| 页面操作 | 定位「运行比较」时，窗口控制工具返回坐标 `(22734,16281)` 超出 `1268×757` 的窗口尺寸。趋势历史、原生取消及 JSON 和 HTML 保存、重开结果待验。 |
| 退出及端口 | 两轮启动进程的实际退出码均为 `0`。第二轮以 `Alt+F4` 正常关窗。主代理重新核对两个副本的摘要，确认无同一路径的本轮进程，并独占绑定原端口 `62093`、`60181` 后立即释放。[退出记录一](../../build/acceptance/nat20a/run1/exit.json) · [退出记录二](../../build/acceptance/nat20a/run2/exit.json) · [端口与摘要复核](../../build/acceptance/nat20a/main-process-review.json) |

本轮原生证据覆盖了候选程序启动、数据的无障碍可读性和实际退出。窗口显示、原生保存与重开仍保留各自的验收条件。包内资源的浏览器结果见独立记录。[此前浏览器复验](../../build/acceptance/nd20b/browser1/results.json)
