/** 路由配置：按角色控制管理员页面，并在进入前校验登录态与页面标题。 */
import { createRouter, createWebHistory } from 'vue-router'

import { authStore } from '../stores/auth'

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/LoginView.vue'),
    meta: { title: '登录' },
  },
  {
    path: '/',
    component: () => import('../layouts/AppLayout.vue'),
    children: [
      {
        path: '',
        name: 'home',
        redirect: () => (authStore.isAdmin.value ? { name: 'admin-dashboard' } : { name: 'chat' }),
      },
      {
        path: 'admin/dashboard',
        name: 'admin-dashboard',
        component: () => import('../views/DashboardView.vue'),
        meta: { requiresAuth: true, adminOnly: true, title: '工作台' },
      },
      {
        path: 'admin/knowledge',
        name: 'admin-knowledge',
        component: () => import('../views/KnowledgeView.vue'),
        meta: { requiresAuth: true, adminOnly: true, title: '知识库管理' },
      },
      {
        path: 'chat',
        name: 'chat',
        component: () => import('../views/ChatView.vue'),
        meta: { requiresAuth: true, title: '智能问答' },
      },
      {
        path: 'knowledge',
        name: 'knowledge',
        component: () => import('../views/KnowledgeView.vue'),
        meta: { requiresAuth: true, title: '企业知识库' },
      },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach((to) => {
  if (to.meta.title) document.title = `${to.meta.title} · 知屿`
  const hasToken = Boolean(authStore.token.value && authStore.user.value)

  if (to.meta.requiresAuth && !hasToken) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.name === 'login' && hasToken) {
    return authStore.isAdmin.value ? { name: 'admin-dashboard' } : { name: 'chat' }
  }
  if (to.meta.adminOnly && !authStore.isAdmin.value) {
    return { name: 'chat' }
  }
  return true
})

export default router

