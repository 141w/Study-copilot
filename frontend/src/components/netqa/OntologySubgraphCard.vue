<template>
  <div class="netqa-subgraph rounded-xl p-5 shadow-sm space-y-3">
    <div class="flex items-center justify-between gap-3 flex-wrap">
      <div class="flex items-center gap-2 font-semibold text-sm" style="color: var(--color-primary)">
        <span class="w-2 h-2 rounded-full" style="background: var(--color-primary)"></span>
        {{ heading }}{{ headline }}
      </div>
      <span class="text-xs" style="color: var(--text-muted)">{{ metaText }}</span>
    </div>

    <!-- 档位不启用拓扑：直接说明，而不是画一张空图 -->
    <p v-if="!enabled" class="text-xs" style="color: var(--text-secondary)">
      当前档位（{{ mode.toUpperCase() }}）不启用本体拓扑扩展，因此没有可回溯的路径。
      切到 M2 / M3 / M4 / M5 可看到图扩展与先修回溯的差异。
    </p>

    <p v-else-if="loading" class="text-xs" style="color: var(--text-muted)">正在沿本体拓扑取局部子图…</p>

    <p
      v-else-if="notFoundHint"
      class="text-xs px-3 py-2 rounded-lg border"
      style="background: var(--bg-tertiary); border-color: var(--border-default); color: var(--text-secondary)"
      data-test="subgraph-not-found"
    >
      {{ notFoundHint }}
    </p>

    <p v-else-if="error" class="text-xs break-all" style="color: var(--color-error)">{{ error }}</p>

    <p v-else-if="!layout.nodes.length" class="text-xs" style="color: var(--text-secondary)">
      {{ emptyText }}
    </p>

    <template v-else>
      <div class="overflow-x-auto">
        <svg
          :viewBox="`0 0 ${layout.width} ${layout.height}`"
          class="netqa-subgraph-svg"
          role="img"
          :aria-label="`本体拓扑子图，${layout.nodes.length} 个概念、${layout.edges.length} 条关系`"
        >
          <defs>
            <marker
              :id="arrowId"
              viewBox="0 0 10 10"
              refX="9"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 0 0 L 10 5 L 0 10 z" fill="var(--color-success)" />
            </marker>
          </defs>

          <!-- 列标题：先修 / 命中 / 后继 / 邻接 -->
          <text
            v-for="col in layout.columns"
            :key="`col-${col.role}`"
            :x="col.x"
            :y="18"
            text-anchor="middle"
            font-size="11"
            fill="var(--text-muted)"
          >{{ col.label }}</text>

          <!-- 边 -->
          <line
            v-for="(e, i) in layout.edges"
            :key="`e-${i}`"
            :x1="e.x1"
            :y1="e.y1"
            :x2="e.x2"
            :y2="e.y2"
            :stroke="e.color"
            :stroke-width="e.width"
            :stroke-dasharray="e.dashed ? '5 4' : undefined"
            :marker-end="e.arrow ? `url(#${arrowId})` : undefined"
            :opacity="e.dimmed ? 0.15 : 0.75"
          />

          <!-- 节点 -->
          <g
            v-for="n in layout.nodes"
            :key="n.id"
            class="netqa-subgraph-node"
            :class="{ 'is-dimmed': n.dimmed }"
            :transform="`translate(${n.x}, ${n.y})`"
            role="button"
            tabindex="0"
            @click="selectNode(n.id)"
            @keydown.enter="selectNode(n.id)"
            @mouseenter="hovered = n.id"
            @mouseleave="hovered = ''"
            @focus="hovered = n.id"
            @blur="hovered = ''"
          >
            <title>{{ n.name }}（{{ n.type }} · {{ n.hop }} 跳）</title>
            <circle v-if="n.isSeed" r="13" fill="none" :stroke="n.color" stroke-width="1.5" opacity="0.5" />
            <circle r="8" :fill="n.color" :stroke="n.isSeed ? 'var(--bg-secondary)' : 'none'" stroke-width="2" />
            <text
              y="26"
              text-anchor="middle"
              font-size="11"
              :fill="n.isSeed ? 'var(--text-primary)' : 'var(--text-secondary)'"
              :font-weight="n.isSeed ? 600 : 400"
            >{{ n.label }}</text>
          </g>
        </svg>
      </div>

      <!-- 图例 -->
      <div class="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11px]" style="color: var(--text-muted)">
        <span class="flex items-center gap-1">
          <svg width="18" height="6"><line x1="0" y1="3" x2="18" y2="3" stroke="var(--color-success)" stroke-width="2" /></svg>
          先修 PrerequisiteOf（有向）
        </span>
        <span class="flex items-center gap-1">
          <svg width="18" height="6"><line x1="0" y1="3" x2="18" y2="3" stroke="var(--color-warning)" stroke-width="2" stroke-dasharray="5 4" /></svg>
          易混 ContrastsWith
        </span>
        <span class="flex items-center gap-1">
          <svg width="18" height="6"><line x1="0" y1="3" x2="18" y2="3" stroke="var(--text-muted)" stroke-width="1.5" /></svg>
          其他关系
        </span>
        <span>· 点击节点查看概念详情并联动证据卡</span>
      </div>

      <!-- 选中概念详情：数据全部来自子图响应，不额外请求 -->
      <div
        v-if="selectedNode"
        class="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] px-3 py-2 rounded-lg border"
        style="background: var(--bg-primary); border-color: var(--border-default); color: var(--text-secondary)"
      >
        <span class="font-semibold" style="color: var(--text-primary)">{{ selectedNode.name }}</span>
        <span>{{ selectedNode.type }}</span>
        <span>{{ selectedNode.hop }} 跳</span>
        <span v-if="selectedNode.chunk_count">{{ selectedNode.chunk_count }} 个切片命中</span>
        <span v-if="selectedNode.section_path">{{ selectedNode.section_path }}</span>
        <span class="font-mono" style="color: var(--text-muted)">{{ selectedNode.id }}</span>
      </div>

      <p v-if="truncated" class="text-[11px]" style="color: var(--color-warning)">
        子图已截断：共 {{ totalNodes }} 个邻域概念，仅显示最近 {{ layout.nodes.length }} 个（防止全图退化成毛球）。
      </p>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import api from '../../services/api'

defineOptions({ name: 'OntologySubgraphCard' })

interface SubgraphNode {
  id: string
  name: string
  type: string
  section_path?: string | null
  chunk_count?: number
  hop: number
  role: 'seed' | 'prerequisite' | 'successor' | 'neighbor'
}

interface SubgraphEdge {
  source: string
  target: string
  type: string
  confidence?: number
  status?: string
  strength?: string
}

interface SubgraphResponse {
  seeds: string[]
  nodes: SubgraphNode[]
  edges: SubgraphEdge[]
  hops: number
  truncated?: boolean
  total_nodes?: number
}

const props = withDefaults(
  defineProps<{
    /** 作为子图种子的本体概念 id */
    concepts?: string[]
    /** 可选按自然语言概念关键词查子图（当 concepts 为空时生效） */
    query?: string
    /** 消融档位（产品侧复用本组件时保持默认 full，仅影响标题文案） */
    mode?: string
    hops?: number
    /** 子图接口地址；默认实验通道，产品侧传 /courses/{id}/ontology/subgraph */
    endpoint?: string
    /** 卡片标题前缀 */
    heading?: string
    /** 无子图时的说明文案 */
    emptyText?: string
  }>(),
  {
    concepts: () => [],
    query: '',
    hops: 2,
    mode: 'full',
    endpoint: '/experimental/netqa/ontology/subgraph',
    heading: '【本体拓扑子图】',
    emptyText: '本次提问未链接到本体概念，无子图可画。',
  },
)

const emit = defineEmits<{ (e: 'select', conceptId: string): void }>()

/** 只有用到图结构的档位才画图；M0/M1 是纯向量/混合基线，没有拓扑可回溯 */
const TOPOLOGY_MODES = new Set(['graph', 'contrast', 'scaffold', 'full'])
const enabled = computed(() => TOPOLOGY_MODES.has(props.mode))

const graph = ref<SubgraphResponse | null>(null)
const loading = ref(false)
const error = ref('')
const notFoundHint = ref('')
const hovered = ref('')
const selected = ref('')
const arrowId = `netqa-arrow-${Math.random().toString(36).slice(2, 9)}`

const TYPE_COLORS: Record<string, string> = {
  CONCEPT: 'var(--color-primary)',
  ALGORITHM: 'var(--color-success)',
  HARDWARE: 'var(--color-warning)',
  DATASTRUCTURE: 'var(--color-info)',
  STATE: 'var(--color-error)',
}

const ROLE_ORDER: SubgraphNode['role'][] = ['prerequisite', 'seed', 'successor', 'neighbor']
const ROLE_LABELS: Record<SubgraphNode['role'], string> = {
  prerequisite: '先修（向上回溯）',
  seed: '本次命中',
  successor: '后继',
  neighbor: '邻接',
}

const headline = computed(() => {
  if (!enabled.value) return '本档位未启用'
  if (props.mode === 'graph') return '无向 2 跳邻域（M2 对照组，不区分方向）'
  return `沿 PrerequisiteOf 定向回溯 ≤${props.hops} 跳`
})

const metaText = computed(() => {
  const nodes = graph.value?.nodes
  const edges = graph.value?.edges
  if (!Array.isArray(nodes) || !Array.isArray(edges)) return ''
  return `${nodes.length} 概念 · ${edges.length} 关系`
})

const selectedNode = computed(() => {
  if (!selected.value) return null
  return graph.value?.nodes.find((n) => n.id === selected.value) ?? null
})

function selectNode(id: string) {
  selected.value = selected.value === id ? '' : id
  emit('select', selected.value)
}

const truncated = computed(() => Boolean(graph.value?.truncated))
const totalNodes = computed(() => graph.value?.total_nodes ?? 0)

/** 固定分层布局：按角色分列，列内按跳数+名称排序，纵向均分。
 *  刻意不用力导向——答辩现场力导向会抖、每次刷新形状都不同。 */
const layout = computed(() => {
  const g = graph.value
  if (!g || !g.nodes.length) {
    return { nodes: [], edges: [], columns: [], width: 600, height: 200 }
  }

  const COL_WIDTH = 150
  const ROW_HEIGHT = 58
  const PAD_X = 90
  const PAD_TOP = 40
  /** 单列最多放几行；超出则折成子列，避免 25 个邻接概念把图拉到 1500px 高 */
  const MAX_ROWS = 7

  const groups = new Map<SubgraphNode['role'], SubgraphNode[]>()
  for (const role of ROLE_ORDER) groups.set(role, [])
  for (const n of g.nodes) {
    const role = (groups.has(n.role) ? n.role : 'neighbor') as SubgraphNode['role']
    groups.get(role)!.push(n)
  }
  for (const list of groups.values()) {
    list.sort((a, b) => a.hop - b.hop || a.name.localeCompare(b.name, 'zh-CN'))
  }

  const activeRoles = ROLE_ORDER.filter((r) => (groups.get(r)?.length ?? 0) > 0)

  // 每个角色折成若干子列（每列 ≤ MAX_ROWS 行），子列按角色顺序横向排开
  const slots: { role: SubgraphNode['role']; items: SubgraphNode[] }[] = []
  for (const role of activeRoles) {
    const list = groups.get(role)!
    for (let i = 0; i < list.length; i += MAX_ROWS) {
      slots.push({ role, items: list.slice(i, i + MAX_ROWS) })
    }
  }

  const maxRows = Math.max(1, ...slots.map((s) => s.items.length))
  const height = Math.max(240, PAD_TOP + maxRows * ROW_HEIGHT + 30)
  const width = Math.max(560, PAD_X * 2 + (slots.length - 1) * COL_WIDTH)

  const pos = new Map<string, { x: number; y: number }>()
  slots.forEach((slot, slotIdx) => {
    const x = slots.length === 1 ? width / 2 : PAD_X + slotIdx * COL_WIDTH
    const totalH = (slot.items.length - 1) * ROW_HEIGHT
    const startY = PAD_TOP + (height - PAD_TOP - 30 - totalH) / 2
    slot.items.forEach((n, i) => pos.set(n.id, { x, y: startY + i * ROW_HEIGHT }))
  })

  // 列标题：同一角色的多个子列只标一次，标在首个子列上
  const columns = activeRoles.map((role) => {
    const firstIdx = slots.findIndex((s) => s.role === role)
    return { role, x: slots.length === 1 ? width / 2 : PAD_X + firstIdx * COL_WIDTH, label: ROLE_LABELS[role] }
  })

  const nodes = g.nodes.map((n) => {
    const p = pos.get(n.id) ?? { x: width / 2, y: height / 2 }
    const isSeed = n.role === 'seed'
    return {
      id: n.id,
      name: n.name,
      type: n.type,
      hop: n.hop,
      chunk_count: n.chunk_count ?? 0,
      section_path: n.section_path ?? '',
      x: p.x,
      y: p.y,
      isSeed,
      color: TYPE_COLORS[n.type] ?? 'var(--color-primary)',
      label: n.name.length > 9 ? `${n.name.slice(0, 8)}…` : n.name,
      dimmed: Boolean(hovered.value) && hovered.value !== n.id && !isAdjacent(n.id),
    }
  })

  const nodeById = new Map(nodes.map((n) => [n.id, n]))
  const edges = g.edges
    .map((e) => {
      const a = nodeById.get(e.source)
      const b = nodeById.get(e.target)
      if (!a || !b) return null
      const isPrereq = e.type === 'PrerequisiteOf'
      const isContrast = e.type === 'ContrastsWith'
      return {
        x1: a.x,
        y1: a.y,
        x2: b.x,
        y2: b.y,
        color: isPrereq ? 'var(--color-success)' : isContrast ? 'var(--color-warning)' : 'var(--text-muted)',
        width: isPrereq || isContrast ? 2 : 1.5,
        dashed: isContrast,
        arrow: isPrereq,
        dimmed: Boolean(hovered.value) && hovered.value !== e.source && hovered.value !== e.target,
      }
    })
    .filter((e): e is NonNullable<typeof e> => Boolean(e))

  const allEdges = g.edges
  function isAdjacent(id: string): boolean {
    return allEdges.some(
      (e) =>
        (e.source === hovered.value && e.target === id) ||
        (e.target === hovered.value && e.source === id),
    )
  }

  return { nodes, edges, columns, width, height }
})

async function load() {
  graph.value = null
  error.value = ''
  notFoundHint.value = ''
  selected.value = ''
  const hasConcepts = props.concepts.length > 0
  const trimmedQuery = props.query.trim()
  if (!enabled.value || (!hasConcepts && !trimmedQuery)) return

  loading.value = true
  try {
    const params: Record<string, string | number> = { hops: props.hops }
    if (hasConcepts) {
      params.concepts = props.concepts.join(',')
    } else {
      params.query = trimmedQuery
    }
    const { data } = await api.get<SubgraphResponse>(props.endpoint, {
      params,
      silentError: true,
    })
    // 形状校验：接口异常返回 {} 时不能让下游 computed 抛错
    graph.value =
      data && Array.isArray(data.nodes) && Array.isArray(data.edges)
        ? data
        : { seeds: [], nodes: [], edges: [], hops: props.hops }
  } catch (err) {
    const e = err as { response?: { status?: number; data?: { detail?: string } }; message?: string }
    if (e?.response?.status === 400) {
      notFoundHint.value = '未匹配到本体概念，请换更具体的概念词'
    } else {
      error.value = e?.response?.data?.detail || e?.message || String(err)
    }
  } finally {
    loading.value = false
  }
}

watch(() => [props.concepts.join(','), props.query, props.mode, props.hops], load, { immediate: true })
</script>

<style scoped>
.netqa-subgraph {
  background: var(--bg-secondary);
  border: 1px solid var(--border-default);
}
.netqa-subgraph-svg {
  width: 100%;
  min-width: 520px;
  height: auto;
  display: block;
}
.netqa-subgraph-node {
  cursor: pointer;
  transition: opacity 0.15s ease;
}
.netqa-subgraph-node:hover circle,
.netqa-subgraph-node:focus circle {
  filter: brightness(1.15);
}
.netqa-subgraph-node:focus {
  outline: none;
}
.netqa-subgraph-node.is-dimmed {
  opacity: 0.35;
}
</style>
