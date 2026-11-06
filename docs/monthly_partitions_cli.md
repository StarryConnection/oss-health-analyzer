# 本地月度投影命令

这是显式生成的文件查询投影，原始运行目录仍是权威来源。命令不自动运行、不连接 MySQL，不支持 raw 数据。目标必须是全新目录，父目录须已存在，且不能与源目录重叠；不要在其他进程同时修改的目录中运行。

从仓库根目录、已配置 Python 导入路径的环境调用：

```powershell
python -m project_health.storage.monthly_partitions_cli create --kind processed --source <处理结果目录> --destination <全新投影目录>
python -m project_health.storage.monthly_partitions_cli create --kind metrics --source <指标结果目录> --destination <全新投影目录>
python -m project_health.storage.monthly_partitions_cli read-month --projection <投影目录> --month 2026-01 --resource commits
python -m project_health.storage.monthly_partitions_cli read-month --projection <指标投影目录> --month 2026-01 --resource metrics
python -m project_health.storage.monthly_partitions_cli read-snapshot --projection <处理投影目录>
```

`processed` 支持 `commits`、`issues`、`pull_requests` 和 `releases`，按事件时间的 UTC 月分区；Contributor 使用单独的快照读取，不制造事件月份。`metrics` 读取现有汇总指标，月资源名为 `metrics`。结果写至标准输出的 JSON，失败返回非零并将错误写至标准错误；空分区返回空数组。来源摘要和分区摘要保存在 `projection.json`。

失败可能留下不完整的目标目录，未生成完整 `projection.json` 时读取会失败。命令不会删除、覆盖或自动重试；需要检查后由使用者自行决定如何处理。读取会校验分区记录数与摘要；摘要不是防止索引和数据一起被篡改的认证。读取会整体载入所选分区；现有实现也无法完全消除检查路径与文件操作之间的并发替换，使用受控目录。

Issue 关闭和 PR 合并可能发生在创建月之后；仅按事件创建月份读取不能作为完整月度关闭或合并指标。此命令不提供 raw 分区、MySQL 导入、数据库物理分区，也不改变已有指标或 API 计算流程。
