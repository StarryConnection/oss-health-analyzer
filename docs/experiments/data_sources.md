# 数据源范围与 GH Archive 决策

查阅日期：2026-09-27。本文记录当前软件实现的数据源边界；查阅官方文档没有调用 GitHub API、下载 GH Archive 文件或访问 Google BigQuery。

## 决策

当前版本不接入 GH Archive。现有 13 项月度指标由按仓库、按实体分页采集的 GitHub REST API 数据计算；没有一项必须依赖 GH Archive 的公开事件流。GH Archive 会增加一套不同粒度、不同可见性边界的记录，需要另外定义事件过滤、去重、来源身份、与 REST 记录的重叠处理和缺失语义。为取得技术栈覆盖而增加它会让结果更难解释，也不会自动补齐历史状态。

## 当前实现与 REST API 覆盖

`RepositoryCollector` 当前只请求五类资源：Commit、Issue、Pull Request、Contributor 和 Release。Commit 使用时间范围参数；Issue 请求以窗口起点限制最后更新时间，再按创建时间本地过滤；Pull Request 按创建时间正序分页并本地过滤；Contributor 是采集时快照；Release 按发布时间（缺失时创建时间）过滤。每类资源顺序采集，分页跟随 `Link: rel=next`，`per_page` 最大为 100、`max_pages` 默认 100。若 100 页后仍有下一页，客户端明确失败，不会静默将部分结果标为完整。PR 端点当前没有服务端时间参数，因此高活动仓库可能在到达目标窗口前触发分页上限；这属于当前 REST 采集限制，不是 GH Archive 已经解决的问题。

对已定义指标，REST 实体记录提供所需的创建、关闭、合并、发布时间及作者字段；标准化和指标计算按 [实验数据字典](data_dictionary.md) 处理 UTC 窗口与月份。Contributor API 返回的是当前快照，不能代表月度历史活跃人数或流失。

## GH Archive 覆盖、语义与成本

GH Archive 自述为公开 GitHub 时间线的归档，按小时保存事件 JSON；其归档从 2011-02-12 开始，2011-02-12 至 2014-12-31 来源于已弃用 Timeline API，2015-01-01 起来源于 Events API。[GH Archive 说明](https://www.gharchive.org/)列举的事件涵盖推送、Fork、Issue、评论等。GitHub Events API 的单个时间线最多返回 300 个事件，并只保留最近 30 天；这与 GH Archive 的历史文件不同。[GitHub Events REST 文档](https://docs.github.com/en/rest/activity/events)

GH Archive 记录是带事件类型、触发时间、actor 和特定 payload 的事件，不是 Commit、Issue、PR 等当前实体列表的等价副本。它面向公开事件；不得据此描述私有仓库活动或声称完整审计历史。其小时 JSON 文件可重复读取，但每个文件都需下载后按仓库和事件过滤；目标仓库数据稀疏时会处理大量无关事件。Google BigQuery 提供另一条托管查询路径，但会引入外部云项目与执行环境。[GH Archive BigQuery 指引](https://www.gharchive.org/)

以 Star/Fork 为例，当前 GitHub REST 文档另有无需为公开仓库授权的 Star History 接口：结果按周分组，携带周总数和星期计数，最新周在前；文档明确说明周/日边界不保证与 UTC 对齐，分页最多 100 页、每页最多 30 周，因此不能直接当作当前 UTC 月度指标。[Star History REST 文档](https://docs.github.com/en/rest/activity/starring) Fork REST 接口则分页列出 fork 仓库，可见 `created_at`；这反映当前仍可枚举的 fork 实体，不等同于一份可重建所有创建与删除的完整事件日志。[Forks REST 文档](https://docs.github.com/en/rest/repos/forks)

REST 的 Issue/PR 实体、Issue 时间线、Issue 评论和 PR Review 接口可以作为未来扩展研究的候选来源，但要定义状态回放、首次响应事件的选择、机器人/作者评论排除、每个 Issue/PR 的附加请求量和历史缺失处理。[Issue 时间线](https://docs.github.com/en/rest/issues/timeline)、[Issue 评论与事件](https://docs.github.com/en/rest/issues/issues)、[PR Reviews](https://docs.github.com/en/rest/pulls/reviews)。GH Archive 的 `IssueCommentEvent`、`PullRequestEvent` 等事件也不是这些业务指标的自动答案。

## 当前指标与未覆盖范围

- **当前 13 项指标**：继续以本地 GitHub REST JSONL 为输入，Python 计算结果为权威；Spark/Hive 只校验或复制这些指标。现有窗口、队列和舍入口径不变。
- **Stars**：当前没有采集或 API 字段。GitHub REST 的周历史接口可作为未来新版本候选，但其周界与 UTC 月界不一致，当前不把它转成月值。
- **Forks**：当前没有采集或 API 字段。REST Fork 列表和公开 ForkEvent 具有不同的现存实体/历史事件语义；未定义目标是累计创建还是当前存量前，不生成指标。
- **历史 Issue 积压、关闭率、首次响应和 Contributor 月度变化**：当前没有实现。GH Archive 事件可提供候选行为线索，但不能仅凭事件流保证状态完整、REST 队列一致或 contributor 快照历史化；这些指标需要单独契约和离线样例后再决定。

若项目范围未来要求接入事件流，必须先限定仓库可见性、事件类型、UTC 时间范围、事件去重键、来源标记、与 REST 实体的可比较口径和不完整数据处理，再用离线样例通过校验。届时应使用版本化字段或数据集身份，不能把事件流静默并入现有 `metrics.jsonl`。
