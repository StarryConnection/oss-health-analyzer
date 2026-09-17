# Vue + ECharts 本地健康度分析看板

`frontend/` 是项目的本地只读可视化界面，使用 Vue 3、Vite 和 ECharts 构建单页分析看板。页面不读取本地 JSON 文件，也不访问 GitHub；所有数据都通过 FastAPI 的 `/api/v1` 查询接口获取。

## 运行方式

先在项目根目录启动 FastAPI：

```powershell
cd D:\作业\毕设\项目
$env:PYTHONPATH = "src"
python -m uvicorn project_health.api.main:app --host 127.0.0.1 --port 8000
```

再启动前端开发服务器：

```powershell
cd D:\作业\毕设\项目\frontend
npm install
npm run dev -- --host 127.0.0.1
```

打开 <http://127.0.0.1:5173>。Vite 会把 `/api` 请求代理到本地 FastAPI，默认 API 前缀为 `/api/v1`。

也可以使用：

```powershell
npm run build
npm run preview
```

## 页面能力

- 从 `/api/v1/runs` 读取完整运行列表，并自动选择第一条运行结果。
- 查看当前范围的健康度总分、等级、最新分数、趋势、Commit、PR 合并数、活跃贡献者峰值和 Contributor 快照数量。
- 查看健康度趋势、社区活跃度、协作度和响应度图表。
- 查看按月的指标和健康度明细。
- 通过月份式时间范围选择器选择开始月份和结束月份进行闭区间筛选；支持快捷范围、月份网格、前后翻页、键盘操作、取消和应用；不展示日视图，选择月份后直接按月生效，无匹配月份时显示空状态。
- 主题、运行结果、实验报告和标注评估报告统一使用 Fluent 下拉菜单；菜单支持当前项高亮、长列表滚动、点击外部关闭和键盘方向键选择。
- 使用 Fluent Design 风格的本地看板界面，支持浅色模式、黑夜模式和跟随系统三种主题；主题偏好只保存在浏览器本地。
- 健康度文件缺失或读取失败时，摘要、指标和明细仍可继续展示，并提供重试入口。

当前页面默认展示 `baseline-v1` 健康度结果，并在模型对比区域显示可用的 `calibrated-v1` 候选结果。健康度数据缺失时不会自动执行评分。

## 数据接口

页面使用以下只读接口：

```text
GET /api/v1/runs
GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/summary
GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/metrics
GET /api/v1/projects/{owner}/{repo}/runs/{run_id}/health
```

月份筛选参数为 `start_period=YYYY-MM` 和 `end_period=YYYY-MM`，两端均包含。页面不保存 Token、密码或其他敏感配置；`frontend/.env.example` 仅包含非敏感的 API 基础地址。

## 计划 12：实验报告整合

当前看板继续保持本地只读模式，并新增以下能力：

- 从 FastAPI 报告接口选择实验报告和人工标注评估报告；
- 在当前运行中同时查看 baseline-v1 与 calibrated-v1 的分数、等级、趋势和组件差异；
- 展示跨仓库实验排名、分数差异、数据覆盖和标注评估聚合摘要；
- 对 success、draft、failed 和暂无报告状态进行明确提示。

新增报告接口为 /api/v1/reports/experiments、/api/v1/reports/annotations 及其详情接口。报告面板只展示聚合字段，不展示标注理由、标注者姓名或原始数据。健康度接口可以通过 model=baseline-v1 或 model=calibrated-v1 选择模型；不传参数时仍使用 baseline-v1。

报告结果中的 provisional: true 表示它们是候选模型和初步实验材料，不能直接作为论文最终结论。前端不会自动计算、修改或生成任何报告文件。

## 目录职责

```text
frontend/
├── package.json       # npm 脚本和最小运行依赖
├── package-lock.json  # 已解析的依赖版本
├── vite.config.js     # Vue 插件和本地 API 代理
├── index.html         # 页面入口
├── .env.example       # 非敏感 API 地址示例
├── README.md          # 前端运行和接口说明
└── src/
    ├── main.js        # Vue 应用入口
    ├── App.vue        # 页面状态、筛选和看板布局
    ├── api.js         # FastAPI 请求封装和错误处理
    ├── components/
    │   ├── ChartPanel.vue      # ECharts 生命周期和空状态容器
    │   ├── ExperimentPanel.vue # 实验报告与标注报告展示
    │   └── FluentSelect.vue    # 统一的 Fluent 下拉菜单
    └── styles.css     # 看板视觉样式和响应式布局
```

`node_modules/`、`frontend/dist/` 和本地环境文件已加入 Git 忽略规则。当前前端面向本地开发和毕业设计演示，不包含登录、权限、公网部署或移动端专用适配。
