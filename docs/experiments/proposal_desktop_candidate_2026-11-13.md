# 修订版源码桌面候选包

候选包为 `dist/windows-proposal-candidate-20261113-2f60e0d/ProjectHealthStudio.exe`，同目录保留 `ProjectHealthStudio.build-info.json`。从独立 detached 工作树、干净源码 `2f60e0da597f226d488f41e0f4ed690a474cc84c` 构建，build ID `plan61-20261112T161750Z-4abc0fb5`（UTC），版本 `0.10.1`；EXE 18,949,729 字节，SHA-256 `c9824f41fa732c268e6eda961981805a67ef202d71df9e27d49ce98edb11e888`。主代理复核交付副本哈希与构建身份一致。该包包含截至上述源码提交的五维探索评分、单项目固定基期趋势、离线 HTML 和日均提交次数；页续传仍为 pending 实验，活跃开发天数未纳入。

前端和 PyInstaller 构建均 exit 0，构建身份记录 `source_dirty=false`，隔离树构建后仍为该提交且状态为空；VITE 环境隔离标记未进入产物。PyInstaller 报告 202 条警告文件记录，其中脚本标注两个未找到的 hidden import：`pycparser.lextab` 和 `pycparser.yacctab`；对运行的影响尚未完成验证。构建源码、日志及两次权限失败保留在 `build/acceptance/proposal-desktop-20261113-a/`。本地依赖从已有前端依赖复制，未联网安装。

**本包尚不是已完成原生验收的发布版。** 尝试在隔离环境执行 `--help` 时，程序出现“启动参数”窗口；该入口实际显示模态窗口而非命令行输出，本次窗口访问审批超时，60 秒后由本轮脚本终止所属进程，未获得正常退出码。事后按进程名查询未见 `ProjectHealthStudio`，CIM 进程树查询不可用，不能据此证明完整进程树退出；也未验证主窗口、页面交互、原生保存或工作区切换。原生帮助窗口不能代替程序功能验收。

本次构建没有对旧 EXE 和两份既有计划保存构建前后哈希，因此不能声称对这些文件完成了哈希保护验收；主工作树中这两份计划仍分别为原有修改及未跟踪状态。构建与复制使用了新目录，未修改旧包或真实工作区配置。
