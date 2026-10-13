# 下一阶段执行计划（2026-10-13）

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

### N1：R4-06 贡献扩展接入全链路（规模：大）

- **前置**：候选模块 `contributor_extensions.py`、契约与测试已入库（`4ba861e`）。
- **范围**：由主代理独占共享文件；从已有三文件接入 processed→curated 落盘、严格读、受保护 API、导入与版本化可选归档、UI/HTML/CSV。
- **实施要点**：
  1. 扩展只作为**可选**文件（建议 `contributor-structure.json`），核心仍是 summary/metrics/health 三必需 + health-calibrated 可选；
  2. 严格白名单单独校验扩展，未知版本明确报 unsupported/invalid，不得靠忽略额外字段加载；
  3. 无扩展的既有 v1/v2 成果保持合法可读；核心 13 项指标与两个历史模型结果语义不变；
  4. 归档写入新版本标识，旧合法归档仍可读。
- **验证**：旧无扩展、新合法、坏版本/身份/source/字段、往返（导出→导入→再读）各一组；前端 `npm test` 与生产构建；相关 Python 定向 + 全量回归。
- **完成条件**：以上验证通过，按主题限定提交，并更新契约文档状态。
- **注意**：不得从 curated 计数反推个人身份；无 processed 作者证据时保持 `unknown`。

### N2：收口第 2 轮原生验收（规模：中，需要可用 GUI 通道）

- **前置**：`r2/native02/` 已有比较两种模式、A/B 元数据、取消与锁失败证据；批准包为 0.7.0 `fecc719`。
- **剩余项**：A/B 元数据视觉与配置证据关联；比较报告离线宽窄实际读取；剩余原生宽窄交互；导出数据与冻结快照逐项核对；原生进程退出记录；`r2/protection01/` 的 **保护 after**（当前只有 before 清单和脚本）；第 2 轮正式验收与交接文档。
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

### N4：平台采集器翻页早停（规模：中）

- **现状**：`platform_collector._filter_window`（约 895 行）只做窗口过滤、没有提前返回，因此会翻完全部页；GitHub 侧已在 `b18f35f` 改为降序并早停。
- **实施要点**：先核实 Gitee 与 GitLab API 的排序参数与默认方向（GitLab 使用 `order_by=created_at&sort=desc`，Gitee 参数不同），确认后再决定早停方向；不得照抄 GitHub 的参数。
- **验证**：为每个平台各补早停方向用例（越过窗口起点/终点即停止、窗口内无数据时只请求一页），并保留现有窗口过滤与去重断言不变。
- **完成条件**：定向与全量回归通过后限定提交；没有实测样本时不宣称真实请求次数下降。

## 4. 建议执行顺序

1. **N3**（小、无外部依赖，先把全量回归清干净，后续各项的通过标准才不会被既有失败干扰）
2. **N4**（中、纯离线，逻辑与 N3 无关，可紧接着做）
3. **N1**（大、共享文件多，适合在回归干净后集中推进）
4. **N2**（受 GUI 通道制约，通道可用时随时插入；不可用则保持 pending）

## 5. 可复制给工作会话的启动说明

> 在 `D:\作业\毕设\项目` 接续四轮推进，执行 `docs/plans/development_next_steps_2026-10-13.md` 中的 N1–N4。基线 `master / 4ba861e`、版本 0.7.0、工作树干净。先读 `AGENTS.md`、本计划、[进度交接](development_progress_handoff_2026-10-13.md) 与根三份管理记录，实时确认 Git/进程/并行任务。禁止 `reset`/`clean`/未经授权 `stash`。子代理已授权 `gpt-6-luna / max`，按非重叠责任分工；主代理负责共享文件、审阅与白名单提交。
>
> 测试统一使用短 basetemp：`python -m pytest -q --basetemp=D:\bt1 -p no:cacheprovider`（长路径会触发 Windows MAX_PATH，表现为导入用例失败，不是代码缺陷）。两个系统目录权限已损坏且删不掉（`%TEMP%\pytest-of-StarryConnection` 与项目内 `.pytest_cache`），不绕开会让默认 `pytest` 产生大量 setup error，需管理员会话处理。
>
> baseline-v2 保持为离线方法验证模型、`data/curated` 下的 15 个 v2 结果文件保留原地，均按本计划第 2 节执行，不要擅自接入产品或迁移文件。真实联网、私有凭据、自建实例与 CI 托管按用户选择继续 pending。
