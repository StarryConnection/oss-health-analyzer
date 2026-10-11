# 运行比较契约

第二轮比较仍在集成中。当前已验证纯辅助读取生命周期，受保护 API、比较页面、导出及原生验收尚未由本文宣称完成。

`createComparisonLoader` 通过注入的 `loadSnapshot` 读取至多四个运行，每个加载批次最多同时读取两项。工作区、选择或月份窗口变化会取消旧批次并递增代次；即使底层请求迟到，旧响应也不能写回当前状态。离开比较视图须调用 `invalidate`，销毁时调用 `dispose`。单项失败保留其他成功项，仅失败项可重试。

快照包含 `schemaVersion/repositoryIdentity/repo/runId/startPeriod/endPeriod/summary/metrics/coverage/health/healthExplanation/calibratedHealth/calibratedExplanation`。必需成果缺失、身份或窗口不匹配时，该项失败；两套可选模型允许为 null。复用既有成果身份验证器，拒绝把同名仓库的其他实例或其他运行响应混入当前项。错误提示只返回固定文案、状态码和有界机器码。

前端测试 `comparisonLoader.test.mjs` 覆盖并发上限、乱序完成、单项 403/404、只重试失败项、取消和迟到响应、窗口变化、身份拒绝和销毁后的资源释放。真正 API 请求传递 AbortSignal、界面显示和模型可比性由后续集成验证。
