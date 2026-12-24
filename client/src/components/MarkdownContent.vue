<script setup>
/** Markdown 安全渲染：先解析 GFM，再用 DOMPurify 清除潜在脚本与事件属性。 */
import { computed } from 'vue'
import DOMPurify from 'dompurify'
import { marked } from 'marked'

marked.setOptions({ gfm: true, breaks: true })
const props = defineProps({
  content: { type: String, default: '' },
})

const html = computed(() => DOMPurify.sanitize(marked.parse(props.content || '')))
</script>

<template><div class="markdown-body" v-html="html" /></template>

<style scoped>
.markdown-body { color: var(--text); font-size: 14.5px; line-height: 1.82; overflow-wrap: anywhere; }
.markdown-body :deep(> :first-child) { margin-top: 0; }
.markdown-body :deep(> :last-child) { margin-bottom: 0; }
.markdown-body :deep(p) { margin: 0 0 0.8em; }
.markdown-body :deep(h1), .markdown-body :deep(h2), .markdown-body :deep(h3) { margin: 1.1em 0 0.55em; color: var(--ink-950); font-weight: 700; line-height: 1.45; }
.markdown-body :deep(h1) { font-size: 1.28em; }
.markdown-body :deep(h2) { font-size: 1.16em; }
.markdown-body :deep(h3) { font-size: 1.04em; }
.markdown-body :deep(ul), .markdown-body :deep(ol) { margin: 0.45em 0 0.85em; padding-left: 1.45em; }
.markdown-body :deep(li) { margin: 0.3em 0; padding-left: 0.12em; }
.markdown-body :deep(li::marker) { color: var(--brand-600); font-weight: 700; }
.markdown-body :deep(strong) { color: var(--ink-950); font-weight: 700; }
.markdown-body :deep(a) { color: var(--brand-700); text-decoration: underline; text-underline-offset: 2px; }
.markdown-body :deep(blockquote) { margin: 0.8em 0; padding: 0.55em 0.9em; color: var(--text-soft); border-left: 3px solid var(--brand-500); border-radius: 0 8px 8px 0; background: var(--brand-50); }
.markdown-body :deep(code) { padding: 0.14em 0.38em; font-family: "Cascadia Code", Consolas, monospace; font-size: 0.88em; border-radius: 5px; background: #edf3ef; }
.markdown-body :deep(pre) { margin: 0.8em 0; padding: 13px 15px; overflow-x: auto; color: #e5f3ee; border-radius: 12px; background: var(--ink-950); }
.markdown-body :deep(pre code) { padding: 0; color: inherit; background: transparent; }
.markdown-body :deep(table) { display: block; max-width: 100%; margin: 0.8em 0; overflow-x: auto; border-collapse: collapse; }
.markdown-body :deep(th), .markdown-body :deep(td) { padding: 7px 11px; border: 1px solid var(--line); text-align: left; white-space: nowrap; }
.markdown-body :deep(th) { background: var(--surface-soft); font-weight: 650; }
.markdown-body :deep(hr) { margin: 1.1em 0; border: 0; border-top: 1px solid var(--line); }
</style>

