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

## 三仓月度更新与并发入库

2026-11-22 另对 `sharkdp/hexyl` 和 `chmln/sd` 分别采集 2026-09、2026-10 两个完整 UTC 自然月。25 次匿名调用包含一次额度查询，全部返回 200，最后观察到核心额度剩余 11 次。四次都生成清洗、月指标、评分和三层月投影，两个 9 月运行的 52 份文件保持原字节。10 月采集分别用时 5.7106 和 5.5706 秒。指标层按来源 v1 的规则标记全月，原始投影仍保留覆盖未知与来源未认证。[在线回执](../../build/acceptance/mi22/online/result.json) · [请求审计](../../build/acceptance/mi22/online/http-audit.jsonl)

复用此前 `sharkdp/hyperfine` 的真实月更新成果，三仓在临时 MySQL 8.4.11 中各先导入旧运行。新月共 280 条事件，另有 213 条贡献者快照。对两个独立库分别串行和并发提交三份新运行及一次同内容重试。串行整批 10.015 秒，并发整批 7.986 秒。每库均新增三条运行登记，重复内容返回未变更。并发期间 21 次旧月查询均与写入前一致。两个库分别核对 30 份原始资源文件、两月指标、原分区和历史登记。临时容器已移除，端口释放。这是一次包含重试的小样本测量，真实 20 仓持续更新待复验。[数据库回执](../../build/acceptance/mi22/database/result.json)

以同一固定基期重算三仓 9 月与 10 月的六个综合分，均与此前长窗口样本相同。`hyperfine` 的分数一致，原值和质量标记仍有差异。[六个评分回执](../../build/acceptance/mi22/database/result.json)

## 合并 PR 的采集窗差异

对照 `hyperfine` 的真实原始 PR 记录。旧长窗口可见 2026-10 合并的 PR 有 75 项，单月采集为 60 项，少的 15 项均于 10 月之前创建。现行列表按创建时间筛选，现行指标按入选队列的合并时间计月。9 月活跃开发天数也有差异，长窗口缺少可用证据，独立的新旧月试验中 9 月观测为 0。六个综合分复算相同，`hyperfine` 的缺失状态及两个月趋势详情发生变化。[PR 编号及月份核对](../../build/acceptance/mi22/month-sources/pr-window-difference.json) · [三仓逐月复算](../../build/acceptance/mi22/month-sources/result.json)

当前趋势入口为每仓选择一个运行。用 10 月单月成果请求覆盖 8–10 月时，三个仓库均按覆盖条件拒绝。在隔离脚本中明确选择三个月各自的来源后，两个仓库逐月结果与长窗口一致。`hyperfine` 的合并 PR 原值和活跃天数证据仍需统一口径，跨运行趋势须保留各月来源。[入口和复算回执](../../build/acceptance/mi22/month-sources/result.json)

另尝试以 GitHub 列表的更新时间倒序读取。现有项目的页续传规则仅允许创建时间排序，首轮在请求 PR 前拒绝。独立受限验证发出两次 PR GET，均返回 HTTP 200，但验证到第二页时出现更新时间顺序反转。这样判定跨过月初会有漏计风险，完整覆盖依然未知。[GitHub PR 列表参数](https://docs.github.com/en/rest/pulls/pulls#list-pull-requests) · [请求审计](../../build/acceptance/mi22/month-sources/updated-pr2-http-audit.jsonl) · [顺序检查](../../build/acceptance/mi22/month-sources/updated-pr2-run.log)

五维批次、固定基期趋势及其页面报告的 PR 关闭、合并、合并率和合并时长字段已注明创建窗口。首次措辞将口径写进单位括号，前端回归发现单位解析变化，移到字段名称后复跑 569 项全部通过。实际 Edge 两个入口的选项均核对，在同月计算五仓后，原综合分逐项一致，宽屏与 390 像素均可阅读。服务端口释放，15 份原数据文件保持原字节。新版字段文字的 Windows 打包和原生交互待验。[前端回归](../../build/acceptance/mi22/pr-ui/test2.log) · [Edge 回执](../../build/acceptance/mi22/pr-ui/validation.json) · [窄屏识别](../../build/acceptance/mi22/pr-ui/02-pr-metric-narrow.png)

## 按 UTC 合并月复验公开 PR

2026-11-22，普通分析采集入口在独立工作区运行。对 `sharkdp/hyperfine` 先核对公开仓库身份，再查询 2026-10 的 UTC 合并自然月。共发出一次仓库元数据和两次搜索请求。旧运行的五类资源按字节复用。两个搜索响应均报告 77 条且 `incomplete_results=false`，紧凑记录一致。两个响应的 `Date` 相同，可能来自同一索引快照。记录说明采集时可见范围，实际遗漏和搜索更新延迟仍未知。[GitHub 合并日查询](https://docs.github.com/en/search-github/searching-on-github/searching-issues-and-pull-requests#search-by-when-a-pull-request-was-merged) · [公开采集回执](../../build/acceptance/pm22/real/result.json)

77 条中有 17 条在当月之前创建，包含此前窗口差集的全部 15 条。计数为 77，创建至合并的平均耗时为 60.194887 天。创建窗口原指标读回 60 条。旧运行的原清单和五类资源摘要均一致。实际处理、汇总、三层月投影、固定基期复算都保留新证据。已核对的零合并月以 `0` 计数，无法核对的月份和零样本耗时保留 `null`。补采最多 24 个运行月，超过当月索引条数上限、缺页或索引变化时不能确认该月。[搜索分页上限](https://docs.github.com/en/rest/search/search#search-issues-and-pull-requests) · [固定基期结果](../../build/acceptance/pm22/real/trend.json)

| 验收 | 结果 |
| --- | --- |
| 定向自动回归 | Python 40 项通过，1 项因符号链接权限跳过。前端 571 项通过，生产页面构建通过。[Python](../../build/acceptance/pm22/core/results.log) · [前端](../../build/acceptance/pm22/ui/test.log) |
| MySQL 月读 | 临时 MySQL 8.4.11 三层按月导入。读回两个合并月指标、旧指标和证据摘要。重复导入返回 `unchanged`，17 个源文件摘要一致，容器已停止，端口已释放。[实库回执](../../build/acceptance/pm22/db/result.json) |
| ZIP 资料迁移 | 创建、预览、导入和重读通过，五个成果文件在来源、归档及目标工作区的摘要一致。前两次受临时目录访问限制，第三次用原服务完成。[迁移回执](../../build/acceptance/pm22/zip/result-3.json) |
| Edge | 输入真实月成果计算并保存五维批次。旧运行显示未知。宽、窄屏保留来源状态。固定基期计算、来源展开及下载的 HTML 与真实原值一致。两次测试脚本定位失效均保留日志。最终浏览器退出 `0`，服务端口释放，核对十个输入文件摘要。[回执](../../build/acceptance/pm22/ui3/result.json) · [趋势截图](../../build/acceptance/pm22/ui3/04-pr-trend.png) · [实际下载](../../build/acceptance/pm22/ui3/fixed-trend.html) |

真实面向当前单仓单月。逐月选择运行、其他仓库及月份的真实覆盖、Windows 实机和独立人工评价仍有各自验收项。

## 三仓跨运行逐月趋势

使用 `hyperfine`、`hexyl` 和 `sd` 的真实 2026-08 至 2026-10 成果，按月显式指定三次运行，另按每仓长窗口运行复算同组月份。五仓 55 个历史仓库月用于回溯拟合固定参数，PR 选择 `pr_opened_count`。三仓统一基期摘要为 `a3250bb11d9d1a37a8e221a9a987c615d8342a29b25f5fbd84ab0c708bebbe1b`。逐项核对指标原值、质量、分数、趋势、覆盖和实际运行摘要。50 个输入文件的前后摘要一致。[同源候选离线回执](../../build/acceptance/pm22/timeline2/result.json)

`hexyl` 和 `sd` 各三个月的完整结果与长窗口一致。`hyperfine` 9 月活跃开发天数在逐月来源为已观测 `0`，长窗口结果的原值为 `null` 并标记补零。两者综合分都是 57.390683；观测质量的差异使逐月方案 9 月、10 月趋势为未知，长窗口分别为稳定和上升。混用不同窗口起点的创建队列合并指标时，命令拒绝计算。缺月请求同样拒绝；同一长窗口的原命令仍能计算。[来源冲突和缺月回执](../../build/acceptance/pm22/timeline/negative-reasons.json)

同仓使用手填示范参数检查新合并月指标。8、9 月原值均为未知；10 月在浏览器和下载的 HTML 中显示可见合并 77 个、平均耗时 60.195 天。Edge 完成三个月指定运行、宽窄屏核查、保存、重新打开和实际下载。暂时移出一个来源副本后，快照显示核验失败且无法导出；原件放回后核验恢复。十三个输入文件摘要一致，测试浏览器和端口已关闭。此处手填界限用于检查产品行为，模型校准继续依赖独立证据。[浏览器回执](../../build/acceptance/pm22/tu2/result.json) · [窄屏截图](../../build/acceptance/pm22/tu2/02-october-source-narrow.png) · [下载的 HTML](../../build/acceptance/pm22/tu2/monthly-sources.html)

## 五仓历史与两轮真实增量

对五个公开仓库的已有真实三层成果做隔离复验。历史每仓有 21 至 22 个月，试点复用 `hyperfine`、`hexyl`、`sd` 的两个目标月成果。MySQL 8.4.11 临时实例配置 2 CPU、2 GiB，先串行导入五仓历史，再分别处理 9 月、10 月的三仓并发追加。9 月的 `hyperfine` 输入实际覆盖 2025-01 至 2026-09。两轮均保留独立运行标识和明确目标月。

| 测量 | 五仓历史 | 三仓 9 月批次 | 三仓 10 月批次 |
| --- | ---: | ---: | ---: |
| 离线清洗 | 0.512 秒 | 0.198 秒 | 0.236 秒 |
| 离线聚合 | 0.692 秒 | 0.240 秒 | 0.282 秒 |
| 离线 `baseline-v1` 评分 | 0.106 秒 | 0.046 秒 | 0.044 秒 |
| 离线串行重放总耗时 | 1.310 秒 | 0.484 秒 | 0.563 秒 |
| 独立实库耗时 | 首次串行导入 56.575 秒 | 并发追加及复核 18.233 秒 | 并发追加及复核 7.106 秒 |

实库抽验 15 个历史月和五份原始 PR 文件，并在两轮追加后核对五个历史月样本。11 个运行完成入库，共核对 173 个输入文件摘要。末次内存采样为 893 MiB，峰值未测量。临时容器和端口均已释放。离线重放 11 个原始运行并核对 13 项同源月指标，107 个输入文件摘要一致。五仓历史分别处理 97 至 561 条原始记录，重放耗时覆盖清洗、计算及正式基线模型评分。联网采集、端到端和约 20 万条真实负载各有独立验证范围。[实库回执](../../build/acceptance/pm22/scale/result.json) · [离线重放](../../build/acceptance/pm22/scale/replay/attempt2/result.json)

## 五仓提交与发布指标复算

在本地读取已留存的五仓真实三层成果。使用同一候选源码读取 109 个通过月份覆盖检查的项目月。用标准化后的实际提交时间、稳定作者与机器人证据及原始清单的发布时点，复算日均提交次数、活跃开发天数、平均提交间隔、作者留存率、月末距最近发布和最近两次发布间隔。按各月覆盖门禁判定哪些值可用，654 个值与产品读回一致，30 个输入文件摘要通过复核。[逐项回执](../../build/acceptance/it22/activity/result.json) · [复算程序](../../build/acceptance/it22/activity/run.py)

`hexyl` 在 2025-04 的实际提交频率、活跃开发天数均为 `0`，平均间隔无可用样本，保持 `null`。2025-03 的作者留存率为 0.5。`hyperfine` 的提交覆盖缺口使该运行 22 个项目月的活跃天数、平均间隔和留存率保持未知。五仓两个发布时间指标均有样本。发布无样本、其他平台以及重新联网的覆盖继续单独核验。[样本状态与边界](../../build/acceptance/it22/activity/result.json)

## 同仓同月独立盲评准备

为五个工具仓库 2026-01 至 2026-10 制作 50 张候选盲评卡，每张含目标月与前三个月公开活动。评审包已逐文件核对，未包含软件分数、权重、等级或主持者配对资料。另存路径、来源摘要与配对清单。候选样本全部待填写，真人有效评价为 0。材料依据事后采集快照，旧正式研究的验证样本名单与门槛继续独立使用。[盲评材料 ZIP](../../build/acceptance/mi22/paired-review/独立盲评材料.zip) · [配对清单](../../build/acceptance/mi22/paired-review/host/pairing-manifest.json) · [核验回执](../../build/acceptance/mi22/paired-review/host/verification-receipt.json)

用离线接收工具复核 50 张空白卡、冻结来源及五份固定基期结果。每张卡至少需要两名由主持者核实的独立参与者，有效共识须获合格答案的严格多数。保留缺人、分歧、平票及未知原因。实际零答复报告记录 0 份答复及 50 项待评价；另用五项合成回归检查门禁。收到符合资格的资料后可将人工共识与同仓同月的五维等级并列。不同量表的等级对照须先明确，才能据此计算准确率。[主持者接收说明](../../build/acceptance/it22/review/README.md) · [零答复回执](../../build/acceptance/it22/review/zero-report-verified.json) · [门禁验证](../../build/acceptance/it22/review/test-majority-log.txt)
