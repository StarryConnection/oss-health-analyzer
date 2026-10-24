# 0.10.1 数值修复桌面交付验收（2026-10-24）

## 当前结论

**D0–D4本轮限定交付完成；D4独立最终证据复核OK with notes / No issues found。** 用户批准[计划](../plans/project_optimization_delivery_2026-10-24.md)的默认D0–D4及推荐0.10.1；Q1/P1/R1未选入。当前没有产品算法/前端功能补丁，只有四处产品版本变更。工程稳健性不等于真实健康度准确率提升，默认模型、权重、阈值及模型ID不变。

## 1. 基线、冻结与新包

- 开工 `master/a75454562d0cc64d0112ba2df80ca9bf347f3fc8`，暂存空；19条既有worktree（含主树）保留，用户两旧计划不修改/暂存。
- 四文件版本准备提交F：`69da7a25196c5984f50114564100cb6496638ff4`，包含既有数值修复`4e18ce6`。主代理单写产品与管理记录，reviewer只读、浏览器worker仅写新证据目录。
- 新clean detached构建树：`build/od101-1024-wt`；主树保留用户dirty。已安装`frontend/node_modules`逐普通文件独立复制、核SHA，未安装依赖/联网，不复制`.env/.npmrc`。
- 最终交付位置：[ProjectHealthStudio.exe](../../dist/windows-numeric-0101-20261024-od101/ProjectHealthStudio.exe)，**17,609,856 bytes**。
- SHA256：`4d3849475a30a91ae6f6a9b68a22740fe7496c3bd137efe6d6cbde9ebdc47604`。
- Build ID：`plan61-20261024T100923Z-0ac51432`；Python/npm/lock/PE资源/运行时均0.10.1；sidecar来源F、dirty=false、EXE摘要一致。构建树包与交付副本逐字节相同，D3只使用交付位置EXE。后续纯文档提交不重写包身份。
- Python3.12.10、Node24.15.0、npm11.12.1、PyInstaller6.22.3、pywebview6.2.1、pythonnet3.2.0；PowerShell5.1.26100.9444和7.6.7。
- 证据根E：`build/acceptance/optimization-delivery-20261024-1805-od101/`。本地包、夹具及日志被Git忽略，不随源码克隆自动获得。

## 2. 自动与静态审查（分别计）

| 检查 | 本轮实际结果与证据 |
| --- | --- |
| 定向评分/候选/解释/平台与47项数值回归 | **80 passed / 2既有warnings**，`E/logs/d1-targeted-r2.log`；不是照抄旧98项范围 |
| 现有默认本地完整入口 | **Python1570 passed / 6 skipped；frontend515 passed / 0 skipped**；compile、CLI、PS双引擎语法、独立生产前端、桌面边界均exit0，`build/acceptance/od101-full-20261024-1812/validation.json` |
| 冻结F完整Python及原始日志 | 从clean独立树另跑，**1570 passed / 6 skipped / 2 warnings，125.49秒，退出0**；`E/logs/d1-frozen-python-full.log`与`E/reports/d1-frozen-python-full.json`，不以入口摘要替代skip/warning细节 |
| 额外CLI help | health_cli、platform_validation_cli均exit0，隔离cwd与全局Python，不使用外层缺dotenv的venv |
| 旧保存兼容 | 获准Flask/FastAPI聚合副本，六文档、90月模型记录严格校验，除generated_at外所有字段重建相同；`E/reports/d1-compatibility.json`。不重采/写回/重评AI效度 |
| D1独立只读审查 | `26c74359-48f4-42e9-892b-283340e8dfc7`，**Merge verdict: OK / No issues found**；只审四版本diff及传递链，未运行动态测试；`E/reports/d1-independent-review.md` |
| D4独立证据复核 | `50a47430-907d-4ae1-8ab6-aca595301179`，**OK with notes / No issues found**；独立读取最终包身份、原测试/视觉/原生/保护证据与限制，未重跑动态测试。`E/reports/d4-independent-review.md`；不以D1审查替代 |

六个权限skip仍对应desktop_library_metadata两项、desktop_view_preferences两项、local_app一项、quality_driver一项Windows symlink条件；junction与symlink权限覆盖分别保留，不提权、不删断言。两既有依赖弃用为Starlette/httpx及AnyIO；Vite大chunk提示未作为预授权性能优化理由。

## 3. 构建与资产身份

现有`scripts/build_desktop.ps1`以显式新`dist/windows-numeric-0101-20261024-od101`、`build/pyinstaller-numeric-0101-20261024-od101`直接子目录构建。npm/PyInstaller退出0，合成VITE隔离标记未进入资源，未覆盖主树`frontend/dist`或旧包。

- staging index：SHA `6db22dea251bca370aac7a8c9a1e5388a99c9196a26fe0b028777952ed44db2d`。
- JS `index-2beSyyFc.js`：1,627,988 bytes，SHA `1a8019011d260377a4e09753f52bd9bde8d2ca6ea536671b95e70fe402854886`。
- CSS `index-DBiYK6wz.css`：98,581 bytes，SHA `65e82af948fb0c5bcdac847886fddb6b74237c487e8f912a411ccaeef94313e2`。
- 原生和独立浏览器已逐项核同源JS/CSS响应与staging字节相同；index运行时注入会话meta，不能要求含随机值HTML与staging原样同SHA。重开后还须核相同新资产。

本次warning文件203非空行/191条模块记录，不能仅凭与旧计数相同放行。逐行差异为pwd/posix导入者顺序及CLR动态`Microsoft`→`Microsoft.Win32`报告变化；实际Windows WebView2已运行。Unix/其他GUI/可选打包路径分类、无新增project_health/fractions/decimal缺失记录见`E/reports/d2-warning-audit.json`。完整日志有`pycparser.lextab`、`pycparser.yacctab`、`tzdata`三项hidden-import警告；sidecar的warn-file派生列表仅含前两项，保留原sidecar并明确此差异，不伪造全警告清单。巨大PR包内实际API/解释成功还验证了Fraction依赖可达，不以exit0代替。

## 4. 浏览器与原生的实际范围

### 独立浏览器

Browser插件/skill未提供，MCP搜索无工具；记录`Browser plugin not available`后使用已装Playwright SDK和系统Edge155（Chromium）。没有自动安装、没有把文件存在视为可运行；实际启动headless Edge并加载最终EXE的`http://127.0.0.1:3208`。

独立worker `a9151eee-9274-406a-9a77-01d18649633a`的原始材料在`E/browser/`，最终归纳`E/reports/d3-independent-browser.md`。补验普通Flask candidate展开、15月解释和CSV/HTML分数逐项核对通过，HTML离线重开通过；原始极值BLOCK及首轮result不覆盖。已完成场景包括身份/精确资源、两公开15月副本、默认双模型/候选默认隐藏、三月筛选、四份冻结CSV/HTML和HTML离线file重开、迟到GET与快速切仓/月、实际可选404与注入坏200区别、明确503注入并撤销后真实恢复、1440及390×844明暗、解释/诊断表局部横滚与键盘。截图实际查看，console/network错误及取消分类，不能写“无请求错误”。

**401位PR合成输入限制：** 包内candidate健康度与解释HTTP200、分数有限且相等；前端JS不能可靠表示任意大整数，完整性校验拒绝，显示“候选成果读取或校验失败”并阻止其展示/导出。保留独立原失败，不称极端输入全前端通过。这属于计划§6已保留的可表示性/失败关闭边界；独立补验普通Flask candidate解释/15月分数及导出已通过，未复现普通输入缺陷。不据极值失败擅扩前端数值契约；未单独定位前端触发拒绝的精确字段，不宣称大整数GUI支持。

### 主代理最终EXE原生（非独立视觉）

使用独立A/B工作区、appdata和loopback/CDP端口；仅获准公开普通文件副本及明确标记合成输入，无采集/真实偏好。

- `E/native/native-results.json`：真实系统另存为活动诊断CSV/HTML与两格式取消、看板CSV/HTML；原文件分别与冻结生成/真实桥接透传捕获的UTF-8内容逐字节相同，API0.10.1/JS/CSS/巨大PR健康度与解释有限同分通过。透传包装不模拟结果，仍调用原桥及系统对话框。
- `E/native/extra-results-r2.json`：先冻结3月CSV，再在系统对话框打开时切12月，实际保存仍为原3月内容；目标文件以本轮句柄拒绝DELETE/替换，确认覆盖后应用报告保存失败，哨兵字节不变且`.project-health-report-*`临时文件清理。
- `E/empty/empty-check-r2.json`：独立同包空工作区中性空态，两导航进入真实页面，不创建采集任务。`E/empty/import-archive-results-r3.json`：真实目录选择并导入3运行，原生ZIP保存后真实打开同ZIP预览/恢复，全部3项unchanged，无冲突/失败；只验证本轮合法v1及candidate往返，不外推归档所有历史/异常组合。
- 实际选择B、原生确认切换并重开；旧A bootloader/GUI持OS句柄实测0/0，按新创建时间、完整EXE路径/命令行/父子链登记产品启动的新实例。B核6运行/43月，正常关闭后用**空argv、默认8766**及相同隔离appdata重开，实际受保护workspace接口确认B，FastAPI原三月视图与完整诊断冻结内容相同，重开JS/CSS仍同字节。证据：`E/switched/switch-identity.json`、`E/reopen-r2/reopen-results.json`前三项checks（原组合脚本其后因离线文案断言失败，原status未改）；HTML用独立`E/reopen-r2/offline-results.json`补验通过。
- B的合法synthetic-unknown-source/partial-window/zero-available-weight三夹具已在实际包内完成三模型health/解释18次HTTP200、候选可读解释与六份真实原生CSV/HTML。零可用权重的baseline/calibrated为null/unknown，未知来源candidate全null，部分月份窗口仅首月candidate为null；旧baseline未知来源保留原分数而不擅改契约。标准库csv逐行对照实际包API，9组模型×夹具分数一致，0计数保留、null分数/时长为空、不可用有效权重不伪造0。此partial为**月份窗口部分覆盖，不是部分采集全场景**。`E/reports/d3-final-matrix.json`与`E/switched/contracts-results.json`保存结果。
- 5轮原生实例（空B、A、产品切换B、首个错误隔离profile空argv、修正profile空argv）均有bootloader/GUI真实OS退出0/0；3208/3209/63634/63635/8766/7799/47186最终逐一独占bind并立即释放。旧A首次观察器等待到期记录保留，最终采用激活切换前重新持有的OS句柄记录，不用进程消失推exit0。

## 5. 首次失败与边界

所有原记录保留，新轮使用新文件/目录，不覆盖失败：

- 初次AGENTS文件名搜索过宽，触及归档ACL拒绝并超时；未读取其内容/更改权限，后续限定仓库路径。一次内联Python转义失败在读文件前终止。
- lock版本编辑因非唯一匹配被工具拒绝，无部分修改；扩大必要上下文后精确修改。
- D1辅助脚本首轮未将源码加入自身sys.path，兼容阶段导入失败；子进程测试与CLI已过。修正仅ignored验收脚本，扩大正确文件名单并新basetemp跑80项；未改产品或放宽断言。
- 解析PowerShell5.1 Tee日志误按UTF-8导致警告断言失败，按实际UTF-16 BOM读取后得到三项警告；原日志不改。
- 原生首次补验在过滤变化后等待旧panel“已保存”提示超时，实际新CSV已落盘；过滤使旧提示失效，第二轮改用新路径逐字节核原冻结内容，不改产品。
- 空窗CDP抢在WebView页面出现前连接、将实际“新增仓库分析”标题误写为“新增分析”、目录选择只导航未二次选当前目录、导入成功后未等资料卡异步刷新等均是验收编排错误，原日志保留；修正读取真实UI/源码并保留新结果，非产品补丁。
- 首次空argv包装器只替换appdata父表达式，漏替换LOCALAPPDATA/APPDATA完整子路径，导致本轮新profile启动为空；正常关闭后在新`reopen-r2`目录修正，仅复用本轮A的隔离profile，实际恢复B/三月视图。其后将dashboard HTML限定文案误期待为“未验证”（实际为“未完成真实校准”）导致组合脚本失败；前三项重开checks实际已过。重复原生截图一次超时后不无限重试，保留该失败，使用已落盘并实看的原生重开图；独立headless offline脚本按实际文案另验两原生保存HTML成功。所有raw failed状态不改成passed，最终矩阵按实际子检查组合，不称失败脚本整轮通过。
- 大整数前端完整性拒绝单列为真实可表示性限制，不与以上脚本错误混淆。

## 6. 保护、资源与未验证

历史208项索引只作为保护索引：按当前禁读边界排除24项raw/processed，不遍历敏感目录、不读真实.env/凭据/私人标注/真实偏好；其余184项初验不变。用户`next_iteration_scope.md`/`new_task_scope.md`摘要与计划一致，既有19工作树/旧包/AI原票及研究材料均不清理；本轮新worktree与构建目录保留。最终after于18:37核184项不变、10份获准来源/A/B副本同字节，19旧worktree保留加1新树共20；包摘要不变。`E/reports/protection-final.json`及`E/reports/d3-final-matrix.json`记录最终保护和资源释放，所有本轮业务实例已正常关闭。

未选Q1/P1/R1；不调参/评分AI/重采、不扩大名单，不操作数据库/Docker/Hive/Spark/系统权限或远程发布。没有真实效度/跨引擎/私有自建/OS物理断网的新增结论。HTML离线为Playwright offline/file context，不是OS断网；浏览器下载不替代原生保存。

最终文档白名单为README、Windows指南、根三记录、本报告及批准计划共7份；版本准备与文档分主题提交，用户两旧计划不纳入。新增链接/UTF-8/限定敏感特征检查与`git diff --check`通过；最终文档提交号在Git历史及E/reports交付收据记录，包来源始终是F，不改sidecar。

## 7. 执行入口（本轮绑定，不盲重跑已有目标）

```powershell
# 版本前置完整入口，输出目录当时尚不存在
powershell -NoProfile -File scripts/verify_local.ps1 -EvidenceName od101-full-20261024-1812
# frozen worktree中显式全新直接子目录；同名已经存在，不可原样重跑覆盖
powershell -NoProfile -File build/od101-1024-wt/scripts/build_desktop.ps1 `
  -OutputDirectory dist/windows-numeric-0101-20261024-od101 `
  -WorkDirectory build/pyinstaller-numeric-0101-20261024-od101
```

E/work下`preflight.py`、`check_d1.py`、`full_frozen.py`、`build_d2.py`、`setup_d3.py`、`audit_d2.py`及E/native、E/empty内脚本保留实际命令/输入/路径；不是通用启动脚本，下一轮必须新目录/端口/身份，不能对已有失败/成果重跑覆盖。
