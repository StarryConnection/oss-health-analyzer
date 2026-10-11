# 工作区查看偏好

查看偏好版本为1，由 `frontend/src/viewPreferences.js` 统一读取、归一化和写入。页面使用受保护工作区身份恢复查看位置；浏览器和原生重开验收分别记录在四轮实施状态中。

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

桌面WebView保持私密模式。`nativeViewPreferences.js`使用三个固定原生方法加载、保存和清除白名单偏好；浏览器继续使用上述localStorage键。WebView2通过[官方JavaScript WebView接口](https://learn.microsoft.com/en-us/microsoft-edge/webview2/reference/javascript/webview)确认原生环境，并等待偏好桥就绪；桥缺失或失败时不降级到浏览器存储并声称已持久化。原生写入与清除串行，迟到操作结果不会更新另一工作区或已卸载页面。

桌面文件固定为 `%LOCALAPPDATA%/ProjectHealthStudio/view-preferences/<workspace.id>.json`，使用启动前环境确定根目录。每次操作核验当前受保护工作区ID、窗口来源和重启状态；不接受任意路径。后端只允许完整v1七字段、JSON最多4096字符/16KiB，不持久化搜索里的凭据或本机路径；坏文件回默认，链接/reparse/hardlink拒绝，保存原子替换，失败保留旧目标。它不包含PAT、session、原始请求、成果或目录路径。

服务端2项隔离测试通过（首次受限执行中止记录保留，复验日志 `r1/root/workspace-id02.log`）；辅助模块8项新增测试及33项既有工作台测试通过（`r1/frontend/node-test.log`）。这些结果不代替页面恢复或原生重开验证。

页面先读取当前工作区身份与运行清单，再按完整稳定身份匹配唯一运行。成功读取详情后才用该运行的可用月份验证已保存范围；运行已删除、月份不合法或读取失败时保留当前可用选择，并显示原因。只读页面没有可信工作区ID时不恢复或保存偏好。

用户在启动读取期间手动导航、选择运行、调整月份、切换分类或输入搜索，会使旧恢复失效。当前请求仍可绑定可信工作区ID，按实际手动改过的字段保存，避免覆盖其他已存字段；取消、卸载或新一代读取拒绝迟到ID。从资料库打开运行时立即导航，迟到详情不会再次改变页面。

工作台提供“重置当前工作区视图偏好”。它只删除当前ID下的偏好，保留当前页面及数据；下次启动使用默认视图。重置后到下一次手动操作前不自动重建该存储项。生命周期及既有工作台定向测试41项通过，实际浏览器和新EXE重开仍待轮末验收。
