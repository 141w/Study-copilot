<template>
  <div class="max-w-6xl mx-auto px-6 py-8">
    <PageHeader
      title="学生与班级管理"
      subtitle="按班级查看学生答题与课程提问概况；严守隐私边界，个人笔记默认不对教师可见"
    >
      <template #actions>
        <el-button size="small" :loading="loading" @click="loadStudents">
          刷新列表
        </el-button>
      </template>
    </PageHeader>

    <!-- 指标概览卡片 -->
    <div class="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-6">
      <div class="card p-4">
        <div class="text-xs text-[var(--text-muted)]">学生总数</div>
        <div class="text-2xl font-bold tabular-nums text-[var(--text-primary)] mt-1">
          {{ totalCount }}
        </div>
      </div>
      <div class="card p-4">
        <div class="text-xs text-[var(--text-muted)]">启用账号</div>
        <div class="text-2xl font-bold tabular-nums text-[var(--color-success)] mt-1">
          {{ activeCount }}
        </div>
      </div>
      <div class="card p-4">
        <div class="text-xs text-[var(--text-muted)]">累计课程提问</div>
        <div class="text-2xl font-bold tabular-nums text-[var(--text-primary)] mt-1">
          {{ totalQaCount }}
        </div>
      </div>
      <div class="card p-4">
        <div class="text-xs text-[var(--text-muted)]">累计答题 / 错题</div>
        <div class="text-2xl font-bold tabular-nums text-[var(--text-primary)] mt-1">
          {{ totalQuizCount }}
          <span class="text-sm font-normal text-[var(--color-error)]">/ {{ totalWrongCount }}</span>
        </div>
      </div>
    </div>

    <!-- 筛选栏 -->
    <div class="card p-4 mb-6 flex flex-wrap items-center gap-3">
      <el-input
        v-model="searchQuery"
        :prefix-icon="Search"
        clearable
        placeholder="搜索姓名、邮箱或学号..."
        class="w-64"
        @keyup.enter="loadStudents"
        @clear="loadStudents"
      />
      <el-input
        v-model="classFilter"
        clearable
        placeholder="按班级筛选（如 23计科1班）"
        class="w-56"
        @keyup.enter="loadStudents"
        @clear="loadStudents"
      />
      <el-button type="primary" size="small" @click="loadStudents">筛选</el-button>
      <span class="ml-auto text-xs text-[var(--text-muted)]">
        共匹配 {{ students.length }} 名学生
      </span>
    </div>

    <!-- 列表 -->
    <SkeletonList v-if="loading && students.length === 0" variant="rows" :count="5" />

    <EmptyState
      v-else-if="students.length === 0"
      size="lg"
      :icon="GraduationCap"
      message="暂无符合条件的学生账号"
    />

    <div v-else class="card overflow-hidden">
      <div class="overflow-x-auto">
        <table class="w-full text-sm" data-test="teacher-students-table">
          <thead>
            <tr class="text-left text-xs text-[var(--text-muted)] border-b border-[var(--border-default)] bg-[var(--bg-secondary)]">
              <th class="py-3 px-4 font-medium">学生</th>
              <th class="py-3 px-4 font-medium">学号</th>
              <th class="py-3 px-4 font-medium">班级</th>
              <th class="py-3 px-4 font-medium text-right">答题 / 错题</th>
              <th class="py-3 px-4 font-medium text-right">提问数</th>
              <th class="py-3 px-4 font-medium">状态</th>
              <th class="py-3 px-4 font-medium text-right">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="s in students"
              :key="s.id"
              class="border-b border-[var(--border-default)] last:border-0 hover:bg-[var(--bg-hover)] transition-colors"
            >
              <td class="py-3 px-4">
                <div class="font-medium text-[var(--text-primary)]">{{ s.username }}</div>
                <div class="text-xs text-[var(--text-muted)]">{{ s.email }}</div>
              </td>
              <td class="py-3 px-4 font-mono text-xs text-[var(--text-secondary)]">
                {{ s.student_no || '—' }}
              </td>
              <td class="py-3 px-4">
                <span
                  v-if="s.class_name"
                  class="text-xs px-2 py-0.5 rounded-full bg-[var(--bg-tertiary)] text-[var(--text-primary)] border border-[var(--border-default)]"
                >
                  {{ s.class_name }}
                </span>
                <span v-else class="text-xs text-[var(--text-muted)]">未分配</span>
              </td>
              <td class="py-3 px-4 text-right tabular-nums text-xs">
                <span class="text-[var(--text-primary)]">{{ s.quiz_total }}</span>
                <span class="text-[var(--text-muted)]"> / </span>
                <span :class="s.quiz_wrong > 0 ? 'text-[var(--color-error)] font-medium' : 'text-[var(--text-muted)]'">
                  {{ s.quiz_wrong }}
                </span>
              </td>
              <td class="py-3 px-4 text-right tabular-nums text-xs text-[var(--text-primary)]">
                {{ s.qa_count }}
              </td>
              <td class="py-3 px-4">
                <span
                  class="text-xs px-2 py-0.5 rounded-full"
                  :class="s.is_active
                    ? 'bg-[var(--color-success-light)] text-[var(--color-success)]'
                    : 'bg-[var(--color-error-light)] text-[var(--color-error)]'"
                >
                  {{ s.is_active ? '正常' : '已禁用' }}
                </span>
              </td>
              <td class="py-3 px-4 text-right whitespace-nowrap space-x-1">
                <el-button size="small" plain @click="openProfile(s.id)">画像</el-button>
                <el-button size="small" plain @click="openEditClass(s)">调班</el-button>
                <el-button
                  size="small"
                  :type="s.is_active ? 'danger' : 'success'"
                  plain
                  :loading="updatingId === s.id"
                  @click="toggleActive(s)"
                >
                  {{ s.is_active ? '禁用' : '启用' }}
                </el-button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 调班弹窗 -->
    <el-dialog v-model="editClassVisible" title="调整学生班级" width="420px" :close-on-click-modal="false">
      <div v-if="editingStudent" class="space-y-3">
        <p class="text-sm text-[var(--text-secondary)]">
          学生：<strong class="text-[var(--text-primary)]">{{ editingStudent.username }}</strong>
          （{{ editingStudent.student_no || '无学号' }}）
        </p>
        <div>
          <label class="block text-xs text-[var(--text-muted)] mb-1">所属班级</label>
          <el-input
            v-model="editClassName"
            placeholder="例如：23计科1班"
            @keydown.enter="saveClassChange"
          />
        </div>
      </div>
      <template #footer>
        <el-button @click="editClassVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingClass" @click="saveClassChange">保存</el-button>
      </template>
    </el-dialog>

    <!-- 单学生学情画像抽屉 -->
    <el-drawer
      v-model="profileVisible"
      title="学生学情画像"
      size="480px"
    >
      <SkeletonList v-if="profileLoading" variant="blocks" :count="2" />
      <div v-else-if="profileData" class="space-y-5">
        <div class="p-4 rounded-xl bg-[var(--bg-secondary)] border border-[var(--border-default)]">
          <div class="flex items-center justify-between">
            <div>
              <div class="text-base font-semibold text-[var(--text-primary)]">
                {{ profileData.student.username }}
              </div>
              <div class="text-xs text-[var(--text-muted)] mt-0.5">
                {{ profileData.student.email }} · 学号 {{ profileData.student.student_no || '—' }}
              </div>
            </div>
            <span class="text-xs px-2.5 py-0.5 rounded-full bg-[var(--bg-tertiary)] text-[var(--text-secondary)]">
              {{ profileData.student.class_name || '未分班' }}
            </span>
          </div>
          <div class="grid grid-cols-4 gap-2 mt-4 pt-3 border-t border-[var(--border-default)] text-center">
            <div>
              <div class="text-lg font-bold tabular-nums text-[var(--text-primary)]">{{ profileData.stats.quiz_total }}</div>
              <div class="text-[11px] text-[var(--text-muted)]">答题</div>
            </div>
            <div>
              <div class="text-lg font-bold tabular-nums text-[var(--color-error)]">{{ profileData.stats.quiz_wrong }}</div>
              <div class="text-[11px] text-[var(--text-muted)]">错题</div>
            </div>
            <div>
              <div class="text-lg font-bold tabular-nums text-[var(--color-success)]">{{ profileData.stats.accuracy }}%</div>
              <div class="text-[11px] text-[var(--text-muted)]">正确率</div>
            </div>
            <div>
              <div class="text-lg font-bold tabular-nums text-[var(--text-primary)]">{{ profileData.stats.qa_count }}</div>
              <div class="text-[11px] text-[var(--text-muted)]">课程提问</div>
            </div>
          </div>
        </div>

        <!-- 隐私边界提示 -->
        <div class="text-xs px-3 py-2 rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-default)] text-[var(--text-muted)]">
          隐私说明：本画像仅展示课程答题与问答概念聚合，不包含学生个人私有笔记与上传资料。
        </div>

        <!-- 近期提问关联知识点 -->
        <div>
          <h3 class="text-sm font-semibold text-[var(--text-primary)] mb-2">近期提问关联本体概念</h3>
          <div v-if="profileData.recent_question_concepts.length === 0" class="text-xs text-[var(--text-muted)]">
            暂无概念记录
          </div>
          <div v-else class="flex flex-wrap gap-1.5">
            <span
              v-for="c in profileData.recent_question_concepts"
              :key="c.id"
              class="text-xs px-2.5 py-1 rounded-md bg-[var(--bg-secondary)] border border-[var(--border-default)] text-[var(--text-primary)]"
              :title="c.section_path || c.id"
            >
              {{ c.name }}
            </span>
          </div>
        </div>

        <!-- 近期提问 -->
        <div>
          <h3 class="text-sm font-semibold text-[var(--text-primary)] mb-2">近期课程提问</h3>
          <div v-if="profileData.recent_questions.length === 0" class="text-xs text-[var(--text-muted)]">
            暂无课程提问记录
          </div>
          <div v-else class="space-y-2">
            <div
              v-for="(q, idx) in profileData.recent_questions"
              :key="idx"
              class="p-3 rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-default)]"
            >
              <div class="text-sm text-[var(--text-primary)]">{{ q.query }}</div>
              <div class="text-[11px] text-[var(--text-muted)] mt-1 flex items-center justify-between">
                <span>模式：{{ q.mode }}</span>
                <span>{{ formatTime(q.created_at) }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
defineOptions({ name: 'TeacherStudentsView' })

import { ref, computed, onMounted } from 'vue'
import { Search, GraduationCap } from '@/components/icons'
import PageHeader from '../components/common/PageHeader.vue'
import EmptyState from '../components/common/EmptyState.vue'
import SkeletonList from '../components/common/SkeletonList.vue'
import { useToastStore } from '../stores/toast'
import {
  listTeacherStudents,
  updateTeacherStudent,
  getTeacherStudentProfile,
  type TeacherStudentRow,
  type StudentProfileResp,
} from '../services/dualRole'

const toast = useToastStore()

const loading = ref(false)
const students = ref<TeacherStudentRow[]>([])
const totalCount = ref(0)
const searchQuery = ref('')
const classFilter = ref('')
const updatingId = ref<string | null>(null)

const editClassVisible = ref(false)
const editingStudent = ref<TeacherStudentRow | null>(null)
const editClassName = ref('')
const savingClass = ref(false)

const profileVisible = ref(false)
const profileLoading = ref(false)
const profileData = ref<StudentProfileResp | null>(null)

const activeCount = computed(() => students.value.filter(s => s.is_active).length)
const totalQaCount = computed(() => students.value.reduce((acc, s) => acc + (s.qa_count || 0), 0))
const totalQuizCount = computed(() => students.value.reduce((acc, s) => acc + (s.quiz_total || 0), 0))
const totalWrongCount = computed(() => students.value.reduce((acc, s) => acc + (s.quiz_wrong || 0), 0))

async function loadStudents(): Promise<void> {
  loading.value = true
  try {
    const resp = await listTeacherStudents({
      class_name: classFilter.value.trim() || undefined,
      search: searchQuery.value.trim() || undefined,
      limit: 100,
    })
    students.value = resp.items || []
    totalCount.value = resp.count ?? students.value.length
  } finally {
    loading.value = false
  }
}

async function toggleActive(student: TeacherStudentRow): Promise<void> {
  updatingId.value = student.id
  try {
    const nextState = !student.is_active
    const resp = await updateTeacherStudent(student.id, { is_active: nextState })
    student.is_active = resp.is_active
    toast.success(nextState ? `已启用 ${student.username}` : `已禁用 ${student.username}`)
  } finally {
    updatingId.value = null
  }
}

function openEditClass(student: TeacherStudentRow): void {
  editingStudent.value = student
  editClassName.value = student.class_name || ''
  editClassVisible.value = true
}

async function saveClassChange(): Promise<void> {
  if (!editingStudent.value) return
  savingClass.value = true
  try {
    const resp = await updateTeacherStudent(editingStudent.value.id, {
      class_name: editClassName.value.trim(),
    })
    editingStudent.value.class_name = resp.class_name
    toast.success('班级信息已更新')
    editClassVisible.value = false
  } finally {
    savingClass.value = false
  }
}

async function openProfile(studentId: string): Promise<void> {
  profileVisible.value = true
  profileLoading.value = true
  profileData.value = null
  try {
    profileData.value = await getTeacherStudentProfile(studentId)
  } finally {
    profileLoading.value = false
  }
}

function formatTime(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

onMounted(() => {
  void loadStudents()
})
</script>
