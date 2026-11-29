<template>
  <div ref="root" class="month-picker-wrap" :class="{ open }">
    <div class="month-picker-trigger-box">
      <button
        :id="id || undefined"
        ref="triggerButton"
        class="month-picker-trigger"
        :class="{ open, 'has-clear': canClear }"
        type="button"
        :disabled="disabled"
        :aria-label="ariaLabel || placeholder"
        aria-haspopup="dialog"
        :aria-expanded="open"
        @click.stop="toggle"
        @keydown="handleTriggerKeydown"
      >
        <span class="month-picker-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <rect x="3" y="4" width="18" height="17" rx="3" />
            <path d="M16 2v4M8 2v4M3 10h18" />
          </svg>
        </span>
        <span class="month-picker-value" :class="{ placeholder: !hasValue }">
          {{ displayLabel }}
        </span>
        <span class="month-picker-chevron" :class="{ rotated: open }" aria-hidden="true">⌄</span>
      </button>
      <button
        v-if="canClear"
        class="month-picker-clear-inline"
        type="button"
        aria-label="清除月份"
        title="清除月份"
        @click.stop="clearValue"
      >
        ✕
      </button>
    </div>

    <div
      v-if="open"
      class="month-picker-popover"
      role="dialog"
      :aria-label="ariaLabel || placeholder"
      @click.stop
    >
      <div class="month-picker-header">
        <button
          type="button"
          class="month-picker-year-btn"
          aria-label="上一年"
          @click="shiftYear(-1)"
        >
          ‹
        </button>
        <strong class="month-picker-year-label">{{ activeYear }} 年</strong>
        <button
          type="button"
          class="month-picker-year-btn"
          aria-label="下一年"
          @click="shiftYear(1)"
        >
          ›
        </button>
      </div>

      <p class="month-picker-hint">
        <template v-if="mode === 'range'">
          <span v-if="draftStart">已选起始 <strong>{{ draftStart }}</strong>，请点击结束月份</span>
          <span v-else-if="start && end">当前范围：<strong>{{ start }}</strong> 至 <strong>{{ end }}</strong>（点击重选起始月）</span>
          <span v-else>点击选择起始月份，再点击选择结束月份</span>
        </template>
        <template v-else>
          <span v-if="modelValue">当前已选：<strong>{{ modelValue }}</strong></span>
          <span v-else>请选择月份</span>
        </template>
      </p>

      <div class="month-picker-grid" role="grid" :aria-label="`${activeYear} 年月份网格`">
        <button
          v-for="month in monthCells"
          :key="month.ym"
          type="button"
          class="month-picker-cell"
          :class="{
            disabled: month.disabled,
            selected: month.isSelected,
            'range-start': month.isRangeStart,
            'range-end': month.isRangeEnd,
            'in-range': month.isInRange,
            today: month.isCurrentMonth
          }"
          :disabled="month.disabled"
          :aria-pressed="month.isSelected"
          @mouseenter="handleCellHover(month.ym)"
          @mouseleave="hoverPeriod = ''"
          @click="selectMonth(month.ym)"
        >
          {{ month.label }}
        </button>
      </div>

      <div class="month-picker-footer">
        <div class="month-picker-presets">
          <template v-if="mode === 'range'">
            <button type="button" class="month-picker-preset-btn" @click="applyRecentMonths(3)">近 3 月</button>
            <button type="button" class="month-picker-preset-btn" @click="applyRecentMonths(6)">近 6 月</button>
            <button type="button" class="month-picker-preset-btn" @click="applyRecentMonths(12)">近 12 月</button>
            <button type="button" class="month-picker-preset-btn" @click="applyCurrentYear">今年</button>
          </template>
          <template v-else>
            <button type="button" class="month-picker-preset-btn" :disabled="isMonthDisabled(currentYm)" @click="applySingleMonth(currentYm)">本月</button>
          </template>
        </div>
        <button
          v-if="clearable && hasValue"
          type="button"
          class="text-button month-picker-clear-btn"
          @click="clearValue"
        >
          清除
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { createPopoverMember } from "../popoverCoordinator.js";

const YM_PATTERN = /^\d{4}-(0[1-9]|1[0-2])$/;

const props = defineProps({
  id: {
    type: String,
    default: ""
  },
  mode: {
    type: String,
    default: "single",
    validator: (value) => value === "single" || value === "range"
  },
  modelValue: {
    type: String,
    default: ""
  },
  start: {
    type: String,
    default: ""
  },
  end: {
    type: String,
    default: ""
  },
  min: {
    type: String,
    default: ""
  },
  max: {
    type: String,
    default: ""
  },
  placeholder: {
    type: String,
    default: ""
  },
  disabled: {
    type: Boolean,
    default: false
  },
  clearable: {
    type: Boolean,
    default: false
  },
  ariaLabel: {
    type: String,
    default: ""
  }
});

const emit = defineEmits(["update:modelValue", "update:start", "update:end", "change"]);

const root = ref(null);
const triggerButton = ref(null);
const open = ref(false);
const draftStart = ref("");
const hoverPeriod = ref("");
const popover = createPopoverMember(() => {
  open.value = false;
});

const now = new Date();
const currentYm = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;

function parseYear(ym) {
  return YM_PATTERN.test(ym || "") ? Number(ym.slice(0, 4)) : null;
}

function initialYear() {
  if (props.mode === "range") {
    return parseYear(props.start) || parseYear(props.end) || parseYear(props.max) || now.getFullYear();
  }
  return parseYear(props.modelValue) || parseYear(props.max) || now.getFullYear();
}

const activeYear = ref(initialYear());

defineExpose({
  focus: () => triggerButton.value?.focus()
});

watch(open, (isOpen) => {
  if (isOpen) {
    popover.notifyOpen();
    activeYear.value = initialYear();
    draftStart.value = "";
    hoverPeriod.value = "";
  } else {
    draftStart.value = "";
    hoverPeriod.value = "";
  }
});

const effectivePlaceholder = computed(() => {
  if (props.placeholder) return props.placeholder;
  return props.mode === "range" ? "选择起始月 — 结束月" : "选择月份";
});

const hasValue = computed(() => {
  if (props.mode === "range") {
    return Boolean(props.start || props.end);
  }
  return Boolean(props.modelValue);
});

const canClear = computed(() => props.clearable && !props.disabled && hasValue.value);

const displayLabel = computed(() => {
  if (props.mode === "range") {
    if (props.start && props.end) return `${props.start} 至 ${props.end}`;
    if (props.start) return `${props.start} 至 …`;
    if (props.end) return `… 至 ${props.end}`;
    return effectivePlaceholder.value;
  }
  return props.modelValue || effectivePlaceholder.value;
});

function isMonthDisabled(ym) {
  if (YM_PATTERN.test(props.min || "") && ym < props.min) return true;
  if (YM_PATTERN.test(props.max || "") && ym > props.max) return true;
  return false;
}

const previewRange = computed(() => {
  if (props.mode !== "range") return { start: "", end: "" };
  if (draftStart.value) {
    const second = hoverPeriod.value || draftStart.value;
    return second < draftStart.value
      ? { start: second, end: draftStart.value }
      : { start: draftStart.value, end: second };
  }
  if (props.start && props.end) {
    return props.start <= props.end
      ? { start: props.start, end: props.end }
      : { start: props.end, end: props.start };
  }
  return { start: props.start || "", end: props.end || "" };
});

const monthCells = computed(() => {
  const { start: rStart, end: rEnd } = previewRange.value;
  const cells = [];
  for (let m = 1; m <= 12; m += 1) {
    const ym = `${activeYear.value}-${String(m).padStart(2, "0")}`;
    const isRangeStart = props.mode === "range" && rStart === ym;
    const isRangeEnd = props.mode === "range" && rEnd === ym;
    const isSelected = props.mode === "single"
      ? props.modelValue === ym
      : isRangeStart || isRangeEnd;
    const isInRange = props.mode === "range"
      && Boolean(rStart && rEnd)
      && ym > rStart
      && ym < rEnd;
    cells.push({
      ym,
      label: `${m}月`,
      disabled: isMonthDisabled(ym),
      isSelected,
      isRangeStart,
      isRangeEnd,
      isInRange,
      isCurrentMonth: ym === currentYm
    });
  }
  return cells;
});

function toggle() {
  if (props.disabled) return;
  open.value = !open.value;
}

function shiftYear(delta) {
  activeYear.value += delta;
}

function handleCellHover(ym) {
  if (props.mode === "range" && draftStart.value && !isMonthDisabled(ym)) {
    hoverPeriod.value = ym;
  }
}

function selectMonth(ym) {
  if (isMonthDisabled(ym)) return;
  if (props.mode === "single") {
    applySingleMonth(ym);
    return;
  }
  if (!draftStart.value) {
    draftStart.value = ym;
    hoverPeriod.value = ym;
    return;
  }
  const [startYm, endYm] = ym < draftStart.value ? [ym, draftStart.value] : [draftStart.value, ym];
  draftStart.value = "";
  hoverPeriod.value = "";
  emit("update:start", startYm);
  emit("update:end", endYm);
  emit("change", { start: startYm, end: endYm });
  open.value = false;
}

function applySingleMonth(ym) {
  if (isMonthDisabled(ym)) return;
  emit("update:modelValue", ym);
  emit("change", ym);
  open.value = false;
}

function addMonths(ym, delta) {
  const year = Number(ym.slice(0, 4));
  const monthIndex = Number(ym.slice(5, 7)) - 1 + delta;
  const targetYear = year + Math.floor(monthIndex / 12);
  const targetMonth = ((monthIndex % 12) + 12) % 12;
  return `${targetYear}-${String(targetMonth + 1).padStart(2, "0")}`;
}

function clampYm(ym) {
  let out = ym;
  if (YM_PATTERN.test(props.min || "") && out < props.min) out = props.min;
  if (YM_PATTERN.test(props.max || "") && out > props.max) out = props.max;
  return out;
}

function applyRecentMonths(count) {
  const anchor = YM_PATTERN.test(props.max || "") ? props.max : currentYm;
  const endYm = clampYm(anchor);
  const startYm = clampYm(addMonths(endYm, -(count - 1)));
  draftStart.value = "";
  hoverPeriod.value = "";
  emit("update:start", startYm);
  emit("update:end", endYm);
  emit("change", { start: startYm, end: endYm });
  open.value = false;
}

function applyCurrentYear() {
  const year = YM_PATTERN.test(props.max || "") ? Number(props.max.slice(0, 4)) : now.getFullYear();
  const startYm = clampYm(`${year}-01`);
  const endYm = clampYm(`${year}-12`);
  if (startYm > endYm) return;
  draftStart.value = "";
  hoverPeriod.value = "";
  emit("update:start", startYm);
  emit("update:end", endYm);
  emit("change", { start: startYm, end: endYm });
  open.value = false;
}

function clearValue() {
  draftStart.value = "";
  hoverPeriod.value = "";
  if (props.mode === "range") {
    emit("update:start", "");
    emit("update:end", "");
    emit("change", { start: "", end: "" });
  } else {
    emit("update:modelValue", "");
    emit("change", "");
  }
  open.value = false;
}

function handleTriggerKeydown(event) {
  if (props.disabled) return;
  if (event.key === "Escape" && open.value) {
    event.preventDefault();
    open.value = false;
  }
}

function handleDocumentClick(event) {
  if (open.value && root.value && !root.value.contains(event.target)) {
    open.value = false;
  }
}

function handleDocumentKeydown(event) {
  if (event.key === "Escape" && open.value) {
    open.value = false;
  }
}

onMounted(() => {
  document.addEventListener("click", handleDocumentClick);
  document.addEventListener("keydown", handleDocumentKeydown);
});

onBeforeUnmount(() => {
  popover.dispose();
  document.removeEventListener("click", handleDocumentClick);
  document.removeEventListener("keydown", handleDocumentKeydown);
});
</script>
