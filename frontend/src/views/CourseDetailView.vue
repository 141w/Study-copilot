<template>
  <div ref="pageContainer" class="max-w-6xl mx-auto px-6 py-8">
    <!-- Back Button -->
    <el-button
      @click="router.push('/courses')"
      class="flex items-center gap-2 text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors mb-6"
    >
      <el-icon class="w-4 h-4 mr-1"><ArrowLeft /></el-icon>
      <span class="text-sm">返回课程列表</span>
    </el-button>

    <!-- Loading -->
    <!-- Loading（批次6：文字 → 骨架屏；块状变体近似"页头 + tab 列表"的内容量） -->
    <SkeletonList v-if="loading" variant="blocks" :count="2" />

    <!-- Not Found -->
    <EmptyState
      v-else-if="!course"
      size="lg"
      :icon="WarningFilled"
      message="课程不存在或已被删除"
    >
      <router-link to="/courses"><el-button>返回课程列表</el-button></router-link>
    </EmptyState>

    <!-- Course Detail -->
    <template v-else>
      <!-- Course Header -->
      <div ref="courseHeader" class="mb-8">
        <div class="flex items-start justify-between">
          <div class="flex items-center gap-4">
            <div
              class="w-14 h-14 rounded-xl flex items-center justify-center flex-shrink-0"
              :style="{ backgroundColor: (course.color || '#000000') + '20' }"
            >
              <el-icon class="w-7 h-7" :style="{ color: course.color || '#000000' }"><Reading /></el-icon>
            </div>
            <div>
              <div class="flex items-center gap-2 flex-wrap">
                <h1 class="text-2xl font-semibold text-[var(--text-primary)]">{{ course.name }}</h1>
                <span
                  v-if="isReadOnlyPublicCourse"
                  class="text-xs px-2.5 py-0.5 rounded-full bg-[var(--bg-tertiary)] text-[var(--text-secondary)] border border-[var(--border-default)] font-medium"
                  data-test="detail-readonly-badge"
                >
                  公共课程 · 只读
                </span>
                <span
                  v-if="isNetqaCourse"
                  class="text-xs px-2.5 py-0.5 rounded-full bg-[var(--color-success-light)] text-[var(--color-success)] font-medium"
                >
                  第8版本体引擎
                </span>
                <span
                  v-if="parsedInfo.isAiGenerated"
                  class="text-xs px-2.5 py-0.5 rounded-full font-medium"
                  :class="parsedInfo.isPending ? 'bg-amber-500/10 text-amber-600 animate-pulse' : 'bg-[var(--color-primary-light)] text-[var(--color-primary)]'"
                >
                  {{ parsedInfo.isPending ? '课堂生成中' : (parsedInfo.classroomUrl ? 'AI 互动微课' : 'AI 课程') }}
                </span>
                <span
                  v-if="effectiveDocCount > 0"
                  class="text-xs px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 font-medium flex items-center gap-1"
                >
                  <el-icon class="w-3.5 h-3.5"><Tickets /></el-icon>
                  引用 {{ effectiveDocCount }} 份文档
                </span>
              </div>
              <p v-if="parsedInfo.displayText" class="text-sm text-[var(--text-muted)] mt-1.5 max-w-2xl leading-relaxed">
                {{ parsedInfo.displayText }}
              </p>
            </div>
          </div>
          <div class="flex items-center gap-2 flex-wrap">
            <router-link
              v-if="isNetqaCourse"
              :to="{ path: '/chat', query: { mode: 'ontology', course_id: courseId } }"
            >
              <el-button size="small" type="primary">
                本体问答
              </el-button>
            </router-link>
            <router-link :to="'/courses/' + courseId + '/kg'">
              <el-button size="small" type="default" plain data-test="course-kg-entry">
                <el-icon class="mr-1"><TrendCharts /></el-icon>
                {{ isNetqaCourse && authStore.isTeacher ? '本体治理台' : '知识图谱' }}
              </el-button>
            </router-link>
            <router-link v-if="hasPlayableClassroom && effectiveClassroomRoute" :to="effectiveClassroomRoute">
              <el-button type="success" size="small">
                <el-icon class="mr-1"><VideoPlay /></el-icon>进入 AI 课堂
              </el-button>
            </router-link>
            <template v-if="isCourseOwner">
              <!-- 生成中：不重复发起 -->
              <el-button
                v-if="parsedInfo.isPending"
                size="small"
                type="info"
                plain
                disabled
              >
                <el-icon class="mr-1 is-loading"><Loading /></el-icon>
                课堂生成中…
              </el-button>
              <!-- 尚未有课堂：才显示主入口 -->
              <el-button
                v-else-if="!hasPlayableClassroom"
                size="small"
                type="primary"
                @click="showClassroomDialog = true"
                :disabled="courseDocuments.length === 0"
              >
                <el-icon class="mr-1"><VideoPlay /></el-icon>
                生成课堂
              </el-button>
              <!-- 已有课堂：仅保留低调的重新生成 -->
              <el-button
                v-else
                size="small"
                type="default"
                plain
                @click="showClassroomDialog = true"
                :disabled="courseDocuments.length === 0"
              >
                <el-icon class="mr-1"><Switch /></el-icon>
                重新生成
              </el-button>
              <el-button v-if="activeTab === 'notes'" @click="showNewNote = true" type="default" class="flex items-center gap-2 text-sm">
                <el-icon class="w-4 h-4"><EditPen /></el-icon>
                新建笔记
              </el-button>
              <el-button
                v-if="canManageNetqaIngest"
                size="small"
                type="primary"
                data-test="header-netqa-ingest"
                @click="openIngestDialog"
              >
                上传五源语料
              </el-button>
              <router-link v-else-if="!isNetqaCourse" to="/upload">
                <el-button type="primary">上传文档</el-button>
              </router-link>
            </template>
          </div>
        </div>
      </div>

      <!-- Tabs（P2-5：el-tabs 替换手写按钮） -->
      <el-tabs v-model="activeTab" class="mb-6">
        <el-tab-pane v-if="isNetqaCourse" :label="`权威五源库 (${netqaDocs.length})`" name="netqa_sources" />
        <el-tab-pane v-if="parsedInfo.outline?.sections?.length" :label="`课程大纲 (${parsedInfo.outline.sections.length} 章节)`" name="outline" />
        <el-tab-pane :label="`课程文档 (${courseDocuments.length})`" name="documents" />
        <el-tab-pane :label="`课程笔记 (${courseNotes.length})`" name="notes" />
      </el-tabs>

      <!-- NetQA 五源课程资源 Tab -->
      <div v-if="activeTab === 'netqa_sources' && isNetqaCourse" class="space-y-5">
        <div class="grid grid-cols-2 sm:grid-cols-5 gap-3">
          <div
            v-for="key in ['textbook', 'syllabus', 'slides', 'exam', 'online']"
            :key="key"
            class="card p-3.5 cursor-pointer transition-colors"
            :class="netqaSourceFilter === key ? 'border-[var(--color-primary)] bg-[var(--color-primary-light)]' : ''"
            @click="netqaSourceFilter = netqaSourceFilter === key ? '' : key"
          >
            <div class="text-xs text-[var(--text-muted)]">{{ SOURCE_TYPE_LABELS[key] || key }}</div>
            <div class="text-xl font-bold tabular-nums text-[var(--text-primary)] mt-1">
              {{ netqaBySource[key] ?? 0 }}
              <span class="text-xs font-normal text-[var(--text-muted)]">份</span>
            </div>
          </div>
        </div>

        <div class="card overflow-hidden">
          <div class="px-4 py-3 border-b border-[var(--border-default)] flex flex-wrap items-center justify-between gap-2 bg-[var(--bg-secondary)]">
            <span class="text-xs font-medium text-[var(--text-secondary)]">
              第 8 版基准多源语料清单（v1 基线文档受只读保护，不可删除）
            </span>
            <div class="flex items-center gap-2">
              <el-button
                v-if="canManageNetqaIngest"
                size="small"
                type="primary"
                data-test="open-netqa-ingest"
                @click="openIngestDialog"
              >
                上传五源语料
              </el-button>
              <el-button size="small" plain :loading="netqaDocsLoading" @click="loadNetqaDocuments">
                刷新语料
              </el-button>
            </div>
          </div>
          <div v-if="filteredNetqaDocs.length === 0" class="py-10 text-center text-xs text-[var(--text-muted)]">
            当前分类暂无语料文档
          </div>
          <div v-else class="divide-y divide-[var(--border-default)]">
            <div
              v-for="d in filteredNetqaDocs"
              :key="d.id"
              class="px-4 py-3 flex items-center justify-between gap-3 text-sm"
            >
              <div class="min-w-0">
                <div class="font-medium text-[var(--text-primary)] truncate">{{ d.filename }}</div>
                <div class="text-xs text-[var(--text-muted)] mt-0.5 flex flex-wrap gap-2">
                  <span>类型：{{ SOURCE_TYPE_LABELS[d.source_type] || d.source_type }}</span>
                  <span>版本：{{ d.corpus_version }}</span>
                  <span v-if="d.chunk_count !== undefined">切片：{{ d.chunk_count }}</span>
                </div>
              </div>
              <div class="flex items-center gap-2 shrink-0">
                <span
                  v-if="d.is_v1_baseline || d.corpus_version === 'netqa_v3' || d.corpus_version === 'netqa_exam_v1'"
                  class="text-[11px] px-2 py-0.5 rounded bg-[var(--bg-tertiary)] text-[var(--text-muted)]"
                >
                  v1 冻结基线
                </span>
                <el-button
                  v-else-if="canManageNetqaIngest"
                  size="small"
                  type="danger"
                  plain
                  @click="removeNetqaDoc(d.id)"
                >
                  删除
                </el-button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Outline Tab -->
      <div v-if="activeTab === 'outline' && parsedInfo.outline" class="space-y-6">
        <div class="card p-6">
          <div class="flex flex-col sm:flex-row sm:items-start justify-between gap-4 mb-5 pb-5 border-b border-[var(--border-default)]">
            <div>
              <div class="flex items-center gap-2">
                <h2 class="text-lg font-bold text-[var(--text-primary)]">
                  {{ parsedInfo.outline.title || course?.name }}
                </h2>
                <span v-if="parsedInfo.outline.difficulty" class="text-xs px-2.5 py-0.5 rounded-full bg-[var(--color-primary-light)] text-[var(--color-primary)] font-medium">
                  {{ parsedInfo.outline.difficulty }}
                </span>
              </div>
              <p v-if="parsedInfo.displayText" class="text-sm text-[var(--text-muted)] mt-2 leading-relaxed max-w-3xl">
                {{ parsedInfo.displayText }}
              </p>
            </div>

            <router-link v-if="hasPlayableClassroom && effectiveClassroomRoute" :to="effectiveClassroomRoute" class="flex-shrink-0">
              <el-button type="primary">
                <el-icon class="mr-1.5"><VideoPlay /></el-icon>进入 AI 互动课堂
              </el-button>
            </router-link>
          </div>

          <!-- 章节列表 -->
          <div class="space-y-4">
            <div
              v-for="(section, idx) in parsedInfo.outline.sections"
              :key="section.id || idx"
              class="p-4 rounded-xl bg-[var(--bg-secondary)] border border-[var(--border-default)] hover:border-[var(--color-primary)]/40 transition-colors"
            >
              <div class="flex items-center justify-between mb-2">
                <div class="flex items-center gap-2.5">
                  <span class="w-6 h-6 rounded-md bg-[var(--color-primary-light)] text-[var(--color-primary)] text-xs font-bold flex items-center justify-center">
                    {{ idx + 1 }}
                  </span>
                  <h3 class="font-semibold text-sm text-[var(--text-primary)]">
                    {{ section.title }}
                  </h3>
                </div>
                <span v-if="section.difficulty" class="text-[11px] px-2 py-0.5 rounded bg-[var(--surface-card)] text-[var(--text-muted)] border border-[var(--border-default)]">
                  {{ section.difficulty }}
                </span>
              </div>

              <p v-if="section.objective" class="text-xs text-[var(--text-muted)] mb-3 pl-8">
                目标：{{ section.objective }}
              </p>

              <div v-if="section.key_points && section.key_points.length > 0" class="pl-8 flex flex-wrap gap-1.5">
                <span
                  v-for="(point, pIdx) in section.key_points"
                  :key="pIdx"
                  class="text-[11px] px-2 py-0.5 rounded-md bg-[var(--bg-tertiary)] text-[var(--text-secondary)] border border-[var(--border-default)]"
                >
                  # {{ point }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Documents Tab -->
      <div v-if="activeTab === 'documents'">
        <div class="flex items-center justify-between mb-4">
          <p class="text-sm text-[var(--text-muted)]">课程关联的文档</p>
          <el-button v-if="isCourseOwner" @click="showAddDocDialog = true">添加文档</el-button>
        </div>

        <EmptyState
          v-if="courseDocuments.length === 0"
          :icon="DocumentAdd"
          :message="isReadOnlyPublicCourse && isNetqaCourse ? '公共课程的权威学习资料已收录于「权威五源库」标签页' : '此课程暂无文档'"
        >
          <el-button v-if="isCourseOwner" @click="showAddDocDialog = true">添加第一个文档</el-button>
          <el-button v-else-if="isNetqaCourse" plain @click="activeTab = 'netqa_sources'">查看权威五源库</el-button>
        </EmptyState>

        <div v-else class="card divide-y divide-[var(--border-default)]">
          <div
            v-for="doc in courseDocuments"
            :key="doc.id"
            class="p-4 flex items-center gap-4"
          >
            <div class="w-10 h-10 bg-[var(--bg-tertiary)] rounded-lg flex items-center justify-center flex-shrink-0">
              <el-icon class="w-5 h-5 text-[var(--text-secondary)]"><Document /></el-icon>
            </div>
            <div class="flex-1 min-w-0">
              <h3 class="font-medium text-[var(--text-primary)] truncate">{{ doc.filename }}</h3>
              <p class="text-sm text-[var(--text-muted)]">{{ doc.chunk_count }} chunks · {{ statusText(doc.status) }}</p>
            </div>
            <el-button
              v-if="isCourseOwner"
              @click="removeDoc(doc.id)"
              title="从课程移除"
              aria-label="从课程移除"
            >
              <el-icon class="w-4 h-4"><Delete /></el-icon>
            </el-button>
          </div>
        </div>
      </div>

      <!-- Notes Tab -->
      <div v-if="activeTab === 'notes'">
        <!-- New Note Editor -->
        <div v-if="isCourseOwner && showNewNote" class="mb-6">
          <NoteEditor
            v-model:title="newNote.title"
            v-model:content="newNote.content"
            v-model:tags="newNote.tags"
            @save="onNewNoteDraftInput"
          />
          <div class="flex items-center justify-end gap-3 mt-3">
            <el-button @click="cancelNewNote">取消</el-button>
            <el-button @click="saveNewNote" type="primary">保存笔记</el-button>
          </div>
        </div>

        <EmptyState
          v-if="courseNotes.length === 0 && (!isCourseOwner || !showNewNote)"
          :icon="EditPen"
          message="此课程暂无笔记"
        >
          <el-button v-if="isCourseOwner" @click="showNewNote = true">创建第一条笔记</el-button>
        </EmptyState>

        <div v-else class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <!-- Inline edit note -->
          <template v-for="note in courseNotes" :key="note.id">
            <div v-if="isCourseOwner && editingNoteId === note.id" class="md:col-span-2">
              <NoteEditor
                v-model:title="editNote.title"
                v-model:content="editNote.content"
                v-model:tags="editNote.tags"
                @save="onEditNoteDraftInput"
              />
              <div class="flex items-center justify-end gap-3 mt-3">
                <el-button @click="cancelEditNote">取消</el-button>
                <el-button @click="saveEditNote" type="primary">保存</el-button>
              </div>
            </div>
            <NoteCard
              v-else
              :note="note"
              :course-name="course?.name"
              @click="isCourseOwner ? openEditNote(note) : undefined"
              @edit="isCourseOwner ? openEditNote(note) : undefined"
              @delete="isCourseOwner ? confirmDeleteNote(note) : undefined"
            />
          </template>
        </div>
      </div>
    </template>

    <!-- 教师五源语料增量上传弹窗（POST /api/teacher/ingest） -->
    <el-dialog
      v-if="canManageNetqaIngest"
      v-model="showIngestDialog"
      title="上传五源权威语料并增量入库"
      width="520px"
      :close-on-click-modal="false"
      data-test="netqa-ingest-dialog"
    >
      <div class="space-y-4">
        <div>
          <label class="block text-xs font-medium text-[var(--text-secondary)] mb-1.5">
            语料来源类型（source_type）
          </label>
          <el-select
            v-model="ingestForm.source_type"
            class="w-full"
            placeholder="请选择语料类型"
            data-test="ingest-source-type"
          >
            <el-option
              v-for="opt in ingestSourceOptions"
              :key="opt.value"
              :label="`${opt.label}（${opt.value}）`"
              :value="opt.value"
            />
          </el-select>
          <p class="text-[11px] text-[var(--text-muted)] mt-1">
            同步执行解析 → 切块 → 向量化 → 落库（同内容幂等覆盖）；真题（exam）不经此入口。
          </p>
        </div>

        <div>
          <label class="block text-xs font-medium text-[var(--text-secondary)] mb-1.5">
            选择文件（支持 {{ ingestExtensionsLabel }}）
          </label>
          <div
            class="rounded-xl border border-dashed border-[var(--border-default)] bg-[var(--bg-secondary)] p-4 text-center space-y-2"
          >
            <input
              ref="ingestFileInput"
              type="file"
              class="hidden"
              :accept="ingestAcceptAttr"
              data-test="ingest-file-input"
              @change="onIngestFileChange"
            />
            <div v-if="ingestFile" class="flex items-center justify-between gap-2 text-left bg-[var(--bg-primary)] px-3 py-2 rounded-lg border border-[var(--border-default)]">
              <div class="min-w-0">
                <div class="text-sm font-medium text-[var(--text-primary)] truncate">{{ ingestFile.name }}</div>
                <div class="text-[11px] text-[var(--text-muted)] tabular-nums">{{ formatFileSize(ingestFile.size) }}</div>
              </div>
              <el-button size="small" plain @click="clearIngestFile">更换</el-button>
            </div>
            <div v-else class="space-y-2 py-2">
              <p class="text-xs text-[var(--text-muted)]">点击选择单个课程文档（PDF / DOCX / PPTX / Markdown / TXT）</p>
              <el-button size="small" plain @click="triggerIngestFilePick">选择本地文件</el-button>
            </div>
          </div>
        </div>

        <div class="pt-1">
          <button
            type="button"
            class="text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)] underline underline-offset-2"
            @click="showIngestAdvanced = !showIngestAdvanced"
          >
            {{ showIngestAdvanced ? '收起高级选项' : '高级选项（版本 / 第8版档案）' }}
          </button>
          <div v-if="showIngestAdvanced" class="mt-3 space-y-3">
            <div>
              <label class="block text-xs text-[var(--text-muted)] mb-1">语料版本（corpus_version）</label>
              <el-input
                v-model="ingestForm.corpus_version"
                size="small"
                placeholder="默认 netqa_v2_ed8"
                data-test="ingest-corpus-version"
              />
            </div>
            <div class="flex items-center justify-between gap-2">
              <div>
                <div class="text-xs font-medium text-[var(--text-secondary)]">第 8 版教材档案（profile=ed8）</div>
                <div class="text-[11px] text-[var(--text-muted)]">跳过前置页/附录A答案/附录B/尾页，自动升级语料版本</div>
              </div>
              <el-switch v-model="ingestForm.profile_ed8" data-test="ingest-profile-ed8" />
            </div>
            <template v-if="ingestForm.profile_ed8">
              <div>
                <label class="block text-xs text-[var(--text-muted)] mb-1">物理页→书页偏移（page_offset）</label>
                <el-input-number
                  v-model="ingestForm.page_offset"
                  :min="-50"
                  :max="50"
                  size="small"
                  controls-position="right"
                  data-test="ingest-page-offset"
                />
                <p class="text-[11px] text-[var(--text-muted)] mt-1">书页 = PDF 物理页 − page_offset（先用 3 页小样校准）</p>
              </div>
              <div class="flex items-center justify-between gap-2">
                <div>
                  <div class="text-xs font-medium text-[var(--text-secondary)]">释疑/习题：题干与解答隔离</div>
                  <div class="text-[11px] text-[var(--text-muted)]">题干入检索，解答隔离不参与检索</div>
                </div>
                <el-switch v-model="ingestForm.qa_isolation" data-test="ingest-qa-isolation" />
              </div>
            </template>
          </div>
        </div>

        <div
          v-if="ingestError"
          class="text-xs px-3 py-2 rounded-lg border border-[var(--color-error)]/40 bg-[var(--color-error-light)] text-[var(--color-error)] break-words"
          data-test="ingest-error"
        >
          {{ ingestError }}
        </div>
      </div>

      <template #footer>
        <el-button :disabled="ingesting" @click="showIngestDialog = false">取消</el-button>
        <el-button
          type="primary"
          :loading="ingesting"
          :disabled="!ingestFile || !ingestForm.source_type || ingesting"
          data-test="submit-netqa-ingest"
          @click="submitNetqaIngest"
        >
          {{ ingesting ? '解析与入库中...' : '开始解析并入库' }}
        </el-button>
      </template>
    </el-dialog>

    <!-- Add Document Dialog（P2-3：DocumentPicker radio 模式） -->
    <el-dialog
      v-model="showAddDocDialog"
      title="添加文档到课程"
      width="500px"
      :close-on-click-modal="false"
    >
      <DocumentPicker
        v-model="selectedDocId"
        mode="radio"
        :documents="availableDocs"
        empty-text="没有可添加的文档，请先上传文档"
      />
      <template #footer>
        <el-button @click="showAddDocDialog = false">取消</el-button>
        <el-button type="primary" :disabled="!selectedDocId" @click="addDoc">添加</el-button>
      </template>
    </el-dialog>

    <!-- Delete Note Confirmation（P2-2：ConfirmDialog） -->
    <ConfirmDialog
      v-model="showDeleteNoteConfirm"
      title="删除笔记"
      message="确定要删除此笔记吗？此操作不可撤销。"
      @confirm="doDeleteNote"
    />

    <!-- AI 互动课堂生成（传 courseId 则原课覆盖重做） -->
    <GenerateClassroomDialog
      v-model="showClassroomDialog"
      :documents="courseDocuments"
      :course-id="courseId"
      @generated="onClassroomGenerated"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useCourseStore } from '../stores/course'
import { useAuthStore } from '../stores/auth'
import { useNoteStore } from '../stores/note'
import type { NoteDetail } from '../stores/note'
import { useDocumentStore } from '../stores/document'
import { useToastStore } from '../stores/toast'
import {
  getNetqaDocuments,
  deleteNetqaDocument,
  getIngestMeta,
  ingestNetqaDocument,
  INGEST_SOURCE_TYPES,
  SOURCE_TYPE_LABELS,
  type NetQADocumentItem,
  type IngestSourceType,
  type IngestMetaResp,
} from '../services/dualRole'
import { useNoteDraft, writeNoteDraft, readNoteDraft, removeNoteDraft } from '../composables/useNoteDraft'
import type { NoteDraftData } from '../composables/useNoteDraft'
import type { Document as DocumentModel } from '../types/models'
import NoteCard from '../components/NoteCard.vue'
import NoteEditor from '../components/NoteEditor.vue'
import EmptyState from '../components/common/EmptyState.vue'
import SkeletonList from '../components/common/SkeletonList.vue'
import ConfirmDialog from '../components/common/ConfirmDialog.vue'
import DocumentPicker from '../components/common/DocumentPicker.vue'
import GenerateClassroomDialog from '../components/classroom/GenerateClassroomDialog.vue'
import { useReducedMotion } from '../composables/useReducedMotion'
import {
  Reading,
  EditPen,
  Document,
  Delete,
  WarningFilled,
  DocumentAdd,
  ArrowLeft,
  VideoPlay,
  Tickets,
  Loading,
  Switch,
  TrendCharts,
} from '@/components/icons'
import gsap from 'gsap'

import { parseCourseDescription } from '../utils/course'

interface NoteFormState {
  title: string
  content: string
  tags: string[]
}

const route = useRoute()
const router = useRouter()
const courseStore = useCourseStore()
const authStore = useAuthStore()
const noteStore = useNoteStore()
const documentStore = useDocumentStore()
const toast = useToastStore()
// P1-1：GSAP 动画降级（prefers-reduced-motion）
const { prefersReduced } = useReducedMotion()

const pageContainer = ref<HTMLElement | null>(null)
const courseHeader = ref<HTMLElement | null>(null)
const courseId = computed(() => route.params.id as string)
const course = computed(() => courseStore.currentCourse)
const activeTab = ref<'netqa_sources' | 'documents' | 'notes' | 'outline'>('documents')
const netqaDocs = ref<NetQADocumentItem[]>([])
const netqaBySource = ref<Record<string, number>>({})
const netqaSourceFilter = ref('')
const netqaDocsLoading = ref(false)
const isCourseOwner = computed(() => course.value?.is_owner !== false)
const isReadOnlyPublicCourse = computed(() => course.value?.is_owner === false)
const courseEngine = computed<'standard' | 'netqa_v2_ed8'>(() =>
  course.value?.ontology_engine === 'netqa_v2_ed8' ? 'netqa_v2_ed8' : 'standard'
)
const isNetqaCourse = computed(() => courseEngine.value === 'netqa_v2_ed8')
const canManageNetqaIngest = computed(
  () => isNetqaCourse.value && authStore.isTeacher && isCourseOwner.value
)

// 教师五源语料增量上传弹窗状态
const showIngestDialog = ref(false)
const showIngestAdvanced = ref(false)
const ingesting = ref(false)
const ingestError = ref('')
const ingestFile = ref<File | null>(null)
const ingestFileInput = ref<HTMLInputElement | null>(null)
const ingestMeta = ref<IngestMetaResp | null>(null)
const ingestForm = ref<{
  source_type: IngestSourceType
  corpus_version: string
  profile_ed8: boolean
  page_offset: number
  qa_isolation: boolean
}>({
  source_type: 'slides',
  corpus_version: 'netqa_v2_ed8',
  profile_ed8: false,
  page_offset: 0,
  qa_isolation: false,
})
const ingestSourceOptions = computed(() => {
  const allowed = ingestMeta.value?.source_types
  if (!allowed || allowed.length === 0) return INGEST_SOURCE_TYPES
  return INGEST_SOURCE_TYPES.filter(opt => allowed.includes(opt.value))
})
const ingestExtensions = computed(() =>
  ingestMeta.value?.extensions?.length
    ? ingestMeta.value.extensions
    : ['docx', 'md', 'markdown', 'pdf', 'pptx', 'txt']
)
const ingestExtensionsLabel = computed(() =>
  ingestExtensions.value.map(ext => `.${ext}`).join(' / ')
)
const ingestAcceptAttr = computed(() =>
  ingestExtensions.value.map(ext => `.${ext}`).join(',')
)

async function openIngestDialog(): Promise<void> {
  ingestError.value = ''
  showIngestDialog.value = true
  if (!ingestMeta.value) {
    try {
      ingestMeta.value = await getIngestMeta()
    } catch {
      /* 使用默认白名单兜底 */
    }
  }
}

function triggerIngestFilePick(): void {
  ingestFileInput.value?.click()
}

function onIngestFileChange(e: Event): void {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0] || null
  ingestFile.value = file
  ingestError.value = ''
}

function clearIngestFile(): void {
  ingestFile.value = null
  if (ingestFileInput.value) ingestFileInput.value.value = ''
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

async function submitNetqaIngest(): Promise<void> {
  if (!ingestFile.value || !ingestForm.value.source_type) return
  ingesting.value = true
  ingestError.value = ''
  try {
    const useEd8 = ingestForm.value.profile_ed8
    const res = await ingestNetqaDocument(ingestFile.value, {
      source_type: ingestForm.value.source_type,
      corpus_version: ingestForm.value.corpus_version.trim() || 'netqa_v2_ed8',
      profile: useEd8 ? 'ed8' : null,
      page_offset: useEd8 ? ingestForm.value.page_offset : undefined,
      qa_isolation: useEd8 ? ingestForm.value.qa_isolation : undefined,
    })
    toast.success(
      `入库成功：《${res.filename}》共写入 ${res.documents} 份文档、${res.chunks} 个知识切片`
    )
    clearIngestFile()
    showIngestDialog.value = false
    await loadNetqaDocuments()
  } catch (err) {
    const e = err as { response?: { data?: { detail?: string } }; message?: string }
    const detail = e?.response?.data?.detail || e?.message || '上传入库失败，请检查文件格式与网络'
    ingestError.value = detail
    toast.error(detail)
  } finally {
    ingesting.value = false
  }
}
const filteredNetqaDocs = computed(() =>
  netqaSourceFilter.value
    ? netqaDocs.value.filter(d => d.source_type === netqaSourceFilter.value)
    : netqaDocs.value
)

async function loadNetqaDocuments(): Promise<void> {
  netqaDocsLoading.value = true
  try {
    const resp = await getNetqaDocuments()
    netqaDocs.value = resp.items || []
    netqaBySource.value = resp.by_source || {}
  } catch {
    /* 非实验通道或未启用时静默忽略 */
  } finally {
    netqaDocsLoading.value = false
  }
}

async function removeNetqaDoc(docId: string): Promise<void> {
  try {
    await deleteNetqaDocument(docId)
    toast.success('已删除语料文档')
    await loadNetqaDocuments()
  } catch {
    /* 拦截器已提示 */
  }
}
const showNewNote = ref(false)
const editingNoteId = ref<string | null>(null)

// Documents tab
const courseDocuments = ref<DocumentModel[]>([])
const showAddDocDialog = ref(false)
const selectedDocId = ref<string | null>(null)
const showClassroomDialog = ref(false)

// New note form
const newNote = ref<NoteFormState>({ title: '', content: '', tags: [] })

// Edit note form
const editNote = ref<NoteFormState>({ title: '', content: '', tags: [] })

// Delete note
const showDeleteNoteConfirm = ref(false)
const deletingNote = ref<NoteDetail | null>(null)

let ctx: gsap.Context | null = null
// P2-4：草稿逻辑。新建草稿 key 含课程 ID（setup 时 route.params 已可读）；
// 编辑草稿 key 含笔记 ID（运行期确定），用纯函数 + 本地 timer
const newDraft = useNoteDraft(`note_draft_${route.params.id as string}`)
let editDraftTimer: ReturnType<typeof setTimeout> | null = null

const parsedInfo = computed(() => parseCourseDescription(course.value?.description))
const hasPlayableClassroom = computed(() => {
  return (
    !parsedInfo.value.isPending &&
    (Boolean(parsedInfo.value.classroomId) || Boolean(parsedInfo.value.classroomUrl))
  )
})
const effectiveClassroomRoute = computed(() => {
  if (course.value?.id) {
    return `/courses/${course.value.id}/classroom`
  }
  if (parsedInfo.value.classroomUrl && parsedInfo.value.classroomUrl.startsWith('/')) {
    return parsedInfo.value.classroomUrl
  }
  return null
})
const loading = computed(() => courseStore.loading)
const effectiveDocCount = computed(() => {
  if (courseDocuments.value.length > 0) return courseDocuments.value.length
  if (parsedInfo.value.sourceDocIds && parsedInfo.value.sourceDocIds.length > 0) {
    return parsedInfo.value.sourceDocIds.length
  }
  return course.value?.document_count || 0
})
const courseNotes = computed<NoteDetail[]>(() =>
  noteStore.notes.filter(n => n.course_space_id === courseId.value)
)
const availableDocs = computed<DocumentModel[]>(() => {
  const inCourse = new Set(courseDocuments.value.map(d => d.id))
  return documentStore.documents.filter(d => d.status === 'ready' && !inCourse.has(d.id))
})

async function loadCourseData(): Promise<void> {
  try {
    await courseStore.fetchCourse(courseId.value)
    if (parsedInfo.value.outline?.sections && parsedInfo.value.outline.sections.length > 0) {
      activeTab.value = 'outline'
    }
  } catch (_e) {
    toast.error('加载课程数据失败')
  }
}

async function loadCourseDocuments(): Promise<void> {
  try {
    const docs = await courseStore.fetchCourseDocuments(courseId.value)
    if (docs && docs.length > 0) {
      courseDocuments.value = docs
    } else if (parsedInfo.value.sourceDocIds && parsedInfo.value.sourceDocIds.length > 0) {
      if (documentStore.documents.length === 0) {
        await documentStore.fetchDocuments()
      }
      const matched = documentStore.documents.filter(d =>
        parsedInfo.value.sourceDocIds?.includes(d.id)
      )
      courseDocuments.value = matched
    } else {
      courseDocuments.value = []
    }
  } catch (_e) {
    courseDocuments.value = []
  }
}

async function addDoc(): Promise<void> {
  if (!selectedDocId.value) return
  try {
    await courseStore.addDocumentToCourse(courseId.value, selectedDocId.value)
    toast.success('文档已添加到课程')
    showAddDocDialog.value = false
    selectedDocId.value = null
    await loadCourseDocuments()
  } catch (_e) {
    toast.error('添加失败')
  }
}

/** 文档状态中文映射（与其他文档列表页 statusText 对齐） */
function statusText(status: string): string {
  switch (status) {
    case 'ready': return '已就绪'
    case 'processing': return '处理中'
    case 'error': return '错误'
    default: return '待处理'
  }
}

async function removeDoc(docId: string): Promise<void> {
  try {
    await courseStore.removeDocumentFromCourse(courseId.value, docId)
    toast.success('文档已从课程移除')
    await loadCourseDocuments()
  } catch (_e) {
    toast.error('移除失败')
  }
}

// Note CRUD（P2-4：草稿由 useNoteDraft 提供）
function onNewNoteDraftInput(): void {
  newDraft.saveDraftDebounced({ ...newNote.value } as NoteDraftData)
}

function onEditNoteDraftInput(): void {
  if (!editingNoteId.value) return
  if (editDraftTimer) clearTimeout(editDraftTimer)
  const key = `note_edit_draft_${editingNoteId.value}`
  const data = { ...editNote.value } as NoteDraftData
  editDraftTimer = setTimeout(() => writeNoteDraft(key, data), 1000)
}

function cancelNewNote(): void {
  showNewNote.value = false
  newNote.value = { title: '', content: '', tags: [] }
  newDraft.clearDraft()
}

async function saveNewNote(): Promise<void> {
  if (!newNote.value.title.trim() && !newNote.value.content.trim()) return
  try {
    await noteStore.createNote({
      title: newNote.value.title,
      content: newNote.value.content,
      tags: newNote.value.tags,
      course_id: courseId.value
    })
    toast.success('笔记已保存')
    cancelNewNote()
  } catch (_e) {
    toast.error('保存失败')
  }
}

function openEditNote(note: NoteDetail): void {
  editingNoteId.value = note.id
  editNote.value = {
    title: note.title || '',
    content: note.content || '',
    tags: [...(note.tags || [])] as string[]
  }
  // 恢复该笔记的编辑草稿（如有）
  const restored = readNoteDraft(`note_edit_draft_${note.id}`)
  if (restored && (restored.title || restored.content)) {
    editNote.value.title = restored.title
    editNote.value.content = restored.content
    editNote.value.tags = restored.tags || editNote.value.tags
  }
}

function cancelEditNote(): void {
  editingNoteId.value = null
  if (editDraftTimer) {
    clearTimeout(editDraftTimer)
    editDraftTimer = null
  }
}

async function saveEditNote(): Promise<void> {
  if (!editingNoteId.value) return
  try {
    await noteStore.updateNote(editingNoteId.value, {
      title: editNote.value.title,
      content: editNote.value.content,
      tags: editNote.value.tags
    })
    toast.success('笔记已更新')
    removeNoteDraft(`note_edit_draft_${editingNoteId.value}`)
    if (editDraftTimer) {
      clearTimeout(editDraftTimer)
      editDraftTimer = null
    }
    editingNoteId.value = null
  } catch (_e) {
    toast.error('更新失败')
  }
}

function confirmDeleteNote(note: NoteDetail): void {
  deletingNote.value = note
  showDeleteNoteConfirm.value = true
}

async function doDeleteNote(): Promise<void> {
  if (!deletingNote.value) return
  try {
    await noteStore.deleteNote(deletingNote.value.id)
    toast.success('笔记已删除')
  } catch (_e) {
    toast.error('删除失败')
  }
  showDeleteNoteConfirm.value = false
  deletingNote.value = null
}

// AI 互动课堂：课堂生成完成回调
function onClassroomGenerated(result: { jobId: string; courseId?: string }): void {
  toast.success(`课堂生成已提交！Job: ${result.jobId.slice(0, 8)}…`)
  // 刷新课程数据以同步可能的 course 更新
  loadCourseData()
}

onMounted(async () => {
  await loadCourseData()
  if (isNetqaCourse.value) {
    activeTab.value = 'netqa_sources'
    void loadNetqaDocuments()
  }
  const tasks: Promise<unknown>[] = [noteStore.fetchNotes()]
  if (isCourseOwner.value) {
    tasks.push(documentStore.fetchDocuments(), loadCourseDocuments())
  } else if (!isNetqaCourse.value) {
    tasks.push(loadCourseDocuments())
  }
  await Promise.all(tasks)

  // 恢复本课程的新建草稿（仅课程所有者；key 含课程 ID；P2-4）
  if (isCourseOwner.value) {
    const draft = newDraft.restoreDraft()
    if (draft) {
      newNote.value = {
        title: draft.title,
        content: draft.content,
        tags: draft.tags || []
      }
      showNewNote.value = true
    }
  }

  // P1-1：减少动态偏好下跳过入场动画
  if (prefersReduced.value) return
  ctx = gsap.context(() => {
    if (courseHeader.value) {
      gsap.from(courseHeader.value, {
        y: 30,
        opacity: 0,
        duration: 0.6,
        ease: 'power2.out'
      })
    }
  }, pageContainer.value ?? undefined)
})

onUnmounted(() => {
  ctx?.revert()
  if (editDraftTimer) clearTimeout(editDraftTimer)
})
</script>
