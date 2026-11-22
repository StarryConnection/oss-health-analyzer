# 修订版开题指标与现有成果对照

核对更新于 2026-11-22。依据开题报告的“指标体系与健康度评价模型”、月度数据字典和现行评分字段，逐项记录来源、覆盖条件和待验证的研究口径。[开题报告修订稿](../../文档/开题报告/38范华伟开源软件项目活跃度分析与健康度趋势评估系统设计与实现开题报告_修订稿.docx) · [月度数据字典](experiments/data_dictionary.md) · [评分字段](../src/project_health/analytics/proposal_curated.py)

“现有字段”表示代码中有可用字段，并非已验证能完全代表对应研究指标。五维评分由使用者选择字段及方向；系统支持选择不等于该选择已获得研究验证。正常评分仍须通过运行身份、月份和覆盖校验，详情见[五维评分说明](proposal_curated_scoring.md)。

| 维度及开题方向 | 现有字段 / 状态 | 差异与后续条件 |
| --- | --- | --- |
| 开发：Commit 数量 | `commit_count`：窗口内、按成果提交时间口径归月的提交数量。 | 满足观测范围才可用于该口径；选择提交指标比较时，不同、冲突或未知提交时间口径必须拒绝。旧成果与新平台口径可能不同。 |
| 开发：提交频率 | `commit_frequency_per_day`：完整 UTC 自然月提交数除以当月天数，单位次/天；桥接时派生。 | 基于同一提交数，若与 `commit_count` 同时使用会重复计权；不等于相邻提交间隔。 |
| 开发：提交间隔 | `commit_mean_interval_days` 按后一次提交所在 UTC 月统计相邻提交的平均间隔，记录总样本和跨月样本数。 | 同一运行内使用标准化时间，真实零间隔保留为 `0`。前序或覆盖证据不足时可能无可用样本。[验收记录](experiments/proposal_commit_activity_2026-11-20.md) |
| 开发：活跃开发天数 | `active_development_days`：新成果按提交时间换算 UTC 后统计当月不同日期数，已接入评分、趋势、界面及资料归档。 | 缺提交证据的原值保留未知。按用户设置补零计分时保留缺失标记。五仓保存的实际提交已核对观测、空月和未知。[真实复算](experiments/proposal_real_cohort_pilot_2026-11-21.md#五仓提交与发布指标复算) |
| Issue：新增量 | `issue_opened_count`：采集窗口内创建的 Issue 按创建月计数。 | 这是当前窗口和资源覆盖下的创建量，不能超出来源覆盖范围推断。 |
| Issue：关闭量 | `issue_closed_count` 统计窗口内创建且在窗口内关闭的 Issue。`issue_repository_closed_count` 另从采集时可见的历史中统计当月至少有一次关闭事件的不同 Issue，包含旧 Issue。 | 两者使用不同的样本范围。历史指标需显式启用，合成及公开 GitHub 单仓单月已验证。[真实复算](experiments/proposal_issue_cohorts_2026-11-20.md#公开-github-仓库实测) |
| Issue：解决时间 | `issue_closed_median_days`：上述创建队列中有有效样本的关闭 Issue，从创建到关闭的时长中位数；另有 `issue_closed_duration_sample_count`。 | 非平均解决时间；未关闭项不计入，存在选择偏差，样本数为零时中位数为 `null`。样本数是质量信息，不应直接当作同义的解决时间指标。 |
| Issue：积压量 | `issue_backlog_at_month_end` 根据已核对的创建、关闭与重开历史，重建 UTC 月末仍打开的 Issue 数。 | 仅支持已核对的公开 GitHub 历史范围。证据不足时原值为未知。[实验记录](experiments/proposal_issue_maintenance_2026-11-20.md) |
| Issue：关闭率、响应时间 | `issue_cohort_close_rate` 和 `issue_first_response_mean_days` 按 UTC 创建月对可见 Issue 分组，对每项使用固定 30 天探索观察期。 | 保留关闭分子和分母，以及响应、未响应、未知和等待期满样本。空队列或缺首响样本时相应原值未知，评论失败仍可用已核对的关闭率。一个真实自然月已独立复算，观察期的研究有效性待验。[实测记录](experiments/proposal_issue_cohorts_2026-11-20.md#公开-github-仓库实测) |
| PR：合并情况 | `pr_opened_count`、`pr_closed_count`、`pr_merged_count`、`pr_merge_rate` 和 `pr_merged_median_days` 等。 | 仅覆盖窗口内创建的 PR 队列，当月合并率为该队列的当月合并数/关闭数，分母为零时为 `null`。创建起点会影响合并量，`hyperfine` 的同一月实测为 60 和 75。`pr_merged_duration_sample_count` 是时长样本量。[窗口差异](experiments/proposal_real_cohort_pilot_2026-11-21.md#合并-pr-的采集窗差异) |
| PR：按合并月计数和平均耗时 | `pr_repository_merged_count`、`pr_repository_merge_mean_days`。公开 GitHub 任务显式补采，按 UTC 合并月份选择记录，包括更早创建的 PR。 | 结果覆盖两轮查询一致的可见搜索索引。空月计数为 `0`，平均耗时无样本时为 `null`。索引变化、截断、缺少观察或分页失败保留未知。已用真实 `hyperfine` 单月读回，实测 77 条，平均 60.194887 天。[真实复验](experiments/proposal_real_cohort_pilot_2026-11-21.md#按-utc-合并月复验公开-pr) |
| 社区：贡献者变化 | `commit_author_retention_rate` 是本月仍有提交的前月可确认非机器人作者占比，另提供留存、新进入和本月未出现的人数。`active_contributor_count` 继续反映当月多类事件账号数。 | 按稳定账号比较相邻月。缺前月、前月分母为零或身份不全时留存率为 `null`。账号本月未出现只说明本月状态。[验收记录](experiments/proposal_commit_activity_2026-11-20.md) |
| 版本：发布频率 | `release_count` 为窗口内 Release 的月度数量，按发布时间、缺失时按创建时间归月。 | 可说明窗口内每月发布量，不自动等同于已确定的其他发布频率定义；需注意历史事件和完整覆盖。 |
| 版本：最近发布时间、发布间隔 | 新成果保存逐月 UTC 发布证据，可选 `days_since_latest_release`（月末距最近发布）及 `latest_release_interval_days`（最近两次发布间隔）。 | 以采集时可见且有明确发布时间的 Release 为范围，需覆盖该月。无证据为未知，只有一次发布时间时仅能得出距最近发布的天数。五仓观察值已复算，真实无样本、原生操作待验。[真实复算](experiments/proposal_real_cohort_pilot_2026-11-21.md#五仓提交与发布指标复算) |

## 补齐顺序与数据边界

1. 为每个准备接入的指标明确单位、时间字段、统计窗口、所需资源、完整覆盖条件、缺失/零值以及适用的正逆向；对于开题未定义的细节，先记录研究口径及依据。
2. 活跃开发天数、日均提交次数、提交间隔、作者留存和两个发布时间指标通过五仓真实资料复算。联网和原生覆盖按对应范围继续核验。
3. Issue 历史关闭量、积压、首次响应和关闭率均已接入。合成链路及公开 GitHub 单仓单月已复验，更大范围的覆盖及统计有效性待核验。
4. 用新建的隔离合成数据做边界回归，再依据授权选择真实样本；历史基期的声明、哈希与来源认证是不同事项。指标可计算也不意味着模型准确。

本清单与[剩余对齐计划](plans/proposal_remaining_alignment_2026-11-06.md)一起使用；开题中的候选指标及不同维度的组合仍需研究论证，不要求一次全部纳入综合分。
