# Gitee 功能交接（计划71–75，2026-10-11）

计划71–75的功能、自动回归、合成完整管线、浏览器和最终0.4.0 EXE原生验收已完成。真实公开、授权私有联网仍待验收。本文件供后续工作会话接续，不把计划或合成测试当作真实联网证据。

## 接手基线与交付入口

软件Git根为 `D:\作业\毕设\项目`，外层毕设目录不是仓库。实施从 `master / 0a9831150f4e8836970945c8732966f0e3ccc153` 开始；共享实现先冻结为0.4.0，后仅同步版本元数据形成GitLab0.5.0。当前源码版本为0.5.0，最终文档另行限定提交。接手先读取AGENTS、实时Git状态和根目录三份管理记录，不要求HEAD停在打包源码上。

| 入口 | 内容 |
| --- | --- |
| [原计划](gitee_repository_analysis_plan_2026-10-11.md) | 71–75的原范围、依赖和验收条件 |
| [使用与契约指南](../platform_repository_analysis.md) | UI、CLI、批次、身份、指标与后端限制 |
| [Gitee验收](../experiments/gitee_repository_analysis_acceptance_2026-10-11.md) | 实际结果、命令条件、失败、构建及原生证据 |
| [GitLab交接](gitlab_repository_analysis_handoff_2026-10-11.md) | 76–80已复用公共基础，继续时避免重复实现 |
| [最终0.4.0 EXE](../../dist/windows-gitee-20261011-01a129b9-02/ProjectHealthStudio.exe) | 独立保留的Gitee验收包 |

包内clean源码为 `1c60525d2c7a5eee5f20d43e583feed71eaa1fc5`，build ID为 `plan61-20261011T112516Z-55d958eb`，EXE SHA256为 `5350830f894ce99a9bb695f1f86bcde75927ae66e39cb22d178592c1d3250d92`。完整sidecar在同目录；该前缀沿用现有构建脚本。`windows-gitee-20261011-01a129b9-01`是保留的早期候选，不能代替最终02修复验收。旧0.3.0及更早包也保留。

## 已完成的公共基础

1. 六字段 `repository_identity`：platform、instance_url、remote_id、path、visibility、repository_id。身份为平台、规范HTTPS基址和十进制远端ID的完整SHA256；路径更名不改变同实例远端ID身份，跨实例始终隔离。
2. 新平台raw/processed/curated目录为repository_id/run_id，schema_version=2。四种curated文件名与13指标保持；summary/health带完整身份，metrics每行带repository_id。旧GitHub v1目录和成果继续兼容。
3. 列表走 `/api/v1/control/runs`，新详情走固定 `/api/v1/control/repositories/{repository_id}/runs/{run_id}/{kind}`。现有会话及Host/Origin门禁沿用，旧匿名入口排除全部v2新平台成果，包括公开仓库。
4. 离线导入逐文件验证版本、身份、字段白名单、窗口、source及目录；不同身份/版本混入同一运行整体拒绝。不登记实例、不设置凭据、不联网。
5. 会话PAT只驻服务内存，实际任务使用对应平台/实例/URL凭据。环境PAT的非秘密URL绑定跨改址、重启和删除重建保留，旧凭据不能自动转发。排队或运行任务依赖实例时阻止改址及删除；重试绑定原平台、实例ID和规范URL。
6. UI按repository_id/run_id读取，同名同run跨实例及迟到响应隔离。CSV/HTML带身份、窗口、完整性、缺失原因和“迁移应用，尚未针对本平台校准”，复用原生保存与原子替换。

主要维护入口为 [platforms.py](../../src/project_health/platforms.py)、[实例注册](../../src/project_health/application/platform_registry.py)、[平台编排](../../src/project_health/application/platform_analysis.py)、[受保护成果读取](../../src/project_health/api/platform_curated.py) 和 [前端源码](../../frontend/src)。这些共享文件后续由一个负责人串行维护。

## Gitee实现与计算语义

[Gitee客户端](../../src/project_health/ingestion/gitee.py)和[公共采集器](../../src/project_health/ingestion/platform_collector.py)支持官方REST v5：commits、Issue四状态、PR三状态、contributors、releases。Issue号保持字符串；closed/rejected完成时间采用finished_at；提交作者日期、PR关闭/合并时间独立处理。

`max_pages`按每资源累计，多状态共享同一额度。触及上限、请求失败、资源关闭或缺失必需字段会留下incomplete/unavailable证据并产生部分失败；已取得的部分记录不能冒充完整计数。完整空资源计数为0，无时长样本的中位数为null。合法窗口过滤、重复记录不会误判采集不完整。

标准化、指标与评分入口为 [normalizer.py](../../src/project_health/processing/normalizer.py)、[metrics.py](../../src/project_health/analytics/metrics.py)、[health.py](../../src/project_health/analytics/health.py)。活动组件缺任一必需活动输入时整个组件排除，协作缺可靠人数时排除，总分沿用原公式，对可用组件权重重新归一化。解释只用成果内嵌模型参数。完整Gitee合成手算为baseline60.83、calibrated63.87。

新平台当前支持Python计算及files后端；MySQL v2预检、详情、导入/保存明确受限，Spark/Hive v2也不承诺支持。计划65–69、评论/社区指标、断点续采、模型重训及同屏跨平台比较均未实施。

## 验证与资源收尾

| 验证层 | 当前结果 |
| --- | --- |
| Python完整回归 | 691 passed / 1 skipped / 2 warnings，退出0；skip为Windows目录symlink条件不可用 |
| 前端与构建 | 77/77、0skip；生产构建、compileall与13条已有CLI help通过 |
| 合成集成与导出 | 六场景采集到双模型/control API/12导出；独立2339断言、0差异、5项机器原因码展示观察 |
| 浏览器 | Edge155.0.4283.45，16项实际交互；1440/390布局、快速切换、迟到响应、取消/重试、同名隔离 |
| 最终Gitee原生 | 02保存/取消/占用失败保留，03同配置无PAT离线重开；实际报告与同一API snapshot逐字节一致 |
| 保护 | 1244项真实.env/config/data/旧dist与两平台各24份合成curated无变化；最终包前后宿主偏好相同 |
| 退出与端口 | source03/04及五轮原生业务父子实际退出0，主要进程0；19271/19274/19275独占绑定后释放 |

证据根为 `build/acceptance/platforms-20261011-01a129b9/` 与 `build/acceptance/gitee-20261011-01a129b9/`。实际CSV19813字节、HTML34328字节；离线HTML禁JS且断网，宽窄布局已审阅。系统打印对话框和逐页PDF打印未验收。最终包前后宿主偏好有独立哈希；早期候选之前没有单独宿主偏好哈希，但全部原生轮次使用隔离profile，此范围限制保留。

初次v1门禁、Windows长路径、manifest断言位置、受限执行及UTF-8/GBK子进程解码失败均保留，没有删测试或弱化断言。后续复验遵循[本地复验流程](../desktop_local_acceptance.md)，使用新ignored空cwd、短basetemp/cache_dir，PYTHONPATH包含仓库src与根，并显式 `PYTHONUTF8=1`。不要从真实数据工作区运行测试或覆盖既有验收轮次。

## 独立提交

| 提交 | 责任与结果 |
| --- | --- |
| `095073c` | 统一身份、规范URL、实例与URL绑定凭据 |
| `5f952d5` | v2标准化、13指标、评分、解释及组件手算 |
| `dd1ec92` | 两平台资源采集、累计分页与来源证据 |
| `cf4ff0e` | 受保护读取、严格导入、任务/CLI与实例门禁 |
| `67a4ace` | 平台UI、身份隔离、CSV/HTML与使用指南 |
| `d239e94` | 初始0.4候选冻结，保留原包与初次原生证据 |
| `695d4a3` | GitLab原生无id资源去重修复，避免错误incomplete |
| `e729fd2` | v2覆盖原因/窗口文案及窄屏离线HTML修复 |
| `1c60525` | 最终0.4.0 clean源码冻结与回归状态 |
| `d2396f3` | 仅同步四份版本元数据至0.5.0，用于独立GitLab包 |

最终验收、交接、索引和根管理记录作为文档主题另行白名单提交；不改写以上构建身份或历史提交。

## 待验收事项与接续顺序

1. 获得用户明确授权的Gitee公开样本及私有样本/PAT；公开结果不自动证明私有授权正确。PAT只在会话设置，不写进计划、脚本、任务、URL或报告。
2. 选择最近完整UTC自然月，每页100、每资源累计20页，使用新run/batch和隔离成果根。先本地预检，登记权限、功能开关、限流及实际页数；达到上限仍记不完整。
3. 抽查原始事件ID、状态、作者日期、Issue完成时间、未来Release过滤，并手算对应月份13指标及可用组件权重。公开和私有分别记录结果与限制。
4. 如发现真实API差异，先增加有实际依据的最小夹具，再限定修复、验证、提交；需要新EXE时从新的clean HEAD构建到全新目录，并重新做涉及行为的原生验收。
5. 更新本平台验收记录与根状态，不把未提供的授权或未测服务器兼容性改成通过；不顺带启动65–69、数据库、集群或模型校准。
