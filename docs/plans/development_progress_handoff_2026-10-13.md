# 四轮项目推进进度与续接交接（2026-10-13）

## 1. 先读这一页：当前结论

**四轮计划尚未全部交付。第1轮已完成离线交付；第2轮功能与浏览器验证已完成，原生验收取得部分证据但尚未正式收口；第3轮复用、归档及性能工作已实现并做定向验证，复用/归档的新包和实际交互仍待验收；第4轮事实摘要已接入看板和 HTML，贡献者扩展链路及研究辅助工具尚未完成整体验收和提交。**

用户已明确选择“联网暂待验收，继续离线功能”。真实 Gitee / GitLab 样本、私有凭据、自建实例、额外评论采集、独立人工参考以及 CI 托管的条件项，分别保留待验收；不能用合成流程或旧包补成通过。

本文件是当前进度快照与交接，不是重新分配范围的新计划。原 Gitee / GitLab 71–80 已有交付记录，后续工作复用其基础。当前执行范围沿用[四轮详细索引](D:/作业/毕设/项目/docs/plans/development_rounds_index_2026-10-12.md)及 37 个小任务；各轮源计划和[实施状态表](D:/作业/毕设/项目/docs/plans/development_execution_status_2026-10-12.md)仍保留。

不要用一个“完成率”把实现、自动验证、浏览器、新 EXE 和真实联网混为一谈。下一会话应先完成实时审计，保护本文件列出的未提交成果。

**2026-10-13 晚更新**：第 2 节提到的三个提交已完成复核，R4-06 候选模块与 R4-07/08 工具已入库，工作树当前干净（`4ba861e`）。仍开放的工作已收敛为四项，见[下一阶段执行计划](development_next_steps_2026-10-13.md)：**N3** 修复两个既有测试失败 → **N4** 平台采集器翻页早停 → **N1** R4-06 贡献扩展全链路接入 → **N2** 第 2 轮原生收口。该计划同时固化了 baseline-v2 保持离线验证模型、`data/curated` 下 15 个 v2 结果文件保留原地这两项决策。

## 2. 实时基线与新增变化

| 项目 | 2026-10-13 本次交接核验结果 |
| --- | --- |
| 软件 Git 根 | `D:\作业\毕设\项目`；外层 `D:\作业\毕设` 不是软件 Git 根 |
| 分支与源码 HEAD | `master / b18f35ff870513399da7022ae39936cd883b29ff`，为本交接文档提交前的源码基线 |
| 版本 | Python `__version__` 与前端 package version 均为 `0.7.0` |
| 工作树 | 单工作树；4 份管理文档已修改，8 个 R4 候选文件未跟踪；本次审计暂存区为空 |
| 子代理偏好 | 本项目已授权使用 `gpt-6-luna / max`，不需再次询问；当前运行代理清单仅有主代理 |
| 目标状态 | 目标工具记录为 `usageLimited`，未标记 complete；不要将本次写交接视为四轮目标完成 |
| 凭据与真实数据 | 本次交接未读取凭据值、未联网采集、未重算真实历史成果、未删除或移动旧包 |

本轮已交付的事实摘要提交 `d50aff0`、性能记录提交 `3070a97` 之后，共享工作树新增了下面三个提交。本次只核对实际 Git 记录及涉及文件，**尚未独立复验它们，也未将其提交说明中的测试数量记为本轮通过**：

| 提交 | Git 记录中的变化 | 对接续工作的影响 |
| --- | --- | --- |
| `521f111` | 新增 `baseline-v2` 相对健康度评分；修改 health、模型配置、说明及新增测试 | 核对新模型与历史解释、导入/导出及白名单的兼容 |
| `ef7275c` | 给 baseline-v2 增加绝对低活跃下限和封顶标记 | 复核当前配置和新测试，不据旧包推定结果 |
| `b18f35f` | GitHub pulls 按创建时间降序分页，并按窗口起点早停 | 复核新窗口方向与资源复用、取消及边界测试 |

必须保留这些已提交变化。**2026-10-13 晚，由产生这三个提交的会话完成复核，结论如下**（原“尚未独立复验”的提示已被本节取代）：

- **导入 / 归档 / 恢复不受影响。** `curated_import._prepare_run` 只遍历 `_REQUIRED_FILES + _OPTIONAL_FILES` 四个文件，新增的 `health-baseline-v2.json` 被直接忽略；`curated_restore` 的文件数量校验针对 ZIP 内条目而非目标目录；`curated_backup` 同样只打包白名单文件。15 个 v2 结果文件不会造成导入失败、恢复拒绝或归档污染。
- **API / 前端未接入第三个模型。** `api/curated.py` 的 `_HEALTH_FILES` 只映射 baseline-v1 与 calibrated-v1，前端另有 70 余处硬编码（含比较面板双模型设计、导出列、事实摘要规则）。因此 baseline-v2 目前**只能通过 CLI 查看**；接入产品会冲击 R4-01 已冻结的事实摘要契约，本轮未实施，也未向 API 暴露。
- **全量回归已实际执行并留存结论。** `1085 passed / 2 failed / 5 skipped`；两个失败在干净 HEAD worktree 上**同样失败**，确认为既有问题（`test_desktop_app` 的 WebView 白名单断言、`test_mysql_readonly_provisioning` 的容器数量断言），与 baseline-v2、PR 降序分页均无关。原始失败可用 `git worktree add --detach <path> HEAD` 在干净副本上独立复现。
- **低活跃封顶在提交后被实测修正**（`ef7275c`）：用 79 个月的低活跃仓库实证，原“自身中位数一半”的低活跃线会退化到 1.0、封顶一次都不触发；已改为相对线与绝对下限取较大者，并把 `low_activity_capped` 写入每月结果。主实验仓库分数未变。

现有 0.7.0 包和下列历史测试均对应此前冻结源码。

## 3. 四轮状态总览

| 轮次 / 小项 | 已实现或已有证据 | 尚需完成 |
| --- | --- | --- |
| R1-01～06 | Retry-After、视图偏好、诊断生成/预览/保存已实现；自动、浏览器及同源原生验证已有记录 | 沿用第1轮离线交付结论，联网另列 |
| R1-07 | 六类联网预检清单已记录 | 用户选择保留待验收，不启动真实采集 |
| R1-08 | **离线交付通过**；clean `d87e624 / 0.6.0` 候选03及交接已完成 | 联网结论仍 pending |
| R2-01～02 | 资料库结构筛选/排序、收藏/别名/备注已实现；浏览器通过；原生 A/B 操作和隔离配置已有证据 | 元数据重开、截图与文件证据整合，最终保护复核 |
| R2-03～05 | 比较契约、严格读取生命周期、两种比较模式及 UI 已实现；浏览器多场景通过；原生两种模式有截图 | 原生离线重开、宽窄布局和正式结论收口 |
| R2-06 | 冻结 CSV/HTML；浏览器下载/离线读取通过；原生比较及单运行保存、取消、锁失败保留已有证据 | 核对导出与原快照逐项一致、比较离线宽窄读回及剩余原生项 |
| R2-07 | clean `fecc719 / 0.7.0` 新包已构建 | 第2轮验收 Markdown、交接、保护 after 与资源退出记录 |
| R3-01～03（A） | 复用资格、采集复用、来源传递、显式重试、CLI/UI 已提交；定向测试通过 | 当前浏览器通道受阻；独立 clean 新包与原生实际复用/取消/重试尚未验收 |
| R3-04～05（B） | 10/100/1000 实际 HTTP 基准、单次枚举优化及独立 UI 计时已记录；截图已实际审阅 | 100/1000 稳定资料库布局截图不足；原生大资料库体验仍 pending |
| R3-06～08（C） | 有界 ZIP、严格恢复、API/CLI、原生桥及资料库入口已提交；227 项 Python 定向、195 项前端及构建通过 | 浏览器交互、独立 clean 新 EXE、ZIP 实际保存/取消/失败/恢复往返及 CSV/HTML 读回 |
| R3-09（D） | 默认隔离验证入口已提交；此前完整入口通过 | 集成新 R3/R4 与新增 baseline-v2/分页提交后重新执行完整回归 |
| R3-10 | CI 接入方案保留 | 当时 remote 为空；托管条件 pending，不自动 push/发布 |
| R3-11 | 分组证据已累积 | A/C 各自交付、第三轮汇总与保护交接 |
| R4-01～03 | 事实规则、纯计算、看板/HTML 与逐月依据跳转已提交；最新199项前端/生产构建通过 | 实际浏览器宽窄/键盘/快速切换、同源新包原生报告保存 |
| R4-04～05 | 集中度和月度留存纯计算已独立提交；81项作者模块测试已纳入此前回归 | 全链路由 R4-06 接续，不为旧 curated-only 成果伪造作者集合 |
| R4-06 | 可选贡献扩展的3个候选文件已写，此前定向通过，未提交 | processed→curated 落盘、严格 API/导入/归档、UI/导出与兼容集成 |
| R4-07～08 | 验证协议/工具5个候选文件已写；子代理复核并补12项定向回归通过，未提交 | **已交付**：主代理审阅协议与实现后限定提交 `678aa8f`；定向 29 项与全量 1085 项通过。真实研究门槛尚未冻结 |
| R4-09 | 合成流程与限制已定义 | 真实独立人工参考、样本/分层/接受门槛等条件不足；新增 baseline-v2 不是本项已通过的证明 |
| R4-10 | 不扩大默认采集 | 首次响应需额外评论数据授权，当前条件不足 |
| R4-11 | 产品与研究状态分开记录 | 扩展、历史解释、归档回归、clean 新包和第4轮正式交接 |

第1轮详情见[验收记录](D:/作业/毕设/项目/docs/experiments/development_round1_acceptance_2026-10-12.md)与[交接](D:/作业/毕设/项目/docs/plans/development_round1_handoff_2026-10-12.md)。第2～4轮分别沿用[第2轮计划](D:/作业/毕设/项目/docs/plans/development_round2_library_comparison_2026-10-12.md)、[第3轮计划](D:/作业/毕设/项目/docs/plans/development_round3_reliability_2026-10-12.md)、[第4轮计划](D:/作业/毕设/项目/docs/plans/development_round4_analysis_value_2026-10-12.md)。

## 4. 最近已经限定提交的功能

| 提交 | 内容 | 实际证据及边界 |
| --- | --- | --- |
| `13d2073` | 严格资源快照 provenance 贯穿 processed、source、13指标、双模型、解释、导入与导出 | Python141项定向通过；复用保留原快照时间，不能宣称刷新 |
| `c5ea1db` | 显式默认不复用的重试、受保护复用资格预览、CLI/UI及 GitHub 取消回调 | Python194项定向、frontend193/build通过；当前权限仍在执行时核验 |
| `8f82851` | ZIP workflow、受保护 API、CLI、原生文件桥与资料库入口 | Python227项定向、frontend195/build604模块通过；实际系统对话框及 C 组新包仍待验收 |
| `d50aff0` | 事实摘要卡片、同运行逐月跳转、同一冻结 HTML 结论 | frontend199/build608模块通过；浏览器/新EXE仍待验收 |
| `3070a97` | 记录 UI 性能矩阵、截图复核和生命周期限制 | 文档提交，不代表 R3 A/C 交互或原生交付完成 |

归档操作详见[curated_archive_workflow.md](D:/作业/毕设/项目/docs/curated_archive_workflow.md)：CLI 输出只创建新 ZIP；原生保存只对用户明确选中的目标使用原子替换。恢复先严格预览再确认，逐运行原子提交，取消后保留已经完成的运行，并报告其余失败/未处理状态。选择路径和 ZIP 字节不交给浏览器；会话票据有期限且单次使用。

事实摘要说明见[dashboard_fact_summary.md](D:/作业/毕设/项目/docs/dashboard_fact_summary.md)：最近连续三个完整 UTC 自然月的固定事实规则，保留0/null/缺行/未知来源，沿用历史模型内嵌参数；不推断原因、未来走势或平台校准。HTML 拒绝混入迟到的旧运行/窗口摘要。

## 5. 必须保留的未提交成果与责任

本次审计发现的8个候选文件均是此前已写的 R4 工作，不能当作无用文件删除，也不能用 reset/clean/stash 清走它们。

| 责任组 | 文件白名单 | 当前状态 |
| --- | --- | --- |
| R4-06 贡献扩展，主代理接管集成 | [contributor_extensions.py](D:/作业/毕设/项目/src/project_health/analytics/contributor_extensions.py)、[test_contributor_extensions.py](D:/作业/毕设/项目/tests/test_contributor_extensions.py)、[contributor_extensions_contract.md](D:/作业/毕设/项目/docs/contributor_extensions_contract.md) | 纯构建/严格校验候选；此前98项定向及编译通过。尚未实现全链路 |
| R4-07/08 验证辅助，原 processing worker 已复核，主代理审阅提交 | [platform_validation.py](D:/作业/毕设/项目/src/project_health/analytics/platform_validation.py)、[platform_validation_cli.py](D:/作业/毕设/项目/src/project_health/analytics/platform_validation_cli.py)、[test_platform_validation.py](D:/作业/毕设/项目/tests/test_platform_validation.py)、[test_platform_validation_cli.py](D:/作业/毕设/项目/tests/test_platform_validation_cli.py)、[platform_validation_protocol.md](D:/作业/毕设/项目/docs/platform_validation_protocol.md) | 最新12项定向通过，exit0；仍未提交，不能直接宣称研究验证完成 |

原4份管理文档 `task_plan.md`、`progress.md`、`findings.md`、实施状态表的待提交变化归主代理，包含 R3 A/C 记录。本次将它们与交接文档按文档主题同步，保留历史，不混入8个 R4 产品候选文件。

贡献扩展契约采用独立 `schema_version=1 / kind=contributor_structure`，绑定 curated v1/v2 身份和来源，仅输出集合汇总、分母、Top1/Top3及相邻月留存，不持久化账号ID/login/email。旧四类核心成果仍合法，不能改为五类必需文件；没有 processed 作者证据时不从 curated 计数反推个人身份。扩展接入需同步严格白名单及归档版本，未知版本明确拒绝/提示，旧合法归档保持可读。

验证工具只输出聚合报告，状态为 `insufficient` 或 `draft`，固定 `decision=not_assessed / calibration_status=unvalidated`。AI-only 参考不进入可用标签或模型评分；同 path/remote ID 的两个 GitLab 实例已通过各自 repository_id 目录读入的合成回归。聚类不确定性、独立参考质量、研究样本门槛与接受标准仍 pending，不能把12项软件测试当作真实模型可信结论。

## 6. 自动验证：哪些结果可以引用

统一证据根：`D:\作业\毕设\项目\build\acceptance\rounds-20261012-01a129b9\`。它被 Git 忽略，不会随源码提交自动转移；跨机器交接须另行携带需要的验收材料，不能只给 Git SHA。

| 验证 | 实际结果 | 证据入口 | 适用范围 |
| --- | --- | --- | --- |
| 此前默认完整入口 | Python986 passed / 5条件skip；frontend188；PS5.1/7、compile、CLI、build及桌面边界全exit0 | `build/acceptance/local-validation-root-full-20261012-01a129b9-02/validation.json` | 在新增 R3 A/C、R4 UI及 baseline-v2/分页变化前；不能称最新 HEAD 全量通过 |
| R3 A 来源/任务 | Python141、194项定向；frontend193/build全exit0 | `r3/integration-root01/`、`r3/jobs-root04/` | 对应13d2073/c5ea1db相关源码 |
| R3 C 最终定向 | Python227 passed，2既有warning，exit0 | [archive-root03 日志](D:/作业/毕设/项目/build/acceptance/rounds-20261012-01a129b9/r3/archive-root03/python.log) | 修复 Windows 路径/句柄 ctime 差异与读取后目录复核 |
| R3 C 前端与构建 | 195项通过；604模块，exit0 | [archive-root02 执行记录](D:/作业/毕设/项目/build/acceptance/rounds-20261012-01a129b9/r3/archive-root02/execution.json) | 后续Python修正未改变前端；未证明原生对话框 |
| R4 事实UI/HTML | 199项通过；608模块生产构建，两个阶段exit0 | [insights-root02 执行记录](D:/作业/毕设/项目/build/acceptance/rounds-20261012-01a129b9/r4/insights-root02/execution.json) | 对应d50aff0；首轮Vite EPERM失败保留在root01 |
| R4 验证辅助 | 12 passed，exit0 | [run05 日志](D:/作业/毕设/项目/build/acceptance/rounds-20261012-01a129b9/r4/validation-review-worker01/run05/pytest.log) | 两个候选测试文件的复核；尚未由主代理整体验收提交 |

失败轮次保留：归档首轮7 failed/219 passed及GBK输出错误、事实UI首轮构建文件读取限制、验证辅助的夹具/过宽隐私断言失败，以及原浏览器启动/关闭问题都未删除。不弱化测试或回填退出码。

## 7. 第2轮包、原生证据与剩余断点

正式验收对象仍为此前 clean 0.7.0 包，不是最新源码：

| 字段 | 值 |
| --- | --- |
| EXE | [ProjectHealthStudio.exe](D:/作业/毕设/项目/dist/windows-round2-20261012-01a129b9-01/ProjectHealthStudio.exe) |
| 源码 | `fecc719f03ed640c322affdbd0ac7d9a483b9fba` |
| build ID | `plan61-20261012T100730Z-28adfc0d` |
| SHA-256 | `534a41a7b879922bc726ddb32768aa09b738bd19c0ff41a3fda06cb15c7d8c1b`；本次交接重新计算一致 |
| sidecar | [ProjectHealthStudio.build-info.json](D:/作业/毕设/项目/dist/windows-round2-20261012-01a129b9-01/ProjectHealthStudio.build-info.json) |

原生材料位于 `r2/native02/`。此前 worker 实际操作两个比较模式，保存同仓双运行比较CSV75976B/HTML20745B；A/B同一隔离profile操作分别保存收藏和纯文本别名/备注。最新A重开目录为 `runs/run-20261012T150500Z-0a0b02/`，已出现单运行CSV18789B/HTML31539B、取消及锁失败证据；本次主代理实际审阅03～06四张截图，确认看板取消、成功、失败提示可见。

[锁目标核验](D:/作业/毕设/项目/build/acceptance/rounds-20261012-01a129b9/r2/native02/logs/locked-target-verification.json)记录旧目标前后SHA一致、无剩余临时文件，锁辅助进程exit0。A配置当前仍保留 `A <b>literal</b>` 与 `A <b>note literal</b>`，没有被B别名覆盖；不过A重开03截图只展示资料库上部，不能单凭该图证明下方元数据文字已经完整视觉复核。

仍需收口：A/B元数据视觉与配置证据关联、比较报告离线宽窄实际读取、剩余原生宽窄交互、导出数据与冻结快照核对、原生进程退出记录、保护after及第2轮正式验收/交接文档。`r2/protection01/` 当前只有保护before清单和脚本，after尚未执行；不得声称1257保护文件最终无差异。

本次于北京时间2026-10-13 20:07只读核验该批准包的进程及19290/19292/19293/19294：未见对应进程或监听，未执行任何终止操作。快照见[process-snapshot.json](D:/作业/毕设/项目/build/acceptance/rounds-20261012-01a129b9/handoff-audit-20261013-01/process-snapshot.json)。旧observer最后仍记为monitoring，业务退出码不可取回，保留unknown，不由“现在进程不存在”推断为0。

旧第1轮包 `dist/windows-round1-20261012-01a129b9-03/` 及其他旧包保留。R3 A/C 与第4轮新包尚未完成；不得重贴此0.7包的构建身份来代替后续交付。

## 8. 浏览器受阻与性能测量的实际边界

**2026-10-13 晚更新：浏览器通道已确认可用。** 实测 Playwright 1.62.1 配合系统 Edge 155.0.4283.45 可正常启动、渲染并读取页面文本，**无需任何额外权限**：

```javascript
const { chromium } = await import(pathToFileURL(
  "C:/Users/StarryConnection/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/index.mjs"
));
const browser = await chromium.launch({ channel: "msedge", headless: true });
```

Playwright 位于 Codex 运行时的依赖目录，**不是项目依赖**（`frontend/package.json` 只有 vue、vite、echarts），不能也不必靠 `npm ci` 获得；历史离线验收脚本（如 `build/acceptance/gitee-20261011-01a129b9/01/offline/offline-edge-acceptance.mjs`）一直使用这个入口。**受阻的是会话内置 Browser 插件（`nodeRepl.fetch request failed`、iab 不可用），不是浏览器自动化本身**；后续浏览器验收直接走 Playwright + 系统 Edge，不要再等插件通道。仍不得用 HTTP 200、AX 文本或静态 HTML 代替真实视觉。

R3 A冻结源为 `c5ea1db9a47731218a6696903e2aef97a64cd7c8`，材料在 `r3/browser-root01/`。最新[浏览器通道记录](D:/作业/毕设/项目/build/acceptance/rounds-20261012-01a129b9/r3/browser-root01/logs/browser-access-status-03.json)明确：

- Edge插件创建标签、枚举和正式new-tab入口均返回 `nodeRepl.fetch request failed`；iab不可用。
- 独立Edge探测未建立CDP，退出码unknown；失败材料保留。
- attempt05服务经stop marker自然退出0，PID5840消失、19292独占bind成功；没有在浏览器不可用时继续反复启动服务。
- 默认采集、显式复用、取消/重试、快速切换、迟到预览及宽窄布局的实际浏览器流程仍未完成；HTTP200不能替代这些验收。

独立性能UI矩阵则已有此前成功的真实浏览器观察，对应冻结 `fecc719 / 0.7.0`，详见[性能验收记录](D:/作业/毕设/项目/docs/experiments/development_round3_performance_acceptance_2026-10-12.md)。1000项页面就绪p50为12.36秒，四仓比较p50为3.77秒；不能宣称大资料库即时加载。每规模仅3个UI样本，OS缓存未清理，p95只表示其最大值。12张1440/390截图已实际审阅，但100/1000资料库宽图仍为loading，且均只覆盖视口，稳定资料库整页布局未证明。10项服务退出1/1 forced fallback、100及1000项0/0；浏览器业务退出码unknown。该矩阵不代替R3 A/C及原生验收。

## 9. 接续顺序与完成门槛

1. **实时审计和责任核对。** 读取[AGENTS.md](D:/作业/毕设/项目/AGENTS.md)、根三份记录、本文件和四轮状态表；确认Git HEAD/status、工作树、并行任务和当前进程。8个候选文件保留原地。仅按明确文件白名单提交。
2. **~~先核对新源码漂移。~~ 已完成（2026-10-13）。** 三个提交已独立复核：导入/归档/恢复兼容；全量 1085 passed / 2 failed（既有，已在干净 HEAD worktree 复现）；baseline-v2 未接入 API/前端，结论见第 2 节。后续不要擅自回滚、全量重算或改写旧模型结果。
3. **收口第2轮。** 从native02现有材料补剩余视觉、离线报告、字段核对及保护after；完成验收/交接文档。源码增加后不要重复使用新源码推定旧包行为。
4. **续接R4-06扩展链路。** 主代理独占共享analytics/API/curated_import/归档/App；从已有三文件接入processed→curated、严格读、受保护API、导入与版本化可选归档、UI/HTML/CSV。补旧无扩展、新合法、坏版本/身份/source/字段及往返测试，核心13项和旧两模型结果保持原义。
5. **~~审阅并交付R4-07/08工具。~~ 已完成（`678aa8f`）。** 协议与实现经主代理审阅（报告状态仅 `insufficient`/`draft`、`decision=not_assessed`、`calibration_status=unvalidated`、不含样本 ID/token/仓库名/路径），定向 29 项与全量 1085 项通过后限定提交。真实研究接受标准和标签不足继续明示 pending，不能把 draft 升级为 passed。
6. **恢复可用浏览器后补R3 A/C与R4交互。** 先检测实际通道，再启动本轮自有服务；冻结对应源码和前端。检查取消/重试/双击/迟到响应/工作区切换、事实依据跳转、部分归档结果及宽窄布局，逐张审阅截图。
7. **执行集成全量回归和同源clean构建。** 在新隔离目录完成Python、前端、编译、CLI及打包边界；源码状态和失败清楚后，从clean HEAD为R3 A/C及第4轮分别构建新目录，实际系统保存/取消/失败保留/ZIP恢复/离线重开。不绕过clean检查；需要隔离时先查看可用worktree，不清理现有候选来凑clean。
8. **最终交付审计。** 按各轮共同70门槛补证据、版本、保护after、服务释放、实际退出码或unknown、验收与交接，限定提交根管理记录。仅在全部可完成的离线要求满足后给离线交付结论，条件项单独列出。

## 10. 测试环境与容易重复踩到的断点

Python使用 `C:\Users\StarryConnection\AppData\Local\Programs\Python\Python312\python.exe`（3.12.10），npm使用 `C:\Program Files\nodejs\npm.cmd`。前端框架为Vue；主App、API、CLI、desktop_app.py、版本和根文档由主代理协调单写。

- 从新ignored空cwd运行，显式指定repo `pytest.ini`、tests及`PYTHONPATH=src+repo`；禁dotenv、清理凭据与路由环境，后端固定files，不触碰真实配置/数据。临时根用短随机名，避免Windows深层导入路径超限。**实测可直接复用的形式是 `python -m pytest -q --basetemp=D:\bt1 -p no:cacheprovider`**：`%TEMP%` 被重定向到 DSH 私有目录、其下新建目录不继承写权限；而 `build/acceptance/<长计划名>/basetemp` 这类长路径会让深层 curated staging 撞上 MAX_PATH，表现为 `test_platform_application`、`test_resource_provenance_pipeline` 的导入用例失败——那是路径长度，不是代码缺陷。
- **两个系统目录权限已损坏且删不掉**（`takeown` 与 `icacls` 均被系统拒绝，非沙箱策略）：`C:\Users\StarryConnection\AppData\Local\Temp\pytest-of-StarryConnection` 与项目内 `.pytest_cache`。它们是 pytest 的默认 basetemp 与缓存路径，不绕开会让默认 `pytest` 直接产生 **743 个 setup error**。需在管理员会话中处理。
- GitHub 采集的 pulls 端点没有 `since` 过滤，已改为按创建时间降序并在越过窗口起点时早停（`b18f35f`），issues 保持升序（其 `since` 已生效）、releases 维持降序早停。**平台采集器 `platform_collector._filter_window` 目前完全没有早停**（只过滤、无 `return`），会翻完所有页，属同类效率问题，尚未处理。
- 普通Windows沙箱可能限制loopback、socketpair、Vite realpath或宿主进程可见性；保留原错误，必要时对已授权的隔离动作申请工具执行权限，不改系统设置、不买额度、不静默换模型。
- PS5.1读取含中文路径的自有脚本应核对UTF-8 BOM；native02首次B启动“EXE missing”经此修正，旧失败日志保留。
- 归档同一文件lstat/fstat的ctime可能不同；跨机制核验使用文件ID/长度/mtime/链接数，ctime只在各自机制前后比较，另复核SHA及读取后目录安全。不要恢复误拒正常ZIP的比较方式。
- 恢复提交持有activation锁，取消需只触发workflow事件并绕过该锁；不改成整批回滚或将partial强报成功。
- 原生仅通过批准的Sky操作；浏览器优先可用Browser插件，fallback按实际工具/技能记录原因。不得以AX文本、编译、HTTP200或静态HTML检查替代真实视觉。
- 保护`.env`、PAT、真实raw/processed/curated、人工标注/实验和旧包。缺失、unknown、null、真实0、无样本和资源不适用保持区别；模型解释读历史内嵌参数。

## 11. 可复制给下一工作会话的启动说明

> 在 `D:\作业\毕设\项目` 续接四轮37小项推进。先读 `AGENTS.md`、`docs/plans/development_progress_handoff_2026-10-13.md`、实施状态表和根三份管理记录，实时确认Git/并行任务/进程。交接前源码基线master/b18f35f、版本0.7.0；四轮未全部完成。保留8个R4未跟踪候选及已有管理记录，禁止reset/clean/未经授权stash。子代理已授权gpt-6-luna/max，按非重叠责任分工；主代理管理共享文件、审阅与白名单提交。真实联网按用户选择待验收。先核对新增baseline-v2/分页提交及测试失败，再收口第2轮native02和保护after，接R4可选扩展/验证工具，补R3 A/C与R4实际交互、最新全量回归和各组clean新包。现有199项前端、227项Python定向及0.7包不代表最新HEAD全量或全部交付通过。失败证据、旧包和历史成果完整保留，产品验收与研究/联网条件分别给结论。

本文件写入后仅验证文档内容、链接和限定差异；没有因编写交接重新执行功能测试，也没有将未完成目标标记为complete。
