# 三项来源／覆盖 P2 修复方案

状态：用户批准后的完整实施与本轮交付已完成。开工基线`e7f08a7`，最终源码clean `38287a6`；自动回归、四仓离线、独立新EXE及定向浏览器／原生证据见[验收报告](../experiments/source_coverage_p2_acceptance_2026-10-17.md)。以下保留批准方案及实际完成步骤。

## Context

修复已确认的三个问题：
1. 身份信息不足触发覆盖 partial，却被界面误说成“采集未完成”。
2. 比较模块拒绝合法的 `actor_identity.status=unavailable`，误判来源未知。
3. 比较与导出投影均拒绝合法 Release 时间串 `published_at|released_at|created_at`；只修身份枚举不够。

目标是准确表达已知来源与实际限制，而不是把部分结果包装成完整结果。真实联网验证结论仍只覆盖已测四个公开仓库；私有／自建等场景为“未具备条件，未验证”。不重新采集、不改历史成果或分数、不扩大模型研究。

## Approach

1. **覆盖原因，不改覆盖状态。** `_build_v2_coverage()` 保留 `source_incomplete` 作为兼容总码，同时将已有的 `collection_incomplete`／`resource_unavailable`、`actor_identity_incomplete` 和处理无效原因按实际情况放入逐月说明。前端总码改为“来源覆盖受限，请查看资源和身份说明”等中性文案；具体原因仍明确说明采集或身份问题。状态聚合、指标、分数和模型权重不变，不新增响应字段或原因码版本。
2. **身份枚举，不伪造身份。** `sourceBasis()` 接纳合法 `unavailable`；导出端目前已接纳，不重复实现。保持既有 `unknown`／`not_applicable` 兼容行为，未定义的新枚举仍不能假装已知。复用 `compareModel()` 的来源签名、月覆盖、内嵌参数和组件门禁，不能把“来源已知”直接当成“允许排名”。
3. **共享时间字段谓词，不扩大时间口径。** 新增一个小型、按资源判断的纯谓词，供比较及导出中现有重复校验复用：普通字段路径和缺省值维持原规则；精确支持 Commit 旧复合串与 Release 的 `published_at|released_at|created_at`，各自仅限相应资源。不排序、拆掉回退字段或允许任意管道表达式。比较签名、CSV/HTML来源证据须保留完整原串。`commitTimeBasis.js` 的原生字段、marker及新旧口径判定不放宽，既有冻结Commit防篡改检查保留。

## Files to modify

- `src/project_health/analytics/coverage.py`：v2 逐月原因与资源原因的准确关联。
- `frontend/src/workspace.js`：覆盖原因文案。
- `frontend/src/comparison.js`：身份枚举、按资源时间字段校验与签名。
- `frontend/src/comparisonExport.js`：冻结来源证据的合法字段保留及校验。
- `frontend/src/sourceEvidence.js`（新增）：仅承载共享时间字段谓词，不建立通用schema框架。
- 新增／调整回归：`tests/test_platform_processing.py` 的现有v2夹具、`frontend/test/sourceEvidence.test.mjs`（表驱动谓词测试）、`frontend/test/workspace.test.js`、`frontend/test/comparison.test.mjs`、`frontend/test/comparisonExport.test.mjs`。比较／导出测试各保留必要连接与完整证据断言，不复制整套测试夹具。
- 兼容验证沿用 `tests/test_coverage.py` 的v1用例、`tests/test_platform_snapshot_quality.py`、Commit口径与看板导出门禁现有测试；仅在确有必要时修改这些兼容测试。
- 必要状态与验收说明：沿用 `docs/experiments/`、根管理记录和平台指南，不做其他文档清理。

## Reuse

- `_build_v2_coverage()` 已有 `actor_identity_incomplete`、`collection_incomplete`、`resource_unavailable`、`invalid_records_excluded` 原因及资源证据。
- `coverageEvidenceLabel()` 已由看板覆盖面板、比较面板、单项HTML和诊断投影共用；改集中映射，不在Vue组件各加一套文案。`comparison.js` 已允许这些细分原因码，无需另扩一套枚举。
- `sourceBasis()`／`buildRunEvidenceSnapshot()`、`compareModel()`、`comparisonExport.js::projectSourceEvidence()`／`projectedSummaryCommitTimeField()`／`checkedProjection()`：保留既有比较、投影和Commit冻结检查，只共享重复的格式规则。
- `platform_collector.py::_TIMESTAMP_FIELDS` 明确生产Release合法串；`processing/normalizer.py` 传递声明，v1旧采集路径未声明此字段时沿用缺省兼容。无需修改采集器、原始成果或生成新的时间契约。
- 后端复用 `tests/test_platform_processing.py::_platform_run()` 的v2资源状态夹具；前端沿用原测试文件的snapshot构造器。
- 复用 `scripts/verify_local.ps1`、`scripts/build_desktop.ps1` 及已保存四仓curated成果；所有测试副本、日志、截图、导出写独立 ignored workspace。

## Steps

- [x] 只读核对生产者、原因码消费者、重复校验、v1/v2夹具和现有排名门禁；用户选择完整交付。
- [x] 建立当前1284文件保护基线，含旧r2、原frontend/dist、真实配置／数据与宿主偏好，0跳过。
- [x] 补三问题及负例红灯，保留失败；未改真实成果枚举或删除复合字段。
- [x] e77212d修覆盖原因／文案，定向测试与独立复查完成，状态／数值不变。
- [x] a6d9363修身份枚举／共享谓词／冻结投影；38287a6补显式测试入口及真实source夹具，独立复查无遗留。
- [x] 四仓curated副本经新版严格API60、生产JS41检查；不是旧API快照或人工字段替换，24来源／72副本未变。
- [x] 默认完整1195 passed／5环境skip、frontend238 passed，全部阶段exit0；限定提交源码／测试并冻结clean38287a6。
- [x] 新EXE与独立前端生成在source-coverage-p2-20261017-r1输出，中间／旧候选分离；source SHA、build ID与EXE哈希核对完成。
- [x] 定向浏览器／原生保存、file离线重开及EXE重开完成；额度失败后主代理补缺，1284保护after无变化、两轮父子0／0、端口释放，验收记录完成。

## Verification

- 身份不可用但采集完整：资源 collection 仍 complete，覆盖仍 partial，原因明确指向身份，不能再暗示缺采集记录。
- 真实采集不完整、资源不可用、处理无效、身份受限及其组合：逐月和资源说明区分原因；`source_incomplete`旧总码仍可读，partial／missing／unknown、0/null/缺行及旧v1兼容不变。
- `unavailable` 不再触发未知来源，仍原样出现在限制与冻结证据中；未定义新枚举不放行。合法完整且参数／组件一致的合成样本仍可比较；真实partial样本继续按月覆盖等门槛限制排名。
- 谓词表驱动覆盖：合法普通路径／缺省、旧Commit复合串、Release精确复合串；非法类型、未知字段组合、重复或空管道项、顺序改写及跨资源误用仍拒绝。比较签名和冻结CSV/HTML保留Release完整串，不能落为null；原Commit冻结篡改用例继续通过，不另建全资源防伪协议。
- 新旧／未知／冲突 Commit 时间仍阻止整份比较及导出；缺少 marker 不能因本轮放宽来源校验而变成已知。
- 对真实四仓保持计数、分数和原成果文件哈希；不得承诺修复后所有样本可以排名或应用状态变 success。
- 自动检查：按既有隔离cwd／短basetemp流程跑上述pytest和Node定向测试，再执行 `scripts/verify_local.ps1` 默认完整入口（包含全量Python／前端、编译、help、构建和桌面静态边界）；不预写测试数量为通过，不安装依赖或启动数据库／集群。

### 新构建的定向界面与原生验证

1. 新Hutool等身份不足样本：五资源“采集完整”与逐月“身份限制／覆盖受限”同时准确显示；保持原Commit计数及null，不再泛称采集未完成。
2. 同平台新—新比较：来源不再因合法枚举或Release复合字段显示未知；现有月覆盖／参数／组件限制仍生效，不能为获得排名改数据。
3. 同仓新—旧、缺marker／未知／冲突Commit声明仍阻止整份比较和相应导出；仅用隔离响应注入，不改磁盘成果。桌面及390px窄屏检查受影响提示与比较区域。
4. 浏览器比较CSV/HTML核对完整Release串和限制；同源新EXE实际保存一份比较CSV及离线HTML，并核对原生保存结果的来源证据、中文说明和离线重开。若样本按规则不允许比较或导出，验证禁用状态，不修改输入强行保存；可比正例用明确标识的合成夹具。
5. 新EXE首屏与工作区身份、正常关闭与重开、自然退出码和端口释放；只管理本轮实例。上一轮视觉结果仍作为旧版本证据，不自动算作新代码通过，也不重跑全部12/10项或无关工作区／归档流程。

## 完整交付与停止条件

- 交付：三个P2的代码／测试提交、独立新EXE、验收Markdown及实际构建身份；记录未执行项、失败证据与文件保护结果，不包含无关文档精简。
- 旧包（包括 `dist/windows-timebasis-ui-20261017-r2/`）与原 `frontend/dist` 不覆盖；新静态与PyInstaller中间产物写独立 `build/`，发布包写新 `dist/windows-source-coverage-p2-<轮次>/`。
- 实施期沿用已确认的Luna/max子代理设置；只读reviewer不执行测试或修改文件，界面操作由具备权限的执行者完成，主代理复核。若工具／模型／构建权限不可用，报告具体阻塞，不静默换模型或把自动检查当视觉通过。
- 不需要重新联网采集、私有／自建样本、真实凭据复制、模型重训或历史成果迁移。若现有数据／环境缺失影响上述验证，停止相应项并报告，不擅自扩展授权。
- 本计划已审批并执行；当前交付仅限以上修复范围，历史未验条件不因本轮通过而自动补齐。
