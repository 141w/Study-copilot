import { describe, it, expect } from 'vitest'
import {
  buildQualityOption,
  buildCostOption,
  MODE_BADGES,
  GROUP_COLORS,
  type AblationRow,
} from '@/components/netqa/ablationChart'

/** 与 netqa_eval_v1/results.json 同构的六组实测值（10-31 复核后的终值） */
const ROWS: AblationRow[] = [
  { name: 'M0 (Dense Base)', mode: 'dense', recall_at_5: 0.5088, recall_at_10: 0.7695, ndcg_at_10: 0.5427, pcr: 0.65, dp: 0.44, avg_tokens: 1296.5, avg_latency_ms: 25.41 },
  { name: 'M1 (Hybrid Base)', mode: 'hybrid', recall_at_5: 0.5437, recall_at_10: 0.7793, ndcg_at_10: 0.5597, pcr: 0.6917, dp: 0.48, avg_tokens: 1291.4, avg_latency_ms: 88.55 },
  { name: 'M2 (Graph Expansion, undirected)', mode: 'graph', recall_at_5: 0.4008, recall_at_10: 0.7505, ndcg_at_10: 0.3915, pcr: 0.6917, dp: 0.48, avg_tokens: 1370.0, avg_latency_ms: 100.91 },
  { name: 'M3 (Ours - Contrastive)', mode: 'contrast', recall_at_5: 0.5437, recall_at_10: 0.7813, ndcg_at_10: 0.5564, pcr: 0.7, dp: 0.72, avg_tokens: 1291.4, avg_latency_ms: 107.98 },
  { name: 'M4 (Ours - Scaffolding)', mode: 'scaffold', recall_at_5: 0.4657, recall_at_10: 0.7668, ndcg_at_10: 0.4871, pcr: 0.6722, dp: 0.48, avg_tokens: 1321.9, avg_latency_ms: 110.27 },
  { name: 'M5 (Ours - Full System)', mode: 'full', recall_at_5: 0.4657, recall_at_10: 0.7688, ndcg_at_10: 0.4837, pcr: 0.6806, dp: 0.72, avg_tokens: 1321.9, avg_latency_ms: 120.16 },
]

/** echarts option 是宽松结构体，测试里按需窄化取字段，避免 any */
type Opt = Record<string, unknown>
interface SeriesLike {
  name?: string
  type?: string
  yAxisIndex?: number
  data?: unknown[]
  itemStyle?: { color?: string }
}
const asSeries = (opt: Opt): SeriesLike[] => (opt.series as SeriesLike[] | undefined) ?? []
const axisData = (opt: Opt, key = 'xAxis'): unknown[] => {
  const axis = opt[key] as { data?: unknown[] } | undefined
  return axis?.data ?? []
}

describe('ablationChart 纯构建器', () => {
  describe('质量图：X=指标，series=实验组', () => {
    it('X 轴为五个质量指标，series 为六组且顺序 M0→M5', () => {
      const opt = buildQualityOption(ROWS, false) as unknown as Opt
      expect(axisData(opt)).toEqual(['Recall@5', 'Recall@10', 'nDCG@10', 'PCR 先修覆盖', 'DP 消歧精度'])
      const series = asSeries(opt)
      expect(series).toHaveLength(6)
      expect(series.map((s) => s.name)).toEqual([
        'M0 纯向量基线', 'M1 混合 RRF 基线', 'M2 无向图扩展（对照）',
        'M3 同位概念消歧', 'M4 先修认知支架', 'M5 完整系统',
      ])
    })

    it('每组 series.data 按指标顺序取本组五值（M5 行为 0.4657/0.7688/0.4837/0.6806/0.72）', () => {
      const opt = buildQualityOption(ROWS, false) as unknown as Opt
      expect(asSeries(opt)[5].data).toEqual([0.4657, 0.7688, 0.4837, 0.6806, 0.72])
    })

    it('M2 对照组用琥珀色、M5 完整系统用深绿，与子图卡语义色一致', () => {
      const opt = buildQualityOption(ROWS, false) as unknown as Opt
      const series = asSeries(opt)
      expect(series[2].itemStyle?.color).toBe(GROUP_COLORS.graph)
      expect(series[5].itemStyle?.color).toBe(GROUP_COLORS.full)
      expect(GROUP_COLORS.graph).not.toBe(GROUP_COLORS.full)
    })

    it('Y 轴固定 0~1：五个质量指标同为比率，不同 scale 会误导消融差异', () => {
      const opt = buildQualityOption(ROWS, false) as unknown as Opt
      const y = opt.yAxis as { min?: number; max?: number }
      expect(y.min).toBe(0)
      expect(y.max).toBe(1)
    })

    it('深色主题换浅色坐标轴色', () => {
      const light = buildQualityOption(ROWS, false) as unknown as Opt
      const dark = buildQualityOption(ROWS, true) as unknown as Opt
      const labelOf = (o: Opt) => (o.xAxis as { axisLabel?: { color?: string } }).axisLabel?.color
      expect(labelOf(light)).not.toBe(labelOf(dark))
      expect(labelOf(dark)).toContain('255, 255, 255')
    })
  })

  describe('开销图：X=实验组，Token 与延迟双轴', () => {
    it('X 轴为 M0→M5 徽章，两个 series 分别走左右轴', () => {
      const opt = buildCostOption(ROWS, false) as unknown as Opt
      expect(axisData(opt)).toEqual(['M0', 'M1', 'M2', 'M3', 'M4', 'M5'])
      const series = asSeries(opt)
      expect(series).toHaveLength(2)
      expect(series[0].name).toBe('平均 Token')
      expect(series[0].type).toBe('bar')
      expect(series[0].yAxisIndex).toBe(0)
      expect(series[1].name).toBe('平均延迟 (ms)')
      expect(series[1].type).toBe('line')
      expect(series[1].yAxisIndex).toBe(1)
      expect(opt.yAxis).toHaveLength(2)
    })

    it('Token 数据含 M2 峰值 1370、延迟数据含 M0 25.41', () => {
      const opt = buildCostOption(ROWS, false) as unknown as Opt
      const series = asSeries(opt)
      expect(series[0].data).toContain(1370.0)
      expect(series[1].data).toContain(25.41)
    })
  })

  describe('空数据与徽章映射', () => {
    it('空 rows 不抛错，series 为空数组', () => {
      const opt = buildQualityOption([], false) as unknown as Opt
      expect(asSeries(opt)).toEqual([])
    })

    it('MODE_BADGES 六档齐全，M2 对照组不可缺', () => {
      expect(Object.keys(MODE_BADGES)).toHaveLength(6)
      expect(MODE_BADGES.graph).toBe('M2')
      expect(MODE_BADGES.full).toBe('M5')
    })
  })
})
