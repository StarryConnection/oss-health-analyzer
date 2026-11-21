# 双仓真实历史基期与评分试点

## 样本和覆盖

先核对本地 34 个仓库原始运行和 7 份批次清单。15 个标准化运行均能对应原始运行。旧清单记录请求数及写入数，缺少分页终止、覆盖范围及仓库身份等证据。旧 GitHub 原始文件在写入前已按作者时间（缺失时回退提交者时间）及相关资源的窗口规则筛选，现有文件缺少被筛去的窗口外记录。已有资料库约 230 个运行月的覆盖因此仍为未知。[已有成果只读盘点](../../build/acceptance/rp21/research-preflight/coverage-inventory.json)

在全新工作区采集公开 GitHub 仓库 `sharkdp/hexyl` 和 `chmln/sd`。窗口为 UTC 2025-01-01 至 2026-11-01，终点不含。13 次匿名 GET 均返回 HTTP 200，保留仓库数字 ID、观察时点、分页链接和响应摘要。两个 PR 列表按创建时间倒序达到窗口起点而停止，其余资源读到末页。后者 Issue 共有两页。通过常规采集、标准化及指标链路，范围为采集时 API 可见记录。[实际请求审计](../../build/acceptance/al22/pilot/http-audit.jsonl) · [链路回执](../../build/acceptance/al22/pilot/results.json)

| 仓库 | 提交 | Issue | PR | 贡献者快照 | Release |
| --- | ---: | ---: | ---: | ---: | ---: |
| `sharkdp/hexyl` | 25 | 17 | 47 | 57 | 1 |
| `chmln/sd` | 15 | 24 | 23 | 34 | 1 |

上表为窗口筛选后的原始文件行数。贡献者使用读取时点的运行快照。Issue 和 PR 计数采用窗口内创建队列；本次试点未采集额外的 Issue 历史事件及评论。Release 历史另有完整遍历及摘要，可查看早于当月的最近发布时点。

## 复算与对照

`chmln/sd` 的 2025-01 源成果没有落盘的月指标行。使用两仓相同的 2025-02 至 2025-12，每仓 11 月、共 22 个历史仓库月。首次 `release_count` 方案在历史样本中上下界相同，两个目标运行均无法计算综合分。保留首次结果。探索性替代采用 `days_since_latest_release`，数值越低得分越高，其余指标继续使用提交数、活跃开发天数、当月新建 Issue、当月新建 PR 和合并 PR、活跃贡献者数。没有以缺行构造样本，历史拟合没有缺失或负值补零。[初次结果](../../build/acceptance/al22/pilot/basis.json) · [同月范围配置](../../build/acceptance/al22/pilot/history-config-release-age-same-months.json)

固定基期摘要为 `914fcfd9c2ff06a27ba014ef6e302d70eae1302dd99524b7ac00e3fd41777c8f`。独立复核重新读取两仓摘要和指标并复算，2026-01 至 2026-10 共 20 个项目月均可评分。两个源运行均在基期截止后采集，属于事后读取历史记录，截止时点已保存的样本数为 0。新建 Issue 数和新建 PR 数在本试点观察活动，效率和协作效果仍需其它指标与独立证据。[基期](../../build/acceptance/al22/pilot/basis-release-age-same-months.json) · [独立核对](../../build/acceptance/al22/pilot-verify/verified.json)

同一组五维标准化分数按开题修订稿归并。活动为 DA 与 RM，协作为 PR 与 CA，响应为 IM。各组权重等于成员 AHP 权重之和，组内权重按其所占比例计算。重组后的 20 个分数均与原五维分数一致，数值容差为 `1e-10`。

| 权重对照 | 十个月观测 |
| --- | --- |
| 精确归并 | 活动 0.41448669，协作 0.35475646，响应 0.23075685 |
| 同组分改用 0.40、0.35、0.25 | 两仓的排序、并列关系与等级均保持相同 |
| 五维等权 | `sd` 有 7 月变等级，`hexyl` 有 3 月变等级，排序与并列关系相同 |
| 单维 ±0.05、其余按原权重同比例缩放 | `sd` 的 2026-04 在 5 个扰动方案发生等级变化，`hexyl` 无等级变化，排序与并列关系相同 |
| 软件内已有 `baseline-v1` 三组件模型 | 同月重算 10 对都有分数，4 个月的排序或并列关系与五维方案不同，其中 2026-04 和 2026-05 排序反转 |

现有单月敏感性接口以当月评价批次为输入。固定历史基期的对照使用相同权重公式，从冻结的维度分重算，逐月保留未四舍五入分数。已有 `baseline-v1` 对照涉及不同指标、标准化和等级规则。上述观察只覆盖这两个仓库，后续仍需更多来源和独立评价样本来检验结论有效性。[复现脚本](../../build/acceptance/al22/pilot/group_sensitivity.py) · [逐月权重与分级记录](../../build/acceptance/al22/pilot/group-weight-sensitivity.json) · [实际 baseline-v1 对照](../../build/acceptance/al22/pilot-verify/verified.json)

## 五仓扩展复验

保留原双仓，并在评分前确定加入三个公开命令行工具仓库 `sharkdp/hyperfine`、`ducaale/xh`、`phiresky/ripgrep-all`。沿用相同 UTC 采集窗，27 次新增匿名请求均成功。保留仓库数字 ID、请求页、分页终点及响应摘要。三仓都生成了 22 个月份的指标行。范围限于读取时 API 可见记录和本轮所选资源，Issue 响应、解决时长和完整历史维护事件仍需单独采集。[采集回执](../../build/acceptance/al22/cohort-expand/results.json) · [新增请求审计](../../build/acceptance/al22/cohort-expand/http-audit.jsonl)

冻结 2025-02 至 2025-12 作为同月历史样本，2026-01 至 2026-10 为目标范围。指标沿用双仓方案。使用干净源码独立复建 10 个当月批次、五维结果和全部权重敏感性对照。具备五仓可比综合分的月份是 2026-02 和 2026-09。其余八个月有至少一个指标经过 IQR 截断后参考上下界相同，对应维度及综合分保留未知。[冻结配置](../../build/acceptance/al22/cohort-expand/cohort-lock.json) · [独立逐月复核](../../build/acceptance/al22/cohort-verify/verified.json)

| 同月比较 | 五维等权引起的名次变化数 | 五维等权引起的等级迁移数 | 十种单维扰动中出现名次或等级变化的方案数 |
| --- | ---: | ---: | ---: |
| 2026-02 | 0 | 0 | 6 |
| 2026-09 | 2 | 1 | 4 |

用全部 55 个历史仓库月复算同一固定历史基期，得到五仓各 10 个后续月的综合分。基期摘要为 `3b088726e83f689e2a8df08d03dc11ff528e0883c9afce0533cce360c0940b41`。五个来源都是截止月后采集。采集报告中 `hyperfine` 有 225 条提交响应、223 条写入、2 条跳过，活跃开发天数保留未知。其中 11 个历史月和 10 个目标月明确按补零规则参与计算。其他四仓的 40 个目标月均没有补零标记。[固定历史基期](../../build/acceptance/al22/cohort-expand/history-basis.json) · [复核脚本与记录](../../build/acceptance/al22/cohort-verify/verify.py) · [逐月结果核对](../../build/acceptance/al22/cohort-verify/verified.json)

本次覆盖的是五个命令行工具仓库的回溯样本。旧 AI 参考来自另两个框架仓库，比较样本未配对。两组结果可分别用于说明样本内的权重敏感性与代理参考一致性，评分有效性仍需可配对和独立的评价证据。

### 三组件权重的五仓核验

对两个可评分的当月批次及 50 个固定基期结果，以同一组五维分数聚合三组件。按原 AHP 权重精确归并时，60 个综合分均在 `1e-10` 容差内一致。只将三组件权重换为 0.40、0.35、0.25 后，当月比较的 2026-09 有两仓名次变化，固定基期比较的 2026-03 和 2026-08 各有两仓名次变化。上述样本的等级均相同。权重差小于 0.02 仍可能改变相近项目的排序。[参数、项目分数与名次](../../build/acceptance/al22/cohort-verify/group-weights.json)

### 截止前冻结的后续基期

2026-11-22（北京时间）另冻结一份后续前瞻基期，截止月为 2026-11。选用五仓 2025-02 至 2026-10 的 105 个历史仓库月，保留补零与截断记录。五份来源记录时点均早于 2026-12-01 UTC。两次计算摘要一致，基期 SHA-256 为 `8a70b283cedf622ea1a99b88083addfddd84985d7c6156bbfec431a8fe6392d6`。可用的首个目标月为 2026-12，目前目标月有效结果为 0。[冻结配置](../../build/acceptance/al22/cohort-verify/prospective-config.json) · [基期记录](../../build/acceptance/al22/cohort-verify/prospective-basis.json) · [实际冻结时点](../../build/acceptance/al22/cohort-verify/prospective-freeze.json)

## 真实单仓月度追加与复算

2026-11-22，在独立工作区对 `sharkdp/hyperfine` 做两次公开匿名采集。先采 2025-01 至 2026-09（21 个 UTC 自然月），再用新运行只采相邻的 2026-10。19 个请求均返回 HTTP 200，按采集时 API 可见范围，五类资源及各自的 21 和 1 个项目月均为完整覆盖。贡献者是各次采集的快照。首次运行的 132 个文件在新月落盘后逐字节相同。[在线请求记录](../../build/acceptance/pb22/real-increment/http-audit.jsonl) · [覆盖核对](../../build/acceptance/pb22/real-increment/coverage-verification.json) · [本地耗时和计数](../../build/acceptance/pb22/real-increment/result.json)

| 一次实测 | 历史 21 月 | 新增 1 月 |
| --- | ---: | ---: |
| 事件条数，不含各 122 条贡献者快照 | 161 | 271 |
| 采集 | 16.615 秒 | 11.908 秒 |
| 清洗、指标、两个现有评分 | 0.259 秒 | 0.279 秒 |
| 采集至三层本地月投影完成 | 18.559 秒 | 12.699 秒 |
| 另测三层 MySQL 导入 | 11.026 秒 | 2.677 秒 |
| 另测同固定基期五维评分 | 0.307 秒 | 0.248 秒 |

主机为 16 逻辑处理器的 Windows、Python 3.12.10。另用临时 MySQL 8.4.11 依次导入两次运行，2026-09 和新增 2026-10 的月指标与本地一致。重复导入新月返回未变更，耗时 2.749 秒。再用已留存的五仓固定基期复算，2026-10 得分约 82.420，与更早一次采集计算的同月得分一致。临时数据库已停止、移除并释放端口。[数据库回执](../../build/acceptance/pb22/real-mysql/result.json) · [新增月评分](../../build/acceptance/pb22/real-mysql/append-fixed-basis.json)

这些耗时来自同一仓库的一次真实采集及独立的数据库和五维复算。单月新增记录数高于在先的 21 月。多仓、真实大数据量、联网变化及连续更新性能仍需测量。
