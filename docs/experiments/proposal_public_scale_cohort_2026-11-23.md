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
