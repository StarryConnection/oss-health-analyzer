# Spark 指标物化结果

此目录用于可选的 Spark/HDFS 单运行指标物化结果，目录结构与 Python 指标层兼容：

```text
<owner>__<repo>/<run-id>/
├── metrics.jsonl
├── summary.json
├── health.json
├── health-calibrated.json
└── spark_manifest.json
```

物化前会与 `data/curated` 中的 Python 权威结果逐月比较全部 13 项指标及 summary/snapshot。只有完全一致后才发布。该目录与 `data/curated` 隔离，不会自动覆盖、合并或替代 Python 结果；需要通过 `CURATED_DATA_ROOT` 显式选择。生成文件被 Git 忽略。
