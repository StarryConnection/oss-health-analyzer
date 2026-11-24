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
