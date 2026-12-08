/** Focused ChatView regression tests for course-aware QA requests. */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { flushPromises, shallowMount } from '@vue/test-utils'
import api from '@/services/api'
import ChatView from '@/views/ChatView.vue'

const mocks = vi.hoisted(() => ({
  chatStore: {
    messages: [],
    sessions: [],
    currentSession: null,
    currentSessionTitle: '',
    isStreaming: false,
    starterSuggestions: [],
    starterSuggestionsLoading: false,
    starterSuggestionsError: false,
    askQuestionStream: vi.fn().mockResolvedValue({ success: true }),
    fetchSessions: vi.fn().mockResolvedValue(undefined),
    clearMessages: vi.fn(),
    loadStarterSuggestions: vi.fn().mockResolvedValue(undefined),
    tryResumeIncomplete: vi.fn().mockResolvedValue(undefined),
    cancelStream: vi.fn()
  },
  courseStore: {
    courses: [{ id: 'course-1', name: '计算机网络' }],
    fetchCourses: vi.fn().mockResolvedValue(undefined),
    fetchCourseDocuments: vi.fn().mockResolvedValue([{ id: 'doc-1', status: 'ready' }])
  },
  documentStore: {
    documents: [],
    fetchDocuments: vi.fn().mockResolvedValue(undefined)
  },
  authStore: { isTeacher: false },
  route: { query: {} }
}))

vi.mock('@/stores/chat', () => ({ useChatStore: () => mocks.chatStore }))
vi.mock('@/stores/course', () => ({ useCourseStore: () => mocks.courseStore }))
vi.mock('@/stores/document', () => ({ useDocumentStore: () => mocks.documentStore }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mocks.authStore }))
vi.mock('vue-router', async importOriginal => ({
  ...(await importOriginal()),
  useRoute: () => mocks.route
}))
vi.mock('@/composables/useUserPrefs', () => ({
  useUserPrefs: () => ({ prefs: { value: { botIdleSleep: false } } })
}))
vi.mock('@/composables/useVisualViewport', () => ({
  useVisualViewport: () => ({ containerHeightStyle: {} })
}))
vi.mock('@/composables/useReducedMotion', () => ({
  useReducedMotion: () => ({ prefersReduced: { value: true } })
}))
vi.mock('@/composables/useMarkdown', () => ({
  useMarkdown: () => ({ renderMarkdown: text => text })
}))
vi.mock('gsap', () => ({
  default: {
    context: vi.fn(() => ({ revert: vi.fn() })),
    from: vi.fn(),
    to: vi.fn()
  }
}))

function mountView() {
  return shallowMount(ChatView, {
    global: {
      stubs: {
        ChatInput: {
          name: 'ChatInput',
          template: '<div />',
          props: ['scopeChips'],
          emits: ['add-scope', 'remove-scope', 'send']
        },
        RouterLink: true,
        'el-button': true,
        'el-tooltip': true,
        'el-radio-button': true,
        'el-radio-group': true,
        'el-icon': true,
        'el-tree-select': true,
        Transition: { template: '<div><slot /></div>' }
      }
    }
  })
}

describe('ChatView course-aware QA requests', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.clearAllMocks()
    mocks.chatStore.messages.length = 0
    mocks.chatStore.currentSession = null
    mocks.courseStore.courses = [{ id: 'course-1', name: '计算机网络' }]
    api.get.mockResolvedValue({ data: { personas: [] } })
  })

  it('passes the selected course and keeps ontology mode off', async () => {
    const wrapper = mountView()
    await flushPromises()
    const input = wrapper.findComponent({ name: 'ChatInput' })

    await input.vm.$emit('add-scope', { kind: 'course', id: 'course-1', label: '计算机网络' })
    await flushPromises()
    expect(input.props('scopeChips')).toEqual([
      { key: 'course:course-1', kind: 'course', id: 'course-1', label: '计算机网络' },
      { key: 'doc:doc-1', kind: 'doc', id: 'doc-1', label: 'doc-1' }
    ])

    await input.vm.$emit('send', '什么是三次握手？')
    await flushPromises()
    expect(mocks.chatStore.askQuestionStream).toHaveBeenCalledWith(
      '什么是三次握手？',
      ['doc-1'],
      null,
      'fast',
      [],
      undefined,
      { courseSpaceId: 'course-1', ontologyMode: 'off' }
    )
    wrapper.unmount()
  })

  it('does not select a course implicitly and clears an explicitly removed course', async () => {
    const wrapper = mountView()
    await flushPromises()
    const input = wrapper.findComponent({ name: 'ChatInput' })

    await input.vm.$emit('send', '没有课程的问题')
    await flushPromises()
    expect(mocks.chatStore.askQuestionStream).toHaveBeenLastCalledWith(
      '没有课程的问题',
      [],
      null,
      'fast',
      [],
      undefined,
      { courseSpaceId: null, ontologyMode: 'off' }
    )

    await input.vm.$emit('add-scope', { kind: 'course', id: 'course-1', label: '计算机网络' })
    await flushPromises()
    await input.vm.$emit('remove-scope', {
      key: 'course:course-1',
      kind: 'course',
      id: 'course-1',
      label: '计算机网络'
    })
    await input.vm.$emit('send', '移除课程后的问题')
    await flushPromises()
    expect(mocks.chatStore.askQuestionStream).toHaveBeenLastCalledWith(
      '移除课程后的问题',
      ['doc-1'],
      null,
      'fast',
      [],
      undefined,
      { courseSpaceId: null, ontologyMode: 'off' }
    )
    wrapper.unmount()
  })
})
