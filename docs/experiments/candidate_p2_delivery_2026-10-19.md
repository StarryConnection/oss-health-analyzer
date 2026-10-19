# P2 0.9.2 新桌面包交付与动态补验（2026-10-19）

## 范围与当前结论

按[本轮计划](../plans/candidate_p2_delivery_2026-10-19.md)交付含四项P2修复的新包，并补动态测试。起点master `abdf1d7`；P2业务修复/独立代码审查见[上一轮报告](candidate_p2_acceptance_2026-10-19.md)。本轮业务源码仅同步补丁版本，不重新调参、重采或重算历史成果；候选仍为candidate/provisional/unvalidated，不代表真实模型或平台有效性通过。

**本轮两项交付范围完成**：新包clean构建、同源资源核对、原生比较/CSV和HTML保存及取消、真实工作区切换与完全无参数启动记忆均通过；独立Edge/Chrome各16组动态检查通过，覆盖恢复中取消、受控TTL到期与P2比较/导出。构建/原生证据独立复核`OK with notes`，记录遗漏已补充澄清，无遗留产品修复项。仅限本报告明确环境与注入边界，不宣称整体产品、跨引擎或模型有效性全部通过。

## 新包身份与使用

| 项目 | 实际值 |
| --- | --- |
| 版本 | `0.9.2`，Python/npm/package-lock/Windows PE资源一致 |
| 冻结源码 | `ca4d66974e01334a4801dda6358a09be594a3762` |
| EXE | `dist/windows-candidate-p2-20261019-ca4d669-01/ProjectHealthStudio.exe` |
| EXE SHA256 | `44dfbf4570406590b760acfb9afc0a06d8846bc099f9ce3ac755460e0e6dabc0` |
| EXE大小 | 17,591,520 bytes |
| build ID | `plan61-20261019T095608Z-b7bf0597` |
| 身份文件 | 同目录`ProjectHealthStudio.build-info.json`，source_dirty=false |
| 证据根 | `build/acceptance/cp2-delivery-20261019-1754/` |

从新目录双击EXE使用；已有工作区可在资料库通过原生目录选择并“切换并重新打开”。也可单次显式启动（不要把curated子目录当整个工作区）：

```powershell
& '.\dist\windows-candidate-p2-20261019-ca4d669-01\ProjectHealthStudio.exe' --project-root 'D:\现有成果工作区'
```

该路径是用户自行替换的示例；发布包不附验收合成数据，不迁移或覆盖旧工作区。新包包含四项P2，旧0.9.1及更早包继续保留。无参数记忆验证使用隔离LOCALAPPDATA/APPDATA，不会替用户修改真实最近工作区。

## 构建与自动验证

主仓库用户`docs/plans/next_iteration_scope.md`既有dirty不动。版本提交后创建独立detached `build/cp2w`，复制现有frontend/node_modules（未安装/下载依赖），从clean冻结HEAD执行原脚本，不绕过dirty预检。构建期间该工作树不再写源码，前后均clean；产物/构建日志逐字节复制到主仓库新的dist/build直接子目录。

- 实际构建命令：`powershell.exe -NoProfile -ExecutionPolicy Bypass -File <clean-worktree>/scripts/build_desktop.ps1 -OutputDirectory dist/windows-candidate-p2-20261019-ca4d669-01 -WorkDirectory build/pyinstaller-candidate-p2-20261019-ca4d669-01`；包装器`build-release.py`仅做进程环境隔离、记录退出码及复制新输出。
- npm/PyInstaller均exit0，VITE合成标记未进入产物；615模块。既有大chunk与独立outDir提示保留；构建脚本从`warn-*.txt`汇总203行，其`missing_hidden_imports`字段仅列`pycparser.lextab`、`pycparser.yacctab`。独立复核发现完整构建日志还含`tzdata`的隐藏导入警告，而warning文件未收录它，故原字段**不是完整构建日志清单**。`build-warning-supplement.json`补列三项及来源，原EXE/clean身份文件不手改；不据此推断运行故障，也不宣称所有可选模块都具备。
- `python -m pytest .../tests/test_desktop_packaging.py -q -rs`：15通过，exit0；版本资源与打包边界检查。
- `scripts/verify_local.ps1 -EvidenceName cp2-delivery-full-20261019-1808`（无Stage，默认全量）：exit0，Python **1284 passed / 5环境skip**，前端 **495 passed / 0skip**；双PS语法、compile、CLI help、生产构建和desktop-boundaries全0。5个skip为既有Windows符号链接条件限制。
- `release-identity.json`核对EXE SHA、PE FileVersion/ProductVersion、clean状态和复制一致；实际EXE服务的JS/CSS与本轮staging逐字节一致，见`native-noargs/results.json`。

## 真实原生交付检查（主代理执行）

1. 同源新EXE显式打开隔离`workspace-initial`，页面空态正常；通过产品“选择或准备工作区”打开真实Windows文件夹选择器，选择本轮`workspace-target`，点击“切换并重新打开”。工作区仅复制两项明确合成P1运行，共10个curated文件，不含.env/raw/processed/标注。
2. 产品真实写入隔离最近工作区偏好并启动新进程；旧bootloader/GUI均实际exit0。新窗口显示workspace-target及2个合成运行，真实control workspace/library与页面一致。
3. 原生比较表读取min4/.75及另一合法候选，展开分项可见活动权重53.3333%、贡献40，协作46.6667%、贡献35，不可用响应显示未知；CSV冻结原值为0.533333/0.466667及null。参数/证据不同仍明确不可直接比较，未改变总分75或门禁。
4. 使用真实Windows另存为保存比较CSV与HTML各一份；再实际取消保存，UI显示“已取消保存，目标文件未修改”。两份均低于8MiB；Python csv标准库核对比较行与原运行行权重/贡献一致，响应仍null。
5. 正常关闭目标窗口后，以**完全空argv=[]**再次启动同一EXE（默认8766；未传project-root、port或PROJECT_HEALTH_HOME），恢复到产品先前记录的workspace-target，页面/API读到2项合成运行；不是手写偏好后声称记忆可用。`application-created-preference-proof.json`、`native-noargs/launch.json`与`results.json`记录来源。
6. 三轮EXE实例（初始、产品重启、无参数重开）的bootloader/GUI均在存活时持有真实OS句柄，实际自然退出0/0；18792/18793/8766/18795独占bind后释放。
7. 原生保存的比较HTML在Edge和Chrome真实file协议离线打开，权重/候选标记可读，外部请求0、pageerror0；这是主代理额外离线检查，不冒称独立worker执行。

实际证据：`native-start/`（目录选择/切换）、`native-switched/`（比较表/系统对话框/CSV/HTML/退出）、`native-noargs/`（空argv/工作区/API/实际桌面图/退出）、`native-content-results.json`、`offline-native-results.json`。主代理已实际查看原生窗口、比较表和系统对话框截图。

首失败/编排限制保留：文件夹选择器输入路径后首次确认只进入目录，还需选择当前文件夹；初次等待切换按钮超时，未伪造通过。PowerShell默认GBK输出被UTF-8解码失败，显式UTF-8后仅重读进程身份；原生脚本初按2位百分比及短取消文案断言失败，改为实际4位百分比/完整提示，CSV/HTML首轮已真保存且未覆盖。相关`export-first-format-failure.*`、`export-round2-text-failure.json`及截图保留，均为测试编排修正，不改产品。

## 独立浏览器动态补验

Luna/max worker执行，同源staging前端与clean `build/cp2w` 后端；Browser插件未列出，采用预安装Playwright的Edge155.0.4283.62与Chrome155.0.8059.80通道，**每产品16组通过，共32组**。二者均Chromium，只代表这两个本机产品版本，**不外推Firefox/WebKit跨引擎兼容**。本段不是原生系统对话框或EXE内运行验收，后者由主代理上节独立完成。

### 注入与真实边界

- 浏览器仅模拟ZIP picker桥接，每次仍通过正式runtime注册真实selection ticket；后续预览/取消/提交使用正式受保护API与工作流，没有伪造成功响应或强制启用DOM。
- 恢复测试在第一项真实importer commit完成后暂停于安全边界，再真实点击“取消恢复”；TTL测试将真实workflow预览的`expires_at`置为`monotonic()-1`，以走正式到期校验。**不是自然等待10分钟或原生恢复中点击测试**。
- 候选由正式parameter oracle合成fixture组装为curated文件，summary totals按同一metrics补齐、snapshot.collected_at置合法null；没有改候选分数/签名/解释，正式files API严格读取并返回签名材料。503仅注入具名合成失败运行。

| 动态检查 | Edge / Chrome实际结果 |
| --- | --- |
| 恢复中取消/重复请求/操作门禁 | 两次真实取消均200/cancelling；确认恢复与新选择在busy中禁用；释放暂停后真实partial：首项imported保留、第二项failed/cancelled、第三项not_processed，目标仅新增首项 |
| TTL到期确认与重选 | 过期后UI确认返回404/selection_not_found，提示重新选择且不写数据、确认不能重复提交；重选新ticket可正常预览 |
| 过期后取消 | 200/discarded，清理安全、数据不变；UI显示取消而不强调过期。主代理核对现有幂等清理契约，判为预期行为，不新增业务改动；见ttl-cancel-disposition.json |
| 候选比较分项 | score75、活动0.533333/40、协作0.466667/35、响应null均与已验证解释一致；页面53.3333%/46.6667%，缺候选不写0分，不可比门禁保留 |
| 失败项与冻结导出 | 4项选择/2项成功，失败项保留；无flag失败not_generated，true失败not_read；冻结后改当前选择，再真实下载CSV/HTML，仍保留原四项、不启用排名 |
| 下载HTML离线 | 同产品file协议重开，CSP存在、脚本/远程资源/外部请求均0；CSV为实际下载内容 |
| 视觉/框架/控制台 | 每产品1440×1000与390×844各检查归档和比较表，worker审8图，主代理复核4张代表图；无overlay、页面非空，整页宽度1440/390，窄比较表局部滚动。pageerror0；各6条预期404/503，41个ERR_ABORTED为快速切换时loader取消旧请求，无其他requestfailed类别 |
| 资源释放 | 两轮服务均正常exit0，43148/18024独占释放；所有启动过服务的早期失败轮次也均exit0/端口释放 |

最终证据在证据根下：Edge `browser/browser-msedge/attempt-20261019T101152513Z-17700/`，Chrome `browser/browser-chrome/attempt-20261019T101212229Z-18680/`；各有`qa_results.json`、`server.log`、4张截图、`candidate-comparison-frozen.csv/html`。主代理已用Python csv标准库再核对两份下载中的失败presence。独立汇总`independent-browser-dynamic.md`，端口复核`browser-attempt-resource-summary.json`。

实际最终命令：`node .../browser/qa_browser.mjs msedge`、`node .../browser/qa_browser.mjs chrome`，均exit0；语法检查亦0。七次早期Edge失败轮次各自保留：输出目录父级缺失、Fetch Response接口使用、合成summary严格字段补齐、恢复首项完成后的copy_count预期、UI文案和CSP正则等harness问题。修正只在ignored测试/合成fixture，不改产品、不覆盖首失败；首轮尚未启动服务，其余历史服务均收尾。

## 独立交付复核

Reviewer只读核对版本差异、clean构建/EXE与资源身份、产品生成偏好/空argv启动、真实OS句柄与端口证据。完整`release-delta.diff`显示四个版本文件仅递增版本，第五个文件是交付计划，无产品行为改动。发现的tzdata警告清单遗漏通过补充证据/报告澄清关闭，原包和身份文件不变；最终`Merge verdict: OK with notes`。Reviewer不执行测试、不代替浏览器worker或主代理原生验证；见`build-native-review.md`与`build-native-review-final.md`。

## 保护、收尾与剩余限制

113项保护文件（含原EXE/原frontend/dist、真实最近工作区偏好、用户既存dirty）逐项SHA核对无变化；两项明确合成运行10个curated文件未变。没有读取真实.env/私人标注/原始数据或联网采集。主代理复核全部已记录测试端口可独占绑定后释放，旧用户浏览器未启停，所有本轮EXE自然退出。最终保护、链接及提交证据随收尾保存于本轮证据根。

本轮无参数记忆仅在隔离配置通过，未改用户真实最近工作区；显式root与环境变量同时存在时的全组合优先级未重验。恢复取消/TTL为浏览器加受控时序/到期注入，未宣称新EXE内原生恢复中取消；Firefox/WebKit、真实联网和真实模型校准仍未验证，不作为本轮已经完成。
