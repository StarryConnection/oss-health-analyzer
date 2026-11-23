<template>
  <section class="usage-guide" aria-labelledby="usage-guide-title">
    <header class="guide-heading">
      <div>
        <p class="guide-kicker">使用说明</p>
        <h2 id="usage-guide-title">从本地数据到月度趋势</h2>
        <p class="guide-intro">
          Windows 用户可直接启动桌面程序；源码用户可运行单端口本地应用。运行前检查不会联网或写任务；确认创建分析任务，或在任务中心明确重试失败任务后，任务才会访问 GitHub。
        </p>
      </div>
      <button class="return-button" type="button" @click="emit('show-dashboard')">
        返回数据看板
        <span aria-hidden="true">→</span>
      </button>
    </header>

    <div class="guide-layout">
      <nav class="guide-nav" role="tablist" aria-label="使用说明分类">
        <button
          v-for="(section, index) in sections"
          :id="`guide-tab-${section.id}`"
          :key="section.id"
          :aria-controls="`guide-panel-${section.id}`"
          :aria-selected="activeSection === section.id"
          :tabindex="activeSection === section.id ? 0 : -1"
          class="guide-tab"
          :class="{ active: activeSection === section.id }"
          role="tab"
          type="button"
          @click="activeSection = section.id"
          @keydown="handleTabKeydown($event, index)"
        >
          <span class="tab-index">0{{ index + 1 }}</span>
          <span>{{ section.label }}</span>
          <span class="tab-arrow" aria-hidden="true">›</span>
        </button>
      </nav>

      <div class="guide-content">
        <section
          v-for="section in sections"
          :id="`guide-panel-${section.id}`"
          :key="section.id"
          v-show="activeSection === section.id"
          class="guide-panel"
          role="tabpanel"
          :aria-labelledby="`guide-tab-${section.id}`"
          tabindex="0"
        >
          <template v-if="section.id === 'quick-start'">
            <div class="panel-heading">
              <p class="guide-kicker">LOCAL SETUP</p>
              <h3>快速开始</h3>
              <p>普通使用从 Windows 桌面程序开始；没有打包程序时，可从仓库源码启动单端口工作台。</p>
            </div>

            <div class="command-card">
              <div class="command-heading">
                <span class="command-dot" aria-hidden="true"></span>
                <strong>Windows 桌面版 · 推荐</strong>
              </div>
              <p class="command-note">
                双击 <code>ProjectHealthStudio.exe</code>。桌面端只监听本机 <code>127.0.0.1:8766</code>，默认把数据保存在 <code>%LOCALAPPDATA%\ProjectHealth</code>。
                如未安装 WebView2 Runtime，可按 <code>docs/windows_desktop.md</code> 使用 <code>--browser</code>；浏览器模式会保持原生提示框，直到你确认退出。
              </p>
            </div>

            <div class="command-card">
              <div class="command-heading">
                <span class="command-dot teal" aria-hidden="true"></span>
                <strong>从源码运行 · PowerShell</strong>
              </div>
              <pre><code># 在仓库根目录；frontend/dist 尚未生成时先构建
Push-Location frontend
npm ci
npm run build
Pop-Location
$env:PYTHONPATH = "src"
python -m project_health app</code></pre>
              <p class="command-note">
                默认打开 <code>http://127.0.0.1:8765</code>。源码模式以当前仓库目录作为数据根目录，并从该目录的 <code>.env</code> 加载配置；可用 <code>--no-open</code> 关闭自动打开浏览器。
              </p>
            </div>

            <div class="notice-card">
              <strong>先检查，再明确开始</strong>
              <p>在“新增分析”里查看 Token 是否已配置，输入仓库并选择完整月份窗口，再执行纯本地“运行前检查”。运行前检查不会联网或写任务；确认创建分析任务，或在任务中心明确重试失败任务后，任务才会访问 GitHub。随后在任务中心查看进度，完成后可从数据资料库打开看板。Token 可从启动进程环境读取；桌面版也可从所选数据根目录的 `.env` 加载，切勿把它填入命令行参数。</p>
            </div>
          </template>

          <template v-else-if="section.id === 'page-actions'">
            <div class="panel-heading">
              <p class="guide-kicker">NAVIGATION</p>
              <h3>页面操作</h3>
              <p>看板按已完成的运行加载数据，各面板可以独立查看。</p>
            </div>
            <div class="action-list">
              <article class="action-item">
                <span class="action-mark">01</span>
                <div><h4>新增分析与任务中心</h4><p>输入 GitHub URL 或 <code>owner/repo</code>，选择完整月份窗口，运行本地预检，再明确创建任务。任务中心显示队列、阶段、逐仓库结果和脱敏错误；失败任务重试会创建新任务并联网，运行中取消会在安全边界生效。</p></div>
              </article>
              <article class="action-item">
                <span class="action-mark">02</span>
                <div><h4>数据资料库与看板</h4><p>资料库搜索本地已有的仓库运行；选中运行后打开看板，按闭区间月份查看活动指标、baseline-v1 健康度和 calibrated-v1 结果。新运行可另有 candidate-v1 可选区，始终标记为未完成真实校准；旧运行不会自动补算。</p></div>
              </article>
              <article class="action-item">
                <span class="action-mark">03</span>
                <div><h4>浏览实验与标注报告</h4><p>报告面板可选择实验汇总和人工标注评估报告，查看覆盖情况、模型差异与评估摘要；个人标注理由和标注者信息不会显示。</p></div>
              </article>
              <article class="action-item">
                <span class="action-mark">04</span>
                <div><h4>浏览 Hive 报告</h4><p>验证报告面板读取已经生成的 Hive v1/v2 聚合报告；符合授权条件的 Hive v2 报告还可进入独立的月度活动查询面板。</p></div>
              </article>
              <article class="action-item">
                <span class="action-mark">05</span>
                <div><h4>切换主题</h4><p>页面右上角可选择浅色、深色或跟随系统。主题设置用于当前界面，不会改变本地分析数据。</p></div>
              </article>
              <article class="action-item">
                <span class="action-mark">06</span>
                <div><h4>核对数据覆盖</h4><p>看板会说明所选窗口的来源完整性、逐月覆盖和统计限制。已观测为 0、没有可计算值、没有月度成果行和来源未知是不同状态；覆盖完整只表示已声明资源满足请求窗口，不表示包含 GitHub 的所有事件。</p></div>
              </article>
              <article class="action-item">
                <span class="action-mark">07</span>
                <div><h4>解释与保存当前范围</h4><p>在“评分解释”展开逐月输入、有效权重、分项贡献和月差，也可用 Enter 或空格展开。选择运行及月份，等待读取完成后，在“月度明细数据”导出 CSV 或 HTML。CSV 保留 0 与空值，HTML 可用系统浏览器打开并按 Ctrl+P 打印或另存 PDF。桌面版通过原生另存为保存；浏览器下载后请检查下载结果。</p></div>
              </article>
            </div>
          </template>

          <template v-else-if="section.id === 'metrics-data'">
            <div class="panel-heading">
              <p class="guide-kicker">DATA DICTIONARY</p>
              <h3>指标与数据</h3>
              <p>月度字段描述采集窗口内观察到的活动，不能单独代表项目整体质量。</p>
            </div>

            <div class="metric-rules">
              <p><strong>0 与 null 不同：</strong>0 表示在当前口径下已观察到计数为零；null 表示缺少比率分母、时长样本或可用分数。不要把 null 当作 0。</p>
              <p><strong>Issue / PR 的统计队列：</strong>创建数从采集窗口内创建的记录开始；它们只有在关闭或合并时间也落入窗口时才计入相应动作。窗口前创建的 Issue / PR 不进入该创建队列的关闭、合并统计。</p>
              <p><strong>Contributor：</strong>Contributor 数是采集时的快照，不是历史每月人数，也不能据此计算人数增减。</p>
              <p><strong>覆盖与缺行：</strong>覆盖说明只针对明确记录的采集资源和请求窗口；“完整”不代表覆盖 GitHub 的所有事件。没有月度行、来源未知和已观测为 0 是不同情况，不能互相替代。</p>
            </div>

            <ol class="metric-list" aria-label="13 项月度指标">
              <li v-for="metric in metrics" :key="metric.name">
                <code>{{ metric.name }}</code>
                <span>{{ metric.description }}</span>
              </li>
            </ol>

            <div class="model-note">
              <strong>如何理解模型结果</strong>
              <p><code>baseline-v1</code> 是默认基线，<code>calibrated-v1</code> 是原有候选校准模型；<code>candidate-v1</code> 是独立、可选且未完成真实准确性／平台校准的新候选，不占用旧模型槽位。候选计数项中的 reference 是“参考量”，对应曲线上的工程锚点，不是封顶；耗时项 cap 仍表示封顶。候选历史差值只以此前连续且输入口径一致的三个月活动分中位数为基期，证据不足时显示原因，不会改写月度分数。看板按保存的模型配置展示输入、分项贡献与舍入差额；0、null 和缺少成果保持不同。标记 <code>provisional: true</code> 的结果仍属暂定证据，不能视为充分验证后的最终结论。</p>
            </div>
          </template>

          <template v-else-if="section.id === 'advanced'">
            <div class="panel-heading">
              <p class="guide-kicker">OPTIONAL WORKFLOWS</p>
              <h3>进阶功能</h3>
              <p>基础看板使用本地 Python 结果；其他存储与大数据路径均为可选能力。</p>
            </div>

            <div class="flow-strip" aria-label="数据处理流程">
              <span>采集</span><b aria-hidden="true">→</b><span>处理</span><b aria-hidden="true">→</b><span>分析</span>
            </div>
            <p class="advanced-copy">采集从 GitHub REST API 获取原始活动；处理将原始记录标准化；分析生成月度指标、健康度与报告。前端只读取 API 提供的聚合结果。</p>

            <div class="collection-card">
              <h4>可选：采集单个仓库</h4>
              <p>需要先在本机忽略的配置文件或进程环境中配置 <code>GITHUB_TOKEN</code>。不要把 Token 作为命令行参数输入、写进文档或截图，也不要提交真实配置文件。</p>
              <pre><code>$env:PYTHONPATH = "src"
python -m project_health.ingestion.cli `
  --repo pallets/flask `
  --since 2025-01-01 `
  --until 2025-12-31</code></pre>
              <p class="small-note">开始与结束日期都包含在采集范围内；月度计算使用 UTC 时间边界。</p>
            </div>

            <div class="advanced-grid">
              <article class="advanced-card">
                <h4>MySQL 查询副本</h4>
                <p>可选的 API 查询后端。文件结果仍是权威源；MySQL 不会由 API 或分析流水线自动导入。</p>
                <code class="doc-path">src/project_health/api/README.md</code>
              </article>
              <article class="advanced-card">
                <h4>Spark / HDFS</h4>
                <p>可选的指标一致性核对与隔离物化路径；Python 计算仍是默认权威结果，不代表生产集群能力。</p>
                <code class="doc-path">src/project_health/bigdata/README.md</code>
                <code class="doc-path">docs/experiments/spark_hdfs_validation.md</code>
              </article>
              <article class="advanced-card">
                <h4>Hive SQL 仓库</h4>
                <p>可选的离线 SQL 分析和一致性验证。Hive v2 在线入口只提供授权范围内的固定只读月度查询，不计算健康度。</p>
                <code class="doc-path">docs/experiments/hive_validation.md</code>
              </article>
            </div>
            <p class="docs-note">更多流程说明：<code>docs/DEVELOPMENT.md</code> · <code>docs/architecture/system_overview.md</code> · <code>docs/experiments/data_sources.md</code></p>
          </template>

          <template v-else>
            <div class="panel-heading">
              <p class="guide-kicker">TROUBLESHOOTING</p>
              <h3>常见问题</h3>
              <p>先区分“没有结果”与“服务读取失败”；缺少某类结果不一定影响其他面板。</p>
            </div>
            <div class="faq-list">
              <details class="faq-item">
                <summary>运行列表或图表为空怎么办？</summary>
                <p>看板只读取已有的本地聚合数据，不会自动采集或重算。确认仓库已有 curated 结果，并确认 API 已启动；选定运行后仍为空时，检查所选月份是否有记录。</p>
              </details>
              <details class="faq-item">
                <summary>为什么看不到健康度？</summary>
                <p>当前运行可能没有对应的健康度结果文件。健康度缺失不会触发后台重算；候选列表标记未生成时也不会请求 candidate-v1。若运行清单已明确标记候选可用但候选健康结果／解释返回 404、读取失败或配对不一致，会显示为成果异常而非“未生成”，并阻止伪装完整的导出。</p>
              </details>
              <details class="faq-item">
                <summary>为什么导出按钮不可用？</summary>
                <p>先选择有月度成果的运行及范围，并等待读取完成。覆盖或评分解释读取失败时，请按提示重新读取；旧桌面包不支持原生报告保存时，请使用新版。取消保存不会写文件；保存失败可换一个可写位置重试。单份原生报告支持最多 8 MiB 内容。</p>
              </details>
              <details class="faq-item">
                <summary>API 请求失败如何处理？</summary>
                <p>确认单端口应用仍在运行：Windows 桌面版默认使用 <code>8766</code>，源码模式默认使用 <code>8765</code>。只有只读开发 API 使用 <code>8000</code>。若 API 可访问但页面未恢复，重新读取页面；服务错误不会改写本地源数据。</p>
              </details>
              <details class="faq-item">
                <summary>为什么 Hive 月度查询不可用？</summary>
                <p>在线查询默认关闭，并且只对成功且通过一致性校验的 Hive v2 报告开放授权范围内的月份。Hive 报告摘要和月度在线查询是不同入口；查看 <code>docs/experiments/hive_validation.md</code> 了解边界。</p>
              </details>
              <details class="faq-item">
                <summary>null 为什么没有显示成 0？</summary>
                <p>null 表示没有分母、时长样本或可用分数；0 表示有观测口径且计数为零。保留这个区别，才能避免把“没有样本”误读成“没有活动”。</p>
              </details>
            </div>
          </template>
        </section>
      </div>
    </div>
  </section>
</template>

<script setup>
import { ref } from "vue";

const emit = defineEmits(["show-dashboard"]);
const sections = [
  { id: "quick-start", label: "快速开始" },
  { id: "page-actions", label: "页面操作" },
  { id: "metrics-data", label: "指标与数据" },
  { id: "advanced", label: "进阶功能" },
  { id: "faq", label: "常见问题" }
];
const activeSection = ref(sections[0].id);
const metrics = [
  { name: "commit_count", description: "按成果标注的时间口径归入 UTC 月的 Commit 数。" },
  { name: "issue_opened_count", description: "窗口内创建的 Issue 数。" },
  { name: "issue_closed_count", description: "窗口内创建且关闭时间落在窗口内的 Issue 数。" },
  { name: "pr_opened_count", description: "窗口内创建的 Pull Request 数。" },
  { name: "pr_closed_count", description: "窗口内创建且关闭时间落在窗口内的 Pull Request 数。" },
  { name: "pr_merged_count", description: "窗口内创建且合并时间落在窗口内的 Pull Request 数。" },
  { name: "pr_merge_rate", description: "当月合并数除以关闭数；分母为零时为 null。" },
  { name: "active_contributor_count", description: "当月 Commit、Issue、PR 创建及 Release 作者的去重数。" },
  { name: "release_count", description: "按发布时间归月的 Release 数；缺少发布时间时使用创建时间。" },
  { name: "issue_closed_duration_sample_count", description: "当月符合口径且时长有效的 Issue 关闭样本数。" },
  { name: "issue_closed_median_days", description: "上述 Issue 从创建到关闭的时长中位数；没有样本时为 null。" },
  { name: "pr_merged_duration_sample_count", description: "当月符合口径且时长有效的 PR 合并样本数。" },
  { name: "pr_merged_median_days", description: "上述 PR 从创建到合并的时长中位数；没有样本时为 null。" }
];

function handleTabKeydown(event, currentIndex) {
  const keyMoves = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"];
  const tabs = [...event.currentTarget.parentElement.querySelectorAll('[role="tab"]')];
  let nextIndex = currentIndex;

  if (event.key === "Home") {
    nextIndex = 0;
  } else if (event.key === "End") {
    nextIndex = tabs.length - 1;
  } else if (keyMoves.includes(event.key)) {
    const direction = ["ArrowRight", "ArrowDown"].includes(event.key) ? 1 : -1;
    nextIndex = (currentIndex + direction + tabs.length) % tabs.length;
  } else {
    return;
  }

  event.preventDefault();
  activeSection.value = sections[nextIndex].id;
  tabs[nextIndex]?.focus();
}
</script>

<style scoped>
.usage-guide {
  width: 100%;
  max-width: 100%;
  min-width: 0;
  color: var(--ink);
}

.guide-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 22px;
}

.guide-heading > div,
.guide-content,
.guide-panel,
.panel-heading,
.action-item > div {
  min-width: 0;
}

.guide-kicker {
  margin: 0 0 8px;
  color: var(--blue);
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.16em;
  text-transform: uppercase;
}

.guide-heading h2 {
  margin: 0 0 8px;
  color: var(--navy);
  font-size: clamp(24px, 2.4vw, 34px);
  line-height: 1.2;
}

.guide-intro,
.panel-heading > p:last-child {
  max-width: 720px;
  margin: 0;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.7;
}

.return-button {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 12px;
  min-height: 42px;
  padding: 0 16px;
  border: 1px solid rgba(0, 120, 212, 0.28);
  border-radius: 11px;
  background: rgba(0, 120, 212, 0.08);
  color: var(--blue);
  font-size: 12px;
  font-weight: 800;
  transition: background-color var(--motion-fast) var(--ease-standard), transform var(--motion-fast) var(--ease-standard);
}

.return-button:hover {
  transform: translateY(-1px);
  background: rgba(0, 120, 212, 0.14);
}

.return-button span {
  font-size: 17px;
}

.guide-layout {
  display: grid;
  grid-template-columns: 205px minmax(0, 1fr);
  align-items: start;
  gap: 18px;
  min-width: 0;
}

.guide-nav,
.guide-content {
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: 18px;
  background: var(--panel);
  box-shadow: var(--shadow);
}

.guide-nav {
  display: grid;
  gap: 5px;
  padding: 10px;
}

.guide-tab {
  display: grid;
  grid-template-columns: 26px minmax(0, 1fr) 16px;
  align-items: center;
  gap: 8px;
  min-height: 48px;
  padding: 8px 10px;
  border: 1px solid transparent;
  border-radius: 11px;
  background: transparent;
  color: var(--muted);
  text-align: left;
  font-size: 12px;
  font-weight: 700;
  transition: background-color var(--motion-fast) var(--ease-standard), color var(--motion-fast) var(--ease-standard), border-color var(--motion-fast) var(--ease-standard);
}

.guide-tab:hover {
  background: var(--surface);
  color: var(--ink);
}

.guide-tab.active {
  border-color: rgba(0, 120, 212, 0.18);
  background: rgba(0, 120, 212, 0.1);
  color: var(--blue);
}

.guide-tab:focus-visible,
.return-button:focus-visible,
.faq-item summary:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.tab-index {
  color: var(--soft-muted);
  font-size: 10px;
  font-variant-numeric: tabular-nums;
}

.tab-arrow {
  color: var(--soft-muted);
  font-size: 19px;
  line-height: 1;
  text-align: right;
}

.guide-tab.active .tab-arrow {
  color: var(--blue);
}

.guide-content {
  padding: clamp(18px, 3vw, 30px);
}

.guide-panel:focus-visible {
  outline: none;
  border-radius: 10px;
  box-shadow: var(--focus-ring);
}

.panel-heading {
  margin-bottom: 22px;
}

.panel-heading h3 {
  margin: 0 0 8px;
  color: var(--ink);
  font-size: 21px;
  letter-spacing: -0.02em;
}

.command-card,
.collection-card,
.notice-card,
.model-note {
  min-width: 0;
  margin-bottom: 14px;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: var(--surface);
}

.command-heading {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 13px 16px;
  border-bottom: 1px solid var(--line-soft);
  color: var(--ink);
  font-size: 12px;
}

.command-dot {
  width: 8px;
  height: 8px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: var(--blue);
  box-shadow: 0 0 0 4px rgba(0, 120, 212, 0.1);
}

.command-dot.teal {
  background: var(--teal);
  box-shadow: 0 0 0 4px color-mix(in srgb, var(--teal) 16%, transparent);
}

pre {
  max-width: 100%;
  margin: 0;
  padding: 16px;
  overflow-x: auto;
  background: color-mix(in srgb, var(--field-bg) 76%, var(--page-bg));
  color: var(--ink);
  font-family: Consolas, "Cascadia Code", "SFMono-Regular", monospace;
  font-size: 12px;
  line-height: 1.75;
  tab-size: 2;
  scrollbar-color: var(--soft-muted) transparent;
}

pre code {
  white-space: pre;
}

code {
  color: var(--navy);
  font-family: Consolas, "Cascadia Code", "SFMono-Regular", monospace;
  font-size: 0.94em;
}

.command-note,
.small-note {
  margin: 0;
  padding: 12px 16px;
  border-top: 1px solid var(--line-soft);
  color: var(--muted);
  font-size: 11px;
  line-height: 1.7;
  overflow-wrap: anywhere;
}

a {
  color: var(--blue);
  text-decoration-thickness: 1px;
  text-underline-offset: 3px;
}

.notice-card,
.model-note {
  padding: 15px 17px;
  border-color: color-mix(in srgb, var(--teal) 35%, var(--line));
  background: color-mix(in srgb, var(--teal) 8%, var(--panel));
}

.notice-card strong,
.model-note strong {
  display: block;
  margin-bottom: 6px;
  color: var(--ink);
  font-size: 12px;
}

.notice-card p,
.model-note p {
  margin: 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.7;
}

.action-list {
  display: grid;
  gap: 8px;
}

.action-item {
  display: grid;
  grid-template-columns: 40px minmax(0, 1fr);
  gap: 13px;
  padding: 15px;
  border: 1px solid var(--line);
  border-radius: 13px;
  background: var(--surface);
}

.action-mark {
  display: grid;
  width: 36px;
  height: 36px;
  place-items: center;
  border-radius: 11px;
  background: rgba(0, 120, 212, 0.1);
  color: var(--blue);
  font-size: 10px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.action-item h4,
.advanced-card h4,
.collection-card h4 {
  margin: 0 0 5px;
  color: var(--ink);
  font-size: 13px;
}

.action-item p,
.advanced-card p,
.collection-card > p,
.advanced-copy,
.docs-note {
  margin: 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.7;
  overflow-wrap: anywhere;
}

.metric-rules {
  display: grid;
  gap: 8px;
  margin-bottom: 16px;
}

.metric-rules p {
  margin: 0;
  padding: 12px 14px;
  border-left: 3px solid var(--teal);
  border-radius: 0 10px 10px 0;
  background: var(--surface);
  color: var(--muted);
  font-size: 12px;
  line-height: 1.7;
}

.metric-rules strong {
  color: var(--ink);
}

.metric-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 7px;
  margin: 0 0 16px;
  padding: 0;
  list-style: none;
  counter-reset: metric;
}

.metric-list li {
  display: grid;
  grid-template-columns: minmax(0, auto) minmax(0, 1fr);
  align-items: start;
  gap: 8px;
  min-width: 0;
  padding: 10px 11px;
  border: 1px solid var(--line-soft);
  border-radius: 10px;
  background: var(--surface);
}

.metric-list code {
  max-width: 100%;
  color: var(--blue);
  font-size: 10px;
  font-weight: 700;
  overflow-wrap: anywhere;
}

.metric-list span {
  color: var(--muted);
  font-size: 11px;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.model-note {
  margin-bottom: 0;
}

.flow-strip {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: clamp(8px, 3vw, 22px);
  margin-bottom: 12px;
  padding: 13px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface);
}

.flow-strip span {
  min-width: 74px;
  padding: 8px 12px;
  border-radius: 9px;
  background: rgba(0, 120, 212, 0.1);
  color: var(--blue);
  font-size: 12px;
  font-weight: 800;
  text-align: center;
}

.flow-strip span:nth-of-type(2) {
  background: color-mix(in srgb, var(--teal) 12%, transparent);
  color: var(--teal);
}

.flow-strip span:nth-of-type(3) {
  background: color-mix(in srgb, var(--violet) 12%, transparent);
  color: var(--violet);
}

.flow-strip b {
  color: var(--soft-muted);
  font-size: 16px;
}

.advanced-copy {
  margin-bottom: 15px;
}

.collection-card {
  padding: 15px 16px 0;
}

.collection-card > p:first-of-type {
  margin-bottom: 12px;
}

.collection-card pre {
  margin: 0 -16px;
}

.collection-card .small-note {
  margin: 0 -16px;
}

.advanced-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 9px;
  margin-bottom: 13px;
}

.advanced-card {
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface);
}

.doc-path {
  display: block;
  margin-top: 10px;
  color: var(--blue);
  font-size: 10px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.docs-note {
  padding-top: 12px;
  border-top: 1px solid var(--line-soft);
}

.faq-list {
  display: grid;
  gap: 8px;
}

.faq-item {
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface);
}

.faq-item summary {
  position: relative;
  padding: 14px 42px 14px 15px;
  color: var(--ink);
  font-size: 12px;
  font-weight: 800;
  cursor: pointer;
  list-style: none;
}

.faq-item summary::-webkit-details-marker {
  display: none;
}

.faq-item summary::after {
  position: absolute;
  top: 50%;
  right: 16px;
  color: var(--blue);
  content: "+";
  font-size: 20px;
  font-weight: 500;
  transform: translateY(-50%);
}

.faq-item[open] summary::after {
  content: "−";
}

.faq-item p {
  margin: 0;
  padding: 0 15px 15px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.75;
  overflow-wrap: anywhere;
}

.faq-item p code {
  overflow-wrap: anywhere;
}

@media (max-width: 1100px) {
  .guide-layout {
    grid-template-columns: 178px minmax(0, 1fr);
  }

  .advanced-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 900px) {
  .guide-layout {
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
  }

  .guide-nav {
    display: flex;
    gap: 6px;
    max-width: 100%;
    padding: 8px;
    overflow-x: auto;
    overscroll-behavior-x: contain;
    scrollbar-color: var(--soft-muted) transparent;
  }

  .guide-tab {
    display: flex;
    flex: 0 0 auto;
    gap: 8px;
    min-height: 40px;
    padding: 8px 12px;
  }

  .tab-index {
    display: none;
  }

  .tab-arrow {
    display: none;
  }
}

@media (max-width: 620px) {
  .guide-heading {
    align-items: flex-start;
    flex-direction: column;
    gap: 14px;
  }

  .guide-content {
    padding: 17px 14px;
  }

  .guide-tab {
    font-size: 11px;
  }

  .metric-list {
    grid-template-columns: minmax(0, 1fr);
  }

  .metric-list li {
    grid-template-columns: minmax(0, 1fr);
    gap: 4px;
  }

  .flow-strip {
    gap: 8px;
    padding: 10px 6px;
  }

  .flow-strip span {
    min-width: 0;
    flex: 1 1 0;
    padding: 8px 5px;
  }

  pre {
    max-width: 100%;
    overflow-x: auto;
    overscroll-behavior-x: contain;
    -webkit-overflow-scrolling: touch;
  }

  .action-item {
    grid-template-columns: 30px minmax(0, 1fr);
    gap: 9px;
    padding: 12px;
  }

  .action-mark {
    width: 28px;
    height: 28px;
    border-radius: 9px;
    font-size: 9px;
  }
}

@media (prefers-reduced-motion: reduce) {
  *,
  *::before,
  *::after {
    scroll-behavior: auto !important;
    transition-duration: 0.01ms !important;
  }
}
</style>
