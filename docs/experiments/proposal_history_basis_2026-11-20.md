# 复算固定历史基期 · 2026-11-20

新增 `proposal-history-basis` 命令，从明确指定且通过覆盖校验的资料库运行读取历史原值。`proposal-curated-trend` 的复算模式按同一份选择重新生成参数，并用保存的 SHA-256 核对后评分。此前保存的快照已用这次重用的资料读取流程复算。[命令和配置](../proposal_curated_trend.md)

## 样本与证据

- 每个明确选定的仓库月作为一个样本。同一仓库同月重复、无法确认跨版本身份、月覆盖不足、提交或可确认的发布时间口径冲突均拒绝。输出记录仓库身份、运行、月覆盖、生成时点、摘要以及逐指标原值、补零、截断和变换。历史成果提供的观测时点也随适用来源证据保存。
- 缺失或负值先补零并标记。IQR 随历史样本一起计算，计数先 `ln(1+x)` 再求 P5/P95。至少两个仓库月才能计算历史分位。相同参考边界会在使用该参数时标记不可评分。当前月份能否在补零后参与总分由趋势配置决定。
- 入选月结束时间不得越过截止月。Issue 关闭率或平均首响的样本，预留创建月结束后的完整 30 天观察期。目标评分始于截止月之后。`recorded_by_cutoff` 依据资料中的生成、观测时点标记，晚于截止的样本可用于回溯分析。时点与摘要提供了本地记录，外部来源和未来信息泄漏仍需结合真实采集证据核查。

## 复验

定向回归 31 项通过。全量后端 2083 项通过，12 项因平台或权限条件跳过，保留两条依赖弃用提示。覆盖分位数插值、原值与补零、历史及目标时间门槛、重复或部分覆盖、时间口径混用、来源变化与旧快照兼容。历史读取和测试分工的子代理受额度限制，由主代理接手完成校验。[定向日志](../../build/acceptance/hb20/core/targeted.log) · [全量日志](../../build/acceptance/hb20/core/full.log)

实际本地命令从合成资料 ZIP 恢复一份运行。`proposal-history-basis` 用 2026 年 1、2 月生成基期，带原摘要用 `proposal-curated-trend` 计算 3、4 月，两次退出码均为 `0`。替换为错误摘要时退出 `1`，无评分输出。上一版已保存快照的完整结果在重放时逐项一致，源文件摘要一致。首次 ZIP 恢复遇到默认临时目录访问限制，使用新的受控目录复验成功。[首次日志](../../build/acceptance/hb20/cli1/replay.log) · [命令结果](../../build/acceptance/hb20/cli2/result.json) · [基期输出](../../build/acceptance/hb20/cli2/basis.json)

另对 20 个合成仓库的 240 个项目月生成同一基期，再为其中两个项目分别计算后续 12 个月。留存历史有 20 项标记补零。该样本只生成提交数据，Issue、PR 和发布维度出现相同参考边界，24 个目标月的综合分均保留不可用。来源文件摘要一致。[规模与输出摘要](../../build/acceptance/hb20/scale1/result.json)

## 资料库页面复验

页面支持历史运行与月份选择、指标参数及补零预览、单项目和多项目评分。评分重新读取历史资料，验证预览摘要和参数。同批项目共用一组固定边界。保存、重开和导入快照时复核基期与评分资料。[使用方法](../proposal_curated_trend.md#在资料库页面复算历史基期)

| 验收 | 实际结果 |
| --- | --- |
| 后端 | 完整回归 2087 项通过，12 项因 Windows 符号链接权限或 POSIX 条件跳过。新增接口测试核对命令与页面摘要一致、单仓和双仓评分、篡改及来源变化拒绝。单仓、多仓快照跨工作区导入及重开复算均通过。[全量日志](../../build/acceptance/hui20/core/full.log) |
| 前端 | 567 项通过，生产构建退出 `0`。验证历史运行月份与证据检查，并补充同一 HTML 中保留历史基期和发布时间证据的回归。[前端测试](../../build/acceptance/hui20/frontend-test.log) · [最终构建](../../build/acceptance/hui20/frontend-build-v2.log) |
| 浏览器 | 使用合成资料预览一份运行的两个历史月，展开参数表，修改月份后旧预览清除。已计算单仓和双仓趋势、保存并在刷新后按编号重开、下载含基期证据的 HTML。空工作区导入返回 409 并显示来源缺失。主代理核对宽屏与 390 像素截图，页面无横向溢出。[预览](../../build/acceptance/hui20/browser/attempt6/preview-wide.png) · [重开](../../build/acceptance/hui20/browser/attempt6/reopened-mobile.png) · [双仓对比](../../build/acceptance/hui20/browser/attempt6/compare-wide.png) · [导出](../../build/acceptance/hui20/browser/attempt6/offline.html) |
| 隔离与退出 | 浏览器和两个隔离工作区的本地服务正常退出，两端口可重新绑定。控制台记录既有可选接口两次 404 及预期导入 409，未观察到页面异常或外部请求。[日志](../../build/acceptance/hui20/browser/attempt6/browser-log.json) · [退出结果](../../build/acceptance/hui20/browser/attempt6/exit.json) |

首次定向回归发现历史截止错误信息与旧契约不一致，恢复具体错误后通过全量回归。首轮浏览器脚本的路径解析遇到 Windows 权限限制，之后调整隔离执行，并修正自动化定位及刷新后的输入顺序。[首次定向测试](../../build/acceptance/hui20/core/targeted-local.log) · [隔离浏览器结果](../../build/acceptance/hui20/browser/attempt6/results.json)

随后以 `540f428` 新包完成合成资料的 Windows 原生快照重开、保存取消和实际 JSON、HTML 保存。真实仓库覆盖、在线恢复与研究有效性待验证。[原生复验](proposal_native_window_2026-11-20.md#当前候选的原生保存与重开)
