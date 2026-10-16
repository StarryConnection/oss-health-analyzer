# 完整项目交接文档

> **最新非视觉续接（2026-10-16）**：用户现明确排除视觉验收。`c9a0dd3 / 06333fa`已修复评分贡献精度与npm配置隔离，最新自动1111 passed/5 skipped、前端220；1282保护项不变。未做新视觉/原生或重建EXE，旧1a3aaa8候选不含本轮修复。入口见[非视觉完善记录](experiments/nonvisual_improvements_2026-10-16.md)。以下快照与可视证据均保留其原始来源适用范围。

> **续接更新（2026-10-16）**：本文保留10月15日历史快照。后续`920fb66`已修复source-v1三月事实兼容，最新完整回归1110 passed/5 skipped、前端218；R3 A最终源及R4修复源浏览器已有新证据，新修复候选来自clean1a3aaa8、1280项保护基线不变，包身份/正式前端复验及实际限制见[10月16日续接验收](experiments/offline_continuation_acceptance_2026-10-16.md)。不要把本文旧c426冻结/包或未验收描述当作最新修复已入包；原生、真实联网和研究仍未全部完成。

核对日期：2026-10-15（北京时间）

项目：开源软件项目活跃度与健康度分析系统

软件仓库：`D:\作业\毕设\项目`

本文面向接手整个软件项目的开发者，包含现有系统、启动方式、数据资产、版本、验证、限制和后续工作，不仅是Gitee/GitLab或四轮推进的进度摘要。论文正文、学校材料和真实数据保留原位，本次没有重算或迁移它们。

**交接结论：主体系统可运行，GitHub/Gitee/GitLab、本地任务、指标与双模型、看板和桌面基础已实现；当前产品源码0.8.0完整自动回归通过，但最新R3 A/C与R4的逐包原生交付尚未收口。真实联网、平台校准及研究条件项仍待验收，不能称全部计划已完成。**

## 1. 接手先看这张表

| 项目 | 当前事实 |
| --- | --- |
| Git根 | `D:\作业\毕设\项目`；外层`D:\作业\毕设`是毕设工作区，不是软件仓库 |
| 分支/工作树 | `master`，单工作树；本次交接开始核对HEAD为`76bf0d05563505856a62f1465216081d3cdbf72b`，后续交接文档提交以`git log`为准 |
| 当前产品版本/冻结来源 | `0.8.0`候选；产品冻结`c426992f774240d80b3a3845e37328e94cf5c22c`，其后的交接更新为文档变更 |
| 当前自动回归 | Python **1107 passed / 5 skipped**，前端 **217 passed**；编译、CLI help、PS5.1/7解析、生产构建与桌面构建边界全部exit0 |
| 最近完整离线交付 | 第1轮`0.6.0`已有完整分层交付；第2轮`0.7.0`已建包并补原生证据；`0.8.0`三个独立新包仍是验收候选 |
| 已有真实成果 | 仓库`data/curated`：**7个仓库、15个运行、230条月度记录**；全部v1、无source证据；另有15个仅供离线方法验证的baseline-v2文件 |
| 保留桌面成果 | `dist/windows-plan60-20261002/workspace/data/curated`同为7/15/230，无source，无baseline-v2附加文件；与仓库数据根是两处独立路径 |
| 默认数据/后端 | Python文件成果为权威来源，默认`files`；MySQL/Spark/Hive是可选分支，不是启动普通看板的前提 |
| 联网授权 | 用户已明确“联网暂待验收，继续离线功能”；本轮未新增真实平台样本或私有授权 |
| 子代理约定 | 本项目已确认允许，沿用`gpt-6-luna / max`；无需重复询问，责任不重叠，主代理审阅/集成/限定提交 |

上述数据数量在本次只读盘点中重新核对，读取错误0。它们是运行记录数，跨运行月份可重叠，不是230个独立研究样本。历史无source不能补写为完整，也不能直接重建贡献扩展。

## 2. 系统做什么，以及做到哪里

系统从仓库活动数据生成UTC月度指标，计算候选健康度，在本地看板、桌面程序和离线报告中展示结果。它是本地教学/研究软件，不是部署到公网的多用户平台。

| 能力 | 当前实现与验收边界 |
| --- | --- |
| GitHub采集 | Commit、Issue、PR、Contributor、Release；分页、限流等待、窗口和批次、脱敏错误；保留旧v1成果 |
| Gitee/GitLab | 统一v2身份、Gitee多状态、GitLab子组/MR、自建HTTPS实例、实例与PAT隔离；合成管线、浏览器和0.4/0.5旧包原生已有记录；六类真实联网待验收 |
| 标准化 | 平台原生时间字段、UTC窗口、去重、无效/过滤计数和来源完整性 |
| 月度指标/评分 | 13项核心指标；产品展示baseline-v1和calibrated-v1，历史内嵌参数解释，缺失组件重新归一化权重 |
| 应用任务 | 预检、排队/串行执行、持久状态、取消、重试、重启中断收敛；操作不覆盖原任务或成果 |
| 资料库/比较 | 平台/实例/覆盖等筛选、收藏/别名/备注、同仓库不同运行或不同仓库比较、逐项读取/重试和冻结导出 |
| 工作区/诊断 | 显式工作区、查看偏好恢复、安全门禁、冻结诊断预览和原生保存；第1轮已完成离线交付 |
| 完整资源复用 | 默认重新采集；可显式复用合格旧完整资源，在新run中记录原快照/来源；真实请求节省未获联网证明 |
| 备份恢复 | 有界ZIP、严格manifest/内容/身份校验、预览/冲突/逐run原子恢复、CLI和原生桥；最新C包原生往返待收口 |
| 事实摘要 | 确定性三月提交/活跃贡献者/已存双模型分数变化，逐月证据跳转、同快照HTML；不推断原因或未来风险 |
| 贡献结构 | 可选独立扩展，Top-1/Top-3集中度、相邻月留存、身份/完整性限制；显式CLI生成、v1/v2受保护读取与导出 |
| 实验/人工参考 | 固定2024/2025样本、候选模型比较、标注评估和材料审计；provisional/draft与参考质量限制保留 |
| 平台验证工具 | 显式选择v1/v2样本、分组/时间隔离、参考与缺失检查、聚合评价；研究接受条件未冻结，不宣称平台校准 |
| 可选大数据/查询 | MySQL查询副本、Spark/HDFS一致性与物化、Hive SQL与固定只读网关有历史本地验证；不代表生产集群或新平台支持 |

当前核心指标不含Star/Fork历史、Issue积压/关闭率、首响时间、评论采集或预测。额外评论首响是条件任务，不能为补数擅自扩大采集。

## 3. 架构与代码入口

```text
GitHub / Gitee / GitLab（只有显式执行分析才可能联网）
          ↓ ingestion
raw JSONL + manifest
          ↓ processing
processed JSONL + manifest
          ↓ analytics.metrics
summary.json + metrics.jsonl
          ↓ analytics.health
health.json + health-calibrated.json
          ├─ 可选 contributor-structure.json
          ├─ FastAPI 查询/受保护control → Vue/ECharts
          ├─ CLI / 导入 / ZIP归档 / CSV和HTML
          └─ pywebview桌面壳（内置前端，loopback服务）

可选分支：文件成果 → MySQL查询副本；processed → Spark/HDFS或Hive校验
```

| 文件/模块 | 接手职责 |
| --- | --- |
| [统一CLI](../src/project_health/cli.py) | `python -m project_health`，doctor/analyze/batch/jobs/retry/curated-import/backup/app |
| [应用编排](../src/project_health/application/README.md) | AnalysisPlan、平台编排、JobStore、SerialJobRunner、严格导入/归档/恢复 |
| [平台身份](../src/project_health/platforms.py) | 平台、规范实例URL、remote ID与repository_id，避免按展示名合并 |
| [采集](../src/project_health/ingestion/README.md) | GitHub客户端、Gitee/GitLab适配、资源分页/完整性/复用 |
| [标准化](../src/project_health/processing/README.md) | raw→processed、平台字段/时间、去重与异常统计 |
| [分析](../src/project_health/analytics/README.md) | 指标、健康度、评分解释、贡献结构、实验/标注/验证工具 |
| [API](../src/project_health/api/README.md) | 默认只读app、严格curated读取、可选查询后端与应用control |
| [本地应用](../src/project_health/local_app.py) | 同端口静态资源/API、明确工作区、loopback监听与服务生命周期 |
| [桌面壳](../src/project_health/desktop_app.py) | 工作区与元数据、原生选择/保存、WebView2/浏览器模式及关闭 |
| [前端入口](../frontend/src/App.vue) | 运行/月选择、页面生命周期、异步结果隔离及各面板集成 |
| [前端说明](../frontend/README.md) | api/workspace、comparison、insights、export、native preferences及组件 |
| [可选大数据](../src/project_health/bigdata/README.md) | Spark/HDFS、Hive校验与只读查询栈 |
| [打包规格](../packaging/project_health_desktop.spec) | EXE资源，前端/模型配置；不打包.env、用户data、.git或node_modules |

[架构说明](architecture/system_overview.md)保留了早期GitHub及可选栈细节；新平台与R3/R4当前契约以[平台指南](platform_repository_analysis.md)、[四轮状态](plans/development_execution_status_2026-10-12.md)和本文为准。

## 4. 目录、数据资产与保护范围

| 位置 | 内容与处理约定 |
| --- | --- |
| `src/`、`frontend/src/`、`tests/`、`scripts/` | 源码、测试、运行/验收/构建入口；沿用现有位置 |
| `config/health_models.json` | 模型参数；历史评分解释优先使用结果内嵌参数，不能用当前配置覆盖解释 |
| `config/repositories*.json` | 示例和固定实验配置；不是本轮联网授权 |
| `data/raw`、`data/processed` | 原始/标准化活动与manifest，可能含私有身份或事件；不归档到普通成果ZIP |
| `data/curated` | 默认权威聚合成果，现有7/15/230；不可覆盖历史run来做测试 |
| `data/reports` | 批次、实验、标注、校准、Hive等报告；来源与provisional状态必须保留 |
| `data/annotations` | 模板、源标注、合并工作文件和说明；源标注只读保留，不修改标注者身份或未知值 |
| `data/runtime` | 任务和工作区运行状态；不作为分析活动数据，不写PAT |
| `data/spark-curated` | 可选Spark输出，与Python权威根隔离 |
| `build/acceptance` | 合成夹具、日志、截图和失败轮次；Git忽略，不应广泛清理 |
| `dist` | 各轮EXE、sidecar、旧workspace与快捷方式；新包用新目录，旧包保留 |
| 根`.env`、`docker/hive/.env` | 本地秘密配置；本次仅核对存在性和保护哈希，不解析、显示或复制秘密值 |
| `%LOCALAPPDATA%\ProjectHealth` | 桌面默认数据根；与软件仓库data不同 |
| `%LOCALAPPDATA%\ProjectHealthStudio` | 最近工作区、查看/资料库元数据等宿主偏好；不是默认成果根 |
| `D:\作业\毕设\文档`、`归档` | 毕设正文、学校资料及历史产物；与软件开发区分，导航见[目录职责](workspace_layout.md) |

仓库`data/curated`新增的15个 `health-baseline-v2.json`有意保留；旧桌面workspace没有这15份附加文件。不要为“目录一致”而删除、迁移或反向覆盖。

本轮保护before/after均已完成：**1274项基线哈希无变化、0跳过**，宿主偏好0增0删、存在性未变；受保护根0意外新增/删除，仅增加预先声明的三个新包各EXE/sidecar共6文件。证据为本轮`protection01/protection-{before,after}.json`，当前实例状态见第14节。保护核对只记录哈希，不把秘密内容复制到交接。

## 5. 环境与启动方式

### 5.1 本机已核对环境

- Windows x64；Python **3.12.10**。
- 当前PATH下Node.js **24.15.0**、npm **11.12.1**；浏览器验收可另用Codex捆绑运行时，具体命令以对应QA日志为准。
- 本轮完整入口实际使用Windows PowerShell **5.1**与PowerShell **7.6.5**解析；两者都通过。
- 桌面依赖见 `requirements-desktop.txt`，PyInstaller **6.22.3**、pywebview **6.2.1**；前端Vue/Vite/ECharts由package-lock锁定。本轮Vite实际6.4.3。
- WebView窗口需要Microsoft Edge WebView2 Runtime；程序不自动下载它。普通浏览器/源码模式及EXE的`--browser`有独立边界。

首次新环境按[开发手册](DEVELOPMENT.md)安装 `requirements.txt`与前端依赖；仅打包安装 `requirements-desktop.txt`。`requirements-mysql.txt`和`requirements-spark.txt`是可选项。已有`.venv`、node_modules或外层虚拟环境先核对再复用，不原地重建。

### 5.2 查看已有成果：已验收旧包

以下命令是交接操作说明，本次编写文档没有启动真实成果工作区。先检查端口和现有实例，正常关闭自己旧窗口，不停止未知进程。

```powershell
Set-Location 'D:\作业\毕设\项目'
& '.\dist\windows-round1-20261012-01a129b9-03\ProjectHealthStudio.exe' `
  --project-root "$PWD\dist\windows-plan60-20261002\workspace"
```

该0.6.0包是最近已完整离线交付的一轮，含更早平台能力；0.7/0.8新增功能不能据此宣称已验收。EXE默认端口8766，可显式`--port`选用另一个空闲端口。

桌面数据根优先级为：`--project-root` → `PROJECT_HEALTH_HOME` → 已记住工作区 → `%LOCALAPPDATA%\ProjectHealth`。直接双击与带参快捷方式可能打开不同数据根；显示0运行时先核对根目录，不重新采集或导入覆盖。

### 5.3 从当前源码启动

```powershell
Set-Location 'D:\作业\毕设\项目'
$env:PYTHONPATH = "$PWD\src"
$env:PYTHONUTF8 = '1'
$env:API_DATA_BACKEND = 'files'
Push-Location frontend
npm run build
Pop-Location
python -m project_health app --no-open --port 18780
```

源码app以**当前cwd**为工作区，从该处读取`.env`和`data`；没有EXE的`--project-root`覆盖项。默认端口8765，上例显式18780，须先确认空闲。它可以创建任务，最终确认执行才可能联网。只查看已有文件不要求平台PAT。

**重要：**`verify_local.ps1`的前端build写临时目录并清理，正式桌面构建写本次work/frontend-dist；二者均不更新仓库`frontend/dist`。源码启动前应明确执行上面的生产构建，不能把旧dist配上新Python源。本轮已发现并保留一次这类QA输入错误。

### 5.4 分离前后端开发

```powershell
# 终端一：默认只读查询API
$env:PYTHONPATH = "$PWD\src"
python -m uvicorn project_health.api.main:app --host 127.0.0.1 --port 8000

# 终端二：frontend目录，Vite默认代理/api至127.0.0.1:8000
npm run dev -- --host 127.0.0.1
```

该Uvicorn模块级app不注册控制API，新增任务/新平台受保护读取等能力受限。需要完整本地应用能力时使用同端口app或桌面入口，不能放宽CORS/会话校验来绕过。

## 6. 数据与身份契约

- UTC统计窗口左闭右开；CLI的`--since/--until`是含端点自然日，内部转换为end-exclusive。部分月份必须保留限制，不按天数外推。
- GitHub旧v1通常为 `data/<层>/owner__repo/<run_id>`；新平台v2为 `data/<层>/<repository_id>/<run_id>`。
- v2身份精确包含 `platform, instance_url, remote_id, path, visibility, repository_id`。稳定ID为平台前缀加对平台/规范实例URL/remote ID的完整SHA-256，不按同名路径合并实例。
- summary与health携带统一身份/source；v2每行metrics携带repository_id。run、平台、实例、月份不能混用。
- `0`是有证据的零；`null`是不可用/不完整/无合适分母等状态；缺行、未知source与无样本分别处理。旧v1可能只保留事件月份，不能补造空月0。
- 核心读取/导入需要summary、metrics、baseline health；calibrated health可选。贡献结构也是可选，不改变核心13指标或两模型结果。
- 历史无source成果可以继续读取，但覆盖为unknown，不能据行值或生成时间提升完整性。

原始Contributor列表是采集时快照，不等于月度活跃人数，也不是历史贡献者变化。GitLab原生commit作者name/email不当作稳定账号ID，缺可靠身份时保留未知。

## 7. 13项指标与模型

| 字段 | 含义 |
| --- | --- |
| `commit_count` | 月度提交数 |
| `issue_opened_count` / `issue_closed_count` | Issue创建/窗口内关闭动作 |
| `pr_opened_count` / `pr_closed_count` / `pr_merged_count` | PR或MR创建/关闭/合并动作 |
| `pr_merge_rate` | 合并与关闭计数口径下的比率，无分母时不填0 |
| `active_contributor_count` | 当月活动作者去重数，依赖可靠身份 |
| `release_count` | 月度Release数 |
| `issue_closed_duration_sample_count` / `issue_closed_median_days` | 合法Issue关闭时长样本数/中位天数 |
| `pr_merged_duration_sample_count` / `pr_merged_median_days` | 合法PR/MR合并时长样本数/中位天数 |

精确定义见[数据字典](experiments/data_dictionary.md)及metrics实现。关闭/合并事件必须落在请求窗口，不能把全生命周期动作全部算入当前月。

| 模型 | 产品定位 |
| --- | --- |
| `baseline-v1` | 默认，activity/collaboration/responsiveness权重0.40/0.35/0.25，结果`health.json` |
| `calibrated-v1` | 手工候选权重0.35/0.35/0.30，结果`health-calibrated.json`；不等于已经完成平台校准 |
| `baseline-v2` | 离线相对评分与低活跃封顶的方法验证模型；仅health CLI/独立结果，不接入产品API、比较、摘要、导出或归档白名单 |

v2活动组件缺任一必需输入时排除整个组件，协作组件缺可靠人数时排除；总分按可用组件权重重新归一化，全部不可用则null。解释来自该运行内嵌参数，不使用当前配置改写历史分数。Gitee/GitLab始终保留“迁移应用，尚未针对本平台校准”。

## 8. 配置、凭据与API边界

| 配置组 | 使用方式 |
| --- | --- |
| `GITHUB_TOKEN` | GitHub正式执行需要；不通过命令行参数传Token |
| `GITEE_TOKEN`、`GITLAB_TOKEN`、`GITLAB_TOKEN_<实例ID大写下划线>` | 新平台环境凭据；也可由界面设置会话PAT，URL绑定不得随实例改址自动转发 |
| `API_DATA_BACKEND` | 默认files；显式mysql只用于已支持的旧成果查询副本 |
| `CURATED_DATA_ROOT`、`REPORTS_ROOT` | 可选查询根覆盖；验收显式隔离，避免读错数据根 |
| `PROJECT_HEALTH_HOME` | 桌面工作区候选；不作为源码app的数据根覆盖项 |
| `MYSQL_*` | writer与API reader分离；不在交接复制值或把writer/root传给API child |
| `HIVE_QUERY_ENABLED`及Hive/网关配置 | 默认关闭，显式部署/启动才启用固定只读查询 |

Gitee固定gitee.com，GitLab.com有内置实例，自建GitLab支持HTTPS端口及部署前缀。排队/运行任务依赖实例时禁止改址/删除；重试绑定原实例ID与规范URL。PAT只驻留会话，环境凭据绑定为非秘密配置，实例改址/重启不能把旧PAT自动送到新地址。

| 入口 | 规则 |
| --- | --- |
| `/api/v1/runs`及旧`projects/.../runs/...` | 兼容旧v1查询；排除全部新平台成果 |
| `/api/v1/control/runs` | 应用会话中的成果列表，包含新平台 |
| `/api/v1/control/repositories/{repository_id}/runs/{run_id}/...` | 固定新平台明细路由，不接任意路径 |
| `/api/v1/control/projects/{owner}/{repo}/runs/{run_id}/contributor-structure` | 新增合法v1扩展的受保护读取，不增加匿名扩展路由 |
| 任务/工作区/导入/归档control | 应用工厂显式注册；会话头`X-Project-Health-Session`、精确Host/Origin；GET可省略Origin，写操作要求匹配Origin |

会话令牌仅由启动器注入同源页面的非缓存meta，不写磁盘/命令行/URL/localStorage。不要把默认只读app改成远程控制入口，也不要添加`*`来源绕过限制。

## 9. 任务、复用、导入、归档和导出

### 9.1 CLI与任务

```powershell
python -m project_health doctor --json
python -m project_health analyze --platform gitee --repo acme/demo --since 2025-01-01 --until 2025-01-31 --dry-run --json
python -m project_health jobs list
python -m project_health jobs show <job-id>
python -m project_health retry <job-id> --json
```

`--dry-run`不联网、不写成果；`--enqueue`只入队，`jobs run-next`才执行。直接正式analyze或界面最终确认可能触发联网，本交接不授权执行示例仓库。异常退出后running收敛为interrupted，不自动重跑；取消在安全阶段边界响应。

复用默认关闭，显式选择后只接受同身份/窗口/参数、来源和文件校验完整的资源；不续接旧部分页。新run记录哪些reused/collected、原run和快照时间；旧快照不是当前重新抓取。真实节省量待联网验证。

### 9.2 严格导入与ZIP

导入先preview再commit，逐文件核验版本/身份/字段/目录/哈希与变更，拒绝链接或路径逃逸；不注册实例、不联网、不覆盖已有不同内容的run。合法无扩展旧成果继续有效，坏的已知扩展不能被忽略。

ZIP只含选定curated白名单及manifest。核心归档格式1；含贡献扩展的新归档格式2；当前读者兼容合法1/2，未知版本明确拒绝。最多32运行，有文件数/长度/总解压量/压缩比上限，拒绝Zip Slip等异常。CLI创建仅新目标；桌面保存经过用户系统对话框选择，取消不写、失败保留旧目标。

```powershell
python -m project_health backup create --project-root <源工作区> --selection-file <选择JSON> --output <新ZIP> --json
python -m project_health backup preview --project-root <目标工作区> --archive <ZIP> --json
python -m project_health backup restore --project-root <目标工作区> --archive <ZIP> --expected-sha256 <预览SHA256> --json
```

恢复逐run原子，批次可以partial；完成部分保留，不能宣称整批回滚。源变动、目标冲突、占用任务、取消或响应不确定后需要刷新实际成果。普通浏览器没有原生选择/保存桥，不应注入假pywebview来冒充验收。详见[归档操作](curated_archive_workflow.md)、[格式](curated_backup_format.md)和[恢复契约](curated_restore_contract.md)。

### 9.3 事实摘要、贡献扩展及报告

事实摘要只从同一校验快照评估连续三个完整UTC月，描述严格上升/下降/持平，未满足则列原因；同一冻结摘要用于界面和HTML。贡献扩展通过：

```powershell
python -m project_health.analytics.cli --input-dir <新processed运行> --output-dir <新curated根> --contributor-structure
```

普通分析任务不自动生成扩展。扩展自身schema固定1，`curated_schema_version`为1/2；v2还要求完整实例身份。集中度仅取可辨识非Bot提交子集；完整空月集中度null，完整非空基期后空当前月留存可为0。扩展不持久个人ID、昵称、邮箱或提交内容。

CSV/HTML保留仓库身份、窗口、覆盖与缺失原因，贡献结构缺失时CSV留空/HTML不出小节，不补0。原生报告/归档保存沿用既有授权桥和原子写入。详见[事实规则](fact_summary_rules.md)、[摘要使用](dashboard_fact_summary.md)、[扩展契约](contributor_extensions_contract.md)。

## 10. 可选MySQL、Spark/HDFS、Hive

这些分支已有历史本地验收，**本次交接没有启动Docker/数据库/集群，也没有重新确认当前运行状态**。

| 分支 | 已有用途/证据 | 接手限制 |
| --- | --- | --- |
| MySQL | curated和报告的可选查询副本，真实reader授权与固定API对照已有验收 | 新平台curated v2不支持；不回退writer；授权脚本会改账号/权限，须明确运维授权 |
| Spark/HDFS | 13指标parity、固定批次与单运行物化，输出隔离spark-curated | 本地Standalone/单节点验证，不是多机或生产性能结论；评分仍由Python完成 |
| Hive v1/v2 | 由成功报告确定清单，HDFS外部表、SQL一致性、v2动态窗口/experiment分区 | Hive的“v2”不是新平台curated schema2支持声明；不自动接入Gitee/GitLab |
| Hive只读查询 | loopback Java网关18765 → FastAPI → Vue，绑定合格报告/仓库/source run，固定SELECT | 默认关闭；只查月度指标，不接受任意SQL、不评分或回写；显式启动/停止 |

入口：`scripts/provision_mysql_readonly.ps1`、`run_spark_hdfs_*.ps1`、`run_hive_warehouse.ps1`、`start_hive_query.ps1`、`stop_hive_query.ps1`。具体前置与操作在[大数据模块](../src/project_health/bigdata/README.md)、[API说明](../src/project_health/api/README.md)、[Spark证据](experiments/spark_hdfs_validation.md)、[Hive证据](experiments/hive_validation.md)。

保护既有named volumes和Hive独立.env；不要使用`down -v`、prune、删卷或格式化作为恢复办法。MySQL权限隔离不等于进程秘密隔离，API child不能继承writer/root或再从共享.env载入它们。

## 11. 实验、标注与论文支撑

固定实验设计是5个Python生态仓库×2024/2025两年×12月，共120个repository-month；与本地全部230条运行月度记录不是同一统计集合。2025有60个参考样本的标注流程，2024没有人工参考，不能迁移2025标签来计算2024准确率。

已有年度实验、跨年描述比较、标注评价和材料导出/审计入口；结果保留`provisional: true`。原始标注、争议复核、缺标和unknown分别保留，AI辅助内容不冒充独立人工金标准。本交接没有重新核算模型优劣或采信旧中间报告的数值。

`platform_validation_cli`检查显式研究清单、仓库分组及时间隔离、历史模型参数/组件与参考输入，报告聚合评价和不足；v1与v2不能混在同一研究清单，同一稳定仓库/月的重复选择会拒绝。只有draft/insufficient，decision=not_assessed、calibration_status=unvalidated。真实最低样本/分层/参考质量/接受条件未冻结；聚类bootstrap未实现时不确定性明确unavailable，不能称研究验证通过。

导航：[实验指南](experiments/README.md)、[数据字典](experiments/data_dictionary.md)、[人工标注说明](../data/annotations/README.md)、[平台验证协议](platform_validation_protocol.md)、[论文支撑资料](thesis/README.md)。实际数据/参考版本和报告provenance优先于旧文字。用户未要求时不编辑论文正文或学校文件。

## 12. 当前验证与交付包

### 12.1 本轮自动验证

| 范围 | 实际结果/来源 |
| --- | --- |
| 当前完整入口 | clean c426992：1107 passed/5 skipped，前端217，全部阶段exit0；`build/acceptance/local-validation-rounds-20261015-01a129b9-01/validation.json` |
| 扩展归档修复 | 112项通过，新增混合v1/v2/扩展字节往返、版本与坏内容提前拒绝；`archive-compat01` |
| v1/v2受保护读取与投影 | 77项Python通过；会话/Host/Origin/匿名拒绝、重复键/错身份/跨实例及CSV/HTML；`extensions-identity/round4` |
| 真实CLI归档往返 | 10条命令退出符合预期；6run/28文件、格式2/30027B，恢复逐文件SHA相同，已有归档重存被拒绝且未变；`cli-regression01` |
| 5项skip原因 | Windows文件/目录符号链接不可创建；`skip-review01/pytest.log`已保留原始理由，未更改ACL |

后三项证据均在 `build/acceptance/rounds-20261015-01a129b9/`。完整入口刻意只保存安全计数/命令/退出等摘要，不保存子进程原始stdout；需要定位失败时用新独立定向目录保留原日志。

### 12.2 包的选择与身份

| 版本/用途 | EXE目录（仓库相对路径） | 产品源码 | 状态 |
| --- | --- | --- | --- |
| 0.3.0增强首轮 | `dist/windows-enhancement-20261008-01a118ea-02` | `4241af9` | 历史离线验收通过，旧包保留 |
| 0.4.0 Gitee | `dist/windows-gitee-20261011-01a129b9-02` | `1c60525` | 自动/合成/浏览器/原生已记录，真实联网待验收 |
| 0.5.0 GitLab | `dist/windows-gitlab-20261011-01a129b9-01` | `d2396f3` | 同上，自建版本兼容仍需真实样本 |
| 0.6.0第1轮 | `dist/windows-round1-20261012-01a129b9-03` | `d87e624` | 最近完整离线分层交付 |
| 0.7.0第2轮 | `dist/windows-round2-20261012-01a129b9-01` | `fecc719` | 已有比较/导出/A-B证据，原生补验收和结论同步见第14节 |
| 0.8.0 R3 A候选 | `dist/windows-round3a-20261015-01a129b9-01` | `c426992` | 已构建、身份核对；新包原生待验收 |
| 0.8.0 R3 C候选 | `dist/windows-round3c-20261015-01a129b9-01` | `c426992` | 同上；真实ZIP窗口与恢复待验收 |
| 0.8.0 R4候选 | `dist/windows-round4-20261015-01a129b9-01` | `c426992` | 同上；事实/扩展新包原生待验收 |

每个目录内程序名为`ProjectHealthStudio.exe`，sidecar精确名为`ProjectHealthStudio.build-info.json`。本次重新核对0.3–0.7实际EXE哈希/Windows资源与sidecar一致；0.8三个包也已实际核对，均dirty=false、资源版本0.8.0。

| 0.8候选 | build ID | EXE SHA-256 |
| --- | --- | --- |
| R3 A | `plan61-20261015T001716Z-59800675` | `fc75d6b5c327c0c2fe2e525bb2e27aff00bf54e9fdf7c61df319af9199834dd7` |
| R3 C | `plan61-20261015T001818Z-738bcacc` | `9e07e7bb5b7b338aaf96457561d816fa86f8a0399da65f06d85f29a7d6611a88` |
| R4 | `plan61-20261015T001916Z-41a78c9c` | `d540ec44e47468007cb06d1774a0775001b091f8b943f794b14f846a6d10b4a6` |

三个0.8包从同一最终clean来源独立构建，各有目录/build ID/日志；这是补做历史未完成的分组交付，不能描述成按原建议A/C即时交付顺序已经完成。构建成功和资源身份不等于原生交付通过。完整记录见本轮 `artifact-verification.json` 和 `full-project-legacy-packages.json`。

## 13. 复验、构建与提交规则

### 13.1 当前推荐复验入口

```powershell
Set-Location 'D:\作业\毕设\项目'
.\scripts\verify_local.ps1
```

不传参数时脚本自动生成唯一证据目录。可用`-EvidenceName handoff-recheck-20261015-01`指定新名字；只接受ASCII字母/数字/点/下划线/连字符，已有目录拒绝复用。脚本使用空cwd、显式pytest.ini/PYTHONPATH、短临时根、UTF-8、files后端，隔离真实凭据/dotenv/npm配置；不安装依赖、不启动可选服务或真实采集。首次非零即停，不能把未执行阶段算通过。

前端测试使用package.json显式列表，新增文件必须纳入实际入口。原生验收使用同源新包，实际检查截图/对话框/保存与失败保留；HTTP200、DOM文字或构建成功不能代替视觉证据。旧的.pytest_cache及默认pytest临时路径有过ACL/长路径问题，不改ACL，优先复用隔离脚本。

### 13.2 正式构建

先完成相关验证和限定提交，协调所有写入者冻结产品源码，要求实际clean HEAD。以下目录名仅为新目录示例，执行前须确认未使用：

```powershell
.\scripts\build_desktop.ps1 `
  -OutputDirectory dist/windows-next-review-01 `
  -WorkDirectory build/pyinstaller-next-review-01
```

输出必须是dist/build的新直接子目录。脚本隔离VITE与PyInstaller缓存、记录源码/版本/build ID/哈希/退出和警告，前端写本次work。不要覆盖旧包、跳过clean预检、直接重复使用默认旧目录，或以构建前后相同推定中间没人改代码。

### 13.3 工作约定

先读[AGENTS.md](../AGENTS.md)、根 `task_plan.md / progress.md / findings.md`与实时Git/并行责任。用户已授权子代理Luna/max；共享App/API/版本/根记录由主代理协调，worker不回滚他人或自行提交。

按独立功能限定`git add -- <文件>`、检查暂存清单和`git diff --check`后独立提交；不使用广泛add、不reset/clean/未经要求stash、不amend历史。Git忽略的数据/包/证据不会随clone提供，交付前另核对本地资产清单；不能把“Git干净”当作数据已备份。

## 14. 当前现场、已知问题与未完成项

### 14.1 本次交接时的验收现场

用户转为要求完整交接后停止增加验收场景。三个子代理在本次现场核对时均为pending_init，主代理已中断其待初始化回合，避免交接后继续开实例；没有把未回传的结果当作完成。

**2026-10-15 15:08（北京时间）的宿主只读快照确认：19295、19296、19297无监听，按本轮验收路径匹配的进程为空。** 证据`full-project-runtime-snapshot.json`。这说明本轮所查资源当时无活性，不证明旧进程自然退出0，也不代表全机没有其他用户实例。不能据历史PID操作。

- R2：旧0.7包A/B同身份的别名/备注编辑、纯文本、各自重开已补证据，四次业务进程持有句柄实际退出0；离线比较HTML原生Edge读取因Sky工具挂起，未补齐宽窄/键盘图。其tracker仅找到launch记录、没有最终observation，退出码仍unknown；当前无该profile进程不能回填0。A/C/R4新EXE尚未开始原生验收。
- R3 A：冻结60c5真实UI→合成客户端→真实完整pipeline已走通fresh、reuse、部分/不可用回退、取消重试；主harness最后因操作loading禁用控件exit1，独立合法迟到响应视图切换tail exit0，不能改写整体退出。旧服务实际exit1保留。`round-c426`目前只有源归档、logs为空，不能称最终c426实际UI已跑；后续从此补验收。
- R4：`execution-06-20261015/logs/browser-acceptance.json`实存`completed=true`、**134项断言均true**、10张图/7份下载、页面异常0；两个预期缺扩展404的console记录保留。包含合法v1扩展、v2三类0/null/缺扩展、切换、1800ms真实响应延迟丢弃、逐月TR焦点、CSV和file离线HTML宽1440/窄390。主代理已复看v1窄屏及离线HTML宽窄三图；尚未补全部事实卡/可见焦点环的视觉复核与独立验收记录，也缺可核对的浏览器/服务最终退出码，不称整层交付通过。早期旧dist/QA失败全部保留。
- 主代理当前未提交改动仅为本次文档更新；产品源码不再更改，未标记四轮目标完成。已有最新进度交接为[10月15日续接记录](plans/development_progress_handoff_2026-10-15.md)。

### 14.2 接手优先级

| 优先级 | 任务 | 结束条件 |
| --- | --- | --- |
| P0 | 复用交接基线，接手后若再运行则新建保护/现场快照 | 本次1274项after及端口核对已完成；不覆盖旧证据，后续仅处理本轮所属实例，无句柄写unknown，不强停用户实例 |
| P1 | R2剩余原生证据及历史文档同步 | 既有截图/文件/新A-B重开可复用；Sky限制和旧unknown保留，不重复已足部分 |
| P1 | R3 A最终源浏览器及新包离线用户动作 | frozen源/正确dist、默认/显式复用、取消/重试/迟到、宽窄及来源；真实联网仍pending |
| P1 | R3 C新包原生备份恢复 | 系统ZIP保存/选择、取消/失败保留、空目标恢复哈希/身份/解释/CSV-HTML、冲突/变更/部分状态 |
| P1 | R4事实/扩展浏览器与新包原生 | 正确源/dist、宽窄/键盘/证据跳转、v1/v2/0-null/切换/导出一致与离线重开 |
| P1 | 四轮正式收口 | 各组验收/交接、37项状态、根记录、保护与资源释放一致，独立限定提交 |
| P2条件 | 六类真实联网 | Gitee公开/私有、GitLab官方公开/私有、自建公开/私有；逐类明确样本/权限/实例/窗口与预算 |
| P2条件 | 平台研究/校准与首响 | 冻结参考/分割/接受条件、获准真实数据；首响额外评论有单独授权，不造标签/新分数 |
| P2条件 | CI托管 | 当前Git无remote，不假定GitHub；未授权不push/发布或创建外部写入 |
| 后续 | Gitee/GitLab窗口过滤/翻页早停 | 当前只勘察，未实现/未声称请求下降；需查证平台排序/时间语义及真实计数对照 |

性能证据保留1000项页面就绪p50约12.36秒、四仓比较约3.77秒等真实局限；loading截图不是稳定布局通过，未清OS缓存不称磁盘冷读。见[性能验收](experiments/development_round3_performance_acceptance_2026-10-12.md)，无新证据不重复宣称改善。

R4当前source-v1夹具只有Jan/Feb两个月，可证明扩展读取/投影和窗口不足提示，不能证明完整三月source-v1趋势规则已打通。后续补三月管线用例时创建新夹具，不给历史缺行补0。

### 14.3 常见定位顺序

| 现象 | 先核对 |
| --- | --- |
| 打开没有数据 | 是否用了错误workspace；源码cwd、EXE显式根、最近偏好、旧快捷方式各不相同 |
| 版本/界面像旧版 | 实际EXE及sidecar、build ID、frontend-dist哈希；源码新不等于root dist已更新 |
| 新平台列表/明细401/403/空 | 是否使用应用control模式、有效会话/Host/Origin、files后端；不要开放匿名入口 |
| 导入/恢复拒绝 | 精确schema/身份/run/目录、已知扩展字段、文件大小/哈希/链接、预览后源变化、目标冲突/任务门禁 |
| 大量pytest setup错误 | 是否从真实cwd启动、临时路径过长/ACL受限；改用隔离入口新短目录，不删用例或改ACL |
| 原生截图白色或读取工具挂起 | 分开核对真实窗口、工具返回、截图与进程；不能只凭白图判定程序白屏，也不能凭DOM判定视觉通过 |
| CLI源码正常但EXE旧 | 是否确实从同源clean新目录构建、资源版本和哈希一致；旧包不会自动更新 |

## 15. 交接入口和可复制启动说明

优先阅读顺序：本文 → [AGENTS](../AGENTS.md) → [开发手册](DEVELOPMENT.md) → [当前37项状态](plans/development_execution_status_2026-10-12.md) → [本轮续接证据](plans/development_progress_handoff_2026-10-15.md) → 对应模块契约/验收。完整导航在[docs索引](README.md)，计划文字中的“均待实施”可能是编制时状态，不能覆盖当前事实。

```text
请接手 D:\作业\毕设\项目 的完整软件项目。
先读 docs/PROJECT_HANDOFF_2026-10-15.md、AGENTS.md 和根三份管理记录，
实时核对Git根/master/HEAD/工作树/暂存区、并行责任及本轮服务/端口。
产品冻结为 c426992 / 0.8.0候选，当前文档HEAD可能更晚；
1107/5skip、前端217及三个新包是已完成的自动/构建证据，
不能当作R3 A/C/R4原生或真实联网通过。旧成果7仓库/15运行/230月保留。
先按本文P0/P1补离线验收/保护/收尾，复用真实已有证据，不重复开发。
子代理已获准gpt-6-luna/max，按明确非重叠文件职责分工；共享契约/文档/提交由主代理负责。
保留.env、真实配置/data/标注/历史结果、旧包及所有失败轮次；
不reset/clean/擅自stash，不广泛暂存，不覆盖旧run或模型。
真实联网、私有权限、自建实例、评论首响、研究参考、CI/发布继续按条件待验收；
未获明确范围不执行这些外部操作。每项实际验证后按白名单独立提交，
最终分别报告实现、自动、浏览器、原生、联网/研究状态及实际限制。
```
