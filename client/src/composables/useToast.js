/** 全局轻提示：任意模块调用 notify 即可在页面右上角显示消息。 */
import { ref } from 'vue'

const toasts = ref([])
let sequence = 0

/** 根据编号移除一条提示。 */
function dismiss(id) {
  toasts.value = toasts.value.filter((item) => item.id !== id)
}

/** 新增一条提示并自动消失；duration 为 0 时需手动关闭。 */
function notify(message, type = 'info', duration = 3800) {
  const id = ++sequence
  toasts.value.push({ id, message, type })
  if (duration > 0) window.setTimeout(() => dismiss(id), duration)
  return id
}

export function useToast() {
  return { toasts, notify, dismiss }
}

