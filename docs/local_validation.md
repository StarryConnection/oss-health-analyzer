# 本地隔离复验入口

`scripts/verify_local.ps1` 提供 Windows 本地复验入口。无参数运行会按顺序执行本地 Python 回归、语法与 CLI 帮助、前端测试/构建和桌面构建边界检查；首次失败立即停止。它不启动产品服务、数据库或真实采集，也不执行 `npm ci`、安装依赖或读取仓库 `.env`。测试中自行创建的本地临时 fixture 仍由相应测试负责。

从仓库任意工作目录启动均可：

```powershell
.\scripts\verify_local.ps1
```

运行前脚本用本地 Git 预检 `build/acceptance/` 是否受忽略规则保护，再为每轮创建唯一证据目录 `build/acceptance/local-validation-<UTC时间>-<随机后缀>/` 和独立空工作目录。所有验证阶段从空目录启动；Python 使用绝对 pytest 配置、测试和源码路径，Node/npm 通过 `--prefix frontend` 运行。前端生产 bundle 写入该轮短临时目录，完成后随临时目录删除，不覆盖现有 `frontend/dist`。不清理或复用已有证据目录。

证据目录保留 `validation.json`。其中记录仓库和工作目录、默认完整或显式定向范围、PowerShell 实际解释器/版本、忽略目录预检、每阶段命令、真实退出码、可识别的测试数量、首个失败和安全隔离摘要。Python/Node 子进程原始 stdout/stderr 不写入证据；只保留输出行数与可解析计数。环境记录只包含被清理/设置的变量名，不写值或命令输出。全量默认入口通过后才标记 `default-full`；指定 `-Stage` 后标记 `targeted`，不得将定向结果称为全量回归。

默认阶段顺序如下：

1. `powershell-syntax`：查询已安装的 `powershell.exe` 和 `pwsh.exe`，并在实际存在的 Windows PowerShell 5.1/PowerShell 7 下解析入口脚本；JSON 记录每个已验证解释器的版本。缺失的解释器会在能力清单中体现，不假称已验证。
2. `python-tests`：从空工作目录运行 `python -m pytest -c <仓库>/pytest.ini <仓库>/tests -q -rs --basetemp <本轮短临时根>/p`，避免默认临时路径叠加长测试名。临时根为 `build/vl-<8位随机十六进制>`，已有同名目录会被拒绝；清理仍核验绝对父目录、精确名称和非 reparse 属性。短名称避免 Windows 深层成果导入路径超限；Windows junction 夹具以系统编码读取 `mklink` 输出，不受 Python UTF-8 模式影响。
3. `python-compile`：对 `src`、`tests`、`scripts` 运行 `python -m compileall -q`。
4. `cli-main-help` 和 `cli-curated-import-help`：从空工作目录验证两个离线帮助入口。
5. `frontend-test` 和 `frontend-build`：使用现有 `frontend/node_modules` 执行 `npm test` 与 `npm run build`。构建产物写入本轮隔离短目录。
6. `desktop-boundaries`：运行 `scripts/validate_desktop_build_boundaries.ps1`；该既有脚本在合成 fixture 中检查构建路径边界及原生输出/退出码行为。

脚本型命令通过UTF-8/Base64 JSON数组传递参数，再用语言级 `foreach` 逐项还原，避免Windows PowerShell 5.1把JSON数组作为单个管道项转成一个空格连接的参数。2026-10-18补充Windows PowerShell 5.1与PowerShell 7均实际执行中文空目录下的CLI／npm回归；不能只解析5.1而把7下的执行结果算作5.1通过。此修复保留原命令解析优先顺序，不改npm安装或宿主配置。

需要单独排查时可指定一个或多个阶段：

```powershell
.\scripts\verify_local.ps1 -Stage cli-main-help
.\scripts\verify_local.ps1 -Stage python-compile,frontend-test
.\scripts\verify_local.ps1 -Stage powershell-syntax,desktop-boundaries
```

阶段名为 `powershell-syntax`、`python-tests`、`python-compile`、`cli-main-help`、`cli-curated-import-help`、`frontend-test`、`frontend-build` 和 `desktop-boundaries`。单独运行时，结果明确标为 `targeted`。可用 `-EvidenceName <唯一名称>`指定仅含 ASCII 字母、数字、点、下划线或连字符的新证据目录名；已存在目录会被拒绝。

入口在执行阶段前保存当前 PowerShell 进程的完整环境快照，并为每条外部命令创建单独的子进程环境块；脚本不靠临时改写父进程环境传递设置。子进程环境清除变量名包含 Token、Password、Secret、API Key、Access Key、Private Key、Signing Key、Credential、Authorization 或 Cookie 的变量，以及独立或以分隔符连接的 PAT、`VITE_*`、全部大小写不敏感的`NPM_CONFIG_*`、数据库/Hive/backend、代理和应用数据根等运行配置；保留 `PATH`，将 backend 固定为 `files`、Hive 查询关闭。HOME、USERPROFILE、APPDATA、LOCALAPPDATA、npm 缓存及 npm 用户/全局配置重定向到本轮 `build/vl-<随机值>/`，用户与全局配置使用两个不同的空文件（npm拒绝把同一文件同时作为两层配置），并启用离线模式。宿主继承的script-shell、workspaces或自定义globalconfig不得覆盖本轮设置；不修改宿主配置文件。Python 使用显式 `PYTHONPATH=<仓库>/src;<仓库>`、`PYTHONUTF8=1` 和 UTF-8 标准流；短临时根也作为 Windows TEMP/TMP。阶段执行、异常和可捕获取消路径都进入 `finally` 恢复检查；由于命令环境通过子进程环境块传递，父进程的“未设置/空字符串/具体值”均不因隔离设置而被改写。报告从不保存环境变量值。

任何阶段返回非零即停止并保留原退出码、阶段命令和首个失败；找不到工具返回 127，捕获到取消返回 130，脚本异常返回 1。检查 `validation.json` 中的 `scope`、`status`、`stages` 和 `firstFailure`，不要把失败后的未执行阶段算作通过。当前 shell 版本、实际存在的 Windows PowerShell 5.1/7 和依赖版本应以本轮记录为准。
