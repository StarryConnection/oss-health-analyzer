# 模型数值与输入边界修复（2026-10-24）

## 当前状态

按[本轮计划](../plans/model_numerical_hardening.md)完成源码修复、定向98项与全量1570项通过；原六份公开模型文档/90月模型记录兼容核验通过。独立修复复查为 **OK with notes / No issues found**，本轮限定源码交付完成。

本轮改善的是模型实现的稳定性与错误处理，不是拟合权重或证明真实评分更准。原AI-only结果、72原票、默认配置、曲线/阈值、模型版本、历史分数与已交付0.10.0 EXE均未改变；不新采、不重评、不推出v2、不重新打包。

## 1. 基线与证据

- 起点master/`9ed4aa3555c82c0c8f888032afacbd8649e97cf3`，用户两份旧计划保持dirty/未跟踪、不暂存，19历史worktree保留。
- 实现提交：`4e18ce69eb3d86626786a5a501d0d7db15d69916`。
- 证据根：`build/acceptance/model-hardening-20261024-040551-8bfd82/`，下文相对路径以此为根。
- 208个去重保护文件覆盖原公开输入/成果/旧包、上轮AI冻结卡/原票/来源附件/报告及默认配置和用户旧计划。初验和兼容核验后均不变。
- 两名Luna/max只读核查分别审候选数值/证据、旧模型输入/归一化边界；未运行测试或改文件。主代理另用合成输入动态复现8种触发，不把静态审查当实测。

## 2. 修复的六组问题

| 问题 | 修复前 | 修复后与兼容边界 |
| --- | --- | --- |
| 可用组件全是零权重 | 合法配置会0/0，整次评分异常 | 可用权重为0返回null/unknown，不把无证据写成0分 |
| subnormal可用权重 | 0.01乘5e-324下溢，再除仍变0 | 仅subnormal总权重先归一化；普通路径保留原运算顺序和舍入 |
| 巨大计数或计数参考量 | 先float转换导致OverflowError | 先判断封顶；小于1的比值安全计算，必要时标准库Fraction，公式仍是原线性封顶 |
| 无效不可表示参数/时长 | 权重、时长等在校验前裸OverflowError | 统一有限数检查，按原HealthError/CLI错误契约拒绝，不输出部分成果 |
| 候选巨大PR数的内部逆重建 | 正常构建的文档因rate×closed溢出不能验证/筛选/解释 | 内部用Fraction精确保留保存的float比率，除回样本数后才转float；不改变输出字段、计分公式或签名结构 |
| 候选非法merged>closed | 先算巨大比值溢出 | 先检查数量矛盾，按CandidateHealthError拒绝 |

对候选的有理数只是内部重建中间值；JSON输出仍为既有合法数值与字段，没有新增Fraction类型或归档版本。0与null、少样本门槛、来源/身份资格、响应的完成项生命周期含义均不变。

既有旧模型解释器对不可浮点表示的指标/配置仍会按原逻辑失败关闭；本轮没有宣称前端可展示任意大整数配置，也没有更改该行为。离线baseline-v2独有相对窗口算法未开展额外极值专项。

## 3. 测试与初次失败

- 主代理合成探针覆盖8种触发；最初探针被测试辅助函数提前计算非法PR比值打断，改为先构造合法行再注入坏值，保留原脚本和日志。
- 新回归原44项：**25 failed / 19 passed**，明确检出除零、下溢、溢出及候选不能自校验。随后新增2项文件API/解释round-trip和1项CLI错误契约，共47新用例。
- 新CLI回归误期待另一个入口的错误退出码2，实际health_cli既有约定1；读取源码后只修测试断言，未改CLI返回码。首失败日志保留。
- 最终定向：**98 passed / 2既有warnings**，2.93秒。含新47项与评分、校准、解释、候选、API及平台空值现有用例。
- 全量：**1570 passed / 6 skipped / 2 warnings**，120.82秒，exit0。六skip仍为desktop_library_metadata两项、desktop_view_preferences两项、local_app一项、quality_driver一项Windows symlink权限；两warnings为既有Starlette/httpx及AnyIO弃用提示。
- compileall、health_cli与platform_validation_cli help均exit0，使用已有全局Python3.12、隔离cwd、独立cache/basetemp，未安装依赖。
- 普通参数1000组合逐项精确对照原封顶/加权算式；极值单调性、0..100有限范围、零/极小权重、类型错误与候选构建→验证→筛选→解释均有回归。
- 巨大PR关闭/合并数的文件API健康和解释端点实际ASGI请求均200，签名材料一致，原文件未写回；这不代替真实浏览器或EXE验收。

日志：`logs/parent-boundary-probes.log`、`logs/parent-boundary-probes-r2.log`、`logs/h2-red-regressions.log`、`logs/h2-targeted-r2.log`（CLI断言失败）、`logs/h2-targeted-r3.log`、`logs/h3-python-full.log`。

## 4. 旧成果兼容与研究冻结

使用上轮已授权的Flask/FastAPI公开聚合副本，只读重建两仓各15月，三模型共六文档、90条月份×模型记录：

- 所有输出字段除generated_at外与原文档规范JSON逐字节相同，包含月分、等级、组件、变化/趋势、证据/签名、模型参数和汇总。
- 六份旧保存文档均再次严格校验通过；原始字节不写回，208保护项仍相同。
- 这30个可观测仓库月不是新增样本；其中24个原评价月仍是已暴露开发样本，不宣称holdout或跨生态泛化。
- 不重新生成原AI原票/多数或“优化后准确率”。原AI报告保留原实现身份，不在新源码下冒称原始复验。

评分语义依赖源码发生变化，现有evaluator闭包会改变；未来正式研究须按既有机制新冻结，不绕过旧receipt的源码摘要不匹配拒绝。旧协议、冻结输入、报告与默认模型配置本轮不改。

证据：[兼容与保护](../../build/acceptance/model-hardening-20261024-040551-8bfd82/reports/compatibility-and-protection.json)。

## 5. 独立复核与交付范围

初始两份只读发现与主代理探针相符，均为现有契约内实现问题，不需要另改权重、阈值或数据业务规则。独立修复复查 `e8c593d8-56df-45f9-b6d8-d2e332c6944b` 已完成：**OK with notes / No issues found**。审查者读完整补丁、源码、测试和相关严格导入路径，确认有理数不进入JSON、常规算式保留与校验行为；未自行运行测试/扫描，动态验证由主代理执行。

[独立复查报告](../../build/acceptance/model-hardening-20261024-040551-8bfd82/reports/final-independent-review.md)；[修复前8项探针](../../build/acceptance/model-hardening-20261024-040551-8bfd82/reports/parent-boundary-probes.json) / [修复后探针](../../build/acceptance/model-hardening-20261024-040551-8bfd82/reports/parent-boundary-probes-after.json)。

本轮没有前端修改、浏览器/原生新验收或新EXE构建；**当前0.10.0 EXE不含这次源码修复**。若后续发布新包，应从新的clean提交构建并另做同源原生验收，不能覆盖旧包或借用旧验收。

源码修复、合成回归、范围和本说明按明确白名单限定提交；用户两旧计划不暂存，208保护及差异/文档检查后收口。完整缺陷补丁与静态核查在证据根reports/中。所有真实数据、测试输出和本机证据继续被Git忽略。
