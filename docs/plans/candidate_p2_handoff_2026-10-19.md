# 下会话交接：候选模型四项 P2（原交接时未修）

> 2026-10-19续接：以下四项现已按[实施记录](candidate_p2_remediation_2026-10-19.md)修复，自动、独立完整差异复查及P2-4独立浏览器QA已完成；[实际验收与限制](../experiments/candidate_p2_acceptance_2026-10-19.md)。未打新EXE，旧包不含P2修复；候选仍未真实校准。以下保留原交接内容与当时状态。

## 起点与保护

- 三项 P1 专项通过，**整体产品未判全部通过**；[验收与真实命令](../experiments/candidate_p1_acceptance_2026-10-19.md)。业务源码冻结 HEAD `fc1e13a7bd594f908e206246493fa1d33c7b9156`；最终文档 HEAD 请运行 `git log -1 --oneline`，不要混作包源码。
- 新包 `dist/windows-candidate-p1-20261019-fc1e13a-01/ProjectHealthStudio.exe`，0.9.1，build ID `plan61-20261019T015821Z-15e2a11e`，SHA `01e13f2a337a961d4320b31d485c1b3404b5a95d3cba49fffa8c95adb5ea28fd`。
- P1 主入口：`cd frontend; npm test`（477通过）；`scripts/verify_local.ps1` 不给 Stage 才是默认全量（1284通过/5环境skip）。正式合成 fixtures 在 `frontend/test/fixtures/`，生成器 `tests/generate_candidate_p1_fixtures.py`；保留数值、SHA＋对象、动态参数、篡改和空窗口导出回归。
- 本轮证据 `build/acceptance/cp1-20261019-0905/`；保护清单 `protection-before.json` / `protection-after.json` 111项一致；原生/恢复只读样本各55文件一致。不得修改旧包、原 frontend/dist、源数据和原签名。
- 用户自己的 `docs/plans/next_iteration_scope.md` M5/M6勾选仍dirty，未暂存/提交，不要 reset/stash/顺带提交。不要读取 .env/raw/processed/私人标注或重采；重开样本可用显式 `--project-root build/acceptance/cp1r`，无参数路径记忆未验证。

## 四项待办及最小复现

### P2-1：比较表/导出评分单元格丢权重与贡献

位置：`frontend/src/comparisonExport.js:689-699`，`cellComponents` 候选对象分支把 `effectiveWeight`、`contribution` 写为null。不是新模型重算错误；同运行同月已验证解释有真实值。

复现：用两个合法 candidate snapshot 建比较/冻结导出（正式 `candidateExport.test.mjs` 的双候选构造可复用）。观察比较 model cell 的分项权重/贡献为null；与 `candidateExplanation.periods[...].components` 比较，min4/.75样例活动/协作有效权重约 .533333/.466667、贡献40/35应可核对。原始单运行解释和原始候选投影并未丢这些值。

目标：从已验证解释/证据提取，不补造；缺失仍null，不改总分、比较门禁或来源资格。补同运行同月一致性与冻结脱离断言。

### P2-2：无候选flag的失败项被写为not_read

位置：`frontend/src/comparisonExport.js:906-908`、`:1025-1033`。有任何成功候选就启用候选schema，然后所有没有snapshot的失败项被统一 `not_read`。

复现：冻结选择包含一项成功候选、另一项**没有 candidate_health_available=true**的失败运行。后一项仍会取得 candidatePresence=not_read。对照已声明存在但读取失败的运行，二者语义本应分开；不要通过删除失败项或降级整个导出schema解决。

目标：按每个运行可信flag区分未生成与声明存在但未读取；冻结、CSV、HTML与校验侧保持一致。保留flag=true双404/503阻止错误降级的P1回归。

### P2-3：旧验收报告真实/合成统计混淆

位置：`docs/experiments/model_candidate_acceptance_2026-10-18.md:39-40`。原文同时说7运行/32月只有3月评分，又说合成example/project四月全部评分。

正确旧兼容口径：真实6运行/28月/3可评分月；原合成1运行/4月/4可评分月；合计7/32/7。本轮额外4个专项合成1月运行另列，原生工作区合计11/36/11，不能把它们当新增真实数据。只修统计与交叉引用，不把这些计数写成准确率或平台有效性。

本轮新报告已按正确口径记录，但**旧文件未改**。后续须明确是文档纠错，不倒改旧命令或未执行项。

### P2-4：ArchivePanel空闲取消预览永久disabled（继承性缺陷）

位置：`frontend/src/components/ArchivePanel.vue:13`：`:disabled="cancelling || (busy && busy !== 'restore')"`。busy=""时表达式返回空字符串，Vue的布尔属性仍产生disabled。

复现：新包本地资料库选择ZIP并完成预览，在未开始恢复的空闲状态检查“取消预览”，其disabled仍在。无需真的恢复或碰原始成果。**此缺陷继承自旧实现，不是本轮P1修复引入。**

目标：使用明确布尔门禁，预览完成后真实点击能取消；仍测恢复中取消、重复操作、过期ticket、任务门禁与刷新，不能通过DOM强制启用或跳过backend校验获得通过。

## 范围与能力说明

独立代码完整差异审查＋修复复查已完成，0遗留P1；浏览器子代理额度耗尽，用户继续后主代理17项动态检查补验，**不是独立浏览器QA**。普通Playwright/Edge用于Browser插件不可用环境。原生系统保存8份、ZIP保存/恢复、离线6份和显式重开均实际完成；不要沿用旧报告“原生未验”作本次状态，也不要推导无参数路径记忆已验。

新会话先核对Git/保护/工具和用户范围，再决定这四项P2的实施计划。继续保持candidate/provisional/unvalidated、MySQL候选501、旧归档1/2和候选归档3兼容、原生8MiB上限及旧无候选导出形状。
