# model-quality-v1 研究接口与冻结文件

本页补充[研究协议](model_quality_protocol.md)的实现接口；不修改M1已经签名的协议或 `research/design-freeze.json`。旧 `platform-validation-v1` 输入与报告v2不变；以下只适用于新研究报告v3。

## 新manifest

沿用 `study-manifest.json` 的严格身份、samples、split、window等字段，`protocol_version` 改为 `model-quality-v1`、`reference_version` 为 `reference-bundle-v1`。额外research对象字段固定为：

- `phase`：development或validation。
- `selection`：开发只允许null（有足量参考后自动选择）或显式预注册 `{"kind":"candidate-v1"}`；不能在开发输入中直接指定研究网格赢家。验证必须是开发receipt冻结的candidate或 `{"kind":"research-prototype","variant_id":"<固定9组之一>"}`。
- `latest_complete_period`：M1冻结的L（本轮2026-09）。真实研究的全局窗口含历史，固定L-26月初至L+1月初；cutoff固定L-11；开发样本只在L-23..L-12，验证只在L-11..L。历史三月存在运行完整指标中，不作为额外评价样本。
- `scope_design_sha256`：M1身份增强scope文件的**原始字节**SHA256；同时向CLI传 `--study-design`。原 `design-freeze.json` 不覆盖：`scripts/evaluate_model_quality.py --freeze-identities` 从原设计和已实测的 `public-identities.json` 生成 `design-identity-freeze.json`，绑定父设计/公开metadata SHA及完整GitHub身份注册表。校验冻结端点、两组名单、12月评价与此前3月历史边界；同路径异平台/实例/稳定ID拒绝。标注等待跨月仍使用冻结端点，不按新日期挪窗口。
- `family_groups`：每个稳定仓库group key映射到不透明SHA256 family key，同家族不能跨两组。
- `group_audit`：每个group包含 `identity_status`（verified/unverified）和 `tuning_exposure`（audited_unexposed/known_exposed/unknown）。真实验证要求已核身份和未调参暴露；公开metadata或未检索命中不能自动证明后者。
- `annotator_audit`：匿名token映射independent/non_independent/unknown；每个真实评价月至少两名已核独立真人，AI不投票，unknown/并列不进入有效标签。

无显式M1身份授权，或只有旧路径级设计时，真实研究只可诊断；即使其他样本/标签门槛满足，也不能自动选参、创建正式开发冻结或消费揭盲。validation始终需要同设计开发receipt，并再次核验身份。

身份注册表 `identity_registry` 必须与两组名单完全对应，身份为canonical六字段、公开GitHub官方实例，稳定ID不重复。v2成果完整身份须逐字段匹配。v1成果不因repo路径相同就推断稳定ID；正式使用须在新scope的 `legacy_run_bindings` 明确绑定 `{repo,source_run_id}` 的规范JSON SHA键，值为完整 `repository_identity` 与严格读取的整运行 `source_evidence_sha256`。这些绑定必须来自本轮受控官方GitHub采集及身份核对；不能自动给未知旧成果补身份。增加绑定生成新scope文件/签名，不回写M1原文件。字节绑定是研究者审计记录，不是远端真实性的数字证明，仍需来源审计。

合成可用小窗口验证软件，状态只能synthetic_only/not_assessed/unvalidated，不能满足真实门槛。

## 命令

在隔离cwd使用已有Python环境，显式PYTHONPATH，不由研究命令加载.env或联网：

```powershell
python -m project_health.analytics.platform_validation_cli `
  --study-manifest <本轮研究目录>/study-manifest.json `
  --study-design <本轮证据目录>/research/<身份及必要v1运行绑定的冻结scope.json> `
  --curated-root <本轮隔离curated根> `
  --references <本轮新参考目录>/references.csv `
  --output-file <新的report.json>
```

开发门槛不足：只诊断，不选参数、不创建自动选参冻结。若只预注册固定candidate，可产生对应的冻结，但不代表优化有效。验证另外传 `--development-freeze <开发生成的.study-id.development-freeze.json>`。

验证正式资格满足后，先以create-only创建manifest目录下的 `.study-id.validation-reveal.json`，再计算效果/写报告。换普通output不能重跑；后续失败也保留揭盲事实。报告路径与receipt冲突在消费前拒绝。receipt只有本地完整性保证，不是数字签名；复制manifest到别目录不是防恶意操作者的强锁。

参考CSV与开发receipt只读取一个字节快照，解析和SHA来自同一快照。冻结模型使用完整内嵌参数签名，配对组含左右签名、组件和子项口径，不能凑不同配置过60月门槛。evaluator摘要覆盖明列的16个语义依赖源码（含共识、严格读入、平台v2校验、来源/身份/时间与评分；M5补入api/platform_curated.py），任一改变会拒绝旧冻结，不能在修改算法后沿用已揭盲研究。

## 当前证据限制

当前实现验证仅合成；部分单元测试临时缩小计数门槛模拟“正式分支”的receipt成功/失败，绝不作为真实样本或真人证据。本轮实际参考为空时保持pending/insufficient，准确性和线上前瞻效果均未验证。
