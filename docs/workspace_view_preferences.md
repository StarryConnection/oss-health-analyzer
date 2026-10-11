# 工作区查看偏好

查看偏好版本为1，由 `frontend/src/viewPreferences.js` 统一读取、归一化和写入。它仅保存当前工作区的查看位置；页面恢复集成与浏览器/桌面验收分别记录在四轮实施状态中。

受保护的 `/control/workspace` 返回 `workspace.id`：`workspace-` 加64位小写十六进制。服务端对规范工作区根和查询后端做带版本的摘要；它跨重开稳定，同名不同根或不同查询后端隔离，响应不包含根路径。该值是偏好隔离标识，不是身份认证或文件读取许可。

存储键为 `project-health-dashboard-view-preferences:<workspace.id>`。白名单内容为：

| 字段 | 规则与默认 |
| --- | --- |
| `version`、`workspaceId` | 版本1及受保护响应的工作区ID；不匹配时整体回默认 |
| `runIdentity` | 复用既有v1/v2稳定运行身份；默认空。只能作为候选，须在最新受保护清单中匹配 |
| `periodRange` | `startPeriod`、`endPeriod` 同为空，或合法且有序的 `YYYY-MM`；须再核对该运行的可用月份 |
| `view` | `dashboard`、`analysis`、`workspace`、`guide`；默认看板 |
| `tab` | `tasks`、`data`、`diagnostics`；默认任务 |
| `search` | 最多120字符纯文本；凭据样式、URL和长不透明值不保存，默认空 |

JSON总长度最多4096字符。未知字段不序列化；不保存路径、PAT、session或原始请求。非法字段各自回默认，坏JSON、旧版本、工作区不匹配和超大存储整体回默认。存储被禁用、读写/删除失败不会阻止成果加载；写入或删除返回布尔结果。此版本不迁移未知旧结构。

服务端2项隔离测试通过（首次受限执行中止记录保留，复验日志 `r1/root/workspace-id02.log`）；辅助模块8项新增测试及33项既有工作台测试通过（`r1/frontend/node-test.log`）。这些结果不代替页面恢复或原生重开验证。
