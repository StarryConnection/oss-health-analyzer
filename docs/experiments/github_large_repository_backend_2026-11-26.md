# 2026-11-26 GitHub 大仓后端复验

## 独立验证

从 `5ada558` 导出隔离源码，依次应用固定 SHA 分页、分段来源消费和证据生成变更。使用本机 Python 3.12、项目 `pytest.ini` 和独立短 `--basetemp`。旧源码的实际 GitHub 固定 SHA 请求可在空网络传输替身下复现 `invalid initial page request`。

| 验证 | 结果 |
| --- | --- |
| 分页回归 | 130 通过、2 跳过、1 失败。失败发生在既有用例创建硬链接时，系统返回 WinError 5。 |
| 分页、分段证据、采集、清洗、按月分区集成 | 263 通过、3 跳过、1 排除，退出 0。三个用例因系统不允许创建符号链接而跳过，硬链接用例按上轮结果排除。 |
| 原有覆盖、平台数据、导入和归档用例 | 83 通过、6 失败。相同六例在原 `5ada558` 基线重跑均因路径解析过程中 WinError 5 失败。 |
| Home Assistant 保存数据重放 | 清洗及复算 15 个月、25,371 条提交。保留 431 名贡献者和响应观察时间 `2026-11-25T05:43:54Z`。生成并核对 70 个 MySQL 入库文件。 |
| 正式采集 CLI 与旧入口 | 最终源码 64 项通过，退出 0。CLI 帮助已核对计划参数和每段页数语义。 |
| 正式采集 CLI 重放 | 以保存的 266 页响应替代网络传输，最终 CLI 退出 0。发布的 v2 运行按仓库身份存放，提交原文字节与参考结果一致。15 个月读回，核对 52 个 MySQL 入库文件，未采集的四类资源保持不可用。 |

测试输出保存在 `build/acceptance/lb26-review/` 下的 `pager-retry.log`、`integrated.log`、`compatibility.log`、`compatibility-baseline.log`、`cli-final.log` 和 `cli-replay-final.log`。Home Assistant 已存运行及最终 CLI 的回执分别为 `build/acceptance/lr/result.json` 和 `build/acceptance/ld/result.json`。源记录来自保存的公开响应和独立 Git 参考。本轮未发出 GitHub 请求，也未启动新的 MySQL 实例。

## 实现边界

- 固定 SHA 提交请求仍校验同源、仓库身份、原始查询参数及逐页 `Link`。整百页额外的、无续页空终页在固定 SHA 模式下可验证。当前分段运行失败后用新目录重试，尚无跨进程续传。
- 分段资料与独立 Git 参考逐条比对。贡献者资料的 `snapshot_at` 是末页响应时点。其余没有证据的资源保持部分或不可用覆盖。

计划及文件范围见 [GitHub 大仓采集后端推进计划](../plans/github_large_repository_backend_2026-11-26.md)。
