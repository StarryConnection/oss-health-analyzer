# 开发手册

本项目默认使用普通本地 Python 环境。Spark/HDFS 是可选验证和单运行物化路径，不是 Python 开发和测试的前置条件。

## 环境准备

建议使用 Python 3.10 或更高版本。

### Windows PowerShell

```powershell
cd D:\作业\毕设\项目
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:PYTHONPATH = "src"
```

### macOS 或 Linux

```bash
cd /path/to/project
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export PYTHONPATH=src
```

前端另需 Node.js/npm，依赖由 `frontend/package-lock.json` 锁定：

```powershell
cd frontend
npm ci
npm run dev
```

## 常用本地命令

从仓库根目录运行，先设置 `PYTHONPATH=src`。

```powershell
# 启动只读 API
python -m uvicorn project_health.api.main:app --host 127.0.0.1 --port 8000

# 测试与语法检查
python -m pytest -q tests
python -m compileall -q src tests

# 查看各命令参数
python -m project_health.ingestion.cli --help
python -m project_health.processing.cli --help
python -m project_health.analytics.cli --help
python -m project_health.bigdata.spark_metrics_cli --help
python -m project_health.storage.mysql_cli --help
python -m project_health.bigdata.hive_warehouse_cli --help
```

常用流水线、实验、论文材料及 Spark/HDFS 命令见根 [README](../README.md)、[实验指南](experiments/README.md) 和各模块 README。

## 配置与数据安全

- 复制 `.env.example` 为本地 `.env` 后再填写可选 `GITHUB_TOKEN`；也可直接使用系统环境变量。
- Token、密码和私有地址不得放进命令行参数、代码、文档、日志或测试数据。
- `data/raw/`、`data/processed/`、`data/curated/`、`data/spark-curated/` 和 `data/reports/` 用于本地结果，生成内容不应提交。
- MySQL 是可选本地只读查询副本；默认文件后端无需安装 Connector/Python。连接密码只放在被忽略的 `.env`，不要传入命令行或写入文档。
- MySQL 启动、显式初始化、导入、API 切换和停止命令见 [API 模块说明](../src/project_health/api/README.md)。停止容器时保留 named volume；不要使用 `down -v` 或 `prune`。
- 前端仅经由 FastAPI 读取聚合数据，不直接访问 `data/`。
- Spark/HDFS 操作前先阅读 [Spark/HDFS 模块说明](../src/project_health/bigdata/README.md)。不要使用 `down -v`、`prune` 或格式化已有 HDFS 数据卷。
- Hive SQL 验证使用独立的 `docker-compose.hive.yml`，只通过 `scripts/run_hive_warehouse.ps1` 导入明确列出的两个年度报告中的数据。运行前确认 Docker Engine、Docker Desktop 数据位置在 D 盘且剩余至少 12 GB；本地凭据位于被忽略的 `docker/hive/.env`，根目录 `.env` 不参与 Hive 配置。完成后容器停止、专用卷保留；禁止 `down -v`、prune 和格式化已有卷。操作说明与状态见[大数据模块](../src/project_health/bigdata/README.md)及[Hive 验证记录](experiments/hive_validation.md)。

## 开发与提交约定

1. 先读对应模块代码、测试和文档，再作小范围修改。
2. 一个独立功能的实现、测试和必要说明一起验收，并单独创建一个 Commit。
3. 提交前检查测试、编译结果、`git diff --check`、敏感信息和暂存文件清单。
4. 不把真实数据、无关重构或其他功能混入同一 Commit；已有用户文件应先核实再动。

提交信息使用 Conventional Commit 风格，例如 `feat(analytics): ...`、`fix(api): ...`、`docs: ...`。
