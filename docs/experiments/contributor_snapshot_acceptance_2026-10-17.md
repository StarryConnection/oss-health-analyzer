# 贡献者快照与身份质量修复（2026-10-17）

## 范围与当前状态

用户截图要求：（1）窗口过滤与可靠分页，避免完整历史耗尽20页；（2）贡献者快照独立适配、身份质量分级，缺身份只影响相关指标。起点`master / clean c3c357481f984cf7170d92e20461199ffc19547d`，单worktree；**本轮完成第2项，未将第1项标完成**。

现有Commit优先作者时间，服务端时间过滤可能使用提交时间。主代理已请求确认是否仅新运行改按提交时间，尚未收到批准，因此**未改变Commit时间口径，也未实施其他窗口过滤或提高20页预算**。旧成果、历史分数和此前四仓partial结论保持。本轮修复提交 **`3893545`**，新验收根：

`D:\作业\毕设\项目\build\acceptance\window-snapshot-20261017-0124`

子代理沿用已确认gpt-6-luna/max：scout只读核查，worker负责normalizer与新质量测试，两个reviewer分别核对采集/复用与身份质量。共享源码/根记录由主代理集成和限定提交；没有待回复的主管请求。未做前端、浏览器、原生EXE、打包、私有/自建、额外评论或模型研究。

## 实现与兼容边界

### Gitee原生单响应快照

真实官方contributors接口不实现page/per_page，一次可返回超过100条。以前沿通用分页会将Hutool同一446条快照重复请求20次、仍判页限不完整。本轮仅对精确Gitee `/repos/{owner}/{repo}/contributors`：

- 不发送page/per_page，一次响应结束；不因数组超过per_page而追加相同请求。
- 若响应宣告next页或`total_count`不是有效数字/与数组条数不符，仍失败并让资源标incomplete；不以跳过分页造完整。
- 有ID优先去重，其次name/email仅作快照键。完全匿名的原生行各自保留，不推断两条同值记录是同一个人。
- 仅这类快照的请求/去重语义指纹改变，旧分页proof拒绝复用；其他资源指纹不变。GitLab分页及缺去重键的保守不完整语义保留。

### 身份质量与计数分离

严格source schema不加字段，继续使用`actor_identity.status/reason`：

| 已标准化快照情况 | status / reason |
| --- | --- |
| 空快照或全有稳定账号ID | complete / null |
| 有账号ID与无账号ID混合 | incomplete / snapshot_stable_actor_id_missing |
| 非空且全无稳定账号ID | unavailable / snapshot_stable_actor_id_unavailable |

姓名、邮箱、login不升级为稳定平台账号；`snapshot.contributor_count`是有效快照条目数，`contribution_total`是该快照原生贡献数字之和，不是历史月活人数或请求月份Commit计数。缺账号不使这两项无关的原生计数失效。

对v2 Gitee无ID/login/name/email的合法贡献行，标准化仅以`snapshot-row:<JSONL物理行号>`保持独立记录，raw不改、user_id/actor_login/login保持null；该位置键不用于跨快照、事件或账号关联。坏JSON/空行/缺贡献数字仍invalid，不填假0。旧v1不使用该回退，GitLab无快照键的行仍按旧契约拒绝。

审查发现数字ID别名会重复计数：整数17、字符串017/17等会映射同一账号却有不同record_id。主代理统一先规范数字ID，再生成record_id/user_id/actor_login；新增两平台别名回归，原始记录保留。布尔和负数ID仍拒绝。

合法事件缺账号时仍保留Commit/Issue/PR/Release计数及可计算activity组件；仅依赖可靠身份的月活/协作不可用。完整空资源、缺失资源和无身份不混同；覆盖质量可显示partial，不等同于删除无关数字。

## 真实子资源与下游复验

仅沿用已授权Gitee `dromara/hutool`（当前chinabugotech/hutool，远端164748）和`dromara/sa-token`（远端7983718），没有重采其他历史资源或更换授权样本。TLS验证开启，Token仅在进程中从原.env读取传给对应实例，不写参数/日志/新工作区。

| 实际样本 | 单次返回/保留条目 | 完全无快照键行 | 稳定账号ID条数 | 原生贡献总和 | 身份质量 |
| --- | --- | --- | --- | --- | --- |
| Hutool | 446 / 446 | 1 | 0 | 6224 | unavailable |
| Sa-Token | 81 / 81 | 0 | 0 | 2999 | unavailable |

两份原生快照各一次请求完成，不带分页参数。初次`live-snapshots.json`发现Hutool有1条完全匿名行，旧“无键即不完整”的判断仍触发；保留该失败，再补独立行处理，`live-snapshots02.json`两样本通过。没有把“全无账号”当作全无数据。

最终源码再次真实读取仓库身份及快照，通过实际normalizer→metrics→两模型函数和严格source校验：`live-pipeline04/verification.json`共**28项检查全部通过**。每仓2次HTTP读取（仓库元数据+快照），其余四资源明确登记`not_requested_in_contributor_only_verification / unavailable`，没有合成空资源来冒充真实全仓零活动。未请求的事件计数与总分均null；快照数量和贡献总和仍正确。

这是**真实贡献者子资源与真实下游阶段**的验证，不是四仓全资源采集、在线UI或模型效果验收。新raw/processed/curated均在该验收根的`live-pipeline04/`中，可能含公开贡献者姓名/邮箱，保持Git忽略，不随提交公开。快照时间是实际采集时刻，不伪装成2026年9月历史快照；原先2026-09请求窗口仅用于显式保留其他未请求事件的未知语义。

## 自动测试与独立审查

| 验证 | 本轮实际结果与证据 |
| --- | --- |
| 采集回归红灯 | 6 failed；`snapshot-red01/pytest.log` |
| 首次采集/复用集成 | 141 passed、1个新测试错误原因码预期失败；核对已有源码后改为既有source_contract_invalid，未改产品原因码；`snapshot-green01/pytest.log` |
| 扩大采集/复用 | 163 passed、2既有警告；`snapshot-green03/pytest.log` |
| worker质量测试与相关processing/coverage/health | 51 passed；`build/acceptance/ws17-worker/final-processing-quality-health-03.log`，早期v1夹具失败保留 |
| 审查别名修复后定向集成 | **187 passed、2既有警告，12.08秒，exit0**；`integrated-green01/pytest.log` |
| 最终完整Python | **1150 passed、5 skipped、2既有警告，109.39秒，exit0**；`python-full02/pytest.log` |
| 最终语法编译 | src与tests compileall，exit0；独立pycache根；`python-full02/results.json` |
| 独立采集/复用审查 | run 2df2607b-553f-47e6-ad97-ed915f58b4d5，无发现，OK；未执行测试 |
| 独立身份质量审查 | 首轮2e1b008e指出P2别名去重；修复后13b081b8复查确认解决，无新增发现，OK；未执行测试 |

pytest均显式仓库pytest.ini、src与仓库导入路径，隔离无.env cwd，清除继承平台Token，使用新的短basetemp（ws17ig1、ws17full2等）避免Windows长路径；不安装依赖、不改系统设置。五skip仍为本机文件/目录symlink不可用，两警告为FastAPI/Starlette既有httpx/BlockingPortal弃用。没有删测试或弱化断言换成功；本轮新增32项测试。

## 保护与剩余工作

`protection/`before/after实际**1282基线文件哈希0变、0跳过，受保护根0新增/删除，宿主偏好清单/存在性不变**。原.env/config/data/dist、旧EXE和历史成果未改。本轮没有监听应用端口、启动runner/浏览器或后台业务进程，无用户实例需要关闭。

已完成：贡献者原生快照适配、身份分级、匿名行与合法计数隔离、规范ID去重和相关复用失效；本轮是独立源码修复，没有新EXE。旧四仓完整采集仍未验收，私有/自建无新增授权。

**待用户决定：是否允许仅新运行的Commit由作者时间切换为提交时间。** 在该决定前，窗口过滤/可靠分页这一整项保持待处理，不能把本轮Gitee快照请求从20次降到1次，写成Commit历史分页也已解决。
