# 2026-10-19：M2预警审查发现与修复

- 当前骤降不代表未来两月持续低迷：future_low=false须计误报，不能冒充延迟发现来降低误报/仓年；回放先确定目标事件，再对齐策略信号。
- 正负结果窗都要按未来月份区间互斥，不能仅让负窗互斥或把输入起点当结果起点；同一目标的early/late信号只占一个分母，重复另计。
- schema-v1的source=None是合法未知，不可直接.get导致异常；保存baseline阈值来自内嵌参数并校验run，必须有与当前配置不同的回归用例。
- 上述预警首审1P1/4P2已修、独立复查无遗留；80定向通过/1Windows链接权限skip。评估器已交接并发现独立问题：不同参数不能合池，开发输入不可预选prototype绕门槛，冻结依赖必须含共识/读入/时间身份，解析和摘要同快照。
- M1路径名单不等于完整身份：真实研究无身份scope只诊断；同路径异平台须拒绝，v1需显式稳定GitHub ID+字节绑定，不自动补旧身份。修复至b9d1797，联合117通过/1环境skip，M2末次复查中；这些只证明软件契约，真人/真实效果仍未验证。

# 2026-10-19：模型质量M1核对

- 旧28月仅4月source已知/3月可评分，缺分主要是24月source未知与1月权重不足，不能靠调整曲线解决或补造source。
- GitHub名单12仓均公开非fork/Python；元数据不能证明未被调参使用或维护者家族独立。缺独立真人时准确率/F1保持null，旧审计样本均按暴露处理。
- 持续下降规则须冻结事件初始基期，否则滚动中位数随低迷下移会出现伪恢复；缺口立即unknown，不能把无提示称健康。
- 外层venv缺dotenv，全局Python3.12现有环境具备所需依赖；保留首失败，不安装。M1定向4 passed不外推M2、真实效果或产品验收。[记录](docs/experiments/model_quality_2026-10-19.md)。以下保留历史。

# 2026-10-19：0.9.2交付及动态补验边界

- 正式新包从clean ca4d669隔离工作树构建，用户dirty不清理；版本外无业务行为变更。新EXE实际服务JS/CSS须与同源staging逐字节核对，构建成功不能替代原生/浏览器证据。
- 恢复中取消的可重复验证需仅测试包装器暂停于真实首项commit后的安全边界，再真实点击取消；TTL置真实preview expiry为monotonic()-1走正式过期校验，不能把取消后失效当TTL，也不冒称自然等待10分钟。两浏览器均验首项保留/第二取消/第三未处理、过期确认拒绝及重选恢复；过期取消按幂等清理返回discarded为预期，无需扩大业务修复。
- 无参数记忆必须先通过真实产品选择/Activate生成偏好，再关闭并以空argv启动；本轮新EXE确实恢复隔离workspace-target。原生三个bootloader/GUI退出均OS句柄0/0；真实用户偏好和成果不动，不外推同时存在全部覆盖参数的组合。
- PyInstaller warning文件不包含日志里的全部隐藏导入警告：原sidecar汇总两项pycparser，完整日志还含tzdata。已补说明和三项清单，原包/manifest不改；独立复查关闭，不从可选导入警告推断运行失败。
- Edge155与Chrome155各16组动态、宽窄截图、冻结下载及离线通过；仅两个Chromium产品，不代表Firefox/WebKit。6条预期404/503和41个切换中止请求如实保留。新包SHA44dfbf45…，见[交付报告](docs/experiments/candidate_p2_delivery_2026-10-19.md)。以下保留历史。

# 2026-10-19：四项P2修复发现与验收边界

- 候选分数对象不能当组件数组渲染；保留原对象，增加已验证同运行同月解释明细，避免重算或伪造权重贡献。min4/.75回归为.533333/40、.466667/35，不可用响应仍null，冻结脱离原对象。
- 部分失败的候选schema必须保留每运行可信flag；无flag失败是not_generated、有flag失败是not_read。独立审查进一步指出成功项flag/presence也须双向校验，8c7926f补齐，最终完整差异复查OK。
- Vue布尔属性即使绑定空字符串仍disabled，改显式布尔比较；10状态正式模板渲染与真实浏览器点击共同验证，不能靠DOM强制启用。独立浏览器7/7限空闲取消/票据/任务门禁/刷新及宽窄；恢复中取消/TTL过期仍仅自动覆盖。
- 旧保护111清单包含本轮明确要改的旧统计报告及ArchivePanel，最终应写109不变+2授权变化，而非111全同。用户dirty、真实数据、旧EXE/原frontend/dist不变。工具误建字面NUL文件已核对来源与扩展路径常规文件身份后清理，不改系统设备/权限。
- [本轮实际验收](docs/experiments/candidate_p2_acceptance_2026-10-19.md)：Python1284/5环境skip、npm495/0skip；旧包不含修复，未新原生/联网/模型有效性结论。以下保留历史。

# 2026-10-19：P1兼容性修复与验收发现

- 十进制toFixed并不等价Python对输入binary64的ties-to-even，普通reduce也不等价fsum；候选专用精确助手及逐位Python oracle覆盖，旧模型与容差不动。
- int/float/负零/指数不能用三个全局类型变体猜Python签名。v1/v2在严格验证/筛选后附加原canonical文本，SHA与解析对象都核对；内部文件/解释/ZIP保持原形状。下方旧“还原字段类型”建议已被本轮协议替代。
- 放开默认SHA还不够，min_samples/minimum_weight及真实参数SHA必须贯穿资格、子项/输入签名与解释。大整数输出投影精确，但raw字符串仍拒绝；不同配置可读不混比。
- 完整独立审查找到空窗口HTML只循环月份而漏模型材料；模型层独立保留后复查放行，正式回归现477项。不得以CSV通过代替HTML空窗口通过。
- 实际原生系统对话框8份保存、归档11/55恢复、6份HTML离线可读；驱动卡片小数/中文规则假设、移动滚动截图位置、初始化门禁需刷新、owner等待超时均如实保留，不当成业务修复或伪造退出。
- [P1专项通过](docs/experiments/candidate_p1_acceptance_2026-10-19.md)，四P2[未修交接](docs/plans/candidate_p2_handoff_2026-10-19.md)。浏览器worker额度失败，主代理动态补验不等同独立QA；111保护SHA不变、实际父/GUI0/0、10端口释放。以下保留历史。

# 2026-10-18：候选模型M4/M5发现

- 解释字段不校验就等于把未验证文案当证据：参考量/封顶/公式/标签与月度change必须按固定参数重建校验；period_signature需按后端canonical JSON重算，且放在最后以免掩盖具体失败原因。
- Python与JS的JSON浮点渲染不同（1.0 vs 1）；前端重算哈希必须按字段类型还原int/float，不能假设统一规则。
- 候选比较单元格是“分项→分数”对象，旧模型是组件数组；导出投影必须归一化，否则两候选运行导出直接TypeError（单运行用例覆盖不到）。
- 候选标记存在但读取失败时不能降级成“旧运行无候选”的v1导出；保留not_read或拒绝导出，二者取其一且要显式。
- 浏览器合成鼠标事件未送达WebView2内容，原生保存对话框因此未验；这类“看着执行了”的自动化必须核实真实效果而不是只看脚本exit0。

# 2026-10-18：候选模型M3接入发现

- all([])不能代表有完整历史：unknown/incomplete多月合法候选在内部校验被误拒；修复仅使用可见真实前序或自包含基期，不改变旧分／参数，真实副本API29与新增79项回归通过。
- 列表只省略未设置的候选flag，不能exclude_none丢失旧null日期。v2坏候选独立路径须补真实API三类篡改500断言，不能用v1测试代替；只读复查已闭环。
- 格式3仅在含候选时采用，旧1／2及早期贡献扩展保持兼容，128文件容量不扩。主树145项及真实35文件ZIP往返通过；较长QA目标partial、短新目标成功是不同场景，不从脱敏import_failed推断精确底层错误码。

# 2026-10-18：候选模型M2验证发现

- 现有生产耗时指标按closed_at／merged_at归月；本轮契约“创建月队列”是文案错误，纠正说明而不改变13指标。合成跨月metrics→candidate回归已验证二月13／14天及55响应分。
- 仅完整validate入口能拒绝篡改不足以保证筛选／解释安全；新增月级comparison_basis／period_signature、历史活动签名，解释从完整metrics重建，补四类历史／变化字段篡改及合法筛选回归。只读复查无遗留。
- 冻结候选不接受改锚点的持久化结果；敏感性只作观测曲线诊断。主树68项定向通过，参数与72保护SHA不变；缺source年度旧成果新总分仍null，总28月仅3月可评分，不能为可用性美化门槛。

# 2026-10-17：候选模型M1诊断

- 固定副本开发组显示旧数量封顶确实影响此小样本区分度：pandas 2024连续12月四种计数（Commit／Issue／PR／月活）均饱和；runner月度四活动项均饱和。不能从6运行外推全平台效果。
- 两个年度旧运行缺source，只能提供观测指标诊断，不给新候选完整证据资格。四个新v2仍有身份／质量限制；不得通过替换null或假造source使新总分可用。
- inputs／outputs严格分离，不使用raw适用性推断；SHA保护72项一致。审计组在开发诊断前已冻结且尚未评价。M2先完成公式／证据门槛，再接产品。

# 2026-10-17：三项来源／覆盖P2修复结论

- 已有资源原因可直接汇入逐月限制：固定顺序去重、兼容source_incomplete总码，不新增schema；总码用中性覆盖文案，具体采集／身份原因继续保留。
- 来源known应接受并原样保留合法unavailable；Release精确复合串需在比较及冻结证据中统一接纳，但不能放宽commits字段或任意管道。小型共享谓词足够，commitTimeBasis.js未修改。
- 新谓词测试必须加入显式npm入口；unavailable夹具必须同步summary／模型source，不能只改coverage。reviewer发现后已补，最终238项实际执行，两路复查无遗留。
- 四新两旧真实curated离线验证不改原值；Gitee来源已知仍可因来源签名／覆盖／组件受限，GitLab即使定义一致仍可因当月覆盖不足不可排名。“来源known／读取complete”不是完整质量或排名许可。
- 完整1195／5skip、前端238、API60、JS41、原生实存12及末轮28检查通过；本轮定向视觉／原生与clean38287a6新包完成。额度失败、file默认阻止及验收脚本输入错误保留；1284保护文件和24来源／72副本不变。[交付证据](docs/experiments/source_coverage_p2_acceptance_2026-10-17.md)。以下发现属于修复前历史。

# 2026-10-17：公开验证范围与新增来源校验问题

- 当前软件真实联网验证范围仅四已测公开仓库；私有／自建等场景未具备条件，未验证，不当作当前公开范围必须补采的阻塞。视觉、浏览器和原生相应范围已有执行证据。
- 除原两P2外，comparison.js还只给旧Commit复合时间字段开特例，普通路径正则会拒绝四个真实v2成果的Release合法值published_at|released_at|created_at。仅补actor unavailable仍无法恢复known来源；四份真实API快照的生产helper内存隔离诊断均确认，详见[新增P2及范围](docs/experiments/public_scope_remaining_issues_2026-10-17.md)。
- 三项均为来源/覆盖说明或校验问题，不等同Commit时间门禁失效；不得通过改成果字段、补造身份或将partial强制full规避。没有新的性能故障测量，不把1.55MB chunk提示升级为已实证卡顿。

# 2026-10-17：视觉与原生续验发现

- 真实页面显示五资源 collection complete 时，逐月仍出现“来源采集未完成”；coverage.py 把 actor_identity 非 complete 与采集不足共同汇为 source_incomplete，workspace.js 的文案把身份质量限制解释成采集缺量。限制状态应保留，原因需准确区分。
- comparison.js 的 sourceBasis 只允许 complete/incomplete/unknown 身份状态，后端合法 unavailable 被降为未知来源；真实两个新 Gitee 运行出现此状态。它与 Commit 时间 known=committed_at 不同：原始审查快照可保存且模型“不直接可比”，不能将此误报为未知 Commit 导出绕过。
- 新 EXE 与独立浏览器 dist 三个资源哈希完全一致。原生实际保存新 Hutool CSV/HTML，CSV精确检查单行、committed_at、51个Commit、2026-09；HTML含可读标签。窗口重开恢复旧运行且标签仍作者时间优先。首次遮挡截图及受限环境启动失败不作为通过证据。

# 2026-10-17：新提交时间与窗口发现

- Commit服务端过滤与原作者时间归月不能混用；用户已批准新Gitee/GitLab v2统一committer时间。以committed_at标记和平台原生字段强一致，旧成果不补字段，不以相同“9月提交数”名称掩盖变化。
- GitLab创建下界/上界及Gitee有序创建窗口减少历史翻页；Gitee Issue since只是更新时间下限。遇起点相等继续、缺日期/乱序/跳页/端点变更不声明完整，窗口Link不改写原查询。四实际样本20资源complete、Commit1–3页，身份不足仍partial_application。
- 前端原候选存在四P1：未知单成功项导出、冲突仍展示、协调篡改派生字段、committed_at原生别名/缺marker。8276f1f修复并独立复核无发现；真实新旧API产物接入35检查通过。
- 原frontend/dist六文件同属保护基线。不能只升级后端却加载旧bundle绕过门禁；f6e3f85在创建运行时前解析首个文档head真实能力meta，拒绝注释/脚本/模板、重复及未知声明，--frontend-dist仅选独立构建不换工作区。标准库HTMLParser替代正则并经两P2复查。
- 完整1187/5环境skip、frontend235，实际raw/API160与新静态资源ASGI15通过；CSV/HTML实际生成18份，但不是渲染/视觉或原生保存通过。GitLab原生快照返回合计2000不证明全历史贡献总量，不补造账号；旧GitHub固定研究集与模型配置不动。详见[验收](docs/experiments/commit_time_window_acceptance_2026-10-17.md)。

# 2026-10-17：快照适配与身份质量发现

- Gitee native contributors单响应Hutool446条、Sa-Token81条，无page/per_page；旧通用分页重复20次不是历史完整性证据。真实Hutool另有1条完全无快照键的合法贡献行，不能只改name/email去重就声称全部修好。
- 3893545按原生单数组保留无键行，并在v2Gitee标准化用snapshot-row:<物理行号>作局部记录键；raw不改，不把位置键/姓名/email/login当账号。GitLab分页无键仍保守拒绝。完整源快照计数/贡献总量不受账号身份不足牵连。
- 原contributors未累计actor_events使0/0恒报complete；现三档status/reason与事件计数解耦，严格source schema不扩字段、旧v1不变。审查发现17与017别名可能重复计数，主代理统一数值record/user/actor键，两个平台新增回归并复查解决。
- 最终source1150/5skip/2warning、定向187及真实子资源下游28检查通过，1282保护不变。真实验证其他资源明确not_requested，不能写成四仓完整重采；Commit时间口径未获决定，窗口过滤这一项仍未实施。见[快照修复记录](docs/experiments/contributor_snapshot_acceptance_2026-10-17.md)。

# 2026-10-16：四仓真实联网发现

- Gitee Issue Link含内部sort=created_at，实发第2页400，messages明确sort does not have a valid value；同请求仅改created后200/80条。直接不带sort单页可成功，不能据此归为偶发网络失败。2b88487仅校验同源后正规该精确值，7新测试/真实Sa-Token180条全open队列及Hutool两页200条通过，独立只读审查无发现。
- 四仓真实样本均公开，Hutool请求dromara/hutool现返回chinabugotech/hutool、ID164748；使用稳定身份而非自行换样本。两平台Token在真实.env存在，上一轮只查进程环境的false不说明.env缺配置。
- 现有平台采集全历史后本地窗口筛选，20页经常不能证明完整，已有数百窗口记录仍将相应指标置null。Gitee贡献者原生条目缺稳定ID且Hutool分页返回过量快照，本轮不伪造账号或完整性。GitLab版本接口有凭据403，仅记unknown。
- 首轮全局12min deadline导致Sa-Token取消且未发布Gitee批次manifest；保留raw失败与已完成Hutool，后者用实际阶段函数处理，新workspace重采Sa-Token。不是伪造批次成功，也不覆盖原数据。
- basetemp过长造成扩展回归WinError206，保留100pass/1fail，换新短路径101通过；完整1118/5skip/2warning，raw与受保护API181通过，1282保护项不变。修前整仓partial成果与修后Issue子资源通过分别标记，不把后者外推为整仓通过。详见[真实联网报告](docs/experiments/public_repository_online_acceptance_2026-10-16.md)。

# 2026-10-16：联网基础检查发现

- 官方站点基础连接无阻碍：GitHub/Gitee/GitLab DNS及直接TLS1.3均验证通过；六次无凭据HTTP有200/301/401明确响应。Gitee用户及GitLab版本接口401只说明未认证，不能诊断已有Token无效或确认服务器版本；GitLab301未跟随。
- 当前进程三平台Token布尔均false，未加载真实.env或读取其他服务内存，不能据此说本机没有凭据。HTTP继承环境代理，直接socket TLS独立检查，未记录代理地址/响应体或关闭证书校验。
- 外层.venv缺pytest，与系统Python3.12/pytest8.4.2不同；首失败保留后用现有解释器隔离执行57项通过，未安装依赖。此轮仅新增文档与ignored证据，不修改采集器。
- 当前缺口为明确仓库URL、实例及只读凭据，不是三官方站点网络不可达。六类真实采集仍pending；1282保护项before/after不变，完整证据见[联网检查](docs/experiments/platform_online_connectivity_2026-10-16.md)。

# 2026-10-16：非视觉逻辑发现

- Python贡献先乘精确归一化权重再保留6位，JS原乘6位展示权重；如80×(0.4/0.7)正确45.714286，展示0.571429重乘成45.71432，会错误判component_set_unknown。c9a0dd3对齐后端计算顺序，容许1e-6贡献舍入误差，篡改2e-6仍拒绝。
- 上轮真实API夹具仅有author.id无login，v1协作人数为0，不能触发此误差；本轮加合成login并检查已存双模型原值，先复现baseline事实丢失再修。没有给真实旧source或actor证据补值。
- comparison/insights两个旧helper也先舍入权重后计算贡献，现修正夹具顺序且保留原组件变化/篡改断言；不是扩大容差掩盖失败。
- verify_local此前只覆写用户npmrc，仍继承NPM_CONFIG_SCRIPT_SHELL/WORKSPACES/GLOBALCONFIG，合成无效shell可打坏实际前端阶段。06333fa清理全部该前缀，再设不同空user/global配置，测试证实宿主合成配置字节不变、父环境恢复和真实测试数>0。
- 本轮按用户明确要求未做视觉/原生/重建，源码自动1111/5skip、前端220通过；旧EXE1a3aaa8不含c9a0dd3，不回填其新源码可视通过。1282保护文件0变，证据根nonvisual-20261016-01a14236。

# 2026-10-16：续接发现

- 真实source-v1三月新夹具3/2/1暴露事实规则只接受collectionStatus=complete，而v1合法值为success；新管线回归初次失败后按来源schema区分修复920fb66。旧两月夹具无法发现此问题，仍原样保留，未给空月补0。
- 首轮新增回归还有测试端显式Jan-Feb范围与默认Jan-Mar coverage不一致，已改为与UI默认相同的空筛选范围；修正后单独保留产品缺陷失败，避免把QA错误算产品故障。
- R3历史harness在loading时取消勾选属于非法动作；本轮改为真实离开/重挂载并释放原受保护响应，完整主入口0。资源模式独立补核：五项完整复用、页限仅commits复用、unavailable全部fresh，原源/任务不覆盖；不是联网请求节省证明。
- R4首构建QA把相同空npmrc设作user/global导致double-loading，已保留r4失败，用新r4-02两个独立空配置通过。源码浏览器使用新生产dist，不复用旧root dist。
- Luna/max运行20119f52工具前fetch failed，主代理未切换模型；主代理审阅不能算独立子代理通过。GUI/Browser插件与MCP未提供，Playwright只补浏览器，系统对话框原生项仍pending。
- 当前默认完整入口实用PowerShell7.5.7，不沿用旧7.6.5；日志中文终端解码异常未损坏validation.json，仓库路径实际Unicode/存在性核对正确。浏览器没有OS句柄则exit unknown，service/driver由Popen实际保留0。
- 正式构建显式VITE_API_BASE_URL为空、QA原未设，导致env对象/minifier产物不同；首哈希断言失败保留，后用新r4-03-packaged-dist直接服务正式包dist，完整148断言通过并实际复看关键6图，未伪称原QA字节相同。
- 冻结EXE --help在desktop_app.main中显式弹native notifier，不是console立即返回；误作无交互冒烟35s超时，subprocess自动终止launcher。仅对本次精确EXE/--help/创建时间匹配子进程保留句柄并正常关闭，子0、父unknown；不算冒烟/业务原生通过。后续不要再用无人值守--help验收windowed包。
- 新包clean1a3aaa8/0.8.0、SHA bf815b83…已核身份，最终保护1280基线0变、宿主不变、仅2声明新包文件增加；旧包与失败轮次保留。

# 2026-10-15：续接审计

- 完整交接只读核对补充：当前PATH为Node24.15.0/npm11.12.1，不把浏览器工具捆绑Node版本当系统开发环境；两处真实curated同7/15/230但附加baseline-v2数量不同。旧包0.3–0.7实际哈希/资源匹配sidecar。
- R4 execution06已留下134项成功断言，但无独立退出记录/完整事实卡焦点视觉复核；R3 c426只有源归档不能据目录名算已验。原生HTML读取曾被Sky工具挂起，无observation则退出unknown。宿主无活性不等于自然exit0；保护after本轮实际全部无变化，仅6个允许新包文件新增。
- 根记录与37项状态表停在10月13日交接，实际HEAD60c5d57已包含R4贡献结构全链路/浏览器与验证工具提交；部分“未提交/pending”是旧文档，不是当前代码事实。需以源码/实际证据回填而非重复开发。
- R2原生补跑记录请求390宽、实际约790，ExitCode仍unknown；未复现旧白图不足以证明旧抓取失败根因。补证据应保留真实像素宽度与实际句柄退出，避免按提交标题直接宣称全部通过。
- 本地复验脚本实际为scripts/verify_local.ps1。首次检索曾误写validate_local.ps1与猜测测试名，均未产生修改；已用rg --files定位真实入口，后续按源签名调用。
- 贡献扩展此前有三处确定缺陷：backup只验证核心/健康而不验证扩展；v2 API的identity合并覆盖扩展schema1；合法source-v1扩展可导入却被App当404且投影只接受v2。已独立修归档112项通过，API/UI交由独占worker继续；主任务自动生成保持明确的CLI显式边界。
- 旧目录导入按白名单只复制已知文件，与当前保留15个离线health-baseline-v2.json的已决边界一致；不机械改成拒绝所有兄弟文件。新归档通过schema2让不识别扩展的旧读者拒绝；无法事后修改旧二进制通用错误文案。已知contributor-structure.json的未知版本/坏字段严拒。
- 首个归档补丁因_select_runs实际签名在同一行而未匹配，工具整批拒绝且未写入；按真实签名重做后，新增混合v1/v2/扩展字节往返、旧版本兼容、坏字段/source/身份及正确hash下非法扩展拒绝均通过。
- verify_local.ps1第576行前端生产构建写到短临时目录，finally会清理，不更新仓库frontend/dist。主代理曾错误提供root旧dist给R4worker，已承认纠正并保留首轮；新执行使用clean构建包的frontend-dist并逐文件核hash，不能仅凭源SHA为UI输入背书。
- R3 UI首两处失败均为harness：搜索任意code会误匹配新任务retry_of字段；API已cancelled不代表页面轮询已更新按钮。应匹配实际任务ID栏，并等待UI控件可见。修正QA不需改产品，已成功主路径不能被故障注入的后续定位失败抹去，仍需限定场景报告。

# 2026-10-13：交接审计发现

- 共享Git在冻结验收后已有521f111/ef7275c/b18f35f（baseline-v2及GitHub分页）新提交，源版本仍0.7.0。须按实际SHA区分源码、测试及包；新提交说明有2项失败，仅称既有不足以据此写最新全量通过。本轮未重算或回滚。
- native02最新A重开截图主要显示资料库上部，不能单凭文件名认定下方别名已视觉核对；A隔离配置仍保留原字面HTML。锁失败截图与验证JSON共同证明提示及旧目标SHA保持。最终保护after仍缺，不能把before1257项视为最终保护通过。
- 实时批准包进程与19290/19292–94监听均未发现，但旧observer停在monitoring且业务退出码null；保留unknown。本次只读审计，没有据旧PID停止进程。证据快照在handoff-audit-20261013-01。
- 本次交接只做文档/证据核验；完整范围仍为四轮37项。8个R4未跟踪文件是有效候选成果，来源版本/身份/归档接入仍待主代理独立集成，不清理以凑clean构建。

# 2026-10-12：四轮实施开工发现

- Windows/Python当前实测：同一ZIP路径lstat与打开句柄fstat的ctime不同，直接跨查询机制比较六字段会误拒正常保存文件。归档入口改为跨机制比较设备/文件ID/长度/mtime/链接数；ctime只在路径前后、句柄前后各自比较，并在读取后再次核验目录安全。选中、预览与提交还独立复核归档SHA；首轮7项失败未删除。
- 归档提交持有会话activation锁以序列化任务/工作区变更，取消路由必须绕开该锁而只触发原workflow事件；否则取消要等待恢复完成。真实三run测试取消第二run后得到1已导入/1失败/1未处理，第一run完整保留，后两run不留下成果。不是整批回滚。
- CLI临时文件原子创建采用同目录完整写入/fsync后排他link；现有目标不替换。Windows路径/句柄ctime差异同样会影响刚创建ZIP的读取，已用实际create→preview→restore入口验证。原生保存使用已有模式的同目录临时文件+os.replace，锁失败保留旧字节；真实系统窗口与新包仍另验。

- 资料库旧dl第二列auto会被长repository_id撑大，将其他字段挤成竖列；长身份整行、两列均minmax(0,1fr)、390px单列后实际字段宽302px，标签高15px，身份client/scroll均302，无页面横溢。比较HTML的两个模型表也需独立滚动容器，不能只包指标表。
- 默认隔离验证的32位GUID临时目录仍会使Windows深层curated staging路径超限；改为8位随机名、碰撞拒绝和精确安全清理后全量通过。PYTHONUTF8不能用于解码cmd/mklink的系统编码，错误会进入subprocess读线程并污染线程异常断言；显式mbcs保留原安全断言。最初两项失败及22 warnings诊断保留，不改产品路径门禁。
- 合成GitHub服务也需认证后的仓库元数据接口，因为新采集器在五资源前核验当前访问；固定synthetic ID/path/private返回不增加资源请求计数，不声称自定义fixture API拥有官方平台身份。

- ZIP恢复的unchanged状态也必须在提交时复核源/目标、工作区空闲与取消；只沿用预览状态会误报预览后已改变的目标。现通过既有严格导入器commit重验，不重写curated内容，变化/取消回归通过。
- 作者集中度和留存不能使用Normalizer的actor_login/author_login回退字段作为作者证据；只按正整数raw.author.id与明确非Bot证据形成平台/实例子集，GitLab commit无原生账号ID时保持unknown。Normalizer行无重复六字段身份，scope须来自已经验证的manifest；显式身份字段冲突仍逐项拒绝。
- 本地验证脚本的子进程隔离新增独立/分隔PAT名，但不能误删PATH；默认pytest必须指定同轮短basetemp。脚本只持久命令/阶段/退出码/安全计数而不保存原stdout/stderr或环境值，失败细节由相关独立验收日志补足。

- 原生03候选的A/B偏好隔离和重置后默认重开已实际核对；窗口恢复、保存冻结内容、失败保留及离线HTML证据与build身份对应，不依赖源码浏览器代替原生。系统保存框焦点AX偶归属搜索，已按可见输入框/选中文本/输入值核验操作并保留限制。
- 现有v2列表每run严格读summary/metrics/health/calibrated，v1亦读成果。1000项热读取约10.89秒；App同时workspace/runs会重复完整枚举。选择合并启动响应，避免放宽字段/文件验证或持久缓存导致篡改漏检；单次runs仍有其成本，优化结论需前后实测。
- 当前严格导入合法契约是summary/metrics/health三必需、health-calibrated可选，计划“四必需”文字不应拒绝既有baseline-only合法成果。备份文档已明确差异；归档使用相同契约而非制造缺失模型。

- R2纯比较中的“同仓双run”应核验稳定platform/instance_url/remote_id/repository_id，不将可变path/visibility用于同仓关联；每个artifact仍与自身完整身份严格一致。已由12项测试和实际合成API形状核对冻结。四个辅助模块进入151项npm入口，尚未接入UI，不能计为第二轮整体完成。
- R1原生候选01（clean adb6ea3、0.6.0、SHA256 02abf2c1…）实际在同profile/同工作区重开后回看板，未恢复关闭前guide；两次真实截图位于 r1/native/01、02，业务/包装父子均实际exit0且19277独占bind后释放。根因为既有private_mode=True使localStorage不能跨进程；保持私密模式，补仅白名单视图偏好的原生存储，不把候选01算R1交付通过。候选和首失败证据保留。

- R1-04主代理审阅发现用户在初始读取期间手动导航会同时丢弃可信工作区ID，以及资料库open-run等待详情后无代次保护地导航。已交原独占worker最小修正；未把定向helper/build通过当浏览器完成。
- Browser插件/skill不在当前会话列表，使用既有regular Playwright/Edge。配置依赖的Playwright为1.62.1、Edge155.0.4283.45；Node REPL的ESM入口缺省导出失败，现有Node CJS require已验证可用，不安装依赖。Python普通环境无Playwright，此缺包检查不记为浏览器验收。

- 定位旧验收脚本时初次搜索旧build/acceptance遇到既有ACL拒绝范围；未改权限或继续递归。随后从已提交验收记录定位准确 `platforms-20261011-01a129b9` 根；后续仅读取该合成证据和本轮新目录。保护基线1250份文件的摘要覆盖与旧ignored临时目录ACL是不同范围。

- R1-01区别服务器有效等待与缺失/非法头的普通退避；有效0/过去日期为0，120/未来日期不截断。显式预算约束累计重试等待，不能提前请求来满足预算。
- 当前受限 pytest 在开始后无输出且CPU不再增长；已保留中止证据并实时验证仅结束拥有的子进程。相同合成API测试在受支持执行环境0.62秒完成，未修改测试断言或真实配置。

- 最新权威Git状态为clean dd80478，已增加四轮37小项计划；此前04bbf20只是平台交付，当前目标是后续四轮的实际产品/验收，不是重复旧计划的完成审计。
- 六类真实联网经用户明确选择待验收；当前无git remote，真实参考标签和额外评论授权未提供。离线功能继续，条件项依各轮原要求单独pending。
- control/workspace现有仅提供工作区name/root_kind，没有跨重开稳定隔离ID；计划R1-03允许最小扩展受保护安全字段。runIdentity已有v1/v2隔离，偏好必须校验受保护运行清单，不能仅按名称恢复。
- 前端npm test当前显式列5文件；新增偏好/诊断测试必须加入实际入口，不能文件存在即当执行。capabilities已有构建、目录布尔值、串行/凭据就绪等安全事实，诊断需严格投影白名单，丢弃路径、私有身份及任意错误正文。
- 平台客户端无现成累计等待预算；GitHub已不截短Retry-After。平台修复将默认完整可取消等待，显式预算不足才退出，合法0/过去HTTP-date为0；不擅自改全局超时或网络权限。

以下保留此前编制和交付发现。

# 2026-10-12：四轮详细计划编制发现

- 实时Git基线7d68fd4与总纲交付一致，0.5.0后没有新的功能提交；不重复深度盘点已核对模块，也不把计划书当实现证据。
- 用户此次要进一步拆分四轮任务，规划沿用既有65–70、81–87，并用R1-01等轮内编号细化；每项限制范围、明确依赖和独立提交，条件性任务不阻塞可做项。
- 规划继续由主代理独立完成。共享App.vue/API/身份/导入/根记录由实施主代理串行负责；未来worker只负责分配文件、不回滚他人修改。
- 当前严格成果导入、平台受保护读取、任务重试、显式前端测试文件清单是必须复用的边界；备份、可选指标、新模型扩展须同步其版本/白名单，不直接放宽旧契约。
- 四轮拆成8/7/11/11共37项；每项写前置、实施、负责、验证、完成、提交，索引提供单项提示，轮次文件提供整轮/分组启动说明，不新增88之后的全局编号。
- 第3轮按A采集恢复、B性能、C备份恢复、D交付自动化接续；A/C结束即做相关70，不积攒到最后一项。性能先测后改，CI以实际托管条件为准，未远端运行仍pending。
- 第4轮事实规则、作者集中度/留存与工具可离线限定推进；真实模型评价/新版本需独立参考与验证条件，首响需明确额外评论范围。旧四必需成果、13核心指标、两历史模型仍兼容。
- 新索引、共同约定与四轮文件共6份，原总纲只追加详细入口、docs索引新增导航；根三份记录保留此前全文，本轮不修改产品实现。

# 2026-10-11：后续推进规划发现

- 实时HEAD为04bbf20，Git工作树干净；最新交付记录显示0.5.0及71–80平台接入已经实施，不能按上轮计划编制时的“待实施”状态重复开发。
- 现有交付明确保留Gitee公开/私有、GitLab官方公开/私有及自建公开/私有或internal真实联网待验收；自动、合成、浏览器、原生证据不能代替这些条件。
- 65–69仍为既有待实施路线，本轮评估其顺序和范围，已有编号复用；新路线先核对源码、文档及编号再安排。
- `workspace.js`的filterRuns已搜索仓库、run ID及平台/实例/可见性等v2身份字段，不再规划“新增基础搜索”。App.vue的localStorage仅保存主题偏好，WorkspacePanel的tab和搜索仍是内存ref；上下文恢复应承接66。
- platform_collector逐资源执行并写manifest，尚未提供67的合格资源复用契约；control/capabilities已有版本、构建身份、目录布尔值和串行状态，诊断导出应复用这些非秘密字段。
- 在platform_collector.py的_retry_delay及其调用链发现静态限流问题：数字/HTTP-date等待被min(60.0, ...)截短，120秒要求仅等60秒。没有动态复现或修改；将修复、可取消完整等待和假时钟测试纳入81优先项，并对照RFC9110等待语义。
- longitudinal.py的现有比较验证两个年度报告及固定五仓库，不能当普通任意仓库比较已完成。calibration.py是场景约束/敏感性评估并写provisional=true；新平台模型效果仍需真实参考和独立验证。
- 常规CI配置的Git受控文件未命中；未来自动化先以隔离无真实凭据的本地验证入口为基础。无性能实测，不宣称当前有性能瓶颈。
- 新编号81–87开工时未占用，分别用于联网闭环、资料库组织、成果备份、诊断、趋势信号、模型验证与交付自动化；65–69保持原编号。默认下一轮只81 + 66 + 84，按70验收。资料检索曾遇默认pytest缓存ACL，随后限定到Git受控清单，未修改权限。
- 路线定位为可复现/可解释的多平台本地分析工具，按验收与使用、组织/比较、采集/成果可靠性、分析价值四轮推进；定时更新、跨平台排名、大规模后端、AI及多人服务按新增需求另定范围。
- 推进计划落盘[project_development_roadmap_2026-10-11.md](docs/plans/project_development_roadmap_2026-10-11.md)，声明旧结果兼容、null/0/缺行、授权数据及模型校准界限。联网/首响/CI实践对照GitHub与CHAOSS官方资料；编制不执行这些任务。
- 本轮继续排除论文正文与既有数据整理，保护真实.env、配置、数据、旧包及其他会话工作。只编制计划，不把推荐路线视为实施或外部操作授权。

# 计划71–80最终交付发现（2026-10-11）

- 最终源码和两包均已验证：共享功能先冻结0.4.0 clean1c60525，再仅版本元数据升级0.5.0 cleand2396f3；最终文档提交晚于包内SHA，不代表包来自dirty源码。早期0.4候选的窄屏/覆盖问题已修复并用新02重新验收，旧候选不充作最终证明。
- 最终Python691/1条件skip/2既有warnings、前端77、16浏览器交互通过；六场景12导出2339独立断言0差异。GitLab原生无id资源完整后Release1且贡献者快照complete，commit账号仍不可可靠确认，故协作排除；baseline55.90/calibrated60.58有效权重手算一致，不能从快照键制造月活身份。
- 两个实际EXE保存的CSV/HTML与其控制API snapshot逐字节一致；取消不写，受控锁使原子替换失败时旧34字节目标保留、临时文件0并恢复按钮。实际HTML禁JS断网，1440/390整页不溢出、长身份正常折行、17列表格局部横滚。机器组件原因码未逐字显示的5项观察，以及本轮打印对话框/PDF未验收均保留。
- 1244项初始真实.env/config/data/旧dist最终哈希0变化，无初始不可读/reparse；两平台各24合成curated0变化。真实宿主偏好有最终包前后独立哈希；首候选之前无此哈希，虽然均隔离profile，也不扩大为全时段证明。
- 本轮source03/04与五轮原生业务父子实际自然退出0，主要进程0，19271/19274/19275独占绑定后释放。没有停止用户实例或触碰真实凭据/数据、旧包及可选后端。
- 真实公开/私有和自建实例版本、TLS、权限、限流兼容性尚未采集；合成前缀实例不是自建服务器实测。当前只支持新平台Python/files，两模型为迁移应用，尚未校准。完整界限见[Gitee验收](docs/experiments/gitee_repository_analysis_acceptance_2026-10-11.md)与[GitLab验收](docs/experiments/gitlab_repository_analysis_acceptance_2026-10-11.md)。

以下为实施期间的发现，旧“正在/尚未”状态按当时记录保留。

# 计划71–80实施审计（2026-10-11）

- 实际导出/原生验收追加发现：GitLab 原生 Release/contributor 可以没有 id，旧通用去重门禁误判 incomplete；695d4a3 使用平台限定 tag_name 与 name/email 快照键，43项采集/全链路定向通过，后者不用于月活身份。旧候选包保留，正式包重新从 clean 提交构建。
- 第一轮0.4候选原生 CSV 19813 bytes / HTML 34102 bytes 与同一 API snapshot 逐字节一致；保存、取消、占用失败保留旧目标及临时清理通过，业务父子自然0。离线390px身份长串横溢及 coverage 原因/月份窗口标签需修复后重新验收，不能沿用旧截图作为最终新包证明。
- 最新全量首次复跑遇 junction 测试子进程 UTF-8 输出被 GBK 解码，额外线程异常使1项失败（690通过）；恢复明确 PYTHONUTF8=1 后复跑，保留 python-final17.log，未删测试或放宽断言。首轮新增断言误读 processed manifest 的 source_collection 位置，已校正为实际结构并43项通过。
- v2分析断点已修复：source.schema_version=2在metrics/health/解释端到端受支持，保持13指标和原两模型；完整空资源为0/无时长样本null，资源不可用/截断为null，活动缺必需输入整组件排除、协作缺可靠身份排除、可用权重归一化。
- 合成浏览器发现两个仅自动构建无法证明的问题：v2解释version被旧校验拒绝造成导出禁用，collection complete/incomplete/unavailable显示未知；已修复，75项前端通过并开始冻结静态页复验。任务取消使用仅测试用传输延迟，页面/控制API响应由产品产生。
- Git根/HEAD实际核对为 D:\作业\毕设\项目 / clean0a98311，产品0.3.0，单工作树，相关聊天空闲；两计划尚未落实产品。
- 现有AnalysisPlan/预检/batch/任务持久化、curated读取/导入均为GitHub v1严格契约，需逐层版本分支，不可直接放宽验证。
- 控制入口已经有会话、精确Host/Origin及维护锁，沿用该安全边界；公开/私有新平台成果都从受保护入口读取。
- 采集worker报告现有collect返回run Path，RunStorage负责原子写资源与manifest；新平台仍采用同一形态。
- 用户本轮明确授权子代理 gpt-6-luna/max；采集、处理/评分、Vue前端三个独占范围并行，共享契约/根记录由主代理维护。
# Gitee / GitLab 仓库分析规划发现（2026-10-11）

- 用户确定两平台分成独立实施计划：Gitee71–75先完成公共基础，GitLab76–80复用；支持公开及已授权私有，GitLab包括官方与HTTPS自建实例，不增加同屏跨平台比较。
- 旧GitHub路径与严格v1成果需保留；新增稳定身份以平台、规范实例URL和远端ID完整哈希，v2契约逐层校验，防止同名仓库、不同自建实例及导入身份串数据。
- Gitee Issue号是字符串，具有progressing/rejected及finished_at语义；GitLab提交作者名字/邮箱不能天然同Issue/MR账号统一。不能沿用GitHub字段猜测，未知身份与不完整采集不得生成虚假零值或协作人数。
- 新平台公开与私有成果均使用现有本地控制会话保护；旧匿名读取排除新平台。Token按平台/实例隔离，分页/重定向校验目标，日志同时遮盖查询参数明文及编码形式。
- 当前只落盘计划，功能和自动/浏览器/EXE/联网验收均未执行。缺私有授权或自建实例时由实施会话记录待验收；既有模型仅迁移应用，不宣称完成新平台校准。
- 具体契约、任务、提交与启动说明见[Gitee计划](docs/plans/gitee_repository_analysis_plan_2026-10-11.md)和[GitLab计划](docs/plans/gitlab_repository_analysis_plan_2026-10-11.md)。以下保留上一轮实际交付发现。

# 软件增强首轮交付发现（2026-10-11）

- clean4241的0.3.0最终02包实际default04/05显示正常，两个实例均父子自然0，19262/19264独占绑定证明释放；历史source02退出码unknown单独保留。当前像素通过不能解释10月8日白色截图/AX不一致的历史根因，03disable-gpu仅为当轮诊断，未改产品或全局环境。
- 原生保存的双模型CSV有68字段；多月样例3个null指标单元格、8个数值0，单月样例无null、1个数值0。文件与manifest/helper/只读API逐列一致，不能声称单月样例也实际覆盖null。
- 不可写反馈分为Windows先拒绝只读目标与桥接os.replace遭文件占用失败。后者实际显示脱敏错误、保留目标SHA、清理临时文件并恢复按钮；父目录权限仅由定向测试覆盖，没有改ACL或真实数据。
- 本机最小原生820×600捕获为808×594，长表局部横滚有效；月份弹层左外框轻微贴边/截边，测到月份和底部按钮仍可用。输入工具AX坐标会在滚动后过期，出现越界时必须刷新截图定位，不由AX可读就判实际交互通过。
- 已保存HTML在离线禁JS的真实Edge下无外联/异常，11页A4横向14mm PDF逐页目视通过；原件表格没跨页，用只改浏览器内存DOM的48行探针验证重复表头。长表头/月份拆行、二月说明与表格分到相邻页留白作为版式观察保留；未验证手工系统打印对话框。
- 1201项保护清单包括两份真实.env，哈希无差异；真实用户工作区偏好单独核对保持108字节。4个thesis目录与3份audit JSON不可读，不在全覆盖证明内。全部合成数据、截图、日志和核验脚本留在本轮ignored QA目录，旧包和失败轮次不覆盖。
- 视觉worker首次误读84帧、误写72链接，主代理对照落盘PNG后复核更正；文件/打印worker的验证器与Edge首次失败原件保留，修正限于验收工具和隔离运行条件，未触发无关产品重建。具体边界见[本轮验收记录](docs/experiments/software_enhancement_acceptance_2026-10-11.md)。

以下保留实施阶段与既往计划的发现及历史时点。

# 软件增强首轮实施发现（2026-10-08）

- 62来源契约维持summary schema1，仅增加严格source-v1可选对象。采集成功正常耗尽分页才可形成证据；失败采集顶层failed会被normalizer拒绝，旧processed无分页证据时不写source。五资源/固定计数/UTC窗口/无效原因白名单均验证；当前选择范围的覆盖状态与资料库请求窗口摘要分别计算。MySQL JSON保留source、列表调用同一状态规则；Hive/Spark离线兼容通过，未运行在线服务。
- 63解释复用既有打分helper且只读内嵌参数，API采用独立health-explanation路由；贡献差包含新增/缺失分项及舍入差。合法历史参数沿用已规定的贡献者cap默认5；不可重建参数不从当前配置补猜。
- 64桌面禁止下载，新增原生save_report(format,filename,content)；输出路径仅来自原生保存框，不新增任意HTTP路径写接口。导出以已加载快照为准并拒绝覆盖/解释身份或模型错配，HTML限制对象用中文映射。

- 实时基线是 `77bedd7`，工作树/暂存区干净，单工作树；其他相关聊天空闲。计划书、三份根记录和当前计划61完成记录已读取，62–64尚无实现。
- 用户确认本项目使用 `gpt-6-luna / max` 子代理；规划阶段的“不使用子代理”只是历史记录，不约束本会话实施。
- 当前工具目录含Computer Use技能及Node REPL，可按其原生runtime初始化；Browser技能未列出，前端验收按frontend-testing-debugging的regular Playwright分支，实际运行条件另核实。浏览器通过不代替原生验收。
- 全量保护枚举首次遇历史thesis报告ACL拒绝。改用可读取文件清单并记录拒绝范围；该目录不会被本轮读写，清单范围限制必须在交付说明中保留。

# 软件增强计划62–70：规划发现（2026-10-08）

- 当前基线为 `master` / `2842ea3` / `0.2.1`，计划 62–70 在已核对的计划目录与根管理记录中未占用。计划 57–61 按当前记录已完成，不重新列成新增开发。
- 指标月行当前覆盖首末观察事件之间，不能据此证明请求窗口完整；summary 尚无完整请求来源链，旧聚合导入成果需将完整性降级为未知。新来源元数据必须同步严格成果导入字段/版本契约。
- 健康度结果内嵌模型配置，缺分项时重分配可用权重；阈值 drivers 不是完整总分变化归因。计划要求解释使用历史内嵌参数、贡献合计和舍入核对，不改变旧分数。
- 已有批量向导、失败仓库重试、CLI/实验导出、同运行双模型、Hive 比较与工作区恢复。新增计划分别补普通看板导出/比较、资源恢复及非秘密选择记忆，避免重复功能。
- 仅有 curated 时不能重建提交作者集合；社区留存与集中度需明确本地 processed 来源，首次响应另需评论数据与观测规则。性能未实测，计划先基准再决定优化。
- 用户明确规划不使用子代理；主代理独立编制 [软件增强计划书](docs/plans/software_enhancement_roadmap_2026-10-08.md)，默认首轮 62–64 + 70。全部功能仍 pending。

以下保留原有发现及其历史时点。

# 计划61复审补充发现（2026-10-02）

## 2026-10-07完成审计与续接核对

- 原计划§9要求隔离workspace/config的普通用户新EXE宽窄交互，不指定真实7仓库/15运行/230月数据为独立原生门槛；隔离11图、自然退出、回归/构建/保护均已满足，61.1–61.6按原scope完成。当前真实数据已由API和辅助浏览器确认，原生捕获与落盘内容不一致仅列为未确认观察，不能视为应用白屏或已恢复的根因证明。当前补审同一125项非秘密清单实际0且差异空；baseline/原after未覆盖。

- 最新6a的最小窗口与0/0双入口原生补验、11图独立视觉记录和隔离夹具精确恢复均已完成；业务EXE父子各有句柄支持的自然exit0记录。原7库/15运行数据不是这些2-run synthetic截图；成果恢复仍使用原Plan60 workspace。
- 原proxy stdin/exec不可达，一次清理尝试在动作前退出；只读定位为proxy_process_absent，主代理另确认PID及该proxy进程0、19161/19164独占bind/Stop和后置无监听，实际outer0。没有发Kill，Node/原wrapper码unknown按Plan61第9/13节如实保留，不从进程缺席推断自然0。
- 最终125保护差异0，旧成果7仓库/15运行/230月度记录可读；正常6a的Explorer链/显式root/8766均实际匹配。窗口激活和最大化后的工具截图仍白，同一次fresh返回的AX报告django数据却与像素不符，按钮坐标也超界；两张原件由主代理和视觉代理实看，实际屏幕现象待用户确认，最后正常用户视觉尚未通过。
- 同一8766的辅助浏览器实际首页和资料库能正常绘制；7/15/230/15汇总、15张卡片与7个唯一仓库匹配。首轮helper selector和console采集错误保留exit1，新目录最小QA修正后一次exit0/0，3图实际审阅及浏览器关闭完成；3个可选GET明确abort带来3条console错误，无pageerror或其他请求失败。仅证明限定浏览器渲染，不证明原生白色截图的根因或恢复。

下文保留此前时点的发现，最新结果见本节及最终验收报告。

最新状态（2026-10-05）：

- 782px仅出现在完整状态序列的绘图切换瞬间；两帧后与1000ms根宽390px。另一个稳定的窄屏月份弹层越界来自backdrop-filter建立定位容器，头部z40还会覆盖面板z20；最小修复去掉窄屏该滤镜，并仅在弹层打开时令面板z50，关闭后仍z20。
- `66bf1bc`仅改9行CSS，独立源码/六张探针图与41项前端验证通过。最新03候选从此clean提交生成，EXE6a70a8b6…/0.2.1，实际JS/CSS分别ef0f5a76…/12285f56…；旧22df候选及失败原件均保留。
- 辅助source API实际身份为Git66/source/null EXE SHA。普通浏览器和独立标准库客户端均在受保护capabilities读取超时，退出1；组件计时新进程中get_build_identity81.816ms、五目录均可用，未复现卡住，根因未知。源8文件未变，未到CLI；原TTY一次stop完成自然0，19163独占绑定释放。不能把组件0或正常收尾当API、浏览器或EXE通过。
- 新6a原生实际完成R02运行切换、March保持和空态恢复、R04唯一POST及失败核对恢复，以及running1的两入口门禁；同一源/目标八文件与ledger一致，未重复导入。6498长暂停后真实白屏，AX缓存不可信，根因未知；正常关闭父子均0及19161独占释放有独立证明。新的541e可见实例不被当作白屏根因修复，1268×854宽资料库/设置图由两名子代理逐张审阅。
- 最新EXE只读浏览器第五轮实际exit0/0、7场景通过，SDK正常关闭、42个API响应且异常数组0，21图由执行视觉代理逐张审阅，另一代理独立核关键图。第三轮实测入场动画，第四轮实际block:end后bottom480.46875、按42px按钮高度留8px后bottom472.46875；不回填早先缺失rect。第四轮March单击只创建未完成草稿，应用禁用符合生产契约；第五轮真实点完整范围Apply、首March断言disabled且全5月保持、第二次同March自动应用，再验证取消保持与620/621/1440。621稳定left=-4，轻微外框/阴影裁切但文字控件可见；不能标全弹层无裁切。宽屏最后图位于页面中段，顶部构图以初始宽图为依据。
- R05三种0/0阻塞的API-only检查已实际通过，17个固定回环GET，Node/外层exit0。坏job使jobs503但计数仍0/0；marker使provenance unavailable，持锁分支provenance known，二者jobs200空；各分支均worker=false/can_import=false，逐次清理和最终检查恢复true。源/副本各8与2084B ledger SHA保持，holder自然released/exit0。首轮API只完成坏job后failed1，原件保留；-I -S裸import离线复现dotenv缺失，ignored helper改标准库marker且补owned-temp清理，正式包未变。
- 原生最窄前遇到输入保护，fresh选择后的唯一恢复返回应用控制授权超时。随后只完成上述隔离API检查，没有恢复原生UI操作，窗口与原有资源保留，用户处理授权待回复。最窄/0任务两入口中性反馈/当前链自然退出与最终保护仍待，不标整体通过。历史旧proxy单个own Node清理为-1、wrapper unknown和辅助source失败仍按真实结果登记。
- 验收脚本启动后的目录检查允许生产服务创建的确定空runtime和六个锁路径，任务JSON与业务数据仍须为空；关闭或报告保存失败必须非零。新原生和readonly浏览器各自保留自有隔离环境与实际退出证据。

以下各项保留原发生时点的诊断与限制，以本段及专项验收报告为最新状态。

- 简单resize/fresh390局部诊断六个采样宽均390、exit0；导航第4按钮在内部横滚，不造成根782。独立源码确认all点击关闭弹层，窄屏picker有固定12px边距/三列规则。旧完整序列782仍未解释，B继续采真正状态/元素；不能把简单未复现等同于修好，当前没有产品源码改动或新构建。

- 新增390px看板实测失败：根clientWidth390但scrollWidth782，保持原始exit1与严格无页面横滚要求，正在定位真实溢出元素/持续性并与绘图时序区分。390资料库完整图已有2运行与按钮，不能替代尚缺看板/13列表。若确为产品布局缺陷，B只修相关frontend源码，旧候选包不覆盖。

- 当前61.6未整体通过。浏览器旧helper把空态placeholder行误作1个月、把固定恢复提示存在/不存在误作通用刷新条件、普通选择只等metadata便操作picker；后续只修ignored QA等待并保留每次实际失败。March44/46.3、真实刷新保持与迟到A后完整B身份已有页面证据；loading资料库旧图不接受。原生仍待用户恢复窗口，R05/最终退出与保护未验收。

- fresh身份续检须保留JSON UTC时间精度：PS7.6.5默认ConvertFrom-Json得到DateTime，直接string cast丢时区与小数。旧失败布尔与可见时间字段不一致，原件保留；主代理新的DateKind String/DateTimeOffset同来源精确tick比较实测四PID CIM与句柄delta各0、其它身份/监听/EXE SHA全true、exit0。QA旧schema要求顶层>=12checks导致浏览器启动前拒绝，B只补逐PID结构兼容并冻结新快照，未解除身份门槛。
- 原生R02实际单月刷新保留通过：05图仍A/2024-03/1个月/44.0，主代理查看。准备A移除后Sky反复报告minimized/user-input barrier，未触发刷新；未用其他UI接口绕过。A四文件已exact恢复、SHA全一致、curated总8/ledger不变，后续R02/R05等待用户恢复窗口。浏览器脚本离线补强有意义单月、失效A后503和迟到A完整身份断言；独立审查发现通用calibrated404例外可能吞掉缺失模型，B正在仅修改ignored QA工具收窄，非产品源码问题。

- 新隔离profile的原生run41c3f534已恢复可见看板；父13720/子23492真实verified并pinned，仍为同一0.2.1 EXE及已导入root。A与主代理查看1268×854实际A5个月图，宿主截图不计验收。旧run白屏原因仍未知，新profile成功不构成该问题修复；R02/R05正在继续。

- R04原生验收已完成，唯一导入POST/清单event均1，源和目标各8文件哈希一致；三种读取失败均保留核对入口，最后两路成功才清掉错误/入口。主代理查看双失败及成功图并读原始JSON。最终代理记录3次CONNECT拒绝、无外部转发；原生CDP不可用，不能归因或宣称外部请求尝试为0。
- 原生run在长额度中断后恢复为白屏，真实截图与AX缓存文本冲突；Ctrl+R后仍白且HTTP计数未变。保留真实图/元数据，不盲点控件。10:29通过Sky正常关闭，父33696/子30888实际自然0，主代理复读句柄退出证据；后续新profile重开已导入root不重POST。白屏原因未知，R02/R05与浏览器验收尚待执行。

- 新native run 3f00ec74…已于07:42:17Z启动，父33696/子30888实际pin verified、私有proxy profile和新root一致，正式EXE哈希不变。proxy37788的实际PID/owner/创建/父链/Node与helper哈希/唯一19164监听经主代理独立复核全true。真实WebView页面仍在19161并已转发10请求、两条状态200，无导入POST；开始真实chooser与唯一导入故障验收。首个空态run父子已自然0、端口释放，其outer dispatcher工具退出码unknown有明确纠正记录。

- 2026-10-03原生现场：新0.2.1父40832/子26452实际启动且均固定身份句柄；Sky空态和991×783最窄实测截图已审阅。CDP19162未监听，虽然WebView2实际参数包含调试端口；不推断原因或声称已做原生控制台检查。下一阶段固定进程级回环代理仅准备中，独立审查后再启动新隔离run，当前没有导入POST。合成源实际A5行/B1行/总6行，旧准备脚本B3行/总8行假设已纠正，源哈希未变。

以下发现按发生时点保留；其中“尚未/正在”的描述属于当时阶段，以顶部最新记录和专项验收报告为当前状态。

- 2026-10-03：正式0.2.1包已由clean f7d8de6生成，实际wrapper/npm/PyInstaller均exit0、54.2s，EXE/PE/manifest/summary及正式assets哈希一致。隔离profile首次Git ownership拒绝记录保留，后续信任仅限构建子进程和本repo，未写全局配置。普通Explorer隔离GUI尚待验收，父句柄不能证明PyInstaller子进程的0退出，C正在补只读子观察。

- 2026-10-03：R01最终映射复审通过并以 `6dfa2c8` 提交。全量集成六条子命令exit0：Python576passed/1可选symlink skip/2warning、前端41项、compileall与两条help及0.2.1源码build通过；junction必需用例没有跳过。正式EXE、资源身份与真实GUI仍待新clean构建后验证。

- 2026-10-03：内部锁保护独立复审确认核心路径，但导入服务还须捕获操作锁复检抛出的JobStoreError并转换为target_changed/409，避免安全拒绝表现为HTTP500或CLI异常。A仅补这一服务边界和真实junction回归；新GUI尚未启动。
- MySQL离线夹具误报以单文件提交 `6fc432e` 修复，32项实际通过；只精确遮蔽已验证的两处密码字面量，再检查其余SQL，保留随机与固定重现。首轮全量exit1证据保留，不能用定向32项代替最终全量。

- 2026-10-03：新交付源码版本已统一为0.2.1（`cef2e02`），新目录默认plan61；现有0.2.0包保持原样，尚未生成新EXE。版本调整后的实际PS5.1/7打包fixture各15项通过，不能替代真实构建/GUI。
- R05共用production gate：正任务计数才使用任务文案，0/0阻塞及读取失败保持两项门禁；单项状态刷新保留reconcile。前端41项、desktop41项与源码build实际通过，独立审查无阻塞，限定提交 `c1109a0`。
- runner.start/run_next/recover_running_if_idle在recover_running前打开analysis lease；因此只保护JobStore mutation/operation锁仍不完整，lease acquire同样需检查明确workspace runtime和具体lock leaf。补丁与真实junction测试在隔离目录进行。
- 全量pytest暴露既有fixture随机误报：`test_mysql_readonly_provisioning.py:541`对整个SQL查0x，会匹配合法测试口令内的0x。当前合成记录只输出安全布尔诊断：两个IDENTIFIED BY位置均含0x，位置外不含hex/QUOTE语法；生产脚本无需改变。首轮572passed/1failed/1skip/2warnings保留，测试修复后重跑，不以幸运重试代替固定重现覆盖。
- 本轮开工 HEAD `a72fd63`，工作树与暂存区干净，只有主工作树；61.1–61.6 的三个候选输出目录此前不存在。用户已授权实施计划及 `gpt-6-luna / max` 子代理，普通用户恢复完成记录不重新解释为待修复。
- 开工时产品版本为 `src/project_health/__init__.py` 中的 `0.2.0`。版本规则和新包身份在源码修复提交后核对；当时尚未构建新 EXE，也未做本轮实机验收。
- 运行时核对：Python 3.12.10、PowerShell 7.6.5、Windows PowerShell 5.1.26100.9444、Node v24.15.0、npm 11.12.1。上轮测试数字仅是历史结果，本轮将重新记录。
- 12:46:34Z 沙盒外只读 CIM 枚举当前所有 `ProjectHealthStudio.exe` 与8766监听均为空；历史父30624/子42304不能再视为运行中，本轮没有关闭它们。沙盒普通权限的 CIM 拒绝访问如实保留，不将该失败解释为空。
- 新保护基线覆盖源60文件、Plan60副本59文件、四份旧EXE、一个快捷方式和一个旧build-info；前四组与上轮清单逐项一致。证据为新 ignored 根的 `protected-before.json` 与 `protected-processes-start.json`。
- 主代理首次版本定位误读不存在的 `pyproject.toml`，随后用实际模块与文件清单纠正；无写入影响。保护清单复用旧报告的非秘密路径清单并在新证据目录重算哈希，不覆盖旧证据，不读取真实环境或个人标注正文。
- 61.2独立审查发现列表失败先设置globalError再invalidate，详情清理抹掉错误，真实dashboard会显示正常空态。最终生产failList操作先清理后写错误，新增失败/迟到A/重试B行为回归；主代理复跑33项与build通过，待最终审查提交。
- 61.1最终149passed/1既有symlink skipped；12个实际Windows junction场景全部执行，源/外部清单哈希不变。显式workspace与JobStore路径一致性及workspace/job读取锁副作用也纳入保护，未扩大为拒绝任意祖先。
- 61.1补查发现后台claim_next路径绕过control校验：operation lock只验runtime父，state锁直接open，启动后jobs或锁叶链接仍可能向外部写锁。未实启或注入真实目录；A转为共用JobStore边界补丁与真实junction回归，阶段改回实施中，保留首补4d3102d。
- worker额度错误后，15:31Z实时只读usage核对ordinaryUsageAllowed=true/5h0%/weekly91%，三者按原模型恢复，未购买/使用reset卡/改模型。当前未完成差异仍保留，先核对文件后继续。

# 当前实施发现

当前结论（2026-10-02，计划61）：普通用户此前没有最近工作区配置，直接双击打开了空默认根；已保存真实用户的成果workspace并空参数重开，默认8766实际15运行/230月记录。浏览器四图/五个月交互和原生有数据截图均由子代理实际查看，源数据/四EXE不变。完整边界见[Plan61修复记录](docs/experiments/desktop_empty_data_fix_2026-10-02.md)。下面按获得顺序保留调查过程，Plan57–60仍是各自历史验收。

- 本次Sky窗口精确对应Plan60 EXE，实际8766 listener/API返回0运行；Plan60显式工作区仍15运行。最初在诊断shell的逻辑LocalAppData路径读到的2运行，后由真实文件句柄证明位于Codex包LocalCache，不能视为Explorer用户的默认数据。
- 实际源码入口是`desktop_app.py`，首次给子代理的`desktop.py`名称有误，已由`rg`定位纠正；未造成修改。空态只提供新增分析/说明，现有显式切换在本地工作台资料库。
- 计划61：正确bootstrap得到live files/0run/idle，而隔离同EXE A/B/C均2run，未发现普遍的冻结根/CWD读取故障。限定读取原进程四个非秘密变量后确认LOCALAPPDATA为普通用户目录，其余root/backend变量未设置；CIM证明bare参数及长驻Explorer父链。没有读取其他环境或凭据。
- require_escalated调用现有记忆保存函数也写入了Codex包LocalCache；物理句柄路径与逻辑路径不同，GetCurrentPackageFullName无包身份仍不能排除重定向。保留该次证据，不能计为实际用户修复通过。采用已有Explorer桌面Application的正规ShellExecute执行有界配置恢复，再验真实物理路径和bare启动15运行。
- 显式root的8767候选实例已由前端子代理浏览器实测：15运行、FastAPI 2024全年12行13列、1–5月精确5行、资料库与构建身份匹配，四图已逐张查看；它是对照实例，不代替普通Explorer直接启动和原生验收。
- 真实Explorer用户偏好此前不存在，08:30Z已由应用函数写入正常LocalAppData；08:34Z第二个Explorer helper只读复验parent及file canonical均匹配、两字段schema1及目标根正确。独立reviewer确认配置恢复证据链充分；实际bare15与原窗口恢复尚在执行。
- 10:04Z正常Explorer同EXE只带隔离port18768、无root/env覆盖，Starry父子身份与listener匹配，API实际15运行/230月记录/正确来源和构建；10:05Zroot仅公共runs复核200/15。首次harness的CIM日期转换失败已在同一进程补证，未重复启动；隔离port smoke不代替最终默认8766。
- 默认入口已修复：Sky关闭前fresh原PID/idle0核对通过，旧父子消失、exit code因未pin句柄保持unknown；10:18Z Explorer空args、无env覆盖、EXEdir CWD可见启动新默认8766，42304/30624为普通用户、API15/230/来源与build匹配。18768及8767测试父子精确受控清理、端口各独占绑定后释放；新用户窗口保留。最终视觉仍在执行。
- 默认8766浏览器最终四图已逐张由子代理查看并通过：FastAPI12行13列、1–5月精确5行、workspace/files/15来源及build；页面四类错误0，正式JS SHA匹配，headless已关闭但用户服务保留。原生子代理也已fresh激活实看15运行新窗，正在保存收尾元数据。默认启动RuntimeException仅为listener_pending轮询标记，与页面错误计数分开记录。
- 原生最终图与JSON已保存：django/django 2025全年12个月、健康71.3/稳定、最新月68.7及指标卡；图cf15bc05…与浏览器五个月图均原样保存docs并核哈希，主代理未替代子代理看图。最终保护复核source60/workspace59/四EXE/快捷方式全不变，产品无Git差异，本轮只收口六Markdown及两截图，用户42304/30624保留运行。

当前结论（2026-10-02）：计划57–60完成，0.2.0正式包、原生导入和恢复、快捷方式及正常关闭已实测。旧观察器的0退出码已降级，最终以固定OS句柄exit0/1及独占端口证据判定；详细台账见[本轮交付报告](docs/experiments/desktop_optimization_delivery_2026-10-02.md)。下文保留各轮发现历史。

## 计划 56：桌面数据与运行筛选

代码修复、有数据与空态的宽窄屏交互、新 EXE 的仓库/月筛选及正常关闭已验收。下面保留本轮定位与验收过程；最终包身份、截图与检查范围见 [Plan56 专项记录](docs/experiments/plan56_desktop_data_ui_2026-10-01.md)。

- 实际用户截图经视觉子代理查看，运行结果控件顶部比右侧时间范围控件低约 44 px；桌面宽视口下标签大致对齐。目前只确认渲染症状，CSS 根因由前端子代理定位。
- 当前截图无可用运行和月份；桌面数据根与项目既有数据是否分离、现有导入/选择入口是否足够，交由只读审计核实。不得为了填充页面生成假数据或读取无必要的凭据、个人标注内容。
- CSS 根因已确认：`.controls-grid > .field` 本身是 Grid，右侧空月份占位增加了父行高度，默认 auto tracks 将剩余高度分摊到左侧标签和控件之间。前端子代理增加 `align-content: start` 并完善禁用占位与空态导航，修改限定 App.vue/styles.css；21 项测试与构建通过，真实渲染待子代理复验。
- 数据初审只确认文件存在：仓库有 15 组 summary/metrics，默认 LocalAppData 根有 2 组，后者四类报告目录均为空。当前未发现用户 EXE 或 8766 监听，尚不能还原截图时的启动根或 HTTP 结果；不能将文件计数当作 API 可用运行数，后续只读解析必要聚合结果。
- 只读 API 解析已确认仓库 15/15、默认根 2/2 可列出；默认两组 django/django 与 fastapi/fastapi 的 metrics、baseline/calibrated health 均为 2024-01 至 2024-12。子代理早先的 2024-12 至 2025-11 口头范围已更正，不是代码或数据契约错误。
- 实际配置缺口：`data_access._backend()` 原先会额外加载 cwd 的 `.env`，显式数据根不控制 cwd。因此选择正确数据根仍可能被其他目录的未知配置影响。`c44a700` 让显式数据根请求跳过 cwd dotenv，继续尊重显式 `API_DATA_BACKEND`；本地应用和普通 API 均保留可选 MySQL。30 项相邻测试及全量 477 passed、1 skipped 通过，不改 cwd、全局环境或真实 `.env`。本次交付 workspace 无 `.env`、无 backend 环境覆盖，使用既有默认文件后端。
- 直接将已有项目根作为交付入口还会读取其 `.env`、创建/恢复 runtime 任务，不宜把它描述成纯只读看板。决定在新 dist/workspace 中仅复制 15 组 curated 的 59 个白名单聚合文件（365,332 bytes），新根无 `.env`/raw/annotations/reports；原始仓库仍为权威来源，用户明确创建任务才会在新根生成新输出。磁盘元信息显示空间充足。
- 浏览器验收的阻断已与产品代码区分：harness 的控件断言、作用域与重复建目录问题经交叉复核修正；Chrome/Edge 在受限执行环境出现 GPU 子进程 `0xC0000022`，正常本机 Edge 执行后进入真实页面。子代理已确认有数据宽/窄截图，运行和月份控件 top 都为 377px；390×844 窄屏 document/body 宽 375px。Node 未观测到服务 child exit 不等同于服务仍活，后续按精确 PID 与独占端口证据核对；空态与新包实机验收继续。
- 后续 cleanup 窄审更正：退出监听在 spawn 后立即注册；signal 终止的 ChildProcess 可已触发 exit 而 exitCode 仍为 null。旧 QA 把它误判成未确认退出，不能据此推断产品服务残留。空态 e7b、真实两按钮导航 e8 已记录 signal、PID 不存在及独占端口证据，均通过；前端改动独立提交 `1b4e5cf`。Python 月表的 13 列指月份加 12 个展示值（含健康度与等级），不等同于数据契约的 13 项活动指标字段。
- 当前原生窗口通过 Sky 唯一窗口选择、激活和 fresh state 复核后完成 FastAPI 真实运行与 2024-01 至 2024-05 的 5 行筛选。此前 foreground 截图与 AX 暂时不一致时没有继续输入；刷新并激活后恢复一致，未把被工具拒绝的点击视为执行成功。正常 Alt+F4 关闭后 EXE 自然 exit 0，另有 pywebview 临时目录已不存在的 WinError 3 清理警告；本次没有用强杀替代正常关闭。
- 收尾对新包镜像路径、launcher 与候选进程、8774/9235 独占端口及 59 个 curated 输入分别核验：进程数 0、端口可绑定并立即释放、文件 59/59 与启动前哈希相同。用于测试的 WebView2 profile 配置仅在子进程生效；本轮没有修改系统浏览器、全局环境、原始数据或两个旧 EXE。
- 最终文档审查中的事实表述已校正：正常关闭由视觉子代理通过 Sky 操作，实际按钮名为“查看新增分析”/“查看使用说明”；空态窄屏截图主要覆盖上部控件，宽屏 e8 单独证明按钮交互。测试只读取隔离合成 `.env`，未读取真实环境或凭据。文档子代理额度受限后，由 root 完成最后 6 份 Markdown 的本地链接、锚点和限定敏感特征检查，均通过。

## 第二阶段：本地应用工作台与统一 CLI

- 最新手动入口已真正启动 DB5 候选：用户截图完整显示 30 秒 WebView2 初始化超时提示和“确定”按钮，视觉子代理核对通过；应用约 40 秒后自然 ExitCode 1，watchdog 未介入，独立复核进程和 8774 释放。用户随后明确回复“点了”，确认按钮操作；C 确认最后门槛闭环，计划 54 已通过。启动器没有记录精确点击时刻或 onefile 子 PID，文档保留该边界。此前 CMD 闪退的直接缺口是五个 QA 隔离目录未创建，失败发生在启动 EXE 前；助手修为限定 QA 根的目录创建和保留错误日志，实际预检退出 0。本轮提示属于真实 SDK 异常后的 readiness timeout 路径，未宣称触发 SDK 失败回调。
- 历史复验：用户关闭旧版、8766 释放后，同 DB5 隔离实例使用完整留存且经独立审核的启动器（CreateNoWindow=false、WindowStyle=Normal），仍未返回可操作的 Sky 目标。不能把无 owner 的 MessageBox 与工具漏报的关系当成已证实原因。当时人工协助轮没有取得截图或点击确认，watchdog/操作员清理后进程归零、8774 释放，仅验证收尾，计划 54/55 在该时点继续待验。候选包和源码冻结不变。
- 最终 21 文件白名单没有发现真实秘密；两条广义赋值候选均来自合成脱敏回归测试。当前 14 份 Markdown 的 209 个相对链接无缺失目标或标题/显式 HTML 断锚，另计两个未联网验证的外链；相对前轮 202 个链接净增七个，与文档差异相符。196、199、202 的更早计数保留作历史。扫描范围不包括真实环境文件、数据、标注、浏览器 profile 或构建二进制。
- 此前唯一名同 SHA 副本未改善 Sky 目标可达性。元信息表明同一桌面会话中存在有响应的窗口句柄，但不能据此宣称窗口可见或绕过 Sky 选择。启动器的 `CreateNoWindow=true` 本身不足以证明 GUI 被隐藏；当次内联启动代码未落盘，独立审计不能重建未记录的所有字段。该次故障/安全提示/停服已通过、提示确认退出未验的历史结论保留；用户关闭旧版后的结果见本节顶部。
- 当前验收结论：计划 46–55 必要实施与验收完成；最终候选 EXE 的完整 native 流程、browser 页面与确认退出及 SDK 故障下安全提示、人工确认和自然退出均已实测。计划 55 的源码回归、文档一致性、限定扫描及链接检查通过，最终收口提交限定 11 个 Markdown 文件；源码和新旧包保持冻结。此前强制清理仍保留为失败历史，完成后停止开发。
- 当前 SDK 场景走的是 30 秒 readiness deadline：进程局部 Runtime 路径真实触发 SDK 初始化异常，原生提示前本地服务已停止。没有卸载系统 Runtime，没有修改注册表或用户/机器环境；“真实 SDK 故障注入”与“系统物理缺少 Runtime”必须区分。
- 历史工具限制：当时 Sky inventory 没有列出与旧用户程序同名的候选实例；工具未对这个新目标发出 Stop，但不能把外部 HWND 当作 Sky 窗口 ID，也不能为取得目标改用窗口旁路。当时的恢复方案要求文档支持、唯一目标、独立数据根/端口和保留旧实例，参数能力不足时保持未验。

### 本轮发现与修复过程

- 2026-10-01 补验过程中的状态：计划 52 的真实四态页面补验已完成并提交 `b395e4e`；桌面异步初始化失败会遗留白窗与本地服务的缺陷由 `d3f0980` 修复，31 项针对性测试及独立审查通过。当时新候选包正在进行完整实机门槛，未沿用旧包成功记录替代；最终状态见本节顶部。
- 2026-10-01 使用说明审计发现“只有创建任务才联网”遗漏了失败任务重试。`e988849` 最小文案修正补齐两个明确动作与纯本地预检的边界，前端 21 项测试和同源构建通过，没有新增功能或改变实际联网行为。

### 推进中的历史发现（按发生时点保留）

- 2026-10-01 计划 54 真正 SDK 初始化故障已复现：WebView2 Core CreateAsync 的 FileNotFoundException 只进入后端日志，pywebview 的窗口 loop 仍维持，现有 `webview.start` 顶层异常处理未收到错误，导致持续白窗和服务残留。失败实例已关闭，用户程序保留；必须修复该真实路径并用新候选 EXE 复验。
- 2026-10-01：启动恢复修复 `2508a5f` 已通过 68 项定向测试及独立只读复核。恢复复用标准本地应用的输出执行租约，忙或无法获取时安全跳过；仅显式控制 runtime 的 lifespan 尝试恢复，不启动排队任务或读取凭据。最终回归不能全局禁用 dotenv，否则会跳过必要的合成 `.env` 契约测试；使用空隔离 cwd 并显式指定仓库测试配置。
- 2026-10-01 计划 52 补验发现：遗留 running 的恢复目前仅在 `SerialJobRunner.start()` 内触发，应用重启后的纯读取页面不会自动标记 interrupted。已分派最小修复与运行租约审计，必须同时保证不执行 queued、不加载凭据且不破坏其他同根实例的活动任务；修复前不以手动 CLI 触发恢复代替页面验收。
- 2026-10-01 开工核对：最新提交 `196a391` 仅补充进展文档；计划 46–51、53 已验收，52 四态页面与 54 回退/Runtime 场景仍待证据，55 等待它们后最终收口。
- 本轮 Browser 插件及 browser 技能未列出；页面子代理按 frontend-testing-debugging 的 absent 路径检查已有隔离 Chrome CDP/Playwright 工具。此前 Sky/Edge 目标识别停止仍须遵守；新验收只控制自己创建且身份明确的本地目标，不访问私用浏览器或规避当前工具拒绝。
- 既有 EXE 默认数据根独立于源码目录。前一使用支持已接入两个真实 2024 年分析运行；没有修改来源文件或代码，不能据此将剩余任务四态、桌面回退或 WebView2 故障门槛视为通过。

- 本轮 CUA inventory 返回实际 IAB browser ID `2`，按该 ID 创建/关闭隐藏空白标签成功。后续子代理应使用当次 inventory 返回的 ID；此编号只描述本次会话，不作为永久配置。Edge extension 的 fetch 错误仍存在，IAB 基础能力通过尚不能证明任何任务状态页面或桌面故障场景通过。
- 后续补验会话中两次完整 inventory 未列出 IAB，标准创建入口再次返回 `Browser is not available: iab`，说明该基础能力没有持续到实际验收。Plan52 子代理未启动服务或创建任务，四态页面证据仍待补；应记录这次实际能力变化，不能沿用前轮 browser ID 或把空白标签成功视作页面通过。
- 当前 CUA 的原生接口明确禁用，旧 Sky 目标识别停止限制仍有效。pywebview 6.2.1 和微软 SDK 支持独立子进程的 Runtime 路径配置，指向缺少 Runtime 文件的目录可作为真实初始化失败的待验证方案；本轮未执行，不代表系统没有安装 Runtime。微软文档见 [CoreWebView2Environment.CreateAsync](https://learn.microsoft.com/en-us/dotnet/api/microsoft.web.webview2.core.corewebview2environment.createasync?view=webview2-dotnet-1.0.3856.49)。
- CLI 修复仅在 `_app_command` 捕获 `KeyboardInterrupt`，输出固定提示并返回 130；定向 48 项及全量 466 项通过，C3 真实 Ctrl+C 的完整收尾与安全输出也已证实。当前冻结桌面包不包含该 CLI 模块，文件哈希与最终默认 native 实机验收版本一致，因此本次改动不要求重新打包。源码帮助命令需要已安装包或显式 `PYTHONPATH=src`，当前开发环境采用后者。
- 实际 Ctrl+C 的 C2 已完成 server shutdown/lifespan，却在统一 CLI 边界继续打印 KeyboardInterrupt traceback。`_app_command` 只捕获 Exception 派生运行错误，未处理 BaseException 派生的 KeyboardInterrupt；应在该 handler 输出固定提示并返回 130，保留正常清理和现有错误退出语义。C1 API 返回成功不代表目标实际收到事件；在父控制器创建 child 前明确恢复 Ctrl+C 属性可消除继承状态的测试不确定性，但无法据此断言首轮失败原因。
- 逐项完成审计当时发现两项已声明完成的验收证据不足：任务状态映射单测无法证明 running/interrupted/cancelled 的真实页面呈现；Windows Ctrl+Break 运行记录支持 graceful shutdown，但无法严格证明计划要求的 Ctrl+C 输入。审计当时未发现对应实现的可复现缺陷；后续 C2 实机证据暴露上述 CLI 中断输出问题，已修复并由 C3 复验。Plan52 补验包含 queued/running/interrupted/cancelled 四态，仍因 IAB 不可用没有页面证据。
- 计划 54 审计确认指定 `project_root` 的写入路径和文件查询路径分裂：runner 使用指定根，curated/reports 默认读取当前目录。桌面实例需要按应用绑定读取根，不能靠全局 `chdir` 或修改环境变量影响其他实例。
- 原控制运行时关闭只等待 runner 10 秒；较长活动采集阶段可能在服务 lifespan 结束后继续持锁。桌面关闭必须等待受控 runner 到安全阶段边界并释放锁，不能将超时当作成功退出。
- 冻结版资源与用户数据应分开：前端与只读 health_models 配置进入 bundle，数据和本地凭据留在显式工作区或默认 `%LOCALAPPDATA%/ProjectHealth`；不得从任意启动目录读取 `.env`。
- 已确认当前 Windows WebView2 runtime 与 .NET 可用，最终 EXE 的必要运行时资源齐备。冷启动后续 trace 已到窗口显示、Core 初始化成功与允许的导航阶段，但受限启动中的窗口仍未能被视觉工具定位；真实原生验收需要继续确认桌面可见性，不能把 HTTP 200 或 trace 当作视觉证据。
- 外沙箱启动与窗口恢复后的首次截图为白屏，后续同一原生窗口截图已显示完整中文看板；CDP 确认 document complete 和本地页面/资源/API 200。实际观察表明恢复后的首帧存在绘制延迟，无须据此猜测并修改业务代码；最终包仍需完整任务交互验收，默认应用不启用远程调试。
- 计划 55 真实 390 × 844 页面验收发现 dashboard 整页横向溢出：clientWidth 375、scrollWidth 401。先定位实际越界元素再修复，构建或既有窄屏成功记录不能替代本轮完整任务后看板的回归。
- 窄屏越界由月份筛选器的 min-content 撑宽外层和 field 内层网格；两层都允许收缩后，最终生产资源的真实 390 × 844 页面 clientWidth/scrollWidth 均为 375，图表不越界，宽表仍在自身容器局部横滚，桌面尺寸也通过。该 CSS 修复已独立提交。
- 最终 EXE 默认窗口中的预检、离线采集到两套健康度、任务结果跳转与 X 关闭均已通过真实操作；首帧延迟没有复现为持续白屏缺陷，不需要为该观察修改业务代码。
- Computer Use 无法确定 `--browser` 启动的 Edge 当前 URL 并明确要求停止后，不能用其他自动化工具绕过目标识别保护。应保留页面/提示框退出及实际 WebView2 缺失场景的未验收状态；精确清理进程和端口只证明资源收尾完成，不证明正常提示框确认退出。后续视觉验收全部由子代理负责。

- 单端口入口应先 bind 一次真实 loopback socket，再把同一 socket 交给 Uvicorn，避免“先探测空闲、后启动”竞态；端口占用时明确失败，不能自动连接、换端口或停止既有服务。
- Vue 构建中的 session meta 保持空值。启动器只在当前 HTML 响应中注入随机令牌并设置 `Cache-Control: no-store`；浏览器再把它放入同源控制请求头。这样构建产物、URL、localStorage、任务状态和日志都不保存令牌。
- SPA 兜底只注册 `GET/HEAD`。若兜底声明所有方法，会把已有只读 API 的错误方法从原有 405 覆盖为 404；限制方法后同时保留页面路由与 API 语义。
- 页面读取、能力查询和预检均不应激活任务执行器。真实单端口验收确认 runner 保持 idle；联网任务必须来自有凭据且经用户最终确认的创建或重试请求。
- 现有 `ingestion.batch.run_batch` 已提供串行仓库采集、批次 manifest、仓库级失败隔离和新 UTC 目录；现有 `pipeline.run_batch_pipeline` 已完整覆盖标准化、指标与两个健康度模型。第二阶段应增加共享编排层，不复制这些业务逻辑。
- 当前 FastAPI 明确是只读边界。任务控制接口必须由应用启动器显式启用并增加 loopback、Host/Origin 和随机会话保护；普通 `uvicorn project_health.api.main:app` 继续只读。
- 正式应用可让 FastAPI 提供 Vue 生产构建，从而将运行时收敛为单端口且不要求 Node/Vite；开发态继续使用现有双服务热更新。
- “导入仓库”在产品文案中应称为“新增仓库分析”或“从 GitHub 采集活动元数据”，避免让用户误以为会执行 `git clone`。
- 本地任务第一版使用串行执行和原子 JSON 状态即可；不引入 Redis、Celery、消息中间件或隐式调度。
- 单仓在线分析可以直接构造只有一个仓库的 `BatchConfig`，无需生成临时配置文件；从 `run_batch` 提取 `run_batch_config` 后，原 CLI 与共享应用层使用同一执行路径。
- 既有本地批次用 batch ID 定位 `data/raw/batches/<id>/manifest.json`，比接收浏览器提供的任意路径更安全；已处理批次若发生输出身份冲突，继续由现有流水线拒绝覆盖。
- 共享应用层对外只返回批次/报告 ID、仓库、source run ID、阶段状态和脱敏错误；内部输出根不进入结果对象，为后续控制 API 保留安全投影边界。
- 统一 CLI 可以在预检阶段完全不加载 `.env`：`analyze --dry-run` 和 `batch --dry-run` 只返回规范化计划；正式在线运行才按旧 CLI 兼容规则加载根 `.env`。
- `doctor` 将“未配置 GITHUB_TOKEN”视为 warning，因为只读看板和本地批次仍可使用；缺少源码布局或不可写数据父目录才返回非零。
- 将 `jobs`/`retry`/`app` 延后到对应后端能力完成时再注册，能够保证帮助列表中的每个命令都可真实执行，不需要临时占位行为。
- 任务状态用单文件原子替换仍不足以阻止两个应用实例同时领取任务；执行器另持有操作系统 advisory lock，任务状态的读改写使用短时文件锁，Windows 并发读取不会撞上 `replace` 窗口。
- `AnalysisResult.items` 已明确保留逐仓库成功/失败状态，因此 `partial_failure` 可只重试失败仓库；若顶层异常、中断或取消发生在结果形成前，则没有可靠子集，只能按原规范化请求创建新任务。
- 安全取消不应强杀 Python 线程。当前检查点位于采集前、完整采集后和本地流水线前；活动 HTTP 请求与已进入的本地流水线阶段继续按既有超时和隔离语义结束。
- FastAPI 的最小兼容改造是把现有只读端点绑定到 `APIRouter`，再由应用工厂组合；模块级 `app = create_app()` 因此保持原导入路径和只读 OpenAPI，控制路由不会被环境变量意外打开。
- 控制 API 的授权必须同时约束随机会话令牌、精确 loopback Host 和 Origin。GET 可由本机非浏览器客户端省略 Origin，POST 必须携带允许的 Origin；不安装 CORS 中间件，因此外源 OPTIONS 不会获得授权响应。
- 应用进程启动或页面读取不应自动处理历史队列。控制运行时采用惰性激活，只有通过认证并且输入与凭据预检成功的创建/重试请求才启动 runner；`/health`、能力、预检、列表和详情均无执行副作用。
- 底层批量配置只规定 `max_pages > 0`，适合 CLI 的显式高级使用，但本地应用需要防止误操作放大工作量。控制 API 额外限制单任务最多 50 个仓库、`max_pages <= 1000`，不改变共享应用层或旧 CLI 语义。
- 前端控制会话可由单端口启动器在提供生产 HTML 时注入空模板中的 meta 标签；普通 Vite 页面保留空值，从而在不暴露 Token、不写 localStorage 且不依赖环境变量开关的前提下区分只读与应用模式。
- 只依赖浏览器 CORS 不足以约束控制会话外发；控制请求应在 fetch 前核对解析后的 API origin 与页面 origin。这样即使构建时误把只读 API 地址配置成外部源，随机会话值也不会进入该请求。
- 浏览器向导应先做与控制 API 相同的严格规范化，再调用纯本地预检。分页字段只接受十进制整数，避免 `Number(true)`、指数写法或空白字符串与后端 strict schema 产生行为差异。
- 窄屏步骤导航保留自身横向滚动比压缩四个步骤标签更易读；页面根宽度仍保持无横向溢出。只读预检路径由会话缺失在 fetch 前拒绝，因此不会把“点了预检”变成隐式 GitHub 或控制请求。
- 任务列表后端继续以 FIFO 升序作为默认顺序，同时支持显式 `order=desc`。任务中心用单次倒序分页读取最近任务，避免反转第一页和两次请求间新增任务造成漏项。
- 工作台只保存主视图 hash，不保存任务投影或会话令牌；刷新后重新读取持久化任务源。轮询仅在任务标签可见、页面处于前台并且存在 `queued`/`running` 任务时继续。
- 数据资料库复用 App 已有 `/api/v1/runs` 状态，不维护第二份真相。任务刚完成但旧列表尚未含新运行时，结果跳转先刷新运行列表再定位目标；时间展示明确使用半开边界。
- 设置诊断只需版本、凭据是否配置、runner/执行方式和固定目录类别的可用布尔值。实际路径、会话值和秘密既不由 API 返回，也不进入 DOM。

## 计划 45：前端内置使用说明

- 前端是无路由的单页结构；用一个 `activeView` 状态和独立 `UsageGuide.vue` 即可完成看板/说明切换，不需要引入 `vue-router`、Markdown 解析器或新接口。
- 面向页面使用者的说明应优先回答“如何启动、页面怎么看、数字怎么解释、没有数据怎么办”。采集属于进阶终端操作；MySQL 账号授权、Hive 编排和 Spark/HDFS 保留为管理员/开发文档入口，不复制危险命令。
- 13 项指标在页面保留必要口径：窗口内创建队列、动作时间归属、Contributor 快照、0 与 null、baseline 与 provisional 候选模型；论文材料、历史验收哈希和机器状态不属于日常使用说明。
- 响应式验收确认窄屏分类栏和 PowerShell 命令块可局部横向滚动，文档本身不产生整页溢出；五类标签和方向键/Home/End 切换均正常。

## 计划 44：MySQL API reader 权限收敛

- writer（schema/import）凭据为 `MYSQL_USER`/`MYSQL_PASSWORD`；API 查询只选取 `MYSQL_API_USER`/`MYSQL_API_PASSWORD`，缺少 reader 配置即失败，不会回退到 writer。
- `docker-compose.mysql.yml` 的数据库初始化变量只影响空卷初始化；已存在 named volume 不会因之后的 Compose 环境变量更新而自动获得 reader 账号或授权。
- `scripts/provision_mysql_readonly.ps1` 只接受当前本地 Unix socket/named-pipe Docker endpoint、唯一且健康运行的 MySQL 服务及 loopback published port。初始检查要求 `log_raw` 关闭、mandatory roles 为空且 API 账号无 default/assigned roles；角色污染、远程 endpoint 或其他 preflight 状态失败时拒绝收敛。
- 脚本真实执行会 CREATE/ALTER API 账号并重设密码、REVOKE 该账号现有直接权限和 GRANT OPTION，设置无默认角色，之后只授予 `curated_runs`、`curated_metrics`、`curated_health`、`aggregate_reports` 的 SELECT；最终 `SHOW GRANTS` 与角色状态逐项核对。不改 schema、不碰 `schema_migrations`、不启动/停止服务、不 import/migrate。
- 写权限收敛会变更账户状态，必须在有明确授权的本地单管理员维护窗口执行；最终 grants 检查不是与外部管理员操作原子化，窗口内不应并发管理该账户。共享根 `.env` 仍可能加载进 API 进程环境，故是数据库会话权限隔离而非进程秘密隔离。
- 代码提交 `1191f31`、`a918e3f`、`a1ecffd` 分别实现凭据分离、授权脚本、脚本四项配置进程环境优先且 `.env` 后备。脚本专项 30 passed；MySQL 定向 46 passed + 2 条既有弃用警告；当前全量 282 passed + 2 条既有弃用警告（41.21 秒）。
- 真实授权在本地 `desktop-linux` named-pipe endpoint 上使用既有容器 `dbbec946dc0c` (`mysql:8.4.11`)、loopback `127.0.0.1:3307`、卷 `project-health-mysql_mysql_data`，schema version 1。没有执行 init/import/migration。
- 最终 grants 共 5 项：USAGE 和四张 API 表 SELECT；`CURRENT_ROLE=NONE`。四表 SELECT 成功，`schema_migrations SELECT`、零行 UPDATE/DELETE/INSERT SELECT 与 CREATE TEMPORARY TABLE 五项越权探针全拒绝。10 个固定 API 请求与文件后端相等，metrics 返回 6 行，响应 SHA-256 为 `2fed3a409bafa7efb8722e38a2a2f851e72352d64cd0f656cfa597b10cd1acd6`；Hive 报告不属于副本且未纳入对照。
- 授权前后四表计数及数据/结构哈希不变，完整数值见[交付验收记录](docs/experiments/delivery_acceptance_2026-09-27.md)。服务已停止、卷保留、3307 无监听。
- 本次随机 reader 密码仅存在于 provisioning 进程，未显示、未落盘并已清除，不能复用。无盘 provisioning 会话需从安全来源注入六项 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`、`MYSQL_ROOT_PASSWORD`；脚本自身优先读取其中四项（`MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`），Compose 解析还需 writer/root 密码。未来每次启用 API 前，先提供新的临时 reader 密码并重跑脚本重设账号密码；API child 只接收 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DATABASE`、`MYSQL_API_USER`、`MYSQL_API_PASSWORD`，不继承 writer/root。共享根 `.env` 若仍保存这些秘密，Python dotenv 可能重新加载；这是受控数据库会话/子进程边界，不是通用进程秘密隔离。
- 计划 32/41/43 的 MySQL 结果作为旧共享账户 API 查询历史快照保留，不作为计划 44 新 reader 授权证据。

# 计划 36：Hive v2 在线查询边界

- 前端开放查询必须与 API 的完整准入一致：v2 schema、status success、`comparison.mismatch_count == 0` 且 `comparison.source_hashes_unchanged == true`；只检查报告状态会让 UI 接受 API 最终拒绝的报告。该条件现已在 Vue 面板提前执行并解释拒绝原因。
- `stop_hive_query.ps1` 执行 base + overlay Compose 的 `stop`，会停止整个 Hive 查询栈而非仅网关；脚本 synopsis 已修正为准确描述，named volumes 保留。
- Compose 合并配置必须查看具体端口记录；PowerShell 对 `$null` 执行 `@(...).Count` 会得到 1，可能制造“有一个宿主机端口”的误报。逐项结果确认 HiveServer2 无 published ports，唯一宿主机端口是 `127.0.0.1:18765` 网关。
- 计划 36 首轮离线阶段因 Docker CLI/管道权限受限，没有启动容器或查询 Hive；后续授权环境已完成真实查询，本条仅保留为历史故障记录。
- 同一历史阶段的 PATH 没有可用 `java`/`javac`，也没有浏览器自动化工具，故当时未做 Java 编译和页面验收；后续真实 Java/Hive 与 Chrome CDP 验收已覆盖该缺口。
- 计划 35 的 `/api/v1/reports/hive` 与详情接口只返回本地 Hive 验证报告摘要；在线月度查询必须另设接口，不应把“验证报告已可看”误写成“API 已能查 Hive 表”。
- v2 报告通过 `data_access.get_hive_report("v2", report_id)` 校验后，可从公开的 `experiment_summaries`、`repository_summaries` 得到成功报告、实验窗口、合法仓库及 source_run_id；查询身份必须完全匹配此清单，不能从客户端任意构造 Hive 分区。
- 既有 `project_health_v2.monthly_metrics` 的分区键为 `attempt_id + experiment_id`；表另有 `repo`、`source_run_id`、`period`、`period_start`、`period_end` 和 13 个指标字段。查询范围须绑定报告 attempt 与实验 ID，并逐行核验 repo/run identity。
- 计划 36 的代理查询参数固定、表名固定、月份限于实验窗口覆盖的自然月并使用闭区间；Java 网关不暴露 SQL 执行接口。API 仅访问本机 loopback 网关并限制超时与返回体大小，错误不得泄漏内部信息。
- 当前本机存在 v2 成功报告 `20260926T164936628Z-d985cc68`，内容为 2 个实验、10 个运行、120 个月度行；可供本地端到端验收，不需要扫描 Hive 或 curated 目录外的数据。
- 启动 overlay 时必须复用计划 33 的 Compose project、网络和 named volumes，但 NameNode 数据卷必须已有 `current/VERSION`；查询服务不得触发格式化、镜像拉取、删除或清理旧数据。

## 计划 35：Hive 验证报告与 Vue 接入

- Hive v1 报告位于 `data/reports/hive/*.json`，`schema_version=1`，汇总 `experiment_ids`、`batch_ids`、`windows`、按年度 `table_counts` 及比较计数。
- Hive v2 报告位于 `data/reports/hive-v2/*.json`，`schema_version=2`，包含 `record_counts.by_experiment` 与 `record_counts.by_repository`，并以 `partial_window_period_count` 描述边界部分月份。
- 两个版本共享 `attempt_id`、`generated_at`、`status`、`provisional`、实验/仓库/运行/summary/monthly 行数、stack 和比较摘要；既有真实报告分别为 10 runs/120 month rows、全部 13 字段 mismatch=0。
- 前端已有 `ExperimentPanel.vue`、FluentSelect、API 统一错误处理和异步报告选择机制。计划 35 增加独立面板，不将 Hive 状态并入健康度得分，也不阻塞原有运行和实验报告加载。
- Hive 结果未进入 MySQL schema/导入器；新增 Hive 报告端点明确继续读取本地 REPORTS_ROOT 聚合文件，即使 API curated/report backend 配置为 MySQL。
- 公开 Hive 报告仅按白名单返回汇总数据，不透传 mismatch 细节、源 SHA 清单、路径、HDFS URI 或 credentials；列表跳过坏文件，详情返回安全错误。
- 当前 FastAPI 的公开路由分别为 `/api/v1/reports/hive` 与 `/api/v1/reports/hive/{version}/{report_id}`；窗口校验严格匹配 UTC `since 00:00` 到 `(until+1 day) 00:00`，月度指标字段名/顺序锁定现有 13 项契约。
- API 端到端文件冒烟实际读取了 v1 attempt `20260926T155524877Z-0d5c7915` 和 v2 attempt `20260926T164936628Z-d985cc68`；两者各为 10 runs、120 month rows、13 fields、mismatch=0。

## 计划 34：Hive v2 与部分月份语义

- Hive v1 当前固定在 `project_health`、`/project-health/hive`，并以 `attempt_id + experiment_year` 分区；计划 34 必须采用新的 `project_health_v2` 和 `/project-health/hive-v2`，以 `attempt_id + experiment_id` 分区，不能重释 v1 的年份分区或路径。
- 2024/2025 的既有实验报告没有 `partial_window_periods` 字段；Hive v2 应从报告 window 与完整自然月指标桶推导部分月份，不得要求改写历史报告。
- 实验报告的 `since/until` 是日期；`end_exclusive` 必须严格等于 `until` 次日 UTC 零点。指标月桶只要满足 `month_start < window_end && month_end > window_start` 即在窗口覆盖内。
- `summary.period_start/period_end` 表示首个/最后一个自然月桶的完整边界，因此边界可能超出日级采集窗口；验证应让 summary 与指标首末行一致，而非要求桶边界位于日级窗口内。
- Hive v2 的分区和值应使用安全的 experiment_id，而非自然年；相同 `(repo, source_run_id)` 出现在多个输入报告时应拒绝，避免同一物理运行被重复暂存。
- Hive v2 实际验收 attempt `20260926T164936628Z-d985cc68` 已成功：2 份实验、10 个运行、120 行月度指标、13 项字段和 summary 分组校验零差异，80 个源文件哈希未变。结果只证明现有 2024/2025 全年样例，不证明自定义窗口已在 Docker 中运行；自定义跨年/部分月语义由离线 fixture 验证。
- 真实运行后 Hive Compose 服务已停止，计划 33 的 `project-health-plan33-hive-{namenode,datanode,postgres}-data` 三个 named volumes 仍存在；v1 路径、表和历史报告未被迁移或删除。
- v2 生成的按月汇总 SQL 同时比较 `active_contributor_peak = MAX(active_contributor_count)`，不只比较 JSON summary 原值；报告路径 `data/reports/hive-v2/` 由 Git 忽略。

# 计划 33：Hive 数据边界与执行方式

- 唯一源运行清单取自 `health-v1-2024.json` 与 `health-v1-2025-final.json`，各 5 个 eligible 仓库，共 10 个运行；不遍历其他 raw/processed/curated 目录。
- 处理层投影采用 Normalizer 的统一字段与资源专属白名单，校验 `raw` 在源记录存在后只写投影字段，因此 Hive 存储中没有嵌套原始对象。
- curated summary 转成一行 JSON，保留 `totals` 和 contributor `snapshot`；月度指标按现有 13 项 schema 导入，源 manifest、资源文件、summary 与 metrics 纳入 SHA-256 前后校验。
- 七个 Hive 外部表全部按 `attempt_id` 和 `experiment_year` 分区，每个新 attempt 写独立 HDFS 路径并显式注册分区；JSON/JSONL 与 Python curated 仍是权威数据，Hive 是隔离 SQL 验证副本。
- Compose 使用专属项目名、网络与 named volumes，不发布端口，不引用既有 Hadoop/Spark/MySQL 卷。凭据只从 `docker/hive/.env` 提供，根 `.env` 不读取；驱动 JAR 被忽略，不提交。
- 该拓扑没有 YARN，因此 Hive 查询明确采用 `mapreduce.framework.name=local` 和 `hive.execution.engine=mr`；不把配置或结果描述为 Tez/YARN 或生产集群。
- Docker 数据位置检测优先读取 Desktop `diskImageLocation`/`diskImagePath` 设置；设置不可读时才回退到注册的 WSL Docker 发行版路径。必须确认位于 D 盘并留有至少 12 GB，再允许拉取镜像。用户通过 Docker Desktop 截图确认活动数据位于 D 盘；本次复查为 Linux Engine 29.6.1、D 盘剩余 168.74 GiB。
- 容器失败后仅对本计划 Compose project 执行 `stop`；保留 named volumes 与 HDFS attempt，不调用 `down -v`、prune 或数据格式化。
- 初次 Docker 存储预检时，设置文件和 WSL 注册信息因访问控制无法读取，所以当时没有拉取镜像或创建卷；之后用户截图明确确认 Docker Desktop 数据位于 D 盘，当前磁盘和 Engine 门槛已满足。
- 首个真实 Hive 尝试已复用本计划独立 named volumes 和固定镜像，完成 10 个运行数据上传、七表创建与分区注册；查询时 HiveServer2 报告 `fs.defaultFS=file:///`，造成 Hive 临时路径创建失败。单设 `HADOOP_CONF_DIR` 后运行时仍为 `file:///`。
- 已核对 Hive 官方 4.2.1 Docker 入口脚本：入口先用镜像模板生成 `/opt/hive/conf` 配置，之后才读取 `HIVE_CUSTOM_CONF_DIR` 并将自定义文件链接进 Hive 配置目录。当前 Compose 将服务配置目录只读挂载到 `/hive_custom_conf`；运行时已验证 `core-site.xml` 被正确链接，`fs.defaultFS=hdfs://namenode:8020`。
- 两次最初的只读 Beeline 配置探测未上传数据，分别暴露出终端参数遗漏和配置目录被覆盖问题；后续按项目脚本参数复测确认配置已生效。
- 配置挂载修复后的第一次全量 Hive 尝试在 DDL 阶段失败。单条 DDL 诊断确认真实原因是第 1 条 `CREATE DATABASE` 触发 `User: hive is not allowed to impersonate hive`；Log4j `not found` 仅是伴随警告。
- Apache HiveServer2 官方文档说明 `hive.server2.enable.doAs` 默认 true，改为 false 时查询以 HiveServer2 进程用户运行。当前隔离单用户拓扑已将该项设置为 false，未开放宽泛的 Hadoop proxyuser 权限；Hive 配置有专项回归测试。
- 首次定向测试命令遗漏 `PYTHONPATH=src`，设置后 Hive 专项测试 13 项通过。Compose 静态配置须设置脚本使用的临时挂载变量；提供无敏感值的校验路径后，Compose 配置和 PowerShell 语法均通过。
- **计划 33 实际验收已通过：** attempt `20260926T155524877Z-0d5c7915`，Hive 4.2.1/Hadoop 3.4.1/PostgreSQL 17.11；5 个仓库、10 个运行、10 行 summary、120 行 monthly_metrics。五类资源表按年记录数为 Commit 4867/3310、Issue 1683/1090、PR 5248/4674、Contributor 2063/2062、Release 37/61（2024/2025）。13 项逐月指标及 summary、资源计数、分组结果全通过；各 mismatch=0，80 个源文件哈希一致。报告位于 Git 忽略的 `data/reports/hive/`。
- 失败诊断及旧 HDFS attempts 保留；最终成功使用新 attempt。Hive 服务已停止，Hive 专属 named volumes 保留，未运行 `down -v`、prune 或格式化。

## 计划 32 基线

- 默认 API 文件查询逻辑位于 `api/curated.py` 与 `api/reports.py`；报告详情已有公开投影，会递归隐藏 `reason`、`annotator`、路径、raw 和疑似秘密字段。
- API 的报告排序在文件后端按 `generated_at`、`report_id` 倒序；MySQL 查询需保持相同排序。
- `health.json` 与 `health-calibrated.json` 已由现有查询函数分别映射到 baseline-v1 和 calibrated-v1；数据库后端沿用相同时间筛选重算函数。
- 使用可选 Connector/Python 且延迟导入，避免默认文件模式增加依赖或要求 MySQL 可用。
- 数据库唯一身份采用大小写敏感标识，以避免默认 MySQL 排序规则把大小写不同的 run id 合并。
- curated 单运行在一个事务内写摘要、所有月份和现有 health 文件；聚合报告各自独立事务。指纹相同记为未变更，冲突只报告固定类别，不覆盖或删除。
- 报告只存现有 API 的脱敏详情与列表投影，不持久化标注报告的 item 明细、理由或标注者字段。
- MySQL 连接/SQL 错误对 API 和 CLI 使用通用信息；数据库不可用时数据 API 返回 503，`/health` 不探测数据库。

## 计划 32 实际验收结果

- Docker Engine 可连接，Docker Desktop WSL 数据发行版登记在 D 盘；D 盘约有 174.12 GB 可用空间。MySQL 容器使用固定镜像 `mysql:8.4.11`，服务已停止，named volume 保留。
- Connector/Python 9.7.0 仅安装到当前用户 Python 环境；`requirements.txt` 仍不包含该可选依赖。
- Schema 版本 1 初始化成功；15 个 curated 运行与 9 份有效聚合报告成功导入，后续重复导入均返回 unchanged。2 份历史实验 JSON 未通过当前报告 schema，按 invalid_source 独立隔离；文件后端也不会把它们列为有效报告。
- 对比 114 个文件/MySQL API 响应，所有状态码和 JSON 内容一致。覆盖运行列表、summary、metrics 全量和月份筛选、baseline/calibrated 健康度、实验/标注报告列表与详情。
- MySQL 停止后 `/health` 保持 200，数据端点返回安全 503。
- 对 curated/reports 254 个文件做 SHA-256 前后检查，内容和文件集合一致；没有修改 `.env` 或权威输入数据。
- 实际 API 对照发现查询层若干异常分支使用未定义的 `CuratedDataError`/`ReportDataError` 名称；现已改为引用现有 `curated`、`reports` 模块异常，并通过新增缺失资源与损坏存储数据测试覆盖。
- 全量验证：163 tests passed；compileall、CLI help、Compose 配置和 diff 检查通过。仅有 FastAPI/Starlette TestClient 依赖弃用警告，不影响结果。
- 包站点默认下载读取超时一次；将 pip 读取超时调至 120 秒后安装成功。首次定向测试因测试误用 helper 的签名失败一次，修正后 10 项定向测试通过。

本次是本机单服务/单容器开发验收，不代表生产、高可用或多机部署。功能已独立提交。
# 2026-10-01：桌面优化 57–60 审计发现

- 当前仓库根为 `D:\作业\毕设\项目`，开工HEAD为`6add30b`，Plan56三项修复/验收提交均在当前历史中，工作树干净。
- 实际输出目录存在 `dist/windows`、`dist/windows-stage2-20261001`、`dist/windows-plan56-20261001`；新包必须使用独立目录。
- 当前README与管理记录的最近状态仍为Plan56；路线图57–60为待实施范围，不能把它列为既有能力。
- `.gitignore`已覆盖build、dist、frontend/dist、data/runtime及curated生成数据；新增临时验收与构建证据沿用这些目录。只读哈希盘点证实源15运行/59文件/365332bytes与Plan56一致，三个旧EXE哈希一致。侧栏核对同项目其他已加载会话为idle，无正在进行的已知并行修改。
- Browser技能未在本会话列出；前端验收技能允许使用已有Playwright并记录这一原因。Computer Use技能和node_repl工具已列出；原生验收须按其官方运行时和确认规则操作。

## 2026-10-02：实现前接口审查

- frontend已有搜索、各数据类别加载/失败/空态和请求序号；不用重做这些功能。运行标签尚以长run_id为主，UI缺少工作区/后端来源/导入状态。
- desktop现有`js_api=None`；local_app、ProjectRootMiddleware和runner绑定不可变root，安全切换应关停后重开。必须快照启动dotenv前的环境，避免新workspace复用旧workspace加载值。
- runner.is_running表示worker线程存活而非当前任务活动，现有start持有跨进程runner锁直到stop；导入与enqueue/retry/切换需要统一协调，不能只查一次任务状态或抢一个会被idle worker长期占用的锁。
- 接口确定为path-free native选择及受保护control preview/import；公开预览保留相对路径、哈希、身份/月份/模型与冲突，不保存绝对源路径或秘密。
- api.curated现有校验不拒绝多数对象的未知键；导入需额外验证字段白名单，并保持允许字节不改写以保留哈希。白名单必须兼容15个已有真实运行。
- 跨进程CLI入队不能依赖ControlRuntime线程锁；后端将由共享WorkspaceOperationLock覆盖store create/retry、claim和导入确认。维护锁内join worker有死锁风险，激活后关停应在释放锁之后完成。
- pywebview 6.2.1安装源码确认`pywebviewready`在创建API后派发；Vue应在mount检查一次并监听事件，避免桥接延后注入时入口永久不可用。
- [PyInstaller官方重开说明](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html#using-sys-executable-to-spawn-subprocesses-that-outlive-the-application-process-implementing-application-restart)表明onefile新实例若在旧进程退出后继续运行，必须设置`PYINSTALLER_RESET_ENVIRONMENT=1`，否则可能复用将被清理的解包资源。桌面代理已查核本机6.22.3并修复，最终原生重开待验。
- 导入事务须在持有同一维护锁时完成失败回滚；Windows junction不是普通symlink，源与目标的逐层规范路径/重解析点需额外检查。不能忽略删除错误却宣称不存在残留；单聚合文件读取需有足够余量的技术上限。
- 实际15个curated运行均通过严格预览，兼容历史baseline模型缺省active_contributor_cap，其余JSON键仍白名单。预览不创建目标目录；源59文件和三份旧EXE的中途复核仍全部哈希一致。
- Windows PowerShell 5.1.26100.9444的Stop错误偏好会把正常native stderr日志转为终止NativeCommandError；桌面子代理以合成stdout/stderr和exit0/7复现并修正。npm/PyInstaller调用期间临时Continue，finally恢复；Tee日志错误仍Stop。PowerShell 7.6.5和5.1均实测通过。
- 控制层导入需把许可检查与service.commit置于同一activation锁范围；否则工作区激活保留operation锁后可能与HTTP关停互等。共享服务惰性初始化也须同锁，以免并发preview票据落入被替换实例。
- 来源覆盖以数据月份而非生成日期展示。前端真实API复核为15次运行/230个月份、2013-06至2026-07；缺calibrated模型的真实404与注入503须在记录里单独标为预期，不冒充数据库故障。

## 2026-10-02：交付复核发现

- `monthly_rows=230` 是各运行月度记录总数，跨运行月份重叠；不是独立自然月总数。原生筛选使用2024运行，最终Edge窄屏使用2025运行，两者均首尾包含1–5月五行。API保留13活动字段，Python月表13列为月份加12展示值。
- Source浏览器与正式EXE的JS hash不同，已分别验收；最终EXE/sidecar/API/UI全部匹配92c0115 clean及buildID。后续新增7测试和文档不改变产品源码与包内身份。
- 旧PowerShell watcher的GetProcessById对象引用没有保证原生句柄；默认端口冲突出现observer0/0与启动句柄1矛盾。root查核[Microsoft参考源码](https://github.com/Microsoft/referencesource/blob/main/System/services/monitoring/system/diagnosticts/Process.cs)，子代理固定Handle/核创建时间/等待后读码，真实默认冲突1/1及主实例正常0/0交叉验证通过。所有旧码原样保留并降级。
- `Get-NetTCPConnection`空集/CIM拒绝访问不能证明进程或端口消失。最终监听身份先以netstat/命令行/创建时间确认，再以固定句柄与独占绑定分别证明退出和端口释放；root另独立绑定8766/18766成功。
- 夹具cleanup的标量/数组快照比较未验证，不扩大结论；精确任务JSON确已删除，root独立确认jobs JSON0和源/副本/旧EXE hash不变。reports/runtime中的1字节执行租约由初次启动创建，不是导入报告，保护脚本按jobs.py的精确稳定锁路径单独计数。
