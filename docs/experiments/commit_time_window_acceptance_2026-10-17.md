# 新 v2 提交时间口径与窗口采集验收（2026-10-17）

本文件保留前轮当时状态。用户随后明确要求开始此前暂停的视觉、浏览器与原生验收；同日已实际启动新包并检查交互、保存及重开，发现两项来源/覆盖说明P2。最新范围、结果、失败证据及限制见[视觉、浏览器与原生续验报告](commit_time_window_ui_native_acceptance_2026-10-17.md)；下文历史“未打开/暂停”不再表示当前这部分未执行。

## 结论与授权边界

最新范围更新：用户将本轮软件真实联网验证结论限定为已测四公开仓库；私有／自建等场景明确为**未具备条件，未验证**，不作为本轮必须补采的阻塞。视觉/浏览器/原生相应范围已执行完成，当前三项来源/覆盖P2见[问题复核](public_scope_remaining_issues_2026-10-17.md)。以下“未做视觉/待条件”等内容保留当轮历史，不代表当前状态。

用户批准：**新运行可以采用提交时间，但必须显式标注口径，保留旧成果，并限制混合口径比较**。本轮从 clean `8ccca05` 开始，仅更改新采集的 Gitee/GitLab v2；GitHub v1、旧 raw 的作者时间优先重放、既有成果和分数不改写。

- 截图第1项的窗口/分页及新旧口径隔离已完成源码、自动回归和四公开仓库实际采集验证；第2项快照/身份修复沿用 `3893545`，见[前轮报告](contributor_snapshot_acceptance_2026-10-17.md)。
- 四仓 **20 个资源均 collection complete、raw status success**；但四仓应用结果仍为 `partial_failure`（身份/覆盖质量），不是采集失败，也不是完整产品或模型验收通过。
- 当前源完整 Python **1187 passed / 5 环境 skip**，前端 **235 passed**；编译、CLI help、PowerShell 5.1/7 语法、生产构建、桌面静态边界均 exit 0。未打开浏览器/EXE，未做视觉、原生保存或桌面包构建。
- 保护 after 核对 **1282文件、0变化、0跳过、受保护根0增删、宿主偏好不变**；原 `frontend/dist` 的六文件同样在保护基线中，未用新构建覆盖。

源码组件：

| 提交 | 内容 |
| --- | --- |
| `327a329` | 新时间标记、严格来源、窗口分页、归一/指标/复用及后端比较门禁 |
| `5c0e42b`、`8276f1f` | 前端标签、比较/导出及四项 P1 修复；来自隔离组件 `746e305`、`82bf6ad` |
| `f6e3f85` | 陈旧前端启动拦截、独立构建参数及集成测试兼容；独立静态构建来自此 clean HEAD |

## 冻结的语义

| 输入 | Commit 时间 | 元数据/处理 |
| --- | --- | --- |
| 新 GitLab v2 | `committed_date` | raw、processed、source 显式 `commit_time_basis=committed_at` |
| 新 Gitee v2 | `commit.committer.date` | 同上；缺提交时间不回退作者时间 |
| 旧 raw/成果、GitHub v1 | 作者时间优先，缺失回退提交时间 | 旧缺省为 `authored_with_committer_fallback`，不补字段或重算旧分数 |

新 marker 必须与 `source.resources.commits.collection.time_field` 及平台身份一致；未知值、矛盾值、新原生字段缺 marker 均拒绝。解释 API 的根 marker 也需一致；coverage 按其原生字段核验。旧合法 v1 没有 source 仍可读，v2 读取失败不能当作旧口径证据。

看板与 CSV/HTML 显示口径。新—新、旧—旧仍受既有来源/组件可比性限制；新—旧整份直接比较（指标、模型、排名、差值、趋势及冻结导出）拒绝，未知/冲突也拒绝。未知时看板不展示整组指标/模型；即使只有一个成功项、其余读取失败，也不能导出未知口径成果。冻结投影保存原始来源声明，从原生字段重推口径，而非仅比较几个派生字段是否互相一致。

因此“2026年9月提交数”不能被当作不带来源语义的同一个量；本轮不做新旧数值或分数改善结论。固定 GitHub 2024/2025 研究集未修改，也未做跨平台校准。

## 窗口与分页

UTC `[2026-09-01, 2026-10-01)`，命令输入含尾日 `2026-09-30`。每页100、每资源20页，Gitee Issue/PR 多状态共享资源预算，不增加评论或其他资源。

- GitLab Commit 使用 since/until；Issue/MR 使用 created_after/created_before。
- Gitee Commit 使用 since/until；Issue 的 since 只是**更新时间下限**，不能当创建时间口径。Issue/PR 按创建时间降序检查，本地创建窗口过滤仍权威，严格早于起点才可停止；等于起点继续。
- 创建时间缺失/乱序、跳页、端点切换等不声明完整；Link 只接收连续页码，保留本次窗口/分支/状态，不信任其改写查询。
- 新 Commit 复用证明要求新 marker、原生字段及新查询语义指纹，不能复用旧作者窗口当作提交窗口。
- `complete` 表示当前端点所声明窗口/原生快照的采集证明，不是仓库全历史或服务端内部隐藏限制的穷尽保证。

## 四个获准公开仓库的实际结果

实际采集 UTC `2026-10-16T18:15:54Z` 至 `18:17:16Z`，82.719秒。只读既定五类资源；Token 只在本地进程读取，未作为命令参数或写进报告。

| 仓库 | source_run_id | Commit | 新建Issue | 新建PR/MR | Release | 原生贡献快照记录 | 五资源页数 C/I/P/Con/R |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| GitLab gitlab-org/gitlab-runner | `20261016T181555018599Z` | 296 | 58 | 224 | 5 | 242 | 3/1/3/3/3 |
| GitLab gitlab-org/cli | `20261016T181620886145Z` | 238 | 40 | 173 | 5 | 193 | 3/1/2/2/2 |
| Gitee chinabugotech/hutool | `20261016T181639039544Z` | 51 | 2 | 0 | 0 | 446 | 1/4/3/1/1 |
| Gitee dromara/sa-token | `20261016T181646433130Z` | 152 | 3 | 3 | 0 | 81 | 2/4/3/1/1 |

Hutool 获准输入仍是 `dromara/hutool`，平台返回的规范路径为 `chinabugotech/hutool`、稳定远端 ID164748，不是另选仓库。Commit 每仓仅1–3页，不再让全历史挤占20页预算。Sa-Token merged PR 单页100条也有窗口边界证明，而不是把“刚好100”当末页。

快照记录数不等于具有稳定账号的贡献者数，也不是9月月活或全历史全集；Hutool 446行含匿名行。GitLab 两原生快照各返回2000的贡献合计，不据此推定仓库全历史贡献总量。前三仓月活身份不足仍为 null；Sa-Token 月活7。没有用姓名、email或局部行号补造账号。GitLab版本接口403保留 unknown；未扩权限探测。私有B/D、自建E/F仍无获准样本、pending。

## 验证与失败证据

证据均在被 Git 忽略的 `build/acceptance/`，不复制进真实工作区：

| 证据 | 结果/范围 |
| --- | --- |
| `timebasis-20261017-0156/collection-summary.json`、`requests.jsonl` | 四仓真实采集及脱敏请求记录；GitLab/Gitee各独立workspace |
| `artifact-verification02.json` | 160 passed / 0 failed：raw/归一/指标/模型算术、严格API函数输出及旧文件不变；不是浏览器HTTP流程 |
| `api-snapshots02.json`、`frontend-artifact-verification.json` | 真实新四仓+旧GitLab两仓 API 产物接入生产JS helper；35 passed / 0 failed，生成18份CSV/HTML，含同口径、混口径、未知、缺marker、失败项及协调篡改门禁 |
| `timebasis-final-20261017-02/validation.json` | 默认完整入口全部阶段 exit0；Python1187/5skip、frontend235；5skip是本机符号链接能力，2项既有httpx/BlockingPortal弃用警告 |
| `frontend-build01/build-summary.json`、`build.log` | clean f6e3f85 的独立保留构建，exit0；Vite仍有大于500kB chunk提示，不冒充已做性能优化 |
| `built-frontend-verification.json` | 15 passed / 0 failed：真实静态构建经 ASGI TestClient 提供资源、会话与能力API可用，旧构建启动前拒绝/无数据写入；无真实监听端口、浏览器或EXE |
| `protection/protection-after.json` | 1282文件不变、0跳过、0增删，宿主偏好不变；不含新建ignored验收输出 |
| `delivery-check02.json` | 最终文档新增链接/UTF-8与已知Gitee/GitLab真实Token原值、URL编码形式扫描，具体范围与结果以该本地记录为准 |

保留初始后端回归、复用/夹具接入失败与各轮复查，不覆盖红灯目录。独立产物首验159通过/1失败：验证脚本未遵循原算法“每条duration先round2，再median后round2”，修正的是脚本，不是评分算法，首失败仍留存。完整入口首轮及独立重现各7失败：6个合法HTML测试构造缺新能力标签，另1个错位注入回归受Git CRLF影响；补测试构造并统一源码读取换行，隔离/junction与错位断言未放宽。`timebasis-final-20261017-01` 和 `python-full02` 失败证据保留。

独立 Luna/max reviewer 只读检查：后端新 marker 缺平台身份P2已修；前端四P1（未知导出、冲突仍展示、冻结字段协调篡改、原生别名/缺marker）复查均 resolved。启动契约的注释/脚本伪标签及template上下文P2已用标准库HTMLParser修复、回归并复查无发现。reviewer 未执行测试、扫描或网络，测试由主代理/实现worker负责。

## 保留旧构建的源码启动

新后端不能继续加载不懂口径门禁的旧前端。构建必须在文档 head 声明能力标签 `project-health-commit-time-basis=1`；缺失、未知、重复、注释/脚本/模板中的伪标签都不能开启运行时。该标签是受信任本地构建的能力版本声明，不是运行数据的时间口径，也不是恶意代码签名认证；不要手工给旧构建补标签冒充升级。

本轮独立新构建位于：

```text
build/acceptance/timebasis-20261017-0156/frontend-build01/dist
```

如需之后手动启动源码程序，可在软件仓库根设置 `PYTHONPATH=src`，再运行（本轮未启动供用户操作的业务实例或打开页面）：

```powershell
python -m project_health app --frontend-dist ./build/acceptance/timebasis-20261017-0156/frontend-build01/dist --no-open
```

`--frontend-dist` 只改变前端资源目录，不改变工作区或凭据根；旧默认目录不删除、不覆盖。通用新构建方法见[平台指南](../platform_repository_analysis.md)。旧 EXE 不包含本轮更新，仍保留原版本语义；不能把旧包可视证据算成本轮通过。

## 未完成项

- 视觉/真实浏览器交互、原生CSV/HTML保存和新EXE打包仍按用户暂停，不声明通过。
- 四仓身份质量不足仍有 null/缺失组件；新平台模型仍为迁移应用，未做人工身份真值或模型校准。
- 私有/自建与其他服务器版本、真实限流/失败重试等条件不能由这四公开样本外推；整个四轮交付仍未完成。
- 前端隔离worktree保留作为组件/失败证据现场；所有本轮worker/reviewer已完成，未启动供用户操作的业务实例。自动测试临时资源由测试收尾，ASGI静态资源核验本身不绑定socket，不将其算作视觉/原生验收。
