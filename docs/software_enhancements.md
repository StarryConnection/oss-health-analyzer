# 软件增强使用与成果契约

本指南对应计划62–64。功能的实际验证状态见当轮验收记录；旧成果不会自动重算。

## 数据覆盖

看板和资料库将来源完整性与“是否有月度成果”分开显示。0 保留为原值，null 表示没有可计算值，预期月份缺少成果行时不补写0。

- 完整：整个月处于请求的UTC左闭右开窗口中，五类资源的采集和处理证据满足要求。
- 部分：窗口只与该月部分相交，或已知资源/处理结果存在缺失、失败或无效记录。
- 缺少覆盖：成果月份在已知请求窗口之外。
- 未知：旧成果缺少可证明的来源元数据；不会将观测到的首末事件月当成请求窗口。

完整只描述本次既定资源和窗口，不表示GitHub的所有事件均被覆盖。贡献者和发布含快照口径；关闭/合并时长按创建月份队列统计，样本受采集截止时间影响。

summary.json 保持 schema_version=1，允许一个严格可选的 source 扩展。扩展采用 source.schema_version=1，只包含UTC requested_window.start/end_exclusive 与固定的 commits/issues/pull_requests/contributors/releases 证据。采集记录只允许状态、分页次数、获取/写入/跳过计数；处理记录只允许状态和输入/写入/无效/重复/跳过计数及固定原因代码。未知字段或不一致计数会被拒绝，秘密、URL和本机路径不进入来源对象。旧版不含source的合法四类成果继续可读、可导入；不增加第五种必需文件。

新增只读接口：

    GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/coverage?start_period=YYYY-MM&end_period=YYYY-MM

返回版本、身份、请求窗口、整体状态、逐月窗口状态/完整性/has_metrics、资源依据和统计限制。筛选参数沿用现有的闭区间月份契约。已知覆盖完整但没有物化成果的月会返回 has_metrics=false；核心13项指标及原有健康度文件保持原样。/runs 增加 coverage_status 简短摘要，文件与可选MySQL后端使用同一口径。覆盖读取不扫描raw；MySQL JSON副本可保留source，Hive/Spark继续按既有核心字段投影。本轮未启动可选后端时，其在线状态另列待验。
