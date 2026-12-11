import { describe, expect, it, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import HomeView from '@/views/HomeView.vue'

const { mockPush } = vi.hoisted(() => ({ mockPush: vi.fn() }))

vi.mock('vue-router', async (importOriginal) => ({
  ...(await importOriginal()),
  useRouter: () => ({ push: mockPush }),
}))

vi.mock('gsap', () => ({
  default: { registerPlugin: vi.fn(), context: vi.fn() },
}))
vi.mock('gsap/ScrollTrigger', () => ({ ScrollTrigger: {} }))
vi.mock('@/composables/useReducedMotion', () => ({
  useReducedMotion: () => ({ prefersReduced: { value: true } }),
}))

function createWrapper() {
  return mount(HomeView, {
    global: {
      stubs: {
        RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
        CopilotBotAvatar: true,
        'el-button': true,
        'el-icon': true,
      },
    },
  })
}

describe('HomeView navigation', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    mockPush.mockClear()
  })

  it('模型配置功能卡跳转到 /model-config 而不是废弃的 /settings', async () => {
    const wrapper = createWrapper()
    await flushPromises()

    const card = wrapper.findAll('.card').find(el => el.text().includes('多端凭证与模型自选'))
    expect(card).toBeDefined()
    await card.trigger('click')

    expect(mockPush).toHaveBeenCalledWith('/model-config')
    expect(mockPush).not.toHaveBeenCalledWith('/settings')
    wrapper.unmount()
  })
})
