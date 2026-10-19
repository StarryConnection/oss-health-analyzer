# candidate-v1 P1 签名材料接缝（冻结版本 1）

仅用于三项 P1 修复，不改变评分、旧文件或四项 P2。依据已批准计划 `plans/candidate_acceptance_remediation_2026-10-18.md`。

## HTTP 扩展

仅候选 health HTTP 响应追加 `signature_material`，精确形状：

```json
{"version":1,"model":"<Python canonical model JSON>","periods":{"2026-01":"<Python canonical period JSON without evidence.period_signature>"}}
```

- 所有材料都是严格读入并校验保存成果、完成范围筛选后生成的原始 UTF-8 文本；总 UTF-8 材料长度上限 16 MiB（与既有 curated 单文件上限一致），不提高现有读取/原生保存上限。
- v1：只在 `api/main.py:curated_health` 的 HTTP 返回边界追加。v2：只在 `platform_curated.py:get_platform_detail(kind='health')` 的 HTTP 数据返回边界追加。
- 内部 `get_health`、解释器、原文件、备份/恢复均不写入这个扩展。旧文件自动通过新 API 获得扩展，无迁移；旧双模型/无候选响应不增加此键。
- parameter_signature = SHA-256(model 原字符串)；period_signature = SHA-256(相应月原字符串)。提取同一 payload 构造逻辑，原算法/默认参数 SHA 必须不变。

## 客户端强校验

- 扩展的键/版本、文本类型/长度、精确月份集合必须合法；缺材料/未知协议明确要求重新读取配套服务，不以旧类型猜测降级。
- 先核对原字符串 SHA，再解析 JSON 与响应模型/月对象（移除该月签名）逐字段作结构/数值语义比对；不能仅检查哈希格式或相信 validated=true。JSON int/float 表示差异由原字符串保留；数值语义下 -0 与 0 等价，不用重新 stringify 证明 Python 的原始表示。
- 参数、度量、身份/来源/Commit、月分/分项/解释、基期和窗口原有强校验继续执行。校验哈希只代表内部一致性，不是加密身份签名或来源真实性证明。
- min_samples 为后端允许的整数≥3、minimum_weight∈[0.6,1]；其余基础参数/curve/version/history_months 固定不变。大整数参数通过材料保持精确十进制值，不能因 JS 数字取整或转字符串改变公式/签名/比较含义。

## 快照与导出

App/比较读取的候选原始对象直接携带扩展。冻结投影保留已验证材料；候选 CSV 末尾追加 `candidate_signature_material_json`，每月包含 model 文本和当月文本，HTML 保留对应材料。旧列前缀与无候选契约不变；原生 8 MiB 上限不变，超限拒绝、不截断材料。

不修比较表的 P2 权重/贡献、失败运行 presence、旧报告统计或 ArchivePanel 取消行为。
