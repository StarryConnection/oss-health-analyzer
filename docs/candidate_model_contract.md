# candidate-v1：冻结候选模型契约

状态：候选，未完成真实准确性／平台校准。对应批准的[整轮计划](plans/next_iteration_scope.md)；先通过模型行为门槛，再接产品。

## 公式和参数

- 保留baseline-v1、calibrated-v1及离线baseline-v2；新增candidate-v1，不改变默认模型。
- 计数曲线 `100 * 3*x / (a + 3*x)`；参考量为Commit／Issue／PR各10、Release为1、月活人数为5。0→0，a→75，10a→96.77；不是封顶，也不是拟合后的最优参数。
- 活动为四个有完整数量证据的计数分等权平均，缺任一项则组件不可用于总分。协作为月活分与合格PR合并率分的平均，月活缺失则协作不可用。PR关闭样本少于3则不使用合并率。
- 响应保留 `max(0, 1-days/30)*100`，对Issue关闭／PR合并分别要求至少3个时长样本和相应完整数量资源；可用项平均。这是采集的创建时间范围内已观察到的完成耗时，分别按关闭／合并月份归属，不是创建月队列评分，也不是首次响应；沿用metrics.py现有口径，不改历史指标。
- 组件权重0.40／0.35／0.25；活动有效且原始可用权重和≥0.60才给归一化总分，否则null／unknown。等级80／60／40只是候选描述阈值，不表示已校准。
- `model.candidate_scoring` 固定字段为version、curve、min_samples、minimum_weight、history_months，初值为1、rational-anchor75-v1、3、0.60、3；参数作为成果内嵌配置，曲线版本不能静默改变。
- 候选参数签名为完整内嵌model对象的规范JSON（sort_keys、紧凑分隔符、ensure_ascii=False、禁止NaN）UTF-8 SHA256；旧模型忽略此专用块，新候选拒绝未知字段／曲线。

## 证据、趋势和解释

- 只读已验证summary／metrics，不访问raw／processed。月份必须完整覆盖，所依赖collection／processing合法完整且无invalid；真实0保留，缺失不补0。
- actor身份质量仅约束需要账号的月活，不抹掉可靠数量。不可由全局partial推断所有字段不可用；也不可由fetched=0推断平台不适用。
- 无source旧成果仍可展示观测计数／归一化输入诊断，但候选总分证据不足；原健康分数不动。
- 顶层增加候选专用provisional=true及candidate元数据（独立version、status、calibration_status、parameter_signature）；月份增加evidence，记录输入子项签名、组件原因、原始有效权重、总分限制及历史基期；comparison_basis记录真实前一期，period_signature覆盖月分及时间证据，历史基期保存活动签名。筛选保留自包含证据，解释仍须与完整metrics重建匹配；这些哈希用于一致性校验而非证明来源真实性。只对候选允许这些字段。
- 月分不依赖窗口或未来行。历史证据仅使用此前连续3个完整且输入口径一致月份的活动分，中位数为基期；记录具体月份、值、差值。不足／断月／零基期不产生无限比值。不将趋势反向混入月分。
- 邻月输入／组件签名不同，不给可比的score_change／drivers／trend；过滤保留已冻结月分和历史证据，只重建展示区间摘要，不重算参数。
- 解释从完整冻结运行及内嵌参数复核，再筛选。精确归一化权重计贡献，六位展示及舍入差额，不用舍入权重重乘。

## 数据授权及分组

证据根 `build/acceptance/model-candidate-20261017-2348/`；inputs为独立只读普通文件，输出另置outputs／workspace。6运行、28仓库月、24文件，不含凭据、raw、processed、runtime、私人标注或历史实验报告。原件和副本SHA均登记；只读副本不是硬链接。

- 开发组：Hutool、GitLab runner、pandas 2024。诊断显示开发组pandas所有12月的Commit／Issue／PR／月活均达到旧封顶；runner四种活动计数也均达到旧封顶；Hutool的PR／Release为真实0且月活null。缺source的pandas仅作观测值诊断。
- 审计组：Sa-Token、GitLab CLI、FastAPI 2024。分组在开发诊断前已冻结；M2冻结参数后才做一次最终描述性对照，不据此调参。
- 没有独立人工标签；准确率、F1、置信区间为null／unavailable；研究状态保持未验证。允许合成行为测试，不冒充真实效果。

## 验收门槛

1. 手算、单调性、数值范围、零／缺失、少样本2／3及最低权重边界全部通过。
2. 10和100可区分；完整空月不健康；仅响应不能得总分；未知来源不升级为完整。
3. 追加未来行、改变筛选／当前配置不改已保存月分；断月／组件变化不输出虚假趋势。
4. 旧模型相同输入结果不变；原件和输入副本SHA不变。
5. 缺参考不声称准确性提升。任何行为门槛失败先修模型，禁止先接UI。

## 产品兼容

候选为可选`health-candidate-v1.json`，旧三类必需文件和calibrated槽位不变。新任务才生成；旧运行不补写。files API、解释、候选区、同口径比较、CSV追加字段和离线HTML同步读取同一成果。导入严格校验，候选归档版本3；不含候选仍为1／2，合法旧成果兼容。MySQL不支持候选，拒绝边界不得影响旧双模型。原生保存／离线重开及同源新EXE验证通过后才称软件可用。
