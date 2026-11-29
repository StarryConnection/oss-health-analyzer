<template>
  <div ref="root" class="fluent-select-wrap" :class="{ open }">
    <button
      :id="id || undefined"
      ref="triggerButton"
      class="fluent-select"
      :class="{ open }"
      type="button"
      :disabled="disabled"
      :title="selectedOption?.title || undefined"
      :aria-label="ariaLabel || undefined"
      aria-haspopup="listbox"
      :aria-expanded="open"
      @click.stop="toggle"
      @keydown="handleTriggerKeydown"
    >
      <span class="fluent-select-value" :class="{ placeholder: !selectedOption }">
        {{ selectedOption?.label || placeholder }}
      </span>
      <span class="fluent-select-chevron" :class="{ rotated: open }">⌄</span>
    </button>

    <div
      v-if="open"
      class="fluent-select-menu"
      role="listbox"
      :aria-label="ariaLabel || placeholder"
      @click.stop
    >
      <button
        v-for="(option, index) in options"
        :key="String(option.value)"
        class="fluent-select-option"
        :class="{ selected: isSelected(option), focused: index === focusedIndex }"
        type="button"
        :title="option.title || undefined"
        role="option"
        :aria-selected="isSelected(option)"
        @mouseenter="focusedIndex = index"
        @click="choose(option)"
      >
        <span>{{ option.label }}</span>
        <span v-if="isSelected(option)" class="fluent-select-check">✓</span>
      </button>
      <span v-if="!options.length" class="fluent-select-empty">暂无可选项</span>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { createPopoverMember } from "../popoverCoordinator.js";

const props = defineProps({
  id: {
    type: String,
    default: ""
  },
  modelValue: {
    type: [String, Number],
    default: ""
  },
  options: {
    type: Array,
    default: () => []
  },
  placeholder: {
    type: String,
    default: "请选择"
  },
  ariaLabel: {
    type: String,
    default: ""
  },
  disabled: {
    type: Boolean,
    default: false
  }
});

const emit = defineEmits(["update:modelValue", "change"]);
const root = ref(null);
const triggerButton = ref(null);
const open = ref(false);
const focusedIndex = ref(-1);
const popover = createPopoverMember(() => {
  open.value = false;
});

defineExpose({
  focus: () => triggerButton.value?.focus()
});

const selectedOption = computed(
  () => props.options.find((option) => String(option.value) === String(props.modelValue)) || null
);

watch(open, (isOpen) => {
  if (!isOpen) {
    focusedIndex.value = -1;
    return;
  }
  popover.notifyOpen();
  const selectedIndex = props.options.findIndex(
    (option) => String(option.value) === String(props.modelValue)
  );
  focusedIndex.value = selectedIndex >= 0 ? selectedIndex : 0;
  nextTick(() => {
    const selected = root.value?.querySelector(".fluent-select-option.selected");
    selected?.scrollIntoView({ block: "nearest" });
  });
});

function isSelected(option) {
  return String(option.value) === String(props.modelValue);
}

function toggle() {
  if (props.disabled) {
    return;
  }
  open.value = !open.value;
}

function choose(option) {
  emit("update:modelValue", option.value);
  emit("change", option.value);
  open.value = false;
}

function moveFocus(offset) {
  if (!props.options.length) {
    return;
  }
  const nextIndex =
    focusedIndex.value < 0
      ? 0
      : (focusedIndex.value + offset + props.options.length) % props.options.length;
  focusedIndex.value = nextIndex;
  nextTick(() => {
    const options = root.value?.querySelectorAll(".fluent-select-option");
    options?.[nextIndex]?.scrollIntoView({ block: "nearest" });
  });
}

function handleTriggerKeydown(event) {
  if (props.disabled) {
    return;
  }
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    if (!open.value) {
      open.value = true;
    } else {
      if (focusedIndex.value >= 0) {
        choose(props.options[focusedIndex.value]);
      }
    }
    return;
  }
  if (event.key === "ArrowDown") {
    event.preventDefault();
    if (!open.value) {
      open.value = true;
    } else {
      moveFocus(1);
    }
    return;
  }
  if (event.key === "ArrowUp") {
    event.preventDefault();
    if (!open.value) {
      open.value = true;
    } else {
      moveFocus(-1);
    }
    return;
  }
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

onMounted(() => {
  document.addEventListener("click", handleDocumentClick);
});

onBeforeUnmount(() => {
  popover.dispose();
  document.removeEventListener("click", handleDocumentClick);
});
</script>
