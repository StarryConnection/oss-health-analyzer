# FastAPI 本地查询接口

本目录提供面向本地开发的只读 API。接口只读取 `data/curated` 中已经生成的 `summary.json`、`metrics.jsonl`、`health.json` 和 `health-calibrated.json`，以及 `data/reports` 中的聚合实验报告，不会访问 GitHub、数据库或大数据集群，也不会在请求期间执行计算或写入文件。

## 数据根目录

默认读取仓库根目录下的 `data/curated`。可以在 `.env` 或系统环境变量中设置：

```env
CURATED_DATA_ROOT=data/curated
REPORTS_ROOT=data/reports
```

## 启动

从仓库根目录执行：

```powershell
$env:PYTHONPATH = "src"
python -m uvicorn project_health.api.main:app --host 127.0.0.1 --port 8000
```

## 接口

```text
GET /health
GET /api/v1/runs
GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/summary
GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/metrics
GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/health
GET /api/v1/reports/experiments
GET /api/v1/reports/experiments/{report_id}
GET /api/v1/reports/annotations
GET /api/v1/reports/annotations/{report_id}
```

`/api/v1/runs` 返回完整指标运行的仓库、运行 ID、时间范围、月份数量和 `health_available`。

`summary` 直接返回对应的 `summary.json`。`metrics` 返回 `items` 月度记录以及当前结果范围的元信息。

`metrics` 和 `health` 支持以下可选查询参数：

```text
start_period=YYYY-MM
end_period=YYYY-MM
```

起止月份均包含在筛选范围内。健康度接口会根据筛选后的月份重新计算整体分数、等级、最新月份、趋势和组件驱动因素。没有匹配月份时返回合法空结果；缺少 `health.json` 时返回 404。

健康度接口默认读取 `baseline-v1` 的 `health.json`。传入 `model=calibrated-v1` 时读取 `health-calibrated.json`，两种模型都沿用相同的月份筛选语义。

实验报告接口只返回经过 schema 校验的聚合内容。报告列表按照生成时间倒序排列，详情接口会隐藏原始数据、绝对路径、标注理由和标注者信息。实验报告和标注评估报告可以通过 `report_id` 明确选择；`provisional=true` 只表示本地候选模型或实验结果，不能直接作为论文最终结论。

## 错误和安全边界

- 非法月份或反向月份返回 400；
- 不存在的运行或结果文件返回 404；
- JSON 损坏或结果结构不一致返回 500；
- 路由参数只允许安全文件名字符，路径始终限制在 `CURATED_DATA_ROOT` 内；
- 报告路径只允许安全 JSON 文件名，并限制在 `REPORTS_ROOT` 内；
- API 不提供写接口，不接受 Token，不把本地绝对路径返回给客户端。
