# 人工健康度标注说明

本文件统一说明项目背景、标注依据、如何填写 `模板/health-v1-2025.csv`，以及填写前如何查看指标和健康度证据。标注者只需要阅读这一份文件。
## 目录整理约定

`data/annotations` 按用途分为以下目录：

```text
data/annotations/
├── README.md                         # 通用标注说明
├── 模板/                             # 空白模板，不含人工判断
│   └── health-v1-2025.csv
├── 人工标注/                         # 源标注文件备份
│   ├── health-v1-2025.csv            # 标注者 1
│   ├── health-v1-2025（标注者2）.csv  # 标注者 2
│   ├── health-v1-2025-annotator-3.csv
│   └── health-v1-2025-annotator-4.csv
├── 工作文件/                         # 合并文件和临时分析输入
└── 说明/                             # 特定标注者的补充说明
    └── 第四位标注者说明.md
```

`人工标注` 中的 CSV 作为源文件，只读保留，不覆盖、不移动。`工作文件` 中的合并 CSV 只是评估输入，不作为单个标注者的原始备份。所有 CSV 和评估报告均由 Git 忽略。

当前首轮实验共有：

- 5 个仓库；
- 每个仓库 2025 年 1 月至 12 月共 12 个月；
- 总计 60 条 `repository-month` 标注记录。

当前 `模板/health-v1-2025.csv` 是空白模板，不包含真实人工判断。已经完成的标注文件位于 `人工标注/`，请勿把源文件当作空白模板继续修改。

## 项目背景和标注对象

项目名称：

> 基于大数据的开源软件项目活跃度分析与健康度趋势评估系统设计与实现

项目通过采集开源软件项目的 Commit、Issue、Pull Request、Contributor 和 Release 等历史数据，分析项目开发活动是否持续、社区是否有多人参与和协作、Issue/PR 是否得到及时处理，以及项目健康度在不同月份如何变化。

本次人工标注的目的是：请人工根据每月数据判断项目健康度，再与系统模型结果进行比较。人工标注不是给 GitHub 仓库打星，也不是评价代码质量、商业价值或个人贡献。

一条标注记录表示：

```text
一个仓库 + 一个自然月份 = 一个整体健康度判断
```

本轮实验固定使用 5 个仓库、2025 年 12 个月，共 60 条 `repository-month` 样本：

| 仓库 | GitHub 地址 | CSV 中的 `repo` |
| --- | --- | --- |
| Flask | [https://github.com/pallets/flask](https://github.com/pallets/flask) | `pallets/flask` |
| FastAPI | [https://github.com/fastapi/fastapi](https://github.com/fastapi/fastapi) | `fastapi/fastapi` |
| Requests | [https://github.com/psf/requests](https://github.com/psf/requests) | `psf/requests` |
| Django | [https://github.com/django/django](https://github.com/django/django) | `django/django` |
| pandas | [https://github.com/pandas-dev/pandas](https://github.com/pandas-dev/pandas) | `pandas-dev/pandas` |

实验时间范围为 2025 年全年：

```text
[2025-01-01 00:00:00 UTC, 2026-01-01 00:00:00 UTC)
```

`period` 为 `2025-01` 到 `2025-12`。CSV 中的 `repo` 和 `period` 已经生成好，不要修改、删除或重新排序。

## 判断健康度时需要观察的内容

人工判断需要综合三个主要维度，不是只看一个数字，也不是给三个维度分别填写等级。

### 1. 活跃度

主要查看：

- `commit_count`：该月 Commit 数量；
- `issue_opened_count`：该月新建 Issue 数量；
- `pr_opened_count`：该月新建 Pull Request 数量；
- `release_count`：该月 Release 数量。

它反映项目是否持续开发。Commit 很多通常说明开发活动较强，但不能单独证明项目整体健康。

### 2. 协作度

主要查看：

- `active_contributor_count`：该月 Commit、Issue、PR 作者去重后的数量；
- `pr_closed_count`：关闭的 PR 数量；
- `pr_merged_count`：合并的 PR 数量；
- `pr_merge_rate`：关闭 PR 中被合并的比例；
- Issue 和 PR 是否持续产生和处理。

它反映是否有多人参与、代码协作是否有效。贡献者越多不一定绝对越好，还要结合 PR 是否真正关闭和合并。

### 3. 响应度

主要查看：

- `issue_closed_median_days`：Issue 关闭时长中位数；
- `pr_merged_median_days`：PR 合并时长中位数；
- `issue_closed_duration_sample_count`：Issue 关闭时长样本数；
- `pr_merged_duration_sample_count`：PR 合并时长样本数。

通常处理时长越短，响应越及时。字段为 `null` 表示该月没有足够样本计算，不等于响应度为 0 分，也不应直接判为风险。

### 4. 趋势和特殊情况

建议同时查看前后月份：

- 单月下降，但前后月份正常：可能是短期波动；
- 连续多月下降：需要重点考虑 `warning` 或 `risk`；
- Commit 较多，但 PR 长期不合并：不能只按高活跃判断；
- Release 较少，但其他活动正常：不能只因为发布少就判为风险；
- 指标过少、关键数据缺失或互相矛盾：可以使用 `unknown`。

### 5. 健康等级参考

先观察活跃度、协作度和响应度，再填写一个综合等级：

| `expert_level` | 什么时候可以选择 |
| --- | --- |
| `healthy` | 活跃度持续，贡献者和 Issue/PR 协作较充足，响应正常或较快，没有明显连续恶化。 |
| `stable` | 项目保持正常维护，三个维度大体正常，但表现可能只是中等，没有持续性风险。 |
| `warning` | 一个维度明显偏弱，或多个维度出现中等问题，例如活动下降、贡献者减少、PR 合并率低或处理变慢，但仍有维护迹象。 |
| `risk` | 多个维度长期偏弱，连续低活跃、几乎没有协作或响应严重迟缓，项目存在明显维护风险。 |
| `unknown` | 查看现有材料后仍无法可靠判断，例如有效事件太少、关键数据缺失或证据互相矛盾。 |

这是一套判断参考，不是机械阈值。最终填写的是一个总等级：

```text
活跃度 + 协作度 + 响应度 + 趋势情况 → 一个 expert_level
```

不要只看 Commit 数量，不要把 Release 少直接判为 `risk`，也不要把模型等级直接抄为人工等级。

## 一、推荐的标注流程

### 1. 准备模板

在项目根目录 `D:\作业\毕设\项目` 中执行：

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.annotation_cli prepare `
  --experiment-report data/reports/experiments/health-v1-2025-final.json `
  --output-file data/annotations/模板/health-v1-2025.csv
```

如果模板已经存在，命令会拒绝覆盖。这样可以避免误删已经填写的内容。

### 2. 每位标注者独立填写一份

多人标注时，建议先复制空白模板，每个人使用自己的副本独立判断。例如：

```text
health-v1-2025-annotator-a.csv
health-v1-2025-annotator-b.csv
health-v1-2025-annotator-c.csv
```

每位标注者都建议填写完整的 60 行，不要先看其他人的等级，避免互相影响。

系统最终评估时需要把多人的记录合并到一个 CSV 中：

- 表头只保留一行；
- 每个人的记录追加到表头下面；
- `annotator` 必须使用不同且稳定的标识，例如 `A`、`B`、`C`；
- 同一个 `repo + period + annotator` 只能出现一次；
- 当前项目没有单独的自动合并命令，可以使用 Excel、WPS、LibreOffice 或文本编辑器合并。

只有一位标注者时，可以直接填写 `health-v1-2025.csv` 并进行评估，系统仍然可以运行；但论文中缺少多人之间的一致性证据。建议至少 2 人，条件允许时使用 3 人。

### 3. 查看证据后再填写

每一行先确认 `repo` 和 `period`，再按本文“查看指标和健康度”部分打开对应数据，最后填写人工判断。不要只复制模型给出的等级；人工标注的作用正是作为独立参照，用来比较模型表现。

### 4. 填写完成后运行评估

```powershell
$env:PYTHONPATH = "src"
python -m project_health.analytics.annotation_cli evaluate `
  --experiment-report data/reports/experiments/health-v1-2025-final.json `
  --annotations data/annotations/人工标注/health-v1-2025.csv `
  --curated-root data/curated `
  --output-file data/reports/annotations/health-v1-2025.json
```

评估报告已经存在时会拒绝覆盖，请更换输出文件名，例如 `health-v1-2025-review-2.json`。

## 二、CSV 每一列怎么填

表头必须严格保持下面 6 列，不能改名、调换顺序或增加列：

```text
repo,period,expert_level,confidence,reason,annotator
```

| 列名 | 是否必填 | 应填写什么 | 示例 |
| --- | --- | --- | --- |
| `repo` | 模板已填写，不要修改 | 仓库标识，必须使用模板中的 `owner/name` | `pallets/flask` |
| `period` | 模板已填写，不要修改 | 月份，格式为 `YYYY-MM`，当前范围是 `2025-01` 到 `2025-12` | `2025-03` |
| `expert_level` | 已完成标注时必填 | 你对该仓库该月份的健康度判断 | `stable` |
| `confidence` | 已完成标注时必填 | 对本次等级判断的信心，填写 0 到 1 之间的小数 | `0.80` |
| `reason` | 可选，但建议填写 | 支撑判断的简短原因，写指标和现象，不要写无关内容 | `PR 合并持续，响应时长较短` |
| `annotator` | 已完成标注时必填 | 标注者稳定且不重复的标识 | `A` |

### 空白如何处理

- `expert_level` 为空：表示这行还没有完成标注；不是 `unknown`。
- `confidence` 为空：表示这行还没有完成标注；如果填写了等级，就必须补上置信度。
- `reason` 可以为空，但建议对 `healthy`、`stable`、`warning`、`risk` 写一句依据。
- `annotator` 为空：只有整行尚未标注时才允许；已填写等级的行必须填写。
- 不要删除未完成的行，也不要把未完成行随意改成 `unknown`。

一个已完成的示例：

```csv
pallets/flask,2025-03,stable,0.80,PR 合并持续，响应时长较短,A
```

一个明确表示“信息不足”的示例：

```csv
pallets/flask,2025-04,unknown,0.40,该月有效事件太少，无法可靠判断,A
```

注意：`unknown` 是人工明确做出的“未知”判断；整行留空才是“待标注”。

## 三、标注前查看指标和健康度

本节给出填写时查阅数据和健康度结果的具体方法。

### 1. 对应仓库链接

| 仓库 | GitHub 地址 | CSV 中的 `repo` |
| --- | --- | --- |
| Flask | [https://github.com/pallets/flask](https://github.com/pallets/flask) | `pallets/flask` |
| FastAPI | [https://github.com/fastapi/fastapi](https://github.com/fastapi/fastapi) | `fastapi/fastapi` |
| Requests | [https://github.com/psf/requests](https://github.com/psf/requests) | `psf/requests` |
| Django | [https://github.com/django/django](https://github.com/django/django) | `django/django` |
| pandas | [https://github.com/pandas-dev/pandas](https://github.com/pandas-dev/pandas) | `pandas-dev/pandas` |

本次只标注 2025 年 1 月至 12 月。GitHub 网页默认显示当前状态，历史月份判断应以本地指标为主，GitHub 页面用于了解项目背景和辅助确认。

### 2. 指标解释

| 判断维度 | 重点指标 | 含义 |
| --- | --- | --- |
| 活跃度 | `commit_count`、`issue_opened_count`、`pr_opened_count`、`release_count` | 该月是否持续开发、提出问题和提交代码。 |
| 协作度 | `active_contributor_count`、`pr_closed_count`、`pr_merged_count`、`pr_merge_rate` | 是否有多人参与，PR 是否被处理和合并。 |
| 响应度 | `issue_closed_median_days`、`pr_merged_median_days` | Issue 关闭和 PR 合并的典型耗时，通常越短表示响应越及时。 |
| 数据充分性 | 两个 `*_duration_sample_count`、各字段是否为 `null` | 判断该月是否有足够数据；`null` 不等于 0 分。 |

三个维度只用于形成一个综合等级，不需要分别填写三个等级。建议同时看前后月份，区分短期波动和持续变化。Commit 多不一定代表协作和响应都好，Release 少也不能单独判为风险。

### 3. 查看月度指标

文件位置：

```text
data/curated/<owner>__<repo>/<run-id>/metrics.jsonl
```

其中 `<run-id>` 使用实验报告中该仓库的 `source_run_id`，`<owner>__<repo>` 是仓库目录名，例如 `pallets/flask` 对应 `pallets__flask`。

PowerShell 查看某个月：

```powershell
$metrics = Get-Content 'data/curated/<owner>__<repo>/<run-id>/metrics.jsonl' |
  ForEach-Object { $_ | ConvertFrom-Json }
$metrics | Where-Object period -eq '2025-03' | Format-List
```

填写前重点看：Commit、Issue/PR 数量、PR 合并率、活跃贡献者数、Issue 关闭时长和 PR 合并时长。`null` 表示该月没有足够样本，不等于 0 分。

### 4. 查看模型健康度

默认模型文件：

```text
data/curated/<owner>__<repo>/<run-id>/health.json
```

候选模型文件：

```text
data/curated/<owner>__<repo>/<run-id>/health-calibrated.json
```

PowerShell 查看某个月的模型结果：

```powershell
$health = Get-Content 'data/curated/<owner>__<repo>/<run-id>/health.json' -Raw | ConvertFrom-Json
$health.periods | Where-Object period -eq '2025-03' | Format-List
```

重点查看 `periods[].score`、`periods[].level` 和 `periods[].components`。模型结果只是辅助对照，不能直接复制到 `expert_level`；人工标签应先根据指标独立判断。

### 5. 通过本地 API 查看

启动 API：

```powershell
$env:PYTHONPATH = "src"
python -m uvicorn project_health.api.main:app --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000/docs`，或将 `<run-id>` 替换为实际运行 ID 后访问：

```text
http://127.0.0.1:8000/api/v1/projects/pallets/flask/runs/<run-id>/metrics?start_period=2025-03&end_period=2025-03
http://127.0.0.1:8000/api/v1/projects/pallets/flask/runs/<run-id>/health?start_period=2025-03&end_period=2025-03
```

API 的健康度接口默认读取 `health.json`，即 `baseline-v1`。候选模型请直接查看 `health-calibrated.json`。

### 6. 综合选择健康等级

填写 `expert_level` 时，只选择一个最终等级：

| 等级 | 简单判断标准 |
| --- | --- |
| `healthy` | 活跃度、协作度、响应度整体良好，并且没有明显连续恶化。 |
| `stable` | 项目正常维护，表现可能只是中等，但没有持续性风险。 |
| `warning` | 一个维度明显偏弱，或多个维度出现问题，但仍有维护迹象。 |
| `risk` | 多个维度长期偏弱，项目接近停滞或存在明显维护风险。 |
| `unknown` | 数据太少、缺失或互相矛盾，无法可靠判断。 |

推荐在 `reason` 中按“活跃度、协作度、响应度、结论”写一句到三句依据。例如：

```text
活跃度正常；有多个贡献者且 PR 持续合并；Issue 响应较快；综合判断为 stable。
```

## 四、多人标注与多数投票

多人填写后，评估器按照 `repo + period` 分组：

1. 统计该仓库该月份所有已完成标注的等级；
2. 票数最多的等级作为共识；
3. 最高票并列时，共识为 `unknown`；
4. `confidence` 只记录标注者信心，不参与加权投票；
5. 未填写的行不参与投票；
6. `unknown` 可以参与投票，但不会进入准确率、F1 和混淆矩阵。

例如：

```text
A: stable
B: stable
C: warning
共识: stable
```

```text
A: stable
B: warning
共识: unknown（最高票并列）
```

因此，多人标注不是程序运行的硬性条件，但对毕业论文更有说服力。推荐安排 2–3 位标注者，并在 `annotator` 中使用固定代号，不要填写身份证号、手机号等个人敏感信息。

## 五、如何判断标注是否完成

评估报告位于：

```text
data/reports/annotations/health-v1-2025.json
```

报告状态含义：

- `status: draft`：输入结构正确，但仍有空白、`unknown` 或健康等级覆盖不足；可以继续补标；
- `status: success`：60 条样本都有非 `unknown` 共识，且至少覆盖 3 个健康等级；达到当前计划规定的正式模型比较门槛；
- `usable_for_calibration: false`：不能把当前报告当作正式模型校准依据；
- `usable_for_calibration: true`：达到当前样本门槛，但结果仍会保留 `provisional: true`，不等于论文最终模型已经确定。

可以用 PowerShell 快速查看：

```powershell
$result = Get-Content 'data/reports/annotations/health-v1-2025.json' -Raw | ConvertFrom-Json
$result.status
$result.usable_for_calibration
$result.coverage
$result.agreement
```

评估报告不会保存 `reason` 和 `annotator` 的原文，只保留聚合统计和每个仓库月份的等级摘要。原始标注 CSV 请妥善保存，不要提交到 Git。

## 六、提交前检查清单

- [ ] `repo` 和 `period` 没有被修改；
- [ ] 已完成行的 `expert_level` 只使用 5 个允许值；
- [ ] 已完成行的 `confidence` 在 `0` 到 `1` 之间；
- [ ] 已完成行填写了 `annotator`；
- [ ] 空白行确实代表待标注，不是误漏填；
- [ ] `unknown` 只在确实无法判断时使用；
- [ ] 多人合并后表头只有一行；
- [ ] 没有重复的 `repo + period + annotator`；
- [ ] 没有把 Token、密码、手机号或其他隐私写入 `reason`；
- [ ] 没有修改 `config/health_models.json`；
- [ ] 没有修改 `data/curated` 下的指标和健康度结果；
- [ ] 评估报告状态和覆盖率已检查；
- [ ] `data/annotations/**/*.csv` 和 `data/reports/annotations/*.json` 仍被 Git 忽略。

如果只是先熟悉流程，可以只填写 1–2 行进行试运行；但这只能生成 `draft` 报告，不能作为正式模型比较结果。第四位标注者的专项说明位于 `说明/第四位标注者说明.md`。
