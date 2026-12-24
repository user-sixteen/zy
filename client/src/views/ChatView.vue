<script setup>
/** 智能问答页：管理个人历史会话，展示流式等待状态、Markdown 回答与可展开的引用资料。 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  ArrowUp,
  BookOpen,
  CalendarDays,
  Check,
  ChevronDown,
  Clock3,
  Copy,
  Database,
  FileText,
  History,
  MessageCircle,
  Plus,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  X,
} from 'lucide-vue-next'

import { chatApi } from '../api'
import BaseModal from '../components/BaseModal.vue'
import MarkdownContent from '../components/MarkdownContent.vue'
import { useToast } from '../composables/useToast'
import { knowledgeBaseStore } from '../stores/knowledgeBase'
import { relativeTime } from '../utils/format'

const { notify } = useToast()
const {
  knowledgeBases,
  selectedId: selectedKbId,
  selectedKnowledgeBase,
} = knowledgeBaseStore

const conversations = ref([])
const conversationsLoading = ref(true)
const activeId = ref(null)
const messages = ref([])
const loadingMessages = ref(false)
const sending = ref(false)
const input = ref('')
const historyOpen = ref(false)
const messageScroller = ref(null)
const textarea = ref(null)
const expandedSources = ref({})
const copiedId = ref(null)
const streamStage = ref('idle')
const streamSourceCount = ref(0)
let abortController = null

const suggestions = [
  { category: '入职培训', question: '入职第一周需要完成哪些事项？', icon: BookOpen, tone: 'mint' },
  { category: '考勤休假', question: '年假怎么申请？病假需要什么材料？', icon: CalendarDays, tone: 'amber' },
  { category: '费用报销', question: '去上海出差，住宿费每晚最多能报销多少？', icon: FileText, tone: 'blue' },
  { category: '信息安全', question: '研发数据可以上传到个人网盘吗？', icon: ShieldCheck, tone: 'rose' },
]

const activeConversation = computed(() => conversations.value.find((item) => item.id === activeId.value) || null)
const chatTitle = computed(() => activeConversation.value?.title || (messages.value.length ? '新的知识对话' : '智能问答'))
const inputLength = computed(() => input.value.length)
const hasStreamingAssistant = computed(() => messages.value.some((item) => item.streaming))

/** 平滑滚动到消息流底部，切换历史时使用即时滚动。 */
function scrollToBottom(behavior = 'smooth') {
  nextTick(() => {
    const element = messageScroller.value
    if (element) element.scrollTo({ top: element.scrollHeight, behavior })
  })
}

/** 读取当前用户的历史会话；静默刷新时不展示骨架屏。 */
async function loadConversations(showSkeleton = true) {
  if (showSkeleton) conversationsLoading.value = true
  try {
    conversations.value = await chatApi.conversations()
  } catch (error) {
    notify(error.message || '历史会话加载失败', 'error')
  } finally {
    conversationsLoading.value = false
  }
}

/** 加载指定历史会话的完整消息，并展开消息流。 */
async function selectConversation(conversation) {
  if (sending.value || loadingMessages.value || activeId.value === conversation.id) return
  historyOpen.value = false
  activeId.value = conversation.id
  loadingMessages.value = true
  messages.value = []
  expandedSources.value = {}
  try {
    const result = await chatApi.messages(conversation.id)
    messages.value = result.messages
    if (result.conversation.knowledge_base_id) knowledgeBaseStore.selectKnowledgeBase(result.conversation.knowledge_base_id)
    scrollToBottom('auto')
  } catch (error) {
    activeId.value = null
    notify(error.message || '会话内容加载失败', 'error')
  } finally {
    loadingMessages.value = false
  }
}

/** 回到空白的新对话状态，不立即请求后端，首次提问时再创建会话。 */
function startNewConversation() {
  if (sending.value) return
  activeId.value = null
  messages.value = []
  input.value = ''
  expandedSources.value = {}
  historyOpen.value = false
  nextTick(() => {
    resizeTextarea()
    textarea.value?.focus()
  })
}

/** 切换问答检索的知识库；若正在查看历史会话则自动开启新对话，避免跨库混用上下文。 */
function changeKnowledgeBase(event) {
  if (sending.value || loadingMessages.value) {
    event.target.value = selectedKbId.value
    return
  }
  const targetId = Number(event.target.value)
  const hadConversation = Boolean(activeId.value || messages.value.length)
  if (!knowledgeBaseStore.selectKnowledgeBase(targetId)) return
  if (hadConversation) startNewConversation()
  notify(`已切换到「${selectedKnowledgeBase.value?.name || '知识库'}」，后续回答只检索该库`, 'info')
}

/** 自动调整输入框高度，最大 144px，超出后内部滚动。 */
function resizeTextarea() {
  const element = textarea.value
  if (!element) return
  element.style.height = 'auto'
  element.style.height = `${Math.min(element.scrollHeight, 144)}px`
}

/** Enter 发送，Shift+Enter 换行；输入法组合输入期间不触发发送。 */
function onTextareaKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    sendQuestion()
  }
}

/** 点击推荐问题后直接发起提问。 */
function askSuggestion(question) {
  if (!sending.value) sendQuestion(question)
}

/** 提交问题并通过 SSE 实时拼接回答；成功后用服务端持久化消息替换临时气泡。 */
async function sendQuestion(preset = null) {
  const question = (typeof preset === 'string' ? preset : input.value).trim()
  if (!question || sending.value) return
  if (question.length > 1000) {
    notify('问题不能超过 1000 个字符，请精简后再试', 'error')
    return
  }

  const conversationId = activeId.value
  const timestamp = Date.now()
  const temporaryId = `pending-${timestamp}`
  const assistantTemporaryId = `streaming-${timestamp}`
  const pendingMessage = { id: temporaryId, role: 'user', content: question, created_at: new Date().toISOString() }
  messages.value.push(pendingMessage)
  input.value = ''
  sending.value = true
  streamStage.value = 'retrieving'
  streamSourceCount.value = 0
  let pendingSources = []
  let persistedAnswerId = null
  abortController = new AbortController()
  nextTick(resizeTextarea)
  scrollToBottom()

  try {
    const result = await chatApi.askStream(
      question,
      conversationId,
      selectedKbId.value,
      (eventName, payload) => {
        if (eventName === 'done') {
          // 服务端已落库并确认完成，立即退出“思考/生成”阶段，避免出现第二个思考占位。
          streamStage.value = 'done'
          return
        }
        if (eventName === 'sources') {
          pendingSources = payload.sources || []
          streamSourceCount.value = pendingSources.length
          streamStage.value = 'generating'
          return
        }
        if (eventName === 'token') {
          let assistant = messages.value.find((item) => item.id === assistantTemporaryId)
          if (!assistant) {
            messages.value.push({
              id: assistantTemporaryId,
              role: 'assistant',
              content: '',
              sources: pendingSources,
              latency_ms: null,
              streaming: true,
              created_at: new Date().toISOString(),
            })
            assistant = messages.value[messages.value.length - 1]
          }
          assistant.content += payload.content || ''
          persistedAnswerId = assistantTemporaryId
          scrollToBottom()
        }
      },
      abortController.signal,
    )
    messages.value = messages.value.filter((item) => item.id !== temporaryId && item.id !== assistantTemporaryId)
    messages.value.push(...result.messages)
    persistedAnswerId = result.messages?.[1]?.id || null
    activeId.value = result.conversation_id
    // 正式消息已经替换到界面，先结束生成态；历史列表刷新不应再显示成模型仍在回答。
    sending.value = false
    streamStage.value = 'idle'
    streamSourceCount.value = 0
    if (result.knowledge_base_id) knowledgeBaseStore.selectKnowledgeBase(result.knowledge_base_id)
    await loadConversations(false)
    scrollToBottom()
  } catch (error) {
    // 失败或主动停止时后端不会落库；撤销临时消息并把原问题放回输入框。
    const stopped = error.name === 'AbortError'
    messages.value = messages.value.filter((item) => item.id !== temporaryId && item.id !== persistedAnswerId && item.id !== assistantTemporaryId)
    input.value = question
    notify(stopped ? '已停止生成，问题已放回输入框' : (error.message || '回答生成失败，请稍后再试'), stopped ? 'info' : 'error', 5600)
    nextTick(() => {
      resizeTextarea()
      textarea.value?.focus()
    })
  } finally {
    sending.value = false
    streamStage.value = 'idle'
    streamSourceCount.value = 0
    abortController = null
  }
}

/** 主动中断当前 SSE 请求；关闭连接后后端生成器停止，不会保存不完整回答。 */
function stopGeneration() {
  abortController?.abort()
}

/** 切换某条助手消息的引用资料展开状态。 */
function toggleSources(message) {
  const key = message.id
  expandedSources.value = { ...expandedSources.value, [key]: !expandedSources.value[key] }
}

/** 把余弦相关度转换为百分比整数。 */
function relevancePercent(value) {
  return Math.round(Math.max(0, Math.min(1, Number(value) || 0)) * 100)
}

/** 把回答耗时格式化为毫秒或秒。 */
function formatLatency(value) {
  if (!value) return ''
  return value >= 1000 ? `${(value / 1000).toFixed(1)} 秒` : `${value} 毫秒`
}

/** 复制回答正文，并在短时间内显示成功图标。 */
async function copyAnswer(message) {
  try {
    await navigator.clipboard.writeText(message.content)
    copiedId.value = message.id
    notify('回答已复制到剪贴板', 'success', 2000)
    window.setTimeout(() => {
      if (copiedId.value === message.id) copiedId.value = null
    }, 1800)
  } catch {
    notify('当前浏览器无法访问剪贴板，请手动复制', 'info')
  }
}

// ---------- 删除会话 ----------
const deleteTarget = ref(null)
const deleting = ref(false)

/** 打开会话删除确认框。 */
function askDelete(conversation) {
  if (sending.value) return
  deleteTarget.value = conversation
}

/** 确认删除历史会话；若删除的是当前会话，同时回到新对话。 */
async function confirmDelete() {
  if (!deleteTarget.value) return
  deleting.value = true
  try {
    await chatApi.removeConversation(deleteTarget.value.id)
    if (activeId.value === deleteTarget.value.id) startNewConversation()
    deleteTarget.value = null
    notify('历史会话已删除', 'success')
    await loadConversations(false)
  } catch (error) {
    notify(error.message || '会话删除失败', 'error')
  } finally {
    deleting.value = false
  }
}

watch(input, () => nextTick(resizeTextarea))
onMounted(async () => {
  try {
    await knowledgeBaseStore.loadKnowledgeBases()
  } catch (error) {
    notify(error.message || '知识库列表加载失败', 'error')
  }
  await loadConversations()
  nextTick(() => textarea.value?.focus())
})
onBeforeUnmount(() => abortController?.abort())
</script>

<template>
  <div class="chat-page">
    <header class="chat-topbar">
      <div>
        <p class="eyebrow">Knowledge Copilot</p>
        <div class="title-line"><h1>智能问答</h1><span class="beta-tag"><Sparkles :size="11" />RAG</span></div>
        <p class="page-subtitle">向企业知识提问，每一个回答都有出处可循。</p>
      </div>
      <div class="chat-top-controls">
        <label class="chat-kb-picker" title="选择问答检索的知识库">
          <Database :size="15" />
          <select :value="selectedKbId" aria-label="选择问答知识库" :disabled="sending || loadingMessages" @change="changeKnowledgeBase">
            <option v-if="!knowledgeBases.length" :value="0">暂无知识库</option>
            <option v-for="base in knowledgeBases" :key="base.id" :value="base.id">{{ base.name }}</option>
          </select>
        </label>
        <div class="model-chip"><span><Sparkles :size="15" /></span><div><small>本地推理模型</small><strong>Qwen3 · 8B</strong></div><i /></div>
      </div>
    </header>

    <div class="workspace">
      <Transition name="history-overlay"><div v-if="historyOpen" class="history-overlay" @click="historyOpen = false" /></Transition>
      <aside class="history-panel" :class="{ open: historyOpen }">
        <div class="history-head">
          <div><History :size="16" /><span>对话记录</span><small>{{ conversations.length }}</small></div>
          <button class="icon-btn history-close" type="button" aria-label="关闭对话记录" @click="historyOpen = false"><X :size="18" /></button>
        </div>
        <button class="new-chat-btn" type="button" :disabled="sending" @click="startNewConversation"><Plus :size="17" :stroke-width="2.2" />开启新对话</button>

        <div class="history-list">
          <template v-if="conversationsLoading">
            <div v-for="n in 4" :key="n" class="history-skeleton"><span /><div><i /><b /></div></div>
          </template>
          <div v-else-if="!conversations.length" class="history-empty"><span><MessageCircle :size="20" /></span><p>还没有历史对话</p><small>提出第一个问题，记录会保存在这里。</small></div>
          <template v-else>
            <p class="history-caption">最近对话</p>
            <div v-for="conversation in conversations" :key="conversation.id" class="history-row" :class="{ active: activeId === conversation.id }">
              <button class="history-main" type="button" :disabled="sending || loadingMessages" :title="conversation.title" @click="selectConversation(conversation)">
                <span class="history-bullet"><MessageCircle :size="14" /></span>
                <span class="history-text"><strong>{{ conversation.title }}</strong><small>{{ relativeTime(conversation.updated_at) }} · {{ conversation.message_count }} 条消息 · {{ conversation.knowledge_base_name }}</small></span>
              </button>
              <button class="history-delete" type="button" :disabled="sending" :aria-label="`删除会话 ${conversation.title}`" title="删除会话" @click="askDelete(conversation)"><Trash2 :size="14" /></button>
            </div>
          </template>
        </div>
        <p class="history-foot"><ShieldCheck :size="13" />对话只保存在你的个人空间</p>
      </aside>

      <section class="chat-panel">
        <header class="conversation-head">
          <button class="history-toggle" type="button" aria-label="打开对话记录" @click="historyOpen = true"><History :size="19" /><span v-if="conversations.length" class="toggle-count">{{ conversations.length }}</span></button>
          <div class="assistant-identity">
            <span class="assistant-avatar"><Sparkles :size="17" /></span>
            <div><strong>{{ chatTitle }}</strong><small><i />{{ selectedKnowledgeBase ? `仅检索：${selectedKnowledgeBase.name}` : '基于企业知识库回答' }}</small></div>
          </div>
          <span class="head-note"><ShieldCheck :size="14" />仅检索已授权知识</span>
        </header>

        <div ref="messageScroller" class="message-scroll" aria-live="polite">
          <div v-if="loadingMessages" class="loading-thread">
            <div class="loading-bubble left"><span class="skeleton-avatar" /><div><i /><i /><i /></div></div>
            <div class="loading-bubble right"><i /></div>
            <div class="loading-bubble left short"><span class="skeleton-avatar" /><div><i /><i /></div></div>
          </div>

          <div v-else-if="!messages.length && !sending" class="welcome">
            <div class="welcome-symbol"><span class="ring ring-a" /><span class="ring ring-b" /><span class="symbol-core"><Sparkles :size="28" /></span></div>
            <p class="welcome-kicker">YOUR KNOWLEDGE, AT HAND</p>
            <h2>今天想了解什么？</h2>
            <p class="welcome-lead">我会先在企业知识库中查找可靠资料，再为你整理一份有依据的回答。</p>
            <div class="suggestions">
              <button v-for="item in suggestions" :key="item.question" class="suggestion-card" type="button" @click="askSuggestion(item.question)">
                <span class="suggestion-icon" :class="`tone-${item.tone}`"><component :is="item.icon" :size="18" /></span>
                <span class="suggestion-text"><small>{{ item.category }}</small><strong>{{ item.question }}</strong></span>
                <ArrowUp :size="16" class="suggestion-arrow" />
              </button>
            </div>
            <p class="welcome-foot"><span /><span>支持多轮追问</span><span>回答附带原文出处</span><span /><span /></p>
          </div>

          <div v-else class="message-thread">
            <template v-for="message in messages" :key="message.id">
              <div v-if="message.role === 'user'" class="message-row user-row">
                <div class="user-column">
                  <div class="user-bubble">{{ message.content }}</div>
                  <span class="message-time">{{ relativeTime(message.created_at) }}</span>
                </div>
                <span class="user-mini-avatar">我</span>
              </div>

              <div v-else class="message-row assistant-row">
                <span class="assistant-bullet"><Sparkles :size="15" /></span>
                <div class="assistant-column">
                  <div class="assistant-meta"><strong>知屿助手</strong><span :class="{ 'streaming-badge': message.streaming }">{{ message.streaming ? '实时生成中' : '企业知识库' }}</span></div>
                  <div class="answer-card" :class="{ streaming: message.streaming }"><MarkdownContent :content="message.content" /></div>

                  <div v-if="message.sources && message.sources.length" class="sources-box" :class="{ expanded: expandedSources[message.id] }">
                    <button class="sources-toggle" type="button" :aria-expanded="Boolean(expandedSources[message.id])" @click="toggleSources(message)">
                      <span class="sources-toggle-icon"><FileText :size="14" /></span>
                      <span>参考了 {{ message.sources.length }} 个知识片段</span>
                      <ChevronDown :size="16" class="source-chevron" />
                    </button>
                    <Transition name="sources-expand">
                      <div v-if="expandedSources[message.id]" class="source-list">
                        <article v-for="source in message.sources" :key="`${message.id}-${source.document_id}-${source.chunk_index}`" class="source-card">
                          <header><span class="source-index">{{ source.index }}</span><div><strong>{{ source.title }}</strong><small>{{ source.category }} · 片段 {{ source.chunk_index + 1 }} · {{ source.source }}</small></div><span class="relevance">{{ relevancePercent(source.relevance) }}%<small>相关度</small></span></header>
                          <p>{{ source.excerpt }}</p>
                        </article>
                      </div>
                    </Transition>
                  </div>
                  <div v-else-if="message.role === 'assistant' && message.sources" class="fallback-note"><ShieldCheck :size="13" />当前知识库没有检索到足够相关的资料，以上为保守回复。</div>

                  <div v-if="!message.streaming" class="answer-actions">
                    <button type="button" :aria-label="copiedId === message.id ? '已复制回答' : '复制回答'" @click="copyAnswer(message)"><component :is="copiedId === message.id ? Check : Copy" :size="14" />{{ copiedId === message.id ? '已复制' : '复制回答' }}</button>
                    <span v-if="message.latency_ms"><Clock3 :size="13" />用时 {{ formatLatency(message.latency_ms) }}</span>
                  </div>
                </div>
              </div>
            </template>

            <div v-if="sending && streamStage !== 'done' && !hasStreamingAssistant" class="message-row assistant-row thinking-row">
              <span class="assistant-bullet pulse"><Sparkles :size="15" /></span>
              <div class="assistant-column">
                <div class="assistant-meta"><strong>知屿助手</strong><span>正在思考</span></div>
                <div class="thinking-card"><span class="thinking-dots"><i /><i /><i /></span><div><strong>{{ streamStage === 'generating' && streamSourceCount ? `已找到 ${streamSourceCount} 个资料，正在生成回答…` : '正在检索企业知识库…' }}</strong><small>{{ streamStage === 'generating' ? '模型正在组织回答，首段内容即将出现' : '查找相关资料并组织有依据的回答' }}</small></div></div>
              </div>
            </div>
          </div>
        </div>

        <div class="composer-area">
          <div class="composer" :class="{ active: input.trim() || sending }">
            <textarea ref="textarea" v-model="input" rows="1" maxlength="1000" :disabled="sending" :placeholder="sending ? '正在实时生成，可点击右侧按钮停止…' : '输入你的问题，例如：差旅住宿可以报销多少？'" aria-label="输入问题" @keydown="onTextareaKeydown" />
            <div class="composer-bottom">
              <span class="composer-hint"><kbd>Enter</kbd> 发送 <i>·</i> <kbd>Shift</kbd> + <kbd>Enter</kbd> 换行</span>
              <span v-if="inputLength > 820" class="char-count" :class="{ near: inputLength > 950 }">{{ inputLength }} / 1000</span>
              <button class="send-btn" :class="{ stop: sending }" type="button" :disabled="!input.trim() && !sending" :aria-label="sending ? '停止生成' : '发送问题'" :title="sending ? '停止生成' : '发送问题'" @click="sending ? stopGeneration() : sendQuestion()"><Square v-if="sending" :size="13" fill="currentColor" /><ArrowUp v-else :size="19" :stroke-width="2.3" /></button>
            </div>
          </div>
          <p class="composer-disclaimer"><ShieldCheck :size="12" />回答由 AI 根据企业知识库生成，重要决策请结合原始文档核实。</p>
        </div>
      </section>
    </div>

    <BaseModal :model-value="Boolean(deleteTarget)" title="删除这条对话记录？" width="430px" :close-on-backdrop="!deleting" @update:model-value="value => { if (!deleting && !value) deleteTarget = null }">
      <div v-if="deleteTarget" class="delete-chat">
        <span><Trash2 :size="21" /></span>
        <p>将删除会话 <strong>“{{ deleteTarget.title }}”</strong> 及其中的 {{ deleteTarget.message_count }} 条消息，删除后无法恢复。</p>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" :disabled="deleting" @click="deleteTarget = null">取消</button>
        <button class="btn btn-danger" type="button" :disabled="deleting" @click="confirmDelete"><span v-if="deleting" class="button-spinner" /><Trash2 v-else :size="15" />{{ deleting ? '删除中…' : '删除会话' }}</button>
      </template>
    </BaseModal>
  </div>
</template>

<style scoped>
.chat-page { display: flex; flex-direction: column; width: 100%; max-width: 1600px; height: 100vh; margin: 0 auto; padding: 27px 32px 22px; overflow: hidden; }
.chat-topbar { display: flex; flex: 0 0 auto; align-items: center; justify-content: space-between; gap: 20px; margin-bottom: 19px; }
.chat-topbar .eyebrow { margin-bottom: 4px; }
.title-line { display: flex; align-items: center; gap: 9px; }
.title-line h1 { margin: 0; color: var(--ink-950); font-family: var(--font-display); font-size: 29px; font-weight: 700; line-height: 1.25; letter-spacing: -0.02em; }
.beta-tag { display: inline-flex; align-items: center; gap: 3px; padding: 3px 7px; color: var(--brand-700); border: 1px solid #c7e6dc; border-radius: 7px; background: var(--brand-50); font-size: 9px; font-weight: 750; letter-spacing: 0.05em; }
.chat-topbar .page-subtitle { margin-top: 5px; font-size: 12.5px; }
.chat-top-controls { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 8px; }
.chat-kb-picker { display: flex; align-items: center; gap: 6px; height: 42px; padding: 0 8px 0 11px; color: var(--brand-700); border: 1px solid #c9e1da; border-radius: 13px; background: var(--brand-50); }
.chat-kb-picker select { max-width: 190px; height: 34px; padding: 0 5px; overflow: hidden; color: var(--ink-950); border: 0; outline: 0; background: transparent; font-size: 11.5px; font-weight: 650; text-overflow: ellipsis; cursor: pointer; }
.chat-kb-picker select:disabled { cursor: wait; opacity: 0.6; }
.model-chip { display: flex; align-items: center; gap: 9px; padding: 8px 12px 8px 9px; border: 1px solid var(--line); border-radius: 13px; background: rgba(255, 255, 255, 0.68); }
.model-chip > span { display: grid; width: 33px; height: 33px; place-items: center; color: var(--brand-700); border-radius: 10px; background: var(--brand-100); }
.model-chip small { display: block; color: var(--muted); font-size: 8.5px; line-height: 1.4; letter-spacing: 0.03em; }
.model-chip strong { display: block; color: var(--ink-900); font-family: "Cascadia Code", Consolas, monospace; font-size: 11px; font-weight: 650; line-height: 1.4; }
.model-chip > i { width: 6px; height: 6px; margin-left: 3px; border-radius: 50%; background: #2eab92; box-shadow: 0 0 0 3px rgba(46, 171, 146, 0.11); }
.workspace { position: relative; display: grid; flex: 1; min-height: 0; grid-template-columns: 242px minmax(0, 1fr); overflow: hidden; border: 1px solid rgba(218, 227, 220, 0.9); border-radius: 23px; background: var(--surface); box-shadow: 0 10px 35px rgba(18, 48, 45, 0.055); }

.history-panel { display: flex; min-width: 0; min-height: 0; flex-direction: column; padding: 18px 13px 14px; border-right: 1px solid var(--line); background: #f8faf7; }
.history-head { display: flex; align-items: center; justify-content: space-between; padding: 0 6px 12px; }
.history-head > div { display: flex; align-items: center; gap: 6px; color: var(--text-soft); font-size: 12px; font-weight: 650; }
.history-head small { display: grid; min-width: 20px; height: 18px; margin-left: 2px; padding: 0 5px; place-items: center; color: var(--muted); border-radius: 6px; background: #e9eeea; font-size: 9px; font-weight: 600; }
.history-close { display: none; }
.new-chat-btn { display: flex; width: 100%; height: 42px; flex: 0 0 42px; align-items: center; justify-content: center; gap: 7px; color: #f3faf7; border: 0; border-radius: 12px; background: var(--ink-900); box-shadow: 0 7px 15px rgba(18, 48, 45, 0.15); font-size: 12px; font-weight: 650; transition: 170ms ease; }
.new-chat-btn:hover:not(:disabled) { background: var(--brand-800); transform: translateY(-1px); box-shadow: 0 9px 18px rgba(17, 117, 101, 0.21); }
.new-chat-btn:disabled { cursor: not-allowed; opacity: 0.55; }
.history-list { flex: 1; min-height: 0; margin: 17px -3px 0; padding: 0 3px; overflow-y: auto; }
.history-caption { margin: 0 7px 7px; color: #94a29d; font-size: 9.5px; font-weight: 650; letter-spacing: 0.08em; }
.history-row { position: relative; display: flex; align-items: center; margin-bottom: 4px; border: 1px solid transparent; border-radius: 11px; transition: 150ms ease; }
.history-row:hover { background: #eff4f0; }
.history-row.active { border-color: #d0e8e0; background: #e9f6f1; }
.history-main { display: flex; min-width: 0; flex: 1; align-items: flex-start; gap: 8px; padding: 9px 7px 9px 9px; color: inherit; border: 0; border-radius: inherit; background: transparent; text-align: left; }
.history-main:disabled { cursor: default; }
.history-bullet { display: grid; width: 24px; height: 24px; flex: 0 0 24px; place-items: center; color: #859c94; border-radius: 7px; background: #e9efeb; }
.history-row.active .history-bullet { color: var(--brand-700); background: #d4ede4; }
.history-text { min-width: 0; flex: 1; }
.history-text strong { display: block; overflow: hidden; color: var(--text-soft); font-size: 11.5px; font-weight: 600; line-height: 1.55; text-overflow: ellipsis; white-space: nowrap; }
.history-row.active .history-text strong { color: var(--ink-950); font-weight: 650; }
.history-text small { display: block; margin-top: 1px; overflow: hidden; color: #94a29d; font-size: 9px; text-overflow: ellipsis; white-space: nowrap; }
.history-delete { display: grid; width: 27px; height: 27px; flex: 0 0 27px; margin-right: 4px; padding: 0; place-items: center; color: #9ca9a4; border: 0; border-radius: 7px; background: transparent; opacity: 0; transition: 140ms ease; }
.history-row:hover .history-delete, .history-row.active .history-delete, .history-delete:focus-visible { opacity: 1; }
.history-delete:hover:not(:disabled) { color: #c35456; background: #fae5e3; }
.history-foot { display: flex; flex: 0 0 auto; align-items: center; justify-content: center; gap: 5px; margin: 10px 0 0; padding-top: 11px; color: #93a39d; border-top: 1px solid #e8ede9; font-size: 9px; }
.history-empty { display: flex; height: 100%; min-height: 180px; flex-direction: column; align-items: center; justify-content: center; padding: 15px; color: var(--muted); text-align: center; }
.history-empty > span { display: grid; width: 42px; height: 42px; place-items: center; color: #7d9d92; border-radius: 13px; background: #eaf2ee; }
.history-empty p { margin: 9px 0 2px; color: var(--text-soft); font-size: 11.5px; font-weight: 600; }
.history-empty small { max-width: 155px; font-size: 9.5px; line-height: 1.6; }
.history-skeleton { display: flex; align-items: center; gap: 9px; margin-bottom: 8px; padding: 9px 8px; }
.history-skeleton > span { width: 24px; height: 24px; border-radius: 7px; background: #e8eeea; }
.history-skeleton div { flex: 1; }.history-skeleton i, .history-skeleton b { display: block; height: 9px; border-radius: 4px; background: #e8eeea; }.history-skeleton i { width: 68%; }.history-skeleton b { width: 45%; height: 7px; margin-top: 6px; background: #eef2ef; }

.chat-panel { display: flex; min-width: 0; min-height: 0; flex-direction: column; background: #fff; }
.conversation-head { display: flex; flex: 0 0 67px; align-items: center; gap: 10px; padding: 0 23px; border-bottom: 1px solid #edf1ed; }
.history-toggle { position: relative; display: none; width: 35px; height: 35px; padding: 0; place-items: center; color: var(--text-soft); border: 1px solid var(--line); border-radius: 10px; background: var(--surface-soft); }
.toggle-count { position: absolute; top: -5px; right: -6px; display: grid; min-width: 16px; height: 16px; padding: 0 4px; place-items: center; color: #fff; border: 2px solid #fff; border-radius: 10px; background: var(--brand-600); font-size: 7px; font-weight: 700; }
.assistant-identity { display: flex; min-width: 0; align-items: center; gap: 10px; }
.assistant-avatar { display: grid; width: 36px; height: 36px; flex: 0 0 36px; place-items: center; color: #dff0b8; border-radius: 11px; background: var(--ink-900); }
.assistant-identity > div { min-width: 0; }
.assistant-identity strong { display: block; overflow: hidden; max-width: min(45vw, 500px); color: var(--ink-950); font-size: 12.5px; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
.assistant-identity small { display: flex; align-items: center; gap: 5px; margin-top: 2px; color: var(--muted); font-size: 9.5px; }
.assistant-identity small i { width: 5px; height: 5px; border-radius: 50%; background: #32af96; box-shadow: 0 0 0 2px rgba(50, 175, 150, 0.12); }
.head-note { display: inline-flex; align-items: center; gap: 5px; margin-left: auto; color: #7b928a; font-size: 9.5px; white-space: nowrap; }
.message-scroll { flex: 1; min-height: 0; overflow-x: hidden; overflow-y: auto; scroll-behavior: smooth; }
.welcome { display: flex; width: 100%; max-width: 760px; min-height: 100%; flex-direction: column; align-items: center; justify-content: center; margin: 0 auto; padding: 34px 28px 28px; text-align: center; animation: welcome-in 450ms ease both; }
@keyframes welcome-in { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
.welcome-symbol { position: relative; display: grid; width: 93px; height: 93px; margin-bottom: 12px; place-items: center; }
.symbol-core { position: relative; z-index: 2; display: grid; width: 59px; height: 59px; place-items: center; color: var(--ink-950); border: 1px solid rgba(255,255,255,.8); border-radius: 19px; background: linear-gradient(140deg, #eef6c8, #8ddbc4); box-shadow: 0 14px 28px rgba(26, 128, 108, 0.19); transform: rotate(-4deg); }
.symbol-core svg { transform: rotate(4deg); }
.ring { position: absolute; border-radius: 50%; }.ring-a { inset: 5px; border: 1px dashed #b9dcd0; animation: slow-spin 28s linear infinite; }.ring-b { inset: 16px; border: 1px solid #d8ebe4; }
@keyframes slow-spin { to { transform: rotate(360deg); } }
.welcome-kicker { margin: 0 0 7px; color: var(--brand-700); font-size: 9px; font-weight: 750; letter-spacing: 0.19em; }
.welcome h2 { margin: 0; color: var(--ink-950); font-family: var(--font-display); font-size: clamp(25px, 2.6vw, 33px); font-weight: 700; letter-spacing: -0.025em; }
.welcome-lead { max-width: 430px; margin: 10px auto 23px; color: var(--muted); font-size: 12.5px; line-height: 1.75; }
.suggestions { display: grid; width: 100%; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.suggestion-card { display: flex; align-items: center; gap: 11px; min-width: 0; padding: 13px 12px; color: var(--text); border: 1px solid #e3eae4; border-radius: 14px; background: #fbfcfa; text-align: left; transition: 180ms ease; }
.suggestion-card:hover { border-color: #b5dacf; background: #fff; box-shadow: 0 9px 22px rgba(18, 73, 63, 0.085); transform: translateY(-2px); }
.suggestion-icon { display: grid; width: 37px; height: 37px; flex: 0 0 37px; place-items: center; border-radius: 11px; }.tone-mint { color: #117565; background: #e2f3ed; }.tone-amber { color: #ad712e; background: #fff0de; }.tone-blue { color: #467b9e; background: #e7f1f7; }.tone-rose { color: #b7585a; background: #fbe9e7; }
.suggestion-text { min-width: 0; flex: 1; }.suggestion-text small { display: block; margin-bottom: 2px; color: var(--muted); font-size: 9px; font-weight: 550; }.suggestion-text strong { display: block; overflow: hidden; color: var(--ink-900); font-size: 11.5px; font-weight: 600; line-height: 1.55; text-overflow: ellipsis; white-space: nowrap; }
.suggestion-arrow { flex: 0 0 auto; color: #9aafa7; transform: rotate(45deg); transition: 170ms ease; }.suggestion-card:hover .suggestion-arrow { color: var(--brand-700); transform: rotate(45deg) translateY(-2px); }
.welcome-foot { display: flex; align-items: center; gap: 9px; margin: 19px 0 0; color: #96a69f; font-size: 9px; }.welcome-foot > span:not(:empty) { white-space: nowrap; }.welcome-foot > span:empty { width: 3px; height: 3px; border-radius: 50%; background: #bcc9c3; }

.message-thread { width: 100%; max-width: 860px; margin: 0 auto; padding: 27px 30px 18px; }
.message-row { display: flex; align-items: flex-start; margin-bottom: 24px; animation: message-in 260ms ease both; }
@keyframes message-in { from { opacity: 0; transform: translateY(5px); } to { opacity: 1; transform: none; } }
.user-row { justify-content: flex-end; gap: 8px; }.user-column { display: flex; max-width: min(78%, 620px); flex-direction: column; align-items: flex-end; }
.user-bubble { padding: 11px 15px; color: #f3faf7; border-radius: 16px 16px 4px 16px; background: var(--ink-900); box-shadow: 0 6px 14px rgba(18, 48, 45, 0.12); font-size: 13.5px; line-height: 1.7; white-space: pre-wrap; overflow-wrap: anywhere; }
.message-time { margin: 5px 3px 0 0; color: #9ba9a4; font-size: 9px; }.user-mini-avatar { display: grid; width: 28px; height: 28px; flex: 0 0 28px; margin-top: 2px; place-items: center; color: var(--ink-900); border-radius: 9px; background: #dcefe7; font-size: 10px; font-weight: 700; }
.assistant-row { gap: 10px; }.assistant-bullet { display: grid; width: 31px; height: 31px; flex: 0 0 31px; margin-top: 1px; place-items: center; color: #def0b9; border-radius: 10px; background: var(--ink-900); box-shadow: 0 4px 10px rgba(18, 48, 45, 0.13); }
.assistant-column { min-width: 0; flex: 1; }.assistant-meta { display: flex; align-items: center; gap: 7px; margin: 1px 0 7px; }.assistant-meta strong { color: var(--ink-950); font-size: 11.5px; font-weight: 650; }.assistant-meta span { padding: 2px 6px; color: var(--muted); border-radius: 5px; background: var(--surface-soft); font-size: 8.5px; }
.assistant-meta span.streaming-badge { color: var(--brand-700); background: var(--brand-50); box-shadow: inset 0 0 0 1px #cfe8e0; }
.answer-card { padding: 15px 17px; border: 1px solid #e4ebe5; border-radius: 4px 17px 17px 17px; background: #fbfcfa; box-shadow: 0 3px 12px rgba(18, 48, 45, 0.025); }
.answer-card.streaming { border-color: #c9e3da; box-shadow: 0 3px 15px rgba(18, 120, 100, 0.065); }
.answer-card.streaming :deep(.markdown-body > :last-child)::after { display: inline-block; width: 6px; height: 1.05em; margin-left: 3px; border-radius: 2px; background: var(--brand-600); vertical-align: -0.16em; content: ''; animation: stream-cursor 0.9s ease-in-out infinite; }
@keyframes stream-cursor { 0%, 100% { opacity: 1; } 50% { opacity: 0.2; } }
.sources-box { margin-top: 9px; overflow: hidden; border: 1px solid #e1eae4; border-radius: 12px; background: #fbfcfa; }.sources-box.expanded { border-color: #cde4db; }
.sources-toggle { display: flex; width: 100%; align-items: center; gap: 7px; padding: 9px 11px; color: var(--text-soft); border: 0; background: transparent; font-size: 10.5px; font-weight: 600; text-align: left; }.sources-toggle:hover { background: #f3f8f5; }.sources-toggle-icon { display: grid; width: 24px; height: 24px; place-items: center; color: var(--brand-700); border-radius: 7px; background: var(--brand-100); }.source-chevron { margin-left: auto; color: #8fa19a; transition: transform 180ms ease; }.expanded .source-chevron { transform: rotate(180deg); }
.source-list { display: grid; gap: 7px; padding: 0 9px 9px; }.source-card { padding: 10px 11px; border: 1px solid #e8eeea; border-radius: 10px; background: #fff; }.source-card header { display: flex; align-items: center; gap: 8px; }.source-index { display: grid; width: 23px; height: 23px; flex: 0 0 23px; place-items: center; color: var(--brand-700); border-radius: 7px; background: var(--brand-50); font-family: "Cascadia Code", Consolas, monospace; font-size: 9px; font-weight: 700; }.source-card header > div { min-width: 0; flex: 1; }.source-card header strong { display: block; overflow: hidden; color: var(--ink-900); font-size: 11px; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }.source-card header small { display: block; margin-top: 1px; overflow: hidden; color: var(--muted); font-size: 8.5px; text-overflow: ellipsis; white-space: nowrap; }.relevance { color: var(--brand-700); font-size: 11px; font-weight: 700; text-align: right; white-space: nowrap; }.relevance small { display: block; color: var(--muted); font-size: 7.5px; font-weight: 400; }.source-card p { margin: 8px 0 0; padding-top: 8px; color: var(--text-soft); border-top: 1px dashed #e7ede8; font-size: 10.5px; line-height: 1.75; white-space: pre-wrap; }
.sources-enter-active, .sources-leave-active { transition: opacity 170ms ease; }.sources-enter-from, .sources-leave-to { opacity: 0; }
.fallback-note { display: flex; align-items: center; gap: 5px; margin-top: 8px; color: var(--muted); font-size: 9.5px; }.answer-actions { display: flex; align-items: center; gap: 12px; margin-top: 8px; padding-left: 2px; color: #8d9e98; font-size: 9.5px; }.answer-actions button { display: inline-flex; align-items: center; gap: 4px; padding: 3px 5px; color: #7e938b; border: 0; border-radius: 6px; background: transparent; font-size: 9.5px; }.answer-actions button:hover { color: var(--brand-700); background: var(--brand-50); }.answer-actions span { display: inline-flex; align-items: center; gap: 4px; }
.thinking-row { margin-bottom: 8px; }.assistant-bullet.pulse { animation: soft-pulse 1.6s ease infinite; }@keyframes soft-pulse { 50% { box-shadow: 0 0 0 6px rgba(22, 139, 119, 0.09); } }.thinking-card { display: flex; align-items: center; gap: 11px; width: fit-content; padding: 12px 15px; border: 1px solid #dce9e3; border-radius: 4px 15px 15px 15px; background: #f8fbf9; }.thinking-card strong { display: block; color: var(--text-soft); font-size: 11.5px; font-weight: 600; }.thinking-card small { display: block; margin-top: 1px; color: var(--muted); font-size: 9.5px; }.thinking-dots { display: flex; gap: 4px; }.thinking-dots i { width: 6px; height: 6px; border-radius: 50%; background: var(--brand-500); animation: dot-bounce 1.2s ease-in-out infinite; }.thinking-dots i:nth-child(2) { animation-delay: 140ms; }.thinking-dots i:nth-child(3) { animation-delay: 280ms; }@keyframes dot-bounce { 0%, 60%, 100% { transform: translateY(0); opacity: .45; } 30% { transform: translateY(-4px); opacity: 1; } }
.loading-thread { display: flex; max-width: 820px; min-height: 100%; flex-direction: column; justify-content: center; margin: 0 auto; padding: 30px; }.loading-bubble { display: flex; align-items: flex-start; gap: 9px; margin-bottom: 25px; }.loading-bubble.right { justify-content: flex-end; }.loading-bubble.right i { display: block; width: 235px; height: 47px; border-radius: 16px 16px 4px 16px; background: #e7efeb; }.skeleton-avatar { width: 31px; height: 31px; flex: 0 0 31px; border-radius: 10px; background: #e5eee9; }.loading-bubble div { display: grid; gap: 7px; width: min(75%, 530px); padding: 15px 17px; border: 1px solid #edf1ed; border-radius: 4px 16px 16px 16px; background: #fafcf9; }.loading-bubble div i { display: block; height: 10px; border-radius: 5px; background: linear-gradient(90deg, #e9efeb, #f2f6f3, #e9efeb); background-size: 200% 100%; animation: soft-wave 1.5s ease infinite; }.loading-bubble div i:nth-child(2) { width: 86%; }.loading-bubble div i:nth-child(3) { width: 53%; }.loading-bubble.short { opacity: .7; }
@keyframes soft-wave { 50% { background-position: 100% 0; } }

.composer-area { flex: 0 0 auto; padding: 9px 24px 12px; background: linear-gradient(to top, #fff 78%, rgba(255,255,255,0)); }
.composer { max-width: 820px; margin: 0 auto; padding: 11px 12px 9px 16px; border: 1px solid #d7e1db; border-radius: 17px; background: #fff; box-shadow: 0 7px 23px rgba(18, 48, 45, 0.075); transition: 170ms ease; }
.composer:focus-within, .composer.active { border-color: #99cfc1; box-shadow: 0 9px 27px rgba(18, 91, 77, 0.105), 0 0 0 3px rgba(34, 165, 143, 0.07); }
.composer textarea { display: block; width: 100%; min-height: 28px; max-height: 144px; padding: 1px 2px; resize: none; overflow-y: auto; color: var(--ink-950); border: 0; outline: 0; background: transparent; font-size: 13px; line-height: 1.72; }
.composer textarea::placeholder { color: #9ba9a4; }.composer textarea:disabled { cursor: wait; color: var(--muted); }
.composer-bottom { display: flex; align-items: center; gap: 9px; margin-top: 4px; }.composer-hint { flex: 1; color: #9ba9a4; font-size: 8.5px; }.composer-hint i { margin: 0 4px; font-style: normal; color: #bdc7c2; }.composer-hint kbd { padding: 1px 4px; color: #788d85; border: 1px solid #e1e8e3; border-bottom-width: 2px; border-radius: 4px; background: #f8faf8; font-family: inherit; font-size: 8px; }.char-count { color: var(--muted); font-size: 9px; font-variant-numeric: tabular-nums; }.char-count.near { color: #c15a55; }.send-btn { display: grid; width: 33px; height: 33px; flex: 0 0 33px; padding: 0; place-items: center; color: #f5fbf8; border: 0; border-radius: 10px; background: var(--ink-900); box-shadow: 0 5px 11px rgba(18, 48, 45, 0.17); transition: 160ms ease; }.send-btn:hover:not(:disabled) { background: var(--brand-700); transform: translateY(-1px); }.send-btn.stop { background: #b95658; box-shadow: 0 5px 12px rgba(185, 86, 88, 0.24); }.send-btn.stop:hover:not(:disabled) { background: #a74749; }.send-btn:disabled { color: #a6b7b0; background: #edf2ee; box-shadow: none; cursor: not-allowed; }
.composer-disclaimer { display: flex; align-items: center; justify-content: center; gap: 4px; margin: 7px 0 0; color: #9aa8a3; font-size: 8.5px; }.composer-disclaimer svg { color: #83a198; }
.delete-chat { display: flex; align-items: flex-start; gap: 11px; padding: 3px 0 5px; }.delete-chat > span { display: grid; width: 42px; height: 42px; flex: 0 0 42px; place-items: center; color: #bd5557; border-radius: 12px; background: var(--rose-100); }.delete-chat p { margin: 0; color: var(--text-soft); font-size: 12.5px; line-height: 1.8; }.delete-chat strong { color: var(--ink-950); }.button-spinner { width: 14px; height: 14px; border: 2px solid rgba(255,255,255,.35); border-top-color: #fff; border-radius: 50%; animation: spin 700ms linear infinite; }@keyframes spin { to { transform: rotate(360deg); } }

@media (max-width: 1180px) {
  .chat-page { padding: 24px 24px 20px; }.workspace { grid-template-columns: 218px minmax(0, 1fr); }.head-note { display: none; }
}
@media (max-width: 900px) {
  .chat-page { height: calc(100vh - 62px); padding: 19px 18px 16px; }
  .chat-topbar { margin-bottom: 14px; }.chat-topbar .page-subtitle { display: none; }.model-chip { padding: 6px 10px 6px 7px; }.model-chip > i { display: none; }.chat-kb-picker { height: 39px; }.chat-kb-picker select { max-width: 155px; }
  .workspace { grid-template-columns: 1fr; border-radius: 20px; }
  .history-panel { position: absolute; z-index: 30; inset: 0 auto 0 0; width: min(284px, 86%); transform: translateX(-103%); transition: transform 230ms cubic-bezier(.2,.8,.2,1); box-shadow: 16px 0 45px rgba(12, 38, 34, 0.18); }
  .history-panel.open { transform: translateX(0); }.history-close { display: inline-grid; }.history-overlay { position: absolute; z-index: 20; inset: 0; background: rgba(11, 34, 31, 0.35); backdrop-filter: blur(2px); }.history-overlay-enter-active, .history-overlay-leave-active { transition: opacity 180ms ease; }.history-overlay-enter-from, .history-overlay-leave-to { opacity: 0; }
  .history-toggle { display: grid; }.conversation-head { padding: 0 16px; }.history-delete { opacity: .8; }
  .welcome { padding: 28px 24px 23px; }
}
@media (max-width: 650px) {
  .chat-page { padding: 15px 12px 11px; }.chat-topbar { padding: 0 4px; margin-bottom: 12px; gap: 7px; }.chat-topbar .eyebrow { display: none; }.title-line h1 { font-size: 22px; }.model-chip small { display: none; }.model-chip { gap: 5px; padding: 5px 7px 5px 5px; }.model-chip > span { width: 25px; height: 25px; }.model-chip strong { font-size: 8.5px; }.chat-top-controls { gap: 5px; }.chat-kb-picker { height: 36px; padding: 0 4px 0 7px; gap: 3px; }.chat-kb-picker svg { width: 13px; }.chat-kb-picker select { max-width: 108px; height: 30px; padding: 0 1px; font-size: 9.5px; }
  .conversation-head { height: 58px; flex-basis: 58px; padding: 0 12px; }.assistant-avatar { width: 32px; height: 32px; flex-basis: 32px; }.assistant-identity strong { max-width: 46vw; font-size: 11.5px; }.assistant-identity small { font-size: 8.5px; }
  .welcome { justify-content: flex-start; padding: 28px 17px 20px; }.welcome-symbol { width: 78px; height: 78px; margin-bottom: 8px; }.symbol-core { width: 50px; height: 50px; border-radius: 16px; }.welcome h2 { font-size: 25px; }.welcome-lead { margin: 8px auto 18px; font-size: 11.5px; }.suggestions { grid-template-columns: 1fr; gap: 8px; }.suggestion-card { padding: 10px 11px; }.welcome-foot { margin-top: 15px; font-size: 8px; gap: 6px; }
  .message-thread { padding: 18px 13px 12px; }.user-column { max-width: 84%; }.user-bubble { font-size: 12.5px; padding: 10px 12px; }.assistant-row { gap: 7px; }.assistant-bullet { width: 28px; height: 28px; flex-basis: 28px; border-radius: 9px; }.answer-card { padding: 12px 12px; }.sources-toggle { font-size: 10px; }.source-card header small { max-width: 165px; }
  .composer-area { padding: 7px 11px 9px; }.composer { padding: 9px 9px 8px 12px; border-radius: 15px; }.composer textarea { font-size: 12.5px; }.composer-hint { display: none; }.composer-bottom { justify-content: flex-end; }.char-count { margin-right: auto; }.composer-disclaimer { font-size: 8px; line-height: 1.5; text-align: center; }.loading-thread { padding: 20px 15px; }
}
@media (max-height: 720px) and (min-width: 651px) {
  .welcome { justify-content: flex-start; padding-top: 18px; padding-bottom: 17px; }.welcome-symbol { width: 58px; height: 58px; margin-bottom: 4px; }.symbol-core { width: 42px; height: 42px; border-radius: 14px; }.welcome-symbol .ring-a { inset: 1px; }.welcome-symbol .ring-b { inset: 9px; }.welcome-kicker { margin-bottom: 4px; }.welcome h2 { font-size: 26px; }.welcome-lead { display: none; }.suggestions { margin-top: 15px; gap: 8px; }.suggestion-card { padding-top: 10px; padding-bottom: 10px; }.welcome-foot { display: none; }
}
</style>

