# Spark / HDFS 可选适配

本模块提供 Spark 指标 parity、批次验证、单运行指标物化，以及独立的 Hive 外部表/SQL 验证入口。普通 Python 开发与默认流水线不依赖 PySpark、Hadoop、Hive 或 Docker；Python `data/curated/` 仍是默认权威结果目录。可选 MySQL API 后端是独立查询副本，不属于 Spark/HDFS/Hive 数据流。

## 本地 PySpark parity

可选依赖单独安装：

```powershell
python -m pip install -r requirements-spark.txt
```

对已处理运行的 13 项月度指标做离线 parity：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.bigdata.spark_cli `
  --input-dir data/processed/fastapi__fastapi/<run-id> `
  --expected-metrics data/curated/fastapi__fastapi/<run-id>/metrics.jsonl `
  --output-file data/reports/spark_hdfs/<new-report-id>.json
```

`--input-dir` 也可使用已配置 Hadoop 客户端可访问的 `hdfs://` URI。比较窗口来自 processed `manifest.json`，采用 UTC 左闭右开语义。指标字段清单和实际结果见[验证记录](../../../docs/experiments/spark_hdfs_validation.md)。

## 单运行 Spark 指标物化

物化先与 Python curated reference 逐月核对 13 项指标和 summary；只有通过校验才在独立目录生成 `metrics.jsonl`、`summary.json`、`spark_manifest.json` 及由现有 Python 评分器生成的两个 health 文件。

```powershell
python -m project_health.bigdata.spark_metrics_cli `
  --input-dir data/processed/fastapi__fastapi/<run-id> `
  --reference-run data/curated/fastapi__fastapi/<run-id> `
  --output-dir data/spark-curated/fastapi__fastapi/<run-id> `
  --master local[*]
```

已存在的输出目录不会覆盖。默认 API 不读取 `data/spark-curated/`；如需本地只读展示，可显式将 `CURATED_DATA_ROOT` 指向该目录。

## Docker Standalone Spark + HDFS

仓库提供一个 NameNode、一个 DataNode、一个 Spark Master/Worker 和 Spark client 的单机 Compose 拓扑。镜像版本固定，网络仅限 Compose 内部，不使用 YARN、Hive 或数据库。

使用既有本地镜像执行 HDFS parity：

```powershell
.\scripts\run_spark_hdfs_parity.ps1 -Repository fastapi/fastapi -RunId <existing-run-id>
```

执行批量样例验证或单运行 HDFS 物化的命令与前置检查见 `scripts/run_spark_hdfs_batch_parity.ps1`、`scripts/run_spark_hdfs_materialize.ps1` 和[实际验证记录](../../../docs/experiments/spark_hdfs_validation.md)。运行前重新确认 Docker Engine、Docker Desktop 数据位置与磁盘空间；脚本使用 `--pull never`，不能格式化或清理已有 named volumes、镜像和 HDFS attempts。

这些固定样例的零差异结果只验证已列出的输入与字段，不代表多机扩展、生产容错或性能结论。Spark 不实现另一份健康度评分算法，也不自动替换 Python 结果。

## 可选 Hive SQL 仓库

计划 33 已在独立的 Hive 4.2.1 + Hadoop 3.4.1 单机拓扑完成有限范围的 SQL/一致性验证，并由 PostgreSQL 17.11 保存 Metastore 元数据。它与计划 27–30 的 Spark/HDFS Compose、MySQL Compose 和数据卷完全隔离：内部网络、不发布宿主机端口、使用独立 named volumes。Hive 查询运行在 Hadoop local MapReduce 模式，不使用 YARN/Tez。

PowerShell 编排脚本只读取 2024、2025 两份指定实验报告中的 10 个合格运行；启动容器前先在系统临时目录准备暂存副本，并拒绝目录身份/窗口不符、缺文件或数据结构错误。五类处理层 JSONL 只写白名单字段、剔除完整 `raw`；curated 层导入 `summary.json` 与 `metrics.jsonl`。每次使用唯一 attempt ID 和独立 HDFS 目录，既有数据不会覆盖。

```powershell
.\scripts\run_hive_warehouse.ps1
# 可复现指定 attempt 标识（必须未被使用）
.\scripts\run_hive_warehouse.ps1 -AttemptId study33-demo-01
```

脚本会在预检通过后检查/生成被 Git 忽略的 `docker/hive/.env`，并准备固定版本的 PostgreSQL JDBC 驱动。它要求 Docker Engine 可用、Docker Desktop 的数据位置可确认为 D 盘且该盘至少有 12 GB 可用空间；任一条件不满足会在拉镜像/建卷前停止。该脚本会拉取固定镜像标签，并在完成或失败后尝试停止本 Compose 服务，但保留新建卷。不要使用 `docker compose down -v`、`docker volume prune`、`docker system prune` 或对既有 Hadoop 数据卷执行格式化。

Hive 镜像先生成默认配置，因此自定义 Hadoop/Hive 配置目录通过 `HIVE_CUSTOM_CONF_DIR` 只读挂载注入。该单用户内部网络演示配置设 `hive.server2.enable.doAs=false`，避免开放宽泛的代理用户权限；不可据此推导生产环境的身份隔离方案。

外部表 DDL 位于 `docker/hive/sql/00_create_tables.sql`，只读示例 SQL 位于 `docker/hive/sql/90_example_queries.sql`。7 张表为五类标准化资源、运行摘要和月度指标，按 `attempt_id` 与 `experiment_year` 分区。每次 run 将 7 张表的该次分区显式注册到唯一 HDFS attempt 路径。验证器比较 10 行 summary、120 行月度指标、每仓库/年各资源记录数量、13 项月度字段、summary 汇总及采集快照，并在忽略目录生成 `data/reports/hive/<attempt-id>.json`，附带输入 SHA-256 未变更检查。报告只写逻辑身份和聚合结果，不写绝对路径或凭据。

已验证 attempt `20260926T155524877Z-0d5c7915` 成功：覆盖 5 个仓库、10 个年度运行、10 行 summary、120 行月度指标；Commit、Issue、Pull Request、Contributor、Release 计数及全部 13 项指标与本地来源一致，所有 mismatch 均为 0，80 个源文件 SHA-256 未变化。详细证据与记录见[Hive 验证记录](../../../docs/experiments/hive_validation.md)。

结果只证明当前指定本地样例在该教学型单机拓扑下的 SQL/数据读取一致性，不代表多机扩展、生产安全、性能或高可用。Python `data/curated/` 继续是权威来源；Hive 不连接 FastAPI/MySQL，不接收 raw、人工标注 CSV 或健康度文件。当前实跑验收状态与摘要见[Hive 验证记录](../../../docs/experiments/hive_validation.md)。
