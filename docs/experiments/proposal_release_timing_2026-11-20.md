# Release 发布时间指标验收 · 2026-11-20

基线为 `d7ba254`。本轮在独立验收目录用新测试成果和前端构建核对修订稿的“最近发布时间”和“发布间隔”。仓库名称沿用合成夹具中的名称，发布记录和基期值是人工构造的数据。

## 计算与来源

- `days_since_latest_release` 取下月 UTC 月初到此前最近一次发布的时间差。`latest_release_interval_days` 取此前最近两次发布的时间差。两项单位为天，可含小数。预发行版按实际发布时间计入，草稿排除。GitHub、Gitee 读取 `published_at`，GitLab 使用 `released_at`。`release_count` 继续使用其原计数口径。[GitHub Release 字段](https://docs.github.com/en/rest/releases/releases?apiVersion=2022-11-28#list-releases) · [GitLab Release 字段](https://docs.gitlab.com/api/releases/#list-releases)
- GitHub 普通采集遍历可见 Release 页至末页，因此历史很长时可能比以前读取更多页，并可能触发原有页数上限。Gitee 和 GitLab 以各自的完整采集记录为前提。页续传或复用的 Release 不新增这项证据。采集时间、运行身份、分页状态和字节摘要用于链路内核对，证据范围是采集时可见的发布。隐藏或删除的记录、观察期间远端变化仍可能影响结果。
- 无来源、未到月末、无可见发布时间和只有一次发布分别保留相应的缺失语义。计算只用于已有月行。例如三月有指标行但没有新发布时，最近发布时间可沿用二月。两个新指标需主动选择，旧成果仍可读，原始缺失按已有评分口径标记。

## 实际验收

| 范围 | 结果及证据 |
| --- | --- |
| 自动化 | 覆盖分页乱序、跨月零点、缺日期、草稿、预发行版、旧成果、摘要不符、来源口径冲突和资料 ZIP 往返。首轮回归中一条旧成果夹具移除了 `source` 却留下新发布证据，修正后相关三条用例复验通过。后端完整复验 2036 通过、12 因平台条件跳过、2 条第三方弃用警告，前端 559 通过。 [后端完整回归](../../build/acceptance/rt20/backend-final2.log) · [旧成果专项复验](../../build/acceptance/rt20/legacy-fixture2.log) · [前端复验](../../build/acceptance/rt20/frontend-test-final.log) |
| 浏览器 | 在实际本地应用选取指标并计算。一月月末距最近发布 `11.5` 天，最近两次发布间隔 `26.5` 天。恰好在二月零点发布的版本从二月起使用。三个月间隔为 `26.5 → 17 → 17` 天。已保存本地快照，下载 HTML 并检查发布日期。旧成果显示原值未知并标记补零。主代理复核宽屏和 390 像素画面，页面横向宽度与视口一致。可选贡献结构接口因夹具缺该扩展返回预期的 404。浏览器无外部请求，验证进程和临时服务均退出 `0` 且端口已释放。 [单月截图](../../build/acceptance/rt20/browser4/batch-wide.png) · [窄屏趋势](../../build/acceptance/rt20/browser4/trend-mobile.png) · [未知状态截图](../../build/acceptance/rt20/browser4/unknown-mobile.png) · [导出 HTML](../../build/acceptance/rt20/browser4/trend-export.html) · [请求记录](../../build/acceptance/rt20/browser4/browser-log.json) · [退出记录](../../build/acceptance/rt20/browser4/exit.json) |
| MySQL | 临时 MySQL `8.4.11` 使用同一形态的合成输入，重复导入后，通过只读账号按月读到三个相同间隔值和对应日期，临时容器已删除，端口已释放。 [读回证据](../../build/acceptance/rt20/db/result.json) · [清理记录](../../build/acceptance/rt20/db/cleanup.json) |
| 桌面与研究 | 新原生 EXE、原生保存、真实平台采集、真实样本下的评分有效性和规模均待验。 |

浏览器实际加载本轮 Vite 产物 `index-DItOj6jf.js`（SHA-256 `12460a3bc271f2cd09a5868cf31e822b745a064b21e6b02769e16ca4cd39837d`）和 `index-CGAymPgz.css`（SHA-256 `9c079614126d34e1f11cc82ae0ce8e31d8d564f06ed3e9b86e33a170123ffd2b`）。构建完成，保留 Vite 体积警告。已有两份未提交计划及一份测试文件哈希与本轮开始时一致。[构建日志](../../build/acceptance/rt20/frontend-build2.log)
