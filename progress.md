# Progress Log

## Session: 2026-09-10

### Phase 1: 需求与现状确认

- **Status:** complete
- Actions taken:
  - 检查 Git 根目录、分支和工作区状态。
  - 确认当前仓库为空仓库，仅存在 `.git`。
  - 阅读并理解上级目录中的项目选题总结和参考资料定位。
- Files created/modified:
  - `task_plan.md`
  - `findings.md`
  - `progress.md`

### Phase 2: 结构与基础配置设计

- **Status:** complete
- Actions taken:
  - 确定本地 Python 优先、数据处理与 Web 服务解耦的结构。
  - 确定不在初始化阶段强制引入 Hadoop、Spark 集群和数据库运行环境。
- Files created/modified:
  - `task_plan.md`
  - `findings.md`

### Phase 3: 项目骨架实现

- **Status:** complete
- Actions taken:
  - 创建项目说明、依赖、环境变量模板和 Git 忽略规则。
  - 创建 FastAPI 健康检查入口和最小测试。
  - 创建数据采集、处理、分析、数据分层、文档和前端预留目录说明。
- Files created/modified:
  - `README.md`
  - `.gitignore`
  - `.env.example`
  - `requirements.txt`
  - `src/project_health/`
  - `data/`
  - `docs/`
  - `frontend/`
  - `tests/`

### Phase 4: 验证与交付

- **Status:** complete
- Actions taken:
  - 使用仓库根目录运行 Pytest，健康检查测试通过。
  - 使用 Python compileall 检查源码和测试文件语法。
  - 检查 README 必需章节和目录路径均存在。
  - 扫描敏感值并验证环境变量、数据、IDE、日志和 Spark/Hadoop 临时文件忽略规则。
  - 确认 `.env.example` 和目录说明文件没有被误忽略。
- Files created/modified:
  - `task_plan.md`
  - `progress.md`

### Phase 5: GitHub REST 采集功能

- **Status:** complete
- Actions taken:
  - 创建 `GitHubClient`，支持请求头、分页、有限重试和限流等待。
  - 创建五类资源采集器和 UTC 日期窗口过滤。
  - 创建 JSONL、运行目录和 manifest 存储。
  - 创建 `python -m project_health.ingestion.cli` 命令行入口。
  - 补充模拟 HTTP、分页、失败、时间过滤和文件输出测试。
- Files created/modified:
  - `requirements.txt`
  - `README.md`
  - `src/project_health/ingestion/`
  - `tests/test_ingestion.py`

### Phase 6: GitHub 采集功能验证

- **Status:** complete
- Actions taken:
  - 完整 Pytest 通过。
  - `compileall` 通过。
  - CLI 参数错误返回非零退出码。
  - README、目录、敏感信息和忽略规则检查通过。
  - 暂存区检查通过，准备提交功能 Commit。
- Files created/modified:
  - `task_plan.md`
  - `progress.md`

### Phase 7: 本地数据标准化与清洗

- **Status:** complete
- Actions taken:
  - 增加成功采集运行的源 manifest 和五个资源文件校验。
  - 增加 Commit、Issue、Pull Request、Contributor 和 Release 的标准化记录。
  - 统一 UTC 时间、保留完整 `raw`、单次运行去重并统计异常原因。
  - 增加本地处理 CLI、处理 manifest 和原子 JSONL 输出。
  - 使用内联样例测试成功处理、时间回退、去重、异常跳过、失败输入和 CLI。
  - 使用真实采集样例完成本地处理验证，未修改原始数据。
- Files created/modified:
  - `src/project_health/processing/normalizer.py`
  - `src/project_health/processing/cli.py`
  - `tests/test_processing.py`
  - `src/project_health/processing/README.md`
  - `data/processed/README.md`
  - `README.md`
  - `task_plan.md`
  - `progress.md`

### Phase 8: 本地活跃度指标计算

- **Status:** complete
- Actions taken:
  - 增加标准化运行校验和五类 JSONL 读取。
  - 按月计算 Commit、Issue、Pull Request、Contributor 和 Release 指标。
  - 按动作时间统计 Issue/PR 关闭和合并数量。
  - 增加 PR 合并率、Issue/PR 生命周期中位数和月度活跃贡献者统计。
  - 生成 `summary.json` 和 `metrics.jsonl`，不计算健康度评分或 Issue 积压量。
  - 增加指标 CLI、输入校验、测试和分析文档。
  - 使用真实标准化样例完成本地指标计算验证。
- Files created/modified:
  - `src/project_health/analytics/metrics.py`
  - `src/project_health/analytics/cli.py`
  - `tests/test_metrics.py`
  - `src/project_health/analytics/README.md`
  - `README.md`
  - `task_plan.md`
  - `progress.md`

### Phase 9: 健康度评分与趋势分析

- **Status:** complete
- Actions taken:
  - 使用 `data/curated` 的月度指标作为唯一输入。
  - 实现活动度、协作度、响应度三项透明基线评分。
  - 输出月度 0–100 分、等级、相邻月份趋势和组件变化驱动因素。
  - 增加输入 schema 校验、已有输出保护和原子 JSON 写入。
  - 保持 Python 标准库实现，不接入网络、数据库、Spark 或 HDFS。
  - 使用真实标准化样例生成 79 个月的 `health.json`。
- Files created/modified:
  - `src/project_health/analytics/health.py`
  - `src/project_health/analytics/health_cli.py`
  - `tests/test_health_scoring.py`
  - `src/project_health/analytics/README.md`
  - `README.md`
  - `task_plan.md`
  - `progress.md`

### Phase 10: FastAPI 本地只读查询接口

- **Status:** complete
- Actions taken:
  - 使用 `CURATED_DATA_ROOT` 或默认 `data/curated` 读取已有指标和健康度 JSON 文件。
  - 增加运行列表、摘要、月度指标和健康度分资源 GET 接口。
  - 支持月份闭区间筛选，健康度结果按筛选范围重算摘要和趋势。
  - 保留 `/health`，不触发计算、不写文件、不接入数据库或外部网络。
  - 增加安全路径校验、结果结构校验、404/400/500 错误映射和 Pydantic 响应外壳。
  - 使用真实指标样例完成运行列表、摘要、指标筛选和健康度筛选验证。
- Files created/modified:
  - `src/project_health/api/curated.py`
  - `src/project_health/api/main.py`
  - `src/project_health/api/README.md`
  - `src/project_health/analytics/health.py`
  - `tests/test_api.py`
  - `.env.example`
  - `data/curated/README.md`
  - `README.md`
  - `task_plan.md`
  - `progress.md`
  - `findings.md`

### Phase 11: 健康度模型配置化与初步校准评估

- **Status:** complete
- Actions taken:
  - 将 baseline-v1 和 calibrated-v1 参数集中到版本化 JSON 配置文件。
  - 使用不可变 `HealthModelConfig` 读取、校验并嵌入实际模型参数。
  - 扩展健康度 CLI，保留默认 baseline-v1，并为 calibrated-v1 提供独立输出文件。
  - 增加本地模型对比、固定场景约束检查和单因素敏感性评估 CLI。
  - 使用本地测试样例和真实 79 个月指标样例完成验证，没有访问外部网络。
- Files created/modified:
  - `config/health_models.json`
  - `src/project_health/analytics/health.py`
  - `src/project_health/analytics/health_cli.py`
  - `src/project_health/analytics/calibration.py`
  - `src/project_health/analytics/calibration_cli.py`
  - `tests/test_health_calibration.py`
  - `.gitignore`
  - `README.md`
  - `src/project_health/analytics/README.md`
  - `task_plan.md`
  - `progress.md`
  - `findings.md`

### Phase 12: 多仓库实验配置与批量采集（计划 7）

- **Status:** complete
- Actions taken:
  - 增加 `config/repositories.example.json`，统一声明时间窗口、分页参数和仓库顺序。
  - 增加批量配置校验、串行采集编排和 `data/raw/batches/<batch-id>/manifest.json`。
  - 复用现有单仓库采集器；单仓库失败时记录脱敏错误并继续后续仓库，整批最终保持 `failed` 状态。
  - 增加 `--dry-run`，配置校验阶段不读取 Token、不访问网络、不创建数据文件。
  - 增加 16 个离线批量采集测试，并更新采集、项目计划、进度和发现文档。
- Files created/modified:
  - `config/repositories.example.json`
  - `src/project_health/ingestion/batch.py`
  - `src/project_health/ingestion/batch_cli.py`
  - `tests/test_batch_ingestion.py`
  - `src/project_health/ingestion/README.md`
  - `README.md`
  - `task_plan.md`
  - `progress.md`
  - `findings.md`

### Phase 13: 批量本地流水线与跨仓库健康度评估（计划 8）

- **Status:** complete
- Actions taken:
  - 新增 `project_health.pipeline`，以计划 7 批量 manifest 为唯一输入，按 manifest 顺序串行处理成功仓库。
  - 复用标准化、月度指标和健康度计算函数，依次生成 processed、curated、baseline-v1 和 calibrated-v1 结果。
  - 对单仓库的处理、指标和模型阶段进行失败隔离；不覆盖已有输出，并继续处理后续仓库。
  - 生成只包含相对目录和必要摘要的跨仓库 JSON 报告，包含模型排名和 calibrated-baseline 分数差值。
  - 增加批量流水线测试、CLI 入口和本阶段文档更新；未访问网络、未读取 Token、未修改原始数据。
- Files created/modified:
  - `src/project_health/pipeline.py`
  - `src/project_health/pipeline_cli.py`
  - `tests/test_pipeline.py`
  - `README.md`
  - `task_plan.md`
  - `progress.md`
  - `findings.md`

### Phase 14: 计划 9 时间边界修复（进行中）

- **Status:** in_progress
- Actions taken:
  - 发现旧样例中窗口内创建、窗口外关闭或合并的 Issue/PR 会把指标月份延伸到采集窗口之外。
  - 在 processed manifest 中保存源采集窗口，指标层对 Issue 关闭和 PR 关闭/合并动作使用左闭右开窗口过滤。
  - 保留标准化记录中的原始动作时间，不修改 `raw` 或标准化 JSONL。
  - 对没有窗口字段的旧 processed manifest 保留兼容行为，并将其留给计划 9 实验评估器标记为不可用。
  - 增加窗口边界、窗口内动作和原始输入不变测试。
- Files created/modified:
  - `src/project_health/processing/normalizer.py`
  - `src/project_health/analytics/metrics.py`
  - `tests/test_processing.py`
  - `tests/test_metrics.py`
  - `src/project_health/processing/README.md`
  - `src/project_health/analytics/README.md`
  - `task_plan.md`
  - `progress.md`
- Next:
  - 运行边界专项测试和完整回归，创建 `fix(analytics): enforce collection window boundaries`。

### Phase 14: 计划 9 真实样本实验评估功能（代码完成，真实采集待执行）

- **Status:** in_progress
- Actions taken:
  - 增加 `config/repositories.experiment.json`，固定 5 个公开仓库、2025 年全年窗口、每页 100 条和最多 500 页；实际高活跃仓库数据量促使实验配置提高安全上限。
  - 增加只读实验评估器和 CLI，读取 batch manifest、pipeline report、raw/processed manifest、summary、metrics 和双模型 health 文件。
  - 增加窗口一致性、处理异常、窗口外关闭/合并动作、至少 6 个月、模型身份和指标结构质量门槛。
  - 增加 baseline-v1/calibrated-v1 稳定排名、分数差统计、等级/趋势变化和数据覆盖摘要。
  - 增加实验说明、人工标注 CSV 模板，并明确 `provisional: true` 不代表最终论文模型。
  - 增加 6 个离线实验评估测试，覆盖成功、窗口缺失、月份不足、阶段失败、报告保护、路径穿越和 CLI。
- Files created/modified:
  - `config/repositories.experiment.json`
  - `src/project_health/analytics/experiment.py`
  - `src/project_health/analytics/experiment_cli.py`
  - `tests/test_experiment.py`
  - `docs/experiments/README.md`
  - `docs/experiments/health_annotations.example.csv`
  - `README.md`
  - `src/project_health/analytics/README.md`
  - `docs/README.md`
  - `task_plan.md`
  - `progress.md`
- Next:
  - 完成全量测试和安全扫描后提交 `feat(experiment): add real sample evaluation report`，再运行固定 5 仓库真实实验。

## Test Results

| Test | Expected | Actual | Status |
|------|----------|--------|--------|
| Git root | `D:\作业\毕设\项目` | 已确认 | PASS |
| Initial worktree | 无业务文件、无待提交文件 | 已确认 | PASS |
| FastAPI health test | 返回 200 和 `{"status": "ok"}` | 1 passed | PASS |
| Python compileall | `src` 和 `tests` 无语法错误 | 无输出且退出码为 0 | PASS |
| README and structure | 必需路径和章节全部存在 | 检查通过 | PASS |
| Sensitive-value scan | 无真实 Token、密码或密钥 | 无匹配 | PASS |
| Ignore rules | 敏感、临时和大文件路径被忽略；`.env.example` 可提交 | 检查通过 | PASS |
| Ingestion test suite | 模拟 HTTP 场景全部通过 | 9 passed | PASS |
| Processing test suite | 标准化、去重、异常和 CLI 场景全部通过 | 6 passed | PASS |
| Metrics test suite | 月度聚合、比率、时长、快照和 CLI 场景全部通过 | 5 passed | PASS |
| Health scoring test suite | 组件评分、缺失响应度、趋势、输入校验和 CLI 全部通过 | 4 passed | PASS |
| Full regression suite | 采集、标准化、指标和健康度测试全部通过 | 24 passed, 2 dependency warnings | PASS |
| Real metrics sample | 生成健康度结果并保持输出被忽略 | 79 periods, `health.json` generated | PASS |
| API test suite | 路由、运行发现、筛选、错误和只读性场景全部通过 | 7 passed | PASS |
| API real sample | Uvicorn 进程级查询成功 | `/health=ok`, metrics/health each 2 periods | PASS |
| Health calibration test suite | 配置、双模型输出、场景检查、敏感性和 CLI 全部通过 | 4 passed | PASS |
| Health calibration real sample | 生成 calibrated-v1 和双模型评估报告 | 79 periods, 2 models, 10 sensitivity records, checks passed | PASS |
| Batch ingestion test suite | 配置校验、顺序、失败隔离、脱敏、dry-run 和 CLI 退出码 | 16 passed | PASS |
| Batch syntax and whitespace checks | 新增批量模块无语法和空白错误 | `compileall`、`git diff --check` 通过 | PASS |
| CLI validation | 非法仓库和反向日期均非零退出 | 退出码 2 | PASS |
| Full regression suite after Plan 6 | 采集、标准化、指标、健康度和 API 测试全部通过 | 35 passed, 2 dependency warnings | PASS |
| Python compileall after Plan 6 | `src` 和 `tests` 无语法错误 | 无输出且退出码为 0 | PASS |
| Sensitive and ignore scan | 实验输出不进入 Git，未发现敏感信息 | `data/reports/*` ignored, no secret match | PASS |
| `git diff --check` | 无空白错误 | 通过 | PASS |
| Pipeline test suite | manifest 校验、顺序执行、阶段失败隔离、双模型报告和 CLI 退出码 | 14 passed | PASS |
| Pipeline compile/help | 批量模块语法正确且 CLI 帮助可显示 | `compileall` 通过，`--help` 正常显示 | PASS |
| Full regression suite after Plan 8 | 全部项目测试通过 | 65 passed, 2 dependency warnings | PASS |
| Plan 8 sensitive scan | 未发现真实 Token、密钥或私密路径 | 扫描无匹配；测试仅使用占位值并验证脱敏 | PASS |
| Plan 8 `git diff --check` | 无空白错误 | 通过 | PASS |
| Plan 9 real batch collection | 固定 5 个仓库、2025 全年窗口和完整资源采集 | batch `20260911T010314970330Z`，5/5 成功；Issues API 使用窗口 `since`，实验配置最多 500 页 | PASS |
| Plan 9 local batch pipeline | 五个仓库完成 processing、metrics、baseline-v1、calibrated-v1 | 5/5 仓库四阶段全部成功，均生成 12 个月结果 | PASS |
| Plan 9 experiment evaluation | 所有仓库通过窗口、身份、结构和月份质量门槛 | `health-v1-2025-final.json`：success，5 eligible，0 excluded，provisional=true | PASS |
| Plan 9 full regression | 全部测试、编译、CLI 帮助和 diff 检查通过 | 75 passed，2 个既有依赖弃用警告；`compileall`、`git diff --check` 通过 | PASS |

### Phase 14: 计划 9 真实样本执行

- **Status:** complete
- Actions taken:
  - 修复 GitHub 传输层超时、不完整响应和网络 I/O 异常的有限重试，提交 `b65e542`。
  - 发现高活跃仓库会超过 100 页，并将论文实验配置上限调整为 500；提交 `6ffe58e`。
  - 发现 Issues API 从最早历史页分页，增加 `since` 服务端下限并保留本地 `created_at` 过滤；提交 `b831ccd`。
  - 发现 GitHub raw 文本中的 `U+2028` 会被 `splitlines()` 误拆，改为 JSONL 文件流逐行审计；提交 `e180068`。
  - 完成第三个全新真实批次、批量本地流水线和实验评估报告；保留此前失败报告和失败运行目录作为被忽略的审计材料，不覆盖或删除。
- Results:
  - 五个仓库均完成采集、标准化、指标计算和双模型评分；每个仓库均有 12 个月数据。
  - 实验报告总事件数为 16,466，资源记录数为 commits 3,310、issues 1,090、pull requests 4,674、contributors 2,062、releases 61。
  - baseline-v1 与 calibrated-v1 的健康等级均未变化；趋势方向变化 1 家，平均分差为 1.30。
  - 报告路径：`data/reports/experiments/health-v1-2025-final.json`；所有真实数据和报告均被 `.gitignore` 排除。

### Phase 15: 计划 10 人工标注模板与共识工作流

- **Status:** complete
- Actions taken:
  - 新增人工标注上下文校验，固定要求计划 9 的 5 个仓库和 60 个月份样本。
  - 新增 CSV 模板生成，按仓库和月份稳定排序，只预填 `repo`、`period`，不生成伪造标签。
  - 新增 CSV 严格校验，支持空行待标注、`unknown`、0–1 置信度和标注者唯一键。
  - 新增多标注者多数投票、并列处理、冲突数和基础一致性统计。
  - 新增 `annotation_cli prepare` 和 `evaluate` 命令。
  - 新增 baseline-v1/calibrated-v1 等级评估、accuracy、宏平均 F1、各等级指标和混淆矩阵。
  - 部分标注输出 `draft`，全量 60 条非 `unknown` 共识且至少三类等级时标记为可用于正式比较；不自动修改模型配置。
- Files created/modified:
  - `src/project_health/analytics/annotations.py`
  - `src/project_health/analytics/annotation_cli.py`
  - `tests/test_annotation_evaluation.py`
  - `README.md`
  - `src/project_health/analytics/README.md`
  - `docs/experiments/README.md`
  - `task_plan.md`
  - `progress.md`
  - `findings.md`
- Test results:
  - `python -m pytest -q tests/test_annotation_evaluation.py`: 9 passed
  - `python -m compileall -q src tests`: passed
  - `python -m project_health.analytics.annotation_cli --help`: passed
  - `git diff --check`: passed
- Next:
  - 使用人工填写的 CSV 运行正式标签比较；在获得足够专家标注前保持 `provisional: true`。

## 5-Question Reboot Check

| Question | Answer |
|----------|--------|
| Where am I? | GitHub 采集、标准化、活跃度指标、健康度模型、初步校准、FastAPI 查询和批量本地流水线均已完成 |
| Where am I going? | 下一阶段使用批量结果开展真实样本实验，再扩展 GH Archive、数据存储和 Vue 可视化 |
| What's the goal? | 将月度 GitHub 活动指标转换为可解释、可配置和可验证的健康度评分与趋势 |
| What have I learned? | 缺少响应度样本不应等同于低分；初版权重必须保留为可校准假设 |
| What have I done? | 已完成采集 CLI、标准化 CLI、指标 CLI、健康度 CLI、模型评估 CLI、批量流水线、跨仓库报告、测试和文档 |

## Error Log

| Error | Attempt | Resolution |
|-------|---------|------------|
| 测试从仓库上级目录执行，导致 `project_health` 无法导入 | 1 | 已确认原因，改为从仓库根目录执行测试 |
| JSONL 测试断言把单行记录当作 JSON 数组 | 1 | 改为逐行解析 JSONL 后再断言记录列表 |
| 规划文件补丁首次未匹配当前决策表文本 | 1 | 重新读取文件中的精确行后，使用针对性补丁完成计划更新 |
| 真实样例 API 验收命令首次发生 PowerShell/Python 引号错误 | 1 | 改用 PowerShell 单引号包裹 Python 代码后完成 TestClient 验收 |
| 计划 8 专项测试首次因测试模块遗漏导入 `pipeline_cli_module` 失败 | 1 | 补充显式导入后重新执行，专项测试通过 |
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
