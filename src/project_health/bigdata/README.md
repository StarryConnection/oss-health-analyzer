# Spark / HDFS 最小适配层

本目录只提供可选的 Spark 验证链路，不改变默认 Python 开发方式：

~~~text
data/processed/<repo>/<run-id>/
        ↓
PySpark 按月聚合
        ↓
与 data/curated/<repo>/<run-id>/metrics.jsonl 对照
        ↓
本地 parity JSON 报告
~~~

当前 parity 对照范围与 Python `metrics.jsonl` 一致，共 13 项：Commit、Issue、PR
和 Release 月度计数，PR 合并率，活跃贡献者数量，Issue 关闭与 PR 合并的生命周期
样本数和中位数。健康度评分仍由现有 Python 模型负责。

## 可选安装

普通本地开发不需要安装 PySpark。需要执行本目录的验证时，再安装：

~~~powershell
python -m pip install -r requirements-spark.txt
~~~

## 本地 Spark 验证

~~~powershell
$env:PYTHONPATH = "src"
python -m project_health.bigdata.spark_cli --input-dir data/processed/fastapi__fastapi/20260920T132244454524Z --expected-metrics data/curated/fastapi__fastapi/20260920T132244454524Z/metrics.jsonl --output-file data/reports/spark_hdfs/local-fastapi-parity.json
~~~

输出报告只保存聚合结果和对照状态，不保存原始 JSON、Token 或绝对本地路径。
目标文件已存在时拒绝覆盖；出现不一致时报告为 failed，命令返回非零退出码。

## HDFS 输入

当 Hadoop/HDFS 环境已经配置好时，将 input-dir 换成标准 HDFS URI：

~~~powershell
python -m project_health.bigdata.spark_cli --input-dir hdfs://namenode:8020/project-health/processed/django__django/run-id --expected-metrics data/curated/django__django/run-id/metrics.jsonl --output-file data/reports/spark/django-hdfs-parity.json
~~~

本地 Python 仍负责生成 metrics.jsonl 对照契约。这个边界使 HDFS/Spark
可以逐步接入，而不会让前端或默认 CLI 依赖集群。

## 当前环境限制

Windows 主机 Python 环境不需要安装 PySpark 或 Hadoop CLI；Docker 中固定版本的
Spark/HDFS 环境已完成计划 27 和计划 28 的实际运行。默认 Python 开发仍不依赖大数据
运行时。计划 27 验证了基础链路，计划 28 使用有非空 Issue、Release 和生命周期数据的
样例验证全部 13 项月度活动指标。该结果不等于多机或生产集群验证，也不表示健康度评分
已迁移到 Spark。

## Docker Standalone Spark + HDFS 实际验证

仓库提供计划 27 的本地验证环境：

- docker-compose.spark-hdfs.yml：一个 HDFS NameNode、一个 DataNode、一个 Spark Master、一个 Worker 和一个仅作为驱动入口的 Spark client；不使用 YARN、Hive 或数据库。
- 镜像固定为 apache/hadoop:3.5.0 和 apache/spark:3.5.9-scala2.12-java17-python3-ubuntu。
- Compose network 设置为 internal，服务没有宿主机端口映射。
- HDFS NameNode/DataNode 使用持久 named volumes，副本数为 1。NameNode 只有在整个 /data 卷为空时才格式化；非空但缺少有效元数据时拒绝启动，不会再次格式化。
- 容器通过显式空文件 docker/spark-hdfs/compose.env 运行 Compose，避免隐式读取仓库根目录 .env。
- Plan 27 的历史报告仍只比较五个字段；计划 28 已扩展 parity 实现至全部 13 个月度指标字段。两个报告分别保留，不回写历史记录。

本计划实际运行确认 Docker Desktop WSL 数据在 D 盘且当时有约 174 GB 可用空间。复现前仍应检查磁盘位置和至少 8 GB 余量，手动启动 Docker Desktop，再从项目根目录执行：

~~~
.\scripts\run_spark_hdfs_parity.ps1
~~~

计划 28 的完整 13 项指标样例：

~~~powershell
.\scripts\run_spark_hdfs_parity.ps1 -Repository fastapi/fastapi -RunId 20260920T132244454524Z
~~~

脚本会检查 Engine、存储位置、空间和源 manifest；生成 UTC attempt ID；检查服务拓扑及 NameNode 已退出安全模式；将所选 processed run 的五个资源 JSONL 和 manifest 上传至该 attempt 专属 HDFS 目录；再以 `spark://spark-master:7077` 运行 parity CLI。Curated metrics 只读挂载，报告写入被 Git 忽略的 `data/reports/spark_hdfs/`，已有 HDFS 目录和报告均拒绝覆盖。默认仍为 Plan27 Django run；其他安全路径可用 `-Repository` 和 `-RunId` 指定。

脚本不会自动停止 Docker 或删除数据。需要停止服务时可运行 docker compose --env-file docker/spark-hdfs/compose.env --file docker-compose.spark-hdfs.yml stop；该命令保留容器和 named volumes。不得运行 down -v、prune 或其他卷清理命令。当前 standalone 单机拓扑只用于链路和字段一致性验证，不是生产集群验证。

### 计划 27 实际验证记录

- 运行样例：`django/django`，processed run `20260911T010926765897Z`，覆盖 2025-01 至 2025-12 共 12 个月。
- 运行拓扑：NameNode、1 个已注册 DataNode、Spark Master 和 1 个 ALIVE Worker；Spark 使用 `spark://spark-master:7077`，输入使用 HDFS URI。
- 实际版本：Hadoop 3.5.0、Spark 3.5.9、Scala 2.12.18、Java 17.0.19。
- 结果：`status=success`、`mismatch_count=0`。只对比 `commit_count`、`issue_opened_count`、`pr_opened_count`、`release_count` 和 `active_contributor_count`。
- 报告位于被忽略的 `data/reports/spark_hdfs/django-2025-20260923T032702109Z.json`；processed 输入和 curated 对照文件的 SHA-256 前后未变化。
- 样例 `issues.jsonl` 和 `releases.jsonl` 为空，因此不能据此声称非空 Issue/Release 记录已通过 Spark 聚合验证。
- 首次运行暴露 Hadoop 3.5.0 镜像环境变量转换缺陷、Docker named volume 初始属主和容器 exec 用户身份问题；当前配置改用只读 XML 挂载，仅在空卷上初始化属主并以 `hadoop` 用户运行 HDFS 命令，Spark 命令使用镜像绝对路径。
- 本验证保留在本地 named volumes；一次已上传但未成功启动 Spark 作业的唯一尝试目录也保留，没有执行任何删除或卷清理。

## 计划 28：全部 13 项月度指标验证

- 样例：`fastapi/fastapi` processed run `20260920T132244454524Z`，采集窗口 `[2024-01-01T00:00:00Z, 2025-01-01T00:00:00Z)`；12 个月均有对照记录。
- 资源覆盖：1999 commits、82 issues、1195 pull requests、457 个 contributor 快照、25 releases；窗口内有 62 个 Issue 关闭、1074 个 PR 关闭、682 个 PR 合并，Issue/PR 生命周期样本非空。
- 最终代码版本复跑报告：`data/reports/spark_hdfs/fastapi-20260920T132244454524Z-20260923T043248964Z.json`；13 个字段全部比较，`status=success`、`mismatch_count=0`。
- 窗口语义：创建事件按 `event_time`；关闭/合并动作按动作月份归属，并仅纳入 manifest 的 UTC 左闭右开窗口。生命周期只收集非负时长，逐条采用 Python `round(seconds / 86400, 2)` 后求中位数，再舍入两位；零 PR 关闭分母时合并率为 `null`。
- 实现细节：Spark 时间会话固定为 UTC；生命周期 Python UDF 可独立序列化，executor 无需安装或挂载项目包。Contributor 文件被读取并校验，但快照不分配到月份。
- 验证边界：这是单机 Docker Standalone Spark + 单节点 HDFS 的一个 2024 仓库样例，不是多机规模或生产验证，不迁移健康度评分。
- 两个失败 attempt 因安全模式等待和首次 UDF worker 序列化问题分别终止；独立 HDFS 输入目录均予保留。成功 attempt 使用新目录；没有删除历史 HDFS 数据或 named volumes。
