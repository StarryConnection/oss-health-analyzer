# OSS Health Analyzer · 开源项目活跃度与健康度分析系统

一个项目的提交量在增长，维护者处理 Issue 的速度也跟上了吗？本系统将 GitHub、Gitee 和 GitLab 的仓库活动按月汇总，在本地看板中展示活跃度、健康度评分和趋势，帮助使用者回到原始指标解释变化。

## 核心功能

- **采集与汇总**　按仓库和时间窗口采集提交、Issue 和合并请求，生成月度指标。
- **健康度评估**　展示五维评分，区分真实观测的零值与缺失数据补零，并标明趋势是否可比。
- **对比与导出**　在看板中比较仓库和月份，保存离线 HTML 报告。

后端使用 Python、FastAPI 和 Uvicorn，前端使用 Vue 3、ECharts 和 Vite。基础运行采用本地文件存储，MySQL、Spark 和 HDFS 为可选组件。

## 本地运行

安装 Python 3.10+ 和 Node.js（含 npm），在仓库根目录打开 PowerShell，执行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build -- --outDir ../build/frontend-current
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m project_health app --frontend-dist ./build/frontend-current --no-open
```

打开 [本地看板](http://127.0.0.1:8765/)。仓库不附带本地采集数据。首次分析可按[平台指南](docs/platform_repository_analysis.md)配置仓库与时间窗口。如需访问令牌，请参考 [.env.example](.env.example)，仅在本机填写。

## 效果截图

| 月度活跃度看板 | 健康度趋势对比 |
| --- | --- |
| 待补充看板截图 | 待补充趋势截图 |

<!-- 截图脱敏后放入 docs/screenshots/，用相对路径替换上表占位文字。 -->

## 项目文档

本项目对应毕业设计《开源软件项目活跃度分析与健康度趋势评估系统设计与实现》。详见[开发手册](docs/DEVELOPMENT.md)、[评分与趋势复算](docs/experiments/defense_scoring_2026-12-13.md)和 [Windows 桌面版说明](docs/windows_desktop.md)。

整个毕设目录的文件分类、历史归档与后续存放规则见 [目录职责说明](docs/workspace_layout.md)。

接手整个软件项目请先读[完整项目交接文档（2026-10-15）](docs/PROJECT_HANDOFF_2026-10-15.md)，其中汇总架构、启动方式、数据/配置、版本与证据、未完成项和可复制接手说明。

## 当前状态

2026-12-13 **毕业设计交付版 0.10.2**。新五维评分先在原始尺度按 IQR 截断，再对计数指标取对数。补零子指标计 0 分，实际观测为 0 的指标按方向评分。历史快照保留旧规则。使用随包的 15 仓成果可[离线复算论文第 5 章](docs/experiments/defense_scoring_2026-12-13.md)。后端全量 2,297 项通过、14 项环境跳过，前端 577 项通过。

## 既往版本记录

2026-11-26 **分段提交已接入源码分析和后台任务**。`analyze --segmented-commits-plan FILE` 可直接分析、预检或排队。中断后从冻结计划重试，用保存的 266 页 Home Assistant 响应验证 25,371 条提交、15 个月指标及入库包。真实补采等待本机环境恢复 GitHub 域名解析。[计划与命令](docs/plans/github_segmented_analysis_jobs_2026-11-26.md) · [复验记录](docs/experiments/github_segmented_analysis_jobs_2026-11-26.md)

2026-11-26 **源码采集命令已支持 GitHub 固定 SHA 分段提交**。`--segmented-commits-plan` 用独立提交参考核对分页与提交者时间，验证后发布 v2 部分覆盖运行。Home Assistant 保存响应的 266 页、25,371 条提交及 15 个月的指标和分区已通过复验。后台任务接线与真实联网验收待完成。[命令与计划格式](docs/plans/github_large_repository_backend_2026-11-26.md#源码采集命令) · [复验记录](docs/experiments/github_large_repository_backend_2026-11-26.md)

2026-11-24 **当时的 Windows 候选为 `3ba0915`**。版本 `0.10.1`。普通公开 GitHub 的 Issue 与 PR 采集检查创建时间排序及整页窗口边界。后台回归与构建内容已核对，当前包的原生操作待验。[ProjectHealthStudio.exe](dist/windows-proposal-20261124-3ba0915/ProjectHealthStudio.exe) · [构建及核验记录](docs/experiments/proposal_desktop_candidate_2026-11-20.md#3ba0915-分页窗口候选)

2026-11-22，`2b9a401` 在 Windows 用两个公开仓库的成果完成 ZIP 恢复、趋势快照迁移、HTML 保存和重启后按原编号打开。离线报告保存前会重新核对来源。[该候选的构建核对](docs/experiments/proposal_desktop_candidate_2026-11-20.md#2b9a401-候选) · [真实资料迁移](docs/experiments/proposal_trend_transfer_2026-11-20.md#2026-11-22-公开仓库资料原生迁移)

`d30026d` 在原生任务中心用真实中断任务副本接续 Release 第 2 页，并打开 22 个月的部分覆盖看板。[该候选的原生联网复验](docs/experiments/proposal_desktop_candidate_2026-11-20.md#d30026d-候选)

2026-11-21 **Windows 候选包已更新**。`0101452` 包含历史基期趋势和 GitHub 数字仓库 ID 的分页兼容修复。隔离复验覆盖双工作区的原生备份、迁移、重开，以及缺少基期资料时拒绝导入。[新版 ProjectHealthStudio.exe](dist/windows-proposal-20261121-0101452/ProjectHealthStudio.exe) · [构建与复验记录](docs/experiments/proposal_desktop_candidate_2026-11-20.md)

2026-11-13 **修订版候选桌面包已构建，原生界面尚未验收**：[候选 EXE](dist/windows-proposal-candidate-20261113-2f60e0d/ProjectHealthStudio.exe) 来自干净源码 `2f60e0d`，包含五维探索评分、固定基期趋势、离线报告和日均提交次数。包的产品版本仍为 `0.10.1`，按构建身份而非版本号区分；SHA-256 为 `c9824f41fa732c268e6eda961981805a67ef202d71df9e27d49ce98edb11e888`。本次构建成功但原生窗口和保存尚未验收，详见[候选构建记录](docs/experiments/proposal_desktop_candidate_2026-11-13.md)。

2026-11-20 **修订版开题对齐进行中**。源码工作台支持新任务三层月度文件、可选 MySQL 存储及显式匿名 GitHub 页续传。[本地三层文件](docs/experiments/proposal_auto_monthly_projection_2026-11-19.md) · [MySQL 三层存储](docs/mysql_monthly_storage.md)

比较页面提供单月五维探索评分及固定历史基期趋势。可从资料库选取运行与月份生成基期，预览参数和补零记录后计算单项目或多项目趋势。各维内等权，默认允许补零计分并标记，可切换。[发布指标](docs/experiments/proposal_release_timing_2026-11-20.md) · [固定历史基期趋势](docs/proposal_curated_trend.md) · [成果评分](docs/proposal_curated_scoring.md) · [权重敏感性](docs/proposal_sensitivity.md)

源码运行的五维探索批次现可显式保存并按月查询。保存时会重新核对来源，重开时展示保存结果与当前核对状态。本地工作区已用五个公开仓库复验。[使用说明](docs/proposal_curated_scoring.md#按月保存与读回) · [实测](docs/experiments/proposal_batch_ui_2026-11-06.md#按月留存复验)

常规公开 GitHub 仓库任务可选采集 Issue 历史。完成核对的成果支持仓库月关闭量、UTC 月末积压，以及按创建月计算的 30 天关闭率和平均首次响应时间。[月关闭量和积压](docs/experiments/proposal_issue_maintenance_2026-11-20.md) · [首次响应与关闭率](docs/experiments/proposal_issue_cohorts_2026-11-20.md)

公开 GitHub 仓库的提交、Issue、PR、贡献者和 Release 已分别通过逐页重启恢复和三层写入复验。该成果显示部分覆盖，相关月度计数保持未知。真实混合规模、五维模型研究和原生在线恢复继续验收。[续传复验](docs/experiments/github_page_resume_tasks_2026-11-17.md#2026-11-21-五类资源连续恢复复验) · [剩余工作](docs/plans/proposal_remaining_alignment_2026-11-06.md)

MySQL 8.4.11 完成 20 仓、24 月、194,000 条混合合成记录的三层导入。逐字节核对 480 个仓库月的 4,360 份文件，并复验同仓追加一个新运行。[数据库规模复验](docs/experiments/proposal_mysql_monthly_storage_2026-11-19.md#2026-11-21-全月份读回)

五个公开仓库共 55 个历史仓库月用于复算固定基期，产生 50 个后续项目月综合分，其中 10 个带补零标记。逐月按当月五仓比较时，10 个月中有 2 个月全部可评分，其他月份存在指标参考上下界相同。研究继续核验样本代表性与评分有效性。[真实样本及敏感性对照](docs/experiments/proposal_real_cohort_pilot_2026-11-21.md#五仓扩展复验)

2026-10-24 **0.10.1数值修复包限定交付完成（D0–D4）**：[新EXE](dist/windows-numeric-0101-20261024-od101/ProjectHealthStudio.exe)来自clean `69da7a2`，SHA `4d384947…`，已纳入`4e18ce6`。Python1570通过/6权限skip/2既有warnings、前端515通过；D4独立证据复核OK with notes、无发现，独立浏览器及普通candidate补验、最终包原生保存/双取消/占用保护、A/B切换和空argv恢复已核验，5轮父/GUI均0/0、7端口释放，184项保护不变（另24项raw/processed按禁读排除）。401位PR包内API正常但前端失败关闭，明确不支持任意大整数GUI；未证明真实模型更准。范围、原失败与当前复核状态见[本轮报告](docs/experiments/optimization_delivery_2026-10-24.md)。

以下为各轮历史状态；0.10.0旧包继续保留，不以历史“尚未重打EXE”覆盖当前进度。

2026-10-24 **模型数值边界修复完成（源码4e18ce6，尚未重打EXE）**：修复零可用权重除零、subnormal权重下溢、巨大计数/cap及候选PR证据重建溢出、无效参数错误类型。公式/权重/阈值不变，六份旧文档90月模型记录除生成时间外全部字段保持；定向98、全量1570通过/6既有权限skip，独立复查OK with notes，208保护相同。只改善实现稳健性，不宣称真实准确率提升；[报告与限制](docs/experiments/model_numerical_hardening_2026-10-24.md)。

2026-10-24 **AI-only弱参考附录完成，不要求再找真人，但不宣称真实健康准确率**：三份隔离Luna/max各评24月，72原票中65合法、7历史引用错无效；20月形成AI多数、4月unknown，risk类缺失故macro-F1为null。原票未重抽/改写。新增离线报告器原票/实际会话绑定已独立复查放行，Python1523通过/6既有权限skip；8输出副本复算与148保护通过。仅新增研究附录，不改默认模型、旧参考或0.10.0包，不推candidate-v2。见[实际结果及复验命令](docs/experiments/ai_reference_2026-10-24.md)。

2026-10-21 **0.10.0证据说明与未验证活动诊断交付完成，未证明模型效果改善**：[新EXE](dist/windows-model-quality-0100-20261021-39df5c7/ProjectHealthStudio.exe)来自clean `39df5c7`，SHA `2e3be343…`。固定activity-alert-v1与月分分离，展示证据/权重、冻结基期及CSV/HTML；默认旧模型不变，不推出candidate-v2。实际仅两个开发仓、24评价月、真人参考0，按协议停止选参/正式揭盲。Python1426通过/6权限skip、前端515通过；独立静态复查放行、独立有界视觉12项、最终包原生保存/取消/重开与保护/资源释放完成。完整包身份、过程失败与未验项见[本轮报告](docs/experiments/model_quality_2026-10-19.md)及[诊断契约](docs/activity_alerts_contract.md)。

以下为各轮历史状态，不以旧统计替代本轮工程或研究结论。

2026-10-19 **0.9.2新桌面包及本轮动态补验完成**：[新EXE](dist/windows-candidate-p2-20261019-ca4d669-01/ProjectHealthStudio.exe)来自clean `ca4d669`，SHA `44dfbf45…`，包含四项P2修复。独立Edge/Chrome各16组通过（恢复中取消、受控TTL到期、候选比较/失败presence/冻结CSV与HTML及离线），新包实际原生保存/取消、目录切换与完全空argv启动记忆通过；三轮父/GUI均0/0。最终默认全量Python1284通过/5环境skip、前端495通过/0skip，113保护项不变。只代表本轮指定范围与两个Chromium产品，不推导跨引擎或模型真实有效性；原包与真实偏好不变。见[交付身份、命令及限制](docs/experiments/candidate_p2_delivery_2026-10-19.md)。

2026-10-19 **四项P2已修复，非整体产品/模型有效性全部通过**：比较表与导出保留候选真实权重/贡献；失败项按每运行flag区分未生成/未读取，并校验成功项flag一致性；旧报告真实/合成统计纠错；归档空闲取消预览恢复可用。业务源码`a1856ff`，最终默认全量Python **1284通过/5环境skip**、前端 **495通过/0skip**，独立完整差异复查OK，P2-4独立浏览器7/7通过（宽窄、真实点击、票据、任务门禁/刷新）。未打新EXE，旧0.9.1包不含这些P2修复；候选仍未校准。见[本轮验收与未验项](docs/experiments/candidate_p2_acceptance_2026-10-19.md)。以下为各轮历史状态。

2026-10-19 **三项P1专项通过，非整体产品通过**：候选数值/签名兼容/合法实际参数贯穿已修，完整独立代码审查及修复复查放行；clean `fc1e13a` 的 **0.9.1** 新包位于 `dist/windows-candidate-p1-20261019-fc1e13a-01/ProjectHealthStudio.exe`，SHA `01e13f2a…`。最终默认全量 **Python1284通过/5环境skip、前端477通过/0skip**；主代理浏览器17项、真实原生8份保存、11运行/55文件归档恢复与离线重开完成。浏览器worker额度失败，动态补验明确非独立；四项P2未修，候选仍未完成真实/平台校准。见[专项验收与包身份](docs/experiments/candidate_p1_acceptance_2026-10-19.md)、[下一会话四P2交接](docs/plans/candidate_p2_handoff_2026-10-19.md)。以下10月18日为当时历史，该轮后续重新验收BLOCK，不因本次P1通过改称整体全通过。

2026-10-18候选模型交付：`candidate-v1` 作为**可选附加模型**接入（默认看板仍是 `baseline-v1` + `calibrated-v1`，候选区默认隐藏，始终标注“候选／未完成真实校准”）。默认全量入口 exit0：Python **1278 passed／5 环境skip**、前端 **262 passed**，compile/CLI/生产构建/桌面边界通过；浏览器验收 **12/12**。产品版本 **0.9.0**，新包 `dist/windows-model-candidate-20261018-15dcb37-01/ProjectHealthStudio.exe` 来自 clean `15dcb37`（EXE SHA `530ebdd4…`），72 保护项与 35 workspace 文件 SHA 三次核对未变。**限制**：28 个真实月份只有 3 个满足证据门槛，候选不能用于排名或宣称准确率；原生保存对话框与包内归档恢复预览**未验**；M5 独立只读审查因两次子代理额度耗尽未执行，改为主代理自查。详见[候选交付与验收](docs/experiments/model_candidate_acceptance_2026-10-18.md)。

2026-10-17三项来源／覆盖P2已修复：准确区分身份与采集限制、接纳合法unavailable、保留Release完整复合时间字段；Python **1195 passed／5环境skip**、前端 **238 passed**，四仓离线API60／生产JS41检查及定向浏览器、原生保存、离线HTML重开、EXE关闭重开均完成。新包：`dist/windows-source-coverage-p2-20261017-r1/ProjectHealthStudio.exe`，来自clean `38287a6`；1284保护文件0变化。详见[本轮交付与构建身份](docs/experiments/source_coverage_p2_acceptance_2026-10-17.md)。来源已知不等于允许排名，原partial／null／历史分数及Commit门禁保留。

本轮不重新联网采集，真实联网结论仍仅限已测Gitee hutool/sa-token、GitLab runner/cli四个公开仓库；私有／自建等场景为**未具备条件，未验证**，不外推、不作为必须补采的阻塞。以下“两项／三项P2未修”属于修复前历史，当前以本轮报告为准，不宣称整个项目或模型有效性全部验收。

修复前历史轮次（2026-10-17视觉/浏览器/原生续验）：浏览器12项、原生10项明确检查通过，含桌面与390×844、新旧/未知/内部冲突Commit时间门禁、快速切换、503重试，以及同源0.8.0新EXE的CSV取消/CSV和HTML保存、正常关闭与重开恢复。两轮正常EXE父子均exit0，源码浏览器服务受控Ctrl+C实际exit1；本轮业务实例已关闭，18765/19876最终独占绑定释放通过。新包位于`dist/windows-timebasis-ui-20261017-r2/`，旧包和成果保留，1282保护文件0变化。发现两项P2：身份不足被逐月文案误称采集不足、比较页来源校验不接纳合法actor unavailable；均未修，完整产品验收未判通过。来源未知与Commit时间未知已分开记录，不能把前者的审查快照导出误报为后者门禁绕过。详见[视觉、浏览器与原生续验报告](docs/experiments/commit_time_window_ui_native_acceptance_2026-10-17.md)。

以下保留各轮当时状态；其中“未视觉/原生/新EXE”等已由上述续验范围更新，不代表历史记录中的其他条件已补齐。

2026-10-17新v2提交时间与窗口续验：已获准仅新Gitee/GitLab采集使用提交时间，显式标注口径、保留旧成果并阻止混合/未知口径比较与导出。`327a329`、`5c0e42b`、`8276f1f`、`f6e3f85`已完成；四公开仓库20资源collection complete，Commit各1–3页，但应用仍因身份/覆盖质量为partial_failure。完整Python **1187 passed / 5环境skip**、前端 **235 passed**，实际产物后端160/前端35/新旧构建ASGI15检查通过。独立新前端来自clean f6e3f85，原frontend/dist保留且新版启动器拒绝不支持口径门禁的旧构建，使用下方`--frontend-dist`显式选择新目录。1282保护文件不变，未视觉/原生/新EXE；详见[提交时间、窗口与实际验收](docs/experiments/commit_time_window_acceptance_2026-10-17.md)。

以下保留各轮当时状态；“第1项待决/未实施”等旧结论已由上段新授权与验证替代。

2026-10-17贡献者快照修复：`3893545`对Gitee原生快照单次读取、身份质量三档及匿名行计数隔离；真实Hutool446条与Sa-Token81条经下游28检查通过，最新Python **1150 passed / 5环境skip**、定向187，1282保护项不变。截图第2项已完成；第1项窗口过滤/Commit时间口径仍待确认，未实施。未做前端/视觉/原生或新包，旧EXE不含修复。详见[快照修复与待决条件](docs/experiments/contributor_snapshot_acceptance_2026-10-17.md)。

2026-10-16四仓真实联网：用户指定的GitLab runner/cli、Gitee hutool/sa-token均取得真实成果并完成双模型，但受历史分页与快照限制均为**部分采集，完整验收未通过**。`2b88487`修复Gitee Issue下一页排序400并真实复验；当前Python **1118 passed / 5环境skip**、raw/API独立181检查通过、1282保护项不变。本轮未做前端/视觉/原生或打包，旧EXE不含修复。详见[四仓联网测试、产物与限制](docs/experiments/public_repository_online_acceptance_2026-10-16.md)。以下保留同日早期基础网络检查及更早历史。

2026-10-16联网测试启动：三平台官方DNS/TLS及无凭据HTTP已实测可达，采集安全逻辑定向 **57 passed**，1282保护项不变。尚未提供具体仓库/私有及自建条件，六类真实采集仍待验收，基础网络可达不代表在线端到端通过。详见[联网检查与续验条件](docs/experiments/platform_online_connectivity_2026-10-16.md)。

2026-10-16非视觉续接：`c9a0dd3`修复历史评分贡献的舍入精度误判，`06333fa`完善本地复验npm配置隔离；最新源码完整 **1111 passed / 5 skipped**、前端 **220 passed**，1282保护项不变。按用户要求本轮不做视觉/原生、不重新打包，现有EXE仍不含这两项更新。详见[非视觉完善记录](docs/experiments/nonvisual_improvements_2026-10-16.md)；以下为上一轮历史证据。

2026-10-16续接：已修复source-v1完整三月提交事实漏报（`920fb66`）；最新源码完整回归 **1110 passed / 5 skipped**、前端 **218 passed**。R3 A最终源浏览器主入口通过，R4当前源148项断言/三月键盘证据与宽窄离线HTML已补；[含修复的新0.8.0候选](dist/windows-round4-20261016-01a14236-01/ProjectHealthStudio.exe)来自clean `1a3aaa8`，正式包前端148断言复验通过；1280项保护基线不变。原生/联网与四轮整体仍未完成。详见[本轮验收与下一步](docs/experiments/offline_continuation_acceptance_2026-10-16.md)。以下保留10月15日及更早基线。

第3轮资源复用、有界备份恢复及第4轮事实摘要、可选贡献结构已接入，当前产品为 **0.8.0 候选**。2026-10-15已修复归档版本与v1/v2扩展兼容，clean c426992完整回归 **1107 passed / 5条件skip**、前端 **217 passed**，编译/CLI/生产构建及桌面边界通过；A/C/R4三个独立新包已构建并核身份。浏览器完整记录和逐包原生验收仍待收口，尚未宣称本轮交付通过；第2轮0.7.0旧包继续保留。使用见[比较指南](docs/comparison_reading.md)、[归档操作](docs/curated_archive_workflow.md)、[事实摘要](docs/dashboard_fact_summary.md)与[贡献扩展契约](docs/contributor_extensions_contract.md)，当前证据及剩余动作见[完整项目交接](docs/PROJECT_HANDOFF_2026-10-15.md)、[独立进度交接](docs/plans/development_progress_handoff_2026-10-15.md)和[37项实施状态](docs/plans/development_execution_status_2026-10-12.md)；真实联网按用户选择待验收。

四轮推进的第1轮离线功能已交付，当轮源码 **0.6.0**；[首轮新包](dist/windows-round1-20261012-01a129b9-03/ProjectHealthStudio.exe)来自clean `d87e624`。完整服务器等待、工作区查看恢复和冻结诊断预览/保存已实现，实际浏览器及同源EXE保存、取消、失败保留、跨工作区重开/重置和离线HTML通过。详见[首轮验收](docs/experiments/development_round1_acceptance_2026-10-12.md)、[交接](docs/plans/development_round1_handoff_2026-10-12.md)和[37项实施状态](docs/plans/development_execution_status_2026-10-12.md)。第三至四轮继续实施；以下0.5.0及更早记录为各轮当时的历史交付。

Gitee / GitLab 计划71–80的功能、自动回归、合成完整管线、浏览器与独立新 EXE 原生验收已完成。当前源码版本 **0.5.0**；[Gitee最终0.4.0包](dist/windows-gitee-20261011-01a129b9-02/ProjectHealthStudio.exe)来自clean `1c60525`，[GitLab独立0.5.0包](dist/windows-gitlab-20261011-01a129b9-01/ProjectHealthStudio.exe)来自clean `d2396f3`，两平台分别保留包与证据。691项 Python通过（1条件跳过、2既有警告）、前端77/77及构建通过；六个合成场景贯通采集到双模型/API和12份导出，独立2339断言无差异，16项浏览器交互通过。两包实际完成原生CSV/HTML保存、取消、占用失败保留及无PAT离线重开；1244项真实配置/数据/旧包保护核对无变化，本轮实例正常退出、专用端口释放。

使用方式见[新平台指南](docs/platform_repository_analysis.md)，构建身份、分层结论及限制见[Gitee验收](docs/experiments/gitee_repository_analysis_acceptance_2026-10-11.md)与[GitLab验收](docs/experiments/gitlab_repository_analysis_acceptance_2026-10-11.md)，接续见[Gitee交接](docs/plans/gitee_repository_analysis_handoff_2026-10-11.md)与[GitLab交接](docs/plans/gitlab_repository_analysis_handoff_2026-10-11.md)。真实公开、私有及自建实例联网尚无获准样本，保持待验收；新平台模型为迁移应用，尚未针对本平台校准。65–69仍待实施。以下保留此前交付历史。

软件增强首轮 **62–64 / 70 已完成**：看板与资料库显示来源覆盖和统计限制，双模型提供逐月评分输入、有效权重及贡献说明，当前筛选范围可导出 CSV 和离线可打印 HTML。版本为 **0.3.0**，最新包位于 `dist/windows-enhancement-20261008-01a118ea-02`，来自 clean `4241af9`。Python 集成回归 **620 passed、1 skipped、2 warnings**，前端 **62 项通过**；浏览器19场景通过，默认渲染新EXE实测覆盖状态、评分键盘操作、最小窗口、单月/多月原生保存、取消、文件占用失败及同配置重开。离线HTML的11页A4打印经逐页审阅，两个默认实例父子自然退出0，专用端口已释放。具体证据与限制见[本轮验收记录](docs/experiments/software_enhancement_acceptance_2026-10-11.md)，使用方法见[增强指南](docs/software_enhancements.md)，接续状态见[交接说明](docs/plans/software_enhancement_handoff_2026-10-11.md)。计划65–69保留待实施。

新包中的 [已有项目结果入口](dist/windows-enhancement-20261008-01a118ea-02/ProjectHealthStudio-已有项目结果.lnk) 显式指向保留的Plan60成果工作区，已回读核对快捷方式元数据；本轮原生操作使用独立合成工作区。1201项可读保护文件及真实工作区偏好核对无差异，ACL受限范围单独登记。本轮没有执行GitHub采集或启动可选数据库、Hive、Spark集群。

以下为既往交付记录，保留各轮当时的测试数量、构建身份与限制。

Plan61 的五项修复已实现并分别提交：工作区内部链接保护、运行与详情同步、clean 构建预检、导入结果核对和阻塞提示。全量 Python **576 passed、1 skipped、2 warnings**，前端 **41 项通过**。最新 `0.2.1` 包位于 `dist/windows-plan61-20261003`，来自干净提交 `66bf1bc`。隔离原生验收已覆盖运行/月选择、失效和空态恢复、唯一导入后的失败核对、活动任务门禁及零任务时两个入口的中性指引、禁用和恢复；最小窗口含数据页面经视觉子代理审阅，业务 EXE 父子均自然退出0。只读浏览器7场景通过，21图逐张审阅，三种0/0阻塞的API检查通过。最终125项保护差异0，验收端口已释放。原成果实际仍有7仓库、15运行、230条月度记录；新正常用户实例可读取，同服务辅助浏览器的首页、资料库及7/15/230汇总已实测通过；原生工具在激活和最大化后仍返回白色截图，AX按钮坐标也异常，实际屏幕状态待确认。原计划61.1–61.6的隔离普通用户入口与交付门槛已完成，该观察单独列为未确认现象。月份弹层轻微外框截边、历史失败与工具限制均保留在[Plan61 验收记录](docs/experiments/plan61_review_remediation_acceptance_2026-10-02.md)。

计划 57–60 的 `0.2.0` 正式包、526项Python/26项前端测试，以及最终EXE导入、工作区恢复、快捷方式、端口冲突和正常关闭实测，保留在[桌面优化交付记录](docs/experiments/desktop_optimization_delivery_2026-10-02.md)。该包位于 `dist/windows-plan60-20261002`；以下 Plan56/55 段落同样为历史记录。

截至 2026-10-01，第二阶段计划 46–55 的实施与验收门槛均已完成。Plan52 的 queued、running、interrupted、cancelled 页面证据见[Plan52 专项报告](docs/experiments/plan52_task_states_2026-10-01.md)，success、partial_failure、failed 和 retry 的页面记录见[阶段验收记录](docs/experiments/stage2_acceptance_2026-09-30.md)。Plan53 的真实 Ctrl+C 收尾（C3）也已通过。

Plan56 历史桌面包位于 `dist/windows-plan56-20261001/ProjectHealthStudio.exe`；同目录的 `ProjectHealthStudio-已有项目结果.lnk` 显式打开隔离 workspace 中的 15 个已有分析运行。Plan56 修复了筛选控件错位与显式数据根请求额外读取启动目录 `.env` 的问题，并增加空数据时进入新增分析或使用说明的入口。真实宽/窄页面、空状态导航，以及该轮 EXE 中的仓库切换、月份筛选和正常关闭均已实测；范围与证据见[Plan56 修复记录](docs/experiments/plan56_desktop_data_ui_2026-10-01.md)。此前 stage2 包的 native、browser 和 SDK 故障提示验收保留在[Plan54 专项报告](docs/experiments/plan54_desktop_fallback_2026-10-01.md)及[阶段验收记录](docs/experiments/stage2_acceptance_2026-09-30.md#plan54-sdk-confirmed-exit)。

Plan56 的 Python 全量回归为 477 passed、1 skipped、2 warnings（55.37 秒），前端 21 项测试与生产构建通过。显式数据根请求跳过额外的 cwd dotenv 加载，仍支持显式配置的可选 MySQL 后端；本轮没有连接数据库或执行 GitHub 采集。源与 workspace 中 59 个 curated 聚合文件逐项 SHA-256 一致。

此前 Plan55 的最终 Python 回归为 474 passed、1 skipped、2 warnings（49.42 秒）；compileall、12 条 CLI help、UsageGuide 修正后的前端 21 项测试、同源生产构建及 PowerShell AST 检查通过。该轮敏感特征扫描确认 0 个真实秘密，2 个候选均为合成测试夹具。源码回归对应当时冻结的 `d3f0980`/`e988849` 源码基线；Plan55 最终提交记录包含当时文档集的链接核对结果、Git 差异检查与工作树收尾证据。检查范围见[回归报告](docs/experiments/stage2_regression_2026-10-01.md)。真实 GitHub 采集未获授权，按边界未执行；它不由离线 fixture 代替。阶段结果见[交付汇总](docs/experiments/stage2_delivery_2026-10-01.md)。

已实现并验证的主要能力：

- GitHub REST API 采集 Commit、Issue、Pull Request、Contributor、Release，输出 JSONL 与采集 manifest。
- 本地 Python 标准化、单次运行去重、异常统计和 UTC 窗口边界处理。
- 13 项月度活动指标、`baseline-v1` 与候选 `calibrated-v1` 健康度评分。
- 多仓库采集、本地批量流水线、实验与人工参考标签评估、跨年度论文材料导出和离线审计。
- 共享应用编排服务与统一 CLI，可对 GitHub URL/仓库标识执行纯本地预检，复用现有批量采集与流水线完成端到端分析，或处理已有本地批次。
- 本地持久化任务队列与单执行器：任务状态原子保存到被 Git 忽略的 `data/runtime/jobs/`，支持重启中断收敛、失败仓库重试和安全边界取消；任务文件不保存 Token、原始响应或绝对路径。
- 本地应用控制 API：普通 `project_health.api.main:app` 仍只有查询能力；应用工厂显式注入运行时后才注册预检和任务控制路由，并要求随机会话令牌、精确 loopback Host/Origin 与严格请求 schema。
- 单端口本地应用：`python -m project_health app` 只绑定 `127.0.0.1`，在同一端口提供 Vue 生产页面、查询 API 与受保护的任务控制；运行时不需要 Vite 或 Node.js。
- FastAPI 聚合数据只读接口，以及 Vue 3 + ECharts 本地分析看板（含 Hive v1/v2 校验报告摘要）。
- Vue 顶部提供数据看板、新增分析、本地工作台和分类使用说明。工作台按任务中心、数据资料库、设置与诊断分类：已有运行直接来自 `/api/v1/runs`，诊断只显示固定能力布尔值，任务读取和操作只在受保护的应用会话中启用。新增分析页接受 GitHub URL 或 `owner/repo`、完整月份预设与自定义日期；打开和填写页面不会自动联网，只有应用模式下的最终确认才创建任务。普通 Uvicorn + Vite 仍以只读提示阻止提交。
- 可选 Docker Standalone Spark + 单节点 HDFS parity；已完成五仓库双年度既有运行批量对比，以及单运行 Spark 物化和 API 下游读取验证。

当前边界：

- Python `data/curated/` 是默认权威指标目录；Spark 产物隔离在 `data/spark-curated/`，需要显式切换 API 根目录才会被读取。
- Spark/HDFS 仅完成固定数据上的单机验证，不是多机、生产部署或性能基准；健康度评分仍由 Python 计算。
- 实验覆盖 5 个 Python 项目和 2024/2025 两个年度。2025 年有人工作为参考标签；结果始终为 `provisional: true`，不得当作最终模型结论。
- MySQL 可作为可选查询副本。计划 44 已在本地 MySQL 8.4.11 完成 reader 授权和 API 对照验收：writer 与 API reader 凭据分离，五项越权探针均被拒绝，10 个固定 API 请求与文件后端完全一致；当时脚本专项 30 passed、MySQL 定向 46 passed、全量 pytest 282 passed。真实验收使用临时进程凭据，API child 未继承 writer/root；这不构成共享 `.env` 的自动秘密隔离。提交和证据见[API 说明](src/project_health/api/README.md)及[交付验收记录](docs/experiments/delivery_acceptance_2026-09-27.md)。
- Hive 本地 SQL 仓库已在隔离的单机拓扑完成指定样例验证：10 个运行、120 个月度记录和全部 13 项指标一致。Hive v2 可选只读查询栈已完成 Java 网关、FastAPI 代理、真实月度查询及 Vue 成功态页面验收；只查询成功且零差异的本地验证分区，不提供任意 SQL、不计算健康度，也不替代 Python 权威指标。真实页面选择两个仓库并显示 24 行、13 项指标、5 张汇总卡和 3 个图表，桌面与窄屏截图均已核对。查询栈和页面状态见[Hive 验证记录](docs/experiments/hive_validation.md)及[最终验收记录](docs/experiments/delivery_acceptance_2026-09-27.md)；本地单机结果不代表生产部署。当前指标不需要 GH Archive；数据源取舍见[决策记录](docs/experiments/data_sources.md)。定时采集和生产级多机部署尚未接入。
- 普通 Python 看板、Hive v1/v2 验证报告面板和 Hive v2 月度活动面板均已完成真实浏览器交互验收；三个页面范围及各自数据来源分别记录，详见[前端说明](frontend/README.md)。
- 当前月度指标不包含 Star/Fork、Issue 关闭率、积压量、首次响应时间或贡献者流失率。

## 技术栈

| 部分 | 当前使用 | 状态 |
|---|---|---|
| 采集与处理 | Python、GitHub REST API、JSONL | 已实现本地流程 |
| 指标与健康度 | Python 标准库 | 已实现；候选模型不自动调参 |
| 服务 | FastAPI、Uvicorn | 默认入口只读；单端口应用显式注入受保护控制路由并提供 Vue 构建 |
| 本地任务 | 原子 JSON、单工作线程、系统文件锁 | 已实现；仅显式入队和执行，不含定时调度 |
| 可视化 | Vue 3、Vite、ECharts | 本地看板 |
| 可选大数据 | PySpark、Spark Standalone、Hadoop HDFS | parity 与单运行物化已做单机验证 |
| 可选查询副本 | MySQL 8.4 | 已完成本地单机导入与 API 对照验证 |
| 可选 SQL 仓库 | Hive 4.2.1、Hadoop 3.4.1、PostgreSQL Metastore | 单机有限样例已完成 SQL/一致性验证；非生产验证 |
| 可选 Hive 在线查询 | Java loopback 网关、FastAPI 固定只读代理、Vue 月度活动面板 | v2 查询专用；默认关闭，需显式启动 Hive 查询栈 |
| 事件归档源 | GH Archive | 当前 13 项指标无需接入；保留为范围外数据源 |

## 数据流程

```text
GitHub REST API
      ↓
data/raw/             原始 JSONL 和采集 manifest
      ↓ Python 标准化
data/processed/       标准化 JSONL 和窗口 manifest
      ↓ Python 月度指标（默认权威）
data/curated/         summary.json、metrics.jsonl
      ↓ Python 健康度评分
health.json、health-calibrated.json
      ↓
FastAPI 只读 API → Vue + ECharts 看板
```

可选地，显式导入本地 `curated` 结果和脱敏聚合报告到 MySQL 后，可以将 API 切换为 MySQL 只读查询。JSON/JSONL 文件仍是权威源；导入不会由 API 或分析流水线自动执行。

可选 Spark 路径从标准化数据读取并核对全部 13 项月度指标；通过 Python reference 校验后，可将结果写入隔离的 `data/spark-curated/`。详细架构见[系统架构说明](docs/architecture/system_overview.md)。

Hive 是另一条显式离线 SQL 分析分支。Hive v1 保留计划 33 的固定 2024/2025 数据和 `attempt_id + experiment_year` 分区；Hive v2 可读取一份或多份成功实验报告，按报告动态装载仓库和 UTC 日期窗口，并以独立 `project_health_v2` 数据库、`/project-health/hive-v2` 路径及 `attempt_id + experiment_id` 分区隔离。月度数据按自然月分桶，首尾不完整月份会明确标记且不按天数外推，每个运行仍需至少 6 个月。两版本均只投影五类标准化 JSONL 的白名单字段（不含嵌套 `raw`）、运行摘要和月度指标，执行只读 SQL 与一致性核对；Python curated 仍是权威源。实跑前需确认 Docker Engine、Docker Desktop 数据位于 D 盘且至少有 12 GB 可用空间；服务结束后保留 named volumes，不使用 `down -v`、prune 或格式化旧卷。Hive 数据库和查询仍与 API 解耦；Hive v1/v2 生成的聚合 JSON 校验报告通过只读 API 展示在前端，不触发 Hive 查询或数据重算。v2 结果状态见[验证记录](docs/experiments/hive_validation.md)。

Hive v2 月度活动面板是独立于 Python 主看板的可选只读入口：API 默认关闭 `HIVE_QUERY_ENABLED`，启用后仍只接受经成功校验报告授权的实验、仓库和月份；Java 网关固定查询 `project_health_v2.monthly_metrics`，宿主机只绑定 `127.0.0.1:18765`，HiveServer2 不发布宿主机端口。显式启停命令及当前在线查询栈的实跑状态见[Hive 验证记录](docs/experiments/hive_validation.md)。面板展示 13 项月度活动字段及两个仓库的可选对比，不展示或推算健康度。

## 快速开始

### Windows：启动桌面程序

已有成果仍保存在 `dist/windows-plan60-20261002/workspace`。新包同目录已创建并核对元数据的 [0.2.1 已有结果快捷方式](dist/windows-plan61-20261003/ProjectHealthStudio-已有项目结果.lnk)，显式指向这个旧成果目录；一次启动调用后，当前新实例的身份及7仓库/15运行/230月度记录已独立核对，同服务辅助浏览器资料库也实际显示这些成果；正常用户原生视觉待核验。历史 [0.2.0 快捷方式](dist/windows-plan60-20261002/ProjectHealthStudio-已有项目结果.lnk) 保留。也可用下面的命令打开同一成果目录。

当前 [ProjectHealthStudio.exe](dist/windows-plan61-20261003/ProjectHealthStudio.exe) 为版本 `0.2.1`，17,149,114 bytes，SHA-256 `6a70a8b60adcc0f2410be7cc9e3359dd462caceb94fd1e0e7e14aa180ce96a61`，来自 clean `66bf1bcce06f0c77057af93950c66c774755a1af`。旧0.2.1候选及历史0.2.0成果包均保留。新包隔离原生验收与原计划集成交付已完成；当前原成果窗口的工具捕获不一致另行登记。可从仓库根目录显式打开已保留的成果工作区：

```powershell
& '.\dist\windows-plan61-20261003\ProjectHealthStudio.exe' `
  --project-root "$PWD\dist\windows-plan60-20261002\workspace"
```

该工作区来自计划57–60的原生导入，含7个仓库、15个真实分析运行、59个聚合文件、累计230条运行月度记录，覆盖2013-06至2026-07，跨运行月份可能重叠。Plan61 的验收只使用新的隔离合成工作区，未重新导入或修改这些真实成果；实验、个人标注评估和 Hive 报告不在 curated 导入范围。

直接双击0.2 EXE时，工作区优先级为 `--project-root`、`PROJECT_HEALTH_HOME`、程序内记住的最近工作区，均未提供时才使用 `%LOCALAPPDATA%\ProjectHealth`。在“本地工作台 → 数据资料库”选择并确认工作区可安全关闭后重新打开；不会自动合并、搬迁或覆盖已有数据。默认端口为 `127.0.0.1:8766`，已被占用时显示冲突提示；先正常关闭占用端口的实例或显式选择其他端口。

2026-10-02 本机直接双击显示零运行的问题，已通过将交付 `workspace` 保存为普通用户的最近工作区并重开程序修复。正常 Explorer 空参数启动、默认8766已实际读出15个运行、230条月度记录；原始成果与四份现有EXE保持不变。原因、普通用户文件视图及复验范围见[无数据修复记录](docs/experiments/desktop_empty_data_fix_2026-10-02.md)。

三个0.1.0历史EXE保留且未覆盖：`dist/windows`、`dist/windows-stage2-20261001`、`dist/windows-plan56-20261001`；路径、哈希和各轮验收边界见[Windows 桌面版说明](docs/windows_desktop.md)。本轮版本/构建/数据目录及实测记录见[计划57–60交付报告](docs/experiments/desktop_optimization_delivery_2026-10-02.md)。

### 从源码启动本地应用

在仓库根目录启动。源码模式以当前工作目录作为数据根目录，并从该目录的 `.env` 加载本地配置；没有 `--project-root` 或 `PROJECT_HEALTH_HOME` 覆盖选项。第一次使用先安装 Python 依赖；前端源码更新后必须构建配套资源，不能因为旧 `frontend/dist` 已存在就继续使用。为保留旧构建，推荐生成独立目录（每轮可换新目录名）：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Set-Location frontend
npm ci
npm run build -- --outDir ../build/frontend-current
Set-Location ..
```

从仓库根目录启动单端口工作台：

```powershell
$env:PYTHONPATH = "src"
python -m project_health app --frontend-dist ./build/frontend-current
```

`--frontend-dist`只改变静态资源目录，不改变当前工作区的数据/凭据根。默认仍查找`frontend/dist`，但缺少新时间口径能力标签的旧构建会在运行时初始化前拒绝，不自动覆盖或升级旧包。

默认地址为 <http://127.0.0.1:8765>，服务就绪后会打开系统浏览器；可用 `--no-open` 禁止自动打开，或用 `--port 18766` 选择另一个本地端口。正常按 Ctrl+C 会完成 Uvicorn lifespan 收尾、释放端口，CLI 以 `130` 退出并在 stderr 写出 `Local application stopped by Ctrl+C.`；Uvicorn 正常 shutdown 日志也会写入 stderr。该行为已在源码应用的真实 Windows C3 复验中通过，详见[Plan53 Ctrl+C 验收](docs/experiments/plan53_ctrlc_2026-09-30.md)。源码模式必须从仓库根目录启动，并在该目录检查 `.env` 与写入 `data/`。桌面 EXE 默认端口为 `8766`，可用 `--project-root` 或 `PROJECT_HEALTH_HOME` 改变它的数据根目录；两种入口的参数与数据目录说明见[桌面版说明](docs/windows_desktop.md)。

在工作台中，先查看 Token 是否已配置，再输入 GitHub URL 或 `owner/repo` 并选择完整月份窗口。点击“运行前检查”只做本地校验，不访问 GitHub、不创建任务或写数据。只有继续确认并点击“创建分析任务”才会启动可能联网的采集；之后在任务中心查看进度，完成后从数据资料库打开对应看板。CLI 仍保留给批量配置、显式队首执行和脚本化工作；MySQL、Spark/HDFS 与 Hive 是独立可选链路，不会随工作台自动启动。

### 统一 CLI

已有本地成果可以预览并复制到显式工作区，不采集或重算：

```powershell
$env:PYTHONPATH = 'src'
python -m project_health curated-import `
  --source '.\data\curated' --project-root 'D:\ProjectHealthWorkspace' --json
python -m project_health curated-import `
  --source '.\data\curated' --project-root 'D:\ProjectHealthWorkspace' --confirm --json
```

第一条只读预览，第二条重新校验通过后确认复制。仅接受三类必需聚合文件和可选 `health-calibrated.json`，同身份同内容跳过、不同内容拒绝；详细边界见[共享应用服务](src/project_health/application/README.md#已有成果的预览与导入)。原生程序可在资料库中选择目录完成相同流程，浏览器不接收任意本地路径。

在项目根目录完成 Python 依赖安装并设置 `PYTHONPATH=src` 后，可以先运行不联网的本地诊断和输入预检：

```powershell
$env:PYTHONPATH = "src"
python -m project_health doctor
python -m project_health analyze `
  --repo https://github.com/fastapi/fastapi `
  --since 2025-01-01 `
  --until 2025-12-31 `
  --dry-run
```

移除 `--dry-run` 才会开始正式采集；正式采集要求当前进程或本地根 `.env` 已配置 `GITHUB_TOKEN`。Token 不接受命令行参数。批量入口为 `python -m project_health batch --config <配置文件>`，`--json` 提供机器可读安全结果。旧模块 CLI 继续保留。

也可先纯本地入队，再显式执行队首任务：

```powershell
python -m project_health analyze `
  --repo fastapi/fastapi `
  --since 2025-01-01 `
  --until 2025-12-31 `
  --enqueue
python -m project_health jobs list
python -m project_health jobs run-next
```

`--enqueue` 只写本地任务状态，不读取 `.env`、不访问 GitHub。`jobs run-next` 才会为已领取的任务加载本地环境并执行；`jobs cancel <job-id>` 请求安全取消，`retry <job-id>` 会创建新任务且不改写原任务或历史数据。

### 启动后端 API

Windows PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:PYTHONPATH = "src"
python -m uvicorn project_health.api.main:app --host 127.0.0.1 --port 8000
```

打开 <http://127.0.0.1:8000/docs> 查看 API 文档。API 默认从 `data/curated/` 和 `data/reports/` 读取本地已有结果，不会自动采集或重算。

若要在 Hive v2 活动面板查询已验证的 Hive 数据，需要先确保本机 Hive v2 attempt 已存在，显式设置本地 `.env` 中的 `HIVE_QUERY_ENABLED=true`，并按 [Hive 查询说明](src/project_health/api/README.md#hive-v2-月度指标查询)启动查询栈。默认关闭时，普通 API 与 Python 看板不受影响。

### 可选 MySQL 查询后端

MySQL 仅作为 API 查询副本。schema 初始化和导入器使用 `MYSQL_USER`/`MYSQL_PASSWORD`，API 查询使用 `MYSQL_API_USER`/`MYSQL_API_PASSWORD`。无盘临时凭据流程需通过安全来源将六项 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`、`MYSQL_ROOT_PASSWORD` 注入同一个 PowerShell provisioning 会话；不要显示、打印或落盘。授权脚本自身对 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD` 优先读取进程环境，缺项才回退到根 `.env`，Compose 解析还需同一 shell 提供 writer/root 密码。安装可选依赖并启动服务：

```powershell
Copy-Item .env.example .env
python -m pip install -r requirements-mysql.txt
docker compose -f docker-compose.mysql.yml up -d
$env:PYTHONPATH = "src"
python -m project_health.storage.mysql_cli init
python -m project_health.storage.mysql_cli import `
  --curated-root data/curated `
  --reports-root data/reports
```

**授权提示：** `scripts/provision_mysql_readonly.ps1` 只针对已运行且健康、端口只绑定 loopback 的本地 MySQL 显式收敛 API 账号。它会创建/更改账号、重设密码、撤销该账号现有直接权限，再仅授予四张 API 表的 `SELECT`。执行前必须获得明确授权并安排单管理员维护窗口。脚本不会启动/停止服务、初始化或导入 schema/data、执行 migration，也不会授予 `schema_migrations` 或整库权限；既有 named volume 不会因 Compose 环境变量而自动获得这些授权。遇到远程 Docker endpoint、`log_raw`、mandatory roles 或 API 账号角色污染时会 fail closed。

```powershell
.\scripts\provision_mysql_readonly.ps1
```

完成授权后，显式设置 `API_DATA_BACKEND=mysql` 再启动 API；reader 的 `MYSQL_API_USER`/`MYSQL_API_PASSWORD` 缺失时会报未配置，不会回退到 writer。每次重新启用 API 都应在受控会话生成新的临时 `MYSQL_API_PASSWORD`、重新运行授权脚本重设账号密码，再让 API child 只接收 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DATABASE`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`，不传入 `MYSQL_USER`、`MYSQL_PASSWORD` 或 `MYSQL_ROOT_PASSWORD`。本次验收密码已在进程结束时清除，不能复用。共享根 `.env` 若仍存有 writer/root 秘密，python-dotenv 仍可能将其加载到 API 进程；因此需让这些秘密只存在于 provisioning 进程且不落盘。数据库会话权限隔离不自动等于进程秘密隔离。MySQL 仅绑定本机 `127.0.0.1:3307`。关闭服务用 Compose `stop` 保留 named volume；不要使用 `down -v` 或 `prune`。重复导入不会覆盖数据库内容；同一身份出现不同内容会报告冲突。详细规则见 [API 模块说明](src/project_health/api/README.md)。

### 启动前端看板

另开终端：

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

访问 <http://127.0.0.1:5173>。前端只通过 FastAPI 读取聚合结果；没有运行结果时显示空状态。

### 采集单个仓库

在仓库根目录设置 `PYTHONPATH`，并在本机 `.env` 或系统环境变量配置 `GITHUB_TOKEN`。单仓和批量正式采集在缺少 Token 时会于创建客户端、写入输出或访问 GitHub 前失败；批量 `--dry-run` 不需要 Token。不要提交真实 `.env`。

```powershell
$env:PYTHONPATH = "src"
python -m project_health.ingestion.cli `
  --repo pallets/flask `
  --since 2025-01-01 `
  --until 2025-12-31
```

命令中的 `since`、`until` 是包含端点的日期；实际处理窗口为 UTC `[since 00:00, until 次日 00:00)`。批量采集、标准化、指标与健康度命令见[开发手册](docs/DEVELOPMENT.md)及模块文档。

## 当前指标口径

当前 `metrics.jsonl` 按月输出 13 项：Commit、Issue 创建/关闭、PR 创建/关闭/合并与合并率、活跃贡献者、Release，以及 Issue 关闭和 PR 合并的生命周期样本数与中位数。

Issue/PR 关闭和合并只统计落入本次采集窗口的动作；Issue/PR 属于窗口内创建队列。Contributor 是采集时快照，不是按月人数。完整定义与不能推导的结论见[实验数据字典](docs/experiments/data_dictionary.md)。

五维评分和固定基期趋势可选平均提交间隔及贡献者留存率。新成果保存间隔样本数、跨月样本数和相邻 UTC 月的作者变化人数。[指标口径与验收](docs/experiments/proposal_commit_activity_2026-11-20.md)

趋势历史可以把已保存的结果备份为 JSON。在另一个工作区恢复对应资料 ZIP 后，应用按原编号导入并核对来源和结果。[迁移说明](docs/experiments/proposal_trend_transfer_2026-11-20.md)

## 文档导航

- [文档总索引](docs/README.md)
- [开发手册](docs/DEVELOPMENT.md)
- [系统架构与数据契约](docs/architecture/system_overview.md)
- [Windows 桌面版构建、运行与数据目录](docs/windows_desktop.md)
- [第二阶段集成验收记录](docs/experiments/stage2_acceptance_2026-09-30.md)
- [第二阶段交付汇总](docs/experiments/stage2_delivery_2026-10-01.md)
- [Plan55 最终回归报告](docs/experiments/stage2_regression_2026-10-01.md)
- [真实实验复现与限制](docs/experiments/README.md)
- [Spark/HDFS 实际验证范围](docs/experiments/spark_hdfs_validation.md)
- [最终交付验收状态](docs/experiments/delivery_acceptance_2026-09-27.md)
- [论文辅助资料](docs/thesis/README.md)
- [历史项目记录](docs/history/README.md)
- [应用编排](src/project_health/application/README.md) · [采集模块](src/project_health/ingestion/README.md) · [处理模块](src/project_health/processing/README.md) · [分析模块](src/project_health/analytics/README.md) · [API 模块](src/project_health/api/README.md) · [大数据模块](src/project_health/bigdata/README.md) · [前端模块](frontend/README.md)

## 关键目录树

```text
.
├── config/                         # 模型与实验配置
├── data/                           # 本地数据区；生成数据/报告默认被 Git 忽略
│   ├── annotations/                # 标注操作说明和本地标注资料
│   ├── raw/                        # GitHub 原始 JSONL
│   ├── processed/                  # 标准化 JSONL
│   ├── curated/                    # Python 指标与健康度结果
│   ├── spark-curated/              # 可选 Spark 指标物化结果
│   └── reports/                    # 批次、实验和论文报告
├── docker/spark-hdfs/              # Spark/HDFS Compose 配置
├── docker/hive/query-gateway/      # 固定只读 Hive v2 查询网关
├── docker-compose.mysql.yml        # 可选本地 MySQL 服务（仅绑定本机）
├── docker-compose.hive.yml         # 隔离的 Hive/HDFS/Metastore SQL 演示拓扑
├── docker-compose.hive-query.yml   # Hive loopback 查询入口
├── docker/hive/                    # Hive 配置、DDL、查询和本地凭据模板
├── docs/                           # 架构、实验、论文和历史文档
│   ├── architecture/
│   ├── experiments/
│   ├── history/
│   └── thesis/
├── frontend/                       # Vue、Vite、ECharts 看板
├── packaging/                      # Windows PyInstaller spec 与版本资源
├── scripts/                        # Spark/HDFS、Hive 装载与查询栈脚本
├── src/project_health/             # Python 应用包
│   ├── analytics/                  # 月度指标、健康度、实验和材料导出
│   ├── application/                # CLI/本地应用共享编排服务
│   ├── api/                        # FastAPI 查询接口
│   ├── bigdata/                    # Spark parity/物化适配
│   ├── ingestion/                  # GitHub 采集
│   ├── processing/                 # JSONL 标准化
│   ├── storage/                    # 可选 MySQL 查询副本与导入工具
│   ├── pipeline.py                 # 批量本地流水线
│   └── pipeline_cli.py
├── tests/                          # 离线 Python 测试
├── docker-compose.spark-hdfs.yml
├── requirements.txt                # 默认本地 Python 依赖
├── requirements-desktop.txt        # 可选 Windows 桌面构建依赖
├── requirements-mysql.txt           # 可选 MySQL Connector/Python 依赖
└── requirements-spark.txt          # 可选 PySpark 依赖
```

仓库根目录的 `task_plan.md`、`progress.md`、`findings.md` 是当前工作管理文件；历史版本见 `docs/history/`。实际生成数据目录可能因本地运行而不同，且不应纳入 Git。

## 测试

```powershell
python -m pytest -q
python -m compileall -q src tests scripts

Set-Location frontend
npm test
Set-Location ..
```

根目录 `pytest.ini` 已设置测试目录和 `src` 导入路径。Plan61 的576项Python测试、前端41项测试、正式构建及图形验收状态见[复审补充记录](docs/experiments/plan61_review_remediation_acceptance_2026-10-02.md)，隔离cwd的可复验命令见[本地复验流程](docs/desktop_local_acceptance.md)。计划57–60的526项Python/26项前端和真实桌面验收保留在[历史桌面优化记录](docs/experiments/desktop_optimization_delivery_2026-10-02.md)，第二阶段结果保留在[阶段验收记录](docs/experiments/stage2_acceptance_2026-09-30.md)。自动测试或PyInstaller构建不能替代真实GUI验收。PySpark和Docker不是运行普通Python测试、API或前端所必需的。大数据验证前请阅读其模块安全说明。
