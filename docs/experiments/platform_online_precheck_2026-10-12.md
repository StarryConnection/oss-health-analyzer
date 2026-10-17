# 平台真实联网验收预检清单（2026-10-12）

2026-10-17当前续验：新运行提交时间已获用户批准并显式标注/限制混比，原四公开仓库20资源collection complete，Commit各1–3页；应用仍因身份质量partial_failure，不把采集完成当完整应用/原生通过。完整Python1187/5环境skip、frontend235，实际raw/API160、JS导出比较35及静态构建ASGI15通过，旧成果与构建保留。详见[最新报告](commit_time_window_acceptance_2026-10-17.md)。A/C已实测本次窗口资源完整，B/D/E/F仍pending；GitLab版本403/unknown，未扩大权限。以下各段及表格保留当时历史，旧“时间待决/历史页限”不代表最新状态。

2026-10-16最新续接：用户已提供四个公开仓库，现有本地凭据用于对应实例；[四仓真实联网测试](public_repository_online_acceptance_2026-10-16.md)已执行，Gitee公开(A)与GitLab官方公开(C)均为partial，**不再是未授权/未执行，但完整采集验收仍未通过**。Issue Link400修复2b88487已真实子资源复验，完整Python1118/5skip、181独立核对通过；GitLab版本403保持unknown。B/D私有与E/F自建仍无样本，pending。此前[基础网络检查](platform_online_connectivity_2026-10-16.md)仅为早期结果；下表完整保留10月12日历史，当前状态以此段及新报告为准。

对应R1-02/R1-07。用户明确选择“联网暂待验收，继续离线功能”。本轮没有真实请求、授权仓库或PAT；下表全部为pending，不把公开可访问性、mock或其他类别的结果当作授权/验收。实现基线为 `dd80478` 后的独立R1提交，原Gitee/GitLab交付复用。

| 类别 | 状态 | 规范实例/仓库 | 实际服务器版本与前缀 | 缺少条件 |
| --- | --- | --- | --- | --- |
| A Gitee公开 | pending | 官方默认实例；具体仓库未提供 | unknown，未探测 | 仓库URL及只读采集范围授权 |
| B Gitee私有 | pending | 官方默认实例；具体仓库未提供 | unknown，未探测 | 私有仓库、会话只读PAT及明确授权 |
| C GitLab官方公开 | pending | 官方默认实例；具体仓库未提供 | unknown，未探测 | 仓库URL及只读采集范围授权 |
| D GitLab官方私有 | pending | 官方默认实例；具体仓库未提供 | unknown，未探测 | 私有仓库、会话只读PAT及明确授权 |
| E GitLab自建公开 | pending | URL、实例ID、仓库均未提供 | unknown；HTTPS与路径前缀均未知 | 规范实例URL、仓库、版本及只读范围授权 |
| F GitLab自建私有 | pending | URL、实例ID、仓库均未提供 | unknown；HTTPS与路径前缀均未知 | 实例/仓库/版本、绑定会话PAT及明确授权 |

“ready”只表示可执行预检：具体仓库/实例已确认，读取范围和窗口已获授权，所需只读凭据在本地会话配置，且执行前核对实例规范URL绑定。此状态不表示采集或验收通过。PAT不粘贴进文档、命令参数或回复；不自动改实例或向新地址转发凭据。

计划执行窗口为最近一个完整自然月；以本清单日期为例是2026-09-01至2026-10-01（结束不含），实际续验时重新确认日期。预算为每页100、每资源最多20页；Gitee四状态共享单资源页数。资源为Commit、Issue、PR/MR、Contributor、Release，版本/权限/身份限制在实际清单中逐项登记。默认不新增评论等资源。达到页限不证明到达末页。

每类真实记录必须包括脱敏样本标识、规范实例与实际版本、窗口/API语义、请求/页数、末页证据、complete/incomplete/unavailable、0/null/缺行、作者限制、指标/组件核对、失败重试及独立可核验资源计数/子样本。私有原始响应和截图只留受控ignored证据。单类通过不泛化到私有权限、自建版本或另一实例。

离线失败核验及最小提示修复已完成，产品修复提交为 `c63135d`。核对结果如下；仅HTTP传输、注册表凭据查询使用合成替身，批次、标准化、指标、双模型和AnalysisResult实际执行：

| 情况 | 必须保留的判断与后续操作 |
| --- | --- |
| 令牌缺失 | 执行前失败；在匹配的平台/实例配置会话凭据后重试，不把“未配置”当权限拒绝 |
| HTTP401/403 | 保留实际HTTP状态；核对凭据/读取权限。403可能还含限流或策略限制，响应不足时不能唯一归因 |
| HTTP404 | 仓库不存在或被权限隐藏，当前无法确定；核对仓库地址及该实例访问权限 |
| 限流/等待预算 | 有效Retry-After完整等待；预算不足明确退出，不能缩短后提前请求；取消停止后续请求 |
| 页限截断 | 资源incomplete、任务/批次部分失败，相关指标null及原因；提高明确的页数预算后用新run重试 |

诊断报告只收录固定错误分类；原始远端错误体、URL、编码凭据、session和真实路径不进入提交报告。离线合成验证不会确认真实服务器权限或版本。

缺少令牌、仓库级401/403/404和等待预算不足实际为failed；资源级403和页限实际为partial_failure，Issue计数null且完整空Commit为0。资源固定名称与脱敏原因进入批次的 `PartialCollectionError` 并传到任务 `item.errors` 的 `source_collection` 阶段；标准化、13项指标和双模型仍继续。旧v2 partial没有这对可选字段时继续兼容；新字段必须是固定类型及非空、最多4096字符的消息，不透传其他manifest字段。

实际定向命令在本轮ignored空cwd运行，显式仓库/`src` PYTHONPATH、PYTHONUTF8=1、仓库pytest.ini、禁用缓存与新短basetemp：`python -m pytest tests/test_platform_failure_messages.py tests/test_pipeline.py`。最终22 passed、exit0（`r1/failures/pytest-a07.log`，1.00秒）；此前新失败测试与平台回归41 passed（`pytest-a05.log`）。提示基线5失败、旧文案兼容2失败的原日志 `baseline-a01.log`、`pytest-a04.log` 均保留。新增断言检查状态/原因/操作建议、NULL/0、旧v2兼容、URL/明文及编码凭据/响应体/路径脱敏。

R1-02离线出口已满足；浏览器显示与整轮回归另在R1-08核对，六类真实联网继续pending。后续拿到授权时逐类从此清单续验，不自动开始采集。
