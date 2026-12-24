<script setup>
/** 通用弹窗：支持 ESC 关闭、背景点击关闭、滚动锁定与插槽式内容。 */
import { onBeforeUnmount, onMounted, watch } from 'vue'
import { X } from 'lucide-vue-next'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  width: { type: String, default: '540px' },
  closeOnBackdrop: { type: Boolean, default: true },
})
const emit = defineEmits(['update:modelValue'])

/** 请求父组件关闭弹窗。 */
function close() {
  emit('update:modelValue', false)
}

/** 点击遮罩自身时按配置关闭，避免点击弹窗内部误触。 */
function onBackdropClick() {
  if (props.closeOnBackdrop) close()
}

/** 监听 ESC 按键并关闭当前弹窗。 */
function onKeydown(event) {
  if (event.key === 'Escape' && props.modelValue) close()
}

watch(() => props.modelValue, (opened) => {
  document.body.style.overflow = opened ? 'hidden' : ''
})
onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})
</script>

<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="modelValue" class="modal-backdrop" role="presentation" @mousedown.self="onBackdropClick">
        <section class="modal-panel" role="dialog" aria-modal="true" :aria-label="title" :style="{ maxWidth: width }">
          <header class="modal-header">
            <div>
              <h2>{{ title }}</h2>
              <p v-if="subtitle">{{ subtitle }}</p>
            </div>
            <button class="icon-btn" type="button" aria-label="关闭弹窗" @click="close"><X :size="19" /></button>
          </header>
          <div class="modal-body"><slot /></div>
          <footer v-if="$slots.footer" class="modal-footer"><slot name="footer" /></footer>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.modal-backdrop { position: fixed; z-index: 4000; inset: 0; display: grid; padding: 24px; place-items: center; background: rgba(9, 28, 26, 0.5); backdrop-filter: blur(6px); }
.modal-panel { width: 100%; max-height: min(88vh, 780px); overflow: auto; border: 1px solid rgba(255, 255, 255, 0.62); border-radius: 24px; background: var(--surface); box-shadow: 0 35px 80px rgba(7, 28, 25, 0.28); }
.modal-header { display: flex; align-items: flex-start; justify-content: space-between; gap: 20px; padding: 25px 27px 18px; }
.modal-header h2 { margin: 0; color: var(--ink-950); font-family: var(--font-display); font-size: 23px; line-height: 1.35; }
.modal-header p { margin: 6px 0 0; color: var(--muted); font-size: 13px; }
.modal-body { padding: 4px 27px 25px; }
.modal-footer { display: flex; justify-content: flex-end; gap: 10px; padding: 17px 27px 22px; border-top: 1px solid var(--line); background: #fbfcfa; }
.modal-enter-active, .modal-leave-active { transition: opacity 190ms ease; }
.modal-enter-active .modal-panel, .modal-leave-active .modal-panel { transition: transform 220ms cubic-bezier(.2,.8,.2,1), opacity 180ms ease; }
.modal-enter-from, .modal-leave-to { opacity: 0; }
.modal-enter-from .modal-panel, .modal-leave-to .modal-panel { opacity: 0; transform: translateY(14px) scale(0.97); }
@media (max-width: 600px) { .modal-backdrop { padding: 14px; align-items: end; } .modal-panel { border-radius: 22px 22px 18px 18px; } .modal-header { padding: 22px 20px 15px; } .modal-body { padding: 4px 20px 22px; } .modal-footer { padding: 15px 20px 18px; } }
</style>

