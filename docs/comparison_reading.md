# 比较与冻结导出

在侧栏进入“运行比较”，选择比较模式和运行。仓库比较接受同平台、同实例的 2–4 个不同仓库；运行比较接受同一稳定仓库身份下的两次运行。同名路径在不同实例具有不同身份，不能合并为一个仓库。旧 GitHub v1 结果的身份及未知来源沿用兼容规则。

选择后，页面分别显示每项的读取状态。单项读取失败可单独重试；其他成功项仍可查看。切换工作区、选择或月份会取消旧读取，迟到响应不能替换当前结果。离开比较页查看某月评分解释后，可回到比较页继续原选择。

指标表保留原 13 项指标、单位、来源完整性及缺失原因；GitLab 使用 MR 文案。完整空资源可以产生 `0`，不可用或不完整资源保留 `null`。排名与差值需同时满足窗口、模型参数、可用组件和来源可比性；条件不足时页面说明原因。Gitee/GitLab 评分沿用迁移公式，尚未针对这些平台校准。

使用“导出比较快照”生成待保存内容，再保存 CSV 或 HTML。冻结后更换选择或月份不改变这次待保存内容；每次冻结保留完整身份、窗口、逐项状态、来源/缺失原因及内嵌模型参数。CSV 可供后续核对，HTML 可离线打开；窄屏长表在表格区域内横向滚动。桌面使用现有原生保存对话框，浏览器使用下载。取消或写入失败时保留已有目标文件，并可再次保存同一冻结快照。

## 成果读取契约

`frontend/src/comparisonApi.js` 提供 `readRunSnapshot(run, options)`，读取一个已选运行的比较输入。它只读现有 API，不要求 PAT、不启动采集，也不保存缓存。调用方传入资料库中的原始运行条目；R2 比较加载器负责并发上限、逐项状态、重试以及工作区/选择/月份代次隔离。

## 输入与输出

输入运行由现有 `runFromAnalysisItem` 校验。v2 必须具有受验证的六字段 `repository_identity`，读取时使用其 `repository_id`。旧 v1 只接受合法 GitHub 仓库条目，并继续使用原有 `/projects/{owner}/{repo}/runs/{run_id}/...` 路由；v2 使用受保护的 `/control/repositories/{repository_id}/runs/{run_id}/...` 路由。v2 身份无效时直接拒绝，不降级到 v1。

`options` 接受 `startPeriod`、`endPeriod`（都为空，或都是合法 `YYYY-MM` 且起始不晚于结束）以及可选 `AbortSignal`。每个读取同时请求 summary、metrics、coverage，以及 baseline/calibrated 两模型各自的 health 与 health-explanation，最多七个 GET 并行。月份参数原样传入现有接口；取消信号传给全部七项。

成功结果恰含以下 13 个原始字段，可直接传给 `buildRunEvidenceSnapshot`：

```text
schemaVersion, repositoryIdentity, repo, runId, startPeriod, endPeriod,
summary, metrics, coverage, health, healthExplanation,
calibratedHealth, calibratedExplanation
```

v1 的 `repositoryIdentity` 为 `null`。summary、metrics、coverage 均必需；任一请求失败或身份、月份、文档形状校验失败，整项读取失败。两模型的 health 与 explanation 各自成对：只有同一模型的两个真实 404 才表示该模型结果可选缺失，并返回 `null/null`。单边 404、403、其他 HTTP 错误、畸形文档或内部 run/repository/model 不一致都会失败。

所有成功文档在返回前交给 `buildRunEvidenceSnapshot` 做现有严格校验；公开错误仅使用固定 code/message，不拼接服务端 detail、凭据或请求正文。v2 请求沿用 `api.js` 的同源控制会话头；适配器不发送 PAT、Authorization 头或请求体。调用方取消时拒绝为固定取消错误，过期结果由加载器按 signal 和代次丢弃。
