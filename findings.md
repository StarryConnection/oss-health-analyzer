# Findings & Decisions

## Requirements

- 初始化毕业设计项目骨架，不实现完整业务功能。
- 支持未来接入 GitHub API、GH Archive、HDFS、Spark、Hive、MySQL、FastAPI、Vue 和 ECharts。
- 当前优先保证普通本地 Python 环境可开发。
- 所有 Token、密码和本地环境信息通过环境变量管理。
- 忽略虚拟环境、IDE 文件、日志、大型原始数据和 Hadoop/Spark 临时产物。

## Research Findings

- 仓库根目录为 `D:\作业\毕设\项目`，已有 `.git`，当前没有业务文件和提交。
- 上级目录中的项目总结位于 `D:\作业\毕设\项目文档\选题初始总结.md`，主题是 GitHub 开源软件项目活跃度与健康度分析。
- 当前“项目”目录为空，因此没有已有代码、配置或接口需要兼容。
- 参考目录中的校园二手交易平台开题报告仅作为格式样张，不作为本项目需求。

## Technical Decisions

| Decision | Rationale |
|----------|-----------|
| `src/project_health` 作为 Python 包根目录 | 避免根目录模块名冲突，便于后续测试和部署 |
| `api` 只放 FastAPI 入口与路由，`ingestion` 只负责采集，`processing` 负责清洗聚合，`analytics` 负责评分与趋势 | 保持职责边界清晰，后续替换数据源或计算引擎时影响面小 |
| `data/raw`、`data/processed`、`data/curated` 只保留说明文件 | 提前约定数据分层，但不把真实数据提交到 Git |
| 第一阶段依赖 FastAPI、Uvicorn 和 Pytest | 提供本地 API 开发和最小验证能力，暂不强制 Spark/Hadoop/MySQL |
| Vue 前端仅保留目录说明 | 当前请求只做项目骨架，不生成没有实际功能的前端代码 |
| 健康度首版拆为活动度、协作度、响应度三个组件 | 覆盖现有月度指标，同时保持评分规则简单、可解释和易测试 |
| 评分采用固定上限归一化、0–100 分和四级等级 | 当前没有足够样本校准复杂模型，先提供可运行的基线，避免伪造精确结论 |
| 响应度只使用有效生命周期样本，缺失时按可用组件重算 | 缺少 Issue/PR 关闭或合并样本不等于健康度为零 |
| 趋势用相邻月评分差值，绝对变化达到 5 分才标记上升或下降 | 使用标准库即可实现，后续可在历史样本充足后替换为更稳健的趋势模型 |
| 健康度结果写入同一指标运行目录的 `health.json` | 复用现有数据分层和运行标识，不创建额外结果目录 |
| API 读取根目录由 `CURATED_DATA_ROOT` 控制，默认值为 `data/curated` | 本地无需额外配置，部署时可以安全替换数据位置 |
| API 通过 owner、repo、run_id 构造并校验根目录内路径 | 避免把任意本地路径暴露给 HTTP 请求 |
| 月度筛选是包含起止月份的 `YYYY-MM` 区间 | 与现有 `metrics.jsonl` 的自然月记录保持直观一致 |
| 健康度筛选重新生成 periods 的 baseline、相邻变化和整体摘要 | 让 API 响应严格对应用户请求的时间范围 |
| 健康度参数集中放在 `config/health_models.json` | 让模型版本、权重、上限和阈值可审查、可复现，不新增运行时依赖 |
| 使用冻结的 `HealthModelConfig` 和只读映射承载参数 | 防止评分过程意外修改模型配置，并保持调用方接口简单 |
| 保留 baseline-v1，calibrated-v1 使用独立的 `health-calibrated.json` | 避免覆盖已有 `health.json`，保持 FastAPI 当前查询契约不变 |
| 没有人工标注数据时采用固定场景约束与单因素敏感性分析 | 能验证评分方向、边界和缺失数据处理，但不会伪装成最终论文校准 |
| calibrated-v1 只将组件权重调整为 0.35/0.35/0.30 | 适度提高响应度影响，控制候选模型相对 baseline 的变化范围 |
| 批量采集配置使用 `schema_version: 1` 和仓库字符串数组 | 保持配置足够清晰，避免在没有实际需求时引入仓库元数据层 |
| 批量运行前一次性校验所有仓库、日期和分页参数 | 防止配置错误导致不完整或不可比较的实验数据 |
| 批量采集串行复用一个 GitHub 客户端 | 遵守现有 API 采集的串行策略，降低限流和并发控制复杂度 |
| 单个仓库失败后继续，批量 manifest 仍标记失败 | 兼顾样本获取效率和实验结果可信度，不隐藏部分失败 |
| 批量 manifest 只保存相对运行目录、状态和脱敏错误 | 避免泄露 Token 或本地路径，同时保留后续批量处理所需索引 |
| 批量本地流水线只接受计划 7 manifest，不扫描整个 `data/raw` | 避免混入其他批次或手工目录，确保实验输入范围可追溯 |
| 流水线复用现有 `process_run()`、`calculate_metrics()` 和 `calculate_health()` | 避免复制标准化、指标和健康度规则，降低单运行与批处理结果分叉风险 |
| 单仓库按 processing → metrics → baseline-v1 → calibrated-v1 顺序执行 | 保持阶段依赖明确；某阶段失败时跳过依赖阶段但继续其他仓库 |
| 既有 processed、curated 或 health 输出不覆盖，部分失败仍生成报告 | 保护历史实验结果，同时保留成功样本和失败阶段供排查 |
| 跨仓库报告只保存相对目录、指标摘要、模型排名和分数差值 | 避免暴露绝对本地路径、复制大型月度数据或引入敏感信息 |
| baseline-v1 和 calibrated-v1 同时生成并按分数、仓库和运行 ID稳定排序 | 让候选模型比较可复现；当前报告属于本地实验结果，不代表最终论文结论 |
| 采集窗口边界必须贯穿 raw → processed → curated | Issue/PR 可以在窗口内创建、在窗口外关闭或合并；指标层只统计窗口内动作，标准化层仍保留完整时间供审计 |
| 旧 processed manifest 缺少窗口时不强制重写历史结果 | 指标 CLI 保持向后兼容；计划 9 实验评估器会把缺少窗口的运行排除，避免旧语义进入论文样本 |
| 计划 9 评估器固定读取 `config/repositories.experiment.json` | 让仓库集合、窗口、分页参数成为可复现实验输入，避免把 `octocat/Hello-World` 等冒烟样例当成论文主样本 |
| 实验质量门槛要求 pipeline 四阶段、manifest 状态、窗口、身份、指标月份和双模型输出全部有效 | 实验报告只比较可追溯且结构完整的运行；失败仓库仍保留排除原因，不静默丢弃 |
| 实验报告只保存指标摘要、模型摘要和窗口审计计数，不复制标准化 raw 对象 | 控制报告体积并避免敏感字段、绝对路径和完整原始数据进入实验材料 |
| 没有人工标注时实验报告固定 `provisional: true` | 当前结果只支持真实样本验证、排名稳定性和候选模型筛选，不能直接作为最终论文结论 |

## Issues Encountered

| Issue | Resolution |
|-------|------------|
| 计划文件首次误写到仓库上级目录 | 已删除上级误写文件，并将规划记录放入当前仓库 |

## Resources

- 项目需求依据：上级目录 `项目文档\选题初始总结.md`
- Git 仓库：当前目录 `D:\作业\毕设\项目`

## Plan 9 Real Collection Notes

- 首次真实采集显示 `django/django` 和 `pandas-dev/pandas` 在第 100 页仍有后续数据；论文实验配置将 `max_pages` 调整为 500，以避免高活跃仓库被提前截断。
- 本次上限调整只影响实验采集的安全容量，不改变仓库集合、每页 100 条、2025 年窗口、时间过滤或指标定义。
- Issues API 的 `since` 表示最后更新时间，现作为服务端候选范围下限；本地继续用 `created_at` 做最终窗口过滤，既减少历史分页，又不会把旧 Issue 因近期更新计入实验。
- 实验审计读取 JSONL 时必须使用文件迭代而不是 `str.splitlines()`；GitHub raw 文本可能包含 `U+2028`，后者会把一条合法 JSON 记录误拆成多行。

## Plan 10 Annotation Notes

- 人工标注单位固定为 repository-month，首轮使用计划 9 的 5 个仓库和 2025 年 12 个月，共 60 条样本。
- 标注模板只预填仓库和月份；等级、置信度、理由和标注者留空表示待完成，不能把空值当成 `unknown`。
- 标注文件采用标准库 CSV 解析。重复键、非法等级、非法置信度、未知样本和列结构错误整批拒绝，避免静默改变样本分布。
- 多标注者对同一 repository-month 使用多数投票；最高票并列时共识为 `unknown`。置信度只记录，不改变票数。
- 当前先做标注覆盖、共识和 baseline-v1/calibrated-v1 评估，不自动搜索权重或修改 `config/health_models.json`。
- 人工标注数据和评估报告放在被忽略的 `data/annotations/`、`data/reports/annotations/`，报告不复制标注理由和标注者姓名。
- 标签评估只读取计划 9 实验报告和 curated 下的 `health.json`、`health-calibrated.json`，不重新计算健康度，保证人工评估不会产生隐式数据变化。
- 分类标签固定按 `healthy`、`stable`、`warning`、`risk` 排列；混淆矩阵行是人工共识、列是模型预测，未观测类别的指标使用 `null`。
- 结构正确但未完成的标注报告状态为 `draft` 并返回 0；60 个非 `unknown` 共识且至少三类等级才标记为 `usable_for_calibration`，但仍不自动改权重。
## 计划 11：Vue + ECharts 本地健康度分析看板

- 采用 Vite 开发代理将前端 `/api` 转发到 `127.0.0.1:8000`，保持 FastAPI 现有接口契约，不在初始化阶段增加 CORS、鉴权或新的后端写接口。
- 前端只通过 API 获取数据，不读取 `data/raw`、`data/processed`、`data/curated`，因此页面不会绕过后端校验或修改结果文件。
- 运行列表由 API 返回，仓库和运行 ID 不硬编码；月份筛选使用 API 的闭区间语义。
- 健康度请求独立于摘要和指标请求。缺少 `health.json` 时保留指标展示并显示重试提示，避免健康度缺失阻断看板基本功能。
- ECharts 的 null 数据保持为断点，不把缺失的响应度样本错误显示为零。
- 第一版默认展示 baseline-v1，calibrated-v1 和跨仓库比较留在后续独立功能，控制前端复杂度。

## 计划 13：论文实验材料导出发现

- 计划 9 实验报告保存仓库级指标汇总、数据质量、健康度模型摘要和跨仓库比较，不包含每个 repository-month 的完整数值指标。
- 计划 10 标注评估报告保存 60 个 repository-month 的共识等级和模型预测等级，不保存 Commit、Issue、PR 等月度数值。
- 为生成计划要求的 monthly_metrics.csv，导出器需要读取已有 data/curated/<repo-slug>/<run-id>/metrics.jsonl 和两个健康度文件；仍不读取 data/raw、data/processed、.env 或网络。
- 导出器只复制必要的聚合字段，不复制 raw 数据、标注理由、标注者姓名或完整 CSV；data/curated 仅作为已经完成的本地结果输入，不会被修改。
- 论文材料包必须保持 provisional=true，表示可复现的候选模型实验材料，不代表最终论文模型结论。
- 真实实验报告的 metrics 结构只有仓库级 totals 和 snapshot；月度数值必须从对应 curated 运行目录的 metrics.jsonl 读取，月度健康度分数和组件来自两个 health 文件。
- 真实四位标注评估报告的 items 仅保存 repository-month 的共识等级和模型等级，导出时可直接保留这些聚合等级，但不复制标注理由、标注者或完整输入 CSV。
- 计划 13 的真实导出已生成 5 个文件类别和 60 条月度记录；导出目录位于 data/reports/thesis/health-v1-2025，且被 data/reports/ 忽略。
- 仓库比较表按整体分数降序计算排名，CSV 行本身按 repo、source_run_id 稳定排序，避免历史报告顺序影响材料复现。
- 导出失败时在临时目录中止并清理，不覆盖已有输出目录；输入报告和 curated 文件保持只读。
