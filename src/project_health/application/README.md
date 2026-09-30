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
```

上述路径是工作台的相对输出布局。源码入口 `python -m project_health app` 以当前工作目录为项目根，将 `data/` 与 `.env` 放在该目录下；桌面 EXE 的数据根优先级是 `--project-root`、`PROJECT_HEALTH_HOME`、`%LOCALAPPDATA%\ProjectHealth`，同样在该根下存放 `data/` 和 `.env`。EXE 使用打包资源中的 `config/health_models.json`，和用户可写数据分离；源码运行沿用仓库配置。默认端口分别为源码 `8765`、桌面 `8766`。普通 API 仍不启用任务控制。参见[桌面版说明](../../../docs/windows_desktop.md)。

每次在线分析继续创建新的批次和仓库运行。现有运行、处理结果、指标和报告不会被覆盖；对已处理本地批次重复运行时，既有输出冲突会由流水线明确拒绝。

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

## 边界

- 本模块不保存或接收命令行 Token；正式采集沿用 `GITHUB_TOKEN` 进程环境变量。
- GitHub URL 仅接受无账号、端口、查询参数和片段的 `https://github.com/<owner>/<repo>`。
- 本地批次只接受安全 batch ID，并将 manifest 路径限制在配置的 raw 根目录内。
- 任务文件不保存 Token、GitHub 原始响应或绝对路径；顶层异常和逐仓库错误在写入前再次脱敏。
- `jobs list/show/cancel`、`retry` 和 `--enqueue` 都不访问 GitHub；只有正式分析或显式 `jobs run-next` 会执行在线采集。
- 运行中取消只在安全阶段边界检查，不强制中断活动 HTTP 请求或正在运行的本地流水线阶段。
- 本模块不提供 HTTP、浏览器或桌面窗口；单端口 FastAPI 应用工厂和桌面启动器是外层组合，任务、数据根和模型配置由外层注入。
- 13 项指标、时间窗口、健康度模型和文件权威来源均沿用现有模块语义。
