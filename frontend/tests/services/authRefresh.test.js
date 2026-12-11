import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { fetchWithAuthRefresh } from '../../src/services/authRefresh'

describe('fetchWithAuthRefresh', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('refreshes once and retries with the new access token', async () => {
    localStorage.setItem('token', 'old-token')
    localStorage.setItem('refreshToken', 'refresh-token')
    fetch
      .mockResolvedValueOnce({ status: 401, ok: false })
      .mockResolvedValueOnce({
        status: 200,
        ok: true,
        json: async () => ({ access_token: 'new-token', refresh_token: 'new-refresh' }),
      })
      .mockResolvedValueOnce({ status: 200, ok: true })

    const response = await fetchWithAuthRefresh('/api/chat/discuss', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{}',
    })

    expect(response.status).toBe(200)
    expect(fetch).toHaveBeenCalledTimes(3)
    expect(fetch.mock.calls[0][1].headers.get('Authorization')).toBe('Bearer old-token')
    expect(fetch.mock.calls[1][0]).toContain('/api/auth/refresh')
    expect(fetch.mock.calls[2][1].headers.get('Authorization')).toBe('Bearer new-token')
    expect(fetch.mock.calls[2][1].body).toBe('{}')
    expect(localStorage.getItem('token')).toBe('new-token')
  })

  it('does not refresh non-401 responses', async () => {
    localStorage.setItem('token', 'token')
    fetch.mockResolvedValueOnce({ status: 500, ok: false })

    const response = await fetchWithAuthRefresh('/api/experimental/netqa/ask')

    expect(response.status).toBe(500)
    expect(fetch).toHaveBeenCalledTimes(1)
  })
})
