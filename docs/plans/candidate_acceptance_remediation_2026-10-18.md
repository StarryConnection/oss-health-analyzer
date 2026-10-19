# candidate-v1 三项 P1 验收缺陷完善方案

> 状态：本方案已获批准并实施，三项 P1 专项验收通过；四项 P2 保留未修，交由后续新会话。仅专项通过，不改变上一轮整体验收 BLOCK。实际源码/包/命令/限制见 [2026-10-19 专项验收](../experiments/candidate_p1_acceptance_2026-10-19.md) 与 [P2 交接](candidate_p2_handoff_2026-10-19.md)。

## Context — 背景与目标

- 基线：`master / 0fc9bc4`；现有 EXE 为 `0.9.0 / 15dcb37`。
- 重新验收报告：`build/acceptance/candidate-reaccept-20261018-1825/acceptance-report.md`；独立审查为同目录 `independent-review.md`，结论 BLOCK。
- 原有完整回归通过（Python 1278 passed / 5 skipped、前端 262 passed），正常样本浏览器专项 16/16；但 168 组后端合法合成向量中前端误拒 54 组，并已用实际发布前端＋真实 API 复现。
- 目标：仅修复三项 P1 的合法成果兼容性，补回归、独立审查和同源新包专项验收；不改变模型真实有效性结论。
- 范围排除：四项 P2 不在本轮实现或验收通过标准内；保留缺陷、复现证据与交接入口，不能宣称整体产品验收全部通过。
- 已有未提交的 `docs/plans/next_iteration_scope.md` 勾选变更不归本方案所有，不覆盖或顺带提交。

## 缺陷清单

| 优先级 | 问题 | 必须达到的结果 |
| --- | --- | --- |
| P1 | JS toFixed/普通求和与 Python round/math.fsum 不一致 | `9/32×100=28.125` 等合法边界不再误拒；篡改分数仍被拒绝 |
| P1 | 月度哈希用三个全局 int/float 变体猜测 Python 序列化 | 支持整数/混合类型耗时、科学计数法与负零，不改写旧签名或历史文件 |
| P1 | 前端参数及参数签名写死默认值 | 接受后端契约允许的内嵌参数，如 min_samples=4、minimum_weight=0.75；不同参数不得混比 |
| P2（后续会话） | 候选比较表丢失有效权重/贡献 | 表内值与同运行同月已校验解释一致；缺失仍为 null，不补造 |
| P2（后续会话） | 无候选标记的失败运行被误写 not_read | 未生成与已声明存在但未读取逐运行区分，冻结后不失真 |
| P2（后续会话） | 真实/合成样本统计混淆 | 明确真实 6运行/28月/3可评分月，合成 1运行/4月/4可评分月，合计 7/32/7 |
| P2（后续会话） | ArchivePanel 空闲时取消预览永久 disabled（继承性缺陷） | 预览完成能实际取消；恢复中取消、重复点击与过期状态不回归 |

## Approach — 仅修三项 P1

### A. 数值一致性：候选专用 Python 兼容运算

- 新增小型候选数值辅助模块，仅供候选校验使用，不更改通用数字显示、旧模型公式或 Python 的保存结果。
- 舍入按输入 binary64 的精确值做 nearest/ties-to-even，覆盖实际使用的 2/6 位小数及负零；不能只对十进制字符串作“逢五取偶”。用内置 DataView/BigInt 实现有界兼容，不引入第三方数值库。
- 求和按候选有界有限数值域实现精确累加后正确转换 binary64，替换相关普通 reduce，使结果对齐 Python math.fsum。复用同一辅助函数处理子项、分项、可用权重、总分、汇总、贡献和 explanation.change，不只修 PR 合并率一个分支。
- 保留原有分数/解释/证据重建校验，不扩大容差、不加任意 epsilon、不以删除校验获得通过。先用后端生成的确定性向量验证这些数值函数，再接入 UI。

### B. 签名一致性：API 附加原始 canonical 材料，旧成果不变

- 不修改既有 parameter_signature / period_signature 算法、模型 ID、持久化 schema 或归档格式，也不重写任何旧 candidate 文件。
- 在候选 HTTP health 响应上追加独立版本的 `signature_material`：`version:1`、Python 原始 canonical model JSON 字符串、以 period 为键的 canonical period JSON 字符串。月材料按原规则排除 evidence.period_signature；复用 `_canonical_json` 和 `_period_signature` 的同一 payload 构造逻辑，保留 int/float、负零、指数的原始表示。
- 仅在严格加载/验证、按窗口筛选完成后附加：v1 在 `api/main.py:curated_health` 的 HTTP 返回边界；v2 在 `api/platform_curated.py:get_platform_detail(kind='health')` 的返回边界。共享材料构造助手，避免两套序列化规则。内部 get_health、explain_candidate_health 和磁盘文件继续使用原形状，防止传输字段进入严格持久化校验或解释器。
- 前端用已有 SHA-256 对原始字符串校验，再将解析后的 model/period 与当前候选对象逐字段、按明确 JSON 数值语义交叉核对；月份集合须精确匹配，无重复、漏月、串月、额外字段。移除三个全局类型猜测分支；不把 `validated:true` 或哈希格式正确当成通过。
- SHA 仅证明内部一致性，不是来源真实性证明。现有身份、metrics、来源、Commit、时间窗、子项公式、分项、月分、解释与历史链接校验仍全部执行。
- 兼容边界：旧磁盘成果经新 API 自动附加材料后可读，无迁移；旧无候选运行、旧双模型响应不追加字段。新 UI 遇到缺材料/未知材料版本的候选响应，明确提示重新读取配套服务，不猜测、不静默降级。更新直接构造 snapshot 的测试，使其通过真实候选响应助手取得材料；旧成果兼容性须通过“旧文件→新 API→前端”证明，不能只更新合成 fixture。
- 新材料随 App/比较读取快照及冻结候选原始投影保留；如需 CSV 新列，仅在候选列末尾追加 `candidate_signature_material_json`，HTML 保留可核对材料。不得把这些材料写回 health-candidate-v1.json 或 ZIP；不得顺带改变 P2 的组件投影和 presence 判定。材料限定 JSON 形状、精确月份集合和大小，复用现有读取/导出限制；验证新增材料的大小开销，不扩大原生 8 MiB 保存上限，超限明确报错，不截断材料。

### C. 参数一致性：按后端允许范围，贯穿整个校验

- 保留后端固定的基础参数、curve/version/history_months=3、组件权重与参考量；仅放开已支持的 min_samples≥3 整数、minimum_weight∈[0.6,1]，拒绝 bool、字符串、非有限值、额外键。
- `candidateModelParameters` 返回实际合法内嵌参数，不再返回默认模型副本。参数签名由上述 canonical model 材料重算，默认参数的既有 SHA 必须不变。
- 把实际 min_samples、minimum_weight、参数 SHA 传入分项门槛、公式/子项签名、可用性、输入签名、总分资格及解释校验，清除这些分支内默认 3/0.6/SHA 的假设。材料中整数的精度和公式字符串必须保持一致，不用未经约定的前端上限悄悄缩窄后端参数契约。
- 比较继续要求完整内嵌参数与签名一致；不同合法配置可以分别展示、保存原始结果，但不得得到直接可比结论或混合排名。

### 范围保护

原始数据、旧 baseline/calibrated、旧 EXE、candidate/provisional/unvalidated 状态不变；不联网采集、不触碰凭据/私人标注。四项 P2 原样保留，不改 ArchivePanel，不修改旧验收报告的统计段落；本轮新报告按正确真实/合成口径写实即可。

## Files to modify — 白名单与用途

- `frontend/src/candidateHealth.js`、新增 `frontend/src/candidateNumbers.js`：三项 P1 的数值/参数/签名校验。
- `src/project_health/analytics/candidate_health.py`：只提取/暴露同一签名 payload 与传输材料助手，不改评分和原哈希结果。
- `src/project_health/api/main.py`、`src/project_health/api/platform_curated.py`：候选 health 响应附加材料；不改认证、MySQL 501、缺失/损坏状态。
- `frontend/src/export.js`、`frontend/src/comparisonExport.js`：仅保留新增签名材料，不修 P2。App.vue / comparison.js / comparisonApi.js 仅在接缝确需显式投影材料或传实际参数时最小修改；通用 api.js 继续用 response.json，不引入全局无损 JSON 解析器。
- `tests/test_health_candidate.py`、`tests/test_candidate_api.py`，必要时候选归档/导入测试：旧签名字节不变、v1/v2 HTTP 材料、旧文件/API 兼容、篡改拒绝。
- `frontend/test/candidateData.test.mjs`、`candidateExport.test.mjs`、新候选数值测试与明确合成 fixtures；`frontend/package.json` 接入新测试，后端生成的 oracle 固定向量纳入仓库，而非依赖 ignored 目录。
- `docs/candidate_frontend_contract.md`、新 P1 专项验收/交接文档、README 与根三份管理记录：只写本轮范围/状态/待办，不修四项 P2。
- `src/project_health/__init__.py`、`frontend/package.json`、`frontend/package-lock.json`、`packaging/windows_version_info.txt`：P1 专项包补丁版本 `0.9.1`。

不改：ArchivePanel.vue 的取消行为、comparisonExport 的 P2 权重/贡献与 presence 分支、旧验收报告统计、旧计划勾选及用户既有变更。

## Reuse — 已定位可复用实现

- `candidate_health.py`：`validate_candidate_document`、`explain_candidate_health`、`select_candidate_periods`、`_canonical_json`，以及实际嵌入模型的签名规则。
- `candidateHealth.js`：已有 SHA-256、身份/窗口/证据/历史链接/解释校验入口，保留门禁而非另建并行验证体系。
- `comparison.js`、`comparisonExport.js`：已有比较构建、冻结投影、CSV/HTML、来源及 Commit 门禁。
- `api/main.py:curated_health`、`platform_curated.py:get_platform_detail`：已定位的 v1/v2 HTTP 返回边界；沿用 files 严格读入和筛选，不把传输材料混入持久化/解释计算。
- `scripts/verify_local.ps1`、`scripts/build_desktop.ps1`：隔离完整回归与 clean HEAD 新目录构建。
- 本轮 `probe-*.py/mjs`、`rounding-detail.json`、`export-probes.json` 与真实原生驱动：作为明确合成复现和验收线索，不直接把 ignored 探针当正式测试入口。

## Steps — 实施顺序与出口

- [x] 1. **冻结 P1 专项边界与回归向量**：核对实时 Git/并行写入，建立含旧包/旧前端/来源副本的保护 SHA；把 168 组与最小 200→UI 误拒例纳入正式回归，保留旧实现失败证据；冻结签名材料契约。
- [x] 2. **修复数值一致性**：先验证候选数值辅助模块，再覆盖全部候选运算/解释重建；独立提交，不能以旧计数作出口。
- [x] 3. **修复签名及参数兼容**：v1/v2 HTTP 材料→前端核对→真实内嵌参数贯穿→快照/导出保留材料；旧成果/旧签名保持不变，篡改负例仍拒绝。按后端接缝/前端整合分别限定提交。
- [x] 4. **完整回归与独立审查**：执行实际 npm 入口、verify_local.ps1 默认全量与边界检查；独立 reviewer 复查三项 P1、材料信任边界、旧兼容及未顺带修 P2；修复新 P1 后复查。工具/额度失败如实停在待审，不标专项通过。
- [x] 5. **P1 同源包交付**：补丁版本 0.9.1，冻结 clean 业务源码后构建到新的 dist/build 直接子目录；同源包用原失败样例及合法配置验证候选区、筛选/解释、比较门禁、浏览器/原生 CSV/HTML 保存与离线重开。归档仅验证新 API 对旧/恢复候选的 P1 读取兼容，不修/不要求取消预览 P2 通过。
- [ ] 6. **收尾与 P2 交接**：核对保护 after、正常关闭和端口独占释放；写实际命令/退出码/样本口径、新包身份及四项 P2 精确交接。限定提交本轮文件，结论只写“P1 专项通过/不通过”，不将上一轮整体验收改为全部通过。

## Verification — P1 必须满足的门槛

1. **数值 oracle**：168 组原样输入经新 API/响应材料构造后 168/168 合法通过，不手填虚假通过标志或只绕过缺材料分支；另测 28.125→28.12、2.675→2.67、正负零、2/6 位舍入、抵消/累加边界、缺分/不足样本、贡献与月度/区间变化。向量由未改评分语义的 Python 后端生成并自验证；JS 不生成自己的期望值，不把合成探针通过率当真实准确率。
2. **签名与旧兼容**：整数/浮点混用、指数、负零均通过真实 JSON/API 往返；同一旧文件在改动前后的 parameter/period SHA、字节、分数不变。缺/坏材料、错 SHA、错 model、串月/错窗口/错身份、篡改分数/输入/解释/基期分别拒绝；证据文本哈希正确但与对象不符也须拒绝。v1 与受保护 v2 都测，不只测一个入口。
3. **参数贯穿**：合法 (min_samples=3/4、minimum_weight=0.6/0.75/1) 覆盖门槛两侧、实际贡献/解释、输入/子项签名；bool/字符串/越界/未知版本/额外键拒绝。默认 SHA 不变；不同合法参数分别可读，但不能直接可比；未知来源/Commit 口径仍不能越过门禁。
4. **实际主入口**：新测试纳入 npm test；执行 verify_local.ps1 默认完整范围，保存真实通过/跳过原因/退出码；保留旧无候选数据形状、旧列前缀、null/0、HTML 转义/CSV 公式防护，冻结材料不随之后切换而变化。不得为通过而修 P2 或把 P2 断言加入本轮通过条件。
5. **发布构建端到端**：源 API 200 的 PR 9/32、混合耗时、非默认合法参数在实际 0.9.1 前端/EXE 显示正确，CSV/HTML 真实保存并离线重开；单月历史基期和上月解释不丢，双 404/503/迟到响应保护不回归。只做 P1 受影响的真实原生流程，不重做整套 P2 取消行为验收。
6. **保护与结论**：旧成果/包/旧前端保护 SHA 不变，新数据全为明确合成或授权副本；同输入工作区重开、父子实际退出码与端口独占释放有证据。独立审查/必要原生项不可用即标阻塞/待验；四项 P2 仍列未修，不能宣称整体通过。

## 分工、提交与后续会话交接

- 规划由主代理完成，不委派。实施沿用已确认 gpt-6-luna/max：只有接缝契约冻结后才安排非重叠工作；主代理独占 candidateHealth.js 主校验、集成与根记录，数值助手/测试可单独隔离；reviewer 只读，视觉验收独立。额度失败不换模型、不假报独立审查。
- 提交按测试/数值兼容、后端传输接缝、前端参数/签名整合、版本与验收文档分开；始终白名单暂存，不提交他人计划勾选。若已有用户变更阻碍 clean 构建，使用独立 clean worktree，不 stash/reset/擅自提交该变更。
- 给新会话留下新 HEAD、新包 SHA/build ID、P1 新测试入口与保护清单、四项 P2 的位置/最小复现（比较表空权重贡献、无 flag 失败项 presence、旧报告统计、ArchivePanel 取消禁用），标明其中取消问题为继承性缺陷；不在本轮修复它们。

## 范围决定与新发现

- 已确认：本轮只处理三项 P1，四项 P2 留待新会话。
- 已核对：通用 `api.js` 当前直接 `response.json()`，数字原始词法已丢失，不能在事后靠三种全局类型变体恢复。
- 已核对：前端样本门槛、权重门槛和输入签名内也分别写死 3、0.6、默认参数 SHA；P1-3 不能只删除入口的默认 SHA 判断，必须贯穿分项、可用性、解释和比较校验。
- 未发现可直接复用的 Python 等价 JS 舍入/精确求和工具；数值兼容实现应仅供候选验证使用，不影响旧模型/通用显示函数。
