# 结果库组织契约

第二轮正在接入结果库界面。本文当前记录已验证的辅助模块；辅助模块通过不代表界面或原生持久化已交付。

`frontend/src/runLibrary.js` 的 `filterAndSortRuns` 复用既有文本搜索，组合平台、规范实例 URL、可见性、月份交集、完整性和健康结果可用性。空筛选保留全部条目；缺少或无效信息进入独立 `unknown` 选项，不推断为公开、完整或无健康结果。旧 v1 成果保持 GitHub.com 来源约定。

月份筛选依据清单的 UTC 起止时间，结束时间为排除边界；缺少有效窗口可单独选“未知”。排序只识别标准 UTC 时间运行号，按时间降序、稳定运行身份作次级排序，非时间运行号排在后面。筛选和排序不修改原始清单或成果。

验证入口为 `frontend/test/runLibrary.test.mjs`，覆盖组合筛选、同名实例隔离、旧 v1/未知信息、窗口交集及稳定时间排序。界面接入、清空筛选及视觉验收另行记录。

任务结果的“在看板查看”通过 `runFromAnalysisItem` 保留 v2 完整仓库身份，再按 repository_id 与 run_id 查找清单；旧 v1 保持既有身份。缺失或损坏的 v2 身份不会降级为同名旧仓库，不能打开的条目不显示该按钮。任务状态和任意错误消息不作为导航数据。

收藏和别名属于仓库，备注属于运行。`libraryMetadata.js` 以可信工作区 ID 隔离数据，v2 使用 `repository_id` 和 `[repository_id, run_id]`；旧 v1 使用 `legacy:github:owner/repo` 与既有运行身份，显示名称不参与身份。普通更新保留已经离开清单的条目，孤立元数据只能由用户显式清理，不删除成果。

元数据版本为 1，仅接受 `version/workspaceId/repositories/runs` 四个顶层字段。别名最多 80 个 UTF-16 单元，备注最多 1000 个，可保存换行和纯文本标记。拒绝明显凭据、URL、本地路径、非法控制字符及孤立代理项；最多 256 个仓库、512 个运行，序列化不得超过 64 KiB。界面必须以文本呈现，不解释为 HTML。

浏览器使用工作区专属 localStorage 键。`desktop_library_metadata.py` 提供固定 `%LOCALAPPDATA%/ProjectHealthStudio/library-metadata/<workspace-id>.json` 的有界存储，复用查看偏好的文件安全检查，拒绝链接、重解析点、硬链接及重复 JSON 字段；原子替换失败保留原文件。当前尚未接入原生桥和页面，不能据此声称 EXE 元数据重开已通过。

元数据定向验证包含前端 10 项及与查看偏好一起执行的 Python 66 项通过、4 项符号链接条件跳过；实际 Windows junction 与硬链接拒绝另已通过。首轮测试夹具失败及修正后的日志均保留在本轮 ignored 证据目录。
