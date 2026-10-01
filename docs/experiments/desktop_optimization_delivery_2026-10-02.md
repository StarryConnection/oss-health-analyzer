# 桌面优化计划 57–60 交付与验收

日期：2026-10-02。开工源码：`6add30b`。

状态：源码审查及回归通过，最终打包/原生验收中。下表是本轮验收台账；未取得当前证据的项目均保留待验，Plan56历史结果不代替本轮验收。

## 范围与基线

本轮依据[桌面优化路线图](../plans/desktop_optimization_roadmap_2026-10-01.md)，完成已有curated成果的选择、预览、安全导入与查看，补齐工作区状态、版本/构建身份与可重复打包交付。CLI和桌面复用应用服务；保留原始数据、标注、旧包和可选MySQL配置。

开工工作树和暂存区均为空。实际盘点为7个仓库、15个分析运行、59个聚合文件、365,332 bytes，三个旧EXE存在且与Plan56哈希一致。完整保护清单存于`build/acceptance/plan57-60/baseline.json`，中途复核全部不变。本轮未授权联网采集、数据库/集群启停、凭据变更或报告通用导入。

## 验收台账

| 计划 | 当前状态 | 所需证据 |
|---|---|---|
| 57 共享导入服务 | 通过 | 单元/API/CLI测试覆盖四文件白名单、必需文件/身份/月份/模型、整批预检、重复/冲突、复制中源变化/目标变化/取消、提交/manifest失败回滚与清理失败标记；Windows junction及真实跨进程锁已测 |
| 57 桌面与CLI链路 | 待验 | 同一服务的输出对照；真实本地选择→预览→导入→API→Vue→原生页面；源/副本哈希及来源 |
| 58 状态和选择体验 | 浏览器通过，原生待验 | 真实API为15运行/230月份，2013-06至2026-07；缺可选calibrated、空根、注入失败重试、4个旧响应延迟的快速切换均通过 |
| 58 视觉与响应式 | 浏览器通过，原生待验 | 子代理真实Edge完成9场景、11图逐张核看；390px文档/body宽均390，运行选项局部滚动、搜索2项；非预期错误0 |
| 59 构建与启动身份 | 待验 | 版本、源码提交、dirty/build id、EXE SHA-256；快捷方式回读；工作区恢复/显式参数优先级 |
| 59 生命周期 | 待验 | 端口冲突安全失败；自然退出记录与独占端口释放；只清理本任务进程 |
| 60 自动回归 | Python/前端/脚本通过，正式构建待验 | 隔离cwd最终519passed/1skipped/2warnings；前端26测试与生产build；PowerShell5.1/7日志exit0/7和新目录边界fixture通过 |
| 60 最终交付 | 待验 | 最终EXE完整原生链路和关闭；输入/旧包哈希不变；文档链接/限定秘密特征扫描/Git限定提交 |

## 子代理职责和工具

用户本次确认`gpt-6-luna / max`。后端、前端、桌面/打包子代理各自拥有明确文件范围；主代理协调契约、审查、复核证据并提交。视觉/交互验收由子代理执行。

本会话未列出Browser技能，浏览器验收使用现有Playwright并记录这一原因。原生验收使用已提供的Computer Use运行时；构建、HTTP 200和AX文本均不能单独证明视觉通过。

## 构建、测试和提交记录

后端冻结前定向138 passed，最后原生根junction修正的受影响定向115 passed。桌面/构建身份定向44 passed。最终全量在`build/acceptance/plan57-60/regression-cwd`运行，无环境文件，测试子进程清除项目凭据/查询配置并显式files；`PYTHONPATH`含仓库根与src。命令为`python -m pytest -c <repo>/pytest.ini <repo>/tests -q -rs`，结果**519 passed、1 skipped、2 warnings，59.27秒，exit 0**，日志`build/acceptance/plan57-60/pytest-final.log`。唯一skip为`tests/test_local_app.py:235`：主机不可创建directory symlink；Windows junction测试已实际执行。警告是Starlette TestClient/httpx及anyio BlockingPortal别名弃用。初次收集因只放src而找不到`scripts.serve_offline_github`，仅纠正测试PYTHONPATH后通过，原日志保留。

前端**26/26测试**与同源Vite build通过，JS `index-DwbH9j9z.js` SHA-256 `0fddfaec453bf3578032bc09a73313cbace182dfd99a0c8c7f09543f8acc8389`。Vite提示主chunk为1,262.73 kB，大于500 kB建议值；本轮未加入拆包优化。

脚本实际fixture通过新dist/build父目录创建、越界输出拒绝、已有输出sentinel保护，以及PowerShell 5.1.26100.9444 / 7.6.5 下native stdout/stderr与exit 0/7捕获。真实构建日志、sidecar和提交在正式包就绪后填写。

最终`compileall`覆盖src/tests/scripts，退出0；统一CLI的12条help（含curated-import）及desktop help，共13条全部退出0，记录在`build/acceptance/plan57-60/compile-cli.json`及`desktop-help.log`。两份本轮PS1 AST解析错误均0，记录在`scripts-static.json`。限定12份Markdown共124个本地链接/锚点通过；扫描本轮43份变更文本的两个敏感特征候选分别是文档隐藏输入变量和合成、明确不得复制的.env夹具，没有真实秘密值。

已创建三个限定功能提交：`3a6b8a4`（共享导入/控制/CLI与版本身份基础，14文件）、`11594e6`（Vue工作区/状态/标签与生产环境行为，11文件）、`5a700fd`（native chooser/恢复/重开与独立打包，7文件）。测试覆盖的是三者合并后的冻结源码。EXE生成目录与真实数据没有纳入Git。

## 浏览器子代理验收

复验脚本与结果在`build/acceptance/plan58-ui-20261002/plan58_ui_qa.mjs`、`acceptance.json`。11张截图位于其`screenshots/`，各图SHA及逐图视觉标记保存在JSON。真实数据是源聚合文件的隔离副本；没有模拟native picker/import/switch。

覆盖真实看板、可选calibrated缺失、快速切换、工作区状态/浏览器说明、390px资料库和运行菜单、一次注入503恢复、设置源码模式及空工作区。缺可选模型的真实404与注入503各有一条预期网络/console提示，非预期HTTP/console/pageerror/requestfailed均0。源码身份接口显示null commit/dirty的原因是QA子进程PATH刻意只有Python和Windows目录，没有Git；仅证明未知来源如实显示“源码运行”。主代理在正常Git可达PATH下已核对源码产品0.2.0、开工commit6add30b、dirty=true，最终EXE身份另验。

浏览器harness用SIGTERM结束自身两个服务，PID40020:8778、PID14844:8779，exit_confirmed=true、两端口释放；exit_code=null、signal=SIGTERM。此项是受控测试清理，不能算自然退出0。最终原生正常关闭另列。

## 本轮限制与历史证据

Plan54/55/56的历史验证仍按原日期和包身份保留；本轮只重新验证受影响范围。报告没有纳入第一版导入契约，相应为空时须说明原因。MySQL/Hive是既有可选链路，本轮不启动或迁移它们。
