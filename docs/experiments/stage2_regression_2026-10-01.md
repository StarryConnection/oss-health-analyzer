# 第二阶段最终回归基线（2026-10-01）

## 范围与结论

本报告主体记录计划 55 的离线回归基线；代码回归单独不代表第二阶段完成，文末最终补充汇总已通过的 Plan54 实机门槛及 Plans46–55 当前结论。下文命令中的 <repo> 指 D:\作业\毕设\项目。源码基线为 HEAD 2508a5fac4cc12bf3caab2ae1a0460c83bba63c4。该提交包含本轮启动恢复修复的四个文件：src/project_health/api/main.py、src/project_health/application/jobs.py、tests/test_application_jobs.py、tests/test_control_api.py。回归运行时没有未提交的源代码修改；共享管理文档和计划 54 截图由并行工作保留。

计划 52 的 queued、running、interrupted、cancelled 页面证据以及计划 54 的桌面回退/故障门槛仍须按各自报告判断。执行回归期间，主代理转告计划 54 代理在真实 Runtime 故障注入中发现：WebView2 异步 CreateAsync 失败后，webview.start() 未把错误抛到顶层，EXE 留下白屏并残留服务；对应源码修复和候选包验收仍在进行。故本报告中的源代码检查只对应上述 HEAD，不能替代修复后的最终回归。

本次仅运行离线测试、帮助命令、静态脚本解析、前端测试/构建和文件特征扫描；没有启动真实 GitHub 采集、Docker、数据库或默认 Compose，也没有触碰用户正在使用的 EXE、隔离实例服务、数据库、数据与标注。根目录 .env 只做了存在性元数据检查，确认存在但没有打开；测试 cwd 是新建空目录，没有 .env。测试未设置 PYTHON_DOTENV_DISABLED，因此测试自身的临时合成 .env 契约仍有效。前端环境文件只检查名称；Vite 根目录仅发现 .env.example，未发现其他 .env/mode 环境文件。

## Python 全量测试

临时 QA 根位于被 Git 忽略的 build/acceptance/plan55-20261001-55f852ee8c9a463e89430810e29a2d56/；pytest cwd 为其 test-cwd/，运行前确认为空。启动子进程前，仅移除了进程继承的 GITHUB_*、MYSQL_*、HIVE_*、PROJECT_HEALTH_*、LOCAL_APP_* 和 API_* 配置变量；本轮实际找到并清除 0 个。没有更改用户 shell 或任何环境文件。

首次隔离运行的命令为：

~~~powershell
python -m pytest -q -c "<repo>\pytest.ini" --rootdir="<repo>" "<repo>\tests"
~~~

该次未设置测试专用 PYTHONPATH，退出码为 2：pytest 收集到 tests/test_offline_github_sample.py 时，因空 cwd 下仓库根目录不在导入路径中，无法导入 scripts.serve_offline_github。这是隔离 harness 的导入路径问题，不是已确认的产品源码失败。原始日志保留在 pytest.log。

经主代理同意，只给测试子进程追加仓库根目录和 src，不改 pytest.ini 或业务源，然后从相同空 cwd 重跑：

~~~powershell
$env:PYTHONPATH = "<repo>;<repo>\src"
python -m pytest -q -c "<repo>\pytest.ini" --rootdir="<repo>" "<repo>\tests"
~~~

退出码 0：**470 passed、1 skipped、2 warnings，54.91 秒**。两条警告分别是 Starlette TestClient 对 httpx 用法的弃用提示，以及 anyio.abc.BlockingPortal 别名弃用提示。通过结果日志位于忽略 QA 根的 pytest-corrected.log。dotenv 未全局禁用。

## 编译和 CLI 帮助

进程环境中设置 PYTHON_DOTENV_DISABLED=1、PYTHONPATH=<repo>\src，并按上述边界清除继承配置变量。从仓库根运行：

~~~powershell
python -m compileall -q src scripts tests
~~~

退出码 0。

同一环境下逐条运行下列 12 条帮助命令，全部退出码 0：

~~~text
python -m project_health --help
python -m project_health doctor --help
python -m project_health analyze --help
python -m project_health batch --help
python -m project_health jobs --help
python -m project_health jobs list --help
python -m project_health jobs show --help
python -m project_health jobs run-next --help
python -m project_health jobs cancel --help
python -m project_health retry --help
python -m project_health app --help
python -m project_health.desktop_app --help
~~~

这些命令只验证参数帮助入口，没有执行采集、数据库或桌面服务。逐项退出码保存在忽略 QA 根的 compile-cli.log。

## 前端测试和构建

在 frontend/ 清除继承的敏感配置和所有 VITE_* 变量后运行 npm test。退出码 0：**21 passed、0 failed、0 skipped**。日志为 frontend-npm-test.log。

按计划 54 代理与本回归协调的构建时段，先复核 frontend 根环境文件元数据（仅 .env.example），确认 frontend/dist/ 被 .gitignore 忽略；子进程设 VITE_API_BASE_URL='' 走同源地址，再运行 npm run build。退出码 0；Vite 6.4.3 转换 578 个模块。构建提示生成的 JS chunk 为 1,238.67 kB（gzip 413.26 kB），超过 500 kB 的提示阈值；这次计划没有包含 bundle 拆分优化。构建输出留在被忽略的 frontend/dist/，随后已通知桌面代理可以复用该目录，不要重复构建。

## PowerShell 语法检查

仅使用两个绝对 LiteralPath 根递归枚举和解析 PowerShell 文件：D:\作业\毕设\项目\scripts 与 D:\作业\毕设\项目\packaging。对每个 .ps1 调用 System.Management.Automation.Language.Parser.ParseFile 做 AST 解析，没有执行脚本。共找到并解析 9 个文件，解析错误数 0：

- scripts/build_desktop.ps1
- scripts/provision_mysql_readonly.ps1
- scripts/run_hive_warehouse.ps1
- scripts/run_spark_hdfs_batch_parity.ps1
- scripts/run_spark_hdfs_materialize.ps1
- scripts/run_spark_hdfs_parity.ps1
- scripts/run_spark_hdfs_scenarios.ps1
- scripts/start_hive_query.ps1
- scripts/stop_hive_query.ps1

此前报告写 0 文件的记录并非有效验收：第一次脚本把目录误写为 scripts/packaging（把两个并列根混成嵌套路径），并用 SilentlyContinue 隐去了不存在子目录的枚举错误，于是空枚举被误报成零文件。该误跑日志 packaging-ps1-ast.log 保留在 QA 根，仅作为错误目标的记录，不计入验收。更正后的实际文件清单、逐文件解析错误数和汇总记录于 ps1-ast-both-roots.log。9 个文件均来自 scripts 根；packaging 根也在本次按要求枚举。

## 源码/文档秘密特征扫描

扫描白名单共 8 个文本文件：2508a5f 的 src/project_health/api/main.py、src/project_health/application/jobs.py、tests/test_application_jobs.py、tests/test_control_api.py；工作树内变化的 findings.md、progress.md、task_plan.md；以及本报告。只读取这些白名单文本文件。计划 54 的待修复源码尚未纳入此基线扫描，将在最终源代码扫描中另行覆盖。PNG 截图、.env、data/、annotations/、profiles/ 均未扫描。扫描器只输出规则计数与命中的相对文件名，不输出任何匹配文本。

规则类别和首次扫描数量如下：

- GitHub/PAT 格式：0
- AWS access key 格式：0
- PEM 私钥头：0
- 长 Bearer 值：0
- 敏感名称赋值给较长引号值：2 个候选，均位于 tests/test_application_jobs.py

只读检查了两个命中的测试上下文，没有输出或记录任何匹配值。两条候选的字段名都是测试局部变量 secret，分别位于 test_runner_redacts_fatal_errors_and_retry_uses_original_request 与 test_store_redacts_item_errors_before_persisting_result；两段代码均在测试内构造占位 token 字符串，并通过 monkeypatch 仅在该测试期间设置 GITHUB_TOKEN，以验证错误文本脱敏和持久化前脱敏。两条都分类为合成测试夹具，确认真实秘密数为 0。该阶段写入本报告后的基线复扫仍为 8 个文件、2 个合成候选、0 个真实秘密，其他四类特征均为 0；结果计数保存在 secret-feature-scan-final-baseline.log。该结果只描述 2508a5f 基线白名单，修复后扩大白名单的最终扫描见文末。

## Git 与忽略规则

git diff --check 和 git diff --cached --check 均退出 0，没有空白错误；PowerShell 仍提示共享 Markdown 文件可能发生 LF→CRLF 转换。确认 build/acceptance/ 和 frontend/dist/ 均命中 .gitignore，git status --short --ignored 将二者显示为忽略目录。没有暂存或提交任何文件；共享的 findings.md、progress.md、task_plan.md 及计划 54 的截图保持原样。

## QA 记录位置

所有临时日志及隔离 cwd 保留在被忽略目录：

~~~text
build/acceptance/plan55-20261001-55f852ee8c9a463e89430810e29a2d56/
~~~

截至 2026-10-01 04:42:58Z 的中间现场状态快照。本报告前文保留 2508a5f 源码快照的历史基线；d3f0980 修复后的最终源码回归见文末。Plan52 四态页面已通过；Plan54 当前候选的 native 六个月 job/看板/关闭和 browser 页面/原生确认退出已通过。SDK 故障真实提示与服务安全停机已通过，唯一待补项是 SDK 故障提示下自然确认退出。此前同 SHA 候选尝试在启动 49 秒后的窗口清单中仍无唯一目标，B 于 20:55:16Z 精确清理 PID 39580/40072（ExitCode=-1）、8774 已释放；此结果不构成自然确认退出。Plan55 交付结论当时尚未收口；最终状态见本报告末尾补充。

## 修复后最终源码回归（2026-10-01）

### 源码身份

桌面故障修复提交为 d3f098029e263c8577de71976b9bcb237b8a5cc5，修改 src/project_health/desktop_app.py 与 tests/test_desktop_app.py；最终 Python 回归在该源码提交上执行。随后 b395e4e 只加入 Plan52 报告/截图，e988849 只提交 frontend/src/components/UsageGuide.vue 的 3 处文案修正。本轮回归与前端源码基线为 e9888499c5a59a74925fb5adf1175bb32f789b00。复核 git diff d3f0980 -- src/project_health/desktop_app.py tests/test_desktop_app.py src/project_health/api/main.py src/project_health/application/jobs.py tests/test_application_jobs.py tests/test_control_api.py 无输出，因此 474 项 Python 回归适用于当前 Python source/test；前端 Vue 修改另由 e988849 的 npm 测试与生产构建复验。

### 全量 pytest

最终运行在新的忽略 QA 根 build/acceptance/plan55-20261001-final-51421fbd58d94e9e972d0972bd452bf5/ 下；test-cwd/ 在运行前为空且不含 .env。进程启动前只检查环境变量名称，并从测试子进程移除继承的 GITHUB_*、MYSQL_*、HIVE_*、PROJECT_HEALTH_*、LOCAL_APP_* 与 API_* 配置变量，本次找到并清除 0 个。未设置 PYTHON_DOTENV_DISABLED，因而 tests/test_local_app.py 仍可用自身 tmp_path 下的合成 .env 验证 dotenv 行为。仓库根真实 .env 仅检查存在性元数据，未打开。

从隔离测试 cwd 使用进程级 PYTHONPATH=<repo>;<repo>\src 和仓库 pytest.ini 执行：

~~~powershell
$env:PYTHONPATH = "<repo>;<repo>\src"
python -m pytest -q -c "<repo>\pytest.ini" --rootdir="<repo>" "<repo>\tests"
~~~

退出码 0：**474 passed、1 skipped、2 warnings，49.42 秒**。两项 warning 是 Starlette TestClient/httpx 弃用提示，以及 AnyIO BlockingPortal 别名弃用提示。完整输出保存在忽略 QA 根的 pytest-final.log。此结果替代 2508a5f 基线中的 470 passed 记录；两次结果分别保留，不能相加。

### 编译与 CLI 帮助

在进程中设置 PYTHON_DOTENV_DISABLED=1、PYTHONPATH=<repo>\src，并清除继承配置变量后，从仓库根运行 compileall 与全部 12 个源码入口帮助命令。compileall 命令 python -m compileall -q src scripts tests 退出码为 0；root、doctor、analyze、batch、jobs、jobs list、jobs show、jobs run-next、jobs cancel、retry、app、desktop_app 的 --help 均为退出码 0。逐项结果保存在忽略 QA 根的 compile-cli-final.log。没有执行采集或启动应用服务。

### 其他检查沿用说明

在 d3f0980 Python 回归期间，前端没有变化；此前 npm test 为 21 passed、0 failed、0 skipped，同源 npm run build 退出码 0，Vite 转换 578 个模块，并产生 1,238.67 kB（gzip 413.26 kB）主 JS chunk 大小提示。随后 UsageGuide.vue 修正联网时机说明；A 对该修正重跑 npm test，21 passed、0 failed，退出码 0；同源 npm run build 退出码 0，Vite 6.4.3 转换 578 个模块，当前 JS dist/assets/index-D0CVVN8Q.js 的 SHA-256 为 58bbc6808cd8ba6c80c56ba3010084181c8e4bc14158d76c682ec38a5b6159be，仍有大 chunk 提示。B 基于该 dist 构建候选 dist/windows-stage2-20261001/ProjectHealthStudio.exe，18,119,852 bytes，SHA-256 DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5。候选 job job-20260930t190914413127z-eacd7cec 已完成并进入六个月合成看板：2026-03 至 2026-08、13 项指标、baseline-v1/calibrated-v1 各 6 期、五类 fixture 资源各请求 1 次，末月原始分数 57.33/60.37、页面显示 57.3 预警/60.4 稳定；标题栏正常关闭后候选进程数 0、8774 监听 0，fixture 停止、18773 释放、QA 数据保留。browser 页面及提示人工确认退出也通过：19:55:18.985Z 点击后，持有进程句柄的 watcher 于 19:55:20.185Z 观察到候选自然退出，ExitCode=0，watchdog 未介入；退出后精确候选进程数 0，8774/9235 独占绑定成功，Chrome helper 精确清理，旧进程受保护。SDK 实际异常为 CreateAsync 的 FileNotFoundException/HRESULT 0x80070002，30 秒 ready deadline 显示初始化超时说明，提示期 HTTP 被拒绝且 8774 可用，证明服务安全停机；截至 2026-10-01 05:20:56，SDK 提示下自然确认退出仍待补验；此前同 SHA 候选尝试未获得唯一窗口，B 精确清理 PID 39580/40072（ExitCode=-1）并释放 8774；该次 QA 清理不构成自然退出。合成结果只验证本地 fixture 链路。PowerShell 脚本未执行；scripts 与 packaging 两个独立根目录下 9 个 .ps1 AST 错误数为 0。

Plan52 四种状态的真实页面证据已通过，见[Plan52 专项报告](plan52_task_states_2026-10-01.md)。Plan54 当前候选 native 六个月 synthetic job/看板/标题栏关闭及 browser 页面/原生提示人工确认退出已通过。SDK 实际 CreateAsync 错误为 FileNotFoundException / HRESULT 0x80070002；30 秒 ready deadline 显示初始化超时说明，提示期 HTTP 被拒绝且 8774 可独占绑定，证明 SDK 故障时服务安全停机。SDK 故障提示下的人工确认退出及进程/端口释放是唯一待补实机项；此前旧版关闭后的隔离复验中 Sky inventory 为 0 且没有点击；04:27:22Z 人工协助轮未收到截图或用户确认回报。验收启动器的 watchdog 于 04:39:22Z 结束候选父进程后，操作员按精确路径和启动时间清理残留 QA 子进程；04:42:58Z 候选进程数为 0 且 8774 可独占绑定。该 QA 超时清理不能计为自然退出，也不证明用户看到提示，Plan55 整体交付在该时点尚不收口；此段为中间验收快照，最终状态见本报告末尾补充。以上 GUI 门槛见[Plan54 更新](stage2_acceptance_2026-09-30.md#plan54-candidate-browser-confirmed)及[Plan54 桌面回退与故障报告](plan54_desktop_fallback_2026-10-01.md)；离线回归未启动真实 GitHub、Docker、数据库或默认 Compose，也未操作用户原 EXE、服务、数据、标注或凭据。

最终代码回归日志与空 cwd 保留在：

~~~text
build/acceptance/plan55-20261001-final-51421fbd58d94e9e972d0972bd452bf5/
~~~

## 最终扩展白名单秘密特征扫描

最终复扫覆盖 21 个文本文件：7 个本轮 source/test 文件、11 个本轮总览/专项报告和 3 个管理文档。具体白名单为：

- Source/test：src/project_health/api/main.py、src/project_health/application/jobs.py、tests/test_application_jobs.py、tests/test_control_api.py、src/project_health/desktop_app.py、tests/test_desktop_app.py、frontend/src/components/UsageGuide.vue。
- 项目与交付文档：README.md、docs/README.md、docs/stage2_local_studio.md、docs/experiments/stage2_acceptance_2026-09-30.md、docs/experiments/stage2_completion_audit_2026-09-30.md、docs/project_status_2026-09-30.md、docs/experiments/plan52_task_states_2026-10-01.md、docs/experiments/stage2_regression_2026-10-01.md、docs/experiments/stage2_delivery_2026-10-01.md、docs/windows_desktop.md、docs/experiments/plan54_desktop_fallback_2026-10-01.md。
- 管理文档：findings.md、progress.md、task_plan.md。

最终扫描时间为 2026-10-01 05:15:20（Asia/Shanghai）。规则检查 GitHub/PAT 格式、AWS AKIA access key、PEM private-key 头、长度至少 24 的 Bearer 值，以及敏感字段名同一行赋值且包含引号字面量；另单独计数右侧直接引号字面量至少 20 个字符的敏感赋值。结果：GitHub/PAT 0、AWS 0、PEM 0、长 Bearer 0；较宽赋值候选 2，严格长字面量 0。

两个候选均位于 tests/test_application_jobs.py，字段名为 secret，来自 test_runner_redacts_fatal_errors_and_retry_uses_original_request 与 test_store_redacts_item_errors_before_persisting_result。它们是本地错误脱敏测试中的合成夹具，分类为 synthetic_test_fixture；未分类候选 0，真实秘密数 0。扫描不输出或保存任何匹配值。

本扫描只读取上列白名单文本。没有扫描 .env、data/、annotations/、profiles/、截图或构建二进制。旧的 8 文件基线扫描仍保留在忽略 QA 根的 secret-feature-scan-final-baseline.log。

### 文档链接与工作树收尾

同一时间检查 14 个当前项目/交付/管理 Markdown 文件中的 196 个相对链接，另跳过 2 个外链；缺失目标 0、未解析标题锚点 0。两个 Plan55 QA 根和 frontend/dist 的 git check-ignore 均为 ignored=true。

git diff --check 与 git diff --cached --check 均退出码 0，空白错误均为 0；工作树检查另有 9 条 Git 换行规范化警告，涉及 README.md、docs/README.md、两份阶段验收/审计文档、docs/project_status_2026-09-30.md、docs/stage2_local_studio.md、findings.md、progress.md、task_plan.md。21 个白名单文本文件的行尾空格为 0，均有最终换行。HEAD 为 d203d0a；以源码基线 e988849 执行 git diff e988849 -- src tests frontend/src 为空，表示本轮后端/桌面与 UsageGuide 源码范围没有新增差异。未暂存任何文件。

主代理随后仅在 findings.md、progress.md、task_plan.md 追加本轮计数与等待 SDK 确认的状态。2026-10-01 05:20:56 对这 3 个管理文档定向复核：GitHub/PAT、AWS、PEM、长 Bearer 与敏感赋值候选均为 0；18 个相对链接缺失目标/断锚为 0；行尾空格为 0，工作树与暂存差异检查退出码均为 0。该时点 Plan54/55 仍待 SDK 故障提示下的自然确认退出；状态由下文最终验收补充更新。

## Plan54/55 最终实机与回归结论（2026-10-01）

截至本补充，Plan54 SDK 故障提示下的自然确认退出门槛已通过。DB5 候选在隔离环境中遇到 WebView2 SDK `CreateAsync` 的 `System.IO.FileNotFoundException` / HRESULT `0x80070002`；30 秒 readiness timeout 后显示完整初始化超时提示。用户确认已查看提示并点击“确定”，具体点击时间未记录。候选于 `2026-10-01T08:12:40.7401034Z` 启动、`08:13:20.3232557Z` 自然结束，候选 EXE ExitCode 1；launcher/wrapper ExitCode 0 单独记录。watchdog 与 tree kill 均未介入，stdout/stderr 捕获完成。C 于 `08:18:46Z` 确认已知 candidate PID `38316`、launcher PID `40540` 均已退出，同候选路径进程数为 0，8774 独占绑定成功并释放，候选 SHA 与 `DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5` 相符。未记录 onefile 子 PID 或可核实的父子关系，不据此声称逐 PID 核验过子进程；该故障注入也不证明系统物理上缺少 WebView2 Runtime。提示截图及详细验收见[Plan54 最终确认记录](stage2_acceptance_2026-09-30.md#plan54-sdk-confirmed-exit)。用户的点击确认在 `11332b2` 补记，`c186cc0` 保留当时点击待确认的原始证据快照。

Plan55 的冻结源码回归仍对应 `d3f0980`/`e988849` 基线：Python 为 474 passed、1 skipped、2 warnings（49.42 秒）；compileall、12 条 CLI help、前端 21 项测试/构建、9 个 PowerShell AST 检查均通过。此前 21 文件敏感特征扫描为 0 个真实秘密、2 个合成测试候选；它不扫描 `.env`、用户数据、标注或截图。此后本轮仅同步验收文档，没有改动源码、测试或构建产物，因此不重跑代码回归。真实 GitHub 采集未获授权，仍按外部边界保持未执行；合成 fixture 不等同于 live 验收。本轮最终提交记录包含更新后文档集的链接与锚点计数、Git 差异检查及工作树收尾证据。

### 最终文档与提交范围复核

在 `11332b2` 之后，独立子代理对更新后的同一白名单完成复核。以下是本轮最终结果；前文的 196、199、202 个链接及旧 HEAD 记录均保留为对应时点的历史快照。

| 检查 | 最终结果 |
| --- | --- |
| 限定文本扫描 | 21 个文本；GitHub/PAT、AWS、PEM、长 Bearer 均为 0；广义赋值候选 2，均为合成测试夹具；严格长字面量 0，未发现真实秘密 |
| 文档链接 | 14 份 Markdown，209 个相对链接；缺失目标 0、标题及显式 HTML 锚点错误 0；另计两个外链，未联网验证 |
| 源码冻结 | 七个指定 source/test 文件相对 `e988849` 无差异；本轮工作修改只有 Markdown 文档 |
| 生成文件 | 六个指定新旧构建产物及 QA 路径均被 Git 忽略 |
| Git 差异 | 工作树与暂存区 `diff --check` 均退出 0 |
| 提交边界 | 11 个 Markdown：八份交付/状态文档及根目录三份规划文档；不包含源码、用户数据、凭据或构建产物 |

Plan55 必要验收检查全部通过。最终文档按上述范围单独提交，提交后的 Git 状态及提交号由完成报告给出；不再启动服务、重跑冻结源码测试或新增功能。
