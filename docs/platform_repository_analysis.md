# Gitee / GitLab 仓库分析使用与数据契约

本功能按 [Gitee 71–75](plans/gitee_repository_analysis_plan_2026-10-11.md) 与 [GitLab 76–80](plans/gitlab_repository_analysis_plan_2026-10-11.md) 实施。现有 GitHub v1 成果继续使用原目录、指标和模型；新平台使用统一 v2 身份。两模型是迁移应用，尚未针对本平台校准。65–69、模型重训及跨平台同屏比较不在本轮范围内。

2026-10-17最新源码已显式区分新v2提交时间/旧作者优先口径，并限制混口径比较导出；四获准公开仓库20资源本次窗口完整，整体应用仍因身份质量partial_failure。原自动回归1187/5环境skip、frontend235；后续视觉/浏览器/原生相应范围已执行，新EXE为dist/windows-timebasis-ui-20261017-r2。当前来源/覆盖三P2未修。本轮软件真实联网验证结论仅限已测四公开仓库，私有／自建等场景明确为**未具备条件，未验证**，不是必须补采的本轮阻塞。见[当前范围与问题](experiments/public_scope_remaining_issues_2026-10-17.md)及[实际界面验收](experiments/commit_time_window_ui_native_acceptance_2026-10-17.md)。

2026-10-11已完成自动、合成、浏览器及原生验收：独立Gitee0.4.0/GitLab0.5.0包均从clean提交构建，保存、取消、占用失败保留和无PAT离线重开通过。实际证据和包身份见[Gitee验收](experiments/gitee_repository_analysis_acceptance_2026-10-11.md)、[GitLab验收](experiments/gitlab_repository_analysis_acceptance_2026-10-11.md)；后续获准真实样本分别按[Gitee交接](plans/gitee_repository_analysis_handoff_2026-10-11.md)、[GitLab交接](plans/gitlab_repository_analysis_handoff_2026-10-11.md)补做联网验收。

## 在界面中新建分析

1. 打开“新增分析”，选择 Gitee 或 GitLab、相应实例及 UTC 日期窗口。Gitee 使用 `owner/repo`；GitLab 可使用 `group/subgroup/project`。也可填该实例上的 HTTPS 仓库 URL。
2. 自建 GitLab 先登记实例名称、ID 与 HTTPS 基址。非默认端口、部署前缀受支持，例如 `https://git.example:8443/gitlab`；仓库 URL 必须处于该基址之下。账号信息、查询参数、片段、编码斜杠及歧义路径被拒绝。
3. 在当前会话设置所选实例的 PAT，核对“就绪”后预检并创建任务。PAT 只存于服务会话内存，关闭程序后清除；浏览器、任务文件、导出和实例配置不保存 PAT。
4. 在任务列表查看串行采集及处理结果。取消在安全边界生效；失败或部分失败可创建新重试任务，原任务保留。重试绑定原平台、实例 ID 和规范 URL。
5. 在资料库按平台、实例和仓库身份选择成果。查看来源覆盖、13 项月指标、两模型及评分解释，再导出 CSV 或离线 HTML。已保存或导入的成果不需要在线 PAT。

Gitee 固定为 `https://gitee.com`；GitLab.com 默认 ID 为 `gitlab-com`。自建 ID 使用小写字母开头、字母数字和连字符，最长64字符。排队或运行任务依赖某实例时，该实例只能改名称，不能改地址或删除。地址变更会清除该实例原会话凭据，并使原任务的重试失效。

可用环境变量为 `GITHUB_TOKEN`、`GITEE_TOKEN`、`GITLAB_TOKEN`，或自建 `GITLAB_TOKEN_<实例ID大写并将连字符换为下划线>`。环境 PAT 的初始 URL 绑定是非秘密配置，随实例配置保存；改址、重启、删除重建都不会自动把旧环境 PAT 转发到新地址。改址后可显式为新地址设置会话 PAT，或使用新的实例 ID 和相应环境变量。内置实例地址不能编辑。

## CLI 与批次

从所选数据工作区运行，保持 `PYTHONPATH` 指向软件仓库的 `src`。`--dry-run` 不联网、不写成果，也不要求 PAT；`--enqueue` 只保存任务，`jobs run-next` 才执行。

```powershell
python -m project_health analyze --platform gitee --repo acme/demo --since 2025-01-01 --until 2025-01-31 --dry-run --json
python -m project_health analyze --platform gitlab --instance-id my-lab --repo group/sub/demo --since 2025-01-01 --until 2025-01-31 --enqueue --json
python -m project_health jobs run-next --json
python -m project_health retry <job-id> --json
python -m project_health analyze --batch-id <local-batch-id> --json
python -m project_health batch --config batch-v2.json --dry-run --json
```

v2 批次配置必须包含以下全部字段，不接受 token 或其他字段；实例须已在当前工作区登记，URL 必须与登记值一致。一批最多50个仓库，同一资源的 `max_pages` 为累计上限，Gitee 多状态请求共享额度。页数截断产出不完整来源及部分失败状态。

Gitee Issue 的服务器下一页链接可能带内部排序值 `sort=created_at`，同一API却拒绝该值（HTTP400）。采集器在同源/API前缀验证后，仅对此资源的该确切值使用合法拼写 `created`；保留状态、页码、其他参数和凭据绑定。其他平台、资源或排序值不作改写，不通过跳过失败页或放宽页限制造完整状态。

```json
{
  "schema_version": 2,
  "platform": "gitlab",
  "instance_id": "gitlab-com",
  "instance_url": "https://gitlab.com",
  "repositories": ["group/sub/demo"],
  "since": "2025-01-01",
  "until": "2025-01-31",
  "per_page": 100,
  "max_pages": 100
}
```

旧 `schema_version:1` GitHub 批次配置保持兼容，不可夹入新平台字段。新平台本地 batch 可使用现有 `--batch-id` 只重做标准化与计算；这不联网。

## 身份、存储与受保护读取

`repository_identity` 精确包含六个字符串字段：`platform`、`instance_url`、`remote_id`、`path`、`visibility`、`repository_id`。URL 规范化 HTTPS host、默认443端口与末尾斜杠，保留部署前缀；remote_id 为规范十进制。完整 SHA256 计算式为 `platform + "\n" + instance_url + "\n" + remote_id`；repository_id 为 `platform + "-" + sha256`。同实例远端 ID 不随路径改名变化，不同平台和实例始终隔离。

新平台 raw/processed/curated 目录为 `<repository_id>/<run_id>/`。curated 四类文件仍为 `summary.json`、`metrics.jsonl`、`health.json`、`health-calibrated.json`；summary 与 health 携带统一身份，metrics 每行携带 repository_id。health.source 与 summary.source 一致，历史解释使用文件内嵌模型参数。

| 读取用途 | 路由 |
| --- | --- |
| 平台、实例与凭据就绪状态 | `GET /api/v1/control/platforms` |
| 会话 PAT 设置/清除 | `PUT /api/v1/control/credentials` |
| 自建实例保存/删除 | `PUT / DELETE /api/v1/control/instances/{instance_id}` |
| 成果列表（含旧 GitHub 与新平台） | `GET /api/v1/control/runs` |
| 新平台详情 | `GET /api/v1/control/repositories/{repository_id}/runs/{run_id}/{kind}` |

kind 固定为 summary、metrics、coverage、health、health-explanation；月筛选使用 start_period/end_period，模型使用 baseline-v1 或 calibrated-v1。这些 control 路由统一验证会话及 Host/Origin。旧匿名列表和 `owner/repo` 详情入口排除全部新平台成果，即使仓库为公开，也不从旧入口读取。

导入仍只接收四类成果，逐文件验证版本、身份、目录、字段白名单、窗口、source 和两模型。来源中的同名同 run_id 项按 repository_id 隔离；不同身份或版本混入同一运行会拒绝整个预览批次。导入不自动登记实例，不设置凭据，不联网。

## 指标、缺失与评分

13 项指标、UTC 半开窗口和两模型公式保持。**新Gitee/GitLab v2采集按提交者提交时间计算Commit**，仅使用GitLab `committed_date` / Gitee `commit.committer.date`，缺失时标不完整，不回退作者日期。旧v1、旧v2缺省成果仍是“作者时间优先，缺失回退提交时间”，不改原文件/分数，也不把旧“9月提交数”重命名成新口径。Gitee Issue号可为字符串，closed/rejected完成时间取finished_at；GitLab MR用原生merged_at/closed_at，仅merged状态缺closed_at时回退merged_at。未来Release不计入已发布活动。Contributor是全历史快照，不能拼成历史平台账号或月活人数。

新raw/processed及summary/health的source显式标记`commit_time_basis: "committed_at"`，并与`source.resources.commits.collection.time_field`平台原生字段强一致。旧成果缺省不补标记；未知/矛盾标记拒绝。新source标记须有仓库平台身份校验，不能仅凭字段名猜平台；旧严格应用会拒绝该新增字段，应使用更新后的程序读取，不会悄悄按旧口径比较。新旧口径的直接比较、批次排名/差值和冻结比较导出受限，工作台与CSV/HTML标明口径；相同月份名称不代表口径相同。

新版本地启动器还要求构建HTML包含能力标记`project-health-commit-time-basis=1`，防止新版后端加载陈旧前端而漏掉标签/比较门禁；它不是该运行的数据口径。缺失、未知、重复或仅在注释中的标记会在启动运行时前拒绝，不修改旧构建。可以在软件仓库根执行`npm --prefix frontend run build -- --outDir ../build/frontend-current`生成独立新目录，再用`python -m project_health app --frontend-dist ./build/frontend-current`启动；建议每轮更换构建目录。`--frontend-dist`只选前端资源，数据/凭据根仍是当前工作区，不自动迁移旧成果。旧EXE不会因此被改写或升级。

新采集Commit使用服务端since/until，GitLab Issue/MR使用created_after/created_before；UTC窗口末端仍由本地半开过滤剔除。Gitee Issue的since仅为更新时间下限，不改变created_at统计语义；Issue/PR显式创建时间降序并在严格早于窗口起点时停止，等于起点会继续。遇缺时间/乱序、跳页、换资源端点或页限未完备，明确incomplete，不补0。窗口分页只使用下一页页码，始终保留原窗口、分支、状态等查询参数，不能让服务器Link悄悄缩小范围。每资源20页等用户预算不变；真实窗口本身超过预算时仍需单独处理。

GitLab 原生 Release 和 contributor 响应可以没有 `id`。采集优先使用准确 ID；无 ID 时，Release 用 `tag_name`，contributor 用规范化的 name/email 组合进行快照分页去重。GitLab分页快照缺少可用键仍标记不完整；快照去重键不用于月活身份归因。字段依据为 [GitLab Releases API](https://docs.gitlab.com/api/releases/#list-releases) 与 [Repository contributors API](https://docs.gitlab.com/api/repositories/#get-contributor-list)。

Gitee的contributors接口返回单次原生快照数组，不按`page/per_page`分页；数组超过每页条数也不会重复请求。若服务器却宣告next页或总数矛盾，仍明确判不完整。Gitee无账号ID时用name/email作本次快照去重；连姓名、邮箱、login都缺失的原生行独立保留，在标准化JSONL中仅用`snapshot-row:<行号>`作局部记录键，不伪造账号或丢掉合法贡献数字。数字账号ID的整数/字符串/前导零别名统一规范后去重，原始记录不改写。

贡献者身份质量沿用严格的`source.resources.contributors.actor_identity.status/reason`：空快照或全稳定账号为`complete`；混合为`incomplete / snapshot_stable_actor_id_missing`；全无稳定账号为`unavailable / snapshot_stable_actor_id_unavailable`。这不等于采集/处理不完整：有效快照的`snapshot.contributor_count`是条目数量，`contribution_total`是原生贡献总和，仍可用，但不能当作历史月活人数。事件缺账号时只使依赖身份的月活/协作不可用，不删除合法Commit、Issue、PR或Release计数及可计算的activity组件。旧v1、旧成果和旧分数不变；新的Gitee快照策略使用独立资源指纹，旧分页证明不自动复用。

| 情况 | 月指标与评分语义 |
| --- | --- |
| 请求窗口完整且资源确实为空 | 计数0，无时长样本的中位数null；v2 明确输出请求覆盖月份 |
| 资源关闭、不可用、请求失败、分页截断、非法必需时间/ID | 受影响指标null，source/coverage 保留原因；部分记录不作为正式计数 |
| 合法窗口过滤或可安全去重 | 保留过滤/重复证据，不把完整资源误判不完整 |
| 无法可靠确认活动账号身份 | active_contributor_count 为null，协作组件排除 |
| 活动组件缺任一必需输入 | 整个活动组件为null |
| 部分组件可用 | 总分按原权重对可用组件重新归一化，解释列出有效权重及贡献 |
| 没有可用组件、没有成果行 | 不给假分，不把缺行补成0 |

仅覆盖部分自然月的日期窗口由 coverage 单独说明，不能把“完整采集请求窗口”解释为覆盖整个月。保存已有成果不因当前 PAT 或模型配置变化而改写。

## 导出与后端限制

旧 GitHub CSV v1 列顺序保持；新平台 CSV export_schema_version/schema_version 均为2，增加 platform、instance_url、remote_id、repository_path、visibility、repository_id、source_evidence_json；后续为运行、生成时间、选中窗口、13指标、覆盖/原因/资源证据和两模型解释。null 导出为空字段，0保持0，JSON证据列保留结构。HTML 包含完整身份、窗口、资源完成情况、缺失原因和“迁移应用，尚未针对本平台校准”，可离线打开、打印；不包含 PAT/会话值。桌面保存复用原生对话框和原子替换桥接，取消或写入失败不冒充成功。

当前新平台只支持 Python 计算与 files 读取。MySQL 新平台预检/详情明确提示不支持，列表保留旧成果并显示限制；MySQL import/save 不接受 v2。Spark/Hive 的既有 v1 路线不承诺新平台 v2 支持，不启动数据库、集群或模型重训来绕过限制。合成测试不证明真实联网通过。本轮真实联网验证结论限于四个已测公开仓库；私有／自建等场景未具备条件，未验证。2026-10-16[首轮部分采集记录](experiments/public_repository_online_acceptance_2026-10-16.md)保留历史，10月17日新窗口续验已完成四仓20资源采集，身份质量限制和三项来源/覆盖P2仍保留，不能外推其他仓库/实例/版本或模型有效性。
