<template>
  <div class="max-w-6xl mx-auto px-4 py-8 space-y-6">
    <!-- Header Banner -->
    <div class="bg-[var(--bg-secondary)] border border-[var(--border-default)] rounded-xl p-6 shadow-sm">
      <div class="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div class="flex items-center gap-2 mb-2">
            <span class="px-2.5 py-0.5 text-xs font-semibold rounded-full border"
                  style="background: var(--color-success-light); color: var(--color-success); border-color: var(--border-default)">
              实验通道 (NetQA)
            </span>
            <span class="text-xs text-[var(--text-muted)]">毕业设计原型系统</span>
          </div>
          <h1 class="text-2xl font-bold text-[var(--text-primary)] tracking-tight">
            基于本体与大模型的课程智能问答系统
          </h1>
          <p class="text-sm text-[var(--text-secondary)] mt-1">
            教学概念图谱 · 维果茨基认知支架回溯 · 同位概念差异矩阵消歧
          </p>
        </div>
        <div class="flex items-center gap-2">
          <el-button plain @click="openBenchmark">
            查看 Net-Eval 100 题实测数据
          </el-button>
        </div>
      </div>

      <!-- Quick Metrics Bar（全部读库/读产物，不写死） -->
      <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-6 pt-5 border-t border-[var(--border-default)]">
        <div class="bg-[var(--bg-primary)] p-3 rounded-lg border border-[var(--border-default)]">
          <div class="text-xs text-[var(--text-muted)]">课件与真题切片</div>
          <div class="text-lg font-bold text-[var(--text-primary)] mt-0.5">{{ fmtInt(metrics.chunks) }} 块</div>
          <div class="text-[11px]" style="color: var(--color-success)">
            标注覆盖率 {{ fmtPct(metrics.coverage) }}
          </div>
        </div>
        <div class="bg-[var(--bg-primary)] p-3 rounded-lg border border-[var(--border-default)]">
          <div class="text-xs text-[var(--text-muted)]">教学本体概念</div>
          <div class="text-lg font-bold text-[var(--text-primary)] mt-0.5">{{ fmtInt(metrics.concepts) }} 概念</div>
          <div class="text-[11px] text-[var(--text-secondary)]">
            {{ metrics.conceptTypes }} 类核心教学实体
          </div>
        </div>
        <div class="bg-[var(--bg-primary)] p-3 rounded-lg border border-[var(--border-default)]">
          <div class="text-xs text-[var(--text-muted)]">知识关系拓扑</div>
          <div class="text-lg font-bold text-[var(--text-primary)] mt-0.5">{{ fmtInt(metrics.relations) }} 关系</div>
          <div class="text-[11px]" style="color: var(--color-success)">
            {{ fmtInt(metrics.relationsActive) }} 条 active / {{ fmtInt(metrics.cycles) }} 环
          </div>
        </div>
        <div class="bg-[var(--bg-primary)] p-3 rounded-lg border border-[var(--border-default)]">
          <div class="text-xs text-[var(--text-muted)]">CQ 能力问题验证</div>
          <div class="text-lg font-bold mt-0.5" style="color: var(--color-success)">
            {{ metrics.cqPass }} / {{ metrics.cqTotal }} PASS
          </div>
          <div class="text-[11px] text-[var(--text-muted)]">
            {{ metrics.loadError ? '指标接口不可用' : '形式化验证' }}
          </div>
        </div>
      </div>
    </div>

    <!-- Mode Selector & Presets -->
    <div class="bg-[var(--bg-secondary)] border border-[var(--border-default)] rounded-xl p-5 shadow-sm space-y-4">
      <div>
        <label class="block text-xs font-semibold text-[var(--text-secondary)] uppercase tracking-wider mb-2">
          架构消融策略切换 (Ablation Configuration)
        </label>
        <el-radio-group v-model="selectedMode" class="netqa-mode-group">
          <el-radio-button v-for="m in MODES" :key="m.mode" :value="m.mode" class="netqa-mode-item">
            {{ m.badge }} {{ m.label }}
          </el-radio-button>
        </el-radio-group>
        <p class="text-[11px] text-[var(--text-muted)] mt-2">{{ activeModeHint }}</p>
      </div>

      <!-- 检索源 -->
      <div class="flex flex-wrap items-center gap-2">
        <span class="text-xs text-[var(--text-muted)]">检索源：</span>
        <el-radio-group v-model="sourceType" size="small">
          <el-radio-button value="slides">课件</el-radio-button>
          <el-radio-button value="exam">408 真题</el-radio-button>
          <el-radio-button value="">全部</el-radio-button>
        </el-radio-group>
      </div>

      <!-- Quick Preset Buttons -->
      <div>
        <div class="text-xs text-[var(--text-muted)] mb-2">
          <span>经典教学评测预设问题（点击自动填入并切到对应消融组）：</span>
        </div>
        <div class="flex flex-wrap gap-2">
          <button
            v-for="p in presets"
            :key="p.label"
            type="button"
            @click="applyPreset(p.query, p.mode)"
            class="px-2.5 py-1.5 text-xs rounded-md bg-[var(--bg-primary)] hover:bg-[var(--bg-hover)] border border-[var(--border-default)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors text-left"
          >
            <span class="font-semibold mr-1" style="color: var(--color-success)">[{{ p.tag }}]</span>
            {{ p.label }}
          </button>
        </div>
      </div>

      <!-- Input Area -->
      <div class="space-y-3 pt-2">
        <el-input
          v-model="inputQuery"
          type="textarea"
          :rows="3"
          placeholder="请输入《计算机网络》课程相关问题（例如：为什么 TCP 连接需要三次握手？序号起什么作用？比较 TCP 与 UDP 差异等）..."
          resize="none"
          @keydown.enter.ctrl="handleAsk"
        />
        <div class="flex items-center justify-between gap-3 flex-wrap">
          <span class="text-xs text-[var(--text-muted)]">
            快捷键：Ctrl + Enter 发送提问
          </span>
          <div class="flex items-center gap-2">
            <el-button v-if="busy" @click="abortAll">停止</el-button>
            <el-button :loading="searching" :disabled="asking" @click="handleSearch">
              仅检索切片
            </el-button>
            <el-button type="primary" :loading="asking" :disabled="searching" @click="handleAsk">
              自适应生成回答
            </el-button>
          </div>
        </div>
      </div>
    </div>

    <!-- Active Identified Concepts -->
    <div v-if="conceptBadges.length" class="flex flex-wrap items-center gap-2 px-1">
      <span class="text-xs text-[var(--text-muted)] font-medium">问题链接实体：</span>
      <span
        v-for="b in conceptBadges"
        :key="b.id"
        class="px-2 py-0.5 text-xs rounded border"
        style="background: var(--bg-tertiary); color: var(--text-primary); border-color: var(--border-default)"
        :title="b.id"
      >
        {{ b.name }}
      </span>
    </div>

    <!-- Error -->
    <div v-if="errorMessage" class="rounded-xl p-5 border text-sm space-y-1"
         style="background: var(--color-error-light, var(--bg-secondary)); border-color: var(--border-default); color: var(--text-primary)">
      <div class="font-semibold">请求未完成</div>
      <div class="text-xs break-all" style="color: var(--text-secondary)">{{ errorMessage }}</div>
    </div>

    <!-- Loading Indicator（仅请求期间出现，页面载入时静止） -->
    <div v-if="busy && !streaming" class="bg-[var(--bg-secondary)] border border-[var(--border-default)] rounded-xl p-8 text-center space-y-3">
      <div class="inline-block animate-spin rounded-full h-8 w-8 border-2 border-t-transparent"
           style="border-color: var(--color-accent); border-top-color: transparent"></div>
      <p class="text-sm text-[var(--text-secondary)]">正在沿本体拓扑回溯先修支架并执行 RRF 融合检索...</p>
    </div>

    <!-- Results Container -->
    <div v-if="result" class="space-y-5">
      <!-- 1. Scaffolding / Graph Card -->
      <div v-if="result.has_scaffold" class="netqa-card-scaffold rounded-xl p-5 shadow-sm space-y-3">
        <div class="flex items-center justify-between gap-3 flex-wrap">
          <div class="flex items-center gap-2 font-semibold text-sm" style="color: var(--color-success)">
            <span class="w-2 h-2 rounded-full" style="background: var(--color-success)"></span>
            {{ isGraphMode ? '【无向图扩展对照】2 跳全类型邻域（M2 对照组，不区分方向）' : '【认知支架定向回溯】检测到高阶概念，已动态构建前置知识阶梯' }}
          </div>
          <span class="text-xs" style="color: var(--text-muted)">
            {{ isGraphMode ? '无向 BFS · 预算 30%' : '维果茨基 ZPD 支架预算 30%' }}
          </span>
        </div>
        <div class="flex flex-wrap gap-2 text-xs items-center">
          <span style="color: var(--text-muted)">{{ isGraphMode ? '图邻域概念：' : '前置先修依赖路径：' }}</span>
          <span
            v-for="b in scaffoldBadges"
            :key="b.id"
            class="px-2 py-0.5 rounded border font-medium"
            style="background: var(--color-success-light); color: var(--color-success); border-color: var(--border-default)"
            :title="b.id"
          >
            {{ b.name }}
          </span>
        </div>
      </div>

      <!-- 1.5 本体拓扑子图：把"沿 PrerequisiteOf 回溯"从徽章列表变成可看的图 -->
      <OntologySubgraphCard
        v-if="conceptIds.length"
        :concepts="conceptIds"
        :mode="result.mode"
        @select="selectedConceptId = $event"
      />

      <!-- 2. Disambiguation Card -->
      <div v-if="result.has_contrast" class="netqa-card-contrast rounded-xl p-5 shadow-sm space-y-3">
        <div class="flex items-center justify-between gap-3 flex-wrap">
          <div class="flex items-center gap-2 font-semibold text-sm" style="color: var(--color-warning)">
            <span class="w-2 h-2 rounded-full" style="background: var(--color-warning)"></span>
            【同位概念辨析消歧】命中易混同位实体对，已组装横向差异对比矩阵
          </div>
          <span class="text-xs" style="color: var(--text-muted)">定点抑制幻觉与概念倒置</span>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-xs border-collapse">
            <thead>
              <tr style="background: var(--bg-tertiary); color: var(--text-primary)">
                <th class="p-2 text-left border" style="border-color: var(--border-default)">概念 A</th>
                <th class="p-2 text-left border" style="border-color: var(--border-default)">概念 B</th>
                <th class="p-2 text-right border" style="border-color: var(--border-default)">关系置信度</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(p, pidx) in result.contrast_pairs" :key="pidx">
                <td class="p-2 border" style="border-color: var(--border-default); color: var(--text-primary)">{{ p.concept_a }}</td>
                <td class="p-2 border" style="border-color: var(--border-default); color: var(--text-primary)">{{ p.concept_b }}</td>
                <td class="p-2 border text-right font-mono" style="border-color: var(--border-default); color: var(--text-secondary)">{{ fmtNum(p.confidence) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="text-[11px]" style="color: var(--text-muted)">
          完整差异维度表由模型在下方回答中以 Markdown 表格生成（对比矩阵已注入提示词）。
        </p>
      </div>

      <!-- 3. Generated Answer Card -->
      <div v-if="result.answer || streaming" class="bg-[var(--bg-secondary)] border border-[var(--border-default)] rounded-xl p-6 shadow-sm space-y-3">
        <div class="flex items-center justify-between gap-3 flex-wrap border-b border-[var(--border-default)] pb-3">
          <h2 class="text-base font-bold text-[var(--text-primary)]">
            {{ isSearchResult ? '检索上下文（未生成回答）' : '自适应教学回答' }}
          </h2>
          <span class="text-xs text-[var(--text-muted)]">
            模式: {{ modeBadge(result.mode) }} · 上下文 Token: {{ fmtInt(result.tokens) }}
          </span>
        </div>
        <!-- 回答是 Markdown（提示词要求显式输出对比表格），必须渲染而非纯文本回显 -->
        <div class="netqa-md text-sm leading-relaxed" style="color: var(--text-primary)" v-html="renderedAnswer"></div>
        <div v-if="streaming" class="text-xs" style="color: var(--text-muted)">生成中…（{{ fmtInt(result.answer.length) }} 字）</div>
      </div>

      <!-- 4. Source Evidence Chunks -->
      <div v-if="result.sources && result.sources.length > 0" class="bg-[var(--bg-secondary)] border border-[var(--border-default)] rounded-xl p-5 shadow-sm space-y-3">
        <h3 class="text-xs font-semibold text-[var(--text-muted)] uppercase tracking-wider">
          底层参考课件与真题切片坐标 (Top {{ result.sources.length }})
        </h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div
            v-for="s in result.sources"
            :key="s.id"
            class="p-3 bg-[var(--bg-primary)] border border-[var(--border-default)] rounded-lg text-xs space-y-1.5 transition-shadow"
            :style="s.concept_id && s.concept_id === selectedConceptId
              ? { borderColor: 'var(--color-success)', boxShadow: '0 0 0 1px var(--color-success)' }
              : undefined"
          >
            <div class="font-semibold text-[var(--text-primary)] truncate" :title="s.title">
              {{ s.title }}
            </div>
            <div class="text-[var(--text-secondary)] line-clamp-3 leading-relaxed">
              {{ s.content }}
            </div>
            <div class="flex flex-wrap gap-x-3 gap-y-1 text-[10px] font-mono" style="color: var(--text-muted)">
              <span v-if="s.section_path">{{ s.section_path }}</span>
              <span v-if="s.unit_type">{{ s.unit_type }}#{{ s.unit_ordinal }}</span>
              <span v-if="fmtLocator(s.locator)">{{ fmtLocator(s.locator) }}</span>
              <span v-if="s.token_count">{{ s.token_count }} tok</span>
            </div>
          </div>
        </div>
      </div>

      <!-- 5. Empty state -->
      <div v-if="!result.answer && !streaming && !(result.sources && result.sources.length)"
           class="bg-[var(--bg-secondary)] border border-[var(--border-default)] rounded-xl p-6 text-sm"
           style="color: var(--text-secondary)">
        本次检索未命中切片。可尝试切换检索源（课件 / 408 真题）、换成 M0/M1 基线模式，或改用更贴近课件用词的提问。
      </div>
    </div>

    <!-- Benchmark Drawer：数据来自 /eval/results，不再手写 -->
    <el-dialog
      v-model="showBenchmark"
      title="Net-Eval 100 题基准评测实测消融数据 (M0 ~ M5)"
      width="min(1000px, 94%)"
    >
      <div class="space-y-4">
        <p class="text-xs text-[var(--text-secondary)]">
          评测数据集：100 道真实计算机网络课程试题（子集 A 概念定义 30 题 / 子集 B 先修溯源 30 题 / 子集 C 易混对比 25 题 / 子集 D 综合分析 15 题）。
          下表数值直接读自评测产物 <code>netqa_eval_v1/results.json</code>，与论文第 5 章同源。
        </p>

        <div v-if="evalError" class="text-xs p-3 rounded-lg border"
             style="background: var(--bg-tertiary); border-color: var(--border-default); color: var(--text-secondary)">
          评测结果不可用：{{ evalError }}
        </div>

        <!-- 消融图表：与论文第 5 章共用同一份 /eval/results 数据，图在上、明细表在下 -->
        <AblationChart v-if="!evalError" :rows="evalRows" />

        <div v-if="!evalError && evalRows.length" class="overflow-x-auto">
          <table class="w-full text-left text-xs border-collapse">
            <thead style="background: var(--bg-hover); color: var(--text-primary)">
              <tr>
                <th class="p-2.5 border-b font-semibold" style="border-color: var(--border-default)">实验组编号</th>
                <th class="p-2.5 border-b font-semibold" style="border-color: var(--border-default)">策略配置</th>
                <th class="p-2.5 border-b text-right font-semibold" style="border-color: var(--border-default)">Recall@5</th>
                <th class="p-2.5 border-b text-right font-semibold" style="border-color: var(--border-default)">Recall@10</th>
                <th class="p-2.5 border-b text-right font-semibold" style="border-color: var(--border-default)">nDCG@10</th>
                <th class="p-2.5 border-b text-right font-semibold" style="border-color: var(--border-default); color: var(--color-success)">PCR (先修覆盖)</th>
                <th class="p-2.5 border-b text-right font-semibold" style="border-color: var(--border-default); color: var(--color-warning)">DP (消歧精度)</th>
                <th class="p-2.5 border-b text-right font-semibold" style="border-color: var(--border-default)">平均 Token</th>
                <th class="p-2.5 border-b text-right font-semibold" style="border-color: var(--border-default)">平均延迟</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in evalRows"
                :key="row.mode"
                class="border-b"
                :style="{ borderColor: 'var(--border-default)', background: row.mode === 'full' ? 'var(--color-success-light)' : 'transparent' }"
              >
                <td class="p-2.5 font-medium whitespace-nowrap" style="color: var(--text-primary)">{{ row.name }}</td>
                <td class="p-2.5 font-mono" style="color: var(--text-muted)">mode='{{ row.mode }}'</td>
                <td class="p-2.5 text-right font-mono" :style="{ color: bestColor(row.recall_at_5, best.r5) }">{{ fmtNum(row.recall_at_5) }}</td>
                <td class="p-2.5 text-right font-mono" :style="{ color: bestColor(row.recall_at_10, best.r10) }">{{ fmtNum(row.recall_at_10) }}</td>
                <td class="p-2.5 text-right font-mono" :style="{ color: bestColor(row.ndcg_at_10, best.ndcg) }">{{ fmtNum(row.ndcg_at_10) }}</td>
                <td class="p-2.5 text-right font-mono" :style="{ color: bestColor(row.pcr, best.pcr) }">{{ fmtNum(row.pcr) }}</td>
                <td class="p-2.5 text-right font-mono" :style="{ color: bestColor(row.dp, best.dp) }">{{ fmtNum(row.dp) }}</td>
                <td class="p-2.5 text-right font-mono" style="color: var(--text-secondary)">{{ fmtNum(row.avg_tokens, 1) }}</td>
                <td class="p-2.5 text-right font-mono" style="color: var(--text-secondary)">{{ fmtNum(row.avg_latency_ms, 1) }} ms</td>
              </tr>
            </tbody>
          </table>
        </div>

        <p v-if="!evalError" class="text-[11px] leading-relaxed" style="color: var(--text-muted)">
          读法：M5（完整系统）与 M2（无向图扩展对照）同为"利用关系图扩展上下文"，差异在于教学方向约束与预算封顶——
          这是本文的核心论据。M5 在 Recall@5 / nDCG@10 上低于 M1 混合基线，是先修支架把 top-5 召回位让给支架切片的
          "召回位移效应"，唯一显著优势在 DP；论文第 5 章与 6.2 局限已如实披露。
        </p>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../services/api'
import { API_BASE } from '../services/base'
import { useMarkdown } from '@/composables/useMarkdown'
import OntologySubgraphCard from '@/components/netqa/OntologySubgraphCard.vue'
import AblationChart from '@/components/netqa/AblationChart.vue'

defineOptions({ name: 'NetQAView' })

/** 消融组编号 → 检索 mode。与后端 router.ABLATION_MODES 同序，M2 是对照组，不可省。 */
const MODES = [
  { mode: 'dense', badge: 'M0', label: '纯向量基线', hint: '仅稠密向量召回，无词法通道、无本体扩展。' },
  { mode: 'hybrid', badge: 'M1', label: '混合 RRF 基线', hint: '稠密 + BM25 词法双通道 RRF 融合（OR-tsquery，规避中文全 AND 零命中）。' },
  { mode: 'graph', badge: 'M2', label: '无向图扩展（对照）', hint: '无向 2 跳全类型关系扩展，不区分方向与关系类型——用于分离"引入图结构"与"引入教学方向约束"。' },
  { mode: 'contrast', badge: 'M3', label: '同位概念消歧', hint: 'Hybrid + ContrastsWith 命中时注入《概念辨析对比矩阵》。' },
  { mode: 'scaffold', badge: 'M4', label: '先修认知支架', hint: 'Hybrid + 沿 PrerequisiteOf DAG 向上回溯 ≤2 跳，70% 目标 / 30% 支架预算。' },
  { mode: 'full', badge: 'M5', label: '完整系统（推荐）', hint: 'Hybrid + 先修支架 + 对比消歧全开。' },
] as const

type NetQAMode = (typeof MODES)[number]['mode']

interface EvalRow {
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

interface SourceChunk {
  id: string
  title: string
  content: string
  unit_type?: string | null
  unit_ordinal?: number | null
  section_path?: string | null
  /** 课件/真题定位符：库内既有字符串也有 {slide: n} / {page: n} 形态 */
  locator?: string | Record<string, unknown> | null
  token_count?: number | null
  /** 支架切片会带上其代表概念，用于子图节点联动高亮 */
  concept_id?: string | null
}

interface NetQAResult {
  query?: string
  mode: string
  answer: string
  context?: string
  tokens?: number
  query_concepts?: string[]
  scaffold_concepts?: string[]
  graph_concepts?: string[]
  concept_names?: Record<string, string>
  contrast_pairs?: { concept_a: string; concept_b: string; confidence?: number }[]
  has_scaffold?: boolean
  has_contrast?: boolean
  sources?: SourceChunk[]
  error?: string | null
}

const { renderMarkdown } = useMarkdown()

const selectedMode = ref<NetQAMode>('full')
const sourceType = ref<'slides' | 'exam' | ''>('slides')
const inputQuery = ref('为什么 TCP 建立连接需要三次握手而不是两次？序号与确认号在其中起什么作用？')
const searching = ref(false)
const asking = ref(false)
const streaming = ref(false)
const showBenchmark = ref(false)
const result = ref<NetQAResult | null>(null)
const errorMessage = ref('')
const isSearchResult = ref(false)

// ── 顶栏指标：读 /status 与 /ontology/stats，接口不可用时显示占位而非写死数字 ──
const metrics = ref({
  chunks: null as number | null,
  annotations: null as number | null,
  coverage: null as number | null,
  concepts: null as number | null,
  conceptTypes: 0,
  relations: null as number | null,
  relationsActive: null as number | null,
  cycles: null as number | null,
  cqPass: null as number | null,
  cqTotal: null as number | null,
  loadError: false,
})

// ── 消融看板：读 /eval/results ──
const evalRows = ref<EvalRow[]>([])
const evalError = ref('')

const presets = [
  {
    tag: '先修溯源',
    label: 'TCP 三次握手与序号确认号机理',
    query: '为什么 TCP 建立连接需要三次握手而不是两次？序号与确认号在其中起什么作用？',
    mode: 'scaffold' as NetQAMode,
  },
  {
    tag: '易混辨析',
    label: 'TCP 与 UDP 传输层服务差异',
    query: '比较 TCP 与 UDP 在传输层提供的服务差异，并说明各自适用场景。',
    mode: 'contrast' as NetQAMode,
  },
  {
    tag: '对照实验',
    label: '无向图扩展 vs 方向约束（M2）',
    query: 'TCP 拥塞控制中的慢开始算法为什么依赖往返时延 RTT 和确认机制？',
    mode: 'graph' as NetQAMode,
  },
  {
    tag: '综合排障',
    label: '网页访问全时序分层协同',
    query: '从在浏览器地址栏输入 URL 到页面完整渲染，详细分析 DNS、ARP、TCP 握手与 HTTP 请求的协同时序。',
    mode: 'full' as NetQAMode,
  },
]

const busy = computed(() => searching.value || asking.value)
const isGraphMode = computed(() => result.value?.mode === 'graph')
const activeModeHint = computed(() => MODES.find((m) => m.mode === selectedMode.value)?.hint ?? '')

const renderedAnswer = computed(() => {
  const text = result.value?.answer || ''
  if (!text) return ''
  return renderMarkdown(text)
})

const conceptBadges = computed(() => toBadges(result.value?.query_concepts))
/** 子图种子：本次提问链接到的本体概念 */
const conceptIds = computed(() => result.value?.query_concepts ?? [])
/** 子图节点选中态：用于联动高亮证据切片 */
const selectedConceptId = ref('')
const scaffoldBadges = computed(() =>
  toBadges(isGraphMode.value ? result.value?.graph_concepts : result.value?.scaffold_concepts),
)

/** 列最优值高亮：只在同列内比较，避免跨列误读 */
const best = computed(() => {
  const rows = evalRows.value
  const pick = (k: keyof EvalRow) => (rows.length ? Math.max(...rows.map((r) => Number(r[k]))) : 0)
  return { r5: pick('recall_at_5'), r10: pick('recall_at_10'), ndcg: pick('ndcg_at_10'), pcr: pick('pcr'), dp: pick('dp') }
})

function toBadges(ids?: string[]) {
  const names = result.value?.concept_names ?? {}
  return (ids ?? []).map((id) => ({ id, name: names[id] || stripConceptPrefix(id) }))
}

/** 兜底：本体未返回 name 时至少别把整串机器 id 甩给用户 */
function stripConceptPrefix(cid: string): string {
  return cid.replace(/^NET_(CON|ALG|HW|DS|STATE)_/, '').replace(/_/g, ' ')
}

function modeBadge(mode?: string): string {
  const m = MODES.find((x) => x.mode === mode)
  return m ? `${m.badge} · ${m.mode.toUpperCase()}` : (mode || '—').toUpperCase()
}

function fmtNum(v: unknown, digits = 4): string {
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? n.toFixed(digits) : '—'
}

function fmtInt(v: unknown): string {
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? n.toLocaleString('zh-CN') : '—'
}

function fmtPct(v: unknown): string {
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? `${(n * 100).toFixed(2)}%` : '—'
}

/** locator 归一化成人类可读坐标：{slide:26} → "slide 26"，字符串原样返回 */
function fmtLocator(locator: SourceChunk['locator']): string {
  if (!locator) return ''
  if (typeof locator === 'string') return locator
  return Object.entries(locator)
    .map(([k, v]) => `${k} ${v}`)
    .join(' / ')
}

function bestColor(v: unknown, bestValue: number): string {
  const n = Number(v)
  return Number.isFinite(n) && bestValue > 0 && Math.abs(n - bestValue) < 1e-9
    ? 'var(--color-success)'
    : 'var(--text-secondary)'
}

function applyPreset(query: string, mode: NetQAMode) {
  inputQuery.value = query
  selectedMode.value = mode
}

function abortAll() {
  controller?.abort()
  controller = null
  searching.value = false
  asking.value = false
  streaming.value = false
}

let controller: AbortController | null = null

async function loadMetrics() {
  const [status, stats] = await Promise.allSettled([
    api.get('/experimental/netqa/status'),
    api.get('/experimental/netqa/ontology/stats'),
  ])
  if (status.status === 'fulfilled') {
    const d = status.value.data
    metrics.value.chunks = d?.corpus?.chunks ?? null
    metrics.value.annotations = d?.corpus?.annotations ?? null
    metrics.value.concepts = d?.ontology?.concepts ?? null
    metrics.value.relations = d?.ontology?.relations_total ?? null
    metrics.value.relationsActive = d?.ontology?.relations_active ?? null
  } else {
    metrics.value.loadError = true
  }
  if (stats.status === 'fulfilled') {
    const d = stats.value.data
    metrics.value.coverage = d?.annotation_coverage ?? null
    metrics.value.conceptTypes = Object.keys(d?.concept_types ?? {}).length
    metrics.value.cycles = Array.isArray(d?.cycles) ? d.cycles.length : null
    metrics.value.cqTotal = Array.isArray(d?.cq) ? d.cq.length : null
    metrics.value.cqPass = Array.isArray(d?.cq)
      ? d.cq.filter((c: { status?: string }) => c?.status === 'pass').length
      : null
    // 库未迁移或产物缺失时，/status 的计数可能为 0，用产物侧数字兜底
    if (!metrics.value.chunks && typeof d?.chunks === 'number') metrics.value.chunks = d.chunks
    if (!metrics.value.concepts && typeof d?.concepts === 'number') metrics.value.concepts = d.concepts
    if (!metrics.value.relations && typeof d?.relations === 'number') metrics.value.relations = d.relations
    if (metrics.value.relationsActive == null) metrics.value.relationsActive = d?.relations_by_status?.active ?? null
  } else {
    metrics.value.loadError = true
  }
}

async function loadEvalResults() {
  try {
    const { data } = await api.get<Record<string, EvalRow>>('/experimental/netqa/eval/results')
    // results.json 以 mode 为键；按 M0→M5 的实验组顺序展示
    evalRows.value = MODES.map((m) => data?.[m.mode]).filter((r): r is EvalRow => Boolean(r))
    if (!evalRows.value.length) evalError.value = '评测产物为空'
  } catch (err) {
    evalRows.value = []
    evalError.value = describeError(err)
  }
}

function openBenchmark() {
  showBenchmark.value = true
  if (!evalRows.value.length) void loadEvalResults()
}

function describeError(err: unknown): string {
  const e = err as { response?: { data?: { detail?: string }; status?: number }; message?: string }
  return e?.response?.data?.detail || e?.message || String(err)
}

async function handleSearch() {
  if (!inputQuery.value.trim()) {
    ElMessage.warning('请输入检索内容')
    return
  }
  abortAll()
  errorMessage.value = ''
  selectedConceptId.value = ''
  searching.value = true
  isSearchResult.value = true
  controller = new AbortController()
  try {
    const { data } = await api.post('/experimental/netqa/search', {
      query: inputQuery.value,
      mode: selectedMode.value,
      top_k: 5,
      max_context_tokens: 1500,
      source_type: sourceType.value || null,
    }, { signal: controller.signal })
    // /search 返回的是注入提示词的结构化上下文，不是模型回答——标题随之区分
    result.value = { ...data, answer: data.context ?? '' } as NetQAResult
  } catch (err) {
    if (!isAbort(err)) errorMessage.value = describeError(err)
  } finally {
    searching.value = false
    controller = null
  }
}

async function handleAsk() {
  if (!inputQuery.value.trim()) {
    ElMessage.warning('请输入问题内容')
    return
  }
  abortAll()
  errorMessage.value = ''
  selectedConceptId.value = ''
  asking.value = true
  streaming.value = true
  isSearchResult.value = false
  result.value = { mode: selectedMode.value, answer: '' }
  controller = new AbortController()

  try {
    // 流式走 fetch：axios 浏览器端不支持 SSE 增量读取。前缀取自 API_BASE，
    // 子路径部署（/study/）下裸写 '/api' 会 404。
    // /ask 需要登录态（BYOK：按当前用户读模型配置），fetch 不过 axios 拦截器，
    // 必须手动带 Authorization，否则后端 401。
    const authToken = localStorage.getItem('token')
    const response = await fetch(`${API_BASE}/experimental/netqa/ask`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}),
      },
      body: JSON.stringify({
        query: inputQuery.value,
        mode: selectedMode.value,
        top_k: 5,
        max_context_tokens: 1500,
        source_type: sourceType.value || null,
        stream: true,
      }),
      signal: controller.signal,
    })
    if (!response.ok || !response.body) {
      // 401：未登录/token 过期。SSE 不过 axios 拦截器，不会自动刷新，
      // 这里给可操作提示而不是干巴巴的 "HTTP 401"。
      if (response.status === 401) {
        throw new Error('登录状态已失效，请重新登录后再试（自适应生成回答需要登录以读取你的模型配置）')
      }
      throw new Error(`HTTP ${response.status}`)
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    let done = false
    while (!done) {
      const chunk = await reader.read()
      done = chunk.done
      buffer += decoder.decode(chunk.value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue
        const payload = line.slice(6).trim()
        if (payload === '[DONE]') continue
        let evt: Record<string, unknown>
        try {
          evt = JSON.parse(payload)
        } catch {
          continue
        }
        if (evt.type === 'meta') {
          const meta = { ...evt } as Record<string, unknown>
          delete meta.type
          result.value = { ...(result.value as NetQAResult), ...(meta as unknown as NetQAResult), answer: result.value?.answer ?? '' }
        } else if (evt.type === 'token') {
          result.value = { ...(result.value as NetQAResult), answer: (result.value?.answer ?? '') + String(evt.content ?? '') }
        } else if (evt.type === 'error') {
          errorMessage.value = String(evt.error ?? '生成失败')
        }
      }
    }
  } catch (err) {
    if (!isAbort(err)) errorMessage.value = errorMessage.value || describeError(err)
  } finally {
    asking.value = false
    streaming.value = false
    controller = null
  }
}

function isAbort(err: unknown): boolean {
  return (err as { name?: string })?.name === 'AbortError' || (err as { code?: string })?.code === 'ERR_CANCELED'
}

onMounted(() => {
  void loadMetrics()
  void loadEvalResults()
})

onBeforeUnmount(() => {
  controller?.abort()
  controller = null
})
</script>

<style scoped>
/* 消融策略选择器：6 档等分，避免 EP radio-button 在 3 列栅格下折成 3+2 的破版 */
.netqa-mode-group {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.375rem;
  width: 100%;
}
@media (min-width: 640px) {
  .netqa-mode-group {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (min-width: 1024px) {
  .netqa-mode-group {
    grid-template-columns: repeat(6, minmax(0, 1fr));
  }
}
.netqa-mode-item {
  width: 100%;
  margin: 0 !important;
}
.netqa-mode-item :deep(.el-radio-button__inner) {
  width: 100%;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-default);
  font-size: 0.75rem;
  padding: 0.5rem 0.35rem;
}

/* 支架卡 / 消歧卡：走语义色令牌，浅色主题下同样可读（原先写死 emerald-950/amber-950 深色底） */
.netqa-card-scaffold {
  background: var(--color-success-light);
  border: 1px solid var(--border-default);
}
.netqa-card-contrast {
  background: var(--color-warning-light);
  border: 1px solid var(--border-default);
}

/* 回答正文的 Markdown 样式：项目未装 @tailwindcss/typography，prose 类是空操作，
   表格/标题需要自带样式，否则对比矩阵会糊成无边框文本 */
.netqa-md :deep(h1),
.netqa-md :deep(h2),
.netqa-md :deep(h3),
.netqa-md :deep(h4) {
  font-weight: 600;
  color: var(--text-primary);
  margin: 0.9rem 0 0.4rem;
  line-height: 1.4;
}
.netqa-md :deep(h1) { font-size: 1.05rem; }
.netqa-md :deep(h2) { font-size: 1rem; }
.netqa-md :deep(h3) { font-size: 0.95rem; }
.netqa-md :deep(h4) { font-size: 0.9rem; }
.netqa-md :deep(p) {
  margin: 0.45rem 0;
  color: var(--text-secondary);
}
.netqa-md :deep(ul),
.netqa-md :deep(ol) {
  margin: 0.45rem 0 0.45rem 1.25rem;
  color: var(--text-secondary);
}
.netqa-md :deep(ul) { list-style: disc; }
.netqa-md :deep(ol) { list-style: decimal; }
.netqa-md :deep(li) { margin: 0.2rem 0; }
.netqa-md :deep(strong) { color: var(--text-primary); font-weight: 600; }
.netqa-md :deep(code) {
  background: var(--bg-tertiary);
  border-radius: var(--radius-xs);
  padding: 0.05rem 0.3rem;
  font-size: 0.85em;
}
.netqa-md :deep(pre) {
  background: var(--bg-tertiary);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-sm);
  padding: 0.6rem 0.75rem;
  overflow-x: auto;
  margin: 0.6rem 0;
}
.netqa-md :deep(pre code) { background: transparent; padding: 0; }
.netqa-md :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 0.75rem 0;
  font-size: 0.85rem;
}
.netqa-md :deep(th),
.netqa-md :deep(td) {
  border: 1px solid var(--border-default);
  padding: 0.4rem 0.6rem;
  text-align: left;
  vertical-align: top;
}
.netqa-md :deep(th) {
  background: var(--bg-tertiary);
  font-weight: 600;
  color: var(--text-primary);
}
.netqa-md :deep(td) { color: var(--text-secondary); }
.netqa-md :deep(hr) {
  border: none;
  border-top: 1px solid var(--border-default);
  margin: 1rem 0;
}
.netqa-md :deep(a) {
  color: var(--color-primary);
  text-decoration: underline;
}
</style>
