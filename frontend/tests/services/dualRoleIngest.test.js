import { describe, it, expect, vi, beforeEach } from 'vitest'

vi.mock('../../src/services/api', () => ({ default: { get: vi.fn(), post: vi.fn() } }))

import api from '../../src/services/api'
import { ingestNetqaDocument } from '../../src/services/dualRole'

describe('ingestNetqaDocument ed8 profile', () => {
  beforeEach(() => {
    api.post.mockReset()
    api.post.mockResolvedValue({ data: { ok: true } })
  })

  it('passes ed8 profile / page_offset / qa_isolation when profile set', async () => {
    const f = new File(['x'], 'book.pdf', { type: 'application/pdf' })
    await ingestNetqaDocument(f, { source_type: 'textbook', profile: 'ed8', page_offset: 3, qa_isolation: true })
    const call = api.post.mock.calls[0]
    expect(call[0]).toBe('/teacher/ingest')
    expect(call[2].silentError).toBe(true)
    expect(call[2].params).toEqual({
      source_type: 'textbook',
      corpus_version: 'netqa_v2_ed8',
      profile: 'ed8',
      page_offset: 3,
      qa_isolation: true,
    })
  })

  it('omits profile params when profile not set', async () => {
    await ingestNetqaDocument(new File(['x'], 'a.pdf'), { source_type: 'textbook' })
    expect(api.post.mock.calls[0][2].params).toEqual({
      source_type: 'textbook',
      corpus_version: 'netqa_v2_ed8',
    })
  })
})
