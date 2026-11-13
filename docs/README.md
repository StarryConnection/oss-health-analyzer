# 项目文档索引

这里保存项目设计、开发、实验与论文支撑资料。生成的数据和报告不放在文档目录，仍由被 Git 忽略的 `data/` 管理。

## 从这里开始

- [完整项目交接（2026-11-13）](PROJECT_HANDOFF_2026-11-13.md)：当前源码基线、修订版开题对齐状态、候选程序、数据保护、验收边界和恢复开发路线；以下旧记录保留各轮历史状态。

- [非视觉功能完善（2026-10-16）](experiments/nonvisual_improvements_2026-10-16.md)：历史评分贡献精度与npm配置隔离修复，最新1111/5skip、前端220；不新增视觉/原生结论、不重建EXE。
- [离线续接与source-v1事实修复（2026-10-16）](experiments/offline_continuation_acceptance_2026-10-16.md)：最新1110/5skip、前端218，R3 A最终源浏览器、R4三月事实与键盘焦点；逐包原生及条件联网仍待验。

- [完整项目交接（2026-10-15）](PROJECT_HANDOFF_2026-10-15.md)：覆盖架构、启动、数据资产、版本/包、契约、可选栈、当前证据与接手优先级；0.8.0自动/构建已通过，最新分组原生仍待收口。
- [项目总览与快速开始](../README.md)：项目当前能力、数据流、运行方式和关键目录树。
- [毕设目录职责与存放规则](workspace_layout.md)：整个毕设目录的软件、文档、数据、发布包与历史归档导航。
- [开发手册](DEVELOPMENT.md)：环境配置、测试、敏感信息和提交约定。
- [运行比较与冻结导出](comparison_reading.md)：选择两种比较模式、逐项重试、身份/窗口/模型限制以及CSV和离线HTML。
- [本地隔离复验入口](local_validation.md)：默认全量/定向范围、真实退出码、Windows兼容及凭据保护。
- [Gitee / GitLab分析指南](platform_repository_analysis.md)：已实现的平台/实例、v2身份、凭据、缺失指标、控制读取、导入与CSV/HTML。
- [Gitee 0.4.0验收](experiments/gitee_repository_analysis_acceptance_2026-10-11.md)与[GitLab 0.5.0验收](experiments/gitlab_repository_analysis_acceptance_2026-10-11.md)：自动、合成、浏览器和原生通过；真实联网分项待验收。
- [系统架构说明](architecture/system_overview.md)：模块职责、数据契约和实现边界。
- [第二阶段：本地应用工作台与统一 CLI](stage2_local_studio.md)：计划 46–55 的范围、验收、安全边界和提交顺序。
- [Windows 桌面版](windows_desktop.md)：打包、运行、凭据输入、数据根目录与 WebView2 浏览器模式。
- [桌面优化计划 57–60 交付与验收](experiments/desktop_optimization_delivery_2026-10-02.md)：本轮工作区选择、共享成果导入、状态说明、构建身份与独立新包的当前证据。
- [桌面本地复验流程](desktop_local_acceptance.md)：独立构建、回归、真实页面/原生操作、快捷方式和关闭收尾的可重复步骤。
- [第二阶段集成验收记录及 2026-10-01 补充](experiments/stage2_acceptance_2026-09-30.md)：保留此前历史轮次，并记录新候选 native/browser、SDK 故障提示、用户确认和自然 ExitCode 1 收尾。
- [Plan54 Windows 桌面回退与故障验收](experiments/plan54_desktop_fallback_2026-10-01.md)：候选包 native/browser 与 SDK 故障门槛的实测结果；最终提示确认及资源释放已复核通过。
- [Plan52 四态任务页面验收](experiments/plan52_task_states_2026-10-01.md)：真实任务流、重启恢复、响应式截图和隔离清理记录。
- [Plan55 最终源码回归](experiments/stage2_regression_2026-10-01.md)：pytest、编译、CLI、前端、PS1 AST 与白名单特征扫描证据。
- [第二阶段交付汇总](experiments/stage2_delivery_2026-10-01.md)：Plans46–55 完成状态、回归数字、桌面包区分与外部授权边界。
- [第二阶段完成审计（含 2026-10-01 状态补充）](experiments/stage2_completion_audit_2026-09-30.md)：保留审计历史并汇总当前验收结论。

## 后续软件开发计划

- [四轮详细实施计划索引：37个小计划](plans/development_rounds_index_2026-10-12.md)：推进总纲的执行拆分，配套[共同执行/契约/验收约定](plans/development_execution_contract_2026-10-12.md)。沿用65–70、81–87；实时完成与待验收见[实施状态](plans/development_execution_status_2026-10-12.md)，计划文字保留编制时状态。
- [第1轮0.6.0离线验收](experiments/development_round1_acceptance_2026-10-12.md)与[交接](plans/development_round1_handoff_2026-10-12.md)：clean候选03、浏览器/原生、保护/退出、条件联网及后续集成责任。
- [第1轮：验收与使用闭环，8项](plans/development_round1_usability_2026-10-12.md)：限流修复、六类真实验收、工作区查看恢复、诊断预览/保存与70交付。
- [第2轮：资料库组织与比较，7项](plans/development_round2_library_comparison_2026-10-12.md)：筛选、收藏/备注、同平台/实例比较与可选比较导出。
- [第3轮：采集、成果与交付可靠性，11项](plans/development_round3_reliability_2026-10-12.md)：完整资源复用、性能测量、备份恢复和验证/CI分四组接续交付。
- [第4轮：趋势、贡献结构与模型验证，11项](plans/development_round4_analysis_value_2026-10-12.md)：事实摘要、贡献集中度/留存、验证工具及按条件的真实校准/首响。
- [后续发展与推进计划书：承接65–69，新增81–87](plans/project_development_roadmap_2026-10-11.md)：基于0.5.0实际交付，先补真实验收、上下文与诊断，再推进组织/比较、采集恢复/备份/自动化、趋势与模型验证。默认下一轮仅81 + 66 + 84，并按70验收；规划完成，功能待实施。
- [软件增强计划书：计划 62–70](plans/software_enhancement_roadmap_2026-10-08.md)：完整性、评分解释、界面导出及后续比较/恢复/社区指标/性能路线。默认首轮 62–64 与 70 已交付，65–69 仍待实施。
- [软件增强首轮交接](plans/software_enhancement_handoff_2026-10-11.md)：0.3.0 已交付范围、构建身份、分层验收与已知限制。
- [Gitee 仓库分析计划书：计划 71–75](plans/gitee_repository_analysis_plan_2026-10-11.md)：共享契约、采集、缺失评分及导出已实施，独立0.4.0包已验收；真实公开/私有联网待验收。
- [Gitee功能交接](plans/gitee_repository_analysis_handoff_2026-10-11.md)：最终包、提交、公共契约、保护和获准样本接续步骤。
- [GitLab 仓库分析计划书：计划 76–80](plans/gitlab_repository_analysis_plan_2026-10-11.md)：官方/HTTPS自建实例、子组与MR、凭据隔离已实施，独立0.5.0包已验收；四类真实联网及服务器兼容性待验收。
- [GitLab功能交接](plans/gitlab_repository_analysis_handoff_2026-10-11.md)：复用Gitee公共基础的实际状态、原生字段、兼容矩阵及待验收条件。

## 实验和论文支撑

- [真实样本实验说明](experiments/README.md)：2024/2025 实验设计、复现入口和结果限制。
- [实验数据字典](experiments/data_dictionary.md)：事件窗口、快照和人工参考标签的口径。
- [Spark/HDFS 验证记录](experiments/spark_hdfs_validation.md)：计划 27–30 的实际验证范围及限制。
- [Hive SQL 验证记录](experiments/hive_validation.md)：计划 33 的隔离拓扑、数据范围、校验口径和实跑状态。
- [论文资料索引](thesis/README.md)：实验章节草稿和可复现材料说明。

## 模块文档

模块详细操作说明与代码放在一起，便于维护：

- [本地应用共享编排](../src/project_health/application/README.md)
- [GitHub 数据采集](../src/project_health/ingestion/README.md)
- [数据标准化](../src/project_health/processing/README.md)
- [指标、健康度与实验工具](../src/project_health/analytics/README.md)
- [FastAPI 查询接口、可选 MySQL 后端与默认关闭的本地控制模式](../src/project_health/api/README.md)
- [Spark/HDFS 适配与物化](../src/project_health/bigdata/README.md)
- [Vue + ECharts 看板](../frontend/README.md)

数据目录中的 README 说明本地数据层用途；`data/annotations/README.md` 是人工标注操作指南。

## 历史记录

- [历史档案说明](history/README.md)：归档的项目计划、进度、发现和已完成改进计划。它们用于追溯，不代表当前开发顺序。
