# 候选模型 candidate-v1 交付与验收（2026-10-18）

本轮把 `candidate-v1` 作为**可选附加模型**接入产品：默认看板仍是 `baseline-v1` + `calibrated-v1`，候选区默认隐藏、需显式打开，并始终标注“候选／未完成真实校准”。旧模型配置、公式、槽位和历史结果未改。

## 一、源码与包身份

| 项目 | 值 |
| --- | --- |
| 产品版本 | `0.9.0`（`src/project_health/__init__.py`、`frontend/package.json`、`packaging/windows_version_info.txt` 同步） |
| 源码提交 | `15dcb37`（`source_dirty=false`，即构建时 HEAD） |
| 桌面包 | `dist/windows-model-candidate-20261018-15dcb37-01/ProjectHealthStudio.exe` |
| EXE SHA-256 | `530ebdd42b854ec290c82c479db0b648d54070414f744a5ebd5349111961ccf1` |
| build ID | `plan61-20261018T054414Z-16e161cf` |
| 前端构建 | 打包内 vite 614 模块；独立 QA 构建 `frontend-m4-r3`（同一源码） |
| 参数签名 | `76ece312ddbbe687b0703e31e6170f9f6b75af895d4dd718681d1f28464745b9` |

本轮提交（`f0857a2..15dcb37`）：`9522e9e` 候选数据校验与比较门禁、`23091d1` 候选看板/解释/比较 UI、
`1f08a7e` 冻结导出与 npm 入口、`631740f` 契约补充、`ac46928` 版本递增、`15dcb37` 计划勾选。
`f0857a2` 是本轮开始时对 `verify_local.ps1` 的 PowerShell 5.1 argv 修复。

## 二、实际执行的命令与退出码

| 命令 | 结果 |
| --- | --- |
| `scripts/verify_local.ps1 -Stage frontend-test` | exit 0；`pass=262 skipped=0 tests=262` |
| `scripts/verify_local.ps1 -EvidenceName m5-full-regression`（默认全 8 阶段） | exit 0；python `1278 passed / 5 skipped`、frontend `262 / 0`、compile、两个 CLI help、frontend-build、desktop-boundaries 全通过 |
| `npm test`（frontend） | exit 0；262 passed / 0 skipped |
| `npx vite build --outDir build/acceptance/.../frontend-m4-r3` | exit 0；614 模块；仅有既有 chunk>500kB 警告；未覆盖旧 `frontend/dist` |
| `scripts/validate_desktop_build_boundaries.ps1` | exit 0（隔离临时夹具 + 双引擎 stdout/exit 记录） |
| `scripts/build_desktop.ps1 -OutputDirectory dist/windows-model-candidate-20261018-15dcb37-01 …` | exit 0；npm 0、PyInstaller 0、`synthetic_vite_marker_absent=true` |
| 浏览器验收（Edge/Playwright，主代理执行） | 12/12 项通过（见 `build/acceptance/model-candidate-20261017-2348/browser/qa-results.json`） |

5 项 skipped 均为既有 Windows 符号链接不可用条件跳过，未改 ACL；不是本轮新增跳过。

## 三、模型门槛与真实有效性限制（不夸大）

- 参数：`curve=rational-anchor75-v1`、`min_samples=3`、`minimum_weight=0.6`、`history_months=3`；
  计数锚点 commit/issue/PR=10、release=1、月活=5；权重 0.40/0.35/0.25；等级 80/60/40 仅描述性。
- 门槛在真实数据上是**紧的**：真实样本为 **6 个运行 / 28 个月 / 3 个可评分月**；原合成样例
  `example/project` 为 **1 个运行 / 4 个月 / 4 个可评分月**，旧工作区合计 **7 / 32 / 7**。
  真实与合成必须分列；可评分月数不代表准确率或平台有效性。真实样本与门槛见 [M2记录](model_candidate_m2_2026-10-18.md)。
- **2026-10-19 文档纠错**：以上修正原统计混淆，不倒改本报告的历史命令、包身份或未执行项。
  后续 P1 轮额外加入的 **4 个专项合成单月运行（4 / 4 / 4）**另列，原生验收工作区合计
  **11 个运行 / 36 个月 / 11 个可评分月**，不是新增真实数据；见 [P1专项验收](candidate_p1_acceptance_2026-10-19.md)。
- 因此 `candidate-v1` **不能**用于跨仓库排名或回报“准确率提升”。它只展示：
  保存的月度分、可解释的参考量/公式/历史基期、以及不可用时明确的原因。
- 该模型仍是 `provisional=true`、`status=candidate`、`calibration_status=unvalidated`，
  未做平台校准，也没有真实准确率评估（审计组仅 2 个月，且所有报告为 draft/insufficient）。

## 四、验证范围与证据

- 后端（M2/M3）：`docs/experiments/model_candidate_m2_2026-10-18.md`、`model_candidate_m3_2026-10-18.md`。
- 前端契约：`docs/candidate_frontend_contract.md`（含本轮整合补充）。
- M4 独立只读审查：`build/acceptance/model-candidate-20261017-2348/m4-review.md`
  （1×P1 + 2×P2，全部修复并补回归）。
- 浏览器验收：`build/acceptance/model-candidate-20261017-2348/m4-browser-handoff.md`、`browser/`（12 项、截图、下载件）。
- 原生（EXE）：`build/acceptance/model-candidate-native-20261018/native-results.json` 与 `screenshots/`。
- 保护核对：72 项保护文件（24 原件、24 只读副本、21 旧 EXE、3 旧前端文件）与 35 个 workspace 文件
  SHA-256 在本轮开始时、M4 结束后、M5 结束后三次核对**均无变化**。

### 浏览器验收要点（12/12）

候选区默认隐藏且旧双模型不变；打开后显示 4/4 有效月份；解释含参考量、三条公式、历史基期与月度变化；
看板 CSV/HTML 真实下载且 CSV 含候选列；12 月全被门槛挡住时显示 `0 / 12` 而不写 0 分；
候选 404（注入）报“状态不一致、已阻止导出”；比较页两运行读取成功、候选比较独立成表；
比较快照 CSV/HTML 导出成功；390×844 无横向溢出；全程无未预期控制台错误。

### 原生验收（部分）

已通过：打包应用同源提供看板与候选接口（`/health?model=candidate-v1` 与解释均 200，`provisional=true`、
`candidate/unvalidated`）；窗口截图见候选标记；不带 `--project-root` 重开可恢复工作区与已选运行；
打包代码可生成含候选的归档（7 运行 / 35 文件 / 55,257 字节）；正常关窗 exit code = 0 且端口 18770 释放。

未通过/未执行（**不宣称通过**）：
- 原生保存对话框导出：合成鼠标点击未送达 WebView2 内容，未能驱动保存对话框，记未验。
- 打包 EXE 内的归档恢复预览：恢复入口需要 UI 文件选择器产生的 selection ticket，本轮只验证了归档创建；
  完整恢复往返见 M3 API 证据。

## 五、本轮发现并修复的缺陷

1. 只读审查 P1：候选解释的参考量/封顶/公式/标签/单位与月度 `change` 未校验即展示。已按固定参数校验并补负例。
2. P2：`period_signature` 只验格式不验内容。已按后端 canonical JSON 规则重算（处理 Python int/float 渲染差异），
   失败报 `candidate_period_signature_mismatch`，并放在其它校验之后以免掩盖更具体的原因。
3. P2：候选标记存在但读取失败时，冻结导出可能丢状态或降级为旧契约。现保留 `candidate_presence=not_read`、
   追加 CSV 列；若所有选中候选都不可读则拒绝导出（`candidate_presence_unreadable`）。
4. 浏览器验收发现：两个候选运行比较导出时，`projectComparisonModel` 按旧模型组件数组处理候选对象，
   抛 `TypeError` 导致“比较快照未通过校验”。已归一化两种形状并补双运行回归。

## 六、未完成项与风险

- **M5 独立只读审查未完成**：两次委派子代理均因 `Codex error: The usage limit has been reached` 失败
  （浏览器 QA、审查）。按“不换模型、不伪造”的要求，M5 审查改由主代理自查，结论不等于独立审查。
- 迟到响应/取消竞态只有逻辑测试覆盖，未在真实浏览器构造时序。
- 未做跨浏览器验证（仅本机 Edge）。
- 候选模型仍无真实准确率/平台校准；所有“有效”结论仅限展示一致性与门槛行为。

> 说明：打包后又有仅文档的提交（`64af8ca`）把本报告写入仓库，HEAD 因此前移；EXE 的
> `.build-info.json` 仍固定指向构建时的 `15dcb37`，两者源码差异仅限文档，不改变包身份。
