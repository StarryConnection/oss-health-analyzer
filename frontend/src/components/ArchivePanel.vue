<template>
  <section class="archive-panel" aria-labelledby="archive-title">
    <div class="archive-heading">
      <div><p class="section-kicker">LOCAL CURATED BACKUP</p><h3 id="archive-title">成果备份与恢复</h3></div>
      <span>已选择 {{ selectedRuns.length }} / 32 个运行</span>
    </div>
    <p>勾选资料卡中的运行后生成 ZIP。归档保留成果身份、来源、指标和模型快照；私有仓库身份也会随成果保存，请选择合适的本地位置。</p>
    <p v-if="!nativeReady" class="archive-note">文件选择与保存需要桌面应用。浏览器可生成归档摘要；命令行可使用 <code>python -m project_health backup --help</code> 查看离线入口。</p>
    <p v-if="!actionAllowed" class="archive-note" role="status">{{ actionMessage || '请先读取工作区状态，等待分析任务和其他工作区操作完成。' }}</p>
    <div class="archive-actions">
      <button class="secondary-button" type="button" :disabled="busy || !actionAllowed || !selectedRuns.length || selectedRuns.length > 32" @click="prepareBackup">{{ busy === 'backup' ? '正在生成归档' : '生成所选归档' }}</button>
      <button class="secondary-button" type="button" :disabled="busy || !actionAllowed || !nativeReady" @click="chooseArchive">选择 ZIP 并预览恢复</button>
      <button v-if="preview && !restored" class="secondary-button" type="button" :disabled="cancelling || (busy !== '' && busy !== 'restore')" @click="cancelRestore">{{ cancelling ? '正在请求取消' : busy === 'restore' ? '取消恢复' : '取消预览' }}</button>
    </div>
    <p v-if="error" class="workspace-inline-alert" role="alert">{{ error }}</p>
    <p v-if="message" class="workspace-inline-success" role="status">{{ message }}</p>
    <section v-if="backup" class="archive-preview" aria-label="备份摘要">
      <h4>已生成归档摘要</h4>
      <p>{{ backup.run_count }} 个运行 · {{ backup.file_count }} 个成果文件 · ZIP {{ formatBytes(backup.archive_byte_count) }} · 解压成果 {{ formatBytes(backup.payload_byte_count) }}</p>
      <p class="archive-hash">SHA-256 <code>{{ backup.archive_sha256 }}</code></p>
      <ul><li v-for="run in backupRuns" :key="runIdentity(run)">{{ run.repo }} · {{ run.source_run_id }}<span v-if="run.schema_version === 2"> · {{ run.repository_identity.instance_url }}</span></li></ul>
      <p>保存标识 {{ backup.expires_in_seconds / 60 }} 分钟内有效，只能使用一次。取消或保存失败后请重新生成归档。</p>
      <button class="primary-button" type="button" :disabled="busy || !actionAllowed || !nativeReady" @click="saveBackup">{{ busy === 'save' ? '等待系统保存窗口' : '保存 ZIP 归档' }}</button>
    </section>
    <section v-if="preview" class="archive-preview" aria-labelledby="restore-preview-title">
      <h4 id="restore-preview-title">{{ archiveName }} 的恢复预览</h4>
      <p>目标工作区：{{ preview.target_workspace?.name }}。选择文件仅生成预览，确认后才写入当前工作区。</p>
      <p>{{ preview.summary.run_count }} 个运行 · 可新增 {{ preview.summary.copy_count }} · 内容相同 {{ preview.summary.unchanged_count }} · 冲突 {{ preview.summary.conflict_count }} · 无效 {{ preview.summary.invalid_count }} · {{ formatBytes(preview.summary.byte_count) }}</p>
      <p class="archive-hash">SHA-256 <code>{{ preview.archive_sha256 }}</code></p>
      <p v-if="preview.status === 'partial'" class="archive-note">只有符合条件的运行会恢复，冲突运行保留原内容。每个运行独立提交，已完成运行会保留。</p>
      <ul class="archive-run-list"><li v-for="run in preview.runs" :key="runIdentity(run)"><strong>{{ run.repo }} · {{ run.source_run_id }}</strong><span>{{ stateLabel(run.state) }}</span><small v-if="run.repository_identity">{{ run.repository_identity.instance_url }} · {{ run.repository_identity.repository_id }}</small><small v-for="item in run.errors" :key="item.code">{{ item.message }}</small></li></ul>
      <button v-if="!restored" class="primary-button" type="button" :disabled="busy || !actionAllowed || !preview.can_restore || commitAttempted" @click="restoreArchive">{{ busy === 'restore' ? '正在恢复，请等待完成结果' : '确认恢复到当前工作区' }}</button>
      <p v-if="commitAttempted && !restored && !busy" class="archive-note">本次提交已发出。请刷新资料库核对结果；需要再次恢复时，请重新选择归档并预览。</p>
    </section>
    <section v-if="restored" class="archive-preview" aria-live="polite">
      <h4>{{ resultLabel(restored.status) }}</h4>
      <p>新增 {{ restored.summary.imported_run_count }} · 内容相同 {{ restored.summary.unchanged_run_count }} · 冲突 {{ restored.summary.conflict_count }} · 无效 {{ restored.summary.invalid_count }} · 失败 {{ restored.summary.failed_run_count }} · 未处理 {{ restored.summary.not_processed_run_count }}</p>
      <p v-if="restored.error" class="archive-note">{{ restored.error.message }}</p>
      <ul class="archive-run-list"><li v-for="run in restored.runs" :key="runIdentity(run)"><strong>{{ run.repo }} · {{ run.source_run_id }}</strong><span>{{ stateLabel(run.state) }}</span><small v-for="item in run.errors" :key="item.code">{{ item.message }}</small></li></ul>
    </section>
  </section>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import { cancelCuratedArchive, prepareCuratedArchive, previewCuratedArchive, restoreCuratedArchive } from "../api.js";
import { runIdentity } from "../workspace.js";

const props = defineProps({
  selectedRuns: { type: Array, default: () => [] }, workspaceId: { type: String, default: "" },
  actionAllowed: { type: Boolean, default: false }, actionMessage: { type: String, default: "" }
});
const emit = defineEmits(["busy", "restored"]);
const backup = ref(null), backupRuns = ref([]), preview = ref(null), restored = ref(null);
const archiveName = ref(""), busy = ref(""), cancelling = ref(false), commitAttempted = ref(false);
const error = ref(""), message = ref(""), nativeReady = ref(false);
let generation = 0, controller = null, disposed = false;
const bridge = () => globalThis.window?.pywebview?.api;
function detectBridge() {
  nativeReady.value = typeof bridge()?.choose_archive_file === "function" && typeof bridge()?.save_curated_archive === "function";
}
function formatBytes(value) { return `${(Number(value) / 1024).toFixed(1)} KiB`; }
function stateLabel(state) {
  return ({ copy: "可新增", unchanged: "内容相同", conflict: "目标冲突", invalid: "校验失败", imported: "已新增", failed: "恢复失败", recovery_required: "需要检查暂存恢复", not_processed: "未处理" })[state] || "状态未知";
}
function resultLabel(state) {
  return ({ imported: "恢复已完成", unchanged: "目标内容已存在且一致", partial: "部分运行已处理，请核对明细", cancelled: "恢复已取消", failed: "恢复未完成" })[state] || "请核对恢复结果";
}
function clearScope() {
  const id = preview.value?.preview_id;
  generation++; controller?.abort(); controller = null;
  if (id && !restored.value) void cancelCuratedArchive(id).catch(() => {});
  backup.value = preview.value = restored.value = null; backupRuns.value = [];
  busy.value = ""; cancelling.value = commitAttempted.value = false;
  archiveName.value = error.value = message.value = ""; emit("busy", false);
}
async function perform(action, execute) {
  if (busy.value || !props.actionAllowed || !props.workspaceId) return;
  const scope = props.workspaceId, serial = ++generation;
  controller?.abort(); controller = new AbortController();
  const signal = controller.signal;
  const current = () => !disposed && serial === generation && scope === props.workspaceId && !signal.aborted;
  busy.value = action; emit("busy", true); error.value = message.value = "";
  try { await execute({ signal, current }); }
  catch (failure) { if (current()) error.value = failure?.message || "归档操作未完成，请重新选择并核对资料库。"; }
  finally { if (current()) { busy.value = ""; emit("busy", false); } }
}
function prepareBackup() {
  return perform("backup", async ({ signal, current }) => {
    const runs = structuredClone(props.selectedRuns.map((run) => ({ schema_version: run.schema_version ?? 1, repo: run.repo, source_run_id: run.source_run_id, ...(run.schema_version === 2 ? { repository_identity: { ...run.repository_identity } } : {}) })));
    backup.value = null; backupRuns.value = [];
    const result = await prepareCuratedArchive(runs, { signal });
    if (current()) { backup.value = result; backupRuns.value = runs; }
  });
}
function saveBackup() {
  const id = backup.value?.backup_id;
  if (!id || !nativeReady.value) return;
  return perform("save", async ({ current }) => {
    backup.value = null;
    const result = await bridge().save_curated_archive(id, "project-health-curated.zip");
    if (!current()) return;
    if (result?.status === "saved" || result?.status === "cancelled") message.value = result.message || "已取消保存。";
    else throw new Error(result?.message || "保存未完成，请重新生成归档。");
  });
}
function chooseArchive() {
  if (!nativeReady.value) return;
  return perform("preview", async ({ signal, current }) => {
    const oldId = preview.value?.preview_id;
    if (oldId && !restored.value) await cancelCuratedArchive(oldId, { signal });
    preview.value = restored.value = null; commitAttempted.value = false;
    const selected = await bridge().choose_archive_file();
    if (!current()) return;
    if (selected?.status === "cancelled") { message.value = "已取消选择归档。"; return; }
    if (selected?.status !== "selected" || !selected.selection_id) throw new Error(selected?.message || "归档选择未完成。");
    const result = await previewCuratedArchive(selected.selection_id, { signal });
    if (current()) { preview.value = result; archiveName.value = selected.name; }
    else if (result?.preview_id) void cancelCuratedArchive(result.preview_id).catch(() => {});
  });
}
function restoreArchive() {
  const id = preview.value?.preview_id;
  if (!id || !preview.value.can_restore || commitAttempted.value) return;
  return perform("restore", async ({ signal, current }) => {
    commitAttempted.value = true;
    const result = await restoreCuratedArchive(id, { signal });
    if (current()) { restored.value = result; emit("restored", result); }
  });
}
async function cancelRestore() {
  const id = preview.value?.preview_id, scope = props.workspaceId;
  if (!id || cancelling.value) return;
  const restoring = busy.value === "restore";
  cancelling.value = true;
  try {
    const result = await cancelCuratedArchive(id);
    if (disposed || scope !== props.workspaceId || preview.value?.preview_id !== id) return;
    if (restoring) message.value = result.status === "cancelling" ? "已请求取消，正在等待逐运行结果。" : "提交可能已结束，请等待结果并刷新资料库。";
    else { preview.value = null; message.value = "恢复预览已取消。"; }
  } catch (failure) { if (!disposed && scope === props.workspaceId) error.value = failure?.message || "取消请求未完成，请核对资料库。"; }
  finally { if (!disposed && scope === props.workspaceId) cancelling.value = false; }
}
watch(() => props.workspaceId, clearScope);
onMounted(() => { detectBridge(); globalThis.window?.addEventListener("pywebviewready", detectBridge); });
onBeforeUnmount(() => { disposed = true; clearScope(); globalThis.window?.removeEventListener("pywebviewready", detectBridge); });
</script>

<style scoped>
.archive-panel { margin: 1.2rem 0; padding: 1rem; border: 1px solid var(--line); border-radius: 12px; min-width: 0; }
.archive-heading, .archive-actions { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: .6rem; }
.archive-actions { justify-content: flex-start; }
.archive-preview { border-top: 1px solid var(--line); margin-top: 1rem; padding-top: .6rem; }
.archive-panel p, .archive-panel code, .archive-panel li { overflow-wrap: anywhere; }
.archive-panel h3, .archive-panel h4 { margin: .4rem 0; }
.archive-note { color: var(--muted); }
.archive-run-list { padding-left: 1.1rem; }
.archive-run-list li { margin: .6rem 0; }
.archive-run-list span { margin-left: .6rem; }
.archive-run-list small { display: block; }
</style>
