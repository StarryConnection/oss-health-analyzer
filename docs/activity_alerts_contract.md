# activity-alert-v1：独立活动下降诊断

状态：工程初值，预警有效性未验证；不改任何健康分、旧trend或fact-summary-v1。只读完整运行的严格验证聚合快照，再按用户月份筛选，不发通知、不自动采集。

## 固定输入与口径

- 只用月度Commit数、活跃贡献者数及其可信数量/身份/完整月份证据；后者要求Commit/Issue/PR/Release身份来源完整，不用Contributor快照替代。
- 从candidate-v1严格重建的子项证据消费 `commit_count` 和 `active_contributor_count` 的可用性与口径签名；总分不可用不自动否定可靠的独立子项，但来源unknown、依赖partial、身份不足不可当0。
- 同仓库/同run/同时间口径；月份严格递增且唯一。缺月中断。前3月冷启动；基期为此前连续3个可比完整月，Commit中位数≥5、月活中位数≥3才可形成比例。基期0/低基数为unknown，不以无限比值/补0处理。

## 状态机与冻结事件锚点

初值 `watch_ratio=0.70,severe_ratio=0.50,recovery_ratio=0.80,streak_months=2,history_months=3`。比较“低于”使用严格<；恢复使用≥，阈值相等案例必须测试。

1. 无活动事件时，若两项本月值都低于各自此前3月基准70%，进入watch，冻结这3月、原值与中位数作为本事件锚点。否则状态no_signal，不意味健康。
2. 活动事件内继续用**冻结锚点**。两项均低于50%连续2月变为sustained_decline；不让滚动低基数掩盖持续低迷。触发watch当月可算严重连续计数第一月，但单月不能直接sustained。
3. 两项均恢复≥80%连续2月才recovered并清空事件。未到两月保持原watch/sustained；不满足恢复重置恢复计数，不满足严重重置严重计数，但不自动撤销既有sustained状态。
4. 缺月/任一输入不可用/口径签名改变立即unknown并清空活动事件与连续计数，重新得到3个连续合格历史月才能判断。即使未改变完整历史，不能跨断裂拼基期。
5. 每月仅一个状态；相邻活动提示属于同一事件。每月记录该月首次状态/已知计数，不用未来确认回填过去事件。筛选只投影，不重跑筛选后状态机。追加未来不改变旧月结果。

## 结果与接口边界

结果含固定schema_version、rule_version、全部冻结参数、repo/run/identity、input_signature、每月status/reason、原值、历史基期/冻结事件锚点、比率、连续计数及事件起点。`calibration_status=unvalidated`、`provisional=true`，提示“规则诊断，预警有效性未验证”。分数不是概率，资料齐备不是准确率高。

接口对完整快照重建后再筛选；未知rule version拒绝，不读当前用户配置调阈值。规则内置且不可变，公式/阈值升级需新ID并保留旧实现；导出带完整参数/锚点。无新持久化成果文件或归档版本，MySQL不支持且不回退别的数据根。坏源文件报错，合法证据不足返回unknown，二者不同。

## 产品读取与冻结导出（M5）

- files v1：`GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/activity-alerts`；已有 schema v2 平台成果经会话保护的 `/api/v1/control/repositories/{repository_id}/runs/{run_id}/activity-alerts`。后者保留工作区/同源/会话边界，不开放平台公共读入口。
- 两者接受 `start_period` / `end_period` 与显式 `rule_version=activity-alert-v1`。严格读取同一组 summary/metrics 字节、校验身份与整运行指标，再对完整历史计算一次固定规则并投影。无bootstrap、搜索、联网或保存新模型。未知版本/坏日期400，缺运行404，坏来源500；MySQL501且不回退默认根。
- 传输附 `transport_schema_version=1`、`count_encoding=decimal-string-if-unsafe-v1` 和原样请求 `selection`。超过 JS 安全整数的观测/基期计数使用十进制字符串；null与0保留区别。摘要基于服务端规范值，标识输入一致性，不是来源认证或真人验证。
- 前端核对版本、完整参数、repo/run、v2六字段身份及月份范围，冻结只读响应；切换工作区/运行/日期取消并丢弃旧响应，诊断GET使用no-store。展示、CSV、HTML均消费同一冻结对象，不重算规则或健康分。CSV对公式文本和超过15位整数作文本安全前缀，完整原始证据仍在JSON证据单元格；HTML对所有证据转义。
- v1只按既有GitHub来源证据策略解释，没有v2完整远程/作者身份审计；界面明确说明。默认月分、calibrated-v1、candidate-v1、fact-summary-v1及旧成果不改，不推出candidate-v2。诊断不落新的curated文件，既有严格导入/归档合同无需扩展，恢复后由相同聚合输入与固定规则重建。
- 原生CSV/HTML复用既有保存桥；本轮原生实测在M6单独登记，不把普通浏览器下载算作系统保存对话框验收。

## 研究参数与代理目标

开发侧最多关注阈值60/70/80%×严重40/50%共6组；恢复80%与连续2月不变。只有在开发冻结、独立回放过关后才能采用选中参数固化新规则；未满足条件就以本文件工程初值作为activity-alert-v1，不称提前预测。

未来2月持续低活跃代理目标与事件统计见 [研究协议](model_quality_protocol.md)。合成用例只验证实现，不能冒充真实预警效果。
