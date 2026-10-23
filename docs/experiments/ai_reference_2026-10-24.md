# AI-only弱参考对照实验（2026-10-24）

## 当前结论

按[批准方案](../plans/ai_only_model_review.md)完成24月的三份隔离AI原始评审、固定多数汇总及对照分析。A1–A5限定AI-only交付完成。A5首审发现两项溯源门禁缺口，已修复并重新全量测试/复算；独立复查 **OK with notes / No issues found**，原P1/P2均关闭。

本实验不要求再找真人，但不冒充真人校准：来源均为 `ai_generated`，状态 `ai_reference_only`。只说明系统与AI弱参考的一致程度，真实健康准确率、独立效度与线上预警仍未验证。未调权重、未搜索9组赢家、未推出candidate-v2，0.10.0原包和默认模型不变。

## 1. 范围、版本与冻结

- 起点：master / `832d8cb180cbca8bbabf66ecd5f5a80822e4b85e`，用户两份既存计划dirty/未跟踪保留，19历史worktree不动，暂存区为空。
- 实现：`7e12819`；来源验收修复：`c33e782`。新增独立离线模块/入口与合成测试；原正式研究协议、评分源码/配置和CLI均未修改。
- 证据根：`build/acceptance/ai-reference-20261024-015447-cdf181/`，下文相对路径均以此为根。
- 仅Flask/FastAPI已批准公开副本，各15可观测月、12评价月；共24评价月及各自前三月背景。不重新采集，不使用其余10仓、私人旧标注、raw/processed或真实用户偏好。
- M3父设计、稳定身份、唯一运行和五文件字节摘要经既有严格材料生成器校验后复制。health在制卡阶段只作opaque哈希，不解析或向评分AI展示答案。
- 输入清单SHA256：`fa4fb103e895a732a360c6a05b7ffe3178bde0f2292136ee8773ed6b39aef96f`。
- 评分任务SHA256：`68a12605557fd5ff3c145d866a37957c43c36e6a81ad67e10cd4012f905d404b`；44,960 UTF-8 bytes，三份材料完全相同。
- 多数策略SHA256：`97997a3e466455fee4e794fb372fd31b551da61d646fecc2e75793a7a8e45a3f`；输入/票/schema/提示词/量表/顺序均在首票前冻结。

## 2. 隔离AI评审的实际来源

配置固定 `openai-codex/gpt-6-luna:max`，三份fresh任务均实际解析到该模型与max。每份只有一条用户任务和一次回答，实际工具调用0，无项目/全局上下文、技能或ambient扩展继承；评分者不看彼此答案，不fork主会话。

| 评审 | 实际run ID | 原判断 | 合法 | 引用不符无效 | 缺失/失败 | 耗时ms |
| --- | --- | --- | --- | --- | --- | --- |
| AI-A | 64ec1d75-7715-4070-83fc-9226b66d815b | 24 | 21 | 3 | 0 | 79931 |
| AI-B | 055f6680-a675-442f-a337-329a7c0a5ddd | 24 | 23 | 1 | 0 | 159979 |
| AI-C | 3c937511-2048-422d-bb1e-6b309f55d868 | 24 | 21 | 3 | 0 | 77250 |

模型未提供固定的带日期底层快照；新调用不保证产生相同标签。此处可复现指使用保留原票的确定性复算，不是保证LLM随机输出重现。

匿名材料仅含13项公开原始指标、来源/空值语义与相对月序。仓名、稳定ID、运行ID、绝对日期、分组、系统分数/参数/变换后的子分和他人答案全部隐藏；只抽五档文字量表，不给含模型参数的完整协议。

实际用户消息包含运行时输出路由包装，所以三份完整消息不是逐字节相同；相同的冻结任务正文均原样存在，包装只指定各自输出路径，不含答案。`votes/runs.json` 与 `work/a2-runtime-verification.json`保留初始来源记录；`votes-v2/`在原票同字节副本旁增加实际运行投影与唯一用户消息附件，强制检查实际Luna/max、单轮、0工具、exit0、输入/附件摘要及已知包装。没有复制助手思考内容；只有原来三份回答，无第四票、重抽或语义改写。

## 3. 72票的处理及AI多数参考

- 72次原始判断均收到；65票合法，7票显式数值引用与该卡历史月份不符，均判invalid并保留原文，**没有替AI纠正后纳入投票**。
- 只有至少两份合法且同档的非unknown票才形成AI多数参考；置信度不加权。
- 14个月三票同一已知档，6个月两票多数，4个月unknown；7个月存在合法已知档间分歧（与多数统计并非互斥）。
- 多数类别：healthy=9、stable=5、warning=6、risk=0。三票全unknown=0，不隐去未知或缺类。
- 原始判断数72不等于72个独立样本；仍是两个已暴露仓的24个月，同模型会话可能共享偏差。
- 新六列AI CSV只保留65条合法原票，origin全部ai_generated；多数结果只入JSON，没有虚构第四个“共识评审者”。无效票在单独台账中。
- 正式严格CSV读入/共识核验：AI记录65，真人0、独立真人标注者0、真人有效共识0；原24条official pending完全不动。

显式引用可以机器比对；自然语言理由的所有语义并未获得独立认证。原始理由和身份映射仅在受控本地附件，聚合报告不复述理由。

## 4. 三模型对照结果

各模型24月均可评分；其中20月有已知AI多数参考。不同证据/子项口径不能混成一个优劣排名。

| 模型/证据分层 | n | 与AI参考一致 | 等级MAE | AI参考macro-F1 |
| --- | --- | --- | --- | --- |
| baseline-v1 | 20 | 14/20 = 0.70 | 0.30 | null |
| calibrated-v1 | 20 | 12/20 = 0.60 | 0.40 | null |
| candidate-v1 分层1 | 1 | 1/1 | 0 | null |
| candidate-v1 分层2 | 7 | 5/7 | 0.28571429 | null |
| candidate-v1 分层3 | 3 | 3/3 | 0 | null |
| candidate-v1 分层4 | 2 | 0/2 | 1 | null |
| candidate-v1 分层5 | 7 | 3/7 | 0.57142857 | null |

- baseline/calibrated在同一20月可比集合上，后者AI一致率差值-0.10、MAE差值+0.10；仅为这批弱参考的描述，不能声称统计显著或真实效度变化。
- candidate的五层来自证据可用子项差异；与前两模型的子项口径不同，成对比较报告为not_comparable，**不能把这些行拼成“候选更好/更差”**。每层完整参数签名、组件/子项、样本ID与矩阵见JSON。
- 缺risk实际参考，macro-F1按预注册策略为null。两个仓、家族独立性未证，不做bootstrap或显著性，不宣称holdout通过。

预警仍为原确定性代理目标：两仓各0个去重目标事件，可用起点8/10；recall及提前量null。现有规则每仓1次误报，旧保存分数下降信号各5次；仅描述此有限历史，不代表提前预测能力。完整比较与限制见机器报告。

## 5. 验证、首次失败与独立审查

- 首次定向：68通过/1失败；失败是测试断言误期待量表含“健康”二字，实际冻结量表使用维护状态文字。修正为核对实际量表句，未改评分规则或弱化来源校验。
- 扩展定向：98通过，含新增71项及原材料27项；隔离cwd、全局Python3.12，未安装依赖。
- 初版全量1497 passed/6 skipped/2 warnings，129.73秒。来源门禁修复后新增定向97项通过（含26新回归），**最终源码全量1523 passed / 6 skipped / 2 warnings**，118.78秒，exit0。六skip为desktop_library_metadata两项、desktop_view_preferences两项、local_app一项、quality_driver一项Windows symlink权限；两warnings为现有第三方弃用提示。没有新的前端/浏览器/EXE验收，因为没有相关修改。
- compileall、离线入口help通过。原票后首次实际分析成功，不作来源清洗或追加评分。
- 初版与最终版都在独立物理副本上使用同一原票复算，各8份输出逐字节相同；没有新的AI调用。来源修复前后全部分类/共识/指标/回放相同；只有来源验收、实现摘要和限制说明增强。输入卡/提示词/量表/策略与原票SHA不变，原r1全部保留。
- 不调用生产汇总函数的独立算术核对：多数类别、各层n/一致数量/绝对误差/混淆矩阵/类支持数及成对指标逐项相符。
- 独立只读Luna/max首审 `ed8a42af-9ad3-4661-83ea-bde5b5379688` 为BLOCK：P1未强制比对原票SHA、P2只核请求字段而未完整核实际会话/输入。两项由主代理确认并修复，`c33e782`解析前验票、校验实际字段与消息边界，补26回归。原发现并非指称实际票已被篡改；实际原票原先就与运行摘要相符。
- 保留旧runs/r1，新votes-v2只补来源附件、不重评；实现相对首冻变化在JSON明确标true，原因是验收门禁修复，不隐藏变化，也不改变投票或计分标准。
- 同一独立审查者续审 `0b9d0a49-af36-4f7b-b769-146d660a74ba` 已完成：**OK with notes / No issues found**，明确原P1/P2关闭。已提供基线完整diff与修复diff。首审BLOCK与续审原件均保留；审查者只读，未运行测试/扫描、不改文件、不参与改票，动态验证由主代理执行。

证据：`logs/a1-focused-r1.log`、`logs/a1-core-final.log`、`logs/a5-review-fixes-focused.log`、`logs/a5-python-full-r2.log`、`logs/a3-a4-provenance-r2.log`、`outputs/a5-final-replay-protection.json`。

## 6. 保护、资源与交付入口

148唯一保护文件初验/复算后全同，覆盖旧100+38集合以及必要正式源码/报告、默认配置、用户两旧计划、最终0.10.0包/sidecar等；重叠项去重。旧数据/分数/正式报告/参考均未改，历史worktree和包保留。临时新建AI agent配置已核对属于本轮并删除，配置快照留在冻结目录，不改变用户既有设置。

工具配置生成器最初对空tools省略字段，且选用了默认用户agent目录；均在启动评审前发现。最终使用显式read允许列表再排除read与主管/子代理工具，关闭上下文/ambient扩展，实际三份会话工具数均为0。原始配置/清理和运行证据保留，不冒称曾建立操作系统沙箱。

未启动本轮业务服务/UI/EXE；三份评分运行均正常完成exit0。独立审查已放行；按明确文件白名单提交实现、修复与交付说明，用户两份旧计划不暂存。

- [实际AI参考报告](../../build/acceptance/ai-reference-20261024-015447-cdf181/outputs/report-r2/ai-reference-evaluation.md)
- [机器结果](../../build/acceptance/ai-reference-20261024-015447-cdf181/outputs/report-r2/ai-reference-evaluation.json)
- [输入清单](../../build/acceptance/ai-reference-20261024-015447-cdf181/frozen/input-manifest.json)
- [票据与多数台账](../../build/acceptance/ai-reference-20261024-015447-cdf181/outputs/report-r2/ai-consensus.json)
- [复算/保护](../../build/acceptance/ai-reference-20261024-015447-cdf181/outputs/a5-final-replay-protection.json)
- [独立首审BLOCK](../../build/acceptance/ai-reference-20261024-015447-cdf181/a5-independent-review.md) / [修复复查放行](../../build/acceptance/ai-reference-20261024-015447-cdf181/a5-independent-recheck.md)

以上本地数据产物被Git忽略，不随源码克隆自动获得；代码、合成测试和本聚合说明限定提交。没有真人评审不阻止本AI-only实验完成，但不等于原真人质量门槛通过。

## 7. 仅用已保存原票复算（不调用AI或联网）

使用已有Python环境，在隔离工作目录执行；输出目录必须尚不存在，不能覆盖本轮报告：

```powershell
$R = 'D:\作业\毕设\项目'
$E = "$R\build\acceptance\ai-reference-20261024-015447-cdf181"
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = "$R\src;$R"
Set-Location "$E\work"
python "$R\scripts\run_ai_reference_evaluation.py" evaluate `
  --frozen "$E\frozen" `
  --expected-manifest-sha256 fa4fb103e895a732a360c6a05b7ffe3178bde0f2292136ee8773ed6b39aef96f `
  --votes "$E\votes-v2" `
  --output "$E\outputs\replay-manual-01"
```

这不是重新组织评审，不改变65合法/7invalid的原始处理，不安装依赖或读取真实.env。新AI轮次必须另建预注册材料，不能拿本命令反复抽标签。
