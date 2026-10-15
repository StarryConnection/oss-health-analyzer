# 本地成果归档的操作入口

本入口复用[有界 ZIP 格式](curated_backup_format.md)和严格成果导入器。可选择当前工作区的最多 32 个运行，归档中保存 summary、metrics、baseline health，以及存在时的 calibrated health和贡献结构扩展。已知扩展必须严格通过其独立版本、身份、source及字段校验；含扩展的新归档使用格式2，核心归档保持格式1，当前读取端兼容合法1与2。原始数据、任务状态、用户配置、收藏、备注和凭据不随归档保存。旧成果不要求补齐可选文件；各平台身份与历史模型参数按原字节保留。

## 桌面操作

在工作台的数据资料库中勾选运行，点击“生成所选归档”。页面先显示运行清单、文件数、容量和 SHA-256，再通过系统保存窗口保存 ZIP。归档中可能有私有仓库身份，请选择合适的本地保存位置。短期保存标识只使用一次；取消、失败或过期后重新生成。临时文件先完成写入，再原子替换用户在系统窗口明确选择的目标；保存失败保留旧目标。

恢复时点击“选择 ZIP 并预览恢复”。系统文件窗口返回不透明选择标识，HTTP 不接收本机路径、上传内容或二进制下载请求。预览逐运行显示新增、相同、冲突或无效状态，以及目标工作区。用户点击“确认恢复到当前工作区”后，服务重新读取归档并核对 SHA-256，再走原有逐运行严格导入。工作区切换、重开或关闭会使旧会话票据失效。

目标运行已经存在且内容相同，结果为 unchanged；内容不同为 conflict，旧目标保留。批次按每个运行原子完成，不承诺整批回滚。出现失败或取消时，页面分别显示已新增、相同、冲突、失败和未处理数量。已完成运行保留，当前未完成运行清理本次拥有的暂存；收到 partial、cancelled、failed 或未收到确定响应时，刷新资料库核对实际成果，重新选择归档后才能再次提交。

保存和选择窗口共用桌面操作锁。归档提交期间序列化当前会话的任务与工作区切换；取消通过单独的受保护请求送达恢复回调，不等待提交所持的锁。其他进程的任务或工作区操作仍由原有跨进程锁及导入器空闲检查约束。

普通浏览器可以生成摘要，但文件选择与保存依赖桌面桥。严格预览会如实显示当前可选后端对 v2 的限制，不自动登记实例或发起平台请求。此说明是操作契约；浏览器、新 EXE 和真实联网验收分别记录，不由自动测试替代。

## CLI 操作

选择文件使用 UTF-8 JSON，字段严格白名单；v2 运行另外携带完整六字段 repository_identity，repo 必须等于其 path。

```json
{"selections":[{"schema_version":1,"repo":"example/project","source_run_id":"run-001"}]}
```

```powershell
python -m project_health backup create --project-root "D:\source-workspace" --selection-file "D:\selected-runs.json" --output "D:\new-backup.zip" --json
python -m project_health backup preview --project-root "D:\target-workspace" --archive "D:\new-backup.zip" --json
python -m project_health backup restore --project-root "D:\target-workspace" --archive "D:\new-backup.zip" --expected-sha256 <预览返回的摘要> --json
```

CLI 创建只允许新目标，不覆盖现有 ZIP。preview 不写入成果，短期 preview_id 不跨 CLI 进程使用；restore 要求明确提供已经审阅的归档摘要，并重新执行完整预览和提交前源核验。全部成功、全部相同或创建成功退出 0；冲突、部分恢复、失败或无效输入退出 1；键盘取消退出 130。未加 `--json` 时仍打印可读的 JSON 结果，以保留所有运行明细。

选择标识、预览及服务内 ZIP 最多各保留一份，默认 10 分钟有效；归档大小上限 66 MiB，单文件、总解压量及压缩比沿用格式契约。源 ZIP 必须是普通独立文件，拒绝链接和重解析目录，读取与提交前检测变化；消息使用固定安全错误，不泄露异常中的路径。

## 当前兼容与CLI复验（2026-10-15）

`b95d7d2`补齐扩展校验与归档版本后，112项定向回归通过；`c426992 / 0.8.0`的完整本地入口实际1107 passed、5项Windows符号链接条件跳过，前端217通过，全部阶段exit0。真实CLI在独立合成工作区完成6运行、28成果文件的格式2归档创建→预览→恢复→再次预览，30027B归档与恢复文件哈希均符合预期；已有输出再次创建被拒绝且原归档保留，所有再预览运行均unchanged。证据位于 `build/acceptance/rounds-20261015-01a129b9/cli-regression01/`。

新C包已从上述clean来源独立构建并核对实际身份，原生文件窗口与恢复操作仍在执行，不能由CLI往返替代。最新分层状态见[本轮交接](plans/development_progress_handoff_2026-10-15.md)。

## 历史定向验证记录（2026-10-12）

隔离验收根 `build/acceptance/rounds-20261012-01a129b9/r3/`：archive-root03 的归档 workflow/API/CLI/桥接及既有备份、恢复、严格导入、control、统一 CLI、报告保存模块实际 227 passed、2 项既有第三方弃用警告、退出 0；archive-root02 的前端实际 195 passed、0 skip/fail，生产构建退出 0（604 modules，保留已有大 chunk 提示）。这是定向自动验证，不是新一轮全量回归。

archive-root01 保留首次 7 failed / 219 passed：Windows Python 当前路径 stat 与打开句柄 fstat 的 ctime 实测不同，正常归档被误判为变化。修正后仅在同一查询机制内比较 ctime，跨机制继续比较设备、文件 ID、大小、mtime 和链接数，读取后再次核验目录安全；选择、预览与提交之间再核验 SHA-256。首轮验收脚本输出还遇到 GBK 编码失败，后两轮以 Python UTF-8 模式运行，实际阶段日志及退出结果全部保留。

浏览器选择、过期和迟到响应，新 clean EXE 的原生文件窗口、保存/取消/失败、跨工作区恢复及 CSV/HTML 往返仍待验收。本模块不声明 C 组交付完成，真实联网保持用户已选择的待验收状态。
