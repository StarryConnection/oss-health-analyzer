# 可选贡献结构扩展契约

本模块提供 contributor_structure 可选扩展的纯计算、校验及产品接入契约。它不改写核心 13 项月度指标、两种历史模型或旧 curated 文件；未包含此扩展的既有 v1/v2 成果仍按原规则读取。

## 接入状态（2026-10-15兼容修补轮）

| 环节 | 状态 | 入口 |
| --- | --- | --- |
| 落盘 | 已接入 | `analytics/cli.py --contributor-structure` 显式写出 `contributor-structure.json`；普通分析任务不自动生成扩展 |
| 受保护读取 | 已接入v1/v2并完成自动回归 | v2为 `/api/v1/control/repositories/{repository_id}/runs/{run_id}/contributor-structure`；v1为 `/api/v1/control/projects/{owner}/{repo}/runs/{run_id}/contributor-structure`；均校验会话与Host/Origin、大小/重复键/路径及文件身份，未生成返回404，不增加匿名扩展路由 |
| 导入 | 已接入 | 进入 curated 可选文件白名单，按本契约**单独严格校验**，不靠忽略额外字段加载 |
| 归档与恢复 | 已接入并补严格校验 | 发布/暂存前单独校验扩展；含扩展的新归档使用格式2，核心归档保持格式1；当前读取端兼容原合法1与2，未知归档版本明确拒绝；详见[格式](curated_backup_format.md) |
| 前端展示 | 已接入 | 数据层、投影层、`ContributorStructurePanel` 与看板挂载；缺失与读取失败分别提示 |
| 导出投影 | 已接入 | `contributorStructureExportRows` 按快照口径校验身份与月份，越界一律返回 null |
| 导出列（CSV/HTML） | 已接入 | CSV 10 个 `contributor_structure_*` 列与 HTML“贡献结构（可选扩展）”小节共用 `contributorStructureExportRows`；缺失时 CSV 留空、HTML 不输出小节 |
| 浏览器验收 | 原合成v2已记录，本轮兼容修补待复验 | 原Playwright/Edge 1440/390、有/无扩展、快速切换、CSV/HTML结果见[10月13日记录](experiments/contributor_structure_browser_acceptance_2026-10-13.md)；该证据不替代本轮v1与独立扩展版本的复验 |

受保护读取的路由登记是这次验收才发现的缺口：`get_platform_detail(kind="contributor-structure")` 早已实现，但 `api/control.py` 的明细路由元组漏登记该 kind，前端请求恒 404。路由与测试已补齐（同一提交）。

接入边界：扩展始终是**可选**文件——缺少它不影响导入、归档、恢复、读取与展示。带可核验 `source` 的v1与v2运行均可显式生成；扩展自身 `schema_version` 始终为1，`curated_schema_version` 才是其附属成果的1或2。API不能用curated身份覆盖扩展版号，前端及导出同时核对扩展版本、curated版本、repo/run、v2完整实例身份和月份范围；缺失、401/403与数据无效分别显示。现有15个curated成果虽为v1，不能生成扩展的原因是**没有source证据**，不能据此把所有v1成果当作不支持。当前验证使用合成数据；真实联网依用户选择继续待验收。

接口为：

    build_contributor_extensions(summary, metric_rows, commits) -> dict
    validate_contributor_extensions(value, *, summary, metric_rows) -> dict

调用方必须先用当前 curated 严格校验器验证 summary 与 metric_rows。构建器还会再次核对 schema、仓库/运行身份、source、指标月份和 commit 记录归属。v2 扩展必须携带与 summary 完全一致的六字段 repository_identity；v1 仅允许既有 GitHub.com legacy identity。v2 每行指标须有同一 repository_id。缺少 source 的历史摘要不可重新构建扩展；调用方保留原摘要且不附加扩展。

扩展对象只有以下顶层字段：schema_version=1、固定 kind="contributor_structure"、curated_schema_version、repo、source_run_id、固定形状 source、按原指标月份排列的 periods，以及 v2 必需的 repository_identity。未知字段、版本、身份、source 引用或月份会被拒绝。

source 仅引用 commits 资源的来源 schema、UTC 请求窗口、采集/处理/作者身份状态、计数及快照时间。如果当前 source 有严格校验过的 `resource_provenance` commits 项，扩展也会在 `source.resource_provenance` 原样保留该固定白名单证据（collected/reused、必要时的固定原因码、来源 run/身份、snapshot/reuse 时间及 digest/fingerprint）；不复制其他资源 provenance、自由文本错误原因或整份 source 元数据。v1 source 没有独立 actor identity 状态时，该字段保留 unknown；不会将其提升为 complete。采集或处理不完整时，扩展保留已观察计数和覆盖信息，但完整性依赖的份额为 null。

每个 period 与一个现有指标月严格对应，包含 UTC 窗口状态、观察/可辨识/未知作者和 bot 计数、账号 ID 覆盖率、计算状态/原因、Top-1/Top-3 集中度和相邻月留存。集中度分母仅为“有稳定平台账号 ID 且不是已确认 bot”的 commit。GitLab commit 的 name/email 不作为身份；昵称、显示名、email 和 committer 身份都不作为作者键。扩展不写入账号 ID、login、email、原始作者对象、commit 内容或 record ID。

完整且非空的可辨识提交集合才有 Top-1/Top-3 份额；完整空月仍将集中度份额保留为 null，原因是没有可辨识的非 bot commit。完整且非空的基期后接完整空当前月时，留存率为 0.0。缺少相邻上月的 retention 字段为 null，retention_reason="previous_month_not_in_metrics"。不可用、截断、处理有无效记录、月窗口不完整时保留原因和观察计数，并将依赖完整性的份额设为 null。

校验器除精确字段白名单与身份/source/month scope 外，还检查非负整数、0..1 比例、coverage 分数、Top-1/Top-3 计数与分母、留存交集与分母关系。其校验不会尝试从 metric rows 反推作者，也不能单独证明构建时提交的 processed commit 集合完整；构建器通过同 run 标识、唯一 record ID、UTC 时间窗口及 source 中的 processed commit 数进行绑定。

该模块不负责落盘，也不负责决定可选扩展文件名或 API 响应结构。接入端应以 strict whitelist 单独验证扩展；无扩展仍是合法旧成果。未知扩展版本必须清楚报 unsupported/invalid，不能通过忽略额外字段来加载。
