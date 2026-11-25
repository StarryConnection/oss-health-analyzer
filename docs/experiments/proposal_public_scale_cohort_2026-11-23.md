# 20 仓公开 GitHub 规模试验 · 2026-11-23

## 样本与窗口

规模试验固定 20 个拟采集仓库和 `2024-11` 至 `2026-10` 的 24 个完整 UTC 月。名单纳入首轮有公开长窗证据的 10 仓、原实验的 5 个 Python 项目，以及 `home-assistant/core` 等 5 个用于规模负载的候选。采集时逐仓核对公开状态。名单用于工程容量试验，模型有效性继续依据已冻结盲评方案。正式批量命令的离线预检接收了全部 20 仓、100 条每页和单资源 1,000 页上限。[仓库名单](../../config/repositories.proposal-scale.json) · [离线预检](../../build/acceptance/rs23-1550/cohort-preflight.json)

后台复验使用 `763da05a5c03ed32e0daa7ce4f85dbe0f6fd49e0` 的干净源码。普通公开 GitHub 的提交按提交者时间归入自然月。Issue 和 PR 原始行按创建窗，贡献者为采集时快照。每个仓库月的覆盖以当次公开接口响应和筛选证据为准。

## 新增在线结果

| 仓库 | 提交 | Issue | PR | 贡献者快照 | Release | 原始行数 | 仓库请求数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `encode/httpx` | 40 | 62 | 181 | 231 | 2 | 516 | 13 |
| `pallets/flask` | 217 | 125 | 316 | 398 | 4 | 1,060 | 10 + 10 |
| `psf/requests` | 177 | 218 | 528 | 400 | 7 | 1,330 | 25 |
| `jqlang/jq` | 246 | 157 | 314 | 246 | 3 | 966 | 13 + 9 |

HTTPX 的 13 次仓库请求均返回 200，含公开仓库身份核对。采集及原始落盘用时 24.875 秒，至本地指标和覆盖核对用时累计 25.188 秒。保存的响应经摘要校验和独立日期筛选后，五类原始记录与采集输出逐条一致。24 个月的提交、Issue、PR、发布、活跃贡献者和开发天数共复算 216 个值。12 个月的提交数为 0。临时 MySQL 8.4.11 已读回全部 24 月，并重建五份原始文件和活跃天数资料。重复导入返回 `unchanged`，容器移除且端口可重新绑定。[在线回执](../../build/acceptance/rs23-1550/httpx-live/result.json) · [逐月复算](../../build/acceptance/rs23-1550/counts-httpx-live/result.json) · [实库结果](../../build/acceptance/rs23-1550/mysql-httpx/result.json)

Flask 首次用 10 次仓库请求采完提交和 Issue，PR 停在首个响应页。额度刷新后另用 10 次请求接续，复用的两份完整文件字节一致。`requests` 完成一次全窗采集，原始落盘用时 58.875 秒。`jq` 首次触达本轮请求预算，在余下额度内复用完整的提交与 Issue，另用 9 次请求补齐 PR、贡献者和 Release。最后一个响应记录匿名剩余额度 1。四仓共 96 个月、864 项基础值复算一致，五类原始记录均与保存响应的独立筛选结果一致。[Flask 首次回执](../../build/acceptance/rs23-1550/flask-initial/result.json) · [额度刷新后实测](../../build/acceptance/rs23-1550/anonymous-refill/result.json) · [jq 接续回执](../../build/acceptance/rs23-1550/jq-tail/result.json) · [四仓复算](../../build/acceptance/rs23-1550/counts-jq-tail/result.json)

`jq` 复采的 246 条提交保留全部 244 条旧提交。其中 3 条按提交者日期重新归月，新增的 2 条均因作者日期在窗口外而曾被旧口径排除。[提交对照](../../build/acceptance/rs23-1550/jq-window-comparison.json)

## 此前在线证据的合并核对

截至 2026-11-23，共 **12 个仓库、288 个仓库月和 8,459 条原始记录**。各仓库只计一次，`jq` 以新结果计入。`fzf` 的长窗提交重放了已保存的公开响应，其他资源沿用当次采集的记录。其余 11 仓有按提交者日期的在线采集证据，其中 `sd`、`hyperfine`、`flask` 和 `jq` 含完整资源复用。各次采集的观测时间、提交口径、原文摘要及去重后的仓库月均保留在台账。[20 仓范围及证据台账](../../build/acceptance/rs23-1550/ledger-final/result.json)

| 提交 | Issue | PR | 贡献者快照 | Release |
| ---: | ---: | ---: | ---: | ---: |
| 2,312 | 1,387 | 2,349 | 2,337 | 74 |

首批 10 份运行在同一临时 MySQL 8.4.11 复验。240 个月的指标及覆盖与本地一致，50 份原始文件逐字节重建，10 次重复导入均返回 `unchanged`。各仓首次导入、核对及重试的记账耗时合计 246.859 秒。[首批实库结果](../../build/acceptance/rs23-1550/mysql-10-repo/result.json)

接续批核对 HTTPX、Flask、`requests` 和 `jq` 新结果的 96 个月和 20 份原始文件，重复导入均返回 `unchanged`。两批合计覆盖台账里的 12 仓、288 个仓库月及 60 份原始文件。两次复验分别核对的 170 和 60 个输入文件摘要一致，临时容器均移除且端口可重新绑定。[接续批实库结果](../../build/acceptance/rs23-1550/mysql-final-latest/result.json)

## 固定基期回溯

选用同一提交者日期口径的 12 仓。将 `2024-11` 至 `2025-10` 的 144 个仓库月冻结为基期，并复算 `2025-11` 至 `2026-10`。用 `jq` 原口径替换新结果时复建被拒绝。每维选两个指标，沿用维度内等权、判断矩阵重算权重及允许补零并标记的规则。指标选择与最初九仓试验一致。[固定配置](../../build/acceptance/rs23-1550/trend-final-twelve/configuration.json) · [初轮九仓](../../build/acceptance/rs23-1550/trend-nine-final/result.json)

144 个目标月均产生综合分。独立核对 1,440 项子指标的标准化、等权维度分和加权综合分，其中 94 个目标月至少有一维带补零标记。发布维度使用距最近发布天数及最近两次发布间隔，历史参考边界均可区分。这是实际采集后用历史资料复算的回溯结果。独立真人有效答复仍为 0，已备的 50 张盲评卡和原有评价方案继续使用。[基期与对照](../../build/acceptance/rs23-1550/trend-final-twelve/result.json) · [盲评接收记录](proposal_real_cohort_pilot_2026-11-21.md#同仓同月独立盲评准备)

132 组相邻目标月有 70 组产出趋势分类，62 组因所选指标的观测或补零状态发生变化而保留未知。每仓首个目标月因缺少同一结果序列的前月综合分而保留未知。[相邻月核对](../../build/acceptance/rs23-1550/trend-final-twelve/result.json)

## 待完成的规模验证

- 修订稿目标为约 20 仓各 24 个月、约 20 万条真实五类记录，并测量完整在线采集、处理和每月增量。截至 2026-11-24，13 仓的分次采集及留存数据复核总量为 14,791 条。此前 194,000 条是合成容量记录。[合成复验](proposal_local_scale_2026-11-20.md#2026-11-21-五类混合记录复验)
- 常规匿名额度为每个来源每小时 60 次。仅约 12 万条提交按每页 100 条便需至少 1,200 个数据页。后续以仓库级回执记录时间、分页、实写行数、数据量及中断，并在授权使用已配置令牌后测量完整在线批次。[GitHub REST 额度](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)
- 本轮按后台验证范围执行。当前 Windows 候选的原生保存和重启后重开、独立真实评价继续待验。[总体对齐计划](../plans/proposal_remaining_alignment_2026-11-06.md)

## 2026-11-24 FastAPI 完整窗口

普通公开采集用 38 次仓库请求完成剩下的三类资源，复用已经核对的提交和 Issue。24 个月共有 6,332 条原始记录，包括 2,947 条提交、121 条 Issue、2,660 条 PR、457 条贡献者快照、147 条 Release。此次采集及落盘为 84.796 秒，至本地指标和覆盖核对为 87.078 秒。此前为获取和保存复用资源所用的时间另行留存。[公开采集](../../build/acceptance/hv23-1645/fastapi-resources-tail/result.json) · [五类响应核对](../../build/acceptance/hv23-1645/fastapi-resources-tail/independent-check.json)

24 个 UTC 自然月的九类计数和天数独立复算，共 216 项一致。临时 MySQL 8.4.11 读回全部 24 月和五类原始文件，重复导入返回 `unchanged`。容器已自动移除，端口已释放，15 个输入文件的摘要一致。将该运行加入固定 20 仓台账后，共 **13 仓、312 个仓库月、14,791 条原始记录**。[月度复算](../../build/acceptance/pc24-0000/fastapi-months/result.json) · [实库读回](../../build/acceptance/pc24-0000/mysql-fastapi/result.json) · [更新后台账](../../build/acceptance/pc24-0000/ledger-13/result.json)

在新目录另建包含 13 仓的回溯基期，保留此前十二仓结果。前 12 个月的 156 个项目月用于固定基期，后 12 个月的 156 个目标分及 1,560 个子指标复算一致。94 个目标分至少一维标记补零。143 对相邻月份中，81 对可比较，62 对因质量状态变化保持未知。独立真人评价依原计划另行核对。[13 仓固定基期与复算](../../build/acceptance/pc24-0000/trend-13/result.json)

## Django 待续采

刷新匿名额度后，55 次任务内请求成功，另有一次公开身份确认。21 页提交的 2,050 条记录全部与保存响应匹配，各月都有提交。Issue 接口读到第 33 页，共 3,300 条返回记录，当前扫描范围内零条匹配目标窗的独立 Issue，仍有续页，最终 Issue 文件待生成。Django 的公开元数据显示 GitHub Issue 功能关闭。完整提交通过复用检查，其余资源待采，该仓尚处于台账的待完成范围。最后响应的匿名余额为 4，额度重置时间为北京时间 2026-11-24 08:31:09。[真实采集](../../build/acceptance/pc24-0000/django-ordinary/result.json) · [独立核对](../../build/acceptance/pc24-0000/django-ordinary/independent-check.json) · [下一轮输入核对](../../build/acceptance/pc24-0000/django-recovery-prepared.json)

## 2026-11-24 Django 公开分页归档重放

在隔离目录校验 55 个已保存公开响应的摘要、仓库编号、原始请求时间、URL 及分页链接。使用正式页校验和写入机制恢复 21 页 Commit、33 页 Issue。按原请求发起的 UTC 秒记录观察下界，并保留提供方 Date 与请求耗时。2,050 条提交按顺序逐条比对一致，页格式对 JSON 键排序，重建文件和原文件分别保存摘要。正式采集器离线预检跳过已核对的两个分页前缀，首个待请求的是 Issue 第 34 页。进入下一页前仍需在真实请求中核对仓库当前可见性和仓库编号。[归档重放](../../build/acceptance/ia24-0743/django-seed-r2/result.json) · [正式续采入口预检](../../build/acceptance/ia24-0743/django-preflight-r2/result.json)

跨时间获取的分页保留 `pagination_drift_unknown`。即使读到末页，现有机制仍将相应资源列为覆盖不完整。13 仓完整长窗台账与该隔离续采分开计算。

北京时间 08:31 额度刷新后，正式采集从 Issue 第 34 页进入，完成 48 次仓库请求，含一次身份复核，另做一次额度查询。实际接收并核对 47 个新数据页，分别为 6 页 Issue、36 页 PR、4 页贡献者及 1 页 Release。逐页比对原始响应与分页链接，五类资源无遗漏的成功响应。采集与写出 132.954 秒，另经清洗、月度汇总至 138.454 秒。最后响应的匿名额度为 12。[实际续采](../../build/acceptance/ia24-0743/django-live-r1/result.json) · [逐页对照](../../build/acceptance/ia24-0743/django-live-r1-audit/result.json)

五个原始文件内共有 5,904 条，包含提交 2,050 条、PR 3,459 条、贡献者快照 395 条。Issue 和 Release 文件无目标窗记录，覆盖仍标记为不完整。24 个自然月已建行，涉及覆盖的指标汇总保持未知。Django 继续留在七个待证实完整的仓库中。[落盘行数和覆盖核对](../../build/acceptance/ia24-0743/django-live-r1-audit/row-check.json)

临时 MySQL 8.4.11 导入该运行后，逐月读回 24 个指标月及覆盖状态，并逐字节重建五份原始文件。重复导入返回 `unchanged`。121 个输入文件摘要一致，容器已移除且回环端口释放。[临时库回执](../../build/acceptance/ia24-0743/django-mysql/result.json)

## 2026-11-24 十三仓同月权重对照

固定 13 个已有完整长窗的仓库，沿用回溯实验的五维十项指标和允许补零并标记的策略。在 2025-11 至 2026-10 的每个 UTC 自然月内用该月项目计算参考边界。逐月用正式敏感性命令对照 AHP、等权、每维分别增减 0.05 的十个方案，其他维度保持相对比例。独立核对 1,560 个子指标和 1,872 个「仓库月 × 方案」结果，包括未知、分数、等级、并列排名和变化。59 个源文件摘要一致。[输入配置](../../build/acceptance/ia24-0743/weight-comparison-r2/frozen-inputs.json) · [逐月汇总](../../build/acceptance/ia24-0743/weight-comparison-r2/result.json)

| 项目 | 结果 |
| --- | ---: |
| 可评分的仓库月 | 130 |
| 其中至少一维标记补零 | 76 |
| 保留未知的仓库月 | 26 |
| 等权相较 AHP 发生名次变化 | 66 |
| 等权相较 AHP 发生等级变化 | 19 |
| 单维扰动的名次变化范围 | 每方案 18–45 个仓库月 |
| 单维扰动的等级变化范围 | 每方案 2–11 个仓库月 |

2025-12 和 2026-01 的提交作者留存率经过当月截断后上下界均为零，导致两个整批各 13 个项目无法评分。允许补零仍会保留该不可评分状态。名次和等级变化衡量权重取值的影响。独立人评的有效答复仍为 0，模型准确率待测。

2026-10 的 13 仓评分另走隔离工作区的正式受保护接口。未认证请求被拒，评分及来源与敏感性实验的对应批次一致。保存约 0.489 秒，重复请求返回 `unchanged`，留存文件摘要一致。关闭初次 Python 测试进程后，新进程按月列表并读回同一批次。61 个输入文件摘要一致。本项覆盖后台文件存储与接口重开，当前桌面候选的窗口保存和重开仍待实机验收。[批次保存与读回](../../build/acceptance/ia24-0743/batch-save-13/r7/result.json)

## 2026-11-24 前瞻基期提交日期口径

此前 105 个项目月的冻结基期使用作者日期优先，现行普通公开 GitHub 采集使用提交者日期。评分入口会拒绝两种口径混用。本轮在 UTC 2026-11-23 23:51:26 另行冻结现行口径基期。汇集同五仓的 2025-02 至 2026-10、共 105 个有完整覆盖的项目月，沿用七项指标。两次正式命令复算一致，七个指标均有可区分的参考边界。41 个输入文件摘要一致。原作者日期方案及其回执另存。现行口径基期摘要为 `c3d199f90e3183e8a2bb76f5179ea270ce34f97dd1e0cdd636d7ead3c11cf186`。[冻结回执](../../build/acceptance/ia24-0743/prospective-committed/result.json) · [历史配置](../../build/acceptance/ia24-0743/prospective-committed/history.json)

使用十进制高精度算法对 735 个留存观测分别复核截断、计数变换和 P5/P95 边界，结果一致。五仓原始运行所记最晚完成时间为 UTC 2026-11-23 07:36:26，早于冻结。时间来自本地留存清单与结果。[独立数值复算](../../build/acceptance/ia24-0743/prospective-independent/result.json) · [共同采集起点与时间](../../build/acceptance/ia24-0743/prospective-independent/source-time-check.json)

首个目标月仍为 2026-12，完整月须在 UTC 2027-01-01 后采集。已固定五个仓库编号及目标参数。采集起点保留 UTC 2024-11-01，使创建队列的 PR 合并指标使用同一起点。先通过当月全覆盖门禁，再用冻结摘要复算。首个目标月可以产生分数，趋势分类须有同序列后续月份。另为目标月制作盲评资料并建立对应的接收清单，既有 50 张卡仅用于此前 2026-01 至 2026-10 的研究。本轮校验其 ZIP 内 50 张卡与一份说明的全部字节。目标月结果与独立评价均为 0。[目标范围](../../build/acceptance/ia24-0743/prospective-committed/target-scope.json) · [目标配置](../../build/acceptance/ia24-0743/prospective-committed/target.json) · [旧盲评包核对](../../build/acceptance/ia24-0743/blind-zip-audit.json)

正式批量命令的离线预检已接收五仓名单及 UTC 2024-11-01 至 2026-12-31 的请求区间。[待执行输入](../../build/acceptance/ia24-0743/prospective-committed/target-collection.json) · [离线预检](../../build/acceptance/ia24-0743/prospective-committed/target-collection-preflight.json)

## 2026-11-24 FastAPI 单月读取计时

以独立 MySQL 8.4.11 导入完整 24 月运行，用时 24.166 秒。单独读取 2026-10 指标用时 0.227 秒，完整指标行和覆盖均与源结果一致。临时容器已移除，端口已释放，15 个输入文件的摘要一致。本轮计时覆盖整窗写入和一次单月读取。FastAPI 的实际单月采集及追加写入继续单独测量。[回执](../../build/acceptance/ia24-0743/fastapi-month/r2/result.json)

## 2026-11-24 普通公开采集的创建窗口

`3ba0915` 让普通公开 GitHub 采集在已观测页面全部符合所请求的创建时间排序时，按整页的末条创建时间停止翻页。若日期失效或跨页逆序，继续按分页链接读取。GitHub 的 Issue 页可包含 PR，它们参与排序判断，输出仍只保留 Issue。离线复跑同一已存 Django 回执，旧版试图访问未存的 Issue 第 40 页，新版在有窗口边界的第 39 页结束。36 页 PR 的 3,459 条窗口记录都与独立筛选一致。[GitHub Issue 端点文档](https://docs.github.com/en/rest/issues/issues#list-repository-issues) · [旧版重放](../../build/acceptance/cr24-0840/boundary-replay-baseline.json) · [新版重放](../../build/acceptance/cr24-0840/boundary-replay-candidate.json)

Django 的普通采集随后在一次连续的公开 Issue 页链中完成目标窗。40 次仓库请求全部成功，包含身份复核和 39 页 Issue 接口结果。界限之前没有窗口内独立 Issue，空文件有正式完整资源证明。程序在转向 PR 前停止本段，并保留已验证的 2,050 条提交资源。两份完整资源分别核对实际响应、查询参数、输出及来源摘要，可在核对仓库身份后复用。[连续 Issue 页核对](../../build/acceptance/cr24-0840/django-issue-r1/independent-check.json)

## 2026-11-24 Django 完整资源重建及十四仓台账

尝试在普通采集复用这两份完整资源后重采另外三类。身份复核和前五个 PR 响应成功，下一次响应传输不完整，终止运行并保留回执。[普通采集回执](../../build/acceptance/cr24-0840/django-tail-r1/result.json)

在新的隔离目录重建 Django。Commit 复用早前完整的普通采集，Issue 复用一次连续请求取得的 39 页。PR、Contributor、Release 分别取自 08:31 轮次从各自第一页开始连续取得的 36、4、1 页。重新核对查询、摘要、页链、窗口边界或终止页，保留每一资源原观察时间。五类数据完整证据分别来自各资源同次获取的响应。早前跨次续采的部分覆盖运行继续作为独立证据保存。[重建与实际响应索引](../../build/acceptance/cr24-0840/django-archive-complete/result.json)

组合结果的 5,904 条原始记录来自公开响应。试验按产品普通采集覆盖口径通过 24 个月和 216 个指标值的复算，临时 MySQL 8.4.11 逐月读回、五类原始文件重建及重复导入通过。临时库已移除，端口已释放。台账增至 **14 仓、336 个仓库月、20,695 条**，其中 Django 标明以实采资料离线重建。这项证据用于样本覆盖与本地处理，整批实际在线时效另测。[实库回执](../../build/acceptance/cr24-0840/mysql-complete/result.json) · [十四仓台账](../../build/acceptance/cr24-0840/ledger-14/result.json)

用相同干净源码读取这 14 仓的五类已存原始文件，合计 184,223,515 字节，输出到独立目录。完整的本地清洗、聚合及 12 个同月五维批次共 9.578 秒，其中评分及落盘 3.187 秒。12 个批次共 140 个可计算分数，另 28 处保持未知。336 个重算月与各自留存指标文件逐字节一致，84 个原始输入文件摘要一致。分月投影及其完整性复核另用 118.079 秒。计时范围为目前实际完成的 20,695 条及本地文件准备。[真实批量本地计时](../../build/acceptance/cr24-0840/time-real-14/result.json)

## 2026-11-24 十四仓历史基期敏感性验证

在原有 13 仓基期加入 Django 的 12 个月，基期从 156 扩至 168 个仓库月，仍覆盖 2024-11 至 2025-10。指标、AHP 权重、阈值和目标月保持相同。按新基期对 14 仓的 168 个目标月出分，独立核对 1,680 个子指标及各维与综合分。106 个综合分标记补零，其中 Django 的 12 个月均带标记。77 个原有输入文件摘要一致。[基期配置](../../build/acceptance/cp24-1515/trend-14-cohort-extension-r2/configuration.json) · [复算结果](../../build/acceptance/cp24-1515/trend-14-cohort-extension-r2/result.json)

对同一批 156 个既有目标月，9 项指标的截断或归一化边界发生变化。144 个综合分变化，绝对变化中位数为 0.896 分。7 个月发生等级变化，4 个月发生趋势分类变化，1 个月发生风险状态变化。最大绝对变化出现在 `jqlang/jq` 的 2026-07，综合分由 58.777 变为 52.412。两组基期摘要和配对分数分别留存，用于量化回溯基期样本选择的影响。[配对分数](../../build/acceptance/cp24-1515/trend-14-cohort-extension-r2/paired-score-changes.json)

## 2026-11-24 pandas 固定提交窗口核对

匿名公开接口确认 `pandas-dev/pandas` 的仓库编号为 `858127`，当时默认分支为 `main`。固定提交号 `8c7cd24e9e03ba800d1eafcf5da21c9f3ac2861d`。首轮提交页读取超时，保存身份与分支回执。后续分页按固定提交号、同一仓库及固定 UTC 窗口追踪。原始页的链接、行数、摘要、SHA 和提交者时间按页单独核对。[身份与分支回执](../../build/acceptance/cp24-1515/pandas-rest-1/result.json) · [GitHub 提交接口](https://docs.github.com/en/rest/commits/commits#list-commits)

独立 Git 下载两次遇传输中断，改为从已核对的小段逐次加深，到达完整父链后结束。固定提交可达 **39,935** 条，所有父提交都在本地图中。以提交者时间筛选 `2024-11-01T00:00:00Z` 至 `2026-11-01T00:00:00Z` 左闭右开窗，24 个月共 **4,029 条**，涉及 615 个 UTC 日期。[Git 参考回执](../../build/acceptance/cp24-1515/pandas-git-5/result.json) · [Git 提交遍历文档](https://git-scm.com/docs/git-rev-list)

匿名额度刷新后，从固定提交号的第一页重试，1 次仓库身份核对及 **41 个提交页**均成功。从额度查询到提交采集结束用 114.653 秒。窗口内 4,029 个 SHA 与 Git 父链逐条匹配，提交者时间零差异，页间零重复。用候选 `3ba0915` 的提交清洗函数再复算，24 个月的条数、SHA 和时点一致，4,004 条有 GitHub 作者登录名记录。[REST 采集回执](../../build/acceptance/cp24-1515/pandas-rest-2/result.json) · [两份来源逐条对比](../../build/acceptance/cp24-1515/check-3/result.json) · [正式清洗函数复算](../../build/acceptance/cp24-1515/pandas-commit-processing.json)

同一公开仓库的 Release 读完 2 页共 126 条，其中 16 条落在目标窗。Contributor 读完 5 页，共 414 条观察时点的快照记录。两项均核对响应摘要、续页、结束页、去重和输出。至此取得五类中的三类资料。Issue、PR 和整体分月入库待完成，完整仓库台账仍为 14。[补采回执](../../build/acceptance/cp24-1515/pandas-side-1/result.json) · [两类资源独立复核](../../build/acceptance/cp24-1515/pandas-side-1/independent-check.json)

用公开搜索接口按创建时间分别查询整窗和两个不重叠的年度分段。六次结果均无超时截断标记。整窗索引计数为 1,726 条 Issue 和 6,570 条 PR，两段之和各自与整窗一致。以当前索引估算，PR 的 6,570 条需要至少 66 个百条页，超过本轮观察到的一次匿名核心额度 60 次。搜索索引用于估算和后续身份核对，完整资源验收继续基于正式分页及独立证据。[索引查询回执](../../build/acceptance/cp24-1515/pandas-index-1/result.json) · [GitHub 搜索接口](https://docs.github.com/en/rest/search/search) · [按创建时间查询](https://docs.github.com/en/search-github/searching-on-github/searching-issues-and-pull-requests#search-by-when-an-issue-or-pull-request-was-created-or-last-updated)

用剩余额度开始正式 PR 列表，前两页的 200 个不同编号均晚于目标窗。独立核对创建顺序、请求参数、摘要和第 3 页链接。保留 3 次匿名额度，服务端记录的重置时点为 2026-11-24 16:56:46（北京时间）。下一轮复核首页与边界是否因新 PR 移动，以月度身份清单和正式响应逐条核对，之后判断长窗完整性。[PR 前缀与续页](../../build/acceptance/cp24-1515/pandas-pulls-1/independent-check.json)

## 2026-11-24 pandas 的 24 月 Issue 与 PR 身份清单

使用 GitHub 独立的公开搜索额度，串行获取每个 UTC 月两种资源的索引。103 次查询中 102 次成功、一次读取中断后同页重试，覆盖 48 个分项。经过 11 次搜索额度等待，总用时 745.817 秒。按原始响应摘要、链接、创建日期、仓库和节点编号独立重读，得到 1,726 条 Issue 和 6,570 条 PR。两类资源的月度加总均与之前两个年度分段和整窗计数相符。逐条编号和节点清单用于核对普通 PR 页。[原始采集回执](../../build/acceptance/ps24-1610/index-1/result.json) · [独立逐页校验](../../build/acceptance/ps24-1610/index-check-1/result.json) · [GitHub 额度分类](https://docs.github.com/en/rest/rate-limit/rate-limit)

用候选 `3ba0915` 的实际清洗和统计函数重算索引中的 1,726 条 Issue。其中 1,391 条的关闭时间落在目标窗。24 个月的新建数、关闭数、关闭时长中位数和样本数共 96 个指标值均与独立计算一致。此次分资源计算将未输入的资源指标保持为未知。另用已验收的 FastAPI 长窗做字段对照，普通 Issue 数据与本次两页索引的 121 个编号、节点及清洗字段完全一致。该对照记录支持核查真实来源字段，pandas 原始资源的整体分月入库继续验收。[pandas 指标复算](../../build/acceptance/ps24-1610/issue-processing-1/result.json) · [FastAPI 字段对照](../../build/acceptance/ps24-1610/fastapi-issue-index-1/result.json)

## 2026-11-24 pandas 普通 PR 跨轮覆盖

额度刷新后独立从第一页读取 50 个普通 PR 页，后续在原第 49 页重新接入并读取 22 页。两轮 200 条重叠 PR 的仓库、编号、节点、创建时间及其状态字段一致，重新看到上一轮末条，随后到达目标窗口下界。原始页保留各自观察时间。普通列表共 6,580 条窗口记录，包含索引中的全部 6,570 条。额外 10 条均通过各自的公开 PR 详情确认，另有 89 条的创建秒数在两种接口间不同，编号、节点和归属 UTC 月一致。使用普通列表的时点和字段，逐月核对新建、关闭、合并、合并率、合并样本和中位天数六项共 144 个值。验证范围覆盖本次跨轮保存的普通 PR 资料。[第一轮页回执](../../build/acceptance/ps24-1610/pulls-check-2/result.json) · [接续和详情](../../build/acceptance/ps24-1610/pulls-tail-1/result.json) · [原始文件及指标复核](../../build/acceptance/ps24-1610/pulls-joined-check-1/result.json)

三条分布于窗口早、中、晚期的 pandas 普通 Issue 详情与索引的清洗字段一致。应用现行创建时间升序的普通 Issue 前 16 页共 1,600 条，全部创建于窗口之前，最晚一条为 UTC 2021-07-03。按创建时间倒序的实际首个探针页有 100 条，创建日期为 UTC 2026-11-17 至 2026-11-24，晚于窗口上界。两种读取均已保存服务端续页链接。后续用倒序实际读取到窗口下界，继续检查 Issue 身份及覆盖。pandas 已复核 Commit、PR、Contributor 和 Release 四类，剩余普通 Issue 和整仓分月入库，固定长窗台账仍为 14 仓。[抽查记录](../../build/acceptance/ps24-1610/pulls-long-1/result.json) · [升序前缀独立核对](../../build/acceptance/ps24-1610/issues-check-1/result.json) · [倒序探针独立核对](../../build/acceptance/ps24-1610/issues-desc-check-1/result.json)

四类原始来源的 11,039 条数据已通过文件摘要及行数核对，并按当前窗口形成可复用的来源清单。保留普通 Issue 待补状态，待第五类资料完成后再启动整仓读回。[四类资料清单](../../build/acceptance/ps24-1610/pandas-evidence-bundle-1/result.json)

## 2026-11-24 Kubernetes 月度身份清单

同一固定窗口完成 24 个月 Issue 和 PR 的独立索引清单。第一轮在 160 次请求后保留完整的 40 个分项，第二轮用 25 次请求补齐余下八个分项。逐页核对得到 3,841 条 Issue 和 11,057 条 PR。完整月度加总与单独的两个年度计数以及整窗查询一致。普通资源的原始资料继续采集。[首轮回执](../../build/acceptance/ps24-1610/kubernetes-index/index-1/result.json) · [接续回执](../../build/acceptance/ps24-1610/kubernetes-index/index-2/result.json) · [独立分月核对](../../build/acceptance/ps24-1610/kubernetes-index/index-check-2/result.json)

## 2026-11-24 大仓 Git 提交参考与局部处理

用各公开仓库当时的默认分支精确提交号读取提交对象。独立从该提交走完整个父链，按提交者时间筛选相同的 UTC 窗口，并逐项比对时间清单与图摘要。此表记录固定分支的 Git 参考规模，完整仓库台账仍按五类资源、成绩与分月读回复核。

| 仓库 | 固定提交可达历史 | 目标 24 个月的提交 | 核对回执 |
| --- | ---: | ---: | --- |
| `home-assistant/core` | 125,316 | 37,564 | [回执](../../build/acceptance/ps24-1610/home-reference-check/result.json) |
| `microsoft/vscode` | 172,430 | 43,356 | [回执](../../build/acceptance/ps24-1610/vscode-reference-check/result.json) |
| `kubernetes/kubernetes` | 144,080 | 16,485 | [回执](../../build/acceptance/ps24-1610/kubernetes-reference-check/result.json) |
| `rust-lang/rust` | 349,727 | 68,865 | [回执](../../build/acceptance/ps24-1610/rust-reference-check/result.json) |
| `llvm/llvm-project` | 610,447 | 88,933 | [回执](../../build/acceptance/ps24-1610/llvm-reference-3-check/result.json) |

LLVM 的远端查询首次包含另一个以 `HEAD` 结尾的引用，脚本停止识别。修正为按返回的准确引用名读取后开始采集。从经核对的 159,744 条浅历史续取同一提交，最终完成全部可达父链。[首次回执](../../build/acceptance/ps24-1610/llvm-reference-1/result.json) · [同一提交续取](../../build/acceptance/ps24-1610/llvm-reference-3/result.json)

先用 Home Assistant、VS Code、Kubernetes、Rust 和 pandas 的 170,299 条真实 Git 时间记录试验，120 个仓库月的提交数及活跃开发天数均复算一致，用时 2.219 秒。加入 LLVM 后重新核对六仓完整数据，**259,232 条、144 个仓库月**的同项复算通过。读取清单、提交时间清洗及月聚合用 **3.391 秒**。工作负载仅含 Git 提交标识及时间，账号身份与其余资源保持未知。[五仓计时](../../build/acceptance/ps24-1610/git-commit-clock-bench-1/result.json) · [六仓计时](../../build/acceptance/ps24-1610/git-commit-clock-bench-2/result.json)

按本计划的百条分页，若六仓的这些提交全部从公开 REST 列表新采，逐仓向上取整至少需要 2,595 个提交数据页。仅这些页就相当于 44 个匿名核心额度窗口，整批在线性能继续按修订稿条件另行验证。[六仓页数计算](../../build/acceptance/ps24-1610/git-commit-clock-bench-2/result.json) · [GitHub 提交列表参数](https://docs.github.com/en/rest/commits/commits#list-commits)

## 2026-11-24 pandas 部分资料分层读回

使用 `3ba0915` 把四类已核对的 11,039 条公开记录在本地重编分页，另重放 16 个原有普通 Issue 页，其中 1,600 条记录均早于目标窗。应用生成分页检查点并逐条核对窗口内四类原始记录。24 个月均标记部分覆盖，计数保留未知。清洗与指标计算用 12.234 秒，本次重放无需联网。直接拼接清单的尝试未能生成合规的提交时间凭证，随后通过应用的分页入口生成凭证。复验移除分页凭证时当前校验拒绝该提交时间标记。[离线重放回执](../../build/acceptance/pw24-2045/pandas-replay-1/result.json) · [提交时间校验](../../build/acceptance/pw24-2045/commit-time-guard.json)

在临时 MySQL 8.4.11 重建五份原始文件的字节，读回 96 个清洗层的资源月分区、贡献者快照及 24 个指标月。Commit 4,029 条、PR 6,580 条、Contributor 414 条和 Release 16 条逐条匹配。24 个月的清洗层空 Issue 分区均保持部分覆盖和未知。重复导入确认内容相同，临时库与回环监听已清理，149 个输入文件摘要一致。此项验收覆盖部分资料的落盘和读回，完整五类台账继续为 14 仓。[三层读回回执](../../build/acceptance/pw24-2045/mysql-pandas-partial-2/result.json)

## 2026-11-24 pandas 普通 Issue 倒序实采

额度刷新后按创建时间倒序完成 55 个普通 Issue 页。从元信息请求到落盘停止耗时 207.505 秒。逐页核对 5,500 条记录、服务端所给的游标和原始响应摘要。按窗口筛出 693 条 Issue，编号、节点和 UTC 月与独立索引完全吻合。实际页链跨过 2026-01 至 2026-10 十个完整自然月，十个月均与索引逐条相配。窗口内的 4,359 条 PR 简要记录也与独立普通 PR 清单的编号、节点和 UTC 月吻合。对 693 条 Issue 做现有清洗字段的独立比较，其中 692 条十项字段一致，1 条的更新时间发生变化。[在线采集回执](../../build/acceptance/ps24-1610/issues-desc-2/result.json) · [独立核对](../../build/acceptance/pw24-2045/issues-audit-3/result.json)

最后一条记录的创建时间为 `2025-12-19T05:23:19Z`，窗口下界为 `2024-11-01T00:00:00Z`。本轮停止后匿名核心额度余 4，服务端记录下一次重置为北京时间 22:05:52。已核对第 54、55 页原始摘要和第 56 页的服务端续页，复采先从第 54 页重叠核对两页。索引还有 1,033 条 Issue 待与普通页核对。取得窗口下界并复核后，再执行完整五类的整仓处理和分月读回。[续采位置与输入](../../build/acceptance/pw24-2045/issue-tail-inputs.json)

随后复核额度余额为 3。从第 54 页续采，200 条重叠记录的编号、节点、创建时间和状态字段一致。第 56 页新增 23 条 Issue 和 77 条 PR 简要记录，全部与各自独立来源吻合。合并页链已核对至 `2025-12-11T04:24:14Z`，累计 716 条窗口 Issue，已完整跨过的月份仍为 2026-01 至 2026-10。匿名核心额度到达 0，续采入口更新为第 55 页，再经第 56 页进入新的第 57 页。普通 Issue 窗口下界及整仓读回待验。[本轮实采回执](../../build/acceptance/ta24-2114/issues-tail-probe-2/result.json) · [续采入口与独立核对](../../build/acceptance/ta24-2114/issues-tail-audit-1/result.json) · [全部 56 页重验](../../build/acceptance/ta24-2114/issue-joined-probe-check-1/result.json)

## 2026-11-24 十四仓二十四月同月权重对照

使用完整台账的 14 仓和 2024-11 至 2026-10 的 24 个自然月，沿用五维十项指标和允许补零并保留标记的规则。每月按当月 14 仓拟合标准化边界，使用正式敏感性命令对照 AHP、等权和十种单维 ±0.05 扰动。独立复算 3,360 个子指标值与 4,032 个「仓库月 × 方案」结果，涵盖综合分、等级、并列排名和缺失。62 个输入文件摘要一致。[冻结输入](../../build/acceptance/pw24-2045/weight-comparison-14-24-1/frozen-inputs.json) · [逐月与逐方案汇总](../../build/acceptance/pw24-2045/weight-comparison-14-24-1/result.json)

| 项目 | 结果 |
| --- | ---: |
| 可评分的仓库月 | 280 |
| 其中至少一维标记补零 | 175 |
| 保留未知的仓库月 | 56 |
| 等权相较 AHP 发生名次变化 | 138 |
| 等权相较 AHP 发生等级变化 | 48 |
| 单维扰动的名次变化范围 | 每方案 53–101 个仓库月 |
| 单维扰动的等级变化范围 | 每方案 6–20 个仓库月 |

2024-11、2025-01、2025-12 和 2026-01 四个月的提交作者留存率，经当月截断后参考上下界均为零。这四个批次的贡献者维度和综合分保留未知。该结果用于论文中解释标准化边界和权重影响，独立评价仍待收集。[逐月原始结果示例](../../build/acceptance/pw24-2045/weight-comparison-14-24-1/2025-12-evaluation.json)

## 2026-11-24 Home Assistant 公开索引规模

对 `home-assistant/core` 的相同 24 个月分别查询整窗和两个不重叠年度。六份独立公开响应的查询参数、仓库、摘要及窗口均核对。整窗为 22,345 条 Issue 和 37,565 条 PR，两年度合计分别一致。观察值用于估算采集量及为普通分页准备身份对照，普通原始来源及整仓读回继续实测。[独立计数复核](../../build/acceptance/ta24-2114/home-index/overview-check.json)

本轮公开搜索共 241 次请求，在普通额度刷新前停止发起新查询。独立逐页重读 2026-05 至 2026-10 的 12 个已完成分项，核对页序、编号、节点、分段和归属 UTC 月，得到 5,921 条 Issue 和 14,188 条 PR 身份。其余 18 个月的月度身份清单和五类普通资料继续按计划采集。[采集回执](../../build/acceptance/ta24-2114/home-index/index-1/result.json) · [分月身份核对](../../build/acceptance/ta24-2114/home-index/index-check-1/result.json)

## 2026-11-24 pandas 完整窗口与整仓读回

次轮从服务端第 55 页重进，复核第 55、56 页的 200 条重叠记录及状态，再获取第 57 至 88 页。此次共 34 个普通 Issue 页，新增 1,010 条目标窗 Issue，跨过 2024-11-01 下界。独立重读合并后的 88 页共 8,800 条原始记录。窗口内 1,726 条 Issue 的编号、节点和 UTC 月全部与索引匹配，覆盖全部 24 个目标月。已对照的 6,570 条 PR 简要记录与完整普通 PR 清单相配，其余 10 条已在此前通过各自正式详情确认。1,726 条 Issue 的同项字段比较中，仅一条的更新时间有变化。[接续请求](../../build/acceptance/ta24-2114/issues-tail-full-1/result.json) · [完整页链核对](../../build/acceptance/ta24-2114/issue-joined-full-check-1/result.json)

使用 `3ba0915` 和各类已逐一核验的公开响应离线重建。共 Commit 4,029、Issue 1,726、PR 6,580、Contributor 414、Release 16，合计 12,765 条窗口资料。Release 时间历史另重放该端点的全部 126 条观察记录，保留窗口前的已发布时点。从程序重建、清洗、指标到逐月核对用时 6.719 秒，八项共 192 个值从原始数据独立复算一致。[Release 历史](../../build/acceptance/ta24-2114/pandas-release-history-check.json) · [完整窗口重建](../../build/acceptance/ta24-2114/pandas-window-rebuilt-1/result.json)

临时 MySQL 8.4.11 导入五类原始数据，逐字节重建原文件，读回 96 个清洗层月分区、贡献者快照和 24 个完整覆盖的指标月。重复导入保留同一运行，临时实例已移除且端口释放，15 个来源文件摘要一致。此后固定真实样本台账达到 **15/20 仓、360 个仓库月、33,460 条**，分别记录在线取得的来源和离线重建方式。固定名单全量在线时效另测。[实库读回](../../build/acceptance/ta24-2114/mysql-pandas-complete-1/result.json) · [十五仓台账](../../build/acceptance/ta24-2114/ledger-15/result.json)

## 2026-11-25 Home Assistant 普通来源实测

两轮确认 `home-assistant/core` 的公开身份为 `12888993`，默认分支为 `dev`。首次五页发布资料的 500 条记录已独立核对，其中 318 条发布时点落在窗口内。第二轮从首个服务端链接连续核对十页，仍为同样的 318 条窗口记录，历史轮次的 500 条编号和主要发布字段一致。服务端提供第 11 页续页，该页两次实测均返回 422，明确限制只提供前 1,000 条。保留原始响应、共享记录核对和错误回执，发布完整性继续标记为部分。[前五页核对](../../build/acceptance/ta24-2114/home-ordinary-1/independent-check.json) · [十页原文核对](../../build/acceptance/ta24-2114/home-side-audit-1/result.json) · [服务端回执](../../build/acceptance/ta24-2114/home-side-complete-1/pagination-diagnostic.json) · [GitHub 发布接口说明](https://docs.github.com/en/rest/releases/releases#list-releases)

独立访问同一公开仓库的贡献者默认列表。续页从首页到第五页耗尽，431 条记录的编号、对应响应摘要和 JSONL 逐条核对通过，保存为一次公开贡献者快照。[在线观察](../../build/acceptance/ta24-2114/home-contributors-1/result.json) · [快照核对](../../build/acceptance/ta24-2114/home-contributors-audit-1/result.json)

使用先前独立核验的固定默认分支提交 `26ac8a537bc6b693c74382604a93f626c563467b` 采集提交原文。将超过 1,000 条的月份分为不重叠的 UTC 小窗，以提交者时间对齐已核验的 Git 父链。2025-08 至 2025-11 已连续完成四个月，7 个小窗共 50 个正式数据页。2025-09 末段的余额到达本次预算后，另取服务端提供的第 7 页，确认它为空且无续页。独立逐页复核与 Git 摘要相符，四个月为 991、1,200、1,314 和 1,164 条，合计 **4,669 条**，完整五类真实台账保持 15 仓。[8–9 月采集](../../build/acceptance/ta24-2114/home-commit-months-1/result.json) · [末页保存](../../build/acceptance/ta24-2114/home-commit-months-tail-1/result.json) · [10–11 月采集](../../build/acceptance/ta24-2114/home-commit-months-2/result.json) · [四个月独立核对](../../build/acceptance/ta24-2114/home-commit-months-audit-1/result.json)

## 2026-11-25 发布可见范围及分段数据入库

GitHub 官方发布网页按创建年份加 `draft:false` 分区，另查询 2013 年之前和 2027 年起的边界。逐个查询跟随网页续页至末页，保存 176 页 HTML。用独立解析器复核每页摘要、查询、页链和发布标签，核对到 1,670 个公开可见发布。REST 已取得的 1,000 个标签全部存在于网页观测中，发布时间逐秒一致。目标窗两处的 318 个标签完全一致，窗口前最近两次发布时间也一致。按两处观测分别复算，24 个月的发布数、月末距最近发布天数、最近两次发布间隔一致。产品的普通发布列表仍受第 11 页边界限制，网页证据用于独立研究复核。[GitHub 发布搜索说明](https://docs.github.com/en/repositories/releasing-projects-on-github/searching-a-repositorys-releases) · [独立逐页核对](../../build/acceptance/ha25-1353/release-search-reconciliation-full.json) · [24 个月发布时间复算](../../build/acceptance/ha25-1353/release-timing-comparison.json)

使用 2025-08 至 2025-11 已核验的 4,669 条真实提交、431 条贡献者快照和 47 条窗口内发布做隔离后台诊断。793 条记录的提交者日期与作者日期不同，其中 41 条落在不同月份。当前程序在生成清洗目录前拒绝带明确提交者时间的 GitHub 混合覆盖输入。临时只在测试进程中允许该字段后，4,669 条提交时间及四个月提交数逐一匹配，Issue、PR 和发布的合计指标保持未知。随后的正式分月入库准备仍拒绝这个混合来源。现行 GitHub v2 读回仅接受所有资源保持部分覆盖的页续传来源。实验止于本地入库预检。[诊断回执](../../build/acceptance/ha25-1353/home-mixed-diagnostic/result.json) · [入库拒绝原因](../../build/acceptance/ha25-1353/home-mixed-diagnostic/projection-debug/traceback.txt)

## 2026-11-25 pandas 搜索与普通接口指标对照

独立重读 24 个月的已核验公开搜索页与普通接口原始数据，1,726 条 Issue 和 6,570 条 PR 的仓库内编号及节点相符。普通接口另有 10 条已关闭 PR。89 条共同 PR 在搜索结果中的创建时间比普通接口晚 1 秒，均未跨月。用程序相同的舍入规则复算，24 个月的四项 Issue 指标全部一致，PR 创建数、关闭数和合并率各 19 个月一致，合并数为 20 个月一致，合并耗时中位数为 22 个月一致。分月搜索仍作为身份和数量对照，PR 原始资料及月度值沿用普通接口。[指标对照回执](../../build/acceptance/ha25-1353/search-ordinary-pandas-comparison-v2.json) · [GitHub 搜索接口](https://docs.github.com/en/rest/search/search#search-issues-and-pull-requests)

## 2026-11-25 十五仓权重与历史基期复算

纳入已完成长窗实库读回的 pandas 后，用 2024-11 至 2026-10 的 24 个月和 15 仓做同月权重对照。沿用五维各两项指标、维度内等权和补零标记。独立核对 3,600 个子指标值和 4,320 个「仓库月 × 方案」结果，65 个输入文件摘要一致。300 个可评分仓库月中有 187 个包含带标记的补零。其余 60 个来自四个当月参考边界相同的批次。等权使 165 个仓库月的名次变化、56 个仓库月的等级变化。十种单维扰动分别使 28–97 个仓库月名次变化、8–27 个等级变化。[同月权重清单与回执](../../build/acceptance/ha25-1353/weights-15-24/result.json)

固定基期在原有 168 个历史仓库月中加入 pandas 同一训练窗的 12 个月。沿用 2024-11 至 2025-10 拟合、2025-11 至 2026-10 回溯，以及相同指标、AHP 权重和阈值。180 个目标分及 1,800 个子指标独立复算一致，115 个目标分包含带标记的补零。对 168 个原有仓库月，156 个分数变化，变化绝对值中位数为 0.745 分。10 个改变等级，5 个改变趋势分类，4 个改变风险状态。81 个输入文件摘要一致。两套权重与回溯结果用于描述历史样本内的敏感性，独立盲评仍待取得实际答复。[固定基期与复算回执](../../build/acceptance/ha25-1353/trend-15-cohort/result.json) · [168 组配对](../../build/acceptance/ha25-1353/trend-15-cohort/paired-score-changes.json)

## 2026-11-25 其余四仓发布网页预检

在 Kubernetes、VS Code、Rust 和 LLVM 的官方发布网页核对公开仓库编号。跟随 2024、2025 和 2026 三个创建年份的续页，分别保存 20、15、6、9 页。按发布时点截取目标窗，分别观察到 125、104、26、47 个发布。未筛选首页显示这四仓的页数均低于 Home Assistant 的 100 页边界。依次使用普通 REST 页耗尽复核实际发布完整性和版本时点，随后验证分月读回。[网页预检及仓库编号](../../build/acceptance/ha25-1353/release-preflight-four/result.json)

## 2026-11-25 Home Assistant 提交续采与搜索复核

普通 REST 匿名额度刷新后发出 56 次请求，其中 1 次确认公开仓库身份，55 次读取提交页。继续从同一个固定分支提交核对全部记录。2025-12、2026-01 和 2026-02 的 6 个不重叠小窗全部耗尽，分别复核 1,379、1,024、1,524 条，新增 **3,927 条**。连同前一批，2025-08 至 2026-02 的 **7 个完整月、8,596 条**普通提交均与 Git 摘要和 UTC 提交者时间逐条一致。[普通采集回执](../../build/acceptance/ha25-1353/home-commit-dec-mar/result.json) · [独立逐页复核](../../build/acceptance/ha25-1353/home-commit-dec-mar-audit/result.json)

2026-03 的第一段已耗尽，核对到 811 条。后半段已取得 4 页、400 条，仍有服务端第 5 页续链。3 月累计观察 1,211 条，整月保持部分覆盖。最后响应的普通额度余额为 4，后续继续核对第 4 页重叠及第 5 页起的真实响应。[三月保存位置](../../build/acceptance/ha25-1353/home-commit-dec-mar-audit/result.json)

公开搜索共四批、709 次请求。对 24 个月的 48 个分项独立重读，逐页核对摘要、边界、仓库内编号和节点。窗口内 **22,345 条 Issue、37,565 条 PR**，59,910 条身份互不重复。全窗及两个 12 个月分段的计数，与先前六次独立总量查询一致。使用该清单核对后续普通 Issue、PR 页的身份和缺项。普通资料的完整采集及整仓实库验证继续按固定范围推进。[最后两个月采集](../../build/acceptance/ta24-2114/home-index/index-4/result.json) · [全部 24 月独立复核](../../build/acceptance/ha25-1353/home-index-final-check/result.json)

## 2026-11-25 Home Assistant 两轮续采与分段入库复验

两轮各发出 56 次普通 REST 请求。分别重读 2026-03 后半段第 4 页和 06 后半段第 6 页，确认与原响应的提交 SHA、提交者时间、顺序和续页链接一致。每轮都重新核对公开仓库编号、路径和默认分支。独立重读保存的页链和固定 Git 父链，2026-03 至 08 依次核验 1,623、1,550、1,701、1,773、1,589、2,235 条。新增 **10,471 条**完整月资料。2025-08 至 2026-08 的 **13 个完整月共 19,067 条**。首次排队过程曾有一次重复启动，因输出目录已存在退出。用于下列结论的两轮归档均有独立逐页回执。[3–5 月页链](../../build/acceptance/sg25-1459/online/audit-result.json) · [6–8 月页链](../../build/acceptance/sg25-1459/online-late/audit-result.json)

2026-09 前段 874 条已到末页，后段复核 200 条，应有 875 条。后段从第 2 页重叠核对，再跟随服务端第 3 页链接。最后一轮余额 4，响应记录的下一次额度刷新为北京时间 20:12:13。按同一 Git 参考将 2026-10 的 4,555 条分为五窗，计划在实际额度允许时连同 9 月后续请求验证，预估含身份及重叠核对共 55 次请求。[9 月续采位置](../../build/acceptance/sg25-1459/online-late/result.json) · [10 月分窗](../../build/acceptance/sg25-1459/next-commit-windows.json)

以 `eee0c15` 为基线的隔离候选用固定分支、连续窗口、真实分页归档与提交清单逐页重建。真实 GitHub 响应的一个整百页同时标示 `last=6` 和 `next=7`，候选在验证第 7 页确实为空且无续页后接受结束。3 月的月度归档与分页回放排序不同，核对每条原文完全一致后，候选输入按小窗顺序与各窗的原始分页顺序生成。用七个月及十个月先验输入后，扩大到 **202 页、13 个月和 19,067 条**。清洗和月指标沿 UTC 提交者日期保存，202 条若按作者日期会分到不同月份。Issue、PR、Release 和 Contributor 保留部分或不可用标记。清洗后成果可由现有读取入口打开，逐月复算等于独立 Git 参考。[基线拒绝回执](../../build/acceptance/sg25-1459/mixed/baseline-rejection.txt) · [十三个月实测](../../build/acceptance/sg25-1459/m13/v/result.json) · [候选源码差异](../../build/acceptance/sg25-1459/segmented-backend-r2.patch)

在临时 MySQL 8.4.11 逐字节重建五个原始资源文件，读回 13 个原始提交月、清洗提交月和指标月，校验 19,067 条提交时间，所有指标月保留部分覆盖。重复导入同一运行返回原状，219 个输入文件摘要一致，实例已移除并释放端口。另通过现有后台归档命令导出、预览、恢复和重复导入，在目标工作区读回同一运行，摘要、指标、活跃天数文件和基线评分文件逐字节一致。206 项定向检查通过，1 项因环境无法创建符号链接跳过，8 个缺页、覆盖或日期改变的夹具按预期拒绝。首次自动回归缺少隔离副本的原有模型配置，补齐同版本配置后复验。[MySQL 读回](../../build/acceptance/sg25-1459/mysql-segments/result.json) · [后台归档恢复](../../build/acceptance/sg25-1459/bk/result.json) · [定向回归](../../build/acceptance/sg25-1459/candidate-targeted-final.log) · [八种拒绝条件](../../build/acceptance/sg25-1459/negative-r2/result.json)

候选的摘要核验范围是本地资料完整性。实际来源证据沿用独立保存的公开响应和 Git 父链回执。首次导入旧实验脚本时更新了 8 个编译缓存，后续进程已禁写字节码。431 条贡献者快照虽已独立核对，该候选仍保留部分覆盖，待验证同一运行提交证明与其他资源的独立证明。固定名单的整仓验收仍为 15/20。后续继续验证正式采集入口产生分段证明、完整 Issue 和 PR 原文、发布完整性、大文件容量以及 Windows 原生保存重开。[候选源码摘要](../../build/acceptance/sg25-1459/candidate-source-r2.json) · [完整对齐计划](../plans/proposal_remaining_alignment_2026-11-06.md)

## 2026-11-25 Home Assistant 贡献者快照联合复验

使用同一公开仓库编号 `12888993` 的保存响应，在隔离候选联合处理 2025-08 至 2026-08 的 19,067 条普通提交和 431 条默认贡献者快照。独立核对五个贡献者响应的原始摘要、续页、账号和服务器日期。五页的 UTC 日期从 05:43:47 到 05:43:54，使用末页日期作为快照观察时间。`contributions` 字段合计 108,847，属于该次端点快照。清洗行单独保存快照时间，13 个提交月的计数不变，月度活跃贡献者、Issue、PR 和发布指标仍保留未知。贡献者资源的快照覆盖完整，整次运行仍为部分覆盖。[独立贡献者来源](../../build/acceptance/ta24-2114/home-contributors-audit-1/result.json) · [联合清洗和指标验收](../../build/acceptance/sc25-1930/v2/result.json)

临时 MySQL 8.4.11 读回 13 个月的原始、清洗和指标分区，以及原始和清洗两份贡献者快照。再次导入沿用原记录，实例和端口均已释出。现有后台归档命令创建、预览并恢复资料后，四个成果文件的字节一致，重复恢复沿用原记录。隔离 FastAPI 的文件模式下，会话通过后可读摘要、指标、覆盖和健康分。数据库存储接口的两层快照读回已实测，数据库模式下的应用详情路由仍返回 501，需要在正式链路验证接入。[实库回执](../../build/acceptance/sc25-1930/mysql-r2/result.json) · [归档回执](../../build/acceptance/sc25-1930/bk2/result.json) · [应用后台接口回执](../../build/acceptance/sc25-1930/control2/result.json)

在另一隔离工作区通过现有离线批量入口重跑已准备的带证明原始资料。清洗、指标和三个现有健康分模型均完成。实际月度指标与直接处理的文件逐字节一致。命令按既有约定返回部分采集退出码 `1`，成果可读。该入口需要先准备经过核验的分段原文和清单，正式在线任务仍待支持生成这些材料。[离线批量入口回执](../../build/acceptance/sc25-1930/existing-batch-r2/result.json)

13 种错误输入按预期拒绝，包括跨仓、缺页、原文变化、重复账号、末页日期倒退、同时改动两处清单里的快照时间、缺证明却标记资源完整，以及修改清洗行的快照时间。另在原始文件通过核验后立即更换文件，清洗仍使用刚核验的 431 条，之后独立执行的分区拒绝已变更的原文。上轮无快照证明的实际 13 个月样本仍能重算，贡献者覆盖和快照计数保持原状。用源码补丁从 `23c27a8` 独立重建，137 个源码文件的标准化摘要与测试候选一致。本轮程序改动仍在隔离候选。[拒绝及旧来源复验](../../build/acceptance/sc25-1930/negative3/result.json) · [核验后文件变动复验](../../build/acceptance/sc25-1930/snapshot-race-r2/result.json) · [候选源码补丁](../../build/acceptance/sc25-1930/segmented-contributor-r2.patch) · [源码重建回执](../../build/acceptance/sc25-1930/patch-replay/result.json)

12 组定向回归共 296 项通过，1 项因当前环境无法创建符号链接跳过。完整 Git 提交图在隔离目录由同一固定分支重新读取，图和时间清单的摘要均与此前证据一致。2024-11 至 2025-07 的九个月参考计数共 12,193 条，已排成三批互不重叠的小窗，每批预计在普通匿名满额内完成。该数字来自 Git 参考，后续仍需普通响应逐页验收。使用早期真实回执验证新的核对脚本，完整的 2025-08 共 991 条，尚有续页的 2025-09 保留部分。[定向回归](../../build/acceptance/sc25-1930/targeted-r2b.log) · [九个月分窗](../../build/acceptance/sc25-1930/home-early-plan.json) · [真实回执重放](../../build/acceptance/sc25-1930/early-audit-replay/audit-result.json)

## 2026-11-25 Rust 月度搜索清单首批

匿名公开搜索达到本轮 240 次请求上限。独立重读响应摘要、续页链接、月份和资源类型，2025-08 至 2026-10 的 15 个完整月共完成 30 个分项，含 5,569 条 Issue 与 14,785 条 PR，20,354 个身份互不重复。继续补 2024-11 至 2025-07 的 18 个分项，再与既有全窗和年度查询核对。搜索清单用于校对普通接口的身份和查漏。普通原文和五类实库验收仍待完成。[搜索采集回执](../../build/acceptance/sc25-1930/rust-index/index-1/result.json) · [独立核对](../../build/acceptance/sc25-1930/rust-index/index-check-1/result.json)

## 2026-11-25 Home Assistant 九月和十月普通提交续采

北京时间 20:12 刷新后实测普通额度为 60。使用 55 次请求，重新确认仓库身份和 9 月后窗第 2 页重叠，续到该窗末页。2026-09 的两段完整内容共 1,749 条。2026-10 五个分段均到末页，共 4,555 条。新增长窗普通提交 **6,304 条**，2025-08 至 2026-10 的 **15 个完整月共 25,371 条**。按固定 Git 提交 SHA 和 UTC 提交者时间逐条独立核验，按月文件摘要复核一致。本批核验首次加载了旧批次代码，修正入口后离线复核通过。最后普通额度余额为 5，最后响应的刷新时间为北京时间 21:12:17。下一普通批次从 2025-07 及更早月份接续。[在线响应](../../build/acceptance/sg25-1459/online-fall/result.json) · [独立核对](../../build/acceptance/sg25-1459/online-fall/audit-result.json) · [前九个月计划](../../build/acceptance/sc25-1930/home-early-plan.json)

隔离候选重放 266 个普通提交页与五个贡献者页。15 个月的原始、清洗、指标及两份贡献者快照在临时 MySQL 8.4.11 读回，连同重复导入的复验耗时 51.469 秒，实例和端口已释放。ZIP 恢复后四个成果文件字节一致。另一次使用现有离线批量入口重算，核对 279 个输入文件摘要及逐月指标文件。文件模式应用接口读回摘要、月度指标、覆盖和健康分，数据库模式应用详情仍返回 501。整次采集保持部分覆盖。[本地重建](../../build/acceptance/sc25-1930/fall-local/result.json) · [实库回执](../../build/acceptance/sc25-1930/fall-mysql/result.json) · [ZIP 恢复](../../build/acceptance/sc25-1930/fall-zip/result.json) · [离线批量入口](../../build/acceptance/sc25-1930/fall-batch/result.json) · [后台详情](../../build/acceptance/sc25-1930/fall-control/result.json)

15 个提交月分别按允许和禁止补零尝试进入修订稿的五维评分。30 次均因其他必需来源覆盖不足而被评分入口拦截。补零配置适用于已达验收覆盖的来源内缺失值。下一批普通提交已在独立后台会话排队，预定北京时间 21:12:20 起重新探测真实余额。[五维覆盖门槛回执](../../build/acceptance/sc25-1930/partial-proposal-gate/result.json) · [后台排队状态](../../build/acceptance/sc25-1930/queue-early-b1.json)

## 2026-11-25 Rust 月度搜索清单 24 月复验

续采补齐 16 个分项后，2024-11 的 PR 搜索第 3 页出现创建日期倒序。以 11 月 10 日 12:00 UTC 分窗时，后窗实际返回的 #132833 仍带该日 05:50:30 UTC。原始异常响应均保留。最终对该月的 Issue 和 PR 分别按创建日期升序及降序完成四条独立页链，逐页核对范围、续页、摘要和唯一身份，两个方向的月份内记录完全一致。11 月共 445 条 Issue 与 808 条 PR。[原倒序响应回执](../../build/acceptance/sc25-1930/rust-index/index-2/result.json) · [跨小窗响应回执](../../build/acceptance/sc25-1930/rust-index/index-3/result.json) · [双向采集](../../build/acceptance/sc25-1930/rust-index/index-4/result.json)

四批合计 398 次公开搜索请求。24 个完整 UTC 月的 48 个分项全部核对完成，共 **9,471 条 Issue、23,087 条 PR**，32,558 个唯一身份。两类全窗及两个年度分段的总量均与独立总量查询一致。后续继续以普通接口获取可入库原文，使用搜索清单查漏。另探测普通发布额度，本次余额不足以开始双页复验。[全部 24 月核对](../../build/acceptance/sc25-1930/rust-index/final-check/result.json) · [普通发布额度回执](../../build/acceptance/sc25-1930/rust-releases/result.json)
