# 应用编排服务

`project_health.application` 是第二阶段新增的共享应用层。它把已有 GitHub 批量采集与本地批量流水线组合成结构化 Python 接口，供统一 CLI、后续本地任务运行器和应用控制 API 复用。

## 当前入口

```python
from project_health.application import (
    AnalysisPaths,
    preflight_analysis,
    run_analysis,
    run_existing_batch,
)
```

- `preflight_analysis(...)`：接受一个或多个 `owner/repo` 或标准 GitHub HTTPS URL，校验日期、分页参数和重复仓库。该函数不读取 Token、不访问网络、不创建文件。
- `run_analysis(...)`：从进程环境读取既有采集模块要求的 `GITHUB_TOKEN`，串行执行批量采集，再执行标准化、指标和两个健康度模型。
- `run_existing_batch(batch_id, ...)`：只处理 `data/raw/batches/<batch-id>/manifest.json` 对应的既有本地批次，不访问 GitHub，也不需要 Token。
- `AnalysisResult.to_dict()`：只公开批次/报告 ID、仓库、运行 ID、阶段状态和脱敏错误，不包含 Token 或本机绝对路径。

输出根默认保持现有约定：

```text
data/raw/
data/processed/
data/curated/
data/reports/batch_pipeline/
```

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
```

加 `--json` 可取得不包含秘密和绝对路径的机器可读结果。旧模块 CLI 继续可用。

## 边界

- 本模块不保存或接收命令行 Token；正式采集沿用 `GITHUB_TOKEN` 进程环境变量。
- GitHub URL 仅接受无账号、端口、查询参数和片段的 `https://github.com/<owner>/<repo>`。
- 本地批次只接受安全 batch ID，并将 manifest 路径限制在配置的 raw 根目录内。
- 本模块是同步业务服务，不负责后台线程、任务持久化、HTTP、浏览器或桌面窗口；这些能力由后续计划独立实现。
- 13 项指标、时间窗口、健康度模型和文件权威来源均沿用现有模块语义。
