# 项目进展报告（2026-09-30）

## 当前结论

项目已经具备从 GitHub REST 数据采集、月度指标与候选健康度计算，到本地 API、Web 看板、命令行和 Windows 桌面入口的完整软件链路。现有离线、数据库/数仓样例和多项真实页面验收都有记录；第二阶段的主要实现也已落地。

目前处于第二阶段交付收尾：10 个小计划中，计划 46–51 和 53 已完成验收；计划 52、54 仍缺少指定的真实页面证据，计划 55 等这些门槛后再收口。这个数字只描述第二阶段小计划的状态，不代表整个项目完成百分比。

本报告对应 2026-09-30（Asia/Shanghai）的仓库快照：代码 HEAD 为 `c4471ef`，CLI Ctrl+C 修复提交为 `a13f670`。撰写前工作树中的 `findings.md`、`progress.md`、`task_plan.md` 是本轮管理记录的未提交修改。本报告根据已存在的代码、验收文档和产物元数据汇总；本次没有重跑测试、构建或服务验收。

## 现在已能做什么

- 对五类 GitHub REST 资源（Commit、Issue、Pull Request、Contributor、Release）采集和本地处理，计算 13 项月度活动指标，并生成 `baseline-v1` 与候选 `calibrated-v1` 健康度结果。
- 对已有本地数据使用 FastAPI 查询接口和 Vue + ECharts 看板，查看运行、月度指标、健康度和实验报告。默认查询 API 是只读的。
- 使用统一 CLI、本地持久任务队列和单端口应用入口管理分析。应用内预检是本地操作；只有用户显式确认创建任务，且配置了 GitHub Token，才会发起联网采集。
- 使用 Windows 桌面 EXE 查看本地工作台。归档版本默认 native 窗口的预检、合成离线任务、结果/看板跳转和关闭收尾已通过真实验收。
- 在各自限定范围内使用可选 MySQL 查询副本、Hive 校验/只读查询和 Spark/HDFS parity 链路；这些链路不替代 `data/curated/` 中的 Python 权威结果。

读取已有看板数据不需要 GitHub Token。源码 CLI/应用使用方式需按项目文档安装依赖，并在 src-layout 环境中设置 `PYTHONPATH=src`；此开发环境没有安装该包，裸 `python -m project_health` 不应被理解为无前提可运行。

## 功能与验收状态

| 范围 | 当前状态 | 已有证据与边界 |
| --- | --- | --- |
| 采集、标准化、指标与健康度 | 已实现，有离线/实验验收记录 | 覆盖五类 REST 资源、13 项月度指标和两种健康度结果。健康度实验仍为 `provisional`；数据字典明确列出的 Star/Fork、Issue 关闭率/积压、首次响应时间和贡献者流失等指标当前不支持。 |
| Python API 与普通 Web 看板 | 已有真实浏览器验收 | 展示本地聚合结果；读取不会隐式采集或重算。窄屏布局、空态、切换及失败恢复的早期验收记录仍适用于对应代码快照。 |
| 第二阶段计划 46–51 | 已完成验收 | 覆盖范围契约、共享编排、统一 CLI、持久任务与串行运行器、默认关闭的本地控制 API，以及新增分析向导。具体范围见[第二阶段实施方案](stage2_local_studio.md)。 |
| 计划 52：任务中心、数据资料库、设置与诊断 | 实现和自动契约已完成；真实状态页面验收未完成 | `queued`、`running`、`interrupted`、`cancelled` 四种任务状态没有真实页面呈现证据。补验会话两次完整检查均未发现可用 IAB；标准页面创建入口返回 `Browser is not available: iab`。服务启动前即停止补验，没有新任务、采集、截图、报告或存活验收资源。 |
| 计划 53：单端口应用启动器 | 已完成真实 Ctrl+C 收尾验收（C3） | 源码应用真实收到 Ctrl+C，Uvicorn/FastAPI 完成关闭，CLI 退出码为 `130`，固定提示写入 stderr，端口释放且隔离数据根未生成数据。CLI 修复单独提交为 `a13f670`。 |
| 计划 54：Windows 桌面版 | 默认 native 主路径通过；计划整体仍进行中 | 真实 EXE 已完成本地预检、显式创建合成离线任务、查看六个月指标/健康度和窗口 X 关闭收尾。`--browser` 回退页面及原生提示确认退出、WebView2 Runtime 缺失/初始化失败的实机路径尚未验收。 |
| 计划 55：第二阶段集成验收与交付 | 进行中 | 自动回归、此前前端/fixture/native EXE 验收和 Plan53 C3 均有证据；整体结论仍待计划 52、54 的真实验收门槛。真实 GitHub 采集未获授权，没有执行。 |

## 前置模块和可选链路

此前软件阶段的验收记录覆盖了多个独立组件。这里按现存证据概括，不据此推断早期所有计划均逐项通过，也不将历史交付快照等同于当前第二阶段已收口。

| 模块 | 已有验收结论 | 范围限制 |
| --- | --- | --- |
| MySQL（计划 44） | 本地 MySQL 8.4.11 reader 授权及 API 对照通过；五项越权探针被拒绝，10 个固定 API 请求与文件后端一致。 | 可选查询副本；文件结果仍是权威源。共享 `.env` 的进程秘密隔离有单独限制说明。 |
| Hive（计划 33、36 等） | 单机 Hive v1/v2 样例一致性验证通过；Hive v2 固定只读查询、FastAPI 代理和 Vue 月度活动面板有真实查询/页面验收记录。 | 限定本地单机拓扑和成功校验数据；不执行任意 SQL、不计算健康度，也不代表生产部署。 |
| Spark/HDFS（计划 27–30 等） | 固定样例 parity 和单运行物化链路有本地验收记录。 | 单机样例，不是多机集群、性能基准或生产部署。 |
| 使用说明（计划 45） | 分类说明页及桌面/窄屏操作有真实浏览器验收记录。 | 说明页只呈现操作文档，不负责启动采集、数据库授权或服务编排。 |

GH Archive 经现有数据源决策认定不是当前 13 项指标的必要输入；自动定时采集、公网部署、多机 HA 和生产级容错也不在当前本地教学/演示交付范围内。实验与模型的口径、可解释范围和其他数据限制见[数据字典](experiments/data_dictionary.md)。

## 最近验证证据

| 检查 | 已记录结果 | 解释 |
| --- | --- | --- |
| 最新 Python 全量测试 | `466 passed, 1 skipped, 2 warnings`，51.03 秒 | 来自本轮已完成的执行记录；本报告没有重跑。跳过项是当前权限不支持的目录符号链接场景。 |
| Python 编译 | `python -m compileall -q src scripts tests` 退出码 `0` | 只证明所列 Python 源码可编译，不替代页面/桌面验收。 |
| CLI 帮助 | 设置临时 `PYTHONPATH=src` 后 12/12 条 `--help` 命令通过 | 未设置 `PYTHONPATH` 的裸命令在本开发环境因未安装 src-layout 包而无法导入。 |
| 前端自动与浏览器验收 | 既有记录为 21 项前端测试通过、生产构建通过；普通看板、向导及窄屏有真实浏览器记录 | 这些是之前完成的验收证据，本轮不重复运行。Plan52 四态缺证据不因自动测试通过而消失。 |
| Plan53 Ctrl+C | 专项 48 项定向测试通过；C3 实际 Windows Ctrl+C 退出码 `130`，无 traceback，端口释放 | 详细过程见[Plan53 Ctrl+C 验收记录](experiments/plan53_ctrlc_2026-09-30.md)。 |
| 最终桌面 EXE | 版本 `0.1.0`，18,118,557 bytes；本报告生成时只读核对 SHA-256 与阶段验收记录一致 | SHA-256：`803f2b38ceb853652b2f21b86dd8f879ee0243dba3063d9a60db2667846ad0cd`。没有启动 EXE。CLI 源码修复不包含在该归档版本中。 |

详细执行范围、页面和产物证据以[第二阶段验收记录](experiments/stage2_acceptance_2026-09-30.md)、[第二阶段完成审计](experiments/stage2_completion_audit_2026-09-30.md)和[此前软件交付验收](experiments/delivery_acceptance_2026-09-27.md)为准。历史验收的测试数字只适用于各自记录的代码快照。

## 下一步收尾条件

1. 在浏览器工具可用的验收环境中，通过真实页面呈现并操作任务中心 `queued`、`running`、`interrupted`、`cancelled` 状态，保留状态、操作与隔离 fixture 请求计数证据。
2. 验收桌面 `--browser` 页面和原生提示框确认退出；再实测 WebView2 Runtime 缺失或初始化失败的用户可见处理与清理结果。
3. 两项门槛完成后更新计划 55 的集成验收结论与 README 当前状态。若要执行真实 GitHub 采集，先取得明确授权，并记录清楚的仓库和时间范围。

## 文档与代码入口

- [README：项目总览、运行方式和边界](../README.md)
- [系统架构说明](architecture/system_overview.md)
- [第二阶段实施方案与计划 46–55](stage2_local_studio.md)
- [第二阶段验收记录](experiments/stage2_acceptance_2026-09-30.md)
- [计划 52 任务状态补验记录](experiments/plan52_task_states_2026-09-30.md)
- [计划 53 Ctrl+C 验收记录](experiments/plan53_ctrlc_2026-09-30.md)
- [Windows 桌面版说明](windows_desktop.md)
- [此前软件交付验收记录](experiments/delivery_acceptance_2026-09-27.md)
- [Hive 验证记录](experiments/hive_validation.md)
- [Spark/HDFS 验证记录](experiments/spark_hdfs_validation.md)

近期关键提交：`a13f670`（CLI Ctrl+C 收尾修复）、`0669128`（Windows 桌面壳）、`db6ae53`（单端口本地应用启动器）、`2f4cb29`（任务与数据工作台）。当前代码/文档快照 HEAD 为 `c4471ef`。

## 2026-10-01 补充入口

### 2026-10-01 中间验收快照（保留历史）

本报告保留为 2026-09-30 仓库快照，不回写当日结论。随后 Plan52 四态真实页面验收已完成；Plan54 当前 DB5 候选 dist/windows-stage2-20261001/ProjectHealthStudio.exe（18,119,852 bytes，SHA-256 DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5）已通过 native 六个月 synthetic job/看板/关闭和 browser 页面/原生确认退出；旧 dist/windows/ProjectHealthStudio.exe（18,118,557 bytes，SHA-256 803F2B38CEB853652B2F21B86DD8F879EE0243DBA3063D9A60DB2667846AD0CD）仍是独立旧包。SDK CreateAsync 失败提示与服务安全停机已通过，唯一待补项是 SDK 故障提示下自然确认退出。此前旧版关闭后的隔离复验中 Sky inventory 为 0；04:27:22Z 人工协助轮未收到截图或用户确认回报。验收启动器的 watchdog 于 04:39:22Z 结束候选父进程后，操作员按精确路径和启动时间清理残留 QA 子进程；04:42:58Z 候选进程数为 0 且 8774 可独占绑定。该 QA 超时清理不构成自然退出证据，也不证明用户看到提示。新版正式启用前先关闭旧程序；两版共用 8766 和 ProjectHealth 数据根，不要同时运行。Plan55 最新源码回归为 474 passed、1 skipped、2 warnings。当前状态和逐项证据请查看[Plan54 桌面回退与故障报告](experiments/plan54_desktop_fallback_2026-10-01.md)、[阶段验收记录及本轮补充](experiments/stage2_acceptance_2026-09-30.md)、[Plan52 专项报告](experiments/plan52_task_states_2026-10-01.md)、[Plan55 回归报告](experiments/stage2_regression_2026-10-01.md)、[阶段实施方案](stage2_local_studio.md)、[完成审计补充](experiments/stage2_completion_audit_2026-09-30.md)和[第二阶段交付汇总](experiments/stage2_delivery_2026-10-01.md)。阶段交付尚未收口；请以这些 2026-10-01 证据为准，不把本报告原表格当作当前状态。

### 2026-10-01 最终验收状态

2026-10-01 最终验收补充（本段更新当前状态；保留上段截至当时的失败轮次记录）：Plans46–55 的实施与验收门槛现已完成。DB5 候选的 native、browser 与 SDK 故障提示路径均通过；SDK `CreateAsync` 返回 `FileNotFoundException` / HRESULT `0x80070002`，30 秒 readiness timeout 后显示完整提示，用户确认已点击“确定”。候选自然以 ExitCode 1 退出，watchdog/tree kill 未介入；C 于 08:18:46Z 确认已知 candidate PID 38316 和 launcher PID 40540 均已退出、同候选路径进程数为 0，8774 独占绑定成功并释放，输出捕获完成。用户点击的具体时间、onefile 子 PID 与父子关系未记录；该故障注入不证明系统物理上缺少 WebView2 Runtime。提示截图及最终过程见[阶段验收更新](experiments/stage2_acceptance_2026-09-30.md#plan54-sdk-confirmed-exit)，用户点击确认记录于提交 `11332b2`（提示和自然退出日志先由 `c186cc0` 记录）。Plan55 的 Python 474 passed、1 skipped、2 warnings、compileall、12 条 CLI help、前端 21 项测试/构建、9 个 PowerShell AST 检查及前轮扫描结果见[最终回归报告](experiments/stage2_regression_2026-10-01.md)。真实 GitHub 采集未获授权，按既定边界未执行；不会把合成 fixture 当作实时采集验收。本轮最终提交记录列出更新后文档集的链接核对结果和 Git 收尾证据。
