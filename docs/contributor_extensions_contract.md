# 可选贡献结构扩展契约

本模块提供 contributor_structure 可选扩展的纯计算与校验接口。它不改写核心 13 项月度指标、两种历史模型或旧 curated 文件；未包含此扩展的既有 v1/v2 成果仍按原规则读取。API、导入/导出、备份和前端接入由主代理另行协调。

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
