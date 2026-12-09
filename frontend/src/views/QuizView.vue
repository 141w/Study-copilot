<template>
  <div class="max-w-3xl mx-auto px-6 py-8">
    <h1 class="text-2xl font-semibold text-[var(--text-primary)] mb-6">
      {{ authStore.isTeacher ? '测验管理与班级发布' : '做题与班级作业' }}
    </h1>

    <!-- 学生端：班级待办测验卡片 -->
    <div
      v-if="authStore.isStudent && (studentAssignments.length > 0 || assignmentNote)"
      class="card p-5 mb-6 space-y-4"
      data-test="student-assignments-card"
    >
      <div class="flex items-center justify-between">
        <div>
          <h2 class="font-semibold text-[var(--text-primary)]">
            班级待办测验
            <span v-if="studentClassName" class="text-xs font-normal text-[var(--text-muted)] ml-2">
              ({{ studentClassName }})
            </span>
          </h2>
          <p v-if="assignmentNote" class="text-xs text-[var(--text-muted)] mt-1">{{ assignmentNote }}</p>
        </div>
        <el-button size="small" plain :loading="loadingAssignments" @click="loadStudentAssignments">
          刷新待办
        </el-button>
      </div>

      <div v-if="studentAssignments.length > 0" class="space-y-3">
        <div
          v-for="(item, idx) in studentAssignments"
          :key="item.quiz_id"
          class="p-4 rounded-xl bg-[var(--bg-secondary)] border border-[var(--border-default)] space-y-2.5"
        >
          <div class="flex items-start justify-between gap-2">
            <div class="text-sm font-medium text-[var(--text-primary)]">
              {{ idx + 1 }}. {{ item.question }}
            </div>
            <span
              class="shrink-0 text-[11px] px-2 py-0.5 rounded-full"
              :class="item.done
                ? 'bg-[var(--color-success-light)] text-[var(--color-success)]'
                : 'bg-[var(--color-primary-light)] text-[var(--color-primary)]'"
            >
              {{ item.done ? '已完成' : '待完成' }}
            </span>
          </div>

          <div v-if="item.concept_ids?.length" class="flex flex-wrap gap-1">
            <span
              v-for="cid in item.concept_ids"
              :key="cid"
              class="text-[11px] px-1.5 py-0.5 rounded bg-[var(--bg-tertiary)] text-[var(--text-muted)] font-mono"
            >
              {{ cid }}
            </span>
          </div>

          <template v-if="!item.done">
            <div v-if="item.question_type === 'choice' && parseOptions(item.options).length" class="space-y-1.5">
              <label
                v-for="(opt, oi) in parseOptions(item.options)"
                :key="oi"
                class="flex items-center gap-2 px-3 py-2 rounded-lg border cursor-pointer text-xs"
                :class="assignmentAnswers[item.quiz_id] === optionLetter(oi)
                  ? 'border-[var(--color-primary)] bg-[var(--color-primary-light)]'
                  : 'border-[var(--border-default)] bg-[var(--bg-primary)]'"
              >
                <input
                  type="radio"
                  :name="'assign-' + item.quiz_id"
                  :value="optionLetter(oi)"
                  v-model="assignmentAnswers[item.quiz_id]"
                  class="hidden"
                />
                <span class="font-semibold">{{ optionLetter(oi) }}.</span>
                <span>{{ displayOption(opt) }}</span>
              </label>
            </div>
            <el-input
              v-else
              v-model="assignmentAnswers[item.quiz_id]"
              type="textarea"
              :rows="2"
              size="small"
              placeholder="输入作答内容..."
            />
            <div>
              <el-button
                size="small"
                type="primary"
                :loading="assignmentSubmitting[item.quiz_id]"
                :disabled="!assignmentAnswers[item.quiz_id]"
                @click="handleSubmitAssignment(item.quiz_id)"
              >
                提交作业
              </el-button>
            </div>
          </template>

          <div
            v-if="assignmentResults[item.quiz_id]"
            class="p-3 rounded-lg text-xs"
            :class="assignmentResults[item.quiz_id].is_correct
              ? 'bg-[var(--color-success-light)] text-[var(--color-success)]'
              : 'bg-[var(--color-error-light)] text-[var(--color-error)]'"
          >
            <div class="font-semibold">
              {{ assignmentResults[item.quiz_id].is_correct ? '回答正确' : '回答错误' }}
              · 参考答案：{{ assignmentResults[item.quiz_id].correct_answer }}
            </div>
            <div v-if="assignmentResults[item.quiz_id].explanation" class="text-[var(--text-secondary)] mt-1">
              解析：{{ assignmentResults[item.quiz_id].explanation }}
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Mode Toggle -->
    <div class="flex gap-2 mb-6">
      <el-button
        :type="!examMode ? 'primary' : 'default'"
        @click="examMode = false; examSubmitted = false"
      >
        练习模式
      </el-button>
      <el-button
        :type="examMode ? 'primary' : 'default'"
        @click="examMode = true; examSubmitted = false"
      >
        考试模式
      </el-button>
    </div>

    <!-- Generate Quiz -->
    <div class="card p-6 mb-8">
      <h2 class="font-semibold text-[var(--text-primary)] mb-4">生成题目</h2>

      <div class="mb-4">
        <label class="block text-sm text-[var(--text-secondary)] mb-2">选择文档</label>
        <!-- P2-3：DocumentPicker cards 模式（原为手写卡片网格） -->
        <DocumentPicker
          v-model="selectedDocs"
          mode="cards"
          :documents="availableDocs"
        />
      </div>

      <div class="flex flex-wrap gap-4 items-end mb-4">
        <div class="flex-1 min-w-[140px]">
          <label class="block text-sm text-[var(--text-secondary)] mb-2">选择题数量</label>
          <el-input-number
            v-model="config.choiceCount"
            :min="0"
            :max="10"
            class="!w-full"
          />
        </div>

        <div class="flex-1 min-w-[140px]">
          <label class="block text-sm text-[var(--text-secondary)] mb-2">简答题数量</label>
          <el-input-number
            v-model="config.shortAnswerCount"
            :min="0"
            :max="5"
            class="!w-full"
          />
        </div>

        <el-button
          @click="generateQuiz"
          :disabled="generating || quizStore.loading || selectedDocs.length === 0 || (config.choiceCount + config.shortAnswerCount === 0)"
          type="primary"
          class="!h-8"
        >
          {{ (generating || quizStore.loading) ? '生成中...' : '生成题目' }}
        </el-button>
      </div>

      <p class="text-sm text-[var(--text-muted)]">
        已选文档: {{ selectedDocs.length }} 个
      </p>
    </div>
    
    <!-- Quiz List -->
    <div ref="quizListRef" v-if="quizStore.quizzes.length > 0" class="space-y-6">
      <!-- 教师端：一键将当前生成题目发布给班级 -->
      <div
        v-if="authStore.isTeacher"
        class="card p-4 flex flex-wrap items-center gap-3 bg-[var(--bg-secondary)]"
        data-test="teacher-assign-bar"
      >
        <span class="text-sm font-medium text-[var(--text-primary)]">
          将当前 {{ quizStore.quizzes.length }} 道题发布为班级作业：
        </span>
        <el-input
          v-model="assignClassName"
          size="small"
          placeholder="输入目标班级（如 23计科1班）"
          class="w-48"
        />
        <el-button
          size="small"
          type="primary"
          :loading="assigning"
          :disabled="!assignClassName.trim()"
          @click="handleAssignToClass"
        >
          发布给班级
        </el-button>
      </div>
      <div
        v-for="(quiz, index) in quizStore.quizzes"
        :key="quiz.id"
        class="card p-6"
      >
        <div class="flex items-start gap-3 mb-4">
          <span class="w-6 h-6 rounded-full bg-[var(--color-primary)] text-[var(--text-inverse)] text-sm flex items-center justify-center flex-shrink-0">
            {{ index + 1 }}
          </span>
          <div class="flex-1">
            <span class="text-xs font-medium px-2 py-0.5 rounded bg-[var(--bg-tertiary)] text-[var(--text-secondary)]">
              {{ quiz.question_type === 'choice' ? '选择题' : '简答题' }}
            </span>
            <h3 class="text-lg font-medium text-[var(--text-primary)] mt-2">{{ quiz.question }}</h3>
          </div>
        </div>

        <!-- Choice Options -->
        <div v-if="quiz.question_type === 'choice' && quiz.options" class="space-y-2 mb-4 ml-9">
          <label
            v-for="(option, idx) in quiz.options"
            :key="idx"
            class="flex items-center gap-3 p-3 rounded-lg border cursor-pointer transition-all active:scale-[0.98]"
            :class="selectedAnswers[quiz.id] === optionLetter(idx)
              ? 'border-[var(--color-primary)] bg-[var(--color-primary-light)]'
              : 'border-[var(--border-default)] hover:border-[var(--border-hover)]'"
          >
            <input
              type="radio"
              :name="quiz.id"
              :value="optionLetter(idx)"
              v-model="selectedAnswers[quiz.id]"
              class="hidden"
            />
            <span class="w-6 h-6 rounded-full border flex items-center justify-center text-sm"
              :class="selectedAnswers[quiz.id] === optionLetter(idx)
                ? 'border-[var(--color-primary)] bg-[var(--color-primary)] text-[var(--text-inverse)]'
                : 'border-[var(--border-default)]'"
            >
              {{ optionLetter(idx) }}
            </span>
            <span class="text-[var(--text-primary)]">{{ displayOption(option) }}</span>
          </label>
        </div>

        <!-- Short Answer Input -->
        <div v-else-if="quiz.question_type === 'short_answer'" class="mb-4 ml-9">
          <el-input
            v-model="selectedAnswers[quiz.id]"
            type="textarea"
            :rows="3"
            placeholder="请输入答案..."
          />
        </div>

        <!-- Submit Button (practice mode only) -->
        <div v-if="!examMode" class="ml-9">
          <el-button
            @click="submitAnswer(quiz)"
            :disabled="!selectedAnswers[quiz.id] || quiz.submitted || submitting[quiz.id]"
            type="primary"
          >
            {{ (quiz.submitted || submitting[quiz.id]) ? '提交中...' : '提交答案' }}
          </el-button>
        </div>

        <!-- Result -->
        <div v-if="quiz.result" class="mt-4 ml-9 p-4 rounded-lg"
          :class="quiz.result.is_correct ? 'bg-[var(--color-success-light)] border-2 border-[var(--color-success)]' : 'bg-[var(--color-error-light)] border-2 border-[var(--color-error)]'"
        >
          <div class="flex items-center gap-2 mb-2">
            <!-- 批次5：手写描边 SVG → EP 填充图标，与全站图标体系统一 -->
            <el-icon v-if="quiz.result.is_correct" class="w-5 h-5 text-[var(--color-success)]"><CircleCheckFilled /></el-icon>
            <el-icon v-else class="w-5 h-5 text-[var(--color-error)]"><CircleCloseFilled /></el-icon>
            <span :class="quiz.result.is_correct ? 'text-[var(--color-success)]' : 'text-[var(--color-error)]'" class="font-medium">
              {{ quiz.result.is_correct ? '回答正确' : '回答错误' }}
            </span>
          </div>
          <p class="text-sm text-[var(--text-secondary)]">
            正确答案: {{ formatAnswer(quiz, quiz.result.correct_answer) }}
          </p>
          <p v-if="quiz.result.explanation" class="text-sm text-[var(--text-muted)] mt-2">
            解析: {{ quiz.result.explanation }}
          </p>
        </div>
      </div>

      <!-- Exam Mode: Submit All & Summary -->
      <div v-if="examMode && !examSubmitted" class="text-center mt-6">
        <el-button
          @click="submitAll"
          :disabled="Object.keys(selectedAnswers).length === 0"
          type="primary"
        >
          交卷
        </el-button>
      </div>

      <div v-if="examMode && examSummary" class="card p-6 mt-6 !bg-[var(--color-primary-light)] border border-[var(--border-default)]">
        <h3 class="text-lg font-semibold text-[var(--text-primary)] mb-2">考试结果</h3>
        <p class="text-[var(--text-primary)]">
          正确 <span class="font-bold">{{ examSummary.correct }}</span> / {{ examSummary.total }} 题，
          正确率 <span class="font-bold">{{ examSummary.accuracy }}%</span>
        </p>
      </div>
    </div>

    <div v-else class="text-center text-[var(--text-muted)] py-12">
      <el-icon class="w-16 h-16 mx-auto mb-4"><DocumentChecked /></el-icon>
      <p>点击"生成题目"开始练习</p>
    </div>

    <!-- 教师端：班级测验提交统计 -->
    <div v-if="authStore.isTeacher" class="mt-10 card p-5 space-y-4" data-test="teacher-quiz-stats">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h2 class="text-lg font-semibold text-[var(--text-primary)]">班级测验提交统计</h2>
        <div class="flex items-center gap-2">
          <el-input
            v-model="statsClassFilter"
            size="small"
            clearable
            placeholder="按班级筛选"
            class="w-40"
            @keyup.enter="loadTeacherQuizStats"
            @clear="loadTeacherQuizStats"
          />
          <el-button size="small" :loading="loadingTeacherStats" @click="loadTeacherQuizStats">
            刷新统计
          </el-button>
        </div>
      </div>
      <div v-if="!teacherQuizStats || teacherQuizStats.items.length === 0" class="text-xs text-[var(--text-muted)] py-4 text-center">
        暂无已发布的班级测验提交记录
      </div>
      <div v-else class="overflow-x-auto">
        <table class="w-full text-xs">
          <thead>
            <tr class="text-left text-[var(--text-muted)] border-b border-[var(--border-default)]">
              <th class="py-2 pr-3 font-medium">题目 ID</th>
              <th class="py-2 pr-3 font-medium">发布班级</th>
              <th class="py-2 pr-3 font-medium text-right">提交数</th>
              <th class="py-2 pr-3 font-medium text-right">答对数</th>
              <th class="py-2 font-medium text-right">正确率</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in teacherQuizStats.items"
              :key="row.quiz_id"
              class="border-b border-[var(--border-default)] last:border-0"
            >
              <td class="py-2 pr-3 font-mono text-[var(--text-secondary)]">{{ row.quiz_id.slice(0, 12) }}</td>
              <td class="py-2 pr-3 text-[var(--text-primary)]">{{ row.assigned_class || '—' }}</td>
              <td class="py-2 pr-3 text-right tabular-nums">{{ row.submissions }}</td>
              <td class="py-2 pr-3 text-right tabular-nums text-[var(--color-success)]">{{ row.correct }}</td>
              <td class="py-2 text-right tabular-nums font-semibold">{{ row.accuracy }}%</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Wrong book only — full history lives on 学习分析 -->
    <div class="mt-10">
      <div class="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h2 class="text-xl font-semibold text-[var(--text-primary)]">错题本</h2>
        <div class="flex flex-wrap items-center gap-2">
          <el-button
            :type="showWrongBook ? 'primary' : 'default'"
            @click="toggleWrongBook"
            :loading="loadingWrong && !showWrongBook"
          >
            {{ showWrongBook ? '收起错题' : '加载错题' }}
            <span v-if="wrongQuestions.length > 0" class="ml-1 text-xs opacity-80">({{ wrongQuestions.length }})</span>
          </el-button>
        </div>
      </div>

      <div v-if="showWrongBook">
        <div v-if="loadingWrong" class="text-center text-[var(--text-muted)] py-8">
          加载错题中...
        </div>
        <div v-else-if="wrongQuestions.length === 0" class="text-center text-[var(--text-muted)] py-8 card">
          暂无错题。答错的题目会自动收录到这里。
        </div>
        <div v-else class="space-y-4">
          <div
            v-for="q in wrongQuestions"
            :key="q.id"
            class="card p-5 border-l-4 border-[var(--color-error)]"
          >
            <h3 class="text-base font-medium text-[var(--text-primary)] mb-3">{{ q.question }}</h3>
            <div class="space-y-1 text-sm">
              <p class="text-[var(--color-error)]">你的答案: {{ formatAnswer(q, q.user_answer) }}</p>
              <p class="text-[var(--color-success)]">正确答案: {{ formatAnswer(q, q.correct_answer) }}</p>
              <p v-if="q.explanation" class="text-[var(--text-muted)]">解析: {{ q.explanation }}</p>
            </div>
            <el-button
              @click="redoQuestion(q)"
              type="primary"
              class="mt-3"
            >
              重做此题
            </el-button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
// defineOptions 是编译器宏，无需导入
defineOptions({ name: 'QuizView' })

import { ref, computed, onMounted, watch, nextTick, onUnmounted } from 'vue'
import gsap from 'gsap'
import { DocumentChecked, CircleCheckFilled, CircleCloseFilled } from '@/components/icons'
import { useAuthStore } from '../stores/auth'
import { useQuizStore } from '../stores/quiz'
import type { RuntimeQuiz, QuizSubmitResult } from '../stores/quiz'
import { useDocumentStore } from '../stores/document'
import { useToastStore } from '../stores/toast'
import DocumentPicker from '../components/common/DocumentPicker.vue'
import api from '../services/api'
import {
  assignTeacherQuizzes,
  getTeacherQuizStats,
  getStudentAssignments,
  submitStudentQuiz,
  type QuizStatsResp,
  type StudentAssignmentItem,
  type StudentQuizSubmitResp,
} from '../services/dualRole'
import { useReducedMotion } from '../composables/useReducedMotion'
import { useUserPrefs } from '../composables/useUserPrefs'

/** 错题条目（/quiz/wrong-questions 响应） */
interface WrongQuestion {
  id: string
  question: string
  question_type?: 'choice' | 'short_answer'
  options?: string[] | null
  user_answer: string
  correct_answer: string
  explanation?: string
}

const authStore = useAuthStore()
const toast = useToastStore()
const quizStore = useQuizStore()
const documentStore = useDocumentStore()

// 教师发布与统计状态
const assignClassName = ref('')
const assigning = ref(false)
const statsClassFilter = ref('')
const loadingTeacherStats = ref(false)
const teacherQuizStats = ref<QuizStatsResp | null>(null)

// 学生班级待办状态
const loadingAssignments = ref(false)
const studentClassName = ref<string | null>(null)
const assignmentNote = ref('')
const studentAssignments = ref<StudentAssignmentItem[]>([])
const assignmentAnswers = ref<Record<string, string>>({})
const assignmentSubmitting = ref<Record<string, boolean>>({})
const assignmentResults = ref<Record<string, StudentQuizSubmitResp>>({})

function parseOptions(raw: string | null): string[] {
  if (!raw) return []
  try {
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.map(String) : []
  } catch {
    return raw.split('\n').map(s => s.trim()).filter(Boolean)
  }
}

async function handleAssignToClass(): Promise<void> {
  const cls = assignClassName.value.trim()
  if (!cls || quizStore.quizzes.length === 0) return
  assigning.value = true
  try {
    const resp = await assignTeacherQuizzes({
      quiz_ids: quizStore.quizzes.map(q => q.id),
      assigned_class: cls,
    })
    toast.success(`已向「${resp.assigned_class}」发布 ${resp.assigned.length} 道测验题`)
    await loadTeacherQuizStats()
  } finally {
    assigning.value = false
  }
}

async function loadTeacherQuizStats(): Promise<void> {
  if (!authStore.isTeacher) return
  loadingTeacherStats.value = true
  try {
    teacherQuizStats.value = await getTeacherQuizStats({
      class_name: statsClassFilter.value.trim() || undefined,
    })
  } finally {
    loadingTeacherStats.value = false
  }
}

async function loadStudentAssignments(): Promise<void> {
  if (!authStore.isStudent || !authStore.isAuthenticated) return
  loadingAssignments.value = true
  try {
    const resp = await getStudentAssignments()
    studentClassName.value = resp.class_name
    assignmentNote.value = resp.note || ''
    studentAssignments.value = resp.items || []
  } catch {
    /* 忽略未配置或鉴权异常 */
  } finally {
    loadingAssignments.value = false
  }
}

async function handleSubmitAssignment(quizId: string): Promise<void> {
  const ans = assignmentAnswers.value[quizId]
  if (!ans) return
  assignmentSubmitting.value[quizId] = true
  try {
    const res = await submitStudentQuiz({ quiz_id: quizId, user_answer: ans })
    assignmentResults.value[quizId] = res
    const item = studentAssignments.value.find(i => i.quiz_id === quizId)
    if (item) item.done = true
    toast.success(res.is_correct ? '回答正确！' : '已提交，请查看解析')
  } finally {
    assignmentSubmitting.value[quizId] = false
  }
}
// P1-1：GSAP 动画降级（prefers-reduced-motion）
const { prefersReduced } = useReducedMotion()
const { prefs } = useUserPrefs()

const config = ref({
  choiceCount: prefs.value.defaultChoiceCount ?? 5,
  shortAnswerCount: prefs.value.defaultShortCount ?? 2
})

const selectedDocs = ref<string[]>([])

const selectedAnswers = ref<Record<string, string>>({})

const submitting = ref<Record<string, boolean>>({})

const examMode = ref(false)

const examSubmitted = ref(false)

const generating = ref(false)

const quizListRef = ref<HTMLElement | null>(null)

const wrongQuestions = ref<WrongQuestion[]>([])

const loadingWrong = ref(false)

const showWrongBook = ref(false)

async function toggleWrongBook(): Promise<void> {
  if (showWrongBook.value) {
    showWrongBook.value = false
    return
  }
  showWrongBook.value = true
  await loadWrongQuestions()
}

const ctx = gsap.context(() => {})
const animatedResults = new Set<string>()

const availableDocs = computed(() => {
  return documentStore.documents.filter(d => d.status === 'ready')
})

/**
 * P0-7：选项按字母（索引）提交而非文本。
 * 后端 quiz.answer 只存字母（A/B/C/D），_judge_choice 按字母匹配；
 * 原实现按选项文本提交，遇到相同文本选项或文本型 options 数组必然判错。
 */
const OPTION_LETTERS = ['A', 'B', 'C', 'D', 'E', 'F']
function optionLetter(idx: number): string {
  return OPTION_LETTERS[idx] || String(idx)
}

/** Strip LLM-injected "A." / "选项B" prefixes — UI already shows a letter badge. */
function displayOption(text: string): string {
  let t = (text || '').trim()
  t = t.replace(/^选项\s*[A-Fa-f]\s*[.、．,，:：)）]?\s*/, '')
  t = t.replace(/^[（(][A-Fa-f][）)]\s*[.、．:：]?\s*/, '')
  t = t.replace(/^[A-Fa-f]\s*[.、．,，:：)）]\s*/, '')
  t = t.replace(/^[A-Fa-f](?=\s|$)\s+/, '')
  return t.trim() || (text || '').trim()
}

watch(() => quizStore.quizzes.length, (newLen, oldLen) => {
  if (newLen > 0 && oldLen === 0) {
    // P1-1：减少动态偏好下跳过列表入场动画
    if (prefersReduced.value) return
    nextTick(() => {
      const cards = quizListRef.value?.querySelectorAll('.card')
      if (cards?.length) {
        ctx.add(() => {
          gsap.from(cards, {
            y: 30,
            opacity: 0,
            duration: 0.5,
            stagger: 0.1,
            ease: 'power2.out'
          })
        })
      }
    })
  }
})

watch(() => quizStore.quizzes.map(q => ({ id: q.id, result: q.result })), () => {
  // P1-1：减少动态偏好下跳过结果入场动画
  if (prefersReduced.value) return
  nextTick(() => {
    if (!quizListRef.value) return
    const cards = quizListRef.value.querySelectorAll('.card')
    quizStore.quizzes.forEach((quiz, i) => {
      if (quiz.result && !animatedResults.has(quiz.id)) {
        animatedResults.add(quiz.id)
        const resultDiv = cards[i]?.querySelector('.mt-4.ml-9.p-4.rounded-lg')
        if (resultDiv) {
          ctx.add(() => {
            gsap.from(resultDiv, {
              scale: 0.95,
              opacity: 0,
              duration: 0.3,
              ease: 'back.out(1.5)'
            })
          })
        }
      }
    })
  })
}, { deep: true })

async function generateQuiz(): Promise<void> {
  if (selectedDocs.value.length === 0 || generating.value) return

  generating.value = true
  selectedAnswers.value = {}
  examSubmitted.value = false

  try {
    await quizStore.generateQuizzes(
      selectedDocs.value,
      config.value.choiceCount,
      config.value.shortAnswerCount
    )
  } finally {
    generating.value = false
  }
}

/**
 * 答案展示：选择题把字母映射回「字母. 选项文本」；简答题原样返回。
 * 用于结果卡片与错题本（后端存的是字母）。
 */
function formatAnswer(
  quiz: { question_type?: string; options?: string[] | null },
  answer: string
): string {
  if (!answer) return ''
  if (quiz.question_type !== 'choice' || !quiz.options?.length) return answer
  const idx = OPTION_LETTERS.indexOf(answer.toUpperCase())
  if (idx === -1 || !quiz.options[idx]) return answer
  return `${OPTION_LETTERS[idx]}. ${displayOption(quiz.options[idx])}`
}

async function submitAnswer(quiz: RuntimeQuiz): Promise<void> {
  const userAnswer = selectedAnswers.value[quiz.id]
  if (!userAnswer) return

  submitting.value[quiz.id] = true
  try {
    const result: QuizSubmitResult = await quizStore.submitAnswer(quiz.id, userAnswer)

    const target = quizStore.quizzes.find(q => q.id === quiz.id)
    if (target) {
      target.submitted = true
      target.result = result
    }
  } finally {
    submitting.value[quiz.id] = false
  }
}

const examSummary = computed<{ total: number; correct: number; accuracy: number } | null>(() => {
  if (!examSubmitted.value) return null
  const total = quizStore.quizzes.length
  const correct = quizStore.quizzes.filter(q => q.result?.is_correct).length
  const accuracy = total > 0 ? Math.round((correct / total) * 100) : 0
  return { total, correct, accuracy }
})

async function submitAll(): Promise<void> {
  // P1-6（顺带在 P0 批次一起修）：并行提交——考试模式交卷不再逐题串行等待
  const pending = quizStore.quizzes.filter(
    q => selectedAnswers.value[q.id] && !q.submitted
  )
  await Promise.all(pending.map(q => submitAnswer(q)))
  examSubmitted.value = true
}

async function loadWrongQuestions(): Promise<void> {
  loadingWrong.value = true
  try {
    const res = await api.get<WrongQuestion[]>('/quiz/wrong-questions')
    wrongQuestions.value = res.data
  } finally {
    loadingWrong.value = false
  }
}

function redoQuestion(q: WrongQuestion): void {
  quizStore.quizzes.push({
    id: q.id,
    question: q.question,
    question_type: q.question_type || 'choice',
    options: q.options || null,
    submitted: false,
    result: undefined
  })
  delete selectedAnswers.value[q.id]
  wrongQuestions.value = wrongQuestions.value.filter(w => w.id !== q.id)
}

onMounted(() => {
  documentStore.fetchDocuments()
  if (authStore.isTeacher) {
    void loadTeacherQuizStats()
  } else if (authStore.isStudent) {
    void loadStudentAssignments()
  }
})

onUnmounted(() => {
  ctx.revert()
})
</script>