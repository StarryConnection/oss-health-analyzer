# Plan61 复审补充实施与验收（2026-10-02至10-07）

本记录承接 [61.1–61.6 计划](../plans/plan61_review_remediation_2026-10-02.md)。当前状态为原计划61.1–61.6完成（2026-10-07完成审计），开工 HEAD `a72fd63`，开工时工作树与暂存区干净。此前 [普通用户无数据恢复](desktop_empty_data_fix_2026-10-02.md) 保持历史完成，本轮处理 R01–R05 的代码与集成交付。

| 项目 | 当前结果 | 提交 |
|---|---|---|
| 61.1 根身份与内部路径保护 | 首补149/12 junction，内部锁191、映射38/真实红绿复现及独立复审通过 | `4d3102d`、`6dfa2c8` |
| 61.2 运行身份与详情同步 | 33项及build通过，独立复审通过；最新6a原生March保持、A失效选B、空态清理及八文件恢复通过 | `c83c567` |
| 61.3 clean 构建预检 | 两engine15项及边界脚本通过，独立审查无阻塞 | `f242c45` |
| 61.4 导入核对刷新结果 | 39项/build、旧pair迟到与独立审查通过；最新6a原生唯一POST断连、三种失败与两路成功恢复通过，ledger事件1 | `c6088d4` |
| 61.5 阻塞文案 | 前端41/desktop41/build与独立复审通过；最新6a原生running1时两入口disabled；三种0任务阻塞及恢复API-only通过；原生坏job的0/0两入口中性提示、禁用及恢复已有最终11图 | `c1109a0` |
| 61.6 集成与正式包 | 六项集成exit0；clean66新包身份/真实资源一致、原生R02/R04及宽页通过；最新只读浏览器7场景exit0/0、21图逐张审阅，390低高度月份应用取消/620621定位/1440恢复通过，621外框轻微裁切登记；R05三种0/0 API、原生最小窗口和0/0双入口、业务父子自然0、最终125保护差异0及验收端口释放通过；正常用户原成果7/15/230经API及辅助浏览器3图核对，但工具两次返回白色截图且AX坐标异常，实际屏幕现象待确认，当前原成果窗口像素未确认，不作为原§9隔离入口的额外门槛 | 完成；正式包源码 `66bf1bc`（当前原成果像素确认另列） |

实施责任：三位已授权的 `gpt-6-luna / max` 子代理分别完成后端、前端和构建脚本；主代理审查、保护复核、文档及独立范围提交，视觉验收复用子代理。证据保存在 ignored 的 `build/acceptance/plan61-remediation-20261002/`，本机截图不提交。

下面按实施时点保留失败、修正和审查过程，其中“尚未”“进行中”描述当时状态；当前结果以首表和末尾完成审计为准。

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

A随后通过原生系统菜单的尺寸操作获得实际991×783截图 `sky-screenshots/11-minimum-native-empty.jpg`，SHA-256为 `d54f0cfb92d2666c99a9466467f7fd14584dbafeceb04dbdb7e0eec8567aeaa5`；已实际查看并确认空资料库摘要及操作按钮可见。该图只接受为窄窗口证据：当时称“最窄实测”没有验证尺寸钳制，不能证明操作系统允许的最小窗口；新的含数据最小窗口证据在后文独立记录。再次打开的chooser用Sky Escape取消，当前实例保持空工作区，尚无导入POST。`native-readonly-width-proxy-prep.json`另记全新 `app-workspace-proxy` 初始不存在、预建后为空，旧run/workspace/profile保留；首次New-Item参数错误与后续正确创建一并保留。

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

## 61.6 持续布局问题修复与第二个正式候选（2026-10-04）

完整状态序列诊断 `diagnostics-20261003T125152664Z`实际exit0/17图，确认即刻782px来自ECharts内755px画布，两帧后和1000ms根/body宽390px、画布336px。保留原始失败；新版QA按两帧和有限的真实画布适配条件等待，仍断言390px根无横向溢出及13列局部横滚。

另一个fresh390弹层在稳定时仍top=-210.53，是 `.control-panel.panel` 的backdrop-filter建立固定定位容器。单规则去滤镜探针几何已回到12px边距，但真实点击又被z40头部覆盖z20面板，actual exit1；第二个探针增加仅打开时的面板z50后实际exit0，六图由两名子代理独立审阅，主代理另看两张。390×844高/低触发位置、390×480内部滚动及普通预设/月/确认/取消点击通过，620固定定位，621保留桌面定位；621边框约-4px为非阻塞观察，不声称整框都在视口内。这些是旧包上的CSS探针，不是最新EXE验收。

产品仅在既有620px规则内增加9行CSS，关闭状态仍z20，没有修改JS或版本。B前端41项实际exit0，C源码复核通过，root核对一文件暂存范围后提交 `66bf1bcce06f0c77057af93950c66c774755a1af`，worktree clean。

第二个正式构建实际只执行一次（13:39:48.474026Z—13:40:39.881110Z，51.41s），wrapper/npm/PyInstaller均0，来源结束仍clean66。新EXE是17,149,114 bytes、0.2.1、build ID `plan61-20261003T133949Z-076dae3b`、SHA `6a70a8b60adcc0f2410be7cc9e3359dd462caceb94fd1e0e7e14aa180ce96a61`，位于03新直接子目录；旧02/22df文件哈希未变。实际JS `index-BETafp47.js`/1267222B/ef0f5a76…与旧JS内容相同，CSS `index-CAPoqys2.css`/70006B/12285f56…包含修复。root重算PE/manifest/文件摘要。

[构建证据](../../build/acceptance/plan61-remediation-20261002/formal-build-20261003/result.json)和[警告更正记录](../../build/acceptance/plan61-remediation-20261002/formal-build-20261003/build-warning-review.json)保留：Vite >500kB分块警告仍在，早期npm warning=0是匹配器错误；PyInstaller为1份warning文件的203条条目和2个可选hidden-import提示，不是203个运行错误。没有因此重复构建或改产品依赖。

## 61.6 独立source API与原生续接准备（进行中）

D冻结服务abfa3452…在独立19163及browser-qa/workspace-empty启动；启动前拒绝curated业务数据、job JSON、.env和reparse路径。C静态审查通过，离线AST/合成job拒绝/default no-run/preflight均0。监督器冻结51abf08a…持真实Process.Handle、排水stdout/stderr，只有WaitForExit后才记录actual_exit_code；服务自记录明确为intended_exit_code。

实际服务PID27884/监督448，17:06:19Z创建，普通owner LOOP/StarryConnection。root首次把CIM微秒与句柄100ns全tick直接比较而误拒，保留17:09原件；[修正的独立检查](../../build/acceptance/plan61-remediation-20261002/browser-qa/api-harness/root-source-api-pin-corrected-20261003T171233227Z.json)实际exit0/16项true，分别按来源精度精确核对，无任意秒数容差。只查询进程/端口和文件，没有发送HTTP或UI输入。

业务空根会生成data/runtime/jobs及分析锁，完整确定锁集合由生产代码推导为四个AnalysisLease锁、jobs状态锁和workspace-operation锁；QA保持empty runs/业务状态/零任务检查，拒额外条目与链接。此前过窄目录断言、报告保存错误吞掉以及浏览器关闭错误仍可成功的脚本版本均保留，由新冻结工具修正，不属于产品新改动。source API build_identity保留真实Git66/source/null EXE SHA，另一runtime提交字段单独记录；正式EXE与前端字节/哈希由外部实物核对。

2026-10-04的普通用户浏览器整轮使用冻结runner `f11a451b…` 和仅关闭自身Node stdin的监督器 `11205eef…`；[实际报告](../../build/acceptance/plan61-remediation-20261002/browser-qa/source-api-runner/acceptance-2026-10-04T06-59-59-369Z.json)停在served_asset_verification。初始页面及四次公开API读取200，受会话保护的同源capabilities GET在15秒后超时并记录net::ERR_ABORTED。没有进入任何场景、截图或CLI导入。浏览器正常关闭，Node和监督器真实退出码均1、runner前后哈希一致，合成源8文件未变，空workspace只有预期运行锁。此前一轮挂起后单独清理own Node的记录同样保留为失败，不计通过。

随后只执行一次[标准库三GET诊断](../../build/acceptance/plan61-remediation-20261002/browser-qa/api-harness/capabilities-readonly-20261004T074102540339Z-a42cedd2d12e.json)：未认证capabilities401、index200、内存中读取meta会话后的capabilities10秒超时，实际Python exit1。未输出或保存token/header/body，固定回环端口、每请求10秒、1MiB body cap，无重试。它复现受保护请求卡住，但不能证明具体阻塞操作。source日志此前为空且关闭access log，不能由日志推断handler入口。

独立[组件计时](../../build/acceptance/plan61-remediation-20261002/backend-source-diagnostic/capabilities-components-ae48dbcf27374b1db04bc367427a16e1.json)实际exit0，严格验证真实六字段source身份；get_build_identity耗时81.816ms，五个原目录检查各0.098–0.272ms且可用。该诊断复用原隔离环境路径，只读取Git和目录，未创建JobStore、发送HTTP或修改产品。它未在新进程复现卡住，不能当作API或EXE通过，根因仍未确定。

08:26Z仅向原source监督器TTY写一次stop。[原监督器持句柄退出记录](../../build/acceptance/plan61-remediation-20261002/browser-qa/api-harness/supervisor-20261003T170619265Z-2c39d05e-exit.json)确认Python真实自然退出0、force_killed=false、19163无剩余监听；监督器执行工具退出0。该辅助source尝试已正常收尾，失败记录继续保留。

[新原生启动交接](../../build/acceptance/plan61-remediation-20261002/native-harness-66bf1bc/future-command-handoff-corrected.md)的dispatch/common原样复制，watch仅一处02→03路径，PS5/7三脚本解析0、独立字节和根/参数审查通过。早期handoff转义损坏原件保留，以corrected版本为准。用户已明确恢复窗口并授权继续验收；旧run41c3f534父、子均由Sky正常关闭、持句柄确认自然exit0，helper/dispatch均0。

旧代理原stdin已关闭，stop写入失败；根代理核对同一Node身份、owner、完整命令、创建时间、Node/脚本哈希及19164唯一监听后，单独受控清理own Node37788，实际exit-1，无tree/parent/EXE/source信号。[动作与真实结果](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence/root-owned-proxy-cleanup-20261004T082158846Z.json)明确非自然退出，原wrapper真实退出码不可得。随后[独立就绪核对](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence/root-latest-native-ready-20261004T082356519Z.json)确认旧链六PID不存在、19161/19164各独占回环绑定成功释放，最新EXE/metadata/JS/CSS/三个启动脚本哈希一致、clean66、两个新隔离目录不存在，目标只有六个运行锁。以该实际收尾取代handoff原有的旧代理正常停止前置，不涂改历史结果。

## 最新6a包的真实原生验收（2026-10-04）

首轮 `64988281-970d-4f02-bb59-eab89021f2dc` 使用普通 `LOOP\StarryConnection`、显式隔离 `app-workspace`、新私有profile、19161服务和19164自有故障代理，CDP关闭。主代理复核了启动父43332、子15248、watcher30348、dispatcher7048的实际路径、参数、父链、owner、原始CIM与OS句柄创建时间以及6a EXE摘要；短观察句柄释放后，原watcher保留生命周期句柄。

### R04：唯一导入和四种重新核对分支

实际原生目录选择、预览2条运行/8文件并点击一次确认；代理收到唯一导入POST，真实服务已经200且body完成，再丢弃客户端回复。界面诚实保留不确定结果和“重新检查当前结果”入口。随后分别丢弃runs读取、workspace读取、两路读取，三个失败都显示对应错误、保留核对入口；最后不注入故障，手动重读两路200后才显示“状态和运行清单已刷新”。没有第二次POST或自动重导入。

[副本与清单核对](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-64988281-970d-4f02-bb59-eab89021f2dc/r04-native-copy-integrity.json)记录源和目标各8文件逐项SHA一致，唯一ledger事件包含2条运行、8文件，清单SHA为 `ad46e09ed834064a03697b64578dd289c14759b33b3b93e0c0ae5483f146302f`。[代理快照](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-64988281-970d-4f02-bb59-eab89021f2dc/r04-proxy-snapshot-summary-20261004T091321Z.json)记录71次请求/71次转发、upstream错误0、import请求1/上游200响应1，runs/workspace各命中2次故障，所有故障arm最终关闭。原生预览完整确认控件和失败/恢复图均由视觉子代理实际查看，主代理另看代表图，独立reviewer复核。

### R02：匹配身份、有效月份保持与空态恢复

真实A `demo/bright-sky` 的March选择经资料库刷新保持2024-03/1个月，baseline44.0、calibrated46.25按显示格式为46.3。只移走该隔离目标A四文件并真实刷新，页面选择B `demo/quiet-tree`、2025-09，baseline10.7/calibrated11.3、1 commit/1 contributor；没有把A详情留在B名称下。只移走两组隔离运行后，资料库0运行/0月/无月份，看板清空旧详情；恢复同一八文件并刷新后A全2024-01至05/5个月、baseline36.5/latest42.7恢复。

[隔离副本恢复记录](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-64988281-970d-4f02-bb59-eab89021f2dc/r02-restore-inventory.json)证明2运行/8文件逐项恢复一致。四种原生结果图由执行子代理和独立视觉reviewer查看；主代理复读恢复JSON并另看March与恢复图。合成运行只用于验收，不代表真实项目结论，也没有补齐缺失月份。

### R05：真实活动计数分支

选择同一来源得到“无变化2条运行/8文件”的合法预览，再创建本轮自有合法running夹具（非queued、`collector_started=false`），实际界面显示等待0/运行1，导入确认与工作区切换确认都保持disabled。切换候选仅为本轮自有空目录，没有实际切换。执行子代理以实际控件状态检查门禁，独立reviewer查看两张完整控件图；截图本身不替代disabled或无切换证明。随后取消候选切换、按预期SHA移除该自有running夹具并刷新恢复2运行/6月。0/0的其他阻塞分支在新可见实例继续，最终结果见后文。

### 长时间暂停后的白屏与正常退出

首轮在长时间额度中断后实际截图为白屏；AX缓存仍残留旧2运行/6月，不能当作可操作页面。主代理与子代理实际查看白屏，未盲点缓存控件或绕过输入保护。只读记录确认8副本与ledger未变、job JSON为0、marker不存在、五个检查锁均可短独占打开后立即释放。白屏根因尚未确定，新profile能显示页面不能被写成已修复该问题。

在自有浏览器确实关闭后，仅通过Sky正常关闭原生窗口。[父进程退出记录](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-64988281-970d-4f02-bb59-eab89021f2dc/process-exit.json)和[子进程退出记录](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-64988281-970d-4f02-bb59-eab89021f2dc/pyinstaller-child-process-exit.json)均为持句柄观察到自然exit0；helper结果为0。根代理独立确认四个own PID均消失，19161独占绑定成功并立即释放。该轮outer dispatcher真实OS退出码不能由helper结果代填；若原工具session不可取，继续登记unknown。

随后新run `541e3302-8ec8-497b-96f5-a8c27b3641df` 用同一6a包、同一已导入隔离工作区及新的私有profile恢复可见；父8260/子29628/watcher43956/dispatcher39956。主代理实际查看恢复图为A全5个月、36.5/latest42.7，并用[新的只读交接](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/root-latest-native-readonly-handoff-20261004T115734540Z.json)核对四进程原始身份、普通owner、6a摘要及唯一19161子进程listener全部通过。没有重新导入或修改真实用户偏好。

### 最新包只读浏览器的阶段记录

以下各轮均使用现有Playwright 1.62.1与系统Edge，在普通账户的自有headless上下文直连19161；未调用原生bridge、CLI、非GET控制操作或Hive月度接口。实际服务包身份0.2.1/clean66/build ID `plan61-20261003T133949Z-076dae3b`/artifact6a与本地文件一致；实际HTTP读到的JS/CSS文件名、长度和SHA均精确匹配正式staging，metadata有效。页面返回真实隔离2运行/6月、jobs0/0，受保护capabilities200。这个结果不能把前述辅助source API超时改为通过或解释其根因。

| 实际结果 | 已执行内容 | 失败与视觉限制 |
|---|---|---|
| [11:28轮](../../build/acceptance/plan61-remediation-20261002/browser-qa/latest-exe-readonly-20261004/results-20261004T112803059Z/acceptance.json)，runner `c80d4521…`，Node/launcher均1 | A全5个月与March子集通过；19个同源API GET200；SDK正常关闭 | 工具漏点顶层“本地工作台”，直接查内部资料库按钮超时；保留2图，仅算阶段性证据。 |
| [11:58轮](../../build/acceptance/plan61-remediation-20261002/browser-qa/latest-exe-readonly-20261004/results-20261004T115822141Z/acceptance.json)，runner `8b3b2f44…`，Node/launcher均1 | 最小导航修正后库2条真实卡片及设置包身份断言通过；390稳定根/body宽390、4个canvas适配，13列容器宽364/scroll930，滚动566后末列实际可见；22个同源API GET200；SDK正常关闭 | 首个月份弹层left12断言失败，没有保存该时点实际rect。6图逐张查看，390库图只有页首，表格图只有概览，均不能计目标视觉通过。 |
| [12:29轮](../../build/acceptance/plan61-remediation-20261002/browser-qa/latest-exe-readonly-20261004/results-20261004T122903283Z/acceptance.json)，runner `369607bc…`，Node/launcher均1 | Node总1秒几何deadline后顶部390×844弹层稳定四边12、面板去滤镜/z50、头部z40通过；库双卡fullPage、表末列和顶部弹层3张目标图经两名子代理逐张审阅；22个同源API GET200；SDK正常关闭 | 停在390×480触发器定位前提 `top>380 && bottom<=480`，未记录该时点rect，也未打开低高度弹层；后续内部滚动/操作/620/621和恢复1440没有执行。 |
| [13:02轮](../../build/acceptance/plan61-remediation-20261002/browser-qa/latest-exe-readonly-20261004/results-20261004T130218077Z/acceptance.json)，runner `36cb1ee4…`，Node/launcher均1 | 保留旧滚动后真实rect，并按实测42px高度留8px底边距；严格低位前提和弹层top12/bottom468通过，底部摘要/清除/取消/应用完整可见；30个API响应、异常数组为空，SDK正常关闭 | 只点一次March形成未完成草稿，便点击实际disabled的应用，12s超时。15图由执行代理逐张查看，独立reviewer另看低位触发器/弹层顶部/底部3图；月份应用/取消、620/621与1440恢复尚未完成。 |
| [13:22轮](../../build/acceptance/plan61-remediation-20261002/browser-qa/latest-exe-readonly-20261004/results-20261004T132207897Z/acceptance.json)，runner `425a1a25…`，Node/launcher均0 | 7场景全部通过；完整范围真实Apply/首March草稿disabled且5月保留/第二次同March自动应用/取消保持通过；620固定与621绝对定位、1440稳态恢复通过；42个API响应，六异常数组0，SDK正常关闭 | 21图全部逐张查看，独立reviewer另核低高度草稿/620/621/最后宽图。621外框/阴影左裁4px，文字按钮可见；最后宽图位于中段，不能替代初始顶部构图。headless结果不替代剩余native用例。 |

五轮runner前后SHA不变，HTTP/console/page/request/nonGET/external异常数组均空。立即resize时782，有限真实canvas稳定后及300ms再次检查均390，保留瞬时值、不放宽根宽阈值。第三轮实际记录入场动画：immediate left14.744995、scale0.985/currentTime0ms，两RAF后left13.34689，533.598ms稳定、动画finished320ms，最终left/top12、right378/bottom832；这证明新测量路径的早期rect受入场动画影响，不回填第二轮未保存的失败时点。稳定后的顶部图同时显示预设、5个月份及清除/取消/应用控件完整可见，截图不替代点击结果。第三轮11图由执行子代理逐张查看，独立reviewer另看双卡/表末列/顶部弹层；主代理复读实际diagnostic并查看代表图。

第三轮之后的独立静态检查确认，低高度阶段用 `scrollIntoView({block:'end'})` 后立即断言，未调用已有alignTrigger；42px按钮最小高度不能单独解释缺失的实际rect。当时不能分辨top或bottom条件、更不能判产品新缺陷。随后proposal保存旧滚动后的真实viewport/scroll范围/rect，再按实测高度留安全边距构造同一严格低位前提；产品CSS、12px和原低位阈值不变。准备与审查没有计作live通过。

第四轮实际测到旧 `block:end` **之后**按钮top438.46875/bottom480.46875，窗口scrollY244/max5164；动态目标top430，请求scrollY252.46875而浏览器实际252，220.458ms后三个稳定样本给出top430.46875/bottom472.46875。记录没有旧滚动之前的样本，也不能回填第三轮失败时的值。弹层内可纵向滚动，顶部和底部3张新增关键图经主代理与第二名子代理实看，均390×480。底部蓝色应用按钮图发生在选月之前，不能反推后续禁用状态。

实际源码与执行步骤的独立复核确认，`pickerApplyDisabled` 在草稿有开始月份而无结束月份时为true；首次March只设置开始月份，第二次同March才完成单月并自动应用。第四轮失败属于工具序列与交互契约不符，没有产品禁用逻辑缺陷证据。第五轮仅修低高度操作：完整范围下真实点击应用；首次March核对disabled及已生效范围不变，第二次完成单月自动应用，再保留取消、全范围、620/621和宽屏恢复原门槛。源码和正式包未因验收工具修正而重建，旧失败原件保留。

### 541e原生宽窗口与控制授权限制

新run已实际查看并保存任务中心、资料库、设置身份上下两页的4张1268×854图，第二名视觉reviewer逐张核对完整SHA和真实内容，主代理另看资料库与身份上部图。资料库显示 `app-workspace`/本地文件、2运行/6个月、2024-01至2025-09；设置页显示0.2.1、build ID与提交标识、工作区干净、构建已核对、任务执行器未启动。页面可纵向滚动；资料库截图下方内容不全在视口内，不以这张图声称两条完整运行卡片可见。这些只属于宽窗口证据。

尝试最窄窗口前，Sky实际返回 `user input was detected in this window; call get_window_state before continuing`，fresh状态随后报告最小化。执行子代理从fresh list选中唯一窗口3870758，按Computer Use恢复指引只重试一次激活/状态读取，最终为 `Computer Use app approval timed out`，没有取得新可靠状态。该次后未使用旧控件/坐标、重建工具session或更换原生接口，也未写剩余R05夹具或关闭应用。主代理已请求用户恢复窗口并处理应用控制授权；原生最窄和剩余0/0阻塞依赖该条件，不由宽截图或headless页面替代。

### 第五轮结果与当前收尾边界（2026-10-04）

主代理与第二名reviewer分别审阅425副本相对36cb的全部有限差异，静态检查通过；以[13:21新的进程身份交接](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/root-latest-native-readonly-handoff-20261004T132103611Z.json)授权唯一一次执行。[启动器实际结果](../../build/acceptance/plan61-remediation-20261002/browser-qa/latest-exe-readonly-20261004/launch-runtime-20261004T132207548Z-6854deb5/process-result.json) SHA `497089388dae44918a5ba3724588c4bb607814c79ea65a4f59b90b3f81d3c6f8`，Node35080本次创建13:22:07.5883073Z，普通Starry非管理员、句柄固定至自然退出，Node和启动器实际均0。验收JSON SHA `5736ce88fbe4f15a20a3284e90698ac098ce55739b7031471e636c8e3b8fac1e`，status passed/failure null，SDKclosed true/close_error null；runner前后425不变。0.2.1/clean66/076dae3b/EXE6a与实际served JS ef0f…/CSS12285…再次精确一致。42个API响应，HTTP、console、page、request、nonGET、external异常数组均0；无native bridge、CLI或业务数据修改。

执行视觉子代理逐张查看21图并复核SHA/尺寸，[独立视觉记录](../../build/acceptance/plan61-remediation-20261002/browser-qa/latest-exe-readonly-20261004/results-20261004T132207897Z/visual-review.json) SHA `4a217bf76972b859cb3eb9a9d6b79b45985e1da923998ee3cd1723a3020ec706`。第二名视觉代理另看4张新增关键图，主代理也逐张查看这4图并复读实际geometry。首次March画面为“2024-03 — 请选择结束月份”，应用呈disabled；真实断言确认生效范围仍5月，第二次同March后只有March，取消仍保留March。620图dialog left/top12、right608/bottom832，fixed；621实际left=-4/top73.75/right577/bottom407.75，absolute，panel z20，文字/控件全部可读，轻微外框与阴影裁切不称无裁切通过。1440恢复后的根/body宽1440，两帧稳定后和后续稳定检查一致；最后宽图处于页面中段，顶部构图仍以初始宽图为依据。此处只接受7个自动化场景及如实限定的视觉结果，不替代原生用例。

61.1–61.5代码补修已完成。queued/running均0时的坏任务、恢复标记及持锁阻塞已完成下述API-only检查。此处原先把三种原因都列为原生两入口必测，是对计划的过度扩展：计划第8、9、13节要求准确的共享门禁、真实新EXE的阻塞与恢复，并未要求三种原因乘两个入口的原生矩阵。原生使用坏job代表0/0中性分支，验证两个入口及恢复；marker和持锁仅接受API-only证据。该范围不降低禁用、恢复、最小窗口、自然退出和最终125保护的门槛；原生补充及其真实结果在后文记录，不能以旧interim或自有8文件稳定性核对代替最终保护。

原生依赖项需要用户恢复窗口并处理应用控制授权，尚未收到该次恢复的回复；失败时点的旧控件、旧坐标不会继续使用。当前隔离实例、dispatcher原session5536与proxy原TTY77088由执行代理保留，未强杀或重启。后续R05夹具只用于下述API检查，已全部清理，没有恢复原生UI操作。长暂停白屏仍登记根因未知。八份管理文档按已验证阶段同步，整体Plan61保持实施中；新文档提交不改变正式包来自clean66的身份，不触发重建。

### R05：零任务阻塞的 API-only 实测（2026-10-05，本机时区）

这一步独立验证最新6a EXE的固定回环服务，不启动浏览器、不调用native bridge或生产CLI。以[18:11进程身份交接](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/root-latest-native-readonly-handoff-20261004T181110055Z.json)确认原541e四进程身份、普通Starry owner、EXE6a和唯一127.0.0.1:19161子进程监听均匹配。执行时Git为clean `3cc361b`；PowerShell同块实际确认Starry非管理员及固定Node/Python/runner/helper哈希。Node直接执行方式记录实际退出码，不提供额外Node PID或句柄观察器证明。

首次[API失败记录](../../build/acceptance/plan61-remediation-20261002/browser-qa/latest-exe-readonly-20261004/results-r05-api-20261004T174250921Z/acceptance.json) SHA `02c99c04b2601dceaaf4e4313320c7b68ebbbb823cc70e31e7a3d4f195bc513c`，actual Node1。坏job场景本身passed、helper创建/删除各0，移除后恢复；随后marker创建返回的stdout无法解析，stage仍沿用前一恢复步骤。旧报告没有该marker action实际exit/stderr，不能补造字段或误称恢复失败。离线[修正路径裸import复现](../../build/acceptance/plan61-remediation-20261002/native-qa/backend-marker-diagnostic/curated-import-bare-import-result-rootcorrected.json)实际1，确认Python -I -S导入curated_import时在api/curated顶层缺少dotenv；无构造器、workspace、HTTP或env内容读取。首次探针自己repo层级算错也保留，不作为依赖证据。

仅在ignored QA工具中改为生产同形四字段marker、同目录独占temp和Windows rename拒绝覆盖；shared operation lock、路径/reparse与SHA删除门槛保留。主代理及独立reviewer另修复“open失败仍清理未owned temp”的边界，最终helper SHA `4b7d076072e6e48f4d390b53c0305f2a2f814d7b7f44c07891bb6ebb5d3b390e`；diagnostic runner SHA `4ffb57e70491144bd747e7e6147c2b127d0b826a9ce8af28f3e4fe999881df11`，解析前保存actual exit/输出字节行数及脱敏stderr分类。旧helpers、旧失败记录均保留，产品源码和正式包未改或重建。

获批的第二轮只执行一次。[API实际报告](../../build/acceptance/plan61-remediation-20261002/browser-qa/latest-exe-readonly-20261004/results-r05-api-20261004T181326340Z/acceptance.json) SHA `395196d2357879e63d7816b884edb9df82c0c557b69fc4f33f884d0eb711364d`，UTC18:13:26.341至18:13:28.763，Node/外层实际0、同步完成，无tool session；status passed、三case通过、17个GET、failures为空。包身份保持0.2.1/clean66/076dae3b/EXE6a，helper与runner前后哈希不变。

[执行结果摘要](../../build/acceptance/plan61-remediation-20261002/browser-qa/latest-exe-readonly-20261004/results-r05-api-20261004T181326340Z/execution-result.json) SHA `94d1353413ef886f8bfcb0acfab228d6320b44276499eb5788a581fdae4bd5c9`来自已返回的原exec_command输出，没有补跑进程或API查询。它记录同块PowerShell身份、Node/外层实际退出码与前后哈希，并将未独立观察的Node PID、owner、创建时间、Python-after SHA及单独stderr流留空；不将摘要称作额外OS生命周期证明。

| 隔离故障 | queued/running | worker / can_import | jobs API | provenance |
|---|---|---|---|---|
| 坏job JSON | 0/0 | false / false | 503 job_storage_unavailable | known |
| 恢复marker | 0/0 | false / false | 200空 | unavailable |
| 持有operation lock | 0/0 | false / false | 200空 | known |

初态、每次清理后及最终共五次核对均passed，can_import=true、worker=false、2运行/6月、jobs空。源与目标各8文件及2084B ledger SHA `ad46e09ed834064a03697b64578dd289c14759b33b3b93e0c0ae5483f146302f`逐次保持，jobJSON0，marker/坏job已移除。四次create/remove自然exit0、stdout各1非空JSON行、stderr无；持锁helper40232只通过本次stdin release并自然close0，state released。报告未保存session token、HTML、API正文或raw stderr。

主代理复读并核对完整报告，独立reviewer另核事实。在此API检查时点，只接受后端API契约与私有夹具恢复；当时原生两个入口、最小窗口及最终125保护尚待，不能仅凭API结果判61.6通过。

## 授权恢复后的原生补验（2026-10-05）

用户处理应用控制授权后，沿用最新6a EXE、已导入的私有 `app-workspace` 和新私有profile，当前run为 `ddbf77f1-c417-4b45-8f80-d5c92f240df8`。父7996、子1512、watcher43828及dispatcher3212的owner/路径/创建时间与原记录一致；主代理恢复时另做只读CIM核对，不把交叉代理的“Unknown process id”当作进程退出。实际USERPROFILE为本run的私有 `UserProfile`。目录选择器缺少该处Desktop的错误保留，仅补齐经路径和reparse检查的私有叶目录；先前补到profile上级的空Desktop保留为错误夹具，不声称它修复了chooser。恢复时三张实际显示Codex的截图与AX不匹配，已排除验收，没有对Codex界面输入。相关原生弹窗在新鲜、匹配的最高层截图绑定上正常关闭后，目录选择流程恢复。

执行代理反复向内拖动后，报告截图尺寸保持808×594；源码配置为 `min_size=(820,600)`。二者分别是源码参数和含原生标题栏的截图像素，未核实底层单位映射，不换算为client area或宣称二者精确对应。991×854只作为窄窗口示例。六张窄/最小窗口图涵盖看板选择器、月份弹层、资料库摘要和两张完整运行卡，均经视觉子代理实际审阅；最小窗口月份弹层左侧外框贴边/轻微截边，文字、预设、清除/取消/应用控件可见。看板首帧下方分数处于可滚动区域之外，不用该帧证明分数。

坏job仅创建并按SHA删除两次，四次helper实际exit0，无第三次夹具。第二次存续期间，先在已有导入预览上刷新并等待加载完成，再取消内存预览、只选择固定空目录 `r05-workspace-target-64988281`。两入口分别实际显示“当前无法确认工作区操作条件”和中性恢复指引，确认导入/切换并重新打开均disabled；未点击实际确认。对应[当前状态摘要](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-ddbf77f1-c417-4b45-8f80-d5c92f240df8/r05-stage2-workspace-status-summary.json)仅bootstrap加一次workspace GET，4秒超时、1MiB上限、无重试，200、queued/running=0/0、worker=false、can_import=false，不保存正文或会话值。精确移除后，两入口分别有刷新落定后的enabled图；最后取消待选，仍为原隔离工作区，未执行导入或切换。

[最终视觉记录](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-ddbf77f1-c417-4b45-8f80-d5c92f240df8/visual-review-minimum-and-r05-final.json) SHA `25460c8057cf76265b1f0d3b74b7d2ecc45d5eeec57eb52afef811d30d7be9b9`，含11张逐张实际查看的图，视觉待补项为空。主代理另实际看关键门禁和恢复图、完整复读JSON。stage1 blocked图截掉门禁，且AX仍包含加载片段，不单独接受为稳定门禁；stage2全可见图补足证明。两份stage1 sidecar把计数写错（blocked口述2/2，restored写2/0），最终视觉记录以像素及源码run级分类纠正为copy0/unchanged2，原图/sidecar/partial均保留。视觉记录中的“logical units”仅是reviewer给源码参数的标签，本报告不据此推断未验证的映射。所有这些图仍是两条合成运行、6条月份记录，marker和持锁分支仍仅接受API-only结果。

[最后隔离恢复核对](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-ddbf77f1-c417-4b45-8f80-d5c92f240df8/r05-final-restoration-audit-20261005.json) SHA `71b3e4ae12bc55349cc6497c84de0d81536c1a1066baa3ba60a3c0907b7a1d53`：source/target各8文件，集合及8个expected/source/target SHA逐项相同；ledger2084B SHA仍为 `ad46e09ed834064a03697b64578dd289c14759b33b3b93e0c0ae5483f146302f`；jobs JSON为空，active/badjob/marker夹具均不存在；operation lock一次非阻塞探测成功并立即释放，前后1B及SHA相同。主代理完整复读实际create/remove和恢复记录。原生补验在此收口，随后仅进行当前链自然退出、最终保护及用户要求的原成果窗口恢复。

## 最终进程与文件保护（2026-10-07）

最后ddbf业务实例已在10月5日正常关闭：[父进程记录](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-ddbf77f1-c417-4b45-8f80-d5c92f240df8/process-exit.json) SHA `2b376d3e5406d47d9fb807fcf4ed452a7704b85db5aa3cd9bed3f86f0756f75d`，父7996实际OS退出时间07:27:40.3683187Z、exit0；[子进程记录](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-ddbf77f1-c417-4b45-8f80-d5c92f240df8/pyinstaller-child-process-exit.json) SHA `db5aea1ddbd6c1e3129745340ce28bb533560a6df2f28645b0d3e9fe648e8aa8`，子1512为07:27:40.0393441Z、exit0。两者均由先前核验的OS句柄固定至退出，natural=true、signal/force=false。[dispatcher记录](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-ddbf77f1-c417-4b45-8f80-d5c92f240df8/dispatch-result.json)记helper_exit_code=0；中断后原工具session不可恢复，其外层码不从Unknown反推。

临时proxy原TTY中断后不可恢复，固定源码仅支持stdin停止；原计划第9/13节允许准确身份的自有辅助进程受控清理，并要求如实记录unknown。准备脚本时主代理发现StrictMode下缺失cleanup键的catch错误及顶层状态未同步，最小修正并独立复审；原版本保留。唯一v2执行在动作前返回RuntimeException/action_taken=false、helper1，未生成清理JSON；[失败观察转录](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-ddbf77f1-c417-4b45-8f80-d5c92f240df8/proxy-single-process-controlled-cleanup-v2-failure-observed-20261007.json) SHA `2673abd725ca184d824c66b42aa523309170a123d33fa775e30e08e4f2930d95`明确外层结构化码未留存，只记录命令传播依据。增加受限错误定位后的[一次默认只读v3预检](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-ddbf77f1-c417-4b45-8f80-d5c92f240df8/proxy-single-process-controlled-cleanup-v3-preflight-20261007.json) SHA `4ffa2c238b091c33d808b0b20f2631ed7dc1042ec03deb12fe693855748e3a74`为proxy_process_absent/line142、action=false，实际outer1、session=null；摘要解析失败留null，状态来自保存的输出，不补造Node码。

主代理随后独立执行[当前缺席与端口释放检查](../../build/acceptance/plan61-remediation-20261002/native-qa/harness-evidence-66bf-native/run-ddbf77f1-c417-4b45-8f80-d5c92f240df8/root-proxy-absence-and-port-release-20261007.json) SHA `25fe133b1506f2641aa38513ea626ae51704a5456e253b15c6d6a941e3b58551`，普通Starry、非管理员、实际outer0：固定PID32616和该proxy文件名对应Node进程均0，Studio进程0；19161/19164无监听和已建立连接，各独占bind成功、Stop成功，后置监听仍0。没有发Kill、操作父进程或进程树。原Node及原wrapper退出码未知，未观察自然退出，不把当前缺席写成自然0或受控-1；较早proxy的受控-1仅属于历史实例。

最后一次[125项保护结果](../../build/acceptance/plan61-remediation-20261002/protected-after.json) SHA `dfbbf8ba687bd0a905678f6abe9b8f95aa8bd687f3d7a111b52b8f5758df365f`，固定Python `-I -S -B protection.py after`实际0，differences为空；源curated60、Plan60副本59、旧EXE4、旧shortcut1、旧build-info1逐项保持。[最终保护与包身份摘要](../../build/acceptance/plan61-remediation-20261002/root-final-protection-and-package-20261007.json) SHA `8749ef669f75c9c3062fb488c095f034f59dc978b62a42a5ff47ad00a48bf86f`，主代理实际outer0，重新核对新EXE6a、sidecarc397、JSef0f、CSS12285、旧候选22df及新lnk6c，大小/SHA全一致，PE和metadata均0.2.1/clean66/076dae3b。保护清单仅覆盖这些必要非秘密文件；真实偏好、.env、raw及标注/实验材料依靠scope隔离，未读取正文或直接改写，不宣称这些内容被全量哈希。

## 原成果正常入口与尚未完成的视觉核对（2026-10-07）

新目录的 `ProjectHealthStudio-已有项目结果.lnk` 1415B/SHA `6cfe82a4f0481855667c98f2cf1dc781aa2ef15d1fa331dee7e7bd23bf193808`，target为最新6a EXE，参数显式指向保留的Plan60 workspace和8766，COM元数据此前已回读。冻结的Explorer启动helper只调用一次；[采集失败说明](../../build/acceptance/plan61-remediation-20261002/browser-qa/launch-existing-plan60-capture-failure-20261007-once-only.json)记录V8中TextEncoder未定义，原helper stdout、dispatch状态、session及实际码均未留存，保持unknown，没有重新启动来补码。

主代理独立只读实测[当前正常实例与原成果](../../build/acceptance/plan61-remediation-20261002/browser-qa/root-existing-plan60-current-app-readonly-20261007.json) 2343B/SHA `18f196d7b7807069f363f5cfa9074abbb3af9a75c237af259168e249e055a8c8`，实际outer0。普通Starry非管理员，Explorer11676→父33604（08:00:38.4777655Z）→子22336（08:00:38.7320181Z），父子路径/SHA6a、参数和新创建时间均匹配；唯一127.0.0.1:8766监听属于子22336。只读一次public runs GET，10秒/1MiB上限、无proxy/cookie/redirect，200；7仓库、15运行、period_count合计230。仓库集合为django/django、fastapi/fastapi、githubtraining/hellogitworld、octocat/Hello-World、pallets/flask、pandas-dev/pandas、psf/requests；它们不是私有QA的两个demo。报告不保存正文/会话信息，也不据本次成功回填启动helper0。正常应用按用户授权启动，工具没有读取或直接改写真实偏好正文、清理缓存或更改主题。

原生视觉子代理fresh选中唯一Studio窗口201154。激活后[1268×854原图](../../build/acceptance/plan61-remediation-20261002/native-qa/normal-existing-results-20261007/studio-window-white-after-activation-201154-20261007.jpg) 29385B/SHA `8cba09f90bf33e75b0da8a69a608693afba64eaa54509ad55b1ad5a8b5b841e1`仍是白色客户区。只点击当次截图可见的原生最大化按钮后，[1707×912原图](../../build/acceptance/plan61-remediation-20261002/native-qa/normal-existing-results-20261007/studio-window-white-after-maximize-201154-20261007.jpg) 30368B/SHA `d6ecdd2e7d9893cf65baa7da2ce8603ec5cf397edec2b198f9d5c6d3da0b7cce`仍白；两份sidecar SHA分别为 `3c8fd9385d3dcc8b98d4fde8797a0a7e96fd0c6283e86f6a0516a069499f0249` 和 `8729e5460a7bc21be87af16f3570680ee36bceabf3f1cc138d001b1af78c72ff`。主代理和被动视觉子代理均实际看原图，不能认定正常页面通过。

两次fresh AX均有django/django和2025-01至12的12月看板文字，与截图不符。随后只尝试fresh AX中唯一顶层“本地工作台”按钮（当次index24）；Sky报 `point (22850, 21558) is outside window bounds { originX: 0, originY: 0, width: 1707, height: 912 }`，未发生点击、没有导航，不用坐标回退。主代理08:22:40Z只读进程检查实际0，子22336 Responding=true，browser/renderer/gpu及utility后代在；只保留角色和生命周期元数据，没有输出命令正文或数据目录。当前无法区分界面实际白屏与捕获/坐标异常，已向用户询问实际窗口现象；两张图是视觉失败证据，不用AX或旧合成图替代。

独立只读源码检查确认App/header/footer在加载、空态、失败时仍应存在，CSS无整个根树隐藏规则；桌面使用pywebview6.2.1、`debug=False/private_mode=True`和临时WebView2目录，没有paint/reload恢复门槛，浏览器accelerator按debug关闭。因此不猜F5/Ctrl+R可用，不擅自改GPU或全局设置，也不据private环境可见归因为真实profile损坏。辅助浏览器绘制诊断只用于分辨页面与原生路径，另行登记，不能转记原生通过。原计划61.6已按隔离普通用户入口门槛完成；当前原成果窗口像素仍未确认，八份管理文档如实同步，正式包不因文档提交重建。

### 同服务辅助浏览器诊断（原生视觉仍待核验）

本会话可用列表没有Browser插件，按frontend-testing-debugging的fallback复用已安装的Playwright1.62.1、Node24.15.0及系统Edge，在全新无头context访问正常实例的8766。范围仅为首页与资料库渲染、摘要和一次普通导航；同源静态及runs/reports/run-detail/workspace GET可访问，jobs/capabilities/Hive GET在客户端明确abort，其他来源及非GET也阻断。报告不保存请求头、令牌或API正文，没有调用nativeBridge或控制POST。

[首轮runner](../../../归档/验收记录/Plan61/plan61-normal-render-20261007/normal-render-readonly.mjs) SHA `82eb90ecbdb0e02a4699b12f603570a7d1da98ebb001cd2dfaec2b75753cca04`语法检查0；[首轮结果](../../../归档/验收记录/Plan61/plan61-normal-render-20261007/result.json) SHA `a6b592a853b4ae55c03448b8df6e3dc9abde5fa9ada018a295ce6c40bcddad69`，live Node及外层实际各1、原session68551轮询自然结束至null、browser.close完成。首页已有真实django/2025全年及71.3/73.3双模型图；顶层“本地工作台”点击后，runner误用不含DATA kicker的button accessible name“数据资料库”而超时，未测资料库。console读取了函数属性而非调用，3条保存内容不是有效console错误证据；pageerror为空，3条requestfailed均为预先abort。[首轮视觉复核](../../../归档/验收记录/Plan61/plan61-normal-render-20261007/visual-review.json) SHA `5292d9f8e74aee71780c36b91cfddee3774065e376e9338c61f470eb28b4bf3b`如实登记缺陷，原件保留。

只修QA后，在另一个新目录保存[更正runner](../../../归档/验收记录/Plan61/plan61-normal-render-20261007-corrected/normal-render-readonly-corrected.mjs) SHA `3ff7ce41c201f1e638bec0d5049f4c142d2abd6732bed1f04d1b74f78f6173a4`：使用模板实际可访问名`DATA 数据资料库`，调用console的type()/text()，以summary article标签/值精确核对7/15/230，避免汉字旁word-boundary误判；卡片selector经模板及已有QA核对后保留。一次语法检查0，一次live Node/outer实际0/0、session=null、browser.close=true，没有再扩大场景。[更正结果](../../../归档/验收记录/Plan61/plan61-normal-render-20261007-corrected/result.json) SHA `0e1137679ad1d6fd237b9160276a09bb99407eb5f94c901f9a2a396839e1dd7d`为passed_readonly_render_scope_limited。

[首页图](../../../归档/验收记录/Plan61/plan61-normal-render-20261007-corrected/dashboard-first-view.png) 1440×960/219181B/SHA `63deb85a9adcd4f9f550437ce39c17a89fc18a937aa67237a052c0b07a9dc409`；[资料库汇总图](../../../归档/验收记录/Plan61/plan61-normal-render-20261007-corrected/library-overview.png) 1440×960/180584B/SHA `e980be5550d5b14bff259ccce33397185b6862b59e64345f63bfb18d715dd5a9`；[运行卡片图](../../../归档/验收记录/Plan61/plan61-normal-render-20261007-corrected/library-run-cards.png) 1440×960/77114B/SHA `eb4c9fc72e1985960c2eb3b2fa90d8d8869cab7e96ddc20b62d49e9e5e17c02e`。视觉子代理三图逐张查看，主代理另看首页与汇总并复读结果。页面汇总实际为7仓库/15运行/230累计月份/15健康度可用、覆盖2013-06至2026-07；DOM中15运行卡片含前文相同7个唯一真实仓库，不声称一张卡片截图包含全部卡片。[最终限定视觉复核](../../../归档/验收记录/Plan61/plan61-normal-render-20261007-corrected/visual-review.json) SHA `e43a156ff1bf900d0689263f019868825eda3b17134100d13a239268edda8a85`。

更正轮实际console有3条ERR_BLOCKED_BY_CLIENT，均对应runner明确abort的Hive/jobs/capabilities GET，不能写为零console错误；pageerror与框架错误overlay均无、未匹配请求失败为空。该证据证明同服务的首页和资料库能够渲染，不能验收被阻断功能、证明原生像素、认定白色截图根因或回填一次正常启动helper0。产品源码、构建和正常用户数据没有因辅助诊断改动；原计划61.6已按隔离普通用户入口门槛完成；当前原成果窗口像素仍未确认。

## 完成审计（2026-10-07，按原计划收口）

独立审计逐条核对原计划61.1–61.6及§8/9/10/13，构建代理另审61.3与正式构建门槛。原§9要求真实新EXE的普通用户入口、宽窄窗口和交互，并明确故障仅在隔离workspace/config夹具内注入；没有指定原有7仓库/15运行/230月度记录必须另做一套原生矩阵。此前将当前原成果窗口的可靠取图追加为整体完成门槛，属于主代理扩大范围，本次纠正该状态，不删改原计划要求，也不把辅助浏览器转记原生通过。

| 原要求 | 已检视的实际证据 | 结论 |
| --- | --- | --- |
| 61.1 根身份、内部目录/锁链接及worker边界 | `4d3102d`、`6dfa2c8`；专项回归及真实junction、源/外部目标保护，见本报告61.1段 | 完成 |
| 61.2 运行/详情/月同步及旧响应失效 | `c83c567`；生产共享刷新回归、6a原生R02和真实浏览器March/A失效/B详情序列 | 完成 |
| 61.3 clean前置/后置门禁、输出与失败边界 | `f242c45`；PS5.1.26100.9444/7.6.5各15 passed及各边界日志0；dirty前trace为空，构建期间变更不写成功身份 | 完成 |
| 61.4 不确定导入双读取与过期对保护 | `c6088d4`；最终39/39，唯一实际POST后失败/重试核对、ledger唯一事件及8副本恢复 | 完成 |
| 61.5 活动任务/0任务其他阻塞、中性门禁与恢复 | `c1109a0`；前端/桌面相邻测试，running1原生及0/0坏job两入口禁用恢复；三原因合计17个GET-only API0/0（含marker/锁） | 完成；非三原因乘两入口原生矩阵 |
| 全量Python、compileall、两类CLI help、前端test/build | 冻结集成六命令实际0；576 passed/1 optional skip/2 warnings，前端41；CSS `66bf1bc`另有41/构建0 | 完成；跳过及警告保留 |
| 新目录、clean源码与正式包 | formal-build-20261003记录实际参数03/03、源码clean66、wrapper/npm/PyInstaller0；实际EXE6a/sidecarc397/0.2.1/076dae3b | 完成 |
| 新EXE普通用户隔离原生、宽窄/最小/选择/失败/阻塞恢复 | 最终11图由视觉子代理逐张审阅，R02/R04/running1与0/0恢复、最窄数据图俱全 | 完成；轻微外框裁切、像素单位映射限制保留 |
| 新资源浏览器布局/交互 | 新6a对应7场景实际Node/outer0、21图逐张审阅、390/低高度/620/621/1440及13列局部横滚 | 完成；旧4轮失败原件与621外框限制保留 |
| 业务EXE自然退出及自有辅助资源 | 最后ddbf父7996/子1512固定句柄自然0；ddbf dispatcher记录helper_exit_code=0，19161/19164独占绑定释放 | 完成；原proxy/TTY及一次正常启动helper码unknown不回填 |
| 原保护清单与秘密隔离 | 原125项after实际0/差异空；正常入口后同一清单当前补审仍0/差异空，源60/Plan60副本59/旧EXE4/旧lnk1/旧身份1 | 完成；其他内容按scope隔离，不宣称全量秘密哈希 |
| 新包与证据ignore、用户文档和独立提交 | 产品逐项提交、包/夹具/本机图均ignored；8MD当前/历史状态及限制、链接/diff和限定提交核对 | 完成 |

主代理当前Git核对实际0：HEAD `9dfcd227c68ce44038ba8f5e80edb3575adf48eb`时工作树干净，`66bf1bc`至HEAD仅8MD，无产品变化。当前重哈希EXE17149114B/6a、lnk1415B/6c；初次侧写检查误猜文件名`build-info.json`而只完成两项，不计完整包核对，随后从实际文件列表找到`ProjectHealthStudio.build-info.json`并严格核对534B/c397，metadata仍为0.2.1/source66/dirty=false/076dae3b，实际outer0。当前[正常入口后125项补审](../../build/acceptance/plan61-remediation-20261002/protected-current-completion-audit-20261007T091048890365Z.json) SHA `1c41cdf0c1d1d808676b81b6f8b1c85d4ab7ac74fab02655cd02de368c72c61d`，实际outer0，沿用冻结protection.snapshot，拒绝重解析路径，仅检查相同125项；原baseline307c与afterdfbb保持，没有覆盖它们。本次排除声明指检查工具的读写scope，正常应用仍按用户授权启动。

构建证据有两项口径限制：正式result未另存“两个目标目录原先不存在”的独立布尔值，该条件由实际成功wrapper预检和脚本门禁控制流支持；identity-summary/postbuild里的npm_warning_line_count=0为旧匹配器漏报，[warning review](../../build/acceptance/plan61-remediation-20261002/formal-build-20261003/build-warning-review.json)已确认Vite大chunk警告，不能称无警告。这些限制与203条PyInstaller warning及两项missing hidden import继续保留，实际构建和新EXE验收成功。

当前原成果窗口的追加观察仍未验收。新一次fresh读到Studio/201154与8766的django AX，但图像观察出现Codex错窗；仅一次文档支持的目标激活后，工具自动展示似为Studio，缓存同次唯一screenshot-0的data URL落盘后却实看为Codex。保存源码取的是同一fresh state，未依据过期索引输入，未作进一步导航或换接口。新JPEG及原sidecar保留且不计通过；首次correction误抄JPEG SHA后，也以CreateNew的[correction-v2](../../build/acceptance/plan61-remediation-20261002/native-qa/normal-existing-results-20261007/studio-dashboard-restored-after-activation-201154-20261007-correction-v2.json) 1758B/SHA `030ba3c69d82d80a3cd6003a4483c267f54978051543ca9effa2f6bc703ef2ec`明确supersede并标为无效。观察不一致发生层级未知，不能认定应用实际白屏或已恢复；用户实际屏幕现象尚未回复。原隔离11图与业务交互证据不因此改写，本次没有产品修补、GPU/profile改动或重复导入。

完成结论限定为本计划61.1–61.6的实现、原门槛验收和交付；当前原成果有7仓库/15运行/230月度记录，API及同服务辅助浏览器三图已证实，正常用户窗口当下像素未确认如实留在未验收观察中。其他计划的Hive在线、真实网络采集或标注/实验结论不在本轮完成声明内。
