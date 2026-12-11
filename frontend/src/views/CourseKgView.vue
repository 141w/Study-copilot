<template>
  <div class="max-w-6xl mx-auto px-4 py-8 space-y-6">
    <!-- 课程绑定 netqa_v2_ed8 引擎时：自动切换到原生融入的双驱动治理台 / 只读知识地图 -->
    <NetQAGovernanceTabs
      v-if="isNetqaEngine"
      :course-id="courseId"
      :course-name="effectiveCourseName"
      :is-teacher="authStore.isTeacher"
      :initial-concept-query="initialConceptQuery"
    />

    <!-- 标准课程轻量图谱（保持既有 0-LLM 逻辑与单测完全兼容） -->
    <template v-else>
    <!-- Header -->
    <div class="bg-[var(--bg-secondary)] border border-[var(--border-default)] rounded-xl p-6 shadow-sm">
      <div class="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <router-link
            :to="'/courses/' + courseId"
            class="inline-flex items-center gap-1 text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <el-icon><ArrowLeft /></el-icon> 返回课程详情
          </router-link>
          <h1 class="text-2xl font-bold text-[var(--text-primary)] tracking-tight mt-2">
            {{ courseName }} · 知识图谱
          </h1>
          <p class="text-sm text-[var(--text-secondary)] mt-1">
            课程级教学概念图谱 · 0-LLM 词表标注 · 先修关系挖掘 · CQ 验证
          </p>
        </div>
        <div class="flex items-center gap-2">
          <el-button
            v-if="canBuild"
            type="primary"
            data-test="kg-build-button"
            :loading="building"
            :disabled="polling || (overview ? overview.doc_count === 0 : true)"
            @click="triggerBuild"
          >
            <el-icon class="mr-1"><TrendCharts /></el-icon>
            {{ overview && overview.built ? '重建图谱' : '构建图谱' }}
          </el-button>
        </div>
      </div>

      <!-- 指标 -->
      <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-6 pt-5 border-t border-[var(--border-default)]">
        <div class="bg-[var(--bg-primary)] p-3 rounded-lg border border-[var(--border-default)]">
          <div class="text-xs text-[var(--text-muted)]">本体概念</div>
          <div class="text-lg font-bold text-[var(--text-primary)] mt-0.5">{{ fmtInt(overview && overview.concept_count) }} 个</div>
          <div class="text-[11px] text-[var(--text-secondary)]">
            词表共 {{ fmtInt(overview && overview.seed_concept_count) }} 概念
          </div>
        </div>
        <div class="bg-[var(--bg-primary)] p-3 rounded-lg border border-[var(--border-default)]">
          <div class="text-xs text-[var(--text-muted)]">教学关系</div>
          <div class="text-lg font-bold text-[var(--text-primary)] mt-0.5">{{ fmtInt(overview && overview.relation_count) }} 条</div>
          <div class="text-[11px]" style="color: var(--color-success)">
            {{ fmtInt(overview && overview.active_relation_count) }} 条 active
          </div>
        </div>
        <div class="bg-[var(--bg-primary)] p-3 rounded-lg border border-[var(--border-default)]">
          <div class="text-xs text-[var(--text-muted)]">标注覆盖率</div>
          <div class="text-lg font-bold text-[var(--text-primary)] mt-0.5">{{ fmtPct(overview && overview.coverage) }}</div>
          <div class="text-[11px] text-[var(--text-secondary)]">
            {{ fmtInt(overview && overview.annotated_chunk_count) }} / {{ fmtInt(overview && overview.chunk_count) }} 切片
          </div>
        </div>
        <div class="bg-[var(--bg-primary)] p-3 rounded-lg border border-[var(--border-default)]">
          <div class="text-xs text-[var(--text-muted)]">CQ 能力问题</div>
          <div class="text-lg font-bold mt-0.5" style="color: var(--color-success)">
            {{ fmtInt(overview && overview.cq_passed) }} / {{ fmtInt(overview && overview.cq_total) }} PASS
          </div>
          <div class="text-[11px] text-[var(--text-muted)]">
            {{ overview && overview.built_at ? '构建于 ' + fmtTime(overview.built_at) : '尚未构建' }}
          </div>
        </div>
      </div>
    </div>

    <!-- 未构建 -->
    <div
      v-if="overview && !overview.built"
      class="rounded-xl border border-[var(--border-default)] bg-[var(--bg-secondary)] p-5 text-sm space-y-2"
      data-test="empty-state"
    >
      <div class="font-semibold text-[var(--text-primary)]">还没有图谱</div>
      <p class="text-[var(--text-secondary)]">
        点击「构建图谱」，系统会读取本课程 {{ fmtInt(overview.chunk_count) }} 个切片，
        用内置词表做 0-LLM 概念标注并挖掘教学关系。构建在后台进行，可离开页面。
      </p>
      <p v-if="overview.doc_count === 0" class="text-xs" style="color: var(--color-warning)">
        该课程还没有关联任何文档，请先在课程详情页关联文档。
      </p>
      <p
        v-if="overview.last_status === 'failed' && overview.last_error"
        class="text-xs break-all"
        style="color: var(--color-error)"
        data-test="build-error"
      >
        上次构建失败：{{ overview.last_error }}
      </p>
    </div>

    <!-- 过期 -->
    <div
      v-else-if="overview && overview.stale"
      class="rounded-xl border p-4 text-sm flex items-start gap-2"
      style="border-color: var(--border-default); background: var(--color-warning-light); color: var(--text-primary)"
      data-test="stale-banner"
    >
      <el-icon class="mt-0.5" style="color: var(--color-warning)"><WarningFilled /></el-icon>
      <div>课程文档在本次构建后发生过变化，图谱可能已过期。建议点击「重建图谱」。</div>
    </div>

    <!-- 词表领域限制 -->
    <div
      v-if="overview && overview.built && overview.concept_count === 0"
      class="rounded-xl border p-4 text-sm flex items-start gap-2"
      style="border-color: var(--border-default); background: var(--color-warning-light); color: var(--text-primary)"
      data-test="offtopic-banner"
    >
      <el-icon class="mt-0.5" style="color: var(--color-warning)"><WarningFilled /></el-icon>
      <div>
        构建成功，但本课程文档没有命中任何词表概念——当前内置词表仅覆盖《计算机网络》
        （{{ fmtInt(overview.seed_concept_count) }} 个概念），其他课程会得到空图谱。
      </div>
    </div>

    <!-- 构建中 -->
    <div
      v-if="polling"
      class="rounded-xl border border-[var(--border-default)] bg-[var(--bg-secondary)] p-4 text-sm flex items-center gap-2"
      data-test="building-banner"
    >
      <el-icon class="is-loading" style="color: var(--color-primary)"><Loading /></el-icon>
      <span class="text-[var(--text-secondary)]">构建中…（0-LLM 计算，通常数十秒内完成，可离开页面）</span>
    </div>

    <!-- 子图探查 -->
    <div
      v-if="overview && overview.built && overview.concept_count > 0"
      class="bg-[var(--bg-secondary)] border border-[var(--border-default)] rounded-xl p-5 shadow-sm space-y-4"
    >
      <div class="flex flex-wrap items-center gap-3">
        <span class="text-sm font-semibold text-[var(--text-primary)]">概念拓扑探查</span>
        <el-select
          v-model="seedConcept"
          filterable
          placeholder="选择或搜索概念"
          size="small"
          class="w-64"
          data-test="seed-select"
        >
          <el-option
            v-for="c in conceptOptions"
            :key="c.lexicon_id"
            :label="c.name + '（' + c.chunk_count + '）'"
            :value="c.lexicon_id"
          />
        </el-select>
        <el-radio-group v-model="hops" size="small" data-test="hops-group">
          <el-radio-button :value="1">1 跳</el-radio-button>
          <el-radio-button :value="2">2 跳</el-radio-button>
          <el-radio-button :value="3">3 跳</el-radio-button>
        </el-radio-group>
      </div>
      <OntologySubgraphCard
        v-if="seedConcept"
        :concepts="[seedConcept]"
        :hops="hops"
        mode="full"
        :endpoint="subgraphEndpoint"
        heading="【概念拓扑子图】"
        empty-text="该概念在当前课程图谱中没有邻接关系。"
      />
      <p v-else class="text-xs text-[var(--text-secondary)]">选择一个概念，查看它的先修与后继关系。</p>
    </div>

    <!-- 列表与 CQ -->
    <div
      v-if="overview && overview.built"
      class="bg-[var(--bg-secondary)] border border-[var(--border-default)] rounded-xl p-5 shadow-sm"
    >
      <el-tabs v-model="activeTab">
        <el-tab-pane :label="'概念列表 (' + conceptTotal + ')'" name="concepts">
          <div class="flex flex-wrap items-center gap-2 mb-3">
            <el-input
              v-model="conceptQuery"
              placeholder="按名称或词表 id 搜索"
              size="small"
              clearable
              class="w-56"
              @keyup.enter="reloadConcepts"
              @clear="reloadConcepts"
            />
            <el-select v-model="conceptType" size="small" clearable placeholder="全部类型" class="w-40" @change="reloadConcepts">
              <el-option v-for="t in CONCEPT_TYPES" :key="t" :label="t" :value="t" />
            </el-select>
            <span class="text-xs text-[var(--text-muted)]">按命中切片数排序</span>
          </div>
          <table class="w-full text-sm" data-test="concept-table">
            <thead>
              <tr class="text-left text-xs text-[var(--text-muted)] border-b border-[var(--border-default)]">
                <th class="py-2 pr-3 font-medium">概念</th>
                <th class="py-2 pr-3 font-medium">类型</th>
                <th class="py-2 pr-3 font-medium">命中切片</th>
                <th class="py-2 font-medium">别名</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="!conceptItems.length">
                <td colspan="4" class="py-6 text-center text-xs text-[var(--text-muted)]">暂无概念</td>
              </tr>
              <tr
                v-for="c in conceptItems"
                :key="c.lexicon_id"
                class="border-b border-[var(--border-default)] last:border-0"
              >
                <td class="py-2 pr-3">
                  <div class="text-[var(--text-primary)]">{{ c.name }}</div>
                  <div class="text-[11px] font-mono text-[var(--text-muted)]">{{ c.lexicon_id }}</div>
                </td>
                <td class="py-2 pr-3 text-xs text-[var(--text-secondary)]">{{ c.concept_type }}</td>
                <td class="py-2 pr-3 text-xs text-[var(--text-secondary)]">{{ c.chunk_count }}</td>
                <td class="py-2 text-xs text-[var(--text-muted)]">{{ (c.aliases || []).slice(0, 3).join(' / ') }}</td>
              </tr>
            </tbody>
          </table>
          <el-pagination
            v-if="conceptTotal > PAGE_SIZE"
            class="mt-3 justify-end"
            layout="prev, pager, next"
            :total="conceptTotal"
            :page-size="PAGE_SIZE"
            v-model:current-page="conceptPage"
            @current-change="loadConcepts"
          />
        </el-tab-pane>

        <el-tab-pane :label="'关系列表 (' + relationTotal + ')'" name="relations">
          <div class="flex flex-wrap items-center gap-2 mb-3">
            <el-select v-model="relationStatus" size="small" clearable placeholder="全部状态" class="w-36" @change="reloadRelations">
              <el-option label="active" value="active" />
              <el-option label="pending" value="pending" />
            </el-select>
            <el-select v-model="relationType" size="small" clearable placeholder="全部关系" class="w-48" @change="reloadRelations">
              <el-option v-for="t in RELATION_TYPES" :key="t" :label="t" :value="t" />
            </el-select>
          </div>
          <table class="w-full text-sm" data-test="relation-table">
            <thead>
              <tr class="text-left text-xs text-[var(--text-muted)] border-b border-[var(--border-default)]">
                <th class="py-2 pr-3 font-medium">来源 → 目标</th>
                <th class="py-2 pr-3 font-medium">关系</th>
                <th class="py-2 pr-3 font-medium">状态</th>
                <th class="py-2 pr-3 font-medium">置信度</th>
                <th class="py-2 font-medium">信号</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="!relationItems.length">
                <td colspan="5" class="py-6 text-center text-xs text-[var(--text-muted)]">暂无关系</td>
              </tr>
              <tr
                v-for="(r, i) in relationItems"
                :key="r.source_id + '-' + r.target_id + '-' + r.relation_type + '-' + i"
                class="border-b border-[var(--border-default)] last:border-0"
              >
                <td class="py-2 pr-3 text-[11px] text-[var(--text-secondary)]">
                  {{ conceptName(r.source_id) }} → {{ conceptName(r.target_id) }}
                </td>
                <td class="py-2 pr-3 text-xs text-[var(--text-primary)]">{{ r.relation_type }}</td>
                <td class="py-2 pr-3 text-xs">
                  <span :style="{ color: r.status === 'active' ? 'var(--color-success)' : 'var(--text-muted)' }">
                    {{ r.status }}
                  </span>
                </td>
                <td class="py-2 pr-3 text-xs text-[var(--text-secondary)]">{{ r.confidence.toFixed(2) }}</td>
                <td class="py-2 text-[11px] text-[var(--text-muted)]">{{ r.signal }}</td>
              </tr>
            </tbody>
          </table>
          <el-pagination
            v-if="relationTotal > PAGE_SIZE"
            class="mt-3 justify-end"
            layout="prev, pager, next"
            :total="relationTotal"
            :page-size="PAGE_SIZE"
            v-model:current-page="relationPage"
            @current-change="loadRelations"
          />
        </el-tab-pane>

        <el-tab-pane :label="'CQ 验证 (' + overview.cq_passed + '/' + overview.cq_total + ')'" name="cq">
          <p class="text-xs text-[var(--text-muted)] mb-3">
            能力问题（Competency Questions）是《计算机网络》口径的 20 项检查，
            非网络课程因概念缺失会判为 partial/fail，属预期而非图谱质量缺陷。
          </p>
          <div
            v-for="cq in overview.cq_report"
            :key="cq.cq"
            class="py-2 border-b border-[var(--border-default)] last:border-0 text-sm"
            data-test="cq-item"
          >
            <div class="flex items-center gap-2">
              <span class="font-mono text-xs text-[var(--text-muted)]">{{ cq.cq }}</span>
              <span class="text-[var(--text-primary)]">{{ cq.title }}</span>
              <span
                class="text-[11px] px-1.5 py-0.5 rounded"
                :style="{
                  color: cq.status === 'pass' ? 'var(--color-success)' : cq.status === 'partial' ? 'var(--color-warning)' : 'var(--color-error)',
                  background: 'var(--bg-primary)',
                }"
              >{{ cq.status }}</span>
            </div>
            <div v-if="cq.concepts_missing && cq.concepts_missing.length" class="text-[11px] text-[var(--text-muted)] mt-1">
              缺概念：{{ cq.concepts_missing.join('、') }}
            </div>
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import OntologySubgraphCard from '../components/netqa/OntologySubgraphCard.vue'
import NetQAGovernanceTabs from '../components/netqa/NetQAGovernanceTabs.vue'
import { ArrowLeft, Loading, TrendCharts, WarningFilled } from '../components/icons'
import api from '../services/api'
import { useCourseStore } from '../stores/course'
import { useAuthStore } from '../stores/auth'
import { getCourseOntologyEngine } from '../services/dualRole'

defineOptions({ name: 'CourseKgView' })

interface Overview {
  built: boolean
  stale: boolean
  doc_count: number
  chunk_count: number
  build_id: string | null
  status: string | null
  built_at: string | null
  concept_count: number
  relation_count: number
  active_relation_count: number
  annotated_chunk_count: number
  coverage: number
  cq_passed: number
  cq_total: number
  cq_report: Array<Record<string, unknown> & { cq: string; title: string; status: string; concepts_missing?: string[] }>
  seed_concept_count: number
  last_status: string | null
  last_error: string | null
}

interface ConceptItem {
  lexicon_id: string
  name: string
  concept_type: string
  aliases: string[]
  chunk_count: number
}

interface RelationItem {
  source_id: string
  target_id: string
  relation_type: string
  strength: string
  status: string
  confidence: number
  signal: string
  evidence_chunk_ids: string[]
}

const CONCEPT_TYPES = ['CONCEPT', 'ALGORITHM', 'HARDWARE', 'DATASTRUCTURE', 'STATE']
const RELATION_TYPES = [
  'PrerequisiteOf',
  'ContrastsWith',
  'PartOf',
  'ImplementedBy',
  'SolvesProblem',
]
const PAGE_SIZE = 10
const POLL_INTERVAL_MS = 2500
const POLL_MAX_TICKS = 120

const route = useRoute()
const courseStore = useCourseStore()
const authStore = useAuthStore()

const courseId = computed(() => route.params.id as string)
const courseName = computed(() => courseStore.currentCourse?.name || '课程')
const canBuild = computed(() => {
  const course = courseStore.currentCourse
  return Boolean(
    authStore.isTeacher ||
    course?.is_owner === true ||
    (authStore.user?.id && course?.owner_id === authStore.user.id)
  )
})
const detectedEngine = ref<'standard' | 'netqa_v2_ed8'>(
  route.query.engine === 'netqa_v2_ed8' ? 'netqa_v2_ed8' : 'standard'
)
const detectedCourseName = ref<string>(
  typeof route.query.name === 'string' ? route.query.name : ''
)
const initialConceptQuery = computed(() =>
  typeof route.query.concept === 'string' ? route.query.concept : ''
)
const isNetqaEngine = computed(
  () =>
    detectedEngine.value === 'netqa_v2_ed8' ||
    courseStore.currentCourse?.ontology_engine === 'netqa_v2_ed8'
)
const effectiveCourseName = computed(
  () => detectedCourseName.value || courseStore.currentCourse?.name || '计算机网络（第8版）'
)
const subgraphEndpoint = computed(
  () => '/courses/' + courseId.value + '/ontology/subgraph'
)

const overview = ref<Overview | null>(null)
const building = ref(false)
const polling = ref(false)
const activeTab = ref<'concepts' | 'relations' | 'cq'>('concepts')

const seedConcept = ref('')
const hops = ref(2)
const conceptOptions = ref<ConceptItem[]>([])

const conceptItems = ref<ConceptItem[]>([])
const conceptTotal = ref(0)
const conceptPage = ref(1)
const conceptQuery = ref('')
const conceptType = ref('')

const relationItems = ref<RelationItem[]>([])
const relationTotal = ref(0)
const relationPage = ref(1)
const relationStatus = ref('')
const relationType = ref('')

// 概念 id → 名称，供关系表展示（列表里只有 id）
const conceptNames = ref<Record<string, string>>({})

let pollTimer: ReturnType<typeof setInterval> | null = null
let pollTicks = 0

function fmtInt(value: unknown): string {
  const n = Number(value ?? 0)
  return Number.isFinite(n) ? String(Math.round(n)) : '0'
}

function fmtPct(value: unknown): string {
  const n = Number(value ?? 0)
  if (!Number.isFinite(n)) return '0%'
  return (n * 100).toFixed(1) + '%'
}

function fmtTime(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const pad = (x: number) => String(x).padStart(2, '0')
  return (
    d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) +
    ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes())
  )
}

function conceptName(id: string): string {
  return conceptNames.value[id] || id
}

async function loadOverview(): Promise<void> {
  const { data } = await api.get<Overview>('/courses/' + courseId.value + '/ontology')
  overview.value = data
}

async function loadConcepts(): Promise<void> {
  const { data } = await api.get('/courses/' + courseId.value + '/ontology/concepts', {
    params: {
      query: conceptQuery.value || undefined,
      concept_type: conceptType.value || undefined,
      limit: PAGE_SIZE,
      offset: (conceptPage.value - 1) * PAGE_SIZE,
    },
  })
  conceptItems.value = data.items || []
  conceptTotal.value = data.total || 0
  for (const item of conceptItems.value) {
    conceptNames.value[item.lexicon_id] = item.name
  }
}

async function loadRelations(): Promise<void> {
  const { data } = await api.get('/courses/' + courseId.value + '/ontology/relations', {
    params: {
      status: relationStatus.value || undefined,
      relation_type: relationType.value || undefined,
      limit: PAGE_SIZE,
      offset: (relationPage.value - 1) * PAGE_SIZE,
    },
  })
  relationItems.value = data.items || []
  relationTotal.value = data.total || 0
}

async function loadConceptOptions(): Promise<void> {
  const { data } = await api.get('/courses/' + courseId.value + '/ontology/concepts', {
    params: { limit: 200, offset: 0 },
  })
  conceptOptions.value = data.items || []
  for (const item of conceptOptions.value) {
    conceptNames.value[item.lexicon_id] = item.name
  }
  if (!seedConcept.value && conceptOptions.value.length) {
    seedConcept.value = conceptOptions.value[0].lexicon_id
  }
}

function reloadConcepts(): void {
  conceptPage.value = 1
  void loadConcepts()
}

function reloadRelations(): void {
  relationPage.value = 1
  void loadRelations()
}

function stopPolling(): void {
  if (pollTimer !== null) {
    clearInterval(pollTimer)
    pollTimer = null
  }
  polling.value = false
}

async function refreshAfterBuild(): Promise<void> {
  await loadOverview()
  if (overview.value && overview.value.built) {
    await Promise.all([loadConceptOptions(), loadConcepts(), loadRelations()])
  }
}

function startPolling(): void {
  if (pollTimer !== null) return
  polling.value = true
  pollTicks = 0
  pollTimer = setInterval(async () => {
    try {
      pollTicks += 1
      await loadOverview()
      const status = overview.value ? overview.value.status : null
      const stillRunning = status === 'pending' || status === 'running'
      if (!stillRunning) {
        stopPolling()
        await refreshAfterBuild()
        return
      }
      if (pollTicks >= POLL_MAX_TICKS) {
        stopPolling()
      }
    } catch {
      // 轮询失败不打断页面；下一轮继续
    }
  }, POLL_INTERVAL_MS)
}

async function triggerBuild(): Promise<void> {
  if (!canBuild.value) return
  building.value = true
  try {
    await api.post('/courses/' + courseId.value + '/ontology/build')
    await loadOverview()
    startPolling()
  } catch {
    // 409/网络错误由 axios 拦截器统一 toast，这里只恢复按钮状态
    await loadOverview()
  } finally {
    building.value = false
  }
}

onMounted(async () => {
  try {
    await courseStore.fetchCourse(courseId.value)
  } catch {
    // 课程信息拿不到时仍尝试加载图谱（越权会由后续请求 404）
  }
  if (authStore.isTeacher && !isNetqaEngine.value) {
    try {
      const eng = await getCourseOntologyEngine(courseId.value)
      detectedEngine.value = eng.ontology_engine
      if (eng.name) detectedCourseName.value = eng.name
    } catch {
      /* 保持 standard 兼容路径 */
    }
  }
  if (isNetqaEngine.value) {
    return
  }
  try {
    await loadOverview()
    // 刷新页面时若正有构建在跑（含「已有旧图谱 + 正在重建」），都要继续轮询
    if (overview.value && (overview.value.status === 'pending' || overview.value.status === 'running')) {
      startPolling()
    }
    if (overview.value && overview.value.built) {
      await Promise.all([loadConceptOptions(), loadConcepts(), loadRelations()])
    }
  } catch {
    // 首屏失败由拦截器提示
  }
})

onUnmounted(stopPolling)
</script>
