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
