# 四轮项目推进实施状态（2026-10-12）

用户已授权按[四轮详细计划](development_rounds_index_2026-10-12.md)完成推进，并明确“联网暂待验收，继续离线功能”。实施基线为 `master / dd80478f5f1891637f0ffae6cd59d7b7d37b56f5`、0.5.0、clean、单工作树；相关已加载软件会话空闲。原Gitee/GitLab71–80已交付，作为基础复用。

本表是当前实施记录，不把规划、旧回归、mock或未测原生写成完成。共同身份、0/null、严格导入、历史模型与保护约定保持；每小项独立验证/限定提交，轮末以及R3 A/C分别按70做同源新包验收。

| 小任务 | 状态 | 责任与当前证据/出口 |
| --- | --- | --- |
| R1-01 完整Retry-After | implemented / targeted_passed | 完整服务器等待、可取消及每请求累计预算；GitHub既有行为复用。34项离线定向测试通过，日志 `r1/ingestion/pytest-a02.log`；真实服务器仍待R1-07 |
| R1-02 样本与失败清单 | implemented / targeted_passed | [六类授权预检](../experiments/platform_online_precheck_2026-10-12.md)均pending、真实版本未知。最小fix c63135d及五类合成/pipeline22项通过；partial资源原因已进入任务item.errors，未伪造鉴权细分原因 |
| R1-03 查看偏好辅助 | implemented / targeted_passed | v1白名单辅助8项及既有workspace33项通过；受保护稳定 `workspace.id` 的2项隔离API测试通过。[冻结契约](../workspace_view_preferences.md)，页面恢复另属R1-04 |
| R1-04 查看恢复集成 | implemented / targeted_passed | 可信ID/清单/月份核验与竞态；原生首候选重开失败已修复为私密WebView白名单持久化。前端117/117、原生模块/桥77通过2条件skip，真实junction/hardlink通过；新包复验继续 |
| R1-05 诊断生成器 | implemented / targeted_passed | 严格白名单冻结快照/HTML转义；4项测试通过并纳入实际npm入口。[契约](../diagnostic_reports.md)，预览和原生保存另属R1-06/08 |
| R1-06 诊断预览保存 | implemented / targeted_passed | 受保护快照读取、冻结HTML预览/保存、失败保留和工作区取消；动作9项/API取消19项定向通过。浏览器与新EXE保存另属R1-08 |
| R1-07 六类联网 | pending（用户选择） | Gitee公开/私有、GitLab官方公开/私有、自建公开/私有均待样本/实例/只读授权 |
| R1-08 第1轮交付 | in_progress | 新增辅助后完整Python779 passed/5符号链接条件skip/2弃用warning，exit0；任务v2身份导航修复后前端153/153。浏览器全流程7场景与主题2场景通过；候选02实际重开/诊断保存通过但暗色缺陷登记，修复465bd3f后clean候选03继续 |
| R2-01 结构筛选排序 | helper_verified / UI_pending | 88a847c；复用全文搜索，unknown独立，窗口交集及稳定UTC时间/身份排序，5项新测试已进入实际npm；[契约](../run_library_organization.md) |
| R2-02 收藏别名备注 | storage_verified / integration_pending | af8d955；可信工作区/稳定身份、純文本、64KiB与条目限制、原子存储，前端10项与Python联合66通过4条件skip。原生桥/页面/重开尚待接入 |
| R2-03 比较契约 | implemented / targeted_passed | fd21c77；同平台同实例2–4仓库或稳定同仓库双run，月份/参数/组件/来源可比性；12项手算/身份/纯度测试通过，实际合成API形状另已核对。[契约](../comparison_contract.md) |
| R2-04 比较读取生命周期 | helper_verified / API_UI_pending | 81ab561；最多4项/2并发、逐项失败重试、取消与过期请求7项通过；真正API的AbortSignal与页面接入仍待完成 |
| R2-05 比较UI | pending | 表格/趋势/解释，宽窄/键盘，无跨平台排名 |
| R2-06 比较导出 | pending（纳入离线交付） | 当前四轮整体推进包含本地CSV/HTML比较快照，保留原生安全保存 |
| R2-07 第2轮交付 | pending | 新minor实际版本、clean包、收藏/比较/导出原生与交接 |
| R3-01 复用资格来源 | pending | 完整资源、同身份/参数、原快照/校验、权限核验 |
| R3-02 采集资源复用 | pending | 新run，失败资源第一页重采，不复用部分页 |
| R3-03 A组任务/交付 | pending | 显式复用选择、CLI/任务/UI、独立clean包与原生 |
| R3-04 10/100/1000基准 | pending | 实际入口合成冷/热，原始时长/调用/内存及p50/p95条件 |
| R3-05 实证优化 | pending（依赖测量） | 有瓶颈才最小优化，无瓶颈带证据not_applicable |
| R3-06 有界备份格式 | pending | 标准库ZIP、curated白名单、版本/容量/清单/校验 |
| R3-07 校验恢复预览 | pending | 路径/碰撞/炸弹/身份/源目标复核，复用严格导入 |
| R3-08 C组原生/交付 | pending | 二进制归档专用授权桥与CLI，独立clean包/原生往返 |
| R3-09 本地验证入口 | pending | 显式凭据隔离、空cwd/短临时目录、失败退出、环境恢复 |
| R3-10 CI | pending（托管条件） | 当前git remote为空；不假定GitHub托管、不自动push或发布 |
| R3-11 第3轮汇总 | pending | A/C分组证据，B/D按实际适用，保护及限制交接 |
| R4-01 事实规则 | pending | 确定性证据/边界，不称因果或校准 |
| R4-02 事实纯计算 | pending | 已验证快照、稳定规则版本/身份/月份，离线不变输入 |
| R4-03 事实UI/HTML | pending | 同一冻结结论，证据跳转/无摘要原因 |
| R4-04 集中度 | pending | 可辨识账号提交Top1/Top3，未知/bot分母/覆盖 |
| R4-05 月度留存 | pending | 相邻可辨识作者集合，完整空当前可0，空基期/不完整null |
| R4-06 可选成果链路 | pending | 独立版本与严格身份/白名单，旧四必需成果/13指标/两模型兼容 |
| R4-07 验证协议 | pending | 冻结样本/参考/分组时间隔离与接受标准，不伪造标签 |
| R4-08 v2验证工具 | pending | 旧v1不变、v2跨实例、缺参考insufficient、CLI实际流程 |
| R4-09 真实评价/模型 | pending（条件不足） | 未提供真实样本/独立标签/验证集；不改旧模型 |
| R4-10 首响 | pending（条件不足） | 用户联网暂待验收；未授权额外评论范围，不扩大默认采集 |
| R4-11 第4轮交付 | pending | 产品与研究状态分开，扩展/历史/归档回归及clean新包 |

证据根：`build/acceptance/rounds-20261012-01a129b9/`。主代理拥有共享control/API、测试入口、App集成时序、原生桥、版本、文档与根三份记录；三个worker按当前明确文件独占，不暂存/提交/回滚他人变更。外部账户、自动发布、数据库/集群和论文正文不在当前范围。
