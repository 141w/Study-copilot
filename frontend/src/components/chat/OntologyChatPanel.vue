<template>
  <div class="flex-1 min-h-0 flex flex-col bg-[var(--bg-primary)]">
    <!-- 课程本体工具栏 -->
    <div class="px-4 sm:px-6 py-2.5 border-b border-[var(--border-default)] bg-[var(--bg-secondary)]/60 flex flex-wrap items-center gap-3 text-xs">
      <div class="flex items-center gap-1.5">
        <span class="text-[var(--text-muted)]">绑定课程：</span>
        <el-select
          v-model="selectedCourseId"
          size="small"
          placeholder="选择课程（默认计算机网络）"
          clearable
          class="w-52"
        >
          <el-option
            v-for="c in courseOptions"
            :key="c.id"
            :label="c.name"
            :value="c.id"
          />
        </el-select>
      </div>

      <!-- 教师可调试消融模式，学生默认 full(M5) -->
      <div v-if="isTeacher" class="flex items-center gap-1.5">
        <span class="text-[var(--text-muted)]">检索模式：</span>
        <el-select v-model="retrievalMode" size="small" class="w-44">
          <el-option label="M5 · 完整本体引导 (full)" value="full" />
          <el-option label="M4 · 先修支架 (scaffold)" value="scaffold" />
          <el-option label="M3 · 易混对比 (contrast)" value="contrast" />
          <el-option label="M2 · 无向图扩展 (graph)" value="graph" />
          <el-option label="M1 · 混合检索 (hybrid)" value="hybrid" />
          <el-option label="M0 · 稠密向量 (dense)" value="dense" />
        </el-select>
      </div>

      <!-- 教师可切换语料范围（默认第8版五源 v2 + 库内动态本体 + G3+ 支架） -->
      <div v-if="isTeacher" class="flex items-center gap-1.5">
        <span class="text-[var(--text-muted)]">语料范围：</span>
        <el-select v-model="corpusScope" size="small" class="w-48" data-test="corpus-scope-select">
          <el-option label="第8版五源 (netqa_v2_ed8)" value="v2_ed8" />
          <el-option label="全部语料 (含v1课件/真题)" value="all" />
          <el-option label="v1 冻结基线 (slides)" value="v1" />
        </el-select>
      </div>

      <el-switch
        v-model="comparePureLlm"
        size="small"
        active-text="同题对比纯大模型 (G0)"
        data-test="compare-pure-llm-switch"
      />

      <el-button
        v-if="turns.length > 0"
        size="small"
        plain
        class="ml-auto"
        @click="clearTurns"
      >
        清空问答
      </el-button>
    </div>

    <!-- 对话主体 -->
    <div ref="scrollRef" class="flex-1 overflow-y-auto px-4 sm:px-6 py-6">
      <div v-if="turns.length === 0" class="max-w-3xl mx-auto text-center py-12 space-y-5">
        <div class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs border border-[var(--border-default)] bg-[var(--bg-secondary)] text-[var(--text-secondary)]">
          <span>《计算机网络（第8版）》课程本体引导 · GraphRAG</span>
        </div>
        <h2 class="text-xl font-semibold text-[var(--text-primary)]">
          带先修认知支架与易混辨析矩阵的课程智能问答
        </h2>
        <p class="text-sm text-[var(--text-muted)] max-w-xl mx-auto leading-relaxed">
          系统沿教学本体先修 DAG 定向回溯 ≤2 跳前置机理，遇易混概念自动组装横向对比表；
          开启上方「同题对比纯大模型」可直观比较有无本体约束的解答差异。
        </p>

        <div class="flex flex-wrap justify-center gap-2 pt-2">
          <button
            v-for="p in quickPresets"
            :key="p.label"
            type="button"
            class="px-3 py-1.5 text-xs rounded-full border border-[var(--border-default)] bg-[var(--surface-card)] text-[var(--text-secondary)] hover:border-[var(--color-primary)] hover:text-[var(--text-primary)] transition-colors cursor-pointer"
            @click="sendQuestion(p.query)"
          >
            {{ p.label }}
          </button>
        </div>
      </div>

      <div v-else class="max-w-5xl mx-auto space-y-6">
        <div
          v-for="turn in turns"
          :key="turn.id"
          class="space-y-4"
        >
          <!-- 学生/教师提问气泡 -->
          <div class="flex justify-end">
            <div class="max-w-2xl px-4 py-2.5 rounded-2xl rounded-tr-sm bg-[var(--color-primary)] text-[var(--text-inverse)] text-sm leading-relaxed">
              {{ turn.query }}
            </div>
          </div>

          <!-- 命中概念与元信息条 -->
          <div
            v-if="turn.meta"
            class="flex flex-wrap items-center gap-2 text-xs px-1"
          >
            <span class="text-[var(--text-muted)]">命中本体概念：</span>
            <span
              v-for="cid in turn.meta.query_concepts"
              :key="cid"
              class="px-2 py-0.5 rounded bg-[var(--bg-secondary)] border border-[var(--border-default)] text-[var(--text-primary)]"
            >
              {{ turn.meta.concept_names?.[cid] || cid }}
            </span>
            <span
              v-if="turn.meta.has_scaffold"
              class="px-2 py-0.5 rounded bg-[var(--color-success-light)] text-[var(--color-success)]"
            >
              先修支架 ({{ turn.meta.scaffold_concepts?.length || 0 }})
            </span>
            <span
              v-if="turn.meta.has_contrast"
              class="px-2 py-0.5 rounded bg-[var(--color-primary-light)] text-[var(--color-primary)]"
            >
              易混对比矩阵
            </span>
            <span
              v-if="turn.meta.llm_config_source"
              class="ml-auto text-[11px] text-[var(--text-muted)]"
            >
              模型配置：{{ configSourceLabel(turn.meta.llm_config_source) }}
            </span>
          </div>

          <!-- 回答区（单栏本体回答 / 双栏同题对比纯大模型） -->
          <div
            class="grid gap-4"
            :class="turn.comparePure ? 'grid-cols-1 lg:grid-cols-2' : 'grid-cols-1'"
          >
            <!-- 左侧：本体引导 GraphRAG 回答 -->
            <div class="card p-5 space-y-3 border border-[var(--border-default)]">
              <div class="flex items-center justify-between border-b border-[var(--border-default)] pb-2.5">
                <div class="flex items-center gap-2">
                  <span class="text-xs font-semibold text-[var(--text-primary)]">
                    本体引导 GraphRAG（{{ turn.mode.toUpperCase() }}）
                  </span>
                  <span v-if="turn.loading" class="text-[11px] text-[var(--text-muted)] animate-pulse">
                    生成中…
                  </span>
                </div>
                <el-button
                  v-if="turn.meta && turn.meta.query_concepts?.length"
                  size="small"
                  text
                  @click="turn.showSubgraph = !turn.showSubgraph"
                >
                  {{ turn.showSubgraph ? '收起认知子图' : '展开认知子图' }}
                </el-button>
              </div>

              <div v-if="turn.error" class="text-xs text-[var(--color-error)] p-3 rounded-lg bg-[var(--color-error-light)]">
                {{ turn.error }}
              </div>
              <div
                v-else
                class="prose prose-sm max-w-none text-sm leading-relaxed text-[var(--text-primary)] whitespace-pre-wrap"
                v-html="renderMarkdown(turn.answer)"
              />

              <!-- 认知子图联动 -->
              <div v-if="turn.showSubgraph && turn.meta?.query_concepts?.length" class="pt-3 border-t border-[var(--border-default)]">
                <OntologySubgraphCard
                  :concepts="turn.meta.query_concepts"
                  :hops="2"
                  mode="full"
                  endpoint="/experimental/netqa/ontology/subgraph"
                  heading="【本次问答 · 认知先修与对比子图】"
                />
              </div>

              <!-- 证据切片溯源 -->
              <div
                v-if="turn.meta?.sources?.length"
                class="pt-3 border-t border-[var(--border-default)] space-y-1.5"
              >
                <div class="text-[11px] font-medium text-[var(--text-muted)]">
                  课程语料溯源切片 ({{ turn.meta.sources.length }})
                </div>
                <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <div
                    v-for="src in turn.meta.sources.slice(0, 4)"
                    :key="src.id"
                    class="p-2.5 rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-default)] text-xs"
                  >
                    <div class="font-medium text-[var(--text-primary)] truncate">{{ src.title }}</div>
                    <div class="text-[11px] text-[var(--text-muted)] mt-0.5 line-clamp-2">{{ src.content }}</div>
                  </div>
                </div>
              </div>
            </div>

            <!-- 右侧：纯大模型对比 (G0 llm_only) -->
            <div
              v-if="turn.comparePure"
              class="card p-5 space-y-3 border border-dashed border-[var(--border-default)] bg-[var(--bg-secondary)]/40"
              data-test="pure-llm-panel"
            >
              <div class="flex items-center justify-between border-b border-[var(--border-default)] pb-2.5">
                <span class="text-xs font-semibold text-[var(--text-secondary)]">
                  纯大模型基线（G0 · 无检索无本体）
                </span>
                <span v-if="turn.pureLoading" class="text-[11px] text-[var(--text-muted)] animate-pulse">
                  生成中…
                </span>
              </div>
              <div v-if="turn.pureError" class="text-xs text-[var(--color-error)] p-3 rounded-lg bg-[var(--color-error-light)]">
                {{ turn.pureError }}
              </div>
              <div
                v-else
                class="prose prose-sm max-w-none text-sm leading-relaxed text-[var(--text-secondary)] whitespace-pre-wrap"
                v-html="renderMarkdown(turn.pureAnswer)"
              />
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 底部输入框 -->
    <div class="border-t border-[var(--border-default)] bg-[var(--bg-secondary)] px-4 sm:px-6 py-3">
      <div class="max-w-4xl mx-auto flex items-end gap-2">
        <el-input
          v-model="inputText"
          type="textarea"
          :autosize="{ minRows: 1, maxRows: 4 }"
          placeholder="输入《计算机网络（第8版）》课程问题（Enter 发送，Shift+Enter 换行）..."
          @keydown.enter.exact.prevent="handleSubmit"
        />
        <el-button
          v-if="isBusy"
          type="danger"
          plain
          @click="stopCurrent"
        >
          停止
        </el-button>
        <el-button
          v-else
          type="primary"
          :disabled="!inputText.trim()"
          @click="handleSubmit"
        >
          发送
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { useMarkdown } from '../../composables/useMarkdown'
import OntologySubgraphCard from '../netqa/OntologySubgraphCard.vue'
import {
  streamNetqaAsk,
  listPublicCourses,
  type NetQAAskMeta,
  type NetQAAskRequest,
} from '../../services/dualRole'
import { useCourseStore } from '../../stores/course'

const props = defineProps<{
  isTeacher: boolean
  initialCourseId?: string
  initialQuery?: string
}>()

interface OntologyTurn {
  id: string
  query: string
  mode: string
  comparePure: boolean
  loading: boolean
  answer: string
  error: string | null
  meta: NetQAAskMeta | null
  showSubgraph: boolean
  pureLoading: boolean
  pureAnswer: string
  pureError: string | null
}

const { renderMarkdown } = useMarkdown()
const courseStore = useCourseStore()

const scrollRef = ref<HTMLElement | null>(null)
const inputText = ref('')
const selectedCourseId = ref<string>(props.initialCourseId || '')
const retrievalMode = ref<'dense' | 'hybrid' | 'graph' | 'contrast' | 'scaffold' | 'full'>('full')
const corpusScope = ref<'v2_ed8' | 'all' | 'v1'>('v2_ed8')
const comparePureLlm = ref(false)
const turns = ref<OntologyTurn[]>([])
const courseOptions = ref<{ id: string; name: string }[]>([])

let abortCtrl: AbortController | null = null

const isBusy = computed(() => turns.value.some(t => t.loading || t.pureLoading))

const quickPresets = [
  { label: 'TCP 拥塞控制与先修机理', query: '请结合前置机理讲解 TCP 拥塞控制的慢开始与拥塞避免机制。' },
  { label: 'TCP vs UDP 易混辨析', query: '请系统对比 TCP 与 UDP 协议在连接性、可靠性、开销与适用场景上的差异。' },
  { label: '电路交换 vs 分组交换', query: '电路交换、报文交换与分组交换的核心区别是什么？' },
  { label: 'ARP 与 MAC/IP 寻址协作', query: '主机跨网段通信时，ARP 协议如何配合 IP 地址与 MAC 地址完成转发？' },
]

function configSourceLabel(src: string): string {
  if (src === 'user') return '个人配置'
  if (src === 'teacher') return '课程教师共享'
  if (src === 'system') return '系统默认'
  return '未配置'
}

function resolveCorpusAskParams(): Pick<
  NetQAAskRequest,
  'corpus_version' | 'source_type' | 'concept_index_source' | 'include_weak_scaffold'
> {
  if (corpusScope.value === 'v1') {
    return {
      corpus_version: 'netqa_v3,netqa_exam_v1',
      source_type: 'slides',
      concept_index_source: 'file',
      include_weak_scaffold: false,
    }
  }
  if (corpusScope.value === 'all') {
    return {
      corpus_version: null,
      source_type: null,
      concept_index_source: 'db',
      include_weak_scaffold: true,
    }
  }
  return {
    corpus_version: 'netqa_v2_ed8',
    source_type: null,
    concept_index_source: 'db',
    include_weak_scaffold: true,
  }
}

function scrollToBottom(): void {
  nextTick(() => {
    if (scrollRef.value) {
      scrollRef.value.scrollTop = scrollRef.value.scrollHeight
    }
  })
}

function clearTurns(): void {
  abortCtrl?.abort()
  turns.value = []
}

function stopCurrent(): void {
  abortCtrl?.abort()
  for (const t of turns.value) {
    t.loading = false
    t.pureLoading = false
  }
}

async function handleSubmit(): Promise<void> {
  const q = inputText.value.trim()
  if (!q || isBusy.value) return
  inputText.value = ''
  await sendQuestion(q)
}

async function sendQuestion(query: string): Promise<void> {
  abortCtrl?.abort()
  abortCtrl = new AbortController()
  const signal = abortCtrl.signal

  const turn: OntologyTurn = {
    id: String(Date.now()) + '-' + Math.random().toString(36).slice(2, 6),
    query,
    mode: retrievalMode.value,
    comparePure: comparePureLlm.value,
    loading: true,
    answer: '',
    error: null,
    meta: null,
    showSubgraph: false,
    pureLoading: comparePureLlm.value,
    pureAnswer: '',
    pureError: null,
  }
  turns.value.push(turn)
  scrollToBottom()

  const scopeParams = resolveCorpusAskParams()

  const mainTask = streamNetqaAsk(
    {
      query,
      mode: retrievalMode.value,
      llm_only: false,
      course_space_id: selectedCourseId.value || null,
      ...scopeParams,
    },
    {
      onMeta: (m) => {
        turn.meta = m
      },
      onToken: (tk) => {
        turn.answer += tk
        scrollToBottom()
      },
      onError: (err) => {
        turn.error = err
        turn.loading = false
      },
      onDone: () => {
        turn.loading = false
      },
    },
    signal
  ).catch((e) => {
    if (e?.name !== 'AbortError') turn.error = String(e?.message || e)
    turn.loading = false
  })

  const tasks: Promise<void>[] = [mainTask]

  if (turn.comparePure) {
    const pureTask = streamNetqaAsk(
      {
        query,
        mode: retrievalMode.value,
        llm_only: true,
        course_space_id: selectedCourseId.value || null,
        corpus_version: scopeParams.corpus_version,
      },
      {
        onToken: (tk) => {
          turn.pureAnswer += tk
          scrollToBottom()
        },
        onError: (err) => {
          turn.pureError = err
          turn.pureLoading = false
        },
        onDone: () => {
          turn.pureLoading = false
        },
      },
      signal
    ).catch((e) => {
      if (e?.name !== 'AbortError') turn.pureError = String(e?.message || e)
      turn.pureLoading = false
    })
    tasks.push(pureTask)
  }

  await Promise.all(tasks)
}

onMounted(async () => {
  const seen = new Map<string, string>()
  try {
    await courseStore.fetchCourses()
    for (const c of courseStore.courses) {
      seen.set(c.id, c.name)
    }
  } catch {
    /* ignore */
  }
  if (!props.isTeacher) {
    try {
      const pub = await listPublicCourses()
      for (const c of pub.items || []) {
        seen.set(c.id, c.name)
        if (!selectedCourseId.value && c.ontology_engine === 'netqa_v2_ed8') {
          selectedCourseId.value = c.id
        }
      }
    } catch {
      /* ignore */
    }
  }
  courseOptions.value = Array.from(seen.entries()).map(([id, name]) => ({ id, name }))
  if (!selectedCourseId.value) {
    const netCourse = courseOptions.value.find(c => c.name.includes('计算机网络'))
    if (netCourse) selectedCourseId.value = netCourse.id
  }
  if (props.initialQuery) {
    void sendQuestion(props.initialQuery)
  }
})

onUnmounted(() => {
  abortCtrl?.abort()
})
</script>
