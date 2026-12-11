import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { streamNetqaAsk } from '../../src/services/dualRole'

describe('streamNetqaAsk auth refresh', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('token', 'old-token')
    localStorage.setItem('refreshToken', 'refresh-token')
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('retries the SSE request after a 401 and preserves token streaming', async () => {
    const reader = {
      read: vi.fn()
        .mockResolvedValueOnce({
          done: false,
          value: new TextEncoder().encode('data: {"type":"token","content":"hello"}\n\n'),
        })
        .mockResolvedValueOnce({ done: true }),
    }
    fetch
      .mockResolvedValueOnce({ status: 401, ok: false })
      .mockResolvedValueOnce({
        status: 200,
        ok: true,
        json: async () => ({ access_token: 'new-token', refresh_token: 'new-refresh' }),
      })
      .mockResolvedValueOnce({ status: 200, ok: true, body: { getReader: () => reader } })

    const onToken = vi.fn()
    await streamNetqaAsk({ query: 'q' }, { onToken })

    expect(onToken).toHaveBeenCalledWith('hello')
    expect(fetch).toHaveBeenCalledTimes(3)
    expect(fetch.mock.calls[2][1].headers.get('Authorization')).toBe('Bearer new-token')
  })
})
