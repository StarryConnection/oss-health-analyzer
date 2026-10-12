# 显式复用完整资源的重试流程

任务重试默认重新采集。只有用户选择“复用已完整资源（保留旧快照）”或 CLI
指定 `--reuse-complete-resources`，新任务才绑定旧任务的 `job_id`。旧任务、旧
raw 文件及历史指标不改写；重试创建新的任务和运行。

```powershell
python -m project_health retry <job_id> --reuse-complete-resources --json
python -m project_health jobs run-next --json
```

CLI 仍要求在明确的项目工作区执行。此选项只能引用原任务记录的失败仓库，
不能传入任意 source 目录。平台、实例 ID、规范实例 URL、窗口和分页参数必须
与原任务一致；记录中的稳定仓库身份和 raw 目录也要匹配。缺失的源运行退回
重新采集，危险路径或被改写的任务身份在联网前拒绝。

受保护 `POST /api/v1/control/jobs/{job_id}/retry` 接受可选请求：

```json
{"reuse_complete_resources": true}
```

省略请求体、空对象或 `false` 均保留重新采集的旧行为。字段必须为布尔值，
其他字段拒绝；不能通过此接口提交路径、PAT 或更换实例。沿用会话及 Host /
Origin 校验和当前实例凭据门禁。

`GET /api/v1/control/jobs/{job_id}/resource-reuse` 仅检查本地资格证据。页面按
资源显示候选、旧运行、原快照时间及重新采集原因；返回
`network_checked=false`、`current_access=pending`。这份预览不证明当前权限、
远端分支或参数未变化，也不是免复核票据。执行时采集器仍重新请求仓库元数据、
检查当前访问和身份/参数，流式复核源文件后复制完整资源。不完整、损坏、无证明
或不匹配的资源从第一页重新采集；没有任何候选也可发起重试。

排队和执行保持原任务状态规则。GitHub 任务的取消回调进入采集器，并在元数据
请求前、资源及分页边界检查；已有复用哈希和复制过程保留逐块取消检查。
取消不把未完成资源写成完整，也不会修改原运行。已经发出的远端请求仍遵循其
既有超时边界。

界面按工作区 ID 和任务 ID 保存本次选择；工作区变化或组件卸载会中止未完成
的预览，迟到响应不能写入新工作区。复用来源通过独立版本的
[resource_provenance](resource_provenance.md) 保留到指标、双模型、受保护读取、
严格导入和导出。复用时间不替代原快照时间，不表示数据已更新。

2026-10-12 的隔离合成回归在 `r3/jobs-root04` 实际通过 194 项 Python 测试，
覆盖任务绑定、持久化篡改、当前元数据检查、完整空资源复用、新运行到双模型、
取消传递、匿名/Origin 拒绝、严格请求体、实际 CLI 及旧批次/任务/API。
`r3/integration-root01` 的前端实际入口为 193 项通过，生产构建成功。
证据根为 `build/acceptance/rounds-20261012-01a129b9/`；这些自动结果不代替
浏览器交互、新包原生保存或真实联网请求节省验收。
