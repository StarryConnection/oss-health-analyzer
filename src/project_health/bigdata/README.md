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

当前对照范围是 Commit、Issue、Pull Request、Release 的月度数量和
Commit/Issue/PR 作者去重后的活跃贡献者数量。健康度评分仍由现有 Python
模型负责，避免在没有 Spark 运行环境和完整等价性测试时复制第二套评分逻辑。

## 可选安装

普通本地开发不需要安装 PySpark。需要执行本目录的验证时，再安装：

~~~powershell
python -m pip install -r requirements-spark.txt
~~~

## 本地 Spark 验证

~~~powershell
$env:PYTHONPATH = "src"
python -m project_health.bigdata.spark_cli --input-dir data/processed/django__django/20260911T010926765897Z --expected-metrics data/curated/django__django/20260911T010926765897Z/metrics.jsonl --output-file data/reports/spark/django-2025-parity.json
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

Windows 主机 Python 环境没有安装 PySpark 或 Hadoop CLI；Docker 中的固定版本
Spark/HDFS 验证环境已通过计划 27 实际运行完成。两种状态需要区分：本地 Python
开发仍不依赖大数据运行时，而容器化单机环境已验证下文所列的 HDFS 读取和有限
字段 parity。该验证不等于生产集群验证，也不证明全部指标或健康度评分已迁移。

## Docker Standalone Spark + HDFS 实际验证

仓库提供计划 27 的本地验证环境：

- docker-compose.spark-hdfs.yml：一个 HDFS NameNode、一个 DataNode、一个 Spark Master、一个 Worker 和一个仅作为驱动入口的 Spark client；不使用 YARN、Hive 或数据库。
- 镜像固定为 apache/hadoop:3.5.0 和 apache/spark:3.5.9-scala2.12-java17-python3-ubuntu。
- Compose network 设置为 internal，服务没有宿主机端口映射。
- HDFS NameNode/DataNode 使用持久 named volumes，副本数为 1。NameNode 只有在整个 /data 卷为空时才格式化；非空但缺少有效元数据时拒绝启动，不会再次格式化。
- 容器通过显式空文件 docker/spark-hdfs/compose.env 运行 Compose，避免隐式读取仓库根目录 .env。
- Spark parity 仍只比较 commit_count、issue_opened_count、pr_opened_count、release_count 和 active_contributor_count。它不代表全部 metrics.jsonl 字段或健康度评分一致。

本计划实际运行确认 Docker Desktop WSL 数据在 D 盘且当时有约 174 GB 可用空间。复现前仍应检查磁盘位置和至少 8 GB 余量，手动启动 Docker Desktop，再从项目根目录执行：

~~~
.\scripts\run_spark_hdfs_parity.ps1
~~~

脚本会检查 Engine、存储位置、空间和源文件；生成 UTC attempt ID；检查服务拓扑；只把固定 processed run 的五个资源 JSONL 和 manifest 上传至该 attempt 专属 HDFS 目录；再以 spark://spark-master:7077 运行现有 parity CLI。Curated metrics 只读挂载，报告写入被 Git 忽略的 data/reports/spark_hdfs/，已有 HDFS 目录和报告均拒绝覆盖。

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
