# Spark/HDFS 实际验证记录

本文汇总计划 27–30 的实际验证证据。验证均使用本地 Docker Standalone Spark 和单节点 HDFS，不代表多机扩展、生产部署或性能基准。

## 验证结果

| 阶段 | 样例与范围 | 结果 |
|---|---|---|
| 基础 HDFS 读链路 | `django/django`，2025 run `20260911T010926765897Z` | 12 个月；比较 5 个字段；0 mismatch。该样例的 Issue 与 Release 文件为空 |
| 完整单运行 parity | `fastapi/fastapi`，2024 run `20260920T132244454524Z` | 12 个月 × 13 项指标；0 mismatch；包含非空 Issue、Release、关闭/合并和生命周期数据 |
| 边界与批量 parity | temporal/sparse/malformed 合成场景及 2024/2025 五仓库十个运行 | 有效合成场景均 13 字段一致，malformed 按预期拒绝；十个运行覆盖 120 个月、1560 个字段值，0 mismatch |
| 指标物化与下游读取 | 同一 FastAPI 2024 run | 独立生成 Spark curated 指标与两个 Python 健康度结果；API 通过显式 `CURATED_DATA_ROOT` 能读取 runs、summary、metrics 和两种 health |

计划 27 使用的实际镜像版本为 Hadoop 3.5.0、Spark 3.5.9、Scala 2.12.18、Java 17.0.19。后续运行前应重新核实 Docker Engine、镜像、数据盘和磁盘空间，不假设历史服务状态仍有效。

## 13 项月度指标

比较字段为：`commit_count`、`issue_opened_count`、`issue_closed_count`、`pr_opened_count`、`pr_closed_count`、`pr_merged_count`、`pr_merge_rate`、`active_contributor_count`、`release_count`、`issue_closed_duration_sample_count`、`issue_closed_median_days`、`pr_merged_duration_sample_count`、`pr_merged_median_days`。

关闭/合并事件按动作发生月份归属，并按 processed manifest 中 UTC 左闭右开采集窗口过滤；生命周期只纳入非负时长。无合并率分母时使用 `null`。Spark 物化只有在逐月指标和 summary totals/snapshot 与 Python reference 完全一致后才发布到 `data/spark-curated/`。健康度仍调用 Python 算法。

## 复现入口与限制

Docker 拓扑、启动前检查、命令和卷保护说明见 [bigdata 模块运行手册](../../src/project_health/bigdata/README.md)。所有真实输入均为只读，报告和物化输出使用独立目录；不要格式化、清理或删除既有 HDFS volumes、attempt、镜像。

验证覆盖固定样例和既有年度运行，不能证明任意仓库、任意规模、容错能力、集群性能或模型有效性。Python `data/curated/` 仍为默认权威目录；Spark 物化是可选数据路径。

## 计划 41 运行后状态补记（2026-09-27）

计划 41 确认已有完整单运行 parity 结果：`fastapi/fastapi` run `20260920T132244454524Z` 的 12 个月 × 13 项指标与 Python reference 完全一致，0 mismatch。该次 Spark/HDFS 服务已停止，named volumes 保留。历史镜像版本、固定样例范围和复现安全边界以上述记录为准；这项验收不表示 Docker Engine 持续在线或支持生产、多机和 HA。交付状态总览见[最终交付验收记录](delivery_acceptance_2026-09-27.md)。
