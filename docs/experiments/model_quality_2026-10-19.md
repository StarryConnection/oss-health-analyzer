# 健康度质量与趋势预警：实施记录（2026-10-19）

## 当前结论

M1基线/协议冻结完成；M2实现与独立审查进行中，M3及后续尚未开始。没有准确率、真实健康校准或线上预测改善结论。按[批准计划](../plans/model_optimization.md)串行执行。

## M1：基线与保护

- 开工：master / `790ea7e6a1582bf28b1b077cfb75297d89f05ff3`；暂存区空，用户既存 `docs/plans/next_iteration_scope.md` 修改与 `docs/plans/new_task_scope.md` 未跟踪文件不改、不提交。历史worktree保留。
- 独立证据根：`build/acceptance/model-quality-20261019-1308/`。24份获准公开聚合文件独立复制；100项保护SHA覆盖原件、旧副本、新副本、旧EXE、用户两份计划、原模型配置和旧输入清单；当前核验全同。不读取.env、私人/历史标注、runtime、raw或processed。
- 旧6运行/28仓库月复核：4月来源已知，3月可评分；24月source未知，1月原始可用权重不足。独立人工参考0、正式配对0，仍为insufficient/not_assessed/unvalidated。旧审计样本全标已暴露，不挪作新holdout。
- 12个批准名单仓库的公开GitHub元数据实测通过：均公开、非fork、主要语言Python；保存公开remote ID。维护者家族/既往调参暴露尚不能仅凭接口或无检索命中证明，保持待核实，不推断独立性。此次只核对仓库元数据，未采活动事件。
- L=2026-09；开发2024-10..2025-09（历史自2024-07），验证2025-10..2026-09（历史自2025-07）。设计签名及协议SHA见 `research/design-freeze.json`。
- 新冻结文档：[质量研究协议及真人量表](../model_quality_protocol.md)、[活动下降规则](../activity_alerts_contract.md)。无真人时只发pending模板，不制造标签；门槛/预算不随验证效果修改。

## 实际验证与失败记录

| 项目 | 命令/环境 | 结果 |
| --- | --- | --- |
| 首次baseline | 外层 `.venv/Scripts/python.exe`，隔离cwd | exit1：缺dotenv；原始 `baseline-command.log` 保留；未安装或变更环境 |
| 重执行baseline | 已有全局Python3.12，显式PYTHONPATH/PYTHONUTF8，隔离cwd，`scripts/evaluate_model_quality.py --metadata` | exit0；28月/3可评分，12公开身份核对，保护100项不变；`baseline-global-python.log` |
| M1定向 | 全局Python，隔离cwd，绝对pytest.ini和 `tests/test_model_quality.py` | **4 passed / 0 skipped / exit0**，0.13秒；`logs/m1-pytest.log` |
| 差异检查 | `git diff --check` | exit0；用户旧计划CRLF提示保留，不改其换行 |

以上4项测试只验证研究设计/输出契约，不代表M2评估器或预警实现已通过。M1新脚本依赖现有严格读入/候选计算/原子写入，生产模型配置、公式与成果均未改。

## M2进行中：边界与阶段验证

- M1 Luna/max只读核对已交付 `m1-independent-context.md`：确认旧六运行全部暴露；Sa-Token以活动+协作0.75可评分，GitLab两仓以活动+响应0.65可评分；Hutool仅活动0.40，pandas/FastAPI缺source。新验证名单限定跟踪docs/config检索无命中，但不能证明从未调参或家族独立。
- scout限定检索曾命中跟踪的 `health_annotations.example.csv` 一条示例行，未继续打开/解析/使用其标签；这一范围偏差如实登记，未读取私人标注。主代理不以此作为参考。
- 评估与预警两个独立seam已隔离：`evaluation-wt` 的Luna/max唯一writer负责研究评分/新协议/相关测试；主代理负责预警纯函数/合成测试；未接UI或v2。
- M2安全决议：开发自动选参也采用6仓/60合格配对月/四类各10的保守最低门槛，另需核实真人独立参考/家族暴露；不足只敏感性不选参数。M1已签名文档/设计不覆写，额外决议在此记录。无参考不消耗正式揭盲；正式一次性揭盲receipt绑定study/冻结原型，输出失败也保留已揭盲事实。
- 预警首轮定向41 passed；补事件去重/迟到事件分母等后44 passed。新增v2来源集成首轮4 passed/1 failed，失败仅因测试误写现有原因码partial_month而实际为partial_month_window，已按现有契约修正，不改生产语义。
- 集成前定向71 passed；独立预警首审BLOCK（1项P1/4项P2）：瞬时下降误报误记迟到、正负结果窗重叠、重复迟到信号、source=None与保存基线分支缺测。五项已修并补定向回归38 passed；Luna/max只读复查OK with notes（未复跑测试），报告 `m2-alerts-review.2335bd01.md`，首审保留 `m2-alerts-review-round1.md`。
- 预警最终与旧模型/协议、driver边界联合定向 **80 passed / 1环境skip / exit0**，2.42秒，见 `logs/m2-alerts-final.log`。skip仅Windows无创建符号链接权限，普通目标越界/根目录边界测试均通过，未弱化断言。该结论只覆盖预警/既有协议，评估worker尚未交接，M2整体未完成。
- 研究driver新增输出/输入祖先链接检查，防止resolve掩盖链接；保护100项再次实测全同，M1基线输出不变。

## 待补证据/未完成

- 验证仓既往调参暴露与维护者家族核实，未取得独立性证据时正式质量门槛不能通过。
- 尚无本轮活动补采、完整长序列或独立自愿真人参考。
- M2新协议/原型/簇区间在独立worktree实现中，完成后还需主代理复验及独立审查；批准新增小模块 `analytics/model_quality.py` 分隔新协议，旧platform_validation仅最小严格读入接缝/显式dispatch，研究目标和门槛不变。M3参考材料、M4一次验证、M5产品与M6验收仍待执行。
- 本轮未运行全量Python/前端测试，未做浏览器、原生、新EXE或线上前瞻验证；旧轮次数字不作为本轮结果。
