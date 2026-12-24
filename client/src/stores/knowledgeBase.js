/** 知识库全局状态：同步知识库列表、当前选中项，并把选择保存到 localStorage。 */
import { computed, ref } from 'vue'

import { knowledgeBaseApi } from '../api'

const SELECTED_KEY = 'eqa_knowledge_base_id'
const knowledgeBases = ref([])
const selectedId = ref(Number(localStorage.getItem(SELECTED_KEY) || 0))
const loading = ref(false)
let loaded = false

const selectedKnowledgeBase = computed(() => knowledgeBases.value.find((item) => item.id === selectedId.value) || null)

/** 选中指定知识库并持久化编号；非法编号会被忽略。 */
function selectKnowledgeBase(id) {
  const numericId = Number(id)
  if (!knowledgeBases.value.some((item) => item.id === numericId)) return false
  selectedId.value = numericId
  localStorage.setItem(SELECTED_KEY, String(numericId))
  return true
}

/** 从后端加载知识库列表；首次访问优先恢复上次选择，否则选中默认首个知识库。 */
async function loadKnowledgeBases(force = false) {
  if (loaded && !force) return knowledgeBases.value
  loading.value = true
  try {
    const result = await knowledgeBaseApi.list()
    knowledgeBases.value = result
    loaded = true
    if (!result.some((item) => item.id === selectedId.value)) {
      selectedId.value = result[0]?.id || 0
      if (selectedId.value) localStorage.setItem(SELECTED_KEY, String(selectedId.value))
    }
    return result
  } finally {
    loading.value = false
  }
}

/** 强制刷新列表及统计，用于新建知识库、上传或删除文档之后。 */
async function refreshKnowledgeBases() {
  return loadKnowledgeBases(true)
}

/** 管理员创建知识库，成功后立即将其设为当前选中项。 */
async function createKnowledgeBase(payload) {
  const created = await knowledgeBaseApi.create(payload)
  knowledgeBases.value = [...knowledgeBases.value, created]
  selectKnowledgeBase(created.id)
  return created
}

export const knowledgeBaseStore = {
  knowledgeBases,
  selectedId,
  loading,
  selectedKnowledgeBase,
  loadKnowledgeBases,
  refreshKnowledgeBases,
  selectKnowledgeBase,
  createKnowledgeBase,
}

