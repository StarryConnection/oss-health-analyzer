# 应用编排服务

`project_health.application` 是共享应用层。它把已有 GitHub 批量采集与本地批量流水线组合成结构化 Python 接口，供统一 CLI、本地串行任务运行器和应用控制 API 复用。

## 当前入口

```python
from project_health.application import (
    AnalysisPaths,
    JobStore,
    SerialJobRunner,
    preflight_analysis,
    run_analysis,
    run_existing_batch,
)
```

- `preflight_analysis(...)`：接受一个或多个 `owner/repo` 或标准 GitHub HTTPS URL，校验日期、分页参数和重复仓库。该函数不读取 Token、不访问网络、不创建文件。
- `run_analysis(...)`：从进程环境读取既有采集模块要求的 `GITHUB_TOKEN`，串行执行批量采集，再执行标准化、指标和两个健康度模型。
- `run_existing_batch(batch_id, ...)`：只处理 `data/raw/batches/<batch-id>/manifest.json` 对应的既有本地批次，不访问 GitHub，也不需要 Token。
- `AnalysisResult.to_dict()`：只公开批次/报告 ID、仓库、运行 ID、阶段状态和脱敏错误，不包含 Token 或本机绝对路径。
- `JobStore`：在所选应用数据根的 `data/runtime/jobs/` 原子保存 schema v1 任务状态，提供列表、恢复、取消和失败仓库重试。
- `SerialJobRunner`：通过系统文件锁保持单执行器；统一 CLI 的 `jobs run-next` 可前台执行一个任务，源码/桌面工作台在应用生命周期内使用单工作线程。

输出根默认保持现有约定：

```text
data/raw/
data/processed/
data/curated/
data/reports/batch_pipeline/
data/monthly/
```

上述路径是工作台的相对输出布局。源码入口 `python -m project_health app` 以当前工作目录为项目根，将 `data/` 与 `.env` 放在该目录下；桌面 EXE 的数据根优先级是 `--project-root`、`PROJECT_HEALTH_HOME`、程序内记住的工作区、`%LOCALAPPDATA%\ProjectHealth`，同样在该根下存放 `data/` 和 `.env`。EXE 使用打包资源中的 `config/health_models.json`，和用户可写数据分离；源码运行沿用仓库配置。默认端口分别为源码 `8765`、桌面 `8766`。普通 API 仍不启用任务控制。参见[桌面版说明](../../../docs/windows_desktop.md)。

每次在线分析继续创建新的批次和仓库运行。现有运行、处理结果、指标和报告不会被覆盖；对已处理本地批次重复运行时，既有输出冲突会由流水线明确拒绝。

本地应用默认在 `data/monthly/<批次 ID>/<运行键>/` 生成 `raw`、`processed` 和 `metrics` 月度文件。各层分别报告生成状态；评分已完成但某层文件生成失败时，任务标为部分失败，可用评分保留。早期任务不追加月文件；通过共享 Python 接口执行时，可用 `AnalysisPaths.projection_root` 显式启用。月度文件是可重建的副本，原运行文件仍是分析的权威来源。缺少某月行不等于零；覆盖信息请以原成果的来源与统计限制为准。

## 统一 CLI

从项目根目录设置 `PYTHONPATH=src` 后，可通过共享服务的统一适配器运行：

```powershell
# 纯本地诊断，不访问网络
python -m project_health doctor

# 只校验输入，不读取 Token、不访问网络、不写数据
python -m project_health analyze `
  --repo https://github.com/fastapi/fastapi `
  --since 2025-01-01 `
  --until 2025-12-31 `
  --dry-run

# 正式端到端分析；Token 仅从当前进程或根 .env 读取
python -m project_health analyze `
  --repo fastapi/fastapi `
  --since 2025-01-01 `
  --until 2025-12-31

# 处理尚未生成下游结果的既有本地批次
python -m project_health analyze --batch-id <batch-id>

# 批量配置校验或执行
python -m project_health batch --config config/repositories.example.json --dry-run

# 纯本地入队、查看和显式执行
python -m project_health analyze `
  --repo fastapi/fastapi `
  --since 2025-01-01 `
  --until 2025-12-31 `
  --enqueue
python -m project_health jobs list
python -m project_health jobs run-next
python -m project_health jobs cancel <job-id>
python -m project_health retry <job-id>
```

加 `--json` 可取得不包含秘密和绝对路径的机器可读结果。旧模块 CLI 继续可用。

## 已有成果的预览与导入

`project_health.application.curated_import.CuratedImportService` 为桌面控制 API 和 `curated-import` CLI 提供同一套校验及复制服务。来源参数指向包含 `owner__repo/<run-id>/` 的 curated 目录；目标参数为独立工作区根，实际写入其 `data/curated/`。预览只读，必须显式确认才会复制：

```powershell
$env:PYTHONPATH = 'src'
python -m project_health curated-import `
  --source '.\data\curated' `
  --project-root 'D:\ProjectHealthWorkspace' --json

# 重新预览通过后，显式确认复制
python -m project_health curated-import `
  --source '.\data\curated' `
  --project-root 'D:\ProjectHealthWorkspace' --confirm --json
```

第一版仅复制 `summary.json`、`metrics.jsonl`、`health.json` 和可选 `health-calibrated.json`，单文件上限为 16 MiB。它校验仓库/运行身份、自然月边界、必需字段和模型对应关系；可选 calibrated 模型缺失会列在预览中。相同身份且四类文件内容一致时跳过，不同内容拒绝整批导入。目录链接、junction、路径逃逸和未经契约认可的 JSON 字段不能作为成果导入。

提交会重新检查源文件指纹和 SHA-256，先写入目标的暂存目录，再提交已校验运行；来源标记、相对路径、哈希和导入时间保存在目标 `data/runtime/curated-imports.json`。任务入队、执行领取、导入和工作区切换共用工作区操作锁。存在排队/运行任务时不导入、不切换；复制失败或取消会回滚本次新增结果。若操作系统阻止回滚，返回 `rollback_incomplete`，写恢复标记并禁止继续导入，界面将来源状态显示为不可读取，需先检查报告的相对路径。

此命令不加载启动目录或目标目录的 `.env`，查询来源说明只使用当前进程的 `API_DATA_BACKEND`，默认 `files`。若显式为 `mysql`，输出说明本次仅复制本地文件，不会写入数据库或切换后端。命令不复制 raw、标注、凭据、报告及历史任务，不采集、不重算。预览/提交的结果使用 JSON 输出；取消的 CLI 退出码为 130，校验或导入失败为 1。

## 边界

- 本模块不保存或接收命令行 Token；正式采集沿用 `GITHUB_TOKEN` 进程环境变量。
- GitHub URL 仅接受无账号、端口、查询参数和片段的 `https://github.com/<owner>/<repo>`。
- 本地批次只接受安全 batch ID，并将 manifest 路径限制在配置的 raw 根目录内。
- 任务文件不保存 Token、GitHub 原始响应或绝对路径；顶层异常和逐仓库错误在写入前再次脱敏。
- `jobs list/show/cancel`、`retry` 和 `--enqueue` 都不访问 GitHub；只有正式分析或显式 `jobs run-next` 会执行在线采集。
- 运行中取消只在安全阶段边界检查，不强制中断活动 HTTP 请求或正在运行的本地流水线阶段。
- 本模块不提供 HTTP、浏览器或桌面窗口；单端口 FastAPI 应用工厂和桌面启动器是外层组合，任务、数据根和模型配置由外层注入。
- 13 项指标、时间窗口、健康度模型和文件权威来源均沿用现有模块语义。
