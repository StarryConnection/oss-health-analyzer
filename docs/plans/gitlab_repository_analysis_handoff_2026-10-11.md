# GitLab 功能交接（计划76–80，2026-10-11）

计划76–80的功能、自动回归、合成完整管线、浏览器和独立0.5.0 EXE原生验收已完成。GitLab.com公开、GitLab.com私有、自建公开、自建私有/internal四类真实联网及服务器版本兼容性均待验收。本文说明可直接接续的范围和证据，不将合成实例认作真实自建服务器。

## 基线、依赖和最终包

Git根为 `D:\作业\毕设\项目`，实施开工基线 `master / 0a9831150f4e8836970945c8732966f0e3ccc153`。公共基础已按Gitee计划71实施，76–80复用它；当前源码版本0.5.0，最终验收文档另行限定提交。接手读取AGENTS、实时Git状态、root三份管理记录及[Gitee交接](gitee_repository_analysis_handoff_2026-10-11.md)，避免重复实现共享契约。

| 入口 | 用途 |
| --- | --- |
| [原计划76–80](gitlab_repository_analysis_plan_2026-10-11.md) | 原范围、四类条件联网和兼容矩阵 |
| [新平台指南](../platform_repository_analysis.md) | UI/CLI、配置、版本化数据、安全及缺失语义 |
| [GitLab验收](../experiments/gitlab_repository_analysis_acceptance_2026-10-11.md) | 全层实测、实际构建和原生证据 |
| [Gitee验收](../experiments/gitee_repository_analysis_acceptance_2026-10-11.md) | 共享回归、首次失败与0.4最终包 |
| [最终0.5.0 EXE](../../dist/windows-gitlab-20261011-01a129b9-01/ProjectHealthStudio.exe) | 独立GitLab验收包；旧包保留 |

0.5.0从clean `d2396f3b6fb96484e80bf769ee857d64566b2faa` 构建；build ID为 `plan61-20261011T112823Z-304d76b4`，EXE SHA256为 `c7cabde79c3d2f0eb338353f4def2cbc13e7753dd3e94bc8a1dfa54c41e2eb5d`。构建目录为 `build/pyinstaller-gitlab-20261011-01a129b9-01`，sidecar在EXE同目录。Gitee最终0.4.0和GitLab0.5.0共享已验证的功能实现，后者新增提交仅同步Python、前端package/lock和Windows四份版本元数据。文档提交晚于包内源码SHA是正常情况。

## 实例、身份与凭据契约

- 内置 `gitlab-com` 对应 `https://gitlab.com`。自建实例必须显式登记HTTPS URL，可含非默认端口、部署前缀及子组路径；歧义路径、编码斜杠、账号信息、query/fragment被拒绝，TLS校验不关闭。
- 六字段repository_identity为platform、instance_url、remote_id、path、visibility、repository_id。完整身份哈希只使用平台、规范URL和十进制远端ID；同名、同run、同remote_id在不同实例上仍独立，改名不换同实例远端身份。
- PAT只驻会话内存。自建环境变量为 `GITLAB_TOKEN_<实例ID大写且连字符改下划线>`；非秘密URL绑定持久保存，实例改址/重启/删除重建不自动转发旧环境PAT。新地址可显式设置会话PAT，或使用新的实例ID与相应环境变量。
- 排队/运行任务依赖实例时阻止改址与删除，只改名称允许。重试固定原平台、实例ID和规范URL；实例地址不再一致时明确拒绝重试。
- 分页和重定向只接受原实例/API范围；明文及编码凭据均脱敏。就绪状态和实际执行采用同一作用域，不把仅显示就绪当作执行凭据证明。

维护入口为 [platforms.py](../../src/project_health/platforms.py)、[实例注册](../../src/project_health/application/platform_registry.py)、[平台编排](../../src/project_health/application/platform_analysis.py)、[GitLab客户端](../../src/project_health/ingestion/gitlab.py) 和 [公共采集器](../../src/project_health/ingestion/platform_collector.py)。共享文件由一个负责人串行修改，子代理独占范围之外只报告问题。

## 原生数据、缺失与评分

GitLab REST v4适配commits、issues、merge requests、contributors、releases。MR保持merged_at/closed_at，仅merged缺closed_at时回退merged_at；commit采用authored_date，未来Release不计已发布活动。每资源累计max_pages，截断、失败、资源关闭和非法必需字段有不完整证据；完整空资源为0，无时长样本为null。

Release及contributor原生响应可无id。优先准确id，无id时分别以tag_name、规范化name/email组合做快照去重；缺可用键仍incomplete。依据和链接在[指南](../platform_repository_analysis.md)及验收记录。name/email快照键不能变成统一账号或月活身份；无法确认稳定账号时active_contributor_count为null、协作组件排除，不能误造人数。

公共v2仍是四类curated、13指标和原两模型。活动任一必需输入缺失时整组件排除，总分按可用组件归一化原权重；解释读取成果内嵌参数。合成原生字段场景activity32.5、responsiveness93.333333、collaboration为null；baseline有效权重0.615385/0.384615，得55.90，calibrated为0.538462/0.461538，得60.58。这是迁移应用，尚未针对本平台校准。

## 读取、导入、界面与导出

成果列表为 `/api/v1/control/runs`，详情为固定 `/api/v1/control/repositories/{repository_id}/runs/{run_id}/{kind}`，沿用会话与Host/Origin验证。旧匿名owner/repo入口排除全部新平台成果，包括公开项目。UI按repository_id/run_id隔离，丢弃快速切换后的迟到响应；GitLab显示MR文案。

离线导入逐文件核验版本、身份、字段白名单、窗口、source及目录，同一运行混入不同身份/版本整体拒绝；不隐式登记实例、设置凭据或联网。导出包含身份、窗口、完整性、缺失原因和模型迁移说明，null为空、0保留。原生对话框取消不写文件；原子替换失败保留旧目标并清理临时文件。

当前新平台只支持Python/files，MySQL/Spark/Hive v2明确受限。没有实施65–69、CI/审批/评论/社区指标、Premium/Ultimate专有特性、模型重训或同屏跨平台比较。

## 实际验证和保护

| 层次 | 实际结论 |
| --- | --- |
| 完整Python | 691 passed / 1 skipped / 2既有warnings，74.01秒，退出0；目录symlink条件skip独立说明 |
| 前端/构建/CLI | 77/77，生产构建、compileall和13条CLI help通过；0.5提交仅版本元数据 |
| 合成完整管线 | 六场景，真实产品collector/raw/processed/指标/两模型/control API/12导出，只替换外部传输 |
| 独立核验 | 2339断言、0差异，5项机器原因码非逐字显示的观察保留 |
| 浏览器 | 16项宽窄/任务/同名/迟到响应/MR交互；控制缺会话和旧匿名回退0、异常0 |
| 原生0.5.0 | 首启保存、取消、受控占用失败保留；同profile/workspace无PAT离线重开，实际选择前缀自建合成项目 |
| 保护/退出 | 1244项真实文件和各24份合成curated不变；最终包前后宿主偏好不变；本轮主要进程0，专属端口释放 |

共享证据为 `build/acceptance/platforms-20261011-01a129b9/`，浏览器在其 `shared/frontend04/`，导出核验在 `api-exports04/processing/export-verify/`；原生为 `build/acceptance/gitlab-20261011-01a129b9/01` 与 `02`。实际CSV18781字节、HTML31531字节，与同一EXE API snapshot逐字节一致。实际HTML断网、禁JS，1440/390px无整页横溢、ID正常折行、17列表格局部横滚。系统打印对话框及逐页PDF未验收。

首候选之前没有独立宿主偏好哈希；最终两个包前后有独立哈希，全部原生轮次都用隔离profile。source03/04及五轮原生父子退出码均有实际记录为0；19271/19274/19275独占绑定后释放，不从进程消失推断退出0。失败轮次、旧候选及旧包未覆盖。

后续复验从新ignored空cwd执行，PYTHONPATH含src与仓库根，Windows显式 `PYTHONUTF8=1`，使用短basetemp/cache_dir。已有UTF-8/GBK、深层路径及首次断言位置失败原件保留，参照[本地复验流程](../desktop_local_acceptance.md)和[开发手册](../DEVELOPMENT.md)。不用真实成果根跑测试或新建数据库/集群。

公共功能与修复提交为 `095073c`、`5f952d5`、`dd1ec92`、`cf4ff0e`、`67a4ace`、`695d4a3`、`e729fd2`，两次源码冻结/独立版本为 `1c60525`、`d2396f3`。完整责任及初始候选提交见[Gitee交接](gitee_repository_analysis_handoff_2026-10-11.md)，最终文档另行白名单提交。

## 真实兼容矩阵与下一步

| 待验收类型 | 当前条件 | 必须新增的证据 |
| --- | --- | --- |
| GitLab.com公开 | 无获准真实样本，未联网 | API原始事件/时间/分页、窗口手算、实际限流 |
| GitLab.com私有 | 无样本/PAT，未联网 | 上述证据、授权成功及无权限/凭据隔离 |
| 自建公开 | 无实例、版本或证书样本 | HTTPS/TLS、端口/前缀/子组、服务器版本和功能开关 |
| 自建私有/internal | 无实例/权限/PAT | 上述证据、visibility/授权边界及实例作用域 |

1. 先确定用户明确获准的项目、实例URL、权限和PAT；不将计划内容当作新账户或真实项目操作授权。
2. 最近完整UTC自然月，每页100、每资源累计20页，新run/batch及隔离成果根。先本地预检，登记服务器版本、API响应、功能开关、实际页数、限流和TLS情况；证书失败不通过关闭校验绕过。
3. 逐类抽查子组编码、MR原生时间、authored_date、未来Release、无id快照去重及未知账号策略，并手算指标/排除组件/有效权重。达到页数上限仍记incomplete。
4. 四类分别更新验收与兼容矩阵。单一公开项目通过不能扩大成私有/internal、任意版本自建服务器兼容。
5. 真实差异先以最小合法夹具复现，再限定修复、验证、提交；新EXE使用新clean SHA和输出目录，保留旧包，并重验涉及行为。
