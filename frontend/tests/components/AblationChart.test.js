import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import AblationChart from '@/components/netqa/AblationChart.vue'

/** echarts 在 jsdom 里没有真实画布，mock 掉四个子模块；
 *  用 vi.hoisted 保证工厂函数能拿到同一个实例对象。 */
const { chartInstance } = vi.hoisted(() => ({
  chartInstance: { setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() },
}))
vi.mock('echarts/core', () => ({
  use: vi.fn(),
  init: vi.fn(() => chartInstance),
  graphic: { LinearGradient: vi.fn() },
}))
vi.mock('echarts/charts', () => ({ BarChart: {}, LineChart: {} }))
vi.mock('echarts/components', () => ({
  GridComponent: {}, TooltipComponent: {}, LegendComponent: {},
}))
vi.mock('echarts/renderers', () => ({ SVGRenderer: {} }))

const ROWS = [
  { name: 'M0 (Dense Base)', mode: 'dense', recall_at_5: 0.5088, recall_at_10: 0.7695, ndcg_at_10: 0.5427, pcr: 0.65, dp: 0.44, avg_tokens: 1296.5, avg_latency_ms: 25.41 },
  { name: 'M1 (Hybrid Base)', mode: 'hybrid', recall_at_5: 0.5437, recall_at_10: 0.7793, ndcg_at_10: 0.5597, pcr: 0.6917, dp: 0.48, avg_tokens: 1291.4, avg_latency_ms: 88.55 },
  { name: 'M2 (Graph Expansion, undirected)', mode: 'graph', recall_at_5: 0.4008, recall_at_10: 0.7505, ndcg_at_10: 0.3915, pcr: 0.6917, dp: 0.48, avg_tokens: 1370.0, avg_latency_ms: 100.91 },
  { name: 'M3 (Ours - Contrastive)', mode: 'contrast', recall_at_5: 0.5437, recall_at_10: 0.7813, ndcg_at_10: 0.5564, pcr: 0.7, dp: 0.72, avg_tokens: 1291.4, avg_latency_ms: 107.98 },
  { name: 'M4 (Ours - Scaffolding)', mode: 'scaffold', recall_at_5: 0.4657, recall_at_10: 0.7668, ndcg_at_10: 0.4871, pcr: 0.6722, dp: 0.48, avg_tokens: 1321.9, avg_latency_ms: 110.27 },
  { name: 'M5 (Ours - Full System)', mode: 'full', recall_at_5: 0.4657, recall_at_10: 0.7688, ndcg_at_10: 0.4837, pcr: 0.6806, dp: 0.72, avg_tokens: 1321.9, avg_latency_ms: 120.16 },
]

describe('AblationChart 消融指标图表', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('空 rows 显示空态文案，不初始化 echarts', async () => {
    const echarts = await import('echarts/core')
    const wrapper = mount(AblationChart, {
      props: { rows: [] },
      global: { plugins: [createPinia()] },
    })
    expect(wrapper.text()).toContain('评测产物为空')
    expect(vi.mocked(echarts.init)).not.toHaveBeenCalled()
  })

  it('非空 rows 初始化两张图：质量图 6 组 series、开销图 2 个 series', async () => {
    const echarts = await import('echarts/core')
    const wrapper = mount(AblationChart, {
      props: { rows: ROWS },
      global: { plugins: [createPinia()] },
    })
    await flushPromises()
    expect(vi.mocked(echarts.init)).toHaveBeenCalledTimes(2)
    expect(chartInstance.setOption).toHaveBeenCalledTimes(2)
    const qualityOpt = chartInstance.setOption.mock.calls[0][0]
    const costOpt = chartInstance.setOption.mock.calls[1][0]
    expect(qualityOpt.series).toHaveLength(6)
    expect(costOpt.series).toHaveLength(2)
    expect(wrapper.text()).toContain('检索质量指标')
    expect(wrapper.text()).toContain('检索开销')
  })

  it('rows 变化后重绘（不新建实例，直接 setOption）', async () => {
    const echarts = await import('echarts/core')
    const wrapper = mount(AblationChart, {
      props: { rows: ROWS },
      global: { plugins: [createPinia()] },
    })
    await flushPromises()
    await wrapper.setProps({ rows: ROWS.slice(0, 3) })
    await flushPromises()
    // 仍只有初次两个实例，重绘走 setOption
    expect(vi.mocked(echarts.init)).toHaveBeenCalledTimes(2)
    expect(chartInstance.setOption.mock.calls.length).toBeGreaterThan(2)
  })

  it('卸载时两个实例都 dispose', async () => {
    const wrapper = mount(AblationChart, {
      props: { rows: ROWS },
      global: { plugins: [createPinia()] },
    })
    await flushPromises()
    wrapper.unmount()
    expect(chartInstance.dispose).toHaveBeenCalledTimes(2)
  })
})
