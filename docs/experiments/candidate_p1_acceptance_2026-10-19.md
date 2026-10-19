# candidate-v1 三项 P1 专项验收（2026-10-19）

## 结论与边界

**P1 专项通过。** 仅指本次 Python/JS 数值一致性、签名材料兼容、合法内嵌参数贯穿三项缺陷及其交付门槛。**不将上一轮整体验收 BLOCK 改为全部通过**；四项 P2 原样留待[新会话交接](../plans/candidate_p2_handoff_2026-10-19.md)。

候选始终 `status=candidate`、`provisional=true`、`calibration_status=unvalidated`。不宣称准确率、真实效果或平台校准通过。旧模型、旧文件/签名、旧包、原 frontend/dist 不改；不联网采集，不读取 .env、raw/processed 或私人标注，不执行数据库/Spark/Hive 操作。

方案：[批准计划](../plans/candidate_acceptance_remediation_2026-10-18.md)；协议：[传输材料契约](../candidate_p1_transport_contract.md)。证据根均相对项目：`build/acceptance/cp1-20261019-0905/`（以下简称 E）。

## 实现与独立代码审查

| 提交 | 限定内容 |
| --- | --- |
| `84db789` | 冻结 168+2 明确合成回归、Python 数值 oracle、传输契约 |
| `4c213bb` | 候选专用 binary64 ties-to-even round / 精确 fsum；保留原校验容差 |
| `dcddf67` | 复用原签名 payload；仅 v1/v2 HTTP health 边界附加材料 |
| `e5121f1` | 原文 SHA＋解析内容/月份核验；实际参数贯穿；冻结/导出保留材料 |
| `c676ee6` | 拒绝 raw 字符串阈值，保留大整数输出投影精度 |
| `6fe2660` | 补空窗口 HTML 模型级 canonical 材料与正式回归 |
| `fc1e13a` | 四处版本同步 0.9.1；发布业务源码冻结点 |

- 材料 UTF-8 字符串总量上限 16 MiB；原生保存仍为 8 MiB，超限拒绝，不截断。无材料/未知协议版本明确要求配套服务，不能猜类型降级。
- min_samples≥3 整数、minimum_weight∈[0.6,1] 采用实际值；超 JS 安全范围的阈值从 canonical 文本保留精确十进制投影，BigInt 资格判断，不改磁盘整数。
- 原始默认参数 SHA 仍为 `76ece312ddbbe687b0703e31e6170f9f6b75af895d4dd718681d1f28464745b9`。SHA 只证明内部一致性，不认证来源。
- 独立只读审查实际完成：`E/independent-review-final.md` 审完整 `84db789..c676ee6`，唯一 P1 为空窗口 HTML 漏模型材料；修复后 `E/independent-review-recheck.md` 复查 `c676ee6..6fe2660`，0 新发现、代码门槛放行。reviewer 未运行测试。
- 首审工具不能取得 committed-range；主代理提供完整 diff 及 18 个无缝分片，补审明确读完全部范围；没有将首轮受限审查冒充完整通过。

## 实际自动验证

最终发布 clean worktree：`build/cp1w`，业务源码 `fc1e13a7bd594f908e206246493fa1d33c7b9156`。

```powershell
# 在 build/cp1w 中执行，未指定 Stage，确为默认全量
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/verify_local.ps1 -EvidenceName cp1-release-final
```

**exit 0；Python 1284 passed / 5 skipped；npm 477 passed / 0 failed / 0 skipped**。PS5.1/7 语法、compile、两 CLI help、独立 outDir 前端 build、desktop-boundaries 均 exit0。权威记录：`build/cp1w/build/acceptance/cp1-release-final/validation.json`；日志 `E/verify-release-final.log`。主树修复后另有完整同数回归 `build/acceptance/cp1-full-20261019-c/validation.json`。

5 项跳过均为本机 file/directory symlink 不可用：library_metadata 286/312、view_preferences 302/326、local_app 267。隔离补取原因 `E/skip-reasons.log` 为 92 passed/5 skipped，不与全量数字叠加。

- 正式数值 oracle：430 round＋206 fsum 逐位一致；补充 3724 条逐位比较失败0。正式 npm 已含这些回归入口，不用 ignored 探针代替正式测试。
- 原 168 合法向量＋2 个实际 API 200 最小合成例全部通过；29 额外参数/门槛/大整数/负零/指数例通过。旧实现 56/170 红灯证据保留；修复数值后剩余7失败也保留。不是模型真实准确率。
- 旧文件→新 API→JS：7 运行的全量/选月 14/14，35 文件字节、原分数及签名不变（`E/old-api-*.json`）。两个旧 gzip oracle 去掉唯一新增 HTTP 材料后，170 例原字段排序 JSON 逐字一致（`E/review-diff/manifest.json`）。
- 四专项合成运行均有九个真实 API endpoint HTTP200；旧/坏材料、错 SHA、错对象、非法参数与已有输入/分数/解释/基期篡改仍拒绝。空窗口实际 API→HTML 材料遗漏前后证据为 `empty-export-before.json` / `empty-export-after.json`。

## 新包身份与同源性

- EXE：`dist/windows-candidate-p1-20261019-fc1e13a-01/ProjectHealthStudio.exe`
- 版本：**0.9.1**；build ID：`plan61-20261019T015821Z-15e2a11e`
- SHA-256：`01e13f2a337a961d4320b31d485c1b3404b5a95d3cba49fffa8c95adb5ea28fd`
- `source_dirty=false`；npm/PyInstaller exit0；合成 VITE marker 未进入 bundle。203 条构建诊断记录在新 build-summary，缺失 hidden imports 仅既有 `pycparser.lextab` / `pycparser.yacctab`，没有称零警告。
- 构建在独立 clean `build/cp1w` 执行 `scripts/build_desktop.ps1 -OutputDirectory dist/windows-candidate-p1-20261019-fc1e13a-01 -WorkDirectory build/pyinstaller-candidate-p1-20261019-fc1e13a-01`；实际命令/退出码见 `E/build-command.json`。
- 发布 EXE、manifest 和 build 目录是 clean worktree 成果的逐字副本，分别放入主树新的 dist/build 直接子目录；不覆盖旧产物。前端及逐文件 SHA：`E/release-identity.json`，实际 bundle 为 `build/pyinstaller-candidate-p1-20261019-fc1e13a-01/frontend-dist`。

## 浏览器与真实 EXE

浏览器子代理 `5a8b317b…` 因 **usage limit** 失败，未换模型、未伪造独立动态验收；用户“继续”后由主代理补验，明确**非独立浏览器 QA**。独立代码审查已另行完成。Browser plugin 不可用，使用已安装 Playwright＋Edge，无新增依赖。

主代理普通 Edge 直接访问**实际 0.9.1 EXE 的 API 和内嵌前端**，正向未注入成果、未伪造 bridge；17 项流程检查通过，另补 390 候选区几何/截图。`E/browser-qa/results.json`、`mobile-check.json`、1440/390-correct/比较/离线截图为证据。

| 合成样例 | 后端保存结果与实际页面/导出 |
| --- | --- |
| PR 9/32 | 子项 28.12，总分66.8 |
| int/float 混合耗时 | 总分79.38；卡片显示按既有一位小数规则为79.4，解释保留79.38 |
| min_samples4 / minimum_weight .75 | 总分75，样本3的合并率/耗时未参与评分，公式显示至少4 |
| min_samples3 / minimum_weight 1 | 总分79.38 |

还验证：原合成四月运行筛成单月后仍保留前三月历史基期与上月解释；不同合法配置分别可读但明确不可直接比较；看板及比较 CSV/HTML 实际浏览器下载；503阻止导出并恢复、声明存在的双404阻止导出、2.4秒迟到响应不覆盖新运行。只有这些负向故障/延迟使用 route 模拟，正向来自真实 API。

无 pageerror、无框架 overlay。控制台有预期可选贡献接口404及故障注入的404/503（记录为17条404、2条503），不声称 console.error 为0。390旧截图滚动位置不正确，保留原图并补 `candidate-390-correct.png`，后者候选区无横向溢出。

- 新 EXE 实际系统文件对话框落盘：四样例各 CSV/HTML，共8份；CSV 18,627–18,808 B，HTML 32,956–33,253 B；实际取消 CSV 保存也通过。文件位于 `E/native-first/`，CSV canonical model SHA 与源 API 一致、period SHA 与导出 evidence 一致（`native-content-results.json`）。
- 两份浏览器 HTML＋四份原生 HTML，6份均以 `file://` 离线重开，外部请求0。
- 实际原生保存 ZIP **73,515 B**，格式3，11运行/55 payload文件；候选文件未写入 signature_material。新短目标 `build/acceptance/cp1r` 预览/确认恢复为新增11、失败0，55/55 SHA一致；四专项候选在恢复后及显式同根重开后均可读，原合成候选4/4也可读。
- 未操作/修复 P2 的空闲取消预览。空目标首次工作区门禁禁用，刷新最新状态后允许恢复，未绕过门禁。旧驱动日志的“seven”沿用了旧标签，实际断言、预览和恢复结果均为11，后续驱动标签已更正。
- 驱动首轮对卡片精度/规则文字的猜测断言失败，已据实际解释修正；失败日志保留，不当作业务修复。恢复进程 owner 包装器因人工间隔触发1800秒等待超时，但没有强制结束 EXE；之后 OS 句柄监视实际捕获父/GUI均0，不伪造缺失的包装器 exit.json。

## 口径、保护与收尾

| 样本组 | 运行 | 月次 | 可评分月 |
| --- | ---: | ---: | ---: |
| 原真实只读副本 | 6 | 28 | 3 |
| 原明确合成 example/project | 1 | 4 | 4 |
| 旧兼容组小计 | 7 | 32 | 7 |
| 本轮四专项合成 | 4 | 4 | 4 |
| 原生工作区合计 | 11 | 36 | 11 |

这些只是描述性样本计数，不是准确率。旧报告统计段落未改，避免顺带修 P2。

`E/protection-after.json`：111项保护全部SHA一致，包含旧包、旧前端、来源副本、旧报告与 ArchivePanel。新/恢复工作区各55文件均无读取改写。三次原生会话的父进程/GUI实际OS句柄均 **0/0**；18781–18788及预留18931/18932共10端口独占bind后释放。证据 `native-*/process-exits.json`、`shutdown-protection.json`。普通浏览器使用正常 browser.close，不声称取得其OS退出码。

显式 `--project-root` 同输入重开已验；**无参数路径记忆未验证**。长路径、私有/自建平台、真实准确性/平台校准均不作本轮新增通过项。四项P2未修。用户既有 `docs/plans/next_iteration_scope.md` M5/M6勾选仍保留未提交；最终文档HEAD见 Git，业务冻结源码和包身份始终以上述 fc1e13a 为准。
