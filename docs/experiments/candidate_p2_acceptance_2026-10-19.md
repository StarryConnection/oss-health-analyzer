# 候选模型四项 P2 修复与验收（2026-10-19）

> 后续已交付包含本轮修复的0.9.2新EXE，并补恢复中取消/受控TTL/比较导出/Edge+Chrome及原生无参数记忆验收，见[新包交付报告](candidate_p2_delivery_2026-10-19.md)。下文“未新包/未原生/仅自动覆盖”为本轮源码修复收口时的历史状态，未倒改旧命令或包身份。

## 结论与范围

按[交接](../plans/candidate_p2_handoff_2026-10-19.md)和[实施记录](../plans/candidate_p2_remediation_2026-10-19.md)处理四项 P2。四项修复完成，自动检查与独立完整差异复查 `Merge verdict: OK`；独立浏览器 P2-4 真实取消/任务门禁/刷新/票据失效检查7/7通过，宽窄截图由worker与主代理均实际审阅。**不将四项修复等同于整体产品或模型有效性全部通过。**

- 起点：master `282cc72`；用户 `docs/plans/next_iteration_scope.md` 的既有勾选保护，不暂存、不提交。
- 证据根：`build/acceptance/cp2-20261019-1722/`；完整默认入口最终证据：`build/acceptance/cp2-final-full-20261019-1740/validation.json`。
- 本轮未打新 EXE、未做原生系统文件选择器/保存对话框验收；旧 0.9.1 包保持原样，**不包含本轮 P2 修复**。原生 P1 已验的历史状态仍见 [P1报告](candidate_p1_acceptance_2026-10-19.md)，不倒改历史。
- 不重采、不重算旧结果、不访问 .env/raw/processed/私人标注；不修改参数、旧分数/签名、比较资格或来源门槛。candidate/provisional/unvalidated、MySQL501、归档1/2/3及8MiB边界保持。

## 修复与提交

| 项目 | 变更 | 提交 |
| --- | --- | --- |
| P2-1 | 比较单元格保留原分数对象，新增从已验证同运行同月解释提取的 componentDetails；页面和导出读取实际有效权重/贡献，缺失仍null | `bfd7aee` |
| P2-2 | 候选schema逐运行冻结可信flag，失败项无flag为not_generated、true为not_read；CSV/HTML与校验一致，不丢失败项、不降级schema | `47ad224` |
| P2-2复查补丁 | 成功项同样核对flag与候选快照存在性；冻结校验拒绝flag/presence矛盾，补正反例与篡改回归 | `8c7926f` |
| P2-3 | 旧验收报告真实6/28/3、旧合成1/4/4、旧合计7/32/7；专项4/4/4与总11/36/11另列，仅纠正文档 | `728d653` |
| P2-4 | 取消按钮使用明确布尔表达式；保留恢复中取消，其他busy/cancelling禁用；新增正式模板渲染矩阵并加入npm入口 | `a1856ff` |

P2-1 的 min4/.75 合成回归：活动权重 `0.533333`、贡献 `40`；协作 `0.466667`、贡献 `35`；响应不可用时权重/贡献均null。不同参数仍不可直接比较、不可排名。冻结后修改原解释或比较对象不影响CSV/HTML。

## 实际自动检查

| 命令/入口 | 实际结果 |
| --- | --- |
| `cd frontend; node --test test/candidateExport.test.mjs test/candidateParameters.test.mjs test/comparison.test.mjs test/comparisonExport.test.mjs` | P2-1定向47通过/0skip，exit0 |
| `cd frontend; node --test test/candidateExport.test.mjs test/comparisonApi.test.mjs test/comparisonExport.test.mjs` | P2-2定向36通过/0skip，exit0；最终成功项补丁由全量495覆盖 |
| `cd frontend; node --test test/archivePanel.test.mjs` | 10通过/0skip，exit0；5种busy×2种cancelling |
| Vue编译器+SSR内存红绿复现 | 原idle表达式渲染`disabled`，新表达式无该属性；`p2-4-red-green.log` |
| 隔离cwd，`python -m pytest -c <repo>/pytest.ini <repo>/tests/test_archive_control_api.py <repo>/tests/test_curated_archive_workflow.py <repo>/tests/test_desktop_archive.py <repo>/tests/test_curated_restore.py <repo>/tests/test_candidate_archive.py <repo>/tests/test_contributor_archive_compat.py -q -rs --basetemp=<repo>/build/cp2t` | 86通过，exit0；包括真实取消/票据失效、并发恢复取消、重复使用/过期票据、归档版本与桥接门禁 |
| `cd frontend; npm test`（复查修复后） | 495通过/0skip，exit0，`npm-full-review-fixed2.log` |
| `powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/verify_local.ps1 -EvidenceName cp2-final-full-20261019-1740`（不传Stage，默认全量） | exit0：Python1284通过/5环境skip；前端495通过/0skip；双PS语法、compile、CLI help、生产构建、desktop-boundaries全0 |

环境与首失败保留：定向Python有两条既有依赖弃用警告及一次根pytest cache权限警告（不影响86结果）；最终默认入口以`-p no:cacheprovider`禁用pytest缓存，无该缓存问题。新增成功项矩阵首轮漏传夹具月份窗口，报invalid_success_snapshot；修正测试构造而非放宽校验，原失败`npm-full-review-fixed.log`保留，随后495通过。Vite仅保留既有大chunk警告与独立outDir提示，未覆盖原frontend/dist。5个Python skip仍为Windows符号链接条件限制，未新增skip或改ACL。

工作区任务门禁、刷新/失败重试与迟到响应覆盖由正式workspace.test.js等包含在495项中；不能把SSR按钮属性验证写成真实点击，也不能把后端并发取消测试写成浏览器恢复中点击。

## 独立审查

Luna/max reviewer 首轮发现成功项flag与presence未一致校验，主代理接受并修复；生成完整白名单差异`review-full.diff`（282cc72至全部本轮业务变更，包含新模板测试），复查完整读取后无遗留问题，`Merge verdict: OK`。

证据：`independent-review.md`、`independent-review-final.md`。Reviewer只读、未执行测试或扫描器；自动结果由主代理实际执行，独立浏览器另行记录。

## 独立浏览器动态 QA

- 环境：Browser plugin not available，使用已安装Playwright与Edge155；`http://127.0.0.1:9014/`，1440×1000与390×844。最终业务源码`a1856ff945fbd89f3ee50bfcd50fc19907cf21f0`，复用`frontend-final/`生产构建；JS `index-CYYDK52h.js` SHA256 `f38da557ff29cebec070fd69610fa641e31d5dfc9a0d3688c29c2081d2765bbc`，身份见`frontend-final-identity.json`。
- 流程：本地工作台→数据资料库→选择合成ZIP并预览→核对取消预览无disabled→真实鼠标click→预览消失，显示“恢复预览已取消”。真实取消API返回200/discarded，旧ticket提交返回404/selection_not_found，重复取消200/discarded。
- 任务/刷新：只在隔离JobStore注入明确queued合成任务，不启动runner、不联网。刷新数据后显示等待1/运行0，选择ZIP和确认恢复被禁用，既有预览保留且取消仍可用。
- 选择边界：仅pywebview文件选择函数模拟，ticket由真实runtime.register_archive_source注册，后续走正式受保护归档API，不跳后端校验；**不算原生文件选择器验收**。ZIP与目标均为本轮合成工作区，预览显示内容相同；没有真正提交恢复。恢复进行中取消、TTL过期只由自动测试覆盖，未作浏览器动态检查；P2-1/2/3亦未另做浏览器动态验收。

| 浏览器核对 | 结果 |
| --- | --- |
| 页面身份/非空/无框架overlay | 通过，标题与产品H1正确 |
| 真实点击、后端取消、票据失效、重复取消 | 通过，未强制启用DOM |
| 任务门禁及刷新保留预览 | 通过 |
| 宽窄布局与截图 | 通过，documentWidth分别1440/390；两方实际审图，取消可见，无整页横溢出 |
| 控制台 | 0个未捕获pageerror、0个failed request；2条预期404资源消息对应可选contributor-structure缺文件及取消ticket提交拒绝，无其他非预期错误 |
| 资源收尾 | 服务正常exit0；worker及主代理分别确认9014独占bind后释放 |

命令：`node --check .../qa_browser.mjs`、`python -m py_compile .../qa_server.py`、`node build/acceptance/cp2-20261019-1722/browser-qa/qa_browser.mjs`。最终7/7通过，证据`browser-qa/qa_results_final.json`、`server_final.log`、`independent-browser-qa.md`。

早期harness导航定位、session-meta和断言编排失败均保留（`qa_results_navigation_failed.json`、`qa_results_round2/3/4.json`、`qa_results_preflight_regex_failed.json`及日志），不当作产品缺陷或抹去首失败。worker把普通Windows NUL路径误识别为设备；主代理核对其`where.exe python 2>NUL`重定向命令及扩展路径，确认是本轮新建0字节常规文件后仅清理该自有产物；见`qa-artifact-cleanup.json`，未改权限或系统设备。

截图（相对证据根）：`browser-qa/wide_idle_preview_final_1440x1000.png`、`browser-qa/narrow_task_gate_final_390x844.png`。

## 保护与未验项

开工111项SHA与P1末次一致；收尾**109项未变、2项明确授权目标变更**（旧验收报告与ArchivePanel.vue），没有非预期变化。P1旧清单恰含这两个待修文件，不能将其声称111项全同；数据、旧EXE与原frontend/dist均未变。见`protection-before.json`、`protection-after.json`、`protection-summary.json`。用户既存勾选文件逐字节未变，不暂存/提交。

未做新EXE/原生验收、真实联网采集、跨浏览器与真实模型校准；上述未验不能据本轮自动或浏览器通过外推。历史用户成果、旧包与原前端资源继续保留。
