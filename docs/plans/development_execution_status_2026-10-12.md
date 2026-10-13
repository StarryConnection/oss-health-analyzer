# 四轮项目推进实施状态（2026-10-12）

用户已授权按[四轮详细计划](development_rounds_index_2026-10-12.md)完成推进，并明确“联网暂待验收，继续离线功能”。实施基线为 `master / dd80478f5f1891637f0ffae6cd59d7b7d37b56f5`、0.5.0、clean、单工作树；相关已加载软件会话空闲。原Gitee/GitLab71–80已交付，作为基础复用。

本表是当前实施记录，不把规划、旧回归、mock或未测原生写成完成。共同身份、0/null、严格导入、历史模型与保护约定保持；每小项独立验证/限定提交，轮末以及R3 A/C分别按70做同源新包验收。

2026-10-13交接补充：实际源码HEAD已到b18f35f、版本仍0.7.0。新增baseline-v2/分页提交尚未经本会话独立复验，不能引用下列历史测试为最新HEAD全量通过。完整续接入口见[推进进度交接](development_progress_handoff_2026-10-13.md)；四轮未完成，8个R4候选保留，联网继续pending。

| 小任务 | 状态 | 责任与当前证据/出口 |
| --- | --- | --- |
| R1-01 完整Retry-After | implemented / targeted_passed | 完整服务器等待、可取消及每请求累计预算；GitHub既有行为复用。34项离线定向测试通过，日志 `r1/ingestion/pytest-a02.log`；真实服务器仍待R1-07 |
| R1-02 样本与失败清单 | implemented / targeted_passed | [六类授权预检](../experiments/platform_online_precheck_2026-10-12.md)均pending、真实版本未知。最小fix c63135d及五类合成/pipeline22项通过；partial资源原因已进入任务item.errors，未伪造鉴权细分原因 |
| R1-03 查看偏好辅助 | implemented / targeted_passed | v1白名单辅助8项及既有workspace33项通过；受保护稳定 `workspace.id` 的2项隔离API测试通过。[冻结契约](../workspace_view_preferences.md)，页面恢复另属R1-04 |
| R1-04 查看恢复集成 | implemented / targeted_passed | 可信ID/清单/月份核验与竞态；原生首候选重开失败已修复为私密WebView白名单持久化。前端117/117、原生模块/桥77通过2条件skip，真实junction/hardlink通过；新包复验继续 |
| R1-05 诊断生成器 | implemented / targeted_passed | 严格白名单冻结快照/HTML转义；4项测试通过并纳入实际npm入口。[契约](../diagnostic_reports.md)，预览和原生保存另属R1-06/08 |
| R1-06 诊断预览保存 | implemented / targeted_passed | 受保护快照读取、冻结HTML预览/保存、失败保留和工作区取消；动作9项/API取消19项定向通过。浏览器与新EXE保存另属R1-08 |
| R1-07 六类联网 | pending（用户选择） | Gitee公开/私有、GitLab官方公开/私有、自建公开/私有均待样本/实例/只读授权 |
| R1-08 第1轮交付 | passed（离线范围） | clean d87e624 / 0.6.0候选03实际原生保存6995B、取消、锁失败保留、A/B恢复/重置/离线宽窄通过，实际进程0/端口释放；Python779 passed/5条件skip/2warning、前端153/153及浏览器7+2场景。[验收](../experiments/development_round1_acceptance_2026-10-12.md)与[交接](development_round1_handoff_2026-10-12.md)；六类联网仍pending |
| R2-01 结构筛选排序 | automated_browser_passed / native_pending | 88a847c；平台/实例/可见性/来源/模型/窗口筛选、unknown独立、窗口交集和稳定UTC排序已接页；npm188通过，build04七组Edge交互/25图实际审阅，390px长身份卡片修复复验通过；[契约](../run_library_organization.md) |
| R2-02 收藏别名备注 | automated_browser_passed / native_pending | af8d955 / 183110b；可信工作区/稳定身份、纯文本、有界原子存储、原生白名单桥及页面队列已接入。桌面/偏好/元数据/验证入口联合117 passed、4符号链接条件skip；Edge收藏/备注/别名及字面HTML输入已验，EXE A/B重开待验收 |
| R2-03 比较契约 | implemented / targeted_passed | fd21c77；同平台同实例2–4仓库或稳定同仓库双run，月份/参数/组件/来源可比性；12项手算/身份/纯度测试通过，实际合成API形状另已核对。[契约](../comparison_contract.md) |
| R2-04 比较读取生命周期 | automated_browser_passed / native_pending | 81ab561；最多4项/2并发和逐项重试；严格七类API读取/AbortSignal/缺失模型对/固定模型名6项并入实际188项npm；真实403注入/逐项重试、迟到响应、工作区/月份切换通过 |
| R2-05 比较UI | automated_browser_passed / native_pending | 两种模式、13指标/趋势、来源及参数限制、独立导航、保留选择及逐月解释往返已接入；build04七组交互/25张1366/390截图已主审与独立复核，表格局部滚动及深浅色可读；终态v2任务按钮另待原生 |
| R2-06 比较导出 | browser_passed / native_pending | d5ea7fe / d070b5b；冻结CSV/离线HTML接现有保存桥；浏览器冻结/下载/禁JS离线宽窄通过，双模型表局部滚动修复实际复验。同源EXE保存/取消/失败保留待验收 |
| R2-07 第2轮交付 | package_built / native_partial / delivery_pending | clean fecc719/0.7.0正式01包已构建并重核SHA；native02有比较、A/B、原生保存/取消/锁失败材料。部分视觉/离线重开/保护after/业务退出及验收交接未收口；当前无该包进程/19290监听，不回填退出0 |
| R3-01 复用资格来源 | implemented / targeted_passed | d644934；严格请求指纹、稳定身份、完整资源证明、原快照与当前权限门禁；纳入主代理103项实际定向测试 |
| R3-02 采集资源复用 | implemented / targeted_passed | a22e2c5；GitHub/Gitee/GitLab新run、流式校验复制、部分资源第一页重采及原身份/快照来源。主审补GitHub异常导入与重复JSON拒绝；103 passed/exit0（resource-reuse-root04），真实请求节省pending |
| R3-03 A组任务/交付 | implemented / targeted_passed / browser_blocked / delivery_pending | 13d2073 / c5ea1db：来源贯穿13指标/两模型/解释/导入与导出，显式默认不复用重试、CLI/候选预览/UI及GitHub取消回调已接通。实际141/194项Python定向、frontend193/build通过；浏览器provider失败，冻结c5ea服务已自然退出0/19292释放，实际交互未完成。独立clean包与原生仍待验收 |
| R3-04 10/100/1000基准 | server_ui_measured / acceptance_limits | 270观察/30组/60实际HTTP worker均exit0，n=3新进程及n=15热读；1000项runs热p50约10.89秒。独立派生UI矩阵每规模3样本，1000页面就绪p50 12.36秒、四仓3.77秒；未清OS缓存，不称磁盘冷读或即时加载 |
| R3-05 实证优化 | server_ui_measured / native_pending | 2e3a5c1；control/library一次严格枚举，无持久缓存。108实际HTTP观察/24worker全0，读取减半；1000热p50 19.68→11.39秒。3070a97更新[测量记录](../experiments/development_round3_performance_acceptance_2026-10-12.md)，12图主审、100/1000资料库loading及10项服务1/1/浏览器退出unknown保留，不代替原生 |
| R3-06 有界备份格式 | implemented / targeted_passed | 标准库ZIP、3必需+calibrated可选、v1/v2严格校验、摘要/容量/源复核；14项生成器测试及8f82851入口已纳入227项定向。原生文件窗口仍待C组验收 |
| R3-07 校验恢复预览 | implemented / targeted_passed | 1e668c3；有界ZIP逐字节/摘要/身份校验、私有短期ticket、逐run原子/整批partial结果。主审补unchanged提交前重验与取消；备份/恢复/导入94 passed/exit0，无原生或接口交付声明 |
| R3-08 C组原生/交付 | implemented / targeted_passed / delivery_pending | 8f82851：短期单次票据、受保护路径无关API、CLI、原生ZIP选择/保存桥与资料库选择/容量/预览/部分结果。227项Python定向/2既有warning、frontend195/生产604模块build全0；[操作与失败记录](../curated_archive_workflow.md)。浏览器、独立clean包/原生/CSV-HTML往返仍pending |
| R3-09 本地验证入口 | default_full_passed | f8dbc6b / cf56fdd；凭据/PAT隔离、空cwd、8位随机短basetemp、实际退出码、失败即停及环境恢复。首次default-full两项Windows路径/编码失败已保留并修复；第二次实际Python986 passed/5条件skip、frontend188、PS5.1/7解析、compile/CLI/build/desktop boundaries全部0，报告local-validation-root-full-20261012-01a129b9-02 |
| R3-10 CI | pending（托管条件） | 当前git remote为空；不假定GitHub托管、不自动push或发布 |
| R3-11 第3轮汇总 | pending | A/C分组证据，B/D按实际适用，保护及限制交接 |
| R4-01 事实规则 | contract_frozen | 2078544；同一严格快照、连续完整三月、固定规则/分母/历史参数，不称因果或平台校准 |
| R4-02 事实纯计算 | implemented / targeted_passed | df0a86b；严格快照/原13指标/内嵌两模型推导三月事实，0/null/缺月/部分有明确边界；实际npm188包含其9项，UI另属R4-03 |
| R4-03 事实UI/HTML | implemented / targeted_passed / browser_native_pending | d50aff0；同一冻结摘要与HTML、逐月计数/历史解释跳转、空态原因/转义/迟到摘要拒绝。实际199项前端/608模块构建全0；首轮EPERM保留。浏览器宽窄/键盘/切换与新EXE仍待验收 |
| R4-04 集中度 | implemented / targeted_passed | 534a6b2；正整数作者ID及明确非Bot子集Top1/Top3，GitLab原生作者未知，身份/窗口/资源完整性独立；主代理52项实际通过，尚未接可选成果链路 |
| R4-05 月度留存 | implemented / targeted_passed | dfa35b3；相邻严格UTC月、同scope与可辨识非Bot账号集合，完整空当前可0、空基期/不完整null，分母/观察交集/身份局限独立输出且不持久个人ID。作者模块81项纳入主代理102项定向与默认986项全量，扩展链路另待R4-06 |
| R4-06 可选成果链路 | candidate_uncommitted / integration_pending | contributor_extensions.py及测试/说明三文件保留，既有98项定向通过；独立版本/身份/source严格校验候选。落盘/API/导入/归档版本/UI/导出全链路尚未实现，不改旧四类核心与13项/两模型 |
| R4-07 验证协议 | candidate_uncommitted / research_pending | platform_validation_protocol等五文件候选，样本/参考/分组/时间与来源协议已写，真实最低样本/分层/接受标准及独立标签条件未冻结，不伪造参考 |
| R4-08 v2验证工具 | worker_targeted_passed / uncommitted / main_review_pending | run05实际12 passed/exit0；同path/remote ID双GitLab实例按repository_id目录读取、时间泄漏两方向、AI-only insufficient、pending/缺参考/隐私与CLI非0覆盖。仅draft/insufficient，不产生passed或校准结论 |
| R4-09 真实评价/模型 | pending（条件不足） | 未提供真实样本/独立标签/验证集；不改旧模型 |
| R4-10 首响 | pending（条件不足） | 用户联网暂待验收；未授权额外评论范围，不扩大默认采集 |
| R4-11 第4轮交付 | pending | 产品与研究状态分开，扩展/历史/归档回归及clean新包 |

证据根：`build/acceptance/rounds-20261012-01a129b9/`。主代理拥有共享control/API、测试入口、App集成时序、原生桥、版本、文档与根三份记录；三个worker按当前明确文件独占，不暂存/提交/回滚他人变更。外部账户、自动发布、数据库/集群和论文正文不在当前范围。
