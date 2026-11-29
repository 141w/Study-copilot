<template>
  <!-- Backdrop overlay for mobile sidebar -->
  <Transition name="fade">
    <div
      v-if="sidebarStore.isOpen"
      class="fixed inset-0 bg-[var(--surface-overlay)] z-30 md:hidden"
      @click="sidebarStore.close()"
    ></div>
  </Transition>

  <aside
    class="fixed left-0 top-[var(--layout-header-height)] bottom-0 w-[var(--layout-sidebar-width)] z-40
           transition-transform duration-300 ease-in-out
           md:translate-x-0"
    :class="sidebarStore.isOpen ? 'translate-x-0' : '-translate-x-full'"
    style="background: var(--bg-primary); box-shadow: 1px 0 0 var(--border-default);"
  >
    <!-- 角色徽章 -->
    <div v-if="authStore.isAuthenticated" class="px-4 pt-3 pb-1 flex items-center justify-between">
      <span
        class="inline-flex items-center gap-1.5 text-[11px] font-medium px-2 py-0.5 rounded-full border border-[var(--border-default)]"
        :class="authStore.isTeacher
          ? 'bg-[var(--color-primary-light)] text-[var(--color-primary)]'
          : 'bg-[var(--bg-secondary)] text-[var(--text-secondary)]'"
      >
        <el-icon :size="12"><component :is="authStore.isTeacher ? GraduationCap : User" /></el-icon>
        {{ authStore.isTeacher ? '教师治理视角' : '学生学习视角' }}
      </span>
      <span
        v-if="!authStore.isTeacher && authStore.user?.class_name"
        class="text-[11px] text-[var(--text-muted)] truncate max-w-[96px]"
        :title="authStore.user.class_name"
      >
        {{ authStore.user.class_name }}
      </span>
    </div>

    <el-menu
      :default-active="currentRoute"
      :collapse="false"
      :router="true"
      background-color="transparent"
      text-color="var(--text-secondary)"
      active-text-color="var(--text-primary)"
      class="border-none"
      @select="handleSelect"
    >
      <el-menu-item v-for="item in menuItems" :key="item.path" :index="item.path">
        <el-icon class="w-5 h-5 flex-shrink-0">
          <component :is="item.icon" />
        </el-icon>
        <span class="text-sm font-medium">{{ item.label }}</span>
      </el-menu-item>
    </el-menu>

    <!-- Documents section -->
    <div class="px-4 mt-2">
      <h3 class="px-2 text-xs font-medium text-[var(--text-muted)] uppercase tracking-wider mb-2">
        我的文档
      </h3>
      <!-- 批次7：文档多时列表溢出侧栏（原无上限渲染）——限高 + 内部滚动 -->
      <div class="space-y-0.5 max-h-[30vh] overflow-y-auto overscroll-contain">
        <div
          v-for="doc in documentStore.documents"
          :key="doc.id"
          role="button"
          tabindex="0"
          :aria-label="`选择文档 ${doc.filename}`"
          class="flex items-center gap-2 px-2 py-2 text-sm text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] rounded cursor-pointer transition-colors"
          :class="{ 'bg-[var(--bg-hover)]': doc.id === selectedDocId }"
          @click="toggleDoc(doc.id)"
          @keydown.enter.prevent="toggleDoc(doc.id)"
          @keydown.space.prevent="toggleDoc(doc.id)"
        >
          <el-icon class="w-4 h-4 text-[var(--text-muted)] flex-shrink-0">
            <Document />
          </el-icon>
          <span class="truncate flex-1">{{ doc.filename }}</span>
        </div>      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '../../stores/auth'
import { useDocumentStore } from '../../stores/document'
import { useSidebarStore } from '../../stores/sidebar'
import type { Document as DocumentModel } from '../../types/models'
import {
  HomeFilled, Upload, Document, Reading, Edit,
  ChatDotSquare, DocumentChecked, TrendCharts, Setting, List, Link,
  User, GraduationCap
} from '@/components/icons'
import type { Component } from 'vue'

const route = useRoute()
const authStore = useAuthStore()
const documentStore = useDocumentStore()
const sidebarStore = useSidebarStore()

const currentRoute = computed(() => route.path)

// P3-2：高亮态直接派生自 store（单一来源），外部视图选文档时侧栏自动联动
const selectedDocId = computed(() => documentStore.currentDocument?.id ?? null)

interface MenuItem {
  path: string
  label: string
  icon: Component
}

const studentMenuItems: MenuItem[] = [
  { path: '/', label: '首页', icon: HomeFilled },
  { path: '/courses', label: '课程空间', icon: Reading },
  { path: '/chat', label: 'AI 问答', icon: ChatDotSquare },
  { path: '/upload', label: '上传资料', icon: Upload },
  { path: '/documents', label: '我的文档', icon: Document },
  { path: '/quiz', label: '做题与作业', icon: DocumentChecked },
  { path: '/analysis', label: '学习分析', icon: TrendCharts },
  { path: '/notes', label: '笔记', icon: Edit },
  { path: '/wiki', label: '知识Wiki', icon: Link },
  { path: '/model-config', label: '模型配置', icon: Setting },
  { path: '/tasks', label: '后台任务', icon: List }
]

const teacherMenuItems: MenuItem[] = [
  { path: '/', label: '教学总览', icon: HomeFilled },
  { path: '/courses', label: '课程与本体治理', icon: Reading },
  { path: '/analysis', label: '班级学情看板', icon: TrendCharts },
  { path: '/teacher/students', label: '学生与班级管理', icon: GraduationCap },
  { path: '/quiz', label: '测验管理', icon: DocumentChecked },
  { path: '/chat', label: 'AI 问答调试', icon: ChatDotSquare },
  { path: '/documents', label: '文档库', icon: Document },
  { path: '/upload', label: '上传文档', icon: Upload },
  { path: '/notes', label: '教研笔记', icon: Edit },
  { path: '/model-config', label: '模型配置', icon: Setting },
  { path: '/tasks', label: '后台任务', icon: List }
]

const menuItems = computed<MenuItem[]>(() =>
  authStore.isTeacher ? teacherMenuItems : studentMenuItems
)

function handleSelect(_index: string): void {
  sidebarStore.close()
}

function toggleDoc(docId: string): void {
  const doc: DocumentModel | undefined = documentStore.documents.find(d => d.id === docId)
  if (!doc) return
  // P3-2：选中态由 store 派生，这里只写 store
  if (documentStore.currentDocument?.id === docId) {
    documentStore.selectDocument(null)
  } else {
    documentStore.selectDocument(doc)
  }
}

onMounted(() => {
  documentStore.fetchDocuments()
})
</script>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
