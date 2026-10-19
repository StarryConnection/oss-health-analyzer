import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import * as Vue from "vue";
import { parse } from "@vue/compiler-sfc";
import { compile } from "@vue/compiler-dom";
import { renderToString } from "@vue/server-renderer";

const { descriptor } = parse(readFileSync(new URL("../src/components/ArchivePanel.vue", import.meta.url), "utf8"));
const render = new Function("Vue", compile(descriptor.template.content, { mode: "function" }).code)(Vue);

for (const busy of ["", "restore", "preview", "backup", "save"]) {
  for (const cancelling of [false, true]) {
    test(`archive cancel renders an explicit boolean gate (busy=${busy || "idle"}, cancelling=${cancelling})`, async () => {
      const state = {
        selectedRuns: [], nativeReady: true, actionAllowed: true, actionMessage: "", busy, cancelling,
        preview: { summary: {}, runs: [], can_restore: true }, restored: null,
        backup: null, backupRuns: [], archiveName: "synthetic.zip", error: "", message: "", commitAttempted: false,
        prepareBackup() {}, chooseArchive() {}, cancelRestore() {}, saveBackup() {}, restoreArchive() {},
        formatBytes: () => "0 KiB", stateLabel: value => value, resultLabel: value => value
      };
      const html = await renderToString(Vue.createSSRApp({ render: () => render(state, []) }));
      const button = html.match(/<button[^>]*>正在请求取消<\/button>|<button[^>]*>取消(?:预览|恢复)<\/button>/)?.[0];
      assert.ok(button, html);
      assert.equal(/\sdisabled(?:[\s=>])/.test(button), cancelling || (busy !== "" && busy !== "restore"));
    });
  }
}
