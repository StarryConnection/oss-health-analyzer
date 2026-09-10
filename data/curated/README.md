# 分析结果数据

存放面向健康度分析和 Web 展示的结果数据。该目录的真实数据默认不提交到 Git，必要时只保留可复现的小型测试样例。

每次指标运行的结果目录通常包含：

```text
data/curated/<owner>__<repo>/<run-id>/
├── summary.json       # 月度指标总计和 Contributor 快照
├── metrics.jsonl      # 连续月份的活跃度指标
└── health.json        # baseline-v1 健康度、等级和趋势
```

FastAPI 只读接口从这些文件读取数据。`health.json` 由健康度 CLI 预先生成，API 不在请求期间执行计算或写入结果。
