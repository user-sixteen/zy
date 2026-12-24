/** 应用入口：初始化路由、登录态恢复与全局认证失效监听。 */
import { createApp } from 'vue'

import App from './App.vue'
import router from './router'
import { authStore } from './stores/auth'
import { useToast } from './composables/useToast'
import './assets/styles.css'

/** 启动应用：先尽力恢复登录用户，再挂载 Vue 实例。 */
async function bootstrap() {
  await authStore.hydrate()
  const app = createApp(App)
  app.use(router)

  // 任意受保护请求返回 401 时统一清理会话并回到登录页。
  window.addEventListener('eqa:unauthorized', () => {
    if (!authStore.token.value) return
    authStore.clearSession()
    useToast().notify('登录状态已过期，请重新登录', 'info')
    if (router.currentRoute.value.name !== 'login') {
      router.replace({ name: 'login', query: { redirect: router.currentRoute.value.fullPath } })
    }
  })

  app.mount('#app')
}

bootstrap()

