# 进度日志

## 会话：2026-09-15

### 阶段 1：读取规则与数据
- **状态：** complete
- **开始时间：** 2026-09-15
- 执行的操作：
  - 已确认源 CSV 与 README 存在。
  - 已读取适用的电子表格、文件化计划与编码规范。
  - 已完整读取 README，确认 60 条记录、6 列约束、允许标签及综合判定原则。
  - 已读取并检查源 CSV，确认所有标签为空且结构正确。
  - 已读取实验报告、5 个 source_run_id、60 个月度指标和基线/候选模型旁证。
- 创建/修改的文件：
  - `task_plan.md`
  - `findings.md`
  - `progress.md`

### 阶段 2：逐条标注
- **状态：** complete
- 执行的操作：
  - 已逐条填写 60 行 `expert_level`、`confidence`、`reason` 和 `annotator`。
  - 已将结果写入 `data/annotations/人工标注/health-v1-2025.csv`。

### 阶段 3：一致性与完整性校验
- **状态：** complete
- 执行的操作：
  - 输出与源文件均为 60 行，6 列表头完全正确。
  - `repo + period` 的顺序与源模板完全一致，无重复键，无空白或非法值。
  - 标签分布为 healthy 25、stable 19、warning 14、risk 2；置信度范围 0.78–0.96。
  - 电子表格引擎成功解析为 61 行（含表头）× 6 列。
  - 项目自带 annotation evaluator 返回 `status: success`、`usable_for_calibration: true`、`unknown_consensus_count: 0`。
  - 已复核 Django 11 月、FastAPI 3 月、Flask 11 月、pandas 8 月、Requests 11–12 月等边界样本，标签与理由均与原始指标一致。

### 阶段 4：交付
- **状态：** complete
- 执行的操作：
  - 再次核对源 CSV SHA256 未变化。
  - 确认“人工标注”文件夹中仅包含最终 CSV。

## 测试结果
| 测试 | 输入 | 预期结果 | 实际结果 | 状态 |
|------|------|---------|---------|------|
| 结构完整性 | 源 CSV 与标注 CSV | 60 行、6 列、键顺序一致 | 全部一致 | 通过 |
| 标签合法性 | 60 条标注 | 无空值、非法标签或重复键 | 0 项异常 | 通过 |
| 电子表格解析 | 最终 CSV | 61×6（含表头） | 61×6 | 通过 |
| 项目评估器 | 最终 CSV | status=success | status=success | 通过 |
| 原文件保护 | 源 CSV | SHA256 不变 | `AD958B...C995` | 通过 |

## 错误日志
| 时间戳 | 错误 | 尝试次数 | 解决方案 |
|--------|------|---------|---------|
| 2026-09-15 | PowerShell 循环后直接接管道产生空管道解析错误 | 1 | 改为先赋值 `$out`，再格式化输出 |

## 五问重启检查
| 问题 | 答案 |
|------|------|
| 我在哪里？ | 阶段 4：交付完成 |
| 我要去哪里？ | 所有阶段已完成 |
| 目标是什么？ | 完成 health-v1-2025 全部人工标注并输出到指定文件夹 |
| 我学到了什么？ | 见 findings.md |
| 我做了什么？ | 已完成 60 条标注、结构校验、边界复核和官方评估 |

## 计划 10：候选模型评估（2026-09-15）

### 阶段 5：使用最终人工标注生成评估报告

- 状态：complete
- 使用只读源文件：data/annotations/人工标注/health-v1-2025.csv
- 未复制、移动或修改源文件。
- 已读取成功的计划 9 实验报告：data/reports/experiments/health-v1-2025-final.json
- 实验报告包含 5 个 eligible 仓库，每个仓库 12 个月。
- 已生成：data/reports/annotations/health-v1-2025-final.json

### 评估结果

- 报告 status：success
- usable_for_calibration：true
- provisional：true
- 预期样本数：60
- 实际评估样本数：60
- pending：0
- unknown 共识：0
- consensus coverage：1.0
- 健康等级覆盖：healthy、stable、warning、risk
- 当前标注者数量：1
- multi_annotated_sample_count：0
- raw_agreement_rate：null
- baseline-v1 accuracy：0.6833
- baseline-v1 macro-F1：0.6738
- calibrated-v1 accuracy：0.6500
- calibrated-v1 macro-F1：0.6214
- calibrated-v1 相对 baseline-v1 的 accuracy 变化：-0.0333
- calibrated-v1 相对 baseline-v1 的 macro-F1 变化：-0.0524

### 保护和安全检查

- 源文件执行前后 SHA-256 一致：54C693B072B56C4B5F59622D42592CB59251059E935E373060D0ABD17DEC2263
- 评估报告被 data/reports/* 忽略。
- 源 CSV 被 data/**/*.csv 忽略。
- 评估报告不包含 reason、annotator、Token、密码或绝对本地路径字段。
- 未读取 .env，未访问网络，未读取 data/raw 或 data/processed。
- summary.json、metrics.jsonl、health.json、health-calibrated.json 未作为输出目标。

### 验证命令

- python -m pytest -q：84 passed，2 个依赖弃用警告
- python -m compileall -q src tests：通过
- python -m project_health.analytics.annotation_cli --help：通过
- git diff --check：通过

### 结果解释

- 当前报告满足本项目设定的正式模型比较输入门槛。
- provisional 仍为 true；单标注者结果不能提供标注者间一致性证据。
- 本次没有修改 baseline-v1、calibrated-v1 或 config/health_models.json。

## 计划 10：三位标注者共识评估（2026-09-15）

### 阶段 6：合并和评估

- 状态：complete
- 第三份标注文件通过结构校验，包含 60 条完整记录。
- 三份源文件按第一份、第二份、第三份顺序合并为 data/annotations/工作文件/health-v1-2025-3-annotators.csv。
- 合并工作文件共 180 条记录，未修改、移动或覆盖三份源文件。
- 已生成 data/reports/annotations/health-v1-2025-3-annotators.json。

### 三方共识结果

- 预期样本：60
- 明确多数共识：54
- unknown 平票：6
- 共识覆盖率：0.9
- 冲突样本：50
- 三方全一致样本：10
- raw_agreement_rate：0.1667
- 报告 status：draft
- usable_for_calibration：false
- provisional：true
- 三方共识分布：healthy 27、stable 17、warning 9、risk 1、unknown 6

### 模型比较结果

- baseline-v1 使用 54 条非 unknown 共识样本，accuracy 0.7037，macro-F1 0.7764。
- calibrated-v1 使用 54 条非 unknown 共识样本，accuracy 0.6296，macro-F1 0.6947。
- calibrated-v1 相对 baseline-v1 的 accuracy 差值：-0.0741。
- calibrated-v1 相对 baseline-v1 的 macro-F1 差值：-0.0817。
- 预测变化 4 条，baseline-v1 更好 4 条，calibrated-v1 更好 0 条，平局 50 条。

### 输入保护和验证

- 三份源文件 SHA-256 已记录且本次执行前后未变化。
- 合并 CSV 和评估报告均被 .gitignore 忽略。
- 评估报告不含 reason、annotator、绝对路径、Token 或密码。
- python -m pytest -q：84 passed，2 个依赖弃用警告。
- python -m compileall -q src tests：通过。
- git diff --check：通过。

### 结论

- 三位标注者结果足够开展初步模型比较，但不满足当前正式门槛。
- 仍有 6 条样本没有明确共识，不能将报告称为正式可用于模型校准的结果。
- 未修改模型配置、健康度输入文件或三份标注源文件。

### 阶段 6：四位标注者复核与评估（2026-09-17）

- 先整理 `data/annotations`：空白模板移入 `模板`，历史合并文件移入 `工作文件`，第四位标注者说明移入 `说明`，四份源标注仍保留在 `人工标注`。
- 第四份标注文件包含 6 条用于解决三位标注者平票的样本，已完成填写并通过 CSV 结构校验。
- 生成四位标注者合并工作文件：`data/annotations/工作文件/health-v1-2025-4-annotators.csv`，共 186 条记录且无重复组合键。
- 使用现有计划 9 实验报告和 curated 健康度结果生成：`data/reports/annotations/health-v1-2025-4-annotators.json`。
- 评估结果：60/60 样本获得非 `unknown` 共识，覆盖 4 个等级；`status=success`、`usable_for_calibration=true`、`provisional=true`。
- baseline-v1：accuracy 0.6833，macro-F1 0.6816；calibrated-v1：accuracy 0.6000，macro-F1 0.5950；预测变化 5 条，baseline-v1 优于 calibrated-v1 的变化为 5 条。
- 保护检查通过：四份源 CSV SHA-256 前后一致，评估报告未包含 `reason`、`annotator`、Token、密码或绝对路径；报告和合并文件均被 Git 忽略。
- 验证：首次 pytest 受系统临时目录权限影响失败，改用工作区专用临时目录并关闭缓存后 `84 passed`；`compileall` 和 CLI `--help` 通过。测试临时目录已清理。

当前工作区仍有本轮之前的文档修改和 `data/annotations/README.md` 未提交；本次未创建新的代码 Commit，也未提交真实标注或评估报告。

## 计划 12：实验报告整合与 Vue 看板增强（2026-09-17）

### 实现结果

- 新增 API 报告读取层，提供实验报告和人工标注评估报告的列表、详情接口。
- 健康度查询支持通过 model 参数选择 baseline-v1 或 calibrated-v1，未传参数时保持原有 baseline-v1 行为。
- 前端新增实验报告选择、标注报告选择、双模型单项目对比、跨仓库排名和人工标注聚合摘要。
- 前端继续只通过 FastAPI 读取数据，不读取 data 目录，不执行评分或生成报告。
- 已补充报告状态、空结果、候选模型缺失、接口错误和异步旧请求隔离处理。

### 验证结果

- tests/test_api.py：12 passed。
- 全量 Python 测试：89 passed，compileall 通过。
- npm ci 和 npm run build 通过；Vite 6.4.3 成功生成构建产物。
- 本地 HTTP 联调通过：运行列表 10 条，实验报告列表 2 条，标注报告列表 5 条，baseline-v1 和 calibrated-v1 查询均返回正确模型名，前端入口返回 200，Vite 代理可用。
- 浏览器自动化在当前环境初始化失败，且没有可用的 Chrome、Edge 或项目内 Playwright，因此未将视觉和控制台检查描述为已完成。
- git diff --check、敏感信息静态检查和 Git 忽略规则检查待第二条 Commit 前再次执行。

提交计划：API 已提交 7cd3d0b feat(api): add experiment report query endpoints；前端代码和计划 12 文档增量完成验证后提交 feat(frontend): add experiment comparison dashboard。计划 10 既有文档、标注资料和真实报告保持未提交。

## 计划 11：Vue + ECharts 本地健康度分析看板（2026-09-17）

### 实现结果

- 状态：complete
- 新增最小 Vue 3 + Vite + ECharts 单页看板，使用 JavaScript，无 Router、Pinia 或 UI 框架。
- 新增 `frontend/src/api.js`：统一封装运行列表、摘要、月度指标和健康度请求，处理非 2xx 与网络错误。
- 新增 `frontend/src/App.vue`：运行选择、月份闭区间筛选、概览卡片、四类图表、明细表、空状态、重试和旧请求隔离。
- 新增 `frontend/src/components/ChartPanel.vue` 和 `frontend/src/styles.css`：ECharts 生命周期、缺失数据断点、健康等级颜色和响应式布局。
- 新增 Vite 代理和前端环境示例；更新 `.gitignore`，忽略 `node_modules`、`frontend/dist` 和前端本地环境文件。
- 更新根 README 与 `frontend/README.md`，说明启动方式、接口来源和本地只读边界。

### 验证结果

- `npm install`：通过，安装 37 个包；npm 报告 1 个中等级审计提示，未执行自动升级。
- `npm run build`：通过，Vite 6.4.3 成功生成 `frontend/dist`。
- 前端不包含 Token、密码、GitHub 请求或本地数据文件读取逻辑。
- 本次工作区已有的人工标注文档和真实数据未纳入计划 11 文件修改范围，后续提交时只暂存前端相关文件和计划 11 文档增量。

## 计划 12 文档收口与计划 13（2026-09-17）

### 计划 12 收口

- 核对 Git 历史：API 报告查询已提交 7cd3d0b，前端实验对比看板已提交 e8425f4，后续前端筛选、下拉菜单和层级修复也已分别提交。
- 修正 task_plan.md 中过时的前端待提交描述。
- 根 README 和分析文档已补充计划 13 入口；真实标注资料和报告仍保持未提交、被 Git 忽略。

### 计划 13 实现

- 新增 src/project_health/analytics/thesis_export.py：校验计划 9/10 报告、读取 curated 月度结果、生成脱敏论文材料。
- 新增 src/project_health/analytics/thesis_export_cli.py：提供离线导出命令。
- 新增 tests/test_thesis_export.py：覆盖完整导出、稳定排序、隐私裁剪、失败输入、已有目录拒绝、原子写入和 CLI。
- 输出材料包：data/reports/thesis/health-v1-2025/。
- 输出文件：manifest.json、report.md、repository_comparison.csv、monthly_metrics.csv、data_quality.csv、model_evaluation.json。
- 由于实验报告仅保存仓库级指标汇总，monthly_metrics.csv 从对应 curated metrics.jsonl 和两个 health 文件补齐；没有读取 raw、processed、.env 或网络。
- 输出验证：5 个仓库、60 条月度记录、5 条质量记录，status=success，provisional=true；输出不包含 reason、annotator 或绝对项目路径。

### 计划 13 测试

- 专项测试：6 passed。
- 首次测试被系统临时目录权限阻断，改用仓库内专用 basetemp 后通过，临时目录已清理。
- CLI --help、py_compile 和真实本地导出通过。
- 全量回归：95 passed，另有 2 个已有依赖弃用警告；`compileall`、CLI --help、`git diff --check` 和敏感信息扫描通过。
- 独立功能 Commit：`29f1762 feat(experiment): export reproducible thesis materials`。
- 真实材料包已验证：5 个仓库、60 条月度记录、5 条数据质量记录，`status=success`、`provisional=true`，输出被 Git 忽略。
- 当前仍保留工作区原有的计划 10/12 文档与 `data/annotations/`，没有混入本次功能 Commit。

## 计划 14：多年度实验功能实现

- 新增 config/repositories.experiment.2024.json，固定 2024 年窗口、5 个仓库、每页 100 条和最多 500 页。
- 扩展 experiment.py 和 experiment_cli.py，支持可选 experiment-config；不传配置时保持 2025 年行为。
- 新增 longitudinal.py、longitudinal_cli.py 和 tests/test_longitudinal.py，支持 2024/2025 报告校验、年度排名、分数差、等级/趋势变化和数据质量摘要。
- 2024 年暂不进行人工标注，不生成虚假的 accuracy、F1 或混淆矩阵。

验证结果：计划 14 第一部分专项测试 10 passed；跨年度与实验配置专项测试合计 14 passed；compileall 和两个 CLI help 检查通过。可配置窗口功能已提交为 d4a6d01 feat(experiment): support configurable experiment windows。

真实执行已完成：批次 20260920T132121422761Z 的 5/5 仓库采集成功；5/5 仓库的 processing、metrics、baseline-v1、calibrated-v1 阶段成功；2024 实验报告为 success，5 个仓库均 eligible、各有 12 个月；跨年度报告为 success，输出 data/reports/experiments/health-v1-2024-2025.json。

跨年度摘要：baseline-v1 2024/2025 仓库平均分为 79.00/73.43，calibrated-v1 为 80.30/74.73；baseline-v1 的趋势变化 3 个仓库，calibrated-v1 的趋势变化 4 个仓库，年度整体等级均未变化。2024 年质量汇总包含 21,154 个事件，窗口外关闭 722 个、合并 122 个动作；报告保持 provisional=true。

最终验证：101 个离线测试通过；compileall、experiment_cli --help、longitudinal_cli --help、git diff --check 和敏感信息检查通过。真实数据和报告均被 Git 忽略，未提交到仓库。

## 计划 15：跨年度论文材料导出（2026-09-22）

### 实现结果

- 新增 src/project_health/analytics/longitudinal_export.py。
- 新增 src/project_health/analytics/longitudinal_export_cli.py。
- 新增 tests/test_longitudinal_export.py。
- 导出器读取 2024/2025 年度报告、跨年度报告、2025 四位标注者评估报告和 10 个 curated 运行目录。
- 输出包含 manifest.json、report.md、repository_comparison.csv、monthly_metrics.csv、data_quality.csv 和 model_evaluation.json。
- 2024 年不生成 accuracy、F1 或混淆矩阵；2025 年只保存聚合人工评估摘要。
- 所有导出结果保持 provisional=true，不修改模型配置和任何输入文件。

### 验证结果

- 真实本地临时导出成功：5 个仓库、120 条年度月度记录、10 条仓库年度质量记录、5 条跨年度比较记录。
- manifest.json 的 annotation_scope 正确为 2024=false、2025=true。
- 输出未包含 reason、annotator、绝对路径、Token 或密码。
- 专项测试：4 passed。
- 新 CLI --help 和 py_compile：通过。
- 默认 pytest 临时目录受系统权限限制，专项测试改用仓库内隔离 basetemp 后通过；测试临时目录已清理。
- 补丁助手出现沙箱锁错误，测试文件的一处缺失导入使用精确单点修复完成，未改变业务逻辑。
- 最终全量回归（仓库内隔离 basetemp）：105 passed，2 个已有依赖弃用警告；compileall、两个 CLI --help、git diff --check 和敏感字段扫描通过。
- 计划 15 变更范围已核对；真实材料包仍位于被 Git 忽略的 data/reports/ 下，未加入 Git；本次按规则创建唯一功能 Commit。
## 计划 16：论文材料包质量审计与复现验收（2026-09-22）

### 计划启动

- 已确认计划 15 真实材料包包含六个必需文件：manifest、Markdown 总结、仓库比较表、月度指标表、数据质量表和模型评估摘要。
- 已确认真实基线为 5 个仓库、2024/2025 两个年度、120 条月度记录和 10 条质量记录。
- 已将计划 16 写入 task_plan.md，并确定审计只读取材料包自身，不访问 raw、processed、curated、.env 或网络。
- 下一步：实现审计模块、离线测试、文档更新和真实材料包验收。
### 计划 16 实现进展

- 新增 src/project_health/analytics/thesis_audit.py：只读审计计划 15 材料包的文件清单、manifest、CSV、模型摘要、跨文件数量和隐私边界。
- 新增 src/project_health/analytics/thesis_audit_cli.py：提供材料包审计命令，内容问题输出脱敏失败报告并返回非零退出码，输出已存在时拒绝覆盖。
- 新增 tests/test_thesis_audit.py：覆盖成功审计、缺文件、manifest 数量错误、敏感字段、输入不变、输出不覆盖和 CLI 退出码。
- 专项测试首次发现 CLI 测试的输出路径预期错误，已改为复用同一输出路径验证拒绝覆盖；修正后专项测试 6 passed。
- 真实材料包审计已通过 46 项检查：status=success、provisional=true、5 个仓库、120 条月度记录、10 条质量记录。
- 已更新根 README、分析文档、实验文档和目录树；下一步执行全量回归、compileall、CLI help、diff 和敏感信息检查。
### 计划 16 最终验证

- 全量 Python 测试：111 passed，2 个已有 FastAPI/Starlette 依赖弃用警告。
- compileall、thesis_audit_cli --help、git diff --check 和敏感信息扫描通过。
- 三个仓库内 pytest 临时目录已清理。
- 计划 16 只包含审计模块、测试和必要文档；真实材料包和审计结果仍位于被 Git 忽略的 data/reports/ 下。
- 已准备创建唯一功能 Commit：feat(experiment): add thesis package audit。

## 实验口径与标注身份完善

- 用户确认第二份标注源中的 A 与 标注者2 为同一人。
- 新增数据字典和完善计划，明确创建队列、Contributor 快照和三位完整标注加第四位争议复核的语义。
- normalize_annotation_identity.py 生成 identities-verified 工作副本：186 条记录，统一 3 条别名；四份源文件 SHA-256 不变。
- 新评估报告 status=success；coverage、models、items、comparison 与旧报告完全一致。
- 全量回归 111 passed（2 个既有依赖警告）。默认模型和历史报告未修改。

## 材料来源追踪与论文表述完善

- 跨年度导出记录 44 个输入文件的 SHA-256、大小和逻辑标识，以及 Python、Git 版本、代码文件哈希；不保存绝对路径。
- 对导出前后输入进行一致性检查；当前模型配置仅标记为导出时参考，历史评分以输入健康度文件内嵌参数为准。
- 修复 Markdown 一致率取值字段：读取 coverage.raw_agreement_rate，而非不存在的 agreement 同名字段。
- 新增论文实验章节草稿与图表编排，明确创建队列限制、快照限制、争议复核角色及评分饱和风险。
- 全量测试 113 passed，2 个已有依赖警告；compileall 与 git diff --check 通过。缺失来源文件异常已统一为脱敏导出错误。
- 真实材料使用唯一权威目录 health-v1-2024-2025-reproducible；旧材料与模型配置保持只读，生成结果不提交。

## 计划 17：Spark/HDFS 最小工程链路

- 当前环境检查：未发现 pyspark、spark-submit、hadoop 或 hdfs，因此没有执行虚假的集群结果。
- 新增可选 project_health.bigdata.spark_parity：从 processed JSONL 按月统计 Commit、Issue、PR、Release 和活跃贡献者，并与 curated metrics.jsonl 对照。
- 新增 spark_cli.py、requirements-spark.txt、bigdata README 和 4 项离线测试；默认 requirements 不增加 PySpark。
- 支持本地 processed 目录和 hdfs:// 输入 URI；报告只写本地聚合对照结果，不复制原始数据。
- 计划 5 的来源追踪和计划 6 的论文章节/图表字段已保留；计划 7 目前完成可选适配和契约测试，集群实跑仍待准备 Spark/Hadoop 环境。

## 计划 18：论文写作前收口启动

- 发现 README、论文草稿和改进计划仍有少量旧表述，需要统一为“人工标注已完成、Spark/HDFS 适配已加入但集群未实跑”。
- 现有跨年度材料包已有输入文件哈希，但 provenance 尚未记录关键 Python 依赖和操作系统版本。
- 现有材料包已具备论文 CSV 数据源，本计划补充无第三方绘图库的表格和 SVG 衍生输出；不改变原始材料包和评分结果。

## 计划 18：论文写作前材料与复现收口结果

- 文档口径已统一：人工标注状态为已完成但样本有限；Spark/HDFS 适配已存在，集群实跑仍未执行。
- 唯一权威跨年度材料包为 data/reports/thesis/health-v1-2024-2025-reproducible；没有覆盖旧材料目录。
- provenance 已记录 44 个输入哈希、生成提交 a33a141、Python 3.12.10、Windows 11、关键依赖版本和 PySpark=null。
- 从材料包生成 paper-assets：3 个 Markdown 表格和 4 个 SVG 图表，衍生包仅读取材料包 CSV/JSON。
- thesis_audit 修复了合法检查 actual 字段显示 invalid/missing 的问题，重新审计 46/46 通过。
- 全量验证 119 passed；compileall、四个 CLI help、git diff --check 和 Git 忽略检查通过。
- 未启动 Spark/HDFS 实际运行环境，未修改 raw、processed、curated、模型配置、标注源文件和报告输入。

## 计划 19：论文实验章节定稿材料

- 新增 docs/experiments/thesis_experiment_materials.md，整理实验对象、时间窗口、年度分数、2025 标注评估、表格/图表映射、推荐正文表述和写作核对清单。
- 核对最终材料包：5 个仓库、2024/2025 各 12 个月、2025 年 60 个共识样本，baseline-v1 accuracy=0.6833、macro-F1=0.6816。
- 明确第四位标注者仅复核争议样本，2024 年没有人工 accuracy/F1，Issue/PR 和 Contributor 的统计边界保持不变。
- 更新 thesis_chapter_draft.md，使图表统一指向 health-v1-2024-2025-reproducible/paper-assets。
- 本计划只做论文材料整理，不启动实际运行环境。

## 计划 20：论文实验章节正式初稿与图表资料整理（2026-09-22）

- 确认 D:/作业/毕设/文档/论文相关 为空后创建论文工作目录及 figures、tables 子目录，没有覆盖用户文件。
- 新增 README.md、 第4章_实验与结果分析.md、图表清单.md 和 来源与复现说明.md。
- 从唯一权威材料包复制 3 个 CSV、1 个 JSON、3 个 Markdown 表格和 4 个 SVG 图表，共 15 个论文工作文件。
- 11 个复制文件逐一完成 SHA-256 对照，全部 match；4 个 SVG 均包含合法 svg 根元素。
- 核对论文正文关键事实：5 个仓库、2024/2025 两年度、120 个 repository-month、60 个 2025 年非 unknown 共识样本、186 条标注记录、原始完全一致率 0.1667、2024 年没有人工 accuracy/F1/混淆矩阵、第四位标注者仅复核争议样本。
- 论文材料只引用已审计材料包，未复制 raw、processed、完整标注 CSV、reason、annotator、Token 或密码；没有启动实际运行环境。
- 已完成：项目全量 Python 测试、compileall、git diff --check、隐私扫描和管理记录 Commit。

### 计划 20 验证结果

- 全量 Python 测试：119 passed，2 个既有 FastAPI/Starlette 依赖弃用警告。
- compileall、thesis_audit_cli --help、thesis_artifacts_cli --help 和 git diff --check 通过。
- 论文目录 15 个预期文件全部存在；11 个复制文件 SHA-256 全部匹配权威材料包；4 个 SVG 均通过根元素检查。
- 论文表格行数核对：repository_comparison 5 行、monthly_metrics 120 行、data_quality 10 行；model_evaluation schema_version=1 且 provisional=true。
- 关键事实和隐私边界核对通过；没有把 raw、processed、完整标注 CSV、标注理由、标注者姓名、Token 或密码写入论文工作副本。
- 没有启动 FastAPI、Vue、Spark、HDFS 或网络采集环境；项目仓库工作区只包含本计划的 3 个管理记录文件。

## 计划 21：论文前 3 章初稿与章节结构校正（2026-09-22）

- 根据已确认的论文结构，将现有实验章节从第 4 章调整为第 5 章，保留第 4 章作为后续系统设计与实现章节。
- 将 4 个图表文件重命名为图 5-1 至图 5-4，并同步更新图表清单、论文 README 和章节交叉引用。
- 新增第 1 章绪论、第 2 章相关技术与理论基础、第 3 章需求分析与总体设计三个 Markdown 初稿。
- 正文严格区分已实现的本地 Python/FastAPI/Vue 功能、可选 Spark/HDFS 适配和未完成的集群实跑、GH Archive、Hive、MySQL。
- 章节内容覆盖研究背景、技术路线、功能需求、非功能需求、总体架构、数据分层、异常处理和当前实现边界。
- 已完成旧编号扫描、正向完成句式扫描、表格/SVG SHA-256 对照和 SVG 合法性检查。
- 已完成：全量 Python 测试、compileall、git diff --check 和管理记录 Commit。

### 计划 21 验证结果

- 全量 Python 测试：119 passed，2 个既有 FastAPI/Starlette 依赖弃用警告。
- compileall 和 git diff --check 通过，测试临时目录已清理。
- 论文目录共 18 个文件；第 1–3 章、第 5 章和图 5-1 至图 5-4 均存在，旧第 4 章实验文件名已移除。
- 正文关键事实、已实现/未实跑边界和 provisional=true 检查通过。
- 4 个表格/JSON 文件和 4 个 SVG 与权威材料包内容 SHA-256 一致；SVG 合法性检查通过。
- 论文目录没有 raw、processed、完整人工标注 CSV、Token、密码或 API Key；项目仓库只包含本计划的 3 个管理记录文件。

## 计划 22：论文第 4 章系统设计与实现初稿（2026-09-22）

- 在 D:/作业/毕设/文档/论文相关/第4章_系统设计与实现.md 完成论文第 4 章 Markdown 初稿。
- 章节依据当前实际代码撰写，覆盖 ingestion、processing、analytics、pipeline、api、frontend 和 bigdata 可选适配。
- 记录了 raw、processed、curated、health 四层数据流，以及 manifest、JSONL、summary、metrics、health 和报告接口契约。
- 说明了 GitHub REST 分页/限流、时间窗口、标准化去重、窗口外 Issue/PR 动作、月度指标、双模型评分、批量失败隔离和 API 路径安全。
- 明确 Vue 看板通过 FastAPI 读取聚合数据；不直接访问 raw、processed、curated，也不请求 GitHub。
- 明确 Spark/HDFS 只有可选 parity 适配和契约测试，GH Archive、Hive、MySQL 和 Spark/HDFS 集群实跑仍未完成。
- 更新论文目录 README，使阅读顺序为第 1–5 章，并将第 4 章纳入目录树。

### 计划 22 验证结果

- 第 4 章目标文件存在，原有第 1–3 章和第 5 章未被覆盖。
- 章节中已核对采集、标准化、指标、健康度、批量、API、前端和 Spark 边界；未写入 Token、密码、原始 JSON 或绝对本地数据路径。
- 论文目录文件数量和章节顺序检查通过。
- 项目全量 Python 测试、compileall、git diff --check 和管理记录 Commit 已完成。
- 未启动网络采集、FastAPI、Vue、Spark/HDFS、MySQL 或 Hive 实际运行环境。

## 计划 24：论文第 1–6 章整体事实与结构审校（2026-09-22）

- 对论文第 1–6 章、README、图表清单、来源说明和表格工作副本完成整体审校。
- 新增 D:/作业/毕设/文档/论文相关/论文整体审校清单.md，记录结构、事实、模型、标注、技术边界、隐私边界和提交前待办。
- 与权威材料包核对通过：5 个仓库、2024/2025 两年度、120 个 repository-month、60 个 2025 非 unknown 共识样本、186 条标注记录、原始完全一致率 0.1667。
- 与权威 CSV/JSON 核对通过：年度资源数量、窗口外关闭/合并动作、年度平均分、accuracy 和 macro-F1。
- 确认第四位标注者只复核争议样本；2024 年不生成人工 accuracy、F1 或混淆矩阵；模型结果保持 provisional=true。
- 提交前剩余事项已明确列为真实参考文献、学校模板排版、视觉版式检查和指导教师审阅，不把它们误写成工程实现缺陷。

### 计划 24 验证结果

- 六章结构和章节编号检查通过。
- 权威材料包事实审计通过：quality_rows=10、monthly_rows=120、repository_rows=5。
- 论文工作副本没有 raw、processed、curated、完整人工标注 CSV、reason、annotator、Token 或密码。
- 项目全量 Python 测试、compileall、git diff --check 和管理记录 Commit 已完成。
- 未启动网络采集、FastAPI、Vue、Spark/HDFS、MySQL 或 Hive 实际运行环境。

## 计划 23：论文第 6 章总结与展望初稿及结构收口（2026-09-22）

- 在 D:/作业/毕设/文档/论文相关/第6章_总结与展望.md 完成第 6 章 Markdown 初稿。
- 总结了数据采集、标准化、月度指标、双模型、批量流水线、FastAPI、Vue 看板和实验材料导出。
- 明确当前实验范围为 5 个 Python 开源项目、2024/2025 两个年度、120 个 repository-month、2025 年 60 个非 unknown 共识样本和 186 条标注记录。
- 明确第四位标注者仅复核争议样本，2024 年没有人工 accuracy、F1 或混淆矩阵，候选模型结果保持 provisional=true。
- 修正第 1 章、第 3 章和论文 README 中第 4 章仍处于“后续补充”状态的过时表述。
- 展望部分保留 GH Archive、更多样本、专家标注、Spark/HDFS 实跑、数据库和模型验证等后续边界，没有把计划内容写成当前成果。

### 计划 23 验证结果

- 论文目录现包含第 1–6 章，阅读顺序与整体结构一致。
- 全论文关键事实、敏感信息和未实跑边界检查通过。
- 项目全量 Python 测试、compileall、git diff --check 和管理记录 Commit 已完成。
- 未启动网络采集、FastAPI、Vue、Spark/HDFS、MySQL 或 Hive 实际运行环境。

## 计划 25：论文格式要求解析与 Word 排版准备（2026-09-22）

- 只读检查用户提供的 `D:\作业\毕设\文档\参考文档\毕业设计论文格式要求（新）.doc`，原始文件未修改。
- 通过 Word 临时转换副本和对象模型提取版式证据：A4 纵向、四边约 2 cm、左侧装订线 1 cm、正文奇偶页眉、正文连续页码、章节分页、三级标题、正文宋体小四号/1.5 倍行距、图表题注和参考文献规则。
- 新增 `D:\作业\毕设\文档\论文相关\论文格式映射清单.md`，逐项记录学校要求与当前 Markdown 材料的对应关系。
- 更新论文目录 README，明确 Word 排版前必须补齐封面个人信息、办学层次、页眉版本和真实参考文献。
- 当前 Markdown 六章正文、图表和表格不变；未修改权威材料包、真实标注文件和项目业务代码。
- Word 视觉验收暂未宣称完成：LibreOffice 已恢复并完成结构渲染检查，但图像查看辅助工具仍出现沙箱锁错误；后续仍需逐页检查。

### 计划 25 当前状态

阶段性完成：格式解析、映射清单和排版缺口已完成；Word 工作副本、自动目录、页眉页码、封面/声明/摘要/致谢占位已生成，真实参考文献和必要个人信息仍待补齐。
### 计划 25 Word 工作副本增量（2026-09-22）

- LibreOffice 26.8.0.3 已恢复，能够将论文工作副本渲染为 PDF 和 63 个 A4 页面 PNG。
- 生成 `D:\作业\毕设\文档\论文相关\毕业设计论文_格式初稿.docx`，包含封面占位、本人声明、中文摘要/关键词、Word 原生自动目录、第 1–6 章正文、4 个图表、3 组论文表格、参考文献占位和致谢占位。
- Word 工作副本结构审计：2 个页面节、6 个一级标题、59 个二级标题、56 个三级标题、4 个内嵌图片、11 个表格；表格宽度、列网格和单元格宽度已统一，table_geometry 检查通过。
- PDF 结构检查：63 页、A4、未加密；目录已展开，正文从页码 1 开始，图 5-1 至图 5-4 和表 5-1 至表 5-3 均存在。
- 工作副本只保留安全说明和待填写占位，没有真实 Token、密码、学号或个人标注信息；没有修改 Markdown 源稿、权威材料包或原始格式文件。
- 图像查看辅助工具仍因沙箱锁失败，尚未将逐页视觉检查写成已通过；后续需检查表格跨页、页眉页脚、图题位置和文字裁切。
- 最终工程回归：使用项目外明确 basetemp 并禁用 pytest 缓存插件后，119 passed, 2 warnings；compileall 和 git diff --check 通过。此前默认 pytest 临时目录权限错误不属于项目代码失败。
## 计划 26 执行记录（2026-09-23）

- 按计划使用 `D:\作业\毕设\_pytest-plan26-20260923` 作为项目外 basetemp，并禁用 pytest 缓存插件；全量结果为 `119 passed, 2 warnings`。
- `python -m compileall -q src tests` 通过；采集、处理、指标、健康度、实验、论文材料、pipeline 和 Spark parity 共 13 个 CLI 的 `--help` 检查通过。
- `frontend/npm ci` 安装 37 个包，`npm run build` 使用 Vite 6.4.3 构建成功；仅出现产物大于 500 kB 的提示，本阶段不做无关拆包重构。
- 敏感信息扫描没有命中高风险密钥模式；`.env` 未被跟踪；raw、processed、curated、reports、node_modules 和 frontend/dist 均保持忽略。
- 更新根 README、`docs/DEVELOPMENT.md` 和 `frontend/README.md`：记录 Windows pytest 权限绕过命令，前端安装改为 `npm ci`。
- 当前 Docker Desktop 为停止状态，Docker daemon 不可连接，PySpark 未安装；没有自动启动、安装或修改 WSL/Docker。
- 未修改论文目录、Word 初稿、真实标注文件、实验报告、模型配置和业务数据。

## 计划 27 当前进度（2026-09-23）

- 已复核 Docker Desktop CustomWslDistroDir 为 D:\Docker\wsl\DockerDesktopWSL；用户启动 Docker Desktop 后复核 D 盘约有 174 GB 可用空间、Docker Engine 29.6.1 正常。
- 已检查固定样例 processed manifest 为 success，仓库 django/django，运行 ID 20260911T010926765897Z；对应 curated metrics.jsonl 存在。
- 样例有 commits 与 pull_requests 数据，issues.jsonl 和 releases.jsonl 为空；空 JSONL 仍可被 parity 读取，但本次不能声称覆盖了非空 Issue/Release 聚合场景。
- 已新增固定镜像 Compose 配置、HDFS 客户端 XML、空 Compose env 文件、Spark parity 容器入口和带磁盘/覆盖保护的 PowerShell 运行脚本。
- Compose 拓扑无宿主机端口，网络为 internal；NameNode/DataNode 使用 named volumes，原始样例和 curated metrics 均只读挂载。
- 已更新根 README 和 bigdata README，明确 parity 仅覆盖五个字段、不是完整指标/健康度模型等价性验证。
- 最终离线回归：119 passed、2 个既有弃用警告；compileall、Spark parity CLI --help、PowerShell AST、两份 Hadoop XML 和 docker compose config 均通过。
- Compose 展开后确认五个服务、两种固定镜像、internal 网络、无宿主机端口、HDFS 副本数 1、Worker 1 核/1 GB；data/reports/spark_hdfs 路径被 Git 忽略。
- git diff --check 通过；脚本报告会核验五类源 JSONL 与 curated metrics 的 SHA-256 前后不变，并拒绝报告内敏感值或 Windows 绝对路径。
- 实际拉取固定 Spark/Hadoop 镜像并启动 Compose 服务；NameNode、1 个 DataNode、Spark Master 和 1 个 Worker 均通过就绪检查。
- 实际运行样例：`django/django` / `20260911T010926765897Z`；Spark 3.5.9、Hadoop 3.5.0、Scala 2.12.18、Java 17.0.19；通过 Standalone Master `spark://spark-master:7077` 从 HDFS 读取。
- 成功报告：`data/reports/spark_hdfs/django-2025-20260923T032702109Z.json`；12 个 2025 月份全部一致，`mismatch_count=0`，实际字段为 `commit_count`、`issue_opened_count`、`pr_opened_count`、`release_count`、`active_contributor_count`。
- 运行脚本验证 processed 六个输入文件和 curated metrics 对照文件的 SHA-256 前后不变；报告通过敏感信息/绝对路径检查，`data/reports/` 被 Git 忽略。
- 样例 `issues.jsonl` 和 `releases.jsonl` 为空；相关字段仍比较为零，但非空 Issue/Release 行为需要后续样例才能验证。
- 排障后修正 Hadoop 3.5.0 环境变量配置转换、named volume 初始属主、HDFS superuser exec 身份和 Spark submit 绝对路径。一个失败 Spark 提交尝试的 HDFS 输入目录保留在独立 attempt 路径，未删除；HDFS volumes 与服务保持运行。
- 最终全量回归：119 passed、2 个既有依赖弃用警告；compileall、Spark parity CLI help、Compose 配置、PowerShell AST、XML 解析和 git diff --check 均通过。计划 27 按约定以独立功能 Commit 收口；真实 parity 报告保留在被忽略的 data/reports 下。

## 计划 28 执行记录（2026-09-23）

- 仓库起始状态干净，最近提交为计划 27 功能提交 `7d24dce`。
- Docker Engine 29.6.1 正常；计划 27 的 NameNode、DataNode、Spark Master、Worker、Client 均运行，两个 HDFS named volumes 保留；D 盘约 174.5 GB 可用。
- 选用现有 `fastapi/fastapi` processed run `20260920T132244454524Z` 和对应 curated 指标；2024-01 至 2025-01 半开窗口，12 个月，Issue 82 条、PR 1195 条、Release 25 条，关闭/合并生命周期样本均非空。
- 已核对 Python 契约：窗口外 closed/merged 不计入；关闭/合并动作归属动作月份；时长逐条先按 Python `round(total_seconds / 86400, 2)`，再取中位数并舍入两位；PR 合并率分母为该月 closed 数，为零时 null。
- 全量 13 字段 parity、manifest 窗口校验和可参数化 Docker 脚本已实现；离线定向测试初轮 11 passed，最终全量回归待完成。
- 首次执行发现 NameNode 重启后仍处于 safemode extension；脚本已改为等待 `Safe mode is OFF` 后才上传。该 attempt 未创建 HDFS 目标目录。
- 第二次执行完成 HDFS 输入读取，但 Spark executor 无法反序列化依赖本地 `project_health` 包的顶层 UDF；已将 UDF 改为自包含局部函数。对应失败 attempt 的已上传 HDFS 目录予以保留。
- 第三次执行成功：Docker Standalone Spark 3.5.9 / Hadoop 3.5.0；`fastapi/fastapi` 运行 `20260920T132244454524Z`，12 个月、13 字段 `mismatch_count=0`。
- 简化可选 Spark 类型导入后，使用第四个全新 HDFS attempt `20260923T043248964Z` 对最终代码版本复跑成功；最终报告为 `data/reports/spark_hdfs/fastapi-20260920T132244454524Z-20260923T043248964Z.json`。非空 Issue、Release、关闭/合并和生命周期均参与验证。
- 运行脚本确认 processed 六个输入文件与 curated `metrics.jsonl` 的 SHA-256 前后不变；报告在 Git ignore 范围内。Plan27 named volumes 和历史数据未删除、格式化或重建。
- 最终代码版本使用全新 HDFS attempt `20260923T043248964Z` 复跑成功；报告 `status=success`、13 字段、12 个月、0 mismatch。
- 最终工程回归：`127 passed, 2 warnings`（均为现有 Starlette/TestClient 依赖弃用警告）；compileall、Spark CLI help、Compose config、PowerShell AST、最终报告隐私/忽略及 `git diff --check` 均通过。

## 计划 29 执行记录（2026-09-23）

- 确认 2024、2025 两份实验报告对应的 10 个仓库年度运行均有完整 processed 文件及 curated `metrics.jsonl`，每项 12 个月。
- 发现 Python 月活贡献者集合包括 Release 作者，而 Spark 原聚合未包括；已在 Spark 的活跃作者联合流中加入 Release，并增加对单月必需字段缺失的拒绝测试。
- 新增合成场景生成器和 Docker Spark 场景运行器。合成 temporal/sparse 两种输入在 Spark `local[1]` 中以 13 字段零差异通过；malformed 输入按预期失败且不生成报告。
- `tests/test_spark_parity.py` 定向测试：14 passed；`compileall` 和 `git diff --check` 通过。
- 初次场景运行暴露 PowerShell JSON 属性计数访问错误，之后暴露容器路径把 `spark_hdfs` 重复拼接的问题；均已修复并重新使用新唯一场景目录执行成功。失败场景目录按保留策略留在 `data/reports/spark_hdfs/scenarios/`，未删除。
- 计划 29 阶段一已完成并提交；阶段二现已完成代码、十组实际 HDFS parity 和批次汇总。
- Compose 将 `data/processed` 与 `data/curated` 根目录只读挂载；Docker Engine 29.6.1、D 盘数据位置和当时 174.3 GB 可用空间均通过启动前检查。NameNode 和 Spark client 因挂载配置变更重建容器，两个现有 named volumes 保留，未执行删除或格式化。
- 新增 `batch_parity.py`/CLI 和批量 PowerShell 调度器：准备阶段校验两份年度报告、10 组运行/窗口/身份及完整 12 月指标；执行按年度、仓库顺序串行；失败状态、跳过状态和输入哈希进入汇总。
- temporal、sparse、malformed 三个合成场景在 Spark 容器验证通过；两种有效场景均为 13 字段零差异，malformed 按预期拒绝。
- 2024/2025 十个运行的 Spark/HDFS 作业全部成功，每个报告均为 12 月、13 字段、0 mismatch。首轮批量包装器因容器输出路径未继承报告子目录而把十个 run 误记为协调器失败；已修复路径映射，并将十份成功报告从保留的挂载根目录复制到新的独立批次目录，重新校验后得到权威汇总 `data/reports/spark_hdfs/batches/reconciled-20260923T054452182Z/summary.json`。
- 最终汇总：`status=success`、10/10 成功、120/120 月、1560/1560 指标值、0 mismatch period/field；两份实验报告、所有 processed 六文件和 curated metrics 的 SHA-256 检查通过。修复后没有重跑 Spark 作业；首轮失败协调器报告和所有 HDFS attempts 保留。
- 全量回归：138 passed，保留 2 个既有 Starlette/TestClient 弃用警告；`compileall`、批量 CLI help 已通过。Compose 与三份 PowerShell 脚本 AST、敏感信息扫描和 `git diff --check` 在提交前复核。
- 阶段二功能已提交：`3201120 feat(bigdata): add batch Spark parity validation`；当前另行补做无效单运行报告隔离修复。

## 计划 29 收尾修复启动记录（2026-09-24）

- 用户重启应用后，`apply_patch` 临时文件创建与删除冒烟测试均成功；探针已清除，未触碰 ACL 或项目文件。
- 当前项目工作区起始状态干净，批量功能提交 `3201120 feat(bigdata): add batch Spark parity validation` 已位于 HEAD。
- 代码检查确认 finalizer 在安全路径解析后直接调用 `_validate_run_report()`；该函数遇到损坏 JSON、schema/身份不符或字段结构错误时抛出 `BatchParityError`，导致剩余运行无法进入汇总。
- 首次从仓库根目录运行 `pytest` 时，pytest 尝试收集 `data/reports/thesis/` 下受限访问的真实报告目录并在收集阶段报 PermissionError；后续全量测试改为明确指定 `tests/`，不读取或修改这些数据目录。
- finalizer 现将单运行报告的 JSON、schema、身份和指标字段校验错误隔离为 `failed` / `invalid_report`，不计入该运行的月份/字段数量、不泄露异常文本，并继续汇总后续运行。
- `_relative_file()` 和 `_contained_path()` 现同时拒绝 POSIX/Windows 绝对路径、Windows 盘符相对路径和路径穿越；未提供 `report_file` 时原有 `missing_report` 行为不变。
- 回归用例覆盖 4 类损坏报告；每类均验证 9/10 项继续汇总、损坏项失败、报告内容与绝对路径不泄漏。另验证 `missing_report` 分类保持不变；路径测试覆盖 `..`、POSIX 绝对路径、Windows 绝对路径与盘符相对路径。
- 定向测试：17 passed；全量 `tests/`：146 passed，2 个既有 Starlette/TestClient 弃用警告。`compileall`、`batch_parity --help`、`git diff --check`、敏感凭据模式扫描均通过。
- 独立修复提交：`fix(bigdata): isolate invalid batch parity reports`。未重跑 Spark/HDFS 作业，未触碰真实数据和 Docker volumes。

## 计划 30 规划启动（2026-09-24）

- 已确认 Plan29 收尾提交 `7611cfb` 后工作区干净。
- 已核对 README 路线图、Spark 13 指标 parity、Python summary/health 契约和 API 的可配置 curated 根目录。
- 计划草案聚焦单运行 Spark 指标物化：先与 Python curated 结果逐月校验，再在隔离目录生成兼容的 summary、双模型健康度结果，供 API 通过显式根目录读取。
- 本阶段只形成方案，未启动 Spark/HDFS、未读取真实数据、未修改业务代码，也未创建 Commit；等待用户审阅后再执行。

## 计划 30 实施启动（2026-09-24）

- 用户已明确批准实现计划 30。
- 本回合恢复时工作区保留规划阶段的 `task_plan.md`、`progress.md`、`findings.md` 未提交改动；确认 Git 根目录为 `D:\作业\毕设\项目`，无仓库内额外 `AGENTS.md`，未同步会话扫描未发现额外上下文。
- 当前开始实现与离线测试阶段；尚未运行 Spark/HDFS，也未启动 Docker 服务。
- 已确认样例 fastapi/fastapi 2024 processed 与 curated 输入均存在，processed 运行成功且窗口为 2024-01-01 至 2025-01-01 UTC；Python curated 有 12 个月，Contributor snapshot 为 457 条/4877 次贡献。
- 已确认旧 parity loader 会拒绝空 metrics 文件，因此新物化 reference 校验需兼容合法零事件运行，但不得改变旧 parity loader 的契约。
- 首轮专项测试发现评分器要求 staging 输入目录 basename 与 `source_run_id` 相同，随机临时目录名不满足该契约；另有空数据测试夹具未创建父目录。已定位修复方向，尚未运行真实 Spark。

## 计划 30 实施结果（2026-09-24）

- 新增 Spark 单运行物化接口 `materialize_spark_metrics()`、`spark_metrics_cli.py`、Docker thin entrypoint 和 PowerShell HDFS runner。Spark 逐月对照 Python reference 的全部 13 项指标及 summary totals/snapshot；成功后在独立暂存运行目录生成 metrics、summary 和由 Python 评分器生成的双模型 health，再原子发布到 `data/spark-curated`。
- 暂存目录按 `.spark-<随机值>.partial/<repo-slug>/<run-id>` 组织，满足现有 health 输入身份约束；短暂存前缀兼顾 Windows pytest 深层临时路径限制。失败只清理本次暂存目录，已有输出拒绝覆盖。
- Compose 为 Spark client 添加模型配置只读挂载和独立 Spark 输出挂载；新增 `data/spark-curated/README.md`，Git 忽略生成物但保留目录说明。Docker runner 校验 Engine、D 盘 Docker Desktop 数据位置、剩余空间、源身份与哈希，使用固定镜像和 `--pull never`，不清理或格式化 HDFS/volumes。
- 离线定向测试 `tests/test_spark_metrics.py` + parity 回归：21 passed。全量 `python -m pytest -q tests`：153 passed，2 个既有 Starlette/TestClient 依赖弃用警告。`compileall`、CLI `--help`、Compose `config --quiet`、PowerShell AST 与 `git diff --check` 通过。
- 实跑预检：Docker Engine 29.6.1 可在授权的只读/运行权限下访问；本地固定 Spark 3.5.9 与 Hadoop 3.5.0 镜像存在；D 盘 Docker Desktop 数据在 `D:\Docker\wsl\DockerDesktopWSL`，当时约 174.16 GB 可用；两份 HDFS named volumes 保留。项目容器此前未运行，本次按计划启动，不拉取镜像、不清理、不格式化。
- 使用 `fastapi/fastapi` processed run `20260920T132244454524Z`，向 HDFS 新 attempt `20260924T013116858Z` 上传现有五类 JSONL 和 manifest。Spark 3.5.9 / Hadoop 3.5.0 聚合后成功生成 `data/spark-curated/fastapi__fastapi/20260920T132244454524Z/`，manifest 显示 12 个月、13 字段、0 mismatch；summary totals 与 snapshot 匹配，两个 health 文件与 Python reference 的分数、等级、趋势及 12 个月明细完全一致。
- 首轮 PowerShell runner 在健康度后置校验处因 `-ne` 将两个内容相同的嵌套 `trend` 对象按引用比较而误报失败。修正为比较序列化后的趋势/月份对象；未重跑以避免覆盖既有输出。通过独立结构比较、API TestClient 验证 `runs`、summary、metrics、baseline-v1 与 calibrated-v1 health 全部返回成功；当前 processed 六文件和 curated metrics SHA-256 与计划 29 成功批次记录一致。
- Spark manifest 不含本地绝对路径、HDFS URI、Token 或密码；`data/spark-curated` 生成文件经 `git check-ignore` 确认为忽略，实际数据未加入 Git。未停止既有其他容器、未删除或清理任何 volumes/镜像/attempt。
- 计划 30 代码、测试、文档与真实样例记录按单独功能提交 `feat(bigdata): materialize Spark metrics artifacts` 收口；生成的 Spark 运行产物仍被 Git 忽略。
