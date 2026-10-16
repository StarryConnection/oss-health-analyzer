# 确定性事实摘要规则 v1

状态：R4-01规则冻结稿，对应 R4-01/02。摘要只陈述快照中可复核的三月数值变化，不预测项目风险、不推断因果，也不评价变化“好”或“坏”。核心13项指标、baseline-v1、calibrated-v1、历史参数和已有月度分数均不改变。

## 身份、窗口与版本

输入为单个已验证运行快照，至少包括 `schemaVersion`、`repositoryIdentity`、`repo`、`runId`、`startPeriod`、`endPeriod`、`summary`、`metrics`、`coverage`、`health`、`healthExplanation`、`calibratedHealth`、`calibratedExplanation`。v2保留六字段仓库身份；v1沿用既有GitHub仓库/run身份。不同平台、不同实例或不同run不合并。

只评估最新的连续三个UTC自然月。若页面显式指定 `endPeriod`，它是终月；否则终月取已验证覆盖详情中显式存在的最新 `period`，绝不按指标行首尾或文件修改时间推断。起始筛选存在时，三个目标月都必须位于其范围内。三个目标月按日历逐月倒推，缺任何覆盖月份都是断月；不跨过缺月向前寻找旧窗口。输出总是列出精确三个 `YYYY-MM` 与原值。

纯函数接口为 `buildInsightSummary(validatedSnapshot)`，只从已验证快照投影白名单字段，不发请求、不读文件、不重算分数、不使用当前模型配置。返回结构版本固定为 `schemaVersion: 1`、规则版本 `ruleVersion: "fact-summary-v1"`。结果深拷贝并冻结；相同输入产生相同顺序和内容，未知输入字段不进入输出。最多输出4条事实：两个指定指标各一条、同一评分规则对baseline和calibrated各一条。

```js
{
  schemaVersion: 1,
  ruleVersion: "fact-summary-v1",
  repositoryIdentity: null | { platform, instance_url, remote_id, path, visibility, repository_id },
  repo: "...",
  runId: "...",
  window: { startPeriod: "YYYY-MM", endPeriod: "YYYY-MM", calendar: "UTC" },
  status: "facts_available | no_fact | insufficient_evidence",
  facts: [{
    ruleId: "metric.commit_count.monotonic_3m.v1 | metric.active_contributor_count.monotonic_3m.v1 | health.saved_score.monotonic_3m.v1",
    subject: { metric: "commit_count | active_contributor_count" } | { modelId: "baseline-v1 | calibrated-v1" },
    direction: "strict_decline | strict_increase | flat",
    periods: ["YYYY-MM", "YYYY-MM", "YYYY-MM"],
    values: [/* 按月份对应的三个原数值；合法0保留 */],
    unit: "count | score_points",
    evidence: { /* 三个月覆盖/窗口状态；评分另含内嵌模型与组件证据 */ },
    limitationCodes: []
  }],
  limitations: [{ ruleId: "...", subject: "...", period: "YYYY-MM | null", code: "固定机器码" }]
}
```

事实顺序固定为 `commit_count`、`active_contributor_count`、baseline-v1、calibrated-v1；限制顺序按同一规则顺序和目标月份升序，并按 `(ruleId, subject, period, code)` 去重。`facts_available` 表示至少一条事实；`no_fact` 表示至少有规则的三个月输入完整但方向不符合严格单调或持平；`insufficient_evidence` 表示没有事实且没有任何规则得到足量有效三月证据。部分规则可用、部分规则不可用时，仍输出可用事实并附其他规则的限制。

## 规则与准确条件

### `metric.commit_count.monotonic_3m.v1`

- 从每月唯一指标行读取 `commit_count`，单位 `count`；三个值必须均为有限非负整数。0是可观察值，例如 `2, 1, 0` 是严格下降。
- 所属资源 `commits` 的来源元数据/资源覆盖必须来自该快照且可核验；来源schema与coverage版本一致。每目标月都必须有唯一覆盖证据、`has_metrics: true`、`status: full`、`window_status: full`，资源状态为full。采集完成状态按来源版本严格识别：source-v1为`success`，source-v2为`complete`；处理均为`success`，输出证据保留原状态，不相互冒用。来源缺失/未知、资源不可用/不完整、窗口部分或请求外都不触发事实。旧v1缺月不补0，未提供actor identity证明也不提升为可靠月活趋势。

### `metric.active_contributor_count.monotonic_3m.v1`

- 从每月唯一指标行读取 `active_contributor_count`，单位 `count`；三个值必须均为有限非负整数，合法0参与比较。
- 月覆盖要求同上。其来源口径需能核验 commits、issues、pull_requests、releases 四项资源及相应 actor identity 完整；不能用 Contributor 快照人数代替该月活跃贡献者数，也不能按昵称补足未知身份。

### `health.saved_score.monotonic_3m.v1`

- 对 baseline-v1 和 calibrated-v1 分别求一次；一个模型的参数或组件不同绝不与另一个模型拼成序列。各模型分值单位 `score_points`，读取健康成果内已保存的0–100有限数值。
- 每月健康度行、评分解释行和指标行必须属于相同的已验证身份、run、月份及模型ID；解释来源须为 `embedded`。模型配置必须是该结果内完整、合法的内嵌参数，不使用当前配置替代。
- 三个月组件定义、可用组件集合和有效权重/贡献须可由该月的内嵌解释复核，且可用组件集合相同。任一月解释缺失/不可用，参数/来源unknown，组件集合unknown/变化，或覆盖/window不是full，均不形成分值事实。评分趋势表示已保存数值变化，不重建/改写历史分数。
- v2平台为Gitee或GitLab时，任何评分事实始终附 `migration_model_not_platform_calibrated`；该限制表示迁移模型未针对平台校准，不能跨平台排名或据此描述健康改善/恶化。

## 三月分类与缺失

三月值记为 `v1,v2,v3`：仅当 `v1 > v2 > v3` 时方向为 `strict_decline`；仅当 `v1 < v2 < v3` 时为 `strict_increase`；仅当三值完全相等时为 `flat`。例如 `4,3,2`、`2,3,4`、`2,2,2` 分别生成下降、上升、持平事实；`2,2,1`、`2,1,2` 不生成事实，也不把局部下降写成连续下降。不得增加百分比阈值或四舍五入后比较。

每个目标月份必须有且仅有一条指标行和覆盖行。下列情况都不补0、不把其它月往前挪：`null`/字段缺失、指标缺行、coverage period缺行、`has_metrics: false`、partial/missing/unknown覆盖、窗口partial/missing/unknown、资源状态unknown/unavailable/incomplete、来源schema或身份不一致、校验解释缺失。数值0和缺失不是同一状态。未知旧v1来源只产生 `source_basis_unknown` 限制，不生成指标或评分事实。局部不可用按规则独立处理，不吞掉其它规则的有效事实。

固定限制码至少包含：`window_too_short`、`calendar_month_gap`、`coverage_period_missing`、`month_coverage_incomplete`、`source_basis_unknown`、`resource_unavailable`、`resource_incomplete`、`metrics_row_missing`、`metric_value_null`、`metric_value_invalid`、`model_result_unavailable`、`model_parameters_unknown`、`model_explanation_unavailable`、`component_set_unknown`、`component_set_mismatch`、`migration_model_not_platform_calibrated`、`no_qualifying_pattern`。`metric_value_null` 表示有指标行但目标字段为空/缺失；负数或非整数count使用 `metric_value_invalid`，避免与缺失混为一谈。非有限数由共享成果校验拒绝。不展示原始异常正文或未列入白名单的source reason。

## 行为案例

| 输入情况 | 结果 |
| --- | --- |
| 2025-01..03 `commit_count = 2,1,0`，三个月来源与窗口均完整 | 生成严格下降事实；0作为原数保留 |
| 2025-01..03 `active_contributor_count = 3,3,3`，四项actor来源完整 | 生成持平事实 |
| `3,2,2`、`3,1,2` | 证据完整但不是严格单调或三值持平；不生成方向事实 |
| 目标月份为2025-01、2025-02、2025-04 | 断月；不跨过2025-03拼接三月事实 |
| 指标值为null/缺字段/指标行缺失 | 仅该指标规则不可用；不补0 |
| count值为负数或非整数 | 不生成指标事实，使用 `metric_value_invalid`，不转换或四舍五入 |
| 其中一个月coverage为partial或window_status为partial | 该规则不生成事实，保留覆盖限制 |
| 旧v1没有可核验source evidence | 返回来源未知限制；不从行值或生成时间推断完整性 |
| baseline/calibrated使用不同参数 | 分别验证各自三月序列，从不互相比较或替代 |
| 同模型三月可用组件集合一致且解释/权重可复核 | 可描述该模型已存分值的严格方向/持平 |
| 同模型任两月组件集合变化或权重/解释不可核验 | 阻止该模型的分值事实；其它可用指标事实仍可输出 |
| Gitee/GitLab有合格的已存评分序列 | 可描述存档分值变化，但每条附未校准限制 |

## 排除范围

本规则不包含其它11项指标趋势、摘要自然语言生成、因果/风险/健康优劣判断、跨仓库或跨运行摘要、排名、新分数、作者姓名识别、模型校准或自动采集。后续若需增加规则，须提高 `ruleVersion` 并新增独立案例；不覆盖旧输出。
