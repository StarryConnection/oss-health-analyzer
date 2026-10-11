# 软件增强首轮交接（2026-10-11）

## 当前可直接使用的成果

在 `D:\作业\毕设\项目`，原路线默认首轮62–64与70已完成，版本0.3.0。实现含来源覆盖/统计限制、历史参数评分解释、当前范围CSV和离线可打印HTML及真实原生另存为。用户已确认本项目使用 `gpt-6-luna / max` 子代理；无需重复询问。65–69仍待实施，没有自动启动真实GitHub采集或在线后端。

最终包：`D:\作业\毕设\项目\dist\windows-enhancement-20261008-01a118ea-02\ProjectHealthStudio.exe`。新目录中的 `ProjectHealthStudio-已有项目结果.lnk` 显式指向保留的 `dist/windows-plan60-20261002/workspace`，元数据已回读核验；该快捷方式的真实成果启动不是本轮原生验收场景。

从仓库根目录打开原成果：

```powershell
& '.\dist\windows-enhancement-20261008-01a118ea-02\ProjectHealthStudio.exe' `
  --project-root "$PWD\dist\windows-plan60-20261002\workspace"
```

先正常关闭自己正在使用的旧版本，避免默认8766端口冲突。旧包、快捷方式、成果及真实用户偏好保留；新包不附带合成验收数据。旧成果没有source元数据时完整性为未知，已有指标和分数可读。

## 基线与已核验结果

- 最后冻结的clean源码为 `master / 4241af9d5b78c02c2a5b4b22233fb971fe509a6c`。最终02包build ID为 `plan61-20261008T011948Z-34a9c2da`，沿用历史脚本前缀；EXE SHA-256为 `0fdca40ffaff00685346815b5b23ed3be3c974fbb88a9f27e0a48862f5853c91`，18,220,928 bytes。
- 此后的提交仅同步验收、交接与管理文档。接手时以 `git rev-parse HEAD`、`git status --short` 和 `git log -1 --oneline` 核对实际最终文档提交；不要要求运行时source_commit随文档提交改变。
- Python集成回归620 passed / 1 skipped / 2 warnings；skip为目录符号链接不可用，warning为既有第三方弃用。前端62项、生产build、3个目录compileall和13条CLI help、PS5.1/7构建边界通过。
- 最终浏览器19场景、10张截图通过；9个明确注入HTTP错误已分类，无非预期异常。浏览器mock取消不作原生证据。
- 默认渲染新EXE实测覆盖切换、Enter/空格解释、最小820×600窗口、单月/多月CSV和HTML保存、取消、只读目标拒绝、占用替换失败及同配置重开。04与05业务父子均自然exit0，验收19262/19264独占绑定确认释放。
- 原生导出68字段逐项匹配13指标、两模型参数和贡献、源文件manifest、helper及只读GET。保存HTML经真实离线Edge打开与printToPDF生成11页A4横向，11页逐页审阅；内存分页探针确认重复表头。
- 1201项可读保护文件及两套20文件合成夹具无差异；真实工作区偏好保持原108字节和SHA。4个历史thesis目录/3份audit JSON受ACL限制，未被本轮操作，不算在哈希证明内。

完整命令、截图、失败原件、包身份和提交列表见 [验收记录](../experiments/software_enhancement_acceptance_2026-10-11.md)，操作见 [增强指南](../software_enhancements.md)及 [Windows指南](../windows_desktop.md)。证据根为 `build/acceptance/enhancement-20261008-01a118ea/`；10月11日native图片在 `native-qa-20261011`，打印证据在 `native-html-qa-20261011`。不要覆盖已有候选或证据轮次。

## 已知限制

- 最小窗口月份弹层左侧外框轻微贴边/截边，所测月份和底部按钮可用；评分/指标长表采用局部横滚。
- HTML打印主表长表头/月份拆行，模型二月说明与详情表可能分到相邻页并留白。未实测手工Ctrl+P系统对话框、打印机或驱动；验证范围为Edge打印引擎。
- 不可写反馈实际覆盖只读目标与文件占用导致的原子替换失败；父目录权限失败由测试覆盖，没有改Windows ACL。
- 10月8日默认工具捕获白色/AX不一致及03软件渲染诊断保留；10月11日04/05默认截图可见，历史根因仍未知，未交付诊断flag修复。
- 10月8日最后source服务已不存在、端口释放，但旧句柄/TTY不可恢复，退出码unknown；不能改写成自然0。首轮失败进程的强制-1与后续正常0分别登记。
- MySQL/Hive/Spark本轮只核对离线兼容，没有重新完成在线验收；报告不扩展历史在线结论。

## 下一轮工作与归属

| 计划 | 状态与下一步 |
| --- | --- |
| 62–64 / 70首轮 | 已完成；复用现有实现和证据 |
| 65 多仓库比较 | 待实施；先限定普通看板跨仓库选择、共同范围及错配门禁 |
| 66 非秘密上下文 | 待实施；不将Token、查询响应或个人数据写偏好 |
| 67 资源恢复 | 待实施；复用任务编排与source证据，联网验收另受授权/条件约束 |
| 68 社区指标 | 待实施；首次响应另有评论数据与观测窗口门槛 |
| 69 性能 | 待实施；先测量实际文件查询，不直接增加缓存或索引 |

主代理负责共享App.vue/API接入、桌面桥接、管理文档、限定提交及集成交付；实施子代理此前分别负责62后端、63解释与Vue页面。10月11日的视觉/内容worker只写ignored证据，均已结束。接手前重新读 [AGENTS.md](../../AGENTS.md)、[原路线](software_enhancement_roadmap_2026-10-08.md)、三份根管理记录并审计Git、工作树和并行任务；不把旧历史pending段当当前状态。

若需要复验，在新的 `build/acceptance/<实际日期>-<唯一标识>` 建空cwd、pytest临时/cache及独立workspace/profile，显式设置UTF-8和 `PYTHONPATH=<repo>\src;<repo>`；使用 `python -m pytest -c <repo>\pytest.ini <repo>\tests -q -rs`，补相应独立basetemp/cache参数。前端沿用 `npm test`、`npm run build`。这些是复验入口，不代表新一轮已运行。正式重建先提交到clean HEAD，再用新的dist/work直接子目录，不重复使用本轮已有路径。
