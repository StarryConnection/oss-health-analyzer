# 双仓真实 24 月采集与容量复验 · 2026-11-22

以 `571bcc396657cdf6e54a3b4a22a5a98f7f610c4d` 的干净源码后台运行。采集窗口为 `[2024-11-01T00:00:00Z, 2026-11-01T00:00:00Z)`。在独立目录串行使用正式 `RepositoryCollector` 和匿名 GitHub REST 客户端。每页 100 条、单资源上限 16 页，总请求预算 49 次并保留额度余量。两仓耗尽本轮预算，候选 `jqlang/jq` 保留为未开始。[采集范围与逐仓回执](../../build/acceptance/scale22/history/capture.json)

## 公开数据及分页

| 仓库 | 提交 | Issue | PR | 贡献者快照 | Release | 原始行数 | 请求 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `BurntSushi/ripgrep` | 233 | 211 | 347 | 446 | 3 | 1,240 | 21 |
| `junegunn/fzf` | 816 | 446 | 275 | 314 | 35 | 1,886 | 28 |
| 合计 | 1,049 | 657 | 622 | 760 | 38 | 3,126 | 49 |

49 次请求均成功，含两个公开仓库身份核对。五类资源响应返回 4,323 条记录，应用按窗口和种类写入 3,126 条。其中 2,366 条是四类时间记录，760 条贡献者记录是采集时快照。每页记录的标识和日期摘要与实际落盘队列的独立筛选一致。最后一页没有后续链接，或已验证确实沿排序越过请求的 UTC 边界。未观察到重复的资源编号。单页证据仅留标识、时间和类型，保留普通 Issue/PR 的创建队列语义以及采集可见范围。[ripgrep 请求](../../build/acceptance/scale22/history/burntsushi__ripgrep-requests.json) · [fzf 请求](../../build/acceptance/scale22/history/junegunn__fzf-requests.json) · [独立核对](../../build/acceptance/scale22/history-verified.json)

本次实验按作者时间优先划分提交月份。`ripgrep` 的响应中有 84 条提交的作者月和提交者月不同，21 条的提交者时间在窗口内但作者时间在窗口外，正好对应原始采集筛除的 21 条。保守的扩展指标将该仓 24 个月的平均提交间隔和作者留存标为覆盖不足。`fzf` 有 27 条提交归月不同，两种时间均落在采集窗口。两仓的基础月份覆盖均得到 `full`，提交的扩展指标仍各自核对可用状态。[日期对照](../../build/acceptance/scale22/scoring/result.json) · [基础覆盖及来源](../../build/acceptance/scale22/history-verified.json) · [后续提交时间复验](proposal_monthly_increment_2026-11-23.md#普通-github-提交时间复验)

## 分段耗时与按月读回

| 仓库 | 匿名采集与原始落盘 | 清洗、聚合、评分及三层月投影 | MySQL 首次入库 | MySQL 逐月及原始重建核对 |
| --- | ---: | ---: | ---: | ---: |
| `ripgrep` | 53.872 秒 | 2.572 秒 | 12.451 秒 | 7.591 秒 |
| `fzf` | 71.714 秒 | 3.455 秒 | 15.594 秒 | 9.127 秒 |
| 合计 | 125.586 秒 | 6.028 秒 | 28.045 秒 | 16.717 秒 |

本地对 48 个仓库月逐项重算提交、Issue 开和关、PR 开和关及合并、发版和活跃贡献者共 384 个值，并读回同月指标。普通基线及校准模型成功产出，原始月投影能重建全部五类字节。首次独立本地核对总耗时 4.585 秒，独立于上述生产处理时间。临时 MySQL 8.4.11 的 48 个月完整指标和覆盖与本地一致，两仓各五类原始文件逐字节重建。添加第二仓后，第一仓首尾月读回一致。相同运行的重复导入返回 `unchanged`，运行登记总数仍为 2。39 个输入及关键源码文件摘要一致。测试容器退出 `0`，容器移除且回环端口可重新绑定。[本地逐月结果](../../build/acceptance/scale22/history-verified.json) · [数据库复验](../../build/acceptance/scale22/db/result.json)

## 五维评分与同月权重对照

用 2024-11 至 2025-10 两仓 24 个历史仓库月拟合一组回溯基期，指标为提交数、创建队列内关闭的 Issue 数、创建队列内合并的 PR 数、活跃贡献者数及月末距最近发布天数。两个项目用同一冻结摘要复算 2025-11 至 2026-10，24 个目标分均可重算且无补零。历史资料实际采集时点晚于基期截止，记录为回溯试验。[冻结基期](../../build/acceptance/scale22/scoring/history-basis.json) · [复算结果](../../build/acceptance/scale22/scoring/result.json)

另外按当月批次重新归一化并对同组项目运行 AHP、等权、逐维 ±0.05 共 12 个方案。12 批次均可评分。等权使 `fzf` 在 2026-06 从 57.05 分的「一般」变为 62.81 分的「健康」。本样本的比较排名一致。变更只反映这两仓、所选指标及冻结历史基期的实际观测，独立人工验证待完成。[6 月对照](../../build/acceptance/scale22/scoring/2026-06-sensitivity.json)

## 规模边界

本轮实测为两仓、各 24 个月。分阶段相加用于观察本机负载，数据库读回和正式采集分别计时。修订稿估算约 12 万条提交，按 GitHub 每页最多 100 条计算，仅提交就至少需要 1,200 个数据页。单一匿名来源每小时 60 次请求，至少需动用 20 个完整额度窗口，还需考虑 Issue、PR、贡献者、Release、仓库识别及额外分页。扩大真实模型研究与端到端样本仍按当前计划推进。[GitHub 提交分页](https://docs.github.com/en/rest/commits/commits#list-commits) · [GitHub 匿名额度说明](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api#primary-rate-limit-for-unauthenticated-users) · [当前对齐计划](../plans/proposal_remaining_alignment_2026-11-06.md)
