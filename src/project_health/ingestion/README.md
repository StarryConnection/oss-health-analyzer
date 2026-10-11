# 数据采集

本目录负责 GitHub、Gitee 和 GitLab REST API 的本地同步采集，覆盖 Commit、Issue、Pull Request（GitLab 为 Merge Request）、Contributor 和 Release。下面保留 GitHub v1 入口；Gitee/GitLab v2 的实例、身份和凭据约定见[平台使用说明](../../../docs/platform_repository_analysis.md)。GH Archive 未接入；现有指标不依赖它，数据源范围与限制见[数据源决策](../../../docs/experiments/data_sources.md)。

## 当前入口

从仓库根目录运行：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.ingestion.cli `
  --repo octocat/Hello-World `
  --since 2026-01-01 `
  --until 2026-01-31
```

正式采集要求 `GITHUB_TOKEN` 非空。单仓和批量 CLI 会加载仓库根目录的 `.env`；缺少 Token 时在创建客户端、写入输出或访问 GitHub 前失败。批量 `--dry-run` 只校验配置，不加载凭据或访问 GitHub。Token 不接受命令行参数。

普通用户也可用统一 CLI 的 `python -m project_health analyze` 执行完整分析，或从 `python -m project_health app` 打开单端口工作台；Windows 桌面版入口、数据根和 Token 读取位置见[桌面版说明](../../../docs/windows_desktop.md)。桌面/源码工作台先显示凭据是否已配置，纯本地预检不联网，只有明确创建任务才会开始采集。以下 `project_health.ingestion.cli` 和 `batch_cli` 命令仍兼容，适合直接执行采集或脚本化使用。

可选 `GITHUB_API_URL` 只允许不含凭据、查询参数或片段的 HTTPS API 根 URL；本机隔离测试可以使用 loopback HTTP。分页 `Link: rel=next`、API resource path 和 HTTP 重定向必须保持与此 URL 同源，避免将 Bearer Token 带到其他主机。失败 manifest 的错误字段和 CLI 错误会隐藏 Token、URL 与本机路径。成功/失败 manifest 仍将配置的 API 根地址作为来源元数据；自定义私有端点应只留在被 Git 忽略的本地运行目录，不能提交。原始采集 JSONL 同样是本地 Git 忽略数据。

Issues 请求会把窗口起点作为 GitHub API 的 `since`（最后更新时间下限）发送，同时仍在本地按 `created_at` 严格过滤采集窗口。这样可以跳过与当前窗口无关的历史分页，而不会把旧 Issue 因为近期更新误计入窗口。

批量采集使用仓库根目录的 JSON 配置，配置中的仓库按声明顺序串行执行：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.ingestion.batch_cli `
  --config config/repositories.example.json `
  --output-dir data/raw
```

执行配置检查而不加载 Token 或访问 GitHub：

```powershell
python -m project_health.ingestion.batch_cli `
  --config config/repositories.example.json `
  --dry-run
```

批量配置使用 `schema_version: 1`，必须包含 `since`、`until`、`per_page`、`max_pages` 和非空的 `repositories` 数组。所有配置会在第一次请求前完成校验，仓库不能重复，时间范围和分页参数沿用单仓库采集规则。

## 模块边界

- `github_client.py`：只负责 GET 请求、请求头、分页、有限重试和限流处理。
- `collector.py`：负责资源端点、时间窗口、Issue/PR 区分和采集流程编排。
- `storage.py`：负责每次运行的目录、JSONL 文件和 manifest 原子写入。
- `cli.py`：负责参数解析、环境变量加载和退出码。
- `batch.py`：负责批量配置校验、串行编排和批量 manifest。
- `batch_cli.py`：负责批量采集命令行参数、`.env` 加载和部分失败退出码。

采集模块不计算健康度指标，也不直接连接 MySQL、Hive、HDFS 或 Spark。采集结果先保存为本地 JSONL，后续由 `processing` 模块清洗和转换。

## 输出约定

每次采集写入独立 UTC 运行目录：

```text
data/raw/<owner>__<repo>/<UTC-run-id>/
├── commits.jsonl
├── issues.jsonl
├── pull_requests.jsonl
├── contributors.jsonl
├── releases.jsonl
└── manifest.json
```

真实数据和临时文件由根目录 `.gitignore` 排除，不应提交到仓库。

批量采集仍然为每个仓库生成独立的单仓库运行目录，并额外写入批量汇总：

```text
data/raw/
├── <owner>__<repo>/<UTC-run-id>/     # 单仓库 JSONL 和 manifest
└── batches/<batch-id>/manifest.json  # 批量状态和各仓库结果
```

批量任务使用一个 GitHub 客户端串行采集。单个仓库失败时会记录脱敏后的错误并继续后续仓库，但只要存在失败项，批量 manifest 的最终状态就是 `failed`，CLI 返回非零退出码。批次来源元数据包含配置的 API 根地址，但不包含 Token 或绝对本地路径；单仓和批次错误消息均会脱敏 URL。

## 重复运行与失败定位

Gitee/GitLab 共享客户端遵守服务器 `Retry-After` 的有效整数秒和 HTTP 日期：120 秒不会截为 60 秒，0 或过去日期允许立即重试；缺失或非法值才使用原有有界退避。等待仍可取消，尝试次数仍有界。程序调用方可设置每次 HTTP 请求的累计 `retry_wait_budget`（有限非负秒数，默认不设等待预算）；剩余预算不足时明确失败，绝不缩短服务器等待后提前请求。该预算与网络超时、任务截止时间是不同约束。GitHub 既有完整服务器等待行为保持兼容。语义依据 [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3)，离线假时钟测试不执行真实两分钟等待。

缺少令牌、401/403、404、限流等待及页限提示保留可核对状态和操作建议；404不能区分资源不存在与对当前账号隐藏。资源部分失败的固定资源名和脱敏原因会进入批次/任务的 `source_collection` 错误列表，仍继续生成允许的指标与双模型，状态保持 `partial_failure`，相关计数不完整时为null。旧v2部分结果缺少此错误字段仍可处理。真实权限和版本另按[六类验收预检](../../../docs/experiments/platform_online_precheck_2026-10-12.md)逐类验证。

- 每次单仓运行和批次都会使用新的 UTC 时间 ID。重新执行采集会重新请求配置中的全部仓库，不会续跑或按内容去重；已有运行和批次不会被覆盖。
- 批次 manifest 的 `items[].run_directory` 指向该仓库本次运行目录。若仓库在运行目录创建前就失败，该字段不存在；目录创建后的采集失败会同时留下单仓 `status: failed` manifest，批次项包含该 run ID 和相对目录。
- 失败运行中的已完成资源和 `.partial` 文件会保留供检查。不要手工改写 manifest 或复用该运行目录；重新采集会创建新 run ID。批量重跑会重新采集整个配置，不会只重试失败仓库。
- 直接运行本模块 CLI 是显式前台采集，没有定时调度；本地工作台只有在用户明确创建分析任务后才由进程内串行 runner 在后台执行。达到 `max_pages` 仍存在下一页时会明确失败，不会将截断结果标为成功。
