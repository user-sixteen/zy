<script setup>
/** 登录后主布局：深墨绿侧边栏、移动端抽屉和角色化导航。 */
import { computed, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import {
  BookOpen,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageCircle,
  ShieldCheck,
  X,
} from 'lucide-vue-next'

import BrandMark from '../components/BrandMark.vue'
import { useToast } from '../composables/useToast'
import { authStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const { notify } = useToast()
const drawerOpen = ref(false)

const navItems = computed(() => {
  if (authStore.isAdmin.value) {
    return [
      { name: 'admin-dashboard', label: '工作台', icon: LayoutDashboard },
      { name: 'admin-knowledge', label: '知识库管理', icon: BookOpen },
      { name: 'chat', label: '智能问答', icon: MessageCircle },
    ]
  }
  return [
    { name: 'chat', label: '智能问答', icon: MessageCircle },
    { name: 'knowledge', label: '知识库', icon: BookOpen },
  ]
})

const avatarText = computed(() => (authStore.user.value?.display_name || '访客').slice(0, 1))
const roleLabel = computed(() => (authStore.isAdmin.value ? '系统管理员' : '普通用户'))

/** 清理登录状态并跳转到登录页。 */
async function handleLogout() {
  await authStore.logout()
  notify('你已安全退出', 'info')
  router.replace({ name: 'login' })
}

watch(() => route.fullPath, () => { drawerOpen.value = false })
</script>

<template>
  <div class="app-shell">
    <aside class="sidebar" :class="{ open: drawerOpen }">
      <div class="brand-row">
        <BrandMark :size="40" />
        <div>
          <strong>知屿</strong>
          <span>企业知识库</span>
        </div>
        <button class="drawer-close" type="button" aria-label="关闭导航" @click="drawerOpen = false"><X :size="20" /></button>
      </div>

      <nav class="sidebar-nav" aria-label="主导航">
        <p class="nav-caption">工作空间</p>
        <RouterLink
          v-for="item in navItems"
          :key="item.name"
          :to="{ name: item.name }"
          class="nav-item"
          :class="{ active: route.name === item.name }"
        >
          <component :is="item.icon" :size="19" :stroke-width="1.9" />
          <span>{{ item.label }}</span>
        </RouterLink>
      </nav>

      <div class="sidebar-spacer" />

      <div class="trust-note">
        <span class="trust-icon"><ShieldCheck :size="17" /></span>
        <div>
          <strong>本地模型驱动</strong>
          <span>企业知识留在内网</span>
        </div>
      </div>

      <div class="profile">
        <span class="avatar">{{ avatarText }}</span>
        <div class="profile-meta">
          <strong>{{ authStore.user.value?.display_name }}</strong>
          <span>{{ roleLabel }}</span>
        </div>
        <button class="logout-btn" type="button" title="退出登录" aria-label="退出登录" @click="handleLogout"><LogOut :size="18" /></button>
      </div>
    </aside>

    <Transition name="overlay"><div v-if="drawerOpen" class="sidebar-overlay" @click="drawerOpen = false" /></Transition>

    <div class="main-column">
      <header class="mobile-bar">
        <button class="mobile-menu" type="button" aria-label="打开导航" @click="drawerOpen = true"><Menu :size="22" /></button>
        <div class="mobile-brand"><BrandMark :size="31" /><span>知屿</span></div>
        <span class="mobile-avatar">{{ avatarText }}</span>
      </header>
      <main class="app-main">
        <RouterView v-slot="{ Component }">
          <Transition name="page-fade" mode="out-in">
            <component :is="Component" :key="route.name" />
          </Transition>
        </RouterView>
      </main>
    </div>
  </div>
</template>

<style scoped>
.app-shell { min-height: 100vh; background: var(--canvas); }
.sidebar { position: fixed; z-index: 100; inset: 0 auto 0 0; display: flex; flex-direction: column; width: 252px; padding: 27px 18px 20px; overflow: hidden; color: #d9e8e2; background: var(--ink-950); }
.sidebar::before { position: absolute; top: -150px; left: -90px; width: 330px; height: 330px; border-radius: 50%; background: radial-gradient(circle, rgba(48, 162, 139, 0.21), transparent 68%); content: ''; pointer-events: none; }
.sidebar::after { position: absolute; right: -110px; bottom: 140px; width: 240px; height: 240px; border: 1px solid rgba(216, 237, 180, 0.07); border-radius: 50%; content: ''; pointer-events: none; }
.brand-row { position: relative; z-index: 1; display: flex; align-items: center; gap: 12px; padding: 0 10px 30px; }
.brand-row strong { display: block; color: #f5fbf7; font-family: var(--font-display); font-size: 22px; line-height: 1.1; letter-spacing: 0.08em; }
.brand-row span { display: block; margin-top: 4px; color: #8eaaa2; font-size: 10.5px; letter-spacing: 0.2em; }
.drawer-close { display: none; margin-left: auto; padding: 8px; color: #bdd1ca; border: 0; border-radius: 9px; background: rgba(255, 255, 255, 0.06); }
.sidebar-nav { position: relative; z-index: 1; }
.nav-caption { margin: 0 13px 10px; color: #77958c; font-size: 10.5px; font-weight: 700; letter-spacing: 0.18em; }
.nav-item { position: relative; display: flex; align-items: center; gap: 12px; height: 47px; margin: 5px 0; padding: 0 14px; color: #a9c0b8; border: 1px solid transparent; border-radius: 13px; font-size: 14px; font-weight: 550; transition: 180ms ease; }
.nav-item:hover { color: #f2faf6; background: rgba(255, 255, 255, 0.055); }
.nav-item.active { color: #102d2a; background: linear-gradient(105deg, #e2f2c3, #9cdecc); border-color: rgba(255, 255, 255, 0.38); box-shadow: 0 9px 22px rgba(4, 20, 18, 0.26); font-weight: 700; }
.nav-item.active::after { position: absolute; right: 13px; width: 5px; height: 5px; border-radius: 50%; background: var(--ink-900); content: ''; opacity: 0.52; }
.sidebar-spacer { flex: 1; }
.trust-note { position: relative; z-index: 1; display: flex; align-items: center; gap: 10px; margin: 0 3px 17px; padding: 12px 11px; border: 1px solid rgba(183, 222, 211, 0.1); border-radius: 13px; background: rgba(255, 255, 255, 0.035); }
.trust-icon { display: grid; width: 31px; height: 31px; flex: 0 0 31px; place-items: center; color: #b8e3d3; border-radius: 9px; background: rgba(119, 204, 177, 0.12); }
.trust-note strong { display: block; color: #d5e6df; font-size: 11.5px; font-weight: 600; }
.trust-note span:not(.trust-icon) { display: block; margin-top: 2px; color: #7f9c93; font-size: 10.5px; }
.profile { position: relative; z-index: 1; display: flex; align-items: center; gap: 10px; padding: 15px 4px 0; border-top: 1px solid rgba(207, 232, 221, 0.1); }
.avatar { display: grid; width: 38px; height: 38px; flex: 0 0 38px; place-items: center; color: var(--ink-950); border-radius: 12px; background: linear-gradient(140deg, #eaf3c9, #8fd9c5); font-family: var(--font-display); font-size: 16px; font-weight: 700; }
.profile-meta { min-width: 0; flex: 1; }
.profile-meta strong { display: block; overflow: hidden; color: #eff8f4; font-size: 13px; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }
.profile-meta span { display: block; margin-top: 1px; color: #829f96; font-size: 11px; }
.logout-btn { display: grid; width: 34px; height: 34px; padding: 0; place-items: center; color: #86a49b; border: 0; border-radius: 10px; background: transparent; transition: 160ms ease; }
.logout-btn:hover { color: #ffd1cb; background: rgba(216, 97, 97, 0.14); }
.main-column { min-width: 0; min-height: 100vh; margin-left: 252px; }
.app-main { min-height: 100vh; }
.mobile-bar { display: none; }
.sidebar-overlay { display: none; }
.page-fade-enter-active, .page-fade-leave-active { transition: opacity 150ms ease, transform 150ms ease; }
.page-fade-enter-from { opacity: 0; transform: translateY(5px); }
.page-fade-leave-to { opacity: 0; }
.overlay-enter-active, .overlay-leave-active { transition: opacity 200ms ease; }
.overlay-enter-from, .overlay-leave-to { opacity: 0; }

@media (max-width: 980px) {
  .sidebar { width: 270px; transform: translateX(-105%); transition: transform 240ms cubic-bezier(.2,.8,.2,1); box-shadow: 20px 0 60px rgba(8, 28, 25, 0.22); }
  .sidebar.open { transform: translateX(0); }
  .drawer-close { display: grid; place-items: center; }
  .main-column { margin-left: 0; }
  .app-main { min-height: calc(100vh - 62px); }
  .sidebar-overlay { position: fixed; z-index: 90; inset: 0; display: block; background: rgba(9, 28, 26, 0.48); backdrop-filter: blur(3px); }
  .mobile-bar { position: sticky; z-index: 70; top: 0; display: flex; align-items: center; justify-content: space-between; height: 62px; padding: 0 19px; border-bottom: 1px solid rgba(220, 228, 221, 0.8); background: rgba(243, 245, 241, 0.9); backdrop-filter: blur(16px); }
  .mobile-menu { display: grid; width: 38px; height: 38px; padding: 0; place-items: center; color: var(--ink-900); border: 1px solid var(--line); border-radius: 11px; background: var(--surface); }
  .mobile-brand { display: flex; align-items: center; gap: 8px; color: var(--ink-950); font-family: var(--font-display); font-size: 18px; font-weight: 700; letter-spacing: 0.06em; }
  .mobile-avatar { display: grid; width: 33px; height: 33px; place-items: center; color: #fff; border-radius: 10px; background: var(--ink-900); font-size: 12px; font-weight: 650; }
}
</style>

