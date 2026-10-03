# Plan61 复审补充实施与验收（2026-10-02）

本记录承接 [61.1–61.6 计划](../plans/plan61_review_remediation_2026-10-02.md)。当前状态为实施中，开工 HEAD `a72fd63`、工作树与暂存区干净。此前 [普通用户无数据恢复](desktop_empty_data_fix_2026-10-02.md) 保持历史完成，本轮处理 R01–R05 的代码与集成交付。

| 项目 | 当前结果 | 提交 |
|---|---|---|
| 61.1 根身份与内部路径保护 | 首补149/12 junction，内部锁191、映射38/真实红绿复现及独立复审通过 | `4d3102d`、`6dfa2c8` |
| 61.2 运行身份与详情同步 | 33项及build通过，错误清空修复后独立复审通过 | `c83c567` |
| 61.3 clean 构建预检 | 两engine15项及边界脚本通过，独立审查无阻塞 | `f242c45` |
| 61.4 导入核对刷新结果 | 39项/build、旧pair迟到与独立审查通过 | `c6088d4` |
| 61.5 阻塞文案 | 前端41/desktop41/build与独立复审通过 | `c1109a0` |
| 61.6 集成与正式包 | 六项集成命令exit0；待clean正式包与真实原生/浏览器视觉 | 源码已提交，构建前记录待提交 |

实施责任：三位已授权的 `gpt-6-luna / max` 子代理分别完成后端、前端和构建脚本；主代理审查、保护复核、文档及独立范围提交，视觉验收复用子代理。证据保存在 ignored 的 `build/acceptance/plan61-remediation-20261002/`，本机截图不提交。

保护范围包含原始 curated 白名单文件、Plan60 workspace 聚合副本、四个旧 EXE、既有构建身份和快捷方式；仅对必要非秘密文件计算哈希。真实用户配置、.env、原始 raw、标注/实验资料不读取正文、不写入。普通用户 GUI 验收将显式使用隔离 workspace/config 和独立端口，不操作旧8766。

环境核对：Python 3.12.10、PowerShell 7.6.5、Windows PowerShell 5.1.26100.9444、Node v24.15.0、npm 11.12.1。当前测试、正式 build identity、真实图形与进程退出结果将在执行后补充；历史测试或 mock 不计为本轮通过。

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

worker 首補冻结结果：`python -m pytest -q -rs tests/test_control_api.py tests/test_curated_import.py tests/test_local_app.py tests/test_desktop_app.py tests/test_desktop_delivery_contract.py` 为149 passed、1 skipped、2 warnings，14.22s、exit0，原始日志为 `backend/owned-targeted-final2.log`。唯一 skip 是既有 local_app 目录 symlink 权限不可用；真实 Windows junction 用例没有跳过。两条 warning 分别来自 Starlette httpx 与 AnyIO BlockingPortal 弃用提示。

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

## 0.2.1 交付准备（尚未正式构建）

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
