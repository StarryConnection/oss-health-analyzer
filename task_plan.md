# 任务计划：health-v1-2025 人工标注与候选模型评估

## 目标
依据 `data/annotations/README.md` 的规则完成 `health-v1-2025.csv` 全部记录的人工标注，并将完整结果写入同目录的 `人工标注` 文件夹，保留原文件不变。

## 当前阶段
阶段 6

## 各阶段

### 阶段 1：读取规则与数据
- [x] 完整读取 README 标注规范
- [x] 确认 CSV 列、记录数、空值和现有标签状态
- [x] 记录判定规则与边界条件
- **状态：** complete

### 阶段 2：逐条标注
- [x] 依据规则为每条记录给出标签
- [x] 保持原列顺序、编码和记录顺序
- [x] 输出到 `data/annotations/人工标注`
- **状态：** complete

### 阶段 3：一致性与完整性校验
- [x] 校验输出行数、列数、ID 和非标注字段
- [x] 检查标签取值与必填字段
- [x] 抽检边界样本并复核判断理由
- **状态：** complete

### 阶段 4：交付
- [x] 确认原始文件未改动
- [x] 确认输出文件可正常读取
- [x] 向用户报告输出位置和校验结果
- **状态：** complete

## 关键问题
1. README 要求填写哪些列、允许哪些标签？
2. 是否存在必须基于上下文人工判断的边界记录？

## 已做决策
| 决策 | 理由 |
|------|------|
| 保留原 CSV，不覆盖 | 用户要求在新建的“人工标注”文件夹中生成结果 |
| 输出保持原文件名 | 便于与原始批次一一对应，目录名称已区分版本 |

## 遇到的错误
| 错误 | 尝试次数 | 解决方案 |
|------|---------|---------|
| PowerShell 在 `foreach` 语句块后直接接管道导致 `An empty pipe element is not allowed` | 1 | 先把循环结果赋给变量，再单独传给 `Format-Table` |

## 阶段 5：候选模型评估

- [x] 使用最终人工标注源文件完成结构校验
- [x] 读取计划 9 成功实验报告和对应健康度结果
- [x] 生成 baseline-v1 与 calibrated-v1 标签评估报告
- [x] 校验输入文件未被修改、报告不含敏感字段且输出被 Git 忽略
- 状态：complete

## 实验可信度完善（计划 16 后续）

- [x] 明确 Issue/PR 创建队列与窗口内动作语义，补充数据字典。
- [x] 用户确认第二位标注者别名后，仅在新工作副本中统一身份；保留源备份。
- [x] 区分前三位完整标注者与第四位争议复核者，默认仍使用 baseline-v1。
- [x] 跨年度导出增加输入 SHA-256、代码版本与运行环境记录，以及输入变动检测。
- [x] 补充论文实验章节草稿和图表字段编排；不生成因果或最终模型结论。
- [x] 已制定并实现可选 Spark/HDFS 最小工程链路；集群实跑仍需准备独立环境。

## 计划 17：Spark/HDFS 最小工程链路

### 目标

完成题目中“大数据处理”部分的最小可验证工程边界：保留 Python 为默认运行时，
增加可选 PySpark 适配，支持本地 processed 目录或 HDFS URI 输入，并将基础月度
事件数、活跃贡献者数与 Python metrics.jsonl 对照。健康度评分不复制到第二套
实现，避免产生未经验证的模型差异。

### 当前实现范围

- [x] 新增 src/project_health/bigdata/spark_parity.py 和 spark_cli.py。
- [x] 支持本地目录和 hdfs:// 输入 URI。
- [x] 对照 Commit、Issue、PR、Release 月度数量和活跃贡献者数。
- [x] 增加可选 requirements-spark.txt，不污染默认 requirements.txt。
- [x] 增加无 Spark 环境也可运行的纯 Python 测试。
- [x] 更新 README、处理文档、发现记录和进度记录。
- [ ] 在安装 Spark/Hadoop 的环境中执行真实 parity，记录耗时、规模和资源配置。

### 验收边界

没有 PySpark、Spark-submit 和 Hadoop CLI 的机器只能验收代码契约和离线测试，
不能宣称完成 Spark/HDFS 集群验证。真实环境准备后，必须先用同一 processed run
运行 parity；只有 mismatch_count 为 0 才能继续考虑将更多指标迁移到 Spark。

### Commit

feat(bigdata): add optional Spark parity adapter

## 计划 18：论文写作前材料与复现收口

### 目标

在不运行真实 Spark/HDFS 环境、不修改历史原始数据和健康度结果的前提下，完成论文写作前的材料收口：统一实际状态表述，固定唯一跨年度材料来源，记录关键依赖版本，并从材料包生成确定性的论文表格和 SVG 图表。

### 实施范围

- [x] 修正文档中“尚未人工标注”和“Spark 尚未接入”等过时表述。
- [x] 将论文材料命令统一到 identities-verified 标注评估报告和 reproducible 材料包。
- [x] 在 provenance 中记录 Python、操作系统和关键依赖版本。
- [x] 新增无第三方绘图库的论文表格/SVG 导出脚本。
- [x] 用 reproducible 材料包生成表格和图表衍生包。
- [x] 对衍生包执行结构、隐私和来源哈希检查。
- [x] 完成全量测试、编译、Git 检查并创建独立 Commit。

### 口径

图表只展示描述性统计；不添加显著性检验、趋势斜率、因果推断或新模型。Spark/HDFS 集群实跑继续列为后续环境工作，不在本计划中伪造结果。

### Commit

docs: close thesis preparation findings

feat(experiment): export thesis figures and environment metadata

### 验收结果

- 唯一权威材料包：data/reports/thesis/health-v1-2024-2025-reproducible。
- thesis_audit：46/46 checks passed，状态 success，provisional=true。
- paper-assets：3 个 Markdown 表格、4 个 SVG 图表，生成器代码哈希长度为 64。
- 全量测试：119 passed，保留 2 个既有 FastAPI/Starlette 弃用警告；compileall、CLI --help 和 git diff --check 通过。
- 未运行真实 Spark/HDFS 集群；PySpark 缺失明确记录为 null。

状态：complete。论文材料、环境版本、派生表格和图表已完成收口。

## 计划 19：论文实验章节定稿材料

### 目标

在不改变实验数据、模型配置和代码逻辑的前提下，把已审计的 2024/2025 实验结果整理成论文实验章节可直接使用的事实表、图表引用清单、正文措辞约束和复现命令。

### 范围

- [x] 核对材料包中的年度分数、标注评估和数据边界；
- [x] 新增论文实验章节定稿材料文档；
- [x] 统一论文草稿的图表来源和候选模型表述；
- [x] 记录论文正文中必须避免的过度结论；
- [x] 完成文档检查并提交独立 Commit。

### 口径

计划 19 只整理已经生成的本地报告，不重新采集、不重新计算、不运行 Spark/HDFS，不把描述性结果升级为因果或最终模型结论。

状态：complete。

## 计划 10 执行结果

- 标注源：data/annotations/人工标注/health-v1-2025.csv
- 评估报告：data/reports/annotations/health-v1-2025-final.json
- 报告状态：success
- usable_for_calibration：true
- provisional：true
- 样本覆盖：60/60，覆盖 healthy、stable、warning、risk 四个等级
- baseline-v1：accuracy 0.6833，macro-F1 0.6738
- calibrated-v1：accuracy 0.6500，macro-F1 0.6214
- 当前只有一名标注者，因此 raw_agreement_rate 为 null；结果不能作为多人一致性结论
- 源文件 SHA-256：54C693B072B56C4B5F59622D42592CB59251059E935E373060D0ABD17DEC2263
- 本次仅生成被忽略的评估报告，没有新增代码功能 Commit

## 补充错误记录

- PowerShell 多行评估命令被工具字符串解析为无效语法；改用等价的单行命令执行，未产生错误文件。

## 阶段 6：三位标注者共识评估

- [x] 校验第三份标注文件的结构、完整性和独立标注者标识
- [x] 合并三份源文件为独立的评估工作文件，不修改三份源文件
- [x] 运行三位标注者共识和模型比较评估
- [x] 校验评估报告、源文件哈希、Git 忽略规则和完整测试结果
- 状态：complete

## 三位标注者评估结果

- 合并工作文件：data/annotations/工作文件/health-v1-2025-3-annotators.csv
- 评估报告：data/reports/annotations/health-v1-2025-3-annotators.json
- 合并记录：180 条，覆盖 60 个 repository-month 样本
- 明确多数共识：54 条
- 平票并转为 unknown：6 条
- 共识覆盖率：0.9
- 报告状态：draft
- usable_for_calibration：false
- provisional：true
- baseline-v1：accuracy 0.7037，macro-F1 0.7764
- calibrated-v1：accuracy 0.6296，macro-F1 0.6947
- 当前规则下尚未达到 60/60 非 unknown 共识的正式门槛

## 计划 10：四位标注者复核与评估追加结果（2026-09-17）

- [x] 整理 `data/annotations`：`模板` 保存空白模板，`人工标注` 保留源标注，`工作文件` 保存合并输入，`说明` 保存专项指南。
- [x] 保留四份源 CSV，移动前后 SHA-256 未变化。
- [x] 将四份输入合并为 `data/annotations/工作文件/health-v1-2025-4-annotators.csv`，共 186 条记录，组合键无重复。
- [x] 生成 `data/reports/annotations/health-v1-2025-4-annotators.json`。
- [x] 报告状态为 `success`，`usable_for_calibration` 为 `true`，`provisional` 仍为 `true`。
- [x] 60 个 repository-month 样本均有非 `unknown` 共识，覆盖 `healthy`、`stable`、`warning`、`risk` 四个等级。
- [x] 离线测试 84 passed，`compileall` 和 CLI 帮助检查通过。

模型结果摘要：baseline-v1 accuracy 为 0.6833、macro-F1 为 0.6816；calibrated-v1 accuracy 为 0.6000、macro-F1 为 0.5950。两模型有 5 条预测不同，当前样本上 baseline-v1 在 5 条中更优，calibrated-v1 没有单独胜出的样本。

当前报告满足本阶段评估门槛，但只表示已有标注输入通过了候选模型比较流程，不代表论文最终模型已经确定。

## 计划 12：实验报告整合与 Vue 看板增强（2026-09-17）

- [x] 增加实验报告和人工标注评估报告的 FastAPI 列表、详情只读接口。
- [x] 增加 REPORTS_ROOT 配置、报告 ID 安全校验、聚合字段脱敏和损坏报告处理。
- [x] 扩展健康度查询，支持 baseline-v1 和 calibrated-v1，并保持默认 baseline-v1 语义不变。
- [x] 增加前端报告选择器、双模型单项目对比、跨仓库实验摘要和人工标注摘要。
- [x] 保持月份闭区间筛选、空状态、错误降级和旧请求隔离。
- [x] 通过 Python 测试、compileall、npm 构建、HTTP 联调和静态敏感信息检查。

提交状态：

- API 功能已提交：7cd3d0b feat(api): add experiment report query endpoints
- 前端功能已提交：e8425f4 feat(frontend): add experiment comparison dashboard；后续筛选、下拉层级和交互修复已分别提交。

技术决策：报告列表只返回结构合法且 schema_version 为 1 的聚合报告；前端由用户明确选择报告，默认优先 success；calibrated-v1 作为候选模型独立展示，不替换既有 baseline-v1 结果；计划 10 的既有文档和标注资料继续与本计划提交隔离。

## 计划 11：Vue + ECharts 本地健康度分析看板

- [x] 创建最小 Vue 3 + Vite + ECharts 工程，使用 JavaScript，不引入路由、状态管理或 UI 框架。
- [x] 通过 FastAPI `/api/v1` 只读接口加载运行列表、summary、metrics 和 baseline-v1 health。
- [x] 完成运行选择、月份闭区间筛选、空状态、加载状态、错误重试和健康度缺失降级展示。
- [x] 完成健康度、活跃度、协作度、响应度图表和月度明细表。
- [x] 更新前端 README、根 README 和 Git 忽略规则。
- [x] 通过 `npm install`、`npm run build`、本地 HTTP 联调检查和安全检查。浏览器自动化在当前环境初始化失败，未将其结果冒充为已验证。
- 状态：complete，基础看板及后续交互修复均已进入 Git 历史。

技术决策：前端只消费 FastAPI，不直接读取 `data/` 文件；采用 Vite `/api` 代理避免本阶段新增 CORS；第一版只展示 baseline-v1，calibrated-v1 留待独立前端功能。

## 计划 12 文档收口

- [x] 核对 API 和前端功能已经进入 Git 历史。
- [x] 修正计划 12 和计划 11 中过时的待提交描述。
- [x] 记录后续筛选、下拉菜单和层级修复提交。
- 状态：complete。

## 计划 13：论文实验材料导出

- [x] 核对计划 9 实验报告、计划 10 四位标注者评估报告和 curated 月度结果的实际字段。
- [x] 新增 thesis_export.py 和 thesis_export_cli.py。
- [x] 新增离线测试，覆盖完整导出、排序、隐私裁剪、失败输入、原子写入和 CLI。
- [x] 生成 data/reports/thesis/health-v1-2025 本地论文材料包。
- [x] 同步 README 和 analytics 文档，记录 curated 只读补充来源及 provisional 限制。
- 状态：complete。全量回归 95 passed；`compileall`、CLI --help、`git diff --check` 和敏感信息扫描通过；功能 Commit 为 `29f1762 feat(experiment): export reproducible thesis materials`。

### 计划 13 技术决策

- 计划 9 和计划 10 报告不包含完整月度数值，因此 monthly_metrics.csv 从已有 curated metrics.jsonl 和两个 health 文件读取。
- 只读取本地报告和 curated 结果，不访问网络、不读取 .env、Token、raw 或 processed。
- 输出只保留论文所需聚合字段，不复制标注理由、标注者姓名、完整 CSV 或 raw 数据。
- 输出目录不覆盖已有结果，使用临时目录整体原子改名。
- 所有导出材料保留 provisional=true，不自动修改健康度模型配置。

## 计划 14：多年度真实实验与跨年度健康度比较

- [x] 增加 2024 年固定实验配置。
- [x] 让实验评估器和 CLI 支持显式年度配置，同时保持 2025 年默认兼容。
- [x] 新增跨年度比较模块、CLI 和离线测试。
- [x] 执行 2024 年真实多仓库采集、标准化、指标和双模型评分。
- [x] 生成并审查 2024/2025 跨年度真实比较报告。

状态：complete。代码、真实 2024 年实验和跨年度报告均已完成验证。

真实验证：批次 20260920T132121422761Z 以 2024 年配置完成 5/5 仓库采集；批量流水线 5/5 成功；2024 实验报告和 2024/2025 跨年度报告均为 success，结果保持 provisional=true。

技术决策：固定 5 个仓库和完整自然年度窗口；2025 年结果只读；2024 年不迁移人工标签；比较器只读取实验报告聚合结果，不重新评分；跨年度结果始终 provisional=true；真实数据和报告不提交 Git。

## 计划 15：跨年度论文实验材料与结果可复现包

- [x] 新增跨年度论文材料导出模块和 CLI。
- [x] 校验 2024/2025 年度报告、跨年度报告、2025 标注报告和 curated 输入。
- [x] 生成仓库比较表、120 条月度指标表、10 条数据质量表、模型评估摘要和 Markdown 总结。
- [x] 保持 2024 年无人工标注、2025 年只保留聚合标注评估、所有结果 provisional=true。
- [x] 完成离线专项测试、真实本地临时导出、敏感字段检查和 CLI 验证。
- [x] 完成最终全量验证并提交计划 15 独立 Commit。

状态：complete。实现、验证和提交范围已收口。

技术决策：
- 复用现有单年度导出器、跨年度比较器和 curated 校验逻辑，不改变既有接口。
- 使用描述性统计，不增加趋势斜率、显著性检验或新的运行时依赖。
- monthly_metrics.csv 作为后续论文图表的月度数据源，不额外生成重复的静态图表文件。
- 2025 年人工评估摘要只保留 accuracy、F1、混淆矩阵和一致性等聚合字段，不导出 reason、annotator 或逐条标注详情。
- 输出目录采用临时目录整体原子改名，已存在目录拒绝覆盖。
## 计划 16：论文材料包质量审计与复现验收（2026-09-22）

### 目标

计划 15 已生成跨年度论文材料包。计划 16 增加一个离线审计入口，在论文写作和提交材料前自动检查材料包的完整性、数量、年度覆盖、排名字段、模型摘要和敏感信息边界。

审计只读取：

- data/reports/thesis/health-v1-2024-2025-reproducible/；
- 材料包内的 manifest.json、CSV、JSON 和 report.md。

审计不读取 raw、processed、curated、.env、Token，不访问网络，不重新计算指标或健康度，不修改材料包。

### 实施变更

新增：

- src/project_health/analytics/thesis_audit.py
- src/project_health/analytics/thesis_audit_cli.py
- tests/test_thesis_audit.py

公共接口：

\`\`\`python
audit_thesis_package(
    package_dir: Path,
    output_file: Path,
) -> Path
\`\`\`

CLI：

\`\`\`powershell
$env:PYTHONPATH = "src"

python -m project_health.analytics.thesis_audit_cli \`
  --package-dir data/reports/thesis/health-v1-2024-2025-reproducible \`
  --output-file data/reports/thesis/health-v1-2024-2025-reproducible-audit.json
\`\`\`

审计规则：

- 材料包必须包含六个必需文件，manifest 的文件清单、schema_version、status、provisional 和 package_id 必须正确；
- repository_comparison.csv 必须包含 5 个仓库，排名字段完整，分数差与 2024/2025 分数一致；
- monthly_metrics.csv 必须包含 2024/2025 两年、每个仓库每年 12 个月，共 120 条唯一记录；
- data_quality.csv 必须包含 10 条仓库年度记录，身份、窗口和月份数量一致；
- model_evaluation.json 必须同时包含两年度和两个候选模型，明确 2024 年无人工标注，且 provisional=true；
- report.md 必须存在且包含实验窗口、限制和 provisional 说明；
- 全部材料禁止出现绝对本地路径、Token、密码、reason、annotator 等敏感字段；
- 审计结果使用临时文件原子写入，目标报告已存在时拒绝覆盖；
- 内容问题生成 status=failed 的审计报告并返回非零退出码，缺少审计目录或输出无法写入时直接失败。

审计报告至少包含：

- schema_version、audit_id、generated_at、package_id、status、provisional；
- summary 中的检查总数、通过数、失败数和警告数；
- 不含绝对路径的 checks 数组；
- 读取到的仓库数、月度记录数、质量记录数和年度范围摘要。

### 文档更新

同步更新：

- README.md；
- src/project_health/analytics/README.md；
- docs/experiments/README.md；
- task_plan.md；
- progress.md；
- findings.md。

文档说明审计命令、检查边界、失败报告语义和 provisional 限制。

### 测试计划

新增离线测试覆盖：

1. 合法计划 15 材料包审计成功；
2. 六个文件缺失、损坏 JSON 或错误 CSV 表头被识别；
3. manifest 数量与实际行数不一致时失败；
4. 月份、仓库或年度记录缺失时失败；
5. 排名和分数差字段错误时失败；
6. 2024 年误加入人工 accuracy/F1 字段时失败；
7. 敏感字段或绝对路径出现时失败；
8. 已存在审计报告时拒绝覆盖；
9. 审计输入保持不变；
10. 审计失败报告仍不包含绝对路径和敏感值；
11. CLI help、成功退出码和失败退出码；
12. 现有全量 Python 测试、compileall 和 git diff --check 继续通过。

### Commit 规则

实现、测试、文档和最终验证完成后创建一个独立 Commit：

\`\`\`text
feat(experiment): add thesis package audit
\`\`\`

真实材料包和审计报告继续被 .gitignore 忽略，不提交到 Git。

### 当前状态

- [x] 新增审计模块和 CLI
- [x] 新增离线测试
- [x] 更新文档和进度记录
- [x] 完成真实材料包审计
- [x] 完成全量验证并提交独立 Commit
- 状态：complete

## 计划 20：论文实验章节正式初稿与图表资料整理（2026-09-22）

### 目标与边界

- 在项目仓库外的 D:/作业/毕设/文档/论文相关 建立论文实验章节工作目录。
- 以 data/reports/thesis/health-v1-2024-2025-reproducible 作为唯一权威材料包。
- 生成 Markdown 章节初稿、图表清单、来源复现说明、4 个 SVG 图表副本和 7 个结构化表格副本。
- 不修改 raw、processed、curated、reports、模型配置、标注源文件或项目业务代码。
- 不启动 GitHub 采集、FastAPI、Vue、Spark 或 HDFS 实际运行环境。

### 实施清单

- [x] 创建论文目录 README、实验章节、图表清单和来源复现说明。
- [x] 复制 3 个 CSV、1 个 JSON、3 个 Markdown 表格和 4 个 SVG 图表。
- [x] 在正文中写明 5 个仓库、2 个年度、120 个 repository-month、60 个 2025 年共识样本、186 条标注记录、0.1667 原始完全一致率和第四位争议复核者。
- [x] 保留 2024 年没有人工 accuracy、F1 或混淆矩阵的限制。
- [x] 保留 Issue/PR 创建队列、窗口外动作和 Contributor 快照的统计边界。
- [x] 保留 GitHub REST、Spark/HDFS 和健康度模型的引用占位，不编造参考文献。
- [x] 完成全量测试、compileall、diff 和论文材料最终检查。
- [x] 创建项目仓库管理记录 Commit。

### 提交边界

论文目录位于项目 Git 仓库之外，不提交论文正文、图表副本或真实数据。项目仓库只提交 task_plan.md、progress.md 和 findings.md，提交信息为 docs: add thesis experiment chapter plan。

### 当前状态

状态：complete

## 计划 24：论文第 1–6 章整体事实与结构审校（2026-09-22）

### 目标与边界

- 对论文第 1–6 章、论文 README、图表清单、来源说明和表格工作副本进行整体审校。
- 以 health-v1-2024-2025-reproducible 权威材料包核对实验数字、样本数量、模型指标和数据质量。
- 检查章节编号、已实现/未实跑边界、人工标注口径、引用占位和敏感信息边界。
- 新增论文整体审校清单，记录已通过事项和提交论文前仍需完成的排版、真实引用和教师审阅事项。
- 不重新采集、不重算指标、不修改模型、不修改权威材料包、不启动实际运行环境。

### 实施清单

- [x] 检查第 1–6 章标题、小节编号和 README 章节顺序。
- [x] 核对 5 个仓库、2 个年度、120 个 repository-month、60 个共识样本和 186 条标注记录。
- [x] 核对年度资源汇总、窗口外动作、年度平均分和人工模型指标。
- [x] 检查第四位争议复核者、2024 年无人工指标和 provisional=true 表述。
- [x] 检查 Spark/HDFS、GH Archive、Hive、MySQL 的未实跑/未接入边界。
- [x] 检查论文工作副本的 raw、processed、完整标注和敏感字段边界。
- [x] 新增论文整体审校清单并更新论文 README。
- [x] 运行全量 Python 测试、compileall、git diff --check 和管理记录 Commit。

### 提交边界

审校清单和论文正文位于项目仓库外。项目仓库只提交本计划的 task_plan.md、progress.md 和 findings.md，不提交论文正文、表格副本、SVG 或真实实验数据。

### 当前状态

状态：complete

## 计划 23：论文第 6 章总结与展望初稿及结构收口（2026-09-22）

### 目标与边界

- 在项目外部论文目录新增第 6 章总结与展望 Markdown 初稿。
- 回顾当前已经实现的本地数据链路、实验材料、FastAPI 和 Vue 看板。
- 明确 5 个仓库、2024/2025 两个年度、120 个 repository-month、2025 年 60 个共识样本和 186 条标注记录的范围。
- 准确说明第四位标注者只复核争议样本，2024 年没有人工 accuracy、F1 或混淆矩阵。
- 修正第 1 章、第 3 章和论文 README 中“第 4 章尚未完成”的过时文字。
- 不修改业务代码、模型配置、实验数据、权威材料包或真实标注文件。
- 不启动 GitHub、FastAPI、Vue、Spark/HDFS、MySQL 或 Hive 实际运行环境。

### 实施清单

- [x] 核对第 1–5 章现有结构和过时章节状态表述。
- [x] 创建第6章_总结与展望.md。
- [x] 更新论文 README、绪论和需求分析章节的章节状态文字。
- [x] 执行全论文关键事实、敏感信息和未实跑边界检查。
- [x] 运行全量 Python 测试、compileall 和 git diff --check。
- [x] 创建项目仓库管理记录 Commit。

### 提交边界

论文第 6 章及外部论文目录修改不进入项目仓库。项目仓库只提交本计划的 task_plan.md、progress.md 和 findings.md，不提交论文正文、图表副本或真实实验数据。

### 当前状态

状态：complete

## 计划 21：论文前 3 章初稿与章节结构校正（2026-09-22）

### 目标与边界

- 在项目外部论文目录完成第 1–3 章 Markdown 初稿。
- 将现有实验章节统一调整为第 5 章，为后续第 4 章系统设计与实现留出位置。
- 严格区分已实现、本地适配但未实跑和后续规划内容。
- 不修改权威实验材料包、代码、模型、真实标注数据或运行环境。

### 实施清单

- [x] 创建第1章_绪论.md。
- [x] 创建第2章_相关技术与理论基础.md。
- [x] 创建第3章_需求分析与总体设计.md。
- [x] 将实验章节和图表统一重命名为第 5 章/图 5-x。
- [x] 更新论文 README、图表清单和章节引用。
- [x] 对正文执行事实、实现状态、旧编号和敏感信息检查。
- [x] 完成表格和 SVG 与权威材料包的 SHA-256 对照。
- [x] 完成全量测试、compileall、git diff --check 和管理记录 Commit。

### 提交边界

论文正文和图表位于项目仓库外。项目仓库只提交 task_plan.md、progress.md 和 findings.md，提交信息为 docs: draft thesis chapters 1-3。

### 当前状态

状态：complete

## 计划 22：论文第 4 章系统设计与实现初稿（2026-09-22）

### 目标与边界

- 在项目外部论文目录新增第 4 章系统设计与实现 Markdown 初稿。
- 以当前仓库实际代码、模块 README 和已确认的文件契约为唯一实现依据。
- 覆盖采集、标准化、月度指标、健康度、批量流水线、FastAPI、Vue 看板和可选 Spark parity。
- 严格区分已实现、本地适配但未实跑和后续规划，不把 GH Archive、Hive、MySQL 或 Spark/HDFS 集群写成已完成部署。
- 不修改业务代码、模型配置、raw、processed、curated、reports 或真实标注文件。
- 不启动 GitHub、FastAPI、Vue、Spark/HDFS 或数据库运行环境。

### 实施清单

- [x] 核对当前项目 Git 状态和论文目录目标文件，确认无覆盖冲突。
- [x] 阅读采集、标准化、指标、健康度、pipeline、API、前端和 bigdata 实际接口。
- [x] 创建第4章_系统设计与实现.md，补充模块边界、文件契约、异常和安全设计。
- [x] 更新论文目录 README 的章节顺序和阅读顺序。
- [x] 对正文执行实现状态、未实跑边界、敏感信息和目录一致性检查。
- [x] 运行全量 Python 测试、compileall 和 git diff --check。
- [x] 创建项目仓库管理记录 Commit。

### 提交边界

论文第 4 章和论文目录 README 位于项目仓库外。项目仓库只提交本计划的 task_plan.md、progress.md 和 findings.md，不提交论文正文、图表副本或真实实验数据。

### 当前状态

状态：complete

## 计划 25：论文格式要求解析与 Word 排版准备（2026-09-22）

### 目标与边界

- 读取用户提供的 `D:\作业\毕设\文档\参考文档\毕业设计论文格式要求（新）.doc`。
- 将学校格式要求整理为论文目录中的可执行映射清单，作为后续 Word 排版契约。
- 对照当前第 1–6 章 Markdown、图表和表格材料，标记封面、声明、摘要、目录、页眉页码、参考文献和致谢等缺口。
- 不修改原始 `.doc`、权威实验材料包、真实标注文件、模型配置或论文 Markdown 正文内容。
- 当前不凭空填写个人信息；正式 Word 工作副本需在信息齐全后另存，不覆盖参考文件。

### 已确认规则

- A4 纵向；上下左右约 2 cm；左侧装订线 1 cm。
- 封面、声明、摘要、目录不编页眉页码；正文开始后设置奇偶页眉和底部居中连续页码。
- 正文每章另起一页；正文宋体小四号、首行缩进 2 字符、1.5 倍行距。
- 一级标题黑体三号居中，二级标题黑体四号左对齐，三级标题黑体小四号左对齐。
- 图题在图下居中，表题在表上居中，表格采用三线表；参考文献另起一页。

### 实施清单

- [x] 只读打开并提取参考 `.doc` 的正文、页面、段落和版式规则。
- [x] 创建论文目录中的 `论文格式映射清单.md`。
- [x] 更新论文目录 README，加入格式映射文件和 Word 排版前置条件。
- [x] 记录当前 Markdown 与学校装订结构之间的缺口。
- [x] 生成独立 Word 工作副本 毕业设计论文_格式初稿.docx，个人字段保留明确占位。
- [x] 使用 LibreOffice 渲染并完成页数、A4、目录、标题、图片、字段和表格结构检查。
- [ ] 在图像查看工具恢复后逐页完成视觉版式验收。
- [ ] 用真实参考文献替换引用占位，并经指导教师确认。

### 当前状态

状态：阶段性完成。格式规则已提取并形成排版契约；已生成可继续修改的 Word 工作副本并完成结构化渲染验收。个人信息、学校页眉版本、真实参考文献、致谢和逐页视觉检查仍待完成。
## 计划 26：本地工程交付收口与可复现验收（2026-09-23）

### 目标与边界

- 完成本地 Python、FastAPI、Vue 工程的交付验收，不新增业务功能。
- 修正 Windows pytest 临时目录权限问题的可复现运行说明。
- 不修改论文目录、真实数据、模型配置和历史实验报告。
- 不启动或安装真实 Spark/HDFS；真实 parity 另列后续计划。

### 实施清单

- [x] 使用项目外明确 basetemp 运行 Python 全量测试。
- [x] 运行 compileall 和 13 个核心 CLI 的 --help 检查。
- [x] 使用 package-lock 执行 npm ci 和 Vite 生产构建。
- [x] 检查 .env、Token、密码、数据目录和前端构建目录的 Git 边界。
- [x] 更新 README、开发手册和前端 README 的可复现命令。
- [x] 记录 Docker Desktop、WSL 和 PySpark 当前不可用状态。
- [x] 保持项目工作区不混入论文、真实标注和实验结果。
- [ ] 真实 Spark/HDFS parity：转入后续独立计划。

### 验收结果

- Python：119 passed，2 个既有依赖弃用警告。
- compileall：通过。
- CLI help：13 个入口全部通过。
- 前端：npm ci 安装 37 个包，npm run build 通过；仅有 bundle 体积提示。
- 安全与 Git：无高风险密钥模式，6 类数据/构建路径均被忽略，工作区干净。

### 当前状态

状态：complete（本地工程交付范围）。真实 Spark/HDFS 环境验证保持未完成，等待后续独立计划和可用运行环境。

## 计划 27：Docker Standalone Spark + HDFS 实际一致性验证（2026-09-23）

### 目标

使用 Docker Compose 提供固定版本的单机 Standalone Spark + 单节点 HDFS 环境，把既有 Django processed run 上传到 HDFS，再通过 Spark Master/Worker 执行现有 parity CLI，与本地 curated metrics.jsonl 比较。

### 安全边界和范围

- [x] 镜像固定为 apache/spark:3.5.9-scala2.12-java17-python3-ubuntu 与 apache/hadoop:3.5.0。
- [x] 拓扑为 NameNode、DataNode、Spark Master、一个 1 核/1 GB Worker 和驱动 client；无 YARN、Hive、数据库和宿主机端口发布。
- [x] HDFS named volumes 持久保存；NameNode 只在整个数据卷为空时格式化，非空但无完整元数据时拒绝启动。
- [x] Compose 显式加载空的 compose.env，不隐式读取项目根目录 .env。
- [x] 使用固定 processed/curated Django run，输入挂载只读，HDFS 目标和报告名均按 UTC attempt ID 唯一生成。
- [x] parity 范围限定为 commit_count、issue_opened_count、pr_opened_count、release_count、active_contributor_count。
- [x] 完成离线测试、Compose 配置解析、脚本静态检查和 Git 忽略检查。
- [x] Docker Engine 可用后验证 NameNode、单个 DataNode 和单个 Worker；执行 parity 并要求 mismatch_count=0。
- [x] 实际运行通过后记录版本、运行 ID、对照字段和报告摘要，并提交独立 Commit。

### 运行前条件

运行前已复核 Docker Desktop WSL 数据目录为 D:\Docker\wsl\DockerDesktopWSL，D 盘可用空间约 174 GB；本次由用户手动启动 Docker Desktop，脚本复核 Engine 与磁盘条件后运行。禁止执行 down -v、prune 或任何卷清理。

### 当前状态

状态：实际验证与最终回归均通过，本计划按约定以独立 Commit 收口。Spark 3.5.9 / Hadoop 3.5.0 单机 Compose 集群运行成功；HDFS 有 1 个 DataNode，Spark Master 有 1 个 ALIVE Worker；样例 run `django/django/20260911T010926765897Z` 的 12 个月、5 个约定字段 `mismatch_count=0`。Issue/Release 输入为空，验证范围不延伸到其非空数据场景或完整指标等价性。

## 计划 28：扩展 Spark 与 Python 的完整月度指标一致性验证（2026-09-23）

### 目标

将可选 Spark parity 从 5 项扩展到 Python 月度指标的全部 13 项，并在 Docker Standalone Spark + HDFS 中使用非空的 `fastapi/fastapi` 2024 样例进行完整运行验证。

### 安全边界

- 保留计划 27 的 Django 报告、HDFS 运行目录和 named volumes；不格式化、删除或重建现存状态。
- processed 与 curated 输入只读；新 HDFS 目录和本地报告采用唯一 UTC attempt ID，不覆盖已有结果。
- Compose 仅使用现有固定镜像；设置 `--pull never`，不访问 GitHub、不读取 `.env`、不执行卷清理。
- 计划 27 的 5 字段报告保留为历史验证，不修改其结果或措辞记录。

### 实施清单

- [x] 将比较字段扩展为全部 13 项月度指标，并校验整数、浮点与 null 类型。
- [x] 从 processed manifest 校验运行身份和必需 UTC 窗口；HDFS 与本地输入采用同一契约。
- [x] 保持事件时间、窗口内关闭/合并动作、活跃贡献者和生命周期舍入/中位数语义与 Python 一致。
- [x] 扩展离线测试，覆盖窗口边界、空档月份、null、零分母和生命周期舍入。
- [x] 让 Docker 脚本支持安全指定仓库/运行 ID，默认保留计划 27 Django 样例。
- [x] 使用 FastAPI 2024 样例运行 Spark/HDFS；12 个月全部 13 字段 `mismatch_count=0`。
- [x] 更新当前状态文档和管理记录；全量测试、编译、Compose、敏感信息与 Git 检查通过。
- [x] 验收通过并创建独立功能 Commit：`feat(bigdata): add full Spark metrics parity`。

### 当前状态

状态：实现、Docker 实跑、全量测试和独立 Commit 均已完成。最终代码版本成功报告为 `data/reports/spark_hdfs/fastapi-20260920T132244454524Z-20260923T043248964Z.json`，12 个月 13 字段零差异。两次失败尝试的隔离 HDFS 目录均保留，未复用或删除。

## 计划 29：Spark 多仓库跨年度一致性回归与边界场景验证（2026-09-23）

### 范围

- 使用 2024、2025 实验报告中的 5 个仓库，共 10 个现有年度运行，每个运行包含 12 个月和 13 项指标。
- 先验证 Spark 实际聚合路径的窗口、空档、空值和生命周期边界，再批量执行 HDFS parity。
- 不重新采集、不修改 Python 指标或健康度模型，不清理 Docker named volumes 和既有 HDFS attempt。

### 阶段一：Spark 合成边界语义

- [x] Spark 活跃贡献者统计与 Python 对齐，包含 Release 作者；比较器拒绝单月缺少指标字段。
- [x] 增加可重复的 temporal、sparse、malformed 合成运行生成器。
- [x] 在 Docker Spark 容器执行 temporal 与 sparse 场景，13 字段零差异；畸形 JSON 被拒绝且未生成成功报告。
- [x] 14 项 parity 离线测试通过；记录脚本首次运行发现的挂载路径问题和修复。
- [x] 创建阶段一独立修复 Commit：`97cc9fd fix(bigdata): align Spark parity edge semantics`。

### 阶段二：十个年度运行批量 HDFS parity

- [x] Compose 对 processed/curated 根目录只读挂载，避免不同运行切换时重复替换服务配置。
- [x] 新增批量入口，严格校验两份年度报告和 10 组输入，按年度与仓库固定顺序串行执行。
- [x] 记录单运行报告、字段/月度差异数及成功、失败、跳过状态；增加基础设施故障后的停止与余项跳过处理。
- [x] 十组运行均完成 12 月 × 13 字段 HDFS 比较；120 月共 1560 个指标值，零差异；源输入与年度报告 SHA-256 均未变化。
- [x] 完成全量测试、Compose 与 PowerShell 语法、敏感信息和 Git 检查，并更新项目说明。
- [x] 创建批量验证独立功能 Commit：`3201120 feat(bigdata): add batch Spark parity validation`。

### 当前状态

阶段一已通过 Spark Docker 实际合成场景并提交。阶段二代码和十组 HDFS 实跑已完成；首轮批量协调器暴露容器内报告输出仍指向挂载根目录的问题，十个 Spark 作业均成功，但协调器未能收集嵌套报告。修复容器/宿主机子目录映射后，基于保留的十份成功报告生成新的独立汇总，未重跑数据作业。权威汇总为 `data/reports/spark_hdfs/batches/reconciled-20260923T054452182Z/summary.json`，状态 success，10/10 runs，120 月、1560 个值，0 差异，输入哈希不变。首轮 failed 协调器报告和所有 HDFS attempt 均保留，没有清理或覆盖。

### 计划 29 收尾修复：单运行报告异常隔离（2026-09-24）

- [x] 阶段二功能提交已存在：`3201120 feat(bigdata): add batch Spark parity validation`。
- [x] 对安全相对路径下的无效单运行报告隔离为 `invalid_report`，不阻断其他运行汇总。
- [x] 保持 POSIX/Windows 绝对路径、盘符路径和路径穿越整批拒绝；无 `report_file` 时保留原有 `missing_report` 处理规则。
- [x] 增加 4 类无效报告隔离、缺失报告兼容、9 项继续汇总及路径安全回归测试。
- [x] 完成全量测试、编译、CLI、差异与敏感信息检查，并创建独立修复 Commit：`fix(bigdata): isolate invalid batch parity reports`。
- **当前状态：** 完成。全量 `tests/` 测试 146 passed，另有 2 个既有 Starlette/TestClient 弃用警告；`compileall`、批量 CLI 帮助、`git diff --check` 和凭据模式扫描通过。仓库根目录 pytest 会尝试枚举受限的真实报告目录，因此验收明确使用 `pytest tests`。

## 计划 30：Spark 指标物化与健康度/API 下游复用（已实现并验证）

### 目标

在不替换现有 Python 权威链路的前提下，让 Spark 从 processed 本地目录或 HDFS URI 读取一次成功运行，生成与现有 `data/curated` 契约兼容的独立指标产物，并复用 Python 健康度算法生成两种模型结果。由此验证 Spark 不只可以证明“与 Python 一致”，还可以产出可供既有 FastAPI 和 Vue 看板读取的候选数据集。

本计划为可选单运行能力，不接入默认批量流水线，也不将 Spark 产物自动写入或覆盖 `data/curated`。

### 范围与边界

- 输入为一份成功的标准化运行：本地 processed 目录或 `hdfs://` URI；必须有可验证的成功 manifest、仓库/运行标识和 UTC 左闭右开窗口。
- Spark 使用现有 PySpark 聚合逻辑计算全部 13 项月度指标，不复制或另写一套指标算法。
- 结果写入独立的 `data/spark-curated/<owner>__<repo>/<run-id>/`，包含 `metrics.jsonl`、`summary.json`、`health.json`、`health-calibrated.json` 和 `spark_manifest.json`。
- 发布前必须与现有 Python curated 运行对照：全部月份的 13 项指标及摘要 totals/snapshot 一致；任一不一致则拒绝发布最终目录。
- 健康度仍调用现有 Python `calculate_health()`，只改变其输入指标来源；不在 Spark 中实现第二份健康度算法。
- 默认 Python `data/curated`、其健康度文件、API 默认根目录和 Vue 页面行为保持不变。需要查看 Spark 结果时，通过现有 `CURATED_DATA_ROOT` 指向独立根目录，不修改默认配置。
- 不新增运行时依赖；PySpark 继续为可选依赖。运行时不访问 GitHub、不读取 `.env`/Token，不读取 raw，不修改源 processed/curated 文件。
- 保留现有 Spark/HDFS volumes、镜像、attempt 和报告；不执行 `down -v`、prune、镜像清理、格式化或数据迁移。

### 实施设计

1. 在 `src/project_health/bigdata/spark_parity.py` 中公开单次运行物化接口，并增加 `src/project_health/bigdata/spark_metrics_cli.py` 与 `tests/test_spark_metrics.py`。CLI 参数至少包括 `--input-dir`、`--reference-run`、`--output-dir` 和 `--master`，可选 `--model-config`。输入允许本地 processed 路径或 HDFS URI；reference run 是已有 Python curated 运行目录，输出路径是最终运行目录。
2. 复用 manifest 校验、HDFS/本地读取、Spark session 和 `_aggregate_spark()`。将聚合结果序列化为完整 schema：为首末事件月之间的空档补齐月份；所有月度行包含公共身份字段、月份边界及 13 项指标；空输入生成零个月、空 period 边界和与 Python 一致的空快照语义。
3. 按现有 `metrics.py` 契约构造 summary：七类总计数、总 PR 合并率、活跃贡献者峰值、生命周期样本总数，以及 Contributor 快照数量、贡献数和采集时间。采集时间从标准化记录读取；同一运行出现多个不同采集时间时拒绝发布，避免生成与 Python 契约不确定的快照。对 reference run 的 `metrics.jsonl` 执行逐月/逐字段比较；对 summary 的身份、月份范围、totals 和 snapshot 执行契约比较。
4. 先在输出父目录创建唯一临时目录，写入指标和 summary；使用现有 `calculate_health()` 分别生成 baseline-v1 与 calibrated-v1；写入仅含安全逻辑来源信息的 `spark_manifest.json`。所有验证成功后才将临时目录改名发布。目标已存在、对照失败或中途异常时拒绝覆盖并清理本次创建的临时目录，不留下半成品最终目录。
5. Spark manifest 记录 schema、状态、repo、source_run_id、窗口、Spark/Hadoop 版本、输入类别（local/hdfs）、对照字段和零差异结果；不记录宿主机绝对路径、凭据、完整 HDFS URI 或原始数据。
6. 更新 `docker-compose.spark-hdfs.yml` 的 Spark client 只读模型配置/参考输入及独立输出挂载，增加 `scripts/run_spark_hdfs_materialize.ps1` 和薄型 `scripts/spark_hdfs_materialize_entry.py` spark-submit 入口。脚本采用新的 UTC attempt ID 和新 HDFS 目标目录，检查目标不存在，上传现有 processed 六个文件；使用 `--pull never`；不替换或删除既有数据和报告。
7. 在 `.gitignore` 中忽略 `data/spark-curated/` 生成物，新增 `data/spark-curated/README.md` 保留目录说明；更新根 README、大数据 README、`task_plan.md`、`progress.md` 和 `findings.md`，明确 Python 仍是权威链路、Spark 是经 parity 门槛的可选产物路径，以及本地单机 Docker 验证不等于生产集群。

### 输出契约

月度 `metrics.jsonl` 必须与 Python 指标输出 schema 一致：`schema_version`、`repo`、`source_run_id`、`period`、`period_start`、`period_end`，以及 Commit、Issue、PR、Contributor、Release 和生命周期对应的全部 13 个指标。月度顺序升序、比例保留 4 位、时长保留 2 位、无分母为 `null`。

`summary.json` 沿用现有字段语义：schema/version、仓库和运行身份、生成时间、granularity、月份边界与数量、totals、Contributor snapshot。`health.json` 和 `health-calibrated.json` 由现有模型配置和评分代码产生，完整保留模型参数以供追溯。`spark_manifest.json` 是来源说明，不替代现有 processing manifest，也不被健康度/API 当作指标输入。

### 测试与验收

离线测试不要求宿主机 PySpark，使用合成聚合和临时目录覆盖：

- CLI 参数和本地/HDFS URI、manifest 窗口/身份校验；
- 13 指标序列化、空档月份补齐、空输入、零分母和 `null`；
- summary totals、snapshot 字段与 Python 契约；
- Python reference 完全匹配时发布，任一月份/字段或 summary 不一致时拒绝发布；
- baseline-v1 与 calibrated-v1 均生成且身份、月份一致；
- 已有最终目录不覆盖；写入、评分或校验失败时无最终半成品；
- manifest 和错误信息不包含绝对路径、Token、密码、完整输入数据；
- Spark 可选依赖缺失时返回清楚错误，普通 Python 环境仍能导入和运行既有功能；
- 原有 parity 与 batch parity 测试行为不变。

离线验收：

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q tests
python -m compileall -q src tests
python -m project_health.bigdata.spark_metrics_cli --help
docker compose --env-file docker/spark-hdfs/compose.env -f docker-compose.spark-hdfs.yml config --quiet
git diff --check
```

实际 Docker/HDFS 验收使用已验证的 `fastapi/fastapi` 2024 样例 `20260920T132244454524Z`，前提是对应 processed 和 Python curated 输入仍存在：

- 运行前重查 Docker Engine、Docker Desktop 数据目录和 D 盘剩余空间；若 Docker 未运行、存储位置不在 D 盘/无法确认或空间不足 8 GB，则停在预检，不启动容器、不拉取镜像。
- 使用现有 Spark 3.5.9/Hadoop 3.5.0 镜像和 named volumes，以 `--pull never` 执行；不做卷清理和 NameNode 重格式化。
- 从 processed 只读挂载上传五类 JSONL 和 manifest 到新的 HDFS attempt 目录，在 Standalone Master/Worker 上物化到新的本地 Spark curated 目录。
- 检查 12 个月、13 字段及 summary 与 Python 运行一致；比较 Spark/Python 两种健康度输出的月份、评分、等级和趋势；通过 `CURATED_DATA_ROOT` 临时指向 `data/spark-curated`，用现有 API 验证 runs、summary、metrics、两个 health 模型可读。
- 验证源文件 SHA-256 前后相同、无敏感字段、`data/spark-curated` 被忽略、报告/数据未进入 Git；实际 Docker 预检或运行未通过时，准确记录为未完成实跑，不以离线测试替代。

### 提交

全部离线验证及可执行的实际验收完成后，只创建一个功能 Commit：

```text
feat(bigdata): materialize Spark metrics artifacts
```

提交代码、测试和必要文档；不提交 `data/spark-curated/` 生成结果、Docker 报告、真实数据、Token 或密码。若实际 Docker 环境预检不通过，不伪称端到端完成；是否先提交通过的代码实现，应在执行时根据用户当时要求和验证状态明确记录。

### 非目标与后续边界

- 不把 Spark 产物自动合并、复制或覆盖到 `data/curated`。
- 不修改 `run_batch_pipeline()`，不实现 10 个年度样本的批量 Spark 物化或断点续跑。
- 不在 Spark 中实现健康度评分，不修改 baseline-v1/calibrated-v1 权重。
- 不接 Hive、MySQL、GH Archive、YARN、生产多机集群或调度服务。
- 不声称单机 HDFS/Spark 实跑证明生产性能、横向扩展能力或论文最终模型有效性。

### 当前状态

- [x] 阶段 1：核对当前接口/数据契约，完成 Spark 输出与 reference 对照实现及离线测试。
- [x] 阶段 2：补充 Docker/HDFS 单运行物化脚本、独立输出挂载与忽略规则。
- [x] 阶段 3：全量离线验收通过；Docker 预检确认 D 盘位置/空间和固定镜像可用，完成 FastAPI 2024 样例 HDFS 物化及 API 读取复核。
- [x] 阶段 4：更新文档、检查差异和敏感信息；提交前全量检查通过。

状态：实现、真实样例验证、文档和工程检查均完成；按 `feat(bigdata): materialize Spark metrics artifacts` 单独提交。Docker Engine 29.6.1、固定镜像、D 盘数据目录及 174.16 GB 可用空间均已复核；复用现有 named volumes，未拉镜像、清理或格式化。Run `20260920T132244454524Z` 在 HDFS attempt `20260924T013116858Z` 上成功物化，12 个月 × 13 项指标零差异，summary/snapshot 与 Python reference 一致；两模型健康度、API runs/summary/metrics/health 均验证通过。Spark/HDFS 单机验证不等于生产集群验证。计划 29 全量测试数统一为 146 passed（2 个既有弃用警告）。计划 30 全量 tests 为 153 passed（2 个既有依赖弃用警告）。
