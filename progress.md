# 2026-12-13 交稿前复核

完成单月、敏感性、历史基期和快照复核的规则升级及界面披露。正式样本复算见 [2026-12-13 实验](docs/experiments/defense_scoring_2026-12-13.md)。初轮发现 Windows 版本资源、趋势测试替身未随签名更新，修正后全量 2,297 项通过、14 项跳过、2 条依赖弃用警告，前端全量 577 项通过，构建及 Edge 实测通过。版本改为 0.10.2，干净提交后再构建 EXE、核对最终交付文件，结果留存于外层归档/验收记录/defense-20261213。

初始 master ddf485f 工作树和暂存区干净。既有工作树保持不动。校核历史样本与 12 月 7 日的提交清单，另行隔离保存修改前材料。分工为后端与复算、前端与截图、论文前四章及著录、汇报材料。

# 2026-12-02 P0-1 原生验收完成

正常桌面环境运行现有 BAT，首页、运行列表及健康检查均为 HTTP 200。原生窗口完成看板 24 月和 6 月筛选、15 仓五维评分、两仓 12 月对比和 HTML 保存、工作台 15 份运行读回。父子进程退出码均为 0，端口已释放，60 个数据文件和 EXE 哈希复验一致。视图偏好保存提示及现场操作已记入外层操作卡。[验收记录](docs/experiments/defense_p01_native_2026-12-02.md)

# 2026-11-26 分段计划和任务重试

已合入 `3ab4a12` 计划归档与批次、`3d231c9` 分析与任务。首个存档提交页后模拟进程退出，旧任务恢复为 `interrupted`，新任务沿同一计划重放 266 页，复核 25,371 条提交、15 个月指标及 52 个入库包文件。真实 2025-07 补采因 GitHub 域名解析失败待验，固定真实台账仍为 15/20 仓。[复验记录](docs/experiments/github_segmented_analysis_jobs_2026-11-26.md)

# 2026-11-26 固定 SHA 分段采集 CLI

已合入 `f1a1cb5` 分页、`94bce71` 证据消费、`56937ba` 证据生成、`79b2804` CLI。Home Assistant 存档从新命令重放 266 页，25,371 条原文一致、15 个月清洗和指标复算通过。保存的 431 条贡献者快照走独立存档读回复验。固定真实资料台账仍为 15/20 仓，后台任务接线、在线补采及当前 Windows 原生验收待完成。[验收记录](docs/experiments/github_large_repository_backend_2026-11-26.md)

# 2026-11-25 Home Assistant 提交和贡献者快照联合读回

- 隔离候选核对 19,067 条普通提交和 431 条贡献者快照。文件模式应用详情、13 个提交月的临时 MySQL 读回、单独快照分区、ZIP 恢复和重复导入通过。[联合后台复验](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-25-home-assistant-贡献者快照联合复验)
- 13 种错误条件按预期拦截，旧实际分段运行保留原有贡献者覆盖和计数。提交的正式采集入口及数据库模式的应用详情继续对齐。[拒绝与兼容回执](build/acceptance/sc25-1930/negative3/result.json)
- Home Assistant 补齐 2026-09 和 10 的 6,304 条普通提交。15 个月累计 25,371 条，独立核对原始响应和固定 Git 参考，并与 431 条快照再次通过离线批量入口、后台详情、实库和 ZIP 读回。[独立续采复验](build/acceptance/sg25-1459/online-fall/audit-result.json) · [十五个月实库回执](build/acceptance/sc25-1930/fall-mysql/result.json)
- Rust 的 24 个月 Issue 和 PR 搜索清单全部通过独立核对，含 32,558 个身份，与全窗及两个年度分段查询匹配。普通接口原文继续采集。[独立核对回执](build/acceptance/sc25-1930/rust-index/final-check/result.json)

# 2026-11-25 Home Assistant 续采和隔离入库复验

- 两轮使用实际匿名额度，分别复核 3 月和 6 月的重叠页。2026-03 至 08 补齐六个月，新增 10,471 条经独立核验的完整月份提交。13 个完整月合计 19,067 条。[两批归档复验](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-25-home-assistant-两轮续采与分段入库复验)
- 隔离候选验证 202 个普通数据页、13 个月的三层 MySQL 读回及后台归档恢复，含 8 个拒绝条件，206 项回归通过、1 项环境跳过。现行正式采集入口与 Windows 原生仍待对应验证。[候选读取及实库](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-25-home-assistant-两轮续采与分段入库复验)

# 2026-11-25 十五仓后台验收

- Home Assistant 保存并独立核对了 176 个发布网页，与已保存的 1,000 个普通发布标签匹配。两处的 318 个窗口发布及 24 月的版本维护指标一致。[发布证据](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-25-发布可见范围及分段数据入库)
- Home Assistant 新增 2025-12 至 2026-02 的 3,927 条完整普通提交。累计 7 个完整月、8,596 条。另已核对 2026-03 的 1,211 条，保存后半段的续采位置。[提交续采及独立核对](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-25-home-assistant-提交续采与搜索复核)
- Home Assistant 的 24 个月公开搜索分项全部独立核对，22,345 条 Issue 和 37,565 条 PR 与全窗及两段年度总量一致。[逐月搜索核对](build/acceptance/ha25-1353/home-index-final-check/result.json)
- 15 仓重新完成 24 批权重对照，含 300 个可评分仓库月。固定基期回溯独立复算 180 个目标分和 1,800 个子指标。[十五仓复算](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-25-十五仓权重与历史基期复算)
- 使用四个逻辑处理器复测 33,460 条真实记录，清洗、聚合和评分用时 17.812 秒，分月投影及校验用时 165.063 秒，360 个指标月与原结果逐字节一致。[本地计时](docs/experiments/proposal_realistic_storage_capacity_2026-11-23.md#十五仓真实资料本地计时)
- 同一临时 MySQL 完成 15 仓实库复验。核对 75 个原始文件、1,440 个清洗层月资源位置及 360 个指标月。pandas 重复导入保留同一运行，实例已清理。[读回回执](build/acceptance/ha25-1353/mysql-15-readback/result.json)
- 四个逻辑处理器完成 20 仓各 24 月、384,000 条合成资料的本地高负载复验。清洗至分月投影用时 122.358 秒，独立复算 1,920 项核心月度计数一致。[高负载复验](docs/experiments/proposal_realistic_storage_capacity_2026-11-23.md#二十仓高负载合成复验)

# 2026-11-25 Home Assistant 首批普通资料

- 实采并逐页核对五页 431 条公开贡献者快照及 2025 年 8 至 11 月共 4,669 条提交。发布前十页的 318 条窗口记录保留部分覆盖，服务端第 11 页返回 422。[普通资源实测](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-25-home-assistant-普通来源实测)

# 2026-11-24 十五仓台账与受限处理器计时

- pandas 普通 Issue 88 页的完整窗口核验通过，1,726 条身份全匹配索引。重建五类 12,765 条，MySQL 重建五个原始文件，读回 96 个清洗层月分区和 24 个指标月。现为 15 仓、360 月、33,460 条。[十五仓验收](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-24-pandas-完整窗口与整仓读回)
- Home Assistant 公开索引的 2026 年 5 至 10 月完成独立核对，合计 5,921 条 Issue、14,188 条 PR。[身份对照](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-24-home-assistant-公开索引规模)
- 四个逻辑处理器下，176,000 条合成记录的 480 个月完成本地处理和投影，用时 95.483 秒。独立复算 1,920 个指标值一致。[本地处理复验](docs/experiments/proposal_realistic_storage_capacity_2026-11-23.md#四个逻辑处理器的本地复验)
- FastAPI 的真实十月增量在连接复用隔离测试中，从采集到评分及写库用时 22.250 秒。新月及原始资料读回通过，两轮的月指标和得分一致。此前实测耗时 62.218 秒。[月度增量复验](docs/experiments/proposal_monthly_increment_2026-11-23.md#2026-11-24-fastapi-连接复用的实际增量验证)

# 2026-11-24 pandas 续页确认及大仓入库复验

- pandas 两页 200 条重叠记录一致，第 56 页新增 23 条窗口 Issue。原始页链与 716 条窗口 Issue 已独立复核，续采入口为第 55 页。[倒序实采](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-24-pandas-普通-issue-倒序实采)
- 现行程序的 585 MB 合成续采样本在原始分区处失败。隔离候选通过 74 项定向测试、24 个原始及清洗 PR 月和 24 个指标月的临时 MySQL 读回。重复导入一致，临时实例和监听已清理。[容量复验](docs/experiments/proposal_realistic_storage_capacity_2026-11-23.md#2026-11-24-续采来源分区边界与隔离候选)

# 2026-11-24 pandas 部分资料读回与十四仓同月对照

- pandas 的 11,039 条四类窗口记录完成离线重放。临时 MySQL 逐字节重建五份原始文件，读回 96 个清洗层资源月分区、贡献者快照和 24 个指标月；空 Issue 分区保持未知。临时库与回环监听已清理。[三层读回](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-24-pandas-部分资料分层读回)
- pandas 普通 Issue 的 55 页共有 5,500 条原始记录，窗口内 693 条全部匹配索引。已核对 2026 年 1 至 10 月，仍待读取窗口前段。验收台账继续为 14 仓、336 个仓库月及 20,695 条。[倒序实采和续页](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-24-pandas-普通-issue-倒序实采)
- 同月权重对照已扩展到固定 14 仓的全部 24 个月，复核 3,360 个子指标及 4,032 个方案结果。280 个仓库月可评分、56 个保留未知。[权重对照](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-24-十四仓二十四月同月权重对照)

# 2026-11-24 分月索引与提交字段实测

- pandas 的公开 Issue 和 PR 索引完成 48 个分项，月、年与整窗计数一致。1,726 条 Issue 使用现有清洗和统计复算了 96 个指标值。[月度核对](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-24-pandas-的-24-月-issue-与-pr-身份清单)
- pandas 普通 PR 接续复核 200 条重叠记录，窗口 6,580 条和 144 个逐月指标值通过。普通 Issue 的升序前缀以及倒序探针已分开归档，整仓入库待验。Kubernetes 的 48 个索引分项也完成独立验收。[普通 PR 与 Issue 探针](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-24-pandas-普通-pr-跨轮覆盖) · [Kubernetes 月度清单](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-24-kubernetes-月度身份清单)
- 剩余六仓的完整 Git 父链均通过独立核对。259,232 条真实 Git 时间记录通过提交字段和 144 个仓库月的聚合复算。完整五类数据台账保持 14 仓。[提交参考与计时](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-24-大仓-git-提交参考与局部处理)

# 2026-11-24 看板下载与固定提交参考

- `3ba0915` 用当前交付包内的资源完成后台 Chrome 验收。两仓各 24 个月的 CSV、HTML 下载通过，两个报告离线打开并核对月份。390 像素表格可滚动到末列。服务关闭、端口释放，来源摘要一致。[看板与下载回执](docs/experiments/proposal_desktop_candidate_2026-11-20.md#2026-11-24-实际看板和离线报告)
- pandas 的 41 个提交页与独立 Git 父链匹配 4,029 条提交，正式清洗函数复算一致。另复核 16 条目标窗 Release 与 414 条 Contributor 快照，已验五类中的三类，仓库台账保持 14 仓。[固定提交窗口及补采](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-24-pandas-固定提交窗口核对)
- 14 仓固定基期的 168 个目标分及 1,680 个子指标复算通过。106 个目标月有补零标记。[实样本复算](build/acceptance/cp24-1515/trend-14-cohort-extension-r2/result.json)

# 2026-11-24 大仓完整窗口与真实增量计时

- `3ba0915` 按 Issue 与 PR 的创建时间排序复核整页边界。131 项定向、2,198 项后端和 576 项前端自动测试通过，12 项后端按环境条件跳过。独立 Windows 候选构建及包内核对通过。[构建与验证](docs/experiments/proposal_desktop_candidate_2026-11-20.md#3ba0915-分页窗口候选)
- Django 完整 Issue 单轮取得后，与源完整提交及分别连续实采的 PR、贡献者、Release 离线重建。216 个指标、24 月和五类文件实库核对通过。台账增至 14 仓、336 月和 20,695 条。[样本台账](build/acceptance/cr24-0840/ledger-14/result.json)
- FastAPI 从独立 9 月基线实际补 10 月，完整耗时 62.218 秒。本地复算 14 仓清洗、统计及评分用 9.578 秒，另测月度投影 118.079 秒。各临时库已清理。[新月实测](build/acceptance/cr24-0840/mysql-fastapi-adjacent-live/result.json) · [本地批量计时](build/acceptance/cr24-0840/time-real-14/result.json)

# 2026-11-24 十三仓同月对照及前瞻口径

- 用正式敏感性命令和独立复算核对 1,872 项方案结果。130 个仓库月可评分，76 个标记补零；26 个保留未知。[同月汇总](build/acceptance/ia24-0743/weight-comparison-r2/result.json)
- 另行冻结现行提交者时间口径的五仓基期，105 个历史项目月、七个指标，两个相同正式命令的结果一致。完整目标月尚未发生。[冻结报告](build/acceptance/ia24-0743/prospective-committed/result.json)
- Django 21 页提交及 33 页 Issue 从保存归档恢复检查点。正式采集器离线预检指向 Issue 第 34 页。FastAPI 整窗实库写入与单月读取计时已留存，临时容器及端口已释放。[续采预检](build/acceptance/ia24-0743/django-preflight-r2/result.json) · [数据库计时](build/acceptance/ia24-0743/fastapi-month/r2/result.json)
- 刷新匿名额度后实际从 Issue 第 34 页接续，新取并核对 47 个数据页。Django 五类输出 5,904 条，部分覆盖与 24 个月的指标在临时 MySQL 读回一致。数据库容器已移除，端口已释放。完整长窗台账仍为 13 仓。[线上核验](build/acceptance/ia24-0743/django-live-r1-audit/result.json) · [实库核验](build/acceptance/ia24-0743/django-mysql/result.json)

# 2026-11-23 大型原始资源分月修复合入

- 20 仓 24 月、176,000 条及约 1.03 GB 原始文件的合成全流程 117.949 秒。单仓 35,256 条合成 PR 在基线 `9af87a0` 上 `partial_failure`，`2cf8ad5` 修复后分析、分月、MySQL 8.4.11 导入与逐月读回通过。[记录](docs/experiments/proposal_realistic_storage_capacity_2026-11-23.md)
- `2cf8ad5` 已合入 `master`，完整后端回归 2,179 项通过、12 项按环境跳过。已独立构建并交付候选 EXE。Chrome 与 Edge 的后台会话未接通，页面显示、导出和原生保存及重开待验。[验收范围](docs/experiments/proposal_realistic_storage_capacity_2026-11-23.md#验收范围)
- FastAPI 的公开 24 月提交收齐，30 页、2,947 条经独立复算与存档一致。其余资源待接续。LLVM 的目标窗实抽 100 条 PR，原始 JSONL 平均每条 18,444.81 字节。[实采与尺寸](docs/experiments/proposal_realistic_storage_capacity_2026-11-23.md#在线实采及原行尺寸)

# 2026-11-23 匿名额度刷新及十二仓回溯

- Flask、`requests` 和 `jq` 的最新 24 月运行均成功。四份本轮成果的保存响应、96 个仓库月、864 个基础值与实库 20 份原始文件均核对。临时库已移除，端口可重新绑定。[接续复算](build/acceptance/rs23-1550/counts-jq-tail/result.json) · [读回](build/acceptance/rs23-1550/mysql-final-latest/result.json)
- 台账计入每仓最新适用的一份，合计 12 仓、288 个月、8,459 条。1,440 个子指标和 144 个分数复算通过。论文草稿更新了实际样本、补零和相邻月可比性。[台账](build/acceptance/rs23-1550/ledger-final/result.json) · [论文支撑](docs/thesis/experiment_chapter_draft.md#修订稿实验结果)

# 2026-11-23 公开 GitHub 规模试验与十仓读回

- 同窗新增 HTTPX，13 次公开请求成功，原文筛选、24 个月和 216 个独立指标值一致。Flask 的首次请求保留了已完成的提交与 Issue 证据。[采集与复算](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#新增在线结果)
- 20 仓批量配置的离线预检成功。实库统一核对现有 10 仓、240 月、50 份原始文件，10 次重复导入保持同一结果。170 个输入的摘要一致，临时容器移除且端口释放。[20 仓配置](config/repositories.proposal-scale.json) · [实库回执](build/acceptance/rs23-1550/mysql-10-repo/result.json)
- 9 仓固定基期回溯验证每维两个指标的归一化、等权及 AHP 合成。108 个目标分、1,080 个子指标复算一致，85 个目标分标记了补零。真实整体规模、当前包原生操作和独立人评继续验收。[回溯结果](build/acceptance/rs23-1550/trend-nine-final/result.json)

# 2026-11-23 完整空月和五仓真实扩样

- `860ab83` 生成有完整证据的空月，`763da05` 为资源复用保留日期筛选证据。真实归档仓在新采集中正确生成 24 个零值月，复用后的 `sd` 也补齐了窗首月份。[复验](docs/experiments/proposal_monthly_increment_2026-11-23.md#低活动仓库与完整空月复验)
- 真实五仓共 120 个仓库月及 1,275 行原始记录，独立复算 1,080 个值后完成 MySQL 读回。原先无指标行的旧成果同库存放，保持缺行状态。[实库回执](build/acceptance/ws23/mysql2/result.json)
- 相同基期采用发布次数时，边界相同的 60 个综合分为空；距最近发布天数对照得到 60 个分数，其中 12 个标注了该指标补零。[版本指标对照](build/acceptance/ws23/release-recency/result.json)
- 后端 2,176 项通过、12 项按环境跳过，前端 574 项通过。新 Windows 候选从 `763da05` 构建并完成后台浏览器复验。原生、独立人评与真实总规模待继续。[Windows 与回归](docs/experiments/proposal_desktop_candidate_2026-11-20.md#763da05-完整空月候选)

# 2026-11-23 普通 GitHub 提交时间对齐

- `6472592` 为活跃贡献者数补齐五维批次、历史基期和多仓趋势的时间口径门禁。同口径旧快照按原摘要重开。[首轮回归](build/acceptance/ct23/contributor/verified.txt)
- `5121ef9` 修正了普通公开 GitHub 的采集、清洗和归月。`fzf` 的单月与 24 月重放逐条一致。实时采集两种窗口的 9 月也一致。`ripgrep` 实时 24 月重采确认 254 条，补回旧版漏计的 21 条。[提交归月复验](docs/experiments/proposal_monthly_increment_2026-11-23.md#普通-github-提交时间复验)
- 三份新结果和一份旧成果在临时 MySQL 同库读回。三份新成果 ZIP 恢复后逐字节一致。Windows 候选的包内网页通过后台 Chrome 比较与导出门禁。原生保存、实际重开和完整中断恢复待验。[实库回执](build/acceptance/ct23/mysql-final/result.json) · [Windows 构建及浏览器](docs/experiments/proposal_desktop_candidate_2026-11-20.md#5121ef9-提交时间口径候选)
- 后端完整回归 2,172 项通过、12 项按环境跳过，前端 574 项通过。本地分支纳入核验后的两个后续提交。Windows 候选从 `5121ef9` 构建，测试提交 `fa25821` 保持同一生产源码。[后端](build/acceptance/ct23/full5.txt) · [前端](build/acceptance/ct23/frontend-pack.txt)

# 2026-11-23 月度增量与长窗补样

- `ripgrep`、`fzf` 先真实取得 9 月资料再追加 10 月，MySQL 4 个仓库月、五类原始字节、两次重复导入和旧月稳定核对通过。20 仓合成两轮各增 20 月，历史 480 月保持一致。各阶段用时的合计分别为 46.820、50.315 秒。[实测记录](docs/experiments/proposal_monthly_increment_2026-11-23.md)
- `jqlang/jq` 完成与前两仓一致的 24 月补样，新增 964 个真实原始行，24 个月本地及 MySQL 逐项核对。三个较活跃仓库的长窗共 4,090 条及 72 个仓库月。[长窗补样](docs/experiments/proposal_monthly_increment_2026-11-23.md#第三个公开仓库的长窗补样)

# 2026-11-22 合并月、逐月趋势与真实规模

- 新增 `ripgrep`、`fzf` 两仓各 24 月真实长窗。3,126 条原始记录经 49 次公开请求获得，采集 125.586 秒。48 月本地核对及 MySQL 读回通过，两仓各五类原始字节可重建，重复导入与旧月稳定性通过。两仓固定基期得 24 个目标分，12 个同月批次权重对照完成。[双仓后台实测](docs/experiments/proposal_public_long_window_2026-11-22.md)
- `58dbeee` 修复同仓评论分页，`571bcc3` 修复可验证的关闭时间差异。`sharkdp/hexyl` 单月经 18 次公开匿名请求取得完整事件和评论证据，四项原值的正式链路和独立复算一致，ZIP、MySQL、后台 Chrome 的宽窄屏和 HTML 均通过。新 Windows 候选从干净 `571bcc3` 构建，包内内容校验通过。[真实复验](docs/experiments/proposal_issue_cohorts_2026-11-20.md#公开-github-仓库实测) · [候选包](docs/experiments/proposal_desktop_candidate_2026-11-20.md#571bcc3-issue-关闭时间核对候选)
- `571bcc3` 独立干净源码的后端完整回归 2,159 项通过、12 项跳过，前端 573 项通过，均退出 `0`。已有两份计划、一份测试文件及旧 EXE 核对原哈希。[后端结果](build/acceptance/it22/f2/results.log) · [前端结果](build/acceptance/it22/ui2-test.log)
- 2026-11-22 下午，`9dfc97c` 的独立 Windows 窗口实际导入三个月快照并显示趋势图，原快照身份及 15 个资料文件核验通过，两个进程退出 `0` 且端口释放。其余工作按用户选择转为后台，原生保存、重启重开继续待验。[原生回执](docs/experiments/proposal_desktop_candidate_2026-11-20.md#原生窗口与逐月快照导入)
- 五仓的 109 个真实项目月复算了提交与发布的六项指标，654 个值一致。旧观测的提交覆盖缺口仍保留未知。[逐项回执](docs/experiments/proposal_real_cohort_pilot_2026-11-21.md#五仓提交与发布指标复算)
- `hyperfine` 的公开合并月验证完成。10 月可见 77 条，平均 60.194887 天；创建窗口指标 60 条。完成真实采集、MySQL 原值读回、ZIP 迁移与 Edge 保存和导出。[采集及复验](docs/experiments/proposal_real_cohort_pilot_2026-11-21.md#按-utc-合并月复验公开-pr)
- 正式逐月入口通过三仓实际成果复算，Edge 用 `hyperfine` 三个月通过来源选择、缺失显示、快照重开及实际 HTML 下载。缺任一来源时按保存结果展示并停用导出。候选 `9dfc97c` 包内网页在同源后端再次通过。[逐月验收](docs/experiments/proposal_real_cohort_pilot_2026-11-21.md#三仓跨运行逐月趋势) · [候选](docs/experiments/proposal_desktop_candidate_2026-11-20.md#9dfc97c-逐月趋势候选)
- 五仓真实 21–22 月历史首次实库导入耗时 56.575 秒。三仓分别在两个目标月并发追加并成功读回，耗时 18.233 秒和 7.106 秒。11 个已有真实运行离线重放成功。[复验](docs/experiments/proposal_real_cohort_pilot_2026-11-21.md#五仓历史与两轮真实增量)
- 候选 `9dfc97c` 完整后端回归 2,152 项通过，12 项按平台或权限跳过。前端 573 项通过。Windows 原生操作与独立人评待验。[完整结果](build/acceptance/pm22/full2/results.log)

# 2026-11-17：GitHub 部分页续传合成链路

- 显式 v2 生产、页证据、规范化、月指标与资料库链路已在合成数据下联通；五资源均 incomplete，指标保留 null。资料库原只允许 Gitee/GitLab v2，新增有严格部分页来源与五资源门禁的 GitHub v2 支持，备份恢复保留摘要与未知值。
- 专项 94 passed，大小写新断言 4 passed；下游与备份联合 149 passed/2 warnings。旧流程默认权限失败、授权后路径过长均在短隔离路径处理，最终 109 passed/1 skip；[完整记录](docs/experiments/github_page_resume_v2_2026-11-17.md)。
- 合成本地实际 API、桌面与 390px 浏览器截图已验证部分覆盖/未知值；真实 GitHub、原生 EXE 与普通任务入口尚未验证。多项目趋势另已提交 `3758ef1`。

# 2026-11-16：前序计划核对及来源候选续接

- 开题对齐计划未完成，不启动下一阶段计划。基线 `2066e02`；本轮前后两份用户未提交计划哈希一致。
- 活跃天数新隔离候选对 manifest 和五类资源使用缓存字节并在捕获后、发布前复核，主代理隔离复验 47 passed/1 symlink 权限 skip。安全审查指出逐文件复核后到发布仍存在并发更改窗口、测试未覆盖该窗口；不能称原子快照或认证来源，未接正式产品。
- 五维合成内存探针：20 项目单月一批复跑中位数 0.617 ms，20 项目各 24 月顺序计算复跑中位数 38.161 ms；首轮曾测旧 candidate-v1，后补五维并分别保存，不代表真实数据、IO、页面或端到端。记录见[验收说明](docs/experiments/proposal_snapshot_scale_2026-11-16.md)。

# 2026-11-15：活跃天数资源边界续接

- 基线 `23dcd53`。在新隔离目录为 manifest 和全部资源加大小限制，三份输出大小超限在创建暂存目录前拒绝，写出后三份文件有界读回比对；合成复验 34 passed。首次夹具限制错误 29 passed/1 failed，后修正；[记录](docs/experiments/proposal_active_days_resource_limits_2026-11-15.md)。
- 静态审查确认输出超限不再创建 stage；其他故障与并发失败仍保留 stage。来源身份认证、同一批跨文件快照与导入/备份契约未完成。五维评分相关源码只读审查未发现证据充分的功能问题；不将审查当成完整验证。本轮没有修改正式源码。

# 2026-11-15：恢复修订版开题对齐

- 起点 `8d0d161`，两份既有未提交计划保留；依据修订稿和现有实现完成[逐项指标与来源对照](docs/proposal_metric_inventory.md)，标出 Issue 创建队列限制及缺口。
- 固定基期趋势风险计算仅扫描最近三月；1200 月合成结果逐月与原完整前缀对照，主代理隔离复验 32 passed。实施代理两次测试未按规定使用隔离 cwd 和产物位置，首次因导入路径错误 31 passed/1 failed，目录保留；[记录](docs/experiments/proposal_trend_risk_scan_2026-11-15.md)。产品源码提交 `f2693f7`，旧 EXE 不包含。
- 活跃开发天数在新隔离目录加固 Windows 并发目标不覆盖、提交及成果大小读取边界；主代理隔离复验 24 passed。独立审查发现其他输入无界、失败留下 stage、来源认证及路径并发仍待解决；[记录和候选哈希](docs/experiments/proposal_active_days_hardening_2026-11-15.md)。未接入正式程序或真实数据链路。

# 2026-11-07：趋势提示与续传溯源续接

- 从 `bcd4cc1` 继续实施剩余计划；安排趋势指标观察提示、页检查点逐页来源时间方案和 MySQL 分层现状核查。各项仅使用合成夹具，旧用户计划和真实资料不动；须分别记录基础能力与正式集成状态。
- 趋势页面新增同期指标观察提示，仅比较连续、质量一致且原始观测的数值；安全整数范围外计数拒绝精确判断，明确不推断因果。前端完整 534 passed，隔离合成 App→实际本地 API 宽窄屏验收完成并复核截图，详见[记录](docs/experiments/proposal_observed_changes_2026-11-07.md)。
- 新增页检查点 v4，可保留逐页声明的首次观察时间/原始运行身份并在复制中断时失败关闭；独立审查发现中断和空源复制问题后已补保护。新旧检查点及页流回归 103 passed／2 symlink skip。仅属独立原语，尚未接采集器及下游，见[记录](docs/experiments/github_page_checkpoint_v4_2026-11-07.md)。

# 2026-11-07：固定基期趋势接入

- 基线 `e49501d`，保护两份既存计划及真实数据。固定基期趋势接入受保护单运行成果 API 与比较页面：最多24个月、每月完整覆盖、来源指纹复核、探索阈值可调、逐指标与风险状态可见。基期来源及截止仅为用户声明，不能据此声称无未来数据泄漏。
- 独立审查指出逐月重复读取性能及前端响应一致性不足，已优化为一次读取加复读并加强校验。浏览器初次实测发现 Vue 数字输入类型被误拒绝，修复并添加回归；质量不一致时折线原先仍连线，已改为断线且保留数据点。完整 App→本地 API 隔离三月合成复验及限制见[验收记录](docs/experiments/proposal_fixed_trend_e2e_2026-11-07.md)。

# 2026-11-06：多指标与趋势继续对齐

- 从 `c4ec0e7` 继续，用户明确每维内指标等权平均、趋势采用固定历史基期和可调整探索性阈值。后端/前端分别负责多指标产品链，独立核对基于处理结果的活跃开发天数；保护真实数据和两份既存计划。缺失补零默认计入总分的既有选择保持。
- 活跃天数候选虽然通过合成示例，但独立审查发现提交数空值可被当零、路径与计算快照未受保护、processed 内容无法证明与 curated 同源；候选已移入隔离目录，未接入产品，待建立可信来源契约。
- 五维多指标独立归一化、维内等权及敏感性兼容已实现并接入页面；合成 App→本地 API 联调、桌面/390px 视觉复验通过，旧单指标请求 API 通过。相关联合回归 117 passed／1 symlink skip，前端完整 521 passed；具体失败和范围见[验收记录](docs/experiments/proposal_multimetric_2026-11-06.md)。
- 固定历史基期多月趋势提供独立命令，要求声明先于观察期的基期及固定边界；指标质量变更会阻断趋势比较和低分风险判断。历史样本真实性未认证，尚未接成果库或页面，见[说明](docs/proposal_fixed_trend.md)。
- raw 月分区安全探针记录在 `build/acceptance/raw-security-probe-20261106-a/`：当前 Windows Python 路径 API 不支持所需的 dir_fd/O_NOFOLLOW，硬链接和符号链接创建受权限阻止，不能据此证明并发替换安全；须先完成句柄式安全方案及故障验证。
- 正在将固定基期趋势接入受保护资料库及独立页面：每月需完整覆盖、同源摘要一致，基期时间与来源仍只能作为用户声明，不称无未来泄漏已验证。

# 2026-11-06：剩余差距规划与续接

- 用户要求列出全部未对齐项并开始完善。起点 `c0a7694`，两份既有用户计划保持原状；以修订稿和代码/历史证据为依据新增剩余差距计划。独立只读核对评分趋势、采集存储和研究证据，区分必需项、条件扩展及估算。安排正式采集单资源安全续采和完整页面到实际本地 API 的合成联调；不使用真实凭据或数据。
- 五维完整 App 到真实本地 API 的隔离合成联调已执行，双项目 200，401/409/400 边界与 390px 布局已核；一次可选成果 404 和 SIGTERM/null 退出如实保留。主代理复核截图；原生切换和真实数据未验收。详见[联调记录](docs/experiments/proposal_batch_e2e_2026-11-06.md)。
- 用户确认补零默认允许参与综合分并明确标记；页面默认改为允许但仍可切换，API 与命令维持显式参数，旧成果不重算。
- raw 分月候选独立审查发现来源身份不足、校验后重新读取及路径/链接并发替换可造成不可信读取或外部写入；暂停交付，源码候选保留在 `build/acceptance/raw-month-candidate-20261106-a/`，产品源码已恢复为本轮改动前状态。候选的合成测试通过不能覆盖上述缺陷。
- 公开匿名 commits 续采候选经合成测试与独立审查，发现旧页回放缺少原始获取时间及下游持续溯源，可能被当成新采集资源普通复用；候选未完成修复、不纳入产品，已保存 `build/acceptance/public-commit-resume-candidate-20261106-a/` 并还原产品源码。补零默认允许及手动不允许两种行为已在完整 App→真实本地 API 的隔离合成环境复验，见联调记录。
- 新增开题五维 AHP、等权及逐维 ±0.05 的 12 方案敏感性命令；合成示例 5 项目、联合回归 49 passed／1 符号链接 skip，统一命令旧回归另 50 passed。按独立审查补充畸形输入拒绝、逐项和本批边界重算及输入摘要；少项目历史基期无法独立认证。首轮因未创建测试临时父目录导致 16 项 setup error，纠正后通过，见[记录](docs/experiments/proposal_weight_sensitivity_2026-11-06.md)。

# 2026-11-06：五维探索批次接入

- 基于已明确选择的当前资料库运行，新增受保护单月探索评分接口与比较页面；指标、方向、补零策略和必要历史基期均显式输入，保留旧模型和历史成果。后端合成回归 71 passed／1 skip，前端定向 56 passed、独立目录构建通过；组件以合成评分固定响应完成宽窄屏及取消等交互检查，主代理复核截图。初次权限、脚本预期和视觉问题均保留并记录；不宣称真实端到端或新 EXE 已验收。详见[局部验收记录](docs/experiments/proposal_batch_ui_2026-11-06.md)。

# 2026-11-06：继续修订版开题对齐

- 用户要求继续。起点 master/7a0765e；两份既存用户计划仍保持原状。未收到缺失填零是否进入总分的答复，本轮不选择默认。
- 分配独立负责范围：页检查点消费/终止契约、本地分区显式命令、用户指定指标的 curated 桥接；主代理负责整体契约、集成、复验与记录，不使用真实数据或联网。
- 首次桥接定向测试误使用宿主 pytest 默认临时目录，15 项均在 fixture 创建时因临时目录权限而 setup error，未执行测试；改用本轮验收目录内全新 basetemp 重跑，保留失败事实。
- 页检查点 v3 定向在本轮隔离目录获得50通过／1符号链接skip／1失败；失败为硬链接用例的 os.link 在创建合成硬链接时被 Windows 拒绝访问，原测试未弱化。后续单独核对该环境权限。
- 对硬链接保护单用例申请扩大权限，仅在本轮验收目录运行，1 passed；与默认环境的原始失败分别记录。未访问网络或真实数据。
- 一次合并定向测试在仍有代理编辑相关源码时启动，输出至92%出现1项失败后长时间无进展，主代理中断；该次没有完整失败栈和稳定源码快照，不作为通过或最终测试结果。独立审查同期发现分页 Link 未识别会误认耗尽、分区伪空索引及数值溢出，已分配修复并将在代码稳定后分组重验。
- 新增 curated 成果显式桥接和统一 `proposal-score` 命令，调用者选择项目、每维指标、月份和补零策略；数据覆盖、身份、读取前后来源及摘要检查保留。合成测试与评分相关回归 **53通过/1环境skip**，旧统一 CLI **50通过**，未使用真实数据。
- 新增四类趋势计算，阈值和可比性由调用者显式提供；独立审查发现浮点阈值边界，已按输入最短十进制表示动态精度比较并新增回归。该规则尚未接入正式界面或自动分析。
- 本地分月投影新增显式命令，补齐索引结构/记录数/溢出边界；隔离 **15通过/1 junction环境skip**。原始事件、MySQL、实际用户数据及规模性能尚未覆盖。
- 页流增加严格 Link 分页关系检查，v3 检查点记录消费前缀及终止并复用不可变页文件；页流及旧采集 **62通过**，检查点默认环境 **50通过/1 symlink skip/1硬链接未选**。旧资源复用/任务/检查点独立授权环境 **79通过/1 skip/2既有弃用警告**；含硬链接测试。当前仍未接入采集器及处理主体认证、输出联合提交或远端分页漂移。
- 旧任务受保护接口单例在默认环境单独运行挂起并中断；在隔离授权环境单独重跑 **1通过/2既有警告**。不将被中断的合并测试记为通过。

# 2026-11-05：按修订版开题开始完善

- 基线 master/280cdf4；保留两份既存用户计划、20个已有工作树、历史数据和旧包。新增实施计划 docs/plans/proposal_alignment_2026-11-05.md。
- 只读核对评分及采集存储边界，确认现有单仓三维评分、完整资源复用与 MySQL 聚合查询不足以证明开题五维批次评分、逐页续采及分层月分区。
- 已安排前端代理独占新雷达组件，输入必须是开题五维实际分数；当前不得将旧三维映射为五维。
- 计划文件新增时曾因误判 findings.md 首行导致补丁整体未应用，已读取实际首行并重试；无部分写入。
- 用户确认采用开题判断矩阵重新计算的五维权重。新增 proposal_ahp.py 复算矩阵及一致性；proposal_normalization.py 实现显式提供边界的单指标补零、IQR 截断、对数及正／逆向归一化并保留数据质量；定向测试4项通过。均未接入实际评分或用户界面。
- proposal_health.py 实现接收五个显式维度分数后的加权与分级，缺失填零是否准许总分由调用者显式选择；累计10项评分基础测试通过。用户对是否允许缺失填零结果进入总分的选择尚待回复，未将任一选项设为产品默认。
- 前端五维雷达独立组件使用合成数据通过桌面/390px、空值与0、resize和控制台检查；独立代理修复窄屏轴名截断，主代理复核截图。尚未接真实五维结果或原生EXE。
- 资源级复用不是页级续采，检查点基础和本地月度投影为隔离组件，正在审查路径、凭据和失败保护；均未接现有管线，不称开题相应项完成。
- 增加显式批次 IQR、5 个及以上项目的批内边界、小于 5 项目须提供独立历史值的 5%／95% 边界、五维加权与三个月高风险判定。历史样本须由调用方明确提供，缺失时不臆造；分位采用线性插值并记录补零项目，真实指标选择与产品接入尚未完成。
- 独立评分审查指出极值溢出与不可用原因丢失，已修复并加回归；检查点审查发现HTTP及页码跳跃问题，已由负责代理修复并合成测试。旧邻近采集／资源复用回归46项通过、2项第三方弃用警告；不视为本轮完整回归。
- 评分批次要求相同 batch_id、月份和项目集合，历史基期显式标识并记录处理后样本摘要；补零参与当前批 IQR 的维度及项目明确列出。历史样本的真实来源和调用者提供的身份尚未校验，不能称正式模型已可追溯或已有真实效度。
- 分区模块现以资源内复用句柄，并验证逐文件行数与 SHA，损坏和未登记文件不会冒充空数据；Windows junction合成检查通过。页检查点按独立页文件与原子索引保存，孤儿页保留；实际采集接线、稳定身份、分页漂移和20万事件性能仍待解决。
- 新模块一次联合验收58通过/1权限skip（随后有评分元数据命名调整，需最终复验）；雷达窄屏和桌面独立截图由主代理复核。测试误在仓库根生成的 .vite 缓存已确认属于本轮并清理，旧用户文件未动。
- 评分批次现在提供独立只读 JSON 命令与虚构样例；样例开关不是产品默认。正式结果须解决指标选择、可靠历史基期、缺失值决策及接线。
- 分区复查进一步修复截断源、非法月份、跨48月文件句柄、校验期间瞬时切换源等问题；用来源摘要和实际逐行校验保护结果。源路径并发替换、最终检查到索引发布窗口、单分区内存及真实规模仍有限制。
- 页检查点以完整页 `fetched` 计数且无索引有孤儿页时拒绝当空；现有采集器页中可能提前停止，尚需 `consumed`／终止信息和认证主体验证后才能安全接线。远程页漂移仍不能证明无遗漏。
- 最终本轮新模块定向67通过／1 symlink权限skip，日志 targeted-tests-r3.log；独立五维雷达浏览器合成验收通过，未运行完整套件、真实联网或原生EXE。用户尚未选择缺失填零对总分的处理。

# 2026-10-24：0.10.1数值修复包限定交付完成

已按批准计划默认D0–D4推进，Q1/P1/R1未选。69da7a2四版本同步后从新clean树构建，最终包SHA4d384947…、build plan61-20261024T100923Z-0ac51432；D0–D3限定门槛已核验，D4独立最终证据复核OK with notes / No issues found，限定交付收口。定向80、默认Python1570/6skip与前端515；冻结F全量1570/6skip/2warnings，六文档90月模型兼容。独立浏览器/普通candidate补验及最终包原生保存/双取消/占用保护、ZIP往返、A/B切换、空argv同偏好重开完成，5轮父/GUI0/0、7端口释放。184保护不变，24项禁读排除；旧用户计划/worktree/包保留。401位输入前端拒绝是明确可表示性限制，不称任意大数GUI支持或真实效度提高。[本轮验收](docs/experiments/optimization_delivery_2026-10-24.md)。

# 历史：2026-10-24：模型数值边界修复完成

基线9ed4aa3，208保护文件不变。Luna/max两条只读核查已回收，父代理8种合成探针复现，原日志保留；不把审查当动态测试。已按既有公式修复：零可用权重null、subnormal权重先归一化、计数先封顶/安全比值、非法浮点统一HealthError、候选大PR内部有理数重建及非法merged>closed提前拒绝。新47项回归先红灯25失败/19通过；定向98通过，含API大PR文档/解释和CLI可控错误。30个已准公开月×三模型六文档/90月模型记录严格校验与除生成时间外全字段重建相同，208保护不变。4e18ce6实现；全量1570通过/6既有symlink权限skip/2第三方warnings，120.82秒；compile/health与验证CLI help通过。独立修复复查e8c593d8为OK with notes / No issues found（只读未复跑测试）。208保护不变，限定源码交付；不调AI赢家/默认权重、不重评或修改上轮票据、不更换EXE。[本轮结果](docs/experiments/model_numerical_hardening_2026-10-24.md)。详见[本轮范围](docs/plans/model_numerical_hardening.md)。

# 历史：2026-10-24：AI-only A1–A5限定交付完成

启动基线master/832d8cb，暂存空；用户两旧计划和19历史worktree不动。证据根ai-reference-20261024-015447-cdf181，148保护项不变。7e12819实现后先冻结24匿名卡/规则，再三份Luna/max fresh实际评审：72原票、65合法/7历史引用错无效，14三票一致+6多数、4unknown；AI类别9/5/6/0。未重评/改票，正式核验仍65AI/0真人/0真人共识。对照与原始8输出独立副本重放同字节、算术核对通过。

A5首独立审查ed8a42af发现P1原票摘要未强制比对、P2实际会话/输入边界核验不足，主代理确认并只补验收门禁。保存原票/旧runs及r1；votes-v2增加原实际单用户消息和运行元数据投影，严格匹配冻结任务+仅输出路由包装，未复制思考内容。原始hash完全不变，r2同20/4与65/7。97新增定向通过；最终源码全量1523通过/6既有symlink权限skip/2第三方warnings（118.78秒），compile/help通过。c33e782修复后，同一独立审查者0b9d0a49复查OK with notes / No issues found，原P1/P2关闭。最终8文件物理副本重放逐字节相同，多数/分层指标独立算术核对相符；148保护项不变，原票与r1不动，临时agent已清理。完成限定交付；不修改旧模型/正式源码或打新包。[结果、限制与命令](docs/experiments/ai_reference_2026-10-24.md)。

# 2026-10-21：M6限定工程交付完成，研究质量仍不足

- M6独立首审2P1/1P2全部修复：参考材料绑定M3身份/字节、试采后代链接边界、全后处理软预算。0177f1d/e82b00f及54定向、实际副本四CSV同字节/24pending通过；独立复查5b146114放行，无剩余问题。
- 全量Python1426通过/6symlink权限skip，Node515；长视觉workflow超时未算通过，发现baseline展开390px溢出，39df5c7最小CSS修复。独立短补验de3c9fd3真实12通过/5图已看，主代理复核；注入500撤销后真实行恢复，不把先前过早取值误判产品失败。
- 最终clean39df的0.10.0包SHA2e3be343…，实际CSV/HTML保存/双取消/同源重开相同规则和范围、精确资产通过，两轮父/GUI均0/0。100+38保护SHA与60份聚合副本一致，31170/37579/37580/63333/63334/63450/63451独占bind释放，未触用户旧计划/真实偏好/旧包。后续文档提交不重写包身份。
- 月分/预警真实效果仍未验证：0真人、家族/验证独立性不足，无正式揭盲、不推candidate-v2；仅限定软件交付完成。[最终身份与限制](docs/experiments/model_quality_2026-10-19.md)。

# 2026-10-21：M5限定产品闭环完成

- 新files只读诊断API、冻结证据/CSV/HTML与界面评分未验证说明；不改默认评分、不推candidate-v2。补齐evaluator平台校验依赖（16项），拒绝旧冻结，不覆盖M4原报告。
- API/依赖18通过、前端515通过、独立目录Vite构建成功。Browser插件缺席，CLI版本查询断言失败后复用既有Playwright SDK/Edge；主代理桌面/390窄屏、深色、冻结下载、切仓和迟到响应实测通过。5条贡献扩展404为明确缺失；无非预期错误。首轮夹具/探针/URL与深色CSS、旧index模板失败均保留，最终精确资产验收通过。
- 独立M3之后review仍受Luna/max额度限制；M6全量、clean包与原生待完成，不将软件通过称为真实效果改善。[证据及限制](docs/experiments/model_quality_2026-10-19.md)。

# 2026-10-21：M4诊断完成，评分选参/正式验证按证据不足停止

- 2个开发仓24评价月完整，真人参考0/家族未审；9+6组仅描述性敏感性，1.093秒，insufficient/not_assessed，无参数选择或正式揭盲。无代理目标事件，不能宣传提前预警；旧100+新增38唯一文件SHA不变，32项定向通过。
- 进入M5只交付证据说明/未验证规则诊断，不改默认评分、不接v2。M3之后独立review受子代理额度限制，仍是明确未完成项。[诊断与停止证据](docs/experiments/model_quality_2026-10-19.md)。

# 2026-10-19：M3两仓公开试采与盲评材料完成

- Flask/FastAPI各15月新公开数据采集到三模型全链路成功，188.157秒；原100保护项不变，新38个唯一数据/scope文件已冻结SHA。其余10仓未启动，不合池比较旧28月与新30月。
- 两份盲评表各144行、官方参考24条pending，真人栏全空。worker与reviewer额度失败；保留9126962及部分patch，主代理接管完成滚动历史/元信息盲化并18项验证通过。M3独立审查不算通过；M4将按无真人/验证数据不足路径处理，不造标签/效果。[实施证据](docs/experiments/model_quality_2026-10-19.md)。

# 2026-10-19：M2预警研究seam通过，整体仍进行中

- 3f03ccd新增冻结历史基期的活动下降诊断与代理事件回放，未改旧分数/配置、未接产品。独立首审1P1/4P2修复并补用例，Luna/max只读复查OK with notes；最终定向80 passed/1符号链接权限环境skip，2.42秒，不代替全量或真实效果。
- 12cbc21补研究driver祖先链接边界；保护100项全同。研究评估器已限定集成389a535，主代理修复参数、选参、完整身份scope/快照绑定等审查问题至b9d1797；扩大定向117通过/1环境skip，提交后事务/身份32通过/1skip。第三轮有界复查OK with notes、无剩余P1/P2，M2实现已冻结，进入M3；模型真实效果仍未验证。[当前记录](docs/experiments/model_quality_2026-10-19.md)。

# 2026-10-19：模型质量优化M1完成

- 批准计划已进入实施。保护100文件SHA与用户两份既存计划；独立24聚合副本复核旧6运行/28月：24月source未知，1月权重不足，仅3月可评分，无真人参考。
- 12名单仓公开元数据核对通过（非fork/Python），维护者家族/调参暴露尚未证明；研究协议、量表、时间分界和预算签名冻结。
- 定向4 passed/exit0；外层venv缺dotenv的首失败保留，改用已有全局Python。未补采活动/调参/产品接入，M2起待执行。[实施证据](docs/experiments/model_quality_2026-10-19.md)。以下保留历史。

# 2026-10-19：P2新包交付及动态补验完成

- 版本提交ca4d669同步0.9.2；主树用户dirty保留，从独立clean build/cp2w运行原打包脚本，产物复制到新dist/windows-candidate-p2-20261019-ca4d669-01。PE/源码/sidecar/EXE及实际服务JS/CSS身份一致，SHA44dfbf45…；默认全量Python1284/5环境skip、前端495/0skip。
- 独立Luna/max浏览器Edge/Chrome各16组通过：安全边界暂停后真实恢复取消，首运行保留/当前取消/后续未处理；真实preview expiry时间置过去后UI确认拒绝，重选可用；比较分项/失败presence/冻结CSV/HTML真下载及离线、1440/390均验。原生文件选择边界模拟明确，不混作桌面；41个ERR_ABORTED/6条404或503均已分类，不写“无请求错误”。
- 主代理新EXE真实原生目录切换生成隔离偏好、CSV/HTML系统保存及取消、随后完全argv=[]启动恢复2合成运行；三轮bootloader/GUI持OS句柄自然0/0，原生HTML两浏览器离线0外部请求。
- 独立交付证据审查OK with notes；tzdata在构建日志但未进warn-file清单，补证据澄清而非篡改原manifest。113保护项、10合成文件不变，所有8个浏览器历史/最终端口及4个原生端口复核释放。用户既存勾选不暂存、不提交。[完整交付与限制](docs/experiments/candidate_p2_delivery_2026-10-19.md)。以下保留历史。

# 2026-10-19：四项P2修复与源码验收完成

- 比较候选分项明细从已验证解释提取，页面/冻结CSV/HTML保留权重贡献；presence按每运行可信flag区分，成功项flag矛盾也拒绝；旧报告真实/合成计数纠错；归档取消门禁改明确布尔并补正式10状态渲染回归。
- 五个独立业务/纠错提交止于`a1856ff`；Luna/max完整差异审查首个P2发现已修并复查OK。最终默认全量Python1284/5环境skip、npm495/0skip，其余阶段exit0。
- 独立Edge浏览器P2-4七项通过：真实ticket预览/点击取消/失效与重复取消、queued门禁及刷新、1440/390截图实际审阅。仅文件选择边界模拟，不算原生；恢复中取消/TTL过期只自动覆盖。服务exit0，主代理复核9014独占释放。
- 保护109项未变，另2项为授权修复的报告/组件；无非预期变化。用户既存dirty逐字节不变。未打新EXE、未原生/联网/校准，旧包不含P2修复。[验收与失败历史](docs/experiments/candidate_p2_acceptance_2026-10-19.md)。以下保留历史。

# 2026-10-19：三项P1专项通过（非整体通过）

- 数值/签名材料/实际内嵌参数三项P1完成；完整差异独立审查发现空窗口HTML漏模型材料，6fe2660修复后独立复查放行。原168+2合法回归与29额外合成case通过，旧文件/签名/评分不变。
- clean发布源码fc1e13a最终默认全量exit0：Python1284 passed/5 symlink环境skip、npm477 passed/0 skip，双PS/compile/CLI/build/desktop边界全0。
- 0.9.1同源包 `dist/windows-candidate-p1-20261019-fc1e13a-01`，SHA `01e13f2a…`；主代理浏览器17项、390补图、原生8份CSV/HTML保存及取消、73515B ZIP恢复11运行/55文件全SHA一致、6份HTML离线重开通过。浏览器worker额度失败，明确非独立动态QA；未换模型。
- 三次原生父/GUI实际OS退出均0/0，10端口独占释放；111保护项与新/恢复各55文件不变，旧用户计划勾选未提交。恢复owner包装器曾超时，不代替实际OS句柄结论。
- [专项验收](docs/experiments/candidate_p1_acceptance_2026-10-19.md)与[四项P2交接](docs/plans/candidate_p2_handoff_2026-10-19.md)。候选仍未校准，四P2未修，上一轮整体BLOCK不改为全通过。以下保留历史。

# 2026-10-18：候选模型M4/M5交付

- 前端闭环：三条lane并入主树，`npm test` 262 passed／0 skipped、独立vite 614模块构建通过、旧`frontend/dist`未覆盖。只读审查1×P1+2×P2（解释参考量/变化未校验、period_signature未重算、候选读取失败冻结状态），全部修复并补负例回归。
- 浏览器验收12/12（Edge，主代理执行）：候选区默认隐藏、旧双模型不变、4/4有效月份、参考量与历史基期、看板与比较CSV/HTML真实下载、0/12门槛不写0分、注入404报状态不一致、390×844无溢出。期间发现并修复“两候选运行比较导出TypeError”。
- 默认全量入口exit0：python 1278 passed／5 skipped（既有symlink条件跳过）、前端262、compile/CLI/build/desktop-boundaries全通过。产品版本0.9.0，clean `15dcb37` 构建新包 `dist/windows-model-candidate-20261018-15dcb37-01`，EXE SHA `530ebdd4…`，build ID `plan61-20261018T054414Z-16e161cf`。
- 原生：同源候选接口200、重开恢复工作区与选中运行、打包归档7运行/35文件/55257B、正常关窗exit0且端口18770释放。**未验**：原生保存对话框导出（合成点击未送达WebView2）、打包内归档恢复预览。
- 两次委派子代理额度耗尽（浏览器QA、M5只读审查），未换模型、未伪造；M5审查改主代理自查并标注非独立。72保护项与35 workspace文件SHA三次核对均未变。详见[交付与验收](docs/experiments/model_candidate_acceptance_2026-10-18.md)。

# 2026-10-18：候选模型M3后端闭环

- a8b9522生成60／任务49通过；f412bc6严格API、导入与MySQL写入前拒绝边界137通过。c8070da修真实副本暴露的空history误判、补unknown多月／v2损坏文件回归，79通过；限定只读复查OK。
- 候选归档格式3、旧1／2及贡献扩展兼容主树145通过。实际7运行／35文件、55257B ZIP完整往返、第二次全部unchanged；短目标与私有暂存受控，72原件／输入和35workspace文件SHA不变。首长路径目标partial保留，未捕获底层错误码，该场景不列通过。
- [M3报告](docs/experiments/model_candidate_m3_2026-10-18.md)分别记录动态测试、只读审查、失败及限制；候选仍未校准，前端／新包未交付，下一步M4。

# 2026-10-18：候选模型M2门槛通过

- 候选纯计算、真实HealthModelConfig调度、内嵌解释及显式--candidate对照CLI已集成；主树定向68 passed／2既有warnings／exit0。旧双模型和离线v2参数不变，独立只读复查OK。
- 首轮敏感性改锚点被拒绝、历史／月度趋势读取校验P1及重复逻辑P2已处理，失败材料保留。跨月生产管线合成回归明确耗时按关闭／合并月归属，不改历史指标；原创建月措辞已纠正。
- 冻结参数签名76ece312…64745b9；开发1／审计2个可评分月，总28月仅3月有候选总分。审计组只做冻结后一次最终描述性对照，所有报告draft／insufficient，无真实准确性结论。
- 72保护SHA未变。[M2记录](docs/experiments/model_candidate_m2_2026-10-18.md)区分实现、自动、只读审查与未验产品；下一步M3，未API／前端／新包。

# 2026-10-17：候选模型M1数据保护与诊断

- 用户批准“先验证模型，再接产品”的整轮可用交付，旧模型保留，新模型candidate-v1先作候选。基线master／75a5e8a；两个历史worktree不复用／清理。
- 新证据根build/acceptance/model-candidate-20261017-2348；6运行／28月／24文件为独立只读副本，72项保护SHA一致。开发／审计按仓库在诊断前固定，审计数据尚未评价。
- 开发组pandas 2024的12个月Commit／Issue／PR／月活全部达到旧封顶；runner四活动项封顶，Hutool PR／Release真实0及月活null保留。只作观测诊断，不当作真实模型准确性证据。
- [冻结契约](docs/candidate_model_contract.md)约定平滑曲线、少样本／权重门槛与仅历史趋势；M2尚未实施，无本轮功能测试／新包。以下保留历史。

# 2026-10-17：三项来源／覆盖P2完整交付

- e77212d区分逐月身份／采集原因并中性化总码；a6d9363接纳合法unavailable并共享资源限定时间谓词；38287a6补齐npm新测试入口、真实source夹具及冻结导出／不可排名断言。两路独立复查均无遗留。
- 最终默认入口Python1195 passed／5环境skip、frontend238 passed，各阶段exit0；当前真实curated经新版严格API60、生产JS41检查通过，24来源与三组72副本SHA不变，没有重采／重算。
- 从clean38287a6生成0.8.0独立包dist/windows-source-coverage-p2-20261017-r1，SHA256 5480e1d5371da0e4fbc3a07ae2def6e43dfdd36d191f6c7eb0cb427496a3f5e5。定向浏览器宽窄屏、门禁与实际下载、原生比较CSV／HTML实存、真实file离线重开及EXE重开完成；两轮父子0／0，18767／19878最终释放。
- 浏览器worker额度耗尽失败后已披露，主代理只补剩余验收，不换模型／重置额度；file协议首次阻止与官方单次选项、原生输入脚本首失败均保留。1284保护文件0变化／0跳过／0非预期增删，末轮28／0、原生内容12／0通过。
- 11份文档UTF-8、14个新增本地链接、限定敏感特征及git diff --check通过，限定文档提交。[验收报告](docs/experiments/source_coverage_p2_acceptance_2026-10-17.md)区分源码、自动、视觉、原生、条件联网。私有／自建仍未具备条件，未验证；来源known不改变partial／null／历史分数或排名门槛。以下保留修复前历史，不代表三P2仍待修。

# 2026-10-17：限定公开验证范围与剩余问题复核

- 用户明确私有／自建等场景为“未具备条件，未验证”，本轮软件真实联网验证结论仅限已测Gitee hutool/sa-token与GitLab runner/cli；不将其余样本缺失列为本轮必须补采的待办。视觉/浏览器/原生相应范围已完成。
- 从clean8a715d6核对最新报告与源码，原覆盖文案/actor枚举两P2仍在；新增发现comparison.js拒绝合法Release复合字段published_at|released_at|created_at。四份真实API产物仅在内存将actor枚举归一后仍unknown，再作Release分支诊断才known；命令exit0，未改源数据，不能当作修改时间字段的修复建议。
- 同步README、平台指南、预检、状态表和根记录，详见[本轮范围/三项P2](docs/experiments/public_scope_remaining_issues_2026-10-17.md)。本轮只审查和修改文档，未改业务代码、未联网采集、未重跑视觉或历史1187/235自动回归。

# 2026-10-17：视觉、浏览器与原生续验

- 用户解除上一轮暂停，开始视觉/浏览器/原生范围。clean b01bd0d 冻结 tracked 文件直至构建完成；Luna/max 分配浏览器与构建，主代理负责原生与证据。四新两旧运行仅复制 curated，共24文件逐字节一致，无 .env/raw/凭据。
- 首次受限构建 Node realpath EPERM，exit1，保留失败目录；经正常权限审核独立 r2 构建 exit0，0.8.0、build ID plan61-20261017T064922Z-e41e440a、source_dirty=false。新包前端与前轮独立 dist 三个文件哈希一致。
- 原生首次受限启动无窗口/无响应，精确核对本轮父子后强制清理，exit -1/-1，独立失败记录保留。正常权限启动后新旧标签可见，CSV取消/CSV和HTML实际保存成功；两轮关闭父子均exit0，重开恢复旧GitLab选择，19876独占bind后释放通过。原生24来源/副本哈希不变，宿主偏好采用独立appdata。
- 浏览器已实际检查1440×1000与390×844、新新审查快照CSV/HTML、真实同仓新旧混合拦截、响应注入未知标记的看板/比较/导出禁用、快速切换、一次性503重试恢复及原生HTML宽屏重开；主代理复核核心截图。移动导航局部横滚可达运行比较，无整页横向溢出；早期持续503同名图覆盖缺口如实记录，独立r2错误/恢复图保留。
- 已定位覆盖文案与合法actor unavailable来源显示两项P2，未改源码，不将来源未知等同Commit口径未知。保护after1282/0变/0跳过/0非预期增删，宿主应用偏好不变。[完整续验报告](docs/experiments/commit_time_window_ui_native_acceptance_2026-10-17.md)，证据根 build/acceptance/timebasis-ui-20261017/。
- 最终复核补齐第12项内部冲突API响应注入，看板/比较与单项/冻结导出均拦截；最终浏览器12通过，17张索引图存在。首轮与补验源码服务均受控Ctrl+C、实际exit1，浏览器OS退出码unknown；原生两轮父子均自然0。主代理最后18765/19876独占bind释放、1282保护及72来源/副本核验均通过，EXE哈希不变、无残留新EXE进程。子代理证据落盘后触及额度，最终复核由主代理完成，不重置/购买额度。六份文档UTF-8、172个本地文件链接和限定敏感特征检查通过；以下保留历史。

# 2026-10-17：新v2提交时间、窗口与混口径门禁

- 用户批准仅新运行按提交时间，显式口径、旧成果不改、混口径不得直接比较；从clean8ccca05开始，后端327a329、前端5c0e42b/8276f1f、启动保护f6e3f85已分别提交。旧raw重放/GitHub v1仍旧语义，不重算旧分数。
- 四获准公开仓库真实五资源全部collection complete，Commit为Hutool51/Sa-Token152/runner296/cli238，各1–3页；窗口仍UTC09-01至10-01不含，100/20预算不变。应用仍因身份覆盖partial_failure，版本403未知；未扩私有/自建/评论或研究。
- v2 marker严格匹配平台与原生字段；UI/CSV/HTML标签及新旧/未知/冲突门禁、冻结来源重推核验已接入，四P1/P2经Luna/max只读复核无遗留。原frontend/dist六文件受保护，新增能力检查与--frontend-dist，旧构建拒绝启动而不被覆盖。
- 完整默认入口1187 passed/5环境skip，frontend235、compile/help/build/PS/桌面静态边界全0；独立真实产物raw/API160、前端JS比较导出35、新静态构建ASGI15均通过。保留160首验舍入顺序错误、完整首7失败及重现等证据；修脚本/HTML夹具/CRLF读取，不放宽业务断言。
- 新独立前端来自clean f6e3f85，路径build/acceptance/timebasis-20261017-0156/frontend-build01/dist。未浏览器/视觉/原生/EXE；没有本轮常驻业务应用需停止，ASGI核验不绑定socket，自动测试临时资源由测试收尾；隔离worktree留存。保护after1282文件0变/0跳过/受保护根0增删，宿主偏好不变；最终文档/链接/已知Token扫描见delivery-check02.json。
- [本轮报告](docs/experiments/commit_time_window_acceptance_2026-10-17.md)。以下是各轮历史，当时“时间口径待决/窗口未实施”已被本轮授权和实施替代。

# 2026-10-17：贡献者快照与身份质量修复

- 用户截图要求安全窗口分页与快照/身份分级。起点clean c3c3574；Commit现作者时间与API过滤时间可能不同，主代理已请求口径决定尚未获批，不改窗口/时间、不提高20页预算。先完成已授权且独立的第2项。
- 3893545对Gitee原生contributors单次数组不套page/per_page；next/total_count矛盾仍incomplete；name/email仅快照键，无键原生行各自保留。复用仅该资源语义指纹变更，旧proof拒绝，GitLab保守分页不变。
- worker按既有actor_identity/status/reason分完整/混合/不可用，保留快照条目数及贡献总量；Gitee无身份行只用JSONL行号局部记录键，绝不变账号。主代理采纳reviewer的P2数值ID别名去重并复核，无遗留；v1不改。
- 最终真实Hutool446条/6224贡献、Sa-Token81条/2999贡献各一次快照请求，均无稳定账号。元数据+快照经真实下游两仓28检查通过；其余资源明确unavailable/not_requested，未假装全仓空或验收完成。
- 定向187、全量1150 passed/5符号链接skip/2既有警告、compile0；1282保护0变/0跳过/0增删、宿主不变。首6红灯、原因码测试预期修正、首次匿名行检查失败及worker早期夹具失败均保留。
- [本轮报告](docs/experiments/contributor_snapshot_acceptance_2026-10-17.md)，证据根window-snapshot-20261017-0124；未前端/视觉/原生/新包，无后台业务实例需关闭。第1项与旧四仓全资源/私有自建仍未完成。

# 2026-10-16：四个公开仓库真实联网测试

- 用户明确指定GitLab runner/cli与Gitee hutool/sa-token；clean2505a03开工，新证据根online-samples-20261016-1020。实际本地.env已有对应Token，仅进程读取，不复制/输出；CLI含尾日09-01～09-30等价UTC结束不含10-01，100条/20页预算不扩大。
- 四样本公开元数据200，两平台CLI dry-run0；Hutool当前chinabugotech/hutool、remote164748，按远端ID保存。四仓均完成真实raw→标准化→指标→双模型，但整体partial：历史队列20页未完，Gitee贡献者缺身份；GitLab版本403保持unknown。
- 首轮12min安全取消Sa-Token，失败run不覆盖；Hutool已完成raw用产品阶段函数处理，Sa-Token独立新run完成。真实Gitee Link的sort=created_at导致Issue页2 HTTP400，精确改created实测200；2b88487限定修复，仅Gitee Issue合法同源Link，其他契约不变。
- 新7回归先1失败/6通过；首次扩展100通过/1个harness长路径失败保留，改新短basetemp101通过。完整Python1118 passed/5符号链接skip/2既有警告、compile0；Luna/max只读无发现。修后Sa-Token open180唯一条到末页/Hutool closed前两页200条实际通过，不假称全五资源修后重跑。
- raw独立计数/NULL-0/模型及进程内受保护API181检查通过；CLI84.57仅响应组件，其余三仓总分null。1282保护after0变/0跳过/0增删、宿主不变，无业务服务/端口/浏览器收尾对象；未前端/视觉/原生/打包。
- [四仓报告](docs/experiments/public_repository_online_acceptance_2026-10-16.md)记录产物workspace/run、所有失败及下一步；A/C实测partial，私有/自建B/D/E/F仍pending，完整采集与四轮整体不标完成。

# 2026-10-16：联网基础检查

- 用户要求开始联网测试并继续；实际clean d027649、master单worktree。完成三平台官方DNS/TLS及六次无凭据HTTP检查，不采集具体仓库、不加载.env、不发PAT。
- GitHub官网/API均200，Gitee官网200/认证接口401，GitLab官网301（未跟随）/版本接口401；直接TLS均1.3且证书验证通过。HTTP有环境代理，直接TLS单列，服务器版本未知。
- 外层venv缺pytest的首失败已留存；改现有Python3.12在新隔离cwd执行采集/错误/注册表三文件，57 passed/1.32s/exit0；不是实际平台权限或采集验收。
- 1282基线哈希0变、0跳过、受保护根0增删、宿主偏好不变。未改产品、未重跑全量/前端或视觉/原生、未打包。具体仓库URL及私有/自建条件待提供，六类真实采集保持pending。
- [本轮记录](docs/experiments/platform_online_connectivity_2026-10-16.md)，原始证据`build/acceptance/online-20261016-0954/`；下一步按既有只读五资源、完整月与分页预算逐类续验。

# 2026-10-16：非视觉完善

- 用户要求排除视觉验收后继续；本轮从clean d0c0813开始，只做离线逻辑/API/工具测试，不开浏览器/原生窗口、不重新打包、不触碰真实联网或研究条件项。
- c9a0dd3修复贡献精度误判：用内嵌配置的精确归一化权重验算，不乘已舍入展示权重；真实v1 API双模型事实恢复，贡献/权重篡改和组件变化仍拒绝。定向API5通过、实际npm220通过。
- 06333fa修复verify_local继承NPM_CONFIG_*及宿主全局npmrc干扰；用户/全局两个不同空配置、父环境恢复和干扰配置下真实npm阶段6项通过，PS5.1/7均解析/执行覆盖。
- 最新完整入口Python1111 passed/5 skipped、frontend220及全部阶段exit0；1282保护项0变/0跳过/0增删，宿主偏好不变。失败日志保留在nonvisual-20261016-01a14236，详细[非视觉验收](docs/experiments/nonvisual_improvements_2026-10-16.md)。
- 现有最新EXE仍是clean1a3aaa8的旧候选，不含本轮贡献精度修复；不把旧浏览器/原生结论算新源通过。四轮整体未完成，视觉/原生暂停，联网/校准/首响/CI继续条件pending。

# 2026-10-16：离线续接与事实兼容修复

- 从clean f29d0cb接手，P0新保护before1280文件/0跳过，未操作真实成果、凭据或未知实例；证据根`build/acceptance/continuation-20261016-01a14236/`。
- `920fb66`修复source-v1的success状态被事实规则误按v2 complete拒绝；原状态仍进入证据，不提升unknown/缺月/actor身份。新增真实合成collector至API/JS/CSV/HTML的三种v1全链路回归和前端状态反向拒绝。
- 修复后定向5通过；实际默认完整Python1110 passed/5 skipped、frontend218及编译/CLI/PS5.1/7/生产构建/桌面边界全0。R3最终c426源浏览器主入口0、资源逐项与旧源不变补查通过；R4当前源148断言全true、17图8下载、页面异常0，宽窄事实/三月Enter焦点/离线HTML实际审阅。
- R3与R4 driver/service实际均0/0，19305/19306独占bind确认释放；浏览器OS退出码unknown。Luna/max只读审阅fetch failed，未换模型/未算独立复核。
- clean1a3aaa8新R4修复候选已构建，`dist/windows-round4-20261016-01a14236-01`，build ID plan61-20261016T011447Z-cf5a2056，EXE SHA bf815b83…，资源0.8.0/sidecar一致。QA与正式构建env产生字节差异，未硬称相同；改用正式包实际dist在r4-03-packaged-dist完整重跑148断言/17图/8下载及关键截图复看，driver/service0/0。
- 最终保护1280基线0变/0跳过、宿主0增删，只有预声明2包文件新增；专用端口/所属EXE无活性。额外--help是原生帮助框，35s超时后launcher被subprocess自动终止；子进程实时精确核验、正常关闭/句柄实测0，不算冒烟通过或业务原生验收。
- [本轮验收](docs/experiments/offline_continuation_acceptance_2026-10-16.md)记录全部失败与限制；本轮修复/自动/浏览器/新候选收尾完成，R2剩余原生、R3 A/C/R4原生及条件联网/研究仍pending，不标四轮完成。

# 2026-10-15：恢复推进

- 最新用户要求完整项目交接：新增docs/PROJECT_HANDOFF_2026-10-15.md，含全系统而非仅R3/R4，README/docs索引已导航。两处curated只读核对均7仓库/15运行/230月、全部v1无source；仓库另有15个离线baseline-v2，旧workspace无。0.3–0.7五个旧EXE实际SHA/资源与sidecar全部一致。
- 保护after实际exit0：1274基线文件0变、0跳过，宿主0增0删/存在性一致，受保护根0意外新增/删除，只有预声明三个新包共6文件。15:08宿主只读19295–19297无监听、QA所属进程为空；旧退出unknown保持。子代理pending_init回合已中断，不新开验收。
- R3最终c426目录只见源zip/logs空，未执行最终源UI；60c5主flow exit1/tail0证据保留。R4 execution06实存completed/134断言全true、10图7下载、页面异常0及2个预期缺扩展404；主代理已复看v1窄/HTML离线宽窄，完整视觉/退出/native仍pending。R2HTML工具挂起无最终observation，三个0.8包native未开始。完整目标未完成，本次不以交接文档当完成证明。
- 用户明确继续接手；目标从paused恢复active。实时master/60c5d57、0.7.0、clean、单worktree；最新N1浏览器与第2轮补证据已入库，原R4八文件已提交，不重复实现。
- 已恢复非重叠gpt-6-luna/max分工：r3_browser新ignored目录执行A/C离线真实产品流程，r2_native仅补旧批准包的必要原生证据，extensions_audit只读核对可选扩展的归档版本/生成接线。主代理独占共享代码、版本、保护、完整回归与限定提交。
- 新证据根rounds-20261015-01a129b9；现有浏览器工具插件失败不直接当当前阻碍，按本会话技能可用性使用已安装Playwright/Edge；不为合成验证读取真实PAT或外联。
- 保护before实际1274文件、0跳过；覆盖原清单及当前config/data/旧dist/宿主偏好，after还会核对受保护根新增/删除，仅明确声明的新包输出可新增。未复制秘密内容。
- b95d7d2修复贡献扩展归档：备份和恢复在发布/暂存前严校验已知扩展；新含扩展归档schema2，原核心归档保持1；reader兼容原合法1（含早期扩展）和2，未知版本明确unsupported，预览报告实际输入版本。新增9项行为测试，独立112项定向全0、源哈希前后稳定，证据archive-compat01。API/前端v1/v2身份修复正由extensions_identity独占。
- a9684e3完成扩展身份修复：source-v1受保护路由/有界重复键与身份校验、v2保留独立schema1、前端及CSV/HTML按实际v1/v2身份/月份投影；77项Python/217项前端/build通过。worker交回后仅执行新ignored R4浏览器。
- c426992冻结0.8.0，实际default-full1107 passed/5 skipped、前端217、PS5.1/7/compile/CLI/build/desktop boundaries全0。五skip已单独保留原始理由，均Windows symlink不可用；未改ACL。真实CLI六run/28文件/30027B格式2归档恢复SHA一致、旧目标重存被拒绝，十命令预期退出均通过。
- A/C/R4分别从同一clean c426992构建新目录包，均exit0；EXE与sidecar哈希一致、Windows资源均0.8.0，artifact-verification.json记录各自buildID/JS/CSS身份。这是历史延迟交付的集中补交，不声称原推荐次序已执行；各分组原生仍在继续。
- R4浏览器首轮误用旧frontend/dist已保留：verify_local的build输出是会清理的独立临时目录，并不更新root frontend/dist。主代理纠正来源到实际新R4包work/frontend-dist，另开execution02重新验；未因QA陈旧输入改产品。R3首次card匹配retry_of及取消轮询等待问题也为harness缺陷，失败保留。

# 2026-10-13：进度文档与续接交接

- 用户要求给推进进度并写Markdown用于交接；已编制 `docs/plans/development_progress_handoff_2026-10-13.md`，含分轮状态、实际SHA/版本、证据适用范围、8个候选归属、保护/进程断点及可复制启动说明。
- d50aff0事实摘要UI/HTML及依据跳转已独立提交，199项前端和608模块生产构建exit0；首轮Vite EPERM日志保留。3070a97补UI性能实测与12张截图审阅，100/1000资料库loading和10项服务1/1退出均如实记录。
- R4验证辅助五文件经worker run05 12 passed/exit0，仍未提交；R4贡献扩展三文件保留待集成。R2新发现A重开、单运行CSV/HTML、取消和锁失败证据，主代理已审阅4图与旧目标SHA保持记录；余项/保护after/正式原生交付未完成。
- 实时Git已到b18f35f；新增baseline-v2及分页三提交不属于上述冻结验证结果，本轮未独立复验其两项失败。批准R2 EXE SHA复算一致；只读审计未见该包进程或19290/19292–94监听，旧业务退出码仍unknown。四轮未全部完成，目标工具usageLimited，没有标complete或改账户。

# 2026-10-12：四轮项目推进实施开工

- R3 A：13d2073 严格保留资源原快照、身份、请求指纹与 SHA 证明，processed/source/指标/两模型/解释/导入与 CSV/HTML传递同一来源；141项定向实际通过。c5ea1db 增加显式默认不复用的重试、受保护候选预览及CLI/UI，并补GitHub任务向采集器的取消回调；194项定向实际通过、frontend193/build通过。浏览器服务用冻结c5ea副本，首轮服务退出0/19292释放后继续新轮；不把候选预览当当前权限已通过。
- R3 C：8f82851 限定13文件提交归档workflow/API/CLI/原生桥/界面/测试/说明。227项Python定向（2既有弃用警告）、frontend195及604模块生产构建退出0。实际覆盖v1/v2全部成果字节往返、同内容不覆盖、会话隔离/过期/单次、源改变、POST鉴权/Host/Origin、部分取消及失败保留旧目标。首轮7failed/219passed与GBK输出失败保留；修复Windows ctime核验后第2/3轮通过。浏览器与C组clean新EXE仍待验收，未宣称第3轮完成。
- 三个既有gpt-6-luna/max角色因额度停止后已按原独占范围一次续接。主代理保留并接管archive测试；frontend继续R2既有EXE，ingestion继续冻结A浏览器，processing仅主审R4验证辅助五文件。未改账户、切换模型或覆盖未提交扩展成果。

- R2 build04实际七组Edge交互与25张1366/390截图已独立逐张审阅，主审复核窄屏卡片、指标表及离线模型表。长repository_id原挤成竖列已修复为长字段整行/窄屏单列；HTML双模型表局部滚动d070b5b。终态v2任务按钮准备在原生补验，当前不填通过。
- 默认全量入口首轮984 passed/2 failed/5 skipped，诊断复现保留；短随机临时根避免Windows深层导入路径超限，mklink以系统编码读取，dotenv夹具只在自己的临时根解除禁载。修复cf56fdd后default-full第二轮Python986 passed/5条件skip、前端188、PS5.1/7解析、compile/CLI/build/desktop boundaries全部exit0。离线元数据夹具c284d8a定向实际贯通双次新run，保留五资源计数及认证拒绝。
- 月度留存dfa35b3独立提交；集中度/留存81项纳入主代理102项定向与默认986项全量，仍是纯计算而非扩展全链路交付。受保护启动前后API测量108观察/24worker全0、语义逐样本一致、读取减半；1000热p50 19.68→11.39秒，UI派生副本另测，不提前称即时加载。第2轮0.7.0 clean新包与原生A/B/冻结导出继续。

- R2已接资料库筛选/元数据串行原子保存、独立比较导航、严格API/模型对读取、逐月解释及冻结CSV/HTML现有保存桥。实际npm188/188和ui-build02 exit0，Edge同名隔离/收藏备注筛选已实跑，其余视觉/新EXE仍pending。桌面偏好/元数据/桥与验证入口联合117 passed、4符号链接条件skip；保存桥183110b及启动合并2e3a5c1分别限定提交。
- R3资格d644934、采集a22e2c5主审103项通过；补GitHub异常导入、重复JSON字段拒绝和原来源身份保存，root01/03早期断言错误保留。恢复1e668c3主审发现unchanged绕过提交时重验，已改走同一严格导入器，含目标变化/取消的备份恢复导入94 passed/exit0。验证脚本真实targeted七阶段exit0（PS5.1/7、CLI、frontend188/build、desktop boundaries），默认全量仍待执行。
- R4集中度534a6b2主审52项通过：补0账号拒绝、安全run及显式v2行身份冲突检查。现Normalizer行不重复完整仓库身份，只能通过已验证manifest scope绑定，不声称从无身份行独立辨识实例。留存继续原独占worker。R3前后性能首240s worker超时保留，新独立600s矩阵继续，不提前宣称1000运行流畅。

- 首轮clean d87e624候选03实际原生05保存诊断6995B与冻结内容逐字节一致，取消不变、锁失败保留29B旧目标/临时0；05～08实际A/B运行窗口/页签/搜索恢复与重置隔离/默认重开通过。B仍guide，A回默认全月；保存HTML禁JS/断网1366/390重开无外联/错误/横溢。1250基线摘要0变化/跳过0、真实宿主偏好不变、A/B各24文件不变；原生01～08实际全部0，19276/77/78独占释放。首轮验收/交接已落盘，四轮整体继续。
- R3实际10/100/1000严格API基准270观察、60worker均0；1000项热runs约10.89s，启动两条读取重复枚举。先合并受保护读取，仍严格读全部成果。备份生成主审补Windows device/尾点/casefold碰撞后14项定向通过；比较新增单运行证据投影3测试，与现有比较/导出共24项通过。界面、恢复、事实计算继续，不把纯辅助当完整交付。
- gpt-6-luna/max曾触发额度限制，成果保留；现按原模型和独占范围续接事实纯计算、复用资格、归档恢复。共享control/App/桥主代理负责。原生07截图首次写错目录报ENOENT，未生成文件；按真实r1/native/07路径保存后核验，通过证据未覆盖失败。

- 新增辅助后的完整Python实际779 passed/5符号链接条件skipped/2第三方弃用warnings，77.53秒、exit0（python-full03.log）。主审又发现任务“在看板查看”丢失v2身份；现保留repository_id/run_id导航，损坏v2不降级为同名v1。新增2边界测试，实际npm153/153、exit0，修复后formal候选03继续。
- R2-03比较契约fd21c77已冻结限定提交：按稳定四字段关联改名/可见性变化双run，逐成果身份保持完整校验。真实合成control七类详情可直接进入helper，来源/月份不足不排名；12项手算/变异测试通过。实际npm-helper-entry02执行全部151项、exit0，四辅助均进入正式入口；新包前继续完整Python，页面/原生集成仍未完成。
- 浏览器实际全流程7场景通过（full-2026-10-11T23-16-43-826Z），保留前3次选择器/身份字段/隐藏表格的首次失败；重试API已到partial_failure，但截图仍为running，不作为UI终态证据。主题修复后qa03实际2场景/12图复验通过、10项对比度≥4.71、离线HTML7202B与预览一致且外联0，主代理复核暗色窄面板/宽预览；首对比度误读来自QA透明背景合成，修正仅ignored脚本。
- 原生候选02第04轮保存诊断HTML6995B与冻结生成内容逐字节一致；guide已重新保存，父子进程实际exit0/19277独占绑定释放。CSS首构建因sandbox realpath EPERM失败，支持环境contrast-build02成功591模块/exit0。候选02暗色缺陷仍登记，最终同源候选03继续。
- R2筛选辅助88a847c、元数据存储af8d955、比较读取辅助81ab561已主审限定提交；主线程3项新辅助22项测试通过且实际npm139/139，原生元数据桥/UI/比較导出尚未集成。比较纯契约正在补同repository_id改名/可见性变化双run边界，完整四轮目标保持active。

- clean4399485候选02构建实际exit0，0.6.0/build ID plan61-20261011T225934Z-bbacff86/SHA256 a6433083…；原生03/04 API与JS/CSS同源核对通过，同profile同工作区已实际恢复guide。03首辅助脚本变量大小写冲突已保留、实时接管两个活进程，无重启，父子实际0/端口释放；受限loopback读取10013后支持环境通过。原生诊断暗色标题/弹窗对比不足已从截图确认并最小修复，最终新包继续；不把候选02当全部视觉通过。
- 三个已批准gpt-6-luna/max worker现已恢复，接续R2纯辅助独占范围；共享App/API/桥由主代理串行。R2-01定向38项报告已收到，尚未纳入实际npm/UI；R1浏览器四项偏好/竞态已通过，但后续脚本误用身份字段与隐藏表格定位，各失败保留，继续实际诊断/任务验收。子代理首轮存储失败日志已确认在r1/viewprefs/desktop-viewprefs01.log，复验02保留。
- 当前这次记录补丁因试图匹配旧段落的半行而整批拒绝，无部分源码写入；已拆为精确源码修改和实时根标题插入，不覆盖旧记录。

- 原生偏好修复后的完整Python回归747 passed/3条件skipped/2第三方warnings，69.30秒、exit0（r1/regression/python-full02.log）；3跳过为旧目录symlink及新增文件/目录symlink权限，实际Windows junction/hardlink另有通过证据。源码继续冻结，准备候选02，不把尚未重验的原生列passed。

- 接管额度中断后的文件，补回两项尚未写完的分类/搜索事件处理，以及卸载取消和迟到原生桥辨识；保留子代理首轮存储失败证据。原生偏好/桥定向77 passed/2符号链接条件skip（实际junction/hardlink拒绝已通过），前端117项通过，新生产构建591模块/exit0；完整Python复验与候选02继续。旧source01/02实际exit0，未把中断浏览器清单当全场景通过。

- R1 clean adb6ea3新候选01构建exit0；实际原生重开发现视图偏好丢失，候选01不作为通过包。准备修复native白名单偏好桥并构建新候选02，保留private_mode=True。首原生01/02各包装/业务实际退出0，19277独占bind确认释放；Browser第一次沙箱Edge启动失败已保留，提升权限headed成功后继续真实场景。

- R1源码升级0.6.0，Python/frontend/lock/Windows四处版本一致；b0d394c集成自动验证通过后准备clean新目录包。版本提交只表示构建基线，不提前表示浏览器或新EXE验收完成。

- R1-04/06纳入实际npm入口后108项通过；诊断集成生产构建590模块/exit0，保留既有大chunk提示。构建前附带定位命令误用了frontend cwd下的repo相对路径，只有该定位报不存在；生产构建日志 `r1/root/diagnostic-ui-build01.log` 独立记录实际成功，不将定位检查计为通过。

- R1-06诊断容器集成：受保护能力/工作区/最近100任务显式读取，成果覆盖只取当前身份已验证快照；预览及保存同一HTML，失败保留旧时间，工作区切换/卸载取消读取。动作9项/API取消19项定向通过。R1-08完整Python回归711 passed/1条件skipped/2第三方warnings（71.89秒、exit0），compileall和11CLI help exit0；前端、浏览器和新EXE继续。

- R1-04查看恢复已集成：先绑定受保护工作区ID，再核验稳定运行身份和实际月份；启动期间手动动作使旧恢复失效，但当前请求仍可建立可信ID并保存实际改过的字段。资料库打开运行立即导航，详情迟到不会盖后续导航。41项生命周期/工作台定向测试与生产构建通过；首次EPERM构建证据保留，页面和原生待R1-08。

- R1-02最小提示修复：401/403/404、缺少会话令牌、等待预算和页限有安全操作建议；补齐资源部分原因到任务item.errors，继续指标/两模型且保留null和partial。最终失败集成+pipeline22项通过（`r1/failures/pytest-a07.log`），此前平台+失败41项及首次5失败/兼容2失败日志均保留。六类真实清单仍pending，文档单独提交。

- R1-05冻结脱敏诊断版本1，按固定白名单投影能力/工作区/任务/覆盖，生成离线HTML；4项定向测试通过。预览与保存将消费同一冻结内容，页面/原生另验收。

- R1-03冻结版本1查看偏好和受保护 `workspace.id`，仅保存白名单候选，恢复须验证运行/月份。新增8项纯辅助测试及33项既有工作台测试通过；API2项通过。测试已纳入实际 npm test 入口，页面集成另行推进。

- R1-01：平台客户端遵守完整 Retry-After，保留可取消等待和有界尝试；显式累计等待预算不足时退出。34项定向测试通过（`r1/ingestion/pytest-a02.log`），真实服务器待验收。
- 保护基线已保存：1250份当前文件可读并完成摘要，跳过0；真实主机偏好仅记录摘要。未写入真实数据、配置或旧包。
- 工作区ID的第一次受限 pytest 无输出且CPU在近6分钟内保持1.5625秒；实时核对PID/父进程/命令后仅停止本轮测试，原命令退出1。新证据目录的隔离复验2项通过、50 deselected、2项既有弃用警告（`r1/root/workspace-id02.log`），未将首轮记为通过。

- 当前实时HEAD已到dd80478，原0.5.0平台交付后新增总纲和四轮37小任务，均尚待实施；用户的整体目标据此执行，不重复71–80，也不缩为首轮。
- 已核对真实Git根/clean/单worktree/相关聊天空闲、AGENTS/四轮共同约定/原计划与根记录。继续使用coding-principles、planning-with-files-zh、ponytail及已批准gpt-6-luna/max三个worker独占范围；主代理管理共享文件和所有限定提交。
- 用户明确回复“联网暂待验收，继续离线功能”。六类联网、真实模型评价和额外评论条件分别登记，继续不依赖它们的功能。当前git remote空，不伪造CI托管运行。
- 已分配R1-01平台限流、R1-03纯查看偏好、R1-05白名单诊断生成；主代理冻结可信工作区ID/R1-02清单/测试入口，然后依次集成App、原生保存。当前证据根build/acceptance/rounds-20261012-01a129b9。
- 初始计划/旧验收目录读取输出超量已缩小范围。限流任务澄清合法0/过去HTTP-date取0，非法/缺失才退避；GitHub现有不截短策略复用。新增可选累计等待预算默认None，不改变现有任务默认行为。
- 根记录首个补丁因progress实际标题不同而整体拒绝，核对git/status和新文件不存在后改用实时标题；没有部分写入或历史覆盖。

以下保留此前规划与交付历史。

# 2026-10-12：四轮详细计划编制完成

- 核对master / clean7d68fd4、单工作树、0.5.0及相关已加载软件聊天空闲；总纲与旧编号未发生实施变化。
- 已编制[详细索引](docs/plans/development_rounds_index_2026-10-12.md)、共同执行约定和四轮8/7/11/11共37个小计划，逐项写前置/责任/行为验证/完成条件/独立提交；第3轮分组交付，第4轮研究条件分离。
- 同步总纲/文档索引与根记录；11份Markdown、224处本地链接、37项编号/六类字段/启动说明、围栏/UTF-8/换行及原索引/总纲/根历史保留检查通过，git diff --check通过。
- 首次文档检查编排因字符串引号未执行，修正后实际检查exit0、issues为空；不涉及产品失败。文档主题限定本轮11份文件，功能均仍待实施/待验收。
- 本轮仅编制与核验文档，无子代理、功能改动、采集、服务/数据库、构建或功能测试；已打开的相关软件会话不代发实施指令。

# 2026-10-11：后续推进计划书编制

- 核对实际master / clean04bbf20、单工作树及已加载相关软件聊天空闲；读取AGENTS、当前根记录、文档索引和既有交接，确认0.5.0与71–80已实施，真实联网仍待验收，65–69未实施。
- 主代理独立完成源码静态核对和[推进计划书](docs/plans/project_development_roadmap_2026-10-11.md)，承接65–69、新增81–87，默认下一轮81 + 66 + 84 + 70。同步索引/管理记录，给出四轮、条件扩展、验收/提交及稳定版停止条件。
- 追加静态代码发现：新平台Retry-After等待被截为最多60秒，将修复/可取消等待/假时钟验证纳入81优先项；已对照HTTP RFC和官方采集实践，没有动态复现或改代码。
- 5份Markdown、124处本地链接、81–87/旧编号、默认范围/停止条件、围栏/编码/行末/末尾换行检查通过，三份根历史逐文保留、索引原内容保持，`git diff --check`通过。
- 本轮无子代理、采集、服务/数据库启动、构建或功能/性能测试；推荐任务均待实施/待验收。

# 2026-10-11：Gitee / GitLab功能及独立桌面包交付

- 71–80功能、自动回归、合成完整管线、浏览器和原生完成；真实公开/私有及自建实例联网保留待验收。当前源码0.5.0，65–69、模型重训和同屏跨平台比较未实施。
- 最终完整回归691 passed / 1条件skipped / 2既有warnings（74.01秒，exit0），前端77/77、build、compileall及13CLI help通过。Edge155的16项实际交互通过，六场景12导出独立2339断言0差异；5项机器原因码展示观察保留。
- Gitee0.4.0最终02从clean1c60525构建，GitLab0.5.0独立01从cleand2396f3构建；实际版本/源码/build ID/EXE/JS-CSS与sidecar及staging一致。两包均原生保存CSV/HTML且与同一API snapshot逐字节匹配，取消不写、占用失败保留旧目标并清临时文件、无PAT同配置离线重开通过。实际HTML禁JS断网、1440/390布局和长身份/17列表格已审阅；本轮系统打印及逐页PDF未验收。
- 1244个真实.env/config/data/旧dist文件最终0变化，初始不可读/reparse0；两平台各24合成curated0变化。最终包前后真实宿主偏好哈希相同；首候选之前无独立宿主偏好哈希，所有原生轮次使用隔离profile，范围限制明确保留。
- source03/04及Gitee01/02/03、GitLab01/02业务父子实际退出0；本轮主要进程0，19271/19274/19275独占绑定成功后释放。旧包、旧候选、初次失败与UTF-8/长路径环境修正日志保留。
- 分平台[Gitee验收](docs/experiments/gitee_repository_analysis_acceptance_2026-10-11.md)、[GitLab验收](docs/experiments/gitlab_repository_analysis_acceptance_2026-10-11.md)及[Gitee交接](docs/plans/gitee_repository_analysis_handoff_2026-10-11.md)、[GitLab交接](docs/plans/gitlab_repository_analysis_handoff_2026-10-11.md)已落盘，使用指南/原计划状态/索引/根管理记录同步。最终文档主题限定提交，不改写两个包的clean源码身份。
- 收尾文档14份、102处本地链接、围栏/编码/行末/换行及原计划正文/根历史保留检查通过；两个EXE及sidecar身份再次匹配。视觉执行worker只读复核四份验收/交接中的77前端、16浏览器、离线宽窄与原生/打印范围，无事实冲突；主代理完成差异检查和白名单提交。

以下保留实施过程的历史结果与当时未完成状态。

# 2026-10-11：计划71–80实施开工

- 续接最后验收：695d4a3 修复 GitLab 原生无 id 的 Release/contributor 去重，采集与端到端43项定向通过；688项此前全量已通过，修复后的完整回归继续。0.4候选01原生保存/取消/失败保留及自然关闭0已验证，因窄屏导出与覆盖文案问题重新修复并将构建独立02，不覆盖候选01。
- 恢复 PYTHONUTF8=1、显式 ignored cache_dir 后完整最终回归691 passed / 1 skipped / 2既有warnings（python-final18.log，74.01秒），退出0；新增后端compileall通过，13条CLI help此前验证通过且CLI代码未再修改。skip为当前Windows目录symlink权限条件；不把它算通过。
- 当前实现分五次限定提交：095073c身份/凭据、5f952d5分析v2、dd1ec92采集、cf4ff0e控制/导入/CLI、67a4ace前端/导出指南。前端冻结75项通过及build成功；浏览器发现并修复v2 explanation.version旧校验和collection状态映射。clean0.4.0构建准备中，原生/联网状态分别记录，不提前标通过。
- 续接实施（用户已明确批准续接计划）：三个 worker 按原独占范围和 gpt-6-luna / max 恢复。214 Python 定向、73 前端及生产 build 为中断复验结果，完整 v2 链路当时在 metrics 的 v1 门禁失败，不能算新平台端到端验收。
- 本轮开始补齐 metrics / health 的 v2 窗口、null 和组件排除，主代理修复 GitHub 会话 PAT 执行及自建 GitLab 环境 PAT 地址绑定重启保持，继续受保护读取与严格导入。
- 当前真实 .env、config、data、旧 dist 共 1244 项可读文件建立 SHA256 清单；没有不可读或 reparse 项。清单及后续复核放在 ignored evidence 根。新增测试/成果只在隔离目录生成。
- 新平台 raw→processed→13指标→双模型→受控API/解释→CSV/HTML 合成全链路已通过，六场景12导出位于 api-exports；同repo同run不同身份离线导入和匿名拒绝通过。首次 v2 health.source 白名单与 batch.partial_failure 门禁失败已修复并保留日志。
- 本轮完整 Python 回归：687 passed / 1 skipped / 2既有弃用warnings（python-full10.log，70.43秒）。此前 full09 缺 scripts 导入路径已修正验收 PYTHONPATH；深层 Windows >260 字符临时路径和漏建短路径父目录的失败保留，短ignored basetemp复验通过。合法 collection.skipped（窗口过滤、去重）不再误判不完整；真正缺时间/ID仍null。

- 读取两计划、项目AGENTS/开发约定与历史记录，核对实际clean master0a98311/单worktree/空闲相关聊天。
- 用户确认子代理及gpt-6-luna/max，已分配三项有界独占任务。主代理负责公共契约、受保护API/导入/任务/配置、集成和提交。
- 使用coding-principles、planning-with-files-zh、ponytail；证据根build/acceptance/platforms-20261011-01a129b9，测试空cwd不读真实.env。
- 两次过量工具输出已改为小段读取；不存在settings.py改由rg定位。尚未采集真实仓库、构建新包或宣称验收。
# 项目进度

## 2026-10-11：Gitee / GitLab 计划书落盘，功能待实施

- 主代理独立编制[Gitee71–75](docs/plans/gitee_repository_analysis_plan_2026-10-11.md)及[GitLab76–80](docs/plans/gitlab_repository_analysis_plan_2026-10-11.md)，均含目标、固定范围、契约、依赖、责任、独立提交、测试、分层验收及可复制启动说明。
- 编制前确认master / clean4f4cd77、单一工作树及71–80未被占用；同步文档索引与根目录记录，保留旧记录及65–69待实施状态。
- 6份Markdown的97处本地链接、71–80编号、代码围栏、行末空白及末尾换行检查通过；根目录原记录逐文比对完整保留，索引无关部分保持。`git diff --check`通过；Gitee计划205行、GitLab计划179行。
- 本轮仅文档，无子代理、平台采集、服务启动、功能测试或新包构建；功能与各层实施验收保持待实施/待验收。

## 2026-10-11：软件增强首轮62–64 / 70交付完成

- clean4241生成0.3.0最终02包，EXE18,220,928字节/SHA0fdca40f…；实际服务的版本、源码、build ID及JS/CSS和staging逐项匹配。首个候选、Plan60/61及更早包保留。
- 集成Python620 passed/1 skipped/2 warnings、前端62项及build、三目录compileall/13条CLI help、PS5.1/7构建边界通过。最终空成果标签改为“暂无月份成果”，生产build和19个浏览器场景复验通过；10图实看，9个明确注入HTTP错误分类，非预期异常为0。
- 默认渲染最终包04完成五种覆盖/成果状态、最小窗口808×594（原生820×600）、评分解释Enter/空格、有效权重横滚、CSV/HTML单月与多月原生保存、取消和只读/占用写入失败。系统对话框后才写文件；失败目标SHA保持、临时文件清理、按钮恢复，无成功误报。单/多月CSV68字段及HTML均与manifest/helper/只读GET核对无差异，session不落盘。
- 实际保存HTML在断网且禁脚本的Edge中0外联/0异常，生成11页A4横向14mm PDF；逐页视觉检查及内存长表重复表头探针通过。最小弹层轻微外框截边、打印长表头拆行/分页留白及手工Ctrl+P系统对话框未执行分别登记。
- 04正常关闭父7476/子8916均自然0；05沿同一私有profile04重开，实际界面/服务身份再次通过，关闭父31536/子28132自然0。两个watcher实际0，专用EXE/source进程数0，19262/19264独占bind/listen确认释放；占用测试helper released/exit0。暂停前最后source服务旧句柄/TTY不可恢复，其退出码unknown，不由端口释放推断0。
- 1201项可读保护文件、两套20文件夹具及真实用户108字节工作区偏好无差异，未写真实.env/数据/旧包。4目录/3文件ACL不可读范围保留。新目录已有成果lnk回读目标/参数/工作目录/图标匹配，未替换旧入口，其真实成果启动未作为本轮原生场景。
- 主代理与gpt-6-luna/max执行worker完成实际视觉/文件复核，worker只写ignored证据。84帧成功条误读和72链接错误经主代理查看实际PNG后更正，25个图片/报告链接核对通过。最终范围与提交见[验收记录](docs/experiments/software_enhancement_acceptance_2026-10-11.md)，接手入口见[交接说明](docs/plans/software_enhancement_handoff_2026-10-11.md)。65–69待实施，GitHub/可选在线后端未自动启动。

以下保留各历史时点的进度，旧pending不代表当前首轮状态。

## 2026-10-08：软件增强首轮实施与集成验收

- 按默认62–64及70范围开工，用户已确认使用gpt-6-luna / max子代理。实际基线77bedd7干净，单工作树；真实数据、用户配置和历史包建立1201项可读保护哈希，ACL受限范围另记。
- 62来源source-v1白名单、读取/API与覆盖展示已提交；旧schema1缺来源显示未知。63只读内嵌参数解释及逐月Vue界面已分别提交。62定向92项、离线兼容103项、API19项通过，前端62/63独立镜像各45/49项及构建通过。
- 64导出生成和模型身份修正已提交，CSV/离线可打印HTML6项测试通过；原生保存桥定向52项通过且独立只读复核通过。页面成组加载、缺模型404/读取失败区别及保存快照反馈正在收口。
- 首次全量Python回归618 passed/2 failed/1 skipped，两处旧MySQL模拟列表断言遗漏新coverage_status=unknown；修正断言后全量620 passed/1 skipped/2 warnings。跳过因目录符号链接不可用，警告来自现有Starlette/httpx/anyio弃用。compileall三目录和13条CLI help共16命令exit0，PS5.1/7两版构建边界脚本各exit0。
- 真实浏览器、新EXE原生保存与最终保护复核仍待本轮完成；测试不能替代这些验收。所有夹具和日志位于独立ignored enhancement-20261008-01a118ea，不启动GitHub采集或可选在线后端。以下保留历史。

## 2026-10-08：软件增强计划书编制，实施未开始

- 用户要求交给后续工作会话的 Markdown 计划书，并禁用本轮子代理；主代理独立核对 live Git、已有能力、计划编号、模型计算、成果导入、前端测试入口及桌面构建边界。
- 新增 [计划62–70](docs/plans/software_enhancement_roadmap_2026-10-08.md)：默认首轮完整性、评分解释、CSV/HTML 导出，后续比较、上下文、资源恢复、社区指标、性能；每轮独立集成及真实新 EXE 验收。附可复制的工作会话提示词。
- 当前所有新增功能为 pending，本轮只交付文档。没有修改产品功能、运行新的功能测试、启动服务/网络采集或派发子代理。5 份 Markdown 的 89 个本地链接、62–70 章节及 12 个引用测试路径检查通过，Git diff 格式检查通过。

## 2026-10-07：原计划61.1–61.6完成审计，原成果捕获观察未确认

- 完成审计以原计划§9的隔离workspace/config普通用户新EXE、宽窄交互为门槛，61.1–61.6均已有相应证据；此前把当前真实7/15/230窗口取图加成额外门槛，已按独立审计纠正，未删改原验收要求。PS5.1/7各15项构建安全测试与边界日志均0，clean66包核对通过。正常入口后的当前125项保护补审实际0、差异空，原before/after均保留。当前原成果像素仍未确认，新JPEG落盘为Codex的失效证据与原sidecar及两次correction均保留，并以v2注明无效，不计入隔离11图。

- 用户处理授权后，最新6a EXE的最小窗口含数据页面及0/0两个入口的中性指引、禁用与恢复已完成；视觉子代理逐张看11图，主代理另看关键图并复读最终JSON。source参数820×600与808×594截图像素不作未经验证的单位换算，991图只算窄窗口；轻微外框截边如实保留。
- 两次坏job创建/精确移除均exit0，无实际导入/切换；源/副本各8与2084B ledger保持，jobs空、marker无、锁探测立即释放。stage1 sidecar计数错误和局部门禁截图保留，最终以稳定stage2图及copy0/unchanged2校正。
- ddbf父7996/子1512已于10月5日07:27:40Z持句柄自然退出0，watcher0，无signal/force。额度中断后原exec/TTY不可恢复；一次清理尝试在动作前退出，后续只读确认Node32616已不存在，未Kill，Node/原wrapper码unknown。主代理独立核对该proxy进程0、19161/19164无监听和连接、独占bind及Stop成功，实际outer0。

- 最终125保护实际0、differences空，新EXE6a/sidecar/JS/CSS/新lnk及旧包保持。正常入口helper只调用一次，捕获器TextEncoder错误导致其码unknown；主代理独立核验Explorer11676→6a父33604/子22336、真实Plan60 root、唯一8766及一次GET200，7仓库/15运行/230月度记录可读。原生窗口201154激活及最大化后的工具截图仍白，两个视觉代理实看后未判通过；同次fresh状态的AX有数据而按钮坐标超界，实际屏幕现象待用户确认，AX文字不充当视觉通过。
- 同服务辅助浏览器首轮因accessible label猜测超时，Node/outer各1；console属性采集错误原件保留。仅修QA后新目录单轮Node/outer各0、browser.close完成，首页/资料库/卡片3图由视觉代理逐张审阅，真实汇总7仓库/15运行/230月度记录/15健康度，15卡片含7个唯一仓库。jobs/capabilities/Hive GET在客户端abort，实际3条console ERR_BLOCKED_BY_CLIENT明确登记，无pageerror或未匹配请求失败；这是限定渲染结果，不转记原生通过。

下文按发生时点保留历史状态；当前结论以本节和最终验收报告为准。

## 2026-10-05：R05 零任务阻塞 API 验收通过

- 固定最新6a EXE服务的三项隔离API检查通过，Node与外层实际exit0，17个GET。坏任务JSON保持0/0、worker=false、can_import=false，jobs返回503/job_storage_unavailable；恢复标记和持有工作区操作锁时同样禁止导入，jobs仍200空。三次清理及最终检查均恢复can_import=true。
- 源/副本各8文件、2084B ledger及其SHA逐次保持；四次创建/删除helper均自然exit0、单行JSON、stderr空，持锁helper released并自然exit0。主代理复读并核对[API原始报告](build/acceptance/plan61-remediation-20261002/browser-qa/latest-exe-readonly-20261004/results-r05-api-20261004T181326340Z/acceptance.json)。
- 首轮API actual1只完成坏任务分支，失败记录保留。离线复现验收helper在Python -I -S下额外导入dotenv失败；仅修ignored辅助脚本的marker生成、临时文件所有权和诊断记录，产品源码及正式包未改、未重建。
- API结果不替代原生视觉：0/0时两入口禁用和中性提示、最窄窗口、541e/native/proxy自然退出及最终125项保护仍未完成。后续应用控制恢复因app approval timeout仍待用户回复；先前窗口恢复答复已用于当时验收。下文保留各阶段当时状态。

## 2026-10-04：最新6a包原生与真实浏览器继续验收

- 普通Explorer隔离原生6498实例真实完成R02：March刷新保持、移A选B、空列表清理、八副本恢复；R04唯一POST回复断连、三种读取失败和两路恢复通过，清单事件1/8副本逐项一致。合法running1夹具下两个入口保持disabled，未采集/切换；宽页由两名视觉子代理审阅。
- 长暂停后的真实白屏与AX缓存冲突保留，根因未知。6498父子持句柄确认正常关闭各0，root独立确认own链消失和19161释放。新541e实例沿用已导入根、新私有profile恢复A全5个月，未重导入；宽1268×854资料库与设置页实际显示2运行/6月/0.2.1/已核对clean66，独立视觉复核通过。
- 最新6a服务第五次只读headless实际Node/launcher均0、SDK正常关闭，7场景全部通过；真实0.2.1/clean66/build ID/EXE与实际JS/CSS一致，42个API响应、六类异常数组0。390稳态根宽/13列局部横滚、390×480严格低位/显式完整范围应用/首月草稿disabled/单月自动应用/取消、620固定/621绝对定位和1440恢复均执行。21图逐张查看，独立视觉代理另核关键图；621left=-4仅裁轻微外框/阴影，控件可读，不标全边界无裁切。前四轮实际exit1保留，修正限于验收工具，产品未改或重建。
- 原生缩窄前再次遇到输入保护，fresh唯一窗口的一次恢复实际为 `Computer Use app approval timed out`，没有写剩余R05夹具或使用旧控件。用户恢复/应用控制授权已请求；原生最窄、0/0其他阻塞、当前链自然退出及最终保护仍未完成。代码和包未因工具问题重复修改或构建。

以下段落保留各阶段当时状态，当前结果以本节及专项报告为准。

## 2026-10-04：窄屏修复、重新构建与独立验收准备

- 完整状态序列将782px根宽定位为ECharts重绘前的755px画布；两帧后和1000ms均回到390px。旧失败保留，QA增加有限的真实画布就绪检查，阈值不放宽。
- 持续的月份弹层越界来自面板backdrop-filter；仅去掉该滤镜后又实测头部覆盖。第二个两规则浏览器探针经独立子代理逐图审阅通过；产品仅加9行窄屏CSS，41项前端测试exit0，限定提交 `66bf1bc`。
- clean重建一次生成新的03候选，EXE17149114B、SHA6a70a8b6…、buildID plan61-20261003T133949Z-076dae3b；wrapper/npm/PyInstaller均0，旧22df候选未变。保留Vite大chunk警告和203项PyInstaller warning-file条目；不将错误的早期warning-count=0字段当无警告证明。
- 辅助source浏览器使用普通账户112/f11工具，初始公开读取200，受保护capabilities在15秒超时；实际Node/监督器exit1、浏览器正常关闭，零场景/零截图/无CLI导入，合成源8文件不变。一次标准库三GET再次记录401/200/认证请求10秒超时，exit1；根因尚未确定，没有修改产品或重试整轮。
- 独立source组件计时严格校验六字段身份，实际exit0，get_build_identity81.816ms、五目录探针均可用；该局部结果不计API或EXE通过。原source TTY一次stop后Python和监督器自然0，主代理核对退出记录及19163独占绑定释放。
- 用户已明确恢复窗口。旧EXE run41c3f534父子正常关闭、各自然0，watcher/dispatch0。旧代理原stdin关闭、stop写入失败，核对身份后仅own Node37788受控清理，actual-1；原wrapper退出码不可得，未冒称正常0，独立确认旧链消失及19161/19164释放。
- 新launcher静态副本只改watcher一条02→03路径；实际执行在common加载时发现配套CS遗漏，exit1且应用未启动。仅补原有同字节依赖后继续最新6a原生与独立只读布局验收，历史失败保留，最终门槛仍待实际结果。

以下按发生时点保留先前进度；其中当时待定位、无修改或尚未构建的叙述不是最新状态。

## 2026-10-03：计划61复审补充收尾

- 局部诊断12:25实际exit0：简单resize和fresh390上下文的即刻/两RAF/1000ms根宽全部390；第4个导航按钮只是内部auto横滚。它未复现旧完整序列782，保留旧失败并继续完整状态序列抓元素；独立源码确认月份弹层会关闭且窄屏受固定边距限制。当前无产品源码改动，不为猜测创建新包。

- 最新实际布局失败：readonly runner8aff3e…100cc在390px看板记录根scrollWidth782（clientWidth390），exit1；前三项March/API、筛选保持、迟到A后B身份通过。B已实看完整390资料库2运行图，但看板/13列表仍待。主代理安排局部元素与绘图稳定时点诊断，不改阈值；如需源码最小修复则独立提交、新clean输出，保留旧0.2.1候选。原生R05/数据最窄/正常关闭仍等用户恢复窗口。

- 当前仍在61.6：R04原生与R02单月保持通过；原生窗口待用户恢复，R05/数据最窄图/当前run自然退出及最终保护未完成。先行浏览器的五次页面失败和一次启动前schema拒绝均保留；已定位QA占位行等待、固定提示猜测及普通选择未等详情，修正只在ignored工具。11:35轮实际March保持与迟到A后完整B身份通过，资料库loading旧图不接受；宽窄整轮仍待。

- 11:52:48Z主代理fresh只读handoff实际exit0，四PID同来源CIM/handle UTC ticks各完全相等，owner/路径/参数/父链/EXE SHA及19161/19164唯一监听全true；11:43时间比较失败原件保留。新QA schema兼容snapshot冻结为304a28…23a10，待独立窄审后仅连接现有19161做先行只读验收。没有扩大到原生输入、POST或A文件故障范围。

- B已移除通用calibrated404白名单，新的Node check/offline0、源8文件与manifest未变，独立classifier复读无finding。原生等待用户恢复期间，B获先行只读headless QA：连接当前正式EXE19161，仅本browser上下文筛选/迟到GET/1440与390截图，不启动EXE/POST/CLI/改A文件/原生输入或关闭；必须验证真实build与资源SHA。该scope不替代native R05/lifecycle或失效key/empty文件动作，结果仍待。

- 原生R02单月保持已通过，资料库刷新后05图仍A/2024-03/1个月/baseline44.0，A及主代理实看。移A分支尚未刷新，Sky反复最小化/user-input barrier；未重建session/换UI绕过，已询问用户恢复窗口。10:58按exact路径把A四文件恢复，SHA0差异、总8、ledger不变，截图不能替代后续未执行分支。B仅离线补单月/失效A后503与迟到A完整身份断言，独立审查发现通用calibrated404白名单过宽，正在收窄；尚未live。

- 新配置恢复run `41c3f534…`实际10:37:24Z启动父13720/子23492，root沿用已导入的隔离app-workspace-proxy，新profile独立。主代理复读identity并实看1268×854看板图，A正确5个月/baseline36.5/最新42.7；宿主截图未当验收。继续R02单月子集与R05，未重复导入，也未称旧白屏已修复。

- R04原生四分支已通过：唯一import完整200后丢回复，两路读取单失败/双失败均保留错误和恢复入口，最后无故障核对清除入口且显示2运行/6个月；实际POST仍1次、ledger event1、源与目标8文件哈希全匹配。主代理查看双失败/恢复截图并读原始JSON。R04结束snapshot拒绝3次外部CONNECT且没有外部转发，原生CDP不可用，不能把该记录描述为外部请求尝试0。
- 额度中断后18:20恢复原模型工作；主代理10:22实际CIM证实旧run仍存活。Sky恢复窗口却为白屏，正常Ctrl+R未新增HTTP，AX缓存不能用于验收，截图已由A和主代理查看。A于10:29正常关闭，父33696/子30888/watcher33704各实际自然0、无signal/force，dispatcher工具0。保留失败现场，先核验19161释放，再用新隔离profile重开同一已导入root而不重复导入；R02/R05/数据宽窄屏和浏览器仍待完成，白屏原因未知。

- 首个只读run于07:22:35Z经fresh Sky核对后正常关闭，父40832/子26452均实际自然0、句柄固定、无signal/force；watcher39456 code0，outer dispatcher25752工具退出码unknown如实留存并纠正原交叉JSON标签。HTTP19161/CDP19162另行独占绑定释放。最终固定proxy经主代理/独立审查修正重arm与并发资格后冻结ced3ac…0933，Node真实HTTP离线与两版PS解析均0；已授权A全新root/profile的唯一真实导入和R02/R04/R05，B仍等A关闭后再做浏览器验收。

- 原生空态最窄实测为991×783，A保存并审阅截图，主代理另复核控件可见；不宣称精确980px。chooser缺失Desktop提示被正常取消，仅在私有profile补齐Desktop。CDP19162虽在实际WebView2参数中但无监听，未连接或检查原生控制台。C改为准备固定19164进程级回环代理，等待冻结审查后新隔离run；当前没有导入POST。新app-workspace-proxy预建为空，旧run/root/profile保持。合成源预期纠正为A5/B1/总6行，manifest及8个源文件哈希不变。

- 06:19:07Z 普通 Explorer 调度的新0.2.1 EXE已启动，native run `541680c3-f5a4-4850-85ee-62ce786d316c`。主代理复读实际启动记录：owner为StarryConnection，父40832/子26452的路径、SHA、参数、创建时间和存活句柄均verified；工作区/profile/TEMP全部在native-qa隔离目录。A通过Sky找到这一个实际应用窗口并开始界面验收，尚无导入/视觉通过结论。此前Win+R建议因技能禁用而撤回，实际入口为非管理员同owner的命令工具调用dispatcher，再由Explorer ShellExecute watcher。

- 原生取证 watcher 已冻结为 SHA `f5b61f53…`，两个 PowerShell 引擎静态检查 exit0，主代理与独立子代理审查通过。子进程退出字段不可用或等待观察失败均记录 unknown，不能通过成功门禁，不发送终止信号。06:08:30Z 的新只读进程/端口快照为空，新 EXE 哈希吻合；A 已获本次普通 Explorer 隔离桌面 live 授权，B 等待 A 正常退出和端口释放后再验收。此时真实 GUI 结果尚待记录。

- 全部实现与构建前记录以clean `f7d8de6` 冻结。首次隔离build因Git ownership信任在identity阶段exit1、未启动npm/PyInstaller或创建输出；保留formal-build，未改global/ACL。准确repo的进程级GIT_CONFIG信任后，新formal-build-owned实际54.2s，wrapper/npm/PyInstaller均0；0.2.1 EXE17149628B，SHA22df6034…，buildID plan61-20261003T052650Z-0cbe62b5，源dirty=false且结束clean。主代理重算EXE/正式JS/CSS哈希吻合。
- 05:28:58Z fresh只读CIM确认ProjectHealthStudio和8766/19161/19162/19163均空。真实原生QA启动前，C补只读child OS句柄观察；A只准备source/workspace/port/Sky，不launch至helper冻结复核。B browser旧预建profile有四子目录不符合empty入口，保留该准备目录，live改用尚不存在app-profile-live，workspace-empty仍空，实际句柄/退出字段为null，所有GUI仍待执行。

- R01最终独立复审确认映射finding已解决且不改变回滚/恢复，主代理限定五文件提交 `6dfa2c8`。R01–R05各自实现、实际定向测试与独立审查均完成。
- `integration-final` 六条实际命令全部exit0：Python576passed/1可选目录symlink skip/2既有warnings，前端41passed，compileall、统一CLI/import help与0.2.1 Vite build通过。原PTY跨用户继续轮次不可恢复，六个子命令的退出值和原始日志已落盘，未推断外层runner状态，也未重复已通过检查。正式包/GUI仍待执行。

- R01映射补丁冻结：真实junction红灯确认JobStoreError逃出服务，修后导入模块38passed/6.57s/0skip/0warning；源/外部/恢复目标目录与SHA一致，语法/diff检查0。短basetemp重跑保留此前MAX_PATH失败日志；主代理读取红绿证据并交独立复审。冻结代码的全量回归已启动于新 `integration-final/`，尚未正式build/GUI。

- 偶发误报修复仅修改MySQL fake-fixture测试：新增固定含0x样例，精确验证密码字面量后检查其余SQL，保留所有权限/endpoint/输出断言；实际32passed/27.12s/exit0，主代理限定单文件提交 `6fc432e`。生产数据库脚本未改，没有启动Docker/MySQL。
- R01独立复审发现构造JobStore后取得锁时的 `JobStoreError` 未转换为导入错误响应；A继续仅修服务边界与真实junction回归，native准备暂停。浏览器代理的ignored QA helper已准备，主代理检查后要求先选A再移A以实际覆盖自动选择B；此阶段未启动EXE或访问live页面。

- R05 五文件冻结时：前端41项、desktop受影响41项及Vite构建均exit0，原始日志保存为 `frontend/61-5-*`；该时点进入独立只读审查，随后以 `c1109a0` 提交。该次前端构建仍为0.2.0，最终集成会在0.2.1冻结源码上复验。
- 主代理将Python、前端及PE版本统一为0.2.1，并更新默认新输出/工作目录和plan61 build ID；新隔离cwd中Windows PowerShell5.1及PowerShell7各15项打包回归通过，日志为 `build-safety/release-regression/`。限定五文件提交 `cef2e02`，此时仍未构建或启动新EXE。
- 原生Explorer helper仅完成准备：两个PowerShell版本的脚本解析与C#编译静态检查exit0；最终自然退出成功还必须有verified身份。CDP默认关闭，启用时仍须核对真实回环监听、实际进程父链和页面URL。前端代理另只准备独立browser-qa目录，真实验收等待全部源码冻结和正式包。
- 后端补查确认runner lease也在store状态读取前开锁；A正在将同一边界检查补到三处lease入口及实际锁叶，增加真实Windows junction拒绝/外部树不变用例。未对真实用户目录做故障注入。
- R05独立复审无功能阻塞，确认两入口门禁与单项刷新保留reconcile；主代理检查原始日志和五文件暂存范围后提交 `c1109a0`，61.5完成。
- R01补丁冻结后定向191passed/1既有symlink skip/2warnings，包含真实首/末lease junction和正常报告锁路径；进入独立审查。首轮全量隔离pytest为572passed/1failed/1skip：旧MySQL fake-fixture测试把随机口令字面量内的0x误判为SQL语法。只读取本轮合成记录并输出布尔诊断，证实两个密码位置外无hex或QUOTE函数；失败日志保留在integration。A暂停原生准备，独占该测试文件做最小断言修复和固定重现，不改生产数据库脚本、不运行真实Docker/MySQL，之后全量重跑新目录。

## 2026-10-02：计划61复审补充实施

- 用户要求按 `docs/plans/plan61_review_remediation_2026-10-02.md` 继续完善。重新审计开工 HEAD `a72fd63`、clean 工作树/暂存区、单一主工作树和新目录；旧普通用户恢复记录保留。
- 已分配三个不重叠 worker：后端61.1、前端61.2（完成审查提交后依次61.4/61.5）、构建61.3；主代理管理与审查，不由 worker 提交。新证据统一使用 `build/acceptance/plan61-remediation-20261002/`。
- 当前实现与测试进行中；尚未提交任何本轮产品变更、构建新包或宣称实际 GUI 通过。最终普通用户入口必须隔离 root/config 与端口，保留旧8766实例。
- 新保护清单已独立重算，源60/副本59/旧EXE4/快捷方式1与历史清单一致，另保护旧build-info1。12:46Z沙盒外只读身份枚举确认当前无ProjectHealthStudio/8766监听；未操作历史用户实例。两个PowerShell版本已分别确认。
- 61.3 worker冻结三个构建/测试文件，主代理独立复跑PS5.1与7各15passed、两版validator均exit0，并把原始日志及命令/退出码留在新build-safety目录。独立reviewer只读审查进行中；尚未提交。后端初审要求状态GET锁副作用前同样校验路径，避免启动后链路替换向外部写锁。
- 61.3独立reviewer结论无阻塞，主代理核对三个文件暂存范围后提交 `f242c45`。构建worker转为仅准备新ignored原生launch/dispatch/句柄watch helper，不启动EXE；后端与前端仍在实现。
- 后端61.1冻结：149passed/1既有symlink skipped，12个真实Windows junction场景全部通过；主代理已读源码与用例，独立reviewer最终审查中。后端worker转为只准备native-qa合成夹具和隔离故障方案，与构建worker分工，不启动GUI。
- 前端61.2复审发现列表失败被reset清成普通空态，worker修复并增加生产failList顺序行为回归；主代理复跑33passed及Vite build成功，日志另存61-2-fix-root，保留首版记录。当前等待独立reviewer最终结论后分别提交61.1/61.2，再继续61.4。
- 61.2最终独立复审通过，确认失败操作顺序、A/B/C详情、列表过期与显式工作区打开契约一致；限定三文件提交 `c83c567`。R01审查继续，原生夹具/helper只准备不启动，61.4等待前端负责人新turn。
- 61.1独立审查无阻塞，限定后端三源码/两测试提交 `4d3102d`；至此三个P2各自完成实现、测试、审查与独立提交。B已开始61.4，两次读取结束时再次核对current，失败保留核对入口；A/C继续仅准备隔离原生验收，尚未build或launch。
- 为真实QA方案检查发现后台worker claim_next仍有jobs/lock叶被替换后的写锁缺口，首补control检查不覆盖内部poll。A已暂停fixture扩展，转为jobs.py/test_jobs.py共用锁边界补丁，61.1回到补充实施；保留4d3102d历史，不以首补测试宣称完整收口。
- 三位worker短暂usage错误停下；15:31Z实时只读usage表明ordinaryUsageAllowed=true、5h0%/weekly91%，已原模型恢复各自未完成任务，未reset/购买/换模型。尚无新EXE或GUI；C仅helper静态验证、B仅61.4、A仅后台锁补丁。
- 61.4四文件代码独立审查通过，主代理保存raw复跑38passed/build exit0；worker原日志实际为摘要，报告区分保留。提交前B只补outer旧pair在新pair成功后迟到的行为覆盖，不改已审查生产代码，不提前61.5。
- 61.4最终补验39passed/build exit0，旧success与旧error两pair迟到均stale，不覆盖新提示；主代理复查原始61-4-final日志、用例与暂存范围后限定四文件提交 `c6088d4`。B另turn开始61.5活动任务/中性block文案，也限定修desktop bridge的busy通用消息；A不动desktop文件，继续内部锁补丁。

## 2026-10-02：计划61，用户实际启动无数据

2026-10-02完成状态：普通用户最近工作区已恢复，空参数、默认8766的正式EXE读出15运行/230月记录；原生与浏览器视觉及交互均由子代理验收，源数据和四份EXE哈希不变。当时父30624/子42304留给用户使用；次日补充开工快照已确认不存在，不再将其视为当前实例。报告与两张原样截图见[Plan61修复记录](docs/experiments/desktop_empty_data_fix_2026-10-02.md)。以下保留调查时点记录。

- 用户附图报告桌面零运行，要求修复；开工`026c102`，工作树干净。沿用本项目gpt-6-luna / max子代理配置。
- 首轮后端worker只读定位当前EXE/服务/API/工作区和快捷方式；前端worker定位源码根选择和空态入口；主代理负责审查、计划和保护已有成果。此阶段未修改偏好或关闭用户程序。
- 已确认当前Plan60窗口、PID36928、8766监听及真实API0；快捷方式指向的交付根仍15运行。最初逻辑默认目录读到的2运行随后证明在Codex包LocalCache，该观察不能代表普通用户文件视图。
- 主代理限定PID的沙盒外CIM核对bare启动与Explorer父链；子代理按应用正规bootstrap确认live files/0run/idle。同冻结包在隔离profile和不同cwd的A/B/C均2run，未复现0；所有测试仅精确自启PID受控清理，不计自然退出。
- 用户确认直接双击EXE。原用户进程的四个非秘密变量证明普通LOCALAPPDATA且没有root/backend覆盖；ACL与真实路径句柄揭示sandbox重定向。root调用现有helper保存最近目录后仍映射至LocalCache，保留失败边界，未把逻辑回读当普通用户修复成功。
- 显式8767候选的15运行与四个真实浏览器页面由前端子代理验收通过；backend已受领正常Explorer有界配置恢复、原用户实例身份控制重开及原生复验，frontend待新bare8766做最终视觉复验，独立reviewer复核物理路径和事实一致性。最终普通用户修复仍待验证。
- 08:30:12Z普通Explorer helper成功确认StarryConnection、真实最近配置此前不存在，应用函数写入两字段并读回Plan60 workspace，最终文件canonical确为正常LocalAppData而非LocalCache。独立reviewer核对相符；写前父canonical加强、已有偏好复读及bare15和原窗口重开继续。08:29Z数据/四EXE/快捷方式哈希及产品Git差异保护复核通过。
- 08:34:40Z第二个Explorer helper只读核对parent/file canonical、两字段和值，未再次改偏好；父目录前置检查及重复读取分支问题已在ignored验收helper修正，独立审查通过。代理短暂usage limit后，root只读额度接口显示ordinaryUsageAllowed=true/5h0/weekly76，按用户“继续”恢复原代理，未调用重置卡或购买能力。
- 10:04Z普通Explorer只port18768的冻结包实际读出15运行/230月记录/正确来源和版本，父41852/子34668及listener匹配；root公共runs另验200/15。初次harness日期转换失败保留，子代理在同一实例补证、无重复启动。原8766重开和最终视觉继续，测试进程归执行者精确清理。
- 原8766 fresh身份/idle核对后由Sky关闭，旧36928/42372消失；原exit code未知、不推断0。10:18Z正常Explorer空args可见重开，新的默认8766由普通用户子42304/父30624运行，API15/230/正确来源与版本通过。18768及8767测试实例已精确清理并独占绑定释放，用户新窗口保留；frontend与backend继续最终browser/native复验，root同步README/Windows指南及报告。
- 10:21Z新普通用户默认8766真实浏览器四图/交互全部通过，frontend逐张查看、四类错误0、正式资源SHA匹配，headless关闭用户服务保留；root按字节保存五个月页面图到docs，哈希一致。backend已Sky激活fresh实看15运行原生新窗，正在保存记录；默认启动的RuntimeException已查为listener_pending重试标记。最终审查、保护复核和限定提交继续。
- 10:27Z原生截图/JSON完成，子代理实际查看django/django 2025年12个月健康卡；root只核哈希并原样保存JPEG。最终保护复核60源/59目标/四EXE/快捷方式全不变，产品无差异；限定六份Markdown与两图收口，用户窗口继续运行，停止本轮开发。

当前软件状态（2026-10-02）：桌面优化计划57–60已完成，正式0.2.0包及真实快捷方式可用；最后Python全量526passed/1skipped/2warnings、前端26项通过。真实浏览器与原生视觉/交互均由gpt-6-luna/max子代理执行，主代理审查并完成限定提交。当前入口与完整台账见[本轮交付报告](docs/experiments/desktop_optimization_delivery_2026-10-02.md)。下面按各轮时点保留历史。

## 2026-10-01：计划 56，实际桌面使用问题修复

- 用户反馈 EXE 看板无数据且筛选区错位，开工 `d90ed02`、Git 工作树干净。已将数据根/API/结果数量只读审计、前端最小修复、真实视觉与打包复验分配给三个既有子代理；不操作用户当前程序。
- 视觉子代理实际查看用户截图：标签大致齐平，但运行结果控件比月份控件低约 44 px；截图为空运行、空月份状态。数据根与已有结果计数待只读核实，不以此前隔离样例验收代替本轮实际场景。
- 前端子代理已完成 App.vue/styles.css 两文件最小修复，21 项前端测试、构建及 diff check 通过；视觉子代理准备复制最小真实 curated 结果到独立 QA 根，对宽窄屏及实际月份筛选复验。数据审计已确认仓库 15 组、默认根 2 组文件存在，正在核对真正能被 API 列出的数量与数据接入方式。
- 数据只读解析现已通过，真实月份为 2024 年全年；另确认 cwd dotenv 会影响 API provider 的作用域缺口，已委派独立后端 worker 做最小修复及兼容测试。交付入口采用新 workspace 的 15 组真实结果副本，排除凭据/raw/annotations/reports，源数据保留；R 准备 59 文件/hash 清单，B 已隔离启动两组真实数据 API 进行视觉验收，最终 EXE 等后端冻结后打包。
- 后端修复经独立复核后提交 `c44a700`，仅含 data_access.py/test_app_roots.py。显式根请求跳过 cwd dotenv，但保留显式本地/普通 API MySQL；相邻测试 30 passed，全量 Python 477 passed、1 skipped，退出 0。交付快照 59 文件、365,332 bytes，manifest 与原文件/副本逐项哈希一致；前端实际视觉及新包验收仍在进行。
- 新候选独立打包完成：`dist/windows-plan56-20261001/ProjectHealthStudio.exe`，0.1.0，18,147,702 bytes，SHA-256 `DFC04FF780AE87BB7FFE6CE9DA8194B5F813EA64A98B6217C6500DDFE1CF4B8D`；同目录显式 workspace 的原生 `.lnk` 参数/工作目录已核对，旧包哈希及 59 文件未变。受限测试进程中的 Chromium GPU 访问拒绝经正常本机运行边界解决，有数据宽/窄页面已实测并查看截图：控件 top 377/377、差 0px，390×844 下 document/body 宽 375，无横向溢出。空态和新 EXE 实机展示仍待完成；早期 harness 错误及 cleanup event 未观测记录保留，不计整轮 PASS。
- 空态独立 e7b 宽/窄页面实测通过，e8 进一步实际点击两按钮分别进入新增分析与使用说明；无非 GET 或外部 HTTP 请求，控制台错误 0，精确 PID 与 8774/9235 收尾证据通过。C 查明此前 cleanup 误报是将 signal 终止时的 null exitCode 当作未确认退出，监听注册没有过晚；失败原记录保留。前端修复已单独提交 `1b4e5cf`，范围仅 App.vue/styles.css；当前只剩新 EXE native 15 运行展示、正常关闭及最终文档/Git 收口。
- 新 DFC 包原生窗口实测通过：API 列出 15 个分析运行，默认 Django 的 12 个月可见；切换 FastAPI 并筛选 2024-01 至 2024-05，明细变为 5 行，baseline 88.7、calibrated 89.2，运行/月控件对齐。子代理实际查看截图与 AX，保存 `build/acceptance/plan56-native-20261001-f1/native-fastapi-2024-01-05.jpg`。Alt+F4 正常关闭后，EXE 与 launcher 均自然 exit 0，watchdog 未介入，候选窗口/进程为 0。pywebview 另有删除已不存在临时目录的 WinError 3 清理警告，如实保留，不计为零运行警告。
- C 独立只读复核新旧包身份、原生快捷方式、manifest 和 59 个源/目标文件：每项哈希一致、缺失 0；4 个修改源码文件按 8 类高置信敏感特征扫描为 0。README 更新当前 Plan56 入口；两份桌面文档及最后链接、收尾核对继续完成。
- 原生收尾完整证据已补齐：正常关闭后 launcher 与 EXE 均不存在，同镜像路径进程为 0；8774、9235 独占绑定成功后立即释放。新 workspace 的 59 个 curated 输入与启动前逐项哈希一致，0 缺失、0 差异。没有再次启动旧实例或改动用户数据。最终文档提交限定 README、Windows 指南、Plan56 报告及根三份规划文件，提交前完成链接/敏感特征和暂存范围核对。
- 最后文档子代理触发额度限制，root 接手剩余纯文本检查；真实浏览器/原生视觉与交互验收此前均由子代理完成。最终 6 份 Markdown 的本地链接与锚点核对通过，8 类高置信敏感特征计数均为 0；没有读取真实环境、数据正文或浏览器 profile，没有使用重置卡。代码与包保持冻结，Plan56 完成后停止本轮开发。

## 2026-10-01：第二阶段完成

- 用户明确回复“点了”，确认点击本轮 SDK 超时提示的“确定”；完整提示、真实 SDK 异常、自然 ExitCode 1、watchdog 未介入及进程/端口释放的验收链经 C 独立审核闭环。计划 54 确认记录已独立提交为 `11332b2`；B 同步两份桌面文档，另一子代理同步八份交付/状态文档，root 更新根三份规划。
- 计划 55 最终复核通过：21 个白名单文本未发现真实秘密，两个广义赋值候选均为合成测试夹具；14 份 Markdown 的 209 个相对链接无缺失目标或断锚，两个外链只计数且未联网验证。源码基线 `e988849`、新旧包身份保持不变；六个指定构建/验收路径均被忽略，工作树与暂存差异空白检查通过。最后文档提交限定 11 个 Markdown 文件；计划 46–55 实施与验收完成，停止开发。

### 人工确认前的验收与提交记录（历史）

- 最新手动复验已取得完整原生 timeout 提示截图，B 实际视觉核对通过并保留 PNG（SHA-256 `BE769D111CA4DAFC289349812A5F69C1B1DE199CFB66E61CE9E17A598C9333C9`）。同 DB5 候选 PID 38316 于 `08:12:40.7401034Z` 启动、`08:13:20.3232557Z` 自然退出，应用 ExitCode 1，watchdog false、tree kill 未请求，stdout/stderr 捕获完整；wrapper 退出码 0 单独记录。C 于 `08:18:46Z` 独立确认候选及 launcher 40540 已不存在、同路径候选计数 0、8774 独占绑定成功后立即释放。onefile 子 PID 和点击时刻未记录；已向用户询问截图后是否点击“确定”，等待操作确认再收口计划 54/55。产品源码相对 `e988849` 无变化，旧包 SHA 仍为 803F、候选 SHA 仍为 DB5；本轮仅修复忽略 QA 根内的启动助手并记录实测。
- 最新记录提交前的独立复核：21 个限定文本的 GitHub/PAT、AWS、PEM 和长 Bearer 特征均为 0，两个宽泛赋值候选仍仅为合成测试夹具；14 份 Markdown 的 202 个相对链接和标题/显式 HTML 锚点无缺失或断锚，另有 2 个外链。相较此前 199 个相对链接，本轮文档差异净新增 3 个链接；七个源码/测试文件相对 `e988849` 无变化，工作树和暂存空白检查通过。提交范围限定 B2 两份文档、root3 规划文件与新增完整提示 PNG 六项，保持点击确认待回报。
- 前轮限定文档复核：21 个文本未发现真实秘密，两个广义候选仍为合成测试夹具；14 份 Markdown 的 199 个相对链接无缺失或断锚。文档时间线已区分自动窗口识别轮与人工协助轮，明确 watchdog/操作员的清理责任并校正旧轮 UTC 日期；源码差异和 diff check 均为 0。计划 54/55 的 SDK 确认退出门未通过，继续保留未验收状态。
- 本轮桌面补验记录由 root 独立提交为 `63e8561`，范围仅含 Plan54 专项记录及 Windows 指南两文件，暂存清单与 diff check 通过。root 另核对新旧 EXE 大小/SHA 均未变，源码、测试、脚本和前端相对 `e988849` 无变化；R 只同步八份总状态文档并复核本轮修改，计划 54/55 继续待真实 SDK 确认退出证据。
- 旧版关闭后，第四轮完整可见启动器仍未得到 Sky 唯一目标；没有点击，精确清理后进程与 8774 归零。用户同意人工协助后另开同 DB5 包：04:27:22Z 启动，04:29:28Z 的两进程存活、8774 TCP 失败/独占绑定成功；未收到截图或确认，04:39:22Z watchdog 只清理父进程，重定向流因残留子进程延迟终态。04:42:57Z 按路径及启动时间精确清理子进程，04:42:58Z 复核进程 0、8774 释放。C 独立审查完整 launcher/meta/timeline，确认 ExitCode -1、watchdog true、无用户确认，不能通过 SDK 提示自然退出门；没有源码或用户数据改动。
- 用户回复“已关闭”后恢复收尾：开工 HEAD 为 `607f3d5`，工作树干净；原旧版 PID 29376/40380 均已不存在，8766 独占绑定成功，目标已恢复 active。B 只补同一 DB5 候选的 SDK 提示确认/自然退出，保留完整本轮启动器和时间线；C 独立只读复核退出语义及新证据，R 按原计划准备完成审计。源码、旧 EXE 文件和用户数据保持原状，所有视觉继续由子代理执行。
- 最终扩展白名单检查覆盖 21 个指定文本文件：真实秘密 0，两个候选均为脱敏测试合成夹具。196 个相对链接无缺失/断锚，diff check 无空白错误。root 另核对原包、新候选、唯一名 SDK 副本、旧截图归档和前端 dist 五项均被 Git 忽略；源码与测试相对 `e988849` 仍无变化。计划 55 自动检查通过，整体交付仍等待计划 54 最后的真实 SDK 确认退出。
- 当前桌面证据单独提交为 `d203d0a`，提交范围精确为 Windows 使用说明、Plan54 专项报告和六张 DB5 候选截图；六张哈希由视觉子代理及 root 分别核对一致，暂存边界和空白检查通过。该记录保留 SDK 确认退出未验，计划 54/55 尚未完成；源码相对 `e988849` 无变化。
- SDK 最后一个确认退出门槛受 Sky 窗口识别限制。第三次使用同 SHA 的唯一名 QA 副本，独立根/8774 与进程局部缺失 Runtime 配置不变；启动约 49 秒后仍无可由 Sky 选择的唯一候选窗口。已精确清理本轮 PID 39580/40072，8774 释放，旧用户程序保持原状；退出码 -1 是 operator cleanup，不计自然退出。只读编排审计没有找到可复现的最小修正。已请求用户正常关闭旧版后告知，以便子代理继续最后隔离复验；收到回答前不启动新测试实例或操作旧窗口，其余交付检查继续。
- 当前收尾状态：计划 46–53 已完成；最终候选的 native 六个月完整分析与标题栏正常关闭、browser 页面与提示确认自然退出已通过。SDK 真实故障下的超时提示和服务安全停机已通过，仅剩该提示的确认退出补验及计划 55 的最终文档/扫描/Git 收尾。源码保持 `e988849` 冻结，用户旧 EXE、数据根和运行进程未受影响。
- SDK 故障来自进程局部缺失 Runtime 路径，日志确认 `CreateAsync` 抛出 `FileNotFoundException / 0x80070002`，实际页面走 30 秒初始化超时说明；这不证明系统物理缺少 Runtime，也不证明 SDK 失败事件回调分支被触发。提示期间服务已停止且 8774 可独占绑定。watchdog 和 operator cleanup 不算用户确认退出；当前 Sky inventory 缺少新候选窗口，正在只读核对唯一目标恢复方式，未进行窗口旁路操作。
- browser 第二轮复验已完成：真实使用说明页与原生运行提示均可见，19:55:18.985Z 点击确认后 19:55:20.185Z 自然退出，ExitCode=0，watchdog 未介入；随后候选进程为 0、8774/9235 独占绑定通过。第一轮 watchdog 时间竞态仍保留为历史未通过的退出证据。

### 本轮实施与验收过程记录

- 最终候选 native 已实际完成六个月合成分析、13 指标、两套健康度、看板跳转和标题栏正常关闭；本轮生成结果保留。browser 首轮已进入页面、使用说明及原生运行提示，但三分钟 watchdog 的实际停止分支与确认点击存在时间竞态，未将其计作自然退出；使用相同候选、新隔离根和更合理的有界交互窗口复测，记录 UTC 与 watchdog 是否介入。默认 TCP/CIM 查询的权限拒绝也不能作为“监听为空”的证据，后续以明确身份、HTTP 和 exclusive bind 相互核对。
- 独立只读审计确认计划 46–53 的必要边界与验收证据闭环：纯本地预检、默认只读、同根串行租约、启动只恢复不执行 queued、显式失败重试和真实 Ctrl+C 均有依据。审计最初仅从 10 月 1 日四态报告判断成功/部分失败/失败/重试缺证据，随后定向核对 9 月 30 日实际浏览器报告及对应合成任务的 id/status/retry_of 后纠正结论；两日证据共同覆盖所有必要页面状态，没有用 API 或状态映射测试替代视觉验收。
- 使用说明联网边界单独提交为 `e988849`，仅修改 `UsageGuide.vue` 三处文字。明确创建及重试失败任务会联网，运行前检查不联网、不写任务；修后前端 21/21 测试及同源生产构建通过。包含该文案与 `d3f0980` Python 修复的新候选 EXE 已在独立目录重建，18,119,852 字节，SHA-256 `DB5AFD06035EDB545E540D067B1574C486FE26CC27019F6BC3D70382C5AF97F5`；默认完整离线流程、浏览器模式及 SDK 故障正在针对该包实机验收，用户旧包未覆盖。
- 修复后最终源码回归 `d3f0980`：474 passed、1 skipped、2 warnings（49.42 秒）；compileall 与 12 条 CLI 帮助全部退出 0，无新失败。新候选原生空态、使用说明跳转和正常关闭已通过，但完整离线任务、浏览器回退和 SDK 故障仍须对应候选实机证据，不以旧包结果替代。
- 计划 52 专项页面报告及七张合成截图单独提交为 `b395e4e`，链接及原图哈希核对通过；结合已有任务中心/资料库/诊断验收，计划 52 完成。桌面修复单独提交 `d3f0980`，仅含两个实现/测试文件，31 项定向回归与独立源码复核通过；候选 EXE 已生成于独立目录，用户原包哈希保持不变，实际运行复验进行中。
- 两位验收子代理短暂因 usage limit 终止，随后只读额度接口显示两个窗口 usedPercent 均恢复为 0，代理已按原授权恢复；未调用重置卡或购买工具。计划 52 的唯一新 QA 根四态流程已退出 0，实际 job_id 状态与 DOM 一致，390 × 844 无整页溢出，控制台/运行时/本地请求失败及外部 URL 为 0；专项记录整理中。
- 计划 54 的 UI Timer 修复已通过 28 项定向测试，但 root 复核发现失败提示显示时本地服务尚未关闭，已要求将错误提示延后到服务停止后，并补充分支与清理测试；新候选 EXE 尚未构建验收。
- 真实 WebView2 SDK 故障注入暴露桌面缺陷：异步 CreateAsync 初始化失败未传到入口异常处理，EXE 留白窗且本地服务持续运行。已关闭本轮失败窗口并核实自有进程/8774 释放，保留用户旧窗口；worker 独占桌面入口与对应测试做必要修复，最终候选包和全量回归须覆盖该修复。
- `2508a5f` 当前快照的全量 Python 回归为 470 passed、1 skipped、2 条既有依赖警告；前端 21 项测试及同源构建通过。Vite 有既有大 chunk 警告，未引入新优化范围。桌面新修复完成后再重跑最终 Python/编译/帮助检查，现快照不作为最终源码验收。
- 最终 pytest 首次隔离 cwd 收集退出 2：`scripts.serve_offline_github` 缺少仓库根的导入路径。保持空 cwd 与数据/凭据隔离，仅为测试进程显式补充仓库根及 `src` 到 `PYTHONPATH` 后重跑；不因此修改项目源码或测试配置。
- 计划 54 的原包独立实例已通过 `--browser` 实际页面、帮助页点击和原生确认退出：首次提示截图为黑图，精确激活后清晰截图可见文字与按钮；点击后自有 EXE 进程及 8774 监听已释放。旧用户窗口保留。Runtime 初始化故障及包含新修复的候选包复验仍待完成。
- 恢复修复经独立只读复核后单独提交为 `2508a5f fix(app): recover abandoned jobs on startup`，提交仅含两个实现文件和两个测试文件；68 项定向测试通过。新的计划 55 子代理开始当前代码的离线回归，pytest 使用空隔离 cwd 与仓库配置，既避开真实 `.env`，也保留合成 `.env` 测试。
- 启动恢复最小修复及四个边界回归已就绪，worker 定向运行 application/jobs 与 control API 测试为 68 passed、2 条既有依赖警告；四文件正在独立只读复核，尚未以此替代四态真实页面验收。计划 54 的受控 CDP 模块已提供给计划 52 复用。
- 新后端修复的 EXE 将构建到独立候选目录，不覆盖用户运行中的原程序。
- 计划 54 已在独立 Chrome profile 中定位隔离 EXE 的 `--browser` 本地页面；页面交互和原生确认退出仍在验收中。早期浏览器启动模板缺少尾部 `&`，触发 Python 的同步 GenericBrowser 等待；该编排问题已更正，未修改桌面业务代码。最终含新后端修复的 EXE 将构建到独立候选目录，不覆盖用户运行中的原程序。
- 计划 52 的新长 CDP 脚本写入遇到 Windows 命令长度限制，尚未启动 app/fixture/Chrome，故没有新状态页面证据或遗留辅助进程；已安排复用现有 CDP 工具并采用小文件写入。
- 开工规划记录已独立提交 `1329070`，只含三份管理文件。计划 52 真实状态方案追踪发现重启恢复触发过晚，已扩大该 worker 的必要后端所有权并安排只读子代理审查既有执行租约，随后再做页面恢复验收。
- 计划 54 的两次编排预检因路径/退出检查问题在启动前停止，没有新增应用进程；改用已确认的忽略路径与精确参数继续，不将编排错误当业务缺陷。专用 Sky 窗口识别能力已恢复，保留此前受保护目标与用户的旧 EXE。
- 用户在确认 52、54、55 尚未完成后明确要求继续完成；目标恢复为 active。开工检查 HEAD 为 `196a391`，工作树干净。
- 分派两个 gpt-6-luna / max 子代理分别负责计划 52 真实任务状态页面和计划 54 桌面回退/Runtime 初始化失败验收，使用独立样例根与本地端口，保留用户的正常 EXE 和数据。
- 计划 55 的最终全量回归在前两项稳定后执行；指定门槛没有证据前不标记完成，不以历史测试或构建代替真实页面验收。
- 前一使用支持任务已将 FastAPI、Django 的 2024 年既有 curated 结果接入桌面独立目录：8 文件共 40,817 B、源未变且目标哈希一致；两个运行各 12 条指标及两种模型各 12 期评分的 API 读取成功。这属于默认桌面主路径，不覆盖本轮剩余验收。

## 2026-09-30：项目进展报告

- 根据用户“给个项目报告，完成到哪了”的请求，新增[项目进展报告](docs/project_status_2026-09-30.md)，以 `c4471ef` 起点快照汇总已实现功能、既有验收、第二阶段 7 个已完成小计划、52/54/55 待验收范围及交付入口。
- 报告由子代理编写，12 个相对链接检查通过；仅只读核对 EXE 元数据与既有验收 SHA，没有运行测试、构建、GUI 或外部服务。三份本轮规划记录同步保留了 IAB 短暂可用后实际补验失败的结果，没有将工具能力核验记作页面验收。

## 2026-09-30：计划 52/54 验收能力复核

- 上一轮已完成 CLI 中断修复与 C3 实机验收，提交为 `a13f670`、`c4471ef`；本轮开始时工作树干净。
- 视觉子代理先读取 CUA inventory，实际 IAB browser ID 为 `2`，成功创建并关闭 `about:blank` 隐藏标签，确认没有遗留 tab；Edge extension 仍报 `nodeRepl.fetch request failed`，未操作被要求停止的 Edge 目标。
- Plan52 四态补验进入下一会话后，两次完整 inventory 均未列出 IAB；唯一一次标准 `cua.createBrowserTab('iab', 'about:blank', { visible: false })` 返回 `Browser is not available: iab`。子代理在服务启动前停止，没有新任务、页面、采集或报告，也没有遗留 live 资源；最终只读核验 8769/18879 无监听。基础空白标签成功仅是当时的工具能力证据。
- Plan54 可行性子代理只读确认当前 CUA 原生接口禁用，旧 Sky 路径的停止限制仍须遵守。子进程配置缺少 Runtime 文件的独立目录是待验证的真实 SDK 故障注入方案，未执行；它也不能证明系统物理上未安装 Evergreen Runtime。浏览器回退/提示确认退出和真实故障视觉仍未验收，没有启动应用或改系统配置。

## 2026-09-30：计划 54/55 验收推进

- 本轮 README、实施方案、阶段验收和完成审计已同步 C3 与最新回归，原历史快照保留；新增 Ctrl+C 专项报告与三份规划记录共 8 个 Markdown 文件。限定常见 GitHub Token、私钥标记和实际用户目录格式的扫描命中为 0，`git diff --check` 通过；验收生成数据、辅助脚本、日志与 EXE 均继续被忽略。整体剩余必要门槛为 Plan52 四态真实页面及 Plan54 回退/Runtime 故障实测，Plan55 等待这两项，真实 GitHub 采集仍受明确授权前置约束。
- Plan53 C3 真正 `GenerateConsoleCtrlEvent(0, 0)` 触发正常 Uvicorn/FastAPI lifespan，退出 130；CLI 固定提示一次，合并 app/helper 日志的 traceback、异常名和 Windows 绝对路径命中均为 0。子代理最终核实自有 app/helper 均退出、18866 无监听，隔离 data 前后均为 0 个文件且元信息摘要一致。CLI 修复单独提交为 `a13f670`，仅含 `cli.py` 与 `test_unified_cli.py`；Plan53 验收恢复完成。
- CLI 的 Ctrl+C 边界修复已通过 48 项定向测试；最新根目录全量回归为 466 passed、1 skipped、2 warnings（51.03 秒），`compileall src scripts tests` 退出 0。原验收 12 条帮助命令在临时 `PYTHONPATH=src` 下 12/12 通过；本开发环境未安装 src-layout 包，裸入口返回模块缺失，不把环境前提省略成无条件可运行。回归后的 C3 实机 Ctrl+C 结果见上方补充。
- 子代理只读检查当前 EXE 的 PYZ 模块表，确认不包含 `project_health.cli`；EXE 哈希仍为 `803F2B38CEB853652B2F21B86DD8F879EE0243DBA3063D9A60DB2667846AD0CD`。本次源码 CLI 修复不改变已验收桌面包，无需因此重建；没有启动或解包 EXE。
- Plan52 新独立实例已启动并确认仅 loopback、源请求全零；文档规定的新建 IAB 标签页入口仍返回 `Browser is not available: iab`，没有页面、任务或采集证据。子代理精确停止自有 app/fixture、确认端口释放并保留隔离根，单项阻断记录提交为 `3efa1db`；真实任务状态呈现仍未验收。
- Plan53 C1 的 Ctrl+C API 调用成功但未证实递送；清理旧实例后，C2 在 Popen 前显式恢复 controller 的 Ctrl+C 处理属性，实际 `CTRL_C_EVENT=0` 触发完整 Uvicorn/FastAPI shutdown/lifespan。C2 随后输出原始 asyncio KeyboardInterrupt traceback，暴露 CLI 中断边界没有固定安全提示的新行为；已由只读子代理定位到 `_app_command` 并派 worker 最小修复/测试。C2 的关闭已核实进程和端口释放；C1 原因仍未直接证明，不以辅助脚本前置修正推断业务缺陷。
- 完成审计子代理对审计基线 `2627cf4` 的计划 46–55 范围、验收和跨计划约束逐条核对，新增完成审计报告；审计时未发现新的实现缺陷。审计补充发现计划 52 的 running/interrupted/cancelled 真实页面呈现、计划 53 的明确 Ctrl+C 收尾缺少充分证据，随后恢复对应验收待补状态，并分别分派独立子代理补验，保留原有已通过实现、测试和运行记录。后续 C2/C3 发现及修复结果见上方记录。新检查不操作已被工具要求停止的 Edge 目标。
- 桌面入口与共享运行时修复已完成：单个应用固定自己的 curated/reports 根目录，打包程序显式使用内置健康度模型配置，关闭时等待自有任务在既有安全边界释放锁。
- 独立只读子代理复核指定变更，未发现额外可复现缺陷。实际构建/运行检查随后发现并修复 Windows 平台环境变量误判和 source `--help` 打开模态提示框两项入口问题。
- 桌面入口修复后、窄屏 CSS 修复前的中间 Windows EXE 已构建，版本 0.1.0、GUI subsystem、18,118,303 字节，SHA-256 为 `4C153918BF382EC0487AC3A1CDF88C37B928C33DF48306F6198CF051981BB255`。子代理静态核对 119 个 CArchive 项与 847 个 PYZ 模块，确认 WebView2、pythonnet、前端和模型配置资源齐备；该版本随后由下述最终构建替代。当时真实 GUI、离线完整任务、浏览器应用和退出收尾仍待子代理验收，未以构建成功宣称页面通过。
- 新增显式 loopback 合成 GitHub REST 样例服务；真实采集、处理、六个月 13 项指标和两套健康度的定向测试通过，重复运行保留历史输出。
- 默认 pytest 曾扫描生成数据目录，已通过 `pytest.ini` 限定 `tests` 并配置 `src`；修复后根目录测试为 465 passed、1 skipped、2 条依赖弃用警告。跳过原因为 Windows 当前无法创建目录符号链接。
- 前端离线测试 21 项通过、生产构建成功。统一 CLI 帮助与 source 桌面帮助通过；完整命令和其他检查由第二阶段验收记录汇总。
- 根据用户最新分工，后续全部视觉与交互校验交给子代理，主代理协调、复核证据和提交边界。未访问真实 GitHub 或启动 Docker/数据库。
- 桌面子代理重新核对了旧 source `--help` 的唯一残留进程、父进程命令、启动时间、窗口、子进程和监听，随后仅停止该残留进程。浏览器应用与 loopback 样例服务已在同一受控启动中使用一致的临时合成凭据，等待真实页面验收；没有读取或修改真实凭据。
- 浏览器子代理使用 hidden in-app browser 完成纯预检零采集请求、显式创建后真实离线成功任务、六个月 13 项指标展示、数据仓库和刷新后哈希保留。390 × 844 看板复现整页横向溢出（clientWidth 375、scrollWidth 401），该项未通过，已交由同一子代理定位、最小修复并回归。
- 运行时修复经独立代码复核与最新 79 passed、1 skipped 定向测试后，单独提交为 `010fb33 fix(app): isolate instance data and drain active jobs`，仅含 11 个实现/测试文件。桌面壳、前端修复和交付文档未混入。
- 离线 source 样例服务、真实采集链路回归测试与 pytest 根入口已单独提交为 `fb620eb test(app): add reproducible offline source acceptance`，仅含三个验收工具/测试文件。它属于计划 55 的可复现基础，不代表整体交付验收完成。
- 浏览器已验收混合任务的部分失败与失败子集重试：原任务成功仓库不进入新重试任务，固定不可用仓库返回 404，原成功任务与混合任务历史保留。
- 窄屏溢出根因已定位：月份筛选器的 min-content 撑宽 controls 单列网格。子代理仅在 `frontend/src/styles.css` 调整窄屏列为 `minmax(0, 1fr)` 并允许直接网格子项收缩；等待生产构建后的真实页面回归。
- 受控外沙箱启动已能由 Sky 定位打包程序的真实 `Project Health Studio` 窗口；页面状态工具仍在恢复观察，原生交互没有提前标记通过。
- 恢复观察发现原生窗口此前最小化；激活后实际画面为白屏，桌面 UI 未通过，已交由桌面子代理继续诊断和最小修复。浏览器窄屏 CSS 已通过 21 项前端测试与生产构建，等待隔离应用资源更新后的真实回归。
- 最新默认根目录 Python 全量复验为 465 passed、1 skipped、2 warnings（51.06 秒），编译、12 个 CLI help、9 个 PowerShell AST 和 diff 检查通过。28 个白名单源码/配置/文档凭据模式命中为 0；路径模式命中经复核均为 Home 键文案误报或示例占位，实际个人路径为 0。未读取 `.env`、真实数据或标注资料。
- 真实桌面标题栏关闭后，窗口、自有进程及 8766 监听均释放，正常退出路径通过；真实页面白屏仍待诊断。为并行推进，浏览器应用和样例服务生命周期已移交浏览器子代理，原生应用生命周期仍归桌面子代理。
- 原生首帧观察已澄清：恢复后的第一次截图为白屏，稍后同一窗口显示完整深色中文看板；CDP document complete、页面/资源/本地 API 200。该轮没有修改 Vue 或桌面业务代码；最终 CSS 版 EXE 的完整原生离线任务仍待验收。
- 窄屏修复经最终生产资源真实页面回归后，单文件提交为 `8b34b49 fix(frontend): keep dashboard filters within narrow screens`。390 × 844 下页面 clientWidth/scrollWidth 均为 375，月份筛选、重置、图表与宽表局部横滚通过；1280 × 720 无整页横溢。成功、部分失败及失败子集重试的三条任务历史经重启保留，控制台 warn/error 为 0。截图只保留在子代理工具记录内，不虚构仓库截图路径。
- 最终 Windows EXE 版本 0.1.0、18,118,557 字节，SHA-256 为 `803F2B38CEB853652B2F21B86DD8F879EE0243DBA3063D9A60DB2667846AD0CD`，资源包含最终前端 CSS 与模型配置。桌面源码哈希与全量 465 项通过的版本一致。
- 桌面子代理在最终 EXE 默认窗口完成 `fixture/studio-demo` 全流程：本地预检前后五类源请求均为 0，明确确认后完成 1 个任务，五类源各请求 1 次，生成 6 个月 × 13 项指标及各 6 个周期的两份健康度结果；任务中心跳转到看板成功。标题栏 X 关闭后窗口和完整自有进程树退出、8766/46281 无监听，正式启动参数没有远程调试标记。
- `--browser` 只实际确认“浏览器应用运行中”原生提示出现；Computer Use helper 因无法确定 Edge 当前 URL 要求停止。子代理没有继续窗口输入或更换工具绕过，回退页面、提示框确认退出和 WebView2 缺失的实际故障场景保留为未验收，相关生命周期已有单测覆盖但不替代实机验收。
- 已重新核验本轮 app/fixture 的可执行文件、参数、启动时间和进程关系后完成精确收尾；最终 PID 7612/35952/2172/40700 均无存活进程，8766/18769/46281 均无监听，隔离数据保留。未访问真实 GitHub、Docker 或数据库，未读取或修改真实凭据；普通额度恢复后继续调用子代理，未使用重置卡。
- 桌面实现经最终独立只读子代理审查，未发现可复现的交付缺陷；随后提交为 `0669128 feat(desktop): add Windows application shell`，仅含 12 个桌面源码、测试、打包、依赖和使用说明文件。实现与最终 EXE/测试源码哈希保持一致，备用路径未验收项如实保留，计划 54/55 未标记整体完成。

## 2026-09-30：计划 54 继续实施

- 开工核对 HEAD `db6ae53`，工作树只存在上一轮新增的桌面打包文件；没有桌面入口实现，没有活动子代理，未把旧会话中的实施意图视为完成。
- 已确认当前环境安装 pywebview 6.2.1、PyInstaller 6.22.3、pythonnet 3.2.0；上轮 pip 因沙箱缓存写入被拒后，经授权提升安装成功。默认 requirements.txt 未增加桌面依赖。
- 分派 gpt-6-luna / max 子代理分别负责桌面入口、可选打包层和共享服务的目录/退出语义审计；各自有明确文件范围。
- 当前 8000、5173、8765、8766 均无监听。真实程序验收使用本轮独立进程与隔离样例目录，不启动 Docker 或访问 GitHub。
- Windows computer-use 初始化及窗口列举成功，可用于真实打包程序页面操作；尚未启动或验收桌面产物。

## 2026-09-29：计划 53 单端口应用启动器完成

- 新增 `python -m project_health app`：固定绑定 `127.0.0.1`，默认端口 8765，支持 `--no-open` 与显式本地端口；缺少前端构建、非法地址/端口、端口占用和启动失败均返回安全错误。
- FastAPI 单进程提供 `frontend/dist`、SPA 页面回退、只读查询 API 与受保护控制 API。随机会话值只注入非缓存 HTML，不修改构建文件；严格 Host/Origin/session、静态路径边界和 API 404/405 语义均有测试。
- 真实 HTTP 验证首页、静态资源、health、15 个已有运行、控制能力和纯本地预检为 200；鉴权/来源负向请求返回 401/403，未知 API 返回 404，重复实例拒绝，runner 保持未启动。
- Codex in-app browser 验证任务空态、设置诊断、hash 刷新、桌面和 390 × 844 窄屏；无整页横向溢出，console warning/error 为 0，没有创建任务或访问 GitHub。
- 全量 `python -m pytest -q tests` 为 429 passed、1 skipped、2 条既有依赖弃用警告；前端 21 passed，compileall 与生产构建通过。受控中断完成 lifespan 关闭和端口释放，既有 8000/5173 服务未受影响。
- 下一步：计划 54，Windows 桌面程序。

## 2026-09-29：第二阶段继续实施

- 三个只读审计子代理分别负责后端编排、前端工作台和应用安全设计，但均在开始审计后因当前 Codex 子代理额度不足退出，未产生可用审计结果或文件修改。
- 未自动使用重置卡，也未等待额度恢复；主任务继续按当前代码和测试证据实施计划 47。
- 计划 47 新增 `project_health.application`：纯本地预检、GitHub URL 规范化、在线单/多仓端到端编排、既有本地批次分析，以及不含绝对路径的结构化结果。
- `ingestion.batch` 新增接受已校验 `BatchConfig` 的 `run_batch_config`，原 `run_batch(config_file)` 保持兼容并复用该实现。
- 新增 `tests/test_application_analysis.py`；补齐异常 URL、纯预检、缺少 Token、在线编排、重复运行、本地批次和路径逃逸边界。最终定向验证 59 passed，当前全量测试 308 passed、2 条既有依赖弃用警告，compileall 通过。
- 一次 URL 边界补丁因把测试文件上下文误写在同一文件更新段而未应用；读取精确片段后拆成两个文件更新，未产生部分修改。
- 下一步：计划 48，统一 CLI。

## 2026-09-29：计划 48 统一 CLI 完成

- 新增 `project_health.__main__` 与 `project_health.cli`，统一入口为 `python -m project_health`。
- `doctor` 只做 Python、源码布局、数据父目录可写性和当前进程 Token 状态检查，输出明确记录 `network_checked=false`，不会创建目录或访问网络。
- `analyze` 支持 GitHub 仓库在线分析、无凭据/网络/写入的 `--dry-run`，以及按安全 batch ID 处理既有本地批次；`batch` 复用现有批量配置校验和共享编排服务。
- 运行时错误继续使用既有脱敏器隐藏 Token、URL 和本机路径；输入路径错误也经过安全投影。新增统一 CLI 定向测试，CLI/编排/批量/流水线合计 75 passed，compileall 和三个真实 help/doctor/dry-run 冒烟通过。
- 提交前全量 Python 验证为 324 passed、2 条既有依赖弃用警告；四个统一 CLI help 入口、真实 `doctor --json` 和在线请求 `--dry-run --json` 均以退出码 0 通过。
- `jobs`/`retry` 在计划 49 接入持久任务运行器后加入，`app` 在计划 53 接入单端口启动器后加入，避免暴露无实际能力的占位命令。
- 下一步：计划 49，本地任务状态与串行运行器。

## 2026-09-29：计划 49 本地任务状态与串行运行器完成

- 新增 `project_health.application.jobs`：每个任务使用 `data/runtime/jobs/<job-id>.json` 原子保存，schema 校验任务身份、规范化请求、状态、时间、阶段、结果和错误；运行时目录已加入 Git 忽略，仅保留说明文件。
- 状态覆盖 `queued`、`running`、`success`、`partial_failure`、`failed`、`interrupted` 和 `cancelled`。启动恢复只把遗留 `running` 标为 `interrupted`，不自动重跑；重试始终创建新任务并保留原任务和数据。
- `SerialJobRunner` 使用单工作线程和跨进程系统文件锁，避免同一工作区有两个领取者。任务错误在持久化前再次脱敏，不保存 Token、GitHub 原始响应或绝对路径。
- 统一 CLI 增加 `analyze/batch --enqueue`、`jobs list/show/run-next/cancel` 和 `retry`。入队、查看、取消、重试均不加载 `.env` 或访问 GitHub；只有显式 `jobs run-next` 领取到任务后才加载本地环境并执行。
- 取消在采集前、采集完成后和流水线开始前响应；活动请求和已进入的本地阶段不会被强制终止。部分失败只重试失败仓库，顶层失败/中断/取消在无逐仓库结果时重试原请求。
- 子代理只读设计审查确认复用现有应用编排与逐仓库结果是最小可靠路径，并指出必须增加运行器排他锁和 `data/runtime` 忽略规则；两项均已落实。后续只读缺陷审查另行记录。
- 缺陷复核指出并已修复三项边界：取消检查与阶段切换竞态、不同任务目录共享同一分析输出时的执行器锁范围、非法 job ID 的 CLI 退出码。对应回归测试已加入。
- 测试审查补充了跨进程输出锁、活动采集期间的延迟取消、中断任务重试和批量入队四个边界；现已用离线回归覆盖。执行器会对 raw、processed、curated、reports 四个输出根分别持锁，任一根共享都会拒绝第二个 runner。
- 相同系统时钟刻度下的新任务会在状态锁内分配严格递增的创建时间，FIFO 不依赖随机 job ID 的字典序。
- 定向测试 `tests/test_unified_cli.py tests/test_application_jobs.py tests/test_application_analysis.py`：74 passed。全量 `python -m pytest -q tests`：356 passed、2 条既有依赖弃用警告；`python -m compileall -q src tests` 通过。
- 下一步：计划 50，默认关闭并受本机会话保护的控制 API。

## 2026-09-29：计划 50 默认关闭的本地控制 API 完成

- 将现有查询端点绑定到只读 `APIRouter`，增加 `create_app(control_runtime=None)`；普通 `project_health.api.main:app` 和其 OpenAPI 不包含控制路由，环境变量不能切换模式，既有 Uvicorn 启动方式保持兼容。
- 新增能力、预检、创建任务、分页列表、详情、重试和取消接口。预检不联网、不写任务；无 GitHub 凭据时返回 blocked，创建和重试明确拒绝且不启动 runner。
- `ControlRuntime.create` 为每次进程生成随机会话令牌并隐藏 repr。控制请求要求精确 loopback Host、有效 `X-Project-Health-Session`；POST 还必须匹配 Origin。没有加入 CORS 中间件，外源 OPTIONS 不获得授权。
- 请求 schema 禁止额外字段，只接受仓库、日期和分页参数；控制层将单任务限制为最多 50 个仓库、`per_page <= 100`、`max_pages <= 1000`。422 响应不回显提交值，任务存储错误只返回通用信息，非法及编码路径逃逸不能进入状态目录。
- runner 采用惰性激活：只有认证后的显式创建或重试在凭据和输入通过后才启动；`/health`、能力、预检、列表和详情不会执行任务。应用 lifespan 只停止本运行时实际激活的 runner。
- 前置架构、安全与测试契约子代理结果已用于设计，并据安全审查建议补上 `max_pages` 与仓库数上限。实现后缺陷、安全和测试复核子代理因额度上限未执行；未自动使用重置卡，改由本地逐项审查和负向测试完成。
- `tests/test_control_api.py`：44 passed，包含真实 `SerialJobRunner` 的离线 HTTP 适配。全量 `python -m pytest -q tests`：400 passed、2 条既有第三方弃用警告；`compileall`、默认 OpenAPI 只读冒烟、diff 和敏感信息检查均通过。
- 下一步：计划 51，Vue 工作台导航与新增分析向导。

## 2026-09-29：计划 51 Vue 新增分析向导完成

- Vue 顶部导航扩展为“数据看板 / 新增分析 / 使用说明”，新增四步向导：数据来源、仓库与窗口、运行前检查、确认执行。页面明确采集 GitHub 活动元数据且不执行 `git clone`。
- 仓库输入接受 `owner/repo` 与标准 GitHub HTTPS URL，逐行规范化、大小写不敏感去重并限制 50 个；日期提供最近 6/12/24 个完整自然月与自定义窗口；高级分页只接受十进制整数并匹配控制 API 的 1–100 / 1–1000 上限。
- 控制会话只从 HTML meta 读取，不进入 URL、文件或浏览器存储；控制请求还要求 API 地址与页面同源。普通 Uvicorn + Vite 的 meta 为空，页面保持只读，运行前检查在本地阻断且不调用控制 API；打开、刷新和切换页面不会访问 GitHub。
- `npm test`：14 passed；`npm run build`：576 modules，通过并保留既有大 chunk 提示。真实 Codex in-app browser 在 1440 × 1000 和 390 × 844 验证步骤、错误聚焦、反向日期、月份预设和只读预检；console warning/error 为 0，两种尺寸无整体横向溢出。
- 控制模式成功创建由 API 封装测试覆盖；真实同源成功态须待计划 53 的单端口入口完成后验收。本计划没有添加 mock 成功结果，没有联网或修改本地数据。
- 下一步：计划 52，任务中心、数据仓库与设置诊断。

## 2026-09-29：计划 52 任务、数据与诊断工作台完成

- 后端能力响应增加应用版本及 `job_state/raw/processed/curated/reports` 五类目录可用布尔值；检查目标或最近存在的父目录，不创建目录，也不返回目录路径、Token 或凭据。该独立后端提交为 `34ad942`。
- Vue 顶部增加“本地工作台”，内部按任务中心、数据资料库和设置与诊断分类。任务中心覆盖七种持久状态、阶段、逐仓库结果、脱敏错误、取消和创建新任务式重试；只在活动任务、前台可见且任务标签打开时轮询。
- 任务后端保留默认 FIFO 分页并新增显式倒序；前端用单次 `order=desc` 请求读取最近任务，避免反转旧页或两次请求间新增任务的竞态。主视图使用 URL hash 恢复；任务状态和控制会话不进入 URL 或浏览器存储。
- 数据资料库直接使用 `/api/v1/runs`，提供真实汇总、搜索和看板跳转。任务结果尚未进入旧列表时会先刷新列表再定位，不显示 mock 数据。诊断只显示固定能力状态和布尔值。
- `npm test`：21 passed；`npm run build`：578 modules，通过并保留既有大 chunk 提示。后端变更后的全量 Python 测试为 401 passed、2 条既有第三方弃用警告。
- Codex in-app browser 验证只读任务提示、7 仓库/15 运行/230 个月份资料库汇总、`FASTAPI` 搜索的 2 个结果、看板跳转、诊断边界与 hash 刷新恢复；390 × 844 下三个分类无整体横向溢出，console warning/error 为 0。
- 当前普通 Vite 页面没有控制会话，因此任务成功态、取消和重试的真实同源 UI 操作留待计划 53；状态与请求契约已由前端离线测试和后端控制 API 测试覆盖。
- 下一步：计划 53，单端口应用启动器。

## 2026-09-28：第二阶段立项与计划 46 完成

- 用户确认把“本地应用工作台 + 统一 CLI”方案列为项目第二阶段，并要求拆成小计划持续实施到完成落地。
- 已实时核对 Git：第二阶段开始时 `master` 位于 `6b86c41`，工作树干净；既有 Uvicorn PID 12280 和 Vite PID 22216 仍只监听 `127.0.0.1:8000/5173`，继续保留供页面验收，不改动其启动身份。
- 新增 `docs/stage2_local_studio.md`，将第二阶段拆为计划 46–55，覆盖共享编排、统一 CLI、任务运行器、受保护控制 API、Vue 导入向导、任务/数据/诊断页面、单端口应用、Windows 桌面壳和最终验收。
- 锁定默认只读 API、显式联网、Token 不落盘、历史数据不覆盖、可选大数据链路不由页面管理等跨计划边界。
- 首次文件存在性检查把 PowerShell `foreach` 结果直接接到管道，触发解析错误；改为先赋值到 `$rows` 后复查，六个计划文件均存在。
- 下一步：计划 47，共享应用编排服务。

## 2026-09-28：计划 45 前端内置分类使用说明完成

- 顶部新增“数据看板 / 使用说明”切换；说明页分为快速开始、页面操作、指标与数据、进阶功能、常见问题，不引入路由、Markdown 渲染器或新依赖。
- 内容从当前 README、开发手册、数据字典和模块说明整理；页面只展示说明，不启动服务、不采集数据、不执行 MySQL/Hive/Spark 操作。实验快照、提交号、哈希、机器路径和敏感信息未复制到日常使用页。
- 分类支持点击及方向键/Home/End，FAQ 可展开，返回看板后原有控制面板恢复；浅色、深色主题均可读。
- `npm run build` 成功（574 modules，沿用既有大 chunk 提示）。Codex in-app browser 在 1440 × 1000 和 390 × 844 验证五类切换、FAQ、返回看板与主题切换；warning/error 为 0，桌面和窄屏页面均无整体横向溢出，分类栏和命令块只在自身区域滚动。

## 2026-09-28：计划 44 MySQL reader 授权验收完成

- 代码提交 `1191f31` 分离 writer/reader，`a918e3f` 增加授权脚本，`a1ecffd` 支持脚本四项配置的进程环境优先、`.env` 后备读取。
- 脚本专项 30 passed；MySQL 相关定向 46 passed、2 条既有弃用警告；当前全量 pytest 282 passed、2 条既有 Starlette/TestClient 弃用警告（41.21 秒）。
- 已在本地 MySQL 8.4.11 对照最终 grants、CURRENT_ROLE 与五项负向探针；10 个固定 API 请求与文件后端完全相等，授权前后四表数据/结构哈希不变。完整证据见[交付验收记录](docs/experiments/delivery_acceptance_2026-09-27.md)。
- 临时随机凭据只存在于 provisioning 进程，未显示、未落盘并已清除，验收 reader 密码不可复用；无盘 provisioning shell 提供六项 `MYSQL_*`，授权脚本自身四项字段进程优先、`.env` 后备。未来每次启用 API 前须生成新 reader 密码并重跑授权，API child 只继承 host/port/database/reader 凭据，不继承 writer/root。本地服务已停止、卷保留、3307 无监听、临时文件已清理。
- 该工作流提供数据库会话权限隔离；共享根 `.env` 中若仍有 writer/root 秘密，Python dotenv 可能把它们加载进 API 进程，因此此边界不等于自动的进程秘密隔离。

## 2026-09-28：计划 43 集成验收与最终交付（历史快照，HEAD `0fee0a5`）

- 计划 43 已完成。本轮在验收时 HEAD `0fee0a5` 对当时工作树重新验收：pytest `246 passed`、2 条弃用警告、20.47 秒；compileall 通过；核心 CLI help 16/16 通过；`npm run build` 通过（约 6.96 秒、571 modules，沿用既有约 1.18 MB chunk 提示）；4/4 Compose `config --quiet` 通过；敏感信息扫描和 `git diff --check` 通过。
- 敏感信息扫描覆盖 150 个 tracked 文本文件，未读取 3 个 `.env*` 文件；高置信 token/private-key/JWT 命中为 0，启发式候选只在两个 ingestion 测试文件的测试内容中，未输出候选值。Compose 校验使用隔离空 `DOCKER_CONFIG`、无环境变量插值，未启动服务。
- 本轮另完成 CSS build 与真实 Chrome CDP 浏览器验收。Plan 35 最终成功 runId 为 `6bdce54e-66d4-49f8-9a35-0f0d17a5081c`。窄屏初始基线右侧越界 `40.796875px`；应用窄屏 CSS 修复后，selector 和打开菜单水平越界均为 `0px`，页面整体溢出 `0px`，两张宽表均可局部滚动。该修复随后独立提交为 `0fee0a5`。
- 桌面截图 SHA-256：`EB23758244DF4EF95A85E1C65B0DE73426B50801DB4A20834476689F3B6B12A4`；窄屏截图 SHA-256：`84D8F9702D4AFEFED145E1A0C7FE812DB89A7168B04A3EE2A215F5AB4ED20694`。本轮没有把浏览器验收写成新的 pytest 结果。
- GH Archive 未接入且对当前指标非必需；本轮未做真实 GitHub live 采集；计划 43 验收时尚未配置数据库级 MySQL reader 授权（后续由计划 44 单独完成）；生产多机、HA 与公网部署未交付。这些均是范围或能力边界，不代表本地验收失败。

## 2026-09-28：计划 35 Hive 验证报告面板真实浏览器验收收口

- 使用受控 headless Chrome CDP、任务专用 FastAPI 与 Vite 完成真实页面操作；数据来自既有 v1 `20260926T155524877Z-0d5c7915` 和 v2 `20260926T164936628Z-d985cc68` 聚合报告，不连接 Hive、不访问外网、不修改报告。
- 默认选择与本地报告列表 API 的最新成功项一致；v1/v2 选择和快速切换均返回真实 HTTP 200。两版页面都核对为 5 个仓库、10 个运行、120 行月度指标、13 个一致性字段、0 差异和源文件校验一致；v2 另显示 2 个实验、10 条仓库运行明细和 80 个源文件，v1 显示既有年度表。
- 通过 CDP Fetch 分别模拟空列表 HTTP 200 和列表 HTTP 503；页面显示相应空状态/失败状态，解除拦截后点击“重新读取”均恢复到成功 v2 报告。验收期间没有请求 `/api/v1/hive/monthly-metrics`。
- 390 × 844 窄屏初始基线右侧越界 `40.796875px`；应用窄屏 CSS 修复后，selector 与打开菜单的水平越界均为 `0px`，页面整体横向溢出为 `0px`，两张宽表均为局部滚动且实际 `scrollLeft` 发生变化。该修复随后独立提交为 `0fee0a5`；桌面与窄屏截图已存入 `docs/assets/acceptance/`。
- JavaScript console 错误、运行时异常、真实请求失败、外部请求和 allowlist 外请求均为 0。Chrome 对主动注入的 503 记录了 1 条预期网络日志；已单独保留，不计作产品运行时缺陷，非预期日志为 0。
- 最终成功 runId 为 `6bdce54e-66d4-49f8-9a35-0f0d17a5081c`。该次运行已应用窄屏 CSS 修复，修复随后独立提交为 `0fee0a5`。任务专用 API、Vite、Chrome 进程均已按身份核对后停止；端口 `18001`、`15173`、`19234` 空闲，临时 profile 和 Vite config 已清理。
- 桌面截图 SHA-256 为 `EB23758244DF4EF95A85E1C65B0DE73426B50801DB4A20834476689F3B6B12A4`；窄屏截图 SHA-256 为 `84D8F9702D4AFEFED145E1A0C7FE812DB89A7168B04A3EE2A215F5AB4ED20694`。
- 本轮新增 CSS build 和真实浏览器验收，并在当前 HEAD `0fee0a5` 重跑全量离线检查；此前 `62f53922` 的 `246 passed` 保留为历史基线。浏览器验收不计入 pytest 结果。

## 2026-09-28：计划 36 在线查询与 Hive Vue 页面验收收口（当前状态）

- Hive v2 固定只读查询路径已完成真实在线验收：Java 网关在容器内编译；Hive、loopback 网关和 FastAPI 联通，`fastapi/fastapi` 与 `django/django` 各返回 12 个月 × 13 项活动指标，并与 curated 数据对照为 0 mismatch。
- Hive Vue 成功态页面使用受控 Chrome 153 CDP 完成真实服务页面验收：选择 v2 attempt `20260926T164936628Z-d985cc68`、实验 `health-v1-2024`、主仓库 `fastapi/fastapi`、对照仓库 `django/django` 和 `2024-01` 至 `2024-12`；记录为 HTTP 200、24 行、18 个表头（含 13 项指标）、5 张汇总卡、3 个图表。console、runtime、本地请求和外部 URL 错误计数来自 CDP 记录，截图不独立证明这些运行时计数。
- 证据截图已存档：桌面 [1440 × 1100](docs/assets/acceptance/hive-vue-live-desktop-2026-09-28.png)；窄屏 [390 × 844](docs/assets/acceptance/hive-vue-live-narrow-2026-09-28.png)。图片用于核对可见选择条件、结果表、汇总卡、图表与窄屏布局；窄屏整体横向溢出为 0，宽表只在自身区域滚动。
- `62f53922` 上的 `246 passed` 是此前全量离线复验基线；计划 43 已在验收时 HEAD `0fee0a5` 对当时工作树重新运行，结果为 `246 passed`、2 条弃用警告、20.47 秒，其他命令结果见本节顶部的计划 43 收口记录。
- 相关服务已停止；Hive 7 个容器为 `exited`，3 个专用 named volumes 保留。该验收仅覆盖当前本地教学拓扑，Hive 样例仍为 `provisional`。

## 2026-09-27：计划 36 首轮实现与离线验收（历史快照，后续验收已覆盖）

- 完成 Hive v2 固定查询网关、Compose overlay、显式启停脚本、FastAPI 查询代理和 Vue 月度活动面板；仅展示活动数据，不计算或展示健康度。
- Vue 只读复核发现“状态 success 但指标 mismatch 或 source hash 校验不合格时仍显示查询表单”的问题；现已把面板门槛与 API 对齐，并提供明确不可查询说明。
- 修正 `stop_hive_query.ps1` 的 synopsis，使其准确说明会停止整个 Hive Compose 栈并保留已有 Hive 数据卷。
- 全量 `PYTHONPATH=src python -m pytest -q tests`：212 passed、2 条既有 Starlette/httpx 弃用警告；API/Hive 定向回归 37 passed；`compileall`、PowerShell AST、Compose `config --quiet`、`git diff --check` 和敏感模式扫描通过。
- `npm run build` 成功（Vite 仍提示 ECharts bundle 超过 500 kB）。Browser 插件不可用，项目也没有 Playwright/Puppeteer，因此未作实际页面视觉/交互验收；Java/Javac 不在当前 PATH，未编译 Java 网关源码。
- Compose 合并结果的安全字段核对：只有网关发布 `127.0.0.1:18765`，Hive 网络为 internal，网关 root filesystem 为 read-only；HiveServer2 没有宿主机发布端口。首次端口计数把 PowerShell `$null` 算作一个元素，随后逐项核对纠正，未据此修改 Compose。
- 真实本地 v2 聚合报告 `20260926T164936628Z-d985cc68` 只读 HTTP 冒烟：Hive 报告列表 200、详情 200 且为 120 月度行；在线查询开关关闭时查询路由返回安全 503。未连接 Hive 或修改输入报告。
- 当时已确认 Docker Desktop 数据位于 D 盘且约有 168.64 GiB 可用，但 `docker info` 读取用户侧 Docker 配置被拒绝，随后 Docker Engine named pipe 也返回 permission denied。该首轮离线阶段没有启动/停止 Docker、创建容器/网络/卷或拉取镜像，真实 Hive 在线查询尚未验收；后续验收已覆盖此缺口。
- QQ 自动化当前不可用，无法通过 QQ 通知上述权限阻断；已在当前对话中直接告知，不尝试绕过权限或弹出额外授权请求。
- 已按计划顺序创建两层提交：`497c7b0 feat(bigdata): add Hive query gateway`、`62868a8 feat(api): proxy Hive v2 monthly metrics`。前端面板、README 和项目管理记录单独归入第三层提交；本地报告和真实数据没有暂存。

# 2026-09-27：计划 36 开始

- 确认工作区干净，基线为计划 35 前端提交 `13ad059`；既有 Hive v2 attempt `20260926T164936628Z-d985cc68` 报告存在且状态为 success。
- 复核既有 Hive 报告 API 白名单摘要包含实验、仓库、运行、窗口和分区记录计数，可用于约束查询；月度指标仍需新增单独 API。
- 已将实现拆为互不重叠的网关/Compose/脚本、FastAPI 代理和 Vue 面板三部分；子代理模型采用用户指定默认 `gpt-6-luna / max`，均不提交代码。
- API 查询代理已新增：功能默认关闭，只允许 loopback 网关地址；按成功 v2 报告绑定 attempt、experiment、repo/run 与 UTC 月窗口，对照仓库最多一个；网关响应必须含固定 13 项指标并通过身份、类型和月份边界校验。
- `tests/test_hive_query_api.py` 定向测试通过（13 passed）；覆盖双仓库排序/身份、窗口、非法选择、失败报告、关闭开关、网关超时脱敏和回包身份校验。
- 当前未启动容器、未连接 Hive、未修改本地实验数据；真实 Docker 查询留待离线验证完成后的安全预检。

# 2026-09-27：计划 35 开始

- 计划 34 按白名单提交为 `3d4ab11 feat(bigdata): generalize Hive experiment loading`；变更只包含 v2 Hive 动态装载、窗口校验、测试和相应文档。
- 开始计划 35：沿用 FastAPI/Vue 现有只读报告体系，增加 Hive v1/v2 验证报告查询与看板面板；不连 HiveServer2、不重算或写入数据。
- 已确认本地存在计划 33 与 34 的真实聚合报告：v1 attempt `20260926T155524877Z-0d5c7915`、v2 attempt `20260926T164936628Z-d985cc68`。
- 用户请求发送 QQ 测试消息并在 action-time 确认发送；Windows Computer Use 工具启动时 `sky` RPC 未配置，重试后桌面应用枚举为空，重置后又遇 Windows sandbox `apply deny-read ACLs` 错误。尚未发送消息，不绕过工具限制。
- Hive API 阶段已完成：增加 `/api/v1/reports/hive` 及版本化详情路由，v1/v2 按 schema 校验并仅返回白名单聚合字段；损坏列表项跳过，损坏详情 500、缺失 404，路径与版本非法 400。Hive 报告保持文件来源，不随 MySQL 后端切换。
- `tests/test_api.py` 定向回归 15 passed。使用真实 v1/v2 报告经 FastAPI TestClient 验证，两条详情均为 HTTP 200，均报告 10 runs、120 月度指标、13 字段且 mismatch=0；未修改源报告。
- 实施中两次文档补丁因标题上下文不匹配而未应用；读取实际标题后已准确重试，未造成文件改动。
- Vue 阶段已完成：新增 `HiveWarehousePanel.vue`，通过 `api.js` 选择 v1/v2 报告，呈现状态、实验窗口、仓库/运行/summary/monthly 行数、13 项字段、差异数、源哈希状态、v1 年度表记录以及 v2 实验和仓库聚合计数/部分月份。
- 前端加载 Hive 报告使用独立列表/详情状态与请求序号；接口失败、无报告和损坏详情状态与原实验/标注面板隔离，快速选择时忽略旧响应，不使用 mock。
- 更新根 README、系统架构、实验/API/前端模块文档，准确区分 Hive SQL/HiveServer2（仍不接入 API）与已生成验证报告（仅以聚合摘要接入 API/Vue）。
- 全量 `python -m pytest -q tests`：190 passed，2 条 Starlette/httpx 第三方弃用警告；`compileall`、API 真实报告 HTTP 冒烟、Vite build、`git diff --check` 通过。Vite 提示当前 ECharts bundle 超过 500 kB，未扩展为拆包任务。
- Computer Use 无法启动，最终错误为 Windows sandbox `apply deny-read ACLs`；浏览器视觉验收未执行，QQ 测试消息未发送。没有尝试绕过桌面工具或改动系统权限。

# 2026-09-27：计划 34 完成

- 将实验月份范围校验扩展为 UTC 日期窗口与自然月桶相交规则，确保 summary 首末期间与月度指标行一致；首尾部分月份写入 `data_quality.partial_window_periods`，不进行按日外推。
- 新增 Hive v2 暂存与校验模块及 `prepare-v2` / `verify-v2` CLI。v2 使用 `project_health_v2`、`/project-health/hive-v2` 和 `attempt_id + experiment_id` 分区；v1 的库、表、分区、数据、报告和命名卷均保留。
- v2 支持一个或多个成功实验报告、动态仓库集合和任意安全实验 ID；校验 processed manifest 窗口、运行身份、至少 6 个连续月份与重复运行，标准化资源仅投影白名单字段且剔除 `raw`。
- 分组 SQL 以月度记录复核 summary totals 和 contributor peak；报告按实验及仓库记录计数、部分月份和源 SHA-256 结果，不包含宿主机绝对路径或凭据。
- 新增跨年/部分月份、多报告/动态仓库、窗口不相交、长仓库名、summary 不一致、短运行、重复身份、临时写入清理及报告不覆盖等离线回归；Hive 专项及窗口测试 21 项通过。
- 全量 `python -m pytest -q tests`：187 passed，2 条既有 Starlette/httpx 弃用警告。`compileall`、CLI help、PowerShell AST、Compose config、敏感模式扫描及 `git diff --check` 均通过。
- 真实报告离线暂存检查为 2 份实验、10 个运行、120 个月度行；Docker 复核：Linux Engine 29.6.1、D 盘活动数据目录存在且剩余 168.66 GiB，原三个 Hive named volumes 均在且运行前无该 Compose 的活动容器。
- Hive v2 实际运行 attempt `20260926T164936628Z-d985cc68` 成功：2 份实验、10 个运行、10 行 summary、120 行月度指标；全部 13 项字段及查询汇总比较无差异，80 个输入文件 SHA-256 未变化，0 个部分月份。报告在 Git 忽略的 `data/reports/hive-v2/`，未含本地绝对路径或敏感/标注文本。
- 实跑后 Hive 容器已停止，原三个 named volumes 保留；没有格式化、清理或改写计划 33 的 v1 数据。
- 本功能的独立提交信息为 `feat(bigdata): generalize Hive experiment loading`；提交后复核工作区状态。

# 2026-09-27：计划 34 开始实施（阶段记录）

- 已确认计划 33 基线提交为 `1b626f9 feat(bigdata): add Hive activity warehouse`，工作区干净。
- 正在扩展实验报告的日级 UTC 窗口与自然月桶相交校验，部分月份只标注、不外推。
- Hive v2 将采用独立数据库、HDFS 目录、schema_version=2 和 `attempt_id + experiment_id` 分区；计划 33 v1 数据与表保持不变。
- 此阶段 Docker 实跑尚未开始；后续在离线检查通过且重新确认 Engine、Docker 数据位置与磁盘空间后执行，最终结果见上方完成记录。

# 2026-09-27：计划 33 实跑验收完成

- 已核对 2024、2025 两份实验报告各含 5 个合格仓库；10 个 processed 运行均成功且匹配年度窗口，10 个 curated 运行均含 12 个月数据。
- 已新增 Hive 暂存与校验模块/CLI、独立 Compose、HDFS/Hive 配置、七张外部 JSON SerDe 表、只读示例 SQL 和 PowerShell 编排脚本。
- 暂存范围固定为两份年度报告指定的 10 个运行。标准化表仅输出白名单字段并排除嵌套 `raw`；summary 和 120 个月指标通过单独暂存表导入。报告记录输入哈希和逐月 13 字段比较，不保存本地绝对路径或凭据。
- 已修复编排脚本失败路径：即使 Compose 部分启动失败也进入 stop 清理；停止异常会显式报告，不删除命名卷。PowerShell 语法解析通过，CLI help 可运行；Hive 专项测试现为 13 项通过。
- 全量回归 `python -m pytest -q tests` 最终为 176 passed、2 条第三方弃用警告；`compileall`、Hive CLI help、Compose 配置解析、PowerShell 语法、无宿主机端口/无卷复用检查、Windows 临时路径只读挂载检查通过。
- 使用两份权威真实年度报告进行离线暂存验证：10 个运行、120 行月度指标、80 个输入文件哈希；所有 staged JSONL 均未包含 `raw`。临时暂存位于系统临时目录并已删除。
- 默认沙箱拒绝访问 Docker named pipe；经只读授权检查确认 Linux Engine 29.6.1 可响应。用户提供的 Docker Desktop 截图确认活动数据镜像位于 D 盘；当前复查 D 盘剩余 168.74 GiB，满足计划的 12 GiB 门槛。
- Hive Compose 网络不发布宿主机端口，服务只在内部网络通信；查询配置为 Hadoop local MapReduce，避免引入 YARN/Tez。
- 计划 33 的首次 HDFS 查询失败后，执行了两次不上传数据的 HiveServer2 配置探测；容器均在 finally 流程停止，独立 named volumes 保留。
- 首次探测未使用项目 Beeline 调用所需的 dumb-terminal 参数，不能作为 Hive SQL 结果；第二次探测确认即使设置 `HADOOP_CONF_DIR=/opt/hive/conf`，会话 `fs.defaultFS` 仍为 `file:///`。
- 依据 Hive 4.2.1 官方 Docker 入口脚本修正配置挂载方式：镜像先从模板生成 `/opt/hive/conf`，然后才链接 `HIVE_CUSTOM_CONF_DIR`。当前 Compose 将配置目录只读挂载到 `/hive_custom_conf`，运行时确认 `core-site.xml` 的 `fs.defaultFS` 为 `hdfs://namenode:8020`。
- DDL 逐条诊断定位到 HiveServer2 默认 doAs 尝试让 `hive` 代理 `hive`，被 Hadoop 拒绝。已在单用户内部网络拓扑设置 `hive.server2.enable.doAs=false`，未授予通配 proxyuser 权限；新增配置回归测试。
- 真实成功 attempt 为 `20260926T155524877Z-0d5c7915`。报告状态 `success`，覆盖 5 个仓库、10 个年度运行、10 行 summary、120 行月度指标；5 类处理资源和全部 13 项指标均与源文件一致，count/summary/monthly/grouped/source-hash mismatch 均为 0，80 个源文件哈希未变化。
- 本次实跑报告位于被忽略的 `data/reports/hive/20260926T155524877Z-0d5c7915.json`。六个 Hive Compose 容器已停止，Hive 专属三个 named volumes 保留；此前失败 attempts 未删除。初期诊断和失败尝试均未修改本地 raw/processed/curated 源数据。
- Docker Desktop 截图确认活动数据位于 D 盘；执行前 Docker Linux Engine 29.6.1 可用、D 盘剩余 168.74 GiB。最终全量回归为 176 passed；敏感信息、忽略规则、差异格式和提交范围复核后，已创建计划 33 的唯一功能提交。

## 2026-09-26：计划 32 完成

- 开始时仓库工作区干净，基线提交为 `3984c0a docs: reorganize project documentation`。
- 已新增 MySQL 8.4.11 独立 Compose 配置、MySQL 可选依赖、版本化 schema 初始化、显式导入器和 CLI。
- 已为 API 加入 `API_DATA_BACKEND=files|mysql` 选择层；文件模式为默认，MySQL 模式查询运行、指标、双模型健康度和聚合报告。
- 已更新根 README、API/大数据说明、架构说明与开发手册，写明文件权威源、显式导入、切换方式及 Hive 边界。
- 全量验收：`PYTHONPATH=src python -m pytest -q tests` 为 163 passed、2 条第三方弃用警告；`compileall`、MySQL CLI help、Docker Compose `config --quiet` 和 `git diff --check` 均通过。
- Docker Engine 可连接；Docker Desktop 的 WSL 数据发行版登记在 D 盘，剩余约 174.12 GB。拉取并使用 `mysql:8.4.11`，实际 MySQL Server 为 8.4.11，Connector/Python 为 9.7.0。
- 实际导入 15 个 curated 运行和 9 份有效聚合报告；两次重复导入均为未变更。2 份不符合当前报告 schema 的历史 JSON 被逐项报告为无效源，与文件 API 的可见集合一致。
- 文件后端与 MySQL 后端 114 个响应完全一致，覆盖 15 个运行、3 份实验报告、6 份标注报告，以及摘要、指标、月度闭区间筛选和两种健康度结果。
- 停止 MySQL 后 `/health` 仍返回 200，数据接口返回不泄漏连接信息的 503。容器保持停止，`project-health-mysql_mysql_data` named volume 保留。
- 对 `data/curated` 与 `data/reports` 共 254 个源文件做 SHA-256 前后核对，全部未改变；未修改 `.env`，没有生成新的本地报告或改写真实数据。
- 集成测试发现 MySQL 查询层缺失对象分支引用未定义异常名，已按现有 API 错误类型修正，并增加回归测试。新测试首次因误传内部 helper 的参数个数失败，校正调用后定向测试 10 passed。
- 可选 Connector 首次安装遇到包站点默认读取超时，延长超时后成功安装；默认项目依赖未增加 Connector。
- 本次只读最终复核确认 Git 变更清单限于计划 32 的代码、测试、Compose/依赖配置和文档；真实数据、`.env`、容器数据卷未加入 Git。
- 已创建独立提交 `feat(storage): add optional MySQL query backend`。MySQL 容器保持停止，named volume 留存。
# 2026-10-01：桌面优化计划 57–60 开工

- 用户要求按路线图完成本轮，并多用子代理，视觉验收也由子代理执行；本次明确确认 gpt-6-luna / max。执行中本地日期进入2026-10-02，后续构建/验收目录使用该日期。
- 开工 HEAD `6add30b`，Git工作树、未暂存和暂存差异为空；最近提交与Plan56交接一致。现有规划文件保留历史，新阶段已加入task_plan.md。
- 已分配后端、前端、桌面/打包三个互不重叠的只读审计任务，先确定现有契约与实现缺口，再启动实施。
- 本轮保护已有curated成果、三个旧EXE、凭据和并行工作；不执行联网采集或数据库/集群操作。源15运行/59聚合文件及三个旧包的SHA-256已保存到`build/acceptance/plan57-60/baseline.json`。

## 2026-10-02：接口冻结与实施启动

- 三个子代理完成只读审计：已存在运行搜索、分模型空态与请求代次防护；缺少native chooser、工作区身份/导入服务、恢复偏好和可区分构建身份。
- 主代理批准最小分层：无路径参数原生chooser→opaque selection登记→受保护control预览/导入；工作区切换需安全关停重开并隔离旧dotenv环境。
- 子代理已按独占责任开始后端、Vue和桌面/打包实现及必要测试；主代理继续审查锁、复制事务、来源和兼容边界。
- 前端opaque ID三条接口客户端与相邻测试已完成，`npm test`为23/23通过；UI和真实验收尚未完成。
- 审查发现既有curated读取器忽略未知键，原样复制需另加与生成器一致的逐层字段白名单。批准后端在`jobs.py`扩展最小共享维护锁，覆盖跨进程入队/claim和导入；切换关停必须释放该锁后再join，避免死锁。
- 桌面构建身份约定为产品0.2.0、source commit/dirty、build id及EXE摘要；sidecar缺失/不匹配应标记不可核对，不冒用旧包身份。
- 当前前端主实现完成，25项Node测试和Vite build通过，真实页面验收已分配；源身份读取测试和桌面桥接定向Python测试41 passed。接口联调、事务测试与最终包尚待验收。
- 主代理识别onefile重开需`PYINSTALLER_RESET_ENVIRONMENT=1`并查核官方资料，桌面代理已确认本机PyInstaller 6.22.3并修复。目录对话框取消与错误也已分开，最终原生重开仍须实测。
- 导入服务初审发现reader调用/解包错误、锁外回滚、Windows junction边界、清理错误声明与读取尺寸问题；已交后端修复及必要单测，不将其当前源码视为通过。
- 真实curated只读预览通过：7仓库、15运行、59文件、365,332 bytes；15copy、0冲突/无效，未在target创建目录。历史baseline模型允许缺省active_contributor_cap，按既有legacy配置校验，其他字段仍严格白名单。
- 后续审查发现控制层导入许可与激活锁之间有间隙、共享服务惰性初始化竞态，以及预览后嵌套junction可能让维护锁落到外部目录；后端正在补锁顺序/完整祖先校验和隔离测试。CLI已改为仅读进程API_DATA_BACKEND，不读.env、不错误宣称MySQL立即可见。
- 桌面/身份最新定向测试44 passed，PowerShell AST和新目录边界fixture通过；首轮全量487passed/1skipped有两处旧版本断言失败，已由后端更新，最终全量将在源码稳定后重跑。
- 主代理补齐共享导入、控制接口、前端与Windows构建/工作区说明，当前均明确标注候选验收中；正式EXE与视觉结果仍未宣称完成。
- 独立正确性子代理发现超大整数score的OverflowError未转为无效预览，后端已修及完整fixture回归。根junction的native/CLI一致性也已修：chooser保持原路径，runtime在canonicalize前拒绝重解析点，隔离真实Windows测试通过。
- 当前源码已冻结。最终空cwd回归为519passed/1skipped/2warnings（59.27秒，exit0），日志保留；skip因主机不可创建directory symlink，junction测试已实跑。初次收集漏repo脚本导入路径，纠正测试PYTHONPATH后通过，不改产品。
- compileall(src/tests/scripts)、12条统一CLI help加desktop help共13条均exit0，新增/修改PS1 AST零错误。前端26测试+build通过，子代理完成9个真实Edge场景、11图逐张核看，非预期HTTP/console/pageerror/requestfailed为0；390px无整页横向溢出，SIGTERM清理与端口释放独立记录。
- 主代理限定分功能提交：`3a6b8a4`共享应用导入/控制/CLI与构建身份基础，`11594e6`工作区Vue与状态体验，`5a700fd`原生选择/恢复和独立打包。提交前逐项检查暂存范围及差异格式，未纳入data/dist/build。
- 12份本轮Markdown的124个本地文件/锚点链接通过；限定变更文本特征扫描两个候选为文档隐藏输入变量与合成被排除.env fixture，未发现真实秘密。最终包后还将复核。
## 2026-10-02：计划 60 正式独立构建

- 干净源码检查点 `92c0115decff1f88c94f6823c7ff647105e413d4` 的独立同源包已构建成功，EXE 为 `dist/windows-plan60-20261002/ProjectHealthStudio.exe`，0.2.0、18,176,717 bytes，SHA-256 `bcf937153b68ae1984957f12f64af5385582931a1ddc96bea69f6ed2fedbc2fd`；build id `plan60-20261001T174345Z-56b87891`，dirty=false。npm/PyInstaller/包装脚本均exit0，完整日志与sidecar保留。
- 正式bundle与先前源码浏览器fixture不同，最终同源宽/窄页面另复验。原始日志三条hidden-import警告为pycparser.lextab、pycparser.yacctab、tzdata；warning文件统计203非空行含说明及可选模块，不计为运行错误。正式原生验收待完成。
- 原生执行交给已有后端worker；只读审查代理保持审查责任，未使用它执行GUI。前端worker等待原生导入完成后的URL/端口/PID，仅做headless窄屏复验；主代理管理证据、文档与提交。

## 2026-10-02：计划57–60最终验收与收尾

- 原生实际选择、取消、预览7仓库/15运行/59文件、确认复制及Vue刷新通过；来源marker与独立CLI一致，源/两个副本逐项hash无差异。原生FastAPI 2024年1–5月5行筛选通过；最终同源Edge另选2025年1–5月5行、13列月表及390px局部横滚通过，正式JS SHA匹配包内资源。
- 工作区切换到空根、无root重开恢复、显式RootA优先于记忆根通过；新queued夹具只作本地门禁复验，真实任务中心取消后切换恢复，runner未启动/未采集。快捷方式四字段回读和实际.lnk启动均符合RootA15运行/default8766。
- 默认冲突两类退出码出现矛盾后，root审查发现旧observer只保留Process对象；子代理改为固定OS句柄并核创建时间。无port第二实例父29172/子28440均自然1且现有API15持续，最后shortcut父35292/子4752均自然0，signal/force均false。旧0/null/强制清理/soft timeout独立保留，不冒充通过。
- 原生子代理实际查看24张图并保留26日志；root独立校验50项大小/SHA全部一致。子代理与root分别独占绑定并立即释放8766/18766成功；最后CIM新枚举拒绝，不据此声明整机普查。取消夹具仅删除精确job JSON，序列化形状错误使完整前后快照比较未验证；root另确认任务JSON0、curated59无差异。
- 独立审查发现混合批次、真实HTTP确认与实际JobStore活动门禁测试缺口，前端worker只新增7场景，7/7和邻近85项通过；root最后隔离cwd全量526passed/1skipped/2warnings（66.52秒，exit0），编译src/tests/scripts0。仅测试新增提交572b892；产品代码/脚本/资源与干净构建92c0115保持一致，未重建EXE。
- 最后原始59聚合文件及tracked根README、旧EXE3、新EXE、副本59均核对不变；未复制环境文件/raw/标注/报告/历史任务。启动生成的1字节reports/runtime执行锁单独计数，初次保护脚本误判与纠正记录均保留。最终入口、24项路线图门槛和文档一致性由root收口，生成材料保持Git忽略，完成后停止本轮开发。
# 2026-10-08：计划62–64 / 70首轮开工

- 62.1源码和严格兼容读取完成，定向92通过、Hive/Spark离线兼容103通过、API19通过，2条既有第三方弃用警告；准备限定功能提交。来源不足、失败采集、无效字段、半月、0/null/无物化月和按范围聚合均有合成证据。
- 63解释定向加邻近健康度回归12通过；首轮月间缺分项贡献差测试失败已修，首次日志保留。64导出6通过，桌面52通过；首轮8MiB参数展开到pytest ID造成2个setup错误，短ID修复后通过，PYTHONUTF8=1后原junction测试的GBK子线程warning消失，未为此修改产品。
- 工具编排曾有JS模板字符串/重复patch目标和README锚点错误，均在写入前拒绝；修正为单一文件patch和真实锚点，不影响产品。Node REPL普通import的Playwright导出不匹配后，从已安装绝对package入口确认Playwright1.62.1；未安装依赖。Computer Use初始化和list_apps已成功，原生/浏览器尚待功能收口后实测。

- 读取软件增强计划书及当前Git/根管理记录；确认clean `77bedd7`、master、单工作树，62–64默认首轮，65–69保持pending。
- 用户在本会话确认子代理及 `gpt-6-luna / max`；三个worker仅在只读审计中，未自行提交或启动服务。主代理维护记录、保护和集成。
- 新建ignored验收根 `build/acceptance/enhancement-20261008-01a118ea/` 和空cwd。首次保护枚举由于历史thesis目录ACL失败，保留失败并改为带不可读范围的清单；初次宽范围AGENTS搜索遇归档ACL拒绝，后续缩小至实际仓库。
- 应用coding-principles、ponytail、planning-with-files；后续前端/原生操作使用相应测试和Computer Use技能。未执行网络采集、容器/数据库或真实工作区写入。

## 2026-11-07：修订版对齐继续

- 新增单个本地成果固定基期趋势 JSON 标准输出命令，保留来源摘要、基期、指标质量及限制，失败不输出部分 JSON；隔离定向回归 12 passed、2 条第三方弃用警告。具体范围见 `docs/experiments/proposal_curated_trend_cli_2026-11-07.md`。
- 页续传和活跃开发天数的来源证据链仍需实施；子代理达到使用额度，未完成独立代码审查。真实数据、联网、页面导出、原生 EXE 尚未验证。
- 提交页面重建独立基础已使用复制后的 v4 页验证；定向测试 12 passed、1 skip（本机符号链接创建不可用）。该函数不验证请求身份或接入正式采集，仍需下游来源校验与保守覆盖；详见 `docs/experiments/github_commit_page_rebuild_2026-11-07.md`。
- 固定基期趋势页面离线 HTML 及合成浏览器下载验证完成；全量前端 535 passed，样式修复后定向回归通过，桌面与 390px 报告截图已核看；本地服务 SIGTERM、退出码未知，端口释放。原生保存未验，见 `docs/experiments/proposal_trend_html_export_2026-11-07.md`。
- 匿名公开 GitHub 页续传实验路径、来源字节重建、普通复用屏障、覆盖及消费者防误标门禁已加入；实验结果保持 pending，规范化与指标入口双重拒绝。联合 67 passed，旧采集与处理回归 89 passed/1 skip，前端全量 536 passed。真实联网、正式月度链及新来源页面视觉未验，见 `docs/experiments/github_page_resume_pending_2026-11-07.md`。

## 2026-11-13：修订版指标补齐

- 新增从完整自然月提交数派生的日均提交次数，五维批次及固定趋势均可选择；混合或未知提交时间口径拒绝，历史基期口径未核验。后端定向 55 passed/1 skip、前端 541 passed；合成浏览器与本地 API 联调、下载及宽窄截图已检查，原生与真实数据未验。详见 `docs/experiments/proposal_commit_frequency_2026-11-13.md`。
- 独立干净工作树构建候选 EXE 并核对副本 SHA；前两次权限失败、成功构建日志保留。帮助窗口尝试超时终止，主界面和原生保存未验；旧包和两份计划没有构建前后哈希证据。活跃天数聚合与字节重算校验仅在隔离候选联调，正式接入尚待发布与兼容边界。详见 `docs/experiments/proposal_desktop_candidate_2026-11-13.md` 和 `docs/experiments/proposal_active_days_candidate_2026-11-13.md`。

## 2026-11-17：页续传批量处理与备份接口

- 页续传 v2 的原始目录可由批处理按严格来源与身份核验后处理，结果存入统一身份目录；批次与原始数据身份或状态不一致时不写处理成果。联合回归 98 passed，门禁与备份接口最终专项 65 passed，均有 2 条第三方弃用警告。
- 此处批次清单由测试手工构造；普通任务入口、真实 GitHub 和原生 EXE 尚未验证或实现。两份既有未提交计划的 SHA-256 与本轮开始时一致。详见 `docs/experiments/github_page_resume_v2_2026-11-17.md`。

## 2026-11-17：页续传任务入口

- 普通任务新增显式匿名 GitHub 页续传及独立的重试选项；采集前持久化批次和运行关联，来源不符失败关闭，多仓库缺检查点按项失败。合成子进程直接退出后重启并从第二页续传通过；涉及任务、接口及平台的联合回归 184 passed，修正后任务回归 102 passed，最终专项 11 passed，均有 2 条第三方弃用警告。前端全量 546 passed、独立构建成功。
- 单仓库合成浏览器联调完成：无令牌预检、失败后明确选择续传、从第二页继续及部分覆盖通过；桌面/390 px 截图由执行者与主代理查看，脚本和隔离服务退出码 0、端口释放。真实 GitHub、原生 EXE、断电持久性和研究有效性未验证，页覆盖仍为部分。详见 `docs/experiments/github_page_resume_tasks_2026-11-17.md`。

## 2026-11-17：固定趋势本地快照

- 单项目与多项目固定基期趋势可显式保存、列出及重新打开；来源/重算不一致时保留原结果并提示，禁止导出不含警告的离线 HTML。后端联合回归 80 passed/1 skipped、2 条第三方弃用警告；前端全量 552 passed；20 项目×24 月×五维各 14 项合成快照约 6 MiB 并完整读取。
- 主代理使用最终 dist3、合成本地后端完成浏览器保存/重开/变化提示及宽窄截图检查；脚本退出码 0，自启服务 SIGTERM、退出码未知，端口释放。快照暂不进入已有 ZIP/MySQL，跨路径迁移、真实样本及原生 EXE 未验。详见 `docs/experiments/proposal_fixed_trend_snapshot_2026-11-17.md`。

## 2026-11-17：活跃开发天数正式链路

- 新成果按 UTC 日统计活跃提交天数，接入评分、趋势、界面及资料导入备份；旧成果无证据为未知，补零时明确标记。后端完整回归 1925 passed/10 skipped，之后追加联动专项 8 passed；前端 556 passed，独立构建成功。
- 全新合成工作区浏览器复验完成，主代理查看宽屏及手机截图；保留 5 个预期缺失数据 404 与 1 个篡改 400 的记录。真实联网、原生 EXE 和真实研究样本未验；中断写入的恢复仍待设计。详情见 `docs/experiments/proposal_active_development_days_2026-11-17.md`。

## 2026-11-18：月度指标发布恢复

- 指标先在目标仓库目录内独立暂存，齐备后不替换现有目标地发布；失败后可再次调用指标生成，旧正式目录及残留资料保留。成果列表和导入跳过有效运行 ID 以外的暂存名，旧版合法记录保持可见。
- 合成完整后端回归 1937 passed/12 skipped、2 条第三方弃用警告；收集后新增故障和碰撞场景另行专项验证，最终 21 passed/2 skipped。浏览器、原生 EXE、真实联网、Linux/macOS 实机和断电均未验；完整任务其他阶段的恢复与可写目录遭恶意替换风险仍待处理。见 `docs/experiments/proposal_metrics_publication_recovery_2026-11-18.md`。

## 2026-11-18：原始数据月投影

- 显式命令支持创建 raw 月投影、读取和逐字节重建；缺来源证明和不明时间不赋月，已存在却矛盾的证明拒绝。先独立暂存、完成后禁止覆盖发布；读取重新校验原证明、分区摘要及逐行月份。
- 原始层与现有月投影、采集、资源证明和页续传联合回归 159 passed。自动任务、MySQL 分层、真实采集、原生程序及大规模流式处理未完成；输入与索引上限、失败暂存和路径竞态限制见 `docs/experiments/proposal_raw_monthly_projection_2026-11-18.md`。

## 2026-11-19：本地任务三层月文件接入

- 本地新任务逐层发布月度文件，工作区检查和租约保护新输出根；单层失败时保留可用评分及其余层。独立审查发现的 v1 实验报告兼容回归已修复。
- 最终后端 2003 passed/12 skipped、两条第三方弃用警告；前端 557 passed，构建与实际浏览器使用的文件哈希一致。真实本地 API 和合成采集验证成功、指标层故障、评分看板及合成旧形态任务；主代理复核宽窄截图。未使用真实仓库数据，未做原生 EXE 和联网验收。见 `docs/experiments/proposal_auto_monthly_projection_2026-11-19.md`。
- 核对修订稿中本地分区文件和 MySQL 的要求。已准备下一阶段计划、两月合成数据及本机 MySQL 镜像，未启动数据库。见 `docs/plans/proposal_mysql_month_partitions_2026-11-19.md`。

## 2026-11-19：MySQL 三层月度存储

- 新增独立月分区表、原始资源还原、导入与读取命令及普通任务可选写入。MySQL 8.4.11 隔离运行核实两个月分区、原文还原、重复/冲突保护与实际进程中断回滚；同名跨平台样本分开读到各自非空提交。
- 工作区启用、未启用和数据库连接失败经实际本地 API 复核；实际浏览器验证数据库失败后仍可打开评分，主代理检查宽窄屏截图。后端 2018 passed/12 skipped，前端 558 passed；临时服务与端口已清理。见 `docs/experiments/proposal_mysql_monthly_storage_2026-11-19.md`。
- 修订稿对齐继续跟进缺项指标和来源、真实样本的研究验证、规模测试与新原生 EXE 验收。

## 2026-11-20：Release 最近发布时间与间隔

- 普通采集与标准化保留来源证据，评分、固定基期趋势和快照显示逐月发布时间与间隔。资料 ZIP 与隔离 MySQL 读回成功，旧成果显示原值未知。后端 2036 通过、12 跳过，前端 559 通过。
- 实际浏览器完成单月评分、历史趋势、快照保存和 HTML 下载，主代理复核宽窄截图。浏览器验证与临时服务退出为 0，临时数据库与端口释放。真实平台、新原生 EXE 和规模仍待验。[验收证据](docs/experiments/proposal_release_timing_2026-11-20.md)

## 2026-11-20：Issue 维护效率阶段计划

已核对修订稿、现有创建队列和可用历史来源。先实现月关闭量与月末积压，随后验证首次响应和关闭率。计划已列出首个夹具的各月期望值和验收门槛，代码待实施。[阶段计划](docs/plans/proposal_issue_maintenance_2026-11-20.md)

## 2026-11-20：Issue 月关闭量和月末积压

常规任务可显式开启 Issue 历史。合成采集链、资料归档、本地分区、实际浏览器和隔离 MySQL 验证了跨窗关闭、月界、关闭后重开、空月与截断未知。最终页面验证了 390 像素与宽屏，并保存趋势快照和 HTML。后端 2049 项通过、12 跳过，前端 561 项通过。真实外部数据和原生 EXE 尚待验收。[验收记录](docs/experiments/proposal_issue_maintenance_2026-11-20.md)

## 2026-11-20 · Issue 首次响应与关闭率

新 Issue 历史成果带 UTC 创建月的 30 天关闭率和平均首次响应证据。合成数据通过单月和固定基期趋势、实际浏览器快照及 HTML 导出、资料归档往返、本地月读回和临时 MySQL 只读核对。后端 2059 项通过、12 跳过，前端 562 项通过。真实样本、新原生 EXE 和规模待验。[验收记录](docs/experiments/proposal_issue_cohorts_2026-11-20.md)

## 2026-11-20 · 提交间隔与贡献者变化

平均提交间隔与相邻月非机器人提交作者留存率接入五维单月评分和固定基期趋势。样本计数和作者变化支持浏览器展示、快照重开、HTML 下载、资料 ZIP 往返和本地及 MySQL 月读回。后端 2069 项通过、12 项按平台权限跳过，前端 563 项通过。实际浏览器复验 390 像素页面，数据库端口已释放。真实样本、规模与新原生 EXE 待验。[验收记录](docs/experiments/proposal_commit_activity_2026-11-20.md)

## 2026-11-20 · 趋势快照跨工作区迁移

正式入口支持导出历史快照 JSON，在目标工作区恢复资料 ZIP 后按原编号导入和重开。单/多项目控制 API 与单项目实际浏览器已通过隔离验收。缺资料的目标拒绝导入，重复导入返回已存在。后端 2076 项通过、12 项按环境条件跳过，前端 565 项通过。桌面保存桥接已自动验证，实际原生对话框与真实资料待验。[验收记录](docs/experiments/proposal_trend_transfer_2026-11-20.md)

## 2026-11-21 · 五类资源逐页恢复

本日继续完成双仓真实评分试点、480 个 MySQL 合成仓库月的三层文件核对、四运行的双项目 Windows 原生迁移。发现离线 HTML 沿用打开时的来源状态，补充保存前重新校验，实际浏览器验证了正向、拦截及恢复流程。[研究试点](docs/experiments/proposal_real_cohort_pilot_2026-11-21.md) · [多项目迁移](docs/experiments/proposal_trend_transfer_2026-11-20.md#2026-11-21-多项目原生迁移)

从 `0fc369b` 推进现有开题对齐计划。真实匿名 GitHub 任务经五次受控退出分别恢复提交、Issue、PR、贡献者和 Release，生成 22 个月的部分覆盖结果和三层文件。浏览器已用合成 Issue 请求复验任务向导和恢复入口。当前对齐任务及后续条件见[总计划](docs/plans/proposal_remaining_alignment_2026-11-06.md)及[续传记录](docs/experiments/github_page_resume_tasks_2026-11-17.md#2026-11-21-五类资源连续恢复复验)。

`d30026d` 通过 2,111 项后端及 568 项前端回归，12 项按环境条件跳过。独立新 EXE 从真实任务副本恢复 Release 第 2 页，源 23 页字节摘要匹配，实际看板显示 22 个月部分覆盖。进程和端口完成清理。真实 MySQL 验证 20 仓同规模合成三层导入、100 份原始文件读回和新增月。[原生证据](docs/experiments/proposal_desktop_candidate_2026-11-20.md#d30026d-候选) · [数据库证据](docs/experiments/proposal_mysql_monthly_storage_2026-11-19.md#2026-11-21-同规模合成样本验收)

## 2026-11-20 · 本地规模复验与 Windows 候选包

两次本地复验均完成 20 个合成项目各 24 个月、共 10,560 条提交的分层处理和趋势读回。当前 EXE 从 `8e980f9` 的干净源码构建，交付副本和包内资产通过字节核对。包内前端的三工作区迁移和模拟桌面保存未就绪已通过实际浏览器复验。真实规模、在线采集、模型有效性和原生窗口待验。[本地规模](docs/experiments/proposal_local_scale_2026-11-20.md) · [桌面候选包](docs/experiments/proposal_desktop_candidate_2026-11-20.md)

## 2026-11-20 · 历史基期与原生复验

固定基期可从明确的本地仓库月复算并固定摘要，后续趋势校验摘要才使用这组参数。隔离命令、240 个历史项目月及旧快照重放通过，后端 2083 项通过、12 项按环境条件跳过。候选 EXE 两轮实际启动并退出 `0`，无障碍信息可读，画面采集与导航未验证。真实来源、模型有效性和原生保存重开仍待验。[基期验收](docs/experiments/proposal_history_basis_2026-11-20.md) · [原生复验](docs/experiments/proposal_native_window_2026-11-20.md)

## 2026-11-20 · 资料库历史基期接入页面

历史基期预览、单仓与双仓比较、快照重开及离线报告已接入。浏览器合成验收覆盖预览失效、缺来源拒绝及宽窄页面。快照成功跨工作区迁移通过本地接口测试。后端 2087 项通过、12 项按环境条件跳过，前端 567 项通过。[页面复验](docs/experiments/proposal_history_basis_2026-11-20.md#资料库页面复验)

干净源码 `540f428` 构建了候选包，包内前端用浏览器重跑，并在原生窗口验证第二次启动后重开、取消、保存 JSON 与 HTML。实际导出已复核字节。真实仓库采集、规模实测、模型实证及原生跨工作区迁移待验。[构建与复验记录](docs/experiments/proposal_desktop_candidate_2026-11-20.md)

## 2026-11-21 · 实际提交续传、Windows 迁移及本地规模

`0101452` 修复提交页数字仓库 ID 路径，后端回归 2090 项通过、12 项按环境条件跳过。真实小仓库 `jepler/sufograph` 经第一页落盘、受控退出后从下一页恢复，走完五类接口及下游。五类覆盖保持不完整，核对的未知指标仍为空。[真实及自动复验](docs/experiments/github_page_resume_tasks_2026-11-17.md)

`540f428` Windows 原生完成源备份、工作区切换、两运行 ZIP 恢复、快照导入和重启后按原编号打开。`0101452` 从独立干净源码构建，新包实际启动并拒绝缺少基期资料的快照。[原生迁移](docs/experiments/proposal_trend_transfer_2026-11-20.md) · [新包](docs/experiments/proposal_desktop_candidate_2026-11-20.md)

五类混合合成资源的本地复验覆盖 20 仓各 24 月和 194,000 条记录。所有月度指标及分区索引均核对。剩余重点为五类资源独立恢复、真实规模与增量、模型研究。[本地规模](docs/experiments/proposal_local_scale_2026-11-20.md)

## 2026-11-22 · 公开资料迁移与五仓真实样本

当前发布候选 `2b9a401` 已在 Windows 验证保存来源的正反向保护，并复验两个公开仓库 20 条趋势结果的迁移与重开。包内前端另在真实 Edge 重跑五项导出验证。新增三仓共 27 次公开请求，五仓的 55 个回溯历史样本及 50 个目标综合分已重算。同月批次仅 2 个月能对五仓评分，另 8 个月的不可评分原因已留档。后续按当前计划补真实增量计时、不同原生在线中断和同仓同月独立评价。[实机记录](docs/experiments/proposal_trend_transfer_2026-11-20.md#2026-11-22-公开仓库资料原生迁移) · [五仓实测](docs/experiments/proposal_real_cohort_pilot_2026-11-21.md#五仓扩展复验)

比较精确归并与三组件近似权重，确认后者在同月及固定基期中各有改变排名的实际月份。已将五仓的 105 个历史仓库月另外冻结为 2026-11 截止的前瞻基期。修订稿要求的单月五维评分留存仍有差距，已登记本地与 MySQL 的按月保存及查询阶段。[权重与截止实测](docs/experiments/proposal_real_cohort_pilot_2026-11-21.md#三组件权重的五仓核验) · [现行实施段](docs/plans/proposal_remaining_alignment_2026-11-06.md#单月五维评分的保存与查询)

单月五维评分已在本地工作区按月留存。实际 Edge 能拒绝保存来源已变化的五仓评分，也能恢复后保存并在刷新页面后按月重开。独立回归复验同批重试、已保存内容损坏及外部改动状态。后端定向 35 项通过、1 项条件跳过，前端 569 项通过。MySQL 批次与新版 Windows 待验。[按月留存](docs/experiments/proposal_batch_ui_2026-11-06.md#按月留存复验)

现已接入临时 MySQL 验收。五仓评分在故意写入失败时保留本地结果，重试沿用原编号，暂移本地副本后可从数据库重开。旧库查询保持一致，两个工作区和两个自然月分别查询，损坏行保留原记录。新版 Windows 同流程待验。[MySQL 实库复验](docs/experiments/proposal_batch_ui_2026-11-06.md#mysql-月度批次实库复验)

真实单仓新月追加通过。19 个公开请求成功，新增月从采集至本地落盘 12.699 秒，独立 MySQL 导入测得 2.677 秒，新旧月各自与本地指标一致。`087d69d` 生成了包含数据库驱动和功能的新 Windows 候选。实际窗口操作继续验收。[真实单仓实测](docs/experiments/proposal_real_cohort_pilot_2026-11-21.md#真实单仓月度追加与复算) · [Windows 候选](docs/experiments/proposal_desktop_candidate_2026-11-20.md#087d69d-月度评分留存候选)

三仓真实同月并发入库通过，包含原输入重试的整批耗时 7.986 秒，并行读到的 21 份旧月结果一致。已核对 50 张盲评卡，全部待填写。新增字段名称明确 PR 的创建窗口，Edge 通过实际评分交互。`087d69d` 的后端单次完整回归 2117 项通过，前端字段最终回归 569 项通过。[三仓更新和盲评](docs/experiments/proposal_real_cohort_pilot_2026-11-21.md#三仓月度更新与并发入库) · [Windows 候选回归](build/acceptance/mi22/core/results.log)

## 2026-11-23 · 页续传时间口径和合并输出

新建 GitHub 匿名页续传任务按 UTC 提交者时间筛选。已有检查点兼容和 24 页历史公开响应的中断重放已复验。与候选包同源的后台服务返回新旧结果，两份 22 月和一份 24 月的 CSV 逐月通过。合并输出的单页容量误用已用 33.4 MiB 夹具复现和修复，采集与清洗后仍按部分覆盖发布。[实施及验收](docs/experiments/github_page_resume_tasks_2026-11-17.md#2026-11-23-提交日期口径和后台导出)

FastAPI 的匿名采集复用 2,947 条提交，另完成 121 条 Issue，原文已核对。PR 的第 21 页仍有后续，整仓继续保持部分证据。下一轮接续输入已选定，取自本次两个已完成资源。[在线验证](docs/experiments/proposal_realistic_storage_capacity_2026-11-23.md#fastapi-提交与-issue-可复用)

## 2026-11-24 · 真实规模及逐页复验

FastAPI 的 24 个月五类原文、216 项月度值及 MySQL 读回一致。进入 13 仓台账，共 14,791 条。默认环境无法连 Docker，本次获准仅使用临时隔离实例完成读回，关闭后端口已释放。Django 已取得 2,050 条完整提交，仍需采集余下资源。13 仓历史基期的 156 个目标月通过复算，继续保留独立盲评验收。[采集、实库与研究回执](docs/experiments/proposal_public_scale_cohort_2026-11-23.md#2026-11-24-fastapi-完整窗口)

`baa207d` 完成 353 页的隔离容量和第 61 页恢复，后端 2,192 项与前端 576 项通过。新 Windows 包及同源后台导出已核对。按这轮后台范围，当前包的原生操作和浏览器界面继续待验。[程序与复验](docs/experiments/proposal_desktop_candidate_2026-11-20.md#baa207d-逐页处理候选)
