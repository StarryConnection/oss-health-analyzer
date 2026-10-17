# 已测公开仓库验证范围与剩余问题（2026-10-17）

## 当前结论

用户明确要求：私有／自建仓库等条件验收标为 **“未具备条件，未验证”**；软件本轮真实联网验证结论限定在已经实测的四个公开仓库。视觉验收已经完成，不再列为暂停或尚未执行。此处限定的是验证结论，不删除软件已有能力，也不把代码限制成四个仓库的白名单。

核对基线为 clean `8a715d6`，已阅读最新[视觉、浏览器与原生报告](commit_time_window_ui_native_acceptance_2026-10-17.md)及相应源码。本轮只复核问题、做只读逻辑诊断和修正文档，不修改业务代码、不重采、不重算旧成果、不重新运行视觉验收。

## 验证范围

| 场景 | 当前状态 |
| --- | --- |
| Gitee `dromara/hutool`（规范路径 `chinabugotech/hutool`） | 已验证本次公开样本窗口，五资源 collection complete |
| Gitee `dromara/sa-token` | 已验证本次公开样本窗口，五资源 collection complete |
| GitLab `gitlab-org/gitlab-runner` | 已验证本次公开样本窗口，五资源 collection complete |
| GitLab `gitlab-org/cli` | 已验证本次公开样本窗口，五资源 collection complete |
| Gitee／GitLab 私有仓库 | **未具备条件，未验证**；没有获准样本及相应私有读取条件 |
| 自建 GitLab 公开／私有实例 | **未具备条件，未验证**；没有获准实例、版本及相应访问条件 |
| 其他仓库、实例、版本及未实际发生的限流等条件 | 不由四个公开样本外推；缺条件场景标为未具备条件，未验证，已有离线合成结果只证明其自身范围 |

已完成的视觉范围为报告中的浏览器12项、原生10项，包括新旧时间标签、比较门禁、错误重试及实际CSV/HTML保存、关闭重开；新包 `dist/windows-timebasis-ui-20261017-r2/ProjectHealthStudio.exe` 已有构建身份和收尾证据。本轮不重跑，也不将这22项扩称为所有桌面功能组合的穷尽验证。

## 仍有三项 P2 待修

### 1. 身份不足被解释成采集缺量

- 位置：`src/project_health/analytics/coverage.py:604–648`、`frontend/src/workspace.js:206`。
- actor identity 非 complete 会把资源覆盖设为 partial；汇总又产生 `source_incomplete`，前端统一显示“来源采集未完成，此月份可能缺少部分记录”。因此五资源已采集完整的样本也出现采集不足文案。
- 应区分采集完整性、处理质量与身份可用性；应继续保留真实身份限制，不能把 partial 全部改成 full 来消除提示。
- 原视觉证据已确认，本轮代码复核仍存在。

### 2. 来源校验漏接合法身份状态 unavailable

- 位置：`frontend/src/comparison.js:241–247`。
- 后端合法状态包含 `unavailable`，比较模块白名单仅包含 complete/incomplete/unknown，导致已知来源被降为 unknown。
- 应接受合法状态并保留其身份限制；不因此放开模型排名或忽略现有覆盖、参数、组件门槛。
- 原视觉证据已确认，本轮代码复核仍存在。

### 3. 同一来源校验还拒绝合法的 Release 复合时间字段

- 位置：`frontend/src/comparison.js:242–245`。
- 四份真实新成果的 Release 时间字段都是 `published_at|released_at|created_at`；校验只允许普通字段路径，以及一个旧 Commit 复合字段特例，Release 的 `|` 被拒绝。
- 因此**只修第2项仍不能解决来源未知**，此问题影响本次四个公开样本，而不只两个Gitee样本。
- 本轮已运行生产 `buildRunEvidenceSnapshot()` 的只读诊断：四个原始快照均 unknown；仅将内存副本的 unavailable 变成已接纳枚举，四份仍 unknown；再仅将内存副本的 Release 声明替换为普通字段，四份均变为 known。该替换只用于隔离拒绝分支，**不是修复手段，更未改动磁盘成果**。
- 正确修复应识别生产者合法、精确的复合时间契约，保留完整字段与其签名，不能删除回退字段或允许任意未知表达式。

诊断脚本与结果位于 ignored `build/acceptance/scope-review-20261017-1801/check_source_basis.mjs`、`source-basis-diagnosis.json`，命令 exit0，四份输入的三阶段检查符合预期。前两项继承已有视觉证据；第3项是新增源码/逻辑诊断，不冒充再次原生操作。

## 非缺陷限制与后续边界

- 四仓资源采集完成不代表身份完整：部分月活和模型组件仍为 null，整体 `partial_failure` 不能简单改为 success；不得补造账号或重算旧分数来消除状态。
- “来源未知”与“Commit时间口径未知”是两个门槛。以上来源问题不构成已证实的新旧时间混比或导出绕过；已测混合/未知/冲突时间门禁的结论保持。
- GitLab版本接口403仍 unknown；迁移模型未校准是方法限制，不是本轮已完成模型有效性研究。未具备条件的私有/自建场景不再作为当前公开样本范围必须补采的待办。
- 约1.55MB前端chunk是已记录的构建提示，没有新的卡顿测量，不能据此声称性能故障。
- 此次有限复核没有新增P0/P1发现，不等于完成全仓穷尽审计。真正待修的是上述三项P2，后续修复需相关回归和必要的定向界面复验；不在本轮审查中擅自实现。

本轮仅更正文档状态并提交；验证为新增文档链接、UTF-8、差异检查及上述只读诊断。历史1187/235自动回归和12/10界面计数属于原轮次，不声称本轮重跑。
