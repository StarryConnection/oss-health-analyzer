# Issue 平均首次响应与 30 天关闭率验收 · 2026-11-20

实现基线为 `81de381`。两项指标按 UTC 创建月分组。每项 Issue 从创建时点起观察 30 天，包含创建时点，期满时点排除。30 天是软件的首版探索口径，修订稿要求自然月和平均响应时间，但没有指定观察长度。[阶段计划](../plans/proposal_issue_maintenance_2026-11-20.md)

## 计算与可用范围

- 关闭率分子是队列中 30 天内至少关闭过一次的不同 Issue 数，分母是同一创建月的可见新增 Issue 数。关闭后再重开仍计入曾关闭，空队列的关闭率保留未知。创建月完整且整批跟踪期已满时，系统才提供评分原值。
- 首次响应取来自与发起者不同的 GitHub `User` 账号的第一条合格可见评论，排除已知机器人、应用或被隐藏的评论。账号分类用于筛选，实际账号操作者无法从该字段核实。原始证据记录每项评论的时间和数字标识，使用 Issue 评论数核对覆盖。正文与账号名均不进入这份额外证据。账号身份不明、评论无法对账或分页不完整时保留对应未知。GitHub 的仓库评论接口也返回 PR 评论，本实现用 Issue 标识过滤 PR。[GitHub 仓库评论接口](https://docs.github.com/en/rest/issues/comments#list-issue-comments-for-a-repository)
- 向导仍从「采集 Issue 历史」显式启用，额外分页读取评论。新指标记录观察时点、分子和分母、已确认样本均值及响应、未响应、未知和待期满计数。评论截断或失败时关闭率可独立计算。无回复样本、缺评论证据、未到观察期的原值分别标记，观察到同秒回复则记录为 `0` 天。旧成果缺创建月队列证据时仍可使用原有指标。[数据字典](data_dictionary.md)
- 数据覆盖范围是采集时可见的公开 GitHub 记录。删除、不可见评论及分页期间的变化可能影响结果。页数和记录数依照此前历史采集上限，额外评论端点同样受每页、每资源最大页数和 10,000 条记录限制。真实样本的使用角色、观察期代表性及规模待验证。[GitHub 分页说明](https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api#using-link-headers)

## 合成对照样本

| 创建月 | 30 天关闭率 | 平均首次响应 | 响应样本情况 |
| --- | --- | --- | --- |
| 2026-01 | 50%（1/2） | 0.5 天 | 1 个已响应，1 个在观察期内未响应。恰好期满时的关闭和评论排除。 |
| 2026-02 | 0%（0/1） | 无样本 | 完整观察到 1 个未响应。 |
| 2026-03 | 100%（1/1） | 0 天 | 1 个同秒有效回复。 |

评论分页截断的对照组保留相同关闭率，三个月的首次响应原值均为未知。旧形态成果的原月关闭量和积压仍可读。两种月度存储同样保留上述区别。

## 实际验收

| 范围 | 核验结果 |
| --- | --- |
| 自动回归 | 定向 32 项通过，覆盖 30 天边界、期满等待、无样本、首条身份不明、同秒回复、评论超限、旧形态兼容及资料 ZIP 往返。完整后端 2059 项通过、12 项因平台条件跳过，保留 2 条第三方弃用提示。前端 562 项通过，构建完成并保留既有包体积提示。[定向日志](../../build/acceptance/ic20/targeted1.log) · [后端日志](../../build/acceptance/ic20/backend-full.log) · [前端日志](../../build/acceptance/ic20/frontend-test.log) · [构建日志](../../build/acceptance/ic20/frontend-build.log) |
| 浏览器 | Browser 工具缺失时使用本机 Playwright。由合成客户端运行正式采集、标准化和指标计算，实际页面完成单月评分、三个月趋势、快照保存与核对、HTML 下载。390 像素页面无横向溢出。等待图表渲染后核对三个断点标记。无外部请求。可选贡献结构缺失返回预期 404，本地服务和浏览器均退出 `0`，端口释放。[单月截图](../../build/acceptance/ic20/web5/batch-wide.png) · [窄屏趋势](../../build/acceptance/ic20/web5/trend-mobile.png) · [未知状态](../../build/acceptance/ic20/web5/unknown-mobile.png) · [交互结果](../../build/acceptance/ic20/web5/results.json) · [离线 HTML](../../build/acceptance/ic20/web5/trend-export.html) · [退出记录](../../build/acceptance/ic20/web5/exit.json) |
| MySQL | 临时 MySQL `8.4.11` 使用隔离合成数据，以只读账号按月核对完整组、评论截断组和旧形态组。相同内容重复导入得到已存在且一致。临时容器已停止并移除，端口释放。[读回结果](../../build/acceptance/ic20/db1/result.json) · [清理记录](../../build/acceptance/ic20/db1/cleanup.json) |

浏览器加载构建 `index-CJvZMsZR.js`（SHA-256 `d3a464af7f38ace44515016c32d0a193ac7626cea518d10485ec3c28ea6769f3`）及 `index-BWg4hCBu.css`（SHA-256 `4166bae7dfb3f5c18183bb9096003db8ee3f6132779421e7fd5b9a12523bc4aa`）。保留早期服务未就绪及测试脚本自身触发画布提示的记录，最终在新目录复验。已有两份未提交计划和一份测试文件按哈希复核。

真实仓库、跨平台评论语义、新原生 EXE、规模和模型研究有效性仍待验收。

## 评论分页的实际调用回归

2026-11-22 的离线演练经过原有 `GitHubClient` 分页校验。修复前，传入评论数字路径时在发出请求前报路径不可用，生命周期仍可汇总，首响原值为 `null`。早期评论夹具替换了分页层，因而没有触发此问题。修复后，评论使用同仓库数字路径继续读取下一页，原筛选参数和仓库绑定均须一致。定向回归覆盖同仓第 2 页及跨仓链接拒绝。[失败回执](../../build/acceptance/it22/rehearsal2/hexyl/result.json) · [分页回归日志](../../build/acceptance/it22/independent/issue-comment-pagination-test.log)

同一演练使用构造的事件和评论。修复后原始采集、新月投影及固定基期分别得到当月关闭量 2、月末积压 1、30 天关闭率 0.5、平均首次响应 0.5 天。[修复后演练](../../build/acceptance/it22/rehearsal3/results.log)
