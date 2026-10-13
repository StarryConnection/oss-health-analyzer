# 第 2 轮验收记录：资料库组织与运行比较（2026-10-13）

## 1. 基线与身份

| 项 | 值 |
| --- | --- |
| 源码基线 | `fecc719`（round two 收口提交，本轮已核实该提交实际存在） |
| 版本 | 0.7.0 |
| 交付包 | `dist/windows-round2-20261012-01a129b9-01/ProjectHealthStudio.exe`（17.6 MB）及同名 `build-info.json` |
| 材料根 | `build/acceptance/rounds-20261012-01a129b9/r2/` |

材料分组共 20 个：`browser01`、`comparison`、`comparison-api`、`export-fix03`、`metadata`、
`native-diagnosis02`、`native01`、`native02`、`package01`、`protection01`、`regression01`、
`regression02-targeted`、`ui-build01`～`ui-build04`、`ui-build04-checks`、`version01`～`version03`。

## 2. 本轮完成的核对

### 2.1 A/B 库元数据隔离（文件层证据）

`r2/native02/fixtures/profile-a/ProjectHealthStudio/` 下四个文件：

| 观察 | A workspace | B workspace |
| --- | --- | --- |
| workspaceId | `workspace-9520b1b1…` | `workspace-c68feea0…` |
| 同一仓库 `gitee-241acd9c…` 的别名 | `A <b>literal</b>` | `B <i>literal</i>` |
| 同一 run 的备注 | `A <b>note literal</b>` | `B workspace only` |
| 视图偏好 `runIdentity` | GitLab 运行 | `example/project::legacy-2025-01` |

**同一仓库、同一 run 在两个 workspace 下别名与备注各自独立**，同样输入互不覆盖——这是隔离性最强的证据。
别名与备注以**字面文本**落盘（`<b>`/`<i>` 未被当作标签解释）。视图偏好与库元数据分处两个目录、
字段结构不同（前者含 `runIdentity`/`view`/`tab`，后者含 `repositories`/`runs`）。

### 2.2 导出与锁失败保留

`r2/native02/logs/locked-target-verification.json`：

- `locked-target.csv` 前后 SHA-256 **完全一致**（`5F05172F…BE72`），`unchanged: true`；
- 导出目录内**无残留临时文件**（`remainingTempFiles: []`）；
- 锁子进程 `exitCode: 0`；
- 导出目录六件产物清单完整：比较 CSV 75976B、比较 HTML 20745B、看板 CSV 18789B、看板 HTML 31539B、静态审计 379B、锁目标 39B。

其中**锁目标 39 字节**说明写入失败时**保留了既有文件内容**，而非清空为 0 字节。

### 2.3 比较报告离线读取（独立复核）

对 `r2/native02/exports/comparison-same-run.html`（20745B）自行计数：

| 检查 | 结果 |
| --- | --- |
| `<script` | 0 |
| `src=` / `href=` | 0 |
| `<a ` | 0 |
| `http/https` | 2 处，均为**展示用的实例地址文本** `https://gitlab.com`（身份区块，非资源引用） |
| CSP | `default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'` |
| `viewport` | 存在（自适应） |
| 身份呈现 | 中文标签 + 值（实例、远端编号 7101） |
| `null` / `—` 占位 | 17 处 |

结论与既有 `comparison-html-static-audit.json` 一致：报告**不加载任何外部资源**。

> 自查订正：本轮一度以 `repository_id` 等 JSON 字段名检索得 0 次，据此怀疑与审计的
> `has_repository_identity: true` 冲突；实际该报告以中文标签呈现身份、字段名本就不出现，
> 审计结论正确，未构成不一致。

### 2.4 保护 after

`python protect_inputs.py after` 实际执行（退出码 1，存在 1 处预期内变更）：

- 基线 **1257** 个受保护文件，**1256 个哈希一致**；
- 唯一变更：`config/health_models.json`，由 `521f111`/`ef7275c` 新增 baseline-v2 模型所致，属**有意变更**且有提交记录；
- 宿主偏好目录 **0 增 0 删**、存在性未变；跳过 **0**（全部可读，无 reparse）。

**核对范围边界**：该脚本只重算 before 清单内的文件，**不检测受保护目录里的新增文件**。因此结论是
「清单内 1256 个未变、1 个有意变更」，**不能说成「1257 个文件全无差异」**。

## 3. 未完成与如实登记

### 3.1 原生进程退出码：unknown

`r2/native02/runs/run-20261012T150500Z-0a0b02/logs/process-observation.json` 是 **monitoring 快照**
（观测 16:06:13Z，晚于 15:05:04Z 启动）：两个进程均 `state: still_running`、`exit_code: null`，
`forced_termination: false`。之后无收尾记录，**退出码不可取回**，按约定记为 **unknown**——
不得从"现在进程不存在"推断为 0。该项需新一轮原生运行才能关闭。

### 3.2 原生宽窄交互：已执行（2026-10-13 补做）

`r2/native03/run_native_widths.ps1` 在隔离 `fixtures/workspace-a` 与独立端口 19291 上真实启动
`dist/windows-round2-20261012-01a129b9-01/ProjectHealthStudio.exe`：

- **宽屏**（最大化 1707×960）与**窄屏**（请求 390×844）各截图一张，**两张均正常渲染、非白屏**；
- 窗口正确加载 fixture 数据：运行选择显示 `example/project · 2025-01 至 2025-02 · 2 个月`；
  深色主题、导航标签与「本地只读数据」标识均正常；
- **R2 此前记录的「激活与最大化后仍返回白色截图」未复现**——该现象应重新归类为当时抓取工具的
  问题，而非应用渲染缺陷；原记录中的"实际屏幕状态待确认"至此可以关闭；
- **新发现**：请求 390 宽时窗口实际约 **790px**，**原生窗口存在最小宽度**，390 在原生通道不可达成；
  后续原生窄屏验收应以实际最小宽度为准，390 宽度仍由浏览器通道验证；
- 关闭：`CloseMainWindow` 成功，**残留进程 0、端口已释放**；`ExitCode` 未取到，记 **unknown**。

证据：`r2/native03/screenshots/D-wide-1707-full.png`、`D-narrow-390-full.png`、
`r2/native03/logs/native03-observation.json`。

> 过程记录：脚本首跑失败，原因为**脚本无 UTF-8 BOM**、中文路径被按 ANSI 解码成
> `D:\浣滀笟\姣曡椤圭洰`，导致 EXE 路径解析失败；加 BOM 后通过。与 N3 轮
> `provision_mysql_readonly.ps1` 属同一类问题。

## 4. 结论与边界

- 资料库组织与运行比较的**功能与浏览器验证**已在此前轮次完成并留有记录；
- 本轮补齐了四项**可离线核对**的证据：A/B 元数据隔离、导出与锁失败保留、比较报告离线读取、保护 after；
- **尚未关闭**：原生进程退出码（unknown）与剩余原生宽窄交互；
- 本轮全部结论均基于 `r2/` 既有材料与直接文件读取，**未重跑原生、未联网、未改动真实成果**；
- 截图侧视觉结论仍依据既有 `00`–`06` 号截图，本轮**未独立复看截图**。
