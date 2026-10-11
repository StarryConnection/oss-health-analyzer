# GitLab 仓库分析验收记录（计划76–80）

验收日期：2026-10-11。实施基线 `master / 0a9831150f4e8836970945c8732966f0e3ccc153`。GitLab.com、HTTPS自建实例的功能、自动回归、合成完整管线、浏览器及独立0.5.0 EXE原生验收完成；四类真实联网与服务器版本兼容性仍待验收。

## 实现与分层状态

复用计划71的身份、v2文件、13指标、两模型、解释、任务、离线导入及控制读取。支持子组路径、部署前缀及非默认HTTPS端口，TLS校验保持；分页/重定向只接受本实例/API范围，不转发PAT到其他地址。MR使用原生closed_at/merged_at，提交采用authored_date，未来Release排除。GitLab contributor name/email仅为快照，无法建立可靠统一账号时active_contributor_count为null、协作组件排除。

GitLab原生Release/contributor响应允许无id：优先准确id，无id时分别使用tag_name及规范化name/email快照键去重；缺键仍incomplete，快照键不用于月活身份归因。依据为[官方Releases API](https://docs.gitlab.com/api/releases/#list-releases)与[contributor list](https://docs.gitlab.com/api/repositories/#get-contributor-list)，没有把合成字段扩展成未经核对的平台契约。

实例配置不存PAT，会话PAT只驻内存并实际传到对应任务。环境PAT的非秘密URL绑定跨改址/重启/删除重建保留；重试固定原平台、实例ID和URL。排队/运行依赖实例时不能改址/删除；只改显示名称允许。新成果经受保护control读取，匿名旧入口全部拒绝；离线导入不自动登记实例、凭据或联网。MySQL/Spark/Hive的新平台v2限制明确，Python/files可用。

| 层次 | 结果与证据 |
| --- | --- |
| 实现/定向 | 完成；原生资源键修复后采集和应用集成43项通过 |
| 全量Python | 691 passed、1条件skipped、2既有warnings，退出0，74.01秒；`python-final18.log` |
| 前端/编译/CLI | 77/77、0skip；生产build、compileall及13条CLI help通过；0.5变更仅版本元数据 |
| 合成完整管线 | real collector→raw2→processed2→metrics2→双模型→control API→CSV/HTML完成 |
| 独立导出 | 2339断言、0差异，5项展示观察；6 snapshot/12导出 |
| 浏览器 | Edge155.0.4283.45，16项交互通过，console/page errors0 |
| 新0.5.0 EXE | MR/身份缺失显示、原生CSV/HTML、取消、失败保留、键盘对话框操作、同配置离线重开通过 |
| GitLab.com公开 | 待验收；无授权联网样本 |
| GitLab.com私有 | 待验收；无样本/PAT |
| 自建公开 | 待验收；无实际实例、服务器版本或证书样本 |
| 自建私有/internal | 待验收；无实际实例/权限/PAT |

目录symlink条件skip和两个Starlette/httpx、anyio弃用warnings不计通过；Vite既有大chunk提示、PyInstaller203项条件/可选导入warnings已保留。完整自动回归包含PowerShell5.1/7构建边界检查。没有新启Docker、数据库、Spark或Hive。完整公共验证方法和首次失败记录见[Gitee验收](gitee_repository_analysis_acceptance_2026-10-11.md)，测试不是实际联网证明。

## 合成实例与评分证据

证据根 `build/acceptance/platforms-20261011-01a129b9/`；source04使用新的 `browser-workspace04`，只有外部传输被FakeClient替代，产品管线/控制API/任务真实执行。六场景包括两份 `acme/demo / remote_id27 / synthetic-202501`：

| 合成基址 | repository_id |
| --- | --- |
| `https://gitlab.com` | `gitlab-9016fd0a6921e897671996a8ce7d051af5c6031736e296917df08abc67c0f202` |
| `https://lab.example/git` | `gitlab-73411724476eda42fb61014fe1ed4bd08922317e928f6b3f4e881b4c8407155d` |

这不是自建服务器兼容性实测。合成curated统一run_id是隔离测试变换，原pipeline_result保留。修复后两实例Release计数均1、采集complete、处理invalid0；Contributor快照complete、invalid0，但commit仅有作者名/邮箱，stable_actor_id_unavailable，active_contributor_count为null。Activity输入完整得32.5，responsiveness得93.333333；collaboration分值、有效权重、贡献为null。

| 模型 | 有效activity权重 | 有效responsiveness权重 | 总分 |
| --- | --- | --- | --- |
| baseline-v1 | 0.615385 | 0.384615 | 55.90 |
| calibrated-v1 | 0.538462 | 0.461538 | 60.58 |

两权重各合计1，原配置collaboration权重仍保留在解释；没有重训。活动缺任一必需输入的截断/不可用场景整体排除，有效权重按原算法重分配。两模型均明示“迁移应用，尚未针对本平台校准”。5项导出观察为组件机器原因码不逐字显示，人类原因、缺失输入及资源证据仍在；不称其机器文本完全相同。

浏览器证据 `shared/frontend04/`：宽1440/窄390，同名/同run跨实例切换、1600ms迟到summary丢弃、MR和Release1、原生前缀URL输入、就绪凭据、任务创建/取消/重试、完整/空/部分结果已实测。91次本地API请求，控制缺会话0、旧匿名列表回退0、异常0；PAT不进URL/storage/预检/任务正文。Browser插件不可用，采用已安装Playwright和Edge；未下载额外浏览器。

## 独立0.5.0包与原生验收

| 项目 | 实际值 |
| --- | --- |
| clean源码SHA | `d2396f3b6fb96484e80bf769ee857d64566b2faa` |
| 版本 | 0.5.0；Python、前端package/lock、Windows版本信息同步 |
| 输出 | `dist/windows-gitlab-20261011-01a129b9-01/ProjectHealthStudio.exe` |
| 构建汇总 | `build/pyinstaller-gitlab-20261011-01a129b9-01/build-summary.json` |
| build ID | `plan61-20261011T112823Z-304d76b4` |
| EXE SHA256 | `c7cabde79c3d2f0eb338353f4def2cbc13e7753dd3e94bc8a1dfa54c41e2eb5d` |
| 门禁 | source_dirty=false；npm=0；PyInstaller=0；synthetic VITE marker不存在 |

`build_desktop.ps1`沿用原build ID前缀和允许的pycparser.lextab/pycparser.yacctab缺省项，两个新平台模块均进入Analysis-00.toc。实际运行版本、build ID、EXE SHA及两份JS/CSS与sidecar/构建暂存逐字节匹配；`01`首启、`02`重开各核验六个成果/解释及匿名列表0。

原生证据根 `build/acceptance/gitlab-20261011-01a129b9/`。新 `workspace04/profile04` 仅含24个合成curated文件，无真实.env/凭据；专属19275端口。Sky审阅0.5.0真实MR文案、Release1、身份不足和55.9/60.6显示，使用原生对话框保存：

- `01/gitlab-native.csv` 18781字节，SHA256 `eaf87972e487298e0bc3ec5e8667ddbceeebe51a586394246328cd674b939407`。
- `01/gitlab-native.html` 31531字节，SHA256 `75db91eda94a3f7ac260dffff8c7c8682e51f10f6ef5763f72d893eeee7dcbd2`。
- 两文件与选定GitLab.com六字段身份API snapshot生成内容逐字节一致，见 `01/offline/native-export-byte-comparison.json`。
- Escape取消后2文件哈希/数量不变；合成locked.csv禁DELETE共享使实际原子替换失败，正确提示且按钮恢复，旧34字节内容哈希不变；临时文件均0。
- 实际保存HTML关闭JS并断网，外部引用/请求/异常0。1440/390屏宽不溢出，ID折行至366px内，17列表在342px容器局部横滚；MR、null、有效权重及两模型图文经截图审阅。离线HTML文件由EXE产生，不是另造报告；系统打印对话框及逐页PDF打印未验收。
- `02`同配置、无PAT重开，在浏览器source04服务关闭后实际选择 `https://lab.example/git/acme/demo`，可离线读取同名不同实例成果。`01/02`业务父子实际自然退出均0，端口释放。

Gitee0.4.0最终包及GitLab0.5.0包分别保留；同一共享功能实现先冻结0.4、后仅改元数据构建0.5。最终文档提交晚于这两个clean源码SHA，不改写包内构建身份。

## 保护与真实兼容矩阵

`protection-final.json`核对1244个真实.env/config/data/旧dist文件0变化，初始不可读/reparse0；两平台各24份合成curated0变化。真实宿主工作区偏好在最终包验收前后哈希相同，首候选之前没有独立宿主偏好哈希；全部原生轮次使用隔离profile。`resources-final.json`记录本轮主要进程0、source03/04退出0、五轮原生业务父子均0；19271/19274/19275短暂独占绑定成功后释放，没有停止用户服务。

| 实例类型 | 实测服务器版本 | 范围与配置 | 结论 |
| --- | --- | --- | --- |
| GitLab.com | 未采集 | 公开/私有均未联网 | 待验收 |
| 用户自建HTTPS | 未提供 | 公开/private/internal、部署前缀、证书及功能开关未实测 | 待验收 |
| 合成GitLab.com/前缀实例 | 不适用 | 原生字段及响应、分页、身份、安全、UI/导出 | 合成验收通过，不证明服务器兼容 |

下一步先明确用户获准项目/实例/PAT和最近完整月的窗口，再按每页100、每资源20页进行小样本联网；达到累计上限记incomplete，抽查原始事件ID/时间/状态与手算。不要把公开一次通过扩大为私有/internal或自建全部版本兼容。具体接续见[GitLab交接](../plans/gitlab_repository_analysis_handoff_2026-10-11.md)。
