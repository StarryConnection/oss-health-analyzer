# Issue 月关闭量与月末积压验收 · 2026-11-20

实现基线为 `25f6257`。本轮覆盖可见 Issue 的月关闭量和月末积压量。使用隔离合成工作区，仓库名称是夹具标识，事件及历史基期均为构造数据。[阶段计划](../plans/proposal_issue_maintenance_2026-11-20.md)

## 启用、计算及边界

- 在新增仓库分析中勾选「采集 Issue 历史（公开 GitHub 仓库）」。也可在 `analyze`、`batch` 或单仓库采集命令中显式加 `--issue-history`。默认关闭，任务重试沿用原设置，与匿名页续传互斥。
- 额外读取完整的仓库 Issue 列表和仓库级事件，排除 PR。分页沿 GitHub 的链接读取，允许已核对的同一仓库数字路径。各端点沿用设置的每页数量和页数上限，最多 100 页及 10,000 条记录。仅当生命周期重放与列表状态相符时才形成数值。超限、权限或网络失败、重开序列缺失、同一时点无法排序以及观察到的转移或转换等情况保留为未知。 [Issue 列表](https://docs.github.com/en/rest/issues/issues#list-repository-issues) · [仓库级事件列表](https://docs.github.com/en/rest/issues/events#list-issue-events-for-a-repository) · [分页链接](https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api#using-link-headers)
- `issue_repository_closed_count` 统计当月至少关闭一次的不同 Issue，`issue_backlog_at_month_end` 统计下月月初前仍打开的 Issue。常规的窗口内创建队列指标仍单独保留。新计算覆盖请求内、采集时已结束的完整自然月，在这些月份补齐空行，保留完整空月的原始零值。在缺证据或采集截断时，评分按原缺失策略标记补零。
- 原始清单保存用于重建的标识、状态、时间和摘要。摘要用于内容一致性核对，结果只反映采集可见范围。删除、权限变化和分页期间未能察觉的变化仍可能影响历史结果。真实大仓库的资源消耗与覆盖率待验。

## 实际验收

| 范围 | 结果及证据 |
| --- | --- |
| 专项与回归 | 专项 34 项通过，覆盖窗口前创建、重开、UTC 零点、排除 PR、完整空仓库、分页截断、旧成果、ZIP 往返及月分区。同月多次关闭只计一次的用例另行复验。MySQL 导入可拒绝重算了摘要但与源记录不符的汇总。首轮发现夹具仓库 ID 不匹配及未来月份补行问题，修正后复验通过。后端完整回归 2049 项通过、12 项因平台条件跳过，2 条第三方弃用警告。前端 561 项通过，构建成功。 [专项日志](../../build/acceptance/ih20/targeted2.log) · [重复关闭复验](../../build/acceptance/ih20/replay-final.log) · [完整后端回归](../../build/acceptance/ih20/backend-full.log) · [前端日志](../../build/acceptance/ih20/frontend-test-final.log) · [构建日志](../../build/acceptance/ih20/frontend-build-final.log) |
| 向导 | 实际浏览器验证选项默认关闭、两个模式互斥，预检请求和回填计划都携带 `issue_history=true`。隔离环境缺凭据，预检没有进入联网或创建任务。 [向导截图](../../build/acceptance/ih20/web3/wizard/wizard-wide.png) · [预检记录](../../build/acceptance/ih20/web3/wizard/wizard-results.json) |
| 评分、趋势及导出 | 用合成客户端生成原始记录，经正式采集、标准化、指标生成与本地应用读取后，一月至三月关闭量 `2、1、0`，积压量 `1、1、1`。开启两个 Issue 指标、保存并核验趋势快照、下载并检查离线 HTML。截断数据每月原值未知并显示原因。主代理复核了宽屏和 390 像素截图，无页面横向溢出。可选贡献结构扩展的 404 来自夹具缺该文件，无外部请求。失败轮次保留，最终本地服务和浏览器退出为 `0`，端口已释放。 [单月截图](../../build/acceptance/ih20/web4/batch-wide.png) · [趋势截图](../../build/acceptance/ih20/web4/trend-mobile.png) · [未知状态](../../build/acceptance/ih20/web4/unknown-mobile.png) · [浏览器结果](../../build/acceptance/ih20/web4/results.json) · [离线 HTML](../../build/acceptance/ih20/web4/trend-export.html) · [退出记录](../../build/acceptance/ih20/web4/exit.json) |
| 本地与 MySQL | 本地月投影可读回同一月份的 Issue 证据。独立 MySQL `8.4.11` 用只读账号分别读回完整与截断的三个月数据，重复写入结果为已存在且一致。临时库已停止，容器和端口均已释放。 [MySQL 读回](../../build/acceptance/ih20/db1/result.json) · [清理记录](../../build/acceptance/ih20/db1/cleanup.json) |

浏览器加载的前端文件为 `index-CN-vtcn6.js` 和 `index-2L71ppir.css`，构建和验收副本的 SHA-256 一致。保留 Vite 的现有包体积警告。工作区原有两份计划与一份测试文件已按哈希复核。[构建身份](../../build/acceptance/ih20/web4/ui-hashes.json)

2026-11-22，在公开 GitHub 仓库 `sharkdp/hexyl` 的 2026-02 月读到 3 个关闭和 18 个积压，独立复算、资料 ZIP 和 MySQL 读回一致。从完整事件中识别出的关闭时间一秒差异已修复，并添加跨月及跨观察期拒绝用例。首响和 30 天关闭率的同源结果一并留档。Gitee、GitLab 的扩展口径、新原生 EXE、更大规模及研究有效性仍待验。[公开 GitHub 复验](proposal_issue_cohorts_2026-11-20.md#公开-github-仓库实测)
