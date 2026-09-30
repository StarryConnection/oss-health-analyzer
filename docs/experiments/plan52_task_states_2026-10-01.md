# Plan52 本地任务四态页面验收

- 日期：2026-10-01（Asia/Shanghai）
- 验收代码 HEAD：`2508a5f`
- 范围：通过当前生产 Vue 页面验证本地任务 `queued`、`running`、`cancelled`、`interrupted` 的真实流转、重启恢复、刷新呈现和窄屏布局。
- 结论：本项通过。该记录只覆盖 Plan52 任务状态页面，不代表 Plan52、Plan55 或整个阶段二的其余验收项全部完成。

## 执行方式与隔离边界

- 本轮使用唯一 QA 根 `data/reports/_stage2-2026-10-01-plan52/run-20261001-02f1ae-plan52final/`。`git check-ignore` 确认该根被忽略规则覆盖；其中无 `.env` 文件。job JSON、进程记录、页面证据和 Chrome 独立 profile 均留在该根。
- 页面由当前前端生产构建 `frontend/dist` 提供，浏览器打开 `http://127.0.0.1:18879/`；后端使用真实本地 app、JobStore 和 `SerialJobRunner`。没有用前端 mock、静态 seed 或手工改写状态来代替任务流。
- 合成 GitHub API fixture 仅监听 `127.0.0.1:18878`，复用 `scripts/serve_offline_github.py` 的合成数据，并通过可控 commits 响应闸门暂停执行。浏览器自动化复用仓库已有 `plan54_cdp.mjs`，本轮驱动脚本 `data/reports/_stage2-2026-10-01-plan52/run-20261001-02f1ae-plan52final/qa_run.mjs` 将验证目标固定为本地页面和自有 CDP `127.0.0.1:19352`；没有修改共享 harness。
- app、fixture、Chrome 与浏览器 profile 均为本轮独立实例。没有读取真实 `.env`、真实 token、私人标注或用户数据；没有访问 GitHub、外网、Docker 或数据库。恢复阶段的 app 明确报告 `credential_configured=false`。
- 可复现入口：从仓库根运行 `node data/reports/_stage2-2026-10-01-plan52/run-20261001-02f1ae-plan52final/qa_run.mjs`。脚本与原始证据均保留在忽略目录，禁止将其中的进程临时凭据复制到文档或命令输出。

## 本轮任务与真实状态流

以本轮 fresh QA 根中的四个 `job_id` 关联页面交互、落盘记录和状态转换：

| 任务 | UI / runner 状态流 | 页面证据 |
| --- | --- | --- |
| `job-20260930t175718507149z-600b02cd` | 页面显示 `running`；点击取消后显示取消请求；runner 到达安全边界后落盘为 `cancelled` | [running](../assets/acceptance/plan52-running-2026-10-01.png)、[cancel 请求中](../assets/acceptance/plan52-running-cancel-requested-2026-10-01.png)、[取消完成](../assets/acceptance/plan52-cancelled-2026-10-01.png) |
| `job-20260930t175719683593z-a864f4e4` | 页面显示 `queued`；通过 UI 取消后落盘为 `cancelled` | [排队中](../assets/acceptance/plan52-queued-2026-10-01.png)、[取消排队任务](../assets/acceptance/plan52-cancelled-queued-2026-10-01.png) |
| `job-20260930t175722418717z-66fc0b6f` | 真实 runner 执行为 `running` 时停止本轮 app；新 app 启动 recovery 将遗留状态落盘为 `interrupted`；页面完整刷新后显示“已中断” | [重启恢复后](../assets/acceptance/plan52-interrupted-2026-10-01.png)、[移动视口](../assets/acceptance/plan52-interrupted-mobile-390x844-2026-10-01.png) |
| `job-20260930t175723237461z-9966e148` | 创建为 `queued`；重启前后均保持 `queued`，刷新后仍在任务列表显示“已排队” | [重启恢复后同屏状态](../assets/acceptance/plan52-interrupted-2026-10-01.png)、[移动视口](../assets/acceptance/plan52-interrupted-mobile-390x844-2026-10-01.png) |

四个状态均由真实 API 创建、实际 runner 执行或取消，并在本轮隔离根中的 job JSON 中确认：前两个任务为 `cancelled`，第三个为 `interrupted`，第四个为 `queued`。没有用旧 run 的状态文本代替本轮 job ID 证据。

## 重启、刷新与 fixture 计数

- preflight 前 fixture 的 `fixture/studio-demo` 与 `fixture/unavailable` 五类资源计数均为 `0`；`preflightMadeNoSourceRequests=true`，预检没有请求采集数据。
- 浏览器实际创建四个任务并发起两次 UI 取消请求。运行任务访问本地合成 fixture；在第二次受控 commits 请求等待期间停止本轮 app，再以无凭据配置启动新 app。新 app 执行启动恢复后，完整页面重新读取任务：interrupted 任务显示“已中断”，queued 任务显示“已排队”。
- 恢复记录为 `runnerActive=false`、`credentialConfigured=false`、`fixtureCountsUnchanged=true`。新 app 启动后没有启动 worker、领取排队任务或向 fixture 发出额外资源请求。
- fixture 的重启前与恢复后的计数一致：`fixture/studio-demo` 为 commits `2`、issues `1`、pull requests `1`、contributors `1`、releases `1`；`fixture/unavailable` 五类均为 `0`。闸门记录 `entered=2`、`waiting=1`、`released=1`、`timed_out=0`；等待中的合成请求故意保留，以使重启时任务仍处于 running。

## 浏览器与布局结果

- 页面 console errors：`0`；runtime exceptions：`0`；log errors：`0`；network failures：`0`。
- 浏览器外网请求：`0`；非本轮 app 的其它 loopback 请求：`0`；fixture 没有被浏览器直接访问。
- app API 请求统计：GET `/api/v1/runs` `2`；GET 三种报告端点（experiments、annotations、hive）各 `2`；GET `/api/v1/control/jobs` `22`；GET `/api/v1/control/capabilities` `7`；POST preflight `4`；POST 创建 job `4`；两个取消端点各 `1`。这些请求均返回 `2xx`，其中创建 job 返回 `201`。
- 移动验收视口为 `390×844`；浏览器测得 `documentWidth=390`、`bodyWidth=390`，没有横向溢出。
- 七张归档截图均由 `scenario.json` 对应的原始 PNG 复制并重新计算 SHA-256，哈希完全一致：

| 页面证据 | SHA-256 |
| --- | --- |
| [running](../assets/acceptance/plan52-running-2026-10-01.png) | `4b2a069053c69e1951fd43530facafd2808e991581d3d508e214706f3d55de0a` |
| [queued](../assets/acceptance/plan52-queued-2026-10-01.png) | `b85fb63d603f90516f7074b8ff58626952bdf1a8e27aa7133a33f908f6c676d5` |
| [queued cancelled](../assets/acceptance/plan52-cancelled-queued-2026-10-01.png) | `29eed14442a9b4dec19eee24023fa7465083f81b1c48886d3a56417b793c3a77` |
| [running cancellation requested](../assets/acceptance/plan52-running-cancel-requested-2026-10-01.png) | `76b2cdced96cae659e87ca25a2932544bfaa9f6abb9a58f72c3cc978c363672d` |
| [running cancelled](../assets/acceptance/plan52-cancelled-2026-10-01.png) | `05afa7717786226cf1f669e1f3bb7f1c396a7c66c58b85b1dc9c42e32e8cf4a8` |
| [interrupted after refresh](../assets/acceptance/plan52-interrupted-2026-10-01.png) | `d5c287b0843cfe344929ae2ed43d5faf29593242be65f8878fb5307b6f7ec16c` |
| [interrupted at 390×844](../assets/acceptance/plan52-interrupted-mobile-390x844-2026-10-01.png) | `79381a68cec73087cbe490ba7155993695284102c5228a33f07c7085ea8baaa0` |

## 清理与交付边界

- 原始 `scenario.json` 记录本轮初始 app PID `34424`、重启 app PID `31284`、Chrome PID `28316`、fixture PID `33232` 均已退出。其 cleanup 字段对端口 `18878`、`18879`、`19352` 均记录 `Free=true`。
- 清理后又对 `127.0.0.1:18878`、`:18879`、`:19352` 分别执行带 `ExclusiveAddressUse=true` 的独占 TCP bind，三项均成功，随后立即关闭探测 socket。用户正在使用的 `:8766` 不在本轮操作范围。
- QA 根、job 记录与 Chrome profile 保留用于复核，没有后台 helper 留存。本轮不改业务源码；新增可交付内容限于本验收记录和 `docs/assets/acceptance/plan52-*.png` 七张合成页面截图。
