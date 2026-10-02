# 桌面应用本地复验流程

用于计划 57–60 的后续本地复验。当前轮的实际结果、包身份和截图见[交付记录](experiments/desktop_optimization_delivery_2026-10-02.md)；本流程本身不表示某次验收已通过。

## 准备独立输出

在 Windows 仓库根目录执行，使用已配置的 Python/桌面依赖和前端依赖。先核对 `git status --short`、未暂存和暂存差异，暂停与本次构建有关的源码修改。为源 curated 白名单文件和旧 EXE 保存路径、大小及 SHA-256；测试只向新的工作区复制。

每轮选择新的 `dist`、`build` 直接子目录。脚本会拒绝已有路径，不删除或覆盖它们：

```powershell
.\scripts\validate_desktop_build_boundaries.ps1
.\scripts\build_desktop.ps1 `
  -OutputDirectory 'dist/windows-local-check1' `
  -WorkDirectory 'build/pyinstaller-local-check1'
```

核对 `build-summary.json` 的 npm/PyInstaller 退出码、环境隔离标记、源码提交/dirty 和警告，以及 EXE 与 `.build-info.json` 的摘要。旧包摘要应不变。首次配置依赖参见[Windows 桌面说明](windows_desktop.md#构建环境)。

## 自动回归

Python 回归在没有环境文件的独立目录运行，并给出绝对源码和 pytest 配置路径：

```powershell
$repoRoot = (Get-Location).Path
$checkRoot = Join-Path $repoRoot 'build/acceptance/local-check1'
New-Item -ItemType Directory -Path $checkRoot -ErrorAction Stop | Out-Null
$oldPythonPath = [Environment]::GetEnvironmentVariable('PYTHONPATH', 'Process')
try {
  $env:PYTHONPATH = @((Join-Path $repoRoot 'src'), $repoRoot) -join [IO.Path]::PathSeparator
  Push-Location $checkRoot
  try {
    python -m pytest -c (Join-Path $repoRoot 'pytest.ini') `
      (Join-Path $repoRoot 'tests') -q -rs
  }
  finally { Pop-Location }
  python -m compileall -q src tests scripts
  python -m project_health --help
  python -m project_health curated-import --help
}
finally {
  [Environment]::SetEnvironmentVariable('PYTHONPATH', $oldPythonPath, 'Process')
}
Push-Location frontend
try { npm test; npm run build }
finally { Pop-Location }
```

记录实际 passed/skipped、跳过原因、警告和退出码。CLI 其他子命令帮助按本轮受影响范围检查；不能以历史数字代替当前回归。

## 真实页面与原生操作

1. 用最终 EXE 显式打开新的空工作区和独立 loopback 端口。空看板的“查看新增分析”和“查看使用说明”都应导航到真实页面。资料库应显示零运行、正确工作区和查询来源。
2. 在资料库打开原生来源选择器，先取消一次，再选择实际 curated 根。截图核对预览的仓库/运行/文件数、数据月份、模型、缺失文件与复制状态。预览前后目标应无成果副本。
3. 确认复制，核对来源记录、API 清单、页面数量/覆盖与源数据一致；打开一个运行，按真实数据月份做闭区间筛选，首尾月份都包含，并检查表格行数。再选同一来源预览，应显示未变更，确认不覆盖文件。`monthly_rows` 是各运行的月度记录总数，跨运行的自然月可能重叠。
4. 选择缺少可选模型的运行，确认基础指标/模型仍可查看，缺失提示可理解；实验、标注评估和 Hive 报告应说明第一版未导入。读取失败应显示重试入口，不当成“没有运行”。
5. 在浏览器或可调整的原生页面检查桌面宽度和 `390 × 844`：整页无横向溢出，运行选项和宽表在各自容器滚动。快速切换两个运行，最终详情必须属于最后选择。人为注入 503 时单独标记注入，撤掉故障后须由真实 API 恢复。
6. 选择另一个工作区并确认切换。记录旧进程退出与旧端口释放、新进程/端口及实际数据根；在旧 onefile 进程退出后继续操作新窗口，确认前端和模型资源可用。无覆盖参数重开时应恢复选择，显式 `--project-root` 和 `PROJECT_HEALTH_HOME` 应优先。
7. 忙任务场景只使用隔离的本地 queued fixture，确认切换被阻止、选择可重试；不要为此触发真实采集。端口冲突以本次已有监听者复验，冲突实例应清楚提示并自然失败，已有监听者继续可用。
8. 正常关闭最终窗口，记录 wrapper 与 EXE 的退出码、是否超时/收到 signal/强制清理；分别核对相关进程消失和端口释放。清理前核对路径、参数、启动时间和父子关系，只处理本轮进程。

视觉验收者须实际查看截图，保存操作与控制台记录；HTTP 200、AX 文本或尺寸断言不能单独代替视觉结论。普通浏览器没有原生目录权限，不能用模拟桥接冒充原生链路。缺少 GUI 工具时将原生项保留待验。

## 快捷方式与收尾

快捷方式使用最终 EXE、显式工作区参数和相同工作目录；通过 `WScript.Shell.CreateShortcut` 回读 `TargetPath`、`Arguments`、`WorkingDirectory` 与 `IconLocation`。实际启动后再次核对 API 数据根/数量，不能只看 `.lnk` 文件存在。

复核源文件及旧包摘要、导入副本白名单/身份/月份/模型/哈希和生成目录的 Git 忽略规则。导入新生成的来源记录、锁文件不等于复制历史 runtime；确认没有凭据、raw、标注或报告副本。限定扫描本轮改动文本中的敏感特征，区分合成夹具，核对文档命令、相对链接及锚点。仅提交明确属于本轮的源码/测试/文档，验收数据与 EXE 保持忽略。

Windows独立观察器在进程仍活着时须实际打开并保留OS句柄（例如读取 `Process.Handle`），核对PID、EXE路径和创建时间，等退出后读取ExitCode再Dispose。仅保存 `GetProcessById` 的对象引用会使退出码证据不可靠。本轮已用默认端口冲突的父子exit1与正常关闭的父子exit0交叉验证修正后的观察器；原始错误记录保留并降级，详见交付记录。端口释放仍须独立检查；本轮主代理与子代理均使用独占bind后立即release，未以CIM/端口枚举空集代替结果。

本轮本机复验入口为 `build/acceptance/plan60-native-20261002/run-final-exe.ps1`、`watch-process-exits.ps1`、`create-queued-fixture.ps1`、`create-shortcut.ps1`，最终结果为同目录 `native-acceptance.json`。这些是针对本轮精确EXE路径/哈希、新工作区和隔离appdata的验收材料；下一轮须创建新的验收目录并更新绑定身份，不对既有workspace重新初始化或复制历史任务。
