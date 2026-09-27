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

这三个 Spark/HDFS runner 会执行 `compose up -d`，并在成功或失败后保留服务运行；批量 runner 会在同一栈中复用服务。结束后若要停止服务，在仓库根目录执行：

```powershell
docker compose -f docker-compose.spark-hdfs.yml stop
```

`stop` 只停止容器并保留 HDFS named volumes；不要用 `down -v` 或删除卷。Compose 缺少 named volume 时会创建卷，NameNode 仅在其 `/data` 挂载点为空时自动格式化；非空卷缺少当前元数据时会中止。运行前应先核实本机 Docker 与既有卷状态。计划 41 已用 `fastapi/fastapi` 的既有 run `20260920T132244454524Z` 完成一次真实 HDFS parity：12 个月、13 项指标、0 mismatch；运行结束后 Spark/HDFS 服务已停止、卷保留。该证据不证明之后的 Docker Engine 状态持续可用，详见[验证记录](../../../docs/experiments/spark_hdfs_validation.md)。

这些固定样例的零差异结果只验证已列出的输入与字段，不代表多机扩展、生产容错或性能结论。Spark 不实现另一份健康度评分算法，也不自动替换 Python 结果。

## 可选 Hive SQL 仓库

计划 33 的 Hive v1 已在 Hive 4.2.1 + Hadoop 3.4.1 + PostgreSQL 17.11 单机拓扑完成固定 2024/2025 样例验证。计划 34 增加 Hive v2：可接收一份或多份成功实验报告，动态选择仓库集合和 UTC 日期窗口。v2 使用独立数据库 `project_health_v2`、HDFS 路径 `/project-health/hive-v2`，七张外部表按 `attempt_id`、`experiment_id` 分区；v1 的数据库、`attempt_id + experiment_year` 分区、数据、报告和 named volumes 保留不动。

当前 PowerShell 入口默认仍使用计划 33 的两份成功年度报告。也可以显式传入一份或多份 `data/reports/experiments/` 内 JSON 报告；路径必须留在该目录下：

```powershell
.\scripts\run_hive_warehouse.ps1
.\scripts\run_hive_warehouse.ps1 -ExperimentReports @(
  'data\reports\experiments\health-v1-2024.json',
  'data\reports\experiments\health-v1-2025-final.json'
)
```

v2 按报告窗口的 UTC 日期采用左闭右开语义。月度指标按自然月分桶，首尾部分月份只表示窗口内观测数据，不按天数外推，并在暂存 manifest 与验证报告中标记；每个运行仍须至少有 6 个月指标。输入报告中所有仓库都必须合格，窗口须与 processed manifest 一致，同一 attempt 不接受重复源运行。五类标准化 JSONL 使用白名单字段投影并排除嵌套 `raw`，另暂存 `summary.json` 和 `metrics.jsonl`；输入只读并在验证后复查 SHA-256。

首次 Hive 仓库运行会在本地 Docker 预检通过后生成独立的 `docker/hive/.env` 随机 Metastore 密码；不要复制到根 `.env` 或提交该凭据文件。缺少 PostgreSQL JDBC 42.7.5 驱动时，脚本会在 Docker 服务启动前从 Maven 下载固定版本并检查 JAR 结构；准备失败时停止。Hive 查询栈启动脚本只复用现有凭据、镜像、内部网络和 named volumes，缺少其中任一项就安全失败，不创建或格式化卷。

脚本在系统临时目录准备本次暂存，再检查 Docker Engine、Docker Desktop 数据位置及 D 盘至少 12 GB 可用空间；预检未通过时不拉镜像、不建服务。固定镜像拉取发生在预检之后。容器结束时脚本只停止该 Compose 服务，named volumes 保留；禁止使用 `down -v`、prune、格式化或清理旧 HDFS attempts。Hive 为离线分析副本，不读取 raw、人工标注 CSV 或健康度文件；Python `data/curated/` 仍为权威来源。计划 36 提供可选只读 v2 月度查询通道，但不切换 FastAPI 默认数据后端、健康度算法或报告校验文件来源。

### Hive v2 在线月度查询（可选）

计划 36 的查询入口只读取成功且 13 项比较无差异、源哈希未变化的 Hive v2 attempt。启用前，本机必须已有计划 33/34 创建的 Hive named volumes、Hive/Hadoop/PostgreSQL 固定镜像、Hive 凭据和 JDBC 驱动；启动脚本逐项检查这些前提、D 盘存储位置与空间、既有 internal network 和 NameNode `current/VERSION`。脚本会以只读方式探测 NameNode 元数据，Compose 覆盖也会在 NameNode 启动时再次拒绝缺少元数据的情况；不拉镜像、不创建缺失卷、不格式化、不删除 attempt。

在根目录 `.env` 中由使用者手动将 `HIVE_QUERY_ENABLED` 设为 `true`（不设置仍默认关闭），再启动完整的已有 Hive 查询栈和 loopback 网关：

```powershell
.\scripts\start_hive_query.ps1
```

如果 Docker Desktop 存储目录不能被设置/WSL 注册信息自动识别，可显式传入已确认的 D 盘位置：

```powershell
$dockerDiskImageLocation = Read-Host '输入本机已确认且位于 D 盘的 Docker Desktop 数据目录'
.\scripts\start_hive_query.ps1 -DockerDiskImageLocation $dockerDiskImageLocation
```

该脚本使用 `--pull never`；不满足检查时不启动服务，启动中失败时尝试停止本次 Compose 栈。停止时只执行 Compose `stop`，全部 Hive 服务停止而数据卷保留：

```powershell
.\scripts\stop_hive_query.ps1
```

API 只访问 `http://127.0.0.1:18765`；HiveServer2 不向宿主机发布端口，网关没有任意 SQL 接口。Vue 面板通过 FastAPI 选择成功的 v2 报告、实验、主仓库、可选对照仓库和闭区间月份，显示活动/协作/响应趋势与全部 13 个字段，不显示健康度。计划 36 的 Java 编译、loopback 查询、FastAPI v2 代理、curated parity 及 Hive 面板成功态均已完成真实验收；桌面和窄屏截图、24 行双仓库结果、图表、汇总卡及浏览器错误检查均有运行证据。查询安全和验收边界见[Hive 验证记录](../../../docs/experiments/hive_validation.md)。

v1 DDL/查询为 `docker/hive/sql/00_create_tables.sql`、`05_verify_tables.sql`、`90_example_queries.sql`；v2 对应文件为 `10_create_tables_v2.sql`、`15_verify_tables_v2.sql`、`90_example_queries_v2.sql`。Python 的兼容 CLI 保留 v1 `prepare`/`verify`，并增加 `prepare-v2 --experiment-reports ...` 和 `verify-v2`。计划 33 的已验证基线见[Hive 验证记录](../../../docs/experiments/hive_validation.md)；计划 34 的 v2 离线/实际验证状态也在该记录中更新。

两个版本都只证明指定样例在本地教学型单机拓扑上的 SQL 和数据一致性，不代表多机扩展、生产安全、性能或高可用。v2 报告写入被忽略的 `data/reports/hive-v2/`，不会覆盖 v1 报告或 v1 HDFS 路径。
