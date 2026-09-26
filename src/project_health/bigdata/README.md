# Spark / HDFS 可选适配

本模块提供 Spark 指标 parity、批次验证和单运行指标物化。普通 Python 开发与默认流水线不依赖 PySpark、Hadoop 或 Docker；Python `data/curated/` 仍是默认权威结果目录。可选 MySQL API 后端是独立查询副本，不属于 Spark/HDFS 数据流；Hive 仍未接入。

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
