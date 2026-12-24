<script setup>
/** 知识库页面：管理员可上传、筛选、预览和删除文档；普通用户只读浏览并预览已就绪知识。 */
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  AlertCircle,
  CheckCircle2,
  CloudUpload,
  Database,
  Eye,
  FileText,
  FileUp,
  FolderOpen,
  LoaderCircle,
  Plus,
  Search,
  Trash2,
  Upload,
  X,
} from 'lucide-vue-next'

import { documentApi } from '../api'
import BaseModal from '../components/BaseModal.vue'
import MarkdownContent from '../components/MarkdownContent.vue'
import PaginationBar from '../components/PaginationBar.vue'
import { useToast } from '../composables/useToast'
import { authStore } from '../stores/auth'
import { knowledgeBaseStore } from '../stores/knowledgeBase'
import { formatDateTime, formatFileSize } from '../utils/format'

const route = useRoute()
const router = useRouter()
const { notify } = useToast()
const isAdmin = computed(() => authStore.isAdmin.value)
const {
  knowledgeBases,
  selectedId: selectedKbId,
  selectedKnowledgeBase,
} = knowledgeBaseStore

const items = ref([])
const total = ref(0)
const pages = ref(0)
const page = ref(1)
const pageSize = 8
const categories = ref([])
const loading = ref(true)
const loadError = ref('')
const filters = reactive({ keyword: '', category: '', status: '' })
let latestRequest = 0

const statusOptions = [
  { value: '', label: '全部状态' },
  { value: 'ready', label: '已就绪' },
  { value: 'processing', label: '处理中' },
  { value: 'failed', label: '处理失败' },
]
const presetCategories = ['规章制度', '入职培训', '财务制度', '信息安全', '产品手册', '技术文档', '其他']
const categorySuggestions = computed(() => Array.from(new Set([...presetCategories, ...categories.value])))

/** 根据当前筛选条件和页码请求文档列表。 */
async function loadDocuments() {
  const requestId = ++latestRequest
  loading.value = true
  loadError.value = ''
  if (!selectedKbId.value) {
    items.value = []
    total.value = 0
    pages.value = 0
    categories.value = []
    loading.value = false
    return
  }
  try {
    const result = await documentApi.list({
      page: page.value,
      page_size: pageSize,
      keyword: filters.keyword.trim(),
      category: filters.category,
      status: isAdmin.value ? filters.status : '',
      knowledge_base_id: selectedKbId.value,
    })
    if (requestId !== latestRequest) return
    // 删除最后一页唯一记录后，自动退回仍有数据的上一页。
    if (result.pages > 0 && page.value > result.pages) {
      page.value = result.pages
      return loadDocuments()
    }
    items.value = result.items
    total.value = result.total
    pages.value = result.pages
    categories.value = result.categories || []
  } catch (error) {
    if (requestId === latestRequest) loadError.value = error.message || '文档列表加载失败'
  } finally {
    if (requestId === latestRequest) loading.value = false
  }
}

/** 切换知识库后清空旧库筛选条件，重新加载该库文档。 */
function onKnowledgeBaseChange(event) {
  if (!knowledgeBaseStore.selectKnowledgeBase(Number(event.target.value))) return
  filters.keyword = ''
  filters.category = ''
  filters.status = ''
  applyFilters()
}

/** 条件变化后回到第一页重新查询。 */
function applyFilters() {
  page.value = 1
  loadDocuments()
}

/** 清空全部筛选条件。 */
function resetFilters() {
  filters.keyword = ''
  filters.category = ''
  filters.status = ''
  applyFilters()
}

/** 切换分页并滚动到列表顶部附近。 */
function changePage(target) {
  page.value = target
  loadDocuments()
}

const hasActiveFilters = computed(() => Boolean(filters.keyword || filters.category || filters.status))

// ---------- 上传知识 ----------
const uploadOpen = ref(false)
const uploading = ref(false)
const dragging = ref(false)
const fileInput = ref(null)
const uploadForm = reactive({ title: '', category: '规章制度', file: null })
const uploadError = ref('')
const acceptedExtensions = ['txt', 'md', 'markdown', 'pdf', 'doc', 'docx']
const maxUploadBytes = 10 * 1024 * 1024

const selectedExtension = computed(() => uploadForm.file?.name.split('.').pop()?.toLowerCase() || '')

/** 打开上传弹窗并重置上一次的表单状态。 */
function openUpload() {
  uploadForm.title = ''
  uploadForm.category = '规章制度'
  uploadForm.file = null
  uploadError.value = ''
  uploadOpen.value = true
}

/** 接收并校验单个文件，自动用文件名填充尚未编辑的标题。 */
function acceptFile(file) {
  uploadError.value = ''
  if (!file) return
  const extension = file.name.split('.').pop()?.toLowerCase()
  if (!acceptedExtensions.includes(extension)) {
    uploadError.value = '文件格式不支持，请选择 TXT、Markdown、PDF 或 Word（DOC/DOCX）文档'
    return
  }
  if (file.size === 0) {
    uploadError.value = '不能上传空文件'
    return
  }
  if (file.size > maxUploadBytes) {
    uploadError.value = '文件超过 10 MB，请压缩或拆分后再上传'
    return
  }
  uploadForm.file = file
  const wasEmptyTitle = !uploadForm.title.trim() || uploadForm.title === '请输入文档标题'
  if (wasEmptyTitle) uploadForm.title = file.name.replace(/\.[^.]+$/, '')
}

/** 处理文件选择框的变更事件。 */
function onFileChange(event) {
  acceptFile(event.target.files?.[0])
  event.target.value = ''
}

/** 处理拖拽放置文件。 */
function onDrop(event) {
  dragging.value = false
  acceptFile(event.dataTransfer?.files?.[0])
}

/** 移除已选择文件，便于重新选择。 */
function clearFile() {
  uploadForm.file = null
  uploadError.value = ''
}

/** 校验表单并上传；服务端返回 503 时文档已落库为失败状态，刷新列表供管理员删除重试。 */
async function submitUpload() {
  uploadError.value = ''
  if (!uploadForm.file) {
    uploadError.value = '请先选择要上传的知识文档'
    return
  }
  if (!uploadForm.title.trim()) {
    uploadError.value = '请填写文档标题'
    return
  }
  uploading.value = true
  try {
    const formData = new FormData()
    formData.append('file', uploadForm.file)
    formData.append('title', uploadForm.title.trim())
    formData.append('category', uploadForm.category.trim() || '未分类')
    formData.append('knowledge_base_id', String(selectedKbId.value))
    const document = await documentApi.upload(formData)
    uploadOpen.value = false
    notify(`《${document.title}》已切分为 ${document.chunk_count} 个知识片段`, 'success')
    page.value = 1
    await knowledgeBaseStore.refreshKnowledgeBases()
    await loadDocuments()
  } catch (error) {
    if (error.status === 503 && error.data) {
      uploadOpen.value = false
      notify(error.message, 'error', 6000)
      page.value = 1
      await knowledgeBaseStore.refreshKnowledgeBases()
      await loadDocuments()
    } else {
      uploadError.value = error.message || '上传失败，请稍后重试'
    }
  } finally {
    uploading.value = false
  }
}

// ---------- 删除确认 ----------
const deleteTarget = ref(null)
const deleting = ref(false)

/** 打开删除确认弹窗。 */
function askDelete(document) {
  deleteTarget.value = document
}

/** 调用删除接口，同时清理 Chroma 向量与原始文件。 */
async function confirmDelete() {
  if (!deleteTarget.value) return
  deleting.value = true
  try {
    await documentApi.remove(deleteTarget.value.id)
    notify(`《${deleteTarget.value.title}》已从知识库移除`, 'success')
    deleteTarget.value = null
    await knowledgeBaseStore.refreshKnowledgeBases()
    await loadDocuments()
  } catch (error) {
    notify(error.message || '删除失败，请稍后重试', 'error')
  } finally {
    deleting.value = false
  }
}

// ---------- 新建知识库 ----------
const kbModalOpen = ref(false)
const kbCreating = ref(false)
const kbError = ref('')
const kbForm = reactive({ name: '', description: '' })

/** 打开新建知识库弹窗并重置表单。 */
function openKbModal() {
  kbForm.name = ''
  kbForm.description = ''
  kbError.value = ''
  kbModalOpen.value = true
}

/** 创建知识库并自动切换到新库；服务端同时建立独立的 Chroma collection。 */
async function submitKnowledgeBase() {
  kbError.value = ''
  if (!kbForm.name.trim()) {
    kbError.value = '请输入知识库名称'
    return
  }
  kbCreating.value = true
  try {
    const created = await knowledgeBaseStore.createKnowledgeBase({ name: kbForm.name.trim(), description: kbForm.description.trim() })
    kbModalOpen.value = false
    filters.keyword = ''
    filters.category = ''
    filters.status = ''
    notify(`知识库「${created.name}」已创建，独立向量集合 ${created.collection_name}`, 'success')
    page.value = 1
    await loadDocuments()
  } catch (error) {
    kbError.value = error.message || '知识库创建失败'
  } finally {
    kbCreating.value = false
  }
}

// ---------- 只读内容预览 ----------
const previewOpen = ref(false)
const previewDocument = ref(null)
const previewContent = ref('')
const previewCharCount = ref(0)
const previewLoading = ref(false)
const previewError = ref('')
let previewRequest = 0

/** 加载当前预览文档的提取正文；使用请求编号防止快速切换时旧响应覆盖新内容。 */
async function loadPreviewContent() {
  const target = previewDocument.value
  if (!target) return
  const requestId = ++previewRequest
  previewLoading.value = true
  previewError.value = ''
  previewContent.value = ''
  previewCharCount.value = 0
  try {
    const result = await documentApi.content(target.id)
    if (requestId !== previewRequest) return
    previewDocument.value = result.document
    previewContent.value = result.content
    previewCharCount.value = result.char_count
  } catch (error) {
    if (requestId === previewRequest) previewError.value = error.message || '文档内容加载失败'
  } finally {
    if (requestId === previewRequest) previewLoading.value = false
  }
}

/** 打开只读预览弹窗并请求文档正文。 */
function openPreview(document) {
  previewDocument.value = document
  previewOpen.value = true
  loadPreviewContent()
}

/** 关闭预览并使尚未返回的请求失效。 */
function closePreview() {
  previewRequest += 1
  previewOpen.value = false
  previewLoading.value = false
}

/** 把扩展名映射为界面上的文件类型标签。 */
function fileTypeLabel(extension) {
  if (extension === 'docx') return 'DOCX'
  if (extension === 'doc') return 'DOC'
  if (extension === 'pdf') return 'PDF'
  if (extension === 'txt') return 'TXT'
  return 'MD'
}

/** 把后端状态转换为中文展示文本。 */
function statusLabel(status) {
  return { ready: '已就绪', processing: '处理中', failed: '处理失败' }[status] || status
}

watch(
  () => route.query.upload,
  (value) => {
    if (value === '1' && isAdmin.value) {
      openUpload()
      router.replace({ name: 'admin-knowledge' })
    }
  },
  { immediate: true },
)

onMounted(async () => {
  try {
    await knowledgeBaseStore.loadKnowledgeBases()
  } catch (error) {
    notify(error.message || '知识库列表加载失败', 'error')
  }
  await loadDocuments()
})
onBeforeUnmount(() => { latestRequest += 1 })
</script>

<template>
  <div class="page knowledge-page">
    <header class="page-header">
      <div>
        <p class="eyebrow">{{ isAdmin ? 'Knowledge Management' : 'Knowledge Library' }}</p>
        <h1 class="page-title">{{ isAdmin ? '知识库管理' : '企业知识库' }}</h1>
        <p class="page-subtitle">{{ isAdmin ? '上传一次文档，让团队随时获得有依据的回答；点击查看即可预览正文。' : '这里是已通过审核并可供问答检索的企业知识，点击查看即可阅读原文。' }}</p>
      </div>
      <div class="knowledge-head-actions">
        <label class="kb-picker" title="选择要浏览或管理的知识库">
          <Database :size="17" />
          <span class="kb-picker-label">知识库</span>
          <select :value="selectedKbId" aria-label="选择知识库" @change="onKnowledgeBaseChange">
            <option v-if="!knowledgeBases.length" :value="0">暂无知识库</option>
            <option v-for="base in knowledgeBases" :key="base.id" :value="base.id">{{ base.name }}（{{ base.document_count }} 篇）</option>
          </select>
        </label>
        <button v-if="isAdmin" class="btn btn-ghost" type="button" @click="openKbModal"><Plus :size="17" />新建知识库</button>
        <button v-if="isAdmin" class="btn btn-primary" type="button" :disabled="!selectedKbId" @click="openUpload"><Upload :size="18" />上传知识文档</button>
        <div v-else class="reader-chip"><CheckCircle2 :size="16" /><span>只读知识库</span><b>{{ total }} 篇可检索</b></div>
      </div>
    </header>

    <section class="card library-card">
      <div class="toolbar">
        <div class="search-box">
          <Search :size="17" />
          <input v-model="filters.keyword" type="search" maxlength="80" placeholder="搜索文档标题…" aria-label="搜索文档标题" @keyup.enter="applyFilters" />
          <button v-if="filters.keyword" type="button" aria-label="清空搜索" @click="filters.keyword = ''; applyFilters()"><X :size="15" /></button>
        </div>
        <select v-model="filters.category" class="filter-select" aria-label="按分类筛选" @change="applyFilters">
          <option value="">全部分类</option>
          <option v-for="category in categories" :key="category" :value="category">{{ category }}</option>
        </select>
        <select v-if="isAdmin" v-model="filters.status" class="filter-select" aria-label="按状态筛选" @change="applyFilters">
          <option v-for="option in statusOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
        </select>
        <button class="btn btn-soft search-btn" type="button" @click="applyFilters"><Search :size="15" />查询</button>
        <button v-if="hasActiveFilters" class="clear-filter" type="button" @click="resetFilters">重置筛选</button>
        <span class="result-count">共 <b>{{ total }}</b> 篇文档</span>
      </div>

      <div class="table-scroll">
        <table class="doc-table">
          <thead>
            <tr>
              <th>文档名称</th>
              <th>所属分类</th>
              <th>知识片段</th>
              <th>处理状态</th>
              <th v-if="isAdmin" class="admin-only-col">上传者</th>
              <th>更新时间</th>
              <th class="align-right">{{ isAdmin ? '操作' : '查看' }}</th>
            </tr>
          </thead>
          <tbody v-if="loading">
            <tr v-for="n in 5" :key="n" class="skeleton-row">
              <td><div class="row-file"><span class="skeleton sk-avatar" /><div><span class="skeleton sk-title" /><span class="skeleton sk-sub" /></div></div></td>
              <td><span class="skeleton sk-short" /></td><td><span class="skeleton sk-short" /></td><td><span class="skeleton sk-badge" /></td>
              <td v-if="isAdmin"><span class="skeleton sk-short" /></td><td><span class="skeleton sk-date" /></td><td />
            </tr>
          </tbody>
          <tbody v-else-if="items.length">
            <tr v-for="document in items" :key="document.id">
              <td>
                <div class="row-file">
                  <span class="file-icon" :class="`ext-${document.file_ext}`"><FileText :size="20" :stroke-width="1.7" /><small>{{ fileTypeLabel(document.file_ext) }}</small></span>
                  <div class="file-meta"><strong :title="document.title">{{ document.title }}</strong><span :title="document.original_name">{{ document.original_name }} · {{ formatFileSize(document.file_size) }}</span></div>
                </div>
              </td>
              <td><span class="category-tag">{{ document.category }}</span></td>
              <td><span class="chunk-count" :class="{ zero: !document.chunk_count }">{{ document.chunk_count || '—' }}<small v-if="document.chunk_count"> 段</small></span></td>
              <td>
                <span class="status-tag" :class="`is-${document.status}`" :title="document.status === 'failed' ? document.error_message : undefined"><i /><span v-if="document.status === 'processing'" class="mini-spin" />{{ statusLabel(document.status) }}</span>
              </td>
              <td v-if="isAdmin" class="admin-only-col"><span class="uploader">{{ document.uploader_name }}</span></td>
              <td><span class="date-text">{{ formatDateTime(document.updated_at || document.created_at) }}</span></td>
              <td class="align-right">
                <div class="table-actions">
                  <button class="icon-btn view-btn" type="button" :aria-label="`查看 ${document.title} 的内容`" title="查看内容" @click="openPreview(document)"><Eye :size="17" /></button>
                  <button v-if="isAdmin" class="icon-btn danger" type="button" :aria-label="`删除 ${document.title}`" title="删除文档" @click="askDelete(document)"><Trash2 :size="17" /></button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="!loading && loadError" class="state-box">
        <span class="state-icon error"><AlertCircle :size="27" /></span>
        <h3>文档列表加载失败</h3><p>{{ loadError }}</p>
        <button class="btn btn-soft" type="button" @click="loadDocuments">重新加载</button>
      </div>
      <div v-else-if="!loading && !items.length" class="state-box">
        <span class="state-icon"><FolderOpen :size="28" /></span>
        <h3>{{ hasActiveFilters ? '没有找到符合条件的文档' : isAdmin ? '知识库还是空的' : '暂时没有可阅读的知识' }}</h3>
        <p>{{ hasActiveFilters ? '换一个关键词或清空筛选条件试试。' : isAdmin ? '上传第一份制度或手册，让知识开始流动。' : '管理员上传并处理文档后，它们会出现在这里。' }}</p>
        <button v-if="hasActiveFilters" class="btn btn-ghost" type="button" @click="resetFilters">清空筛选</button>
        <button v-else-if="isAdmin" class="btn btn-primary" type="button" @click="openUpload"><Upload :size="16" />上传第一份文档</button>
      </div>

      <PaginationBar v-if="!loading && !loadError" :page="page" :pages="pages" :total="total" @change="changePage" />
    </section>

    <p v-if="isAdmin" class="library-tip"><span><FileUp :size="15" /></span>支持 TXT、Markdown、PDF 与 Word（DOC/DOCX），单个文件不超过 10 MB。上传后系统会统一转换为 Markdown，再切分片段并写入 Chroma。</p>

    <BaseModal :model-value="kbModalOpen" title="新建知识库" subtitle="每个知识库拥有独立的 Chroma collection，文档与检索结果互不串库" width="500px" :close-on-backdrop="!kbCreating" @update:model-value="value => { if (!kbCreating) kbModalOpen = value }">
      <form id="kb-form" class="kb-form" @submit.prevent="submitKnowledgeBase">
        <label class="form-field"><span>知识库名称 <i>*</i></span><input v-model="kbForm.name" type="text" maxlength="80" placeholder="例如：研发知识库" :disabled="kbCreating" /></label>
        <label class="form-field"><span>知识库说明</span><textarea v-model="kbForm.description" maxlength="255" rows="3" placeholder="说明这个知识库收录哪些资料（选填）" :disabled="kbCreating" /></label>
        <div class="kb-collection-hint"><Database :size="16" /><span>创建后将自动分配独立向量集合，例如 <code>kb_2</code>；上传时可在弹窗中确认目标知识库。</span></div>
        <p v-if="kbError" class="form-error" role="alert"><AlertCircle :size="15" />{{ kbError }}</p>
      </form>
      <template #footer>
        <button class="btn btn-ghost" type="button" :disabled="kbCreating" @click="kbModalOpen = false">取消</button>
        <button class="btn btn-primary" type="submit" form="kb-form" :disabled="kbCreating"><span v-if="kbCreating" class="button-spinner" /><Plus v-else :size="16" />{{ kbCreating ? '正在创建…' : '创建知识库' }}</button>
      </template>
    </BaseModal>

    <BaseModal :model-value="uploadOpen" title="上传知识文档" :subtitle="`文档将统一转换为 Markdown，并写入「${selectedKnowledgeBase?.name || ''}」的独立向量集合`" width="560px" :close-on-backdrop="!uploading" @update:model-value="value => { if (!uploading) uploadOpen = value }">
      <form id="upload-form" class="upload-form" @submit.prevent="submitUpload">
        <div
          class="dropzone"
          :class="{ dragging, hasFile: uploadForm.file }",
          role="button"
          tabindex="0"
          @click="!uploading && fileInput?.click()"
          @keydown.enter.prevent="!uploading && fileInput?.click()"
          @keydown.space.prevent="!uploading && fileInput?.click()"
          @dragover.prevent="dragging = true"
          @dragleave.prevent="dragging = false"
          @drop.prevent="!uploading && onDrop($event)"
        >
          <input ref="fileInput" class="sr-only" type="file" accept=".txt,.md,.markdown,.pdf,.doc,.docx,text/plain,text/markdown,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document" @change="onFileChange" />
          <template v-if="!uploadForm.file">
            <span class="drop-icon"><CloudUpload :size="28" :stroke-width="1.6" /></span>
            <strong>拖拽文件到这里，或 <em>点击选择</em></strong>
            <small>支持 TXT、MD、PDF、DOC、DOCX · 最大 10 MB</small>
          </template>
          <template v-else>
            <span class="picked-file-icon" :class="`ext-${selectedExtension}`"><FileText :size="23" /></span>
            <div class="picked-meta"><strong>{{ uploadForm.file.name }}</strong><small>{{ fileTypeLabel(selectedExtension) }} 文档 · {{ formatFileSize(uploadForm.file.size) }} · 点击可重新选择</small></div>
            <button class="picked-remove" type="button" aria-label="移除已选文件" :disabled="uploading" @click.stop="clearFile"><X :size="17" /></button>
          </template>
        </div>

        <div class="form-row">
          <label class="form-field"><span>文档标题 <i>*</i></span><input v-model="uploadForm.title" type="text" maxlength="100" placeholder="例如：员工差旅报销制度" :disabled="uploading" /></label>
          <label class="form-field"><span>所属分类</span><input v-model="uploadForm.category" type="text" list="category-suggestions" maxlength="50" placeholder="选择或输入分类" :disabled="uploading" /><datalist id="category-suggestions"><option v-for="category in categorySuggestions" :key="category" :value="category" /></datalist></label>
        </div>

        <div v-if="selectedKnowledgeBase" class="upload-target"><Database :size="15" /><span>入库目标：<strong>{{ selectedKnowledgeBase.name }}</strong> · 独立向量集合 <code>{{ selectedKnowledgeBase.collection_name }}</code></span></div>

        <div v-if="uploading" class="upload-progress"><span class="progress-spinner"><LoaderCircle :size="19" /></span><div><strong>正在解析文档并生成向量…</strong><small>首次调用嵌入模型可能需要一会儿，请保持页面打开。</small></div></div>
        <p v-if="uploadError" class="form-error" role="alert"><AlertCircle :size="15" />{{ uploadError }}</p>
      </form>
      <template #footer>
        <button class="btn btn-ghost" type="button" :disabled="uploading" @click="uploadOpen = false">取消</button>
        <button class="btn btn-primary" type="submit" form="upload-form" :disabled="uploading"><span v-if="uploading" class="button-spinner" /><Upload v-else :size="16" />{{ uploading ? '正在入库…' : '上传并向量化' }}</button>
      </template>
    </BaseModal>

    <BaseModal :model-value="previewOpen" :title="previewDocument?.title || '知识内容预览'" :subtitle="previewDocument ? `${previewDocument.category} · ${previewDocument.original_name}` : ''" width="820px" @update:model-value="value => { if (!value) closePreview() }">
      <div v-if="previewLoading" class="preview-loading">
        <span><LoaderCircle :size="26" /></span>
        <strong>正在读取文档正文…</strong>
        <small>内容直接从上传的原始文件提取</small>
      </div>
      <div v-else-if="previewError" class="preview-error">
        <span><AlertCircle :size="25" /></span>
        <strong>暂时无法显示文档内容</strong>
        <p>{{ previewError }}</p>
        <button class="btn btn-soft" type="button" @click="loadPreviewContent">重新加载</button>
      </div>
      <template v-else-if="previewDocument">
        <div v-if="previewDocument.status === 'failed'" class="preview-alert"><AlertCircle :size="16" /><span>该文档向量化失败，以下是从原始文件提取的正文，尚未参与智能问答检索。</span></div>
        <div class="preview-meta">
          <span class="category-tag">{{ previewDocument.category }}</span>
          <span>{{ fileTypeLabel(previewDocument.file_ext) }} 文档</span>
          <span>{{ previewCharCount.toLocaleString('zh-CN') }} 个字符</span>
          <span v-if="previewDocument.status === 'ready'">已切分为 {{ previewDocument.chunk_count }} 个知识片段</span>
          <span class="preview-updated">更新于 {{ formatDateTime(previewDocument.updated_at || previewDocument.created_at) }}</span>
        </div>
        <div class="preview-paper">
          <MarkdownContent :content="previewContent" />
        </div>
      </template>
      <template #footer>
        <span class="preview-readonly"><Eye :size="14" />只读预览 · 原始文件已统一转换为 Markdown</span>
        <button class="btn btn-primary" type="button" @click="closePreview">关闭预览</button>
      </template>
    </BaseModal>

    <BaseModal :model-value="Boolean(deleteTarget)" title="删除这份知识？" width="450px" :close-on-backdrop="!deleting" @update:model-value="value => { if (!deleting && !value) deleteTarget = null }">
      <div v-if="deleteTarget" class="delete-confirm">
        <span class="delete-warning"><Trash2 :size="23" /></span>
        <div><p>即将删除 <strong>《{{ deleteTarget.title }}》</strong></p><span>该文档的 {{ deleteTarget.chunk_count || 0 }} 个知识片段、原始文件和 MySQL 记录将一并移除，后续提问将无法再引用它。此操作无法撤销。</span></div>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" :disabled="deleting" @click="deleteTarget = null">保留文档</button>
        <button class="btn btn-danger" type="button" :disabled="deleting" @click="confirmDelete"><span v-if="deleting" class="button-spinner" /><Trash2 v-else :size="16" />{{ deleting ? '正在删除…' : '确认删除' }}</button>
      </template>
    </BaseModal>
  </div>
</template>

<style scoped>
.knowledge-page { animation: page-enter 320ms ease both; }
@keyframes page-enter { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
.reader-chip { display: inline-flex; align-items: center; gap: 7px; min-height: 42px; padding: 0 14px; color: var(--brand-700); border: 1px solid #cce6dd; border-radius: 12px; background: var(--brand-50); font-size: 12px; white-space: nowrap; }
.reader-chip b { padding-left: 8px; border-left: 1px solid #bcddd2; color: var(--ink-900); font-weight: 650; }
.knowledge-head-actions { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 9px; }
.kb-picker { display: inline-flex; align-items: center; gap: 7px; height: 42px; padding: 0 8px 0 12px; color: var(--brand-700); border: 1px solid #c9e1da; border-radius: 12px; background: var(--brand-50); box-shadow: 0 2px 7px rgba(18, 80, 68, 0.035); }
.kb-picker-label { color: #4e766d; font-size: 10px; font-weight: 650; white-space: nowrap; }
.kb-picker select { max-width: 230px; height: 32px; padding: 0 21px 0 8px; overflow: hidden; color: var(--ink-950); border: 0; border-left: 1px solid #c3ded5; outline: 0; background: transparent; font-size: 12px; font-weight: 650; text-overflow: ellipsis; cursor: pointer; }
.library-card { overflow: hidden; }
.toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; padding: 18px 21px; border-bottom: 1px solid var(--line); }
.search-box { display: flex; align-items: center; gap: 8px; width: min(290px, 100%); height: 40px; padding: 0 12px; color: #899a94; border: 1px solid var(--line); border-radius: 11px; background: var(--surface-soft); transition: 160ms ease; }
.search-box:focus-within { color: var(--brand-700); border-color: var(--brand-500); background: #fff; box-shadow: 0 0 0 3px rgba(34, 165, 143, 0.09); }
.search-box input { width: 100%; height: 100%; padding: 0; color: var(--ink-950); border: 0; outline: 0; background: transparent; font-size: 12.5px; }
.search-box input::placeholder { color: #9ca9a4; }
.search-box input::-webkit-search-cancel-button { display: none; }
.search-box button { display: grid; width: 24px; height: 24px; flex: 0 0 24px; padding: 0; place-items: center; color: var(--muted); border: 0; border-radius: 6px; background: transparent; }
.search-box button:hover { background: #e8eeea; }
.filter-select { height: 40px; min-width: 118px; padding: 0 30px 0 12px; color: var(--text-soft); border: 1px solid var(--line); border-radius: 11px; outline: 0; background-color: #fff; font-size: 12px; cursor: pointer; }
.filter-select:focus { border-color: var(--brand-500); box-shadow: 0 0 0 3px rgba(34, 165, 143, 0.09); }
.search-btn { min-height: 40px; padding: 0 14px; font-size: 12px; }
.clear-filter { padding: 5px 5px; color: var(--brand-700); border: 0; background: transparent; font-size: 11.5px; }
.clear-filter:hover { text-decoration: underline; }
.result-count { margin-left: auto; color: var(--muted); font-size: 11.5px; white-space: nowrap; }
.result-count b { color: var(--ink-900); font-weight: 650; }
.table-scroll { width: 100%; overflow-x: auto; }
.doc-table { width: 100%; min-width: 800px; border-collapse: collapse; table-layout: auto; }
.doc-table th { height: 45px; padding: 0 14px; color: #899892; background: #fbfcfa; font-size: 10.5px; font-weight: 650; letter-spacing: 0.035em; text-align: left; white-space: nowrap; }
.doc-table th:first-child, .doc-table td:first-child { padding-left: 22px; }
.doc-table th:last-child, .doc-table td:last-child { padding-right: 22px; }
.doc-table td { height: 73px; padding: 10px 14px; border-top: 1px solid #edf1ed; vertical-align: middle; }
.doc-table tbody tr { transition: background 140ms ease; }
.doc-table tbody tr:hover { background: #fafcf9; }
.doc-table th.align-right, .doc-table td.align-right { text-align: right; }
.row-file { display: flex; align-items: center; gap: 11px; min-width: 190px; max-width: 355px; }
.file-icon { position: relative; display: grid; width: 43px; height: 45px; flex: 0 0 43px; place-items: center; color: var(--brand-700); border: 1px solid #d4ebe3; border-radius: 11px; background: #edf8f4; }
.file-icon small { position: absolute; right: -3px; bottom: -4px; padding: 1px 4px; color: #fff; border-radius: 4px; background: var(--brand-600); font-size: 7px; font-weight: 750; letter-spacing: 0.03em; }
.file-icon.ext-pdf { color: #bc5556; border-color: #f5d5d1; background: #fdf0ee; }
.file-icon.ext-pdf small { background: #d86161; }
.file-icon.ext-txt { color: #9c6b2d; border-color: #f3dfc8; background: #fff5e9; }
.file-icon.ext-txt small { background: #d18b44; }
.file-icon.ext-docx { color: #2b68a2; border-color: #c9dff3; background: #edf6fd; }
.file-icon.ext-docx small { background: #397db9; }
.file-icon.ext-doc { color: #4c6091; border-color: #d1d9ed; background: #f1f4fb; }
.file-icon.ext-doc small { background: #596da0; }
.file-meta { min-width: 0; }
.file-meta strong { display: block; overflow: hidden; color: var(--ink-950); font-size: 13px; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
.file-meta span { display: block; margin-top: 3px; overflow: hidden; color: var(--muted); font-size: 10.5px; text-overflow: ellipsis; white-space: nowrap; }
.category-tag { display: inline-block; max-width: 110px; padding: 4px 9px; overflow: hidden; color: var(--text-soft); border: 1px solid #e8ede9; border-radius: 8px; background: var(--surface-soft); font-size: 10.5px; text-overflow: ellipsis; white-space: nowrap; }
.chunk-count { color: var(--ink-900); font-size: 12px; font-weight: 650; font-variant-numeric: tabular-nums; white-space: nowrap; }
.chunk-count small { color: var(--muted); font-size: 10px; font-weight: 400; }
.chunk-count.zero { color: #a3afaa; }
.status-tag { display: inline-flex; align-items: center; gap: 5px; padding: 4px 9px; color: #13715f; border-radius: 100px; background: #eaf7f2; font-size: 10.5px; font-weight: 600; white-space: nowrap; }
.status-tag i { width: 5px; height: 5px; border-radius: 50%; background: currentColor; }
.status-tag.is-processing { color: #ae722f; background: #fff3e3; }
.status-tag.is-processing i { display: none; }
.status-tag.is-failed { color: #bd5153; background: #fdeceb; }
.mini-spin { width: 9px; height: 9px; border: 1.5px solid #e4b984; border-top-color: #ae722f; border-radius: 50%; animation: spin 700ms linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.uploader { color: var(--text-soft); font-size: 11.5px; white-space: nowrap; }
.date-text { color: var(--muted); font-size: 11px; white-space: nowrap; font-variant-numeric: tabular-nums; }
.table-actions { display: inline-flex; align-items: center; justify-content: flex-end; gap: 3px; }
.view-btn:hover { color: var(--brand-700); border-color: #c7e5db; background: var(--brand-50); }
.state-box { display: flex; min-height: 360px; flex-direction: column; align-items: center; justify-content: center; padding: 30px; text-align: center; }
.state-icon { display: grid; width: 62px; height: 62px; place-items: center; color: #6d998b; border-radius: 19px; background: linear-gradient(145deg, #edf8f4, #e0f1eb); }
.state-icon.error { color: #b55859; background: var(--rose-100); }
.state-box h3 { margin: 15px 0 0; color: var(--ink-950); font-size: 15px; }
.state-box p { max-width: 350px; margin: 6px 0 17px; color: var(--muted); font-size: 12px; }
.library-tip { display: flex; align-items: flex-start; gap: 8px; margin: 15px 5px 0; color: var(--muted); font-size: 11px; line-height: 1.65; }
.library-tip span { display: grid; width: 24px; height: 24px; flex: 0 0 24px; place-items: center; color: var(--brand-700); border-radius: 7px; background: var(--brand-50); }
.skeleton { position: relative; display: block; overflow: hidden; border-radius: 6px; background: #edf2ed; }
.skeleton::after { position: absolute; inset: 0; background: linear-gradient(90deg, transparent, rgba(255,255,255,.72), transparent); content: ''; transform: translateX(-100%); animation: shimmer 1.3s infinite; }
@keyframes shimmer { to { transform: translateX(100%); } }
.sk-avatar { width: 43px; height: 44px; flex: 0 0 43px; border-radius: 11px; }
.sk-title { width: 150px; height: 12px; }.sk-sub { width: 98px; height: 8px; margin-top: 7px; }.sk-short { width: 56px; height: 12px; }.sk-badge { width: 61px; height: 23px; border-radius: 30px; }.sk-date { width: 84px; height: 11px; }
.upload-form { display: grid; gap: 18px; }
.dropzone { display: flex; min-height: 172px; flex-direction: column; align-items: center; justify-content: center; padding: 24px 18px; color: var(--text-soft); border: 1.5px dashed #bfd6ce; border-radius: 17px; outline: 0; background: linear-gradient(145deg, #f8fbf9, #f3f9f6); text-align: center; cursor: pointer; transition: 180ms ease; }
.dropzone:hover, .dropzone:focus-visible { border-color: var(--brand-500); background: #f3faf7; }
.dropzone.dragging { border-color: var(--brand-600); background: #e9f7f2; box-shadow: inset 0 0 0 3px rgba(34, 165, 143, 0.09); transform: scale(0.992); }
.dropzone.hasFile { min-height: 104px; flex-direction: row; justify-content: flex-start; padding: 16px 17px; border-style: solid; border-color: #b9dcd1; background: #f5fbf9; text-align: left; }
.drop-icon { display: grid; width: 57px; height: 57px; margin-bottom: 11px; place-items: center; color: var(--brand-700); border: 1px solid #cde7df; border-radius: 17px; background: #fff; box-shadow: 0 8px 18px rgba(18, 80, 68, 0.07); }
.dropzone > strong { color: var(--ink-900); font-size: 13px; font-weight: 600; }
.dropzone em { color: var(--brand-700); font-style: normal; font-weight: 700; }
.dropzone > small { margin-top: 5px; color: var(--muted); font-size: 10.5px; }
.kb-form { display: grid; gap: 17px; }
.kb-form textarea { width: 100%; min-height: 86px; padding: 10px 12px; resize: vertical; color: var(--ink-950); border: 1px solid var(--line); border-radius: 11px; outline: 0; background: #fff; font: inherit; font-size: 12.5px; line-height: 1.65; transition: 160ms ease; }
.kb-form textarea:focus { border-color: var(--brand-500); box-shadow: 0 0 0 3px rgba(34, 165, 143, 0.09); }
.kb-form textarea:disabled { color: var(--muted); background: var(--surface-soft); }
.kb-collection-hint, .upload-target { display: flex; align-items: flex-start; gap: 7px; padding: 10px 12px; color: #54776e; border: 1px solid #d4e9e1; border-radius: 11px; background: var(--brand-50); font-size: 10.5px; line-height: 1.7; }
.kb-collection-hint svg, .upload-target svg { flex: 0 0 auto; margin-top: 2px; color: var(--brand-700); }
.kb-collection-hint code, .upload-target code { padding: 1px 5px; color: var(--brand-800); border-radius: 5px; background: #d9efe8; font-family: "Cascadia Code", Consolas, monospace; font-size: 10px; font-weight: 650; }
.upload-target strong { color: var(--ink-900); font-weight: 650; }
.picked-file-icon { display: grid; width: 49px; height: 51px; flex: 0 0 49px; place-items: center; color: var(--brand-700); border: 1px solid #d0e8e0; border-radius: 13px; background: #fff; }
.picked-file-icon.ext-pdf { color: #bc5556; border-color: #f1cfcc; }
.picked-file-icon.ext-txt { color: #9c6b2d; border-color: #f2ddc4; }
.picked-file-icon.ext-docx { color: #2b68a2; border-color: #c9dff3; background: #f5faff; }
.picked-file-icon.ext-doc { color: #4c6091; border-color: #d1d9ed; background: #f7f9fd; }
.picked-meta { min-width: 0; flex: 1; margin-left: 12px; }
.picked-meta strong { display: block; overflow: hidden; color: var(--ink-950); font-size: 13px; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
.picked-meta small { display: block; margin-top: 4px; color: var(--muted); font-size: 10.5px; }
.picked-remove { display: grid; width: 32px; height: 32px; flex: 0 0 32px; padding: 0; place-items: center; color: var(--muted); border: 1px solid #dbe5df; border-radius: 9px; background: #fff; }
.picked-remove:hover:not(:disabled) { color: var(--rose-500); border-color: #f3cfcc; background: var(--rose-100); }
.form-row { display: grid; grid-template-columns: 1fr 0.8fr; gap: 13px; }
.form-field { display: grid; gap: 7px; }
.form-field > span { color: var(--text-soft); font-size: 11.5px; font-weight: 600; }
.form-field i { color: var(--rose-500); font-style: normal; }
.form-field input { width: 100%; height: 43px; padding: 0 12px; color: var(--ink-950); border: 1px solid var(--line); border-radius: 11px; outline: 0; background: #fff; font-size: 12.5px; transition: 160ms ease; }
.form-field input:focus { border-color: var(--brand-500); box-shadow: 0 0 0 3px rgba(34, 165, 143, 0.09); }
.form-field input:disabled { color: var(--muted); background: var(--surface-soft); }
.upload-progress { display: flex; align-items: center; gap: 11px; padding: 11px 13px; color: var(--brand-800); border: 1px solid #c7e5db; border-radius: 12px; background: var(--brand-50); }
.progress-spinner { display: grid; place-items: center; animation: spin 1.1s linear infinite; }
.upload-progress strong { display: block; font-size: 11.5px; font-weight: 650; }
.upload-progress small { display: block; margin-top: 1px; color: #5c877c; font-size: 10px; }
.form-error { display: flex; align-items: flex-start; gap: 6px; margin: -6px 0 0; color: #bc4d50; font-size: 11.5px; }
.form-error svg { flex: 0 0 auto; margin-top: 1px; }
.button-spinner { width: 15px; height: 15px; border: 2px solid rgba(255,255,255,.35); border-top-color: #fff; border-radius: 50%; animation: spin 700ms linear infinite; }
.preview-loading, .preview-error { display: flex; min-height: 300px; flex-direction: column; align-items: center; justify-content: center; color: var(--muted); text-align: center; }
.preview-loading > span, .preview-error > span { display: grid; width: 54px; height: 54px; margin-bottom: 12px; place-items: center; color: var(--brand-700); border-radius: 17px; background: var(--brand-50); }
.preview-loading > span svg { animation: spin 1.1s linear infinite; }
.preview-error > span { color: #b8585a; background: var(--rose-100); }
.preview-loading strong, .preview-error strong { color: var(--ink-950); font-size: 14px; }
.preview-loading small { margin-top: 4px; font-size: 11px; }
.preview-error p { margin: 5px 0 15px; font-size: 12px; }
.preview-alert { display: flex; align-items: flex-start; gap: 7px; margin-bottom: 12px; padding: 10px 12px; color: #a5652b; border: 1px solid #f1d9bd; border-radius: 11px; background: #fff6ea; font-size: 11.5px; line-height: 1.65; }
.preview-alert svg { flex: 0 0 auto; margin-top: 1px; }
.preview-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 7px 13px; margin-bottom: 12px; color: var(--muted); font-size: 10.5px; }
.preview-meta .preview-updated { margin-left: auto; }
.preview-paper { max-height: min(47vh, 460px); padding: 21px 25px; overflow-y: auto; border: 1px solid #e2eae4; border-radius: 16px; background: #fbfcfa; box-shadow: inset 0 1px 3px rgba(18, 48, 45, 0.025); }
.preview-plain { margin: 0; color: var(--text); font-family: var(--font-sans); font-size: 13px; line-height: 1.9; overflow-wrap: anywhere; white-space: pre-wrap; }
.preview-readonly { display: inline-flex; align-items: center; gap: 6px; margin-right: auto; color: var(--muted); font-size: 10.5px; }
.delete-confirm { display: flex; align-items: flex-start; gap: 13px; padding: 3px 0 6px; }
.delete-warning { display: grid; width: 46px; height: 46px; flex: 0 0 46px; place-items: center; color: #bd5557; border-radius: 14px; background: var(--rose-100); }
.delete-confirm p { margin: 1px 0 6px; color: var(--ink-950); font-size: 14px; }
.delete-confirm p strong { font-weight: 700; }
.delete-confirm div > span { display: block; color: var(--muted); font-size: 12px; line-height: 1.75; }
@media (max-width: 1180px) {
  .knowledge-page .page-header { flex-wrap: wrap; }
}
@media (max-width: 900px) {
  .knowledge-page .page-header { flex-direction: column; align-items: stretch; }
  .knowledge-head-actions { justify-content: flex-start; }
}
@media (max-width: 760px) {
  .toolbar { padding: 15px; }
  .search-box { width: 100%; }
  .result-count { width: 100%; margin-left: 0; padding: 3px 2px 0; }
  .filter-select { flex: 1; min-width: 105px; }
  .library-page .btn-lg { width: 100%; }
  .reader-chip { align-self: flex-start; }
  .form-row { grid-template-columns: 1fr; }
  .knowledge-head-actions { width: 100%; justify-content: flex-start; }
  .kb-picker { flex: 1 1 100%; }
  .kb-picker select { max-width: none; flex: 1; }
  .knowledge-head-actions .btn { flex: 1; }
  .preview-paper { max-height: 45vh; padding: 16px; }
  .preview-readonly { display: none; }
}
@media (max-width: 900px) {
  .doc-table { min-width: 690px; }
  .admin-only-col { display: none; }
}
</style>

