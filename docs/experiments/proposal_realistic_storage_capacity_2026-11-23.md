# 高活动仓库的采集规模与分月存储复验 · 2026-11-23

## 公开历史记录的样本量

按规模名单查询 8 个待采仓库在 `2024-11` 至 `2026-10` 的公开归档事件。该查询使用 ClickHouse 官方公开演示数据，只获取按仓库及事件类型聚合的计数和观测时段。PR 打开事件用于估计大仓的原始载荷，正式仓库窗口继续以 GitHub REST 的实体列表及分页回执核对。Contributor 仍是正式采集时的快照。[公开数据来源](https://clickhouse.com/demos/explore-github-with-clickhouse-powered-real-time-analytics) · [查询](../../build/acceptance/hv23-1645/public-archive-activity.sql) · [回执](../../build/acceptance/hv23-1645/public-archive-activity.json)

| 待采仓库 | 观测到的 PR 打开事件 |
| --- | ---: |
| `fastapi/fastapi` | 1,051 |
| `django/django` | 1,338 |
| `pandas-dev/pandas` | 2,006 |
| `home-assistant/core` | 13,646 |
| `kubernetes/kubernetes` | 4,015 |
| `llvm/llvm-project` | 35,256 |
| `microsoft/vscode` | 11,049 |
| `rust-lang/rust` | 9,512 |

## 五类记录的实测字节量级

按修订稿分项生成 12 万条提交、3 万条 Issue、2 万条 PR、4,000 条贡献者快照和 2,000 条 Release，合计 **176,000 条**。各类 JSON 行大小参考已验证的公开样本，20 仓各 24 个月，原始文件合计 **1,031,464,000 字节**。采用干净基线 `9af87a0`、独立目录与进程内模拟分页，禁用网络。运行通过所有 480 个月和投影索引核对，独立复算 1,920 个月度计数。[合成输入与分段](../../build/acceptance/hv23-1645/payload-benchmark/formal/evidence.json) · [独立月份核对](../../build/acceptance/hv23-1645/payload-benchmark/formal/independent-month-check.json)

| 阶段 | 本地实测 |
| --- | ---: |
| 模拟采集和原始落盘 | 14.497 秒 |
| 清洗 | 14.157 秒 |
| 指标 | 6.570 秒 |
| 评分 | 0.465 秒 |
| 原始月投影 | 21.498 秒 |
| 处理层与指标月投影 | 58.056 秒 |
| 全部处理和投影，含流程开销 | 101.667 秒 |
| 合计，含读回核对 | 117.949 秒 |

采样内存峰值为 306,049,024 字节，采样间隔 100 毫秒。本机 16 个逻辑处理器和约 32 GiB 内存，计时对应此次单进程运行。正式在线全量耗时和每月增量仍需在真实目标规模实测。[运行环境](../../build/acceptance/hv23-1645/environment.json)

修复后用 `2cf8ad5` 复跑同一批 176,000 条合成记录，原始字节总量一致。480 个月和 1,920 项独立月度计数通过。处理及投影 103.362 秒，含模拟采集和复核合计 121.074 秒。采样内存峰值 290,959,360 字节。复跑时有后台采集与浏览器活动，系统负载未控制。[复跑回执](../../build/acceptance/hv23-1645/payload-candidate/formal/evidence.json) · [独立月度核对](../../build/acceptance/hv23-1645/payload-candidate/formal/independent-month-check.json)

### 四个逻辑处理器的本地复验

核对修订稿的单机性能估算后，在 `3ba0915` 上将独立测试进程限制为四个逻辑处理器。使用原来 20 仓各 24 月、176,000 条合成记录，原始资料为 1,031,464,000 字节。清洗、指标、评分和分层投影合计 95.483 秒，采样工作集峰值为 293,027,840 字节。独立从原始数据复核 480 个仓库月、1,920 个指标值。宿主机为 16 个逻辑处理器、约 31 GiB 内存，该次计时范围为限制处理器后的本地合成流程。真实采集和入库时效继续使用各自回执。[四处理器实测](../../build/acceptance/ta24-2114/affinity-probe/formal/evidence.json) · [独立复算](../../build/acceptance/ta24-2114/affinity-probe/formal/independent-month-check.json)

## 集中负载及修复

按公开归档的 LLVM PR 打开事件量级和此前 12 仓的 PR 平均原文尺寸，构造一个仓库 35,256 条合成 PR。原始 PR 文件为 **585,179,088 字节**，分布在 24 个月。使用基线正式批处理运行，清洗、指标、评分及处理层和指标的月投影成功。原始层投影与 MySQL 入库准备均在源文件边界处失败，总结果为 `partial_failure`。[基线复现](../../build/acceptance/hv23-1645/large-baseline/receipt.json)

`2cf8ad5` 按行核对源文件、计算摘要并写入临时月文件。一个原始资源最多 1 GiB，单月、快照或未分配分区仍受 256 MiB 限制。发布前比对源文件身份及原始行的摘要、字节和计数。MySQL 入库准备校验排序和分区摘要时省去重组整份原始文件的额外副本。显式重建仍返回原始字节。旧运行继续使用相同格式及字节顺序。用 `fzf`、HTTPX、Flask 三个已有结果分别生成新旧入库目录，519 份文件的大小、摘要及整个入库目录描述一致。[旧结果兼容性](../../build/acceptance/hv23-1645/legacy-candidate/result.json)

相同合成压力样本用修复后源码成功完成 24 个月的分析和分月，完整采集模拟、处理与本地投影共 22.346 秒。准备 MySQL 资料用时 27.286 秒，进程记录峰值工作集为 634,413,056 字节。实际 MySQL 8.4.11 导入、原文摘要核对、24 个月逐月读回和相同运行重复导入通过。临时容器已移除，端口可再次绑定。数据库环节合计 108.437 秒，包含读回和重复导入。[修复后复验](../../build/acceptance/hv23-1645/large-candidate/receipt.json) · [实库复验](../../build/acceptance/hv23-1645/mysql-large/result.json)

## 二十仓高负载合成复验

固定名单余五仓的 Git 提交参考已达 255,203 条。参照这个实际量级，在 `3ba0915` 将合成 Commit 扩至 270,000 条，五类合计 **384,000 条**，原始文件为 2,289,956,000 字节。20 个合成仓各覆盖 24 月。四个逻辑处理器下，清洗、月指标、现有自动基线评分和分层投影用时 **122.358 秒**，含生成合成输入和核验合计 155.222 秒。采样工作集峰值 308,764,672 字节。另从原始合成资料独立复算 480 个仓库月的 1,920 个计数值，逐项一致。公开网络采集、五维评分和数据库的实际数据计时另有实验证据。[高负载回执](../../build/acceptance/ha25-1353/hload/formal/evidence.json) · [独立复算](../../build/acceptance/ha25-1353/hload/formal/independent-month-check.json)

## 十五仓真实资料本地计时

在隔离目录用 `3ba0915` 重新处理固定名单已完成的 15 仓、33,460 条公开原始记录，共 337,652,899 字节。测试进程限制在四个逻辑处理器，并以 100 毫秒间隔采样工作集。清洗、聚合和 24 个同月评分批次用时 **17.812 秒**，其中评分和落盘用时 7.187 秒。分月投影及校验另用 **165.063 秒**，含验收前后摘要核验合计 184.845 秒。360 个指标月与原留存结果逐字节一致，90 个输入文件摘要一致，采样工作集峰值 340,766,720 字节。计时从已保存原始资料开始，终点为本地投影校验。该规模的实际数据库读写与全 20 仓在线耗时分别留档。[本地结果](../../build/acceptance/ha25-1353/time-real-15-affinity/result.json) · [处理器与内存回执](../../build/acceptance/ha25-1353/time-real-15-affinity/environment.json)

在同一个临时 MySQL 8.4.11 实例中依次导入这 15 仓。按字节重建 75 个原始资源文件，逐个核对 1,440 个清洗层月资源位置及 15 份贡献者快照，读回 360 个完整覆盖的指标月。完整空月保留原有布局。pandas 重复导入保留同一运行，243 个输入文件摘要一致。包含启动实例、入库预检、全量读回、一次重复导入和清理，共用时 377.015 秒。临时实例已移除，端口已释放。[共同实例读回](../../build/acceptance/ha25-1353/mysql-15-readback/result.json)

同源候选的时间口径、发布、续采及分月入库通过 108 项后台定向检查。首轮在深层临时目录运行时，部分投影和资料恢复失败，其中暂存文件完整路径分别长 264 和 266 字符。测试机未启用 Windows 长路径支持。用短临时目录复跑同一组检查后，108 项全部通过。长工作区路径在当前交付包中的适用性仍待验证。[深目录回执](../../build/acceptance/ha25-1353/focused-tests.log) · [短路径复验](../../build/acceptance/ha25-1353/focused-tests-short.log)

## 2026-11-24 续采来源分区边界与隔离候选

使用当前 `3ba0915` 和同一份 35,256 条合成 PR 样本复验。普通采集成果的入库准备通过，原始 PR 共 585,179,088 字节，分为 24 个月，最大月为 24,382,462 字节。通过程序的五类分页入口离线重放后，原始 PR 内容一致，清洗和指标的 24 个自然月均保持部分覆盖。原始层只识别普通采集来源证据，续采资料聚入未分配分区。正式 MySQL 导入入口在准备阶段触达 256 MiB 分区限额，返回错误，清理临时目录且未尝试数据库写入。首轮直接调用准备函数时误判了该低层函数的临时目录清理职责，随后用完整导入入口核验。[现行版本回执](../../build/acceptance/ta24-2114/resume-capacity-2/independent-import-check.json)

隔离候选对超过限额的续采资源重新核验分页凭证和原始字节，再用 UTC 归月。新投影保留来源覆盖未知，指标层保留部分覆盖。相同 585,179,088 字节成功分成 24 个月，225 份入库文件的准备耗时 45.449 秒。两次更改来源摘要或覆盖状态的验证均被拒。对较小的 pandas 续采样本，隔离候选和现行版本生成的六份分区文件逐字节一致。[隔离改动](../../build/acceptance/ta24-2114/candidate/src/project_health/storage/raw_monthly_partitions.py) · [入库准备](../../build/acceptance/ta24-2114/capacity-candidate-1/result.json) · [现有布局兼容性](../../build/acceptance/ta24-2114/small-layout-check.json)

74 项定向自动测试通过。临时 MySQL 8.4.11 成功导入，重建五类原始文件，逐月核对 24 个月的原始及清洗 PR 分区、指标和部分覆盖状态。重复导入结果一致，含读回与重复导入用时 151.688 秒。377 个输入文件摘要一致，临时实例已移除，监听端口已释放。本次验证范围为独立候选和合成数据。正式程序的修复合入及真实大仓续采仍待按计划验收。[实库读回](../../build/acceptance/ta24-2114/mysql-large-resumed-candidate-1/result.json)

## 在线实采及原行尺寸

FastAPI 第一轮剩余额度只允许访问 23 页提交。匿名额度刷新后，第二轮完成 30 页、**2,947 条提交**，按 UTC 提交者时间覆盖 24 个月。独立核对了每页存档摘要、窗口筛选、提交编号和正式原文。第二轮在第 25 页 Issue 响应后触达请求预算，已扫描 2,500 条结果，其中 2,411 条排除，匹配 89 条 Issue。完整提交文件通过复用条件检查，后续任务需要再次确认仓库公开身份。未采完的 Issue 文件未发布，整仓仍待验。已完成长窗的正式台账保持 12 仓。[首轮](../../build/acceptance/hv23-1645/fastapi-start/result.json) · [第二轮](../../build/acceptance/hv23-1645/fastapi-fresh/result.json) · [独立核对](../../build/acceptance/hv23-1645/fastapi-partial-checked.json)

LLVM 第 105 页的 100 条真实 PR 均为 2026-10-14 创建，按采集器同一 JSONL 编码测得每行平均 18,444.81 字节，中位数 18,119 字节。用这一页均值和归档打开事件数估算约 650 MB，实际完整 REST 文件和单月大小待测。前两页探针所取记录在目标窗外；最后一个有效响应显示匿名余额 1。[目标窗内真实响应抽查](../../build/acceptance/hv23-1645/llvm-late-width.json) · [前次抽查](../../build/acceptance/hv23-1645/llvm-pr-width.json)

### FastAPI 提交与 Issue 可复用

2026-11-23 23:52，额度刷新后用 `8c67849` 接续普通公开采集。此轮 56 次仓库请求全部成功，耗时 162.894 秒，包含 1 次仓库公开身份确认、34 页 Issue 和 21 页 PR。2,947 条提交从已核验的运行复用，未再次访问提交端点。34 页 Issue 共扫描 3,345 行，121 条目标窗 Issue 已发布，原始行与保存响应的独立筛选逐条一致。[在线资料](../../build/acceptance/hv23-1645/fastapi-recovery/result.json) · [独立核对](../../build/acceptance/hv23-1645/fastapi-recovery/independent-check.json)

21 页 PR 已扫描 2,100 行，其中 1,978 条创建时间在窗口内。末页最早为 2025-06-30 UTC，仍有后续页，PR 原始文件尚未发布，贡献者与 Release 尚未开始。最后响应余额为 4，刷新时间为北京时间 2026-11-24 00:52:54。本轮原始运行记为失败，整仓无可计入台账的月度成果。两个已完成资源均通过同窗参数和原文摘要复用检查。额度允许后先重新确认仓库公开身份，复用提交和 Issue，再完成 PR、贡献者及 Release。

## 验收范围

`2cf8ad5` 已纳入 `master`。定向回归 93 项通过。完整套件在补齐项目脚本和测试子进程的模块导入路径后，**2,179 项通过、12 项因环境条件跳过**。首轮执行卡在本地测试客户端，另一次完整运行只剩测试子进程的导入错误，最终已复验通过。[定向回归](../../build/acceptance/hv23-1645/targeted-2.log) · [完整回归](../../build/acceptance/hv23-1645/full-final.log)

同源干净构建的 Windows 候选为 `0.10.1`，编号 `plan61-20261123T090938Z-e88c9e1f`，EXE SHA-256 `2014503655a8b210c5c0e1df8340d7d9d7263a7b4a8246eb11536aefe21fbb65`。交付文件与构建副本逐字节一致，包内修复函数与三个前端文件已核对。Chrome 与 Edge 均在建立隔离后台会话时未能连接，浏览器显示和导出仍待复验。四次本地服务均结束，测试端口可重新绑定。Windows 原生保存与重启后重开、独立盲评和完整真实在线规模继续按总计划验收。[Windows 候选包](../../dist/windows-proposal-20261123-2cf8ad5/ProjectHealthStudio.exe) · [包核对](../../build/acceptance/hv23-1645/package-verified.json) · [浏览器回执](../../build/acceptance/hv23-1645/dashboard-edge/result.json) · [端口复核](../../build/acceptance/hv23-1645/browser-listeners-checked.json) · [对齐计划](../plans/proposal_remaining_alignment_2026-11-06.md)
