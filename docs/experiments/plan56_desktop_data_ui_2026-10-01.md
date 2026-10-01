# Plan56：桌面端查看已有项目结果

日期：2026-10-01

状态：Plan56 验收完成。数据访问边界修复、独立 workspace、DFC04F 原生包及 `.lnk` 配置、真实浏览器页面/空态交互、原生窗口自然退出和数据/端口收尾均通过；历史截图根因不可追溯，未据此推断。

## 目标与边界

为 Windows 原生桌面 EXE 提供独立 workspace，使看板能够读取当前已有的 curated 聚合结果。仓库 `data/curated/` 保持原始权威数据；workspace 是这批结果的本地副本。本专项的数据准备没有启动 EXE；后续实机验收已使用同一候选程序与该 workspace。Plan56 不新增后端导入 API、不改用户凭据或全局环境变量，也不自动采集数据。

原始“无数据”截图对应的 EXE、数据根及当时进程没有可追溯记录，因此无法判定该次空屏的历史根因。当前只读数据盘点不能证明截图中的实例曾读取这些结果，也不能据此概括其他无数据状态的原因。

## 只读数据盘点

- 当前 `/api/v1/runs` 清单列出的 15/15 个分析运行均可用；文件级来源映射已记录在下方 manifest。
- 当前默认 `%LOCALAPPDATA%\ProjectHealth` 数据根可见 2 个有效运行：`django/django`（`20260920T132619691847Z`）和 `fastapi/fastapi`（`20260920T132244454524Z`）。各有 12 个月指标，覆盖 2024-01 至 2024-12，且 `health.json` 有效。
- 上述 2 个运行是当前默认根的盘点结果，不代表原截图所用 EXE 或数据根包含它们。

## 独立聚合数据快照

| 项目 | 记录 |
|---|---|
| 源目录 | `data/curated/` |
| workspace | `dist/windows-plan56-20261001/workspace/` |
| 复制范围 | 15 个分析运行目录中的 `summary.json`、`metrics.jsonl`、`health.json` 和存在时的 `health-calibrated.json` |
| 文件数与大小 | 59 个文件，365,332 字节 |
| 校验 | 每个文件复制前后 SHA-256 相同；目标此前不存在；白名单外文件数为 0 |
| manifest | `dist/windows-plan56-20261001/plan56-source-manifest.tsv` |
| manifest SHA-256 | `AD8952146F6C8DE7BA2C1DCEB5C5ADBA3247668356163D4BB9F9FCCAF3A932F6` |

Manifest 只包含相对源路径、workspace 相对路径、SHA-256 和来源标签，不包含 JSON 内容。快照没有复制 `.env`、raw、annotations、reports 或其他文件。原始仓库数据未被修改。

桌面进程以该 workspace 为 `--project-root`；本次快照不含 `.env`，用于本次入口的进程环境也没有 `API_DATA_BACKEND` 覆盖，因此这次 workspace 读取现有 `files` 数据。原始 `data/curated` 没有被应用写回，59/59 文件验收前后哈希一致。本轮原生验收只查看已有结果，没有创建任务；任务输出写入边界不属于本轮实机验收范围。

## 已发现的数据访问边界

只读源码复核发现，原实现会在请求中从 `Path.cwd()/.env` 加载 dotenv。修复提交 `c44a700` 仅让显式 root 请求跳过这项 cwd dotenv 加载；本地显式 root、进程环境 `API_DATA_BACKEND=mysql` 和普通 API 行为保持兼容，没有设置全局默认 `files`。在该 workspace 无 `.env`、进程环境无 `API_DATA_BACKEND` 覆盖的本次条件下，应用使用原有默认配置读取 files。

目标测试 30 项通过；全量 Python 测试输出为 `477 passed, 1 skipped, 2 warnings in 55.37s`，退出码 0。测试使用现有 Python 3.12.10/Pytest/FastAPI 环境，从新的 ignored 空工作目录执行，并通过 `PYTHONPATH` 指向仓库 `src`，避免加载仓库根 `.env`。可复现命令为 `python -m pytest -q <repo>/tests`（从该空工作目录运行）。2 条弃用警告来自 Starlette/httpx 与 AnyIO；`-q` 输出未记录 skip 原因，本轮没有保存本地日志文件。21 项前端测试与 Vite build 均通过。C 独立复核了代码与 59 个文件的 manifest。本专项、构建与实机验收均未读取真实 `.env` 或真实凭据；新增 backend 测试只在隔离目录使用合成 `.env` 配置验证路径行为。

## 新包与原生入口

| 字段 | 实测值 |
|---|---|
| EXE | `dist/windows-plan56-20261001/ProjectHealthStudio.exe` |
| 快捷方式 | `dist/windows-plan56-20261001/ProjectHealthStudio-已有项目结果.lnk` |
| Arguments | `--project-root "D:\作业\毕设\项目\dist\windows-plan56-20261001\workspace"` |
| WorkingDirectory | `D:\作业\毕设\项目\dist\windows-plan56-20261001\workspace` |
| 界面 | 原生桌面窗口 |
| 版本与文件大小 | `0.1.0`；18,147,702 字节 |
| SHA-256 | `DFC04FF780AE87BB7FFE6CE9DA8194B5F813EA64A98B6217C6500DDFE1CF4B8D` |
| manifest SHA-256 | `AD8952146F6C8DE7BA2C1DCEB5C5ADBA3247668356163D4BB9F9FCCAF3A932F6` |

快捷方式 TargetPath、Arguments、WorkingDirectory 和 IconLocation 经元数据核对；它本身不写入凭据或环境变量。原生验收使用同一 EXE 与同一 `--project-root` 配置。直接双击 EXE（不经 `.lnk`）仍读取 `%LOCALAPPDATA%\ProjectHealth`，本轮该默认根盘点到 2 个有效分析运行；这不代表其他用户的默认根一定包含报告。要查看这份 15-run 快照，请使用该 `.lnk`。

打包使用仓库中已安装的依赖和独立 ignored staging 目录 `build/acceptance/plan56-package-20261001`，没有运行会清理既有 `dist` 目录的标准脚本。Vite 通过 `envDir: false` 构建，并将 `VITE_API_BASE_URL` 设为空字符串以使用同源 `/api/v1`；未读取 `.env`。PyInstaller 使用独立 `distpath`/`workpath`，成功生成后非覆盖复制到新候选路径，保留已有 59-file workspace 和两个旧 EXE。构建记录了 3 个缺失 hidden-import 警告：`pycparser.lextab`、`pycparser.yacctab` 和 `tzdata`；构建退出码为 0。源码提交为后端边界修复 `c44a700` 与前端筛选/空态修复 `1b4e5cf`。

## 浏览器页面与空态验收

### 已有数据和响应式布局

真实浏览器页面的 UI 检查通过。报告没有复制成一份“整轮 PASS”：原 harness 把正常 signal exit 的 `exitCode=null` 当成失败，因此旧汇总保留 helper-level FAIL；页面断言及独立 PID/端口收尾检查单独记录为通过。

- 汇总记录：[ui-qa-summary-edge-escalated-d6.json](../../build/acceptance/plan56-dashboard-realdata-20261001-a1/ui-qa-summary-edge-escalated-d6.json)
- 对齐截图：[realdata-aligned-wide.png](../../build/acceptance/plan56-dashboard-realdata-20261001-a1/screenshots-edge-escalated-d6/realdata-aligned-wide.png)
- 有数据筛选宽屏截图：[realdata-filtered-wide.png](../../build/acceptance/plan56-dashboard-realdata-20261001-a1/screenshots-edge-escalated-d6/realdata-filtered-wide.png)
- 有数据筛选窄屏截图：[realdata-filtered-narrow.png](../../build/acceptance/plan56-dashboard-realdata-20261001-a1/screenshots-edge-escalated-d6/realdata-filtered-narrow.png)

1600×1200 视口下两个筛选控件顶部均为 y=377、高 42px；选择 `fastapi/fastapi` 的 2024 run 后可见 12 个月，筛选 2024-01 至 2024-03 显示 3 行，baseline 为 89.0、calibrated 为 89.7。表格 13 列是月份标签加 12 个展示值，不是 13 个活动指标字段；API 的 13 个活动指标字段保持原样。390×844 视口下 document/body 宽度均为 375px，没有页面横向溢出；顶部导航栏自身有局部横向滚动。

### 真正空态和导航按钮

- 真正空数据检查摘要：[ui-qa-empty-only-e7b.json](../../build/acceptance/plan56-dashboard-realdata-20261001-a1/ui-qa-empty-only-e7b.json)
- 空态宽屏：[empty-state-wide.png](../../build/acceptance/plan56-dashboard-realdata-20261001-a1/screenshots-empty-only-e7b/empty-state-wide.png)
- 空态窄屏：[empty-state-narrow.png](../../build/acceptance/plan56-dashboard-realdata-20261001-a1/screenshots-empty-only-e7b/empty-state-narrow.png)
- 两个按钮实际点击摘要：[ui-qa-empty-actions-e8.json](../../build/acceptance/plan56-dashboard-realdata-20261001-a1/ui-qa-empty-actions-e8.json)
- 按钮点击前：[empty-before-actions-wide.png](../../build/acceptance/plan56-dashboard-realdata-20261001-a1/screenshots-empty-actions-e8/empty-before-actions-wide.png)
- 新增分析入口：[analysis-action-wide.png](../../build/acceptance/plan56-dashboard-realdata-20261001-a1/screenshots-empty-actions-e8/analysis-action-wide.png)
- 查看使用说明入口：[guide-action-wide.png](../../build/acceptance/plan56-dashboard-realdata-20261001-a1/screenshots-empty-actions-e8/guide-action-wide.png)

e7b 使用真正空根，`runs=0`；两个筛选控件禁用、两个空态导航按钮可操作；宽屏与窄屏都无页面溢出，console errors 为 0、外部 HTTP 请求为空。浏览器和 API 正常退出，PID 不存在且 8774/9235 已释放。e7b 的 390×844 窄屏 PNG 主要显示上部筛选区，动作卡片位于屏幕下方；两个按钮实际点击由 e8 宽屏独立完成。e8 实际点击“查看新增分析”和“查看使用说明”，页面导航后回到看板继续打开说明；非 GET 请求、console errors 和外部 HTTP 请求均为 0。初始 harness 清理失败记录继续保留，与 e7b/e8 的通过结果分开，不概括为整轮通过。

## 原生 EXE 实机验收

原生窗口使用上表中的 DFC04F 包和隔离 workspace；API ready 时列出全部 15 个分析运行。默认选择 Django 12 个月；切换 `fastapi/fastapi` run `20260920T132244454524Z` 后，2024-01 至 2024-05 显示 5 行、13 列（月份加 12 个展示值），baseline 88.7、calibrated 89.2，最新健康度 93.8。

- 运行元数据：[candidate-run.json](../../build/acceptance/plan56-native-20261001-f1/candidate-run.json)
- 原生页面截图：[native-fastapi-2024-01-05.jpg](../../build/acceptance/plan56-native-20261001-f1/native-fastapi-2024-01-05.jpg)，SHA-256：`3b8b4e94e8017a3177be10210404df10a623839c3544c7b2c02a833c40aee749`

视觉验收子代理于 13:09:06 UTC 通过 Sky Alt+F4 正常关闭。候选 EXE 自然以 ExitCode 0 退出（13:09:09.4854109 UTC），watchdog 未介入；launcher 与候选 PID（18448、38936）均不存在，同镜像路径进程计数为 0、未知进程为 0。8774 在 13:12:06 和 13:14:26 UTC 独占 bind 成功，9235 在 13:15:18 UTC 独占 bind 成功；workspace 的 59 个 curated 文件验收前后 SHA-256 为 59/59 一致，缺失和差异均为 0。

关闭日志有一条 pywebview 临时用户数据目录清理 `WinError 3`，提示要删除的临时目录当时已不存在；这是清理警告，不改变 EXE 自然 ExitCode 0 和进程/端口收尾结果。

## 边界与历史

本轮浏览器页面检查是普通浏览器页面；它不代表 EXE 的 `--browser` 回退模式已验证，Plan56 不新增此门槛。Plan54 的 WebView2 回退提示、自然退出和人工确认历史单独记录在[Plan54 桌面回退验收记录](plan54_desktop_fallback_2026-10-01.md)，本计划不重验或改写该历史证据。

原始“无数据”截图所用 EXE、数据根和当时进程没有可追溯记录，因此旧截图的空屏根因仍不可判定。本次 Plan56 只证明该独立 workspace 可显示所复制的 15 个已有分析运行；它不把这批文件说成旧截图实例当时已读取的数据，也不推断其他空态的原因。

## 最终文档与提交边界

数据访问修复与前端修复分别提交为 `c44a700`、`1b4e5cf`。最终文档范围限定为 README、Windows 指南、本记录和根目录的 task_plan、progress、findings 六份 Markdown；不包含生成数据、EXE、快捷方式或浏览器 profile。

源码四文件的限定敏感特征检查由只读子代理完成。最后文档子代理触发额度限制后，root 使用本地标准库脚本完成六份 Markdown 的最终检查：87 个本地链接、2 个 Markdown 锚点均有效，另计 1 个外链且未联网验证；8 类高置信敏感格式均为 0 个候选。检查只读取公开文档文本及链接目标的存在性，不读取真实 `.env`、数据正文或 profile。[本地检查摘要](../../build/acceptance/plan56-docs-final-20261001/docs-check.json)保存在被 Git 忽略的验收目录，可用同目录的 `check_docs.py` 重复执行。
