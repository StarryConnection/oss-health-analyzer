# 非视觉功能完善与自动回归（2026-10-16）

用户明确要求继续完善除视觉验收外的部分。本轮基线`master / d0c0813`，工作树/暂存为空、单worktree；只做离线纯逻辑、API与验证工具，不打开浏览器/原生窗口，不操作真实采集、数据库、研究标注或论文。

## 1. 历史评分证据精度修复

提交：`c9a0dd3 fix(comparison): validate contributions before display-weight rounding`。

- Python `health_explanation.py`先用内嵌配置和实际可用组件计算精确归一化权重，再计算贡献；权重与贡献各自舍入到六位小数。
- `frontend/src/comparison.js`原用已舍入权重乘分项值核验贡献。例如权重0.4/(0.4+0.3)、分项80，合法API权重0.571429、贡献45.714286；旧验算得到45.71432，错误触发`component_set_unknown`。
- 现用内嵌配置重建的精确权重验算贡献，允许0.000001六位舍入误差；保留解释原数值，不改历史结果、配置或评分，不接受用舍入权重伪造的贡献。
- 自动案例覆盖：两运行排除同一组件时仍可比、两模型跨月事实保留、权重/贡献篡改拒绝、跨月组件变化仍不可比、结果不修改输入。
- 原测试helper也曾按舍入权重生成贡献，现按真实Python顺序构造；原篡改/不一致断言仍保留。真实v1 collector→processed→metrics→双模型→严格导入→API→JS/CSV/HTML案例补`login`为合成身份字段，使协作分项非0，并核对双模型事实原值。此前只有id无login时协作分项为0，不能暴露乘舍入权重的误差；未把source-v1缺actor证明提升为完整月活事实。

修改文件：`frontend/src/comparison.js`、`frontend/test/comparison.test.mjs`、`frontend/test/insights.test.mjs`、`tests/test_contributor_structure_api.py`、`docs/comparison_contract.md`。只改变证据判定纯逻辑，**本轮不声称页面显示/交互已复验**。

## 2. 本地复验npm环境隔离

提交：`06333fa fix(validation): isolate inherited npm config and global settings`。

- 原`verify_local.ps1`隔离npm用户配置，但仍继承宿主`NPM_CONFIG_SCRIPT_SHELL / WORKSPACES / GLOBALCONFIG`等配置。合成干扰配置可使实际前端阶段失败，且用户选择的全局npmrc仍可能被读取。
- 现大小写不敏感清理全部继承的`NPM_CONFIG_*`，再仅注入本轮固定配置；用户与全局npmrc分别指向两个不同的空文件，避免npm双重加载同一路径的错误。
- 保留PATH，继续使用现有依赖、离线模式与本轮缓存；不修改父进程环境或宿主配置文件，不安装依赖。
- 测试从中文空cwd分别执行CLI与真实`frontend-test`阶段，注入不存在的script-shell、workspaces=true、自定义globalconfig，确认真实测试运行且数量非0；合成宿主配置字节不变。
- PS5.1/7实际解析、取消/首失败与真实子进程环境测试均通过，确认隔离后父环境恢复且不输出合成凭据值。

修改文件：`scripts/verify_local.ps1`、`tests/test_verify_local_script.py`、`docs/local_validation.md`。

## 3. 实际验证与失败保留

本轮证据根：`build/acceptance/nonvisual-20261016-01a14236/`。

| 验证 | 结果 | 证据 |
| --- | --- | --- |
| 评分修复前 | 加入合成login后真实API案例1 failed/4 passed，baseline事实缺失；修复前仅id的夹具未暴露该误差，记录也保留 | `rounding-red01/02/pytest.log` |
| 评分修复后 | API→JS 5 passed，2项既有第三方弃用警告；比较/摘要Node定向通过 | `rounding-green01/pytest.log`、`rounding-node02.log` |
| 正式npm入口 | 220项通过，0失败/跳过 | 独立`build/acceptance/nonvisual-20261016-01a14236-rounding-npm01/validation.json` |
| npm隔离修复前 | 4 failed/2 passed，继承配置未清理的断言与受干扰阶段失败 | `npm-isolation-red01/pytest.log` |
| npm隔离修复后 | 6 passed，含PS5.1/7及真实npm阶段 | `npm-isolation-green01/pytest.log` |
| 默认完整复验 | **Python 1111 passed / 5 skipped；前端220 passed**；PS5.1/7、compile、CLI help、生产构建和桌面边界全部exit0 | 独立`build/acceptance/nonvisual-20261016-01a14236-full01/validation.json` |
| 保护before/after | **1282基线文件哈希0变化、0跳过、0新增/删除，宿主偏好不变** | `protection/protection-before.json`、`protection-after.json` |

`rounding-node01.log`保留修正测试helper前的失败，没有删掉组件变化断言或扩大容差来掩盖；`rounding-node02`按真实后端精度生成夹具后通过。默认完整入口只留安全计数摘要，5项skip不是通过；未修改ACL。当前PowerShell解释器版本以本轮validation.json为准。

## 4. 交付边界与剩余项

- 两项修复及自动验证完成；没有把“本轮非视觉工作完成”写成“四轮全部完成”。
- 未启动业务浏览器、原生窗口或系统对话框；未新增视觉截图、下载或原生验收结论。前端生产构建只写隔离临时目录，未更新仓库旧`frontend/dist`。
- **没有重建EXE**。现有最新候选`dist/windows-round4-20261016-01a14236-01`仍来自clean`1a3aaa8`，不含`c9a0dd3`贡献精度修复；其旧浏览器/构建证据不能作为当前源码的新视觉或原生证明。需要可视交付时再从含两项修复的clean来源构建独立新包。
- R2/R3 A/C/R4视觉、原生验收按用户要求暂不继续。新校准、真实参考、六类联网、自建/私有权限、额外评论首响及CI托管继续条件pending，不以合成数据替代，也不为补完计划擅自启动外部操作。
