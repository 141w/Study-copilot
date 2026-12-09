import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import TeacherStudentsView from '@/views/TeacherStudentsView.vue'
import AnalysisView from '@/views/AnalysisView.vue'
import CourseCard from '@/components/CourseCard.vue'
import CourseDetailView from '@/views/CourseDetailView.vue'
import NetQAGovernanceTabs from '@/components/netqa/NetQAGovernanceTabs.vue'
import OntologyChatPanel from '@/components/chat/OntologyChatPanel.vue'
import { useAuthStore } from '@/stores/auth'
import api from '@/services/api'

vi.mock('@/stores/toast', () => ({
  useToastStore: () => ({
    show: vi.fn(),
    error: vi.fn(),
    success: vi.fn(),
  }),
}))

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
    useRoute: () => ({ path: '/courses/course-pub-1', params: { id: 'course-pub-1' }, query: {} }),
  }
})

describe('Dual-Role Frontend Integration', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    localStorage.clear()
  })

  it('TeacherStudentsView renders student list and opens privacy-safe profile drawer', async () => {
    api.get.mockImplementation((url) => {
      if (url === '/teacher/students') {
        return Promise.resolve({
          data: {
            ok: true,
            count: 1,
            items: [
              {
                id: 'stu-1',
                username: 'zhangsan',
                email: 'zs@example.com',
                role: 'student',
                student_no: '20230601',
                class_name: '23计科1班',
                is_active: true,
                created_at: '2026-11-27T10:00:00',
                quiz_total: 12,
                quiz_wrong: 3,
                qa_count: 8,
              },
            ],
          },
        })
      }
      if (url === '/teacher/students/stu-1/profile') {
        return Promise.resolve({
          data: {
            ok: true,
            student: {
              id: 'stu-1',
              username: 'zhangsan',
              email: 'zs@example.com',
              student_no: '20230601',
              class_name: '23计科1班',
              is_active: true,
            },
            stats: { quiz_total: 12, quiz_wrong: 3, accuracy: 75, qa_count: 8 },
            recent_question_concepts: [{ id: 'NET_ALG_TCP', name: 'TCP 拥塞控制', section_path: '第5章' }],
            recent_questions: [{ query: '什么是慢开始？', mode: 'full', created_at: '2026-11-27T11:00:00' }],
          },
        })
      }
      return Promise.resolve({ data: {} })
    })

    const wrapper = mount(TeacherStudentsView, {
      global: {
        stubs: {
          PageHeader: { template: '<div><h1>{{ title }}</h1><slot name="actions" /></div>', props: ['title', 'subtitle'] },
          EmptyState: true,
          SkeletonList: true,
          'el-input': true,
          'el-button': { template: '<button @click="$emit(\'click\')"><slot /></button>' },
          'el-dialog': true,
          'el-drawer': { template: '<div v-if="modelValue"><slot /></div>', props: ['modelValue'] },
        },
      },
    })

    await flushPromises()
    expect(wrapper.find('[data-test="teacher-students-table"]').text()).toContain('zhangsan')
    expect(wrapper.find('[data-test="teacher-students-table"]').text()).toContain('23计科1班')

    // Click profile button
    const profileBtn = wrapper.findAll('button').find(b => b.text() === '画像')
    expect(profileBtn).toBeTruthy()
    await profileBtn.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('TCP 拥塞控制')
    expect(wrapper.text()).toContain('不包含学生个人私有笔记')
    wrapper.unmount()
  })

  it('AnalysisView switches to class analytics dashboard for teacher role', async () => {
    const authStore = useAuthStore()
    authStore.user = { id: 't1', username: 'teacher01', email: 't@x.com', role: 'teacher' }

    api.get.mockImplementation((url) => {
      if (url === '/teacher/analytics/question-concepts') {
        return Promise.resolve({
          data: {
            ok: true,
            class_name: null,
            days: 30,
            total_questions: 42,
            by_concept: [{ concept_id: 'NET_CON_CongestionControl', name: '拥塞控制', section_path: '5.8', chapter: '第5章', count: 14 }],
            by_chapter: [{ chapter: '第5章 运输层', count: 20 }],
          },
        })
      }
      if (url === '/teacher/analytics/wrong-questions') {
        return Promise.resolve({
          data: {
            ok: true,
            class_name: null,
            days: 30,
            items: [{ quiz_id: 'q1', question: 'TCP与UDP的区别？', question_type: 'choice', concept_ids: ['NET_ALG_TCP'], wrong_count: 9 }],
          },
        })
      }
      if (url === '/teacher/analytics/weak-alerts') {
        return Promise.resolve({
          data: {
            ok: true,
            class_name: null,
            days: 30,
            items: [{ concept_id: 'NET_CON_CongestionControl', name: '拥塞控制', section_path: '5.8', chapter: '第5章', error_rate: 62, wrong_count: 15, total_count: 24, ask_count: 14, alert_score: 78 }],
          },
        })
      }
      return Promise.resolve({ data: [] })
    })

    const wrapper = mount(AnalysisView, {
      global: {
        stubs: {
          'el-input': true,
          'el-radio-group': { template: '<div><slot /></div>' },
          'el-radio-button': true,
          'el-button': { template: '<button @click="$emit(\'click\')"><slot /></button>' },
          'el-tabs': true,
          'el-tab-pane': true,
          'el-icon': true,
          SkeletonList: true,
        },
      },
    })

    await flushPromises()
    expect(wrapper.text()).toContain('班级学情看板')
    expect(wrapper.text()).toContain('双维薄弱知识点预警')
    expect(wrapper.text()).toContain('拥塞控制')
    expect(wrapper.text()).toContain('预警分 78')
    wrapper.unmount()
  })

  it('CourseCard hides edit/delete and shows public read-only badge when is_owner is false', () => {
    const readonlyCard = mount(CourseCard, {
      props: {
        course: {
          id: 'pub-1',
          name: '计算机网络（第8版）',
          description: '权威本体公共课程',
          created_at: '2026-11-27T00:00:00Z',
          ontology_engine: 'netqa_v2_ed8',
          is_public_course: true,
          is_owner: false,
        },
      },
      global: {
        stubs: {
          'el-icon': true,
          'el-button': { template: '<button><slot /></button>' },
        },
      },
    })

    expect(readonlyCard.find('[data-test="public-readonly-badge"]').text()).toContain('公共课程 · 只读')
    expect(readonlyCard.find('[data-test="course-owner-actions"]').exists()).toBe(false)
    readonlyCard.unmount()

    const ownedCard = mount(CourseCard, {
      props: {
        course: {
          id: 'own-1',
          name: '我的个人课程',
          created_at: '2026-11-27T00:00:00Z',
          is_owner: true,
        },
      },
      global: {
        stubs: {
          'el-icon': true,
          'el-button': { template: '<button><slot /></button>' },
        },
      },
    })
    expect(ownedCard.find('[data-test="public-readonly-badge"]').exists()).toBe(false)
    expect(ownedCard.find('[data-test="course-owner-actions"]').exists()).toBe(true)
    ownedCard.unmount()
  })

  it('CourseDetailView renders read-only public NetQA course for student without calling teacher engine API', async () => {
    const authStore = useAuthStore()
    authStore.user = { id: 'stu-1', username: 'stu01', email: 's@x.com', role: 'student' }

    api.get.mockImplementation((url) => {
      if (url === '/courses/course-pub-1') {
        return Promise.resolve({
          data: {
            id: 'course-pub-1',
            name: '计算机网络（第8版）',
            description: '谢希仁第8版课程',
            created_at: '2026-11-27T00:00:00Z',
            ontology_engine: 'netqa_v2_ed8',
            is_public_course: true,
            is_owner: false,
          },
        })
      }
      if (url === '/experimental/netqa/documents') {
        return Promise.resolve({
          data: {
            ok: true,
            items: [
              { id: 'doc-1', filename: '第5章_运输层.pdf', source_type: 'textbook', corpus_version: 'netqa_v2_ed8', chunk_count: 88, is_v1_baseline: true },
            ],
            by_source: { textbook: 1 },
          },
        })
      }
      return Promise.resolve({ data: [] })
    })

    const wrapper = mount(CourseDetailView, {
      global: {
        stubs: {
          'router-link': { template: '<a><slot /></a>' },
          'el-button': { template: '<button @click="$emit(\'click\')"><slot /></button>' },
          'el-icon': true,
          'el-tabs': { template: '<div><slot /></div>' },
          'el-tab-pane': true,
          'el-dialog': { template: '<div v-if="modelValue"><slot /><slot name="footer" /></div>', props: ['modelValue'] },
          'el-select': true,
          'el-option': true,
          'el-input': true,
          EmptyState: true,
          SkeletonList: true,
          ConfirmDialog: true,
          DocumentPicker: true,
          GenerateClassroomDialog: true,
          NoteCard: true,
          NoteEditor: true,
        },
      },
    })

    await flushPromises()
    expect(wrapper.find('[data-test="detail-readonly-badge"]').text()).toContain('公共课程 · 只读')
    expect(wrapper.find('[data-test="open-netqa-ingest"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="header-netqa-ingest"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('第5章_运输层.pdf')
    const calledUrls = api.get.mock.calls.map(c => c[0])
    expect(calledUrls).not.toContain('/teacher/courses/course-pub-1/ontology-engine')
    expect(calledUrls).not.toContain('/courses/course-pub-1/documents')
    wrapper.unmount()
  })

  it('CourseDetailView lets teacher owner upload five-source corpus via POST /teacher/ingest', async () => {
    const authStore = useAuthStore()
    authStore.user = { id: 't1', username: 'teacher01', email: 't@x.com', role: 'teacher' }

    api.get.mockImplementation((url) => {
      if (url === '/courses/course-pub-1') {
        return Promise.resolve({
          data: {
            id: 'course-pub-1',
            name: '计算机网络（第8版）',
            description: '谢希仁第8版课程',
            created_at: '2026-11-27T00:00:00Z',
            ontology_engine: 'netqa_v2_ed8',
            is_public_course: true,
            is_owner: true,
          },
        })
      }
      if (url === '/experimental/netqa/documents') {
        return Promise.resolve({ data: { ok: true, items: [], by_source: {} } })
      }
      if (url === '/teacher/ingest/meta') {
        return Promise.resolve({
          data: {
            ok: true,
            source_types: ['syllabus', 'textbook', 'online', 'slides'],
            extensions: ['docx', 'md', 'pdf', 'pptx', 'txt'],
          },
        })
      }
      return Promise.resolve({ data: [] })
    })

    api.post.mockResolvedValueOnce({
      data: {
        ok: true,
        filename: 'chapter5.pptx',
        source_type: 'slides',
        corpus_version: 'netqa_v2_ed8',
        documents: 1,
        units: 12,
        chunks: 24,
        document_ids: ['netqa-doc-99'],
        char_count: 5400,
      },
    })

    const wrapper = mount(CourseDetailView, {
      global: {
        stubs: {
          'router-link': { template: '<a><slot /></a>' },
          'el-button': { template: '<button @click="$emit(\'click\')"><slot /></button>' },
          'el-icon': true,
          'el-tabs': { template: '<div><slot /></div>' },
          'el-tab-pane': true,
          'el-dialog': { template: '<div v-if="modelValue"><slot /><slot name="footer" /></div>', props: ['modelValue'] },
          'el-select': { template: '<select :value="modelValue" @change="$emit(\'update:modelValue\', $event.target.value)"><slot /></select>', props: ['modelValue'] },
          'el-option': { template: '<option :value="value">{{ label }}</option>', props: ['label', 'value'] },
          'el-input': { template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />', props: ['modelValue'] },
          EmptyState: true,
          SkeletonList: true,
          ConfirmDialog: true,
          DocumentPicker: true,
          GenerateClassroomDialog: true,
          NoteCard: true,
          NoteEditor: true,
        },
      },
    })

    await flushPromises()
    const openBtn = wrapper.find('[data-test="open-netqa-ingest"]')
    expect(openBtn.exists()).toBe(true)
    await openBtn.trigger('click')
    await flushPromises()

    expect(api.get).toHaveBeenCalledWith('/teacher/ingest/meta')

    const file = new File(['slide content'], 'chapter5.pptx', { type: 'application/vnd.openxmlformats-officedocument.presentationml.presentation' })
    const fileInput = wrapper.find('[data-test="ingest-file-input"]')
    Object.defineProperty(fileInput.element, 'files', { value: [file], configurable: true })
    await fileInput.trigger('change')

    await wrapper.find('[data-test="submit-netqa-ingest"]').trigger('click')
    await flushPromises()

    expect(api.post).toHaveBeenCalledWith(
      '/teacher/ingest',
      expect.any(FormData),
      expect.objectContaining({
        params: { source_type: 'slides', corpus_version: 'netqa_v2_ed8' },
        silentError: true,
      }),
    )
    wrapper.unmount()
  })

  it('NetQAGovernanceTabs maps Appendix A.3 flat ontology report KPIs without empty values', async () => {
    api.get.mockImplementation((url) => {
      if (url === '/experimental/netqa/status') {
        return Promise.resolve({
          data: {
            corpus: { chunks: 1200 },
            ontology: { concepts: 185, relations_total: 420, relations_active: 390, relations_pending: 30 },
          },
        })
      }
      if (url === '/experimental/netqa/ontology/report') {
        return Promise.resolve({
          data: {
            cq_total: 20,
            cq_passed: 11,
            cq_partial: 5,
            cq_fail: 4,
            violations_count: 0,
            inferred_count: 77,
          },
        })
      }
      if (url === '/experimental/netqa/neo4j/stats') {
        return Promise.resolve({ data: { connected: true, nodes: 185, relations: 390 } })
      }
      return Promise.resolve({ data: { items: [] } })
    })

    const wrapper = mount(NetQAGovernanceTabs, {
      props: {
        courseId: 'course-pub-1',
        courseName: '计算机网络（第8版）',
        isTeacher: false,
      },
      global: {
        stubs: {
          'router-link': { template: '<a><slot /></a>' },
          'el-button': { template: '<button @click="$emit(\'click\')"><slot /></button>' },
          'el-icon': true,
          'el-tabs': { template: '<div><slot /></div>' },
          'el-tab-pane': { template: '<div><slot /></div>' },
          'el-input': true,
          'el-radio-group': true,
          'el-radio-button': true,
          'el-dialog': true,
          OntologySubgraphCard: {
            props: ['query', 'hops'],
            template: '<div data-test="stub-subgraph">{{ query }}|{{ hops }}</div>',
          },
          AblationChart: true,
        },
      },
    })

    await flushPromises()
    const kpiText = wrapper.find('[data-test="kpi-cq-guard"]').text()
    expect(kpiText).toContain('11 / 20 PASS')
    expect(kpiText).toContain('4 FAIL')
    expect(kpiText).toContain('约束违例 0')
    expect(kpiText).toContain('推理边 77')
    expect(wrapper.find('[data-test="stub-subgraph"]').text()).toBe('拥塞控制|2')
    wrapper.unmount()
  })

  it('OntologyChatPanel sends v2 ed8 corpus, db concept index, and G3+ scaffold params by default', async () => {
    api.get.mockImplementation((url) => {
      if (url === '/courses') {
        return Promise.resolve({
          data: [
            { id: 'c-net', name: '计算机网络（第8版）', ontology_engine: 'netqa_v2_ed8', is_public_course: true },
          ],
        })
      }
      if (url === '/student/public-courses') {
        return Promise.resolve({
          data: {
            ok: true,
            items: [{ id: 'c-net', name: '计算机网络（第8版）', ontology_engine: 'netqa_v2_ed8', is_public_course: true }],
          },
        })
      }
      return Promise.resolve({ data: {} })
    })

    const encoder = new TextEncoder()
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: {
        getReader: () => {
          let step = 0
          return {
            read: async () => {
              if (step === 0) {
                step += 1
                return { done: false, value: encoder.encode('data: {"type":"token","content":"回答内容"}\n\ndata: [DONE]\n\n') }
              }
              return { done: true, value: undefined }
            },
          }
        },
      },
    })
    const origFetch = globalThis.fetch
    globalThis.fetch = fetchMock

    try {
      const studentWrapper = mount(OntologyChatPanel, {
        props: { isTeacher: false },
        global: {
          stubs: {
            'el-select': { template: '<div><slot /></div>' },
            'el-option': true,
            'el-switch': true,
            'el-button': { template: '<button @click="$emit(\'click\')"><slot /></button>' },
            'el-input': true,
            OntologySubgraphCard: true,
          },
        },
      })

      await flushPromises()
      expect(studentWrapper.find('[data-test="corpus-scope-select"]').exists()).toBe(false)

      // 点击预置提问触发流式问答
      const presetBtn = studentWrapper.findAll('button').find(b => b.text().includes('TCP 拥塞控制'))
      expect(presetBtn).toBeTruthy()
      await presetBtn.trigger('click')
      await flushPromises()

      expect(fetchMock).toHaveBeenCalledTimes(1)
      const [, init] = fetchMock.mock.calls[0]
      const body = JSON.parse(init.body)
      expect(body).toMatchObject({
        mode: 'full',
        llm_only: false,
        corpus_version: 'netqa_v2_ed8',
        source_type: null,
        concept_index_source: 'db',
        include_weak_scaffold: true,
        stream: true,
      })
      studentWrapper.unmount()

      const teacherWrapper = mount(OntologyChatPanel, {
        props: { isTeacher: true },
        global: {
          stubs: {
            'el-select': { template: '<div><slot /></div>' },
            'el-option': true,
            'el-switch': true,
            'el-button': { template: '<button @click="$emit(\'click\')"><slot /></button>' },
            'el-input': true,
            OntologySubgraphCard: true,
          },
        },
      })
      await flushPromises()
      expect(teacherWrapper.find('[data-test="corpus-scope-select"]').exists()).toBe(true)
      teacherWrapper.unmount()
    } finally {
      globalThis.fetch = origFetch
    }
  })
})
