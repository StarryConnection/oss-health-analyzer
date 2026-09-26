# Hive 本地验证记录

## 范围

计划 33 构建一套与既有 Spark/HDFS、MySQL 完全隔离的 Hive SQL 教学拓扑，预期读取两份权威年度报告指定的 10 个运行（2024、2025 各 5 个仓库）。五类标准化 JSONL 以白名单字段投影且不含嵌套 `raw`；另导入 10 条 summary 和 120 条月度指标。Hive 输出仅用于 SQL 查询和数据一致性验证，不取代 Python `data/curated/`。

## 拓扑与安全边界

- 固定镜像：Hive 4.2.1、Hadoop 3.4.1、PostgreSQL 17.11-bookworm；独立 NameNode、DataNode、Metastore、HiveServer2 和 HDFS client。
- Hive 查询使用 Hadoop local MapReduce，不部署 YARN；服务网络为 internal，不发布宿主机端口。
- NameNode RPC 就绪后等待 DataNode 健康，再由专用 client 在这个单机演示集群中显式退出 HDFS safe mode，验证 OFF 后才上传；不用于生产集群。
- 专用 named volumes 持久化 HDFS 和 Metastore 数据；失败或完成后停止容器，不删除卷。
- 本地 Metastore 密码仅在被忽略的 `docker/hive/.env`；根 `.env` 不读取或修改。
- PowerShell 入口会校验实验报告、源身份和时间窗口，再暂存源文件并检查 Docker Desktop 数据位置、Docker Engine 及 D 盘空间；预检不通过时不拉镜像、不创建服务。

## 复现命令

```powershell
.\scripts\run_hive_warehouse.ps1
```

也可显式给出未使用过的 attempt 标识：

```powershell
.\scripts\run_hive_warehouse.ps1 -AttemptId study33-demo-01
```

如果 Docker Desktop 设置界面已确认磁盘镜像目录位于 D:，但本机设置/WSL 注册信息无法被脚本自动读取，可显式传入该目录：

```powershell
.\scripts\run_hive_warehouse.ps1 -DockerDiskImageLocation 'D:\Docker\wsl\DockerDesktopWSL'
```

显式目录仍须位于 D: 且实际存在；脚本仍会检查 Docker Engine 和至少 12 GB 可用空间。

该脚本读取 `data/reports/experiments/health-v1-2024.json`、`health-v1-2025-final.json` 及对应 processed/curated 运行，只读挂载系统临时暂存副本至 HDFS client。新的 HDFS attempt 目录和 ignored JSON 报告均不会覆盖旧结果。不得使用 `docker compose down -v`、prune 或格式化非空 HDFS 卷。

## 验收口径

目标为：7 张外部 JSON SerDe 表；每年 5 条运行摘要、60 条月度指标；全部 120 条记录比较 13 个指标及时间边界；按 repository/year 比较五类 processed 行数；比较 summary totals 和 contributor snapshot；源文件 SHA-256 前后完全一致。每次报告只保存逻辑标识、镜像版本、记录数和比较摘要，不含绝对路径或凭据。

## 实际运行状态

本次成功运行使用 attempt `20260926T155524877Z-0d5c7915`，版本为 Hive 4.2.1、Hadoop 3.4.1、PostgreSQL 17.11-bookworm。报告位于被 Git 忽略的 `data/reports/hive/20260926T155524877Z-0d5c7915.json`，状态为 `success`、`provisional=true`。

验证覆盖 5 个仓库、2024/2025 两个年度的 10 个运行；Hive 查询得到 10 行运行摘要和 120 行月度指标。五类标准化资源按年记录数为：Commit 4867/3310、Issue 1683/1090、Pull Request 5248/4674、Contributor 2063/2062、Release 37/61（依次为 2024/2025）。全部 13 项月度指标、summary totals、Contributor snapshot、资源记录计数和分组汇总均与本地源数据一致；所有 mismatch 计数为 0，80 个源文件的 SHA-256 前后不变。处理层暂存投影不含嵌套 `raw`。

实跑期间依据 Hive 镜像的配置加载顺序，将只读配置挂载到 `HIVE_CUSTOM_CONF_DIR`；单用户隔离拓扑设置 `hive.server2.enable.doAs=false`，不授予 Hadoop 通配 proxyuser 权限。此配置只适用于本地教学/验证环境。六个 Compose 容器当前已停止，三个 Hive 专属 named volumes 保留；诊断中产生的早期失败 attempt 也未删除。

计划 33 的实际 Hive SQL 与数据一致性验收已通过。结果仅证明当前指定样例在单机教学拓扑上的读取和一致性，不代表多机扩展、生产容错、安全、高可用或性能验证。
