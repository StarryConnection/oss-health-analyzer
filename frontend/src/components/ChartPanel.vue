<template>
  <section class="chart-panel panel">
    <div class="chart-heading">
      <div>
        <p class="section-kicker">MONTHLY VIEW</p>
        <h2>{{ title }}</h2>
        <p v-if="subtitle" class="chart-subtitle">{{ subtitle }}</p>
      </div>
    </div>
    <div v-if="empty" class="chart-empty">
      <span class="empty-icon">∅</span>
      <strong>暂无可展示数据</strong>
      <span>当前范围没有足够的月度记录。</span>
    </div>
    <div v-else ref="chartRoot" class="chart-canvas" :style="{ height }"></div>
  </section>
</template>

<script setup>
import * as echarts from "echarts";
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

const props = defineProps({
  title: {
    type: String,
    required: true
  },
  subtitle: {
    type: String,
    default: ""
  },
  option: {
    type: Object,
    required: true
  },
  empty: {
    type: Boolean,
    default: false
  },
  height: {
    type: String,
    default: "320px"
  }
});

const chartRoot = ref(null);
let chart = null;

function renderChart() {
  nextTick(() => {
    if (props.empty || !chartRoot.value) {
      if (chart) {
        chart.dispose();
        chart = null;
      }
      return;
    }
    if (!chart) {
      chart = echarts.init(chartRoot.value);
    }
    chart.setOption(props.option, true);
    chart.resize();
  });
}

function resizeChart() {
  if (chart) {
    chart.resize();
  }
}

watch(() => [props.option, props.empty], renderChart, { deep: true });

onMounted(() => {
  renderChart();
  window.addEventListener("resize", resizeChart);
});

onBeforeUnmount(() => {
  window.removeEventListener("resize", resizeChart);
  if (chart) {
    chart.dispose();
  }
});
</script>
