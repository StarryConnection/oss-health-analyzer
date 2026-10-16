# 平台联网基础检查（2026-10-16）

## 范围与基线

用户要求开始联网测试并继续推进。实际起点为 `master / d027649dcfed9738860d34962df80b8fda48f34b`，工作树/暂存为空、单工作树。本轮完成官方站点的无凭据基础网络检查及既有采集安全逻辑定向回归；没有选取仓库、创建采集任务、发送PAT或修改产品代码。具体仓库与私有/自建样本尚未提供，六类真实采集仍按[预检清单](platform_online_precheck_2026-10-12.md)分别待验收，不用本轮连通性替代。

证据目录：`D:\作业\毕设\项目\build\acceptance\online-20261016-0954`（Git忽略）。未启动浏览器、原生EXE、数据库或集群，不重建发布包，不推进模型校准、额外评论资源或托管CI。

## 真实网络结果

检查时间：2026-10-16 **01:55:28–01:55:29 UTC**。使用Python标准库，TLS默认验证开启；单连接超时12秒、HTTP超时15秒，无重试、不跟随重定向、不保存响应正文。仅访问下表六个固定官方URL，未调用仓库资源接口。

| 平台 | DNS及直接TLS | 官网HTTP | API基线HTTP | 结论 |
| --- | --- | --- | --- | --- |
| GitHub | github.com及api.github.com解析成功；TLS 1.3证书校验通过 | `GET https://github.com/`：200 | `GET https://api.github.com/rate_limit`：200，JSON | 基础连通性通过，未测试仓库读取 |
| Gitee | gitee.com解析成功；TLS 1.3证书校验通过 | `GET https://gitee.com/`：200 | `GET https://gitee.com/api/v5/user`：401，JSON | 服务可达；此接口未认证，未验证任何PAT |
| GitLab.com | gitlab.com解析成功；TLS 1.3证书校验通过 | `GET https://gitlab.com/`：301，未跟随 | `GET https://gitlab.com/api/v4/version`：401，JSON | 服务可达；未确认服务器版本或任何PAT |

环境存在代理变量；urllib HTTP使用默认环境代理配置，直接socket TLS检查单独执行，不能把两者混为同一传输路径。未记录代理地址、解析IP或响应正文，也未关闭证书校验。HTTP 401不等于已有凭据错误，301不等于跳转后页面已验收。

本次进程的`GITHUB_TOKEN`、`GITEE_TOKEN`、`GITLAB_TOKEN`存在性布尔值均为false；**未加载真实.env或读取其他应用的会话PAT**，因此不宣称整台机器没有凭据。`.env`仅参与保护摘要核对。

原始证据：`precheck.json`；执行脚本：`run_precheck.py`。实际命令从软件仓库执行：

```text
../.venv/Scripts/python.exe build/acceptance/online-20261016-0954/run_precheck.py
```

此命令完成上述网络检查后，离线pytest启动失败并返回1，原因见下节；不能把整个组合命令写成exit0。

## 定向离线回归与首次失败

首次使用外层`.venv`运行pytest失败：`No module named pytest`，保留`pytest.log`与`pytest-result.json`；这是测试解释器选择错误，没有修改环境、安装依赖或修改产品来绕过。

改用已安装pytest 8.4.2的Python 3.12，单独执行`run_regression_retry.py`，没有重复网络请求。子进程位于新空cwd，显式指定仓库pytest.ini、仓库/src导入路径及独立basetemp，禁用pytest缓存，并清除其继承的平台Token环境变量。

测试文件：

- `tests/test_platform_ingestion.py`
- `tests/test_platform_failure_messages.py`
- `tests/test_platform_registry.py`

实际结果：**57 passed in 1.32s，exit0，无skip**。覆盖限流等待/预算/取消、累计分页、不完整来源、错误脱敏、实例URL及凭据绑定等既有逻辑；这些使用替身传输的测试不是实际服务器权限或端到端采集证明。记录位于`regression-retry01/pytest.log`、`result.json`。未重跑全量Python或前端，也未做浏览器/原生验收。

## 数据与凭据保护

复用既有只读保护脚本，在本轮独立`protection/`目录执行before/after。**1282个基线文件，哈希变化0、跳过0、受保护根新增/删除0，宿主偏好存在性及文件清单不变**。范围继承原保护清单，并覆盖当前config、data、dist和宿主偏好根；未复制文件内容到测试工作区。未启停业务服务或占用应用端口，无本轮后台业务实例需要清理。

## 正式采集的下一步

1. 用户提供具体仓库URL，可先选择Gitee公开与GitLab.com公开各一个；若希望补GitHub真实采集，另提供其样本。不得自行把旧实验配置中的仓库扩为本次授权对象。
2. 默认窗口为最近完整UTC自然月：`2026-09-01 <= t < 2026-10-01`；每页100、每资源最多20页，Gitee多状态共享资源预算。复用现有五类资源：Commit、Issue、PR/MR、Contributor、Release，不新增评论采集。
3. 当前产品对Gitee/GitLab公开仓库采集也要求实例绑定Token；通过本地会话或受控进程配置，不在聊天、命令参数或提交文档中传递。私有与自建另需明确样本、规范实例URL和只读权限，未具备类别保持pending。
4. 具备条件后使用本轮新的隔离工作区和run，记录实际页数/末页、完整性、0/null、指标与健康组件、独立资源子样本及失败重试。服务器版本须有可核实证据，权限不足则标unknown。

**分层结论：基础网络已实测可达；离线安全逻辑57项通过；六类真实仓库采集、私有权限、自建兼容、在线端到端和视觉/原生仍未验收。**
