# 开题五维探索批次：接入与局部验收（2026-11-06）

本轮从 `4e2a3cb` 继续，向受保护控制接口及比较页面接入独立的单月探索性批次。选择的数据须属于当前资料库；指标、方向和是否允许补零计入总分由使用者明确指定，少于五项目时须自备历史基期。输出保留来源和限制，不写入旧成果或更改旧模型。

## 实际验证

- 隔离合成后端及旧控制接口联合测试：71 passed、1 skipped、3 warnings；skip 为环境无法创建符号链接；两条第三方弃用警告和一条 pytest 缓存路径写入警告。另有新端点走正式挂载路由的隔离测试 5 passed、2 条第三方弃用警告。首次受限环境 TestClient 卡在 Windows socket 初始化，单独审批后隔离运行通过。
- 前端定向测试 56 passed；生产构建在独立 `build/acceptance/proposal-ui-20261106-review-r4/frontend-dist/` 成功，有超过 500 kB 的 chunk 提示。首次受限构建遇到路径 realpath EPERM，使用新目录重试通过，没有覆盖现有发布包。
- 独立 Chrome 页面组件检查使用评分代码处理合成资料后的固定响应，并非前后端联调：缺失策略未选择、空资料库、错误、配置变更清除、取消和迟到响应、宽窄屏及雷达图显示均检查；390 px 下无整页横向溢出，无 console/pageerror。首次检查发现英文限制和长小数问题，修复后复验；临界值 39.9996 由验收脚本单独注入，显示未跨越等级阈值。主代理复核复验宽窄结果截图。
- 原始复验记录位于 `build/acceptance/proposal-visual-2026-11-06-b/qa-final.log`，截图 `desktop-result.png`、`mobile-result.png` 等；首轮记录在同级 `proposal-visual-2026-11-06-a/`。首次脚本的指标与固定响应不一致，已对齐重验；复验脚本最初舍入预期写错，修正后通过。原始失败保留。因本机端口受限，最终页面由 Playwright 路由加载隔离构建文件；先前自有 Vite 服务已停止，退出码为 1（Ctrl+C），不能据此声称正常退出。

## 限制

该结果不证明模型准确或开题整体完成。每维仍只选一个指标，历史数据来源及指标适用性未验证，补零会影响同批其他项目。未完成完整 App 导航与真实 API 的浏览器端到端、真实数据或联网采集、新版桌面 EXE、其他浏览器、趋势跨期可比性、真实采集断点接线或 MySQL 按月分区验收；这些均不能从组件测试推断为通过。

## 按月留存复验

2026-11-22，保留现有单月计算入口并新增显式保存、按月查询和重开。记录按自然月分目录，包含版本、计算请求、服务端结果与内容摘要。相同输入和结果重复保存复用原编号。重算发现页面所依据的来源已变化时拒绝保存。读取历史结果时，来源变化会保留保存时的评分和不可复核提示。[操作和接口](../proposal_curated_scoring.md#按月保存与读回)

最终后端相关回归 35 项通过、1 项因无法创建符号链接跳过，另有两条既有依赖弃用警告。覆盖同月多个批次、重复保存、来源变化与缺失、已保存文件篡改、工作区标识和保存期间外部改动。旧趋势的存储、迁移和历史基期回归也通过。前端 569 项通过，独立生产构建成功，仍有包体积提示。[后端](../../build/acceptance/al22/batch-store04/results.log) · [前端](../../build/acceptance/al22/batch-ui-npm-final.log) · [构建](../../build/acceptance/al22/batch-ui-build03.log)

真实 Edge 选择五个公开仓库的 2026-02 成果后，页面计算的五个综合分与已核对的试验结果逐项一致。计算后改动隔离副本的来源，保存被拒绝。恢复原字节后保存成功，刷新页面可按月查询和重开。再改动副本时，重开显示原五个分数及来源变化提示。已审阅宽屏评分和 390 像素历史查询，两处均可读，窄屏无横向溢出。磁盘记录的五个分数与页面及独立复算一致。[已保存列表](../../build/acceptance/al22/batch-browser04/02-history-saved-wide.png) · [重开评分](../../build/acceptance/al22/batch-browser04/03-reopened-score.png) · [窄屏](../../build/acceptance/al22/batch-browser04/04-history-mobile.png) · [交互回执](../../build/acceptance/al22/batch-browser04/results.json)

早期验收包括控件定位超时、来源不匹配时返回状态的统一，以及夹具补齐原看板默认模型。最终只有预期的一次来源变化拒绝与可选贡献结构 404，页面错误和外部请求为零。浏览器退出 0，服务停止并释放 57221，五仓的 15 份试点输入摘要匹配。本节为源码运行的本地文件模式验收。MySQL 按月批次及新包原生仍待验。[退出和保护核对](../../build/acceptance/al22/batch-browser04/exit.json)

## MySQL 月度批次实库复验

2026-11-22，使用临时 MySQL 8.4.11 和独立 Edge。先用 `6b872e5` 初始化旧表并导入已有合成三层资料，再用当前源码初始化。旧月度库版本保持为 1，旧目录记录和一次月指标查询在两个版本读回一致。

实际页面计算五个公开仓库 2026-02 的综合分，逐项与独立复算一致。将验收库的 writer 密码临时换错后保存，本地结果已写入，页面给出数据库失败提示。恢复后点击重试，只新增一条同编号的数据库记录，与本地快照逐字节一致。暂移本地快照并刷新页面，Edge 仍能在同一月份查到该批次，重开得到相同的五个评分。已审阅宽屏和 390 像素截图。页面无脚本异常或外部请求，三次 404 来自样本缺少可选贡献结构。[实库回执](../../build/acceptance/pb22/mysql3/result.json) · [失败提示](../../build/acceptance/pb22/mysql3/01-database-fallback.png) · [数据库重开](../../build/acceptance/pb22/mysql3/03-mysql-reopened-score.png) · [窄屏查询](../../build/acceptance/pb22/mysql3/04-mysql-history-mobile.png)

接口另验证工作区隔离、两个月各自建分区并按月读回、只读账号禁止写入。人为改坏验收库的一条摘要后，查询标记损坏且重试不覆盖，已有本地副本仍可读。保留首次旧版导入错误，真实 PR 内容触发了连接器对 SQL 文本的误处理。改用预编译参数传递数据后，原样导入 `sharkdp/hyperfine`，五类原始记录均逐字节还原。[首次错误记录](../../build/acceptance/pb22/mysql2/run.log) · [MySQL 参数传递说明](https://dev.mysql.com/doc/connector-python/en/connector-python-api-mysqlcursorprepared.html)

五仓共 15 份试点输入摘要保持一致。临时容器停止成功并已移除，数据库和浏览器服务的本机端口均释放。此次使用已采集的公开仓库资料，当前 Windows 包的同一界面流程待实机验收。[清理回执](../../build/acceptance/pb22/mysql3/result.json)

改用预编译参数后重新运行后端定向回归，32 项通过，1 项因系统无法创建符号链接而跳过。前端 569 项通过，生产构建成功，保留既有包体积提示。[后端定向](../../build/acceptance/pb22/tests2/results.log) · [前端回归](../../build/acceptance/pb22/frontend-tests.log) · [生产构建](../../build/acceptance/pb22/frontend-build.log)

独立目录的完整后端回归中，首次未将包路径和统一编码传入命令行子进程。调整后一次全量运行有 2116 项通过，12 项因系统权限或平台跳过，剩下的 1 项断点恢复测试因子进程找不到测试辅助模块失败。补齐测试目录后，该项单独重跑通过，两条第三方弃用警告仍有记录。[全量回归](../../build/acceptance/pb22/full3/results.log) · [断点恢复补跑](../../build/acceptance/pb22/resume-check/results.log)
