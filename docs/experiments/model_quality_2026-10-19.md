# 健康度质量与趋势预警：实施记录（2026-10-19）

## 当前结论

M1基线/协议冻结完成；M2及后续尚未完成。没有准确率、真实健康校准或线上预测改善结论。按[批准计划](../plans/model_optimization.md)串行执行。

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

## 待补证据/未完成

- 验证仓既往调参暴露与维护者家族核实，未取得独立性证据时正式质量门槛不能通过。
- 尚无本轮活动补采、完整长序列或独立自愿真人参考。
- M2新协议/原型/簇区间、M3参考材料、M4一次验证、M5产品与M6验收均待执行。
- 本轮未运行全量Python/前端测试，未做浏览器、原生、新EXE或线上前瞻验证；旧轮次数字不作为本轮结果。
