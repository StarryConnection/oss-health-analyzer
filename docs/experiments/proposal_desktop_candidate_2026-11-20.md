# 修订版 Windows 候选包 · 2026-11-20

## 当前候选

源码 `8e980f9a1ebd189deaeeb120c7da21825a0754ec` 修正了桌面保存接口尚未就绪时的快照备份判断。独立干净源码构建完成，仍为版本 `0.10.1`，构建编号 `plan61-20261120T080620Z-7cf0a91b`。EXE 大小 19,117,673 字节，SHA-256 为 `9ebd955090424e26a0eec50774d3cb5413775b7cde8fbe6459fc49113d4d2cd3`。前端构建与 PyInstaller 都退出 `0`，前端复验 565 项通过。已核对交付副本、内嵌前端的全部字节及提交活动、快照、桌面模块。[当前 ProjectHealthStudio.exe](../../dist/windows-proposal-20261120-8e980f9/ProjectHealthStudio.exe) · [构建身份](../../dist/windows-proposal-20261120-8e980f9/ProjectHealthStudio.build-info.json) · [资源核对](../../build/acceptance/nd20b/artifact-verification.json) · [前端复验](../../build/acceptance/tt20/core/frontend-final.log)

实际浏览器使用与当前包内一致的前端资源，模拟桌面保存接口尚未就绪时显示保存不可用提示。清除模拟后，三工作区的下载、导入、重复导入、重开、HTML 导出和缺资料提示均通过。390 像素页面无横向溢出，服务和浏览器均退出 `0`，三个端口已释放。原生窗口及保存对话框待验，源码层的桌面保存入口已通过模拟系统对话框的自动测试。[模拟桌面提示](../../build/acceptance/nd20b/browser1/bridge-unavailable-wide.png) · [窄屏重开](../../build/acceptance/nd20b/browser1/target-reopened-mobile.png) · [最终交互结果](../../build/acceptance/nd20b/browser1/results.json) · [退出复核](../../build/acceptance/nd20b/browser1/exit.json) · [既有文件摘要核对](../../build/acceptance/nd20b/protection-after.json)

随后进行了两次独立 EXE 原生启动复验。已取得启动、无障碍内容和退出证据，实际画面与原生保存待验。[原生启动复验](proposal_native_window_2026-11-20.md)

## 首个候选的构建与复验证据

候选程序包含平均提交间隔、贡献者变化和趋势快照跨工作区恢复。包从独立的干净源码 `a533689719b69d9c34e19bdb860c52203cc1a4d0` 构建。产品版本为 `0.10.1`，构建编号为 `plan61-20261120T075940Z-5c9d3b55`。[ProjectHealthStudio.exe](../../dist/windows-proposal-20261120-a533689/ProjectHealthStudio.exe) · [构建身份](../../dist/windows-proposal-20261120-a533689/ProjectHealthStudio.build-info.json)

EXE 为 19,118,134 字节，SHA-256 为 `85fd3c3180764ca8ab5d412ee30ad53c2b586efe4367299ec305fa8291adebf4`。前端构建和 PyInstaller 均退出 `0`。交付文件与构建输出逐文件核对，包内前端文件比对同一构建产物的字节，包内模块包含提交活动、趋势快照和桌面入口。构建脚本记录了两个缺失的隐藏导入 `pycparser.lextab` 和 `pycparser.yacctab`，运行影响待原生复验确认。[构建日志](../../build/acceptance/nd20/build-console.log) · [包内资源核对](../../build/acceptance/nd20/artifact-verification.json)

用与 EXE 内嵌内容一致的前端资源和同一源码本地服务，实际浏览器复跑三工作区迁移流程。含下载原始快照、恢复资料后导入、重复导入、按原编号重开、HTML 下载和缺来源拒绝。390 像素页面无横向溢出，本地服务和浏览器退出均为 `0`，三个本地端口均已释放。主代理复核了窄屏截图和两组构建资源的摘要。[包内资源浏览器复验](../../build/acceptance/nd20/browser1/results.json) · [窄屏截图](../../build/acceptance/nd20/browser1/target-reopened-mobile.png) · [服务退出](../../build/acceptance/nd20/browser1/exit.json)

候选包已完成构建、完整性核对与包内页面浏览器复验。实际原生进程、原生保存对话框与真实资料使用待验。构建前后核对了两份既有计划、一份既有测试文件和上一候选 EXE 的摘要。[保护基线](../../build/acceptance/nd20/protection-before.json) · [保护复核](../../build/acceptance/nd20/protection-after.json)
