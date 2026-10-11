# Gitee 仓库分析验收记录（计划71–75）

验收日期：2026-10-11。实施开工基线为 `master / 0a9831150f4e8836970945c8732966f0e3ccc153`。功能、自动回归、合成全链路、浏览器及新 EXE 原生验收完成；真实公开和授权私有联网均待验收。联网条件缺失不能由合成结果补足。

## 完成范围与契约

- Gitee.com REST v5 适配复用原任务和文件管线：commits、Issue 四状态、PR 三状态、contributors、releases；每资源累计 `max_pages`，多状态共享额度，截断产出 incomplete 和 partial_failure。
- Issue 字符串号、`finished_at`、PR 原生关闭/合并时间及提交作者日期受支持。资源关闭、失败、非法必需字段和分页截断的相关指标为 null；完整空资源的计数为0，无时长样本的中位数为null。
- raw/processed/curated v2 使用统一六字段身份。保留13指标、四类 curated 文件及原两模型公式；活动缺任一必需输入时排除整组件，协作缺可靠人数时排除，总分对可用组件重新归一化原权重。解释使用成果内嵌参数。
- 新成果走 `/api/v1/control/runs` 和固定 repository_id/run_id 详情，沿用会话及 Host/Origin 校验。全部新平台成果排除旧匿名入口；离线导入逐文件校验版本、身份、白名单和目录，不登记实例或联网。
- 会话 PAT 只驻内存，实际执行与就绪状态一致；环境凭据保持 URL 绑定。实例地址门禁、重试绑定和 GitLab 复用契约见[指南](../platform_repository_analysis.md)。新平台只承诺 Python/files，MySQL/Spark/Hive v2 明示限制。
- UI 和 CSV/HTML 包含身份、窗口、完成情况、缺失原因及“迁移应用，尚未针对本平台校准”。未实施65–69、模型重训或同屏跨平台比较。

## 分层结果

| 层次 | 结果 | 当前证据 |
| --- | --- | --- |
| 实现与定向验证 | 完成 | 独立功能提交；原生字段修复后采集与应用集成43项通过 |
| 全量 Python | 691 passed / 1 skipped / 2 warnings，退出0 | `build/acceptance/platforms-20261011-01a129b9/python-final18.log`，74.01秒 |
| 前端、编译、CLI | 77/77，0 skip；生产build、compileall及13条CLI help通过 | worker日志及 `compile-cli-final.log`；最后版本变更仅元数据 |
| 合成完整管线 | 完成 | 真实 collector→raw2→processed2→metrics2→两模型→控制API→12导出；只替换外部传输 |
| 独立导出核对 | 2339断言、0差异，5项展示观察 | `api-exports04/processing/export-verify/report.json`，6 snapshot / 6 CSV / 6 HTML |
| 浏览器 | 16项交互通过 | `shared/frontend04/browser-acceptance.json`；Edge155.0.4283.45 |
| 最终0.4.0 EXE | 保存、取消、失败保留、键盘对话框操作和离线重开通过 | 本平台 `02/`、`03/` 原生记录 |
| Gitee公开联网 | 待验收 | 未提供获准联网样本，未实际调用真实项目API |
| Gitee私有联网 | 待验收 | 未提供私有样本或PAT |

Python skip 为 `tests/test_local_app.py` 的 Windows 目录 symlink 条件不可用；不算通过。两项既有警告为 Starlette/httpx 与 anyio 弃用。Vite 有既有大 chunk 提示。PowerShell5.1/7的既有构建边界检查均包含在全量回归，未新增依赖或绕过clean预检。

## 合成、浏览器与手算

合成工作区为 `build/acceptance/platforms-20261011-01a129b9/browser-workspace04`，包含完整 Gitee、完整空资源、Issue不可用、累计分页截断及两个同名 GitLab 实例。为明确测试同名隔离，仅在合成 curated 副本中统一 run_id 为 `synthetic-202501`，保留原始 pipeline_result；这是测试变换，不是远端采集身份。

完整 Gitee 手算 baseline 60.8325→60.83、calibrated 63.874→63.87；空、不可用、截断、未知身份、组件排除及有效权重由可执行测试与独立导出核对共同覆盖。导入混合身份/版本/字段拒绝、匿名读取拒绝、Host/Origin、环境URL绑定跨重启、排队/运行地址门禁、原实例重试、会话PAT实际执行均有测试。没有访问 Docker、数据库、Spark、Hive 或真实私有内容。

Edge通过已安装Playwright启动；Browser插件不可用，未安装额外浏览器。实际宽1440px、窄390px审阅了平台选择、实例/URL输入、完整/空/不可用/截断、MR、同名同run隔离、1600ms迟到summary、创建、排队和运行取消、重试。测试传输仅用可取消延迟模拟长请求，任务状态和API响应来自产品。91次本地API请求，控制请求缺会话0、旧匿名列表回退0、console/page errors0；PAT不进URL、storage、预检或任务正文。

HTML 的机器组件原因码不逐字渲染，仍保存人类可读原因、输入缺失和资源证据；5项观察已登记，未冒充逐字一致性通过。离线禁JavaScript、断网打开实际导出，外联/异常0；390px整页宽390px，仓库ID正常折行，17列表格仅在342px容器内横滚，列标题可读。浏览器打印布局规则保留；本轮没有验证系统打印对话框或逐页PDF打印。

## 最终桌面构建与保存

| 项目 | Gitee最终包 |
| --- | --- |
| 产品版本 | 0.4.0 |
| clean源码SHA | `1c60525d2c7a5eee5f20d43e583feed71eaa1fc5` |
| 输出 | `dist/windows-gitee-20261011-01a129b9-02/ProjectHealthStudio.exe` |
| 中间与汇总 | `build/pyinstaller-gitee-20261011-01a129b9-02/build-summary.json` |
| build ID | `plan61-20261011T112516Z-55d958eb` |
| EXE SHA256 | `5350830f894ce99a9bb695f1f86bcde75927ae66e39cb22d178592c1d3250d92` |
| 构建门禁 | source_dirty=false；npm=0；PyInstaller=0；synthetic VITE marker不存在 |

沿用现有构建脚本及其build ID前缀。PyInstaller记录203项条件/可选导入警告；missing_hidden_imports仅为既有允许的 `pycparser.lextab`、`pycparser.yacctab`。两个平台采集/分析模块均在Analysis-00.toc中。实际运行版本、build ID、EXE哈希及两份JS/CSS字节与sidecar/构建暂存一致，不能仅凭打包成功替代此核验。

证据根：`build/acceptance/gitee-20261011-01a129b9/`。`02` 使用新 `workspace04` 和 `profile04`，只复制24份合成curated文件，无真实PAT、.env或用户配置；专属端口19274。Sky实际操作并审阅原生显示、Return保存、Escape取消、Alt+Y受控替换和正常关闭。

- `02/gitee-native.csv`：19813字节，SHA256 `87e5a2b3066b97ec78a059a33d792dfec0aa93fc316a999995d3e65fea46dd19`。
- `02/gitee-native.html`：34328字节，SHA256 `de664fb81cd2c84c5bdbb87eed2ab6c103c2ed3f86bb7fbb20cea86b50b04366`。
- 两文件与同一EXE控制API snapshot生成内容逐字节相同，详见 `02/offline/native-export-byte-comparison.json`；实际原生HTML宽窄离线审阅见 `02/offline/offline-html-acceptance.json`。
- 取消前后2份报告哈希/数量相同，临时文件0。新建合成 `locked.csv` 禁止DELETE共享，真实原子替换失败后提示正确、按钮恢复，旧34字节内容哈希不变，临时文件0。
- `03` 同配置、无PAT离线重开，六个本地成果及运行资源再次匹配。`02`、`03`业务父子实际自然退出均为0，端口释放。

保留 `01` 第一候选及旧包：它来自clean `d239e94`，也通过保存/取消/失败保留，但当时离线身份长串横溢与覆盖文案缺失，不能当作最终修复包。最终重建使用独立02，没有覆盖失败或历史证据；初次非活动窗口截图与实际屏幕不一致的捕获已标无效，最终截图是在激活后的真实窗口取得。

## 保护、收尾及下一步

`protection-final.json`：原`.env`、config、data、旧dist共1244份记录文件无变化，初始不可读/reparse项0；两平台各24份原生合成成果无变化。真实宿主工作区偏好在最终包验收前后哈希一致；首次候选同样使用隔离profile，但未对其之前的宿主偏好单独建立哈希，不能补造更早基线。

`resources-final.json`：本轮主要服务/EXE进程0；source03/04实际exec退出0；Gitee01/02/03及GitLab01/02的业务父子实际退出0。19271/19274/19275均成功短暂独占绑定后释放，未停止用户实例。

首次v1门禁、严格字段、深层Windows临时路径、受限执行、新增断言误读manifest位置、full17的UTF-8/GBK子进程解码失败及旧窄屏截图均保留。修正验收环境为明确 `PYTHONUTF8=1`、短ignored basetemp/cache_dir，未删除或弱化测试。

下一步使用用户获准公开和私有样本按原计划最近完整自然月、每页100/每资源20页分别联网抽样核验。实际事件/权限/限流及页数须登记，PAT不进入报告。操作与公共契约见[Gitee交接](../plans/gitee_repository_analysis_handoff_2026-10-11.md)，GitLab另见[独立验收](gitlab_repository_analysis_acceptance_2026-10-11.md)。
