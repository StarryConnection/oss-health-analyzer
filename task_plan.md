# 三项来源／覆盖P2完整修复实施（2026-10-17）

用户已批准[修复计划](docs/plans/source_coverage_p2_remediation_2026-10-17.md)并选择完整交付；开工e7f08a7，除本计划草稿外工作树干净。只修覆盖原因/文案、合法身份状态、Release复合时间字段；不重新联网采集、不改旧数据/分数、不扩大私有/自建验证。

| 边界 | 负责与写入范围 | 状态/出口 |
| --- | --- | --- |
| coverage | 主代理独占主树coverage.py、workspace.js及相应Python/文案测试 | 待建立当前保护基线，红灯后修复 |
| comparison/export | Luna/max worker独占新隔离worktree的comparison.js、comparisonExport.js、sourceEvidence.js及对应测试 | 待启动；不改主树/共享记录，独立commit交接 |
| integration/QA | 主代理独占集成与共享文档；只读reviewer不跑测试/扫描 | 组件交回后完整回归、四仓离线、新clean包及定向视觉/原生；工具阻塞如实记录 |

新证据根build/acceptance/source-coverage-p2-20261017-1859；保护当前旧包含r2、原frontend/dist与真实数据/宿主偏好，不复用旧1282当穷尽清单。所有旧失败/旧worktree留存。以下是前轮记录，不代表当前尚未开始修复。

# 当前验证范围与问题复核（2026-10-17）

用户明确：私有／自建仓库等条件验收记为**未具备条件，未验证**；本轮软件真实联网验证结论仅限已测四公开仓库，不把缺条件项作为本轮必须补采的阻塞。视觉/浏览器/原生相应范围已完成，不再暂停或待执行。

- [x] 核对clean8a715d6、最新视觉12/原生10报告与实际源码；未改业务代码、未重采或重算旧成果。
- [x] 确认原两P2仍在；新增Release合法复合字段被来源校验拒绝，四份真实API产物的内存隔离诊断均复现，未改磁盘成果。
- [x] 同步当前范围/状态与[三项剩余问题](docs/experiments/public_scope_remaining_issues_2026-10-17.md)，文档检查与限定提交收尾；不重跑已完成视觉或无关全量测试。
- [ ] 三项P2修复属于后续实施，本轮只检查并报告；不把身份不足改为完整，不放宽混口径比较/导出门禁。

以下保留此前实际轮次记录，原“两P2”不含本次新增诊断。

# 提交时间口径视觉、浏览器与原生续验（2026-10-17）

用户本轮明确要求开始此前暂停的视觉、浏览器和原生验收。基线为 clean `b01bd0d`，沿用项目已确认的 Luna/max 子代理；浏览器 worker 与构建 worker 仅写独立 ignored 输出，主代理负责原生、证据复核和文档。本轮不修改业务源码、不重新采集、不重算旧分数。

- [x] Git/并行会话与工具核对、1282 文件保护 before（0 跳过）。
- [x] clean HEAD 新 EXE 构建：0.8.0，输出 `dist/windows-timebasis-ui-20261017-r2/`；首轮权限失败保留。
- [x] 原生首屏/新旧标签、CSV 取消及 CSV/HTML 真实保存、关闭重开恢复；两轮正常父子均 exit 0，19876 独占绑定释放通过。
- [x] 浏览器12项通过，含追加内部冲突独立注入；17张索引图齐全，主代理复核核心画面。
- [x] 保护 after1282无变化、来源及两组副本72项一致，全部本轮业务实例关闭，双端口最终独占绑定释放通过；验收报告完成。
- [x] 六份本轮文档UTF-8/172个本地文件链接/限定敏感特征与差异检查；提交边界仅这六份文档，实际提交身份以Git记录为准。

证据根 `build/acceptance/timebasis-ui-20261017/`，见[完整续验报告](docs/experiments/commit_time_window_ui_native_acceptance_2026-10-17.md)。两项P2未修：逐月“来源采集未完成”文案将身份不足误称采集不足；比较页合法 `actor_identity.status=unavailable` 被来源校验降为未知。后者与 Commit 时间口径未知不同，不能据此宣称时间导出门禁失败。完整产品/模型验收仍未通过。以下保留各轮当时记录。

# 新v2运行提交时间口径与窗口分页（2026-10-17）

用户已明确批准仅新运行可采用提交时间，须显式标注、保留旧成果并限制混合口径比较。起点clean8ccca05，master；本轮原四公开样本范围不扩大，GitHub v1与历史成果保持作者优先旧契约。新raw/processed/source显式commit_time_basis=committed_at，且与source.resources.commits.collection.time_field强一致；旧成果不补字段，缺省不得解释成新口径。source只扩这一项严格v2白名单，旧应用会拒绝未知字段而非误将新成果按旧口径比较。scout提出仅复用time_field的更小方案，但主代理因旧reader漏读嵌套time_field的兼容风险选择显式marker。

本任务是multi-seam：后端固定时间/窗口/复用与前端标注/比较为独立可测试边界。先按冻结time_field契约分组件写入，交回独立提交后主代理转集成/验证；一worktree一源码writer。

| lane | cwd/隔离 | 归属/权限 | 状态与出口 |
| --- | --- | --- | --- |
| backend | 主仓库D:/作业/毕设/项目 | 主代理独占Python、后端测试及共享文档 | complete；327a329：提交时间/窗口/分页/旧raw兼容/复用，严格来源平台身份P2复查已清 |
| frontend | build/acceptance/timebasis-20261017-0156/frontend-wt（detached82bf6ad） | Luna/max worker已完成交接；不再写入 | complete；746e305/82bf6ad已核白名单并合为5c0e42b/8276f1f；四P1门禁修复经只读复核无遗留 |
| stale-build guard | 主仓库 | 主代理；Luna/max只读审查 | complete（源码/自动）；首个文档head真实能力meta，拒绝注释/脚本/模板/重复/未知标签；显式--frontend-dist保留旧构建，复查无遗留 |
| integration/review | 主仓库 | 主代理独占集成与证据；reviewer均完成 | complete（已授权非视觉范围）；Python1187/5环境skip、frontend235及全部入口阶段0；真实raw/API160、JS比较/导出35、clean f6e3f85独立构建ASGI15；保护after1282/0变/0跳过/0增删；最终文档与Token/链接检查见delivery-check02.json，视觉/原生与四轮整体仍pending |

证据根timebasis-20261017-0156；保护before1282/0跳过，含原frontend/dist六文件（不覆盖）。沿用100条/页、20页/资源，只新workspace/run，不覆盖旧配置/成果/包，不改模型或补造账号。四仓20资源collection complete，Commit各1–3页；应用总状态仍因身份/覆盖限制partial_failure，不冒充完整产品/视觉/模型验收。default-full首轮7失败已保留：6个旧合法HTML测试构造缺能力标签，另1个源码注入回归受Git CRLF影响；补构造器/归一换行，不放宽数据隔离或错位断言，第二轮全通过。[本轮验收报告](docs/experiments/commit_time_window_acceptance_2026-10-17.md)；独立新前端位于frontend-build01/dist，原前端构建与旧EXE均不覆盖。所有worker/reviewer已交回，隔离worktree只留存现场；未启动业务应用窗口或常驻服务；ASGI核验不绑定socket，自动测试临时资源由测试收尾。以下保留前轮快照修复记录；其中“口径待决”已被本轮新授权替代。

# 窗口分页与贡献者快照修复（2026-10-17）

用户截图要求两项：安全窗口过滤/可靠分页，以及快照专用适配/身份质量分级/缺身份影响隔离。实际起点clean c3c3574、master单worktree。Commit现按作者时间，平台服务端窗口可能按提交时间；主代理已申请“仅新运行改提交时间”业务决定，**尚未收到同意，不改该口径**。当前只推进可独立完成且已授权的贡献者快照，其他安全窗口优化后续按确认范围处理。

| 步骤 | 状态 | 归属/验证出口 |
| --- | --- | --- |
| 实际现场及保护 | complete | 新证据根window-snapshot-20261017-0124，1282保护before/0跳过；scout只读无主管待决请求 |
| Gitee原生快照采集/去重/复用 | complete（实现/自动/真实子资源） | 3893545仅原生contributors单响应，Hutool446条/1匿名行、Sa-Token81条均保留；旧该资源proof失效，不改月活身份 |
| 快照身份质量分级 | complete（实现/自动） | worker交回normalizer/新质量测试；全账号/混合/无账号三档，Gitee无键行仅行号局部键，v1兼容；主代理修P2数字账号别名去重并独立复核 |
| 定向/真实子资源/全量集成 | passed（第2项范围） | 定向187、完整1150 passed/5环境skip/2既有警告、compile0；最终两真实快照经实际下游28检查通过，其他资源明确未请求/unknown |
| 独立审查、保护after、文档提交 | complete（本轮快照修复） | 两路Luna/max只读审查及P2复查无遗留；1282保护0变/0跳过/0增删；第1项Commit时间口径仍待用户确认，未前端/视觉/原生/打包 |

[快照修复、真实子资源与待决条件](docs/experiments/contributor_snapshot_acceptance_2026-10-17.md)。本轮仅完成截图第2项；第1项窗口过滤/可靠分页没有实施或标通过，整体四轮及完整联网仍未完成。以下保留上一轮全部记录。

# 四个获准公开仓库联网续验（2026-10-16）

用户指定GitLab `gitlab-org/gitlab-runner`、`gitlab-org/cli`与Gitee `dromara/hutool`、`dromara/sa-token`。起点`master / clean 2505a03`、单worktree；新证据根`build/acceptance/online-samples-20261016-1020/`。只读五类既有资源，CLI含首尾日2026-09-01～09-30（UTC结束不含10-01），100条/页、20页/资源；不扩为私有、自建、额外评论或研究验证。

| 步骤 | 状态 | 出口 |
| --- | --- | --- |
| 样本/凭据及保护before | complete | 四公开元数据200，平台凭据在本地.env仅存在性核验；两平台真实CLI dry-run均0；Hutool当前规范路径chinabugotech/hutool、远端164748，保留请求别名 |
| 真实采集及本地管线 | executed / partial_failure | 四仓均有真实成果及双模型；首轮12min边界取消Sa-Token，新run独立完成，Hutool已完成raw用真实阶段函数处理；历史页限/身份限制保留 |
| Gitee分页400限定修复 | complete（实现/自动/真实子资源） | 2b88487将Issue Link精确sort=created_at正规为created，7新回归；真实Sa-Token open180条末页、Hutool closed两页200条通过，未重采全部五资源 |
| 来源/指标/模型/API独立核对 | passed（限定范围） | raw独立计算及真实进程内受保护API181项通过；CLI双模型84.57仅响应组件，其他三仓null；非视觉/原生 |
| 自动、保护after与交付 | complete（本轮测试/修复范围） | 定向101、完整1118 passed/5环境skip/2既有警告、compile0；Luna/max独立只读无发现；1282保护0变/0跳过/0增删，文档单独提交 |

[四仓真实联网测试与证据](docs/experiments/public_repository_online_acceptance_2026-10-16.md)。A/C已获准并实测partial，完整采集未通过；B/D私有、E/F自建无样本仍pending。未改真实配置、未启停业务服务、未做前端/视觉/原生或新包；四轮整体未完成。后续先核实时间过滤及Gitee快照契约，不自动扩页限或补造身份。以下保留上一轮网络层检查，不以其替代当前端到端采集。

# 联网测试启动（2026-10-16）

用户要求开始联网测试并继续。起点`master / clean d027649`、单worktree；本轮只检查官方站点网络及现有采集安全逻辑，保护真实数据/凭据，不自行选取未提供的仓库。

| 步骤 | 状态 | 实际结果与边界 |
| --- | --- | --- |
| 仓库/范围及保护基线 | complete | 工作树/暂存空；1282文件before/after无变化、无跳过、受保护根无增删，宿主偏好不变 |
| 官方DNS/TLS/HTTP基础检查 | complete（网络层） | 三平台DNS/TLS1.3校验通过；GitHub官网/API200，Gitee200/401，GitLab301/401；不带凭据、不跟随跳转、不采集仓库 |
| 采集/错误/凭据绑定定向回归 | complete（离线） | 首次外层venv缺pytest保留失败；改现有Python3.12，新空cwd复验57 passed/exit0 |
| 六类真实仓库采集 | blocked（待样本/凭据） | 具体URL及私有/自建条件尚未提供；最近完整月、100条/页、20页/资源沿用既有预算，不冒充端到端通过 |

[联网基础检查与续验条件](docs/experiments/platform_online_connectivity_2026-10-16.md)；证据根`build/acceptance/online-20261016-0954/`。无产品修改、全量/前端/视觉/原生复验或新包，四轮整体未完成。以下保留历史。

# 非视觉功能完善（2026-10-16）

用户明确排除需要视觉验收的部分。起点 `master / d0c0813`、工作树/暂存为空、单worktree。本轮只做离线纯逻辑、API/CLI与自动测试，不开浏览器/原生窗口，不改展示样式，不把视觉或联网/研究条件项标通过。子代理既有Luna/max请求fetch failed，本轮主代理直接执行，不换模型。

| 步骤 | 状态 | 范围与验证出口 |
| --- | --- | --- |
| 当前状态与保护基线 | complete | 新证据根nonvisual-20261016-01a14236；1282基线哈希0变/0跳过、0增删、宿主偏好不变 |
| 历史评分证据精度核验 | complete（纯逻辑/自动） | c9a0dd3按精确内嵌权重验证贡献，不用舍入展示权重重乘；真实API双模型事实及纯逻辑篡改/组件变化边界通过，不重算旧分数 |
| 本地复验npm配置隔离 | complete（实现/自动） | 06333fa清理继承NPM_CONFIG_*，用户/全局两个独立空配置；干扰配置、真实npm、父环境恢复与PS5.1/7共6项通过 |
| 自动回归、文档与限定提交 | complete（本轮非视觉范围） | 最新1111 passed/5 skipped、frontend220、全部入口阶段0；验收记录/根记录同步，视觉/原生及条件项仍pending |

验收入口：[非视觉完善记录](docs/experiments/nonvisual_improvements_2026-10-16.md)。未启动浏览器/原生业务窗口，未重建EXE；旧候选1a3aaa8不含本次c9a0dd3修复，不能把旧可视证据转为本轮通过。

以下保留上一轮全部记录。

# 离线验收续接（2026-10-16）

用户要求依据完整交接继续完善。起点 `master / f29d0cb`、工作树/暂存为空、单worktree；产品仍为 `c426992 / 0.8.0候选`。本轮先处理P0保护与可复用离线证据，补R3 A最终源码浏览器和R4三月source-v1验证缺口；不扩展联网、模型研究或论文。原生验收须有实际GUI工具，当前MCP无服务、Browser插件未提供，不以模拟桥代替。

| 步骤 | 状态 | 责任/边界及验收 |
| --- | --- | --- |
| P0保护与实时现场 | complete（本轮范围） | 新根continuation-20261016-01a14236；1280基线哈希0变/0跳过，宿主不变，只有声明的2新包文件增加；专用端口/所属EXE均无活性 |
| R4既有截图独立复核 | blocked | 已授权Luna/max运行fetch failed、无成果；未换模型，主代理接续新轮实际截图审阅，不算独立复核 |
| 最终源码离线浏览器缺口 | passed（限定范围） | R3 c426源及正确dist主入口0，fresh/reuse/fallback/取消重试/迟到；R4修复920fb66 source-v1状态兼容，148断言/17图/8下载，三月实际键盘焦点及宽窄/HTML已看 |
| 定向验证、状态与限定提交 | complete（本轮修复/自动/候选构建） | 定向5通过，完整1110/5skip、frontend218及全部阶段0；clean1a3aaa8新R4候选构建/身份通过，正式包dist浏览器再跑148断言通过；原生/联网和四轮整体仍pending |

本轮验收入口：[离线续接记录](docs/experiments/offline_continuation_acceptance_2026-10-16.md)。新包`dist/windows-round4-20261016-01a14236-01`来自clean1a3aaa8，build ID plan61-20261016T011447Z-cf5a2056；正式包dist在r4-03-packaged-dist实测148断言和关键截图复看。额外EXE --help是帮助对话框，35s超时触发launcher自动终止，所属帮助子进程随后正常关闭/实测0，冒烟未通过。保留全部失败，不伪造原生交付通过；下一步用该修复包补R4原生，并接续R3 A/C及R2余项。

以下完整保留历史交接记录。

# 完整项目交接（2026-10-15）

用户最新要求为完整项目交接文档。本次只整理全项目架构/运行/数据配置/模块契约/可选栈/版本包/证据/未完成项，不新增功能或验收轮次。已编制[完整交接](docs/PROJECT_HANDOFF_2026-10-15.md)，补README与docs导航。只读重核两处7/15/230成果、0.3–0.7旧包实际身份和本轮资源，1274项保护after无变化、0跳过/意外增删；三个新包新增6文件符合声明。四轮总体未完成，不标complete；后续按完整交接P0/P1继续。

子代理现场均pending_init，已中断待初始化回合；15:08宿主19295–19297无监听且本轮QA路径匹配进程为空，不推断旧退出0。R2HTML原生/新三包仍未验收；R3 c426仅源归档准备；R4 execution06数据报告134项成功，完整视觉/退出及原生仍待收口。以下保留前一阶段推进记录。

# 恢复四轮推进（2026-10-15）

用户已明确恢复推进，目标工具状态active。当前实际起点master / clean60c5d57、0.7.0、单worktree、暂存空；原8个R4候选已提交，不能沿用10月13日“未提交”的旧状态。N1贡献结构全链路/浏览器及R4验证工具已入库，N3既有两失败已修，已有1093/213回归记录；本轮须按实际冻结源码再补交付，不将旧结果当新包验收。

| 续接阶段 | 状态 | 责任与出口 |
| --- | --- | --- |
| 当前状态、源计划及并行审计 | complete | 主代理；原四轮37项范围与条件联网pending保持，其他相关软件会话未加载 |
| R2原生/证据缺口 | in_progress | r2_native仅写新ignored验收；核对既有材料、补最小必要交互与可靠进程句柄/实际退出，主代理复核 |
| R3 A/C实际浏览器与新包 | in_progress / packages_built | r3_browser合成客户端+真实pipeline，冻结60c5并独立前端；主代理已从clean c426992分别构建A/C新0.8.0包，原生仍须逐包验收 |
| R4扩展兼容与事实交互 | automated_passed / browser_in_progress | b95d7d2/a9684e3归档与v1/v2严格读取修复；extensions_identity已交回源码，转为最终冻结源/新包dist的真实R4浏览器，原生另验 |
| 当前集成、版本与最终交付 | regression_passed / acceptance_in_progress | c426992/0.8.0默认全量1107/5skip、前端217及全部阶段exit0；三个独立包已构建/身份核验，保护after、分组原生/最终交接仍在执行 |

本轮新证据根 `build/acceptance/rounds-20261015-01a129b9/`；当前独立[进度交接](docs/plans/development_progress_handoff_2026-10-15.md)已写明源码/包/自动证据与仍在执行的动作。旧包/原成果/失败材料全部保留。子代理沿用已确认gpt-6-luna/max，不自行提交或更改共享文件。不能用R2 fecc719包代替R3/R4；联网、真实独立参考、首响额外资源与CI托管单独pending。以下保留原交接历史。

# 当前进度交接（2026-10-13）

已按用户要求编制[独立推进交接](docs/plans/development_progress_handoff_2026-10-13.md)。本次只核对进度/证据与写文档，不继续实现或重跑功能测试。交接前实际源码为 master / b18f35f、0.7.0；单工作树、暂存为空，8个R4候选仍未跟踪，保留原地。四轮目标未完成，当前目标工具为usageLimited，未标complete；当前运行代理仅主代理，后续沿用已确认gpt-6-luna/max。

新增已验证提交：d50aff0事实UI/冻结HTML/逐月依据跳转，前端199/build608通过；3070a97记录实测UI性能与截图/退出限制。R4验证工具worker run05实际12 passed/exit0，五文件未提交；贡献扩展三文件仍待全链路。R2 native02已取得两比较模式、原生报告保存/取消/锁失败保留及A/B材料，正式交付、保护after和部分视觉仍pending。本次只读确认批准R2包无进程、19290/19292–94无监听，不能由此补填业务退出0。

本轮验收后共享源码增加521f111/ef7275c baseline-v2与b18f35f GitHub分页优化；本会话未独立复验，提交说明中的两项失败仍待日志/复现。现有测试与clean fecc719/0.7包不得当作最新HEAD全量通过。联网继续按用户选择待验收。以下保留此前实施历史；当前出口以交接文档及更新状态表为准。

# 四轮项目推进实施（2026-10-12）

续接至 `8f82851`：R3 A 显式复用任务/CLI/界面和来源传递已提交 `13d2073 / c5ea1db`，实际 Python 141/194 项定向、frontend193/build通过；A 浏览器按冻结 c5ea 源码继续。R3 C 归档 workflow、受保护 API、CLI、原生二进制桥与资料库入口已独立提交 `8f82851`，最终定向 Python227、frontend195/build通过；浏览器/独立clean新包/原生往返仍pending。R2既有 clean0.7包原生现场继续，未以新源码或自动结果替代。R4五文件验证辅助由原worker主审，贡献扩展三文件保留未提交待集成。四轮完整目标保持，联网仍按用户选择待验收。

用户明确要求完成推进书中的几轮项目推进；实时仓库已有四轮37小项计划，按此完整范围实施。起始master / cleandd80478、0.5.0、单worktree、相关已加载软件会话空闲。联网经用户回复保留待验收，继续全部离线功能，条件项不替代为mock通过。

第1轮clean候选03（d87e624 / 0.6.0）离线交付已完成，联网仍pending。第2轮资料库、原生元数据桥、比较及冻结导出已集成；build04实际七组Edge交互/25张宽窄截图已审阅，npm188与生产构建通过，新clean包及原生A/B/保存继续。第三轮复用资格/采集d644934/a22e2c5主审103项通过；恢复1e668c3与备份/导入94项通过；合并启动2e3a5c1前后108实际HTTP观察/24worker全0、读取减半，UI另测。默认全量入口首失败保留，cf56fdd修复后第二次实际Python986 passed/5条件skip、frontend188、PS5.1/7及全部阶段0。第四轮事实辅助已提交，集中度534a6b2及留存dfa35b3作者模块81项纳入本次102项定向/986全量，扩展链路待实施。主代理负责共享App/API/桥、文档与限定提交。37项实际状态见[实施状态](docs/plans/development_execution_status_2026-10-12.md)，完整目标仍为四轮。

每项验证/说明/限定提交，R1/R2/R3 A/C/R4按共同70门槛做独立clean新包/浏览器/原生验收。保护真实配置、数据、标签、历史分数和旧包；旧71–80复用。CI无当前remote、真实模型参考/额外评论无条件，分别pending；性能先测后决定优化。

本次首次读取新计划及旧证据目录输出过长，后续只读对应小项/文件短段，不再扫描全部manifest。有效Retry-After为0/过去日期取0，与GitHub保持一致；缺失/非法才退避，未给现有任务擅设默认预算。初次根记录补丁因未核对progress标题整体拒绝、无写入；已按实时标题修正，保留历史。

以下保留原计划编制和交付的历史记录。

# 四轮详细实施计划编制（2026-10-12）

用户要求依据推进计划把每轮拆成可交给工作会话的小计划。本轮只编制文档，主代理独立完成；实时基线master / clean7d68fd42f7cf486013d5b7c470419a3b6aa1e7f8、单工作树、当前0.5.0，相关已加载软件聊天空闲。

| 编制阶段 | 状态 | 交付范围 |
| --- | --- | --- |
| 总纲、Git、记录及已有编号核对 | complete | 沿用65–70、81–87；不重新分配全局编号，不实施功能 |
| 微任务依赖、契约与责任核对 | complete（文档） | R1/R2/R3/R4局部编号，明确前置/条件、共享单一责任与独立提交 |
| 索引及共同执行/验收约定 | complete（文档） | 分轮入口、单项启动说明、条件任务与交接门槛 |
| 四份详细轮次计划 | complete（文档） | 8 + 7 + 11 + 11，共37项，各含前置、实施、负责、验证、完成、提交和轮次启动说明 |
| 文档内容、链接、历史与限定提交 | complete（文档核验） | 11份Markdown、224处本地链接、37项六类字段/编号与启动说明、根历史及原索引/总纲保留检查通过；限定本轮11份文档 |

已落盘[详细索引](docs/plans/development_rounds_index_2026-10-12.md)、共同约定与四轮计划。第3轮分采集恢复/性能/备份恢复/交付自动化四组，A/C分别做70；第4轮研究不阻塞事实摘要交付。线上样本、CI托管、新指标额外采集和平台校准按实际条件单独标记，不因详细规划自动获得外部操作授权。以下保留此前总纲和交付记录。

# 后续推进计划编制（2026-10-11）

用户要求评估还需添加/完善的功能及项目后续发展，并交付可推进的计划书。本轮为文档规划，主代理独立完成；不实施功能、不采集、不启动服务/数据库。开工基线master / clean04bbf20881dcf7729b7c51762fff655da6eb35c3、单工作树，相关已加载软件聊天空闲；当前产品0.5.0。

| 编制阶段 | 状态 | 说明 |
| --- | --- | --- |
| Git、当前交付与既有计划核对 | complete | 71–80实现已交付、真实联网待验收，65–69仍待实施 |
| 关键源码与功能缺口核对 | complete（静态核对） | 已有基础搜索/主题/诊断字段/实验工具复用；未做本轮功能与性能测试 |
| 后续路线、优先级与独立任务 | complete（文档） | 复用65–69，新增81–87；默认下一轮81 + 66 + 84 + 70，其余按轮次/条件推进 |
| Markdown落盘与索引 | complete（文档） | [推进计划书](docs/plans/project_development_roadmap_2026-10-11.md)，含启动说明及稳定版停止条件 |
| 文档内容、链接、历史与差异检查 | complete（文档） | 5份Markdown、124处本地链接、81–87/旧编号、默认范围、围栏/编码/历史保留与差异检查通过 |

全部推荐功能保持待实施/待验收，本轮编制完成不构成功能完成或外部操作授权。第1轮缺联网条件时继续66/84，81保持分项pending；旧71–80实现不重做。

81优先包含共享平台客户端Retry-After截短到60秒的静态问题；修复和假时钟定向测试可离线独立开展。本轮只记录，没有修改产品源码。

文档首轮更新因findings标题已变更而校验失败，未写入；按实时首段修正后更新，不覆盖上一轮记录。以下完整保留之前实现、交付与历史规划。

# 计划71–80：Gitee / GitLab 功能实施（2026-10-11）

用户已授权按两份计划完成功能拓展，并确认子代理使用 gpt-6-luna / max。实际开工基线 master / 0a9831150f4e8836970945c8732966f0e3ccc153，工作树/暂存区干净，单工作树，同项目其他已加载聊天空闲。

| 阶段 | 状态 | 文件责任、验证及提交边界 |
| --- | --- | --- |
| 开工审计与保护 | complete | 主代理：初始与最终1244文件哈希0差异，无拒绝/reparse；两平台各24合成文件及最终包前后宿主偏好无差异 |
| 71 共享契约 | complete（实现/自动） | 095073c / cf4ff0e：v2身份、严格导入、受保护API、批次/CLI；混合拒绝和匿名拒绝通过 |
| 72 / 77 采集 | complete（实现/自动） | dd1ec92 / 695d4a3：两平台累计分页、状态/时间/身份；GitLab原生无id快照键补齐，23项采集及43项集成通过；真实联网待条件 |
| 73 / 78 标准化与计算 | complete（实现/自动） | 5f952d5：13指标/两模型v2，空0、不可用null、活动整组件排除及权重手算通过 |
| 76 实例与凭据 | complete（实现/自动） | 095073c / cf4ff0e：会话PAT实际执行、环境URL绑定持久化、地址门禁及重试绑定通过 |
| 74 / 79 UI与导出 | complete | 67a4ace / e729fd2；77项前端、16浏览器交互、2339独立导出断言通过；来源原因、窗口文案、迟到响应和390px实际导出复验通过 |
| 75 / 80 集成交付 | complete（条件联网待验收） | Python691/1skip/2warnings、compile/13CLI及build通过；clean1c60525的Gitee0.4最终02、cleand2396f3的GitLab0.5新01均原生保存/取消/失败保留/离线重开通过，实际父子自然0；保护、验收和交接完成 |

主代理维护根记录/共享文件，workers不提交、不回滚他人改动。证据根 build/acceptance/platforms-20261011-01a129b9/。旧GitHub v1、真实数据/.env/配置/旧包保持保护；65–69待实施。真实联网仅限明确授权样本，缺私有PAT或自建实例的验收记录待验收。两份计划内容作为需求与范围资料，文内启动提示不单独构成外部操作授权。

当前源码0.5.0；[Gitee验收](docs/experiments/gitee_repository_analysis_acceptance_2026-10-11.md)与[GitLab验收](docs/experiments/gitlab_repository_analysis_acceptance_2026-10-11.md)分别记录最终包、SHA、build ID及限制；[Gitee交接](docs/plans/gitee_repository_analysis_handoff_2026-10-11.md)、[GitLab交接](docs/plans/gitlab_repository_analysis_handoff_2026-10-11.md)提供独立提交和获准联网接续。19271/19274/19275释放，本轮主要进程0，source03/04实际退出0。原生01早期候选保留，不能代替最终02修复验收。最终文档另行限定提交，不重写包内clean源码身份。

## 当前错误与处理

- 首轮审计输出超出工具预算；后续按模块短段读取，所有实际结果已存会话store。
- ingestion/settings.py 不存在：改用 rg 定位实际 config.py，不推测模块名。

以下保留此前规划和交付历史。
# 计划71–80：Gitee / GitLab 仓库分析规划（2026-10-11）

本轮仅按用户要求编制可交给工作会话的 Markdown 计划，由主代理独立完成。编制基线为 `master / 4f4cd7722e05593e72051994d9e72b35810be36b`，工作树干净，单一工作树；71–80 没有已占用编号。产品0.3.0，计划62–64 / 70已交付，65–69保持待实施。

| 项目 | 当前状态 | 入口 / 说明 |
| --- | --- | --- |
| 基线、范围及编号核对 | complete | Gitee / GitLab分开，公开及授权私有；GitLab含自建实例；先独立分析 |
| Gitee计划书71–75 | complete（文档） | [计划书](docs/plans/gitee_repository_analysis_plan_2026-10-11.md)；公共基础→采集→计算→界面→验收 |
| GitLab计划书76–80 | complete（文档） | [计划书](docs/plans/gitlab_repository_analysis_plan_2026-10-11.md)；依赖71；实例→采集→计算→界面→验收 |
| 文档索引与交接记录 | complete（文档） | 两份计划包含启动说明、依赖、责任、测试、分层验收及提交边界 |
| 文档内容、链接与差异检查 | complete（文档） | 6份Markdown、97处本地链接、71–80编号、围栏、旧记录保留及差异检查通过 |
| Gitee功能71–75 | pending | 本轮未实施，未采集、未构建、未做功能验收 |
| GitLab功能76–80 | pending | 本轮未实施；不得把规划或mock当真实联网验收 |

先交给工作会话实施Gitee，完成共享契约交接后再实施GitLab。所有新平台成果走本地受保护读取；旧GitHub成果保持兼容；未知与不完整指标使用null及原因。保留以下历史记录。

# 计划62–64 / 70：首轮软件增强完成（2026-10-08至11）

用户要求根据计划书开始完善项目；本轮按默认范围实施62、63、64及70，65–69仍为后续路线。开工基线为 `master` / clean `77bedd7ba54d2c66d0c422777a5b3b5a3386e00b`，单一工作树，相关其他聊天空闲。用户在本会话确认使用子代理及 `gpt-6-luna / max`。

| 阶段 | 实现 | 自动验证 | 浏览器 | 新EXE原生 |
| --- | --- | --- | --- | --- |
| 开工审计与保护 | complete（可读范围） | 1201文件哈希；4目录/3文件ACL受限 | 不适用 | 不适用 |
| 62.1 来源契约与兼容读取 | complete | 92定向、103兼容、19 API通过 | 不适用 | 不适用 |
| 62.2 完整性展示与指南 | complete | 62专用镜像45项；最终前端62项/build | complete | complete |
| 63.1 历史参数评分解释 | complete | 12定向及26集成通过 | 不适用 | 不适用 |
| 63.2 解释页面与指南 | complete | 63专用镜像49项；最终前端62项/build | complete | complete |
| 64.1 CSV/HTML生成与字段契约 | complete | 导出6项；原生保存内容与API逐列匹配 | complete | complete |
| 64.2 页面、原生保存与指南 | complete | 前端62项/build、desktop52项及独立复核 | complete | complete |
| 70 集成、clean HEAD构建与交接 | complete | Python620/1skip/2warning、compile/help、PS5.1/7、新包clean4241 | complete（19场景及离线打印） | complete（默认显示、保存/取消/失败/重开、自然0） |

子代理先只读审计再确定独占文件边界：coverage_backend负责62后端，scoring_backend负责63计算，frontend_enhancement负责Vue页面；主代理负责导出/桌面桥接/API接入、文档、提交和验收。保护其他修改及真实数据，不启动GitHub采集、Docker、数据库或集群。使用独立ignored目录 `build/acceptance/enhancement-20261008-01a118ea/`；所有测试从其空cwd运行并显式指定repo pytest.ini/tests/PYTHONPATH。旧包和用户原实例保持。

最终0.3.0包为 `dist/windows-enhancement-20261008-01a118ea-02`，clean源码 `4241af9`，实际EXE/JS/CSS身份及同配置重开匹配。默认原生最小820×600（捕获808×594）、Enter/空格、单月/多月CSV及HTML、取消、只读/占用失败通过；实际保存与只读API内容核验无差异。11页离线浏览器打印逐页审阅、独立探针重复表头通过。04及05业务父子均自然0，本轮进程0，19262/19264独占绑定确认释放；1201可读保护项、两个20文件夹具和真实用户偏好无差异。完整证据见[验收记录](docs/experiments/software_enhancement_acceptance_2026-10-11.md)，下一轮见[交接说明](docs/plans/software_enhancement_handoff_2026-10-11.md)。65–69仍pending。

本轮错误与限制：初次全目录AGENTS搜索遇归档临时目录ACL拒绝，缩小到实际仓库及祖先后未发现额外AGENTS；首次保护枚举被 `data/reports/thesis/health-v1-2024-2025` ACL拒绝中止，改为记录可读取文件哈希及不可读取目录，不能声称保护清单覆盖所有文件。最小月份弹层左侧外框轻微截边、HTML打印长表头拆行/分页留白如实登记；手工系统打印对话框及本轮在线后端未验收。暂停前最后source服务退出码unknown，历史捕获白色/AX不一致的根因仍未知，不由当前默认可见状态回填。以下规划和既有计划记录保留历史。

# 计划62–70：软件增强路线图准备（2026-10-08）

## 编制时状态：计划书完成，增强功能尚未实施

用户要求提供可交给工作会话的 Markdown 计划书，并明确规划阶段不使用子代理。本轮由主代理独立核对当前源码、契约与历史计划，编制 [软件增强计划书](docs/plans/software_enhancement_roadmap_2026-10-08.md)。编制基线为 clean `2842ea3`、`master`、版本 `0.2.1`。

| 阶段 | 状态 | 范围 |
| --- | --- | --- |
| 基线与能力核对 | complete | 现有计划编号、成果导入白名单、来源窗口、内嵌模型及有效权重 |
| 计划书与交接提示词 | complete | 范围、依赖、测试、兼容、提交边界、真实验收和保护要求 |
| 62–64 首轮开发 | pending | 完整性、评分解释、CSV/HTML 导出 |
| 65–69 后续增强 | pending | 比较、上下文、资源恢复、社区指标、性能测量 |
| 70 集成交付 | pending | 按实际轮次完成自动、浏览器、新 EXE 与保护验收 |

本轮仅修改规划/导航/管理文档，不修改产品源码，不运行功能测试或启动采集/服务，不派发子代理。以下保留已完成计划及历史状态。

# 计划61复审补充：61.1–61.6（2026-10-02）

## 当前状态：原计划61.1–61.6完成（2026-10-07；当前原成果窗口捕获观察未确认）

用户要求按 [复审补充计划](docs/plans/plan61_review_remediation_2026-10-02.md) 继续完善。开工 HEAD 为 `a72fd63`，工作树和暂存区干净；下方普通用户最近工作区恢复记录保持历史完成状态。本轮仅实施 R01–R05 和必要集成交付，不重复计划57–60。

| 阶段 | 状态 | 完成门槛 |
|---|---|---|
| 开工审计 | complete | clean a72fd63、单一工作树、保护清单/版本/新目录核对 |
| 61.1 后端路径保护 | complete | 4d3102d首补与6dfa2c8内部锁补充；191定向/38映射、真实junction与独立复审通过 |
| 61.2 运行身份同步 | complete | c83c567；33passed/build、修复失败错误清空、独立复审通过 |
| 61.3 clean 构建预检 | complete | f242c45；实际PS5.1/7各15passed、两版边界validator exit0、独立审查无阻塞 |
| 61.4 导入核对反馈 | complete | c6088d4；39passed/build、双读取/过期/旧pair迟到与重试回归、独立审查 |
| 61.5 阻塞说明 | complete | c1109a0；前端41/desktop41/build、共享门禁与reconcile保留、独立复审通过 |
| 61.6 集成交付 | complete | 六项集成exit0（Python576/1可选skip、前端41）；clean66的03新包及实际资源一致；隔离原生R02/R04/running1和0/0双入口禁用与恢复、最小窗口11图及业务父子自然0通过；浏览器7场景/21图、三种0/0 API通过；最终125保护差异0、19161/19164释放；原成果API及辅助浏览器资料库的7仓库/15运行/230月度记录已核对，当前原成果窗口的工具捕获与AX不一致，像素观察仍未确认；原§9隔离入口门槛已满足 |

子代理沿用已授权 `gpt-6-luna / max`：backend_workspace 独占后端与相应测试，frontend_workspace 顺序完成61.2/61.4/61.5，build_remediation 独占构建脚本和打包测试。主代理负责审查、文档、保护复核及限定提交；各 worker 不回滚他人修改、不自行提交。视觉验收在代码收口后复用空闲子代理。

以下两段保留截至2026-10-05的阶段状态，当前以首表和验收报告最后一节为准。

证据根为 `build/acceptance/plan61-remediation-20261002/`；最新候选 `dist/windows-plan61-20261003/` 与 staging `build/pyinstaller-plan61-20261003/` 已实际生成，旧02候选保留。产品未再修改，QA工具修正不触发重建。辅助source服务已经原stdin正常停止、真实exit0及19163独占绑定确认释放；其浏览器和三GET失败继续保留。新6a原生6498实例已完成R02/R04/running门禁，长暂停后真实白屏且根因未知，正常关闭父子均自然0；新的541e实例沿用已导入隔离根和新私有profile恢复可见，宽页已审阅，应用控制工具的一次恢复返回授权超时，剩余native动作待用户处理。最新只读浏览器第五轮实际exit0/0、7场景通过且21图完成视觉审阅；前四轮exit1原件保留，621外框轻微裁切按限制记录。旧8766不操作；真实配置、.env、原始数据、标注/实验及旧包不写入，本机截图与workspace均保持ignored。当前原生链自然退出和最终保护仍待收口，八份管理文档按已验证阶段同步。

2026-10-05补充（UTC 10月4日18:13）：坏任务JSON、恢复标记和工作区操作锁的三项API契约全部通过，17个固定回环GET，Node与外层实际exit0。各阻塞状态均0 queued/0 running、worker未启动且can_import=false；清理后逐次恢复true，源/副本各8及ledger保持。首次API失败与脚本离线修正记录均保留，详见[最新专项记录](docs/experiments/plan61_review_remediation_acceptance_2026-10-02.md)。原生双入口中性提示、最窄窗口、当前链自然退出及125项最终保护仍待；API通过不改变61.6实施中状态。

# 计划61：桌面启动后无数据修复（2026-10-02）

## 当前状态：修复与验收完成（2026-10-02）

用户在计划57–60交付后再次报告桌面看板无数据，随后确认直接双击EXE。开工HEAD为`026c102`，工作树与暂存区干净。普通用户此前未记住成果workspace而打开空默认根；已通过正常Explorer用户流程保存最近工作区并空参数重开，默认8766实际15运行/230月记录。沿用gpt-6-luna / max子代理：后端完成配置恢复与原生视觉，前端完成真实新实例浏览器四图/交互，独立reviewer只读复核；主代理管理、审查、保护证据与限定文档提交。

| 阶段 | 状态 | 完成门槛 |
|---|---|---|
| 原因定位 | complete | 用户直接双击无root参数；真实用户无最近配置、打开空默认根，sandbox的2运行来自另一LocalCache视图 |
| 最小修复 | complete | 正常Explorer用户最近配置及parent/file canonical独立复读通过；同EXE仅port参数启动已读出15运行 |
| 回归与交付 | complete | bare默认8766普通用户15运行；浏览器四图/五个月/13列和原生有数据截图均由子代理验收，用户窗口保留 |
| 审查与收尾 | complete | 源60/目标59/四EXE/快捷方式逐项不变，文档与独立审查通过；本记录随限定六Markdown/两截图提交收口 |

责任边界：子代理不回滚其他修改、不自行提交。首次调查只读用户程序；现按用户修复授权恢复必要的非秘密最近工作区，并仅在核对原实例身份和任务空闲后重开。生成材料写`build/acceptance/no-data-20261002/`等新ignored目录，旧包和原始成果保留。下面是已完成的历史计划。

2026-10-02交付时保留的实例：正式0.2.0 EXE、普通用户父30624/子42304、默认8766，停留在有数据看板。次日复审补充开工快照中它们已不存在，不能据历史PID操作进程。旧空窗由Sky正常关闭请求后消失，但exit code未知；18768和8767测试父子受控清理，端口均独占绑定释放。细节、修正后的诊断视图及截图见[Plan61修复记录](docs/experiments/desktop_empty_data_fix_2026-10-02.md)。该轮完成后停止开发。

# 桌面优化计划 57–60（2026-10-01）

## 当前状态：计划57–60实施、验收与交付完成（2026-10-02）

用户要求按 [桌面优化路线图](docs/plans/desktop_optimization_roadmap_2026-10-01.md) 完成本轮软件优化，并将实现和真实视觉验收交给子代理，主代理负责规划、审查、证据与提交。用户本次确认使用 gpt-6-luna / max。论文、大型重设计、联网采集、数据库/集群启停和报告通用导入不属于本轮范围。

开工 HEAD：`6add30b`；工作树和暂存区干净。计划编号 57–60 尚未被本仓库管理记录占用。保留下面 Plan56 及此前阶段历史。

| 阶段 | 状态 | 完成门槛 |
|---|---|---|
| 开工审计 | complete | 已核对Git、Plan56源码/入口、15运行/59文件、旧包哈希与已知会话状态；已明确文件归属和信任边界 |
| 57 工作区与成果导入 | complete | 真实原生与CLI均7仓库/15运行/59文件，副本哈希与来源一致；整批、取消、失败/回滚、冲突/源变化及真实HTTP确认覆盖通过 |
| 58 数据状态与选择体验 | complete | 15运行/230条月记录及覆盖与API一致；空态/报告缺失/读取失败重试、过期响应与窄屏真实操作通过；活动字段13项与月表13列口径保留 |
| 59 版本与统一入口 | complete | 0.2.0/92c0115 clean/buildID/EXE SHA可核对；原生重开/记忆/显式参数、COM回读及真实.lnk通过；默认端口冲突父子1、最后正常关闭父子0及独占端口释放 |
| 60 回归与交付 | complete | 最后隔离cwd526passed/1skipped/2warnings、前端26项、编译/CLI/脚本通过；正式同源EXE及40张源码/最终包页面和原生截图由子代理验收；源59/旧3不变，文档与限定提交收尾 |

### 责任范围

- 后端子代理：导入/工作区服务、控制与数据状态API、CLI及对应测试。
- 前端子代理：现有Vue页面、API客户端、前端测试，以及指定流程的浏览器视觉验收。
- 桌面子代理：目录选择桥接、启动/恢复、构建身份、打包脚本与桌面测试；最终原生视觉验收另安排有明确责任的子代理。
- 主代理：管理三份规划文件、协调契约、独立代码审查、复核测试与数据保护证据、文档与限定提交。子代理不得回滚并行修改或自行提交。

### 验收与保护

1. 只导入curated约定的四种聚合文件；源目录只读，不复制凭据、raw、标注、报告或旧runtime。
2. 新输出与验收资料放在独立、被Git忽略的目录；记录源59个聚合文件和三个旧EXE哈希并在结束时复核。
3. 不以构建、HTTP状态或AX信息代替真实截图和交互；最终EXE及窄屏均须由子代理验证。
4. 每项独立功能验证通过后限定文件提交；完整交付后停止本轮开发。

### 已确定的实现边界

- 原生桥接仅提供无路径参数的目录选择，实际Path留在Python进程内；Vue以opaque selection_id调用已有会话/Host/Origin保护的预览与确认导入接口。
- 导入固定写当前workspace的curated副本，CLI显式指定源与目标根并调用相同服务；不加载源凭据或额外配置。
- 工作区不可热换现有不可变请求根；选择并确认后，在runner/server/锁安全释放后重开，恢复非秘密偏好，显式参数优先。新进程不继承旧workspace dotenv新增值。
- 已有运行搜索、空态导航与请求序号防过期逻辑保留；新增状态说明与易读运行标签，不重复开发现有能力。

### 本轮错误与限制

- 主代理两次源码读取误用不存在的模块路径，随后通过 `rg --files` 定位现有`application/jobs.py`与storage模块；无修改影响。
- Node REPL普通`import('playwright')`存在默认导出错误；前端子代理已用运行时`createRequire`加载现有Playwright 1.62.1，改用系统Edge可执行文件，无需安装依赖。真实浏览器9场景/11张逐图验收通过，原生门槛待最终EXE。
- 最终空cwd回归初次收集缺少仓库根的scripts导入；仅将repo与src均加入测试子进程PYTHONPATH后通过519项，未改变pytest配置或业务代码。失败日志保留。

### 最终交付

入口：`dist/windows-plan60-20261002/ProjectHealthStudio-已有项目结果.lnk`，显式打开同目录15运行工作区；EXE为0.2.0，SHA-256 `bcf937153b68ae1984957f12f64af5385582931a1ddc96bea69f6ed2fedbc2fd`。完整门槛、输入保护和过程限制见[本轮交付报告](docs/experiments/desktop_optimization_delivery_2026-10-02.md)。本轮结束后停止开发。

原生监视早期只持有Process对象，部分退出码0不能独立采信；最终已改为固定OS句柄并交叉实测exit1/0，旧记录保留且降级。唯一新queued夹具已按精确路径删除，删除前后完整快照比较因验收脚本形状错误未验证；主代理独立确认任务JSON为0、聚合副本59个哈希不变。CIM最新枚举拒绝访问，正常关闭采用固定句柄和独占端口绑定作为依据。

# 计划 56：桌面数据接入与筛选栏修复

## 当前状态（2026-10-01，已完成）

用户在实际 EXE 中反馈看板无数据、运行结果下拉框与时间范围控件错位。本轮按真实使用问题继续修复；下方计划 46–55 保留为此前验收快照。

- [x] 只读核对现有数据根与 API：仓库 15/15、默认根 2/2 可列出；默认两组 2024 年指标及双模型健康度有效。原截图进程已退出，不能追溯其根/后端；另已确认 API 按 cwd 加载 `.env` 的隔离缺口，交子代理修复。
- [x] 修复运行筛选控件对齐及必要的空数据提示/操作入口：21 项前端测试、构建和只读复核通过；真实数据宽/窄截图、空目录宽/窄截图与两按钮实际导航通过。独立提交 `1b4e5cf`，控件顶部差 0px，390px 窄屏无页面横向溢出。
- [x] 准备新交付 workspace 下的 curated 副本和显式根快捷方式：15 个分析运行、59 个指标/健康度聚合文件，365,332 bytes，源/副本哈希一致。新 EXE 与 `.lnk` 已生成并独立核对；源目录保留，不复制凭据、标注、raw 或报告，不隐式采集，新包原生展示已通过。
- [x] 修复本地应用读 API 的配置作用域：显式数据根请求跳过 cwd `.env`，仍尊重显式 `API_DATA_BACKEND`，保留本地应用和普通 API 的可选 MySQL 行为。合成配置验证通过，30 项相邻测试及全量 477 passed、1 skipped；独立提交 `c44a700`。
- [x] 子代理完成针对性回归、前端构建、新 EXE 打包及实际数据/空数据的视觉与交互验收；新包 API 列出 15 个分析运行，原生切换 FastAPI 与 2024-01 至 2024-05 筛选显示 5 行，正常 Alt+F4 后自然 exit 0，watchdog 未介入。用户程序与旧包保持原状。
- [x] 功能修复按独立文件范围提交，使用说明与验收记录已更新；最终 6 份 Markdown 的文件链接、锚点与敏感特征检查通过，交付入口为新包同目录的“已有项目结果”快捷方式。文档按明确的 6 文件范围提交，并检查提交后的工作区。

本轮开工 HEAD 为 `d90ed02`，工作树干净。主代理只负责计划、协调、证据与提交；子代理继续使用已授权的 gpt-6-luna / max。不得启动真实 GitHub 采集、Docker 或数据库，不改环境/凭据，不删除或覆盖用户数据、旧包和并行修改。

# 第二阶段：本地应用工作台与统一 CLI

## 当前状态（2026-10-01）

- [x] 计划 46：第二阶段范围与验收契约。
- [x] 计划 47：共享应用编排服务。
- [x] 计划 48：统一 CLI。
- [x] 计划 49：本地任务状态与串行运行器。
- [x] 计划 50：默认关闭的本地控制 API。
- [x] 计划 51：Vue 工作台导航与新增分析向导。
- [x] 计划 52：任务中心、数据仓库与设置诊断（真实四态页面、重启恢复、无凭据保留队列及窄屏已验收）。
- [x] 计划 53：单端口应用启动器（中断输出已修复，真实 Ctrl+C 收尾与退出 130 复验通过）。
- [x] 计划 54：Windows 桌面程序（当前候选的完整 native 流程、browser 确认退出及真实 SDK 初始化超时提示通过；用户明确回复“点了”，与自然 ExitCode 1、watchdog 未介入及进程/端口释放证据闭环）。
- [x] 计划 55：第二阶段集成验收与交付收口（Python 474 passed、前端 21 passed、编译、12 条帮助、9 个脚本解析通过；21 个白名单文本未发现真实秘密，14 份 Markdown 的 209 个相对链接无缺失或断锚；文档按 11 个 Markdown 文件独立提交，完成后停止开发）。

### 2026-10-01：用户授权继续完成第二阶段

1. 计划 52：在新的隔离实例中补验 queued、running、interrupted、cancelled 的实际页面与操作；使用显式本地合成样例，保留截图、DOM、请求计数及清理证据。
2. 计划 54：补验 EXE `--browser` 回退与确认退出，以及独立进程中的 WebView2 初始化失败处理；不卸载系统 Runtime，不操作此前被要求停止的浏览器目标。
3. 计划 55：待前两项稳定后执行最终回归、命令与脚本校验、文档核对、敏感信息和 Git 检查；按独立计划提交，全部必要门槛通过后停止开发。

本轮继续使用用户已授权的 gpt-6-luna / max 子代理，视觉与交互由子代理执行。主代理负责规划、协调、证据核对与提交边界。开始时 HEAD 为 `196a391`，工作树干净；保留用户使用的默认 EXE、已有数据和并行修改，不执行真实 GitHub 采集或启动 Docker/数据库。历史验收仍按原日期保留，不代替本轮指定场景的证据。

### 2026-10-01：最新验收进展

- 本轮人工入口于 `08:12:40.7401034Z` 启动同 DB5 候选 PID 38316，用户提供完整 30 秒初始化超时原生提示截图；视觉子代理已核对。`08:13:20.3232557Z` 应用自然退出，ExitCode 1，watchdog 未介入，输出捕获完整。C 于 `08:18:46Z` 独立复核候选和 launcher 40540 已不存在、同候选路径进程数 0、8774 可独占绑定后立即释放。用户随后在本对话明确回复“点了”，确认点击“确定”；精确点击时刻和 onefile 子 PID 未记录。计划 54 最后门槛已满足，确认记录提交为 `11332b2`。首次人工入口因五个隔离目录缺失而在 EXE 启动前退出，助手已修复并预检通过，具体过程见 [Plan54 专项记录](docs/experiments/plan54_desktop_fallback_2026-10-01.md)。
- 计划 55 最终独立复核通过：21 个白名单文本的格式秘密特征均为 0，两个广义赋值候选均为合成测试夹具；14 份 Markdown 的 209 个相对链接及标题/显式 HTML 锚点无错误，另计两个未联网验证的外链。源码基线 `e988849` 保持不变，六个指定构建/验收路径均被忽略，工作树及暂存差异空白检查通过。本轮收口提交限定 11 个 Markdown 文件；计划 46–55 必要实施与验收已完成，停止开发。

### 2026-10-01：人工确认前的验收记录（历史）

- 最新 SDK 补验过程单独提交为 `63e8561`（仅两份桌面文档）。新旧包身份和源码冻结边界独立复核通过；本轮只收口状态记录，不关闭计划 54/55。
- 旧版关闭后的隔离复验仍未返回可操作的 Sky 候选窗口，未操作其他窗口；第四轮仅精确清理。用户同意人工协助后另起同 DB5 包：04:29:28Z 的两进程仍存活、8774 不监听且可独占绑定；期限内未收到截图或确认，04:39:22Z watchdog 清理父进程，04:42:57Z 精确清理残留子进程。独立证据复核确认最终进程数 0、8774 释放，ExitCode -1 不算自然确认退出。计划 54/55 保持待验，源码未改；最新过程见 [Plan54 专项记录](docs/experiments/plan54_desktop_fallback_2026-10-01.md)。
- 用户已正常关闭旧版；当前进程与 8766 端口核对通过，目标恢复 active。继续由 B 补 SDK 故障提示的真实确认退出、C 审核新证据、R 核对计划 46–55；未取得实际新结果前，计划 54/55 仍保持待验。
- 桌面当前实机证据单独提交 `d203d0a`，仅含 Windows 说明、[Plan54 专项报告](docs/experiments/plan54_desktop_fallback_2026-10-01.md)与六张 DB5 截图。native 和 browser 通过，SDK 故障提示/停服通过，提示确认自然退出未验；该提交不关闭计划 54。
- 启动恢复修复 `2508a5f`、真实四态页面证据 `b395e4e` 已提交，计划 52 必要门槛全部具备；见[专项记录](docs/experiments/plan52_task_states_2026-10-01.md)。
- 桌面初始化故障和收尾修复 `d3f0980` 已提交，31 项定向测试及独立源码复核通过。新候选 EXE 位于 `dist/windows-stage2-20261001/`；原包仍保留，完整 native 流程与 browser 确认退出已通过，SDK 故障确认退出仍待补验。
- 使用说明中的联网边界修正单独提交为 `e988849`：明确创建任务及重试失败任务都会联网，预检不会联网或写任务。修后前端 21 项测试和同源构建通过；新候选 SHA-256 为 `DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5`，后续桌面验收只以此包为当前证据。
- 最终源码 Python 回归为 474 passed、1 skipped、2 warnings（49.42 秒）；编译、12 条 CLI 帮助、前端 21 项测试、同源构建和 9 个 PowerShell AST 检查通过，见[回归记录](docs/experiments/stage2_regression_2026-10-01.md)。整体仍待桌面实机证据、文档一致性及 Git 收尾。

### 2026-09-30：历史验收快照

下文保留当时的实现、工具限制和验收状态；本轮新证据与顶部状态共同说明当前进展。

完整范围、每项验收和提交边界见 [`docs/stage2_local_studio.md`](docs/stage2_local_studio.md)。计划 54 的桌面实现、构建及最终 EXE 默认窗口主流程已通过，包含零请求预检、六个月离线任务、看板跳转和关闭收尾；`--browser` 页面/提示框确认退出及 WebView2 缺失的实际故障场景仍未验收。Computer Use 无法确认 Edge 当前 URL 并要求停止操作，子代理遵守该限制，目标进程和端口已清理，数据保留。计划 52 本轮仅在基础能力核验时成功创建/关闭空白 IAB 标签；进入补验会话后，两次完整 inventory 均未列出 IAB，随后标准创建入口返回 `Browser is not available: iab`，子代理在启动服务前停止。queued/running/interrupted/cancelled 四态仍无新增真实页面证据，没有新任务、采集或遗留资源。计划 53 的修复后 C3 实机 Ctrl+C 已完成：正常 lifespan、退出 130、固定提示、无 traceback、自有进程与 18866 监听释放，详见[专项记录](docs/experiments/plan53_ctrlc_2026-09-30.md)。计划 55 的自动检查、浏览器主链路和文档核对已有记录，仍随剩余页面及桌面验收门槛保持进行中。最新根目录 Python 测试为 466 passed、1 skipped、2 warnings（51.03 秒），编译通过，12 条帮助命令在临时 `PYTHONPATH=src` 下通过；当前开发环境没有安装项目包。逐项证据见[第二阶段验收记录](docs/experiments/stage2_acceptance_2026-09-30.md)。今后的全部视觉与交互校验均交给子代理，主代理负责规划、协调、证据核对与提交。

本轮独立提交：运行时 `010fb33`，离线验收工具 `fb620eb`，窄屏修复 `8b34b49`，桌面实现 `0669128`。桌面实现提交仅含 12 个本计划文件；EXE、验收生成数据和构建缓存由 Git 忽略。

本轮[逐项完成审计](docs/experiments/stage2_completion_audit_2026-09-30.md)另发现计划 52/53 的实际操作证据不完整，已分别交由子代理在独立本地实例补验；已有实现和自动测试保持有效，不能仅以状态映射单测或 Ctrl+Break 记录代替计划中的实际门槛。

验收补充与修复提交：逐项审计 `6285938`、任务状态页面阻断记录 `3efa1db`、CLI 中断安全输出修复 `a13f670`。生成样例、辅助脚本与日志保留在忽略目录，没有混入功能提交。

# 计划 45：前端内置分类使用说明

## 当前状态（已完成，2026-09-28）

- [x] 审核根 README、前端/API/采集/处理/分析/大数据模块说明、开发手册、架构和数据字典，区分普通页面使用与高级运维内容。
- [x] 在顶部加入“数据看板 / 使用说明”切换，不引入路由或 Markdown 渲染依赖，不改变现有 API 与数据加载契约。
- [x] 新增五类内置说明：快速开始、页面操作、指标与数据、进阶功能、常见问题；普通用户内容优先，MySQL、Spark/HDFS、Hive 仅说明定位并指向模块文档。
- [x] 分类标签支持鼠标和方向键/Home/End；桌面保持两栏，窄屏使用局部横向分类栏和命令块滚动。
- [x] `npm run build` 通过；真实浏览器验证五类切换、FAQ、返回看板、浅色/深色主题，以及 1440 × 1000 和 390 × 844 布局。console warning/error 为 0，页面无整体横向溢出。
- [x] 更新根 README、前端说明、进度、发现和交付验收记录。

# 计划 44：MySQL API reader 数据库权限隔离

## 当前状态（已完成，2026-09-28）

计划 44 已完成 MySQL reader 数据库授权与 API 等价性验收。凭据分离、账号授权、临时进程凭据支持分别由 `1191f31`、`a918e3f`、`a1ecffd` 提交；计划 32/41/43 的 MySQL 结果保留为旧共享账户查询历史快照。

## 阶段清单

- [x] writer `MYSQL_USER`/`MYSQL_PASSWORD` 用于 schema/import；API reader 使用 `MYSQL_API_USER`/`MYSQL_API_PASSWORD`，缺少 reader 凭据时 fail closed。
- [x] 新增 `scripts/provision_mysql_readonly.ps1`：限定已运行健康且 loopback-only 的本地 Compose MySQL，将 API 账号直接权限收敛为四张 API 表的 `SELECT`。
- [x] 将脚本安全边界写入文档：不 start/stop、不 init/import/migrate、不授予 `schema_migrations`/整库；既有 named volume 不会因 Compose env 自动授权；`log_raw`、mandatory roles、角色污染、远程 endpoint 等前置异常 fail closed。
- [x] 脚本专项测试 30 passed；MySQL 相关定向测试 46 passed、2 条既有弃用警告；当前全量 pytest 282 passed、2 条既有弃用警告（41.21 秒）。
- [x] 在授权的本地真实 MySQL 验收：最终 grants 为 USAGE 加四表 SELECT，CURRENT_ROLE=NONE；四表读成功，五项额外权限探针均拒绝。
- [x] 对照文件后端与 MySQL reader 的 10 个固定 API 请求完全相等；前后数据库表行数、数据哈希、结构哈希不变。详见[交付验收记录](docs/experiments/delivery_acceptance_2026-09-27.md)。
- [x] 服务已停止、卷保留、3307 无监听；临时凭据和文件已清除，验收后更新文档。

## 操作与安全边界

授权脚本会 `CREATE`/`ALTER` reader 账号、重设密码、撤销直接权限并重新 `GRANT`，重跑仍须明确授权和单管理员维护窗口。无盘 provisioning 会话通过安全来源提供六项 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`、`MYSQL_ROOT_PASSWORD`；脚本自身四项配置优先读进程环境，缺项才从根 `.env` 后备读取。每次重新启用 API 都需创建新的临时 reader 密码并重跑脚本；API child 只接收 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DATABASE`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`，不继承 writer/root。共享 `.env` 若仍含 writer/root 秘密，Python dotenv 可能重新载入，因此受控环境还需避免这些秘密落盘。不要显示或落盘临时凭据。服务停机用 Compose `stop` 保留 named volume，不用 `down -v` 或 `prune`。

# 计划 43：集成验收与最终交付

## 当前状态（2026-09-28）

计划 43 已完成。在验收时 HEAD `0fee0a5` 对当时工作树重新验收：pytest `246 passed`、2 条弃用警告（20.47 秒），compileall 通过，核心 CLI help 16/16 通过，`npm run build` 通过，4/4 Compose `config --quiet` 通过，敏感信息扫描通过，`git diff --check` 通过。另完成 CSS build 与真实 Chrome CDP 浏览器验收，Plan 35 最终成功 runId 为 `6bdce54e-66d4-49f8-9a35-0f0d17a5081c`。提交 `62f53922` 的 `246 passed` 仍保留为先前历史基线，不作为本轮唯一证据。

Plan 35 窄屏初始基线页面右侧越界 `40.796875px`；应用窄屏 CSS 修复后，最终验收中的 selector 与打开菜单水平越界均为 `0px`，页面整体溢出为 `0px`，两张宽表可在各自区域局部滚动。该修复随后独立提交为 `0fee0a5`。桌面截图 SHA-256 为 `EB23758244DF4EF95A85E1C65B0DE73426B50801DB4A20834476689F3B6B12A4`，窄屏截图 SHA-256 为 `84D8F9702D4AFEFED145E1A0C7FE812DB89A7168B04A3EE2A215F5AB4ED20694`；详细证据见[最终交付验收记录](docs/experiments/delivery_acceptance_2026-09-27.md)与[Hive 验证记录](docs/experiments/hive_validation.md)。

完成范围是计划 43 验收时的教学/本地软件交付。GH Archive 对当前指标不是必需且未接入；当时未执行真实 GitHub live 采集，也未配置数据库级 MySQL reader 授权（后续由计划 44 完成）；生产多机、HA 和公网部署未交付。这些是明确的范围或能力边界，不是本地验收失败。

# 计划 36：Hive v2 在线查询与 Vue 活动分析面板

## 当前最终状态（2026-09-28）

计划 36 的 Hive 在线只读查询链路和 Hive Vue 成功态页面均已完成验收。Java 查询网关已在容器内编译；真实 Hive → loopback 网关 → FastAPI 查询返回 HTTP 200，`fastapi/fastapi` 与 `django/django` 各 12 个月 × 13 项指标均与 curated 数据 0 mismatch。Vue 页面显示 24 行、18 个表头（含 13 项活动指标）、5 张汇总卡和 3 个图表；窄屏整体横向溢出为 0，宽表局部滚动。HTTP 状态、console/runtime/network 计数来自受控 CDP 运行记录，页面截图只作为可见选择条件与页面布局证据。截图见 [Hive 验证记录](docs/experiments/hive_validation.md) 与 [最终交付验收记录](docs/experiments/delivery_acceptance_2026-09-27.md)。

提交 `62f53922` 上的 `246 passed` 保留为既有历史验收记录；计划 43 曾在验收时 HEAD `0fee0a5` 对当时工作树重新运行完整离线检查，详情见上方计划 43 验收记录。浏览器结果单独记录，不计入 pytest。Hive 样例仍标记为 `provisional`，验收只适用于当时本地教学拓扑，不代表生产或多机部署。

## 阶段清单

- [x] 核对工作区、Hive v2 报告结构、现有 FastAPI 报告校验及 Vue Hive 面板。
- [x] 新增固定只读查询网关、Compose 覆盖与显式启动/停止脚本；不得拉取镜像、格式化或删除数据卷。
- [x] 新增 FastAPI v2 报告/分区校验、月份边界校验和安全网关代理。
- [x] 新增独立 Vue 月度活动面板，支持单仓库及一个可选对照仓库，不显示健康分。
- [x] 更新 API、前端、Hive、架构和项目管理文档。
- [x] 完成阶段性 Python 定向/全量测试、Compose/PowerShell/前端构建与敏感信息审查；该阶段完整离线测试记录见提交 `62f53922`，计划 43 验收时工作树复验结果见本文件顶部。
- [x] 在容器内编译 Java 网关，并通过真实 Hive 查询与 FastAPI 代理将两个授权仓库的月度指标和 curated 数据逐项对照为 0 mismatch。
- [x] 使用受控 Chrome CDP 完成 Hive Vue 成功态桌面与窄屏视觉/交互验收；保留桌面和窄屏截图及对应运行记录。
- [x] 按查询网关、API 代理、Vue 面板分层提交；真实报告与数据不提交。
- [x] 在文档中记录截图证据、像素可证明范围、CDP 运行记录范围和当前验收状态。

## 已锁定约束

- Hive 在线查询只读取 Hive v2 `monthly_metrics` 已验证成功分区；Hive v1 继续仅展示本地校验报告。
- Vue 经 FastAPI 请求，API 仅允许固定查询，不接受任意 SQL；HiveServer2 不发布宿主机端口。
- 查询网关只绑定 `127.0.0.1:18765`；Docker Hive 服务由用户显式启动/停止，API 不管理 Docker。
- 对照仓库至多一个；月范围为闭区间；不计算或展示健康度分数。
- 不触碰 raw、processed、curated、Hive v1/v2 数据及现有命名卷；不拉镜像、不格式化、不执行 `down -v`/prune。
- 计划 36 结果仅用于本地教学/演示，仍为 provisional，不代表 Hive 生产部署或健康度模型结论。

## 首轮受限环境历史快照（2026-09-27；后续已覆盖）

首轮离线验收记录阶段性全量 Python 测试 `212 passed, 2 warnings`、Hive/API 定向测试 `37 passed, 2 warnings`，并通过 `compileall`、PowerShell AST、Compose 合并配置和 Vite production build。该时点 Java/Javac 与浏览器自动化不可用，Docker Engine named pipe 被权限拒绝；只有本地 Hive 报告 API 冒烟，真实 Hive 在线查询和 Hive Vue 页面验收尚未完成。这些内容是首轮沙箱的历史快照，已经被上方所列 Java 编译、真实在线查询及页面验收覆盖，不代表当前计划状态。早期 Vue 查询门槛和停止脚本说明的修正，以及网关/API 分层提交记录也保留在该阶段历史中。

# 计划 34：支持自定义时间窗口的 Hive 实验数据装载

## 阶段清单

- [x] 核对工作区、计划 33 v1 Hive 合约和实验月份边界校验。
- [x] 扩展实验评估器：允许与日级 UTC 窗口相交的自然月桶，并记录部分月份。
- [x] 新增 Hive v2 动态报告校验、白名单暂存、源哈希验证和按 experiment_id 隔离的查询生成。
- [x] 新增 `project_health_v2` 七张外部表和 v2 示例查询，保留 v1 DDL/数据/分区。
- [x] 扩展 CLI 与 PowerShell 编排器：多报告输入、默认 2024/2025 报告、显式输入限制在实验报告目录。
- [x] 增加动态仓库、跨年窗口、部分月份、重复身份、失败输入和原子写入等离线测试。
- [x] 更新 Hive、实验、架构和开发文档及进度记录。
- [x] 执行 pytest、compileall、CLI、PowerShell、Compose、敏感信息和 diff 检查。
- [x] 重新检查 Docker Engine、数据目录和 D 盘空间；使用新 attempt 运行 v2 真实全链路，确认 13 项字段、记录数与源哈希。
- [x] 实跑成功并复核范围；提交唯一功能提交 `feat(bigdata): generalize Hive experiment loading`。

## 完成验收

- 离线 fixture 覆盖跨年窗口、首尾部分月份、动态仓库/多报告、月份不相交、summary/metrics 不一致、少于 6 个月和重复源运行。
- 全量测试 `185 passed, 2 warnings`；compileall、CLI help、PowerShell AST、Compose config、敏感信息扫描和 `git diff --check` 通过。
- Hive v2 实跑 attempt `20260926T164936628Z-d985cc68`：2 份实验、10 个运行、10 行 summary、120 行月度指标、13 字段 `mismatch_count=0`、80 个源文件哈希未变。报告位于 Git 忽略的 `data/reports/hive-v2/`。
- 运行后 Hive 服务已停止，计划 33 的三个 named volumes 均保留；未清理 v1 数据或格式化 HDFS。

## 已锁定约束

- 日期窗口按 UTC `[since 00:00, until+1 天 00:00)`；月度仍按自然月，不按日数外推，并记录部分首尾月份。
- 每个仓库至少 6 个月指标；报告只消费成功且所有条目合格的实验报告，不扫描其他本地目录。
- Hive v2 使用独立数据库 `project_health_v2`、HDFS 路径 `/project-health/hive-v2` 和 `attempt_id + experiment_id` 分区；v1 表、数据、卷与报告均保留。
- 只将标准化白名单字段写入 Hive，剔除嵌套 `raw`；所有源文件只读并执行 SHA-256 前后校验。
- Docker 复用当前隔离 Hive 拓扑但不格式化、删除或清理任何旧数据；预检要求 Engine 可用、数据盘确认在 D: 且至少 12 GB 可用。
- 不重新采集 GitHub，不读取 `.env` 或 Token；实跑失败时准确报告，不声称端到端完成。

# 计划 35：Hive 验证报告接入 Vue 看板

## 当前最终状态（2026-09-28）

计划 35 的本地 Hive v1/v2 验证报告面板已完成真实浏览器验收。受控 headless Chrome CDP 通过本地 FastAPI 和 Vite 读取既有聚合 JSON，验证默认选择最新成功 v2 报告、v1/v2 切换和快速切换、空列表、注入 503 后重试恢复，以及 390 × 844 窄屏布局。v1/v2 页面均核对为 5 个仓库、10 个运行、120 行月度指标、13 个一致性字段、0 差异和源文件校验一致；浏览器没有请求 Hive 月度查询接口或外部 URL。

最终成功 runId 为 `6bdce54e-66d4-49f8-9a35-0f0d17a5081c`。JavaScript console 错误和运行时异常均为 0；Chrome 对主动注入的 503 产生 1 条预期网络日志，除此之外没有非预期日志或请求失败。窄屏修复前右侧越界 `40.796875px`；应用窄屏 CSS 修复后，selector 和打开菜单水平越界均为 `0px`，页面整体横向溢出为 `0px`，两张宽表均在自身区域完成实际横向滚动。该修复随后独立提交为 `0fee0a5`。任务专用 API、Vite、Chrome 进程均已停止，端口和临时 profile/config 已清理。截图及哈希见 [Hive 验证记录](docs/experiments/hive_validation.md)。

## 目标

通过 FastAPI 只读接口和 Vue 新面板展示 Hive v1/v2 的本地验证报告，让用户查看 Hive SQL/指标一致性验证状态，不让浏览器直连 Hive 或读取本地数据目录。

## 阶段清单

- [x] 扩展报告查询层，为 `data/reports/hive/*.json` 与 `data/reports/hive-v2/*.json` 增加列表和详情读取；校验 schema、版本、身份、时间与计数，使用白名单公开投影。
- [x] 新增 `/api/v1/reports/hive` 和 `/api/v1/reports/hive/{version}/{report_id}`；支持 v1/v2、路径安全、损坏报告跳过/详情 500、缺失报告 404。
- [x] 新增 Hive 报告 API 测试，覆盖版本识别、稳定排序、v1/v2 投影、错误输入、路径穿越、损坏 JSON、脱敏和请求不写文件（API 定向测试 15 项通过）。
- [x] 新增 Vue Hive 验证面板和 API 请求封装，可选择历史报告并显示状态、实验窗口、仓库/运行/月度行数、13 字段校验、差异、表计数及 v2 部分月份摘要。
- [x] 前端对空报告、failed 报告、接口错误、快速切换响应乱序和 API 不可用提供明确状态；不使用 mock，不阻塞运行/实验/标注主看板。
- [x] 使用真实本地 v1/v2 报告完成受控 Chrome CDP 桌面与 390 × 844 窄屏验收，覆盖选择、快速切换、空列表、503 重试恢复和表格局部滚动。
- [x] 更新根 README、API/前端/架构/实验文档及计划进度和发现记录；说明 Hive 报告仍是本地 JSON 查询，不接入 HiveServer2/JDBC，MySQL 不承载 Hive 验证报告。
- [x] 执行全量 pytest（190 passed）、compileall、API/前端构建、敏感信息扫描及 `git diff --check`；用现有真实 v1/v2 Hive 报告执行 HTTP 冒烟验证。
- [x] 分别提交 API `795e22f feat(api): expose Hive validation reports` 与 Vue 看板；不提交 `data/` 生成报告、Docker 卷或源实验数据。

## 已锁定约束

- API 只读取 `REPORTS_ROOT/hive/` 和 `REPORTS_ROOT/hive-v2/` 已生成的聚合 JSON；不启动 Hive、不访问网络、不加载 Token。
- v1 使用 `schema_version=1`，v2 使用 `schema_version=2`；列表默认跳过损坏/结构无效文件，详情对损坏文件返回 HTTP 500。
- 只返回必要汇总字段、窗口、计数和按实验/仓库的聚合记录；不返回绝对路径、完整 HDFS URI、凭据、原始对象或源文件哈希清单。
- Hive 报告继续以文件为来源，即便 `API_DATA_BACKEND=mysql`；现有 curated、实验和标注 API 后端语义不变。
- Vue 仅经 `frontend/src/api.js` 请求 FastAPI；报告状态始终标注为本地验证/`provisional`，不得呈现为生产 Hive 服务或权威指标源。
- 新增 API 与前端可分别独立审查提交。2026-09-27 的 CUA 初始化失败是历史限制；2026-09-28 已由隔离的本地 Chrome CDP 补齐页面验收。QQ 测试消息仍未发送，且不属于本计划交付门槛。

## 完成验收

- API 定向测试 15 项通过；真实 v1/v2 报告 HTTP 列表与详情均返回成功，均为 10 runs、120 monthly rows、13 fields、0 mismatch。
- 全量 `python -m pytest -q tests`：190 passed，2 条既有 Starlette/httpx 弃用警告；compileall 与 `git diff --check` 通过。
- 前端 `npm run build` 成功；Vite 有既有 ECharts bundle 超过 500 kB 提示。后续真实浏览器验收已验证 v1/v2 报告、错误恢复和窄屏行为；页面验收运行本身没有修改业务代码或重新执行全量 pytest，计划 43 验收时的全量复验另见本文件顶部。
- 计划 34 已独立提交 `3d4ab11`；计划 35 API 和前端分别提交，未加入忽略的数据、Hive 报告或标注资料。

# 计划 33：Hive 双层活动数据仓库与本地 SQL 验证

## 阶段清单

- [x] 核对 2024/2025 两份成功实验报告及其 10 个 processed/curated 运行身份、窗口和月份范围。
- [x] 实现 Hive 输入校验、处理层字段投影（剔除 `raw`）、curated 暂存、分区 DDL、查询结果与源哈希校验 CLI。
- [x] 增加 Hive 4.2.1 + Hadoop 3.4.1 + PostgreSQL 17.11 独立 Compose、配置、七张外部表及只读样例查询。
- [x] 增加单机安全编排脚本：磁盘/Engine 预检、唯一 attempt、只读暂存挂载、失败清理和保留卷。
- [x] 离线验收：Hive 专项测试 13 项通过；最终全量测试、compileall、CLI help、PowerShell 语法和 Compose 配置均通过。
- [x] 使用权威本地输入执行实际暂存检查：10 个运行、120 行月度指标、80 个源文件哈希，且暂存 JSONL 排除 `raw`。
- [x] Docker 磁盘位置预检：用户提供的 Docker Desktop 截图确认活动数据位于 D 盘；当前 Linux Engine 29.6.1 可响应，D 盘剩余约 168.74 GiB。
- [x] Docker 实跑：Hive 4.2.1/Hadoop 3.4.1/PostgreSQL 17.11 单机拓扑成功；10 个运行、10 行 summary、120 行月度指标、13 个字段全部一致，所有 mismatch 为 0，80 个输入源文件哈希未变化。报告：`data/reports/hive/20260926T155524877Z-0d5c7915.json`。
- [x] 实际 Hive 验收通过并完成代码、文档和安全范围复核后，创建唯一提交 `feat(bigdata): add Hive activity warehouse`。

## 技术决策

- Hive 分支只导入 2024/2025 权威实验报告指定的 10 个运行，不扫描其他本地数据；JSON/JSONL 文件仍是权威源。
- processed 表只保留白名单字段，不包含嵌套 `raw`；curated 表保存完整 summary 单行 JSON 和 12 个月指标。
- 表按 `attempt_id`、`experiment_year` 分区，每次使用新 HDFS 路径；输出不覆盖已有 attempt。
- Hive 使用 Hadoop local MapReduce 查询，不加入 YARN/Tez；Hive、Hadoop、PostgreSQL 使用独立网络和 named volumes，不触碰既有 Spark/HDFS 或 MySQL 数据卷。单用户本地拓扑设置 `hive.server2.enable.doAs=false`，避免通配 Hadoop proxyuser 权限。
- Docker 首次运行前要求 Engine 可用、存储位置确认在 D 盘且至少 12 GB 空闲；运行后只 stop 容器并保留卷，不执行 `down -v`、prune 或格式化已有数据。
- 若真实 Docker/Hive 查询未完成或未通过，不得标记计划完成、不创建验收提交；本次实际查询和哈希验收已通过。

# 计划 32：可选 MySQL 查询后端与本地数据导入

## 目标

为现有 FastAPI 增加可选 MySQL 只读查询后端和显式导入工具。文件后端保持默认，JSON/JSONL 仍是权威源；导入不覆盖身份冲突、不删除数据库记录，也不由 API 或分析流水线自动触发。

## 阶段清单

### 阶段 1：存储和配置
- [x] 核对现有 API、文件验证器、报告公开投影和仓库状态。
- [x] 新增独立 `mysql:8.4.11` Compose，端口限定本机并使用持久 named volume。
- [x] 新增独立 `requirements-mysql.txt`，默认依赖不包含 MySQL Connector/Python。
- [x] 新增版本化 schema 初始化和四类数据表：运行摘要、月度指标、健康度、聚合报告。

### 阶段 2：显式导入与 API 后端切换
- [x] 扫描显式指定的 curated 和 reports 根目录，逐运行/报告处理。
- [x] 复用现有 schema 校验与报告脱敏投影；只导入 API 可见数据。
- [x] 实现幂等识别、内容冲突拒绝、逐对象事务和隔离统计。
- [x] 保持 `files` 默认行为；MySQL 模式覆盖现有只读查询，连接失败统一返回安全的 503。
- [x] 确认 `/health` 不依赖数据库。

- [x] 完成新增离线测试和全量回归测试（163 passed）。
- [x] 执行编译、CLI help、Compose 配置、敏感信息与 diff 检查。
- [x] Docker 实际验收前确认 Engine 可连接、WSL 数据发行版位于 D 盘，剩余约 174 GB；拉取固定 `mysql:8.4.11` 镜像。
- [x] 使用 MySQL Server 8.4.11 和 Connector/Python 9.7.0 初始化 schema 并导入 15 个 curated 运行、9 份有效聚合报告；再次导入均识别为未变更。
- [x] 比较 114 个文件/MySQL API 响应，覆盖 15 个运行、3 份实验报告和 6 份标注报告；源 curated/reports 的 254 个文件哈希前后不变。
- [x] 验证停库后 `/health` 为 200、数据查询返回安全 503；MySQL 容器已停止，named volume 保留。
- [x] 识别并修复 MySQL 缺失资源错误分支的未定义异常名，新增对应回归测试。
- [x] 更新 README、API/大数据说明、开发记录。

### 阶段 4：提交
- [x] 最终复核后仅提交计划 32 的代码、测试、配置和文档。
- [x] 创建 `feat(storage): add optional MySQL query backend`；本地单机集成验收通过，不表述为生产验证。

## 已锁定约束

- Hive 留到后续独立计划。
- 不导入 raw、processed、标注明细、标注者姓名或理由。
- 不修改现有 Python 指标、健康度算法、报告与真实文件。
- 不删除容器数据卷；禁止 `down -v`、`prune` 或清理已有服务数据。
- 可选 MySQL 连接器只在 MySQL 模式/CLI 调用时需要；数据库凭据只存在于本地 `.env`。
