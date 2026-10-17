# candidate-v1 M2 模型门槛与有限对照

## 结论

M2模型行为门槛通过；允许进入产品接入。**不是准确率提升或平台校准结论**，仍是candidate-v1候选。此时尚未交付API／看板／导出／归档或新EXE，不能称整轮软件可用。

- 批准计划：[整轮计划](../plans/next_iteration_scope.md)；冻结公式／证据：[契约](../candidate_model_contract.md)。旧模型及13指标保持原口径。
- 起点75a5e8a，M1契约提交d284a50、统计纠正fbd04cc。新证据根 `build/acceptance/model-candidate-20261017-2348/`。
- 6运行／28仓库月／24份独立只读副本；72保护项为24原件、24副本、21旧EXE、3旧前端文件，逐SHA核验无变化。无重新联网，无私人标注／raw／processed／凭据复制。

## 实现与验证

| 检查 | 实际结果 |
| --- | --- |
| 旧模型／解释首次回归 | 43 passed、2既有第三方warnings、exit0 |
| 初次候选整合 | 57 passed／2 failed，敏感性诊断试图改变冻结锚点被拒绝；改为独立观测曲线诊断，不放宽模型参数 |
| 核心修复后主树定向 | **68 passed**、2既有warnings、exit0，日志logs/corefix01/pytest.log |
| 跨月生产metrics→candidate | 包含在上述68项内；首次单独4 passed、exit0。1月创建、2月完成各3条，耗时13／14天归2月，候选响应55分，不改指标归月 |
| health／calibration CLI help | 两项exit0，logs/cli/ |
| 独立只读审查 | 首轮两P1及去重P2，修复后m2-core-review.b6f6af0f.md为OK、无明确遗留；reviewer未执行测试，不冒充独立复跑 |

手算0／75／96.77、少样本2／3、完整空月、活动组件必需、最低权重、unknown／partial、身份限制、仅过去3月基期、追加未来不改旧月、筛选和解释一致、历史／趋势篡改拒绝及旧模型回归均在定向测试内。候选解释基于完整冻结metrics和内嵌配置。计数锚点仅为工程起点，不是拟合参数。

审查中发现本轮契约把原耗时误写为“创建月份队列”；核对metrics.py后纠正为**采集创建时间范围内观察到、按关闭／合并月归属的完成耗时**。批准计划要求保留原指标，未采用扩展采集或改造历史指标的建议。

历史／月度变化读取校验已补齐：evidence保存comparison_basis和period_signature、历史基期活动签名；筛选验证自包含一致性，解释使用完整metrics重建。哈希只证明内部一致性，不证明来源真实性。

## 冻结后的描述性对照

参数签名：`76ece312ddbbe687b0703e31e6170f9f6b75af895d4dd718681d1f28464745b9`。

- 开发组：Hutool、GitLab runner、pandas 2024。开发阶段旧数量封顶确实存在；修复后最终对照3运行中1个月可给候选总分。pandas缺source仍不出新总分。
- 审计组：Sa-Token、GitLab CLI、FastAPI 2024。在参数冻结及独立复查通过后执行一次最终描述性对照，3运行中2个月可评分；FastAPI缺source仍不出新总分。
- 两组共28月仅3个月有候选总分，体现保守证据门槛，不以增加可评分数为调参目标；整体partial／排名门禁不被提升。
- 报告分别为draft／insufficient，decision=not_assessed、calibration_status=unvalidated；accuracy／macro_f1／confidence_interval均null。没有独立人工参考，禁止解释为模型更准确。
- 输出：outputs/parameter-freeze.json、development-final-evaluation-index.json、audit-evaluation-index.json及models-final/；初版开发输出和首次失败均保留。输入只读且独立输出，审计后72保护SHA仍一致。

## 后续

进入M3：新任务生成与files API／解释、严格导入和归档3、MySQL显式不支持；之后M4前端及M5完整回归／浏览器／同源新EXE。旧运行不补写候选，旧双模型槽位／默认选择不变。准确性、平台校准和缺条件私有／自建不由本轮合成与小样本对照替代。
