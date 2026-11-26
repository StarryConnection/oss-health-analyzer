# 2026-11-26 GitHub 分段分析任务复验

从 `02fc9ed` 导出独立源码，依次应用方案和批次、分析命令、任务持久化变更。实现分别合入 `3ab4a12` 和 `3d231c9`。使用 Python 3.12、项目 `pytest.ini`、独立 `PYTHONPATH` 与短临时目录复验。

## 命令与中断恢复

在空工作区用 `analyze --segmented-commits-plan FILE --dry-run --json` 预检，再以 `--enqueue` 排队。工作区为 `build/acceptance/sj26`，响应来自已保存的 Home Assistant 公开页面。测试传输校验请求 URL，阻止命令从环境加载 GitHub 凭据。预检无数据写入，任务 JSON 的新增字段仅为计划摘要。

| 复验 | 结果 |
| --- | --- |
| 中断 | 在首个提交响应保存后，由受控子进程在第二页请求处退出 47。原任务保持运行状态，未发布最终原始运行。 |
| 恢复和重试 | `jobs run-next` 恢复旧任务为 `interrupted`。原计划文件移出后，`retry` 仍用快照内同一计划摘要建立新任务。新任务从首段开始，旧暂存目录保留。 |
| 结果复核 | 重放 266 页，25,371 条提交记录和原文摘要一致。15 个月指标和 52 个 MySQL 入库文件复核通过。任务完成为 `partial_failure`，其他四类资源保持未知，作业 CLI 按原规则退出 1。 |
| 真实补采准备 | 2025 年 7 月的独立参考已核对 1,173 条提交，分两段 586、587 条，新 `analyze` 预检通过。Python 与 curl 均无法解析 `api.github.com`，本轮未开始在线采集。 |

复验命令入口与结果在 `build/acceptance/sa26/check_segmented_job.py`、`home-jobs.log` 和 `build/acceptance/sj26/result.json`。MySQL 检查覆盖入库包准备和分层校验。当前真实覆盖台账为 15/20 仓。

## 回归与环境限制

- 集成回归 166 项通过。新增的符号链接和硬链接用例有 2 项按环境条件跳过。18 项既有 Windows 目录联接用例在 `02fc9ed` 基线及集成版本均因 `mklink /J` 返回拒绝访问而失败。
- 旧分页续传、资源复用、任务与月度投影回归 35 项通过、1 项环境跳过，4 项 HTTP 用例因同类阻塞排除。首次复跑的旧进程测试缺 `tests` 导入路径，补齐后通过。见 `build/acceptance/sa26/compatibility-retry.log`。
- 测试覆盖内容变化、重试、取消、匿名凭据旁路、旧任务状态和控制运行时对 files 后端的限制。现有 HTTP TestClient 在 Windows socketpair 初始化处阻塞，HTTP 路由验收待可用环境执行。
- 桌面包交付和真实 MySQL 实例读回在后续验收范围。[本轮计划](../plans/github_segmented_analysis_jobs_2026-11-26.md)
