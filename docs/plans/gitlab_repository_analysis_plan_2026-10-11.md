# GitLab 仓库分析接入计划书（计划 76–80）

编制日期：2026-10-11。编制时状态：**计划书已完成，功能待实施**。以下保留原计划范围与要求；编制计划本身不代表实例配置、采集、开发或验收完成。

执行状态（2026-10-11）：76–80功能、自动回归、合成完整管线、浏览器及独立0.5.0 EXE原生验收已完成；官方公开/私有、自建公开/私有或internal四类真实联网及服务器版本兼容性待验收。实际证据见[GitLab验收](../experiments/gitlab_repository_analysis_acceptance_2026-10-11.md)，接续见[GitLab交接](gitlab_repository_analysis_handoff_2026-10-11.md)。计划71公共基础已具备，不重复实现。

## 1. 目标、基线与依赖

在现有分析工作台增加 GitLab.com 及用户登记的自建 GitLab，支持公开、internal 和用户已授权的私有项目。复用采集、标准化、13 项月度指标、健康度、评分解释、成果资料库和 CSV / HTML 导出，并继续保留 GitHub、Gitee 的既有行为。

编制时基线为 `D:\作业\毕设\项目`，`master / 4f4cd7722e05593e72051994d9e72b35810be36b`，工作树干净，版本 0.3.0。此前计划 62–64 / 70 已交付，65–69 待实施。GitLab 实施前先读取[Gitee 计划 71–75](gitee_repository_analysis_plan_2026-10-11.md)和其实施后的交接，确认计划 71 的实际公共身份、schema v2、实例、凭据与受保护读取契约已经具备；不要根据本文件重复造另一套公共基础。本文中的基线是编制时事实，实施以当时 HEAD 和 Gitee 交接为准。

已确认范围：

- 使用 REST API v4，同时支持 GitLab.com 和 HTTPS 自建实例，包括自定义端口与部署路径前缀。
- 使用普通项目 API 的 commits、issues、merge requests、contributors 和 releases；不依赖 Premium / Ultimate 特性，不增加 CI、审批、评论和社区指标。
- 各平台先独立分析；本轮不做同屏跨平台比较、模型重训或平台专项校准。
- 能计算的结果先展示，缺失/不可用说明原因；不能把未知身份、关闭功能或不完整资源计为零。

## 2. 实施顺序、责任边界与提交

| 计划 | 范围与主要职责 | 依赖 | 完成门槛 | 独立提交建议 |
| --- | --- | --- | --- | --- |
| 76 | 官方/自建实例登记、URL 规则、Token 作用域、TLS 与任务配置门禁 | Gitee 计划 71 实际契约 | 多实例隔离、禁止隐式注册与跨实例凭据转发、配置变更门禁通过 | `feat(gitlab): add instance configuration and scoped credentials` |
| 77 | GitLab REST v4 采集器、子组路径、分页、版本/功能与来源证据 | 76 | 官方及自建夹具资源完整性、分页与错误边界通过 | `feat(gitlab): collect project resources with provenance` |
| 78 | GitLab 标准化、作者身份处理、13 指标、两模型与解释 | 77、共享 v2 管线 | MR 时间、作者日期、未知贡献者和部分评分的手算验证通过 | `feat(gitlab): normalize events and calculate available health components` |
| 79 | 实例选择、MR 文案、成果资料库、导入、CSV / HTML、原生保存 | 76、78 | 同名多实例不串数据；离线及旧平台行为兼容 | `feat(ui): support GitLab instances and analysis results` |
| 80 | 回归、四类条件联网、浏览器/新 EXE、兼容矩阵与交接 | 76–79 | 各层证据独立；环境未具备项目明确待验收 | 修复按问题独立提交；最终 `docs(gitlab): record acceptance and compatibility` |

主代理负责共享契约、公共 API / 导出、根目录三份记录与集成；采集、标准化及前端若有实际并行价值再分配不重叠职责。实施可沿用项目已确认的 `gpt-6-luna / max` 子代理配置，不重复询问；规划阶段由主代理完成。各功能带相关测试与说明独立提交，不回滚或收走其他会话的修改。

沿用 `src/project_health/ingestion/`、`processing/`、`analytics/`、`application/`、`api/`、`frontend/` 和现有保存桥接。接手先核对实际模块与测试入口；不新建重复的任务/评分框架，不要求数据库、Docker 或集群作为本地分析前提。

## 3. 计划 76：实例、配置与凭据

### 3.1 实例注册

内置 `gitlab-com`，基址 `https://gitlab.com`。自建实例由用户在受保护的本地设置入口登记，提供稳定实例 ID、显示名和 HTTPS 基址。配置位于当前工作区的受控非秘密配置中，位置由服务端决定，不接受请求给出的文件路径；采用现有配置保存约定并记录实际配置文件位置。

实例 URL 使用计划 71 的同一规范化规则，保留自定义端口、部署前缀及其大小写。实例 ID 使用固定的无歧义规范，例如小写字母开头、后续仅小写字母/数字/连字符；不能允许不同 ID 在环境变量派生时发生碰撞。拒绝 URL 中的账号/密码、查询参数、片段、编码歧义及路径穿越，不从仓库输入、导入成果或分页响应自动注册实例。

用户明确登记的内网 HTTPS 实例可以访问；所有请求只发往选中实例和其 API 前缀。默认启用证书及主机名校验，使用受信任证书/系统信任约定；证书异常明确反馈，不提供自动关闭 TLS 校验的回退。

### 3.2 Token 与任务绑定

GitLab.com 使用 `GITLAB_TOKEN`；自建实例使用从规范实例 ID 唯一派生的 `GITLAB_TOKEN_<INSTANCE_ID>`，或用户在当前本地会话输入的 PAT。派生规则固定为大写并将连字符替换为下划线，注册时校验唯一性；例如 `school-lab` 对应 `GITLAB_TOKEN_SCHOOL_LAB`。Token 绑定规范实例 URL，不能只按仓库名称或显示标签选择。

优先采用足够完成读取的 `read_api` 权限，通过 `PRIVATE-TOKEN` 请求头发送；不自动扩大 Token 权限，不记录或导出秘密。新输入的 Token 默认只存当前会话；持久化实例配置、任务、前端 localStorage、URL 和诊断只保留非秘密信息及就绪状态。存量成果读取不需要在线 Token。

有 queued / running 任务时，禁止改写或删除其依赖的实例地址；新增其他实例可以按现有设置门禁处理。重试必须检查原实例 ID 和规范 URL，实例已移除或地址变更时给出明确错误，不自动落到 GitLab.com，也不把原凭据发送到新的地址。

导入成果中的实例 URL 仅作为来源展示。未登记该实例也可离线查看合法成果；不能因导入而创建配置、验证网络或发送 Token。所有新平台列表和详情继续使用计划 71 的本地会话、Host / Origin 与受保护路由，公开项目也不开放到旧匿名读入口。

## 4. 计划 77：GitLab REST v4 采集

### 4.1 项目定位

允许选中实例内的 HTTPS 项目 URL，或 `group/subgroup/project` 路径。支持多层 namespace，不能沿用 GitHub 恰好两段的校验。URL 必须匹配规范实例地址及部署前缀；拒绝用户信息、查询参数、片段和 `/-/issues` 等项目子页面，不将其他实例 URL 自动解释成当前实例路径。

对 namespace / 项目名构成的完整 path 按官方项目定位规则编码，先查询项目详情得到稳定远端 project ID，后续资源优先使用该 ID。记录当前路径、可见性、默认分支与功能状态；移动 namespace 或改名仅更新展示路径，身份不变。

### 4.2 资源口径与分页

| 资源 | 读取约定 | 关键限制 |
| --- | --- | --- |
| project | 详情及稳定 ID、path、visibility、默认分支与功能配置 | 不能访问项目则不生成健康度 |
| commits | 默认分支的项目提交 | authored / committed 时间差异见计划 78 |
| issues | 项目级普通 Issue，显式所有状态及适用的全部 scope | 不默认只取 open，不把其他 work item 混作普通 Issue |
| merge requests | 项目级 MR，显式 `state=all`、`scope=all` | 不依赖与当前用户有关的默认 scope |
| contributors | repository contributors 快照 | 不当作窗口内活动人数或月度提交数 |
| releases | 正式 release 对象 | tags 不是 releases；未来发布见计划 78 |

按官方分页响应的 Link / 下一页信息读取，处理最后一页、空页、重复页和缺少总数头；没有总数不等于已经读完。请求下一页前验证 scheme、主机、端口、部署前缀及 API 路径，防止跨实例链接和重定向携带 Token。任务取消与限流/网络重试沿用有上限的现有策略。

资源明确关闭或当前版本不提供时标记 unavailable；权限/网络失败、截断或页数上限标记 incomplete，不能用部分结果作为完整统计。仓库不可访问、默认分支与空仓库等情况分别反馈，不以所有资源空列表掩盖错误。

来源记录 API 类型、采集时间、实际服务器版本或版本未知、已观察的功能状态、分页边界和限制。能力以当前文档、响应和测试为准；不能宣称兼容所有历史自建版本，也不为获取版本自动要求管理员权限。

## 5. 计划 78：标准化、身份、指标与评分

### 5.1 仓库及事件身份

复用计划 71 的六字段仓库身份对象与完整哈希规则：平台为 `gitlab`，实例 URL 和稳定 project ID 参与身份，path 只作当前显示。相同 path、相同 remote ID 但不同实例也必须生成不同 `repository_id`；改名和 namespace 移动不复制历史仓库。

Issue / MR 使用原生稳定 `id` 作事件身份，`iid` 只作项目内显示号，不能当跨项目全局键。标准化将 MR 映射到公共 pull requests 数据结构，界面显示 MR，跨平台说明可写 PR / MR。

### 5.2 时间与状态

- 保留 Issue 原生创建、关闭、重开与状态语义；缺失关闭时间不能用 updated 时间替代。
- MR 的合并使用真实 `merged_at`。仅当状态确认 merged、`closed_at` 缺失且 `merged_at` 有效时，才以该值作为终态关闭时间，并在映射依据中标注回退；不能从状态推造时间。
- 提交优先使用 `authored_date`，无效/缺失时回退 `committed_date`。GitLab 的提交 `created_at` 对应 committed 时间，不能默认当作者时间。
- 统一 UTC 半开窗口 `[since 当日 00:00, until 次日 00:00)`，Issue / MR 保持当前创建时间 cohort 指标口径。
- 如服务端日期过滤无法保证覆盖 authored 时间，读取默认分支历史后在本地过滤，不能按 committed / created 时间提前截断。碰到采集上限仍未确定完整时，按 incomplete 处理。
- Release 使用 `released_at` 作为发布事件时间；未来 released_at 不计作已发生发布。缺字段不靠 tag 或更新时间补造发布日期，记录资源/字段可用性。
- Contributors 记录采集时间和快照口径。官方 endpoint 的 commit count 不含 merge commits；不能拿快照 count 替代本项目月度 commit_count。

### 5.3 月度活动贡献者的身份限制

现有 `active_contributor_count` 是提交、Issue、PR / MR、Release 等事件参与者的去重集合，不能把各资源的人数相加。GitLab 提交响应中的作者名字/邮箱并不天然等于 Issue / MR 的平台账号 ID。

不按显示名匹配账号，不把“邮箱身份”与“账号身份”直接合并或相加为人数，不擅自请求管理员或隐私权限来补身份。只有存在可核验映射且覆盖该指标所需参与者时才计算完整人数；不能可靠统一时，将 `active_contributor_count` 标记为 unavailable / `null`，说明身份覆盖限制，并排除依赖它的协作组件。未知不是零，其他独立可用指标仍可展示。可在 source / coverage 中提供身份覆盖诊断，不额外增加一套核心指标字段。

### 5.4 成果契约与模型

采用计划 71 的 v2 严格字段与身份核验，保持同样的 13 项核心指标和四类 curated 文件；合法旧 GitHub v1 成果、已经实现的 Gitee v2 成果继续兼容。新平台文件后端先落地，可选 MySQL / Hive / Spark 不默默接受并丢失平台信息。

完整空资源才算零；资源 unavailable / incomplete 时所有依赖它的正式指标为 `null` 并说明原因；缺月份行和无响应样本保持不同语义。原始部分记录用于诊断，不作为完整窗口计数。

保留现有两模型的公式、cap、权重和内嵌参数。活动组件必须具备全部原算法必需输入；协作组件必须具备可靠活动贡献者人数，合并率沿用原有可选规则；响应组件沿用可用时长输入规则。总分沿用可用组件的权重归一化，没有可用组件时不制造总分。

解释页用成果内嵌参数，显示排除组件、原因、有效权重和贡献值。界面和 HTML 标注 **迁移应用，尚未针对本平台校准**；既有 GitHub 标注/校准实验不算 GitLab 校准结果。

## 6. 计划 79：界面、导入与导出

- 新增分析中选择 GitLab 后，显示官方/已登记自建实例列表、实例地址、namespace 项目路径及凭据就绪提示；设置保存失败和证书失败可恢复且错误脱敏。
- 来源、批次、资料库与详情显示 GitLab、实例主机/部署前缀、当前路径和可见性。列表选择使用 `repository_id + run_id`，两个实例的同名项目不能串数据。
- GitLab 显示 MR / 合并请求，公共指标说明可用 PR / MR；来源限制、身份不明、功能关闭和部分失败需解释受影响字段，不只给一个笼统“分析失败”。
- 沿用取消请求、旧响应丢弃及工作区身份核对；快速切换平台/实例/项目后不能导出前一项目的详情。
- 已保存成果和合法导入成果支持离线浏览、评分解释和导出，不需要注册来源实例或输入 PAT；读取继续受本地会话保护。
- 新平台 CSV / HTML 携带 platform、instance、remote ID、repository ID、path、窗口、完成情况、缺失原因和模型限制，沿用计划 71/74 的版本化扩展规则；旧 GitHub 导出继续兼容。
- 原生保存、取消、原子替换失败、离线 HTML 打开与打印复用现有实现。不增加可写任意本地路径的 HTTP 接口，不为 GitLab 重新实现保存系统。

## 7. 计划 80：验证、兼容矩阵与交付

### 7.1 自动验证

至少覆盖官方实例与两个 mock 自建实例：相同 project path / remote ID、不同 instance、改名/移动、子组完整编码、自定义端口、部署路径前缀、重复/冲突实例 ID、地址变更/删除门禁、重试实例不一致、TLS 失败、恶意跨实例分页/重定向、Token 选择与脱敏、全部新平台匿名读取拒绝、离线导入不联网。

数据夹具覆盖 MR 合并与 closed_at 回退、作者/提交者日期差异和窗口边界、Issue 重开/未知关闭时间、未来 release、contributors 快照限制、邮箱与账号不能统一、无作者身份、关闭功能、资源部分失败及页数上限。使用手算样例验证组件排除、权重和解释；核对导出身份及字段。

先定向验证，再按[开发手册](../DEVELOPMENT.md)和[本地复验流程](../desktop_local_acceptance.md)完成当前全量 Python / 前端回归、生产 build、必要编译和 CLI help。验证 GitHub v1、Gitee v2 与其任务/导出/匿名访问边界没有回退；新增测试必须纳入执行入口，不引用旧测试数字作为本轮结果。

### 7.2 四类条件联网

| 验收对象 | 样本与条件 | 记录要求 |
| --- | --- | --- |
| GitLab.com 公开项目 | 可访问公开样本 | 资源分页、时间、状态和指标核对 |
| GitLab.com 私有项目 | 用户授权项目和只读 PAT | 访问、保护、真实资源可用性 |
| 自建公开项目 | 用户登记的可用 HTTPS 实例与样本 | 实际服务器版本、证书和部署方式 |
| 自建私有或 internal 项目 | 用户授权访问与实例专属 PAT | 实例隔离、权限、功能配置与缺失策略 |

默认最近一个完整自然月、每页 100 条、每资源最多 20 页。为实现 authored 口径可能读取更多历史；达到上限不能冒充末页。对实际事件做 ID / 日期 / 状态抽样及独立计算核对，不只检查 HTTP 200。

联网限于用户提供或明确允许的样本、实例和权限。没有自建实例或私有授权时继续完成自动与可做的验证，将相关联网列为待验收；mock 自建、GitLab.com 通过或单个版本通过都不能代替全部自建兼容。最终兼容矩阵写出实测版本、功能配置、公开/私有/internal 范围、限制与未测试项，私有内容脱敏。

### 7.3 浏览器与新 EXE

实际验证实例登记/选择、输入不匹配、权限与证书错误、任务取消/重试、同名项目隔离、MR 说明、身份不足与部分评分、宽窄布局和快速切换。新 EXE 验证真实界面、键盘操作、CSV / HTML 保存、取消、写入失败与旧目标保留、同配置离线重开；保存结果逐项对照同一运行 API / manifest，截图实际审阅。

目标版本 0.5.0；若 Gitee 最终版本或后续迭代已占用，按当时版本推进下一 minor，并说明变更。提交并冻结 clean 源码后复用构建脚本，在独立新输出目录构建，记录版本、源码 SHA、build ID、EXE SHA-256 和运行资源身份。GitLab 验收与发布目录同 Gitee 及旧包分开，不覆盖。

### 7.4 文档、保护与完成状态

使用新的 ignored `build/acceptance/gitlab-<实际日期>-<唯一标识>/` 作为证据目录，在 `docs/experiments/` 写验收 Markdown，另写实施交接和操作说明，更新文档索引及根目录三份记录。分别列出实现、自动、浏览器、新 EXE、四类联网和兼容范围，缺条件标待验收，不能整体宣称全部完成。

真实 `.env`、Token、实例配置、原始/聚合/标注数据、既有成果、旧包和失败轮次保持保护；核验可读范围，登记不可读部分。只操作本轮拥有的实例/进程，正常关闭并验证端口释放，记录实际退出码，不从进程消失推断成功。不启动本轮无关的数据库、Docker 或集群。计划 65–69 不因本轮接入平台自动变成完成。

## 8. 可直接交给工作会话的启动说明

```text
请在 D:\作业\毕设\项目 实施 docs/plans/gitlab_repository_analysis_plan_2026-10-11.md 的计划 76–80。
先读 AGENTS.md、根目录管理记录、Gitee 计划及其最新交接，核对 Git 根、HEAD、未提交/暂存修改、
工作树和并行任务；确认 Gitee 计划 71 的公共身份、v2、实例和受保护读取契约已落实。
本轮支持 GitLab.com 与用户登记的 HTTPS 自建实例，以及公开、internal、已授权私有项目。
复用公共任务/指标/评分/解释/导入/导出，不另造公共框架，不做同屏跨平台比较或模型调参。
按 76–80 实现实例与凭据隔离、REST v4 采集、标准化和身份缺失策略、界面、导出与分层验收。
支持多层 namespace、部署前缀和自定义端口；校验证书及分页/重定向目标，不跨实例转发 Token。
不按名字猜测贡献者账号；无法可靠统一身份时 active_contributor_count 为 null，协作组件排除。
每项独立验证、更新文档和限定文件提交；实施可沿用项目已确认的 gpt-6-luna / max 子代理，
职责不重叠，共享文件和集成由主代理负责，不覆盖他人工作、真实配置/数据或旧包。
真实联网限用户授权，官方公开/私有和自建公开/私有或 internal 四类分别记录，缺条件标待验收。
从 clean 源码构建独立新 EXE，交付自动、浏览器、原生、联网兼容矩阵及保护/资源释放证据。
```

## 9. 官方资料与复用入口

- [GitLab REST API 与分页](https://docs.gitlab.com/api/rest/)、[REST 认证](https://docs.gitlab.com/api/rest/authentication/)、[访问 Token 权限](https://docs.gitlab.com/security/tokens/access_token_scopes/)。
- [Commits API](https://docs.gitlab.com/api/commits/)、[Issues API](https://docs.gitlab.com/api/issues/)、[Merge requests API](https://docs.gitlab.com/api/merge_requests/)。
- [Repository contributors](https://docs.gitlab.com/api/repositories/#get-contributor-list)、[Releases API](https://docs.gitlab.com/api/releases/)：时间与快照口径以当前文档及实际响应核对。
- [Gitee / 公共基础计划 71–75](gitee_repository_analysis_plan_2026-10-11.md)、[上一轮交接](software_enhancement_handoff_2026-10-11.md)、[增强指南](../software_enhancements.md)。
- [开发手册](../DEVELOPMENT.md)、[系统架构](../architecture/system_overview.md)、[Windows 桌面说明](../windows_desktop.md)。
