<script setup>
/** 分页条：在页数较少时展示全部页码，页数较多时用省略号折叠。 */
import { computed } from 'vue'
import { ChevronLeft, ChevronRight } from 'lucide-vue-next'

const props = defineProps({
  page: { type: Number, default: 1 },
  pages: { type: Number, default: 0 },
  total: { type: Number, default: 0 },
})
const emit = defineEmits(['change'])

const pageItems = computed(() => {
  const count = props.pages
  if (count <= 7) return Array.from({ length: count }, (_, index) => index + 1)
  const current = props.page
  if (current <= 4) return [1, 2, 3, 4, 5, '…', count]
  if (current >= count - 3) return [1, '…', count - 4, count - 3, count - 2, count - 1, count]
  return [1, '…', current - 1, current, current + 1, '…', count]
})

/** 校验目标页码后向父组件发出切换事件。 */
function go(target) {
  if (typeof target !== 'number' || target < 1 || target > props.pages || target === props.page) return
  emit('change', target)
}
</script>

<template>
  <div v-if="pages > 1" class="pagination">
    <span class="page-total">共 {{ total }} 条</span>
    <div class="page-controls">
      <button class="page-btn" type="button" :disabled="page <= 1" aria-label="上一页" @click="go(page - 1)"><ChevronLeft :size="16" /></button>
      <template v-for="(item, index) in pageItems" :key="`${item}-${index}`">
        <span v-if="item === '…'" class="page-gap">…</span>
        <button v-else class="page-btn" :class="{ active: item === page }" type="button" :aria-current="item === page ? 'page' : undefined" @click="go(item)">{{ item }}</button>
      </template>
      <button class="page-btn" type="button" :disabled="page >= pages" aria-label="下一页" @click="go(page + 1)"><ChevronRight :size="16" /></button>
    </div>
  </div>
</template>

<style scoped>
.pagination { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 17px 22px; border-top: 1px solid var(--line); }
.page-total { color: var(--muted); font-size: 12.5px; }
.page-controls { display: flex; align-items: center; gap: 5px; }
.page-btn { display: inline-grid; width: 33px; height: 33px; padding: 0; place-items: center; color: var(--text-soft); border: 1px solid transparent; border-radius: 9px; background: transparent; font-size: 13px; transition: 150ms ease; }
.page-btn:hover:not(:disabled):not(.active) { border-color: var(--line); background: var(--surface-soft); }
.page-btn.active { color: #fff; background: var(--ink-900); font-weight: 700; box-shadow: 0 5px 12px rgba(18, 48, 45, 0.16); }
.page-btn:disabled { cursor: not-allowed; opacity: 0.35; }
.page-gap { display: inline-grid; width: 24px; height: 33px; place-items: center; color: var(--muted); }
@media (max-width: 560px) { .page-total { display: none; } .pagination { justify-content: center; padding: 14px 10px; } }
</style>

