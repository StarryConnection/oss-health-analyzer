# 当前实施发现

## 计划 32 基线

- 默认 API 文件查询逻辑位于 `api/curated.py` 与 `api/reports.py`；报告详情已有公开投影，会递归隐藏 `reason`、`annotator`、路径、raw 和疑似秘密字段。
- API 的报告排序在文件后端按 `generated_at`、`report_id` 倒序；MySQL 查询需保持相同排序。
- `health.json` 与 `health-calibrated.json` 已由现有查询函数分别映射到 baseline-v1 和 calibrated-v1；数据库后端沿用相同时间筛选重算函数。
- 使用可选 Connector/Python 且延迟导入，避免默认文件模式增加依赖或要求 MySQL 可用。
- 数据库唯一身份采用大小写敏感标识，以避免默认 MySQL 排序规则把大小写不同的 run id 合并。
- curated 单运行在一个事务内写摘要、所有月份和现有 health 文件；聚合报告各自独立事务。指纹相同记为未变更，冲突只报告固定类别，不覆盖或删除。
- 报告只存现有 API 的脱敏详情与列表投影，不持久化标注报告的 item 明细、理由或标注者字段。
- MySQL 连接/SQL 错误对 API 和 CLI 使用通用信息；数据库不可用时数据 API 返回 503，`/health` 不探测数据库。

## 计划 32 实际验收结果

- Docker Engine 可连接，Docker Desktop WSL 数据发行版登记路径位于 `D:\Docker\wsl\DockerDesktopWSL\main`；D 盘约有 174.12 GB 可用空间。MySQL 容器使用固定镜像 `mysql:8.4.11`，服务已停止，named volume 保留。
- Connector/Python 9.7.0 仅安装到当前用户 Python 环境；`requirements.txt` 仍不包含该可选依赖。
- Schema 版本 1 初始化成功；15 个 curated 运行与 9 份有效聚合报告成功导入，后续重复导入均返回 unchanged。2 份历史实验 JSON 未通过当前报告 schema，按 invalid_source 独立隔离；文件后端也不会把它们列为有效报告。
- 对比 114 个文件/MySQL API 响应，所有状态码和 JSON 内容一致。覆盖运行列表、summary、metrics 全量和月份筛选、baseline/calibrated 健康度、实验/标注报告列表与详情。
- MySQL 停止后 `/health` 保持 200，数据端点返回安全 503。
- 对 curated/reports 254 个文件做 SHA-256 前后检查，内容和文件集合一致；没有修改 `.env` 或权威输入数据。
- 实际 API 对照发现查询层若干异常分支使用未定义的 `CuratedDataError`/`ReportDataError` 名称；现已改为引用现有 `curated`、`reports` 模块异常，并通过新增缺失资源与损坏存储数据测试覆盖。
- 全量验证：163 tests passed；compileall、CLI help、Compose 配置和 diff 检查通过。仅有 FastAPI/Starlette TestClient 依赖弃用警告，不影响结果。
- 包站点默认下载读取超时一次；将 pip 读取超时调至 120 秒后安装成功。首次定向测试因测试误用 helper 的签名失败一次，修正后 10 项定向测试通过。

本次是本机单服务/单容器开发验收，不代表生产、高可用或多机部署。功能已独立提交。
