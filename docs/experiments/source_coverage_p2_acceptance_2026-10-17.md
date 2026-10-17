# 三项来源／覆盖 P2 修复验收（2026-10-17）

## 结论与范围

[批准计划](../plans/source_coverage_p2_remediation_2026-10-17.md)中的三项P2已修复，完成自动回归、既有成果离线复验、受影响界面的定向浏览器／原生复验及独立新EXE交付。**来源已知不等于身份完整或允许排名**；partial、null、历史计数／分数及Commit时间门禁均保留。

本轮没有重新联网采集。真实联网结论仍只限此前已测四个公开仓库：Gitee获准输入`dromara/hutool`（规范路径`chinabugotech/hutool`）、`dromara/sa-token`，GitLab `gitlab-org/gitlab-runner`、`gitlab-org/cli`。私有／自建等场景仍为**未具备条件，未验证**。不把本轮交付扩称为整个项目四轮验收完成、所有版本适配或模型校准通过。

证据根：`build/acceptance/source-coverage-p2-20261017-1859/`（下文路径相对此目录，均ignored）；完整回归另在`build/acceptance/source-coverage-p2-final-20261017-02/`。

## 实现与审查

| 提交 | 修复／验证边界 |
| --- | --- |
| `e77212d` | coverage逐月说明汇集已有资源原因并有序去重，保留兼容总码`source_incomplete`；总码改为“来源覆盖受限，请查看资源和身份说明。”，采集／身份具体原因各自保留；不改状态聚合与数值 |
| `a6d9363` | 比较接纳并保留合法身份`unavailable`；新增小型`sourceEvidence.js`谓词，比较及冻结导出按资源精确接纳Release复合时间串，保留完整原串／签名，非任意管道放行 |
| `38287a6` | 将新谓词测试纳入显式npm入口；夹具同步summary／模型source及coverage，补齐unavailable冻结导出、CSV与不可排名断言 |

`commitTimeBasis.js`未修改；旧Commit复合字段只在commits资源合法，原生字段／marker、新旧口径及冻结防篡改检查不放宽。两路独立只读审查各完成复查，已解决原因组合断言、npm测试漏接及夹具不同步问题，最终均无遗留发现。审查范围不是全仓穷尽审计。

## 自动与真实成果离线验证

| 层次 | 实际结果 | 证据 |
| --- | --- | --- |
| 默认完整入口 | Python **1195 passed／5 skipped**；frontend **238 passed**；PS5.1／7语法、编译、CLI help、前端构建、桌面边界全部exit0 | `../source-coverage-p2-final-20261017-02/validation.json`及分阶段日志 |
| 新版API读取真实成果副本 | **60 passed／0 failed**；新版严格API重建覆盖说明，既有计数、summary、metrics、两模型和解释未变 | `api-verification.json`、`api-snapshots.json`、`prepare_artifacts.py` |
| 生产JS／冻结导出 | **41 passed／0 failed**；四新两旧来源识别、完整Release串、身份限制、时间门禁与模型门槛 | `frontend-verification.json`、`verify_frontend.mjs`、`frontend-artifacts/` |
| 原生实存文件内容 | **12 passed／0 failed**；两仓known、完整Release串、unavailable及committed_at保留 | `native/native-export-verification.json` |
| 末轮交付核对 | **28 passed／0 failed**；窄屏、注入门禁、浏览器／原生CSV来源与两模型不可排名、实际file重开、包身份及保护 | `final-evidence.json`、`final_evidence.py` |

5项skip为本机symlink能力条件，不能算通过；既有httpx／BlockingPortal弃用警告保留。首轮完整入口237项前端测试遗漏新谓词文件，补接后已重跑完整入口，最终以238为准；`source-coverage-p2-final-20261017-01/`保留。覆盖红灯6失败／2通过、文案红灯1失败及前端红灯均保留。补强导出测试时误断言全局`rankingEnabled`而非模型门槛的首次失败也保留，修的是测试断言，不是产品排名逻辑。

只复制六运行的四类curated文件（四新、两旧GitLab），24个来源文件各复制至API、browser、native三组隔离工作区，共72份副本；不复制raw、`.env`或平台凭据。`curated-copies.json`与`runtime-integrity01.json`确认来源及全部副本SHA未变。四新仓Commit仍为runner296、cli238、Hutool51、Sa-Token152，月活前三者null、Sa-Token7；原partial_failure与迁移模型限制不变。

## 定向浏览器验收

Browser plugin not available：MCP无可用Browser插件，沿用已安装的`playwright-cli 0.1.22`／Edge，不安装新依赖。浏览器加载的是本次EXE同源的独立生产静态目录，API为自有隔离ASGI factory，端口18767。

| 场景 | 结论与主要证据 |
| --- | --- |
| 新Hutool完整采集、身份不足 | 五资源均明确“采集完整”，逐月说明身份限制与中性总码，51 Commit／null语义不变；`browser/02-hutool-coverage-desktop.png` |
| Gitee新—新 | 两项成功读取、来源已知；身份／月覆盖／模型来源限制仍明确，未排名；`browser/03-gitee-new-new-comparison.png` |
| GitLab新—新 | 模型定义／来源一致仍因当月覆盖不足不可直接比较；`browser/04-gitlab-new-new-comparison.png`、对应YAML |
| 旧GitLab采集不足 | 保留具体“来源仅返回部分数据，采集结果不完整”及20页／2000获取证据，不被中性总码抹去；`browser/06-old-gitlab-collection-details.png` |
| 同仓新—旧 | 整份比较与导出阻断；`browser/07-mixed-time-desktop.png`、`10-mixed-time-comparison.yaml` |
| 缺marker／未知／内部冲突 | 仅修改内存响应，不改磁盘；比较无数值表且冻结导出禁用。未知／冲突看板数值与月度明细行隐藏、CSV／HTML禁用；空表／空图占位和采集来源证据仍展示；`browser/parent-marker-results.log`、`parent-03-conflict-warning.png`及缺marker原图 |
| 390×844 | 覆盖说明与比较来源卡片可读；两页document宽度均390，无整页横向溢出；`browser/parent-01-mobile-coverage.png`、`parent-02-mobile-comparison.png`及对应JSON日志 |
| 浏览器比较CSV／HTML | 实际下载两份文件，CSV两项来源known、contributors unavailable、Release完整串，两模型均不可排名；`browser/export-01-gitee-new-new.csv`、`export-02-gitee-new-new.html`、`final-evidence.json` |

主代理实际审阅上述核心截图。窄屏导航仍可局部横滚，不重跑前轮快速切换、503重试及全部旧视觉矩阵。主代理浏览器控制台仅两条已分类的可选`contributor-structure` 404，无warning；对应扩展未生成，不是核心API或JS崩溃。`browser/parent-console.log`、`parent-requests.log`保留，冲突页面无Vite错误覆盖层。

浏览器worker运行`6f98af58-1837-4951-8336-5dfb768504d1`在缺marker看板后因`Codex error: The usage limit has been reached`失败，未生成最终汇总；其已有截图、YAML和下载文件保留，不能把整个worker记为成功。主代理披露限制后接管，只补窄屏、剩余注入门禁与最终核对，不更换模型、不购买／重置额度。

## 新EXE实际原生验收

新包显式使用`native/workspace`、独立appdata和端口19878；UI Automation及user32操作先校验包SHA、进程树和前台归属，截图来自实际可见像素。

- 首轮看板／覆盖限制、Gitee新—新比较已知来源与不可直接排名、冻结导出动作均实际显示，截图`native/screenshots/01`至`12`保留。
- 通过Windows原生保存对话框实际保存：CSV **206459 B**，SHA256 `e8a78b517bc0eceefca599d933905192ed228e2e6e87112058dcbeda22ceefb6`；HTML **33701 B**，SHA256 `ae3a455539d0ebb84adb2e2a845ea32575fb8518ac5d8b3c24816d3f4f508d56`。文件位于`native/exports/`，不是内存生成冒充原生保存。
- 原生实存HTML以真实`file:///`地址在一次性Edge会话重开，中文、仓库、完整来源证据和不可排名限制可读；页面无外部资源请求、控制台0错误／0warning。证据`native/html-browser/13-native-html-reopened.png`、`reopen-evidence.log`。CLI首次默认阻止file协议；公开说明后仅对该一次性启动设置官方`PLAYWRIGHT_MCP_ALLOW_UNRESTRICTED_FILE_ACCESS=1`，未改全局配置；初失败`open.log`保留，没有用HTTP200冒充离线重开。
- 关闭后同一包重开，恢复“运行比较”页签，槽位为空而非承诺自动恢复冻结选择；切回看板后原Hutool运行与来源／覆盖说明可用。实际审阅`native/screenshots/14-reopened.png`、`15-reopened-dashboard.png`。
- 两轮业务父／子实际自然退出分别为**21956／35300：0／0**、**28680／6092：0／0**；证据`native/logs/process-exit-p2-r1-20261017T112429706Z.json`、`process-exit-p2-reopened-20261017T151824731Z.json`。未从进程消失推定退出码，未强杀本轮正常实例。

验收工具修正与首失败保留：窗口底部超屏2px时脚本拒绝裁切截图，调整自有窗口后才截；UIA最初只查desktop children漏掉owned modal，改为经进程树验证的foreground handle；保存全路径使用正斜线触发Windows“文件名无效”，改为原生反斜线后保存成功。这些是已纠正的验收脚本问题，不作为已确认产品缺陷。

## 构建身份、保护与收尾

| 项目 | 实际值 |
| --- | --- |
| 包 | `D:\作业\毕设\项目\dist\windows-source-coverage-p2-20261017-r1\ProjectHealthStudio.exe` |
| 源码 | clean `38287a6592451de658d156fe1a3c8c89d89262ec`，`source_dirty=false` |
| 产品版本／build ID | `0.8.0`／`plan61-20261017T112125Z-518dc937`（脚本历史前缀） |
| 大小／SHA256 | **17530825 B**／`5480e1d5371da0e4fbc3a07ae2def6e43dfdd36d191f6c7eb0cb427496a3f5e5` |
| 独立静态资源 | `build/pyinstaller-source-coverage-p2-20261017-r1/frontend-dist` |
| 身份／构建记录 | 同目录`ProjectHealthStudio.build-info.json`、`package-build.log`；npm／PyInstaller均exit0 |

实际命令：`pwsh -NoProfile -File scripts/build_desktop.ps1 -OutputDirectory dist/windows-source-coverage-p2-20261017-r1 -WorkDirectory build/pyinstaller-source-coverage-p2-20261017-r1`。构建前后tracked工作树clean，源码冻结后仅新增验收文档；文档提交不改变上述包的源码身份。PyInstaller记录203项warning及可选`pycparser.lextab`／`yacctab`隐藏导入提示，不宣称构建零警告。

`protection/protection-after.json`：**1284受保护文件、0变化、0跳过、0非预期增删**，宿主偏好未变；只允许本轮声明的新发布目录增加文件。旧r2包、原`frontend/dist`、真实配置／数据和失败worktree保留。`runtime-integrity01.json`7项及`final-evidence.json`确认原24来源／72副本、新包身份与资源收尾。

本轮自有ASGI服务经保留stdin的`quit`正常关闭，实际exit0；不是新的CLI Ctrl+C验证，不能覆盖前轮exit1记录。18767／19878最终均可排他绑定并释放，本轮命名浏览器会话已关闭。

## 未扩大验证的边界

- 私有／自建、其他仓库／版本／真实限流条件：未具备条件，未验证；没有新采集或凭据操作。
- 数据库／集群、新模型校准、归档／工作区完整旧矩阵、前轮其他待验项目：本轮未重跑，不以本次定向结果补记通过。
- “来源known”“成功读取complete”只说明证据合法／读取完整，不保证来源签名一致、月覆盖完整、身份可去重或允许排名。以上非缺陷限制仍保留。
