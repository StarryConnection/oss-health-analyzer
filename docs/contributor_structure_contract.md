# R4-04 作者贡献集中度计算契约

本模块只提供离线纯计算，不改动标准化器、13 项核心指标或历史健康度模型。它按单仓库、单运行、单 UTC 月计算已辨识非机器人作者提交的 Top-1/Top-3 集中度。输出是可核验的计数和覆盖边界，不含作者个人 ID、login、姓名或邮箱。

## 输入

公开函数为 `calculate_contribution_concentration(scope, month, commits, resource_status, *, invalid_count=0, window_status="unknown")`。纯函数不读取磁盘、网络、凭据、当前配置或环境变量，也不修改输入。

`scope` 为一次已验证提交资源的绑定信息：

```json
{
  "platform": "github",
  "instance_url": "https://github.com",
  "repo": "owner/project",
  "source_run_id": "run-id"
}
```

v1 只接受既有 GitHub.com 来源。v2 必须额外包含平台工具验证的完整 `repository_identity`，字段为 `platform`、`instance_url`、`remote_id`、`path`、`visibility`、`repository_id`；其平台、实例和路径必须与 `scope` 一致。规范实例 URL 必须与 `normalize_instance_url` 的结果完全相同。旧成果不会通过 repo 名称推断 v2 身份。

`source_run_id` 使用 curated 导入的安全规则：ASCII 字母或数字开头，总长 1–128，只允许 ASCII 字母、数字、下划线、点和连字符，并拒绝任何包含 `..` 的值。

每条 `commits` 是 normalizer 产出的规范 commit 行，必须与所选 `repo`、`source_run_id` 和版本一致；`resource` 必须是 `commit`，`record_id` 在输入中唯一，`event_time` 必须带时区且换算到 UTC 后属于所选月份。当前 normalizer 的行使用 `schema_version`、`resource`、`repo`、`source_run_id` 等字段，不重复携带仓库身份对象；v2 的六字段身份由已验证的 `scope.repository_identity` 绑定。若行额外带有 `repository_identity`、`repository_id`、`platform`、`instance_url`、`remote_id`、`path` 或 `visibility`，每个已提供字段都必须与该 scope 身份一致。这样能拒绝显式混入其他身份的行，同时不要求 normalizer 尚未产出的字段。重复记录、跨运行行、跨月行和错误资源会拒绝。`month` 使用 `YYYY-MM`。

完整性参数彼此独立：

| 参数 | 可用值 | 含义 |
| --- | --- | --- |
| `resource_status` | `complete`、`incomplete`、`unavailable`、`missing` | 已核验的月度 commits 资源状态。缺少成果用 `missing`，不能用空列表冒充完整空月。 |
| `invalid_count` | 非负整数，默认 `0` | 该 commits 资源被 normalizer 判为无效的记录数。 |
| `window_status` | `full`、`partial`、`unknown`，默认 `unknown` | 调用方对 UTC 整月窗口的核验结果。没有明确证据时保持 unknown。 |

只有 `resource_status=complete`、`invalid_count=0` 且 `window_status=full` 时，集中度比例才可用。其他状态仍返回明确的观察计数，但比例为 null，并给出固定原因。函数不会因 `commits=[]` 自动推断完整空月。

## 作者和机器人身份规则

normalizer 共用字段包含 `actor_login` 和 `raw`；平台 v2 行还保留 `author_login`、`committer_login`、`author_name` 和 `committer_name`。`actor_login`/`author_login` 不作为本模块的身份依据，因为平台提交标准化会在作者账号不可用时回退到 committer。模块仅检查原始提交对象 `raw.author`：

- 作者对象的 `id` 必须为正整数或纯十进制字符串，且数值大于零；`0` 和仅含零的字符串（如 `"000"`）无效。去除正值的前导零后，与当前 `platform` 和规范 `instance_url` 一起构成临时内部计数键。ID 不会写入结果。
- 明确非机器人证据为 `raw.author.type` 等于 `User`（不区分大小写）或 `raw.author.bot` 为布尔 `false`。只有非机器人证据且没有矛盾的机器人证据时，该提交进入分母。
- 明确机器人证据为 `raw.author.type` 等于 `Bot`（不区分大小写）或 `raw.author.bot` 为布尔 `true`。有机器人证据且没有矛盾非机器人证据时，该提交计入已知机器人并排除。
- 同时出现相反证据、只出现未知状态，或类型和布尔标志都没有可用证据时，有有效账号 ID 的账号计入 `bot_status_unknown` 并排除分母。没有有效账号 ID 且没有明确 Bot 证据的提交计为 unknown author；这两类不会重复计数。
- 明确 Bot 类型即使没有有效账号 ID，仍排除为已知机器人，并单列 `known_bot_without_account_id_commit_count`；不把它误计为某个人类作者。
- 当前 GitLab commit normalizer 契约不暴露作者账号对象：API 的 `author_name`、`author_email` 和 committer 字段不能建立作者账号身份，模块将此平台的 commit 作者统一视为 unknown。即使输入对象夹带未被 normalizer 契约验证的 `author`/`committer` ID，也不会据此创建身份；committer ID 永不替代 author ID。
- login、姓名、邮箱和相同昵称不参与身份合并。跨平台或跨实例的数字 ID 也不共享计数键。
- 机器人判定只接受上列原始作者对象的明确证据；没有证据不表示 Human。不能用 `[bot]` 后缀、姓名、邮箱或其他字符串猜测机器人身份。

## 输出与分母

返回 `schema_version: 1` 的单月结果。`scope`、`month`、`status`、`reason`、`resource_status`、`window_status` 和 `invalid_count` 保留证据来源。观察计数包括：

- `observed_commit_count`：输入的规范提交行数。
- `identified_account_commit_count` / `identified_account_author_count`：有效 `raw.author.id` 的提交和不同账号数，包含已知机器人及机器人状态未知的账号。
- `account_id_coverage_share`：有效作者账号 ID 提交数除以观察到的提交数；没有样本时为 null。
- `unknown_author_commit_count`：没有有效作者账号 ID，且没有明确 Bot 证据的提交数。已知 Bot 但没有账号 ID 的记录单列统计。
- `known_bot_commit_count` / `known_bot_author_count`：有明确机器人证据的提交和不同账号数。
- `bot_status_unknown_commit_count` / `bot_status_unknown_author_count`：账号 ID 有效但机器人状态未知或冲突的提交和账号数。
- `known_bot_without_account_id_commit_count`：已由明确 Bot 证据分类，但没有有效账号 ID 的机器人提交数。
- `identified_account_with_unknown_bot_status`：以上机器人状态 unknown 的提交数与账号数对象；与 `unknown_author_commit_count` 分开。
- `author_identity_status`：`complete`、`incomplete` 或 `no_samples`。这是作者身份覆盖，不替代资源完整性状态。
- `author_identity_reason`：`author_id_unavailable`、`known_bot_id_unavailable`、`bot_status_unknown`、`multiple_identity_limitations` 或 `no_commit_samples`，便于说明覆盖不足的来源。

`concentration` 只包含不暴露个人身份的聚合量。`denominator_commit_count` 是作者身份可辨识且明确非机器人的提交数；`denominator_author_count` 是这些提交中的不同平台实例账号数。Top-1/Top-3 的提交数和份额只在资源与整月窗口完整、分母非空时输出。份额是 `[0, 1]` 范围内的比例：Top-1 为最大作者提交数除以分母，Top-3 为提交数最多的至多三名作者提交数之和除以分母。并列不额外合并作者。

完整空资源与完整资源中全部作者 unknown 都保持 `status=complete`，但集中度份额为 null，原因是 `no_identifiable_non_bot_commits`；`observed_commit_count`、unknown 数和 `author_identity_status` 区分这两种情形。已知机器人不构成分母。完整资源里若存在 unknown 作者或未知机器人状态，结果会保留可辨识非机器人子集的比例，同时用作者覆盖计数和 `author_identity_status=incomplete` 明示它不是所有潜在作者的集中度。

资源不完整、不可用、缺失、出现无效记录，或窗口 partial/unknown 时，Top-1/Top-3 数量和比例均为 null；观察计数仍保留。原因分别为 `commit_resource_incomplete`、`commit_resource_unavailable`、`commit_resource_missing`、`invalid_commit_records`、`month_window_partial`、`month_window_unknown`。这避免把可见子样本比例说成完整月份结果。

本轮只交 R4-04。月度留存 R4-05 将在后续独立增量实现，并复用这里的作者和机器人规则；它不会由本函数推断或计算。新结果不改 13 项指标、历史评分或健康度。
