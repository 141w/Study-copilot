import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import api from '@/services/api'
import OntologySubgraphCard from '@/components/netqa/OntologySubgraphCard.vue'

const SUBGRAPH_PAYLOAD = {
  seeds: ['NET_ALG_TCP'],
  hops: 2,
  truncated: false,
  total_nodes: 4,
  nodes: [
    { id: 'NET_ALG_TCP', name: 'TCP', type: 'ALGORITHM', hop: 0, role: 'seed', chunk_count: 319 },
    { id: 'NET_CON_IP', name: 'IP', type: 'CONCEPT', hop: 1, role: 'prerequisite', chunk_count: 246 },
    { id: 'NET_CON_Ack', name: '确认号', type: 'CONCEPT', hop: 1, role: 'prerequisite', chunk_count: 141 },
    { id: 'NET_ALG_HTTP', name: 'HTTP', type: 'ALGORITHM', hop: 1, role: 'successor', chunk_count: 90 },
  ],
  edges: [
    { source: 'NET_CON_IP', target: 'NET_ALG_TCP', type: 'PrerequisiteOf', confidence: 0.9, status: 'active' },
    { source: 'NET_CON_Ack', target: 'NET_ALG_TCP', type: 'PrerequisiteOf', confidence: 0.8, status: 'active' },
    { source: 'NET_ALG_TCP', target: 'NET_ALG_HTTP', type: 'PrerequisiteOf', confidence: 0.7, status: 'active' },
  ],
}

function mountCard(props) {
  return mount(OntologySubgraphCard, {
    props: { concepts: ['NET_ALG_TCP'], mode: 'full', ...props },
    global: { plugins: [createPinia()] },
  })
}

describe('OntologySubgraphCard 本体拓扑子图', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    api.get.mockResolvedValue({ data: SUBGRAPH_PAYLOAD })
  })

  it('M0/M1 基线档位不请求接口，并说明本档位不启用拓扑', async () => {
    const wrapper = mountCard({ mode: 'dense' })
    await flushPromises()
    expect(api.get).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('不启用本体拓扑扩展')
  })

  it('M5 档位按概念取子图并渲染节点', async () => {
    const wrapper = mountCard({ mode: 'full' })
    await flushPromises()
    expect(api.get).toHaveBeenCalledWith(
      '/experimental/netqa/ontology/subgraph',
      expect.objectContaining({ params: { concepts: 'NET_ALG_TCP', hops: 2 } }),
    )
    const text = wrapper.text()
    expect(text).toContain('TCP')
    expect(text).toContain('IP')
    expect(text).toContain('确认号')
    expect(text).toContain('4 概念 · 3 关系')
  })

  it('按角色分列渲染，先修在左、命中在中、后继在右', async () => {
    const wrapper = mountCard({ mode: 'full' })
    await flushPromises()
    const groups = wrapper.findAll('g.netqa-subgraph-node')
    expect(groups.length).toBe(4)
    const xs = groups.map((g) => {
      const m = g.attributes('transform').match(/translate\(([\d.]+),/)
      return Number(m[1])
    })
    // 先修两节点 x 最小，种子居中，后继最大
    const seedIdx = 0 // payload 中 TCP 是第 0 个节点
    expect(xs[seedIdx]).toBeGreaterThan(Math.min(...xs))
    expect(xs[3]).toBeGreaterThan(xs[seedIdx])
  })

  it('点击节点 emit select，再次点击取消选中', async () => {
    const wrapper = mountCard({ mode: 'full' })
    await flushPromises()
    const node = wrapper.findAll('g.netqa-subgraph-node')[1]
    await node.trigger('click')
    expect(wrapper.emitted('select')?.[0]).toEqual(['NET_CON_IP'])
    expect(wrapper.text()).toContain('个切片命中')

    await node.trigger('click')
    expect(wrapper.emitted('select')?.[1]).toEqual([''])
  })

  it('接口失败时展示错误而不是空白', async () => {
    api.get.mockRejectedValue({ response: { data: { detail: '本体表未迁移' } } })
    const wrapper = mountCard({ mode: 'full' })
    await flushPromises()
    expect(wrapper.text()).toContain('本体表未迁移')
  })

  it('未链接到概念时不请求接口', async () => {
    const wrapper = mountCard({ mode: 'full', concepts: [] })
    await flushPromises()
    expect(api.get).not.toHaveBeenCalled()
  })

  it('支持通过 query 关键词查询子图并在 400 时展示友好提示', async () => {
    api.get.mockResolvedValueOnce({ data: SUBGRAPH_PAYLOAD })
    const wrapper = mountCard({ mode: 'full', concepts: [], query: '拥塞控制' })
    await flushPromises()
    expect(api.get).toHaveBeenCalledWith(
      '/experimental/netqa/ontology/subgraph',
      expect.objectContaining({
        params: { query: '拥塞控制', hops: 2 },
        silentError: true,
      }),
    )
    expect(wrapper.text()).toContain('TCP')

    api.get.mockRejectedValueOnce({
      response: {
        status: 400,
        data: { detail: '需要 concepts 或能链接到本体概念的 query' },
      },
    })
    await wrapper.setProps({ query: '一个不存在的随机词' })
    await flushPromises()
    expect(wrapper.find('[data-test="subgraph-not-found"]').text()).toContain(
      '未匹配到本体概念，请换更具体的概念词',
    )
  })
})
