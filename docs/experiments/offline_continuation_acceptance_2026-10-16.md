# 离线续接验收与source-v1事实修复（2026-10-16）

## 结论与范围

按[完整交接](../PROJECT_HANDOFF_2026-10-15.md)P0/P1继续，不重做已实现功能。起点`master / f29d0cb`、工作树/暂存干净、单worktree。新增修复`920fb66`：source-v1完整采集状态为`success`，不能按v2的`complete`拒绝合法三月提交事实。仅按已校验来源版本区别完成状态，证据保留原值；未知来源、缺月及缺actor证明不被提升。没有改模型、历史结果或核心指标。

**本轮修复、完整自动回归及限定浏览器场景通过；四轮整体仍未完成。** R2剩余原生、R3 A/C和R4逐包原生、真实联网与研究条件项保持待验收。本记录不把浏览器下载当作系统保存框。

## 验证结果

| 层次 | 本轮实际结果 | 证据 |
| --- | --- | --- |
| 修复前回归 | 新增管线案例暴露三月commit事实缺失；首轮还有测试快照范围不匹配，修正后只余产品失败 | `targeted01/02/pytest.log`，失败保留 |
| 修复后定向 | Python 5 passed；事实摘要Node测试通过 | `targeted03/pytest.log`、`insights-unit01.log` |
| 默认完整入口 | Python **1110 passed / 5 skipped**，前端 **218 passed**；PS5.1/7解析、compile、CLI、生产构建与桌面边界均exit0 | 独立`build/acceptance/continuation-20261016-01a14236-full01/validation.json` |
| R3 A最终产品源 | `c426992`未变Python及同源R3A生产dist；完整浏览器主入口exit0 | `r3/logs/browser-a-flow.json`、`process-results.json` |
| R4当前修复源/正式包前端 | `r4-02`当前源先通过；随后使用正式包的实际前端dist在`r4-03-packaged-dist`重跑，均**148项断言全通过**、17图、8下载、页面异常0 | 两轮各自`logs/browser-acceptance.json`、`process-results.json` |
| 新0.8.0候选构建 | clean `1a3aaa8`（含920fb66），npm/PyInstaller退出0，EXE哈希/资源/sidecar核对通过；原生仍pending | `artifact-verification.json`、`build-round4.log` |
| 证据独立语义核对 | 主代理112项核对通过：逐资源复用、旧run不变、双击仅建一任务、源文件Git blob及R3 dist身份等 | `results-audit.json` |

除另注完整入口，证据根均为`build/acceptance/continuation-20261016-01a14236/`。默认入口只留安全摘要，5项skip不是通过；未修改ACL或删测试。PowerShell实际版本为5.1.26100.9444与7.5.7，不能沿用旧交接的7.6.5。终端日志中文解码显示异常，但validation.json中仓库路径已以Unicode码点/实际存在性核对正确。

新增自动案例在`tests/test_contributor_structure_api.py`，用合成客户端经真实collector→processed→metrics→双模型→可选扩展→严格导入→受保护API→JS事实/CSV/HTML，不手填summary或补空月。三种情况分别为：三月3/2/1产生提交事实；三月窗口中末月无事件的旧v1仅保留两行且不造趋势；去source后保留未知、无扩展、无事实。前端新增反向版本状态拒绝及缺actor证明案例，已在实际npm入口执行。

## R3 A浏览器流程

地址`http://127.0.0.1:19305`，Edge155.0.4283.45，1440×960/390×844；Browser插件未提供、MCP服务器0，使用本机已安装Playwright，无依赖安装。合成客户端替代平台传输，后端另阻断非loopback socket/DNS；**不是平台请求节省实测**。

- 向导填写→预检→最终确认→新任务成功；默认重试不携带复用源，双击只创建一个任务。
- 显式复用完整源：五资源均`reused`，新run绑定旧run；旧成果/原始文件哈希不变。
- 页限源：仅合格commits复用，其余四资源从头`collected`；全部不可用源：五资源均重新采集。
- 合成请求安全边界取消→cancelled→单独新任务重试成功。
- 持有真实受保护预览响应→离开工作台→释放响应→重挂载，不应用过期候选/选择。未尝试操作loading期间禁用的控件，也未伪造物理工作区切换。
- 3张截图由主代理实际审阅：确认页、宽/窄工作台；候选来源与原快照时间可读，整页不横溢。截图旧文件名含60c5只是复用QA命名，不作为身份；实际源和dist校验见`results-audit.json`。

## R4浏览器与视觉

地址`http://127.0.0.1:19306`，1440×1000/390×844；当前修复源重新构建生产前端到新QA目录，没有使用仓库旧`frontend/dist`。只用新合成工作区：v2下降/完整空/资源缺失/缺扩展，另有新source-v1三月3/2/1与unknown源。

- v1/v2 API独立schema、面板投影、0/null/缺扩展和CSV一致；两个预期缺扩展404产生的console error原样保留，页面异常/外联尝试均0。
- 新v1三月提交事实卡及HTML显示3→2→1；缺actor证明未出现月活事实。分模型限制照常保留，**不宣称所有评分规则均产生事实**。
- 逐一用Enter触发Jan/Feb/Mar提交依据，焦点落在对应metrics行；三张实际截图可见黑色焦点边框。不是只检查DOM焦点ID。
- 已下载v1/v2 HTML以`file:`断网重开，宽/窄无整页横溢；未验证系统打印对话框。
- 主代理实际查看本轮图11/12（三月事实宽窄）、13三图（逐月焦点）、14两图（v1离线HTML宽窄）、02首页、04/05贡献结构宽窄。可辨读的提交0、集中度“—”和留存0.0%彼此独立；其他截图存在且断言通过，但不扩大为逐图独立视觉验收完成。

R4首个`r4/`构建因QA将同一空npm配置同时作为user/global，npm拒绝double-loading，未进入产品测试；修正仅QA为两个新配置并开`r4-02/`，首次日志保留。正式构建显式设置空`VITE_API_BASE_URL`、QA先前未设置，导致import.meta.env/minify产物字节不同，首个哈希一致断言失败保留在`artifact-verification-attempt01.json`。未硬称两者相同；新`r4-03-packaged-dist`服务直接读取正式构建的dist，重跑148断言，并实际再看图11/12、13三图、14窄图，结果一致。该轮复用本轮已生成合成curated的副本，不声称重新采集。旧10月15日失败/截图/数据均未覆盖。

## 进程、保护与构建收尾

- R3 driver/service实际exit0/0；R4两轮各为0/0，持有Popen句柄，服务由本轮marker正常关闭，无强停。19305/19306各自独占bind/listen后释放。
- Playwright close API已完成；未保留浏览器OS进程句柄，**浏览器OS退出码unknown**，不由进程消失补0。与旧历史unknown无关。
- 起始端口19295–19297、19305/19306无监听。保护before1280文件、0跳过，覆盖config/data/全部旧dist和宿主偏好，不复制秘密值。
- 最终`protection/protection-final-after.json`：**1280项基线哈希0变、before/after均0跳过、宿主偏好存在性/文件清单不变**，0意外增删；仅预先声明的新包EXE/sidecar共2文件新增。复制的保护脚本旧输出声明已另由构建前`build-declaration.json`精确限定为本次新目录；不追改before原件。
- `runtime-final-after.json`确认19295–19297、19305/19306无监听、新候选EXE进程为空；不回填历史未知退出码。

### 新修复候选包身份

- EXE：`D:\作业\毕设\项目\dist\windows-round4-20261016-01a14236-01\ProjectHealthStudio.exe`，同目录`ProjectHealthStudio.build-info.json`。
- 冻结源：`1a3aaa8ab92263c756841314b2b38306a14a2374`，dirty=false，含修复`920fb66`；构建期间无其他写入者。版本资源/sidecar均0.8.0，build ID `plan61-20261016T011447Z-cf5a2056`。
- EXE：17,505,642字节；SHA-256 `bf815b833798ac72002e68449337ab9b95adee6f3f3ed0643d47d943e2598cfc`。中间目录`build/pyinstaller-round4-20261016-01a14236-01/`，正式dist前端已进入上述真实浏览器复验。
- 打包保留203条警告记录，缺失hidden import为既有可选`pycparser.lextab / pycparser.yacctab`；不把构建exit0说成“无警告”或原生通过。
- 额外`EXE --help`尝试因冻结模式显示原生帮助对话框，35秒等待超时；`subprocess.run`自动终止了本轮launcher，该冒烟检查**未通过**。按实时精确路径/命令/创建时间确认其帮助子进程，保留句柄后`CloseMainWindow`正常关闭，实际子exit0；父退出码未采得，不称全部自然0。详情`exe-help-process-snapshot.json / exe-help-close.json`。没有将此帮助框当业务看板原生验收。

已按项目配置尝试Luna/max只读截图审阅，run`20119f52-0347-426d-bbcc-9eacae319932`在工具执行前`fetch failed`，无审阅成果；主代理接续并实际审阅上述图片，未静默换模型。独立子代理视觉复核仍未完成。

## 接续优先级

1. 用含`920fb66`修复的新候选做R4真实原生宽窄、证据跳转、报告保存/取消/失败保留和离线重开；旧R4包不含本次修复。
2. R3 A原生仍用其明确源/包核对；R3 C系统ZIP保存/选择/恢复、冲突和部分状态；R2缺失的原生HTML证据沿原交接补齐，不重复已足场景。
3. 保留六类真实联网、研究参考/接受条件、首响额外采集及CI托管为条件pending，不扩大授权。
