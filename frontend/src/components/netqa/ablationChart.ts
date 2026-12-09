import type { EChartsCoreOption } from 'echarts/core'

/** 与 NetQAView 的 EvalRow 及 netqa_eval_v1/results.json 同构 */
export interface AblationRow {
  name: string
  mode: string
  recall_at_5: number
  recall_at_10: number
  ndcg_at_10: number
  pcr: number
  dp: number
  avg_tokens: number
  avg_latency_ms: number
}

/** 消融档位 → 徽章。与后端 router.ABLATION_MODES 同序，M2 是对照组，不可省。 */
export const MODE_BADGES: Record<string, string> = {
  dense: 'M0',
  hybrid: 'M1',
  graph: 'M2',
  contrast: 'M3',
  scaffold: 'M4',
  full: 'M5',
}

/** 消融档位 → 中文标签（与 NetQAView 档位选择器一致） */
const MODE_LABELS: Record<string, string> = {
  dense: '纯向量基线',
  hybrid: '混合 RRF 基线',
  graph: '无向图扩展（对照）',
  contrast: '同位概念消歧',
  scaffold: '先修认知支架',
  full: '完整系统',
}

/**
 * 实验组配色。语义与子图卡、支架卡对齐：
 * - M0/M1 基线用冷灰（对照组）；
 * - M2 无向图扩展（对照）用琥珀色——它是论文核心论据 M5 vs M2 的另一半；
 * - M3/M4/M5 本文方法用绿色渐深，M5 完整系统最深，一眼定位主结果。
 */
export const GROUP_COLORS: Record<string, string> = {
  dense: '#94a3b8',
  hybrid: '#64748b',
  graph: '#f59e0b',
  contrast: '#6ee7b7',
  scaffold: '#34d399',
  full: '#059669',
}

/** 质量图 X 轴：五个指标，全部为 0~1 比率 */
const QUALITY_METRICS = [
  { key: 'recall_at_5', label: 'Recall@5' },
  { key: 'recall_at_10', label: 'Recall@10' },
  { key: 'ndcg_at_10', label: 'nDCG@10' },
  { key: 'pcr', label: 'PCR 先修覆盖' },
  { key: 'dp', label: 'DP 消歧精度' },
] as const

function axisColors(isDark: boolean) {
  return {
    axis: isDark ? 'rgba(255, 255, 255, 0.45)' : 'rgba(0, 0, 0, 0.45)',
    split: isDark ? 'rgba(255, 255, 255, 0.06)' : 'rgba(0, 0, 0, 0.06)',
  }
}

function badgeOf(mode: string): string {
  return MODE_BADGES[mode] ?? mode.toUpperCase()
}

/**
 * 质量图：X 轴 = 五个质量指标，series = 六个实验组。
 * 这样每个指标下六根柱子并排，M5 vs M2（核心论据）与 M5 vs M1（混合基线）
 * 的差异逐指标可见；若按"X=实验组、series=指标"画，六组配色语义就丢了。
 */
export function buildQualityOption(rows: AblationRow[], isDark: boolean): EChartsCoreOption {
  const { axis, split } = axisColors(isDark)
  return {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      textStyle: { fontSize: 11 },
    },
    legend: {
      top: 0,
      textStyle: { color: axis, fontSize: 11 },
      itemWidth: 14,
      itemHeight: 9,
    },
    grid: { left: 44, right: 16, top: 40, bottom: 28 },
    xAxis: {
      type: 'category',
      data: QUALITY_METRICS.map((m) => m.label),
      axisLabel: { color: axis, fontSize: 11, interval: 0 },
      axisLine: { lineStyle: { color: split } },
      axisTick: { show: false },
    },
    // 五个指标同为 0~1 比率：固定量程，避免不同 scale 放大/缩小消融差异
    yAxis: {
      type: 'value',
      min: 0,
      max: 1,
      axisLabel: { color: axis, fontSize: 10, formatter: (v: number) => v.toFixed(2) },
      splitLine: { lineStyle: { color: split } },
    },
    series: rows.map((r) => {
      const badge = badgeOf(r.mode)
      return {
        name: `${badge} ${MODE_LABELS[r.mode] ?? r.name}`,
        type: 'bar' as const,
        barMaxWidth: 18,
        barGap: '12%',
        itemStyle: { color: GROUP_COLORS[r.mode] ?? '#64748b', borderRadius: [2, 2, 0, 0] },
        emphasis: { focus: 'series' as const },
        data: QUALITY_METRICS.map((m) => Number(r[m.key])),
      }
    }),
  }
}

/**
 * 开销图：X 轴 = 实验组，双 Y 轴——左 Token、右延迟（ms）。
 * Token 与延迟量级差一个数量级（1300 vs 120），共轴会把延迟压成一条平线。
 */
export function buildCostOption(rows: AblationRow[], isDark: boolean): EChartsCoreOption {
  const { axis, split } = axisColors(isDark)
  return {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      textStyle: { fontSize: 11 },
    },
    legend: { top: 0, textStyle: { color: axis, fontSize: 11 } },
    grid: { left: 52, right: 56, top: 40, bottom: 28 },
    xAxis: {
      type: 'category',
      data: rows.map((r) => badgeOf(r.mode)),
      axisLabel: { color: axis, fontSize: 11 },
      axisLine: { lineStyle: { color: split } },
      axisTick: { show: false },
    },
    yAxis: [
      {
        type: 'value',
        name: 'Token',
        nameTextStyle: { color: axis, fontSize: 10 },
        axisLabel: { color: axis, fontSize: 10 },
        splitLine: { lineStyle: { color: split } },
      },
      {
        type: 'value',
        name: 'ms',
        nameTextStyle: { color: axis, fontSize: 10 },
        axisLabel: { color: axis, fontSize: 10 },
        splitLine: { show: false },
      },
    ],
    series: [
      {
        name: '平均 Token',
        type: 'bar',
        yAxisIndex: 0,
        barMaxWidth: 26,
        itemStyle: { color: '#6366f1', borderRadius: [3, 3, 0, 0] },
        data: rows.map((r) => r.avg_tokens),
      },
      {
        name: '平均延迟 (ms)',
        type: 'line',
        smooth: true,
        symbolSize: 6,
        lineStyle: { width: 2, color: '#f59e0b' },
        itemStyle: { color: '#f59e0b' },
        yAxisIndex: 1,
        data: rows.map((r) => r.avg_latency_ms),
      },
    ],
  }
}
