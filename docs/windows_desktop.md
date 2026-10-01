# Windows 桌面版

Windows 桌面版用 pywebview 显示本地工作台，并在同一进程内启动 loopback-only FastAPI 服务。它不需要 Vite 或 Node.js 才能运行；Node.js 只用于开发与构建前端。

## 当前验收候选

2026-10-01 的独立验收候选位于 `dist\windows-stage2-20261001\ProjectHealthStudio.exe`，版本 0.1.0，SHA-256：`DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5`。该候选包含桌面 WebView2 初始化失败安全收尾（提交 `d3f0980`）和使用说明修订（提交 `e988849`）。

原 `dist\windows\ProjectHealthStudio.exe` 是未覆盖的 9 月 30 日旧包；它与候选文件名和版本号相同，但 SHA-256 为 `803F2B38CEB853652B2F21B86DD8F879EE0243DBA3063D9A60DB2667846AD0CD`。两者默认使用同一个 `%LOCALAPPDATA%\ProjectHealth` 数据根。切换前请先正常关闭旧程序，再启动候选，以免两个实例争用默认端口 8766；已保存的数据仍位于原默认数据根。

Plan54 的逐项实机证据、截图 SHA-256 和未完成边界记录在[桌面回退验收记录](experiments/plan54_desktop_fallback_2026-10-01.md)。

## 构建环境

- Windows x64、Python 3.12 和 Node.js/npm。
- 仓库中的 `requirements-desktop.txt` 锁定 pywebview、WebView2 后端所需的 Windows Python 包，以及 PyInstaller 构建工具链。它通过 `requirements.txt` 引入项目运行依赖；该基础文件保留原有版本范围。
- `frontend/package-lock.json` 锁定前端依赖。第一次配置工作区时，`npm ci` 需要能够访问 npm 包源；桌面构建脚本本身不安装依赖、不联网采集数据。
- 运行桌面窗口需要 Windows 上已安装的 Microsoft Edge WebView2 Runtime。程序不会捆绑或自动下载这个系统组件。

在仓库根目录用 PowerShell 配置依赖并构建：

```powershell
python -m venv .venv-desktop
. .\.venv-desktop\Scripts\Activate.ps1
python -m pip install -r requirements-desktop.txt

Push-Location frontend
npm ci
Pop-Location

.\scripts\build_desktop.ps1
```

常规构建脚本默认将单文件程序写到 `dist\windows\ProjectHealthStudio.exe`。前端产物生成到 `frontend\dist`，PyInstaller 工作文件放在 `build\pyinstaller`；这些目录已由 Git 忽略。`--clean` 只清理 PyInstaller 的构建缓存和该工作目录，不触碰用户数据目录。若需要保留当前验收候选，应先确认原目标未被正在运行的实例使用，再使用独立的 dist/work 路径手动构建。

构建脚本只执行本地 `npm run build` 和 `python -m PyInstaller`。它会在构建期间临时将 `VITE_API_BASE_URL` 设为空，使 Vue 使用相对的 `/api/v1` 地址；这样页面与本地服务保持同源。无论构建成功或失败，脚本都会恢复当前 PowerShell 进程原有的环境变量值，不改写 `frontend/.env`。

通常应运行上面的脚本。若手动调用 spec，需先确保 `frontend\dist` 是以同源 API 地址构建的，再从仓库根目录执行：

```powershell
python -m PyInstaller --clean --noconfirm `
  --distpath .\dist\windows `
  --workpath .\build\pyinstaller `
  .\packaging\project_health_desktop.spec
```

spec 会从其所在的 `packaging` 目录定位仓库，不依赖当前目录来解析资源。程序内置前端 `frontend/dist` 和健康度模型配置 `config/health_models.json`；PyInstaller 的 pywebview hook 会另外收集 Windows WebView 后端需要的运行资源。`.env`、用户 `data/`、`.git/`、测试、`node_modules/` 不作为项目数据加入 spec。构建当前验收候选时，使用单独目标目录，例如：

```powershell
python -m PyInstaller --clean --noconfirm `
  --distpath .\dist\windows-stage2-20261001 `
  --workpath .\build\pyinstaller-stage2-20261001 `
  .\packaging\project_health_desktop.spec
```

## 运行与数据目录

启动当前验收候选：

```powershell
& '.\dist\windows-stage2-20261001\ProjectHealthStudio.exe'
```

服务默认绑定 `127.0.0.1:8766`，不会监听局域网地址；默认数据根目录为：

```text
%LOCALAPPDATA%\ProjectHealth
```

任务、原始采集、处理结果、指标与报告保存在该根目录下的 `data\` 中。桌面版不会把这些文件写入 EXE 解包目录。关闭桌面窗口会停止本次启动的本地服务，已有输出会保留。

可用 `PROJECT_HEALTH_HOME` 改变数据根目录，或用 `--project-root` 为单次启动指定目录；命令行参数优先：

```powershell
$env:PROJECT_HEALTH_HOME = 'D:\ProjectHealthData'
& '.\dist\windows-stage2-20261001\ProjectHealthStudio.exe'

# 单次覆盖环境变量指定的目录
& '.\dist\windows-stage2-20261001\ProjectHealthStudio.exe' --project-root 'E:\ProjectHealthWorkspace'
```

可用 `--port` 指定另一个本机端口；程序不会因为端口占用而接管其他进程或自动改端口。

桌面程序也沿用所选数据根 `.env` 或进程环境中的 `API_DATA_BACKEND`；普通工作台建议使用默认 `files`。显式选择 `mysql` 时，新分析仍写入文件，只有完成 MySQL 所需授权并单独导入该数据根的 curated 数据后，MySQL 资料库和看板才会显示新运行，程序不会自动导入。

## GitHub 凭据

看板和已有本地数据不需要 GitHub Token。只有用户在工作台明确启动联网分析时才需要配置 `GITHUB_TOKEN`；Token 不接受命令行参数。程序从启动进程环境读取 Token，也会从所选数据根目录的 `.env` 文件加载 `GITHUB_TOKEN`。使用默认数据根目录时，该文件是 `%LOCALAPPDATA%\ProjectHealth\.env`，不会被打进 EXE。

要为当前 PowerShell 会话临时设置 Token，可使用隐藏输入，然后在退出程序后清除变量：

```powershell
$secret = Read-Host 'GitHub token' -AsSecureString
$env:GITHUB_TOKEN = [System.Net.NetworkCredential]::new('', $secret).Password
try {
  Start-Process -FilePath '.\dist\windows-stage2-20261001\ProjectHealthStudio.exe' -PassThru -Wait | Out-Null
}
finally {
  [Environment]::SetEnvironmentVariable('GITHUB_TOKEN', $null, 'Process')
}
```

如果使用 `.env`，请只放在选定的数据根目录并限制对该文件的访问；不要把 Token 写进仓库、截图、日志或命令行参数。

## WebView2 不可用时

WebView2 Runtime 缺失或初始化失败时，程序会显示原生提示并说明如何启动浏览器模式。也可以显式运行：

```powershell
& '.\dist\windows-stage2-20261001\ProjectHealthStudio.exe' --browser
```

浏览器模式复用相同的本地服务、端口和数据目录，不加载 pywebview。使用完先关闭浏览器页面，再确认原生提示框；确认后程序才停止自己启动的本地服务。

## 验收边界

桌面程序包需要在真实 Windows EXE 上验证启动、健康度模型读取、预检、离线样例任务、页面跳转和关闭收尾。仅有 spec 配置测试或 PyInstaller 构建成功，不代表 WebView2 窗口已完成真实 GUI 验收；真实运行结果应记录在计划 54/55 的验收记录中。

当前候选的原生离线完整链及 `--browser` 实际页面、原生提示确认和自然退出已通过。WebView2 故障路径已有真实 SDK 初始化异常、30 秒安全提示及提示前停服的实机证据。本次人工桌面重试再次显示完整超时提示，候选 EXE Process 句柄自然返回 `ExitCode=1`，watchdog 未介入；但用户随后在本对话明确确认点击了该提示中的“确定”（准确点击 UTC 未记录）；结合候选自然 ExitCode=1 和 watchdog 未介入，本轮 SDK 故障提示确认门通过。完整截图、wrapper 与 EXE 退出码的区别及逐轮清理历史见[Plan54 桌面回退验收记录](experiments/plan54_desktop_fallback_2026-10-01.md)。
