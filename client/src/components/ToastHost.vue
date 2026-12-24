<script setup>
/** 全局提示宿主：固定显示在视口右上角，并支持手动关闭。 */
import { AlertCircle, CheckCircle2, Info, X } from 'lucide-vue-next'
import { useToast } from '../composables/useToast'

const { toasts, dismiss } = useToast()
const icons = { success: CheckCircle2, error: AlertCircle, info: Info }
</script>

<template>
  <Teleport to="body">
    <TransitionGroup name="toast" tag="div" class="toast-host" aria-live="polite">
      <div v-for="toast in toasts" :key="toast.id" class="toast-item" :class="`toast-${toast.type}`" role="status">
        <span class="toast-icon"><component :is="icons[toast.type] || Info" :size="18" /></span>
        <span class="toast-message">{{ toast.message }}</span>
        <button class="toast-close" type="button" aria-label="关闭提示" @click="dismiss(toast.id)"><X :size="15" /></button>
      </div>
    </TransitionGroup>
  </Teleport>
</template>

<style scoped>
.toast-host { position: fixed; z-index: 5000; top: 22px; right: 24px; display: flex; flex-direction: column; gap: 10px; width: min(390px, calc(100vw - 32px)); pointer-events: none; }
.toast-item { display: flex; align-items: flex-start; gap: 10px; padding: 13px 12px 13px 14px; color: var(--text); border: 1px solid var(--line); border-radius: 14px; background: rgba(255, 255, 255, 0.96); box-shadow: var(--shadow-md); backdrop-filter: blur(14px); pointer-events: auto; }
.toast-icon { display: grid; flex: 0 0 26px; width: 26px; height: 26px; place-items: center; border-radius: 8px; color: var(--brand-700); background: var(--brand-100); }
.toast-error .toast-icon { color: #b84b4e; background: var(--rose-100); }
.toast-info .toast-icon { color: #3d7198; background: var(--blue-100); }
.toast-message { flex: 1; padding-top: 2px; font-size: 13.5px; line-height: 1.55; overflow-wrap: anywhere; }
.toast-close { display: grid; width: 25px; height: 25px; padding: 0; place-items: center; color: var(--muted); border: 0; border-radius: 7px; background: transparent; }
.toast-close:hover { color: var(--text); background: var(--surface-soft); }
.toast-enter-active, .toast-leave-active { transition: opacity 220ms ease, transform 220ms ease; }
.toast-enter-from, .toast-leave-to { opacity: 0; transform: translateY(-10px) scale(0.97); }
@media (max-width: 600px) { .toast-host { top: 14px; right: 16px; } }
</style>

