# 项目开发手册

本文档约定本项目的本地开发、测试、配置管理和 Git 提交流程。项目目前以普通本地 Python 环境为起点，后续再逐步接入 GitHub 数据源、大数据处理和 Web 展示。

## 本地开发环境

建议使用 Python 3.10 或更高版本，并为项目创建独立虚拟环境。

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
$env:PYTHONPATH = "src"
```

### macOS 或 Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
export PYTHONPATH=src
```

## 配置和敏感信息

- `.env.example` 只保存变量名和非敏感默认值。
- 本地真实配置写入 `.env`，不得提交到 Git。
- GitHub Token、数据库密码、私有连接地址和密钥只能通过环境变量提供。
- 不要把 Token 放入命令行参数、源代码、测试样例、日志、README 或 Commit 信息。
- 真实采集数据、压缩包和大文件放在 `data/` 下，并由 `.gitignore` 排除。

## 开发流程

每次开发都按以下顺序进行：

1. 阅读相关模块和现有文档，确认改动范围。
2. 只实现一个可以独立验收的小功能。
3. 同步补充该功能需要的测试和文档。
4. 运行测试、Python 编译检查和敏感信息扫描。
5. 检查 `git diff`、`git status` 和待提交文件列表。
6. 功能验证通过后再提交 Commit。

## Commit 规则

每完成一个独立的新功能，必须创建一个单独的 Commit。一个功能对应的代码、测试和必要文档应放在同一个功能 Commit 中；不同功能、无关重构和临时文件不得混在一起。

本项目约定：

- 基线提交：`chore: initialize project skeleton`
- 新功能：`feat(<module>): <short description>`
- 修复：`fix(<module>): <short description>`
- 文档：`docs: <short description>`
- 配置或维护：`chore: <short description>`

示例：

```text
feat(ingestion): add GitHub REST collector
```

提交前至少运行：

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q
python -m compileall -q src tests
```

在 Windows 如果默认 pytest 临时目录出现权限错误，使用项目外的临时目录并禁用缓存插件：

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q --basetemp ..\_pytest-temp -p no:cacheprovider
```

如果功能涉及外部 API，还必须使用模拟响应覆盖成功、分页、鉴权失败、限流和网络错误场景。测试默认不得依赖真实 Token 或外部网络。

## 当前开发顺序

1. GitHub REST 数据采集。
2. 本地原始数据结构和数据清洗。
3. Commit、Issue、Pull Request、Contributor、Release 指标计算。
4. 健康度评分和趋势分析。
5. FastAPI 查询接口与结果存储。
6. 健康度模型配置化与初步校准评估。
7. Vue + ECharts 可视化。
8. PySpark、HDFS 和 Hive 的规模化处理。

每个阶段继续遵守“一个独立功能一个 Commit”的规则，并在进入下一阶段前保留可运行、可验证的版本。
