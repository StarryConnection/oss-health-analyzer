# 软件增强首轮验收：计划62–64 / 70

实施始于2026-10-08，续接与交付核验完成于2026-10-11。仓库为 `D:\作业\毕设\项目`，开工基线为clean `master / 77bedd7`。用户已授权使用 `gpt-6-luna / max` 子代理。

## 1. 结论与范围

默认首轮62、63、64的实现、兼容回归、真实浏览器及新EXE操作通过；70首轮集成交付完成，以下保留具体限制。65–69仍待实施。本轮没有执行GitHub真实采集、数据库/Hive/Spark在线验收、模型重新标定、旧实验重算或论文修改。

| 计划 | 实现 | 自动验证 | 浏览器 | 原生EXE | 本轮联网 |
| --- | --- | --- | --- | --- | --- |
| 62 来源覆盖与统计限制 | 完成 | 通过 | 通过 | 通过 | 未执行真实采集 |
| 63 逐月评分解释 | 完成 | 通过 | 通过 | 通过 | 不适用 |
| 64 CSV / 离线可打印HTML | 完成 | 通过 | 通过 | 保存、取消、失败、重开通过 | 离线报告无外联 |
| 70 首轮集成与交付 | 完成 | 通过 | 通过 | 默认渲染、宽窄与自然退出通过 | 可选在线后端未复验 |
| 65–69 后续路线 | 待实施 | 未执行 | 未执行 | 未执行 | 按后续范围决定 |

所有本轮夹具、工具、截图与日志位于被Git忽略的 [证据目录](../../build/acceptance/enhancement-20261008-01a118ea/)。下文将其简称为 `QA`。保护和验收仅声明实际覆盖的范围。

## 2. 最终包及源码身份

| 项目 | 已核验值 |
| --- | --- |
| 产品版本 / PE版本 | 0.3.0 |
| 最终EXE | `dist/windows-enhancement-20261008-01a118ea-02/ProjectHealthStudio.exe` |
| 源码提交 | `4241af9d5b78c02c2a5b4b22233fb971fe509a6c`，构建时clean |
| build ID | `plan61-20261008T011948Z-34a9c2da`，沿用脚本历史前缀 |
| EXE大小 | 18,220,928 bytes |
| EXE SHA-256 | `0fdca40ffaff00685346815b5b23ed3be3c974fbb88a9f27e0a48862f5853c91` |
| 实际JS | `index-BbqC8Pd1.js`，SHA-256 `3e52848bd9105b4f18b0d90679313e1539e2f351aa8b4a841a7685c8a33a8346` |
| 实际CSS | `index-BXFE7I8h.css`，SHA-256 `f3f737214be4afee63d37a6ddbc2c43009700a63f764179db4f1ce4ac2d63010` |

构建使用 [正式脚本](../../scripts/build_desktop.ps1)，输出与work目录均为新直接子目录，未绕过clean预检：

```powershell
.\scripts\build_desktop.ps1 `
  -OutputDirectory 'dist/windows-enhancement-20261008-01a118ea-02' `
  -WorkDirectory 'build/pyinstaller-enhancement-20261008-01a118ea-02'
```

该命令是已执行记录；目录已经存在，不能在同名目录重跑。构建的npm和PyInstaller实际退出码均为0。Vite仍提示大于500 kB的chunk；PyInstaller保留可选/平台模块warning及`pycparser.lextab`、`pycparser.yacctab`隐藏导入提示，不将构建写成零警告。证据见 [build-summary.json](../../build/pyinstaller-enhancement-20261008-01a118ea-02/build-summary.json)、[构建日志](../../build/acceptance/enhancement-20261008-01a118ea/desktop-build-02.log)及work目录内npm/PyInstaller原始日志。

最终EXE实际服务和重开服务分别核对了身份、5个夹具运行及两份资源哈希，见 [native-api-identity-04.json](../../build/acceptance/enhancement-20261008-01a118ea/native-api-identity-04.json)、[native-api-identity-05.json](../../build/acceptance/enhancement-20261008-01a118ea/native-api-identity-05.json)。后续仅管理/验收文档提交，不改变包内clean4241源码身份。首次候选 `windows-enhancement-20261008-01a118ea` 及所有历史包均保留。

## 3. 功能与兼容核对

62维持summary schema1，增加可选、严格白名单的source-v1对象。只有正常耗尽分页及相应处理成功证据才能支持完整覆盖；旧成果缺来源时为未知。UTC左闭右开窗口与月行存在性分别判断，部分月份、窗口外月份、没有物化行、`null`和数值0分别展示，不按观察到的首末月份推断完整性。资料库按整个请求窗口摘要，看板按当前选择范围计算。

63使用该成果内嵌模型参数与已有健康度helper；不读取当前配置改写历史分数。贡献使用可用分项的有效权重，月差包括分项增加/缺失、权重重分配及舍入差。缺少可重建参数时保留已有分数并解释不可用；缺失provisional标记不自行推断。保留13项指标，其中5项仅作观察、不直接评分。

64以已加载的当前仓库、运行、范围和成组模型快照导出。覆盖/解释读取失败、身份错配、迟到响应均阻止混合导出；缺失模型只有健康度与解释接口成对404时才按缺模型处理。CSV保留核心13指标顺序、0和空值，UTF-8 BOM、CRLF及标准引号转义；文本公式前缀转义与数值负数分别处理。当前双模型样例总计68字段，含参数、输入、贡献、月差与非评分项。

HTML转义动态文字，CSP默认拒绝外部资源，无脚本和外链；采用A4横向、14mm页边、重复表头及长文本换行。桌面路径只来自系统保存框；桥接复核精确loopback来源、格式/文件名、UTF-8内容大小（8MiB）和重启/并发状态。同目录临时文件经flush/fsync后原子替换，失败清理临时文件并保留原目标。没有新增接受任意输出路径的HTTP写接口。

## 4. 自动验证

Python检查从独立空cwd执行，显式设置仓库pytest.ini、测试路径、导入路径、UTF-8及独立临时目录，避免读取真实`.env`。前端使用既有npm环境，没有安装新依赖。

| 实际检查 | 结果 | 原始证据或说明 |
| --- | --- | --- |
| 全量pytest | 620 passed、1 skipped、2 warnings，65.77s，exit0 | [integration-python-02.log](../../build/acceptance/enhancement-20261008-01a118ea/integration-python-02.log) |
| 前端npm test | 62 passed、0 failed，exit0 | [integration-frontend.log](../../build/acceptance/enhancement-20261008-01a118ea/integration-frontend.log) |
| npm生产构建 | exit0；最终空态文案修复后再构建通过 | [最终前端构建日志](../../build/acceptance/enhancement-20261008-01a118ea/frontend-empty-fix-build.log) |
| source-v1定向 / 离线兼容 / API | 92 / 103 / 19通过 | 子代理定向结果；MySQL/Hive/Spark在线不由此证明 |
| 历史评分解释定向 / API集成 | 12 / 26通过 | 含缺分项与贡献变化、非法参数、旧成果兼容 |
| 导出生成定向 | 6通过 | [export-tests-4.log](../../build/acceptance/enhancement-20261008-01a118ea/export-tests-4.log) |
| desktop保存及邻近定向 | 52通过 | [desktop-tests-3.log](../../build/acceptance/enhancement-20261008-01a118ea/desktop-tests-3.log) |
| compileall / CLI help | src、tests、scripts三目录及13条help，共16命令exit0 | [compile-cli.json](../../build/acceptance/enhancement-20261008-01a118ea/compile-cli.json) |
| Windows PowerShell 5.1 / PowerShell 7构建边界 | 两版脚本exit0 | [PS5.1](../../build/acceptance/enhancement-20261008-01a118ea/build-boundaries-ps51.log)、[PS7](../../build/acceptance/enhancement-20261008-01a118ea/build-boundaries-ps7.log) |

唯一skip为本环境目录符号链接不可用（`test_local_app.py:235`）；两项warning为现有Starlette/httpx和anyio弃用。实际junction保护有独立用例，未通过删除断言或扩大skip获得结果。首次全量为618 passed / 2 failed / 1 skipped：两处旧MySQL模拟断言遗漏新增`coverage_status=unknown`，修正契约断言后620通过。首次导出和桌面pytest参数ID失败、GBK子线程warning及相应修正日志均保留；UTF-8环境修正没有改产品行为。

## 5. 浏览器实际交互

Browser插件未列出，按前端测试技能的regular Playwright分支使用已有Edge。最终轮访问clean4241源码服务与同源生产资源，19场景通过、0失败；10张截图实际审阅。见 [results.json](../../build/acceptance/enhancement-20261008-01a118ea/browser-qa/results-02/2026-10-08T01-21-38-416Z/results.json)、[截图审阅](../../build/acceptance/enhancement-20261008-01a118ea/browser-qa/results-02/2026-10-08T01-21-38-416Z/screenshot-review.txt)和 [执行日志](../../build/acceptance/enhancement-20261008-01a118ea/browser-qa/playwright-qa-4241af9-console.log)。

覆盖完整/部分/未知/窗口外/无物化成果、双模型一月计算、运行与月份键盘选择、单月/多月CSV和HTML内容、离线打印、390px布局、旧运行迟到响应丢弃、失败重试、成对404允许缺模型、健康度存在而解释失败时阻止导出、summary失败卸载旧数据等场景均执行。6个404及3个503为明确故障注入，对应9条资源控制台错误已分类；非预期控制台错误、pageerror、失败请求、HTTP错误及外部网络请求为0。浏览器上下文关闭完成。

浏览器mock保存取消只证明前端反馈；原生对话框与实际文件另按下一节核验。此前验收工具选择器/等待失败及空月份标签问题保留原件。`4241af9`将加载完成但无月份时的标签修正为“暂无月份成果”，最终轮复验通过。

## 6. 默认渲染EXE与实际落盘

使用最终02包、隔离 `native-workspace`、私有 `native-profile-04` 和19264端口；未执行采集或导入真实历史数据。2026-10-11的04与05实例都没有设置软件渲染诊断参数。05使用同一私有profile正常重开，启动过程显式清除本轮子进程的WebView诊断参数，之后恢复父进程环境。

| 实际原生场景 | 结果与截图入口（均在QA/native-qa-20261011） |
| --- | --- |
| 全量 / 半月 / 旧版未知 | 01、43、45帧显示各自状态与原因；五种运行可切换 |
| 覆盖已知但无成果 | 48帧显示无月份、没有指标行；月份及两种导出禁用，不补造0 |
| 最小尺寸与单月缺覆盖 | 57帧捕获808×594，对应原生820×600；61弹层、66单月缺覆盖可读 |
| 默认模型解释和键盘 | 70/73帧合计8项输入；71 Enter收起、72空格展开由实际输入记录及新状态共同核对 |
| 有效权重和贡献 | 75帧局部横滚可见0.4 / 0.35 / 0.25及30 / 19.25 / 18.75，合计68；与API/helper一致 |
| 候选模型解释 | 76帧显示内嵌参数来源、缺provisional时的明确说明、总分和贡献核对 |
| 多月CSV / HTML | 系统另存为后“报告已保存”，文件实际存在；11、22帧及下表哈希 |
| 取消 | 25帧“已取消保存”；前后文件名、数量和摘要不变 |
| 只读目标 | 31帧Windows拒绝只读目标；原目标内容不变，随后恢复自己测试文件的只读属性 |
| 原子替换失败 | 39帧应用显示脱敏错误、按钮恢复，无成功误报；自己的占用目标哈希不变、无报告临时文件残留 |
| 单月CSV / HTML | 79/82原生保存框；81/84绿色成功条及实际文件、内容对照 |
| 正常关闭后重开 | 86/87默认渲染、同私有配置重新显示alpha/full；实际服务身份再次匹配 |

不可写反馈实际覆盖系统只读目标拒绝和Windows文件占用导致的应用原子替换失败；父目录权限失败由定向测试覆盖，本轮没有改Windows ACL或在真实目录注入权限故障。输入工具曾返回缓存元素不可用或滚动前的越界坐标；刷新截图后使用可见位置/键盘完成，未把AX文字当作视觉结果。即时滚动/保存过渡帧不作稳定布局结论。

主代理实际查看了操作后的截图，子代理另做 [独立逐图复核](../../build/acceptance/enhancement-20261008-01a118ea/native-qa-20261011/independent-visual-review.md)。复核报告曾误读84帧成功条及写错72文件名，主代理对照实际PNG后要求更正；更正记录与25个链接检查保留。静态截图不单独证明输入时序，时序来自本轮实际Computer Use调用。

实际保存目录为 `QA/native-qa/exports`，所有值均为合成数据：

| 文件 | bytes | SHA-256 |
| --- | --- | --- |
| 月度成果-默认渲染.csv（alpha/full，两月） | 20,114 | `cacd23a40567b1ed2baee519150254db0fd8af2c8a0c4d9cd2e77b69da53fbfb` |
| 月度报告-全范围.html（alpha/full，两月） | 18,443 | `a0b2a6031065a3543c4bdbe0f0ad31e9c6aa53834b3919ca5c4e6e7c9e7869dc` |
| 月度成果-单月.csv（delta/missing，一月） | 10,199 | `9a139041aa5b9a955a99d02061b21ad265ba8ade87f7a47597a51337b9b12480` |
| 月度报告-单月.html（delta/missing，一月） | 12,560 | `f947a3064b26815451dbc55cdab47b04c35da634f32b79f71bb09e07e2cd8ff4` |

[多月核验报告](../../build/acceptance/enhancement-20261008-01a118ea/native-qa/csv-review-20261011/report.json)及 [单月核验报告](../../build/acceptance/enhancement-20261008-01a118ea/native-qa/csv-review-single-20261011/report.json)实际exit0、mismatch0。分别将68字段、13指标、两模型、参数和贡献与4个manifest文件、后端helper及只读GET逐项核对；未请求控制capabilities，session不落盘。多月CSV含3个空值及8个数值0，单月样例没有null、仅1个数值0，这一样例覆盖限制明确登记。默认CSV与10月8日诊断实例保存的同内容CSV字节一致。

10月8日首次沙箱启动、默认渲染工具捕获白色/AX不一致，以及03软件渲染诊断分别保留原件。03不作为默认渲染通过证据；10月11日04/05的实际可见截图证明本轮默认显示，不能据此宣称此前观察的根因已经定位或修复。微软将WebView诊断flag用于故障排查；本轮未把诊断参数加入产品或全局环境。[官方flag说明](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/webview-features-flags)

## 7. 保存HTML的离线与打印检查

对上表多月HTML原件，在全新Edge154.0.4258.62 / Playwright1.62.1 profile通过本地file URL打开，禁用JavaScript并设为离线；0个HTTP(S)请求、0控制台错误、0页面异常。DOM实测两个月、13指标、两套模型、9张表，原件哈希不变。

Edge/Chromium实际printToPDF生成11页A4横向PDF，841.92×594.96 pt；左侧文字边界约39.75 pt，与14mm的39.685 pt相差小于0.5 pt。11页均用Poppler以120dpi渲染并由视觉worker逐页审阅；主代理另复核首页、末页及重复表头探针关键页。无页面裁切或页边溢出，长JSON能换行。原件表格没有自然跨页，因此另在浏览器内存DOM增加48行作独立探针，续页2–6重复显示完整表头；未改变保存文件。

打印PDF为 [monthly-report-browser-print.pdf](../../build/acceptance/enhancement-20261008-01a118ea/native-html-qa-20261011/monthly-report-browser-print.pdf)，171,901 bytes，SHA-256 `517de9829a6a1af2ba817d19020bd0cfbd588b92738efd2d53219d1bdfd9a539`。详见 [离线打印记录](../../build/acceptance/enhancement-20261008-01a118ea/native-html-qa-20261011/native-html-browser-qa.md)及同目录的browser-qa.json、print-analysis.json、11页PNG和分页探针。

版式观察：17列主表的月份/长表头会拆行；两个模型的二月说明留在页尾而详情表从下页开始，部分页面留白较多。内容保留可见，未据此修改已冻结产品。手工Ctrl+P系统对话框及具体打印机/驱动选择未执行；本节只证明浏览器打印引擎。首次沙箱Edge启动失败exit1保留，使用任务目录内独立profile、经授权在普通进程上下文执行后exit0；浏览器自然关闭，精确profile进程查询为0，临时profile清理完成。

## 8. 数据保护与资源释放

1201项可读保护文件逐项大小/SHA-256无差异，包含真实`.env`、`docker/hive/.env`、真实数据、实验/标注及历史包；两套合成工作区各20份成果文件无差异、任务JSON数均为0。真实 `C:\Users\StarryConnection\AppData\Local\ProjectHealthStudio\workspace.json` 保持108 bytes及原SHA-256 `1137bfdf4b82e8eafa3c5c915c7308df5bfae2d9b683aa4d6e0d94dbce7178ca`。见 [重开及关闭后的最终保护结果](../../build/acceptance/enhancement-20261008-01a118ea/protection-final-20261011-02.json)，此前复核的01记录继续保留。

开工枚举未能读取4个历史thesis目录及3份audit JSON，具体路径保留在 [枚举限制](../../build/acceptance/enhancement-20261008-01a118ea/protection-enumeration-errors.txt)和 [哈希限制](../../build/acceptance/enhancement-20261008-01a118ea/protection-hash-errors.txt)。这些范围没有被本轮操作，也不包含在“1201项无差异”的哈希证明中。

04正常关闭父7476/子8916均自然exit0，05同配置重开后父31536/子28132也均自然exit0；两个watcher实际exit0。独立最终检查本轮EXE及source helper进程数为0，19262/19264均成功独占bind/listen并释放，见 [lifecycle-final-20261011.json](../../build/acceptance/enhancement-20261008-01a118ea/lifecycle-final-20261011.json)。自己的文件占用helper释放后exit0，未停止用户其他实例。

历史失败不改写：首次沙箱EXE启动未进入可操作窗口，两个当轮自有进程强制清理为-1；02默认实例及03诊断实例父子自然0。最后一个10月8日source服务在暂停后已不存在，但其句柄/原tool session不可恢复，退出码为unknown；端口释放不被解释为该服务自然exit0。

新目录的 [已有成果快捷方式](../../dist/windows-enhancement-20261008-01a118ea-02/ProjectHealthStudio-已有项目结果.lnk) 已创建并COM回读核验目标、显式Plan60工作区参数、工作目录及图标；旧快捷方式不替换。本轮未用它启动真实成果验收，实际原生场景为隔离合成工作区。使用入口和复验约定见 [Windows指南](../windows_desktop.md)及 [本轮交接](../plans/software_enhancement_handoff_2026-10-11.md)。

## 9. 独立提交与后续

| 提交 | 内容 |
| --- | --- |
| e1de9e8 | 开工、范围及管理记录 |
| 9fbb2b1 / 08f3c69 | 62来源契约与兼容读取 / 覆盖页面及指南 |
| 15dbe1e / 7c743be | 63只读解释 / 逐月评分页面 |
| cbab642 | 64 CSV与离线HTML生成 |
| 9896a87 | 导出模型组身份与解释依据 |
| 7a97c86 | 旧MySQL模拟契约及根隔离回归 |
| 04aadfb | 补回覆盖说明computed |
| 73de130 | 原生保存、页面反馈、0.3.0及指南 |
| 65d4ee6 | 使用说明与保存反馈 |
| 4241af9 | 无月份成果时的稳定标签 |

验收与交接文档为独立限定提交，最终提交号用 `git log -1 --oneline` 核对；源码构建身份保持上表4241。计划65–69未纳入首轮，不把已完成62–64重复列为待实现。后续建议按原路线从65多仓库比较开始，先重读实际Git、当前记录及并行归属；真实采集、可选在线后端和68首次响应数据另按实际授权与条件验收。
