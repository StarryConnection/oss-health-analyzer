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

## 集中负载及修复

按公开归档的 LLVM PR 打开事件量级和此前 12 仓的 PR 平均原文尺寸，构造一个仓库 35,256 条合成 PR。原始 PR 文件为 **585,179,088 字节**，分布在 24 个月。使用基线正式批处理运行，清洗、指标、评分及处理层和指标的月投影成功。原始层投影与 MySQL 入库准备均在源文件边界处失败，总结果为 `partial_failure`。[基线复现](../../build/acceptance/hv23-1645/large-baseline/receipt.json)

`2cf8ad5` 按行核对源文件、计算摘要并写入临时月文件。一个原始资源最多 1 GiB，单月、快照或未分配分区仍受 256 MiB 限制。发布前比对源文件身份及原始行的摘要、字节和计数。MySQL 入库准备校验排序和分区摘要时省去重组整份原始文件的额外副本。显式重建仍返回原始字节。旧运行继续使用相同格式及字节顺序。用 `fzf`、HTTPX、Flask 三个已有结果分别生成新旧入库目录，519 份文件的大小、摘要及整个入库目录描述一致。[旧结果兼容性](../../build/acceptance/hv23-1645/legacy-candidate/result.json)

相同合成压力样本用修复后源码成功完成 24 个月的分析和分月，完整采集模拟、处理与本地投影共 22.346 秒。准备 MySQL 资料用时 27.286 秒，进程记录峰值工作集为 634,413,056 字节。实际 MySQL 8.4.11 导入、原文摘要核对、24 个月逐月读回和相同运行重复导入通过。临时容器已移除，端口可再次绑定。数据库环节合计 108.437 秒，包含读回和重复导入。[修复后复验](../../build/acceptance/hv23-1645/large-candidate/receipt.json) · [实库复验](../../build/acceptance/hv23-1645/mysql-large/result.json)

## 验收范围

定向回归 93 项通过，覆盖分月、入库、任务、旧格式及限制边界。首轮执行卡在本地测试客户端，结束该轮后在独立目录复跑。

`2cf8ad5` 已快进合入 `master`。主线在独立目录完整回归，`PYTHONPATH` 含 `src`、仓库根和 `tests`：沙箱内 1,962 项通过、25 项按环境条件跳过、204 项失败，失败均为目录 ACL、联接点和本机 PowerShell 7 访问被拒。同一 204 项在沙箱外复跑全部通过，合计 2,166 项通过。此前候选完整回归唯一失败的子进程用例因未把 `tests` 加入导入路径，本次已通过。[沙箱内全量](../../build/acceptance/hv23-1920/full.log) · [沙箱外复跑](../../build/acceptance/hv23-1920/rerun-unsandboxed.log)

同源干净构建的 Windows 候选 `0.10.1`、build `plan61-20261123T090938Z-e88c9e1f`，EXE SHA-256 `2014503655a8b210c5c0e1df8340d7d9d7263a7b4a8246eb11536aefe21fbb65`，包内修复函数和前端资源已静态核对。包内页面的后台浏览器检查超时，未取得结果，原生窗口未操作。[构建日志](../../build/acceptance/hv23-1645/desktop-package.log) · [包核对](../../build/acceptance/hv23-1645/package-verified.json)当前 Windows 候选的原生保存与重启后重开、独立盲评和完整真实在线规模均继续按修订稿对齐计划验收。[定向回归](../../build/acceptance/hv23-1645/targeted-2.log) · [对齐计划](../plans/proposal_remaining_alignment_2026-11-06.md)
