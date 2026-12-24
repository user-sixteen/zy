/** 全局登录状态：使用 Vue 响应式对象在组件之间共享令牌与用户资料。 */
import { computed, ref } from 'vue'

import { authApi } from '../api'
import { TOKEN_KEY } from '../api/http'

const USER_KEY = 'eqa_user'

/** 从 localStorage 安全读取用户 JSON，缓存损坏时返回 null。 */
function readCachedUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || 'null')
  } catch {
    localStorage.removeItem(USER_KEY)
    return null
  }
}

const token = ref(localStorage.getItem(TOKEN_KEY) || '')
const user = ref(readCachedUser())
const isLoggedIn = computed(() => Boolean(token.value && user.value))
const isAdmin = computed(() => user.value?.role === 'admin')

/** 把令牌与用户资料同时写入内存和 localStorage。 */
function setSession(nextToken, nextUser) {
  token.value = nextToken
  user.value = nextUser
  localStorage.setItem(TOKEN_KEY, nextToken)
  localStorage.setItem(USER_KEY, JSON.stringify(nextUser))
}

/** 清空当前登录会话与浏览器缓存。 */
function clearSession() {
  token.value = ''
  user.value = null
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

/** 登录成功后将服务端返回的令牌与用户资料写入会话。 */
async function login(credentials) {
  const data = await authApi.login(credentials)
  setSession(data.token, data.user)
  return data.user
}

/** 页面刷新时向服务端校验令牌并刷新用户资料。 */
async function hydrate() {
  if (!token.value) return
  try {
    const freshUser = await authApi.me()
    user.value = freshUser
    localStorage.setItem(USER_KEY, JSON.stringify(freshUser))
  } catch {
    clearSession()
  }
}

/** 退出登录：无论后端是否可达都清理本地会话，避免界面卡住。 */
async function logout() {
  try {
    if (token.value) await authApi.logout()
  } catch {
    // 令牌可能已过期，本地清理仍应继续。
  } finally {
    clearSession()
  }
}

export const authStore = {
  token,
  user,
  isLoggedIn,
  isAdmin,
  login,
  logout,
  hydrate,
  clearSession,
}

