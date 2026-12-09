import { describe, it, expect, vi, beforeEach } from 'vitest'

// Mock the api module
vi.mock('@/services/api', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
  },
}))

// Mock the router
vi.mock('@/router', () => ({
  default: {
    push: vi.fn(),
  },
}))

import { setActivePinia, createPinia } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import api from '@/services/api'
import router from '@/router'

describe('Auth Store', () => {
  let store

  beforeEach(() => {
    setActivePinia(createPinia())
    store = useAuthStore()
    vi.clearAllMocks()
    localStorage.clear()
  })

  it('has correct initial state when no token stored', () => {
    expect(store.user).toBeNull()
    expect(store.token).toBeNull()
    expect(store.isAuthenticated).toBe(false)
  })

  it('login stores token and fetches user', async () => {
    const loginResponse = {
      data: {
        access_token: 'test-token',
        refresh_token: 'test-refresh',
      },
    }
    const userResponse = {
      data: { id: 1, username: 'testuser', email: 'test@example.com' },
    }
    api.post.mockResolvedValue(loginResponse)
    api.get.mockResolvedValue(userResponse)

    await store.login('testuser', 'password123')

    expect(store.token).toBe('test-token')
    expect(store.refreshToken).toBe('test-refresh')
    expect(store.isAuthenticated).toBe(true)
    expect(store.user).toEqual(userResponse.data)
    expect(localStorage.setItem).toHaveBeenCalledWith('token', 'test-token')
    expect(localStorage.setItem).toHaveBeenCalledWith('refreshToken', 'test-refresh')
  })

  it('register sends correct data to API', async () => {
    const registerResponse = { data: { id: 1, username: 'newuser' } }
    api.post.mockResolvedValue(registerResponse)

    const result = await store.register({
      username: 'newuser',
      email: 'new@example.com',
      password: 'StudyPass9',
      confirmPassword: 'StudyPass9',
      turnstileToken: 'ts-token'
    })

    expect(api.post).toHaveBeenCalledWith('/auth/register', {
      username: 'newuser',
      email: 'new@example.com',
      password: 'StudyPass9',
      confirm_password: 'StudyPass9',
      turnstile_token: 'ts-token',
      captcha_id: null,
      captcha_answer: null,
    })
    expect(result).toEqual(registerResponse.data)
  })

  it('register omits turnstile token when not provided', async () => {
    const registerResponse = { data: { id: 1, username: 'newuser' } }
    api.post.mockResolvedValue(registerResponse)

    await store.register({
      username: 'newuser',
      email: 'new@example.com',
      password: 'StudyPass9',
      captchaId: 'cap-1',
      captchaAnswer: '7'
    })

    expect(api.post).toHaveBeenCalledWith('/auth/register', {
      username: 'newuser',
      email: 'new@example.com',
      password: 'StudyPass9',
      confirm_password: 'StudyPass9',
      turnstile_token: null,
      captcha_id: 'cap-1',
      captcha_answer: '7',
    })
  })

  it('register includes student_no and class_name when provided', async () => {
    const registerResponse = { data: { id: 2, username: 'stu1', role: 'student', student_no: '2026001', class_name: '计科2201' } }
    api.post.mockResolvedValue(registerResponse)

    await store.register({
      username: 'stu1',
      email: 'stu1@example.com',
      password: 'StudyPass9',
      studentNo: ' 2026001 ',
      className: ' 计科2201 ',
    })

    expect(api.post).toHaveBeenCalledWith('/auth/register', {
      username: 'stu1',
      email: 'stu1@example.com',
      password: 'StudyPass9',
      confirm_password: 'StudyPass9',
      student_no: '2026001',
      class_name: '计科2201',
      turnstile_token: null,
      captcha_id: null,
      captcha_answer: null,
    })
  })

  it('logout clears state and redirects', () => {
    // Set some state first
    store.token = 'some-token'
    store.refreshToken = 'some-refresh'
    store.user = { id: 1, username: 'user' }

    store.logout()

    expect(store.token).toBeNull()
    expect(store.refreshToken).toBeNull()
    expect(store.user).toBeNull()
    expect(store.isAuthenticated).toBe(false)
    expect(localStorage.removeItem).toHaveBeenCalledWith('token')
    expect(localStorage.removeItem).toHaveBeenCalledWith('refreshToken')
    expect(router.push).toHaveBeenCalledWith('/login')
  })

  it('updateProfile calls PUT /auth/me and syncs user state', async () => {
    const response = { data: { id: 1, username: 'renamed', email: 'new@example.com' } }
    api.put.mockResolvedValue(response)

    const updated = await store.updateProfile({ username: 'renamed', email: 'new@example.com' })

    expect(api.put).toHaveBeenCalledWith('/auth/me', {
      username: 'renamed',
      email: 'new@example.com',
    })
    expect(updated).toEqual(response.data)
    expect(store.user).toEqual(response.data)
  })

  it('updateProfile propagates errors for the view to render', async () => {
    api.put.mockRejectedValue(new Error('conflict'))

    await expect(store.updateProfile({ username: 'taken' })).rejects.toThrow('conflict')
  })

  it('changePassword calls PUT /auth/password with mapped field names', async () => {
    api.put.mockResolvedValue({ data: { detail: '密码已更新' } })

    await store.changePassword('old12345', 'new67890')

    expect(api.put).toHaveBeenCalledWith('/auth/password', {
      old_password: 'old12345',
      new_password: 'new67890',
    })
  })
})
