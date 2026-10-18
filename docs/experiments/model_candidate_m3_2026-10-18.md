# candidate-v1 M3 后端接入与归档验证

## 范围与当前结论

M3后端闭环完成：新任务可选生成、files v1/v2严格读取／解释、导入、MySQL明确拒绝、格式3归档。**尚未完成前端、整轮全量回归或新EXE，不称软件整轮可用。**候选仍未真实校准。

依据：[批准计划](../plans/next_iteration_scope.md)、[模型契约](../candidate_model_contract.md)、[M2门槛](model_candidate_m2_2026-10-18.md)。M1/M2代码起点3efe732；生成a8b9522、严格成果f412bc6、空基期校验修复c8070da分别独立提交，归档提交身份见Git记录。

## 实现与兼容

- 新批次在旧双模型之后生成可选候选；失败或旧配置缺少候选，独立记stages／errors，旧结果保留，不混入旧模型比较榜；旧运行不补写。
- 固定candidate-v1文件映射和严格白名单，候选按完整metrics及内嵌参数重建校验。404表示未生成；坏身份／重复键／参数／历史／分数／证据返回严格错误。候选解释获得完整上下文，显示范围不重算月分。
- 旧列表null日期字段保持，未设置的候选可用性字段省略；只有严格验证通过才给true。MySQL含候选的导入在check_schema／写入之前拒绝整批，查询501；只测mock边界，不操作真实数据库。
- 格式3只用于含候选的新归档，不含候选仍为1／2，早期格式1贡献扩展兼容保留；候选伪装1／2、未知版本及非法内容拒绝。3个必需文件不变，128文件及字节／压缩比限制不扩大。

## 实际验证

证据根：`build/acceptance/model-candidate-20261017-2348/`。

| 验证 | 结果及入口 |
| --- | --- |
| 新生成／旧管线／应用／来源回归 | 60 passed，exit0，logs/generation01 |
| 任务与复用回归 | 49 passed，2既有warnings，exit0，logs/genjobs01 |
| 严格API／导入／MySQL mock／旧v2完整回归 | 137 passed，2既有warnings，exit0，logs/reader01 |
| 多月空基期修复、v2损坏候选补测 | 79 passed，2既有warnings，exit0，logs/readerfix01 |
| 归档候选／旧1和2／导入／贡献兼容 | 145 passed，exit0，logs/archive01；主树未使用worker短tmp插件 |
| 真实限定副本＋合成运行的ASGI | 7运行／32月，29项检查通过，outputs/api-verification.json；不绑定socket |
| 实际ZIP3往返 | 7运行／35文件，55257B，逐字节恢复、二次全部unchanged、私有暂存释放，outputs/archive-verification.json |
| 独立只读审查 | reader首轮P2补测已修，m3-reader-review.cd90336f.md最终OK；未由reviewer动态复跑 |

归档SHA256：`d423f9962ba16ada94e1468849222a297d18c45b4a79347eb126e1ce3947a175`。6个真实副本仍只来自已授权的24输入文件，另1个四月运行明确为合成；35文件是含独立派生候选的测试workspace，不是重新采集。输入／原件72保护项与测试workspace35文件SHA未变。

实际短路径恢复目标：`build/acceptance/mc-ar-ar2/`，私有暂存 `build/acceptance/mc-ap-ar2/` 已释放。均是新的本轮ignored输出，不复用用户工作区。

## 失败和处置（保留）

1. 真实副本API首轮500：缺source的两个12月旧运行被候选内部校验误拒。原因是空history.periods被all([])当完整基期，从零前序月误重建；修复只取真正可见前序上下文或校验自包含证据。未改参数、分数、原指标或已生成输出。新增unknown／incomplete多月和API回归后ASGI29通过。
2. worker列表初版exclude_none可能丢旧空日期：主代理改exclude_unset并显式保留旧coverage默认，补空日期回归。
3. 首次实际恢复向较长outputs/archive-restored-workspace返回partial：前2个v1运行已恢复，第3个长哈希v2运行import_failed，后4个未处理。原ZIP、失败目标及日志保留。导入器错误已脱敏，未捕获底层Windows错误码，不直接断言WinError206。使用同一ZIP在新的短目标逐字节成功，不放宽路径／身份／原子性检查；长目标场景仍未通过。
4. worker自身长worktree测试遇Win206／symlink权限等首失败，报告和日志保留；主树相关完整文件回归已在较短basetemp直接执行通过，没有降低断言或删除测试。

## 下一步

M4将候选作为独立可选展示接看板／比较／冻结CSV和HTML，保留原两模型；原事实摘要规则不擅自扩展为候选告警。M5再做完整默认入口、独立整合审查、浏览器、clean同源新包及原生验收。归档接缝的全项目独立审查仍纳入M5，不把本页局部验证当作整轮完成。
