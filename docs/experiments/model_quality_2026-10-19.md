# 健康度质量与趋势预警：实施记录（2026-10-19）

## 当前结论

按[批准计划](../plans/model_optimization.md)完成M1–M6及限定软件交付。**研究结论仍为insufficient / not_assessed / unvalidated，不是“模型优化有效”。** M4因缺独立真人参考停止评分选参、正式揭盲与candidate-v2；默认旧模型和历史分数不变。M5/M6仅交付证据说明、未验证活动诊断与工程验收。以下过程段保留当时失败/待验状态，以本节最终记录为准。

## 最终交付与五项独立结论（2026-10-21）

| 维度 | 最终结果 |
| --- | --- |
| 数据/行为 | 两个批准开发仓各15月、24评价月满足本次冻结数据口径；原100项及新增38项保护SHA不变，60份测试工作区聚合副本字节一致。完整性不是准确率。 |
| 月分独立效果 | 真人/共识0，家族与验证暴露独立性未核实；未选参、未正式揭盲、不推出candidate-v2，不声称更准。 |
| 下降诊断软件 | 固定activity-alert-v1、完整历史后筛选、冻结锚点、unknown与零区分、只读API及同一冻结CSV/HTML可用；仍明确未验证。 |
| 代理事件回放 | 只有两个已暴露开发仓且无目标代理事件；不满足独立验证门槛，不能宣传提前预测。 |
| 工程交付 | 独立代码复查放行、独立有界视觉补验12项通过、新clean包与实际原生保存/重开完成；范围与限制如下。 |

### 唯一最终包身份

- 版本：**0.10.0**，PE FileVersion / ProductVersion均实查0.10.0。
- 路径：[ProjectHealthStudio.exe](../../dist/windows-model-quality-0100-20261021-39df5c7/ProjectHealthStudio.exe)，17,611,107 bytes。
- SHA256：`2e3be34351a8e62843358a5c33c17fe2bfc029b2658dd7fcb70e532d46dd6d4d`。
- clean源码：`39df5c79bb0a45c02e72e30787b61a4cebf04c16`；build ID `plan61-20261021T153119Z-27147c1b`。同目录sidecar核对通过；后续仅文档提交不改变包内源码身份。旧包、失败候选及历史worktree不覆盖/清理。
- 实际JS：`index-2beSyyFc.js` / SHA `1a8019011d260377a4e09753f52bd9bde8d2ca6ea536671b95e70fe402854886`；CSS：`index-DBiYK6wz.css` / SHA `65e82af948fb0c5bcdac847886fddb6b74237c487e8f912a411ccaeef94313e2`。实际同源EXE服务与本次staging逐字节一致。

### 自动、独立审查、页面与原生分别验收

- 全量Python：**1426 passed / 6 skipped / 2既有弃用warnings**，125.68秒，exit0，日志`logs/m6-python-reviewed.log`。六skip均为Windows无文件/目录symlink权限；新增六种junction边界实际执行。对应fb6d1c8；最终39df5c7仅改CSS与记录，src/scripts/tests/packaging/依赖清单无差异，已单独核对，不假称CSS后再跑一次Python全量。
- 前端显式入口**515 passed / 0 skip**（含新增activityAlerts），CSS修复后重跑；最终构建npm/PyInstaller均exit0，Vite既有>500kB bundle警告、PyInstaller可选/平台相关缺导入警告保留，不声称零警告。compileall与受影响CLI help再验exit0。
- 独立Luna/max审查38385b3d先BLOCK两P1/一P2，0177f1d/e82b00f修复并补无网络54项定向；5b146114复查为**OK with notes / No issues found**，只读、不运行测试。报告见证据根`m6-independent-review.md`、`m6-independent-recheck.md`。审查指出盲材料的M3绑定/采集目录/预算问题后，真实副本重生成四CSV与原件逐字节一致，24条仍pending，未重采或改M4结论。
- 主代理浏览器覆盖选择、完整历史投影、迟到响应、切仓及冻结下载；独立长视觉工作流超时未算通过，但其部分材料暴露baseline展开窄屏957px，39df5c7已修。最终de3c9fd3在1536×960与390×844实际运行`focused.mjs`，**12项通过**且实际查看5张图：明暗页面均390px、表格仍内部横滚、候选权重说明、错误禁导出及恢复15行。主代理也实际查看五图。Browser插件缺席，使用已装Playwright SDK/系统Edge；不安装依赖、不外推跨引擎。
- 单一注入阶段实际产生2条诊断500，详情是已知模拟文本，撤销后真实tbody恢复；5条贡献结构404为明确的可选缺失。不能由通用错误提示断言任意后端错误详情都已脱敏；生产诊断适配器返回固定错误文本，未测试所有异常组合。
- 最终39df同源EXE实际CSV/HTML系统保存均与冻结导出逐字节一致；CSV取消、三月筛选保留全历史，正常关闭后同工作区/隔离偏好重开，输入摘要与三月选择一致，再实际HTML取消不写文件。两轮父/GUI均0/0，63450/63451独占bind释放。`workspace/m6-ui-final-native/`、`workspace/m6-ui-final-reopen/`保存记录与图。
- 先期084b同一后端/规则实现还实测双格式取消、目标文件占用失败原件不变、临时文件清理、实际目录选择/重启切换后同规则重建及保存、离线HTML。该包不冒充最终CSS包；局部原生控制器曾误用按钮ID、目录确认、过期工作区状态，修正为真实控件/刷新后通过，原失败/观察器超时均保留。最终原生首验在网页导航前过早连接亦保留，等待实际页面就绪后通过。
- 离线范围仅为浏览器阻断非loopback出网后重载、已保存HTML在真实offline context打开；没有断开操作系统网络适配器。接口三次本机暖读取约18.7/15.8/15.5ms（15/3/1月），不是p95、压力或跨机器性能结论。

### 保护、提交与资源

- `outputs/m6-final-protection.json`：100+38保护项全同，60个工作区聚合副本字节一致；原/复制数据、默认模型配置、用户两份旧计划不变。真实用户偏好未读取/操作，所有本轮原生配置使用独立APPDATA/LOCALAPPDATA；产物无.env、raw、私人标注或历史任务副本。
- 31170、37579、37580、63333、63334、63450、63451均以独占bind后立即release实测释放；原生退出码用活体时固定OS句柄读取。最终两轮父/GUI均0，不从进程消失猜退出码；各自浏览器显式close，无待答子代理请求。
- 限定提交：e653db2（平台校验冻结依赖）、2fd6849（证据产品）、227c62e（旧CLI错误）、add6907/084b1e1（版本/PE）、0177f1d（参考绑定）、e82b00f（路径/预算）、39df5c7（窄屏）。用户旧`next_iteration_scope.md`与未跟踪`new_task_scope.md`不暂存；本轮研究/验收产物及EXE继续Git忽略。

### 仍未验证，不能外推

独立自愿真人参考、足量独立家族/仓库/类别、独立预警代理事件、线上前瞻、跨平台真实校准、非Chromium引擎、所有异常/视口组合均未验证；六个symlink权限用例仍跳过。相同字节与规则一致性不等于来源认证或真实健康准确性。今后补真人/独立样本须新建冻结研究，不反复打开本轮留出。


## M1：基线与保护

- 开工：master / `790ea7e6a1582bf28b1b077cfb75297d89f05ff3`；暂存区空，用户既存 `docs/plans/next_iteration_scope.md` 修改与 `docs/plans/new_task_scope.md` 未跟踪文件不改、不提交。历史worktree保留。
- 独立证据根：`build/acceptance/model-quality-20261019-1308/`。24份获准公开聚合文件独立复制；100项保护SHA覆盖原件、旧副本、新副本、旧EXE、用户两份计划、原模型配置和旧输入清单；当前核验全同。不读取.env、私人/历史标注、runtime、raw或processed。
- 旧6运行/28仓库月复核：4月来源已知，3月可评分；24月source未知，1月原始可用权重不足。独立人工参考0、正式配对0，仍为insufficient/not_assessed/unvalidated。旧审计样本全标已暴露，不挪作新holdout。
- 12个批准名单仓库的公开GitHub元数据实测通过：均公开、非fork、主要语言Python；保存公开remote ID。维护者家族/既往调参暴露尚不能仅凭接口或无检索命中证明，保持待核实，不推断独立性。此次只核对仓库元数据，未采活动事件。
- L=2026-09；开发2024-10..2025-09（历史自2024-07），验证2025-10..2026-09（历史自2025-07）。设计签名及协议SHA见 `research/design-freeze.json`。
- 新冻结文档：[质量研究协议及真人量表](../model_quality_protocol.md)、[活动下降规则](../activity_alerts_contract.md)。无真人时只发pending模板，不制造标签；门槛/预算不随验证效果修改。

## 实际验证与失败记录

| 项目 | 命令/环境 | 结果 |
| --- | --- | --- |
| 首次baseline | 外层 `.venv/Scripts/python.exe`，隔离cwd | exit1：缺dotenv；原始 `baseline-command.log` 保留；未安装或变更环境 |
| 重执行baseline | 已有全局Python3.12，显式PYTHONPATH/PYTHONUTF8，隔离cwd，`scripts/evaluate_model_quality.py --metadata` | exit0；28月/3可评分，12公开身份核对，保护100项不变；`baseline-global-python.log` |
| M1定向 | 全局Python，隔离cwd，绝对pytest.ini和 `tests/test_model_quality.py` | **4 passed / 0 skipped / exit0**，0.13秒；`logs/m1-pytest.log` |
| 差异检查 | `git diff --check` | exit0；用户旧计划CRLF提示保留，不改其换行 |

以上4项测试只验证研究设计/输出契约，不代表M2评估器或预警实现已通过。M1新脚本依赖现有严格读入/候选计算/原子写入，生产模型配置、公式与成果均未改。

## M2进行中：边界与阶段验证

- M1 Luna/max只读核对已交付 `m1-independent-context.md`：确认旧六运行全部暴露；Sa-Token以活动+协作0.75可评分，GitLab两仓以活动+响应0.65可评分；Hutool仅活动0.40，pandas/FastAPI缺source。新验证名单限定跟踪docs/config检索无命中，但不能证明从未调参或家族独立。
- scout限定检索曾命中跟踪的 `health_annotations.example.csv` 一条示例行，未继续打开/解析/使用其标签；这一范围偏差如实登记，未读取私人标注。主代理不以此作为参考。
- 评估与预警两个独立seam已隔离：`evaluation-wt` 的Luna/max唯一writer负责研究评分/新协议/相关测试；主代理负责预警纯函数/合成测试；未接UI或v2。
- M2安全决议：开发自动选参也采用6仓/60合格配对月/四类各10的保守最低门槛，另需核实真人独立参考/家族暴露；不足只敏感性不选参数。M1已签名文档/设计不覆写，额外决议在此记录。无参考不消耗正式揭盲；正式一次性揭盲receipt绑定study/冻结原型，输出失败也保留已揭盲事实。
- 预警首轮定向41 passed；补事件去重/迟到事件分母等后44 passed。新增v2来源集成首轮4 passed/1 failed，失败仅因测试误写现有原因码partial_month而实际为partial_month_window，已按现有契约修正，不改生产语义。
- 集成前定向71 passed；独立预警首审BLOCK（1项P1/4项P2）：瞬时下降误报误记迟到、正负结果窗重叠、重复迟到信号、source=None与保存基线分支缺测。五项已修并补定向回归38 passed；Luna/max只读复查OK with notes（未复跑测试），报告 `m2-alerts-review.2335bd01.md`，首审保留 `m2-alerts-review-round1.md`。
- 预警最终与旧模型/协议、driver边界联合定向 **80 passed / 1环境skip / exit0**，2.42秒，见 `logs/m2-alerts-final.log`。skip仅Windows无创建符号链接权限，普通目标越界/根目录边界测试均通过，未弱化断言；此轮不含新研究协议。
- 评估worker已交接a24d897（主树限定集成为389a535），6文件；worker合成定向22 passed，主代理整合后独立执行85 passed/1同类环境skip（`m2-integrated-first.log`）。worker曾在D盘短临时目录测试，不符合项目产物位置约定；原失败日志保留，主代理改用仓库内短build/mq2-* basetemp，不把外部临时目录当项目交付或擅自清理。
- 主代理发现并以红测证实：新配对分层遗漏真实参数签名，会把不同candidate内嵌参数混池。已按左右完整参数+组件/子项分组，开发网格选择另绑定相同参考模型的分层，研究参数签名含完整定义及继承的证据模型。补充合法开发选择和一次揭盲成功/失败保留receipt用例；后两项仅以测试期缩小样本门槛模拟非合成分支，所有事件和声明真人行均为测试生成，不是研究数据/效果证据。
- 参数分层修复后主树联合定向89 passed/1环境skip/exit0，2.31秒（`m2-integrated-second.log`）；CLI help、相关compile、100项保护复核通过。
- 新评估协议独立首审BLOCK：4项P1（参数合池、开发预选prototype绕门槛、共识/校验依赖未进源码冻结、未强制批准月份几何）及2项P2（解析内容与SHA双读错配、报告路径可冲突揭盲receipt）。主代理确认六项有效，参数合池d88d1a3已修，其余及原始freeze SHA统一在c40955f修复；首审全文见 `m2-evaluation-review-round1.md`。
- 新严格scope字段/`--study-design`绑定M1文件原始SHA、签名、名单、12+12月及历史3月边界；无预冻结文件的新开发只接受当前最近完整月，已有M1冻结可跨月等待真人。evaluator显式冻结15个语义依赖源码；参考及freeze解析与SHA使用同一快照；路径冲突在消费揭盲前拒绝。未改M1已签名协议，具体实现接口见[使用说明](../model_quality_usage.md)。
- 修复第一次定向9 failed/23 passed（归一化window实际为datetime却误用字符串比较），保留原日志并按已有类型修正；随后32 passed。最终扩大M2定向 **107 passed/1环境skip/exit0**，3.81秒（`m2-evaluation-review-fixes-final.log`），另真实CLI两协议空合成研究/不可覆盖输出 **2 passed/exit0**；保护100项再核对全同。以上均为软件验证，不是真人/真实效果。
- 已提供b15986d至c40955f完整差异，Luna/max补审旧v1接缝未发现回归；第二轮六项总体成立，但仍BLOCK两项：无身份scope可正式进入研究、开发manifest摘要仍双读。b9d1797已修：无scope或只有路径级scope只能真实诊断；正式选择/冻结/揭盲均要求身份授权及匹配当前字节。v2完整身份与GitHub registry逐字段核对；v1须有显式审计的稳定ID+整运行快照绑定，不能凭名字自动补身份。
- 原M1设计保持不变，从已核12公开metadata生成 `research/design-identity-freeze.json`，含父设计/metadata SHA和12个完整GitHub身份；当前无v1运行绑定，不能据此声称真实数据正式合格。后续只有受控官方采集与审计后，才可生成新的绑定scope。开发manifest解析与receipt SHA复用首次字节快照。
- 此轮扩大联合定向 **117 passed/1同类环境skip/exit0**，4.94秒（`m2-authority-final.log`）；提交b9d1797后事务/身份定向32 passed/1环境skip，2.46秒。100保护SHA再次全同。第三轮有界只读复查 `m2-evaluation-review-round1.5f3be739.03c0c083.md` 为OK with notes，无剩余P1/P2；旧v1接缝补审未发现回归，动态结果由主代理执行而非reviewer复跑。M2实现冻结，允许进入M3。
- 研究driver新增输出/输入祖先链接检查，防止resolve掩盖链接；保护100项再次实测全同，M1基线输出不变。

## M3：受控公开试采与盲评材料

- 凭据仅按既有dotenv合同在短寿命进程中使用；主代理未查看.env内容，不记录值、不传CLI参数、不修改凭据/账户设置。
- 只试采批准的两个开发仓：Flask运行20261019T151636443195Z、FastAPI运行20261019T151707201595Z，各15月（2024-07..2025-09），五资源采集/标准化/三模型与严格curated校验成功，source full。总耗时188.157秒，未触及900秒软预算/100页上限；两仓资源分页14/76页，不把页数冒称精确HTTP请求数。完整报告 `outputs/m3-pilot.json`，过程exit0。
- 生成新 `research/design-pilot-inputs-freeze.json`，以采集前后公开身份核验、原collector的resource_reuse身份及整运行字节绑定两个v1运行。未给未知旧成果补身份；M1原文件保留。
- 不启动其余10仓：当前没有真人参考/独立家族审计，仅扩大采集不能满足正式门槛；这是有意保留条件范围，不是采集失败。
- 盲评材料实际生成 `research/references/`：两份互盲工作表各144行、计划表144行、官方references.csv仅24条实际开发评价月pending；所有真人标签/置信度/理由/token为空。历史三月只取各评价月的此前3月，同run，不含模型名、分数、权重或他人答案；未采样本不伪造0。
- 材料worker与pilot reviewer均因 `Codex error: The usage limit has been reached` 失败。未换模型、未重置额度；保留references-wt的9126962提交及三行未提交patch `m3-reference-worker-partial.patch`。用户继续后主代理接管：限定集成d562187，完成盲表去除split/run元信息，修复历史上下文原来固定在首3月而非逐月滚动的问题并补回归。M3独立审查缺项，不算通过。
- 主代理动态验证：pilot预算/身份10 passed；材料+pilot联合18 passed/exit0，0.67秒；真实生成/24pending/两份144空标签校验通过。旧100项保护全同；新14项curated/scope清单与34项新生成数据流式SHA已冻结（合并后38个新增唯一文件，含34个raw/processed/curated及4个scope/metadata）。不把旧28月与新30月合池宣称准确性提升。

## M4：开发诊断与预注册停止条件（2026-10-21）

- 源码先冻结c298032再执行离线研究；无重采、无读取验证组、无读取旧私人标注。实际耗时1.093秒，远低于20分钟软预算。
- 本次仅2个已暴露开发仓，24个评价月（另各3月背景）；24月来源/窗口/指标均完整，身份及新v1字节绑定通过。家族未审计，保守置同一未知池，不虚构独立家族；真人/可用共识0，24条pending。`outputs/m4/development-evaluation.json` 为insufficient/not_assessed/unvalidated，未选参数、未创建/消费正式揭盲receipt。
- 逐仓仅做9组评分敏感性及6组关注/持续阈值描述，没有按结果挑赢家；旧模型/配置/全部冻结输入不变。月分准确率/F1/区间保持不可用，不推出candidate-v2。
- 固定activity-alert-v1回放两个开发仓均无满足定义的未来两月持续低活跃代理事件；可用起点Flask8、FastAPI10，关注信号未对应目标事件，描述性precision均0，recall/提前量为null。这不是独立验证，也不能以少样本点值估计真实误报能力或健康风险；它明确不足以宣传提前预警。
- 产物：`outputs/m4/decision.json`、两仓*-activity-alerts.json / *-replay.json / *-sensitivity.json。M4相关32项定向通过；旧100项和新38项唯一数据/scope文件SHA前后核对全同。
- 按批准计划停止评分优化/正式验证分支；M5只允许证据说明与标注“未验证”的下降诊断，不修改默认模型、不接v2、不宣称准确率或预测改善。后续若补真人/独立样本，应另建新冻结研究，不反复试开本轮留出。

## M5：限定证据产品闭环（2026-10-21）

- 增加独立只读activity-alerts适配器，v1/v2路由、严格快照、显式规则版本、files-only/501及大整数无损传输；完整历史计算后筛选，不改任何旧评分、模型配置、持久化/归档合同，不推出candidate-v2。界面顶部明确评分质量未验证，候选解释显示内嵌可用权重/门槛，覆盖不是准确率。
- 新活动面板展示unknown、关注/持续/恢复、观测值、历史/冻结锚点、比值与连续计数，说明旧v1身份审计限制。JSON证据与CSV/HTML共用冻结响应，核对选择身份、no-store、取消/丢弃旧响应；没有在页面执行规则/调参/bootstrap。
- API与冻结依赖定向18 passed；前端全入口515 passed，Vite构建exit0（既有大bundle警告保留）。这些只是软件门槛，不证明真实评分/预警有效。
- Browser plugin not available；既有playwright-cli版本查询出现UV_HANDLE_CLOSING，未安装依赖，改用同一已装Playwright SDK与Edge。1536×960与390×844实际页面、权重说明、CSV/HTML真实下载、迟到响应丢弃、三月筛选保留完整历史、切仓身份、深色及无整页横溢全部通过。最终证据outputs/m5-browser-final/result.json及截图；5条404仅为未生成的可选贡献结构，均对应中性缺失提示，无非预期请求/控制台错误。
- 首次验收夹具漏拷health-calibrated.json、误用无效health探针与漏计#dashboard均保留失败；实际深色低对比已修。修后一次仍使用服务端缓存旧index模板，重启精确服务并核对CSS资产后通过；失败报告不覆盖。主代理复核明暗截图，不冒称独立视觉QA。
- 主代理发现平台v2校验源码未纳入evaluator摘要，补为16依赖，合成变更验证旧冻结被拒绝且不消费揭盲。M2/M4原报告与源提交身份保留，不重写历史摘要、不重用旧冻结；未来研究另建冻结。M3之后独立审查仍受Luna/max额度阻断，M6需明确登记。

## M6：复审阻断与修复（历史过程，2026-10-21）

- clean084b1e1候选：Python1393 passed/6权限skip、Node515 passed；0.10.0候选EXE SHA7f134de08560c82cb0040cf2435fe120b0864eb526614580a5e48ab772b026be。主代理已实测新包系统CSV/HTML保存、双格式取消、占用失败保护、同源重开与范围恢复、受控页面出网阻断、已存HTML真实offline打开、实际目录选择/重启切换及新进程保存；相关父/GUI0/0、37579/37580独占bind释放。该包为先期验收件，不冒充最终修复源码包。
- Luna/max独立审查38385b3d已实际完成，结论BLOCK：参考材料未校验M3冻结身份/字节、试采research/outputs子目录链接边界、后处理超软预算仍可能成功。审查未运行测试，也未查看截图；不作独立视觉结论。
- 主代理修复：只接受批准的两个开发试采仓/固定报告协议与设计SHA，成功run须匹配M3冻结父设计、身份、运行键和五文件摘要；health只作不解析的字节哈希，不进入盲表。试采在凭据加载前检查全部固定后代及祖先，读/建/写前复查；每个本地后处理及严格校验后检查预算，超时记录failed/limited并停止后续仓。
- 无网络定向54 passed，包含6种真实目录junction边界、凭据后输出路径替换、6个处理阶段超时、报告/冻结/整运行字节篡改。首个JSONL测试多空行误触schema门禁已改为合法空格变更，首次失败保留。
- 用原两个公开运行及冻结文件的独立副本执行新材料生成器：24条仍全pending、两份144行盲表/计划表/官方参考四CSV与原件逐字节一致；旧100及新增38项SHA不变，未重采、未改原始材料或M4结论。证据outputs/m6-reference-binding-revalidation.json。修复复查、最终源码包及独立真实视觉仍待收口。

### M6 后续静态放行与窄屏发现

- 修复源fb6d1c8全量Python1426 passed/6权限skip、Node515；新包a9a0cbc633e8dff38f3a393a01ed62405ada5fc5c5b42e8b32f28366977138ce原生保存/取消/筛选与精确资产复验通过，父/GUI0/0及63333/63334独占bind释放。独立只读复查5b146114为OK with notes、No issues found，关闭原2P1/1P2；未冒称其执行动态测试。
- 并行真实视觉worker已产出实测截图/下载/JSON，但工作流600000ms超时，中止前没有完成视觉阅读与交接，不算独立视觉通过。其记录指出展开baseline解释后从桌面缩到390px，页面宽957px；主代理追加定向探针复现，原因是嵌套网格默认最小内容宽度被变化表格撑开。minmax(0,1fr)注入后整页恢复390px、表格仍内部横滚，随后以最小CSS修改修复。
- 同一QA记录的500撤销后恢复false来自等待条件过早（尚未出现加载状态时即判断完成），不能直接当产品故障；后续改用实际表格行出现判定。前端515项及独立目录构建通过；此CSS修复的最终源码包与真实回归尚待记录。已完成材料和失败/超时原件均保留，不重采数据，不把重复副本当新样本。

## 研究仍待补证据（不影响上述限定交付，不是质量达标）

- 验证仓既往调参暴露与维护者家族核实，未取得独立性证据时正式质量门槛不能通过。
- 已有两仓各15月真实公开新序列；无独立自愿真人参考，验证仓未采、家族/暴露审计未具备。
- M2已实现、定向验证并通过独立审查，源码修复冻结至b9d1797；新增 `analytics/model_quality.py` 是已批准的实现布局调整，旧platform_validation保留最小严格读入接缝/显式dispatch。M3及M4不足时停止分支已执行，M5/M6限定软件交付完成；研究质量门槛没有被工程验收替代。
- 本轮全量Python/前端、独立代码复查、独立有界视觉、新EXE原生及保护/资源核验见顶部最终记录。无线上前瞻验证；历史包和中途失败记录不替代最终身份与范围。
