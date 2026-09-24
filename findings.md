# 发现与决策

## 需求
- 读取 `data/annotations/README.md`。
- 完成 `health-v1-2025.csv` 的全部人工标注。
- 在原目录下新建 `人工标注` 文件夹并保存结果。
- 不改动原始 CSV。

## 研究发现
- CSV 共 60 条记录，覆盖 5 个仓库、2025-01 至 2025-12；表头严格为 `repo,period,expert_level,confidence,reason,annotator`。
- 源模板的 60 行均未标注；`repo` 和 `period` 已按固定顺序生成，不能修改、删除或重排。
- 人工等级必须综合活跃度、协作度、响应度和趋势，不能只看 Commit、Release 或模型等级。
- 允许等级：`healthy`、`stable`、`warning`、`risk`、`unknown`；置信度必须在 0 到 1 之间；已标注行必须有 annotator。
- `null` 响应时长表示样本不足，不等同于 0 分；`unknown` 只用于确实无法可靠判断，不应替代漏标。
- 重点指标：commit、issue opened、PR opened/closed/merged、merge rate、active contributors、issue close median、PR merge median、两个时长样本数、release。
- 源 CSV SHA256：`AD958BE1B08C974B4D9BA7CEDACAD803ADA68C5E284882351C69AF8AE0D2C995`。
- 5 个实验运行均覆盖完整 12 个月，处理状态成功，没有 invalid、duplicate 或 skipped 记录；Django 的 Issue/Release 资源为空，需要避免把该缺失机械判为低健康。
- Django：全年 Commit、PR 和贡献者规模高，PR 合并用时多为 1–5 天；11 月 PR 激增但合并率降至 0.24，12 月回升至 0.57，整体正常但 11 月需要降级关注。
- FastAPI：1–2 月和 6 月后总体高活跃；3 月 Issue/PR 响应显著变慢，4–5 月活动量较低；12 月各项显著增强。
- Flask：规模较小且波动明显，多个月 Commit 为 0–1、PR 合并为 0；5 月和 8 月活跃/协作明显改善，但 8 月 Issue 中位关闭时长约 33 天；11 月 PR 合并中位约 59 天且合并率约 0.07。
- pandas：全年事件和贡献者规模很高；1–7 月协作与响应整体强，8 月 Issue 关闭中位约 34 天，10–11 月合并率/响应有所回落，但仍保持高活动和大量合并。
- Requests：总体为中低活动但持续维护；6 月表现最强，11 月 Commit 和合并均为 0且 Issue 关闭中位约 23 天，12 月仍无 Commit/合并但 Issue 响应恢复很快。

## 技术决策
| 决策 | 理由 |
|------|------|
| 先验证源文件结构，再写结果 | 防止列错位、编码变化或遗漏记录 |
| 模型健康度仅作旁证 | README 明确要求人工先依据指标独立判断，不能直接复制模型等级 |
| annotator 使用 `AI-1` | 使用稳定、非敏感且可与未来人工标注者区分的标识 |

## 遇到的问题
| 问题 | 解决方案 |
|------|---------|

## 资源
- `data/annotations/README.md`
- `data/annotations/模板/health-v1-2025.csv`

## 计划 10：最终标注评估发现

- 最终标注源文件位于 data/annotations/人工标注/health-v1-2025.csv，包含 60 个完整 repository-month 样本。
- 该文件的当前 SHA-256 为 54C693B072B56C4B5F59622D42592CB59251059E935E373060D0ABD17DEC2263；评估前后保持一致。
- 评估直接读取人工标注源文件，不复制到空白模板路径，避免覆盖模板或产生不必要副本。
- 计划 9 最终实验报告状态为 success，5 个仓库均 eligible，且每个仓库有 12 个月健康度记录。
- 评估报告写入 data/reports/annotations/health-v1-2025-final.json，状态为 success，usable_for_calibration 为 true，provisional 为 true。
- 60 条样本均有非 unknown 共识标签，覆盖 4 个健康等级，consensus coverage 为 1.0。
- baseline-v1 的 accuracy 为 0.6833、macro-F1 为 0.6738；calibrated-v1 的 accuracy 为 0.6500、macro-F1 为 0.6214。
- calibrated-v1 相比 baseline-v1 的 accuracy 差值为 -0.0333，macro-F1 差值为 -0.0524；当前数据不支持将 calibrated-v1 直接替换为默认模型。
- 当前只有一名标注者，multi_annotated_sample_count 为 0，raw_agreement_rate 为 null；报告不能解释为多人一致性验证。
- 评估报告不保存标注理由、标注者姓名、绝对路径、Token 或密码。
- 现有模型配置、summary、metrics 和 health 输入结果均未修改。

### 记录说明

- 早期记录中的旧 SHA-256 对应先前版本的标注文件；本节以当前用户提供的最终源文件校验值为准。
- 后续增加标注者时，应从空白模板建立独立文件，不能以当前已完成标注文件作为对方的填写起点。

## 计划 10：三位标注者共识发现

- 第三份源文件为 data/annotations/人工标注/health-v1-2025-annotator-3.csv，60 条记录完整且样本键与前两份一致。
- 三份标注者标识互不重复，三份文件均通过现有 annotation validator。
- 三份文件合并到 data/annotations/工作文件/health-v1-2025-3-annotators.csv，仅用于离线评估，三份源文件保持不变。
- 三方共识中 54 条形成明确多数，6 条出现三个不同等级的平票。
- 平票规则将这 6 条记为 unknown，因此共识覆盖率为 0.9，评估报告必须保持 draft。
- 6 条平票样本为 fastapi/fastapi 的 2025-03、2025-07，pallets/flask 的 2025-10、2025-11，以及 psf/requests 的 2025-05、2025-06。
- 三方共识分布为 healthy 27、stable 17、warning 9、risk 1、unknown 6。
- 在 54 条非 unknown 共识样本上，baseline-v1 accuracy 0.7037、macro-F1 0.7764；calibrated-v1 accuracy 0.6296、macro-F1 0.6947。
- 当前数据中 baseline-v1 的标签预测表现优于 calibrated-v1，但仍不能据此宣布最终模型。
- 三位标注者足够进行初步模型比较；若要满足 60/60 非 unknown 正式门槛，需要对 6 条平票样本进行额外复核或采用预先定义的专家裁决规则。
- 合并 CSV 与三方评估报告均被 Git 忽略，不包含绝对路径、Token 或密码。

### 三方源文件 SHA-256

- 标注者 1：54C693B072B56C4B5F59622D42592CB59251059E935E373060D0ABD17DEC2263
- 标注者 2：A5B4F0998A7CA0494D356536793AF01162B8935730BD2D10F3A0FFE62A6BB238
- 标注者 3：52985FABEEA6F583AF8BA749B76774A3FB6A50005C43FFC6948C1AAA5428C9ED

## 计划 10：四位标注者复核发现（2026-09-17）

- `data/annotations` 当前按用途整理：`模板`、`人工标注`、`工作文件`、`说明`。四份源 CSV 均继续位于 `data/annotations/人工标注`，源文件路径和内容保持不变。
- 四位输入合计 186 条记录：前三份各 60 条，第四份只复核原三方平票的 6 条。合并工作文件为 `data/annotations/工作文件/health-v1-2025-4-annotators.csv`。
- 四位评估报告为 `data/reports/annotations/health-v1-2025-4-annotators.json`，60 个样本均形成非 `unknown` 共识，覆盖 4 个健康等级，达到当前评估门槛。
- 单标注一致性统计为：60 个样本均有多条标注，50 个样本存在等级冲突，10 个样本全体一致，raw agreement rate 为 0.1667。该指标反映当前标注意见差异，不能解释为模型准确率。
- 第二份源 CSV 内部存在 57 条 `标注者2` 和 3 条 `A` 两种 annotator 标识。本次未修改源文件，也未擅自判断这两种标识是否属于同一人；正式论文统计前需要确认并统一标识语义，否则一致性统计应谨慎解释。
- baseline-v1 在当前 60 个样本上的 accuracy 和 macro-F1 均高于 calibrated-v1，但这只是单个年度、有限仓库和当前标注输入下的候选模型比较，报告继续保留 `provisional=true`，未修改模型配置。
- 评估报告只保存必要的聚合结果和等级摘要，不保存标注理由、标注者姓名、原始 JSON 或绝对路径。

## 计划 12：实验报告整合与看板增强决策（2026-09-17）

- 报告查询层只扫描 REPORTS_ROOT/experiments 和 REPORTS_ROOT/annotations，列表跳过损坏或结构不完整的临时 JSON；详情请求对同类错误返回明确的 500/404。
- 报告 ID 和项目路径均按安全标识校验，API 返回聚合摘要，不返回绝对路径、原始 JSON、标注理由、标注者姓名、Token 或密码。
- 健康度接口通过 model 参数映射到既有 health.json 和 health-calibrated.json；默认路径和 baseline-v1 语义保持不变。
- 前端报告由用户明确选择，默认只在合法报告中优先选择 success；draft、failed 和空列表均保留可见状态，不后台切换到未知报告。
- 单项目筛选同时请求两个模型；候选模型不可用时不阻断 baseline-v1、summary 和 metrics 展示。
- 跨仓库排名复用报告的稳定规则：非空分数优先、分数降序、repo 升序、source_run_id 升序。
- 计划 10 的文档和标注资料在工作区已有未提交变更，本次前端 Commit 只纳入计划 12 的增量，避免把历史人工标注内容混入功能提交。
- 浏览器自动化工具在当前环境初始化失败，且无可用浏览器或项目 Playwright；本次前端验收以 npm 构建、HTTP 联调、静态检查为证据，视觉验收仍待具备浏览器环境后补充。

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

## 计划 14：多年度实验发现

- 现有 experiment evaluator 以前默认读取 2025 配置；新增可选配置参数后，保留默认行为并允许独立验证 2024 年窗口。
- 2024 配置与 2025 保持同一固定仓库集合和分页上限，只改变完整年度窗口，避免年度比较混入样本差异。
- longitudinal comparator 要求两份报告均为 success、均有 12 个月数据、仓库集合一致且包含固定 5 个仓库；否则拒绝生成成功比较。
- 跨年度报告只消费实验报告中的聚合摘要，不读取 raw 或 processed，不重复计算健康度，也不把 2025 年人工标签迁移到 2024 年。
- 2024 年暂不提供人工标注，因此比较报告只包含指标、分数、等级、趋势和质量差异，不包含 2024 年模型 accuracy、F1 或混淆矩阵。
- 真实采集、流水线和报告执行属于外部 API 依赖；本次已完成 2024 年真实执行并保留批次 manifest、流水线报告和实验报告供本地复现。
- 2024 批次 20260920T132121422761Z 的 5 个仓库全部成功，实验报告和跨年度报告均为 success；2024 年各仓库有 12 个月数据。
- 2024 年质量汇总为 21,154 个事件、4,867 条 commit、1,683 条 issue、5,248 条 pull request、2,063 条 contributor 快照和 37 条 release；窗口外关闭 722 个、合并 122 个动作。
- baseline-v1 年度平均分从 2024 年 79.00 变为 2025 年 73.43；calibrated-v1 从 80.30 变为 74.73。报告只描述候选模型的纵向差异，不构成最终论文结论。
- 2024 年没有人工标签，比较报告的 annotation_scope 明确为 2024=false、2025=true；不得把 2025 年 accuracy、F1 或混淆矩阵解释为 2024 年结果。

## 计划 15：跨年度论文材料导出发现

- 现有跨年度报告保存仓库级摘要和运行 ID，但不保存完整月度指标；跨年度材料包必须从对应 10 个 curated 运行目录读取 metrics.jsonl 和两个 health 文件。
- 2024 年和 2025 年均有 5 个仓库、12 个月，因此月度导出固定为 120 行，数据质量表固定为 10 行。
- 2025 年四位标注者报告已经是成功且可用于当前比较的聚合报告；导出时只保留模型指标和一致性摘要，不复制标注理由、标注者姓名或逐条标注内容。
- 年度排名沿用非空分数优先、分数降序、仓库名升序、运行 ID 升序；rank_change 定义为 2025 年排名减去 2024 年排名，负数表示排名上升。
- monthly_metrics.csv 同时包含指标、baseline-v1/calibrated-v1 月度分数、等级和三个组件分数，可直接作为论文图表数据源。
- 2024 年没有人工标注，因此不能生成或推断 2024 年 accuracy、F1 或混淆矩阵。
- 真实临时导出验证与已有报告一致：月度记录 120 条、质量记录 10 条、仓库比较记录 5 条。
- pytest 默认临时目录存在 Windows 权限问题，使用仓库内显式 basetemp 和关闭缓存插件可稳定运行；该问题属于测试环境，不属于业务代码。
- 补丁助手因沙箱锁暂时不可用，后续恢复后应优先使用 apply_patch；本次仅对测试导入做了精确、可审计的最小修复。
## 计划 16：论文材料包质量审计发现（2026-09-22）

- 计划 15 的真实材料包当前包含 manifest.json、report.md、repository_comparison.csv、monthly_metrics.csv、data_quality.csv 和 model_evaluation.json 六个文件。
- 当前基线为 5 个仓库、2024/2025 两个年度、120 条月度记录和 10 条仓库年度质量记录。
- 审计应消费材料包自身，而不是重新读取 raw、processed 或 curated；这样可以验证实际交付物是否自洽，也避免把审计变成第二套计算逻辑。
- 审计结果采用独立 JSON 文件，写入 data/reports/ 下并保持 Git 忽略；失败内容仍可生成失败审计报告，便于定位缺项，但不覆盖材料包。
- 2024 年没有人工标注，审计只检查模型摘要中的 annotation_scope 和“无 2024 accuracy/F1/混淆矩阵”约束，不迁移 2025 年标签。
- 审计报告不复制 CSV 行、标注理由、标注者姓名、原始 JSON、绝对路径或敏感值。

## 实验可信度补充

- 用户确认第二份源标注的 A 与 标注者2 为同一人；新工作副本统一 3 条别名，186 条记录重新评估后模型结果、共识和覆盖统计不变。
- 第四位仅复核 6 条争议样本，不应描述为四位独立标注者各完成 60 条；原始一致率 0.1667 是多标注样本完全一致比例，不是两两一致率。
- Issue/PR 统计对象是窗口内创建的队列；窗口内关闭量不包含窗口前创建的记录，不能解释为仓库全历史关闭率或积压量。
- 来源哈希证明输入字节可核对，不证明科研结论成立；材料结构审计通过也不等于外部有效性验证。
- Spark/HDFS 尚未接入，与题目大数据工程定位之间仍有差距，后续应独立实现最小链路并与本地 Python 结果对照。

## 计划 17：Spark/HDFS 最小链路发现

- 本机没有 PySpark、Spark-submit 或 Hadoop CLI；安装 PySpark 需要单独的可选依赖，不应加入普通本地环境。
- 最小闭环只对照五个基础字段：Commit、Issue、PR、Release 月度计数和活跃贡献者数；健康度模型继续由 Python 负责。
- 输入采用已标准化的 processed JSONL，Spark 可以读取本地 URI 或 HDFS URI；Python metrics.jsonl 作为当前对照契约。
- 结果报告只保存聚合值、匹配状态和逻辑身份，不写入绝对路径、Token 或原始 JSON。
- 在没有 Spark/HDFS 运行环境前，不能声称完成分布式实跑；下一步应记录同一批次的耗时、数据量、Spark master 和 mismatch_count。

## 计划 18：论文写作前收口发现

- README、论文草稿和早期改进计划存在历史状态文字，容易把已完成的人工标注或可选 Spark 适配描述成尚未开始。
- 既有跨年度材料包的 provenance 已记录 44 个输入和代码哈希；本次继续补充 Python 运行平台和关键依赖版本，缺失的可选 PySpark 明确记录为 null，而不是伪造版本。
- 论文图表不应再次读取 raw 或重新计算健康度；应只消费材料包中的 CSV/JSON，并把图表作为可删除、可重建的衍生文件。

## 计划 18：最终收口发现

- 旧文档中的 traceable 路径已统一为唯一权威目录 health-v1-2024-2025-reproducible；旧的被忽略材料目录保留为历史结果，不再作为论文材料入口。
- 论文表格和图表由 thesis_artifacts 导出器从材料包 CSV/JSON 派生，避免重复读取 raw、重新评分或引入 Pandas/Matplotlib。
- 材料 provenance 现在同时记录输入哈希、Python/平台/依赖版本、提交号和代码文件哈希；可选 PySpark 缺失写为 null。
- 审计报告原先把部分合法检查的 actual 固定写成 invalid/missing，已修复为 valid/present/none，并补充回归测试。
- 当前材料仍是 5 个仓库、2 个自然年度和有限人工参考标签的描述性结果；不能据此声称因果关系、最终模型或 Spark/HDFS 集群验证。

## 计划 19：论文实验章节定稿材料发现

- 现有实验章节草稿的主要事实与最终材料包一致；本次补充独立核对文档，避免论文正文重复读取或手工改写结果。
- 年度平均分、模型评估和标注一致性均应引用材料包聚合结果；月度图表只使用 monthly_metrics.csv 和已生成 SVG。
- 论文正文必须同时写明 5 个仓库、2 个年度、60 个 2025 repository-month 共识样本、第四位争议复核者和 provisional=true。
- 当前阶段仍没有新的数据质量阻塞项；剩余工作转为论文正文排版、引用和答辩材料准备。

## 计划 20：论文实验章节正式初稿与图表资料整理发现（2026-09-22）

- 论文相关材料应与工程仓库分离保存。D:/作业/毕设/文档/论文相关 不属于 D:/作业/毕设/项目 的 Git 提交边界。
- 论文材料的唯一来源是 data/reports/thesis/health-v1-2024-2025-reproducible；论文目录中的表格、JSON、Markdown 和 SVG 只是可重新复制的工作副本。
- 复制验证覆盖 11 个源文件，SHA-256 全部一致；目标目录共 15 个文件，包含 4 个正文/说明 Markdown、4 个 SVG 和 7 个表格文件。
- 正文必须准确区分窗口内创建队列、窗口内关闭/合并动作和 Contributor 快照；不能把 Issue/PR 统计写成全历史关闭率或积压量，也不能把 Contributor 快照写成月度新增贡献者。
- 2025 年人工评估应写成 60 个非 unknown 共识样本、186 条标注记录、原始完全一致率 0.1667；第四位标注者只复核争议样本，不应描述为四位标注者各自完成全量标注。
- 2024 年没有人工 accuracy、F1 或混淆矩阵；2025 年指标也只属于当前有限样本的候选模型比较。
- 论文引用暂时保留 GitHub REST API、Apache Spark 官方文档和健康度模型相关论文占位，不编造 DOI、作者、期刊或访问日期。
- 本轮不启动 Spark/HDFS、FastAPI、Vue 或网络采集；所有论文结论继续保留 provisional=true。
- 全量回归最终为 119 passed；论文工作副本和权威材料包的 11 个对应文件 SHA-256 一致，项目仓库只保留本计划的管理记录变更。

## 计划 21：论文前 3 章初稿与章节结构校正发现（2026-09-22）

- 论文结构已确定为：第 1 章绪论、第 2 章相关技术与理论基础、第 3 章需求分析与总体设计、第 4 章系统设计与实现、第 5 章实验与结果分析、第 6 章总结与展望。
- 计划 20 原实验章节和图表原编号会与“系统设计与实现”章节冲突，因此已在论文工作目录中重新编号为第 5 章和图 5-x；表格和 SVG 内容哈希保持不变。
- 第 1–3 章只描述已核对的项目事实；GH Archive、Hive、MySQL 和 Spark/HDFS 集群实跑均明确写为未完成或后续范围。
- 第 3 章采用需求分析与总体设计重点，不新增代码接口，不把总体架构图文字描述误写成已经完成的分布式部署。
- 研究现状、GitHub、Spark/HDFS 和健康度模型文献继续保留引用占位，不编造作者、期刊、DOI 或访问日期。
- 第 4 章系统设计与实现暂未写入，后续应作为独立计划，重点补充真实代码模块、接口、文件契约和实现细节。
- 计划 21 最终验证为 119 passed；第 1–3 章初稿、实验第 5 章、图 5-x、正文事实边界和材料哈希均已核对通过，项目仓库保持只提交管理记录的边界。

## 计划 22：论文第 4 章系统设计与实现发现（2026-09-22）

- 第 4 章必须以实际代码接口和模块 README 为依据，不能只重复第 3 章的总体设计。
- 采集层的时间窗口、Link 分页、限流重试、Issue/PR 区分和 raw manifest 是实现细节；处理层的公共字段、raw 保留、稳定 ID 和单次运行去重是标准化契约。
- 指标层需要明确“窗口内创建队列”和“窗口内关闭/合并动作”的边界，Contributor 快照不能写成月度新增贡献者。
- 健康度输出会嵌入实际模型参数，baseline-v1 保持默认兼容，calibrated-v1 只是候选模型；缺少响应度数据时按可用组件处理，不能当成零分。
- API 是只读查询层，报告接口主动隐藏绝对路径、标注理由和标注者标识；前端只通过 FastAPI 读取聚合结果。
- Spark/HDFS 适配支持本地或 HDFS 输入，但没有 PySpark/Hadoop 集群实跑证据；论文中必须把它写为可选适配和契约测试。
- 计划 22 的论文正文与项目代码仓库保持分离，项目仓库只提交管理记录，避免把论文工作副本和真实数据混入工程 Commit。

## 计划 23：论文第 6 章总结与展望发现（2026-09-22）

- 第 6 章应总结已经实现的工程闭环，同时把未完成的 GH Archive、Hive、MySQL、Spark/HDFS 集群和最终模型校准放入展望，不应写成当前成果。
- 第 1 章和第 3 章在第 4 章完成后仍有“后续章节”表述，已统一改为当前章节已形成初稿。
- 论文目录标题已从“论文实验章节工作目录”调整为“论文工作目录”，以覆盖第 1–6 章正文和实验材料。
- 总结章节继续使用描述性、可复核表述：5 个仓库、2 个年度、120 个 repository-month、2025 年 60 个共识样本和 186 条标注记录。
- 第四位标注者只复核 6 个争议样本；该事实应在总结和局限性中保留，不能包装成四位标注者独立完成全量标注。
- 当前模型比较仍保持 provisional=true；下一步重点应转向全论文事实/引用/格式审校，而不是自动修改模型配置。

## 计划 24：论文第 1–6 章整体审校发现（2026-09-22）

- 当前六章 Markdown 的实验数字与唯一权威材料包一致：年度资源汇总、窗口外动作、年度平均分、人工 accuracy/macro-F1 和标注一致性均通过核对。
- 章节结构已经完整，但引用占位、学校模板排版、表格跨页和教师审阅仍属于论文提交前工作，不能误判为工程代码缺陷。
- 第 1–6 章已经统一使用 provisional=true、描述性比较和有限样本限制；没有发现把 Spark/HDFS 集群、GH Archive、Hive 或 MySQL 写成当前已完成成果的表述。
- 第四位标注者的身份和职责在第 5、6 章及审校清单中统一为争议样本复核者，不作为第四份全量独立标注。
- 论文工作副本继续与工程仓库分离；项目仓库只提交管理记录，权威材料包和真实标注文件保持不变。
- 计划 24 完成后，技术实现阶段基本收口，后续重点转为真实参考文献、Word 排版、视觉版式和指导教师意见。

## 计划 25：论文格式要求解析发现（2026-09-22）

- 用户提供的格式文件是旧版 `.doc`，通过 Word 只读打开并转换临时副本后提取规则；原始文件保持不变。
- 学校格式要求的可执行核心为：A4 纵向、四边约 2 cm、左侧装订线 1 cm；封面/声明/摘要/目录无页眉页码；正文开始后设置奇偶页眉和底部居中连续页码；章节另起一页。
- 正文要求宋体小四号、首行缩进 2 字符、1.5 倍行距；一级/二级/三级标题分别为黑体三号/四号/小四号；图题在图下、表题在表上，表格采用三线表；参考文献另起一页。
- 当前论文 Markdown 具备第 1–6 章、图表和实验材料，但缺少可提交 Word 所需的封面、声明、摘要、自动目录、正式参考文献和致谢。不能用 Git 用户名替代作者信息。
- 偶数页页眉在参考文件中存在多个学校/办学层次版本，必须根据用户实际身份确认，不能自行猜选。
- 此前检查阶段 LibreOffice 曾不可用；目前 LibreOffice 已恢复并完成结构/文本渲染检查，但图像查看辅助工具仍因沙箱锁失败，不能把 Word 页面视觉验收写成已通过。
- `论文格式映射清单.md` 作为后续 Word 生成的执行契约；生成的 Word 必须是独立工作副本，且需逐页渲染后检查表格跨页、页眉页码和图题位置。
## 计划 25 Word 工作副本发现（2026-09-22）

- LibreOffice 已恢复，版本为 26.8.0.3；文档技能渲染器能够生成完整 PDF/PNG 输出，但其读取 LibreOffice 中文输出时出现 GBK 解码告警，文件本身仍可通过页数、A4 和文本结构检查。
- Word 工作副本使用 Word 原生 TOC 对象而不是静态目录占位；LibreOffice 渲染后目录展开为多页，正文页码从正文开始。
- 表格初次结构审计发现 tblW、tblGrid 和 tcW 不一致，已统一到 9638 DXA 正文宽度并设置 120 DXA 表格缩进；最终 table_geometry 检查通过。
- 当前工作副本不是最终提交稿：封面个人信息、偶数页页眉版本、真实参考文献、致谢和视觉逐页检查仍未完成。
- 图像查看工具即使在工作区允许目录仍返回沙箱锁错误；因此只能确认渲染文件已生成，不能声称已经人工目视检查每一页。
- 论文正文仍以 Markdown 为源稿，Word 只作为排版工作副本；后续内容变化必须重新生成或同步，而不是手工改写实验数字。
- 工程回归测试使用独立 basetemp 后通过 119 passed, 2 warnings；默认 pytest 的 107 个临时目录权限错误已确认是 Windows 环境问题，不是代码回归。
## 计划 26 工程交付发现（2026-09-23）

- 当前本地工程已经具备可复现验收条件：Python 测试、compileall、CLI help、前端锁文件安装和 Vite 构建均通过。
- Windows 默认 pytest 临时目录存在权限风险，开发手册现推荐使用项目外 basetemp 并禁用 cacheprovider；这属于环境运行约束，不是业务代码缺陷。
- Vite 构建有 bundle 大于 500 kB 的性能提示，但当前本地演示功能正常；计划 26 不引入拆包或架构重构。
- 当前 PySpark 未安装，Docker Desktop 已安装但 daemon 未运行；不在本计划中自动启动容器或安装大数据依赖。
- 真实 Spark/HDFS parity 仍需独立计划：必须在明确可用的 WSL 或 Docker 环境中，用同一 processed run 与 Python metrics.jsonl 对照，并以 mismatch_count=0 为验收条件。
- 计划 26 不新增业务接口，不修改论文资料、实验数据、健康度模型和前端功能逻辑。

## 计划 27：Docker Spark/HDFS 验证设计发现（2026-09-23）

- 官方 Docker Hub 当前列出指定 Spark 3.5.9 Python/Java 17 标签及 apache/hadoop:3.5.0；Hadoop 3.5.0 官方镜像压缩体积约 758.76 MB。真实拉取前仍需检查 D 盘空间，不根据网页体积推断解压后的实际占用。
- Docker Desktop 存储设置中的 CustomWslDistroDir 已复核为 D:\Docker\wsl\DockerDesktopWSL；D 盘当前可用空间约 174.3 GB。Docker Engine 停止，因此没有拉取镜像或创建 Docker 资源。
- Compose 使用内置网络，不暴露宿主机端口。HDFS 副本数为 1，数据持久化到本计划专属 named volumes。
- NameNode 格式化保护检查整个 /data 数据卷是否为空；只有空卷才允许 format。若卷非空但 current 元数据目录缺失，立即失败，避免自动覆盖/重初始化既有状态。
- 使用显式空 Compose 环境文件阻止默认 .env 插值读取；报告目录和原始/curated 文件按挂载边界限制容器写入。
- 流程使用唯一 UTC attempt ID 隔离 HDFS 目标路径和 parity 报告；既有路径存在时不覆盖。
- 现有 parity 实现只验证五个字段：Commit、Issue、PR、Release 月度数量及活跃贡献者数，不覆盖关闭/合并/生命周期指标，也不验证健康度评分。
- 固定 Django 样例的 Issue 与 Release JSONL 为空；本次实跑若成功只能证明该样例的 Spark/HDFS 读链路和所选字段一致，不能证明非空 Issue/Release 数据场景。
- 计划 27 先完成离线配置校验；只有用户手动启动 Docker Desktop 后，才允许本地 Compose 拉取镜像和启动验证环境。禁止 down -v、prune 或自动迁移 Docker 存储。
- 实际运行发现 Hadoop 3.5.0 官方镜像的 envtoconf `to_conf` 转换在 `CORE_CONF_*` / `HDFS_CONF_*` 设置下失败；已改为将 `core-site.xml` 和 `hdfs-site.xml` 只读挂载到镜像配置目录。
- Docker named volume 初始由 root 拥有，而 Hadoop daemon 默认用户为 hadoop（UID 1001/GID 100）；NameNode/DataNode 容器以 root 做受限启动包装，仅对空 `/data` 卷设置根目录属主，随后通过 `su` 以 hadoop 用户启动。非空卷不自动 chown；NameNode 非空但缺少 current 元数据仍拒绝格式化。
- Compose 容器用户为 root 以支持卷初始化，因此运行时的 HDFS CLI 命令显式以 `--user hadoop` 执行，避免 HDFS 将容器 root 与 HDFS superuser 混淆。Spark 命令使用 `/opt/spark/bin/spark-submit` 绝对路径，避免 `docker exec` 环境 PATH 不含该目录。
- 最终实际结果：Hadoop 3.5.0、Spark 3.5.9/Scala 2.12.18/Java 17.0.19；Django 2025 样例 12 个月、指定 5 字段一致，`mismatch_count=0`，报告为 `data/reports/spark_hdfs/django-2025-20260923T032702109Z.json`。
- 一次唯一失败 attempt `20260923T032600310Z` 已上传六个输入文件但 Spark 命令未启动；对应 HDFS 路径保留且未复用、未删除。成功验证使用新 attempt `20260923T032702109Z`。
- 样例 Issue 与 Release JSONL 均为空；零值比较只能验证空资源处理和 schema 读取，不能代替非空 Issue/Release 场景测试。报告只覆盖五个字段，不代表全指标或健康度评分 parity。

## 计划 28：完整 Spark 月度指标一致性发现（2026-09-23）

- parity 目标字段与 `analytics/metrics.py` 月度输出一致，共 13 项：7 个事件计数、PR 合并率、活跃贡献者数、2 个生命周期样本数和 2 个中位数。
- processed manifest 已携带 `status`、`repo`、`source_run_id`、`schema_version` 和 UTC `window.start/end_exclusive`；完整 Spark parity 必须读取并校验该 manifest，不能另行假设时间窗口。
- Python 关闭/合并动作以动作时间归月，且只纳入窗口 `[start, end_exclusive)`；生命周期样本只收集非负时长。无响应样本时 median 为 null，样本数为 0。
- Python 使用二进制浮点 `round`，Spark `round` 为 HALF_UP、`bround` 为 HALF_EVEN，也不能保证在如 2.675 这种边界与 Python 完全相同。需要复用 Python 的逐记录时长舍入语义；Spark 精确 median 可在聚合后使用同一 Python round 完成最终两位舍入，并通过真实样例验证。
- 计划 27 FastAPI 对照样例 `fastapi/fastapi/20260920T132244454524Z` 覆盖 1999 commits、82 issues、1195 PR、457 contributor 快照、25 releases，且 curated 有 12 个月；适合验证非空关闭、合并和生命周期字段。
- Compose 当前已运行计划 27 环境和固定镜像。通过 Compose 的 `--pull never` 复用本地镜像，继续显式空 env 文件，避免任何隐式 `.env` 读取。
- 计划 27 的报告和失败 attempt/HDFS 路径均为历史证据，计划 28 不复用目标目录、不覆盖报告，也不清理已有 volume。
- 完整一致性实现的比较契约为 metrics.jsonl 的全部 13 字段；JSONL 五资源由 Spark 校验 identity/resource/timestamp，contributor snapshot 只读取验证、不按月计入活跃贡献者。
- Spark executor 不挂载应用源代码，因此用于逐条 Python 舍入的 duration UDF 必须是自包含、可由 cloudpickle 按值序列化的函数；直接引用包内顶层函数会在 worker 端因找不到 `project_health` 模块失败。
- 重启 NameNode 时健康检查返回 safemode 命令成功不代表已可写。脚本现要求显式看到 `Safe mode is OFF` 后才创建目标目录，避免 safemode extension 阶段的写失败。
- 最终真实结果：FastAPI 2024 样例 12 个月全部 13 字段 parity 为 `success`、`mismatch_count=0`；资源非空，涵盖 62 个 Issue 关闭、1074 个 PR 关闭、682 个 PR 合并及生命周期样本。最终代码版本报告为 `data/reports/spark_hdfs/fastapi-20260920T132244454524Z-20260923T043248964Z.json`。
- 两次失败运行分别留下 safemode 未就绪（未创建目录）和 UDF 首次执行失败（已上传输入）的独立 attempt；为遵守保留数据策略均未删除。成功运行使用第三个全新 attempt。
- 本地 Python parity 不依赖 PySpark，manifest 身份/窗口和 HDFS URI 路径穿越在触发 Spark import 前校验；类型测试覆盖计数、浮点、null 与统计样本数一致性。
- 最终实现收敛为在实际聚合函数内部按需导入 Spark SQL 类型；该代码版本也在第四个全新 HDFS attempt 上重新实跑通过，避免只验证到早期实现。

## 计划 29：Spark 跨样例一致性发现

- `analytics.metrics._Accumulator.add()` 在 Commit、Issue、Pull Request、Release 记录上都会先把非空 `actor_login` 加入事件月的活跃贡献者集合；Contributor 快照因没有 `event_time` 不进入月度人数。Spark parity 必须计入 Release 作者才能严格复现当前 Python 输出。
- `compare_aggregates()` 只允许对一侧完全缺失的月份构造零值行；已存在月份若缺任何一个 parity 字段，应作为无效输入拒绝，不能以零值掩盖结构损坏。
- 合成数据覆盖 UTC 左闭右开边界、跨月动作、零时长、负时长、窗口外动作、空资源、空月份、PR 零关闭分母、Release-only 作者和 Contributor-only 快照。
- 实际验证入口用 Docker Spark 镜像在 `local[1]` 执行微型场景，HDFS 路径由十个真实年度运行批量验证负责；两种证据分别记录。
- 当前验证初步确认活跃贡献者 Spark 侧需要包含 Release `actor_login`。不得据此改变 `analytics.metrics` 的权威结果或重算历史实验。
- 多仓库批次期间，Compose 输入绑定应挂载 processed/curated 根目录且保持 `:ro`；逐运行切换只改变容器路径参数和 HDFS attempt 路径，不需要随运行修改 Compose 变量或重建 named volumes。
- Docker Compose 根报告挂载 `/workspace/reports` 与宿主机报告子目录必须同步拼接：单次 parity 脚本的 Spark `--output-file` 应包含同一 `ReportSubdirectory`。首轮十个 Spark 作业成功但因为该子路径漏传而未被协调器在 `runs/` 下发现；已修复并用保留的成功结果完成后置汇总，没有重复运行作业。
- 批次汇总同时校验单运行 report 中 `expected`/`spark` 的 13 个字段差值是否与 `mismatched_fields`、`matches` 一致；对成功输入报告和 10 组 processed/curated 文件保存并复核 SHA-256，报告清单仅存相对路径和 basename，不记录绝对路径。
- 环境中断时的策略是保留已完成报告，把当前失败和后续 skipped 分开计数；源输入缺失或身份/窗口结构错误则在任何 Spark/HDFS 运行前拒绝。
- 计划 29 权威汇总 `reconciled-20260923T054452182Z` 为 10/10 runs、120 月、1560 字段值、0 差异、输入哈希未变。首轮 failed coordinator summary 作为排障证据保留，不应被当作 parity 差异或最终批次报告。

### 计划 29 收尾：finalizer 单运行报告隔离

- finalizer 先通过 `_relative_file()` 解析批次目录内的相对路径，再由 `_validate_run_report()` 读取和校验单运行报告；异常隔离只包住后者，因此安全路径下内容损坏会局部失败，而路径安全错误仍在批次级终止。
- 无效单运行 JSON、schema、身份或指标字段现在记录为 `failed` / `invalid_report`；不累计无效报告的月份/指标、不保存异常文本，剩余运行继续汇总。`report_file` 未提供时，`missing_report` 分类不变。
- 路径检查同时采用 POSIX 与 Windows 语义：拒绝 POSIX/Windows 绝对路径、盘符路径、`..` 和解析后逃逸。验证发现 `PurePosixPath` 不识别 `D:/outside.json` 为绝对路径，因此使用 `PureWindowsPath.is_absolute()` 与 `drive` 一并检查。
- 4 类损坏报告回归覆盖 10 项中的 1 项无效、9 项仍汇总，并确认 summary 不含损坏报告标记或绝对路径；路径回归覆盖目录穿越和 POSIX/Windows 绝对形式。

## 计划 30 规划基线（2026-09-24）

- 当前项目仓库工作区干净，HEAD 为 `7611cfb fix(bigdata): isolate invalid batch parity reports`；计划 29 的批次 Spark/HDFS 验证及单运行报告异常隔离均已收口。
- README 当前描述的 Spark/HDFS 能力是对 Python `metrics.jsonl` 的单机 parity 验证；Python 指标仍是权威输出，尚未把 Spark 生成的指标作为正式可消费输出接回后续健康度/API链路。
- README 后续路线还包括扩大仓库/时间窗口、GH Archive、Hive/MySQL、最终模型评估和定时采集。计划 30 应优先解决一个能推进系统核心数据链路、且可离线复验的缺口，避免重复增加仅用于验证的包装层。
- 推荐计划 30 将现有 Spark parity 引擎延伸为“先与 Python 权威结果一致，再写入独立 spark-curated 产物”的单运行功能；健康度算法继续复用 Python，避免维护第二套评分实现。
- 独立 `data/spark-curated` 与现有 `CURATED_DATA_ROOT` 能力配合，可在不改变默认 Python 数据目录/API 行为的情况下验证下游兼容性；发布前校验 summary、metrics 和 snapshot，可阻止不一致 Spark 结果成为可消费数据。
- Docker 实跑须重新预检 Engine、WSL 数据位置和 D 盘空间；只用现有固定镜像与 named volumes、`--pull never`，不得格式化、删除卷或清理镜像。

## 计划 30 实施核对（2026-09-24）

- 当前 `spark_parity.py` 的 `_aggregate_spark()` 已给出逐月 13 指标，但只返回出现过的月份；物化层需要补齐 Python 指标层首末事件月之间的空月份。
- Python 健康度读取 `summary.json` 和 `metrics.jsonl`，输出文件名分别为 `health.json`、`health-calibrated.json`；API 已支持通过 `CURATED_DATA_ROOT` 切换只读数据根目录。
- Docker Spark client 当前未挂载模型配置文件；实际调用健康度 CLI 时需要只读挂载 `config/health_models.json`，否则容器中健康度模块的默认配置路径不存在。
- Compose 的 processed 数据已通过 NameNode 只读挂载供 `hdfs dfs -put` 使用；物化客户端另需只读 curated reference、读写独立 `data/spark-curated` 输出挂载。
- `data/spark-curated/` 当前没有忽略规则，计划实现需添加与 `data/curated/` 相同的“忽略生成物、保留 README”规则。
- 既有 `_load_expected_metrics()` 有意拒绝空指标文件，parity CLI 不支持零月参考运行；物化入口需单独读取并验证 reference summary/metrics，允许 Python 合法的空事件运行，同时保持旧 parity API 语义不变。
- `calculate_metrics()` 的 Contributor snapshot `collected_at` 来自标准化记录；正常处理产物的记录共享 raw run 的同一采集时间。Spark 物化应统计并校验该唯一值，而不是从本地墙钟时间伪造快照时间。
- 首轮离线测试显示 `calculate_health()` 同时要求输入目录名等于 `source_run_id`、父目录名等于 repo slug；随机临时目录无法通过该既有身份校验。安全暂存形状为 `.spark-<随机值>.partial/<repo-slug>/<run-id>`，仅将内层运行目录原子改名到最终目标；缩短随机前缀以避免 Windows pytest 临时根目录触发长路径失败。
- 计划 30 实跑暴露 PowerShell 比较器陷阱：`-ne` 对两个解析后的嵌套趋势对象按对象身份处理，即使键值相同也会返回不同。runner 现在将 `trend` 与月份对象序列化后比较；健康度文件本身经 Python 和 PowerShell 结构复核完全一致。
- Spark standalone 输出目录必须在获得全部 13 项月度指标与 summary/snapshot parity 后才创建并发布；健康度继续通过现有 `calculate_health()` 生成，API 切换只需显式设置 `CURATED_DATA_ROOT`，默认 Python curated 路径不变。
