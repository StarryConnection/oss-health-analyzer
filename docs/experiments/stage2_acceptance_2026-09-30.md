# Plan54/55 验收记录（2026-09-30）

## 结论范围

下列前文保留本轮补验之前的原验收快照；后续证据与当前剩余门槛见文末“本轮补充记录”。

浏览器、离线 fixture 与窄屏修复的原验收基线为提交 `8b34b49`。桌面实现随后通过 `0669128 feat(desktop): add Windows application shell` 纳入 Git；该提交仅包含 12 个桌面实现、测试、打包和使用说明文件。提交前后 `src/project_health/desktop_app.py` SHA-256 均为 `d62d56377b2e325dea3b420a6931d0d610b96bf1e09da51fdce0e2ffa4128866`，最终 EXE SHA-256 均为 `803f2b38ceb853652b2f21b86dd8f879ee0243dba3063d9a60db2667846ad0cd`。基于该基线，离线采集样例、源码和前端自动检查、浏览器端到端交互、390×844 响应式修复以及 EXE 静态归档核对均有记录。浏览器流程使用合成 GitHub 数据；没有连接真实 GitHub、Docker、数据库或其他外部服务。没有读取真实 `.env`、个人标注或用户数据。

Plan52/53 实现已完成；逐项完成审计发现两项仍待补的验收证据：Plan52 的 `running`、`interrupted`、`cancelled` 三种任务状态尚无真实页面呈现记录，Plan53 有 Ctrl+Break 收尾但没有计划要求的实际 Ctrl+C 输入记录。相关补验已分派进行，结果返回前不将这两项验收门槛标为通过。逐项依据见[第二阶段完成审计](stage2_completion_audit_2026-09-30.md)。

最终 EXE 的默认 native 工作路径已通过真实窗口验收；计划 54/55 尚未全部收口，因为 `--browser` 回退页面/确认退出交互及实际 WebView2 故障场景仍未通过验收。desktop 后续已精确停止其 app/fixture 进程并核实目标 listener 清空。此前首帧延迟已通过临时 child WebView2 诊断环境澄清：同一窗口随后加载完整工作台，相关本地资源请求返回 HTTP 200。该诊断实例正常关闭后，完整进程树、`8766` listener 与临时 CDP `46281` 均已释放；正式 EXE 默认关闭远程调试。完整默认入口证据见“原生桌面验收”；浏览器通过或归档检查不能替代剩余回退场景。

浏览器端验收创建的应用与 fixture 只在 `127.0.0.1` 提供网页和合成 API。每次受控生命周期为这两个子进程生成并注入同一个临时随机合成凭据；值未进入参数、文件、消息或日志，启动 shell 随后清除了对应环境变量。浏览器端验收的 app/fixture 已按核实过的 PID、参数、父 PID、启动时间和端口精确停止，监听释放，隔离验收根中的合成数据与任务历史保留。后续 native EXE 使用 desktop 单独管理的 fixture；其 PID `2172` 和 conhost `40700` 也已精确停止，最终 `18769` listener 已释放。

## 自动检查

| 检查 | 结果 |
| --- | --- |
| 根目录默认入口 `python -m pytest -q`（临时移除 `PYTHONPATH`） | 通过：465 passed、1 skipped、2 warnings、51.06s；与 `tests/` 定向收集一致 |
| 唯一 skip | `tests/test_local_app.py` 的目录 symlink 场景；当前权限不支持创建目录 symlink |
| Python warnings | Starlette `TestClient` 的 httpx 弃用警告、AnyIO `BlockingPortal` 别名弃用警告 |
| 离线 fixture 定向测试 | `python -m pytest -q tests/test_offline_github_sample.py`：2 passed |
| runtime/desktop 定向复验 | 79 passed、1 skipped、2 warnings，4.69s；其中 symlink skip 同上 |
| Python 编译 | `python -m compileall -q src scripts tests`：退出码 0 |
| 源码 CLI | 下方列出的 12 个 `--help` 命令均退出 0；不带子命令及无效 `jobs run` 的用法错误为预期行为 |
| PowerShell AST | `scripts/` 与 `packaging/` 共解析 9 个 `.ps1`，0 个语法错误 |
| 前端单测 | `frontend/` 执行 `npm test`：21 passed、0 failed |
| 前端生产构建 | Vite 6.4.3，578 modules；浏览器验收 bundle 为 `index-kxklZr_I.js` 和 `index-DyjAa2TW.css`，构建成功。1.24 MB 主 JS chunk 触发 Vite 的 500 kB 建议 |
| 差异格式 | `git diff --check` 无 whitespace error；Git 提示 `styles.css` 的 LF 在后续写入时可能转换为 CRLF |
| 凭据/路径模式 | 28 个白名单源码/打包配置文件中凭据模式命中 0；路径检查的 3 个 `Home` 命中是按键文案，1 个 Windows 用户目录命中是示例占位符；实际私人目录路径命中 0。扫描排除真实 `.env`、`data/`、标注目录与忽略的构建产物 |
| 生成文件忽略 | `.pytest_cache`、Python `__pycache__`、`frontend/node_modules`、`frontend/dist`、根 `dist/`、`build/` 均命中 `.gitignore` |

根目录此前没有 pytest 配置；裸 pytest 曾尝试收集受保护的 `data/reports/thesis/` 生成目录，并因权限拒绝停止。新增 `pytest.ini` 将 `testpaths` 固定为 `tests` 并设置 `pythonpath = src`，默认 pytest 不再扫描该生成目录。运行时/离线工具及窄屏 CSS 各自独立提交：`010fb33`、`fb620eb`、`8b34b49`。本验收记录未提交。

### 实际 CLI 帮助命令

以下命令通过源码运行并退出 0：

```text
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
```

源码桌面入口曾把 `--help` 送入原生通知；desktop worker 修正后，`python -m project_health.desktop_app --help` 实际退出码为 0，帮助写入控制台。另一次较早的帮助调用曾被中断；后续独立原生诊断实例的正常 X 关闭已核实进程树与 `8766`/临时 `46281` listener 释放，但不据此冒称已追踪到早期被中断调用的 PID。

## 离线 GitHub 样例服务器

[`scripts/serve_offline_github.py`](../../scripts/serve_offline_github.py) 是仅绑定 `127.0.0.1` 的合成 REST 数据源，端口必须显式传入且限制在 1024–65535。默认仓库为 `fixture/studio-demo`，覆盖 `2026-03-01` 至 `2026-08-31` 六个完整月份，资源形状对应现有 GitHub REST 采集器。每个完整仓库月度样例含 6 commits、6 issues、6 pulls、3 contributors、6 releases。`fixture/unavailable` 固定返回 404，不重定向真实 GitHub。

fixture 只读取进程环境 `OFFLINE_GITHUB_TOKEN`，仅当 `Authorization` 与当前进程值匹配时返回合成资源；缺失或不匹配凭据安全失败。它不解析 `.env`，关闭请求日志，并对错误响应脱敏。只读 `/__fixture/status` 报告 dataset、边界、记录数和按仓库/资源累计的请求计数；读取 status 本身不增加计数。服务只提供数据源，不替换 `RepositoryCollector`、`GitHubClient`、Normalizer、指标/健康度计算或应用 API。

集成测试 `python -m pytest -q tests/test_offline_github_sample.py` 两次调用真实 `run_analysis`，不 mock pipeline 或指标；结果验证包括：

- 两次运行各写入 commits 6、issues 6、pull requests 6、contributors 3、releases 6；每次输出 2026-03 至 2026-08 共 6 行、每行 13 指标；
- baseline 与 calibrated 两份 health 文件关联正确仓库、run ID 和月份范围；两次 `source_run_id` 不同；
- `preflight_analysis` 时请求数为 0，缺少凭据返回 401，不可用仓库返回 404；
- 临时 raw 根中预存文件的 SHA-256 前后不变，运行输出不含 fixture Authorization 值；socket 守卫拒绝非 loopback 连接。

需要手动启动合成 fixture 时，可在受控 PowerShell 进程中执行以下命令。占位字符串必须换为本次临时合成值；不要使用真实 token：

```powershell
$env:OFFLINE_GITHUB_TOKEN = '<临时合成值>'
$env:GITHUB_TOKEN = $env:OFFLINE_GITHUB_TOKEN
$env:GITHUB_API_URL = 'http://127.0.0.1:18769'
python scripts/serve_offline_github.py --port 18769
```

## 浏览器端到端验收

### 环境与任务结果

使用 Codex 隐藏式 in-app browser 操作实际本地页面；浏览器插件未提供，但现成 CUA/IAB 可用，因此没有安装依赖或使用真实浏览器账户。尝试将 IAB 设为可见时，子代理环境报告 `IAB visibility is not supported in a subagent thread`；随后使用隐藏 tab 完成全部交互。页面加载的生产资源来自冻结副本，CSS/JS 分别为 `index-DyjAa2TW.css`、`index-kxklZr_I.js`。

服务初始归 desktop 管理，后在其确认未执行重启后由本验收任务接管。验收根为忽略的 `build/acceptance/plan55-browser-20260930`；其中无 `.env`，前端副本更新时仅复制/覆盖 `frontend/dist` 文件，保留旧静态 bundle 和 `data/`。最终 pair 为 app PID `10524`、fixture PID `3228`，父 PID `36912`，启动于 2026-09-30 15:54:30 +08，分别以 `python -m project_health app --no-open`、`python scripts/serve_offline_github.py --port 18769` 运行，监听分别归属 loopback 8765 和 18769。新 app `GET /` 返回 200，fixture dataset 标记 `synthetic=true`，启动后计数全零。

<a id="browser-job-success"></a>
初始预检使用 `fixture/studio-demo` 和固定窗口 `2026-03-01` 至 `2026-08-31`；预检前后五个源资源请求计数 delta=0。仅在明确点击创建后，成功 job `job-20260930t071033370794z-56ddc57c` 执行真实分析，run/batch `20260930T071033406097Z` 成功。看板展示 Mar–Aug 六行、13 个字段及 baseline/calibrated 两份 health；汇总 commit 6、PR merge 6、活跃贡献者峰值 1、contributor snapshot 3。首轮 fixture 状态中 `studio-demo` 五资源各收到 1 次请求。

成功运行对应文件在 fixture 重启前后的 SHA-256 一致：

| 合成输出 | SHA-256 |
| --- | --- |
| `metrics.jsonl` | `b10221fd865e85088b7285b72c355512cee690f8a49e69ff232f16ae19d9ed9a` |
| `health.json` | `d72e7248fa82fd5222564523e5918d303f35aca95736684162abd403ecc26170` |
| `health-calibrated.json` | `2ac8063badce48f9518b0f5bfb1c31f6063c003954573c2eef608c1c9907bd26` |

进入数据资料库后显示仓库数 1、运行数 2、累计月份 12、健康度可用 2；初始成功运行边界为 `2026-03-01 ≤ data < 2026-09-01`。刷新页面后选中的运行与六行数据仍可查看。

<a id="browser-job-partial-failure"></a>
随后显式创建混合任务：fixture/studio-demo 完成、fixture/unavailable 返回 HTTP 404，job job-20260930t072241720316z-513db3e6 在任务中心页面显示部分失败。混合任务后 studio-demo 每种资源累计 2 次；unavailable 仅 commits 资源 1 次，其余资源均为 0。

<a id="browser-job-retry"></a>
在该部分失败任务上实际点击“重试失败任务”，页面新建 job job-20260930t072615974024z-e50cc76f，内容仅为 fixture/unavailable；这证明页面执行了重试动作，而不是由 API 契约或状态映射推断。

<a id="browser-job-failed"></a>
新建重试 job 在页面中以失败结果结束，失败 1、成功 0，错误为固定 HTTP 404。原部分失败任务和原成功任务均留在历史列表。重试后 unavailable 的 commits 累计 2 次（混合任务一次、失败集重试一次），其他资源均为 0；studio-demo 的五类资源仍各累计 2 次。

CSS 修复期间成对重启了验收 app/fixture，并保持同一个隔离数据根。重启后 fixture 计数归零；重新载入页面后，任务中心仍显示总任务 3、成功 1、需处理 2、运行 0；资料库仍保留两条成功的 `fixture/studio-demo` run（共 12 月）。此后读取历史、切换月份、刷新页面未创建新任务；停止前 fixture 所有资源计数仍为 0。

### 响应式问题定位和修复

修复前在 390×844 实际页面中，`documentElement/body.scrollWidth=401` 而可用 `clientWidth=375`，出现整页横向溢出。DOM bounding boxes 与 computed styles 显示：窄屏 `.controls-grid` 只可用 321px，但含 `FluentSelect` 的内部 auto grid track 受 `width:100%` 最小内容宽度影响达到约 375px，从 x≈26.7 延伸到 x≈401.3。`.table-wrap` 的 930px 内容已有 `overflow-x:auto`，属于宽表自身滚动；顶部 `.view-switcher` 也使用自身横向滚动，不是整页溢出的根因。

第一轮只约束外层 grid 后，页面仍然是 401px；进一步检查发现 `.field` 内层 auto track 仍能撑开 `FluentSelect`。最终 CSS 在 `frontend/src/styles.css` 中限制窄屏控制网格为 `minmax(0,1fr)`，并让控制网格的 field 使用 `minmax(0,1fr)` 内轨和 `min-width:0`，宽表继续在自身容器内横滚。CSS 单文件提交为 `8b34b49`；最终资源重新 build 并复制到浏览器冻结副本后才进行通过性复测。

| 视口/交互 | 结果 |
| --- | --- |
| 390×844 | `innerWidth=390`；因纵向 scrollbar，document/body `clientWidth=375` 且 `scrollWidth=375`，没有整页横溢。controls grid 与 field 均为 321px，右边界 x≈348 |
| 月份选择器 | 弹层采用 fixed 定位，边界约 x=24.7..350、y=172..504，处于视口内；提供 2026-03 至 2026-08 六个月。选择 2026-05 与 2026-06 后看板实际变为 2 个月，重置筛选恢复 6 行 |
| 移动图表 | 健康度趋势、社区活跃度、协作度和响应度四个 `.chart-panel` 均不超过列宽；滚动查看时图形已渲染 |
| 移动宽表 | `.table-wrap` 宽 930px、client 349px、最大横滚约 581px；滚动到 `scrollLeft≈581` 可见 PR 合并率、Issue/PR 时长及 Release 等末尾列，页面 `scrollWidth` 仍为 375 |
| 1280×720 | 桌面尺寸复位后 document/body `clientWidth=scrollWidth=1265`；四个图表位于双列布局且右边界不越过页面，宽表在桌面列宽内 |
| 任务/资料库 | 刷新后的历史包含成功、混合部分失败和失败仓库重试三条任务；成功运行保留在资料库 |
| 浏览器控制台 | 浏览器可见 `warn`/`error` 日志均为 0 |
| 页面资源来源 | 检查到 2 个 loopback 静态资源和 1 个 data URI，外域资源元素 0。CUA 没有请求事件时间线，本记录不宣称完整网络抓包；源资源访问以 loopback fixture 计数核对 |

浏览器截图通过 CUA 工具输出以内联图像呈现，覆盖窄屏首页、月份菜单、图表、可横滚明细表、桌面看板、资料库和任务中心；截图未保存为仓库文件，因此没有虚构本地截图路径。初次修复不完整的 401px 横溢状态也曾截图记录；最终复测截屏显示页面无整页横向滚动条，而导航栏与宽表保留各自的局部滚动条。

### 清理

关闭本轮创建的 in-app browser tab 后，按最终 PID/参数/父 PID/启动时间再次核实 app `10524` 与 fixture `3228`，且确认端口 8765/18769 分别归属它们、仅绑定 loopback、fixture 计数为零。随后仅停止这两个验收 PID；最终它们均退出，两个 listener 均释放，隔离数据根仍存在。没有停止 desktop 的 native 进程或服务。18769 已交回 desktop 继续 native offline 链路。

## EXE 最终归档静态核对

当前 EXE 为 desktop worker 2026-09-30 16:02:58 +08 构建：版本 0.1.0，18,118,557 bytes，SHA-256 `803f2b38ceb853652b2f21b86dd8f879ee0243dba3063d9a60db2667846ad0cd`；构建时 `src/project_health/desktop_app.py` SHA-256 为 `d62d56377b2e325dea3b420a6931d0d610b96bf1e09da51fdce0e2ffa4128866`。此前 EXE SHA `4c153918bf382ec0487ac3a1cdf88c37b928c33df48306f6198cf051981bb255` 是包含 source help/文案修复但早于 CSS 修复的中间构建，已由当前构建替代。

对最终文件使用本地 PyInstaller CArchive/PYZ reader 静态扫描，没有解包到磁盘或启动 EXE：CArchive 119 项、1 个 PYZ、847 个 PYZ 模块、23,749 个递归 code objects、118 个 CArchive 资源项。以下必需资源和模块均存在：

- `pythonnet/runtime/Python.Runtime.dll`；`webview/lib/Microsoft.Web.WebView2.Core.dll`、`webview/lib/Microsoft.Web.WebView2.WinForms.dll`；x64/x86 `WebBrowserInterop`；`webview/lib/runtimes/win-{x64,x86,arm64}/native/WebView2Loader.dll`；frontend index 和 `config/health_models.json`；最终 CSS/JS bundle。
- PYZ 中 `webview.platforms.edgechromium`、`webview.platforms.winforms`、`pythonnet`、`clr`、`clr_loader` 均存在。DLL 相对路径与本机 pywebview/pythonnet 源码的加载布局相符；安装的官方 hooks 将资源收集到这些包内相对目录。
- 在递归 `co_filename`、CArchive 资源和 EXE 原始字节中，精确项目构建路径及当前 `USERPROFILE` 前缀均命中 0。fixture 测试 AST 中提取的 1 个合成 token 字面量在 PYZ 代码和归档资源中均命中 0；进程环境中的临时浏览器 token 未读取或落盘。归档中 `.env`、secret/credential 命名项、`data/` 条目均为 0。

这些是归档结构、内容和字符串的静态证据，不证明 native WebView 实际显示，也不替代下方记录的真实窗口和任务验收。

## 默认 native 桌面路径已通过；回退路径进行中

诊断实例在临时 child WebView2 环境下首帧显示有延迟，但同一窗口随后成功显示完整 dashboard，页面资源请求返回 HTTP 200。该诊断过程采用临时 CDP 端口 `46281`；正常 X 关闭后核实完整进程树退出，`8766` 与 `46281` listener 均释放。正式桌面配置的 `REMOTE_DEBUGGING_PORT` 为关闭状态，不把诊断端口作为日常运行入口。

最终归档 EXE 在默认 native 模式打开真实窗口，归档版本 `0.1.0`，SHA-256 为 `803f2b38ceb853652b2f21b86dd8f879ee0243dba3063d9a60db2667846ad0cd`。UI/可访问性读取确认使用 `fixture/studio-demo` 与最近 6 个完整月（`2026-03` 至 `2026-08`）。纯本地预检前后 fixture 的五类 GitHub 源资源请求数均为 0；明确确认后创建 1 个任务，任务中心结果为 1 success、0 queued/running、0 needs-attention，批次成功 1、失败 0，随后五类源各收到 1 次请求。看板显示 6 行 × 13 项月度指标，baseline 与 calibrated 两份 health 各覆盖 6 个月且都有分数；“在看板查看”导航成功，趋势与明细均显示 6 个月，汇总 commit 为 6、PR 合并为 6、contributor 快照为 3。该运行保存在忽略目录 `build/acceptance/plan54-native-final-20260930-v2`；job、batch report、metrics、baseline health、calibrated health 的 SHA-256 依次为 `8efd96c1bea6e80a15c9c0ed7684204dc82eb0b72f780def48b39854aaca4e24`、`9d31671513ed6982c0535a5db0e6497e0ee84639004db74671ff4b8e48ab4ec7`、`420e6be3ed5d09b6c53e726e42006a7a423c2d14377c54e2c5da6072ba84ac58`、`8136f3a2d6bed4b5aeab9de97b16fe421d867fe987899084a928925f167e9f4c`、`641a2b1bd65f787c62b56c8714b33a74d240a2b66233c3830a4b05e94d6888c5`。health 两份分别为 6/6 periods scored。

关闭 EXE 窗口后，UI 目标消失；PID `7612` 无存活进程或后代，`8766` 与临时 `46281` 均无监听，进程参数中远程调试标记计数为 0，已生成的数据仍保留。该结果覆盖默认 native 的真实预检、显式任务、结果查看/跳转与 X 关闭收尾。随后 `--browser` 模式以 PID `35952` 隔离启动并显示“浏览器应用运行中”的原生提示；Computer Use helper 无法确认当前 Edge 目标并要求停止后，desktop 未继续输入或改用其他工具，因此回退页面交互、提示框点击退出及 WebView2 故障视觉验收均未完成。PID `35952` 后已消失，`8766` 已释放，但由于无法观察提示框交互，不能证明该进程是由用户确认退出；desktop 最后核实 PID `7612/35952/2172/40700` 均无存活进程，`8766/18769/46281` 均无监听，native job 完成后 fixture 计数保持五资源各 1。WebView2 Runtime 缺失的实际故障分支未运行；桌面单测对提示、窗口失败清理和确认后的关闭逻辑有 fake 覆盖，但不替代真实 UI 验收。本节不把默认 native 主路径或源码测试替代为回退验收。

## 未覆盖/待补

- `--browser` 回退页面与提示框退出交互、WebView2 故障视觉验收未完成；Computer Use helper 要求停止目标不明的 Edge 操作后，desktop 没有改用其他工具绕过。随后 fallback 进程、fixture 与 `8766/18769/46281` listener 均已核实释放；这只证明资源清理完成，不证明用户确认退出路径通过。默认 native 主路径已通过。
- 目录 symlink 测试因权限跳过；没有以管理员方式放宽权限重跑。
- 真实 GitHub live 采集未获授权，因此没有连接真实 GitHub；本轮任务链路只使用合成 fixture。也没有运行 Docker、数据库/数仓、论文数据或个人标注流程。浏览器没有完整网络事件录制，只保留可见资源来源、console 与 fixture 计数证据。
- 最终截图只以内联形式留在验收任务记录，没有写入仓库。

## 本轮补充记录（2026-09-30）

本节追加原快照之后收到的核查，不回写前文当时的判断。

### Plan52 页面状态补验

本轮尝试用正确的 `cua.createBrowserTab('iab', <本地地址>, { visible: false })` 打开本地 `8769` 页面，返回 `Browser is not available: iab`；`getState()` 返回 `nodeRepl.fetch request failed`。页面没有打开，也没有创建任务、采集数据或产生截图。因此 `queued`、`running`、`interrupted`、`cancelled` 四种状态均仍缺真实页面呈现证据；自动契约测试不能替代此门槛。复验细节见[Plan52 状态补验记录](plan52_task_states_2026-09-30.md)。

### Plan53 Ctrl+C 与 CLI 边界

后续 C1 事件 API 调用成功但没有执行 shutdown，因此不能据此认定信号已送达。C2 的 `GenerateConsoleCtrlEvent(0, 0)` 触发 Uvicorn 完整 shutdown 日志并释放端口，但当时出现原始 `KeyboardInterrupt` traceback，Windows 退出码为 `3221225786`，暴露出 CLI 中断处理边界问题；C1 的具体成因未被证明。源码随后在 `cli._app_command` 捕获 `KeyboardInterrupt`，在 stderr 输出 CLI 提示行 `Local application stopped by Ctrl+C.` 并返回 `130`；Uvicorn 正常 shutdown 日志也会写入 stderr。该分支定向测试 `48 passed`，代码与测试单独提交为 `a13f670 fix(cli): handle local app interruption cleanly`。

C3 在 Python `3.12.10` / Uvicorn `0.52.4` 上真实运行 `python -m project_health app --no-open --port 18866`，仅进行本机只读 HTTP 检查，没有创建任务或采集。进程身份和启动时间门禁通过后，只向本轮 console 成员发送一次真实 `GenerateConsoleCtrlEvent(CTRL_C_EVENT=0, process_group_id=0)`；API 返回 true，应用以 `130` 退出。Uvicorn `Shutting down`、`Application shutdown complete`、`Finished server process` 各出现一次，CLI 提示一次；合并 app/helper 日志的 `Traceback`、`KeyboardInterrupt`、`CancelledError` 和绝对 Windows 路径计数均为 0。app/helper 均退出，`127.0.0.1:18866` 无监听，隔离 `data/` 事件前后均为 0 个文件且摘要相同，无 `.env`。因此 Plan53 实际 Ctrl+C 收尾门槛通过。逐轮证据见[Plan53 Ctrl+C 验收记录](plan53_ctrlc_2026-09-30.md)。

### 最新自动回归与 EXE 范围

- 根目录 `python -m pytest -q`：`466 passed`、`1 skipped`、`2 warnings`，`51.03s`。
- `python -m compileall -q src scripts tests`：退出码 `0`。
- 原验收列出的 12 条 CLI `--help` 命令在临时设置 `PYTHONPATH=src` 后为 `12/12`。当前开发环境未安装 src-layout 包，未设置 `PYTHONPATH` 的裸 `python -m project_health --help` 返回 `No module named project_health`；没有安装包或修改环境，因此不将裸命令记为已验证。
- 对归档 EXE 的只读 PYZ 检查未发现 `project_health.cli` 模块；该源码 CLI 修复不影响现有 EXE，无需重建。归档 SHA-256 仍为 `803f2b38ceb853652b2f21b86dd8f879ee0243dba3063d9a60db2667846ad0cd`，默认 native 实测只适用于该归档版本。

### 当前补验结论与未通过门槛

Plan53 的 C3 真实 Ctrl+C 门槛已经通过。其余未通过门槛如下：

1. **Plan52：** `queued`、`running`、`interrupted`、`cancelled` 四种任务状态仍无真实页面呈现证据。
2. **Plan54/55：** `--browser` 实际页面和原生提示确认退出、WebView2 Runtime 缺失故障路径仍未实测；默认 native 路径已通过，不覆盖这两项门槛。
3. **Plan55 外部条件：** 真实 GitHub 采集未获授权，仍未执行，不以离线 fixture 代替。

## 本轮补充记录（2026-10-01）

本节记录 2026-09-30 快照之后取得的新证据；前文仍保留其当时状态与结论。

### Plan52：四态真实页面验收通过

2026-10-01 在独立隔离 QA 根通过当前生产 Vue 页面和真实本地任务 runner 验收 queued、running、interrupted、cancelled，包含 UI 取消、重启恢复、刷新和 390×844 窄屏。页面 console/runtime/network 错误为 0，恢复后未配置凭据、未启动 queued worker；四态 job 记录、fixture 计数、七张截图和 app/fixture/Chrome/三个监听的清理证据见[Plan52 专项报告](plan52_task_states_2026-10-01.md)。因此，9 月 30 日所记 IAB 不可用导致没有真实页面证据的结论仍是当时准确状态，但已被本轮新页面证据补齐；Plan52 现已完成。

### 最终源码离线回归

源代码修复提交为 d3f0980；随后 b395e4e 只提交 Plan52 专项记录和截图，没有变更源代码。最终回归在 d3f0980 对应源码上，从新建的忽略 QA 空 cwd 执行，未全局禁用 dotenv，也未打开仓库根 .env；子进程继承配置名匹配项清理数为 0。全量 pytest 为 474 passed、1 skipped、2 warnings，49.42 秒，退出码 0。两条 warning 为 Starlette TestClient/httpx 弃用提示和 anyio BlockingPortal 别名弃用提示。初次隔离尝试因空 cwd 未将仓库根加到 sys.path，在导入 scripts.serve_offline_github 时退出 2；仅在该测试进程的 PYTHONPATH 追加仓库根和 src 后通过，没有改 pytest.ini 或业务代码。精确命令、日志位置和边界见[Plan55 回归报告](stage2_regression_2026-10-01.md)。

同一 Python 源码上 compileall 退出码 0，统一 CLI 12 条帮助入口 12/12 退出码 0。随后修正 UsageGuide.vue 对联网时机的说明，明确显式创建分析任务和明确重试失败任务都会访问 GitHub；改后 npm test 21 passed、0 failed，退出码 0，同源 npm run build 退出码 0，Vite 6.4.3 转换 578 个模块，dist/assets/index-D0CVVN8Q.js 的 SHA-256 为 58bbc6808cd8ba6c80c56ba3010084181c8e4bc14158d76c682ec38a5b6159be，仍有大 chunk 提示。计划 54 的候选页面复验是否使用并核对该资源，以其最终专项报告为准。scripts 与 packaging 两个独立根下递归 AST 解析 9 个 PS1，错误数 0，没有执行脚本。计划 55 白名单模式扫描分类、Git 忽略规则与 diff 检查证据记录在回归报告。

### Plan54：新候选实机验收更新（2026-10-01）

当前验收候选为版本 0.1.0，入口位于 [dist/windows-stage2-20261001/ProjectHealthStudio.exe](../../dist/windows-stage2-20261001/ProjectHealthStudio.exe)，文件大小 18,119,852 bytes，SHA-256 为 DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5，基于前端源码/资源提交 e988849。仓库原有 [dist/windows/ProjectHealthStudio.exe](../../dist/windows/ProjectHealthStudio.exe) 是仍在运行的旧包，大小 18,118,557 bytes，SHA-256 为 803F2B38CEB853652B2F21B86DD8F879EE0243DBA3063D9A60DB2667846AD0CD；两者版本号相同，需用路径和哈希区分。

当前候选的 native 离线链已完成：job job-20260930t190914413127z-eacd7cec 使用 2026-03 至 2026-08 的合成窗口，展示 13 项指标、baseline-v1/calibrated-v1 各 6 期，并成功跳转至看板。五类 fixture 资源各请求一次。末月合成结果为 57.33/60.37，页面显示 57.3 预警/60.4 稳定；这些分数只证明处理链路，不评价真实项目。标题栏关闭后精确候选进程数为 0、8774 监听为 0；fixture 已停止、18773 释放，QA 数据保留。逐文件输出 hash 与留存位置详见[Plan54 桌面回退与故障报告](plan54_desktop_fallback_2026-10-01.md)。

<a id="plan54-candidate-browser-confirmed"></a>
当前候选的 --browser 页面、使用说明和原生确认提示均已实际查看。2026-10-01 19:53:44Z，launcher PID 39716 仍在运行，候选进程 owner PID 32780，页面 HTTP 200。人工于 19:55:18.985Z 点击原生确认；19:55:20.185Z 已持有候选进程句柄并观察到自然退出，ExitCode=0，watchdog 未介入。退出后精确候选进程数为 0，8774 与 9235 均可独占绑定；Chrome helper PID 24216 仅在 finally 阶段精确清理，旧进程 PID 29376/40380 保持不动。截图：[浏览器使用说明](../assets/acceptance/plan54-candidate-browser-guide-2026-10-01.png)、[原生确认提示](../assets/acceptance/plan54-candidate-browser-prompt-2026-10-01.jpg)。

<a id="plan54-candidate-sdk-fault"></a>
独立端口 8774 的真实故障注入日志确认 WebView2 SDK CreateAsync 抛出 System.IO.FileNotFoundException，HRESULT 0x80070002。窗口没有因异步失败而白屏；30 秒 ready deadline 到期后显示诚实的初始化超时说明。提示显示期间，本地 HTTP 请求被拒绝且 8774 可独占绑定，表明应用服务已安全停机。该结果证明应用能处理初始化失败；它不证明系统物理上没有安装 Runtime。故障提示截图见[SDK 初始化失败提示](../assets/acceptance/plan54-candidate-sdk-init-failure-2026-10-01.jpg)。

此前 SDK 故障场景尝试由 watchdog 清理，不能算作用户确认退出。2026-09-30 20:52:48.537Z 启动同 SHA-256 的唯一名候选副本后，49 秒时窗口清单仍未返回唯一目标；20:55:16Z B 精确清理自有 PID 39580/40072，ExitCode=-1，8774 已释放，旧用户程序继续保护。没有候选窗口，ExitCode=-1 不代表自然确认退出，因此 SDK 故障提示的确认关闭仍未验收。旧用户实例的 8766 始终受保护。

此前旧版关闭后的隔离复验中 Sky inventory 为 0 且没有点击。后续 SDK 人工协助轮于 04:27:22.059Z 启动；04:29:28.310Z 候选父子 QA 进程仍在运行，8774 TCP 连接失败且独占绑定成功。该轮未收到截图或用户确认回报；04:39:22.770Z 验收启动器的 watchdog 结束候选父进程 PID 20424，ExitCode=-1。操作员于 04:42:57.584Z 按精确路径与启动时间清理残留子进程 PID 28280，04:42:58.122Z 候选进程数为 0、8774 可独占绑定。该 watchdog/QA 清理不代表产品正常退出，不证明用户看到了提示，SDK 故障提示下的自然确认退出仍待验；详细记录见[Plan54 桌面回退与故障报告](plan54_desktop_fallback_2026-10-01.md)。旧用户实例 8766 始终受保护。


使用新版前先关闭旧程序，再启动本轮新候选；两版都默认监听 127.0.0.1:8766，并使用 %LOCALAPPDATA%\ProjectHealth 数据根，不要同时运行，也不会自动迁移用户数据。真实 GitHub 采集未执行。

<a id="plan54-sdk-confirmed-exit"></a>
### Plan54 SDK 故障提示确认与自然退出（最终补充）

本轮最终候选为 `dist/windows-stage2-20261001/ProjectHealthStudio.exe`，SHA-256 为 `DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5`。在隔离的 8774 端口和不存在的 Runtime 覆盖目录下，WebView2 SDK `CreateAsync` 返回 `System.IO.FileNotFoundException` / HRESULT `0x80070002`；30 秒 readiness timeout 后显示完整的初始化超时提示。提示图为[SDK timeout prompt](../assets/acceptance/plan54-candidate-sdk-timeout-prompt-2026-10-01.png)，SHA-256 `BE769D111CA4DAFC289349812A5F69C1B1DE199CFB66E61CE9E17A598C9333C9`。该故障注入不证明系统物理上缺少 WebView2 Runtime。

候选于 `2026-10-01T08:12:40.7401034Z` 启动，`2026-10-01T08:13:20.3232557Z` 自然结束。用户确认已在查看上述截图后点击“确定”；点击的具体时刻没有记录。候选 EXE ExitCode 为 1，launcher/wrapper ExitCode 0 单独记录；watchdog 与 tree kill 均为 false，输出捕获完成。C 于 `08:18:46Z` 独立复核已知 candidate PID `38316` 和 launcher PID `40540` 均已退出，同候选路径进程数为 0，8774 独占绑定成功并立即释放；候选 SHA 与 DB5 身份一致。此次没有记录 onefile 子 PID 或可核实的父子关系，不据此声称逐 PID 核验了子进程。提示图、候选运行与自然 ExitCode 1 证据由 `c186cc0` 记录；用户确认点击“确定”由 `11332b2` 补记。此前以 watchdog 或操作员强制清理结束的失败轮次仍保留在上文，不计作自然退出。
