# 本地月度投影命令

这是显式生成的文件查询投影，原始运行目录仍是权威来源。命令不自动运行、不连接 MySQL。目标必须是全新目录，父目录须已存在，且不能与源目录重叠；不要在其他进程同时修改的目录中运行。

从仓库根目录、已配置 Python 导入路径的环境调用：

```powershell
python -m project_health.storage.monthly_partitions_cli create --kind raw --source <采集结果目录> --destination <全新投影目录>
python -m project_health.storage.monthly_partitions_cli read-raw --projection <原始投影目录> --resource commits --month 2026-01
python -m project_health.storage.monthly_partitions_cli read-raw --projection <原始投影目录> --resource commits --group unassigned
python -m project_health.storage.monthly_partitions_cli read-raw --projection <原始投影目录> --resource contributors --group snapshot
python -m project_health.storage.monthly_partitions_cli reconstruct-raw --projection <原始投影目录> --resource manifest
python -m project_health.storage.monthly_partitions_cli create --kind processed --source <处理结果目录> --destination <全新投影目录>
python -m project_health.storage.monthly_partitions_cli create --kind metrics --source <指标结果目录> --destination <全新投影目录>
python -m project_health.storage.monthly_partitions_cli read-month --projection <投影目录> --month 2026-01 --resource commits
python -m project_health.storage.monthly_partitions_cli read-month --projection <指标投影目录> --month 2026-01 --resource metrics
python -m project_health.storage.monthly_partitions_cli read-snapshot --projection <处理投影目录>
```

`processed` 支持 `commits`、`issues`、`pull_requests` 和 `releases`，按事件时间的 UTC 月分区；Contributor 使用单独的快照读取，不制造事件月份。`metrics` 读取现有汇总指标，月资源名为 `metrics`。结果写至标准输出的 JSON，失败返回非零并将错误写至标准错误；空分区返回空数组。来源摘要和分区摘要保存在 `projection.json`。

`raw` 投影保留每行原始字节及顺序（含空行和换行），按经过来源证据核对的采集时间归月。缺证明或时间口径不明的记录放在 `unassigned`。Contributor 原始记录是采集快照。`read-raw` 返回行号与每行 Base64 字节，覆盖标记为未知。`reconstruct-raw` 返回指定资源或 manifest 的 Base64 字节，可逐字节恢复原文。原始文件须以换行结束，每个原始资源最多 1 GiB，每个输出分区最多 256 MiB，运行合计最多 50 万行，索引最多 32 MiB。分月投影按行写入，读回会验证分区和顺序，整份重建需要在内存中生成完整副本。[分月容量复验](experiments/proposal_realistic_storage_capacity_2026-11-23.md)

原始投影先写入目标旁的独立暂存目录，写入失败后保留暂存副本，可能含敏感数据；目标不发布，重试前应注意空间与访问权限。其他两种投影失败可能留下不完整的目标目录，未生成完整 `projection.json` 时读取会失败。命令不会自动删除、覆盖或自动重试。摘要不是防止索引和数据一起被篡改的认证；现有实现也无法完全消除检查路径与文件操作之间的并发替换，使用受控目录。

Issue 关闭和 PR 合并可能发生在创建月之后；仅按事件创建月份读取不能作为完整月度关闭或合并指标。原始月分区按采集器用于筛选的时间归类，不能直接认定为发布事件或历史月末状态。此命令不提供 MySQL 导入、数据库物理分区，也不改变已有指标或 API 计算流程。
