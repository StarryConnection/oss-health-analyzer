# P2 新桌面包交付与动态补验（2026-10-19）

## 目标与基线

用户明确授权：1.新桌面包交付；2.少量动态补验，包含恢复进行中取消、票据过期、P2比较表和导出、本机跨浏览器，以及无参数启动的工作区记忆。基线master `abdf1d7`；之前P2源码/自动/独立审查及空闲取消7项已完成，见[历史验收](../experiments/candidate_p2_acceptance_2026-10-19.md)。

用户既存 `next_iteration_scope.md` dirty逐字节保护，不stash/reset/暂存；真实偏好仅哈希保护，测试使用隔离LOCALAPPDATA/APPDATA。旧EXE、旧前端dist、源数据/签名不动，不读.env/raw/processed/私人标注，不联网采集。证据根`build/acceptance/cp2-delivery-20261019-1754/`，开工保护113项。

## 执行顺序与责任

主代理是主仓库唯一源码/共享记录writer，沿用已确认Luna/max子代理配置。源码仅递增补丁版本0.9.2（Python/npm/package-lock/Windows版本资源），不预设新增业务修复；动态发现缺陷时最小修复、回归、重冻源码并用新目录重建，不覆盖失败轮次。

| 顺序 | 责任/文件与出口 | 验收标准 | 状态 |
| --- | --- | --- | --- |
| 1 | 主代理：版本同步、定向检查并提交；新clean隔离worktree构建 | 不绕过clean检查；全程源码冻结；新dist/build直接子目录；记录源码SHA/0.9.2/build ID/EXE与前端SHA | 已完成：clean ca4d669，0.9.2，EXE SHA44dfbf45…；packaging15/default-full1284+495通过 |
| 2 | 独立浏览器worker：仅写ignored子目录，复用既有QA harness，准备/执行恢复取消与TTL、比较导出、Edge+Chrome | 真实点击、真实后端ticket/校验；时序暂停或缩短TTL须明确仅测试注入，不伪造成功响应/强改DOM；宽窄截图/控制台/CSV/HTML下载与冻结一致，失败项flag语义正确 | 已完成：Edge/Chrome各16组；安全边界暂停+真实expiry时间注入明确，候选/失败presence/冻结下载及离线通过 |
| 3 | 主代理：最终EXE原生检查及无参数工作区记忆 | 实际原生显示/对话框保存或取消；经产品真实选择/保存最近工作区，关闭后无参数新进程恢复隔离工作区，非手写偏好；显式root/环境优先级按必要范围核对；保留真实父子退出码与端口释放 | 已完成真实目录切换、CSV/HTML保存与取消、空argv重开记忆；三轮父/GUI均0/0，四端口释放；原生HTML两浏览器离线通过 |
| 4 | 主代理：集成回归、证据复核、保护与资源释放、交付文档；独立复核按变更需要安排 | 仅报告实际通过范围，浏览器/原生/注入/未验区分；新包用户可定位，原用户dirty与真实偏好不变；限定提交 | 完成：默认全量通过，独立交付复核OK with notes（tzdata记录遗漏已澄清），113项保护/10合成文件不变，全部记录端口释放；见[交付报告](../experiments/candidate_p2_delivery_2026-10-19.md) |

Browser插件未列出，使用现有Playwright；本机Chrome和Edge可用，二者均Chromium，只代表这两产品，不代表Firefox/WebKit跨引擎兼容。子代理不可操作原生窗口或用户浏览器，不读真实凭据/数据。发布测试隔离home/配置/loopback端口，启动前核对归属，收尾只关闭本轮实例。无参数是EXE argv为空（不只省略project-root但仍传其他参数）；使用隔离配置启动，不覆盖用户真实最近工作区。
