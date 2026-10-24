# Windows 桌面版

Windows 桌面版用 pywebview 显示本地工作台，并在同一进程内启动 loopback-only FastAPI 服务。它不需要 Vite 或 Node.js 才能运行；Node.js 只用于开发与构建前端。

## 当前限定交付：0.10.1 数值修复包（2026-10-24）

[ProjectHealthStudio.exe](../dist/windows-numeric-0101-20261024-od101/ProjectHealthStudio.exe)，17,609,856 bytes；SHA256 `4d3849475a30a91ae6f6a9b68a22740fe7496c3bd137efe6d6cbde9ebdc47604`。来源clean `69da7a25196c5984f50114564100cb6496638ff4`，build ID `plan61-20261024T100923Z-0ac51432`；已含`4e18ce6`数值修复，PE/sidecar/实际服务资源一致，不覆盖旧包。

Python1570通过/6权限skip/2既有warnings、前端515通过，D1独立审查OK；独立Edge宽窄/明暗/错误恢复及普通candidate补验、最终EXE真实CSV/HTML保存与取消、冻结后切筛选、占用原件保护、工作区切换与同隔离配置空argv恢复已验。5轮父/GUI均0/0，7端口释放。**D4独立最终证据复核OK with notes / No issues found，D0–D4限定交付完成。** 401位PR合成可由包内API评分/解释，但前端完整性拒绝并阻止展示导出；不承诺任意大整数GUI，不替换默认模型，不宣称准确率提高。详见[验收/原失败/保护与限制](experiments/optimization_delivery_2026-10-24.md)。

```powershell
& '.\dist\windows-numeric-0101-20261024-od101\ProjectHealthStudio.exe'
# 若默认是空工作区，可显式打开自己的已有成果，不触发新采集：
& '.\dist\windows-numeric-0101-20261024-od101\ProjectHealthStudio.exe' --project-root 'D:\现有成果工作区'
```

包内不附带测试数据/凭据；本轮不改用户真实偏好，默认空态不代表成果丢失。以下均为历史交付和通用说明。

## 历史交付：0.10.0 证据说明与未验证活动诊断（2026-10-21）

[ProjectHealthStudio.exe](../dist/windows-model-quality-0100-20261021-39df5c7/ProjectHealthStudio.exe)，17,611,107 bytes，SHA256 `2e3be34351a8e62843358a5c33c17fe2bfc029b2658dd7fcb70e532d46dd6d4d`。clean源码`39df5c79bb0a45c02e72e30787b61a4cebf04c16`，build ID `plan61-20261021T153119Z-27147c1b`；PE版本和sidecar核对通过，旧包保留。

新增评分证据说明、独立activity-alert-v1及冻结导出，不改默认模型、旧分数或归档版本。两开发仓/24评价月仍无独立真人参考，未证明更准或能提前预测，不推出candidate-v2。独立代码复查放行；Python1426通过/6权限skip、前端515通过，独立明暗/390px/异常恢复视觉12项及最终包系统保存、双格式取消、同源重开/相同规则通过。范围、首次失败、先期包与最终包区分及资源释放见[完整报告](experiments/model_quality_2026-10-19.md)。

```powershell
& '.\dist\windows-model-quality-0100-20261021-39df5c7\ProjectHealthStudio.exe'
# 显式打开自己的已有工作区，不重新采集或改写历史结果：
& '.\dist\windows-model-quality-0100-20261021-39df5c7\ProjectHealthStudio.exe' --project-root 'D:\现有成果工作区'
```

包内不附带测试数据或凭据；空工作区显示空态是正常情况。以下为历史交付与通用构建说明，不覆盖旧包。

## 历史交付：0.9.2 候选模型P2修复包（2026-10-19）

新包：[ProjectHealthStudio.exe](../dist/windows-candidate-p2-20261019-ca4d669-01/ProjectHealthStudio.exe)，17,591,520 bytes，SHA256 `44dfbf4570406590b760acfb9afc0a06d8846bc099f9ce3ac755460e0e6dabc0`。来自clean源码`ca4d66974e01334a4801dda6358a09be594a3762`，build ID `plan61-20261019T095608Z-b7bf0597`；同目录保留原构建身份文件，旧包不覆盖。

包含四项P2修复，实际完成原生比较表/CSV与HTML系统保存及取消、真实目录切换后空argv启动记忆；三轮EXE父/GUI均exit0/0。独立Edge/Chrome各16组动态补验通过，含受控恢复中取消/TTL到期、比较分项/失败presence/冻结下载及离线；仅两个Chromium产品，不外推跨引擎。自动Python1284通过/5环境skip、前端495通过/0skip。无参数记忆使用隔离配置验证，用户真实偏好保持原样；候选仍未真实校准。完整命令、构建警告补充及限制见[0.9.2交付报告](experiments/candidate_p2_delivery_2026-10-19.md)。

```powershell
& '.\dist\windows-candidate-p2-20261019-ca4d669-01\ProjectHealthStudio.exe'
# 单次指定用户自己的现有工作区：
& '.\dist\windows-candidate-p2-20261019-ca4d669-01\ProjectHealthStudio.exe' --project-root 'D:\现有成果工作区'
```

以下0.3.0及更早内容保留为各轮历史，不作为当前包身份。

## 历史交付：0.3.0 软件增强首轮

计划62–64及70首轮已完成：来源覆盖、逐月评分解释、CSV/离线可打印HTML导出与集成交付。新包使用原生另存为，取消不写文件，失败提供脱敏反馈，单份UTF-8内容上限8MiB。Python620项、前端62项、19个浏览器场景通过；默认渲染EXE实测状态切换、评分键盘操作、820×600最小窗口（工具捕获808×594）、单月/多月保存、取消、文件占用失败及同配置重开。离线HTML的11页A4打印逐页审阅，两次默认实例父子均自然0，保护清单无差异、专用端口释放。证据及边缘布局/打印边界见[本轮验收记录](experiments/software_enhancement_acceptance_2026-10-11.md)，功能使用见[增强指南](software_enhancements.md)。

最终包为 `dist/windows-enhancement-20261008-01a118ea-02/ProjectHealthStudio.exe`，18,220,928 bytes，SHA-256为 `0fdca40ffaff00685346815b5b23ed3be3c974fbb88a9f27e0a48862f5853c91`。来源为clean `4241af9d5b78c02c2a5b4b22233fb971fe509a6c`，build ID为 `plan61-20261008T011948Z-34a9c2da`；build ID沿用脚本的历史前缀，不表示交付版本还是Plan61。实际服务的EXE、JS、CSS与staging身份已核对。后续仅文档提交不改变包内源码身份。构建实际使用：

    .\scripts\build_desktop.ps1 -OutputDirectory 'dist/windows-enhancement-20261008-01a118ea-02' -WorkDirectory 'build/pyinstaller-enhancement-20261008-01a118ea-02'

这两个目录均已存在，不能原地重建。首次候选 `windows-enhancement-20261008-01a118ea` 及下列0.2.1、更早包继续保留。

查看已有成果，可打开新目录中的 [已有项目结果快捷方式](../dist/windows-enhancement-20261008-01a118ea-02/ProjectHealthStudio-已有项目结果.lnk)。它显式指向保留的 `dist/windows-plan60-20261002/workspace`，目标、参数、工作目录、图标和哈希已回读核验；本轮没有用该快捷方式启动真实数据验收。也可从仓库根目录执行：

```powershell
& '.\dist\windows-enhancement-20261008-01a118ea-02\ProjectHealthStudio.exe' `
  --project-root "$PWD\dist\windows-plan60-20261002\workspace"
```

启动前正常关闭自己正在使用的旧版本，默认端口仍为8766。包内不附带本轮合成夹具。旧成果缺少source元数据时显示完整性未知，已有指标与历史分数仍可查看。

## 历史交付包：0.2.1（Plan61 原计划集成验收完成）

本轮交付包为 `dist\windows-plan61-20261003\ProjectHealthStudio.exe`，17,149,114 bytes，SHA-256 为 `6a70a8b60adcc0f2410be7cc9e3359dd462caceb94fd1e0e7e14aa180ce96a61`。构建来自干净源码 `66bf1bcce06f0c77057af93950c66c774755a1af`，build ID 为 `plan61-20261003T133949Z-076dae3b`；PE版本、构建身份、实际 EXE、JS/CSS 哈希和新包实际服务资源已核对。新包在普通Explorer上下文、隔离工作区与私有配置下已执行原生验收，运行切换/空态恢复、唯一导入及失败核对恢复、活动计数门禁通过。旧 `windows-plan61-20261002` 候选继续保留；后续文档提交不会改变新包内clean66源码身份。

本轮补齐工作区内部路径与锁保护、选择变化后详情刷新、clean 构建预检、导入不确定结果的双读取核对和准确阻塞提示。576项 Python 测试及41项前端测试通过；窄屏修复另经41项前端验证与clean构建。最新EXE只读浏览器7场景/21图通过，涵盖390px页面、13列局部横滚、低高度月份应用/取消、620/621定位和宽屏恢复。普通用户隔离原生入口已完成最小窗口含数据页面和0/0两入口的中性门禁及恢复，11图由视觉子代理逐张复核；业务EXE父子均自然退出0。月份弹层轻微外框截边和历史失败如实登记；marker和持锁仍仅接受API-only结果。最终125项保护差异0，19161/19164已独立核验释放，辅助退出码未知如实保留。新正常用户实例及同服务辅助浏览器资料库均已读到原成果7仓库/15运行/230月度记录，但原生工具在激活和最大化后仍返回白色截图，实际屏幕状态待确认。原计划61.6的隔离普通用户入口已验收，当前观察不作实际白屏根因判定。完整证据见 [Plan61 记录](experiments/plan61_review_remediation_acceptance_2026-10-02.md)。包不附带验收合成数据。新目录的 [已有项目结果快捷方式](../dist/windows-plan61-20261003/ProjectHealthStudio-已有项目结果.lnk) 已创建并核对元数据，指向保留的 `dist\windows-plan60-20261002\workspace`；也可从仓库根目录显式打开：

```powershell
& '.\dist\windows-plan61-20261003\ProjectHealthStudio.exe' `
  --project-root "$PWD\dist\windows-plan60-20261002\workspace"
```

## 历史交付：0.2.0（计划 57–60 已验收）

计划57–60交付的产品版本为 `0.2.0`，正式包为 `dist\windows-plan60-20261002\ProjectHealthStudio.exe`，18,176,717 bytes，SHA-256为 `bcf937153b68ae1984957f12f64af5385582931a1ddc96bea69f6ed2fedbc2fd`。程序设置区显示应用版本、源码提交、构建ID、是否含未提交修改和EXE SHA-256。旁边的 `ProjectHealthStudio.build-info.json` 是构建记录；程序会核对它与当前EXE的摘要，缺失或不匹配时只显示产品版本，不将来源信息当作已核验。本历史包实际来源为干净提交 `92c0115decff1f88c94f6823c7ff647105e413d4`，build ID为 `plan60-20261001T174345Z-56b87891`，后续测试和验收文档提交不改变包内身份。

查看已有成果可双击同目录的 `ProjectHealthStudio-已有项目结果.lnk`。快捷方式经COM回读和真实启动核验，显式打开 `workspace` 内7仓库、15运行、59聚合文件；230条运行月度记录覆盖2013-06至2026-07，跨运行月份可重叠。原生目录选择、预览/导入、五个月筛选、工作区重开和恢复、排队任务门禁、默认端口冲突与正常关闭均由子代理实测。最终父子进程均自然退出0，8766与18766可独占绑定；原数据和三个旧包哈希不变。截图、测试、过程中的失败与环境限制见[计划 57–60 交付记录](experiments/desktop_optimization_delivery_2026-10-02.md)。

2026-10-02 的 Plan61 补修针对本机普通账户直接双击后的零运行：该账户此前没有最近工作区配置，默认空目录与交付成果目录分开。将已有 `workspace` 保存为普通用户最近工作区后，无参数、默认8766的同一EXE已实际读出15运行；本轮只恢复非秘密目录偏好，没有重建包。详细根因、原窗口关闭的退出码未知边界及当前视觉复验见[无数据修复记录](experiments/desktop_empty_data_fix_2026-10-02.md)。

## Plan56 历史入口

Plan56 入口为 `dist\windows-plan56-20261001\ProjectHealthStudio-已有项目结果.lnk`。它启动版本 0.1.0 的原生桌面程序 `dist\windows-plan56-20261001\ProjectHealthStudio.exe`，并以 `--project-root` 指向独立的 `workspace`，所以看板可以查看 15 个已有分析运行（15 个运行，不是 15 个仓库）。包大小为 18,147,702 字节，SHA-256：`DFC04FF780AE87BB7FFE6CE9DA8194B5F813EA64A98B6217C6500DDFE1CF4B8D`。快捷方式的目标、参数、工作目录和图标元数据已核对；Plan56 的真实浏览器/原生验收记录见[桌面已有结果入口记录](experiments/plan56_desktop_data_ui_2026-10-01.md)。

直接启动 Plan56 的 `ProjectHealthStudio.exe` 不会使用快捷方式中的 workspace，而会读取 `%LOCALAPPDATA%\ProjectHealth`。Plan56 当时该默认数据根有 2 个有效运行；其他机器或数据根若没有已有报告，显示空态是正常情况。这是旧版本行为，`0.2.0` 的恢复规则见下文。

Plan54/55 的历史候选 `dist\windows-stage2-20261001\ProjectHealthStudio.exe` 版本为 0.1.0，SHA-256：`DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5`；它包含桌面 WebView2 初始化失败安全收尾（提交 `d3f0980`）和使用说明修订（提交 `e988849`），本轮 Plan56 没有重新验收该包。原 `dist\windows\ProjectHealthStudio.exe` 是未覆盖的 9 月 30 日旧包，SHA-256 为 `803F2B38CEB853652B2F21B86DD8F879EE0243DBA3063D9A60DB2667846AD0CD`。旧包与 Plan54/55 候选默认使用同一个 `%LOCALAPPDATA%\ProjectHealth` 数据根；切换不同版本前请先正常关闭旧程序，以免争用默认端口 8766。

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

构建脚本默认目标仍为 `dist\windows-plan61-20261002` 和 `build\pyinstaller-plan61-20261002`；这两个目录已经用于首个候选。此次重建实际用了 `windows-plan61-20261003`/`pyinstaller-plan61-20261003`，也已存在。脚本要求目标分别为 `dist`、`build` 的新直接子目录，拒绝既有目录和链接/junction；再次构建须先核对新名字，例如：

```powershell
.\scripts\build_desktop.ps1 `
  -OutputDirectory 'dist/windows-0.2.1-review1' `
  -WorkDirectory 'build/pyinstaller-0.2.1-review1'
```

前端 staging、PyInstaller work/cache 和日志均位于该工作目录，不覆盖 `frontend\dist` 或旧 EXE，也不清理全局 PyInstaller 缓存。两个输出父目录缺失时只创建它们。产物与验收数据已由 Git 忽略。

正式构建在分配输出目录、运行 npm 或 PyInstaller 之前要求 Git 工作树干净。先提交改动，或从新的干净 checkout 重试；dirty 来源会直接拒绝，不生成正式身份文件。

构建脚本只执行本地 `npm run build` 和 `python -m PyInstaller`。生产 Vite 构建禁用环境文件读取；脚本临时清除 `VITE_*` 并将 `VITE_API_BASE_URL` 设为空，使 Vue 使用相对 `/api/v1` 地址。合成标记检查构建环境隔离，完成或失败都恢复当前 PowerShell 的原值，不改写环境文件。`build-summary.json`、`npm-build.log` 和 `pyinstaller-build.log` 记录来源提交、dirty、退出码、警告和摘要；构建结束时再次核对 HEAD 和工作树，变化时不生成可核验的身份 sidecar。该后置检查不声称覆盖构建期间瞬态修改后还原的情况；本轮未增加固定快照构建模式。

通常应运行上面的脚本。若手动调用 spec，需先确保 `frontend\dist` 是以同源 API 地址构建的，再从仓库根目录执行：

```powershell
python -m PyInstaller --clean --noconfirm `
  --distpath .\dist\windows-manual-review1 `
  --workpath .\build\pyinstaller-manual-review1 `
  .\packaging\project_health_desktop.spec
```

spec 会从其所在的 `packaging` 目录定位仓库，不依赖当前目录来解析资源。默认读取 `frontend/dist`；正式脚本通过 `PROJECT_HEALTH_FRONTEND_DIST` 注入本次 staging。程序内置前端和 `config/health_models.json`；PyInstaller 的 pywebview hook 收集 Windows WebView 后端资源。`.env`、用户 `data/`、`.git/`、测试和 `node_modules/` 不作为项目数据加入 spec。直接调用 spec 不生成正式脚本的构建身份记录，推荐使用脚本。

以下是 Plan54/55 当时使用的命令，保留作历史记录，不应重新对已有目录执行：

```powershell
python -m PyInstaller --clean --noconfirm `
  --distpath .\dist\windows-stage2-20261001 `
  --workpath .\build\pyinstaller-stage2-20261001 `
  .\packaging\project_health_desktop.spec
```

以上独立路径是 Plan54/55 使用过的示例。Plan56 的 `dist\windows-plan56-20261001` 还包含 workspace 快照，不要对该目录运行会清理或覆盖产物的构建命令。

## 运行与数据目录

启动当前0.3.0包（遵循下述最近工作区规则）：

```powershell
& '.\dist\windows-enhancement-20261008-01a118ea-02\ProjectHealthStudio.exe'
```

服务默认绑定 `127.0.0.1:8766`，不会监听局域网地址。工作区根依次取显式 `--project-root`、启动进程的 `PROJECT_HEALTH_HOME`、程序内保存的最近工作区；都没有时使用：

```text
%LOCALAPPDATA%\ProjectHealth
```

任务、原始采集、处理结果、指标与报告保存在该根目录下的 `data\` 中。桌面版不会把这些文件写入 EXE 解包目录。关闭桌面窗口会停止本次启动的本地服务，已有输出会保留。

在“本地工作台 → 数据资料库”点击选择工作区，通过原生系统目录选择器选择已有目录，再点击“切换并重新打开”。存在排队、运行或正在提交的工作时会阻止切换；结束后可重试同一选择。确认后旧窗口和服务先安全关闭，再启动新进程。选择记在 `%LOCALAPPDATA%\ProjectHealthStudio\workspace.json`，只包含 schema 与工作区路径。无显式覆盖的下次启动会恢复它；损坏、过大或不存在的记录忽略。切换不搬迁数据。

可用 `PROJECT_HEALTH_HOME` 改变数据根目录，或用 `--project-root` 为单次启动指定目录；这两者都高于记住的工作区：

```powershell
$env:PROJECT_HEALTH_HOME = 'D:\ProjectHealthData'
& '.\dist\windows-enhancement-20261008-01a118ea-02\ProjectHealthStudio.exe'

# 单次覆盖环境变量指定的目录
& '.\dist\windows-enhancement-20261008-01a118ea-02\ProjectHealthStudio.exe' --project-root 'E:\ProjectHealthWorkspace'
```

可用 `--port` 指定另一个本机端口；程序不会因为端口占用而接管其他进程或自动改端口。

桌面程序也沿用所选数据根 `.env` 或进程环境中的 `API_DATA_BACKEND`；普通工作台建议使用默认 `files`。显式选择 `mysql` 时，新分析仍写入文件，只有完成 MySQL 所需授权并单独导入该数据根的 curated 数据后，MySQL 资料库和看板才会显示新运行，程序不会自动导入。

## 查看已有成果

1. 在原生程序的“本地工作台 → 数据资料库”选择已有成果目录。选择包含 `owner__repo/<run-id>/` 的 curated 根，例如本项目 `data\curated`；网页不接收任意本地路径。
2. 核对预览中的仓库、运行数量、数据月份、模型、缺失文件、重复或冲突状态。第一版仅接受 `summary.json`、`metrics.jsonl`、`health.json` 和可选 `health-calibrated.json`，单文件不超过 16 MiB。
3. 确认复制到当前工作区。源文件保持只读；任务忙、校验失败、同身份不同内容、来源变化或目标变化时拒绝复制。相同内容重复导入只记为未变更。
4. 导入完成后列表刷新，打开对应看板并按数据月份做闭区间筛选，首尾月份都包含。资料库显示当前查询来源及覆盖范围；月度记录数按各运行累计，跨运行月份可能重叠。实验、标注评估和 Hive 报告未纳入导入契约，对应区域会解释为空。

来源相对路径、哈希和导入时间记录在工作区的 `data\runtime\curated-imports.json`，不复制凭据、raw、个人标注或历史任务。文件后端立即可查询；MySQL 后端仍查询数据库，本次文件导入不会自动写库或改变配置。没有原生选择器的浏览器模式可以使用[共享 CLI 导入命令](../src/project_health/application/README.md#已有成果的预览与导入)。

如果导入结果暂时无法确认，点击“重新检查当前结果”。应用重新读取运行清单和工作区状态，只有两项读取都成功才提示核对完成。读取失败时保留核对入口和具体错误；重新检查只读取状态，不再次复制文件。

导入与切换工作区共用安全检查。界面显示等待或运行计数时，先让任务结束或正常取消，再刷新工作区状态。计数为零却仍被阻止时，会显示“当前无法确认工作区操作条件”；先刷新状态，再按故障排查说明核对当前工作区，保留现场。应用不会据此解除锁或清理恢复记录。

## GitHub 凭据

看板和已有本地数据不需要 GitHub Token。只有用户在工作台明确启动联网分析时才需要配置 `GITHUB_TOKEN`；Token 不接受命令行参数。程序从启动进程环境读取 Token，也会从所选数据根目录的 `.env` 文件加载 `GITHUB_TOKEN`。使用默认数据根目录时，该文件是 `%LOCALAPPDATA%\ProjectHealth\.env`，不会被打进 EXE。

要为当前 PowerShell 会话临时设置 Token，可使用隐藏输入，然后在退出程序后清除变量：

```powershell
$secret = Read-Host 'GitHub token' -AsSecureString
$env:GITHUB_TOKEN = [System.Net.NetworkCredential]::new('', $secret).Password
try {
  Start-Process -FilePath '.\dist\windows-plan60-20261002\ProjectHealthStudio.exe' -PassThru -Wait | Out-Null
}
finally {
  [Environment]::SetEnvironmentVariable('GITHUB_TOKEN', $null, 'Process')
}
```

如果使用 `.env`，请只放在选定的数据根目录并限制对该文件的访问；不要把 Token 写进仓库、截图、日志或命令行参数。

## WebView2 不可用时

WebView2 Runtime 缺失或初始化失败时，程序会显示原生提示并说明如何启动浏览器模式。也可以显式运行：

```powershell
& '.\dist\windows-plan60-20261002\ProjectHealthStudio.exe' --browser
```

浏览器模式复用相同的本地服务、端口和数据目录，不加载 pywebview。使用完先关闭浏览器页面，再确认原生提示框；确认后程序才停止自己启动的本地服务。
此命令说明如何启动 `--browser` 模式；计划57–60的同源Edge页面检查没有重新验收该模式的原生提示确认流程。历史 `--browser` 实机证据见Plan54记录，按原包身份保留。

## 验收边界

桌面程序包需要在真实 Windows EXE 上验证启动、原生目录选择、导入、健康度模型读取、页面跳转、工作区重开和关闭收尾。仅有 spec 配置测试或 PyInstaller 构建成功，不代表 WebView2 窗口已完成真实 GUI 验收；本轮结果记录在[计划 57–60 交付报告](experiments/desktop_optimization_delivery_2026-10-02.md)，历史记录按原日期/包身份保留。

Plan54 阶段的历史候选已通过原生离线完整链、`--browser` 页面、原生提示确认和自然退出。WebView2 故障路径有真实 SDK 初始化异常、30 秒安全提示及提示前停服的实机证据；之后用户确认点击“确定”，候选 EXE 自然返回 `ExitCode=1` 且 watchdog 未介入。Plan56 使用不同的新包，不重验或改写这些历史结论。完整截图、wrapper 与 EXE 退出码的区别及逐轮清理历史见[Plan54 桌面回退验收记录](experiments/plan54_desktop_fallback_2026-10-01.md)。

## Plan56：已有结果的隔离桌面入口（验收完成）

Plan56 为现有 curated 聚合结果准备了独立副本，位于 `dist\windows-plan56-20261001\workspace\data\curated`，共 15 个分析运行、59 个白名单文件。逐文件复制前后 SHA-256 一致；相对路径、来源标签与哈希见忽略目录内的 `dist\windows-plan56-20261001\plan56-source-manifest.tsv`。仓库 `data\curated` 仍是原始权威数据，快照不包含 `.env`、raw、annotations 或 reports，也没有新增导入 API。

快捷方式 `ProjectHealthStudio-已有项目结果.lnk` 的目标是上述原生 EXE，参数指定 `--project-root` 到该 workspace，工作目录也为该 workspace。真实浏览器检查验证了筛选栏对齐、有数据过滤和窄屏布局；真实空态的两个导航按钮已点击通过。原生 EXE 使用同一 DFC04F 包读取 15 个运行，并通过正常关闭、进程/端口释放和快照哈希复核。Plan56 的详细数据、截图和验收边界见[桌面已有结果入口记录](experiments/plan56_desktop_data_ui_2026-10-01.md)。

原始“无数据”截图所用 EXE、数据根和当时进程不可追溯，因此本轮不推断该截图空屏的历史根因。Plan56 修复了显式 root 请求时从当前工作目录加载 `.env` 的边界；本节不改变 Plan54 的既有证据或结论。
