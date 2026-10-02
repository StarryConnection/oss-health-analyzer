# 计划61：桌面无数据反馈与修复记录

日期：2026-10-02。开工源码：`026c102`，工作树干净。

状态：修复与验收完成。普通用户最近工作区已恢复，默认8766的无参数EXE实际读出15运行、230条月记录；浏览器四图及原生新窗口均由子代理实际查看，新窗口保留供用户使用。用户最初附图显示零运行，并明确直接双击EXE；先前Plan60验收使用显式工作区，本轮补齐实际bare启动。

## 调查过程证据

- 原生子代理Sky枚举确认唯一Project Health Studio窗口来自`dist/windows-plan60-20261002/ProjectHealthStudio.exe`；不是仅根据截图推断版本。
- 主代理只读基线：原始curated共60文件（59聚合文件及根README）、Plan60已交付workspace有59个聚合文件；四个现有EXE及Plan60快捷方式摘要已保存。
- 用户原图按字节复制到ignored验收目录并核对SHA一致，原附件未修改。
- 原生子代理确认实际服务PID36928，创建时间为本地`2026-10-02T15:04:03.7109659+08:00`，`127.0.0.1:8766`由该进程监听；公开`GET /api/v1/runs`返回200、0运行，当前窗口也显示零运行。
- Plan60快捷方式COM回读仍显式指向同目录15运行workspace。最初诊断shell在逻辑LocalAppData下看到记忆文件不存在、默认根2仓库/2运行/8文件；后续物理句柄核查证明该curated根位于Codex包LocalCache，不能用作普通Explorer用户的实际默认数据证据。
- 子代理默认沙盒的WMI/CIM查询拒绝访问；主代理使用限定PID的沙盒外只读查询成功核对路径、创建时间和参数：当前EXE无显式root、port或browser参数。运行账户为StarryConnection，onefile父PID42372，启动者为9月26日已运行的Explorer PID11676；这不代表软件需要管理员运行。
- 正式前端从公开首页的session meta取得应用会话，主代理最初禁止整个会话流程的调查边界过严。改为通过同一正规bootstrap只读接口后，确认真实backend为files、0运行、queued/running均0、执行器未启动、构建身份与Plan60匹配。HTML和会话值仅留请求内存，不输出或落盘；无会话401仍属预期权限边界。
- Sky当前返回的控件坐标超出窗口、图像为白捕获；子代理停止该导航，未使用错误坐标切换根或更改数据。这些工具结果不能当作当前页面视觉验收。
- 隔离冻结包三组复现使用同一EXE、新profile内8个聚合文件及独立端口18767：空cwd无root、空cwd显式root、cwd为root无root，均返回2个运行。源/副本哈希一致，精确测试进程已受控清理、端口释放；不计为自然退出。当前用户实例未被关闭。
- 限定读取原进程四个非秘密变量后，确认`LOCALAPPDATA=C:\Users\StarryConnection\AppData\Local`，`PROJECT_HEALTH_HOME`、`API_DATA_BACKEND`、`CURATED_DATA_ROOT`均未设置。普通用户实例的工作区名为ProjectHealth；接口仅返回名称，不提供绝对路径。没有读取其他环境变量或凭据。
- 源码`desktop_app.py`优先选择显式root、root环境、有效最近目录，最后才用冻结包的LocalAppData默认根；不自动使用相邻workspace。现有工作区保存函数足以恢复入口，不需要重建EXE、搬数据或改变显式配置优先级。
- 显式root的8767对照实例确认15运行。前端子代理在同一正式EXE提供的真实浏览器页面验证FastAPI 2024全年12行13列、1–5月精确5行、资料库与构建身份，四图逐张查看，API/console/page/request错误均0。该对照不等同普通用户bare启动已修复。

## 普通用户文件视图与恢复边界

诊断shell以CodexSandboxOffline运行，原用户EXE以StarryConnection运行；两者均Medium、非提权、非AppContainer，ACL允许各自访问。即使逻辑路径相同，真实文件句柄也证明诊断视图的curated目录位于Codex包`LocalCache\Local\ProjectHealth`。这解释了隔离复现2运行与实际用户实例0运行的差异；普通用户根的内容仍须在正常启动上下文核对。

主代理第一次通过现有`_save_remembered_root`保存成果workspace后，逻辑回读成功；额外canonical检查发现文件实际位于Codex包LocalCache，因此不能计为修复。该读写helper使用require_escalated且GetCurrentPackageFullName报告无包身份，两项都不能替代物理句柄核查。历史输出保留于`preference-recovery.json`及`preference-canonical-readback.json`。

Windows对打包应用AppData文件的重定向有官方说明，参考[MSIX文件系统行为](https://learn.microsoft.com/en-us/windows/msix/desktop/desktop-to-uwp-behind-the-scenes)。本轮用实际物理句柄作为依据，不只根据文档推测。

恢复方案为通过已有Explorer桌面folder view的Application对象执行正规ShellExecute，在普通用户上下文调用有界配置helper；只保存`schema_version`与`workspace_root`，复用产品现有保存/读取函数，并核对实际用户、物理路径及已有配置冲突。该正常Shell入口参考[Microsoft的Explorer启动示例](https://devblogs.microsoft.com/oldnewthing/20131118-00/?p=2643)。不修改Codex容器配置、系统ACL、用户/机器环境或原始数据。

2026-10-02T08:30:12Z，Explorer桌面Application已启动普通用户helper PID41488。该helper身份为`LOOP\StarryConnection`，确认正常LocalAppData目录canonical一致，真实最近配置此前不存在，调用应用保存函数创建两字段记录；最终文件canonical为`C:\Users\StarryConnection\AppData\Local\ProjectHealthStudio\workspace.json`，应用函数读回目标workspace。`normal-user-recovery/dispatch.json`与`preference-recovery.json`相符，独立reviewer已核对。

该初轮helper写前核对了LocalAppData及无reparse祖先，写后核对配置文件canonical；写前偏好父目录canonical约束当时未单独检查，此边界保留。后续helper已补父目录句柄前置、两个读取分支的src导入路径及CloseHandle指针类型。

2026-10-02T08:34:40Z，Explorer启动另一次helper PID30040，独立只读复验该已存在的偏好。父目录及文件句柄均为正常LocalAppData物理路径，记录恰为schema1及目标workspace两字段，`preference_existed_with_target=true`，未再次写入配置。独立reviewer核对脚本、dispatch与结果相符；证据为`normal-user-recovery/preference-canonical-verification.json`及`canonical-verification-dispatch.json`。

已确认原因：直接启动EXE时，普通用户此前没有最近工作区配置，也没有显式root或环境覆盖；按实际参数、进程环境、同用户偏好及源码优先级判断，程序使用空的默认ProjectHealth根。15运行成果始终位于独立交付workspace。sandbox的默认目录2运行属于另一物理视图，不能反证普通用户根有数据。

## 普通用户无目录参数启动

2026-10-02T10:04:43Z，子代理补齐普通Explorer启动的同一正式EXE验证。CWD为EXE目录，参数只有`--port 18768`，没有root参数或环境覆盖；父PID41852、listener子PID34668身份均为StarryConnection，路径及创建时刻匹配。API实际读出15运行、230条月记录、2013-06至2026-07，files查询源、15项导入来源及构建身份均匹配，任务queued/running为0、worker未激活。HTML及会话只在内存用于正规bootstrap，没有落盘。

最初launch harness在CIM CreationDate转换处异常退出，应用已启动；子代理未再启动重复实例，而是在同一18768进程补充安全API和身份核查，证据为`normal-user-recovery/normal-user-bare-api-smoke.json`。该异常属于取证脚本，不能当作EXE启动失败。主代理10:05:37Z另一次仅公共`GET /api/v1/runs`独立核对200及15运行，证据`normal-smoke-independent.json`不用于证明listener身份或默认8766。

上述测试证明普通用户最近工作区会被冻结包实际读取；显式18768只是隔离smoke端口，不替代下一节默认入口验收。

## 默认入口恢复与进程收尾

子代理在关闭原实例前重新核对8766 listener、PID36928及父42372的路径、创建时间和StarryConnection身份；API仍是files/0运行，queued/running均0、worker未激活。随后由Sky对最新唯一目标的关闭按钮发出正常UI关闭请求；原两PID均不存在且8766无listener，没有使用终止命令。关闭前未固定原生进程句柄，因此实际exit code无法恢复，记录为null/unknown，不推断0。证据为`original-idle-before-reopen.json`及`original-close-result.json`。

2026-10-02T10:18:48Z，已有Explorer桌面Application以空参数、EXE目录CWD、无脚本环境覆盖的可见方式启动同一正式EXE。10:18:52Z listener子PID42304、父30624路径/创建时间/普通用户身份一致，默认`127.0.0.1:8766` API实际15运行、230条月记录、2013-06至2026-07，工作区名workspace、files源及15项导入来源匹配，任务仍0/0且worker未启动；0.2.0、commit/buildID、EXE SHA和metadata_valid全部匹配。证据`normal-user-recovery/normal-user-default-8766.json`已由独立reviewer复核，HTML和session未保存。

该启动轮询记录的`last_failure_type=RuntimeException`来自首次netstat还未看到listener时的`listener_pending`待重试标记；脚本500ms后重试成功，最终status为`verified_15_runs`。保留该阶段观察，它不代表产品运行异常；后续浏览器错误计数只覆盖其自己的页面验收时段。

隔离18768 smoke父41852/子34668按路径、owner、创建时间和父子关系匹配后固定OS句柄，CloseMainWindow因隐藏实例返回false，随后受控清理；句柄exit code均-1，非自然退出。18768无listener且独占绑定成功后立即释放。前端的8767对照父11256/子39156也按路径和创建时间精确清理，父在child停止后消失；8767无listener并独占绑定成功、立即释放。两者证据分别为`normal-user-smoke-cleanup.json`及`recovery/candidate-cleanup.json`。新默认8766实例保持运行，不计入应清理的测试实例。

## 最终视觉与交互验收

前端子代理在正常用户空参数、默认8766新实例上独立使用现有Playwright 1.62.1和系统Edge 153；Browser插件不可用，按技能采用既有运行时createRequire加载，没有安装依赖。10:21:38–10:21:43Z的真实页面验证全部通过，四张1440宽截图已逐张实际查看：

| 页面 | 实际验收 |
|---|---|
| 数据看板 | API与运行选择均15；FastAPI 2024全年12行、13列，图表和汇总正常 |
| 月份筛选 | 实际点击2024-01与2024-05，月表精确显示闭区间五行、13列 |
| 数据资料库 | workspace、本地文件来源、15运行及已知导入来源可见 |
| 设置与诊断 | 0.2.0、92c0115 clean、buildID、EXE SHA及metadata_valid匹配 |

该验收时段API/console/page/request错误均0；服务JS为`index-B6iJSgH1.js`，SHA-256 `b35527481976ab28f559bf53d84f0510bb1bff92af718a7a2528c66d3c0163b6`。headless浏览器已关闭，用户8766服务仍响应且保持运行。详细脚本与结果为`final-browser/acceptance-final-default.mjs`和`acceptance.json`；没有调用原生桥接、导入、创建任务或更换工作区。

[默认EXE的五个月真实页面截图](screenshots/plan61-20261002/default-exe-fastapi-five-months.png)按字节保存，SHA-256 `923f1e90b47630a8ec3f236dcd4f60ab225a66907cd3a2219a5973fcfcf46305`，469,731 bytes；这是同源浏览器页面，不标作原生截图。

后端子代理在Sky最新唯一窗口237636836、listener42304/父30624实际查看了原生新窗。图中为django/django、2025-01至12月、健康71.3/稳定、最新月68.7及指标卡。首次捕获被Codex前台遮挡，随后通过Sky激活、fresh state后纠正；首轮遮挡不计视觉通过。新用户实例保持运行、停在有数据看板，未切换工作区。结果为`normal-user-recovery/native-visual-acceptance.json`，完整恢复汇总为`normal-user-recovery-final.json`。

[实际原生窗口截图](screenshots/plan61-20261002/native-default-exe-restored.jpg)按原始字节保存，1268×783、93,144 bytes、SHA-256 `cf15bc05ce04f3fb230d919f1ce3bf7594173e5a09bd5b2592999b86d3c85833`。原生验收证明新窗有数据；五个月交互与13列表格由上一段真实同源浏览器验证。主代理只复核数据、身份、日志和图像哈希，不替代子代理看图。

## 保护与收口

2026-10-02T10:27:04Z最终保护复核：原始curated的60文件（含README）、交付curated的59文件、四份EXE及快捷方式均与开工逐项哈希相同，无缺失、改变或新增。产品源码、测试、脚本、前端及打包配置没有Git差异，证据为`protection-final.json`。本轮为工作区配置恢复，使用真实冻结包、默认启动与实际页面检查验证，没有重新运行或宣称历史全量测试。

只提交六份修复相关Markdown与两张原样截图；完整本机诊断、隔离profile、helper及日志继续放ignored验收目录。工作区偏好仅保存两项非秘密字段，不进入Git；不改容器、ACL、系统环境或旧包。文档检查只读这六份Markdown、核对本地链接目标及高置信敏感格式，未扫描真实凭据、raw或个人标注；独立只读reviewer复核配置、普通用户启动、错误分类及生命周期证据。

## 已通过的修复门槛

1. 实际入口、进程环境及真实用户无最近配置已核对；0运行来自空默认根，15运行成果保留。
2. 正常用户应用函数保存最近成果workspace、独立canonical复读及无root参数EXE启动15运行通过。
3. 默认8766空参数新窗、浏览器四场景和原生截图由子代理实际验收，用户窗口保留可用。
4. 数据与四EXE保护、文档及独立审查通过，限定本轮文档与图像收口；退出码未知和受控清理如实分类。

本机证据放在`build/acceptance/no-data-20261002/`，保持Git忽略；不读取或复制真实凭据、raw或个人标注。
