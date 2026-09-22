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

仓库当前环境没有 pyspark、spark-submit 或 Hadoop CLI，因此这里只完成
可选实现、输入契约、离线纯 Python 对照测试和运行说明；没有把未执行的 Spark
结果写成已验证成果。安装并配置 Spark/HDFS 后，应先使用同一 processed run
执行 parity 命令，再考虑把更多指标迁移到 Spark。
