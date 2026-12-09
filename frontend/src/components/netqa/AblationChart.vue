<template>
  <div class="space-y-4">
    <!-- 空态：评测产物不可用时明说，不画空框 -->
    <p v-if="!rows.length" class="text-xs p-3 rounded-lg border"
       style="background: var(--bg-tertiary); border-color: var(--border-default); color: var(--text-secondary)">
      评测产物为空，无法绘制消融图表。请先运行 netqa_eval.py 生成 netqa_eval_v1/results.json。
    </p>

    <template v-else>
      <!-- 图 1：检索质量（论文第 5 章核心图） -->
      <div class="space-y-1.5">
        <h4 class="text-xs font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
          检索质量指标（Recall / nDCG / PCR / DP）
        </h4>
        <div ref="qualityRef" class="netqa-ablation-chart" />
      </div>

      <!-- 图 2：检索开销 -->
      <div class="space-y-1.5">
        <h4 class="text-xs font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
          检索开销（上下文 Token 与平均延迟）
        </h4>
        <div ref="costRef" class="netqa-ablation-chart netqa-ablation-chart--cost" />
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts/core'
import { BarChart, LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'
import { useThemeStore } from '@/stores/theme'
import { buildCostOption, buildQualityOption, type AblationRow } from './ablationChart'

// 按需注册：只引柱状/折线 + 网格/提示/图例 + SVG 渲染器，
// 与 TokenUsageDashboard 同一套引入方式，不整包进 echarts。
echarts.use([BarChart, LineChart, GridComponent, TooltipComponent, LegendComponent, SVGRenderer])

defineOptions({ name: 'AblationChart' })

const props = defineProps<{ rows: AblationRow[] }>()

const themeStore = useThemeStore()

const qualityRef = ref<HTMLDivElement | null>(null)
const costRef = ref<HTMLDivElement | null>(null)
let qualityChart: echarts.ECharts | null = null
let costChart: echarts.ECharts | null = null
let resizeObserver: ResizeObserver | null = null

function renderAll() {
  if (!props.rows.length) return
  const isDark = themeStore.isDark

  if (qualityRef.value && !qualityChart) {
    qualityChart = echarts.init(qualityRef.value, undefined, { renderer: 'svg' })
  }
  qualityChart?.setOption(buildQualityOption(props.rows, isDark), true)

  if (costRef.value && !costChart) {
    costChart = echarts.init(costRef.value, undefined, { renderer: 'svg' })
  }
  costChart?.setOption(buildCostOption(props.rows, isDark), true)
}

function handleResize() {
  qualityChart?.resize()
  costChart?.resize()
}

// 主题切换：坐标轴色随亮/暗重绘（echarts 不吃 CSS 变量）
watch(() => themeStore.isDark, () => nextTick(renderAll))

// 数据变化（如重跑评测后抽屉重开）：同实例重绘，不反复 init
watch(
  () => props.rows,
  () => nextTick(renderAll),
  { deep: true },
)

onMounted(() => {
  nextTick(renderAll)
  const target = qualityRef.value ?? costRef.value
  if (target && typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => handleResize())
    resizeObserver.observe(target)
  }
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
  window.removeEventListener('resize', handleResize)
  qualityChart?.dispose()
  costChart?.dispose()
  qualityChart = null
  costChart = null
})
</script>

<style scoped>
.netqa-ablation-chart {
  width: 100%;
  height: 300px;
}
.netqa-ablation-chart--cost {
  height: 220px;
}
</style>
