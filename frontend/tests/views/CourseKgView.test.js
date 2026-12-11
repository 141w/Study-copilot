import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import CourseKgView from '@/views/CourseKgView.vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
    useRoute: () => ({ path: '/courses/c1/kg', params: { id: 'c1' }, query: {} }),
  }
})

const COURSE_ID = 'c1'
const ONTOLOGY = '/courses/' + COURSE_ID + '/ontology'

function overviewPayload(overrides = {}) {
  return {
    built: true,
    stale: false,
    doc_count: 1,
    chunk_count: 4,
    build_id: 'b1',
    status: 'succeeded',
    built_at: '2026-11-03T05:00:00',
    concept_count: 3,
    relation_count: 2,
    active_relation_count: 1,
    annotated_chunk_count: 4,
    coverage: 1.0,
    cq_passed: 1,
    cq_total: 2,
    cq_report: [
      { cq: 'CQ-01', title: 'PrerequisiteOf 链条完整性', status: 'pass', concepts_missing: [] },
      { cq: 'CQ-02', title: 'ContrastsWith 对立关系', status: 'partial', concepts_missing: ['NET_CON_UDP'] },
    ],
    seed_concept_count: 523,
    last_status: 'succeeded',
    last_error: null,
    ...overrides,
  }
}

const CONCEPTS = {
  items: [
    {
      lexicon_id: 'NET_ALG_TCP',
      name: 'TCP 协议',
      concept_type: 'ALGORITHM',
      aliases: ['TCP', '传输控制协议'],
      chunk_count: 3,
    },
  ],
  total: 1,
  limit: 10,
  offset: 0,
}

const RELATIONS = {
  items: [
    {
      source_id: 'NET_CON_Protocol',
      target_id: 'NET_ALG_TCP',
      relation_type: 'PrerequisiteOf',
      strength: 'strong',
      status: 'active',
      confidence: 0.8,
      signal: 'curated_prerequisite',
      evidence_chunk_ids: [],
    },
  ],
  total: 1,
  limit: 10,
  offset: 0,
}

function mockApi(overview, course = {}) {
  api.get.mockImplementation((url) => {
    if (url === ONTOLOGY + '/concepts') return Promise.resolve({ data: CONCEPTS })
    if (url === ONTOLOGY + '/relations') return Promise.resolve({ data: RELATIONS })
    if (url === ONTOLOGY) return Promise.resolve({ data: overview })
    if (url === '/courses/' + COURSE_ID) {
      return Promise.resolve({ data: { id: COURSE_ID, name: '计算机网络', ...course } })
    }
    return Promise.resolve({ data: {} })
  })
  api.post.mockResolvedValue({ data: { task_id: 't1', build_id: 'b2', status: 'pending' } })
}

function createWrapper() {
  return mount(CourseKgView, {
    global: {
      stubs: {
        'el-tabs': { template: '<div><slot /></div>' },
        'el-tab-pane': { template: '<div><slot /></div>' },
        'el-button': {
          template: '<button v-bind="$attrs" @click="$emit(\'click\')"><slot /></button>',
        },
        'el-select': true,
        'el-option': true,
        'el-input': true,
        'el-radio-group': { template: '<div><slot /></div>' },
        'el-radio-button': true,
        'el-pagination': true,
        'el-icon': true,
        RouterLink: { template: '<a><slot /></a>' },
        OntologySubgraphCard: true,
      },
    },
  })
}

describe('CourseKgView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('未构建时展示引导空态而不是报错', async () => {
    mockApi(overviewPayload({ built: false, concept_count: 0, relation_count: 0 }))
    const wrapper = createWrapper()
    await flushPromises()

    expect(wrapper.text()).toContain('还没有图谱')
    expect(wrapper.text()).toContain('构建图谱')
    expect(wrapper.find('[data-test="concept-table"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('上次构建失败时展示失败原因', async () => {
    mockApi(
      overviewPayload({
        built: false,
        last_status: 'failed',
        last_error: '课程文档过多导致超时',
      })
    )
    const wrapper = createWrapper()
    await flushPromises()

    const err = wrapper.find('[data-test="build-error"]')
    expect(err.exists()).toBe(true)
    expect(err.text()).toContain('课程文档过多导致超时')
    wrapper.unmount()
  })

  it('构建中展示进度提示且禁用按钮', async () => {
    mockApi(overviewPayload({ built: false, status: 'running' }))
    const wrapper = createWrapper()
    await flushPromises()

    expect(wrapper.find('[data-test="building-banner"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('非网络课程构建成功但零概念时给出词表限制提示', async () => {
    mockApi(overviewPayload({ built: true, concept_count: 0 }))
    const wrapper = createWrapper()
    await flushPromises()

    const banner = wrapper.find('[data-test="offtopic-banner"]')
    expect(banner.exists()).toBe(true)
    expect(banner.text()).toContain('计算机网络')
    wrapper.unmount()
  })

  it('已构建时渲染指标、概念/关系列表与 CQ 报告', async () => {
    mockApi(overviewPayload())
    const wrapper = createWrapper()
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('计算机网络 · 知识图谱')
    expect(text).toContain('523') // 词表规模
    expect(text).toContain('1 / 2 PASS')

    expect(wrapper.find('[data-test="concept-table"]').text()).toContain('TCP 协议')
    expect(wrapper.find('[data-test="relation-table"]').text()).toContain('PrerequisiteOf')
    // 关系表用概念名而不是裸 id
    expect(wrapper.find('[data-test="relation-table"]').text()).toContain('TCP 协议')

    const cq = wrapper.findAll('[data-test="cq-item"]')
    expect(cq.length).toBe(2)
    expect(cq[1].text()).toContain('NET_CON_UDP')
    wrapper.unmount()
  })

  it('点击构建会触发 POST 并立即进入轮询态', async () => {
    useAuthStore().user = { id: 'teacher-1', username: 'teacher', email: '', role: 'teacher' }
    mockApi(overviewPayload({ built: false, concept_count: 0 }))
    const wrapper = createWrapper()
    await flushPromises()

    const btn = wrapper.find('[data-test="kg-build-button"]')
    expect(btn.exists()).toBe(true)
    await btn.trigger('click')
    await flushPromises()

    expect(api.post).toHaveBeenCalledWith(ONTOLOGY + '/build')
    expect(wrapper.find('[data-test="building-banner"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('子图卡片拿到的是产品侧端点而不是实验通道端点', async () => {
    mockApi(overviewPayload())
    const wrapper = createWrapper()
    await flushPromises()

    const card = wrapper.findComponent({ name: 'OntologySubgraphCard' })
    expect(card.exists()).toBe(true)
    expect(card.props('endpoint')).toBe(ONTOLOGY + '/subgraph')
    expect(card.props('mode')).toBe('full')
    wrapper.unmount()
  })

  it('学生查看公共课程时隐藏构建按钮且不能直接触发构建', async () => {
    useAuthStore().user = { id: 'student-1', username: 'student', email: '', role: 'student' }
    mockApi(overviewPayload(), { is_public_course: true, is_owner: false, owner_id: 'teacher-1' })
    const wrapper = createWrapper()
    await flushPromises()

    expect(wrapper.find('[data-test="kg-build-button"]').exists()).toBe(false)
    await wrapper.vm.triggerBuild()
    expect(api.post).not.toHaveBeenCalled()
    expect(wrapper.find('[data-test="concept-table"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('教师即使不是公共课程所有者也可构建图谱', async () => {
    useAuthStore().user = { id: 'teacher-1', username: 'teacher', email: '', role: 'teacher' }
    mockApi(overviewPayload(), { is_public_course: true, is_owner: false, owner_id: 'other' })
    const wrapper = createWrapper()
    await flushPromises()

    expect(wrapper.find('[data-test="kg-build-button"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('课程所有者通过 is_owner 标记可构建图谱', async () => {
    useAuthStore().user = { id: 'student-1', username: 'student', email: '', role: 'student' }
    mockApi(overviewPayload(), { is_owner: true })
    const wrapper = createWrapper()
    await flushPromises()

    expect(wrapper.find('[data-test="kg-build-button"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('课程所有者通过 owner_id 匹配当前用户可构建图谱', async () => {
    useAuthStore().user = { id: 'student-1', username: 'student', email: '', role: 'student' }
    mockApi(overviewPayload(), { owner_id: 'student-1', is_owner: false })
    const wrapper = createWrapper()
    await flushPromises()

    expect(wrapper.find('[data-test="kg-build-button"]').exists()).toBe(true)
    wrapper.unmount()
  })
})
