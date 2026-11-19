# MySQL 三层月度存储

应用的新任务会生成本地三层月度文件。需要在 MySQL 中保存和查询同一运行时，可以显式导入，或为指定工作区开启自动写入。两种方式复用同一套校验和事务。旧的聚合查询表及 `mysql_cli` 保持原用途。

## 初始化与导入

采用已有的可选 MySQL 连接器和连接设置。初始化或导入使用 writer，查询使用单独的 reader。命令从进程环境或当前目录的 `.env` 读取既有 `MYSQL_*` 设置；核对数据库地址和库名后再执行。writer 需要对新月度表有创建、添加分区、查询和插入权限；按月读取只需对 `monthly_runs`、`monthly_aux`、`monthly_raw`、`monthly_processed`、`monthly_metrics` 授予 `SELECT`。

```powershell
python -m project_health.storage.mysql_monthly_cli init
python -m project_health.storage.mysql_monthly_cli import --raw-run '<原始运行目录>' --processed-run '<处理后运行目录>' --curated-run '<指标运行目录>'
```

三个目录必须属于同一运行。导入会重新验证各层，确认同一仓库和运行身份，并校验实际入库字节。输出包含数据库仓库键 `repository_key` 和运行编号 `source_run_id`。相同内容再次导入返回 `unchanged`；已有同一身份但内容不一致时拒绝。中途中断没有已发布的半套数据，可以用原目录重试。

## 按月查询

用导入返回的两个标识查询 UTC 自然月：

```powershell
python -m project_health.storage.mysql_monthly_cli read-month --repository-key '<仓库键>' --run-id '<运行编号>' --layer metrics --month 2026-01 --resource metrics
python -m project_health.storage.mysql_monthly_cli read-group --repository-key '<仓库键>' --run-id '<运行编号>' --layer raw --group unassigned --resource commits
python -m project_health.storage.mysql_monthly_cli reconstruct-raw --repository-key '<仓库键>' --run-id '<运行编号>' --resource commits
```

`read-month` 支持三层；原始层返回 Base64 字节，处理后和指标层返回记录。原始记录保留原有顺序与行结束符。读取状态区分已读到记录、已知完整范围内的空记录、覆盖未知以及尚未导入。缺少月文件不会被当作零，页续传的未知指标仍为 `null`。贡献者使用 `read-group --group snapshot --resource contributors`；它是采集快照，无事件月份。

## 普通任务自动写入

先对目标库运行初始化。再在选定工作区的 `data/runtime/monthly-mysql.env` 中设置以下五项并重新启动应用：

```dotenv
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3307
MYSQL_DATABASE=你的数据库名
MYSQL_USER=你的写入账号
MYSQL_PASSWORD=你的写入密码
```

程序只使用这个工作区文件里的写入设置，不用其他工作区或进程环境补齐。没有该文件时，任务继续只保留本地文件。启用后，任务详情显示“MySQL 月度资料”状态；数据库失败会标记部分完成，仍可打开本地评分。配置文件包含本机凭据，请留在所选工作区并避免共享。此设置与看板的读取后端独立；原有文件看板可继续使用。

## 存储与边界

三张 InnoDB 表的物理分区按 UTC 月首日划分，附件与未分配记录单独保存。单月读取只查询相应分区。文件以 256 KiB 块保存和验证，允许保持原始资源的字节和顺序；用程序读取记录，数据库表中的块不是逐事件的 SQL 行。指标层还保留原摘要、指标文件及经校验的活跃天数证据。

当前导入需要独占暂存和额外空间；适用现有原始层及文件大小限制。月分区表支持新增月份，数据登记和文件块在一个事务发布；若初始化或分区准备中断，可能留下已经创建的空表或分区。来源摘要只能核对本地一致性，真实覆盖以已有采集证据为准。实际合成验证见[验收记录](experiments/proposal_mysql_monthly_storage_2026-11-19.md)。
