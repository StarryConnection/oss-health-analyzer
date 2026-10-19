# 候选模型四项 P2 实施（2026-10-19）

## 基线与范围

按[交接](candidate_p2_handoff_2026-10-19.md)执行四项 P2。起点 master `282cc72`；用户 `next_iteration_scope.md` 的既有改动保留，不暂存、不提交。111 项保护清单开工与 P1 末次一致，证据根 `build/acceptance/cp2-20261019-1722/`。不访问 .env/raw/processed/私人标注，不重采、不重算历史分数、不覆盖旧包、原 frontend/dist 或旧样本。

## 责任与顺序

主代理为主仓库唯一 writer；Luna/max 子代理只读定位归档测试方案，后续执行隔离动态 QA 和独立只读复查，不并行写源码。

| 项目 | 最小范围 | 验收与提交边界 | 状态 |
| --- | --- | --- | --- |
| P2-1 | comparison.js、comparisonExport.js、ComparisonPanel.vue、候选回归 | 从同运行同月已验证解释读取权重/贡献，缺失保留 null；冻结脱离，CSV/HTML一致；不改总分或资格 | 已提交 `bfd7aee`，定向47通过 |
| P2-2 | 同一导出模块、候选失败项回归 | 按可信运行 flag 区分 not_generated/not_read，冻结证据与校验、CSV/HTML一致；保留 true+404/503 防降级 | 已提交 `47ad224`、复查补丁 `8c7926f`；最终npm495通过 |
| P2-3 | 旧验收统计与交叉引用 | 真实6/28/3、旧合成1/4/4、旧合计7/32/7；新增专项4/4/4另列，总11/36/11；仅文档纠错 | 已提交 `728d653`，计数/UTF-8/引用检查通过 |
| P2-4 | ArchivePanel.vue及定向回归 | 明确布尔disabled；真实浏览器点击空闲取消，恢复取消/重复/过期ticket/任务门禁/刷新回归 | 已提交 `a1856ff`；10状态模板/Python归档86通过；独立浏览器7/7，恢复中取消/TTL过期仅自动覆盖 |

收尾：四项修复完成，独立完整差异复查OK；最终默认全量Python1284通过/5环境skip、npm495通过/0skip，其余阶段全0。109保护项未变，另2项为明确授权修改的旧统计报告/ArchivePanel，无非预期变化；用户既存dirty逐字节不变，服务exit0/9014释放。[完整验收与限制](../experiments/candidate_p2_acceptance_2026-10-19.md)。

每个修复及其测试分别验证并独立提交；共享管理记录由主代理最后统一更新。集成运行 npm test、独立 outDir 生产构建、归档定向 Python 检查；独立 reviewer 只读、不跑测试或扫描器。浏览器插件未列出，使用现有 Playwright/Edge，明确桥接模拟不代表原生系统文件选择器验收。新 EXE/原生交付不在本轮最小修复默认范围，若未执行须明确未验；旧 EXE不含本轮修复。候选仍为 candidate/provisional/unvalidated，MySQL501、归档1/2/3兼容、8MiB及旧无候选导出形状不变。
