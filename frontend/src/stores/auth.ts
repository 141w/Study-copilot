import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import api from '../services/api'
import router from '../router'
import type { User, AuthTokens, UserRole } from '../types/models'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const token = ref<string | null>(localStorage.getItem('token') || null)
  const refreshToken = ref<string | null>(localStorage.getItem('refreshToken') || null)
  const cachedRole = ref<UserRole>(
    (localStorage.getItem('userRole') as UserRole) || 'student'
  )

  const isAuthenticated = computed(() => !!token.value)
  const role = computed<UserRole>(() => user.value?.role || cachedRole.value || 'student')
  const isTeacher = computed(() => role.value === 'teacher')
  const isStudent = computed(() => role.value === 'student')

  async function login(username: string, password: string): Promise<AuthTokens> {
    const params = new URLSearchParams()
    params.append('username', username)
    params.append('password', password)

    const response = await api.post<AuthTokens>('/auth/login', params)

    token.value = response.data.access_token
    refreshToken.value = response.data.refresh_token
    localStorage.setItem('token', token.value)
    localStorage.setItem('refreshToken', refreshToken.value)
    if (response.data.role) {
      cachedRole.value = response.data.role
      localStorage.setItem('userRole', response.data.role)
    }

    await fetchUser()

    return response.data
  }

  async function register(payload: {
    username: string
    email: string
    password: string
    confirmPassword?: string
    studentNo?: string
    className?: string
    turnstileToken?: string
    captchaId?: string
    captchaAnswer?: string
  }): Promise<User> {
    const body: Record<string, unknown> = {
      username: payload.username,
      email: payload.email,
      password: payload.password,
      confirm_password: payload.confirmPassword ?? payload.password,
      turnstile_token: payload.turnstileToken || null,
      captcha_id: payload.captchaId || null,
      captcha_answer: payload.captchaAnswer ?? null
    }
    if (payload.studentNo?.trim()) {
      body.student_no = payload.studentNo.trim()
    }
    if (payload.className?.trim()) {
      body.class_name = payload.className.trim()
    }

    const response = await api.post<User>('/auth/register', body)

    return response.data
  }

  async function fetchUser(): Promise<void> {
    if (!token.value) return

    try {
      const response = await api.get<User>('/auth/me')
      user.value = response.data
      if (response.data?.role) {
        cachedRole.value = response.data.role
        localStorage.setItem('userRole', response.data.role)
      }
    } catch (error) {
      logout()
    }
  }

  function logout(): void {
    token.value = null
    refreshToken.value = null
    user.value = null
    cachedRole.value = 'student'
    localStorage.removeItem('token')
    localStorage.removeItem('refreshToken')
    localStorage.removeItem('userRole')
    router.push('/login')
  }

  /**
   * 更新当前用户资料（用户名/邮箱）。后端未提供的字段（undefined）保持不变；
   * 成功后同步本地 user 状态。
   */
  async function updateProfile(payload: { username?: string; email?: string }): Promise<User> {
    const response = await api.put<User>('/auth/me', payload)
    user.value = response.data
    return response.data
  }

  /**
   * 修改密码：需提供原密码，新密码 ≥ 8 位且含字母+数字（后端校验）。
   */
  async function changePassword(oldPassword: string, newPassword: string): Promise<void> {
    await api.put('/auth/password', {
      old_password: oldPassword,
      new_password: newPassword
    })
  }

  if (token.value) {
    fetchUser()
  }

  return {
    user,
    token,
    refreshToken,
    isAuthenticated,
    role,
    isTeacher,
    isStudent,
    login,
    register,
    fetchUser,
    updateProfile,
    changePassword,
    logout
  }
})
