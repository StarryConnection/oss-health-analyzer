# 提交时间口径视觉、浏览器与原生续验（2026-10-17）

## 范围与当前结论

后续用户已明确限定：软件本轮真实联网验证结论仅限四个已测公开仓库；私有／自建等场景记为**未具备条件，未验证**，不是本轮必须补采的待办。视觉/浏览器/原生相应范围已执行完成。本报告“两项P2”是当轮实际发现；后续只读源码/逻辑复核新增合法Release复合时间字段被拒绝，当前共三项P2见[范围与剩余问题](public_scope_remaining_issues_2026-10-17.md)，不冒充本报告原生再次操作。

用户本轮明确要求“开始视觉、浏览器和原生验收”，恢复[前轮记录](commit_time_window_acceptance_2026-10-17.md)中暂停的这一范围。本轮从 clean `b01bd0d15cee1d45205bcf925351a4aed923e4f0` 开始；仅验收、独立构建和记录，不修改业务源码、不重新联网采集、不重算历史分数。

新四仓与旧 GitLab 两仓的真实 curated 成果复制到各自隔离工作区；原生工作区共 6 次运行、24 文件，逐字节一致。不复制 raw、环境文件、凭据或真实任务，不把这些成果副本当作新采集结果。浏览器和原生保存分别提供证据，截图均实际审阅。

**本轮结论：浏览器12项检查、原生10项明确检查通过；发现两项 P2 来源/覆盖说明问题，未修改业务源码修复，完整产品验收未判通过。** 四仓身份质量限制、`partial_failure`、迁移模型未校准，以及私有/自建样本缺失仍按前轮结论保留。最终汇总由主代理独立核对，见 `final-review.json`；不以子代理的通过结论代替复核。

## 实际发现

1. **P2：身份不足被逐月文案误称为采集不足。** 新 Hutool 等页面同屏列出五资源“采集完整”，逐月却提示“来源采集未完成，此月份可能缺少部分记录”。`analytics/coverage.py` 将 `actor_identity` 非 complete 置为 partial，再统一添加 `source_incomplete`；`frontend/src/workspace.js` 将其解释成采集缺量。部分覆盖限制本身仍应保留，但原因说明需要区分身份质量与采集完整性。证据：`browser/screenshots/dashboard-desktop.png`，原生首屏/表格也有同样文本。
2. **P2：比较页来源校验不接纳合法身份状态 unavailable。** 两个新 Gitee 运行均明确为 `committed_at`，但来源口径显示未知。`frontend/src/comparison.js` 的 `sourceBasis` 身份状态白名单只允许 complete/incomplete/unknown，后端合法 unavailable 被整体降为未知来源。该项影响来源说明和可比性判断；修正枚举后仍须遵守覆盖、来源、模型参数和组件限制，不能承诺这两个样本可以排名。证据：`browser/screenshots/comparison-new-new-basis.png`。

第二项的“来源口径未知”与“Commit 时间口径未知”不同。已知提交时间的原始审查快照导出，并不等于未知时间门禁失效；不能据此报告为绕过。浏览器实际新旧混合和未知时间注入均已显示整份比较被阻止、冻结导出禁用。本轮记录缺陷，未修改产品代码或弱化限制。

## 新 EXE 身份与构建

| 项目 | 实际值 |
| --- | --- |
| 源码 | `b01bd0d15cee1d45205bcf925351a4aed923e4f0`，clean，source_dirty=false |
| 版本 | 0.8.0 |
| build ID | `plan61-20261017T064922Z-e41e440a`（现有脚本历史前缀，未改写） |
| EXE | `dist/windows-timebasis-ui-20261017-r2/ProjectHealthStudio.exe` |
| 大小 | 18,561,987 bytes |
| SHA-256 | `e51a1dd7980eb7e5de9549efa699a0900a369de6b9c701787360b14856cd3653` |
| npm / PyInstaller / 包装脚本 | 均 exit 0；sidecar 身份和 EXE 哈希相符 |

沿用 `scripts/build_desktop.ps1`，新中间目录 `build/pyinstaller-timebasis-ui-20261017-r2/`，没有覆盖旧 EXE 或 `frontend/dist`。新构建三份前端文件与前轮独立 `frontend-build01/dist` 的相对路径及哈希完全相同，记录在 `frontend-resource-identity.json`。

首轮受限构建在 Node realpath 源码目录时报 EPERM，exit 1，未运行 PyInstaller；首轮 `package/` 与 `build/pyinstaller-timebasis-ui-20261017/` 保留。经正常权限审核后换新 r2 目录构建。Vite 仍提示约 1.55 MB chunk，PyInstaller 汇总 `pycparser.lextab`、`pycparser.yacctab` 缺失导入警告；构建成功不等于性能优化或全部依赖路径都已覆盖。

## 浏览器验收

Browser 插件/skill 未列出，按前端验收技能使用已安装 Playwright 与系统 Edge。地址为 `http://127.0.0.1:18765/`，独立 cwd/workspace，加载前轮保留的受支持前端。桌面基准视口 1440 × 1000。

工作区有六次输入运行，以下结论限于实际交互路径，不表示逐仓、逐运行和全部导出组合均已遍历。源码服务首启因验收脚本的 dist 相对路径多退一级而被拒绝，`service-first-start.log` 保留；改用准确绝对路径后启动，不将该脚本错误算作产品失败。

- 新 Gitee 看板实际渲染，新口径和质量限制可见，无框架错误覆盖层。
- 两个新 Gitee 运行实际比较、冻结审查 CSV/HTML；Commit 时间均已知，来源/组件受限时仍不直接排名。
- 同一 GitLab Runner 的新 `20261016T181555018599Z` 与旧 `20261016T022219370033Z` 混选，页面明确阻止整份直接比较，冻结导出 disabled。
- 浏览器 route 仅对 API 响应删除新 GitLab 的 `commit_time_basis`（summary/health/explanation 共六处），coverage 保留原生 committed_at，未知时间标签、整份比较拦截及导出禁用均可见。注入未修改磁盘成果或源码。
- 同样的未知标记注入在看板显示明确警告，整组指标/模型/明细不展示，单项 CSV 与 HTML 均禁用。
- 最终复核发现首轮第12项内部冲突未独立执行，因此追加单项补验：只把新运行响应内五处 `commit_time_basis` 改为合法旧值，保留原生 committed_date/新查询语义。看板显示“口径不一致（来源成果声明互相矛盾）”，整组指标/模型不展示、CSV/HTML 禁用；比较和冻结导出同样被阻止。独立 `dashboard-injected-conflicting-basis*.png` 与 `comparison-injected-conflicting-basis*.png` 截图经主代理复核。未重跑其余11项、未改落盘数据。
- 390 × 844 看板与比较页实际审阅，页面和 body 宽度均 390；导航在局部容器横滚（scrollWidth 436/clientWidth 318），滚动后可点击“运行比较”并进入正确页面。主代理复核窄屏截图；不把局部导航横滚误报为整页溢出。
- 一次性 `/metrics` 503 注入时错误提示与重试可见，点击重试后真实接口 200、错误消失并恢复 committed_at 标签与实际数据；独立 `*-r2.png` 错误/恢复截图经主代理复核。先前持续摘要 503 的测试桩未解除，不能当作产品恢复失败；同名早期截图在重试中被覆盖、无法从文件恢复，此证据缺口明确保留，不能宣称所有首轮图片完整留存。
- 原生实际保存的 `native/exports/hutool-new.html` 经浏览器 file:// 重开，标题、run ID、2026-09、可读提交时间标签与 Commit=51 可见。宽视口 1440 × 1000 首屏图由主代理复核；390 × 22674 全页图保留但工具缩放后不可读，不作为主视觉证据。未请求外网资源。
- 快速切换、注入细节、快照及服务收尾的具体记录见 `browser/browser-results.json`；首轮11通过/1未执行，内部冲突补验通过后最终12通过/0失败/0未执行，17张索引截图均存在。这里的检查计数与下述两项独立P2发现分别记录，不能互相抵消。

| 浏览器基本检查 | 结果 |
| --- | --- |
| 页面身份 | 正确 loopback 地址与看板标题；原生保存 HTML 的 file:// 重开标题单独核对 |
| 非空页面 | 真实运行、来源标签、覆盖信息和明细存在；未知/冲突时按契约隐藏指标 |
| 框架错误覆盖层 | 已审阅页面中未见 |
| Console | 预期可选404与注入503单列，详见下段；不宣称零错误 |
| 截图 | worker实际审阅；主代理独立复核桌面、窄屏、混合/未知/冲突、恢复、HTML重开等核心画面 |
| 交互 | 选择、比较、冻结/保存、门禁、导航、重试均有状态变化证据 |

首轮主页面原始 Console 共 18 条 error：14 条是缺失的可选 contributor-structure 扩展返回 404，页面明确回退为“该运行没有生成贡献结构扩展”；4 条来自浏览器注入 503。其他 error=0，首轮主页面 warning=0。Edge 自带下载页另有预加载样式 warning，单独保存，不归入业务页面告警；不能把本轮写成 Console 完全无错误。内部冲突补验日志单独记录，不与首轮计数混合。

第一轮浏览器 session 已关闭，源码服务经 Ctrl+C 停止，**实际 exit 1**；PID 26644 已退出，18765 无监听、SO_EXCLUSIVEADDRUSE 排他绑定释放成功且 TCP 连接失败。该受控停止码不改记成自然 exit 0；CLI 的关闭结果也不冒充浏览器 OS 进程退出码。

内部冲突补验 session 也已关闭：服务 PID 29620 受控 Ctrl+C 后实际 exit 1；浏览器关闭命令 exit 0，先前观察到的浏览器进程已消失，但浏览器 OS 退出码仍为 unknown。补验独立收尾见 `service-shutdown-conflict-recheck.json`。主代理最后再次独占绑定并释放 18765、19876，且精确新EXE路径无剩余进程；没有保留本轮业务实例。子代理在证据落盘后触及额度限制，后续最终复核由主代理完成，未自动购买或重置额度。

## 原生实际操作

运行参数为 `--project-root <本轮 native/workspace> --port 19876`；LOCALAPPDATA/APPDATA 指向本轮 `native/appdata/`。默认 pywebview 原生窗口，无浏览器桥接模拟。主代理使用 Computer Use 的官方 `@oai/sky` 操作窗口，截图留存在 `native/screenshots/`。

| 检查 | 结果与证据 |
| --- | --- |
| 同源新包首屏、新提交时间标签 | 通过；`02-activated-0.png` |
| CSV 系统保存窗口取消 | 通过；Escape 后“已取消保存”，`08-cancelled-0.png` |
| CSV 实际保存 | 通过；`exports/hutool-new.csv`，21,327 bytes，`11-csv-saved-0.png` |
| HTML 实际保存 | 通过；`exports/hutool-new.html`，37,032 bytes，`13-html-saved-0.png` |
| 导出内容 | CSV 单行精确字段 `committed_at`、Commit=51、2026-09，HTML 含可读提交时间标签；正确 run ID，未残留报告临时文件 |
| 真实旧运行标签 | 通过；作者时间优先/缺失回退提交时间，`15-legacy-basis-0.png` |
| 正常关闭、重开恢复 | 通过；恢复旧 GitLab Runner 选择与旧标签，`16-reopened-0.png` |
| 正常退出码 | 7924/4888、36620/36460 两组父子均自然 exit 0；wrapper 与独立固定 OS 句柄观察器一致 |
| 端口释放 | 两次关闭后 19876 均以 SO_EXCLUSIVEADDRUSE 独占 bind 后 release 成功 |
| 原生来源与副本完整性 | 24 个来源文件和 24 个副本均与复制前哈希一致 |

原生截图约 1268 × 757，不将它作为窄屏证明。仅针对新 Hutool 看板实际保存 CSV/HTML；未覆盖每仓、比较导出的全部原生保存组合、工作区切换/导入/备份恢复、锁定目标失败等更广桌面回归。

首次在受限环境启动父 11760/子 300 存活但无窗口/服务响应，实时核对精确路径、命令行、创建时间及父子关系后仅清理本轮实例，父子均 -1，明确记录 forced_cleanup；不能算自然退出。经正常权限重启后的两轮均正常。`01-initial-0.png` 被前景窗口遮挡，已排除出产品视觉通过证据；原生坐标/陈旧 AX 失败和中间滚动状态也保留，不据此推断产品白屏或导出失败。

## 证据与保护收尾

证据根为 `build/acceptance/timebasis-ui-20261017/`，保持 Git 忽略：

- `task_plan.md`、`progress.md`、`findings.md`：隔离计划与过程。
- `package-r2/`、`build/pyinstaller-timebasis-ui-20261017-r2/`：构建完整日志、环境、summary 和实际退出码。
- `browser/`：真实浏览器截图、下载、控制台/请求分类与最终矩阵。
- `native/native-results.json`、`native/native-export-verification.json`、`native/native-integrity-after.json`：原生明确检查、精确导出核验、来源/副本及端口核验。
- `native/logs/`：各次启动、固定句柄退出码、初始受限失败与强制清理记录。
- `protection/`：1282 文件基线及 after；0 变化、0 跳过、0 删除、0 非预期新增，宿主偏好根存在状态与文件均不变。仅新增明确允许的 r2 EXE 和身份清单两文件；验收输出位于独立 ignored 目录。
- `final-review.json`：主代理最终重核1282保护文件、24来源及两组24副本（共72项）均无变化，EXE哈希仍与sidecar相符；17张浏览器索引图齐全，双端口最终释放通过，两项P2经代码与画面确认仍未修。

本轮没有修改业务源码，历史全量 1187/235 等计数属于前轮自动验证，不冒充本轮重跑。当前验收检查按各自实际执行记录给结论；身份限制及迁移模型未校准仍保留，私有／自建等场景明确为未具备条件，未验证，不外推至本轮四个已测公开仓库的软件验证结论。
