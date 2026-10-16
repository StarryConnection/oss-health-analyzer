# 四个公开仓库真实联网测试（2026-10-16）

## 结论与范围

用户明确指定GitLab `gitlab-org/gitlab-runner`、`gitlab-org/cli`及Gitee `dromara/hutool`、`dromara/sa-token`，本轮只读访问这四个公开样本。起点`master / clean 2505a031827a64daf1ef7fad05dc98c74f196cc2`、单worktree；修复提交为 **`2b88487`**。

**真实联网已执行，四仓均取得部分数据并完成标准化、指标和双模型阶段，但整体均为partial_failure，不宣称完整采集验收通过。** 发现并修复Gitee Issue分页400，修后真实子资源复验通过；私有、自建、额外评论、模型研究和视觉/原生不在本轮授权或执行范围。

证据根：`D:\作业\毕设\项目\build\acceptance\online-samples-20261016-1020`，Git忽略。新workspace与所有旧成果隔离，不导入用户常用工作区、不覆盖历史文件。

## 输入、凭据与身份

- 窗口：UTC半开`[2026-09-01T00:00:00Z, 2026-10-01T00:00:00Z)`；现有CLI的until为**含尾日**，实际传入`--since 2026-09-01 --until 2026-09-30`，避免误含10月1日。
- 每页100、每资源最多20页；Gitee多状态共享该资源预算。五类资源仅Commit、Issue、PR/MR、Contributor、Release。没有擅自扩大预算来取得成功状态。
- 两平台Token存在于已有本地`.env`，仅由验收进程读取并直接传入对应实例客户端；没有复制`.env`、写Token到命令参数/输出/新工作区，未将GitHub凭据用于其他平台。先前“当前进程环境未配置”与本轮“.env已配置”是不同范围，不矛盾。
- 四个匿名仓库元数据请求均200，两个真实CLI dry-run均exit0，dry-run本身不联网。

| 用户入口 | 当前规范路径 | 远端ID | 可见性 / 默认分支 |
| --- | --- | --- | --- |
| GitLab gitlab-org/gitlab-runner | gitlab-org/gitlab-runner | 250833 | public / main |
| GitLab gitlab-org/cli | gitlab-org/cli | 34675721 | public / main |
| Gitee dromara/hutool | **chinabugotech/hutool** | 164748 | public / v5-master |
| Gitee dromara/sa-token | dromara/sa-token | 7983718 | public / dev |

Hutool入口与当前路径不同，但同一入口返回稳定远端ID；保留请求别名，产物按服务端规范身份保存。跨平台/实例隔离哈希已独立核对。GitLab版本接口在有凭据时返回403，实际版本仍unknown，不能由官方站点身份推断版本或把403唯一归因为Token无效。

## 真实采集与恢复过程

首轮`run_collection.py`从02:22:18至02:34:24 UTC，实耗725.78秒。使用现有`run_analysis`及真实GET传输，记录脱敏请求路径/非凭据参数、状态、页数及响应条数。验收显式设单请求累计重试等待预算120秒、整轮安全边界720秒；不会压缩服务器等待或提前重试。原产品默认值不因harness改变。

- 两个GitLab仓库完成采集及本地管线，状态均partial_failure。
- Hutool的完整五资源采集阶段结束为partial_failure。
- Sa-Token首轮在Commit采集中遇整轮deadline，安全取消；旧失败run保留，未把未写出的batch manifest伪造成成功。
- `continue_gitee.py`通过既有公开阶段函数处理已完成的Hutool raw，不重采、不改其不完整状态；Sa-Token在新workspace/run单独重采，600秒安全边界内完成五资源及管线，仍partial_failure，02:41:40 UTC收尾。
- 首轮账本203条逻辑请求记录，其中一条为deadline后版本检查、未产生HTTP尝试；其余202次HTTP尝试为201个200和1个400，没有观察到429或401。不能把没有出现限流当作真实限流恢复验收通过。后续请求另存独立账本。

### 资源状态（修复前保存的实际五资源成果）

C=complete，I=incomplete。括号为资源页数；“末页”仅对C有证据，不把20页用尽当末页。

| 仓库 | Commit | Issue | PR/MR | Contributor | Release |
| --- | --- | --- | --- | --- | --- |
| gitlab-runner | I(20) | I(20) | I(20) | C(3)，242条快照 | C(3)，窗口内5条 |
| cli | I(20) | C(20)，全队列1983条/窗口40条 | I(20) | C(2)，192条快照 | C(2)，窗口内5条 |
| hutool | I(20) | I(5)，下一页400 | C(3)，窗口0条 | I(20)，缺稳定身份及页限 | C(1)，窗口0条 |
| sa-token（新run） | I(20) | I(7)，下一页400 | C(5)，窗口3条 | I(1)，81条缺稳定身份 | C(1)，窗口0条 |

前三类历史队列的窗口记录不代表队列完整：采集器当前读取历史再作本地时间过滤，20页经常不足。Gitee Hutool贡献者接口单页返回条数超过per_page，重复分页仍缺稳定身份；保留不完整，不以快照数量推导月活，不在本轮未经设计就合并name/email身份。

### 可查看的新成果

| 仓库 | workspace（相对于证据根） | source_run_id |
| --- | --- | --- |
| gitlab-runner | workspace-gitlab | 20261016T022219370033Z |
| cli | workspace-gitlab | 20261016T022519536231Z |
| hutool | workspace-gitee | 20261016T022812013015Z |
| sa-token | gitee-continuation01/workspace-satoken | 20261016T023704742728Z |

每个curated位于相应`data/curated/<repository_id>/<source_run_id>/`，含summary、metrics、health及health-calibrated。首轮被取消的Sa-Token `20261016T023130286491Z`仍保留在原workspace-gitee/raw，不拿它替代新run。

## Gitee分页400：复现、修复及真实复验

`pagination-diagnosis.json`确认两个Gitee Issue下一页Link均带`sort=created_at`；`gitee-sort-confirmation.json`固定同一Sa-Token open第2页，前者HTTP400且服务端messages为`sort does not have a valid value`，仅改`sort=created`后200、80条。直接不带sort的页2可成功，解释了早期单独重试未复现的现象，不是随机网络失败。

`2b88487`仅在同源/API前缀校验之后，对Gitee `/repos/{owner}/{repo}/issues` Link的精确`created_at`值改为合法拼写`created`。不改其他sort、平台或资源，状态/页数/其他参数及当前Token替换机制保持，跨源Link继续拒绝。

新增7项离线测试：先复现1失败/6通过；修后通过。真实`live-fix-verification.json`四项均通过：

- Sa-Token open队列两页100+80，共180个唯一ID，实际paginate到末页。
- Hutool closed前两页100+100均成功；仍有后续页，测试的2页预算按预期报不完整，未宣称整队列完成。
- 四个实际页请求均成功，两份第2页请求均使用`sort=created`，原400消除。

外部文档抓取工具因本机fake-IP解析触发地址保护而拒绝请求，未修改其安全配置或借此宣称官方文档已读；定位依据为上述真实请求对照与离线回归。

**没有修后重新采集四仓全部五资源，也没有改写修前成果的Issue状态或分数。** 修后子资源通过与整仓完整验收未完成分别记录。

## 指标、模型与受保护API核对

`verify_results.py`直接用已保存原始记录独立计算完整资源的计数/关闭与合并时间/中位数，并核对不完整资源为null、完整空资源为0；不是重新调用同一个指标函数充当独立对照。四仓共**181项检查通过**，包括稳定身份哈希、唯一月份、双模型内嵌参数、受保护列表/summary/metrics/coverage/health/解释及匿名拒绝。使用真实FastAPI应用的进程内TestClient，不监听端口、不启动runner，不能替代真实浏览器、原生或EXE验收。

| 仓库 | Commit计数 | Issue opened | PR/MR opened | Release | 两模型月分数 |
| --- | --- | --- | --- | --- | --- |
| gitlab-runner | null | null | null | 5 | null |
| cli | null | 40 | null | 5 | 均84.57，仅responsiveness组件 |
| hutool | null | null | 0 | 0 | null |
| sa-token | null | null | 3 | 0 | null |

CLI窗口内关闭Issue22条、中位4.63天；按该成果模型内嵌30天上限独立核算响应组件84.57。activity、collaboration均排除，剩余组件重新归一化；这不是对项目整体质量或模型迁移有效性的研究结论。其他三仓无可用组件，不输出假总分。

## 自动回归、独立审查与失败保留

| 验证 | 本轮实际结果 / 证据 |
| --- | --- |
| 新回归红灯 | 1 failed、6 passed、94 deselected，`sort-red01/pytest.log` |
| 首次扩展回归 | 100 passed、1 failed（WinError206，harness basetemp过长），`sort-green01/pytest.log`；不改ACL/系统长路径设置 |
| 改新短basetemp重跑 | **101 passed、2既有弃用警告，8.18秒，exit0**，`sort-green02/pytest.log`；短目录`build/acceptance/ot16g2` |
| 全量Python | **1118 passed、5 skipped、2既有弃用警告，101.57秒，exit0**，`python-full01/pytest.log`；短basetemp `build/acceptance/ot16f` |
| 语法编译 | src及本轮测试文件compileall，exit0；独立pycache根，`python-full01/results.json` |
| 独立只读审查 | 已确认gpt-6-luna/max，run `15f690b2-e0fa-4154-a338-d0b3637ad22d`；无可行动发现、Merge verdict OK；未执行测试或读凭据 |
| 前端 / 浏览器 / 原生 / 构建 | 本轮未执行，不把历史结果记成本轮通过，现有EXE不含本轮修复 |

全量五skip均为本机文件/目录符号链接不可用：desktop_library_metadata两项、desktop_view_preferences两项、local_app一项。两警告来自FastAPI/Starlette的httpx与BlockingPortal弃用，未改测试或依赖来消除。首次失败、deadline取消及所有旧run均保留。

## 保护与后续

`protection/`before/after：**1282基线文件哈希0变、跳过0，受保护根0新增/删除，宿主偏好清单及存在性不变**。真实`.env`只读；交付检查覆盖8份文档的12处新增本地链接，且对本轮文档、修复源码/测试及ignored文本共670文件扫描已知两平台Token原值与URL编码形式，命中0、跳过0（`delivery-check.json`）；这是限定检查，不是全机秘密审计。没有读取其他服务内存中的PAT，没有启停用户业务实例。HTTP均由上下文关闭，无本轮后台业务进程、端口或浏览器需要收尾。

A Gitee公开、C GitLab官方公开更新为“获准且已实测，部分采集，完整验收未通过”；B/D私有与E/F自建仍无获准样本，pending。真实版本未知和平台模型未校准分别保留，不由本轮自动验证补齐。

下一步优先设计并验证安全的时间过滤/分页策略，避免为单月反复遍历完整历史；补Gitee贡献者原生快照的身份与分页契约，再用新run复验全部资源。不能直接在作者时间语义未核对时启用提交时间过滤，也不能无授权提高页数预算或把缺身份补成账号。视觉/原生仍遵从此前暂停要求，本轮不扩大到这些项目。
