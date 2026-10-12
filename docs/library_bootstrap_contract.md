# 工作区及结果库启动读取

受保护的 `GET /api/v1/control/library` 同时返回可信工作区状态和严格读取的 v1/v2 运行清单。响应版本为 `schema_version: 1`，字段为 `workspace_status/items/platform_results_included/platform_limitations`；工作区身份沿用 `workspace_status.workspace.id`。会话、Host、Origin 和工作区路径检查与现有控制路由一致。

每次请求只调用一次 v1 清单读取和一次 v2 清单读取，不缓存验证结果。损坏成果仍使请求失败，刷新重新读取当前文件；原 `/control/runs` 和 `/control/workspace` 保持各自错误响应。匿名查询入口继续排除新平台成果，可选 MySQL 后端仍明确提示 v2 文件查询限制。

App 启动只发一个 `library` 请求，两条原有恢复流程共享同一 Promise。清单选择代次、偏好恢复代次和用户手动操作优先级保持原规则，失败后禁止使用未确认的工作区身份保存偏好。手动刷新仍使用已有清单接口，不自动联网。

全部 v1/v2 清单和比较详情读支持调用方取消信号。取消或超时不会把上游错误文本作为取消原因。严格全库读取使用既有 60 秒操作上限；详情仍使用普通读取上限。

验证：实际 HTTP 的 `test_control_library_bootstrap.py` 共 11 项通过，包括单次扫描、旧路由一致性、匿名/Host/Origin 拒绝、损坏摘要/指标/健康成果拒绝、刷新及路径保护。前端 API 定向 21 项通过，覆盖单次受保护启动请求、缺会话拒绝及 13 种清单/详情读取消。后续浏览器启动请求数量与同夹具性能测量单独记录；这些定向结果不证明大库界面性能。
