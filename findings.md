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
