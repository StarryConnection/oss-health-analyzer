# 贡献结构扩展浏览器验收（2026-10-13）

结论：N1 的浏览器验收**已执行并发现三处真实缺陷**，修复后四个场景全部通过。缺陷都不是渲染细节：两个是集成错位（看板结果解绑位、受保护路由未登记），一个是窄屏整页横溢。验收基于隔离 workspace 的合成 v2 运行，**不构成真实数据验收**——真实数据仍依赖新采集 v2 运行（联网项，用户已选择暂缓）。

## 1. 基线与环境

| 项 | 值 |
| --- | --- |
| 源码基线 | `master / eebcb26`，版本 0.7.0，启动时工作树干净 |
| 前端 | 生产构建 `index-p5-Orn_o.js` 1,535,121 字节 / `index-BG0a-xBD.css` 97,029 字节（本轮修复后重建） |
| 浏览器 | Playwright 1.62.1（复用 Codex 运行时依赖，项目未新增依赖）+ 系统 Edge 155.0.4283.45，headless |
| 服务 | 本轮独占 8766 端口，127.0.0.1 |
| 数据根 | `build/acceptance/model-v2-20261013-01/workspace/`（合成 v2，Git 忽略） |
| 证据根 | `build/acceptance/model-v2-20261013-01/round-02/`（Git 忽略） |

## 2. 验收 workspace 的两个运行

| 运行 | 内容 | 用途 |
| --- | --- | --- |
| `run-20261013-contrib-01` | 3 个月，Top-1 2/3、Top-3 3/3、覆盖率 1.0、首月无上月的 `retention=null` | 有扩展的渲染 |
| `run-20261013-contrib-02` | 同一摘要与指标，**不写** `contributor-structure.json` | 未生成扩展的中性文案 |

**前置修正（本轮发现）**：上一轮交付的 workspace **无法被产品读取**。原生成脚本直接写出夹具返回的字段，缺少 `generated_at`、`granularity`、`totals`、`snapshot`（摘要）与 13 项月度指标字段，`platform_curated.load_platform_run` 的严格白名单校验会失败，服务端枚举运行时只报 “platform curated run failed strict validation”，运行列表为空。已重写 `make_browser_workspace.py`：补齐上述字段、同时生成两个运行，并在写出后调用产品校验器自检。校验证据见 `check_workspace_runs.py`（`OK …/run-20261013-contrib-01 periods=3 rows=3 extension=True`、`OK …/run-20261013-contrib-02 periods=3 rows=3 extension=False`、`failures: 0`）。

指标值、总量与活跃贡献者峰值为合成值，与 9 条合成提交自洽；本次验收关注贡献结构扩展，不据此证明任何真实指标。

## 3. 发现的缺陷与修复

| # | 缺陷 | 影响 | 修复 |
| --- | --- | --- | --- |
| 1 | `frontend/src/App.vue` 看板装载把 **8 个请求** `Promise.allSettled` 解构成 **9 个变量**（`b02040b` 引入） | 整体错位一格：`contributorStructureResult` 实际拿到 calibrated-v1 评分解释 → 面板显示“贡献结构读取失败”、导出快照丢扩展、导出被一致性地禁用与误报 | 删除多余变量并对齐顺序，加注释说明；新增 `frontend/test/dashboardDataLoading.test.mjs` 3 项回归 |
| 2 | `src/project_health/api/control.py` 受保护明细路由元组**没有** `contributor-structure`（`0c544c7` 引入的读取实现从未接线） | 前端请求恒 404 → 有扩展的运行也只显示中性文案，功能实际不可用 | 路由元组补上该 kind；新增 `test_contributor_structure_route_is_registered_and_optional`（gitee/gitlab 各一） |
| 3 | `ContributorStructurePanel.vue` 表格未套横向滚动容器，命中全局 `table { min-width: 930px }` | 390px 下整页被撑到 **957px**，文档级横向滚动 | 按既有面板约定加 `.contributor-table-wrap { overflow-x: auto }`，去掉原媒体查询里的 `table{display:block}` 兜底 |

缺陷 1、2 都不会被既有测试发现：缺陷 1 只看 DOM 文本或接口状态都是“正常”，缺陷 2 只测 `get_platform_detail()` 也是“正常”。这正是本轮要求“截图必须逐张实际审阅”的原因。

## 4. 场景与实测结果

实际命令（工作目录 `build/acceptance/model-v2-20261013-01/round-02`）：

```powershell
node browser-acceptance.mjs          # exit 0
node probe-narrow-contributor.mjs    # exit 0（窄屏表内滚动复验）
python check_csv_columns.py          # 见 4.4
node export-html.mjs                 # exit 0（HTML 小节）
python check_html_section.py         # 见 4.5
```

### 4.1 有扩展时的面板（1440 与 390）

- 面板标题“贡献结构”+“可选扩展”标记，9 列表格 3 行；面板文本与逐格内容记录在 `browser-acceptance.json`。
- 首月（`2026-01`）次月留存为 **—**，`2026-02`/`2026-03` 为 100.0%；不是 0.0%。
- 窄屏 390：文档 `scrollWidth = clientWidth = 390`（**无整页横溢**），表格容器视口 336px、内容 930px，横向滚动留在表内；滚到底后仍读到 `66.7% | 100.0% | —`。

### 4.2 未生成扩展的运行（1440 与 390）

- 面板显示“**该运行没有生成贡献结构扩展**”，无表格、无“可选扩展”标记，不出现零值行。

### 4.3 快速切换

- 从 A 切到 B 再切回 A：`run-meta` 为 `run-20261013-contrib-01`，面板恢复 3 行数据，未出现旧响应串数据。

### 4.4 CSV 导出的 10 个 `contributor_structure_` 列

两次导出各 86 列 3 行，10 个贡献结构列均存在：

| 文件 | 首月 | 2/3 月 |
| --- | --- | --- |
| `A-run-01.csv` | `complete,3,3,2,1,0,0,0.666…,1,`（**留存为空单元格**） | 10 列全部有值，留存为 1 |
| `B-run-02.csv` | 10 列全部为空单元格 | 同 |

空单元格与真实零值分开：`known_bot_commit_count` 为 `0`（真实零），缺失扩展时整组为空而不是 `0`。

### 4.5 HTML 导出小节

`A-run-01.html` 含 1 处“贡献结构（可选扩展）”小节，表头与面板一致，首月留存渲染为 `—`；`B-run-02.html` 不含该小节（0 处）。

### 4.6 截图逐张审阅

| 截图 | 审阅结论 |
| --- | --- |
| `screenshots/A-wide-1440-full.png` | 面板与 9 列表格正常，首月留存显示“—”，其余 100.0% |
| `screenshots/A-narrow-390-full.png` | 390 宽整页无横溢（图像宽即 390），面板内表格可见前 3 列 |
| `screenshots/A-narrow-390-contributor-initial.png` | 表内初始视图：月份/提交/可辨识账号提交 |
| `screenshots/A-narrow-390-contributor-scrolled.png` | 表内滚到底：Bot 提交/Top-1/Top-3/次月留存，首月“—” |
| `screenshots/B-wide-1440-full.png` | 中性文案一行，无表格、无零值 |
| `screenshots/B-narrow-390-full.png` | 中性文案在窄屏正常换行，无横溢 |
| `screenshots/C-switch-back-A-wide-1440.png` | 切回后仍是有扩展运行的 3 行数据 |

控制台只有 13 条 `404 (Not Found)`，全部来自合成夹具未生成 `health.json` / `health-calibrated.json`（面板据此显示“暂无健康度结果”），`pageErrors` 0、`requestfailed` 0。

## 5. 自动验证（本轮新增）

- Python：`python -m pytest -q --basetemp=D:\bt-accept-full -p no:cacheprovider` → **1093 passed / 5 skipped / 0 failed**，exit 0（基线 1091 passed，新增 2 项路由测试）。
- 前端：`npm test` → **213 passed / 0 failed**，exit 0（基线 210，新增 3 项装载绑定回归）；`npm run build` → exit 0（保留既有 Vite 大 chunk 提示）。

## 6. 服务生命周期与限制

- 启动：`watch_server.ps1`（记录 pid/启动时间/命令行/前端 dist 路径），等待真实监听后写 `server-ready.json`；实测 `ready=true`，`GET /` 200。
- 停止：按记录的 pid 并核对启动时间一致后 `Stop-Process`；实测停止前后端口监听数 0，且**独占 bind 8766 成功**（端口已释放），无残留服务或 watcher 进程。
- **退出码 unknown**：两次正常停止后，watcher 的 `WaitForExit` 返回 true、`HasExited` 为 true，但 `Process.ExitCode` 为 `null`（`exit_code_readable=false`，记录在 `server-stop.json` / `server-exit.json`）。未从“进程消失”推断为 0。一次 `pwsh` 包装器被杀时甚至未写出退出记录（`server-exit.json` 缺失），该次同样记为 unknown。
- 首次启动失败保留：按 cwd 启动 `python -m project_health app` 报“本地前端构建资源不完整”（`app` 子命令把前端 dist 绑在 cwd 下），改用 `serve_workspace.py` 显式分离数据根与前端 dist 后成功；产品代码未改。
- 未覆盖：真实数据（无 v2 真实成果）、原生 EXE、MySQL 后端、导出文件的 Excel/WPS 实际打开效果、Edge 之外的浏览器。

## 7. 保护与边界

- 全部写入限于 `build/acceptance/model-v2-20261013-01/`（Git 忽略）：合成 workspace、截图、CSV/HTML 导出、脚本与日志。
- 未写入 `data/curated`，未读取或修改真实 `.env`、用户配置与旧 `dist` 包；验收 workspace 内不存在 `.env`，服务未加载任何平台凭据。
- 前端重建只覆盖已被忽略的 `frontend/dist/`，未清理或改写历史构建产物之外的内容。
