# 固定历史基期的探索性趋势命令

用户选择以固定历史基期计算跨月趋势。此独立命令读取调用者提供的单项目、多月原值和固定基期参数，计算五维及总分、逐月变化、三个月风险标记；每维多个子指标分别标准化后等权平均。

```powershell
python -m project_health proposal-trend --input-file config/proposal_fixed_trend.example.json
```

示例及其阈值均为虚构，仅说明格式和计算，不是对真实项目的评价。`baseline_id`、`baseline_source` 与 `baseline_end` 为调用者填写的基期标识、说明与最后一个基期月，必须早于所有评价月。各指标的 IQR 截断边界和 min-max 参考边界在所有月份固定；计数指标按 `count_metric` 指示先执行 `ln(1+x)`。每月必须明确提供相同五维指标的原值，可以用 `null` 表示缺失，并明确 `allow_imputed`。

`stable_threshold`、`fast_decline_threshold` 是可调整的每月分数变化阈值，满足 `0 ≤ stable < fast ≤ 100`。示例中的 2、5 分是演示用探索性数值，并非经验证的判定标准。若两月不连续、评分不可用或任一子指标质量口径变化，趋势为 unknown；三个月风险窗口也不能跨质量变化。输出保留每个子指标原值、补零质量、边界和固定基期摘要。

固定基期数据、截止日期和月度原值由调用者声明；命令不独立验证来源或排除未来数据泄漏，也不将变化解释为因果。该命令独立读取输入 JSON；比较页面另有连接本地成果的[固定基期趋势入口](proposal_curated_trend.md)，尚未接入自动任务。它与按当月比较项目标准化的五维单月评分是不同口径，不能混用。
