# 修订版 Windows 候选包 · 2026-11-20

候选程序包含平均提交间隔、贡献者变化和趋势快照跨工作区恢复。包从独立的干净源码 `a533689719b69d9c34e19bdb860c52203cc1a4d0` 构建。产品版本为 `0.10.1`，构建编号为 `plan61-20261120T075940Z-5c9d3b55`。[ProjectHealthStudio.exe](../../dist/windows-proposal-20261120-a533689/ProjectHealthStudio.exe) · [构建身份](../../dist/windows-proposal-20261120-a533689/ProjectHealthStudio.build-info.json)

EXE 为 19,118,134 字节，SHA-256 为 `85fd3c3180764ca8ab5d412ee30ad53c2b586efe4367299ec305fa8291adebf4`。前端构建和 PyInstaller 均退出 `0`。交付文件与构建输出逐文件核对，包内前端文件比对同一构建产物的字节，包内模块包含提交活动、趋势快照和桌面入口。构建脚本记录了两个缺失的隐藏导入 `pycparser.lextab` 和 `pycparser.yacctab`，运行影响待原生复验确认。[构建日志](../../build/acceptance/nd20/build-console.log) · [包内资源核对](../../build/acceptance/nd20/artifact-verification.json)

用与 EXE 内嵌内容一致的前端资源和同一源码本地服务，实际浏览器复跑三工作区迁移流程。含下载原始快照、恢复资料后导入、重复导入、按原编号重开、HTML 下载和缺来源拒绝。390 像素页面无横向溢出，本地服务和浏览器退出均为 `0`，三个本地端口均已释放。主代理复核了窄屏截图和两组构建资源的摘要。[包内资源浏览器复验](../../build/acceptance/nd20/browser1/results.json) · [窄屏截图](../../build/acceptance/nd20/browser1/target-reopened-mobile.png) · [服务退出](../../build/acceptance/nd20/browser1/exit.json)

候选包已完成构建、完整性核对与包内页面浏览器复验。实际原生进程、原生保存对话框与真实资料使用待验。构建前后核对了两份既有计划、一份既有测试文件和上一候选 EXE 的摘要。[保护基线](../../build/acceptance/nd20/protection-before.json) · [保护复核](../../build/acceptance/nd20/protection-after.json)
