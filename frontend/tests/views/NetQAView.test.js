import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import api from '@/services/api'
import NetQAView from '@/views/NetQAView.vue'

// 说明：tests/setup.js 里 Element Plus 的全局注册是空操作，el-* 组件不会被真正解析，
// Vue 会把它们当原生标签渲染并保留插槽内容——因此本文件的断言走"文本/HTML 是否出现"，
// 不依赖 EP 的真实交互行为。
//
// el-dialog 被当原生标签渲染 ⇒ 抽屉插槽内联出现在页面上 ⇒ AblationChart 会被真实挂载。
// echarts 在 jsdom 里没有画布，mock 掉四个子模块（组件测试另有针对性断言）。
const { chartInstance } = vi.hoisted(() => ({
  chartInstance: { setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() },
}))
vi.mock('echarts/core', () => ({
  use: vi.fn(),
  init: vi.fn(() => chartInstance),
  graphic: { LinearGradient: vi.fn() },
}))
vi.mock('echarts/charts', () => ({ BarChart: {}, LineChart: {} }))
vi.mock('echarts/components', () => ({
  GridComponent: {}, TooltipComponent: {}, LegendComponent: {},
}))
vi.mock('echarts/renderers', () => ({ SVGRenderer: {} }))

const STATUS_PAYLOAD = {
  ok: true,
  corpus: { documents: 23, chunks: 2820, annotations: 11550 },
  ontology: { concepts: 523, relations_total: 582, relations_active: 225, relations_pending: 357 },
}

const ONTOLOGY_PAYLOAD = {
  concepts: 523,
  concept_types: { CONCEPT: 303, ALGORITHM: 99, HARDWARE: 26, DATASTRUCTURE: 71, STATE: 24 },
  chunks: 2820,
  annotated_chunks: 2738,
  annotation_coverage: 0.9709,
  relations: 582,
  relations_by_status: { active: 225, pending: 357 },
  cycles: [],
  cq: Array.from({ length: 20 }, (_, i) => ({ cq: `CQ-${i + 1}`, status: 'pass' })),
}

// 与 netqa_eval_v1/results.json 同构（含 M2 对照组与 10-31 复核后的延迟终值）
const EVAL_PAYLOAD = {
  dense: { name: 'M0 (Dense Base)', mode: 'dense', recall_at_5: 0.5088, recall_at_10: 0.7695, ndcg_at_10: 0.5427, pcr: 0.65, dp: 0.44, avg_tokens: 1296.5, avg_latency_ms: 25.41 },
  hybrid: { name: 'M1 (Hybrid Base)', mode: 'hybrid', recall_at_5: 0.5437, recall_at_10: 0.7793, ndcg_at_10: 0.5597, pcr: 0.6917, dp: 0.48, avg_tokens: 1291.4, avg_latency_ms: 88.55 },
  graph: { name: 'M2 (Graph Expansion, undirected)', mode: 'graph', recall_at_5: 0.4008, recall_at_10: 0.7505, ndcg_at_10: 0.3915, pcr: 0.6917, dp: 0.48, avg_tokens: 1370.0, avg_latency_ms: 100.91 },
  contrast: { name: 'M3 (Ours - Contrastive)', mode: 'contrast', recall_at_5: 0.5437, recall_at_10: 0.7813, ndcg_at_10: 0.5564, pcr: 0.7, dp: 0.72, avg_tokens: 1291.4, avg_latency_ms: 107.98 },
  scaffold: { name: 'M4 (Ours - Scaffolding)', mode: 'scaffold', recall_at_5: 0.4657, recall_at_10: 0.7668, ndcg_at_10: 0.4871, pcr: 0.6722, dp: 0.48, avg_tokens: 1321.9, avg_latency_ms: 110.27 },
  full: { name: 'M5 (Ours - Full System)', mode: 'full', recall_at_5: 0.4657, recall_at_10: 0.7688, ndcg_at_10: 0.4837, pcr: 0.6806, dp: 0.72, avg_tokens: 1321.9, avg_latency_ms: 120.16 },
}

function mockApiGet() {
  api.get.mockImplementation((url) => {
    if (url.endsWith('/status')) return Promise.resolve({ data: STATUS_PAYLOAD })
    if (url.endsWith('/ontology/stats')) return Promise.resolve({ data: ONTOLOGY_PAYLOAD })
    if (url.endsWith('/eval/results')) return Promise.resolve({ data: EVAL_PAYLOAD })
    return Promise.resolve({ data: {} })
  })
}

function mountView() {
  return mount(NetQAView, {
    global: { plugins: [createPinia()] },
  })
}

describe('NetQAView 教学实验页', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    mockApiGet()
  })

  it('消融档位包含 M0~M5 六组，M2 无向图扩展对照组不可缺', async () => {
    const wrapper = mountView()
    await flushPromises()
    const text = wrapper.text()
    for (const badge of ['M0', 'M1', 'M2', 'M3', 'M4', 'M5']) {
      expect(text).toContain(badge)
    }
    expect(text).toContain('无向图扩展')
  })

  it('顶栏指标读 /status 与 /ontology/stats，不写死数字', async () => {
    const wrapper = mountView()
    await flushPromises()
    expect(api.get).toHaveBeenCalledWith('/experimental/netqa/status')
    expect(api.get).toHaveBeenCalledWith('/experimental/netqa/ontology/stats')
    const text = wrapper.text()
    expect(text).toContain('2,820')
    expect(text).toContain('523')
    expect(text).toContain('582')
    expect(text).toContain('225')
    expect(text).toContain('97.09%')
    expect(text).toContain('20 / 20 PASS')
  })

  it('指标接口不可用时显示占位符而不是伪造数字', async () => {
    api.get.mockRejectedValue(new Error('network down'))
    const wrapper = mountView()
    await flushPromises()
    const text = wrapper.text()
    expect(text).not.toContain('2,820')
    expect(text).toContain('指标接口不可用')
    expect(text).toContain('评测结果不可用')
  })

  it('基准看板读 /eval/results：含 M2 行与复核后的延迟终值（M0 25.4ms，非冷启动 160ms）', async () => {
    const wrapper = mountView()
    await flushPromises()
    expect(api.get).toHaveBeenCalledWith('/experimental/netqa/eval/results')
    const html = wrapper.html()
    expect(html).toContain('M2 (Graph Expansion, undirected)')
    expect(html).toContain('25.4')
    expect(html).toContain('120.2')
    expect(html).not.toContain('160.0')
    // 六行按 M0→M5 顺序呈现
    const order = ['M0 (Dense Base)', 'M1 (Hybrid Base)', 'M2 (Graph', 'M3 (Ours', 'M4 (Ours', 'M5 (Ours']
      .map((k) => html.indexOf(k))
    expect(order.every((i) => i > 0)).toBe(true)
    expect(order).toEqual([...order].sort((a, b) => a - b))
    // 消融图表与明细表同抽屉：图在上、表在下
    expect(wrapper.text()).toContain('检索质量指标')
    expect(wrapper.text()).toContain('检索开销')
  })

  it('概念徽章显示本体中文 name，而不是剥前缀后的机器 id', async () => {
    api.post.mockResolvedValue({
      data: {
        mode: 'full',
        context: '【核心机制详解】三次握手……',
        tokens: 1291,
        query_concepts: ['NET_CON_ThreeWayHandshake'],
        scaffold_concepts: ['NET_CON_SeqNumber'],
        graph_concepts: [],
        concept_names: {
          NET_CON_ThreeWayHandshake: '三次握手',
          NET_CON_SeqNumber: '序号',
        },
        contrast_pairs: [],
        has_scaffold: true,
        has_contrast: false,
        sources: [],
      },
    })
    const wrapper = mountView()
    await flushPromises()
    await wrapper.vm.handleSearch()
    await flushPromises()
    const text = wrapper.text()
    expect(text).toContain('三次握手')
    expect(text).toContain('序号')
    expect(text).not.toContain('ThreeWayHandshake')
  })

  it('本体未返回 name 时兜底剥前缀并把下划线换成空格', async () => {
    api.post.mockResolvedValue({
      data: {
        mode: 'dense',
        context: 'ctx',
        query_concepts: ['NET_CON_Architecture'],
        scaffold_concepts: [],
        graph_concepts: [],
        concept_names: {},
        contrast_pairs: [],
        has_scaffold: false,
        has_contrast: false,
        sources: [],
      },
    })
    const wrapper = mountView()
    await flushPromises()
    await wrapper.vm.handleSearch()
    await flushPromises()
    expect(wrapper.text()).toContain('Architecture')
    expect(wrapper.text()).not.toContain('NET_CON_Architecture')
  })

  it('回答按 Markdown 渲染：对比矩阵成为真表格而不是竖线文本', async () => {
    api.post.mockResolvedValue({
      data: {
        mode: 'contrast',
        context: '',
        answer: '| 维度 | TCP | UDP |\n| --- | --- | --- |\n| 连接 | 面向连接 | 无连接 |',
        query_concepts: [],
        scaffold_concepts: [],
        graph_concepts: [],
        concept_names: {},
        contrast_pairs: [{ concept_a: 'TCP', concept_b: 'UDP', confidence: 0.95 }],
        has_scaffold: false,
        has_contrast: true,
        sources: [],
      },
    })
    const wrapper = mountView()
    await flushPromises()
    wrapper.vm.result = {
      mode: 'contrast',
      answer: '| 维度 | TCP | UDP |\n| --- | --- | --- |\n| 连接 | 面向连接 | 无连接 |',
      has_contrast: true,
      contrast_pairs: [{ concept_a: 'TCP', concept_b: 'UDP', confidence: 0.95 }],
      sources: [],
      tokens: 1291,
    }
    await flushPromises()
    const md = wrapper.find('.netqa-md')
    expect(md.exists()).toBe(true)
    expect(md.html()).toContain('<table>')
    expect(md.html()).toContain('面向连接')
    expect(wrapper.text()).not.toContain('| 维度 | TCP | UDP |')
  })

  it('切片证据卡展示课件/真题坐标（section_path、unit、locator）', async () => {
    api.post.mockResolvedValue({
      data: {
        mode: 'hybrid',
        context: 'ctx',
        tokens: 900,
        query_concepts: [],
        scaffold_concepts: [],
        graph_concepts: [],
        concept_names: {},
        contrast_pairs: [],
        has_scaffold: false,
        has_contrast: false,
        sources: [
          {
            id: 'chunk-0001',
            title: '第5章 传输层',
            content: 'TCP 报文段首部……',
            unit_type: 'slide',
            unit_ordinal: 12,
            section_path: '传输层/TCP',
            locator: 'p12',
            token_count: 210,
          },
        ],
      },
    })
    const wrapper = mountView()
    await flushPromises()
    await wrapper.vm.handleSearch()
    await flushPromises()
    const text = wrapper.text()
    expect(text).toContain('传输层/TCP')
    expect(text).toContain('slide#12')
    expect(text).toContain('p12')
    expect(text).toContain('210 tok')
  })

  it('/ask 走 SSE 流式：meta 首包填充元数据，token 增量拼接回答', async () => {
    localStorage.setItem('token', 'test-token')
    const events = [
      'data: ' + JSON.stringify({ type: 'meta', mode: 'full', tokens: 1321, query_concepts: ['NET_CON_Congestion'], concept_names: { NET_CON_Congestion: '拥塞控制' }, scaffold_concepts: [], graph_concepts: [], contrast_pairs: [], has_scaffold: false, has_contrast: false, sources: [] }) + '\n\n',
      'data: ' + JSON.stringify({ type: 'token', content: '慢开始' }) + '\n\n',
      'data: ' + JSON.stringify({ type: 'token', content: '通过 RTT 计时' }) + '\n\n',
      'data: [DONE]\n\n',
    ]
    let idx = 0
    const encoder = new TextEncoder()
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      body: {
        getReader: () => ({
          read: async () => {
            if (idx >= events.length) return { done: true, value: undefined }
            const value = encoder.encode(events[idx++])
            return { done: false, value }
          },
        }),
      },
    })

    const wrapper = mountView()
    await flushPromises()
    await wrapper.vm.handleAsk()
    await flushPromises()

    expect(global.fetch).toHaveBeenCalledTimes(1)
    const [url, init] = global.fetch.mock.calls[0]
    expect(url).toBe('/api/experimental/netqa/ask')
    expect(JSON.parse(init.body).stream).toBe(true)
    // /ask 需要登录态（BYOK：按当前用户读模型配置），fetch 不过 axios 拦截器，
    // 必须手动带 Authorization（本用例预置了 token）
    expect(init.headers.Authorization).toBe('Bearer test-token')
    const text = wrapper.text()
    expect(text).toContain('慢开始通过 RTT 计时')
    expect(text).toContain('拥塞控制')
    expect(wrapper.vm.streaming).toBe(false)
  })

  it('/ask 无 token 时请求不带 Authorization，401 时给出可操作提示', async () => {
    localStorage.removeItem('token')
    global.fetch = vi.fn().mockResolvedValue({ ok: false, status: 401, body: null })

    const wrapper = mountView()
    await flushPromises()
    await wrapper.vm.handleAsk()
    await flushPromises()

    const [, init] = global.fetch.mock.calls[0]
    expect(init.headers.Authorization).toBeUndefined()
    expect(wrapper.text()).toContain('登录状态已失效')
    expect(wrapper.text()).not.toContain('HTTP 401')
  })

  it('后端返回 error 事件时进入错误态，不把异常文案当回答渲染', async () => {
    const events = [
      'data: ' + JSON.stringify({ type: 'meta', mode: 'full', tokens: 0, sources: [] }) + '\n\n',
      'data: ' + JSON.stringify({ type: 'error', error: '大模型回答生成异常: 401' }) + '\n\n',
      'data: [DONE]\n\n',
    ]
    let idx = 0
    const encoder = new TextEncoder()
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      body: { getReader: () => ({ read: async () => (idx >= events.length ? { done: true, value: undefined } : { done: false, value: encoder.encode(events[idx++]) }) }) },
    })
    const wrapper = mountView()
    await flushPromises()
    await wrapper.vm.handleAsk()
    await flushPromises()
    expect(wrapper.text()).toContain('请求未完成')
    expect(wrapper.text()).toContain('401')
  })

  it('检索与问答分离：检索结果卡片标题不冒充"自适应教学回答"', async () => {
    api.post.mockResolvedValue({
      data: { mode: 'hybrid', context: '【核心机制详解】……', tokens: 900, sources: [], query_concepts: [], scaffold_concepts: [], graph_concepts: [], concept_names: {}, contrast_pairs: [], has_scaffold: false, has_contrast: false },
    })
    const wrapper = mountView()
    await flushPromises()
    await wrapper.vm.handleSearch()
    await flushPromises()
    expect(wrapper.text()).toContain('检索上下文（未生成回答）')
    expect(wrapper.text()).not.toContain('自适应教学回答')
  })

  it('页面载入即请求的三个接口都带 /experimental/netqa 前缀且不写裸 /api', async () => {
    const wrapper = mountView()
    await flushPromises()
    const urls = api.get.mock.calls.map((c) => c[0])
    expect(urls).toEqual([
      '/experimental/netqa/status',
      '/experimental/netqa/ontology/stats',
      '/experimental/netqa/eval/results',
    ])
    expect(urls.some((u) => u.startsWith('/api'))).toBe(false)
    wrapper.unmount()
  })

  it('不使用常驻动画：页面静止态下没有 animate-pulse', async () => {
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.html()).not.toContain('animate-pulse')
    wrapper.unmount()
  })
})
