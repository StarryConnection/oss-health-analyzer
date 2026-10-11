<template>
  <section class="diagnostic-panel" aria-labelledby="diagnostic-panel-title">
    <header class="diagnostic-panel__header">
      <div>
        <p class="diagnostic-panel__eyebrow">LOCAL DIAGNOSTICS</p>
        <h2 id="diagnostic-panel-title">脱敏诊断报告</h2>
      </div>
      <span class="diagnostic-panel__badge">仅本地生成</span>
    </header>

    <p class="diagnostic-panel__description">
      生成当前工作区的能力、任务分类和成果覆盖快照。报告不含令牌、路径、仓库身份或原始事件，也不会扫描目录或发起网络探测。
    </p>
    <p class="diagnostic-panel__unknown">
      缺少的信息会显示为“未知”。预览和保存使用同一份已冻结快照。
    </p>

    <div class="diagnostic-panel__actions" aria-label="诊断报告操作">
      <button
        type="button"
        class="primary-button"
        :disabled="!controlAvailable || !workspaceId || state.reading || state.saving"
        @click="refreshSnapshot"
      >
        {{ state.reading ? "正在生成…" : state.report ? "刷新快照" : "生成快照" }}
      </button>
      <button
        ref="previewButton"
        type="button"
        class="secondary-button"
        :disabled="!state.report || state.reading || state.saving"
        @click="openPreview"
      >
        预览 HTML
      </button>
      <button
        type="button"
        class="secondary-button"
        :disabled="!state.report || state.reading || state.saving"
        @click="saveSnapshot"
      >
        {{ state.saving ? "正在打开保存操作…" : "保存 HTML" }}
      </button>
    </div>

    <p v-if="!controlAvailable" class="diagnostic-panel__hint" role="status">
      当前工作区控制服务不可用；连接后可生成或刷新诊断快照。
    </p>
    <p v-else-if="!workspaceId" class="diagnostic-panel__hint" role="status">
      当前工作区身份尚未确认，读取成功后可生成诊断快照。
    </p>
    <p
      v-if="state.notice"
      class="diagnostic-panel__notice"
      :class="`diagnostic-panel__notice--${state.noticeKind || 'info'}`"
      :role="state.noticeKind === 'error' ? 'alert' : 'status'"
    >
      {{ state.notice }}
    </p>
    <p v-if="state.report" class="diagnostic-panel__timestamp">
      当前快照时间：{{ state.report.snapshot.generated_at === "unknown" ? "未知" : state.report.snapshot.generated_at }}
    </p>
    <p v-if="state.report && state.noticeKind === 'error'" class="diagnostic-panel__retained">
      显示的是上次成功生成的快照；请核对上方时间后再保存。
    </p>

    <dialog
      ref="previewDialog"
      class="diagnostic-preview"
      aria-labelledby="diagnostic-preview-title"
      @close="onPreviewClosed"
    >
      <div class="diagnostic-preview__layout">
        <header class="diagnostic-preview__header">
          <div>
            <p class="diagnostic-panel__eyebrow">FROZEN SNAPSHOT</p>
            <h3 id="diagnostic-preview-title">脱敏诊断报告预览</h3>
          </div>
          <button ref="closeButton" type="button" class="secondary-button" @click="closePreview">
            关闭预览
          </button>
        </header>
        <p class="diagnostic-panel__unknown">
          预览来自当前快照：不会自动刷新。按 Esc 或选择“关闭预览”返回。
        </p>
        <iframe
          class="diagnostic-preview__frame"
          title="脱敏诊断报告 HTML 预览"
          sandbox=""
          :srcdoc="state.report?.html || ''"
        ></iframe>
      </div>
    </dialog>
  </section>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from "vue";
import { createDiagnosticReportAction, saveDiagnosticHtmlArtifact } from "../diagnosticReportAction.js";

const props = defineProps({
  workspaceId: { type: String, default: "" },
  controlAvailable: { type: Boolean, default: false },
  readSnapshot: { type: Function, required: true }
});

const state = ref(null);
const previewDialog = ref(null);
const previewButton = ref(null);
const closeButton = ref(null);
let returnFocusTarget = null;

const action = createDiagnosticReportAction({
  getWorkspaceId: () => props.workspaceId,
  isControlAvailable: () => props.controlAvailable,
  readSnapshot: (options) => props.readSnapshot(options),
  save: (artifact) => saveDiagnosticHtmlArtifact(artifact),
  onState: (nextState) => { state.value = nextState; }
});
state.value = action.state;

async function refreshSnapshot() {
  await action.refresh();
}

async function saveSnapshot() {
  await action.save();
}

function openPreview(event) {
  const dialog = previewDialog.value;
  if (!state.value.report || !dialog || dialog.open || typeof dialog.showModal !== "function") return;
  returnFocusTarget = event?.currentTarget || previewButton.value;
  dialog.showModal();
  nextTick(() => closeButton.value?.focus());
}

function closePreview() {
  if (previewDialog.value?.open) previewDialog.value.close();
}

function onPreviewClosed() {
  const target = returnFocusTarget;
  returnFocusTarget = null;
  nextTick(() => {
    if (target?.isConnected) target.focus();
  });
}

watch(
  () => props.workspaceId,
  () => {
    action.invalidate();
    closePreview();
  },
  { flush: "sync" }
);

onBeforeUnmount(() => {
  action.dispose();
});
</script>

<style scoped>
.diagnostic-panel {
  display: grid;
  gap: 0.75rem;
  padding: 1.25rem;
  border: 1px solid var(--line);
  border-radius: 1rem;
  background: var(--surface-strong);
  color: var(--ink);
}

.diagnostic-panel__header,
.diagnostic-preview__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
}

.diagnostic-panel__header h2,
.diagnostic-preview__header h3 {
  margin: 0.1rem 0 0;
  color: var(--ink);
}

.diagnostic-panel__eyebrow {
  margin: 0;
  color: var(--muted);
  font-size: 0.68rem;
  font-weight: 700;
  letter-spacing: 0.12em;
}

.diagnostic-panel__badge {
  flex: 0 0 auto;
  padding: 0.3rem 0.6rem;
  border-radius: 999px;
  background: #eaf5ef;
  color: #26704a;
  font-size: 0.75rem;
  font-weight: 700;
}

.diagnostic-panel__description,
.diagnostic-panel__unknown,
.diagnostic-panel__hint,
.diagnostic-panel__timestamp,
.diagnostic-panel__retained {
  margin: 0;
  color: var(--muted);
  line-height: 1.55;
}

.diagnostic-panel__unknown,
.diagnostic-panel__hint,
.diagnostic-panel__timestamp,
.diagnostic-panel__retained {
  font-size: 0.88rem;
}

.diagnostic-panel__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem;
}

.diagnostic-panel__notice {
  margin: 0;
  padding: 0.65rem 0.8rem;
  border-radius: 0.65rem;
  background: #eff6ff;
  color: #1d4f91;
}

.diagnostic-panel__notice--error {
  background: #fff1f0;
  color: #9b2c24;
}

.diagnostic-panel__notice--success {
  background: #eaf5ef;
  color: #26704a;
}

.diagnostic-panel__retained {
  color: #8a4b12;
}

.diagnostic-preview {
  width: min(1100px, calc(100vw - 2rem));
  height: min(850px, calc(100dvh - 2rem));
  max-width: none;
  max-height: none;
  padding: 0;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 1rem;
  background: var(--surface-strong);
  color: var(--ink);
  box-shadow: 0 1.5rem 4rem rgb(15 23 42 / 28%);
}

.diagnostic-preview::backdrop {
  background: rgb(15 23 42 / 55%);
}

.diagnostic-preview__layout {
  display: grid;
  grid-template-rows: auto auto minmax(0, 1fr);
  gap: 0.8rem;
  height: 100%;
  padding: 1rem;
}

.diagnostic-preview__frame {
  width: 100%;
  height: 100%;
  min-height: 0;
  border: 1px solid #dce4ed;
  border-radius: 0.6rem;
  background: #fff;
}

@media (max-width: 640px) {
  .diagnostic-panel {
    padding: 1rem;
  }

  .diagnostic-panel__header,
  .diagnostic-preview__header {
    align-items: stretch;
  }

  .diagnostic-panel__actions > button {
    flex: 1 1 100%;
  }

  .diagnostic-preview__header {
    flex-direction: column;
  }

  .diagnostic-preview__header .secondary-button {
    align-self: flex-start;
  }
}
</style>
