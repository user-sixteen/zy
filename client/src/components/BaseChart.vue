<script setup>
/** ECharts 轻量封装：自动初始化、响应配置变化、跟随容器尺寸重绘并在卸载时销毁。 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import echarts from '../utils/echarts'

const props = defineProps({
  option: { type: Object, required: true },
  height: { type: String, default: '280px' },
})
const container = ref(null)
let chart = null
let observer = null

/** 把最新 ECharts option 写入实例；notMerge 保证切换数据时无残留。 */
function render() {
  if (!chart) return
  chart.setOption(props.option, true)
}

onMounted(() => {
  chart = echarts.init(container.value, null, { renderer: 'canvas' })
  render()
  if ('ResizeObserver' in window) {
    observer = new ResizeObserver(() => chart?.resize())
    observer.observe(container.value)
  } else {
    window.addEventListener('resize', render)
  }
})
watch(() => props.option, render, { deep: true })
onBeforeUnmount(() => {
  observer?.disconnect()
  window.removeEventListener('resize', render)
  chart?.dispose()
  chart = null
})
</script>

<template><div ref="container" class="chart-container" :style="{ height }" /></template>

<style scoped>.chart-container { width: 100%; min-width: 0; }</style>

