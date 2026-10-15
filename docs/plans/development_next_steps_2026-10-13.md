# 下一阶段执行计划（2026-10-13）

> 历史接续计划：当前状态已由[2026-10-15进度交接](development_progress_handoff_2026-10-15.md)和[37项实施状态](development_execution_status_2026-10-12.md)更新。下文保留10月13日的判断/证据；其中全量失败、N1仅v2和原生pending不能直接当作当前事实。实际新复验请用 `scripts/verify_local.ps1` 的隔离入口，不照搬历史固定临时目录。

本计划接续[四轮详细索引](development_rounds_index_2026-10-12.md)与[进度交接](development_progress_handoff_2026-10-13.md)，不重新分配四轮 37 小项的编号，也不改变各轮原有的完成门槛。它只把当前仍然开放的工作收敛成四项可独立执行的接续任务。

## 1. 编制基线与本轮已完成

- 基线：`master / 4ba861e`，版本 `0.7.0`，工作树干净（未提交项 0）
- 编制时已完成并提交：

| 提交 | 内容 |
| --- | --- |
| `521f111` | baseline-v2 相对健康度评分 |
| `ef7275c` | baseline-v2 绝对低活跃下限与封顶标记 |
| `b18f35f` | GitHub pulls 降序翻页与窗口早停 |
| `678aa8f` | R4-07/08 离线平台验证工具 |
| `3b8fdaf` | 交接文档补充复核结论与环境约束 |
| `4ba861e` | R4-06 贡献扩展候选模块 |
| `35ce1f9` | 修复 MySQL 多容器检测 fail-open 与过时桥接断言（N3） |

全量回归 `1085 passed / 2 failed / 5 skipped`；两个失败为既有问题（见 N3）。

## 2. 本轮已决的两项决策

### 2.1 baseline-v2 保持为离线方法验证模型

- **决策**：不接入 API、前端比较面板、导出列、事实摘要与归档白名单。
- **依据**：用户已选定“以方法验证为主、先做扎实评分口径、控制改动范围”；前端有 70 余处模型硬编码（比较面板本身是双模型设计），R4-01 事实规则已冻结且只覆盖 baseline-v1 与 calibrated-v1。
- **落点**：已在 `src/project_health/analytics/README.md` 写明定位；结果文件由 `health_cli --model baseline-v2` 生成。
- **若将来要接入**：作为一次独立功能轮次，需同步 `api/curated.py` 的 `_HEALTH_FILES`、比较面板与导出列、事实摘要规则、归档与导入白名单，并重做浏览器与原生验收。不得只改其中一处。

### 2.2 `data/curated` 下的 15 个 `health-baseline-v2.json` 保留原地

- **决策**：保留在各 run 目录，不迁移、不删除。
- **依据**：语义上与 `health.json`、`health-calibrated.json` 并列；导入器只遍历四个白名单文件、归档器同样只打包白名单，实测均安全忽略新增文件；将来若接入产品，文件已在正确位置。
- **边界**：它们是**本轮新增产物，不是历史成果**。保护清单只核对清单内已登记的文件，不会因新增文件失配；`curated_restore` 的文件数量校验针对 ZIP 内条目而非目标目录，同样不受影响。
- **复核命令**：
  ```powershell
  (Get-ChildItem -Recurse data/curated -Filter health-baseline-v2.json).Count   # 应为 15
  ```

## 3. 待办四项

### N1：R4-06 贡献扩展接入全链路（规模：大，**已完成**）

- **前置**：候选模块 `contributor_extensions.py`、契约与测试已入库（`4ba861e`）。
- **已完成**：
  - ✅ **落盘（`7e43837`）**：`analytics/cli.py` 新增 `--contributor-structure` 开关，指标计算完成后按 curated 的 `summary.json`/`metrics.jsonl` 与 processed 的 `commits.jsonl` 构建扩展并原子写入 `contributor-structure.json`。缺 source 或提交数与 source 记录不一致时明确拒绝，不伪造扩展。3 项测试。
  - ✅ **受保护读取（`0c544c7`）**：`get_platform_detail` 新增 `kind=contributor-structure`，复用导入器的严格读取（16MiB 上限、重复键拒绝）与配套校验器；无扩展返回 **404 而不是空结构**，避免把“没有扩展”误读成“该运行确实没有可辨识作者”。
  - ✅ **导入与归档（`57e45ac`）**：扩展进入 curated 可选文件白名单，导入时按扩展自带的严格白名单**单独校验**（不靠忽略额外字段）；归档随之打包；恢复的文件数判定由固定集合 `{3,4}` 改为 `3..5` 区间，旧三文件与四文件归档继续可读。扩展始终是非必需文件。
  - ✅ **导出列（`adb90aa` / `f01d031`）**：CSV 10 个 `contributor_structure_*` 列与 HTML“贡献结构（可选扩展）”小节均由同一套 `contributorStructureExportRows` 结果驱动；缺失时 CSV 为空单元格、HTML 不输出小节。
  - ✅ **浏览器验收（本轮完成）**：Playwright 1.62.1 + 系统 Edge 155，隔离 workspace 合成 v2 双运行，1440/390 双宽度、有/无扩展、快速切换、CSV/HTML 导出实测；截图逐张审阅。**发现并修复三处真实缺陷**：
    - `App.vue` 看板装载 8 个请求解构成 9 个变量（`b02040b` 引入），整组错位使贡献结构读到评分解释 → 面板报“读取失败”、导出丢扩展。已对齐顺序并新增 3 项回归。
    - `control.py` 受保护明细路由元组漏登记 `contributor-structure`（`0c544c7` 的读取实现从未接线），前端请求恒 404 → 有扩展也只显示中性文案。已补路由与 2 项路由测试。
    - `ContributorStructurePanel.vue` 表格未套横向滚动容器，命中全局 `table{min-width:930px}` → 390px 下整页横溢到 957px。已按既有面板约定改为 `.contributor-table-wrap`。
  - ✅ **验收前置修正**：上一轮交付的合成 workspace **无法被产品校验器读取**（摘要缺 `generated_at`/`granularity`/`totals`/`snapshot`，指标行缺 13 项字段），已重写生成脚本并加产品校验器自检。
- **验收记录**：[贡献结构扩展浏览器验收](../experiments/contributor_structure_browser_acceptance_2026-10-13.md)（实际命令、退出码、截图清单、限制）。
- **前端验证基线**：前端 213 passed、生产构建 exit 0；Python 全量 1093 passed / 5 skipped / 0 failed。
- **已完成的前端提交链**：数据层 `af5a6f1` → 投影层 `3153f60` → 面板 `34a4b8a` → 看板集成 `b02040b` → 导出投影与校验 `d47e4b1` → CSV 列接线 `adb90aa` → 快照携带 `bac4e4c` → HTML 小节 `f01d031`。
- **导出侧的默认拒绝规则**（勿放宽）：无平台身份、身份与快照不符、月份超出导出范围，三种情形一律返回 null 并整组留空。这条规则挡住了「先看 v2 运行再切到 v1 运行导致扩展串入 v1 导出」的真实路径，已有测试覆盖。
- **重要发现（影响验证方式）**：现有 **15 个 curated 成果全部是 `schema_version=1`、没有 `source` 证据**，按契约无法生成贡献扩展。因此扩展只存在于**新采集的 v2 运行**上，真实数据验证依赖联网采集（用户已选择暂缓）；当前全部验证基于合成 v2 夹具。**不得据此把 R4-06 写成真实数据已验收。**
- **完成条件核对**：旧无扩展、新合法、坏版本/身份/source/字段、往返（导出→导入→再读）四类验证通过；前端 `npm test` 与生产构建通过；核心 13 项指标与两个历史模型结果语义未变（全量回归 0 failed）。
- **注意**：不得从 curated 计数反推个人身份；无 processed 作者证据时保持 `unknown`。

### N2：收口第 2 轮原生验收（规模：中，需要可用 GUI 通道）

- **前置**：`r2/native02/` 已有比较两种模式、A/B 元数据、取消与锁失败证据；批准包为 0.7.0 `fecc719`。
- **✅ 原生宽窄交互已执行（2026-10-13）**：`r2/native03/run_native_widths.ps1` 在隔离 `fixtures/workspace-a` 与独立端口 19291 上真实启动 `dist/windows-round2-20261012-01a129b9-01/ProjectHealthStudio.exe`：
  - **宽屏**（最大化 1707×960）与**窄屏**（请求 390×844）各截一张，**均正常渲染、非白屏**——R2 此前记录的「激活与最大化后仍返回白色截图」**未复现**，该现象应重新归类为当时抓取工具的问题，而非应用渲染缺陷；
  - 窗口正确加载 fixture 数据（运行选择显示 `example/project · 2025-01 至 2025-02 · 2 个月`），深色主题、导航标签与「本地只读数据」标识均正常；
  - **新发现**：请求 390 宽时窗口实际约 **790px**，**原生窗口存在最小宽度**，390 在原生通道不可达成——后续原生窄屏验收应以实际最小宽度为准，390 宽度仍交由浏览器通道验证；
  - 关闭：`CloseMainWindow` 成功，**残留进程 0、端口已释放**；`ExitCode` 未取到，记 **unknown**（不以进程消失推断为 0）。
  - 证据：`r2/native03/screenshots/D-wide-1707-full.png`、`D-narrow-390-full.png`、`r2/native03/logs/native03-observation.json`。
  - 过程记录：脚本首跑因**无 UTF-8 BOM**、中文路径被按 ANSI 解码成 `D:\浣滀笟\姣曡椤圭洰` 而失败，加 BOM 后通过——与 N3 轮 `provision_mysql_readonly.ps1` 是同一类问题。
- **✅ 第 2 轮验收记录已完成（2026-10-13）**：见[第 2 轮验收记录](../experiments/round2_acceptance_2026-10-13.md)，汇总基线（`fecc719` / 0.7.0 / 包 17.6 MB）、20 个材料分组、本轮四项离线核对结论（A/B 元数据隔离、导出与锁失败保留、比较报告离线读取、保护 after），以及两项如实登记的未完成（原生退出码 unknown、剩余原生宽窄交互未执行）。
- **✅ 比较报告离线读取核对已完成（2026-10-13，独立复核）**：对 `exports/comparison-same-run.html`（20745B）自行计数验证，与既有 `comparison-html-static-audit.json` 一致——`<script` **0** 次、`src=`/`href=` **0** 次、`<a ` **0** 次；`http/https` 仅 **2** 处，均为**展示用的实例地址文本** `https://gitlab.com`（出现在身份区块，非资源引用）；文档头带 `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'`，从策略上禁止加载任何外部资源；含 `viewport` 自适应（对应宽窄阅读）。身份以**中文标签 + 值**呈现（实例、远端编号 7101），`null`/`—` 占位 17 处。
  - **订正一处自查误判**：本轮一度用 `repository_id` 等 JSON 字段名检索得到 0 次，据此怀疑与审计的 `has_repository_identity: true` 冲突；实际该报告以中文标签呈现身份、字段名本就不出现，审计结论正确，未构成不一致。
- **✅ A/B 元数据与配置证据关联已完成（2026-10-13，文件层证据）**：`fixtures/profile-a/ProjectHealthStudio/` 下四个文件给出隔离性的直接证据——
  - 两个 workspace 各有独立 `workspaceId`（`9520b1b1…` 与 `c68feea0…`），并**按其命名独立文件**；
  - **同一仓库**（`gitee-241acd9c…`）在 A 的别名为 `A <b>literal</b>`、在 B 为 `B <i>literal</i>`；**同一 run** 在 A 的备注为 `A <b>note literal</b>`、在 B 为 `B workspace only`——同样输入在两个 workspace 下互不覆盖，这是隔离性最强的证据；
  - 别名与备注以**字面文本**落盘（`<b>`/`<i>` 未被当作标签解释），与「字面 HTML 输入」的验证一致；
  - 视图偏好与库元数据存放在**两个独立目录**，字段结构不同（前者含 `runIdentity`/`view`/`tab`，后者含 `repositories`/`runs`）。
  - **边界**：以上为**文件层**证据，由本轮直接读取；截图侧的视觉结论仍依据既有 `00`–`03` 号截图与验收记录，**本轮未独立复看截图**。
- **✅ 导出与锁目标核对已完成（2026-10-13，基于 `r2/native02` 现有材料，未重跑原生）**：`logs/locked-target-verification.json` 记录锁失败场景下 `locked-target.csv` 前后 SHA-256 **完全一致**（`5F05172F…BE72`，`unchanged: true`）、导出目录内**无残留临时文件**、锁子进程 `exitCode 0`。导出目录六件产物清单完整：比较 CSV 75976B / 比较 HTML 20745B / 看板 CSV 18789B / 看板 HTML 31539B / 静态审计 379B / 锁目标 39B（**39 字节为旧目标内容被保留**，即写入失败时未清空既有文件）。
- **⚠️ 原生进程退出记录：如实记为 unknown**：`runs/run-20261012T150500Z-0a0b02/logs/process-observation.json` 是 **monitoring 快照**（观测时间 16:06:13Z，晚于 15:05:04Z 的启动），两个进程均 `state: still_running`、`exit_code: null`，`forced_termination: false`。之后没有收尾记录，**退出码不可取回**——按项目约定记 unknown，**不得从“现在进程不存在”推断为 0**。该项无法通过补充读取关闭，需新一轮原生运行才能取得真实退出码。
- **✅ 保护 after 已完成（2026-10-13）**：`protect_inputs.py after` 实际执行，退出码 1（存在 1 处预期内变更）。基线 **1257** 个受保护文件，**1256 个哈希一致**；唯一变更为 `config/health_models.json`，由 `521f111` / `ef7275c` 新增 baseline-v2 模型所致，属**有意变更**并有提交记录。宿主偏好目录 0 增 0 删、存在性未变；跳过 0（全部可读，无 reparse）。证据：`build/acceptance/rounds-20261012-01a129b9/r2/protection01/protection-after.json`。
- **核对范围边界（勿夸大）**：该脚本只重算 **before 清单内**的文件，**不检测受保护目录里的新增文件**。本轮为 baseline-v2 生成的 15 个 `data/curated/**/health-baseline-v2.json` 属新增产物、不在核对范围，已在本计划第 2.2 节单独登记。因此本结论不能说成「1257 个文件全无差异」，只能说「清单内 1256 个未变、1 个有意变更」。
- **完成条件**：上述证据齐备且**不得**声称“1257 保护文件最终无差异”之类未经执行的结论；退出码不可取回时如实写 unknown。
- **阻塞处理**：GUI 通道不可用时保持 pending，不用 HTTP 200、AX 文本或静态 HTML 代替真实视觉。

### N3：修复两个既有测试失败（规模：小）

两项在干净 HEAD 上同样失败，与 baseline-v2 和分页改动无关：

| 测试 | 现场 |
| --- | --- |
| `tests/test_desktop_app.py::test_webview_is_locked_down_and_uses_only_the_loopback_origin` | 第 760 行集合断言失败：当前白名单含 `preferences`，测试期望含 `metadata` |
| `tests/test_mysql_readonly_provisioning.py::test_invalid_or_multiple_mysql_containers_fail_before_sql[multiple_containers]` | 第 415 行 `assert 0 == 1`：多容器检测未按预期触发 |

- **复现方式**：
  ```powershell
  git worktree add --detach D:\作业\毕设\verify-head HEAD
  # 在副本内运行上述两个用例，确认与工作树改动无关后再动手
  ```
- **要求**：先判断是**实现缺陷**还是**测试断言过时**。若是前者，修实现并保留失败证据；若是后者，说明行为变更依据后再更新断言。不得通过删除测试或弱化断言取得通过。
- **完成条件**：两项修复各自限定提交，全量回归只剩 0 failed。

### N4：平台采集器翻页早停（规模：中，**受联网条件制约**）

- **现状（本轮实测勘察）**：`gitee.py` 与 `gitlab.py` 的 `resource_requests` 只发送 `per_page` 与 `page`，**既没有时间过滤参数，也没有排序参数**，因此每次采集都会翻完全部历史；Gitee 更按 4 个 issue 状态（open/progressing/closed/rejected）与 3 个 PR 状态（open/closed/merged）分别翻一遍。`_filter_window` 收到的是已拉完的列表，本身无法早停；真正可早停的点是 `platform_collector` 第 813 行的流式分页循环。
- **为什么不能照搬 GitHub 的做法**：GitHub 侧能安全早停，是因为那里**显式指定了** `sort=created&direction=desc`；平台侧依赖各自默认排序，Gitee 的状态分组请求还可能改变有效顺序。在排序语义未确认时改动，参数写错会导致**静默漏采**，比效率问题严重。
- **建议实施路径（按优先级）**：
  1. 先查证官方文档，确认 GitLab 的 `created_after` / `created_before` 与 Gitee 的对应时间过滤参数是否可用。**能用 API 层过滤就不必依赖排序方向**，这是更稳的解法。
  2. 若只能用排序早停，必须为每个平台、每个状态各补一条早停方向用例，并保留“窗口内无数据时只请求一页”的断言。
  3. 实施后需要**真实样本**核对：请求次数下降且写入条数不变。该核对属于用户已选择暂缓的联网项。
- **完成条件**：定向与全量回归通过，且真实样本核对通过（或明确标注为待联网验收）。在此之前不得声称请求次数已经下降。
- **本轮结论**：只完成现状勘察与风险评估，**未改动采集代码**——避免在排序语义未确认时引入漏采风险。

## 4. 执行顺序与状态

1. ~~**N3**（小、无外部依赖，先把全量回归清干净，后续各项的通过标准才不会被既有失败干扰）~~ **已完成（`35ce1f9`）**：修掉 MySQL 多容器检测的 fail-open 缺陷与一处过时断言，全量由 `2 failed` 变为 **1087 passed / 5 skipped / 0 failed**。
2. **N4**（勘察已完成，代码改动受联网条件制约）：先查证平台的时间过滤参数，效果必须用真实样本核对请求次数与写入条数。
3. ~~**N1**~~ **已完成**：功能、导出与浏览器验收全部通过（合成 v2 夹具），三处集成缺陷已修复；真实数据验收依赖新采集 v2 运行，仍待联网项。见[验收记录](../experiments/contributor_structure_browser_acceptance_2026-10-13.md)。
4. **N2**（受 GUI 通道制约，通道可用时随时插入；不可用则保持 pending）。

## 5. 可复制给工作会话的启动说明

> 在 `D:\作业\毕设\项目` 接续四轮推进，执行 `docs/plans/development_next_steps_2026-10-13.md` 中的 N2/N4（N1、N3 已完成）。基线 `master / eebcb26`、版本 0.7.0、工作树干净。先读 `AGENTS.md`、本计划、[进度交接](development_progress_handoff_2026-10-13.md) 与根三份管理记录，实时确认 Git/进程/并行任务。禁止 `reset`/`clean`/未经授权 `stash`。子代理已授权 `gpt-6-luna / max`，按非重叠责任分工；主代理负责共享文件、审阅与白名单提交。
>
> 测试统一使用短 basetemp：`python -m pytest -q --basetemp=D:\bt1 -p no:cacheprovider`（长路径会触发 Windows MAX_PATH，表现为导入用例失败，不是代码缺陷）。两个系统目录权限已损坏且删不掉（`%TEMP%\pytest-of-StarryConnection` 与项目内 `.pytest_cache`），不绕开会让默认 `pytest` 产生大量 setup error，需管理员会话处理。
>
> baseline-v2 保持为离线方法验证模型、`data/curated` 下的 15 个 v2 结果文件保留原地，均按本计划第 2 节执行，不要擅自接入产品或迁移文件。真实联网、私有凭据、自建实例与 CI 托管按用户选择继续 pending。
