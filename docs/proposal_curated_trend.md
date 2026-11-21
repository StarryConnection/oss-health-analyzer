# 固定历史基期趋势与成果来源

`POST /api/v1/control/proposal/fixed-trend` 必须挂载到经过会话鉴权的控制路由。请求明确当前 `workspace_id`、单个成果 `project`、起止月、`baseline_id`、`baseline_end`、`baseline_source`、五维指标及固定的 `iqr_lower`、`iqr_upper`、`reference_min`、`reference_max`、方向、补零策略与两个探索阈值。时间范围为连续 1 至 24 月，基期截止月须早于首月。计数类型和单位由服务端已有指标白名单确定；计数指标的参考上下界必须是 log1p 变换后的值，IQR 截断边界是原值口径。各维指标等权。

仅当请求中的每个月均有完整覆盖和指标行才返回结果，否则整个请求返回不含路径的通用错误；指标值本身为 null 时由明确的补零策略控制总分资格，质量逐项保留。来源包含 run 身份、两个文件摘要及逐月覆盖；读取期间比较身份和摘要，不保证原子快照或发现先修改后恢复的竞态。

可选的日均提交次数使用当月提交数除以 UTC 自然月天数，属于连续值；它与提交数同源，并非独立观测。选择提交数或日均提交次数时，来源的提交时间口径必须可确认，结果会显示该口径。使用资料库复算时，目标与基期的提交时间口径须一致。手填基期的时间口径由使用者核对。日均指标在提交数超过 `2**52` 时拒绝，以避免浮点精度导致虚假的变化判断。

选择月末距最近发布或最近两次发布间隔时，趋势按各月当时可观察到的日期独立推算。恰好在月初零点发生的发布归属于新月。当前页面、已保存快照及离线 HTML 可展示观测时点、两次日期或未知原因。已知的不同发布时间口径不能混合比较。历史基期应按同一单位和日期口径准备，基期的适用性仍由使用者核对。[发布时间口径与验收](experiments/proposal_release_timing_2026-11-20.md)

选择仓库月关闭量或月末积压时，趋势保留逐月 Issue 历史证据和未知原因，快照与离线 HTML 同样展示。完整观察得到的零是原始值。证据不足导致的补零标记为缺失补零，趋势中的原始指标变化只使用已观察的数值。[Issue 指标口径与验收](experiments/proposal_issue_maintenance_2026-11-20.md)

选择 30 天关闭率或首次响应时间时，页面和导出保留队列大小、关闭分子与首响样本状态。首次响应无样本或评论覆盖不足时，按缺失处理；若观测质量相对前月发生变化，沿用原有断线规则，保留可算得分和各月证据。[首响与关闭率验收](experiments/proposal_issue_cohorts_2026-11-20.md)

每次请求读取并校验成果文件，在内存中检查各月覆盖与提取数据，再复读比对指纹和摘要；最多 24 月，整个请求持有工作区切换锁，因此大型成果仍可能延长请求与切换等待。阈值是探索性选择，结果不证明模型准确性。评分接口为本地只读操作。

## 多项目趋势比较

比较页面可选择“多项目对比”，选择 2 至 20 个不同仓库的运行；各项目使用同一组月份、指标及方向、固定基期、补零策略与探索阈值。受保护接口 `POST /api/v1/control/proposal/fixed-trend/compare` 接收与单项目相同的参数，但以 `projects` 数组替代 `project`，返回相同工作区内按输入顺序排列的项目结果。页面以不同名称和颜色绘制曲线，列出每个项目的分数、质量、来源与可比较状态，并可保存合并的离线 HTML。

每个项目均须通过既有身份、逐月完整覆盖及文件复读检查；重复仓库、无法证明不是同一仓库的跨版本同路径、缺失月份或任一项目失败时整批拒绝。选择提交数或日均提交次数时，所有来源的提交归月时间口径须已知且相同。多个来源依次读取，复读不能保证跨项目原子快照。更改参数、运行或工作区会使旧结果失效，已发起的保存操作不能撤回。合成浏览器与未覆盖范围见[专项记录](experiments/proposal_multirun_trend_2026-11-16.md)。

比较页面计算成功后可保存离线 HTML。报告列出基期、阈值、来源摘要、各月得分和指标质量。参数、运行或工作区发生变化后需重新计算。桌面原生保存对话框尚待验证。

## 单项目按月指定来源

在「运行比较 → 固定历史基期趋势探索」选择「单项目按月指定来源」。填写连续 2 至 24 个月的起止范围，为每月选择同一仓库的运行，至少使用两次独立采集。每月保留所用运行的覆盖状态和摘要。手填或从资料库复算的基期均可使用。页面支持保存快照、核验后重新打开和导出 HTML。迁移时须恢复各评分月及历史基期使用的全部成果。

选择活动贡献者数量时，系统核对该指标所用提交的归月口径；由资料库复算基期时也核对历史口径。窗口内创建的 Issue 或 PR 的关闭、合并和耗时指标需要相同的采集窗口起点。提交间隔缺少可核对的跨月观测时，保存的原值为 `null` 并标明原因。旧 GitHub 成果按仓库路径关联，已留存的稳定仓库编号有冲突时拒绝计算。原值质量发生变化时，趋势之间保留断点。

接口使用原 `project` 字段传入 `project_id` 和 `monthly_sources`。每个 `monthly_sources` 条目包含传统的运行选择 `project` 及负责的 `periods`。同一月只能分配一次，所有运行都须位于当前工作区。结果 `source.runs` 按首次使用的月份列出运行、对应月份、采集窗口和摘要。窗口结束时点采用开区间。多项目比较仍按每项目一份运行计算。[真实验收](experiments/proposal_real_cohort_pilot_2026-11-21.md#三仓跨运行逐月趋势)

## 在资料库页面复算历史基期

在“固定历史基期趋势探索”选择“从资料库历史运行生成”。填写基期名称和截止月，选取 1 至 20 份运行及各自连续 1 至 24 个历史月，再设置五维指标和方向。至少需要两个具备完整覆盖的仓库月。可展开预览中的指标表核对裁剪范围、参考范围和补零数量。历史运行、月份、指标方向或工作区变更后需重新预览。开始评分的月份须晚于基期截止月。

鉴权接口 `POST /api/v1/control/proposal/fixed-trend/history-basis` 接受 `workspace_id`、`baseline_id`、`baseline_end`、`runs` 和 `dimensions`。每项 `runs` 提供工作区内的 `project` 选择和 `periods` 数组。`dimensions` 为五组指标名称和 `reverse` 方向。响应中的 `basis` 给出固定边界、来源字段及 `historical_basis`，后者含复算 SHA-256、运行数、仓库月数、截止前记录的运行数、时间口径与逐指标统计。

单项目、多项目和快照保存使用相同的固定参数格式，复算请求另带 `baseline_history`，内含同一组 `runs` 和 `sha256`。后端重新拟合并核对摘要及边界。比较时同批使用同一组参数，评分后复读历史资料。快照重开和导入会重新核对历史运行与评分运行。迁移时，两类运行都需要恢复到目标工作区。页面继续提供手动填写方式。

历史摘要用于复核本地资料。截止前形成的记录数量用于区分已有资料与后补采集，外部来源和真实采集时点仍需核实。[历史复算与页面验收](experiments/proposal_history_basis_2026-11-20.md)

## 本地 JSON 输出

命令 `python -m project_health proposal-curated-trend --run <成果绝对路径> --config <配置文件>` 将单个本地成果的趋势 JSON 写到标准输出，不修改成果或读取凭据。配置文件须为 UTF-8 JSON，字段与上面的请求一致，但不包含 `workspace_id` 和 `project`：

```json
{
  "start_period": "2025-01", "end_period": "2025-02",
  "baseline_id": "synthetic", "baseline_end": "2024-12", "baseline_source": "仅用于演示的假设基期",
  "allow_imputed": true, "stable_threshold": 2, "fast_decline_threshold": 5,
  "dimensions": {
    "DA": [{"metric": "commit_count", "reverse": false, "iqr_lower": 0, "iqr_upper": 100, "reference_min": 0, "reference_max": 4}],
    "IM": [{"metric": "commit_count", "reverse": false, "iqr_lower": 0, "iqr_upper": 100, "reference_min": 0, "reference_max": 4}],
    "PR": [{"metric": "commit_count", "reverse": false, "iqr_lower": 0, "iqr_upper": 100, "reference_min": 0, "reference_max": 4}],
    "CA": [{"metric": "commit_count", "reverse": false, "iqr_lower": 0, "iqr_upper": 100, "reference_min": 0, "reference_max": 4}],
    "RM": [{"metric": "commit_count", "reverse": false, "iqr_lower": 0, "iqr_upper": 100, "reference_min": 0, "reference_max": 4}]
  }
}
```

示例复用同一指标仅用于说明格式，不是五维指标的研究配置。用户可将成功输出保存到自行选择的新文件；重定向会由终端决定目标文件是否覆盖，请勿指向已有成果。输出含各月指标原值、质量、得分、固定基期、阈值、覆盖和源文件摘要，错误时无 JSON 输出。文件摘要用于识别内容，不构成来源认证。此命令是只读的命令行输出，不提供多项目比较或自动持久化。

跨运行时使用 `--monthly-sources <月份来源文件>` 替换 `--run`。来源文件是从 `YYYY-MM` 到成果绝对目录的 JSON 对象，键须完整覆盖配置中的起止月。

```json
{
  "2025-01": "D:\\分析工作区\\data\\curated\\owner__repo\\run-001",
  "2025-02": "D:\\分析工作区\\data\\curated\\owner__repo\\run-002"
}
```

## 从指定历史月复算基期

本地命令可从历史成果生成并核验固定基期。历史配置包含 `baseline_id`、`baseline_end`、`runs`、`dimensions`。`runs` 是最多 20 个运行的列表，每项提供绝对目录 `path` 及最多 24 个明确的 `periods`。各维度列出至少一个 `{ "metric": "…", "reverse": false }`，单位和计数变换由系统按指标确定。同一仓库月只计一次，所选历史月份必须达到完整覆盖且不晚于截止月。Issue 队列指标所需的 30 天观察期也须在基期截止前结束。

```powershell
python -m project_health proposal-history-basis --config .\history.json > .\basis.json
$basisDigest = (Get-Content .\basis.json -Raw | ConvertFrom-Json).sha256
python -m project_health proposal-curated-trend --run 'D:\分析工作区\data\curated\owner__repo\run-002' --config .\trend.json --history-config .\history.json --history-sha256 $basisDigest
```

复算模式的 `trend.json` 仅填写 `start_period`、`end_period`、`allow_imputed`、`stable_threshold`、`fast_decline_threshold`。基期截止月、各指标和边界均由历史配置决定。保留历史配置及生成的 `basis.json`，以同一摘要对照后续结果。来源或参数有变化时，命令会拒绝原摘要。对多个目标运行可分别使用同一份历史配置和摘要。

基期输出记录各仓库月及摘要、时间口径、指标原值和质量。按原尺度计算 IQR，计数经 `ln(1+x)` 后与其他指标共同按各自的 P5/P95 确定参考上下界。合成回归、命令退出和时点证据限制见专项记录。[历史复算验收](experiments/proposal_history_basis_2026-11-20.md)
