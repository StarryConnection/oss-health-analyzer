# M4 候选前端接缝契约

基线d650a9d，后端M3已验证。按[批准计划](plans/next_iteration_scope.md)接入可选candidate-v1，不替换baseline／calibrated，不增加真实采集或模型训练。

## 固定数据接口

- 复用现有health／health-explanation API，model=candidate-v1；v2仍受保护control路径。候选列表标识 `candidate_health_available: true` 表示存在且通过严格后端校验，缺标识按未生成，不触发补算。
- 所有单运行前端snapshot追加可选 `candidateHealth`、`candidateExplanation`，缺失均null；比较证据结果追加可选 `models.candidate`，旧输入完全无候选时允许维持旧双模型投影。
- 成对健康／解释身份、run、范围、schema、模型ID必须一致，候选标签固定。只有一半存在、500或不一致不是“未生成”，不能静默丢弃。候选缺失不影响旧双模型，候选读取错误应清晰提示并阻止导出伪装完整快照。
- 候选模型参数在既有MODEL_FIELDS之外增加精确candidate_scoring块；固定curve/version/min_samples>=3/minimum_weight>=0.60/history_months=3和候选参考量，candidate/provisional/evidence由后端严格重建。前端只展示保存结果、验证输入和一致性，不重新给用户打分。
- 核心辅助模块 `frontend/src/candidateHealth.js` 提供 `validateCandidateSnapshot(snapshot)`：无候选对时返回null；合法成对候选返回校验后的只读描述；坏身份/配置/分数/解释/证据等抛Error。输入形状即现有snapshot+上述两字段，使用其repo/runId/schemaVersion/repositoryIdentity/startPeriod/endPeriod/summary/metrics/coverage。导出和比较均复用此入口，不各写评分验证规则。
- candidateHealth.js同时提供 `candidateModelParameters(model)`，合法候选返回包含candidate_scoring的固定参数投影，否则null；不建立任意模型注册系统。核心现有workspace身份校验及commitTimeBasis文档投影需包含候选，以阻止其不同来源／口径绕过门禁。
- 候选比较沿用来源／窗口／组件门槛，还比较完整参数、evidence输入／子项签名；仅同模型同口径可比，不做混合榜。未知／partial不提升为完整。旧事实摘要规则不接候选，新历史基期作为独立保存证据展示。

## 导出

- 旧两模型CSV列顺序不变，仅有候选时追加新列，并明确新版候选导出契约；无候选的旧快照保留旧输出。
- 冻结比较导出仅在有候选时升新契约版本，原版本仍可读；不可删掉候选字段后谎称是同一快照。HTML同时输出候选标签／未校准／完整参数、样本数、有效权重、历史基期、不可用原因，已有转义／CSV公式防护／commit口径门禁保持。
- dashboardExport.canExportDashboard 追加可选参数：candidateRequested、candidateHealth、candidateHealthReadFailed、candidateExplanation、candidateExplanationReadFailed、candidateExplanationNotFound。未请求且全无候选时保留旧逻辑；请求后坏配对/错误阻止导出。原生保存桥不重造。

## UI

- App.vue保留原两模型及默认图表；增加独立可选候选区/开关，不占用calibrated变量槽位。无候选旧运行显示“未生成候选”，不后台重算；有候选始终标明“candidate-v1 · 候选／未完成真实校准”。
- 独立candidate加载/错误/404状态，运行／工作区／月份切换的AbortSignal、代次与迟到响应保护复用现有机制；快照和导出必须带上述固定字段。初始候选开关可关闭，但已存在的候选不得在冻结结果中静默消失。
- ScoreExplanation展示reference为“参考量”而非封顶，保留耗时cap含义；展示evidence.history_basis的历史月份／活动值／中位数／差值，冷启动、unknown和不足时展示原因。ComparisonPanel用models.candidate独立候选表区，缺候选时清楚说明，不复用旧评分告警。
- 旧组件／使用指南必要文案更新；宽窄布局、键盘焦点、数字null/0和模型缺失可读。

## 文件归属与验收

1. data lane：candidateHealth.js、workspace.js、comparison.js、comparisonApi.js、comparisonLoader.js、commitTimeBasis.js；新test/candidateData.test.mjs。
2. export lane：export.js、dashboardExport.js、comparisonExport.js；新test/candidateExport.test.mjs。
3. UI lane：App.vue、components/ScoreExplanation.vue、ComparisonPanel.vue、UsageGuide.vue；新test/candidateDashboard.test.mjs。
4. 主代理独占package.json测试入口、整合、文档、生产build和视觉验收协调。每lane隔离worktree、只改所列文件；依赖辅助模块尚未到位时可做语法/SFC静态检查，缺失的跨lane动态验证如实交接，主树整合后统一执行，禁止复制不稳定未交付源码或假报通过。

候选fixtures只用明确合成输入，可从Python候选测试辅助生成到各自ignored目录，不读取真实workspace或标注。实现完成后主树npm实际入口、独立生产build、浏览器真实交互必须通过；M5再做clean同源新包及原生交付，构建通过不代替视觉。

## M4 整合补充（2026-10-18，主树实测）

- 解释字段纳入校验：`validateCandidateSnapshot` 现在同时核对解释中的参考量／封顶／公式文案／标签／单位，以及月度变化（`change`）的分数差、舍入差与各分项贡献／有效权重；`period_signature` 由前端按同一 canonical JSON 规则重算后比对，失败报 `candidate_period_signature_mismatch`。这些校验只证明文档内部一致，不代表来源真实性。
- 冻结比较导出：候选导出契约版本（2）的 CSV 追加 `candidate_presence` 列；未成功读取的候选行保留 `not_read`，HTML 明确区分“未读取”与“未生成”。
- 若运行清单标记候选存在、但选中运行全部读取失败，冻结导出报 `candidate_presence_unreadable` 并拒绝降级为旧契约版本，避免把读取失败写成“旧运行无候选”。
- 候选比较单元格是“分项→分数”对象而非旧模型的组件数组；导出投影需归一化两种形状（曾导致两候选运行比较导出 TypeError，已修复并回归）。
