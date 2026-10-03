# Plan61 复审补充实施与验收（2026-10-02至10-03）

本记录承接 [61.1–61.6 计划](../plans/plan61_review_remediation_2026-10-02.md)。当前状态为实施中，开工 HEAD `a72fd63`、工作树与暂存区干净。此前 [普通用户无数据恢复](desktop_empty_data_fix_2026-10-02.md) 保持历史完成，本轮处理 R01–R05 的代码与集成交付。

| 项目 | 当前结果 | 提交 |
|---|---|---|
| 61.1 根身份与内部路径保护 | 首补149/12 junction，内部锁191、映射38/真实红绿复现及独立复审通过 | `4d3102d`、`6dfa2c8` |
| 61.2 运行身份与详情同步 | 33项及build通过，错误清空修复后独立复审通过 | `c83c567` |
| 61.3 clean 构建预检 | 两engine15项及边界脚本通过，独立审查无阻塞 | `f242c45` |
| 61.4 导入核对刷新结果 | 39项/build、旧pair迟到与独立审查通过；实际新EXE唯一POST断连及四种核对分支通过 | `c6088d4` |
| 61.5 阻塞文案 | 前端41/desktop41/build与独立复审通过 | `c1109a0` |
| 61.6 集成与正式包 | 六项集成exit0，0.2.1 clean候选EXE身份通过；390px页面溢出782px实测失败待定位，原生其余门槛待验 | 构建源 `f7d8de6`；最终验收待收口 |

实施责任：三位已授权的 `gpt-6-luna / max` 子代理分别完成后端、前端和构建脚本；主代理审查、保护复核、文档及独立范围提交，视觉验收复用子代理。证据保存在 ignored 的 `build/acceptance/plan61-remediation-20261002/`，本机截图不提交。

下面按实施时点保留失败、修正和审查过程，其中“尚未”“进行中”描述当时状态；当前结果以首表和最后的61.6验收记录为准。

保护范围包含原始 curated 白名单文件、Plan60 workspace 聚合副本、四个旧 EXE、既有构建身份和快捷方式；仅对必要非秘密文件计算哈希。真实用户配置、.env、原始 raw、标注/实验资料不读取正文、不写入。普通用户 GUI 验收显式使用隔离 workspace/config 和独立端口，不操作旧8766。

环境核对：Python 3.12.10、PowerShell 7.6.5、Windows PowerShell 5.1.26100.9444、Node v24.15.0、npm 11.12.1。测试、正式 build identity 及已执行的真实图形/进程退出结果记在下文；尚未执行部分仍明确待验，历史测试或 mock 不计为本轮通过。

开工保护证据：`protected-before.json` 包含源60、副本59、旧EXE4、shortcut1和既有build-info1。前四组与上轮manifest完全一致（exit0）。12:46:34Z普通权限CIM失败后，沙盒外只读枚举实际未发现ProjectHealthStudio进程或8766监听；本轮未关闭历史用户实例，后续仍在启动前重新核对身份和端口。

## 61.3 构建来源与边界检查

实现把 `rev-parse` 与 porcelain clean 预检放在输出父目录创建和目标路径分配之前，dirty 来源直接拒绝；仍在构建后核对 HEAD/status，失败 EXE 不写成功身份。旧验证脚本的隔离 fixture 增加 clean Git 初始化，PS5.1 子 shell 的stderr捕获仅在局部切换Continue并恢复原偏好。

主代理在冻结的实现上独立复跑并保存 `build-safety/root-verification.json` 和四份日志：

| 命令 | 运行环境 | 结果 | Exit |
|---|---|---|---:|
| `DESKTOP_BUILD_TEST_POWERSHELL=powershell.exe python -m pytest tests/test_desktop_packaging.py -q` | Windows PowerShell5.1.26100.9444 | 15 passed，14.57s | 0 |
| 同上，engine改为`pwsh.exe` | PowerShell7.6.5 | 15 passed，16.61s | 0 |
| `powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File scripts/validate_desktop_build_boundaries.ps1` | 5.1 | 路径、既有哨兵、两engine native stderr/exit0与7捕获通过 | 0 |
| 同上，命令改为`pwsh.exe` | 7 | 同一实际边界验证通过 | 0 |

行为用例在新临时Git仓库执行真实构建脚本，工具使用隔离替身：tracked/untracked dirty无输出且不调用工具，clean manifest/哈希，构建中tracked/untracked变化和新commit拒绝，npm23/PyInstaller29失败码与环境恢复，output/work既有哨兵、非直接子路径、实际Windows output-parent junction及外部哨兵不变。

worker首轮PS7有3个环境呈现断言失败：provider保留被清除的VITE键为空值；最终断言允许空值并拒绝synthetic值泄漏，用户sentinel在结束后恢复。worker首轮PS5.1 validator退出1：父脚本Stop提前把子shell的stderr转为NativeCommandError；修正局部捕获后通过。首次失败记录保留在子代理工具历史，本轮最终实际日志另存，不覆盖历史证据。

独立reviewer仅审查上述三文件diff，未运行测试，未发现实质问题或阻塞项；主代理审查并核对暂存范围、diff-check后提交 `f242c45ecfec5a32d832e1232b1d46f197c51dbd`，仅含构建脚本、边界validator和打包测试。61.3完成，真实新EXE仍待全部实现收口后的clean构建。

## 61.1 显式根身份和内部链接保护

后端实现限于 control/local_app/curated_import 和两份测试。launcher 在 JobStore 初始化前检查 workspace 内 data、curated、runtime、jobs 和两个锁叶，把明确根传入 ControlRuntime。预览与提交复用同一检查；workspace GET、任务读取/取消、提交/重试及激活均在会写锁的操作前核验。JobStore.root 与明确根不一致时拒绝；手工 runtime 只对绝对 `.../data/curated` 词法布局保留兼容，不从 CWD 猜根。

worker 首补冻结结果：`python -m pytest -q -rs tests/test_control_api.py tests/test_curated_import.py tests/test_local_app.py tests/test_desktop_app.py tests/test_desktop_delivery_contract.py` 为149 passed、1 skipped、2 warnings，14.22s、exit0，原始日志为 `backend/owned-targeted-final2.log`。唯一 skip 是既有 local_app 目录 symlink 权限不可用；真实 Windows junction 用例没有跳过。两条 warning 分别来自 Starlette httpx 与 AnyIO BlockingPortal 弃用提示。

`backend/junction-boundary-cases.log` 单独记录12个实际 Windows junction 场景，exit0、2.01s：启动(data/curated)、预览(data/curated)、提交前替换六条内部链路、激活前替换jobs及控制读取链路。用例比较来源和外部哨兵的清单/哈希，确认拒绝后外部无新增锁或副本。清理只移除夹具联接本身，未递归删除外部目标。主代理已检查最终源码与用例差异，独立审查进行中；当前不把此记录当作新包或视觉通过。

## 61.2 运行身份与列表失败状态

选择与列表协调使用生产共享 controller。身份改变立即失效旧详情，清理摘要、指标、health、月份与错误，再加载当前身份；有效A列表刷新保留详情与月份。从工作区显式打开使用列表序号与延后加载，避免旧查找夺回新选择或重复加载。

独立复审发现首版列表失败处理先赋 globalError、再 invalidate，清理函数把错误抹掉，导致看板呈普通空态。最终修复改为生产 `failList` 先失效/清理，再应用失败消息；新增行为测试确认列表为空时错误仍可见、迟到A响应被丢弃、重试加载B。首版32项通过不算这一问题已覆盖；修复后的主代理复跑为33 passed、0 skipped，`npm run build` exit0、Vite6.4.3/7.50s，只有既有大chunk提示。该时点进入最终独立审查。

最终复跑命令/退出码保存在 `frontend/61-2-fix-root-results.json`，测试与构建原始日志使用 `61-2-fix-root-*` 新名称；首版 `61-2-*` 证据保留。此处build为源码验证，未生成正式EXE。

最终reviewer只读检查生产App调用和共享controller行为回归，确认上次P2已修复且未发现R02剩余实质问题，未重复运行测试。主代理核对暂存范围和diff-check后提交 `c83c567859765c446238374c6d4143e1d6141fb2`，仅含App.vue、workspace.js、workspace.test.js。61.2完成，61.4将在这一已提交契约上继续。

61.1最终独立审查同样未发现实质问题或阻塞，审查未运行测试；明确根/任务链一致性、操作锁前校验与真实junction哨兵断言符合范围。主代理核对五文件暂存范围及diff-check后提交 `4d3102d902dca885ad6e1c3b507c504d7445e72e`。三个P2已分别提交，61.4实现开始，正式包仍待两项P3收口。

后续为真实故障方案检查内部worker路径时，主代理确认另一条同范围遗漏：后台 `claim_next` 不经过控制API校验，JobStore操作锁仅检查runtime父目录，而state锁open仍可能跟随启动后换入的jobs junction或锁叶链接。当前没有启动EXE或对真实目录故障注入。61.1因此重新标为补充实施中，由同一后端worker在共用锁边界修补并增加真实junction/worker回归；首补提交与通过证据保留，但不宣称全边界已收口。

三位worker曾因usage限制停止，未提交其未完成差异。主代理2026-10-02 15:31:00Z实时只读额度核对 `ordinaryUsageAllowed=true`，5小时0%、周91%，随后按原gpt-6-luna/max恢复；未调用重置卡、购买或切换模型。恢复均先检查当前文件，不重做/回滚已有工作。

## 61.4 两个当前读取的核对结果

生产 `refreshData` 调用共享 `reconcileWorkspaceRefresh`，两项读取结束时核对刷新序号和各自的 `isCurrent`，只有二者当前成功才显示一次核对完成并清恢复状态。失败区分运行清单/工作区状态并保留reconcile入口，取消和过期不报成功；retry只重读，不调用导入API。没有可返回结果的emit回退不会冒充成功。单项状态刷新在真实template中不能清除不确定导入的reconcile入口。

主代理读取最终四文件和生产入口后，保存 `frontend/61-4-root-test.log`、`61-4-root-build.log` 与 `61-4-root-results.json`：38 passed/0 skipped及Vite6.4.3 build均exit0，6.41s、仅既有chunk警告。worker的 `61-4-*` 文件是摘要记录，保留但不称为原始输出。独立reviewer只读审查同四文件，确认真实调用/门禁与配对current检查，无实质问题，未运行测试。

提交前补验“新配对核对成功后，旧配对才返回”外层序号场景；现有测试只验证等待workspace时较早list变旧，不能替代该单独时序。当前仍未提交61.4或做真实GUI，最终结果待追加。

最终补验同时让两组旧配对在较新成功后返回（旧success及旧error），二者均stale，不覆盖新消息或打开恢复入口；39/39 tests、build exit0及diff-check通过，原始stdout/stderr与exit保存 `frontend/61-4-final-*`，UTC+8记录时间为23:43:14。生产三文件未因本补验改变。主代理检查新增实际行为用例及暂存清单后限定四文件提交 `c6088d4bb371a67af712153bc110586694fb600f`，61.4完成。61.5另turn实施，不将GUI或新包当作已通过。

## 61.5 阻塞文案与共享门禁

两个入口使用生产 `workspaceActionGate`：正 queued/running 计数显示准确等待/运行数量；0/0且can_import=false使用中性提示，读取失败继续阻止两项操作。preview/selection、本地会话、加载与busy门禁保持。bridge的WorkspaceBusyError使用通用阻塞消息，UI重新读取状态后显示最新计数。单项工作区状态刷新经共享effect保留不确定导入的reconcile入口，状态真正就绪时才恢复操作。

2026-10-03 00:10:00+08:00冻结证据为 `frontend/61-5-results.json` 与实际stdout/stderr日志：npm41 passed、源码build exit0（Vite6.4.3、既有大chunk警告），隔离cwd/config的desktop_app测试41 passed/1.26s/exit0。该次frontend构建时package版本0.2.0；最终0.2.1集成另行复验。独立reviewer只读五文件与生产调用未发现功能阻塞，未重跑测试。主代理核对原始日志、门禁及暂存清单后提交 `c1109a0d93c653a810bbf7f5a571a5bacc14378e`，仅含三个frontend源码/测试文件、desktop bridge与对应测试。

## 0.2.1 交付准备（构建前记录）

本轮为兼容修复，统一Python、frontend package/lock与PE字符串/数值版本为0.2.1；默认输出与work目录改为新的plan61目录，buildID前缀为plan61，不覆盖历史0.2.0包。主代理在隔离cwd/config执行更新脚本的两版实际pytest fixture：PS5.1为15 passed/15.22s，PS7为15 passed/16.89s，均exit0；版本源及package/lock一致性另行核对。日志/实际命令为 `build-safety/release-regression/`。限定五文件提交 `cef2e025b5238e36106d88f23e02dcebee7a7928`，未把本次fixture当作正式EXE构建证据。

原生helper已通过两个PowerShell版本的ParseFile与C# Add-Type静态检查，未执行helper/EXE/GUI；真实启动、CDP回环身份、自然退出及port释放仍待验收。runtime lease补查同时发现正常报告根使用 `data/reports/batch_pipeline`，其lease位于 `data/reports/runtime`；补丁必须保留该合法路径，并增加与local_app相同paths的正常runner入口行为，不能因拒绝合法lease导致注入测试假通过。

## 61.1 内部锁补充与集成首轮（2026-10-03）

内部锁补丁把明确workspace传入JobStore，状态锁、工作区操作锁及runner三个lease入口在创建/打开前复检实际路径；lease先检查整组，再在每个锁打开前复检。检查限制在配置workspace内实际使用的数据路径，正常 `data/reports/runtime` 与通用JobStore保持兼容。新用例使用真实Windows junction，覆盖闲置worker、已创建的锁对象和首/末lease替换，比较源、有效目标与外部哨兵目录/哈希，清理仅移除联接本身。

冻结定向结果为191 passed、1个既有目录symlink skip、2 warnings、20.51s、exit0；compileall和diff-check均exit0。原始命令和日志位于 `backend/runtime-lock-lease-final-20261003/run-final/`，运行时摘要为 `runtime-lock-summary-final-20261003.json`。此前错误相对测试路径及夹具时序失败均保留，不当作最终通过结果。

独立只读审查确认路径保护和正常lease兼容，但发现导入服务在构造JobStore后、取得操作锁前遇到路径换入junction时，`JobStoreError`可能逃出服务边界。该拒绝应转换为 `CuratedImportError(target_changed, 409)`；后端正在补齐生产映射与实际junction回归，未把191项通过等同于该问题已修复。

首轮完整隔离pytest为572 passed、1 failed、1 skipped、2 warnings、exit1；流水线停在pytest，后续compileall、CLI和npm当次没有执行。原始 `integration/pytest.log` 与 `results.json` 保留。失败来自既有MySQL只读账户脚本的离线fake-Docker夹具：随机合成口令字面量包含 `0x`，整个SQL的旧断言误判为hex语法。仅读取本轮合成记录并保存布尔诊断，证实两个已转义密码位置外没有hex或QUOTE语法；未输出口令内容，也未启动真实Docker/MySQL。

最小测试修复保留随机样例，新增固定含 `0x`、美元符号、引号和反斜杠的合成口令；先精确验证两个 `IDENTIFIED BY` 位置及转义，再只替换这两个完整位置，检查其余SQL语法。权限、固定endpoint、sql_mode顺序和输出不泄露断言全部保留，生产数据库脚本未改。新隔离定向为32 passed、27.12s、exit0，原始证据为 `backend/regression-flake-20261003/`。主代理审查实际日志与单文件暂存范围后提交 `6fc432e20b921f426576d0a10b5076f0a12c1023`。完整回归必须在服务映射补丁冻结后使用新目录重跑。

服务映射补丁随后冻结：只在导入服务外层增加 `JobStoreError` 转换，保留原有事务、回滚与恢复处理。新增真实junction用例先完成JobStore构造和锁对象创建，再在acquire前替换runtime。修前红灯为 `JobStoreError`，来源/外部/目标恢复后的完整目录和SHA断言均已通过；修后完整导入模块38 passed、6.57s、0 skipped、0 warnings、exit0，语法编译与diff-check为0。证据为 `backend/runtime-lock-mapping-20261003/` 的 `before-repeat/pytest.log`、`after-shortpath/pytest.log` 和 `result-summary.json`。长evidence路径引起六个旧用例WinError206的尝试保留在 `after/`，换用此前不存在的短隔离basetemp后通过，只清理本轮已核对的夹具目录。主代理已读红绿原始日志，独立代理正复核上次finding；冻结源码的完整回归另存 `integration-final/`。

最终独立复审确认上次错误映射finding已解决，锁获取在内部回滚逻辑之外，此转换不会绕过已有事务/恢复处理；审查没有重复运行测试。主代理复核五文件暂存范围与diff-check后提交 `6dfa2c8bfdadb74482422083cf6fbbb2ee20c5d5`，包含jobs、curated_import、local_app和两份真实行为测试。R01补充收口，保留首补提交及中间失败证据。

## 61.6 冻结源码的完整集成回归

`run_integration.py integration-final` 在此前不存在的隔离cwd/profile及白名单子进程环境执行六条命令，源码期间未再修改。实际命令、cwd、日志与每个子命令退出码写入 `integration-final/results.json`。主代理已读取原始输出：

| 检查 | 结果 | Exit |
|---|---|---:|
| `python -m pytest -c <repo>/pytest.ini <repo>/tests -q -rs` | 576 passed、1 skipped、2 warnings；83.27s | 0 |
| `python -m compileall -q <repo>/src <repo>/tests <repo>/scripts` | 无编译错误 | 0 |
| `python -m project_health --help` | 真实统一CLI帮助 | 0 |
| `python -m project_health curated-import --help` | source/root显式参数帮助 | 0 |
| frontend `npm test` | 41 passed、0 skipped | 0 |
| frontend `npm run build` | 0.2.1、Vite6.4.3、6.62s | 0 |

唯一skip是既有 `test_local_app.py:235` 可选directory symlink权限不可用；本轮必需junction用例实际执行，不以该skip代替链接保护验收。两项warning仍为既有Starlette/httpx和AnyIO弃用提示；前端仅有既有大chunk提示，chunk优化属于计划可选后续。全部六条子命令的0退出码已独立落盘；跨用户“继续”轮次后原PTY句柄不可恢复，不推断runner外层退出码。该记录以实际逐项结果为依据，不重复已通过的测试。

源码前端产物为 `index-C9ZhgEXH.js`，只用于本次集成验证；正式脚本另用新staging构建，最终服务资源SHA须在实际新EXE上重新核对。当前没有以build成功或HTTP响应代替真实视觉，正式包、普通Explorer隔离root/config、宽窄屏及生命周期仍待实施。

## 61.6 正式构建与实际包身份（2026-10-03）

全部实现与构建前记录提交后，主代理核对干净HEAD `f7d8de692a6dd7a1c5bd57879c9c9a077724dce8`。构建子代理再次确认输出/工作目录尚不存在、父目录不是reparse，使用PowerShell7.6.5和Python3.12.10执行实际脚本，隔离profile/TEMP并白名单子进程环境，禁止dotenv读取。

首次 `formal-build/` wrapper为exit1、4.27s：隔离USERPROFILE后Git缺少这个已核对仓库的safe-directory信任，source identity查询在npm/PyInstaller前失败。没有创建目标dist/work或身份manifest，两阶段未启动，其退出码为unavailable，不记为0。日志/result/postflight全部保留。仓库owner为用户StarryConnection、执行身份为CodexSandboxOffline；没有更改ACL、用户配置或全局Git配置。

下一次只给构建子进程注入准确本仓库路径的 `GIT_CONFIG_COUNT/KEY_0/VALUE_0`，在全新 `formal-build-owned/` 保存证据；两个目标此前未创建，未覆盖失败或历史输出。2026-10-03 13:26:49至13:27:43（UTC+8）wrapper、npm、PyInstaller均exit0，总54.2s；结束HEAD未变、工作树与暂存区干净，summary.failure=null、identity_manifest_written=true。主代理已独立重算EXE及staging JS/CSS哈希，与代理摘要、build-info及summary一致。

| 身份项 | 实际值 |
|---|---|
| EXE | `dist/windows-plan61-20261002/ProjectHealthStudio.exe` |
| 文件大小 | 17,149,628 bytes |
| product / PE FileVersion / PE ProductVersion | 均为 `0.2.1` |
| source commit | `f7d8de692a6dd7a1c5bd57879c9c9a077724dce8` |
| source_dirty | `false` |
| build ID | `plan61-20261003T052650Z-0cbe62b5` |
| EXE SHA-256 | `22df6034621b5551142a96ddb0228064348df38dddf16047cc5d845dcddef22b` |
| 正式 JS | `index-C9ZhgEXH.js`，1,267,222 bytes |
| JS SHA-256 | `ef0f5a7624a43600c76073aeac045f1231641881f43ffe6787636491d8794316` |
| 正式 CSS | `index-CWGh8VHq.css`，69,887 bytes |
| CSS SHA-256 | `dd777bddca82fcfb2fc2c75bd4cfe93f8959c93084a4e382814c8e23231cbf8e` |

原始执行证据为 `formal-build-owned/formal-build.log`、`result.json`、`identity-summary.json`，实际work日志为 `build/pyinstaller-plan61-20261002/{npm-build.log,pyinstaller-build.log,build-summary.json}`。PyInstaller记录warn文件203条目及两个missing_hidden_imports（pycparser.lextab、pycparser.yacctab），保留原文，不当作运行时错误数或删除。真实启动和GUI仍需单独验证。

05:28:58Z启动前沙盒外只读CIM核对当前所有ProjectHealthStudio与8766/19161/19162/19163监听均为空，保存 `protected-processes-pre-native.json`；该时点未操作旧实例。普通Explorer新case使用显式隔离root/config，不读用户最近偏好。原生窗口最窄宽度按真实min_size验收，390px由浏览器另测。子代理准备发现既有watcher只固定父EXE句柄，当前正在补唯一实际PyInstaller子EXE的只读句柄观察；尚未以父exit0推断child0，也未启动GUI。

## 61.6 原生启动与验收现场（进行中）

取证helper随后冻结：`watch_plan61_explorer.ps1` SHA为 `f5b61f5309227f9597869ecc0491e45ea6209b5b251bb7d24781581b8690dbeb`。PS5.1和PS7脚本解析、身份门禁与C# Add-Type均exit0，日志为 `native-harness/child-observer-final-static-validation-20261003T061017Z-1449e9ff.json`。主代理和独立子代理审查修复了观察异常后无限等待的分支：退出字段不可用或等待观察失败都终结为unknown，缺少实际退出记录不能过成功门禁；仍在运行时只等待自然关闭，不发终止信号。

06:08:30Z新的只读CIM快照仍无应用或所选端口监听，EXE SHA吻合；A在06:15:06Z再次验证空workspace、缺失config/evidence与19161/19162/19163独占回环绑定。沙盒内CIM Access Denied保留为失败，不作为空进程证据。先前Win+R建议因Computer Use技能禁止UI终端/运行框而撤回，没有实际执行该路线。实际通过非管理员同owner命令工具调用dispatcher，再由普通Explorer ShellExecute watcher启动可见EXE。

实际native run为 `541680c3-f5a4-4850-85ee-62ce786d316c`，06:19:07Z启动，owner为 `LOOP\StarryConnection`。父40832、子26452在存活时各自固定OS句柄，物理EXE路径、SHA、参数、创建时间与父链均verified。实际参数仅显式隔离 `native-qa/app-workspace` 与19161端口；USERPROFILE/LOCALAPPDATA/APPDATA/TEMP均为 `native-qa/app-profile/run-541680…/`。该次请求CDP端口19162，实际未监听或连接；主代理独立复读启动/child identity文件，退出尚待实际观察，不推断为0。

A通过Sky定位唯一实际窗口，空看板、任务页和空资料库截图均已保存并实际审阅，主代理另审阅空资料库图。首次原生chooser默认Desktop缺失出现系统“位置不可用”，已正常关闭提示并取消，未选择来源、未导入；仅补齐隔离profile内Desktop后重试，保持失败现场。当前导入、宽窄布局、R02/R04/R05、自然退出与端口释放仍未宣称通过。

A随后通过原生系统菜单的尺寸操作获得实际991×783截图 `sky-screenshots/11-minimum-native-empty.jpg`，SHA-256为 `d54f0cfb92d2666c99a9466467f7fd14584dbafeceb04dbdb7e0eec8567aeaa5`；已实际查看并确认空资料库摘要及操作按钮可见。这是最窄实测宽度，不宣称精确980px。再次打开的chooser用Sky Escape取消，当前实例保持空工作区，尚无导入POST。`native-readonly-width-proxy-prep.json`另记全新 `app-workspace-proxy` 初始不存在、预建后为空，旧run/workspace/profile保留；首次New-Item参数错误与后续正确创建一并保留。

## 61.6 故障注入方式与合成夹具核对（进行中）

实际HTTP19161监听归属已固定的子EXE26452；CDP19162没有监听，独占绑定可用。只读CIM进一步确认直接WebView2子进程40092的参数确实含 `--remote-debugging-port=19162`，因此不能把失败解释为参数没有传入，也没有据此伪造CDP会话；其未监听原因仍未知。本次原生现场未通过CDP检查控制台。

为继续真实导入成功后响应丢失的验收，C仅在ignored证据目录准备固定回环代理和harness可选参数。WebView2支持进程级代理参数，Chromium文档说明 `<-loopback>` 可移除默认回环代理绕过规则；实现只作用于本次隔离EXE子进程，不改系统代理或注册表。代理必须转发本计划真实API请求，在真实上游2xx响应结束后丢弃一次客户端回复；静态/离线测试和独立审查通过后才允许新原生run。资料依据为 [Microsoft WebView2 flags](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/webview-features-flags) 与 [Chromium proxy documentation](https://chromium.googlesource.com/chromium/src/+/HEAD/net/docs/proxy.md)。当前代理及新run尚未验收通过。

合成manifest只作为8个源文件的哈希清单，不能把输入处理窗口当作实际月记录。主代理复读合成summary/metrics/health并与B的离线核对一致：A为2024-01至2024-05共5行，B为2025-09共1行，总计6行/6个观测月份；覆盖端点为2024-01至2025-09，中间不补月。此前准备脚本关于B有3行、总计8行、覆盖至2025-11的假设已纠正，并非产品丢数据。源manifest SHA保持 `93348627c89a50f11656cf7ac5c9c639f0515e44a8d1ae34d2965de7b7a96ab1`。

首个只读空态run于07:22:35Z经fresh Sky窗口核对后Alt+F4正常关闭。主代理独立复读实际记录：父40832与子26452均为verified身份、存活时固定句柄、自然退出code0，harness没有发送信号或强制终止；watcher39456实际code0。1800秒notice曾到达，仅通知并继续等待，不是终止超时。07:24:57Z另行独占绑定证明HTTP19161与请求但未监听的CDP19162均已释放。原交叉JSON曾把watcher39456误标为dispatcher，已保留原件并用 `post-close-port-release-native-correction.json`纠正；outer dispatcher25752的工具句柄后来不可恢复，退出码unknown，不以watcher0推断outer0。这不影响两份实际EXE退出证据。

代理审查先发现读规则终身不可重arm与并发import可穿透，随后独立审查补充同arm并发读会多次drop。三处仅在ignored工具内修正并留下旧失败/版本证据。最终proxy SHA为 `ced3ac1374c24a9e3c244596b0b2b9e03bd4da8f2572beb3b8f760bf08ab0933`；Node check/self-test均exit0，fake-upstream真实HTTP证明提交一次、完整2xx后断连、读规则多轮重arm、同arm两并发GET仅一条drop另一条201、外部origin/CONNECT拒绝、日志没有header/body/query。两个PS引擎解析均0；dispatcher SHA `e32baddbc5581f8a70e7efaa55417f77c5bb42a41c67735381800d401cdccd86`，watcher SHA `2839e5f179a0c2ef32f0ba1d54808622b6d06651bea41bb5380709b141f9298f`。主代理与独立子代理最终复核无阻塞，授权A在新空 `app-workspace-proxy` / 新私有 `app-profile-proxy`进行实际验收；静态与离线结果不充当新run的通过证据。

R05 helper只增加严格 `--workspace-name {app-workspace,app-workspace-proxy}` 白名单，默认仍为旧隔离根，无任意路径参数。冻结SHA `1086c0f0505edc91bb94b09998cb8ec34685ba411bc46af50904d25f647a6526`，AST及新root只读preflight均0、没有任何写入，非法根参数在action前exit2。所有运行任务/坏JSON/恢复标记/持锁操作仍待新run中按固定路径和哈希执行、恢复。

## 61.6 新隔离原生run与真实代理请求（进行中）

代理Node37788实际由普通StarryConnection用户启动，父32964。A在存活时打开句柄，由独立监视session保留至退出；主代理07:43:02Z另用真实CIM/Process/监听查询复核owner、路径、Node哈希、创建时间、父链、固定helper哈希和唯一127.0.0.1:19164监听，十项均true、exit0，证据为 `harness-evidence/root-proxy-process-37788-check.json`。主代理的短句柄记录后明确dispose，未冒称与A一样持有至未来退出。

新run为 `3f00ec74-0638-4e4f-b0db-ca17c9c5d527`，07:42:17Z实际启动父EXE33696、子30888，watcher33704；主代理独立复读两份identity，所有pin检查均true，EXE SHA不变。参数显式root `app-workspace-proxy`、HTTP19161、CDP0；USERPROFILE/LOCALAPPDATA/APPDATA/TEMP均为新 `app-profile-proxy/run-3f00…/`，代理参数只在其子进程环境中。页面实际URL为 `http://127.0.0.1:19161/#workspace`。A的真实proxy snapshot在导入前为10请求/10转发/0上游错误，runs与workspace各1次200、无POST、无armed/consumed故障；这证明真实页面请求已过代理，未修改EXE或替换页面。唯一导入和后续R02/R04/R05结果仍待记录。

### 原生R04实际分支（通过，2026-10-03）

A通过真实系统chooser预览合成根：2仓库、2运行、8文件约15KB，复制2、重复0、冲突0、无效0；先验证取消行为，再重新选择，源8文件SHA未变。只点击一次原生“确认导入”，proxy实际记录唯一 `POST /api/v1/control/curated/imports`：完整上游200后丢弃客户端响应，import requests/responses/faultHits均1。目标8份curated文件逐个与源匹配，工作区已显示2运行/6个月次；页面显示未确认提示并保留重新核对入口，自动重读两路200后仍保留该入口。

| 原生重新核对 | 实际上游及注入 | 实际界面与计数 |
|---|---|---|
| runs单失败 | runs完整200后drop，workspace200正常返回 | 运行清单错误可见，恢复入口保留；import仍1次 |
| workspace单失败 | runs200，workspace完整200后drop | 工作区读取警告可见，上次成功状态保留，恢复入口保留；import仍1次 |
| 两路失败 | runs/workspace各完整200后drop | 两项读取错误可见，恢复入口保留；累计两路faultHits各2、import仍1次 |
| 无故障手动核对 | runs/workspace两路200正常返回 | 显示“状态和运行清单已刷新”，两项错误及恢复入口清除；2运行/6个月记录，import仍1次 |

首次错误使用 `arm-runs` 被工具以unknown_command拒绝，没有HTTP或数据副作用；随后使用实际固定命令 `runs`成功启用。此工具操作修正保留在日志。proxy的upstreamErrors为0仅描述真实上游均成功，不能解释为没有注入客户端网络故障。

最终 `r04-proxy-readfault-summary.json`（08:02:49Z）记录35请求/35转发/0上游错误，runs累计6次、workspace累计7次、各故障2次；唯一import请求/完整200响应/故障均为1，没有观察到第二次POST。代理同时拒绝3次CONNECT，均403且没有外部上游转发；未连接原生CDP，无法归因于页面或WebView后台，不能宣称原生外部请求尝试为0。`r04-copy-integrity-final.json`（08:03:15Z）核实源与目标各8文件/14,889 bytes、SHA不匹配与额外目标文件均0；导入清单event=1、run=2、identity=2、file=8，清单SHA为 `bafa9834fc4645bed1003d3f34a7fe05362260bacf6480b6e4760ccc25390130`。A实际审阅01–12截图；主代理另查看11双失败和12恢复成功图并复读上述两份原始JSON，R04原生分支通过。证据均在 `native-qa/harness-evidence/run-3f00ec74-0638-4e4f-b0db-ca17c9c5d527/`。

### 额度中断、白屏与正常关闭（2026-10-03，原因待定）

R04之后视觉子代理触发额度限制，R02/R05尚未执行，没有修改模型或购买/重置额度。18:20本次额度查询恢复可用，主代理10:22:21Z的只读实际CIM/端口快照确认原父33696/子30888/watcher33704及proxy37788的路径、创建时间、父链与监听仍是既有实例，保存 `harness-evidence/root-live-resume-check-20261003T1020.json`，未从历史PID推断状态或重复启动。

A恢复Sky现场时窗口已最小化；激活后真实内容区持续纯白，AX仍返回缓存dashboard文本，不能作为视觉通过依据。一次AX点位落在窗口外被工具拒绝，没有页面操作；一次正常Ctrl+R仍白且proxy请求计数保持35，没有新增HTTP。`13-dashboard-white-after-restore.jpg`为实际1707×912图，SHA `cddc00113ba1e2aa21cafdeb850b068c5630f0872b320e8b83a59404166263c1`；A与主代理均实际查看。此白屏发生在长时间中断后，根因未知，未以重新显示成功宣称已修复。

10:29:19Z，A经Sky Alt+F4正常关闭这个已核对实例。主代理独立复读 `process-exit.json`、`pyinstaller-child-process-exit.json`、`dispatch-result.json`：父33696及子30888均保持固定句柄至自然退出、各code0，watcher33704实际0；本次dispatcher工具也实际0，harness无signal/force。10:30:52Z `post-close-http-port-bind-corrected.json`实际独占绑定19161成功并释放，主代理已复读；原首份null JSON保留，不作为释放证据。白屏阶段10:28:33Z的 `proxy-snapshot-white-ui.json`仍为35请求/35转发，拒绝CONNECT累计增为5，外部转发仍无。proxy在该时点仍为既有独立实例。下一步以新隔离profile/evidence重开同一已导入工作区，保留这次失败现场和唯一导入清单，不重复POST；R02/R05、数据宽窄屏、浏览器验收及最终保护复核仍待完成。

### 新配置恢复显示并继续验收（进行中）

同一正式EXE于10:37:24Z启动 `41c3f534-9e5d-46c4-b72b-654a178ea86c`：父13720/子23492/watcher32156，HTTP19161、代理19164、CDP0，root继续使用既有 `app-workspace-proxy`，新配置位于 `app-profile-proxy-recover/run-41c3f534…/`。主代理复读实际process-start及child identity，普通Explorer owner、物理路径、SHA、参数、父链、创建时间与存活固定句柄检查均verified；未重复导入。

A第一次返回的图是宿主Codex，未当作应用视觉证据；随后fresh Sky激活唯一目标再截图，实际1268×854的 `01-recovered-dashboard.png`显示A的5个月、baseline36.5及最新月42.7。SHA为 `735179f9269f1353865a03b93ef5ce0bb1e775a85fa2d1ad0161d38f89f0a97e`，A及主代理均实际查看。新profile已恢复可见操作，旧白屏根因仍未知，尚不宣称长时间最小化恢复问题已修复；继续R02单月子集/身份变化与R05门禁，浏览器和最终收尾待验。

浏览器准备阶段另复核断言质量：原脚本选择A首尾月份等于默认全选，无法检出偏好重置；原503恢复时B仍有效，不能覆盖失败后旧身份失效。B仅在ignored QA脚本改用从实际A数据派生的中位单月（2024-03），并将列表故障设为先选A、隔离移走A、注入一次503再真实重试选B；迟到A后也比较完整B摘要/指标/health/月份/分数。此处属于验收工具覆盖修正，尚未执行live浏览器，不当作产品测试失败或浏览器通过。

原生R02单月保留已经实际执行：A切至2024-03，进入资料库刷新后回到看板，仍为A、范围2024-03—2024-03/1个月，baseline44.0。A实际查看保存 `05-march-selection-retained-after-refresh.png`，主代理另实看确认。源当月calibrated=46.25，显示格式为46.3；它与全5月overall38.5不同，单月断言可以检出偏好被重置。

准备A消失分支时，仅把本轮目标副本的 `data/curated/demo__bright-sky` 四文件移到已核对的 `native-qa/qa-quarantine-run-41c3f534`；`r02-a-quarantine.json`证明4/4 SHA一致。首次New-Item错误参数及随后实际rename布局保留。此后Sky再次报告唯一窗口已最小化，fresh list/get/activate/state循环反复遇到“user input was detected in this window; call get_window_state before continuing”，无法取得可靠可操作视觉状态，尚未触发移A后的刷新。没有通过重建工具session或其他UI接口绕过输入保护；主代理询问用户当前操作/请恢复窗口，依赖UI的步骤待回复。

A于10:58:19Z按已核对绝对路径把同一四文件正常移回；`r02-a-restored-before-refresh.json`记录A count4/SHA不匹配0、总curated8、清单SHA仍为 `bafa9834fc4645bed1003d3f34a7fe05362260bacf6480b6e4760ccc25390130`，主代理已复读。A消失→B、空→恢复及R05仍待，不能把这次隔离与文件恢复写成已完成页面分支。当前新run与proxy仍保留自然等待，未强制终止。

独立脚本审查进一步发现浏览器错误白名单把任意calibrated health 404当作预期，可能吞掉模型缺失；B移除response与console两处通用例外，新的 `browser-qa/r02-error-classification-review-20261003.json`实际Node check/offline check均0、8源SHA及manifest不变。独立reviewer复读classifier确认仅当次登记的runs503与迟到A的ERR_ABORTED可放行，所有未关联404/console错误均为unexpected；没有重复运行脚本或连接服务。

为在原生输入保护期间继续独立工作，主代理将B的先行scope限定为连接现有真实EXE的19161服务、新headless浏览器上下文，仅做自己的筛选/运行切换、延迟真实GET与宽窄截图。该步骤不另启动EXE、不调用原生桥接、不发送POST/CLI导入、不修改A工作区或文件、不输入/关闭原生窗口与proxy。先验证存活进程/端口、真实build/served assets及合成数据身份；只关闭自身headless浏览器。它不会替代尚缺的原生门禁/生命周期或文件失效/空恢复分支，实际页面结果待记录。

B的沙盒内CIM查询实际AccessDenied，保留为失败；Get-Process/netstat早期快照不冒充完整pin。主代理随后11:08:57Z在沙盒外只读查询准确父13720/子23492/watcher32156/proxy37788及19161/19164，保存新的 `harness-evidence/root-readonly-browser-handoff-20261003T110854136Z.json`：16项身份/创建/参数/owner/父链/EXE SHA/唯一监听检查均true、实际exec0，未输入窗口、改变权限或生命周期。主代理短观察句柄记录后dispose，仍由A watcher持有生命周期句柄；B据此开始独立headless页面检查。

### 先行只读浏览器首轮（失败，后续确认等待器竞态）

真实19161首轮为 `browser-qa/live-readonly-20261003/results-20261003T111736500Z/acceptance.json`，runner实际exit1、status=failed，自有headless Edge已正常关闭，EXE/proxy/原生窗口保留。源2run/6行及同源capabilities/status/runs均200，API build metadata_valid=true、版本0.2.1/source f7d8de6/build ID与上表一致；实际HTTP读取的JS/CSS字节数与SHA均精确匹配正式staging，主代理复读原始JSON。

首张1440×1000图 `screenshots/dashboard-A-wide-full-1440x1000.png`已保存，随后March选择的 `waitForMonths(1)`断言实际读到 `['当前筛选范围没有月度记录。']`，期望 `['2024-03']`。此处保留原始失败，不将空HTTP/console/page/external错误数组改写为全部交互通过。B与独立只读reviewer正在检查month选择器、等待器和生产filter/table逻辑，尚未确认是工具期望/等待问题还是产品问题；不为迎合实测放宽断言，不改合成源或产品源码。

独立reviewer随后确认等待器竞态：App应用range异步 `loadDetails`，会先清metrics；table空时仍渲染一条placeholder tr。旧helper仅等tbody tr总数=1，误认占位行为月份，且首轮记录尚无筛选后的完整API响应。生产选择同一月两次形成March–March，API包含两端过滤，A源有真实March指标；该证据不足以判产品空数据。B仅把等待收窄为 `td.period-cell`精确等于期望月份，保留失败；独立复核同时确认health API按所选范围重建总分/等级，单月44/warning与全run36.53/risk不可混用。

第二轮 `results-20261003T112618874Z/acceptance.json`仍实际exit1、failed，stdout/stderr/exit原件另存。March等待已成功，单月真实API与UI逐字段相同：baseline44/warning/latest44/2024-03/trend unknown，calibrated46.25→46.3、warning/unknown，table只有March；第二张单月图已保存。随后资料库刷新超时于盲等“状态和运行清单已刷新”：代码只在reconcile恢复分支设置此提示，它不是所有刷新通用的完成条件。B仅修改QA等待为点击前登记本次runs/workspace两路200及body完成、busy按钮复位，再回看March身份/范围/详情；未修改产品、源或错误门禁。剩余实际切换、迟到A及窄屏仍待继续验收。

### 先行浏览器后续失败与工具修正（仍未整体通过）

主代理按各文件实际UTC时间复读原始acceptance；以下失败证据全部保留，不能按消息到达顺序重排或用后来通过覆盖。

| 结果目录 | 实际结果 | 已观察到的边界与后续修正 |
|---|---|---|
| `results-20261003T113059246Z` | exit1；2图 | 再次超时于同一句成功提示；March真实API/UI已匹配。 |
| `results-20261003T113408144Z` | exit1；2图 | QA又反向要求刷新后绝不出现该提示，实际可见；该猜测不属于刷新契约，已移除，仅记录可见状态。 |
| `results-20261003T113507552Z` | exit1；6图 | March筛选刷新保持及延迟4个真实A详情请求后完整B身份均通过；普通窄屏准备只等run-meta，详情未就绪便找“全部时间”超时。仅为普通准备增加真实月表/可用picker等待，刻意快速A→B仍保持并发竞态。 |
| `failed-1791028404073` | exit1；0图 | fresh handoff的顶层/逐进程结构与旧QA guard不兼容，启动浏览器前拒绝；`browser_closed=false`表示没有启动，不表示遗留浏览器。 |

11:35轮的HTTP unexpected、console expected/unexpected、page、request failure、delayed route failure及external数组均为空；不能把这些空数组等同于整轮交互通过。B逐张实际查看6图，旧资料库图仍显示“正在读取”，在`visual-review.json`明确不接受为ready视觉证据；后续须等待真实工作区内容与按钮就绪后重拍，含390px资料库。早期轮次没有当时冻结的runner SHA，不能用后来源码快照回填；此限制保留。

主代理11:43:26Z身份续检原始文件`root-readonly-browser-handoff-20261003T114323535Z.json`的四项same_creation为false，EXE哈希和端口检查为true，依赖访问即暂停。独立reviewer确认其可见创建时间字段与旧记录逐字相同，不能据此证明进程变化。主代理另确认当前PowerShell7.6.5默认JSON转换把UTC字符串转为DateTime，直接转回字符串会丢失时区和小数精度；没有用失败布尔覆盖原始数据。

新只读helper显式保留JSON日期字符串，分别对CIM与OS句柄来源解析DateTimeOffset并精确比较UTC ticks。`root-readonly-browser-handoff-20261003T115244517Z.json`实际11:52:48Z、exec0：父13720/子23492/watcher32156/proxy37788的两种时间delta_ticks各0；活性、父链、路径、参数、普通owner、短句柄及唯一19161/19164监听、EXE SHA全true。仅观察并dispose主代理短句柄，A的生命周期句柄继续持有，未操作原生窗口或进程。

B随后仅修QA guard以逐进程检验新结构，冻结`runner-snapshots/run_readonly_live_qa-20261003T115711Z.mjs`，SHA `304a28a8f6d80c64f7980b0c0e2a4db4745d50515451cb0ae4195f2a08e23a10`，Node check与safe-default均0；独立审查和新轮实际运行待完成。本段仍不能替代原生R05、数据最窄布局、当前run自然退出、最终保护及完整R02失效/空恢复分支。

### 390px真实页面验收失败（原因待定位）

两位独立子代理分别审只读范围/竞态及handoff门禁。后者追加临时工具的exact-four唯一PID、两条唯一loopback监听及精确EXE路径校验；主代理复读当前实际handoff符合这些条件。冻结快照位于更深目录，直接执行会改变基于import.meta.url的root解析；主代理用纯Node计算确认后，改为在原mutable位置执行相同字节，并记录运行前后SHA等于immutable证据快照，不改变产品或扩大操作范围。

`results-20261003T121056060Z`实际12:10:56Z至12:11:16Z、exit1，runner前后SHA均`c2b9fd82681c15ebcb798ed6df4d00aa1fbc3bd5f39596021ecada8c8206572b`，自有headless Edge正常关闭。March真实UI/API、刷新保持及迟到A后的B身份通过；普通重选A已等完整5个月，但“全部时间”精确名字仍超时。独立源码审查确认all预设会把可见`✓`并入按钮accessible name，切A/B也会重置范围为all；helper已用锚定名字容许这个勾号，未改生产按钮。7图均由B逐张查看；主代理另实看B图，10.7/11.3、2025-09/1个月身份正确。此轮390资料库图只拍页面上部，主代理实看后不接受为完整卡片证据。

后续`results-20261003T121647573Z`的runner前后SHA均`8aff3e41a943257bb696522a31d34f8ea9dbce3ce819e6e51fb82d35e38100cc`，实际exit1、browser_closed=true。上述三个行为场景再次通过；390资料库fullPage图已含2个真实运行卡与查看按钮，B逐张实看7图并保存visual-review。进入390看板时真实`innerWidth=390`、`documentElement.clientWidth=390`、`documentElement.scrollWidth=782`，根页面横向溢出断言失败，窄屏看板/13列表尚未捕获；HTTP unexpected、console、page、request、delayed route及external错误数组均为空，不替代失败布局。

主代理保留失败阈值，安排B局部诊断异常元素、裁剪祖先和计算样式，并比较视口切换即刻、绘图帧后及稳定时点与fresh390页面。原因未定，不能以盲等或放宽断言过关；需要源码修改时按新增61.6实施边界处理，旧包与资源保留。12:20:22Z新只读handoff`root-readonly-browser-handoff-20261003T122018682Z.json`实际exit0，四进程身份/EXE SHA/两端口所有者仍全true；仅用于现有服务诊断，不输入或关闭原生窗口。

首个局部`diagnostics-20261003T122524454Z/diagnostic.json`实际exit0、status=diagnostic_complete，诊断脚本前后SHA均`7d016ecda44505643393b5d0a9b2be45086ea353581dcdc66a8397bdb0bf1d85`。简单1440→390与新390上下文直接加载A，分别在即刻、两帧后、1000ms采样，根/body宽度均390；主代理复读真实JSON。超出视口的第4个导航按钮right468位于overflow-x:auto的320px导航内部，祖先/root仍390，不能把正常内部横滚算作根溢出。3图均由B实看；该简化路径未重现旧完整序列782，不能反向取消旧失败。

独立源码审查确认all预设经applyPickerRange同步关闭月份弹层；390媒体规则将弹层固定四边距12px、月份网格3列minmax(0,1fr)。这些代码不足以解释实际782，也不能代替渲染证据。B继续按完整A→March→真实资料库刷新→迟到A快切B→A→all→390采集状态、元素和稳定时点，并在fresh390主动打开picker验证；截至此记录尚未修改产品、创建新包或宣称布局问题解决。
