# 四轮项目推进实施状态（2026-10-12）

用户已授权按[四轮详细计划](development_rounds_index_2026-10-12.md)完成推进，并明确“联网暂待验收，继续离线功能”。实施基线为 `master / dd80478f5f1891637f0ffae6cd59d7b7d37b56f5`、0.5.0、clean、单工作树；相关已加载软件会话空闲。原Gitee/GitLab71–80已交付，作为基础复用。

本表是当前实施记录，不把规划、旧回归、mock或未测原生写成完成。共同身份、0/null、严格导入、历史模型与保护约定保持；每小项独立验证/限定提交，轮末以及R3 A/C分别按70做同源新包验收。

2026-10-15恢复推进：用户明确恢复，目标active；本轮实际起点clean60c5d57/0.7.0。原8个R4候选已提交，N3两项既有失败已修。当前clean产品冻结c426992/0.8.0，实际完整入口1107 passed/5条件skip、前端217及全部阶段exit0；A/C/R4已分别构建新目录包并核身份，原生仍待验收。用户随后要求[完整项目交接](../PROJECT_HANDOFF_2026-10-15.md)，现未新开验收，三个pending_init子代理回合已中断；保护after1274项无变化/0跳过，15:08宿主专用端口无监听。旧10月13状态及[本轮推进快照](development_progress_handoff_2026-10-15.md)保留作历史，最新现场以完整交接第14节为准。真实联网仍pending，完整离线交付尚未收口。

2026-10-16续接：`920fb66`修复source-v1事实完成状态误判，新增真实三月管线及缺月/unknown边界；最新默认完整1110 passed/5 skipped、frontend218与全部阶段0。R3 A c426最终源/正确dist浏览器主入口0，R4修复源148断言/17图/8下载；三月事实宽窄、Enter焦点和离线HTML已有主代理实际审阅。Luna/max工具前fetch failed不算独立复核。新R4修复候选来自clean1a3aaa8，正式包实际dist在r4-03-packaged-dist重跑148断言通过；最终1280项保护0变/0跳过、仅2声明包文件新增。额外EXE --help原生帮助框等待超时不算通过，所属子进程已正常关闭，现场无活性；业务原生/研究/联网仍pending。详见[最新验收](../experiments/offline_continuation_acceptance_2026-10-16.md)，上段及表内10月15数字保留其历史适用范围。

2026-10-16后续用户明确排除视觉验收：`c9a0dd3`修复评分贡献精度导致的合法组件误判，`06333fa`隔离继承npm配置/全局npmrc；最新完整1111 passed/5 skipped、frontend220及全部阶段0，1282保护项无变化。只做纯逻辑/API/工具测试，未开浏览器/原生窗口、未重建EXE。旧1a3aaa8包与上段可视证据不覆盖本次源码，R2/R3/R4可视交付继续pending，条件联网/研究不变。见[非视觉验收](../experiments/nonvisual_improvements_2026-10-16.md)。

2026-10-16联网续接：用户授权GitLab runner/cli及Gitee hutool/sa-token，四仓已执行真实采集/标准化/指标/双模型，均partial；Gitee Issue Link400由2b88487限定修复且真实子资源通过。最新完整Python1118/5环境skip/2既有警告、独立raw/API181通过、1282保护项不变；A/C从未执行更新为已实测partial，B/D/E/F无样本仍pending，GitLab版本403/unknown。没有扩大额外评论、私有、自建、模型研究或视觉/原生。详见[真实联网报告](../experiments/public_repository_online_acceptance_2026-10-16.md)，上述旧条件状态保留其历史适用范围。

2026-10-17贡献者快照续接：3893545修Gitee原生数组重复分页、快照身份质量和数值ID别名去重，真实两快照经下游28检查通过，完整Python1150/5环境skip/2既有警告、定向187、保护1282项不变。本轮仅完成用户截图第2项；第1项窗口过滤涉及Commit作者/提交时间口径，已询问未获批准，未实施。不把贡献者子资源通过当作四仓全资源通过，仍无新包/视觉/原生。详见[快照修复报告](../experiments/contributor_snapshot_acceptance_2026-10-17.md)。

2026-10-17时间口径续验：用户现已批准新Gitee/GitLab v2用提交时间，必须标注/保留旧成果/禁混比。327a329、5c0e42b/8276f1f、f6e3f85已实现并审查；完整1187/5环境skip、frontend235，真实raw/API160/前端35/构建ASGI15通过。四公开仓库20资源本次窗口complete，整体仍因身份partial_failure；原frontend/dist保留，独立新构建需--frontend-dist。旧段落“未获批准/未实施”为历史，不是当前阻塞。见[本轮报告](../experiments/commit_time_window_acceptance_2026-10-17.md)；视觉/原生/新EXE与整个四轮交付仍pending。

2026-10-17最新范围与验收状态：三项来源／覆盖P2已修并交付，完整Python1195／5环境skip、frontend238；四仓既有成果离线、定向浏览器／原生及clean38287a6独立新EXE完成，见[本轮验收](../experiments/source_coverage_p2_acceptance_2026-10-17.md)。原12／10项属于修复前轮次，未将其整套重跑。真实联网仍仅已测Gitee hutool/sa-token、GitLab runner/cli四公开仓库，私有／自建为**未具备条件，未验证**，不作为必须补采的阻塞。身份质量、partial及模型限制保留。以下其他功能按具体历史证据保留，不将本次定向结果扩称全项目穷尽验收。

| 小任务 | 状态 | 责任与当前证据/出口 |
| --- | --- | --- |
| R1-01 完整Retry-After | implemented / targeted_passed | 完整服务器等待、可取消及每请求累计预算；GitHub既有行为复用。34项离线定向测试通过，日志 `r1/ingestion/pytest-a02.log`；真实服务器仍待R1-07 |
| R1-02 样本与失败清单 | implemented / targeted_passed | [六类授权预检](../experiments/platform_online_precheck_2026-10-12.md)现A/C四公开样本已获准实测partial，其他四类无样本；真实版本unknown。c63135d五类合成及2b88487真实Issue分页修复分别保留，partial原因不伪造鉴权细分 |
| R1-03 查看偏好辅助 | implemented / targeted_passed | v1白名单辅助8项及既有workspace33项通过；受保护稳定 `workspace.id` 的2项隔离API测试通过。[冻结契约](../workspace_view_preferences.md)，页面恢复另属R1-04 |
| R1-04 查看恢复集成 | implemented / targeted_passed | 可信ID/清单/月份核验与竞态；原生首候选重开失败已修复为私密WebView白名单持久化。前端117/117、原生模块/桥77通过2条件skip，真实junction/hardlink通过；新包复验继续 |
| R1-05 诊断生成器 | implemented / targeted_passed | 严格白名单冻结快照/HTML转义；4项测试通过并纳入实际npm入口。[契约](../diagnostic_reports.md)，预览和原生保存另属R1-06/08 |
| R1-06 诊断预览保存 | implemented / targeted_passed | 受保护快照读取、冻结HTML预览/保存、失败保留和工作区取消；动作9项/API取消19项定向通过。浏览器与新EXE保存另属R1-08 |
| R1-07 联网验证范围 | 已测四公开样本 / 私有自建未具备条件，未验证 | [当前范围](../experiments/public_scope_remaining_issues_2026-10-17.md)：20资源complete，身份质量限制保留；视觉/原生相应范围已执行，来源／覆盖三P2已修并定向复验，不外推其他仓库/实例 |
| R1-08 第1轮交付 | passed（离线范围） | clean d87e624 / 0.6.0候选03实际原生保存6995B、取消、锁失败保留、A/B恢复/重置/离线宽窄通过，实际进程0/端口释放；Python779 passed/5条件skip/2warning、前端153/153及浏览器7+2场景。[验收](../experiments/development_round1_acceptance_2026-10-12.md)与[交接](development_round1_handoff_2026-10-12.md)；联网当前分项状态见R1-07 |
| R2-01 结构筛选排序 | automated_browser_passed / native_pending | 88a847c；平台/实例/可见性/来源/模型/窗口筛选、unknown独立、窗口交集和稳定UTC排序已接页；npm188通过，build04七组Edge交互/25图实际审阅，390px长身份卡片修复复验通过；[契约](../run_library_organization.md) |
| R2-02 收藏别名备注 | automated_browser_passed / native_pending | af8d955 / 183110b；可信工作区/稳定身份、纯文本、有界原子存储、原生白名单桥及页面队列已接入。桌面/偏好/元数据/验证入口联合117 passed、4符号链接条件skip；Edge收藏/备注/别名及字面HTML输入已验，EXE A/B重开待验收 |
| R2-03 比较契约 | implemented / targeted_passed | fd21c77；同平台同实例2–4仓库或稳定同仓库双run，月份/参数/组件/来源可比性；12项手算/身份/纯度测试通过，实际合成API形状另已核对。[契约](../comparison_contract.md) |
| R2-04 比较读取生命周期 | automated_browser_passed / native_pending | 81ab561；最多4项/2并发和逐项重试；严格七类API读取/AbortSignal/缺失模型对/固定模型名6项并入实际188项npm；真实403注入/逐项重试、迟到响应、工作区/月份切换通过 |
| R2-05 比较UI | automated_browser_passed / native_pending | 两种模式、13指标/趋势、来源及参数限制、独立导航、保留选择及逐月解释往返已接入；build04七组交互/25张1366/390截图已主审与独立复核，表格局部滚动及深浅色可读；终态v2任务按钮另待原生 |
| R2-06 比较导出 | browser_passed / native_pending | d5ea7fe / d070b5b；冻结CSV/离线HTML接现有保存桥；浏览器冻结/下载/禁JS离线宽窄通过，双模型表局部滚动修复实际复验。同源EXE保存/取消/失败保留待验收 |
| R2-07 第2轮交付 | evidence_recorded / native_followup | 60c5d57等已补验收文档、after（1256未变/1有意模型配置变更）、宽窄及A/B/导出核对。旧报告收口但仍有退出unknown/未同步结论；10月15新独占worker复核原生07/08两模式与03/04v2导航既有图，不重复已足项，补必要重开/键盘/离线读取/可靠句柄 |
| R3-01 复用资格来源 | implemented / targeted_passed | d644934；严格请求指纹、稳定身份、完整资源证明、原快照与当前权限门禁；纳入主代理103项实际定向测试 |
| R3-02 采集资源复用 | implemented / targeted_passed | a22e2c5；GitHub/Gitee/GitLab新run、流式校验复制、部分资源第一页重采及原身份/快照来源。主审补GitHub异常导入与重复JSON拒绝；103 passed/exit0（resource-reuse-root04），真实请求节省pending |
| R3-03 A组任务/交付 | implemented / regression_passed / source_browser_passed / package_built / native_pending | 13d2073/c5ea1db来源/显式复用/CLI/UI；原141/194项是对应旧源结果。10月15冻结60c5实际UI完整fresh/reuse/fallback主路径已跑，QA误匹配/轮询失败保留，限定场景复验继续。新A包来自clean c426992/0.8.0、exit0/身份已核，原生仍待验收 |
| R3-04 10/100/1000基准 | server_ui_measured / acceptance_limits | 270观察/30组/60实际HTTP worker均exit0，n=3新进程及n=15热读；1000项runs热p50约10.89秒。独立派生UI矩阵每规模3样本，1000页面就绪p50 12.36秒、四仓3.77秒；未清OS缓存，不称磁盘冷读或即时加载 |
| R3-05 实证优化 | server_ui_measured / native_pending | 2e3a5c1；control/library一次严格枚举，无持久缓存。108实际HTTP观察/24worker全0，读取减半；1000热p50 19.68→11.39秒。3070a97更新[测量记录](../experiments/development_round3_performance_acceptance_2026-10-12.md)，12图主审、100/1000资料库loading及10项服务1/1/浏览器退出unknown保留，不代替原生 |
| R3-06 有界备份格式 | implemented / targeted_passed | 标准库ZIP、3必需+calibrated可选、v1/v2严格校验、摘要/容量/源复核；14项生成器测试及8f82851入口已纳入227项定向。原生文件窗口仍待C组验收 |
| R3-07 校验恢复预览 | implemented / targeted_passed | 1e668c3；有界ZIP逐字节/摘要/身份校验、私有短期ticket、逐run原子/整批partial结果。主审补unchanged提交前重验与取消；备份/恢复/导入94 passed/exit0，无原生或接口交付声明 |
| R3-08 C组原生/交付 | implemented / regression_cli_passed / package_built / native_pending | 8f82851入口，b95d7d2严格扩展及schema1/2、112项全0；本轮真实CLI六run/28文件SHA往返与旧目标保留通过，三个归档help等十命令均预期退出。新C包clean c426992/0.8.0已构建/核身份；无native桥的浏览器不伪造选择/保存，原生/CSV-HTML往返继续 |
| R3-09 本地验证入口 | default_full_passed（最新非视觉源码，1111/220） | f8dbc6b/cf56fdd入口及原失败保留。10月15在clean c426992/0.8.0实际默认完整运行：1107 passed/5 skipped、frontend217、PS5.1/7、compile/CLI/build/desktop boundaries全0，报告local-validation-rounds-20261015-01a129b9-01。五skip补存原始理由为Windows symlink不可用，未改权限 |
| R3-10 CI | pending（托管条件） | 当前git remote为空；不假定GitHub托管、不自动push或发布 |
| R3-11 第3轮汇总 | pending | A/C分组证据，B/D按实际适用，保护及限制交接 |
| R4-01 事实规则 | contract_frozen | 2078544；同一严格快照、连续完整三月、固定规则/分母/历史参数，不称因果或平台校准 |
| R4-02 事实纯计算 | implemented / targeted_passed | df0a86b；严格快照/原13指标/内嵌两模型推导三月事实，0/null/缺月/部分有明确边界；实际npm188包含其9项，UI另属R4-03 |
| R4-03 事实UI/HTML | implemented / current_logic_regression_passed / previous_source_browser_passed / current_visual_deferred / native_pending | d50aff0同一冻结摘要/HTML及逐月依据；本轮217前端/完整回归全0。最终c426与正确新包dist的execution06实存134项成功断言/10图/7下载，含0/null、v1/v2、迟到、逐月焦点、CSV/离线HTML；部分截图主审。全部事实卡/可见焦点视觉、退出/独立验收及新EXE未收口。旧dist/QA失败保留 |
| R4-04 集中度 | implemented / targeted_passed | 534a6b2；正整数作者ID及明确非Bot子集Top1/Top3，GitLab原生作者未知，身份/窗口/资源完整性独立；主代理52项实际通过，尚未接可选成果链路 |
| R4-05 月度留存 | implemented / targeted_passed | dfa35b3；相邻严格UTC月、同scope与可辨识非Bot账号集合，完整空当前可0、空基期/不完整null，分母/观察交集/身份局限独立输出且不持久个人ID。作者模块81项纳入主代理102项定向与默认986项全量，扩展链路另待R4-06 |
| R4-06 可选成果链路 | implemented / compatibility_regression_passed / source_browser_passed / native_pending | 旧CLI/API/导入/面板/导出及合成v2浏览器证据保留。10月15 b95d7d2/a9684e3修扩展严校验/归档版本、v1受保护读取与投影、v2独立schema；112/77定向、当前1107/217完整全0。最终UI/新包继续验。显式CLI生成，不宣称普通新任务自动产出 |
| R4-07 验证协议 | tool_protocol_committed / research_pending | 678aa8f已提交协议与工具；真实最低样本/分层/接受标准及独立参考条件仍未冻结，软件协议不等于研究接受方案完成 |
| R4-08 v2验证工具 | implemented / targeted_recorded / delivery_pending | 678aa8f已审阅提交，29项相关定向及后续全量有记录；同path/remote ID跨实例、时间泄漏、AI-only insufficient、pending/缺参考/隐私及CLI边界。只draft/insufficient、不产生passed或校准结论；当轮新包与实际交接待补 |
| R4-09 真实评价/模型 | pending（条件不足） | 未提供真实样本/独立标签/验证集；不改旧模型 |
| R4-10 首响 | pending（条件不足） | 当前仅授权四公开仓库既有五类资源；未授权额外评论范围，不扩大默认采集 |
| R4-11 第4轮交付 | regression_passed / package_built / acceptance_in_progress | 产品与研究状态分开；当前全量1107/217及CLI往返通过，clean c426992/0.8.0新R4包已构建并核真实SHA/资源。浏览器、原生、保护after与交接待收口，研究条件项仍pending |

证据根：`build/acceptance/rounds-20261012-01a129b9/`。主代理拥有共享control/API、测试入口、App集成时序、原生桥、版本、文档与根三份记录；三个worker按当前明确文件独占，不暂存/提交/回滚他人变更。外部账户、自动发布、数据库/集群和论文正文不在当前范围。
